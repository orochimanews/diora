"""Sticky top navigation bar.

Three tabs plus a settings icon. Labels collapse to icons on narrow windows so
the bar never wraps or pushes the page sideways (the "hamburger" behaviour,
without a drawer to open: there are only three destinations).
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from diora.ui import icons
from diora.ui.theme import Theme
from diora.ui.widgets.icon_button import IconButton, Tooltip

NAV_HEIGHT = 54


class TabButton(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        *,
        key: str,
        label: str,
        icon_name: str,
        command: Callable[[str], None],
    ) -> None:
        self.theme = theme
        self.key = key
        self._command = command
        self._active = False
        self._hover = False
        super().__init__(master, bg=theme.c("bg"), bd=0, highlightthickness=0, cursor="hand2")
        self._icon = tk.Label(
            self,
            text=icons.icon(icon_name),
            font=theme.icon_font("icon"),
            bg=theme.c("bg"),
            fg=theme.c("text_muted"),
            padx=8,
        )
        self._icon.pack(side="left", pady=6)
        self._label = tk.Label(
            self,
            text=label,
            font=theme.font("nav", "bold"),
            bg=theme.c("bg"),
            fg=theme.c("text_muted"),
        )
        self._label.pack(side="left", pady=6, padx=(0, 10))

        self._bind_all(self)
        Tooltip(self, f"{label} ({shortcut_hint(key)})")

    def _bind_all(self, widget: tk.Misc) -> None:
        widget.bind("<Button-1>", self._click, add="+")
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")

    def _click(self, _event: tk.Event) -> None:
        self._command(self.key)

    def _enter(self, _event: tk.Event) -> None:
        self._hover = True
        self._paint()

    def _leave(self, _event: tk.Event) -> None:
        self._hover = False
        self._paint()

    def set_active(self, active: bool) -> None:
        self._active = active
        self._paint()

    def set_compact(self, compact: bool) -> None:
        if compact:
            self._label.pack_forget()
            self._icon.configure(padx=12)
        else:
            self._icon.configure(padx=8)
            self._label.pack(side="left", pady=6)

    def _paint(self) -> None:
        if self._active:
            background, foreground = self.theme.c("accent_soft"), self.theme.c("accent")
        elif self._hover:
            background, foreground = self.theme.c("panel_hover"), self.theme.c("text")
        else:
            background, foreground = self.theme.c("bg"), self.theme.c("text_muted")
        self.configure(bg=background)
        self._icon.configure(bg=background, fg=foreground)
        self._label.configure(bg=background, fg=foreground)


def shortcut_hint(key: str) -> str:
    return {
        "search": "Ctrl+1",
        "history": "Ctrl+2",
        "account": "Ctrl+3",
        "settings": "Ctrl+4",
    }.get(key, "")


class NavBar(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        tabs: list[tuple[str, str, str]],
        on_select: Callable[[str], None],
        on_settings: Callable[[], None],
    ) -> None:
        super().__init__(master, bg=theme.c("bg"), height=NAV_HEIGHT, bd=0, highlightthickness=0)
        self.theme = theme
        self.grid_propagate(False)
        self.columnconfigure(2, weight=1)

        brand = tk.Frame(self, bg=theme.c("bg"))
        brand.grid(row=0, column=0, padx=(14, 18), pady=8, sticky="w")
        tk.Label(
            brand,
            text=icons.icon("music"),
            font=theme.icon_font("icon_large"),
            bg=theme.c("bg"),
            fg=theme.c("accent"),
        ).pack(side="left")
        self._brand_text = tk.Label(
            brand,
            text="Diora",
            font=theme.font("title", "bold"),
            bg=theme.c("bg"),
            fg=theme.c("text"),
            padx=8,
        )
        self._brand_text.pack(side="left")

        self._tabs: dict[str, TabButton] = {}
        tab_holder = tk.Frame(self, bg=theme.c("bg"))
        tab_holder.grid(row=0, column=1, sticky="w", pady=6)
        for key, label, icon_name in tabs:
            button = TabButton(tab_holder, theme, key=key, label=label, icon_name=icon_name, command=on_select)
            button.pack(side="left", padx=(0, 2))
            self._tabs[key] = button

        self._settings = IconButton(
            self,
            theme,
            "settings",
            on_settings,
            size=38,
            tooltip="Paramètres (Ctrl+4)",
        )
        self._settings.grid(row=0, column=3, padx=(6, 12), pady=8, sticky="e")

        border = tk.Frame(self, bg=theme.c("border"), height=1)
        border.grid(row=1, column=0, columnspan=4, sticky="ew")

        self._active = ""

    def set_active(self, key: str) -> None:
        self._active = key
        for tab_key, button in self._tabs.items():
            button.set_active(tab_key == key)
        self._settings.configure(text_color=self.theme.c("accent") if key == "settings" else self.theme.c("text_muted"))

    def set_compact(self, compact: bool) -> None:
        for button in self._tabs.values():
            button.set_compact(compact)
        if compact:
            self._brand_text.pack_forget()
        else:
            self._brand_text.pack(side="left")
