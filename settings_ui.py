"""
settings_ui.py — Modern control panel built with customtkinter.

Lets the user choose source / target languages, adjust overlay appearance,
and start / stop the capture pipeline.
"""

import json
import os

import customtkinter as ctk
from config import (
    WHISPER_LANGUAGE_MAP,
    TARGET_LANGUAGES,
    DEFAULT_SOURCE_LANG,
    DEFAULT_TARGET_LANG,
    DEFAULT_FONT_SIZE,
    DEFAULT_OVERLAY_OPACITY,
)

# Path to the user settings file (next to this script)
_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


class SettingsUI(ctk.CTk):
    """
    The main settings / control-panel window.

    Parameters
    ----------
    on_start : callable(source_lang: str, target_lang: str)
        Called when the user clicks **Start**.
    on_stop : callable()
        Called when the user clicks **Stop**.
    on_source_change : callable(lang: str)
        Called when the source language dropdown changes.
    on_target_change : callable(lang: str)
        Called when the target language dropdown changes.
    on_font_change : callable(size: int)
        Called when the font-size slider moves.
    on_opacity_change : callable(alpha: float)
        Called when the opacity slider moves.
    """

    def __init__(
        self,
        on_start=None,
        on_stop=None,
        on_source_change=None,
        on_target_change=None,
        on_font_change=None,
        on_opacity_change=None,
        on_device_change=None,
    ):
        super().__init__()

        # Callbacks
        self._on_start = on_start
        self._on_stop = on_stop
        self._on_source_change = on_source_change
        self._on_target_change = on_target_change
        self._on_font_change = on_font_change
        self._on_opacity_change = on_opacity_change
        self._on_device_change = on_device_change

        # Audio device list: display_name → device_index
        self._audio_devices: dict[str, int | None] = {}

        # State
        self._is_running = False

        # ---- Window --------------------------------------------------------
        print("[SettingsUI] __init__ starting window setup...")
        self.title("🌐 Real-Time Audio Translator")
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self.resizable(False, False)
        self.configure(fg_color="#1C1C1C")

        # Center on screen with explicit position
        win_w, win_h = 420, 700
        self.update_idletasks()
        scr_w = self.winfo_screenwidth()
        scr_h = self.winfo_screenheight()
        x = max(0, (scr_w - win_w) // 2)
        y = max(0, (scr_h - win_h) // 2)
        geometry_str = f"{win_w}x{win_h}+{x}+{y}"
        self.geometry(geometry_str)
        print(f"[SettingsUI] Screen: {scr_w}x{scr_h}, Window geometry: {geometry_str}")

        # Guarantee the window is fully opaque (not transparent)
        self.attributes("-alpha", 1.0)

        # Force window to absolute foreground
        self.lift()
        self.attributes("-topmost", True)
        self.focus_force()

        # Try win32 API to force foreground (works even if another app has focus)
        try:
            import ctypes
            self.update_idletasks()
            self_hwnd = self.winfo_id()
            ctypes.windll.user32.ShowWindow(self_hwnd, 9)  # SW_RESTORE
            ctypes.windll.user32.SetForegroundWindow(self_hwnd)
            print(f"[SettingsUI] win32 SetForegroundWindow(hwnd={self_hwnd:#x})")
        except Exception as e:
            print(f"[SettingsUI] win32 foreground failed: {e}")

        # Release topmost after 1 second so it doesn't stay pinned
        self.after(1000, lambda: self.attributes("-topmost", False))

        print(f"[SettingsUI] Window should be visible at ({x}, {y})")

        # ---- Layout --------------------------------------------------------
        self._build_ui()

        # ---- Restore saved settings ----------------------------------------
        self._load_settings()

    # ==================================================================
    # UI Construction
    # ==================================================================
    def _build_ui(self):
        # Scrollable container
        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=24, pady=20)

        # Title
        ctk.CTkLabel(
            container,
            text="🌐 Audio Translator",
            font=ctk.CTkFont(family="Segoe UI", size=26, weight="bold"),
            text_color="#FFFAFA",
        ).pack(anchor="w")

        ctk.CTkLabel(
            container,
            text="Real-time speech translation for system audio",
            font=ctk.CTkFont(size=13),
            text_color="#DCDCDC",
        ).pack(anchor="w", pady=(2, 16))

        # Dropdown Menu common parameters (full-width)
        menu_kwargs = {
            "height": 36,
            "font": ctk.CTkFont(size=14),
            "dropdown_font": ctk.CTkFont(size=13),
            "corner_radius": 8,
            "fg_color": "#262626",
            "button_color": "#262626",
            "button_hover_color": "#3A3A3A",
            "text_color": "#FFFAFA",
            "dropdown_fg_color": "#262626",
            "dropdown_hover_color": "#3A3A3A",
            "dropdown_text_color": "#FFFAFA",
        }

        # ---- Audio source ---------------------------------------------------
        self._section(container, "Audio source", show_separator=False)
        self._device_var = ctk.StringVar(value="Default System Output")
        self._device_menu = ctk.CTkOptionMenu(
            container,
            values=["Default System Output"],
            variable=self._device_var,
            command=self._handle_device_change,
            width=370,
            **menu_kwargs,
        )
        self._device_menu.pack(anchor="w", pady=(4, 0))

        # ---- Source & Target language (side-by-side) -------------------------
        self._separator(container)

        lang_row = ctk.CTkFrame(container, fg_color="transparent")
        lang_row.pack(fill="x", pady=(0, 0))
        lang_row.columnconfigure(0, weight=1)
        lang_row.columnconfigure(1, weight=1)

        # Source language (left column)
        src_frame = ctk.CTkFrame(lang_row, fg_color="transparent")
        src_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        ctk.CTkLabel(
            src_frame,
            text="Source language",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#DCDCDC",
        ).pack(anchor="w", pady=(0, 4))

        self._source_var = ctk.StringVar(value=DEFAULT_SOURCE_LANG)
        src_menu = ctk.CTkOptionMenu(
            src_frame,
            values=sorted(WHISPER_LANGUAGE_MAP.keys()),
            variable=self._source_var,
            command=self._handle_source_change,
            width=170,
            **menu_kwargs,
        )
        src_menu.pack(anchor="w", fill="x")

        # Target language (right column)
        tgt_frame = ctk.CTkFrame(lang_row, fg_color="transparent")
        tgt_frame.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        ctk.CTkLabel(
            tgt_frame,
            text="Target language",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#DCDCDC",
        ).pack(anchor="w", pady=(0, 4))

        self._target_var = ctk.StringVar(value=DEFAULT_TARGET_LANG)
        tgt_menu = ctk.CTkOptionMenu(
            tgt_frame,
            values=sorted(TARGET_LANGUAGES.keys()),
            variable=self._target_var,
            command=self._handle_target_change,
            width=170,
            **menu_kwargs,
        )
        tgt_menu.pack(anchor="w", fill="x")

        # ---- Font size slider -----------------------------------------------
        self._section(container, "Overlay font size")

        font_row = ctk.CTkFrame(container, fg_color="transparent")
        font_row.pack(fill="x")
        font_row.columnconfigure(0, weight=1)

        self._font_slider = ctk.CTkSlider(
            font_row,
            from_=12,
            to=40,
            number_of_steps=28,
            width=300,
            button_color="#FF7F24",
            progress_color="#FF7F24",
            button_hover_color="#FF9648",
            command=self._handle_font_change,
        )
        self._font_slider.set(DEFAULT_FONT_SIZE)
        self._font_slider.grid(row=0, column=0, sticky="ew", padx=(0, 12))

        self._font_label = ctk.CTkLabel(
            font_row,
            text=f"{DEFAULT_FONT_SIZE} px",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#FFFAFA",
        )
        self._font_label.grid(row=0, column=1, sticky="e")

        # ---- Opacity slider -------------------------------------------------
        self._section(container, "Overlay opacity")

        opacity_row = ctk.CTkFrame(container, fg_color="transparent")
        opacity_row.pack(fill="x", pady=(0, 16))
        opacity_row.columnconfigure(0, weight=1)

        self._opacity_slider = ctk.CTkSlider(
            opacity_row,
            from_=0.2,  # type: ignore[arg-type]
            to=1.0,  # type: ignore[arg-type]
            number_of_steps=16,
            width=300,
            button_color="#FF7F24",
            progress_color="#FF7F24",
            button_hover_color="#FF9648",
            command=self._handle_opacity_change,
        )
        self._opacity_slider.set(DEFAULT_OVERLAY_OPACITY)
        self._opacity_slider.grid(row=0, column=0, sticky="ew", padx=(0, 12))

        self._opacity_label = ctk.CTkLabel(
            opacity_row,
            text=f"{int(DEFAULT_OVERLAY_OPACITY * 100)}%",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#FFFAFA",
        )
        self._opacity_label.grid(row=0, column=1, sticky="e")

        # ---- Separator before button ----------------------------------------
        self._separator(container)

        # ---- Start / Stop button --------------------------------------------
        self._btn = ctk.CTkButton(
            container,
            text="▶  Start Translating",
            command=self._toggle,
            height=48,
            font=ctk.CTkFont(size=16, weight="bold"),
            corner_radius=24,
            fg_color="#FF7F24",
            hover_color="#FF9648",
            text_color="#1C1C1C",
        )
        self._btn.pack(fill="x", pady=(8, 8))

        # ---- Status ---------------------------------------------------------
        self._status = ctk.CTkLabel(
            container,
            text="● Idle",
            font=ctk.CTkFont(size=13),
            text_color="#666",
        )
        self._status.pack(anchor="w", pady=(4, 0))

        # ---- Progress bar (for model download) ------------------------------
        self._progress = ctk.CTkProgressBar(
            container,
            width=340,
            height=6,
            progress_color="#FF7F24",
        )
        self._progress.set(0)
        self._progress.pack(anchor="w", pady=(8, 0))
        self._progress.pack_forget()  # hidden by default

        self._progress_label = ctk.CTkLabel(
            container, text="", font=ctk.CTkFont(size=11), text_color="#DCDCDC"
        )
        self._progress_label.pack(anchor="w")
        self._progress_label.pack_forget()

    # ==================================================================
    # Helpers
    # ==================================================================
    def _separator(self, parent):
        """Draw a 1px horizontal line."""
        ctk.CTkFrame(
            parent, height=1, fg_color="#3A3A3A"
        ).pack(fill="x", pady=(12, 12))

    def _section(self, parent, title: str, show_separator=True):
        if show_separator:
            self._separator(parent)
        ctk.CTkLabel(
            parent,
            text=title,
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#DCDCDC",
        ).pack(anchor="w", pady=(0, 4))

    # ==================================================================
    # Handlers
    # ==================================================================
    def _toggle(self):
        if self._is_running:
            self._stop()
        else:
            self._start()

    def _start(self):
        if self._on_start:
            self._on_start(self._source_var.get(), self._target_var.get())

    def _handle_device_change(self, value):
        self._save_settings()
        if self._on_device_change:
            device_index = self._audio_devices.get(value)
            self._on_device_change(value, device_index)

    def _stop(self):
        if self._on_stop:
            self._on_stop()

    def _handle_source_change(self, value):
        self._save_settings()
        if self._on_source_change:
            self._on_source_change(value)

    def _handle_target_change(self, value):
        self._save_settings()
        if self._on_target_change:
            self._on_target_change(value)

    def _handle_font_change(self, value):
        size = int(value)
        self._font_label.configure(text=f"{size} px")
        self._save_settings()
        if self._on_font_change:
            self._on_font_change(size)

    def _handle_opacity_change(self, value):
        self._opacity_label.configure(text=f"{int(value * 100)}%")
        self._save_settings()
        if self._on_opacity_change:
            self._on_opacity_change(float(value))

    # ==================================================================
    # Public API — called by main.py to reflect state
    # ==================================================================
    def set_running(self, running: bool):
        self._is_running = running
        if running:
            self._btn.configure(
                text="■  Stop",
                fg_color="#FF7F24",
                hover_color="#FF9648",
                text_color="#1C1C1C",
            )
            self._status.configure(text="● Listening…", text_color="#44dd88")
        else:
            self._btn.configure(
                text="▶  Start Translating",
                fg_color="#FF7F24",
                hover_color="#FF9648",
                text_color="#1C1C1C",
            )
            self._status.configure(text="● Idle", text_color="#666")

    def set_status(self, text: str, color: str = "#888"):
        self._status.configure(text=text, text_color=color)

    def show_progress(self, percent: int, label: str):
        """Show or update the download progress bar."""
        if not self._progress.winfo_ismapped():
            self._progress.pack(anchor="w", pady=(8, 0))
            self._progress_label.pack(anchor="w")
        self._progress.set(percent / 100)
        self._progress_label.configure(text=label)

    def hide_progress(self):
        """Hide the download progress bar."""
        self._progress.pack_forget()
        self._progress_label.pack_forget()

    @property
    def source_lang(self) -> str:
        return self._source_var.get()

    @property
    def target_lang(self) -> str:
        return self._target_var.get()

    @property
    def selected_device_index(self) -> int | None:
        """Return the PyAudio device index for the selected audio source."""
        return self._audio_devices.get(self._device_var.get())

    def set_audio_devices(self, devices: list[dict]):
        """
        Populate the Audio Source dropdown.

        Parameters
        ----------
        devices : list[dict]
            Each dict has keys: ``name`` (str), ``index`` (int),
            ``is_default`` (bool).
        """
        self._audio_devices = {"Default System Output": None}
        names = ["Default System Output"]
        for dev in devices:
            label = f"{'★ ' if dev['is_default'] else ''}{dev['name']}"
            self._audio_devices[label] = dev["index"]
            names.append(label)

        self._device_menu.configure(values=names)

        # Prefer the previously saved device if it's still available
        saved = getattr(self, "_saved_device_name", None)
        if saved and saved in self._audio_devices:
            self._device_var.set(saved)
        else:
            # Auto-select the default device if one is flagged
            for dev in devices:
                if dev["is_default"]:
                    label = f"★ {dev['name']}"
                    self._device_var.set(label)
                    break

    # ==================================================================
    # Settings Persistence
    # ==================================================================
    def _save_settings(self):
        """Persist current UI state to config.json."""
        data = {
            "source_language": self._source_var.get(),
            "target_language": self._target_var.get(),
            "audio_device": self._device_var.get(),
            "font_size": int(self._font_slider.get()),
            "overlay_opacity": round(float(self._opacity_slider.get()), 2),
        }
        try:
            with open(_CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as exc:
            print(f"[SettingsUI] Failed to save settings: {exc}")

    def save_settings(self):
        """Public wrapper — called by App before closing."""
        self._save_settings()

    def _load_settings(self):
        """Restore UI state from config.json (if it exists)."""
        if not os.path.isfile(_CONFIG_PATH):
            return
        try:
            with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as exc:
            print(f"[SettingsUI] Failed to load settings: {exc}")
            return

        # Source language
        src = data.get("source_language")
        if src and src in WHISPER_LANGUAGE_MAP:
            self._source_var.set(src)

        # Target language
        tgt = data.get("target_language")
        if tgt and tgt in dict(TARGET_LANGUAGES):
            self._target_var.set(tgt)

        # Font size
        font_size = data.get("font_size")
        if font_size is not None:
            font_size = max(12, min(40, int(font_size)))
            self._font_slider.set(font_size)
            self._font_label.configure(text=f"{font_size} px")

        # Overlay opacity
        opacity = data.get("overlay_opacity")
        if opacity is not None:
            opacity = max(0.2, min(1.0, float(opacity)))
            self._opacity_slider.set(opacity)
            self._opacity_label.configure(text=f"{int(opacity * 100)}%")

        # Audio device — restored later once devices are populated
        self._saved_device_name = data.get("audio_device")

        print(f"[SettingsUI] Loaded settings from {_CONFIG_PATH}")
