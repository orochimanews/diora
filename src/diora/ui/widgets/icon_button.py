"""Icon buttons and lightweight tooltips.

Icon-only buttons keep dense rows readable; a tooltip restores discoverability
without adding a visible label.
"""

from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from diora.ui import icons
from diora.ui.theme import Theme


class Tooltip:
    def __init__(self, widget: tk.Misc, text: str, delay: int = 450) -> None:
        self._widget = widget
        self._text = text
        self._delay = delay
        self._after_id: str | None = None
        self._window: tk.Toplevel | None = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<ButtonPress>", self.hide, add="+")

    def _schedule(self, _event: tk.Event | None = None) -> None:
        self.hide()
        try:
            self._after_id = self._widget.after(self._delay, self._show)
        except tk.TclError:
            self._after_id = None

    def _show(self) -> None:
        self._after_id = None
        if self._window is not None:
            return
        try:
            x = self._widget.winfo_rootx() + self._widget.winfo_width() // 2
            y = self._widget.winfo_rooty() - 8
        except tk.TclError:
            return
        window = tk.Toplevel(self._widget)
        window.wm_overrideredirect(True)
        window.attributes("-topmost", True)
        label = tk.Label(
            window,
            text=self._text,
            bg="#26262F",
            fg="#F3F3F7",
            font=("Segoe UI", 10),
            padx=8,
            pady=4,
            bd=0,
        )
        label.pack()
        window.update_idletasks()
        width = window.winfo_reqwidth()
        window.wm_geometry(f"+{max(0, x - width // 2)}+{max(0, y - window.winfo_reqheight())}")
        self._window = window

    def hide(self, _event: tk.Event | None = None) -> None:
        if self._after_id is not None:
            try:
                self._widget.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        if self._window is not None:
            try:
                self._window.destroy()
            except tk.TclError:
                pass
            self._window = None


class IconButton(ctk.CTkButton):
    """Square, text-less button showing one Segoe MDL2 glyph."""

    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        icon_name: str,
        command,
        *,
        size: int = 34,
        icon_size: str | int = "icon",
        variant: str = "ghost",
        tooltip: str | None = None,
        **kwargs,
    ) -> None:
        colors = self._colors(theme, variant)
        super().__init__(
            master,
            text=icons.icon(icon_name),
            font=theme.icon_font(icon_size),
            width=size,
            height=size,
            corner_radius=max(6, size // 5),
            fg_color=colors[0],
            hover_color=colors[1],
            text_color=colors[2],
            border_width=0,
            **kwargs,
        )
        self.icon_name = icon_name
        if tooltip:
            Tooltip(self, tooltip)

    @staticmethod
    def _colors(theme: Theme, variant: str) -> tuple[str, str, str]:
        if variant == "accent":
            return theme.c("accent"), theme.c("accent_hover"), theme.c("on_accent")
        if variant == "danger":
            return "transparent", theme.c("danger"), theme.c("danger")
        if variant == "solid":
            return theme.c("panel_alt"), theme.c("panel_hover"), theme.c("text")
        return "transparent", theme.c("panel_hover"), theme.c("text_muted")

    def set_icon(self, icon_name: str) -> None:
        self.icon_name = icon_name
        self.configure(text=icons.icon(icon_name))

    def set_variant(self, theme: Theme, variant: str) -> None:
        fg, hover, text = self._colors(theme, variant)
        self.configure(fg_color=fg, hover_color=hover, text_color=text)
