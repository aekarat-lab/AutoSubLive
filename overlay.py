"""
overlay.py — Floating, transparent, always-on-top, draggable overlay that
displays translated subtitles over any desktop content.

Text is rendered with a black outline/stroke for readability on bright
backgrounds.
"""

import tkinter as tk
import textwrap
from config import (
    DEFAULT_FONT_SIZE,
    DEFAULT_OVERLAY_OPACITY,
    OVERLAY_MAX_WIDTH,
    OVERLAY_MIN_WIDTH,
)


class _OutlinedText(tk.Canvas):
    """
    Canvas-based text widget that draws text with a black outline/stroke.

    This gives subtitle-style readability on any background — the outline
    ensures contrast even when the overlay sits on bright content.
    """

    def __init__(
        self,
        parent,
        fill: str,
        font: tuple,
        bg: str,
        outline_color: str = "#000000",
        outline_width: int = 1,
        wraplength: int = 660,
        **kw,
    ):
        super().__init__(parent, bg=bg, highlightthickness=0, bd=0, **kw)
        self._fill = fill
        self._outline_color = outline_color
        self._ow = outline_width
        self._wraplength = wraplength
        self._font = font
        self._bg = bg
        self._text = ""

    # ---- Public API -------------------------------------------------------
    def set_text(self, text: str):
        """Update the displayed text and redraw."""
        self._text = text
        self._redraw()

    def set_font(self, font: tuple):
        """Update the font and redraw."""
        self._font = font
        self._redraw()

    def get_text(self) -> str:
        return self._text

    # ---- Internal ---------------------------------------------------------
    def _redraw(self):
        self.delete("all")
        if not self._text:
            self.configure(height=1, width=1)
            return

        ow = self._ow
        pad = ow + 4  # padding from canvas edge

        # Draw outline at 8 compass offsets
        for dx, dy in [
            (-ow, 0), (ow, 0), (0, -ow), (0, ow),
            (-ow, -ow), (ow, -ow), (-ow, ow), (ow, ow),
        ]:
            self.create_text(
                pad + dx, pad + dy,
                text=self._text,
                fill=self._outline_color,
                font=self._font,
                anchor="nw",
                width=self._wraplength,
            )

        # Draw main text on top
        self.create_text(
            pad, pad,
            text=self._text,
            fill=self._fill,
            font=self._font,
            anchor="nw",
            width=self._wraplength,
        )

        # Auto-size canvas to fit text
        self.update_idletasks()
        bbox = self.bbox("all")
        if bbox:
            self.configure(width=bbox[2] + pad, height=bbox[3] + pad)


class TranslationOverlay:
    """
    A borderless, semi-transparent, always-on-top window that shows the
    original transcription and its translation.  The entire window is
    draggable via mouse.

    Text is drawn with a black outline for readability on any background.

    The overlay is created as a Toplevel of an existing Tk root so it can
    coexist with the settings panel.
    """

    # Colour scheme — dark glass look
    BG_COLOR = "#1a1a2e"
    ORIGINAL_COLOR = "#8888aa"
    TRANSLATION_COLOR = "#e0e0ff"
    ACCENT_COLOR = "#6c63ff"

    def __init__(self, root: tk.Tk):
        self._root = root
        self._font_size = DEFAULT_FONT_SIZE
        self._opacity = DEFAULT_OVERLAY_OPACITY

        # ---- Window setup --------------------------------------------------
        self._win = tk.Toplevel(root)
        self._win.overrideredirect(True)          # no title bar / border
        self._win.attributes("-topmost", True)    # always on top
        self._win.attributes("-alpha", self._opacity)
        self._win.configure(bg=self.BG_COLOR)

        # Start at bottom-centre of the screen
        screen_w = self._win.winfo_screenwidth()
        screen_h = self._win.winfo_screenheight()
        start_x = (screen_w - OVERLAY_MIN_WIDTH) // 2
        start_y = screen_h - 220
        self._win.geometry(f"{OVERLAY_MIN_WIDTH}x120+{start_x}+{start_y}")

        # ---- Widgets -------------------------------------------------------
        self._container = tk.Frame(self._win, bg=self.BG_COLOR, padx=16, pady=10)
        self._container.pack(fill=tk.BOTH, expand=True)

        # Accent bar at the top
        self._accent = tk.Frame(self._container, bg=self.ACCENT_COLOR, height=3)
        self._accent.pack(fill=tk.X, pady=(0, 8))

        # Original text (smaller, dimmed, thin outline)
        self._original_text = _OutlinedText(
            self._container,
            fill=self.ORIGINAL_COLOR,
            font=("Segoe UI", max(self._font_size - 4, 10)),
            bg=self.BG_COLOR,
            outline_width=1,
            wraplength=OVERLAY_MAX_WIDTH - 50,
        )
        self._original_text.pack(fill=tk.X, anchor="w")

        # Translated text (larger, bright, thicker outline)
        self._translation_text = _OutlinedText(
            self._container,
            fill=self.TRANSLATION_COLOR,
            font=("Segoe UI Semibold", self._font_size),
            bg=self.BG_COLOR,
            outline_width=2,
            wraplength=OVERLAY_MAX_WIDTH - 50,
        )
        self._translation_text.set_text("⏳ Waiting for audio…")
        self._translation_text.pack(fill=tk.X, anchor="w", pady=(2, 0))

        # Status dot
        self._status_frame = tk.Frame(self._container, bg=self.BG_COLOR)
        self._status_frame.pack(fill=tk.X, pady=(6, 0))
        self._dot = tk.Canvas(
            self._status_frame, width=8, height=8,
            bg=self.BG_COLOR, highlightthickness=0,
        )
        self._dot.create_oval(1, 1, 7, 7, fill="#555", outline="", tags="dot")
        self._dot.pack(side=tk.LEFT)
        self._status_label = tk.Label(
            self._status_frame, text="idle", fg="#555",
            bg=self.BG_COLOR, font=("Segoe UI", 9),
        )
        self._status_label.pack(side=tk.LEFT, padx=(4, 0))

        # ---- Dragging ------------------------------------------------------
        self._drag_data = {"x": 0, "y": 0}
        for widget in (
            self._win,
            self._container,
            self._accent,
            self._original_text,
            self._translation_text,
            self._status_frame,
            self._dot,
            self._status_label,
        ):
            widget.bind("<Button-1>", self._on_press)
            widget.bind("<B1-Motion>", self._on_drag)

        # ---- Right-click menu -----------------------------------------------
        self._menu = tk.Menu(self._win, tearoff=0, bg="#2a2a3e", fg="#ccc",
                             activebackground=self.ACCENT_COLOR,
                             activeforeground="#fff", font=("Segoe UI", 10))
        self._menu.add_command(label="Reset position", command=self._reset_position)
        self._menu.add_separator()
        self._menu.add_command(label="Close overlay", command=self.hide)
        for widget in (
            self._win, self._container, self._original_text,
            self._translation_text,
        ):
            widget.bind("<Button-3>", self._show_menu)

        # Initially hidden
        self._win.withdraw()
        self._visible = False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def show(self):
        """Make the overlay visible."""
        self._win.deiconify()
        self._visible = True

    def hide(self):
        """Hide the overlay."""
        self._win.withdraw()
        self._visible = False

    @property
    def visible(self) -> bool:
        return self._visible

    def set_original(self, text: str):
        """
        Update the original-transcription line AND immediately clear translation.
        Use set_original_no_clear() if you want the translation to linger.
        """
        self._original_text.set_text(text or "")
        self._translation_text.set_text("")
        self._set_status_dot("listening…", True)
        self._auto_resize()

    def set_original_no_clear(self, text: str):
        """
        Update the original-transcription line WITHOUT clearing the translation.

        Use this when you want the previous translation to remain visible
        (held on screen) while the next translation is being generated.
        """
        self._original_text.set_text(text or "")
        self._set_status_dot("listening…", True)
        self._auto_resize()

    def clear_translation(self):
        """Clear only the translation line (e.g. after the hold period expires)."""
        self._translation_text.set_text("")
        self._auto_resize()

    def set_translation(self, text: str):
        """Update the translated-text line (keeps original text visible)."""
        self._translation_text.set_text(text or "")
        self._set_status_dot("listening…", True)
        self._auto_resize()

    def set_status(self, status: str, active: bool = False):
        """
        High-level state update — atomically updates ALL overlay areas
        to prevent text from overlapping between states.
        """
        if status == "listening" and active:
            # Pipeline just started: show waiting state
            self._original_text.set_text("")
            self._translation_text.set_text("⏳ Waiting for audio…")
            self._set_status_dot("listening…", True)
        elif status == "stopped":
            self._original_text.set_text("")
            self._translation_text.set_text("")
            self._set_status_dot("stopped", False)
        else:
            self._set_status_dot(status, active)
        self._auto_resize()

    def _set_status_dot(self, status: str, active: bool):
        """Update only the small status dot + label (internal helper)."""
        color = "#44dd88" if active else "#555"
        self._dot.itemconfig("dot", fill=color)
        self._status_label.config(text=status, fg=color)

    def set_font_size(self, size: int):
        """Change font size for both text canvases."""
        self._font_size = size
        self._original_text.set_font(("Segoe UI", max(size - 4, 10)))
        self._translation_text.set_font(("Segoe UI Semibold", size))
        self._auto_resize()

    def set_opacity(self, alpha: float):
        """Change window transparency (0.0 – 1.0)."""
        self._opacity = max(0.2, min(1.0, alpha))
        self._win.attributes("-alpha", self._opacity)

    def clear(self):
        """Reset displayed text to defaults."""
        self._original_text.set_text("")
        self._translation_text.set_text("")
        self._set_status_dot("idle", False)
        self._auto_resize()

    def set_idle(self):
        """
        Clear text when no speech is detected for a while.
        Keeps the overlay visible with an empty/idle state.
        """
        self._original_text.set_text("")
        self._translation_text.set_text("")
        self._set_status_dot("idle — waiting for speech", False)
        self._auto_resize()

    # ------------------------------------------------------------------
    # Dragging
    # ------------------------------------------------------------------
    def _on_press(self, event):
        self._drag_data["x"] = event.x_root - self._win.winfo_x()
        self._drag_data["y"] = event.y_root - self._win.winfo_y()

    def _on_drag(self, event):
        x = event.x_root - self._drag_data["x"]
        y = event.y_root - self._drag_data["y"]
        self._win.geometry(f"+{x}+{y}")

    # ------------------------------------------------------------------
    # Context menu
    # ------------------------------------------------------------------
    def _show_menu(self, event):
        try:
            self._menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._menu.grab_release()

    def _reset_position(self):
        sw = self._win.winfo_screenwidth()
        sh = self._win.winfo_screenheight()
        x = (sw - self._win.winfo_width()) // 2
        y = sh - 220
        self._win.geometry(f"+{x}+{y}")

    # ------------------------------------------------------------------
    # Auto-resize
    # ------------------------------------------------------------------
    def _auto_resize(self):
        """Resize window width/height to fit current text content."""
        self._win.update_idletasks()
        req_w = max(
            self._original_text.winfo_reqwidth(),
            self._translation_text.winfo_reqwidth(),
        ) + 40  # padding
        req_h = (
            self._accent.winfo_reqheight()
            + self._original_text.winfo_reqheight()
            + self._translation_text.winfo_reqheight()
            + self._status_frame.winfo_reqheight()
            + 40  # margins
        )
        w = max(OVERLAY_MIN_WIDTH, min(req_w, OVERLAY_MAX_WIDTH))
        h = max(80, req_h)
        x = self._win.winfo_x()
        y = self._win.winfo_y()
        self._win.geometry(f"{w}x{h}+{x}+{y}")
