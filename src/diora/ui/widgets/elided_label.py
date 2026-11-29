"""A one-line label that ellipsises instead of widening the window.

Long YouTube titles are the main cause of horizontal overflow. This widget uses
``place`` internally, so its requested width never pushes the layout: it always
fits the space it is given and truncates the text with an ellipsis.
"""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from typing import Any

from diora.ui.theme import Theme

_font_cache: dict[tuple, tkfont.Font] = {}


def measure_font(font: tuple) -> tkfont.Font:
    if font not in _font_cache:
        family, size, weight = (list(font) + ["normal"])[:3]
        _font_cache[font] = tkfont.Font(family=family, size=size, weight=weight)
    return _font_cache[font]


class ElidedLabel(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        text: str = "",
        *,
        size: str | int = "body",
        weight: str = "normal",
        color: str | None = None,
        background: str | None = None,
        padding: int = 2,
        **kwargs: Any,
    ) -> None:
        self._theme = theme
        bg = background or theme.c("panel")
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, **kwargs)
        self._label = tk.Label(self, anchor="w", justify="left", bd=0, bg=bg)
        self._label.place(x=0, rely=0.5, anchor="w", relwidth=1)
        self._full_text = ""
        self._applied_text = ""
        self._size_name = size
        self._font = theme.font(size, weight)
        self._color = color or theme.c("text")
        self._padding = padding
        self._font_obj = measure_font(self._font)
        self._label.configure(font=self._font, fg=self._color)
        self.configure(height=self._font_obj.metrics("linespace") + padding * 2)
        self.bind("<Configure>", self._on_configure, add="+")
        self.set_text(text)

    def set_text(self, text: str) -> None:
        self._full_text = " ".join((text or "").split())
        self._redraw()

    def bind_recursive(self, sequence: str, handler, add: str = "+") -> None:
        """Bind on the frame *and* its inner label.

        The label covers the frame, so binding only the frame would miss every
        click or hover that lands on the text itself.
        """
        for widget in (self, self._label):
            widget.bind(sequence, handler, add=add)

    def set_color(self, color: str) -> None:
        self._color = color
        self._label.configure(fg=color)

    def set_background(self, color: str) -> None:
        self.configure(bg=color)
        self._label.configure(bg=color)

    def set_weight(self, weight: str) -> None:
        self._font = self._theme.font(self._size_name, weight)
        self._font_obj = measure_font(self._font)
        self._label.configure(font=self._font)
        self._redraw()

    def _on_configure(self, event: tk.Event) -> None:
        self._redraw(event.width)

    def _redraw(self, available: int | None = None) -> None:
        width = available if available and available > 1 else self.winfo_width()
        if width <= 1:
            width = 200
        limit = max(16, width - 4)
        text = self._full_text
        if self._font_obj.measure(text) > limit:
            ellipsis = "…"
            low, high = 0, len(text)
            while low < high:
                middle = (low + high + 1) // 2
                if self._font_obj.measure(text[:middle] + ellipsis) <= limit:
                    low = middle
                else:
                    high = middle - 1
            text = text[:low].rstrip() + ellipsis
        if text != self._applied_text:
            self._applied_text = text
            self._label.configure(text=text)
