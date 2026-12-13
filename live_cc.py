"""
live_cc.py — Live closed-captions: record → transcribe → translate.

NOTE: This module is NOT used in the main pipeline (main.py).
The main pipeline uses transcriber.py + translator.py (OllamaTranslator)
directly, which operate via an async callback pattern.

This file is kept as a reference stub only.
"""

from audio_engine import record_system_audio
from speech_engine import transcribe


def get_live_text() -> str:
    """
    Record a short clip of system audio and transcribe it.

    Returns
    -------
    str
        Transcribed text, or empty string on silence.

    Note
    ----
    Translation is handled asynchronously by OllamaTranslator in translator.py.
    Use that class directly if you need translation output.
    """
    audio = record_system_audio(3)
    original = transcribe(audio)
    if not original:
        return ""
    return original
