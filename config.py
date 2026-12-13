"""
config.py — Constants, language mappings, and default settings for the
Real-Time Audio Translator application.
"""

import os

# ---------------------------------------------------------------------------
# Ollama — Local Translation Engine (no API key required)
# ---------------------------------------------------------------------------
# Model to use for translation. Must be pulled first:
#   ollama pull gemma2
# Other good options: llama3, mistral, phi3
OLLAMA_MODEL: str = "gemma2"

# Ollama server address (default local install)
OLLAMA_HOST: str = "http://localhost:11434"

# How long (seconds) to accumulate transcription text before sending one
# batched translation request.  Can be kept low since Ollama is local.
OLLAMA_BUFFER_SECONDS: float = 1.5

# ---------------------------------------------------------------------------
# Google Gemini API
# ---------------------------------------------------------------------------
# Leave empty to read from the GEMINI_API_KEY environment variable.
GEMINI_API_KEY: str = ""
GEMINI_MODEL: str = "gemini-2.0-flash"
TRANSCRIBER_ENGINE: str = "gemini"  # "whisper" or "gemini"

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
APP_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(APP_DIR, "models")

# ---------------------------------------------------------------------------
# Audio parameters
# ---------------------------------------------------------------------------
WHISPER_SAMPLE_RATE = 16000       # Whisper expects 16 kHz mono audio
AUDIO_BUFFER_FRAMES = 4096       # frames per read from the loopback device
AUDIO_CHANNELS = 1                # mono (we downmix stereo→mono)

# ---------------------------------------------------------------------------
# Whisper (faster-whisper) settings
# ---------------------------------------------------------------------------
WHISPER_MODEL_SIZE = "base"       # Options: tiny, base, small, medium, large-v3
WHISPER_BUFFER_SECONDS = 2        # seconds of audio to buffer before inference

# ---------------------------------------------------------------------------
# Whisper language map (display name → ISO 639-1 code)
# These codes are passed to faster-whisper as a language hint.
# ---------------------------------------------------------------------------
WHISPER_LANGUAGE_MAP = {
    "Auto-detect": None,
    "English": "en",
    "Chinese": "zh",
    "Japanese": "ja",
    "Korean": "ko",
    "Vietnamese": "vi",
    "French": "fr",
    "German": "de",
    "Spanish": "es",
    "Portuguese": "pt",
    "Italian": "it",
    "Dutch": "nl",
    "Russian": "ru",
    "Turkish": "tr",
    "Polish": "pl",
    "Hindi": "hi",
    "Thai": "th",
    "Indonesian": "id",
    "Malay": "ms",
    "Arabic": "ar",
    "Hebrew": "he",
    "Greek": "el",
    "Czech": "cs",
    "Romanian": "ro",
    "Hungarian": "hu",
    "Swedish": "sv",
    "Danish": "da",
    "Finnish": "fi",
    "Norwegian": "no",
    "Ukrainian": "uk",
    "Bulgarian": "bg",
    "Croatian": "hr",
    "Serbian": "sr",
    "Slovak": "sk",
    "Slovenian": "sl",
    "Catalan": "ca",
    "Filipino": "tl",
    "Swahili": "sw",
    "Afrikaans": "af",
    "Bengali": "bn",
    "Tamil": "ta",
    "Urdu": "ur",
    "Persian": "fa",
}

# ---------------------------------------------------------------------------
# Vosk model catalogue  [DEPRECATED — kept for reference / rollback]
# Each entry: language display name → (vosk model id, download URL, lang code)
# Using "small" models (~40-50 MB) for fast downloads and low memory usage.
# ---------------------------------------------------------------------------
VOSK_MODELS = {
    "English": {
        "model_name": "vosk-model-small-en-us-0.15",
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip",
        "lang_code": "en",
    },
    "Chinese": {
        "model_name": "vosk-model-small-cn-0.22",
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-cn-0.22.zip",
        "lang_code": "zh-cn",
    },
    "Russian": {
        "model_name": "vosk-model-small-ru-0.22",
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-ru-0.22.zip",
        "lang_code": "ru",
    },
    "French": {
        "model_name": "vosk-model-small-fr-0.22",
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-fr-0.22.zip",
        "lang_code": "fr",
    },
    "German": {
        "model_name": "vosk-model-small-de-0.15",
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-de-0.15.zip",
        "lang_code": "de",
    },
    "Spanish": {
        "model_name": "vosk-model-small-es-0.42",
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip",
        "lang_code": "es",
    },
    "Portuguese": {
        "model_name": "vosk-model-small-pt-0.3",
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-pt-0.3.zip",
        "lang_code": "pt",
    },
    "Turkish": {
        "model_name": "vosk-model-small-tr-0.3",
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-tr-0.3.zip",
        "lang_code": "tr",
    },
    "Vietnamese": {
        "model_name": "vosk-model-small-vn-0.4",
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-vn-0.4.zip",
        "lang_code": "vi",
    },
    "Italian": {
        "model_name": "vosk-model-small-it-0.22",
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-it-0.22.zip",
        "lang_code": "it",
    },
    "Dutch": {
        "model_name": "vosk-model-small-nl-0.22",
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-nl-0.22.zip",
        "lang_code": "nl",
    },
    "Japanese": {
        "model_name": "vosk-model-small-ja-0.22",
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-ja-0.22.zip",
        "lang_code": "ja",
    },
    "Korean": {
        "model_name": "vosk-model-small-ko-0.22",
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-ko-0.22.zip",
        "lang_code": "ko",
    },
    "Hindi": {
        "model_name": "vosk-model-small-hi-0.22",
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-hi-0.22.zip",
        "lang_code": "hi",
    },
    "Polish": {
        "model_name": "vosk-model-small-pl-0.22",
        "url": "https://alphacephei.com/vosk/models/vosk-model-small-pl-0.22.zip",
        "lang_code": "pl",
    },
}

# ---------------------------------------------------------------------------
# Google Translate — target language list (display name → code)
# deep-translator uses the same codes as Google Translate.
# ---------------------------------------------------------------------------
TARGET_LANGUAGES = {
    "English": "en",
    "Chinese (Simplified)": "zh-CN",
    "Chinese (Traditional)": "zh-TW",
    "Japanese": "ja",
    "Korean": "ko",
    "Vietnamese": "vi",
    "Thai": "th",
    "Indonesian": "id",
    "Malay": "ms",
    "Hindi": "hi",
    "Bengali": "bn",
    "Tamil": "ta",
    "Urdu": "ur",
    "Arabic": "ar",
    "Persian": "fa",
    "Hebrew": "he",
    "Turkish": "tr",
    "Russian": "ru",
    "Ukrainian": "uk",
    "Polish": "pl",
    "Czech": "cs",
    "Romanian": "ro",
    "Hungarian": "hu",
    "Greek": "el",
    "Bulgarian": "bg",
    "Croatian": "hr",
    "Serbian": "sr",
    "Slovak": "sk",
    "Slovenian": "sl",
    "French": "fr",
    "German": "de",
    "Spanish": "es",
    "Portuguese": "pt",
    "Italian": "it",
    "Dutch": "nl",
    "Swedish": "sv",
    "Norwegian": "no",
    "Danish": "da",
    "Finnish": "fi",
    "Catalan": "ca",
    "Filipino": "tl",
    "Swahili": "sw",
    "Afrikaans": "af",
}

# ---------------------------------------------------------------------------
# Default settings
# ---------------------------------------------------------------------------
DEFAULT_SOURCE_LANG = "English"
DEFAULT_TARGET_LANG = "Vietnamese"
DEFAULT_FONT_SIZE = 20
DEFAULT_OVERLAY_OPACITY = 0.88
OVERLAY_MAX_WIDTH = 700
OVERLAY_MIN_WIDTH = 350
