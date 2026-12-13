"""
speech_engine.py — Speech-to-text using OpenAI Whisper (local model).
"""

import whisper
import numpy as np

# Load model once at import time (lazy-loaded on first call)
_model = None


def _get_model():
    global _model
    if _model is None:
        print("🧠 Loading Whisper model (base)...")
        _model = whisper.load_model("base")
        print("✅ Whisper model loaded.")
    return _model


def transcribe(audio: np.ndarray) -> str:
    """
    Transcribe a numpy audio array to text.

    Parameters
    ----------
    audio : np.ndarray
        Mono float32 audio at 16 kHz.

    Returns
    -------
    str
        Transcribed text.
    """
    model = _get_model()
    result = model.transcribe(audio, fp16=False)
    return result["text"].strip()
