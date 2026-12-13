"""
audio_capture.py — Captures system audio output via WASAPI loopback using
pyaudiowpatch.  Pushes resampled 16 kHz mono float32 chunks into a queue for
downstream consumers (transcriber).
"""

import threading
import queue
import numpy as np

from config import WHISPER_SAMPLE_RATE, AUDIO_BUFFER_FRAMES

# Minimum RMS energy to consider a chunk "non-silent".
# Chunks below this threshold are discarded to save transcriber cycles.
# NOTE: System / game audio via loopback is much quieter than microphone
# input.  A value that's too high will cause the app to be stuck on
# "Waiting for audio…".  5e-5 works well for most loopback devices.
_SILENCE_THRESHOLD = 5e-5


def list_loopback_devices() -> list[dict]:
    """
    Enumerate all WASAPI loopback devices available on the system.

    Returns a list of dicts, each with keys:
      - ``"name"``: human-readable device name (e.g. "Speakers (Realtek)")
      - ``"index"``: PyAudio device index (used to open the stream)
      - ``"is_default"``: True if this is the loopback for the system default
        output device.

    This function creates (and destroys) a temporary PyAudio instance,
    so it can be called at any time without side effects.
    """
    import pyaudiowpatch as pyaudio

    pa = pyaudio.PyAudio()
    devices: list[dict] = []

    try:
        # Identify the default output device so we can flag its loopback
        wasapi_info = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
        default_output_idx = wasapi_info["defaultOutputDevice"]
        default_output_info = pa.get_device_info_by_index(default_output_idx)
        default_output_name = default_output_info["name"]

        for loopback in pa.get_loopback_device_info_generator():
            # Clean up the name: pyaudiowpatch appends " [Loopback]"
            raw_name = loopback["name"]
            display_name = raw_name.replace(" [Loopback]", "")

            is_default = default_output_name in raw_name

            devices.append({
                "name": display_name,
                "index": loopback["index"],
                "is_default": is_default,
            })
    except Exception:
        pass
    finally:
        pa.terminate()

    # Sort: default device first, then alphabetical
    devices.sort(key=lambda d: (not d["is_default"], d["name"]))
    return devices


class AudioCapture:
    """
    Captures system audio output using WASAPI loopback.

    Audio is resampled to 16 kHz mono float32 (range [-1.0, 1.0]) and placed
    in a thread-safe queue for the transcriber to consume.

    Parameters
    ----------
    audio_queue : queue.Queue
        Destination queue for float32 numpy arrays.
    device_index : int | None
        PyAudio device index of the loopback device to capture.
        If ``None``, the loopback for the system default output is used
        automatically.
    """

    def __init__(self, audio_queue: queue.Queue, device_index: int | None = None):
        self._queue = audio_queue
        self._device_index = device_index
        self._running = False
        self._thread: threading.Thread | None = None
        self._pa = None  # PyAudio instance (created in thread)
        self._stream = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    @property
    def is_running(self) -> bool:
        return self._running

    def start(self):
        """Start capturing audio in a background thread."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(
            target=self._capture_loop, daemon=True, name="audio-capture"
        )
        self._thread.start()

    def stop(self):
        """Signal the capture thread to stop."""
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=3)
            self._thread = None

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _capture_loop(self):
        import pyaudiowpatch as pyaudio  # imported here to defer dependency check

        try:
            self._pa = pyaudio.PyAudio()
            p = self._pa

            if self._device_index is not None:
                # Use the explicitly selected device
                device_info = p.get_device_info_by_index(self._device_index)
            else:
                # Auto-detect: find the loopback for the default output
                wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
                default_speakers = p.get_device_info_by_index(
                    wasapi_info["defaultOutputDevice"]
                )

                if not default_speakers.get("isLoopbackDevice", False):
                    # Search for the loopback counterpart
                    for loopback in p.get_loopback_device_info_generator():
                        if default_speakers["name"] in loopback["name"]:
                            default_speakers = loopback
                            break
                    else:
                        raise RuntimeError(
                            "Could not find a WASAPI loopback device for: "
                            + default_speakers["name"]
                        )

                device_info = default_speakers

            device_rate = int(device_info["defaultSampleRate"])
            device_channels = max(int(device_info["maxInputChannels"]), 1)

            self._stream = p.open(
                format=pyaudio.paInt16,
                channels=device_channels,
                rate=device_rate,
                input=True,
                frames_per_buffer=AUDIO_BUFFER_FRAMES,
                input_device_index=device_info["index"],
            )

            print(
                f"[AudioCapture] ✅ Opened loopback device: "
                f"\"{device_info['name']}\" "
                f"(index={device_info['index']}, "
                f"rate={device_rate}, ch={device_channels})"
            )

            while self._running:
                try:
                    raw = self._stream.read(AUDIO_BUFFER_FRAMES, exception_on_overflow=False)
                except OSError:
                    continue

                chunk = self._resample(raw, device_rate, device_channels)
                if chunk is not None:
                    self._queue.put(chunk)

        except Exception as exc:
            # Surface errors as a special sentinel so the UI can report them
            self._queue.put(("__error__", str(exc)))
        finally:
            self._cleanup()

    def _resample(
        self, raw: bytes, src_rate: int, src_channels: int
    ) -> np.ndarray | None:
        """Convert *raw* PCM (int16) from device format → 16 kHz mono float32."""
        try:
            samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32)

            # Normalize int16 → float32 [-1.0, 1.0]
            samples /= 32768.0

            # --- Stereo → Mono --------------------------------------------------
            if src_channels > 1:
                samples = samples.reshape(-1, src_channels)
                samples = samples.mean(axis=1)

            # --- Resample -------------------------------------------------------
            if src_rate != WHISPER_SAMPLE_RATE:
                num_target = int(len(samples) * WHISPER_SAMPLE_RATE / src_rate)
                if num_target == 0:
                    return None
                indices = np.linspace(0, len(samples) - 1, num_target).astype(int)
                samples = samples[indices]

            # --- Silence gate ---------------------------------------------------
            rms = np.sqrt(np.mean(samples ** 2))
            if rms < _SILENCE_THRESHOLD:
                return None

            return samples  # numpy float32 array

        except Exception:
            return None

    def _cleanup(self):
        if self._stream is not None:
            try:
                self._stream.stop_stream()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        if self._pa is not None:
            try:
                self._pa.terminate()
            except Exception:
                pass
            self._pa = None
        self._running = False
