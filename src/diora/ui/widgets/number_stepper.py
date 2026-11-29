"""A number input with big, easy-to-click plus/minus buttons."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from diora.ui import icons
from diora.ui.theme import Theme


class NumberStepper(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        value: int,
        *,
        minimum: int = 0,
        maximum: int = 100,
        step: int = 1,
        suffix: str = "",
        command: Callable[[int], None] | None = None,
    ) -> None:
        super().__init__(master, bg=theme.c("panel"), bd=0, highlightthickness=0)
        self.theme = theme
        self._minimum = minimum
        self._maximum = maximum
        self._step = step
        self._suffix = suffix
        self._command = command
        self._value = self._clamp(value)

        self._minus = self._make_button("minus", -1)
        self._minus.pack(side="left")
        self._label = tk.Label(
            self,
            text=self._text(),
            width=7,
            font=theme.font("body", "bold"),
            bg=theme.c("panel_alt"),
            fg=theme.c("text"),
            pady=6,
        )
        self._label.pack(side="left", padx=2)
        self._plus = self._make_button("plus", 1)
        self._plus.pack(side="left")

    def _make_button(self, icon_name: str, direction: int) -> tk.Label:
        label = tk.Label(
            self,
            text=icons.icon(icon_name),
            font=self.theme.icon_font("icon"),
            bg=self.theme.c("panel_alt"),
            fg=self.theme.c("text"),
            width=2,
            pady=4,
            cursor="hand2",
        )
        label.bind("<Button-1>", lambda _e: self._bump(direction))
        label.bind("<Enter>", lambda _e: label.configure(bg=self.theme.c("panel_hover")))
        label.bind("<Leave>", lambda _e: label.configure(bg=self.theme.c("panel_alt")))
        return label

    def _bump(self, direction: int) -> None:
        self.set(self._value + direction * self._step)

    def _clamp(self, value: int) -> int:
        return max(self._minimum, min(self._maximum, int(value)))

    def _text(self) -> str:
        return f"{self._value}{self._suffix}"

    def get(self) -> int:
        return self._value

    def set(self, value: int) -> None:
        value = self._clamp(value)
        if value == self._value:
            return
        self._value = value
        self._label.configure(text=self._text())
        if self._command:
            self._command(value)
