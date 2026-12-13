"""
transcriber.py — Real-time speech-to-text using faster-whisper (CTranslate2).

Consumes 16 kHz mono float32 audio chunks from a queue, buffers them,
and runs Whisper inference to produce transcription results.
"""

import queue
import threading
import time

import numpy as np

from config import WHISPER_SAMPLE_RATE, WHISPER_BUFFER_SECONDS


class Transcriber:
    """
    faster-whisper-based speech recognizer that runs in a background thread.

    Audio chunks (numpy float32 arrays at 16 kHz mono) are accumulated in a
    rolling buffer.  When enough audio has been collected (~WHISPER_BUFFER_SECONDS),
    Whisper inference is run and callbacks are fired with the result.

    Parameters
    ----------
    audio_queue : queue.Queue
        Queue of numpy float32 arrays (16 kHz mono) produced by AudioCapture.
    on_partial : callable(text: str) | None
        Called while audio is being buffered (shows "listening" indicator).
    on_result : callable(text: str) | None
        Called with finalized transcription text from Whisper.
    on_error : callable(error: str) | None
        Called when an error is surfaced from the audio queue or Whisper.
    """

    def __init__(
        self,
        audio_queue: queue.Queue,
        on_partial=None,
        on_result=None,
        on_error=None,
    ):
        self._queue = audio_queue
        self._on_partial = on_partial
        self._on_result = on_result
        self._on_error = on_error
        self._running = False
        self._thread: threading.Thread | None = None
        self._model = None
        self._language: str | None = None  # language hint for Whisper

        # Buffer size in samples
        self._buffer_samples = int(WHISPER_SAMPLE_RATE * WHISPER_BUFFER_SECONDS)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def load_model(self, model_size: str = "base"):
        """
        Load (or reload) a faster-whisper model.

        Parameters
        ----------
        model_size : str
            One of: "tiny", "base", "small", "medium", "large-v3".
            The model is auto-downloaded from Hugging Face on first use.
        """
        # Ensure NVIDIA DLLs from pip packages are discoverable on Windows
        self._register_nvidia_dlls()

        from faster_whisper import WhisperModel

        # Try CUDA (GPU) first, fall back to CPU if unavailable.
        # This works without PyTorch — ctranslate2 has its own CUDA check.
        try:
            self._model = WhisperModel(
                model_size, device="cuda", compute_type="float16",
            )
            self._device = "cuda"
        except Exception:
            self._model = WhisperModel(
                model_size, device="cpu", compute_type="int8",
            )
            self._device = "cpu"

    @staticmethod
    def _register_nvidia_dlls():
        """
        Register pip-installed NVIDIA library directories with Windows so
        ctranslate2 can find cublas64_12.dll, cudnn, etc.

        Searches both system and user site-packages directories.
        On non-Windows platforms or if the packages aren't installed, this
        is a harmless no-op.
        """
        import os
        import sys

        if sys.platform != "win32":
            return

        try:
            import site
            site_dirs = list(site.getsitepackages())
            # Also include the user site-packages (pip --user installs)
            user_site = site.getusersitepackages()
            if isinstance(user_site, str):
                site_dirs.append(user_site)
            elif isinstance(user_site, list):
                site_dirs.extend(user_site)
        except Exception:
            return

        for sitedir in site_dirs:
            nvidia_root = os.path.join(sitedir, "nvidia")
            if not os.path.isdir(nvidia_root):
                continue
            # Walk one level: nvidia/<package>/lib/ or nvidia/<package>/bin/
            for pkg in os.listdir(nvidia_root):
                for subdir in ("lib", "bin"):
                    dll_dir = os.path.join(nvidia_root, pkg, subdir)
                    if os.path.isdir(dll_dir):
                        try:
                            os.add_dll_directory(dll_dir)
                        except OSError:
                            pass

    def set_language(self, language: str | None):
        """
        Set the language hint for Whisper.

        Parameters
        ----------
        language : str | None
            ISO 639-1 language code (e.g. "en", "ja"), or None for
            auto-detection.
        """
        self._language = language

    @property
    def is_ready(self) -> bool:
        return self._model is not None

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self):
        """Start consuming the audio queue in a background thread."""
        if self._running:
            return
        if not self.is_ready:
            raise RuntimeError(
                "No Whisper model loaded. Call load_model() first."
            )
        self._running = True
        self._thread = threading.Thread(
            target=self._recognize_loop, daemon=True, name="transcriber"
        )
        self._thread.start()

    def stop(self):
        """Signal the recognizer thread to stop."""
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _recognize_loop(self):
        buffer = np.array([], dtype=np.float32)
        last_process_time = time.monotonic()
        # Minimum samples worth processing (avoid tiny fragments)
        min_samples = int(WHISPER_SAMPLE_RATE * 0.5)  # 0.5s

        while self._running:
            # Non-blocking drain: pull one chunk at a time with a short wait
            try:
                data = self._queue.get(timeout=0.05)

                # Error sentinel from AudioCapture
                if (
                    isinstance(data, tuple)
                    and len(data) == 2
                    and data[0] == "__error__"
                ):
                    if self._on_error:
                        self._on_error(data[1])
                elif isinstance(data, np.ndarray):
                    buffer = np.concatenate([buffer, data])
            except queue.Empty:
                pass

            # Decide whether it's time to process
            elapsed = time.monotonic() - last_process_time
            have_enough = len(buffer) >= self._buffer_samples
            deadline_hit = elapsed >= WHISPER_BUFFER_SECONDS

            if (have_enough or deadline_hit) and len(buffer) >= min_samples:
                # Show partial indicator right before processing
                if self._on_partial:
                    self._on_partial("transcribing…")

                try:
                    self._transcribe(buffer)
                except Exception as exc:
                    if self._on_error:
                        self._on_error(str(exc))

                # Reset buffer and timer
                buffer = np.array([], dtype=np.float32)
                last_process_time = time.monotonic()

        # Process any remaining audio in the buffer on shutdown
        if len(buffer) >= min_samples:
            try:
                self._transcribe(buffer)
            except Exception:
                pass

    def _transcribe(self, audio: np.ndarray):
        """Run Whisper inference on the audio buffer and fire callbacks."""
        if self._model is None:
            return

        kwargs = {
            "beam_size": 1,                      # greedy decoding for speed
            "vad_filter": True,                  # Silero VAD — skip non-speech
            "vad_parameters": {
                "threshold": 0.15,               # speech detection sensitivity
                                                 # (lower = more sensitive to
                                                 #  quiet / game / system audio)
                "min_speech_duration_ms": 100,   # catch short utterances
                "min_silence_duration_ms": 300,  # how long silence = segment end
            },
            "no_speech_threshold": 0.8,          # be lenient with non-speech
            "log_prob_threshold": -1.0,           # filter low-confidence output
            "condition_on_previous_text": False,  # prevent hallucination chains
        }
        if self._language:
            kwargs["language"] = self._language

        segments, info = self._model.transcribe(audio, **kwargs)

        # Collect segment texts, filtering out likely hallucinations
        full_text_parts = []
        for segment in segments:
            # Skip segments where Whisper is very confident nobody is speaking
            if segment.no_speech_prob > 0.85:
                continue
            text = segment.text.strip()
            if text:
                full_text_parts.append(text)

        full_text = " ".join(full_text_parts).strip()

        if full_text and self._on_result:
            self._on_result(full_text)
