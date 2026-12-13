"""
translator.py — Translates text using a local Ollama model.

Key design decisions
--------------------
* **Buffering**: Transcribed text is accumulated in a buffer and sent in a
  single batched request after OLLAMA_BUFFER_SECONDS have elapsed and a
  result has been committed.  Since Ollama runs locally there are no API
  rate limits, so the buffer can be kept short (1-2 s).

* **VAD-aware flushing**: `flush()` can be called externally (e.g. when the
  VAD detects a natural pause) to force an immediate translation of whatever
  is in the buffer.

* **Error resilience**: If Ollama is not running, the error is caught and
  surfaced via `on_error` — the app never crashes.

* **Thread-safety**: A single background worker thread drains a queue; all
  public methods are safe to call from any thread.
"""

import queue
import threading
import time
from typing import Callable, Optional

import ollama

from config import (
    OLLAMA_MODEL,
    OLLAMA_HOST,
    OLLAMA_BUFFER_SECONDS,
    TARGET_LANGUAGES,
)


class OllamaTranslator:
    """
    Ollama-backed translator with text buffering.

    Parameters
    ----------
    target_lang_display : str
        The human-readable target language name (e.g. ``"Vietnamese"``).
        Injected verbatim into the system prompt.
    on_translation : callable(text: str) | None
        Fired on the worker thread when a translated string is ready.
    on_rate_limit : callable(msg: str) | None
        Kept for API compatibility — not used with Ollama.
    on_error : callable(msg: str) | None
        Fired for any connection or model error.
    """

    def __init__(
        self,
        target_lang_display: str = "Vietnamese",
        on_translation: Optional[Callable[[str], None]] = None,
        on_rate_limit: Optional[Callable[[str], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ):
        self._target_lang = target_lang_display
        self._on_translation = on_translation
        self._on_rate_limit = on_rate_limit   # kept for interface compat
        self._on_error = on_error

        # Internal text buffer accumulates finalised Whisper segments.
        self._buffer: list[str] = []
        self._buffer_lock = threading.Lock()
        self._last_translate_time: float = 0.0

        # Signal queue: put True to trigger an immediate (flush) translation.
        self._flush_signal: queue.Queue = queue.Queue()

        # Ollama client pointing at the local server.
        self._client = ollama.Client(host=OLLAMA_HOST)

        # Start the background worker thread.
        self._running = True
        self._worker = threading.Thread(
            target=self._worker_loop, daemon=True, name="ollama-translator"
        )
        self._worker.start()
        print(f"[Translator] ✅ Ollama translator started (model={OLLAMA_MODEL}, host={OLLAMA_HOST})")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_target_language(self, target_lang_display: str) -> None:
        """Change the target language at runtime (thread-safe)."""
        with self._buffer_lock:
            self._target_lang = target_lang_display

    def feed(self, text: str) -> None:
        """
        Append a finalised Whisper segment to the translation buffer.

        The text will be translated once OLLAMA_BUFFER_SECONDS have elapsed.
        Call :meth:`flush` to force an immediate translation.
        """
        text = text.strip()
        if not text:
            return
        with self._buffer_lock:
            self._buffer.append(text)

    def flush(self) -> None:
        """
        Immediately translate whatever is in the buffer (VAD / pause trigger).

        Safe to call from any thread.  If the buffer is empty this is a no-op.
        """
        self._flush_signal.put(True)

    def stop(self) -> None:
        """Stop the background worker thread."""
        self._running = False
        self._flush_signal.put(False)   # wake the worker so it can exit
        self._worker.join(timeout=5)

    # ------------------------------------------------------------------
    # Internal worker
    # ------------------------------------------------------------------

    def _worker_loop(self) -> None:
        """Background thread that watches the buffer and sends translation requests."""
        while self._running:
            try:
                signal = self._flush_signal.get(timeout=OLLAMA_BUFFER_SECONDS)
                if signal is False:
                    break   # stop() sentinel
                self._try_translate()
            except queue.Empty:
                self._try_translate()

    def _try_translate(self) -> None:
        """Drain the buffer and call Ollama if there is anything to send."""
        with self._buffer_lock:
            if not self._buffer:
                return
            combined = " ".join(self._buffer)
            target_lang = self._target_lang
            self._buffer.clear()

        self._call_ollama(combined, target_lang)
        self._last_translate_time = time.monotonic()

    def _build_prompt(self, text: str, target_lang: str) -> str:
        return (
            f"You are a professional translator. "
            f"Translate the following text strictly into {target_lang}. "
            f"Do not provide any explanations, notes, or original text. "
            f"ONLY output the final translated text in {target_lang}. "
            f"Text to translate: {text}"
        )

    def _call_ollama(self, text: str, target_lang: str) -> None:
        """
        Send the buffered text to Ollama and fire the appropriate callback.

        Handles:
        * Connection errors (Ollama not running).
        * Any other unexpected exceptions.
        """
        prompt = self._build_prompt(text, target_lang)
        print(f"[Translator] → Sending to Ollama ({target_lang}): {repr(text)}")

        try:
            response = self._client.generate(
                model=OLLAMA_MODEL,
                prompt=prompt,
            )
            translated = (response.response or "").strip()
            print(f"[Translator] ← Received from Ollama: {repr(translated)}")

            if translated and self._on_translation:
                self._on_translation(translated)
            elif not translated:
                print("[Translator] ⚠ Ollama returned an empty response.")

        except ollama.ResponseError as exc:
            print(f"[Translator] ✗ Ollama ResponseError: {exc}")
            msg = (
                f"Ollama error: {exc}. "
                f"Make sure the model is pulled: ollama pull {OLLAMA_MODEL}"
            )
            if self._on_error:
                self._on_error(msg)

        except Exception as exc:
            print(f"[Translator] ✗ Exception: {type(exc).__name__}: {exc}")
            is_connection = "connect" in str(exc).lower() or "connection" in str(exc).lower()
            if is_connection:
                msg = "Cannot connect to Ollama. Is it running? (ollama serve)"
            else:
                msg = f"Translator error: {exc}"
            if self._on_error:
                self._on_error(msg)


# ---------------------------------------------------------------------------
# Backwards-compatibility shim
# ---------------------------------------------------------------------------
# main.py imports `Translator` — this alias keeps that working unchanged.
# ---------------------------------------------------------------------------

class Translator:
    """
    Thin wrapper around :class:`OllamaTranslator` that preserves the original
    ``Translator`` interface used in ``main.py``.

    Parameters
    ----------
    source_code : str
        Kept for API compatibility (Ollama auto-detects source language).
    target_code : str
        ISO 639-1 code for the target language.
    on_translation : callable(text: str) | None
        Fired when a translation result is ready.
    on_rate_limit : callable(msg: str) | None
        Kept for API compatibility — not used with Ollama.
    on_error : callable(msg: str) | None
        Fired on connection or model errors.
    """

    # Reverse map: ISO code -> display name (built once from TARGET_LANGUAGES)
    _CODE_TO_NAME: dict[str, str] = {v: k for k, v in TARGET_LANGUAGES.items()}

    def __init__(
        self,
        source_code: str = "auto",
        target_code: str = "vi",
        on_translation: Optional[Callable[[str], None]] = None,
        on_rate_limit: Optional[Callable[[str], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ):
        self._target_code = target_code
        target_display = self._CODE_TO_NAME.get(target_code, target_code)
        self._ollama = OllamaTranslator(
            target_lang_display=target_display,
            on_translation=on_translation,
            on_rate_limit=on_rate_limit,
            on_error=on_error,
        )

    # ------------------------------------------------------------------

    def set_languages(self, source_code: str, target_code: str) -> None:
        """
        Update source / target languages at runtime.

        ``source_code`` is accepted for API compatibility but ignored —
        Ollama detects the source language automatically from the text.
        """
        self._target_code = target_code
        target_display = self._CODE_TO_NAME.get(target_code, target_code)
        self._ollama.set_target_language(target_display)

    def feed(self, text: str) -> None:
        """Append transcribed text to the translation buffer."""
        self._ollama.feed(text)

    def flush(self) -> None:
        """Force an immediate translation of the current buffer (VAD pause)."""
        self._ollama.flush()

    def stop(self) -> None:
        """Shut down the background worker thread."""
        self._ollama.stop()
