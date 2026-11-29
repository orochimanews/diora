"""A themed scroll area whose scrollbar only appears when it is needed.

CTkScrollableFrame always draws a scrollbar, which looks wrong on a short list.
This widget is a plain Canvas + inner frame, with a CTk scrollbar shown and
hidden automatically. It also keeps mouse-wheel handling local: the wheel is
bound only while the pointer is over the area.
"""

from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from diora.ui.theme import Theme


class ScrollFrame(tk.Frame):
    def __init__(self, master: tk.Misc, theme: Theme, *, background: str | None = None) -> None:
        bg = background or theme.c("bg")
        super().__init__(master, bg=bg, bd=0, highlightthickness=0)
        self.theme = theme
        self._bar_visible = False

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.canvas = tk.Canvas(self, bg=bg, bd=0, highlightthickness=0, takefocus=False)
        self.canvas.grid(row=0, column=0, sticky="nsew")

        self.body = tk.Frame(self.canvas, bg=bg, bd=0, highlightthickness=0)
        self._window = self.canvas.create_window((0, 0), window=self.body, anchor="nw")

        self._bar = ctk.CTkScrollbar(
            self,
            orientation="vertical",
            command=self.canvas.yview,
            width=12,
            fg_color=bg,
            button_color=theme.c("border"),
            button_hover_color=theme.c("panel_hover"),
        )
        self._bar.grid(row=0, column=1, sticky="ns")
        self._bar.grid_remove()

        self.canvas.configure(yscrollcommand=self._on_scroll)
        self.body.bind("<Configure>", self._on_body_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.bind("<Enter>", self._bind_wheel)
        self.bind("<Leave>", self._unbind_wheel)

    # ------------------------------------------------------------- geometry
    def _on_body_configure(self, _event: tk.Event) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event: tk.Event) -> None:
        # The inner frame always matches the visible width: no horizontal bar.
        self.canvas.itemconfigure(self._window, width=event.width)

    def _on_scroll(self, first: str, last: str) -> None:
        first_value, last_value = float(first), float(last)
        needed = first_value > 0.001 or last_value < 0.999
        if needed and not self._bar_visible:
            self._bar_visible = True
            self._bar.grid()
        elif not needed and self._bar_visible:
            self._bar_visible = False
            self._bar.grid_remove()
        self._bar.set(first_value, last_value)

    # ---------------------------------------------------------------- wheel
    def _bind_wheel(self, _event: tk.Event) -> None:
        self.canvas.bind_all("<MouseWheel>", self._on_wheel)

    def _unbind_wheel(self, event: tk.Event) -> None:
        # Tk fires <Leave> when the pointer moves onto a child (a row), so the
        # binding must only be removed when the pointer really left the area.
        try:
            widget = event.widget
            x, y = widget.winfo_pointerxy()
            under = widget.winfo_containing(x, y)
        except tk.TclError:
            under = None
        if under is not None and (under is self or str(under).startswith(str(self))):
            return
        self.canvas.unbind_all("<MouseWheel>")

    def _on_wheel(self, event: tk.Event) -> None:
        if not self._bar_visible:
            return
        steps = -1 if event.delta > 0 else 1
        self.canvas.yview_scroll(steps * 3, "units")

    # --------------------------------------------------------------- helpers
    def scroll_to_top(self) -> None:
        self.canvas.yview_moveto(0.0)

    def clear(self) -> None:
        for child in self.body.winfo_children():
            child.destroy()
