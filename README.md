# AutoSubLive — Real-Time AI Audio Translator & Subtitles

A Windows desktop application written in Python that captures live system audio via **WASAPI Loopback**, transcribes speech in real time using **faster-whisper** or **Google Gemini API**, translates it with **Gemini API** or local **Ollama** models, and displays floating always-on-top subtitles.

## Features

- **System Audio Capture (Windows WASAPI):** Captures audio directly from browsers, media players, or meetings using `pyaudiowpatch`.
- **Dual Transcription Engines:** Switch between offline transcription (`faster-whisper`) and cloud transcription (`Gemini API`).
- **Flexible AI Translation:** Supports local private translation via **Ollama** (e.g. `gemma2`) or **Google Gemini API**.
- **Floating Subtitle Overlay:** Always-on-top transparent overlay with configurable font size, opacity, and target language via a CustomTkinter settings panel.

## Architecture

```text
AudioCapture (WASAPI) -> Transcriber (faster-whisper / Gemini) -> Translator (Ollama / Gemini) -> Overlay UI
                                                                                                    ^
                                                                                             SettingsUI
```

## Setup & Usage

1. **Install Python dependencies** (Python 3.10+ on Windows):
   ```bash
   pip install -r requirements.txt
   ```
2. **Configure translation backend:**
   - **Local Ollama:** Install [Ollama](https://ollama.com) and pull a model:
     ```bash
     ollama pull gemma2
     ```
   - **Google Gemini API:** Set the `GEMINI_API_KEY` environment variable:
     ```powershell
     $env:GEMINI_API_KEY="your-api-key-here"
     ```
3. **Run the application:**
   ```bash
   python main.py
   ```
