"""Ephemeral toast notifications (success, error, information)."""

from __future__ import annotations

import tkinter as tk

from diora.ui.theme import Theme

STYLES = {
    "error": ("#B3433A", "#FFFFFF"),
    "success": ("#1F7A4D", "#FFFFFF"),
    "info": ("#2B2B36", "#F3F3F7"),
}

MAX_VISIBLE = 3
DEFAULT_MS = {"error": 6000, "success": 3500, "info": 4000}


class ToastManager:
    def __init__(self, root: tk.Misc, theme: Theme, bottom_offset: int = 96) -> None:
        self._root = root
        self._theme = theme
        self._toasts: list[tuple[tk.Frame, str]] = []
        self._container = tk.Frame(root, bg=theme.c("bg"), bd=0, highlightthickness=0)
        self._container.place(relx=1.0, rely=1.0, x=-18, y=-bottom_offset, anchor="se")

    def show(self, message: str, kind: str = "info", duration: int | None = None) -> None:
        background, foreground = STYLES.get(kind, STYLES["info"])
        frame = tk.Frame(self._container, bg=background, bd=0, highlightthickness=0, padx=14, pady=10)
        label = tk.Label(
            frame,
            text=message,
            bg=background,
            fg=foreground,
            font=self._theme.font("body"),
            wraplength=330,
            justify="left",
            anchor="w",
        )
        label.pack(side="left", fill="x", expand=True)
        close = tk.Label(
            frame,
            text="\uE711",
            font=self._theme.icon_font("small"),
            bg=background,
            fg=foreground,
            cursor="hand2",
            padx=6,
        )
        close.pack(side="right", anchor="n")
        close.bind("<Button-1>", lambda _e: self._dismiss(frame))

        frame.pack(fill="x", pady=(6, 0))
        self._toasts.append((frame, ""))
        self._toasts[-1] = (frame, self._root.after(duration or DEFAULT_MS.get(kind, 4000), lambda: self._dismiss(frame)))

        while len(self._toasts) > MAX_VISIBLE:
            oldest, after_id = self._toasts.pop(0)
            self._cancel(after_id)
            self._destroy(oldest)

    def _dismiss(self, frame: tk.Frame) -> None:
        for index, (candidate, after_id) in enumerate(self._toasts):
            if candidate is frame:
                self._cancel(after_id)
                self._toasts.pop(index)
                break
        self._destroy(frame)

    def _cancel(self, after_id: str) -> None:
        if not after_id:
            return
        try:
            self._root.after_cancel(after_id)
        except tk.TclError:
            pass

    @staticmethod
    def _destroy(frame: tk.Frame) -> None:
        try:
            frame.destroy()
        except tk.TclError:
            pass

    def destroy(self) -> None:
        for _frame, after_id in self._toasts:
            self._cancel(after_id)
        self._toasts.clear()
        try:
            self._container.destroy()
        except tk.TclError:
            pass
