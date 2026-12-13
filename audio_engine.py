"""
audio_engine.py — Extract audio from a video file using ffmpeg/moviepy,
or record system audio in real-time via sounddevice.
"""

import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16000


def record_system_audio(seconds=3):
    """Record audio from the default input device for `seconds` seconds."""
    print(f"🎧 Recording {seconds}s of audio...")
    audio = sd.rec(
        int(seconds * SAMPLE_RATE),
        samplerate=SAMPLE_RATE,
        channels=1,
        dtype="float32",
    )
    sd.wait()
    return np.squeeze(audio)
