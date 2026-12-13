"""
gemini_transcriber.py — Real-time speech-to-text using Google Gemini API.

Consumes 16 kHz mono float32 audio chunks from a queue, buffers them,
converts them to WAV in memory, and runs Gemini inference to produce transcription results.
"""

import queue
import threading
import time
import io
import wave
import os

import numpy as np

from config import WHISPER_SAMPLE_RATE, WHISPER_BUFFER_SECONDS, GEMINI_API_KEY, GEMINI_MODEL


class GeminiTranscriber:
    """
    Gemini-based speech recognizer that runs in a background thread.
    Matches the interface of Transcriber (faster-whisper).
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
        self._thread = None
        self._language = None

        # Buffer size in samples
        self._buffer_samples = int(WHISPER_SAMPLE_RATE * WHISPER_BUFFER_SECONDS)
        self._client = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def load_model(self, model_size: str = "base"):
        """
        Initialize the Gemini client.
        """
        api_key = GEMINI_API_KEY or os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not set in config.py or environment.")

        try:
            from google import genai
            self._client = genai.Client(api_key=api_key)
        except ImportError:
            raise RuntimeError("google-genai package is not installed. Please install it.")

    def set_language(self, language: str | None):
        """
        Set the language hint for Gemini.
        """
        self._language = language

    @property
    def is_ready(self) -> bool:
        return self._client is not None

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self):
        """Start consuming the audio queue in a background thread."""
        if self._running:
            return
        if not self.is_ready:
            raise RuntimeError(
                "Gemini client not initialized. Call load_model() first."
            )
        self._running = True
        self._thread = threading.Thread(
            target=self._recognize_loop, daemon=True, name="gemini-transcriber"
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
                    self._on_partial("transcribing (Gemini)…")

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
        """Run Gemini inference on the audio buffer and fire callbacks."""
        if not self._client:
            return

        from google.genai import types
        
        # Avoid transcribing pure silence by checking amplitude
        # Simple volume threshold check
        rms = np.sqrt(np.mean(audio**2))
        if rms < 0.005:  # Arbitrary low threshold for silence
            return

        # Scale float32 (-1.0 to 1.0) to int16
        audio_int16 = (audio * 32767.0).astype(np.int16)
        
        # Write to in-memory wav file
        wav_io = io.BytesIO()
        with wave.open(wav_io, 'wb') as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2) # 16-bit
            wav_file.setframerate(WHISPER_SAMPLE_RATE)
            wav_file.writeframes(audio_int16.tobytes())
            
        wav_bytes = wav_io.getvalue()
        
        # Prepare prompt
        prompt = "Transcribe the following audio accurately. Only output the transcription, nothing else."
        if self._language:
            prompt += f" The language is {self._language}."

        try:
            response = self._client.models.generate_content(
                model=GEMINI_MODEL,
                contents=[
                    prompt,
                    types.Part.from_bytes(data=wav_bytes, mime_type='audio/wav')
                ]
            )
            text = response.text.strip() if response.text else ""
            if text and self._on_result:
                self._on_result(text)
        except Exception as e:
            err_msg = str(e)
            if "429" in err_msg:
                if self._on_error:
                    self._on_error("Gemini Rate Limit Exceeded (429)")
            else:
                raise e
