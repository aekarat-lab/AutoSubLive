"""
main.py — Entry point for the Real-Time Audio Translator.

Wires together:
  AudioCapture  →  Transcriber  →  Translator  →  Overlay
                                    ↑
                              SettingsUI (controls)
"""

import queue
import threading

from config import WHISPER_LANGUAGE_MAP, WHISPER_MODEL_SIZE, TARGET_LANGUAGES, TRANSCRIBER_ENGINE
from audio_capture import AudioCapture, list_loopback_devices
from transcriber import Transcriber
from gemini_transcriber import GeminiTranscriber
from translator import Translator
from overlay import TranslationOverlay
from settings_ui import SettingsUI


class App:
    """
    Application controller — owns all components and manages their lifecycle.
    """

    def __init__(self):
        # Shared audio queue (AudioCapture → Transcriber)
        self._audio_queue: queue.Queue = queue.Queue(maxsize=200)

        # Components (created lazily where needed)
        self._capture: AudioCapture | None = None
        self._transcriber: Transcriber | None = None
        self._translator: Translator | None = None

        # Idle timer: auto-clear overlay after 7s of no speech
        self._idle_timer_id = None
        self._IDLE_TIMEOUT_MS = 7000

        # How long (ms) a translation stays visible before new original text
        # is allowed to clear it.  Gives the reader time to finish the line.
        self._TRANSLATION_HOLD_MS = 3000
        self._last_translation_time: float = 0.0   # monotonic seconds

        # ---- UI (must be created on the main thread) -----------------------
        self._ui = SettingsUI(
            on_start=self._handle_start,
            on_stop=self._handle_stop,
            on_source_change=self._handle_source_change,
            on_target_change=self._handle_target_change,
            on_font_change=self._handle_font_change,
            on_opacity_change=self._handle_opacity_change,
            on_device_change=self._handle_device_change,
        )
        self._overlay: TranslationOverlay = TranslationOverlay(self._ui)

        # Enumerate loopback devices and populate the dropdown
        try:
            devices = list_loopback_devices()
            self._ui.set_audio_devices(devices)
        except Exception:
            pass  # dropdown stays with "Default System Output" only

        # CTk 6.x can withdraw the root when a Toplevel child is created.
        # Force the settings window back to visible after overlay init.
        self._ui.deiconify()
        self._ui.lift()
        self._ui.attributes("-alpha", 1.0)
        self._ui.focus_force()

        # Handle window close
        self._ui.protocol("WM_DELETE_WINDOW", self._on_close)

    # ==================================================================
    # Lifecycle
    # ==================================================================
    def run(self):
        """Start the Tk main loop (blocking)."""
        self._ui.mainloop()

    # ==================================================================
    # Pipeline — Start / Stop
    # ==================================================================
    def _handle_start(self, source_lang: str, target_lang: str):
        """
        Called when the user clicks Start.  Loads the Whisper model
        (downloading from Hugging Face on first use) and spins up the pipeline.
        """
        # Resolve languages
        target_code = TARGET_LANGUAGES.get(target_lang, "en")
        source_code = WHISPER_LANGUAGE_MAP.get(source_lang)  # None = auto-detect

        # Determine the translation source code.
        # If Whisper is set to auto-detect, use "auto" for the translator.
        translator_source = source_code if source_code else "auto"

        self._ui.set_status("⏳ Loading Whisper model…", "#f1c40f")

        # Load model in a background thread to keep the UI responsive
        def _load_and_start():
            try:
                if TRANSCRIBER_ENGINE.lower() == "gemini":
                    transcriber = GeminiTranscriber(
                        audio_queue=self._audio_queue,
                        on_partial=self._on_partial,
                        on_result=self._on_result,
                        on_error=self._on_transcription_error,
                    )
                else:
                    transcriber = Transcriber(
                        audio_queue=self._audio_queue,
                        on_partial=self._on_partial,
                        on_result=self._on_result,
                        on_error=self._on_transcription_error,
                    )
                transcriber.load_model(WHISPER_MODEL_SIZE)
                transcriber.set_language(source_code)

                self._ui.after(
                    0,
                    lambda: self._start_pipeline(
                        transcriber, translator_source, target_code
                    ),
                )
            except Exception as exc:
                self._ui.after(
                    0,
                    lambda: self._ui.set_status(
                        f"⚠ Model load failed: {exc}", "#e74c3c"
                    ),
                )

        threading.Thread(
            target=_load_and_start, daemon=True, name="model-loader"
        ).start()

    def _start_pipeline(
        self,
        transcriber,
        source_code: str,
        target_code: str,
    ):
        """Spin up AudioCapture → Transcriber → Translator → Overlay."""
        # Flush any stale data in the queue
        while not self._audio_queue.empty():
            try:
                self._audio_queue.get_nowait()
            except queue.Empty:
                break

        # Translator (async, callback-driven)
        def _on_translator_error(msg: str) -> None:
            self._ui.after(0, lambda: self._ui.set_status(f"⚠ {msg}", "#e74c3c"))

        self._translator = Translator(
            source_code=source_code,
            target_code=target_code,
            on_translation=self._on_translation_ready,
            on_rate_limit=self._on_rate_limit,
            on_error=_on_translator_error,
        )

        # Transcriber (already loaded)
        self._transcriber = transcriber
        if self._transcriber is not None:
            self._transcriber.start()

        # Audio capture — use the selected device
        device_index = self._ui.selected_device_index
        self._capture = AudioCapture(self._audio_queue, device_index=device_index)
        self._capture.start()

        # Overlay
        self._overlay.clear()
        self._overlay.show()
        self._overlay.set_status("listening", True)

        self._ui.set_running(True)

    def _handle_stop(self):
        """Stop all pipeline components."""
        if self._capture is not None:
            self._capture.stop()
        if self._transcriber is not None:
            self._transcriber.stop()
        if self._translator is not None:
            self._translator.stop()
            self._translator = None

        self._overlay.set_status("stopped", False)
        self._overlay.hide()
        self._ui.set_running(False)
        # Cancel any pending idle timer
        if self._idle_timer_id is not None:
            self._ui.after_cancel(self._idle_timer_id)
            self._idle_timer_id = None

    # ==================================================================
    # Transcription / Translation callbacks
    # ==================================================================
    def _on_partial(self, text: str):
        """Called from the transcriber thread with partial (in-progress) text."""
        def _update():
            self._overlay.set_original(f"🎤 {text}")
            self._reset_idle_timer()
        self._ui.after(0, _update)

    def _on_result(self, text: str):
        """Called from the transcriber thread with finalized text."""
        import time
        def _update_original():
            # Always update the original (transcription) line immediately.
            self._overlay.set_original_no_clear(f"📝 {text}")
            # Only clear the previous translation if the hold period has passed,
            # so the reader has time to finish reading the last subtitle.
            elapsed_ms = (time.monotonic() - self._last_translation_time) * 1000
            if elapsed_ms >= self._TRANSLATION_HOLD_MS:
                self._overlay.clear_translation()
            self._reset_idle_timer()
        self._ui.after(0, _update_original)

        # Feed the Ollama translator and flush immediately so that natural
        # sentence boundaries (end of a Whisper segment) trigger a translation.
        if self._translator is not None:
            self._translator.feed(text)
            self._translator.flush()

    def _on_translation_ready(self, translated: str):
        """Called from the Ollama worker thread when a translation is ready."""
        import time
        def _show():
            self._last_translation_time = time.monotonic()
            self._overlay.set_translation(translated)
            self._reset_idle_timer()
        self._ui.after(0, _show)

    def _on_rate_limit(self, msg: str):
        """Called when Gemini returns HTTP 429 — show a transient overlay warning."""
        def _warn():
            self._overlay.set_translation(f"⏳ {msg}")
        self._ui.after(0, _warn)

    def _on_transcription_error(self, error: str):
        """Called from the transcriber thread when an error occurs."""
        self._ui.after(
            0, lambda: self._ui.set_status(f"⚠ {error}", "#e74c3c")
        )

    # ==================================================================
    # Idle timer — auto-clear overlay when speech stops
    # ==================================================================
    def _reset_idle_timer(self):
        """Cancel any pending idle timer and schedule a new one."""
        if self._idle_timer_id is not None:
            self._ui.after_cancel(self._idle_timer_id)
        self._idle_timer_id = self._ui.after(
            self._IDLE_TIMEOUT_MS, self._on_speech_idle
        )

    def _on_speech_idle(self):
        """Fired when no speech has been detected for IDLE_TIMEOUT_MS."""
        self._idle_timer_id = None
        self._overlay.set_idle()

    # ==================================================================
    # Settings callbacks
    # ==================================================================
    def _handle_source_change(self, lang: str):
        """Source language changed — update the Whisper language hint."""
        new_code = WHISPER_LANGUAGE_MAP.get(lang)
        if self._transcriber is not None and self._transcriber.is_running:
            self._transcriber.set_language(new_code)
            if self._translator:
                translator_source = new_code if new_code else "auto"
                self._translator.set_languages(
                    translator_source,
                    TARGET_LANGUAGES.get(self._ui.target_lang, "en"),
                )
            self._ui.set_status(f"● Switched to {lang}", "#44dd88")

    def _handle_target_change(self, lang: str):
        """Target language changed — update the translator."""
        code = TARGET_LANGUAGES.get(lang, "en")
        if self._translator is not None:
            source_code = WHISPER_LANGUAGE_MAP.get(self._ui.source_lang)
            translator_source = source_code if source_code else "auto"
            self._translator.set_languages(translator_source, code)

    def _handle_font_change(self, size: int):
        self._overlay.set_font_size(size)

    def _handle_opacity_change(self, alpha: float):
        self._overlay.set_opacity(alpha)

    def _handle_device_change(self, name: str, device_index: int | None):
        """
        Audio source changed — restart capture with the new device
        if the pipeline is currently running.
        """
        if self._capture is not None and self._capture.is_running:
            self._capture.stop()
            # Flush stale audio from the old device
            while not self._audio_queue.empty():
                try:
                    self._audio_queue.get_nowait()
                except queue.Empty:
                    break
            self._capture = AudioCapture(
                self._audio_queue, device_index=device_index
            )
            self._capture.start()
            self._ui.set_status(f"● Switched to {name}", "#44dd88")

    # ==================================================================
    # Cleanup
    # ==================================================================
    def _on_close(self):
        """Gracefully shut down everything before exiting."""
        self._handle_stop()
        self._ui.save_settings()
        self._ui.destroy()


# ======================================================================
# Entry point
# ======================================================================
if __name__ == "__main__":
    app = App()
    app.run()
