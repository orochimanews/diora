"""Sticky top navigation bar.

Tabs, three content/playback checkboxes and a settings icon. Tab labels collapse
to icons on narrow windows so the bar never wraps or pushes the page sideways
(the "hamburger" behaviour, without a drawer to open); the short checkbox labels
stay readable.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

import customtkinter as ctk

from diora.domain.models import MediaMode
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
        base_bg: str | None = None,
        hint: str = "",
    ) -> None:
        self.theme = theme
        self.key = key
        self._command = command
        self._active = False
        self._hover = False
        self._label_text = label
        self._base = base_bg or theme.c("bg")
        super().__init__(master, bg=self._base, bd=0, highlightthickness=0, cursor="hand2")
        self._icon = tk.Label(
            self,
            text=icons.icon(icon_name),
            font=theme.icon_font("icon"),
            bg=self._base,
            fg=theme.c("text_muted"),
            padx=8,
        )
        self._icon.pack(side="left", pady=6)
        self._label = tk.Label(
            self,
            text=label,
            font=theme.font("nav", "bold"),
            bg=self._base,
            fg=theme.c("text_muted"),
        )
        self._label.pack(side="left", pady=6, padx=(0, 10))

        self._bind_all()
        self._tooltip = Tooltip(self, self._tooltip_text(hint), targets=(self._icon, self._label))

    def set_hint(self, hint: str) -> None:
        self._tooltip.set_text(self._tooltip_text(hint))

    def _tooltip_text(self, hint: str) -> str:
        return f"{self._label_text} ({hint})" if hint else self._label_text

    def _bind_all(self) -> None:
        # The icon and the text cover nearly the whole button: binding only the
        # frame means a click on the label does nothing (Tk does not bubble
        # events from a child to its parent widget).
        for widget in (self, self._icon, self._label):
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
            self._label.pack(side="left", pady=6, padx=(0, 10))

    def _paint(self) -> None:
        if self._active:
            background, foreground = self.theme.c("accent_soft"), self.theme.c("accent")
        elif self._hover:
            background, foreground = self.theme.c("panel_hover"), self.theme.c("text")
        else:
            background, foreground = self._base, self.theme.c("text_muted")
        self.configure(bg=background)
        self._icon.configure(bg=background, fg=foreground)
        self._label.configure(bg=background, fg=foreground)


class ModeSwitch(tk.Frame):
    """Single "Vidéo" checkbox: off means audio only, on means sound + picture.

    Audio is the default because it is the most reliable path; video costs a
    video decode and asks YouTube for a heavier stream.
    """

    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        on_change: Callable[[MediaMode], None],
        mode: MediaMode = MediaMode.AUDIO,
    ) -> None:
        super().__init__(master, bg=theme.c("bg"), bd=0, highlightthickness=0)
        self._on_change = on_change
        self._toggle = checkbox(self, theme, "Vidéo", self._clicked)
        self._toggle.pack(padx=2, pady=2)
        Tooltip(self._toggle, "Afficher l'image ; décoché, Diora lit seulement le son")
        self.set_mode(mode)

    def set_mode(self, mode: MediaMode) -> None:
        if mode is MediaMode.VIDEO:
            self._toggle.select()
        else:
            self._toggle.deselect()

    def _clicked(self) -> None:
        self._on_change(MediaMode.VIDEO if self._toggle.get() else MediaMode.AUDIO)


def checkbox(
    master: tk.Misc,
    theme: Theme,
    text: str,
    command: Callable[[], None],
) -> ctk.CTkCheckBox:
    """Nav-bar checkbox, styled once so the three toggles stay identical.

    CustomTkinter reserves a fixed 100 px width whatever the label length; on
    a six-tab bar that is enough to clip the last checkbox, so the width is
    derived from the (short) label instead.
    """
    return ctk.CTkCheckBox(
        master,
        text=text,
        command=command,
        width=34 + 8 * len(text),
        font=theme.font("small"),
        checkbox_width=20,
        checkbox_height=20,
        corner_radius=5,
        border_width=2,
        fg_color=theme.c("accent"),
        hover_color=theme.c("accent_hover"),
        border_color=theme.c("text_muted"),
        text_color=theme.c("text_muted"),
        checkmark_color=theme.c("on_accent"),
    )


def shortcut_hint(key: str) -> str:
    return {
        "playlists": "Ctrl+1",
        "search": "Ctrl+2",
        "radio": "Ctrl+3",
        "history": "Ctrl+4",
        "account": "Ctrl+5",
        "local": "Ctrl+6",
        "settings": "Ctrl+7",
    }.get(key, "")


class NavBar(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        tabs: list[tuple[str, str, str]],
        on_select: Callable[[str], None],
        on_settings: Callable[[], None],
        on_mode: Callable[[MediaMode], None],
        on_thumbnails: Callable[[bool], None],
        on_related: Callable[[bool], None],
        mode: MediaMode = MediaMode.AUDIO,
        show_thumbnails: bool = False,
        show_related: bool = False,
        hints: dict[str, str] | None = None,
    ) -> None:
        super().__init__(master, bg=theme.c("bg"), height=NAV_HEIGHT, bd=0, highlightthickness=0)
        self.theme = theme
        self._on_thumbnails = on_thumbnails
        self._on_related = on_related
        self.grid_propagate(False)
        self.columnconfigure(1, weight=1)
        hints = hints or {}

        self._tabs: dict[str, TabButton] = {}
        tab_holder = tk.Frame(self, bg=theme.c("bg"))
        tab_holder.grid(row=0, column=0, sticky="w", pady=6, padx=(14, 0))
        for key, label, icon_name in tabs:
            button = TabButton(
                tab_holder,
                theme,
                key=key,
                label=label,
                icon_name=icon_name,
                command=on_select,
                hint=hints.get(key, shortcut_hint(key)),
            )
            button.pack(side="left", padx=(0, 2))
            self._tabs[key] = button

        controls = tk.Frame(self, bg=theme.c("bg"))
        controls.grid(row=0, column=1, sticky="e", pady=8, padx=(6, 4))

        self._thumbnail_toggle = checkbox(controls, theme, "Min", self._thumbnail_clicked)
        if show_thumbnails:
            self._thumbnail_toggle.select()
        self._thumbnail_toggle.pack(side="left", padx=(0, 12))
        Tooltip(self._thumbnail_toggle, "Afficher les miniatures")

        self._related_toggle = checkbox(controls, theme, "Reco", self._related_clicked)
        if show_related:
            self._related_toggle.select()
        self._related_toggle.pack(side="left", padx=(0, 12))
        Tooltip(self._related_toggle, "Afficher les recommandations à droite")

        self._mode = ModeSwitch(controls, theme, on_mode, mode)
        self._mode.pack(side="left")

        self._settings = IconButton(
            self,
            theme,
            "settings",
            on_settings,
            size=38,
            tooltip=self._settings_tooltip(hints),
        )
        self._settings.grid(row=0, column=2, padx=(6, 12), pady=8, sticky="e")

        border = tk.Frame(self, bg=theme.c("border"), height=1)
        border.grid(row=1, column=0, columnspan=3, sticky="ew")

        self._active = ""

    def set_active(self, key: str) -> None:
        self._active = key
        for tab_key, button in self._tabs.items():
            button.set_active(tab_key == key)
        self._settings.configure(text_color=self.theme.c("accent") if key == "settings" else self.theme.c("text_muted"))

    def set_hints(self, hints: dict[str, str]) -> None:
        """Update the tooltips after the shortcuts were customised."""
        for key, button in self._tabs.items():
            button.set_hint(hints.get(key, shortcut_hint(key)))
        self._settings.set_tooltip(self._settings_tooltip(hints))

    @staticmethod
    def _settings_tooltip(hints: dict[str, str]) -> str:
        hint = hints.get("settings") or shortcut_hint("settings")
        return f"Paramètres ({hint})"

    def set_compact(self, compact: bool) -> None:
        # The three toggles keep their short labels: only the tabs collapse,
        # their icons plus tooltips stay self-explanatory.
        for button in self._tabs.values():
            button.set_compact(compact)

    def set_mode(self, mode: MediaMode) -> None:
        self._mode.set_mode(mode)

    def set_thumbnails(self, enabled: bool) -> None:
        if enabled:
            self._thumbnail_toggle.select()
        else:
            self._thumbnail_toggle.deselect()

    def set_related(self, enabled: bool) -> None:
        if enabled:
            self._related_toggle.select()
        else:
            self._related_toggle.deselect()

    def _thumbnail_clicked(self) -> None:
        self._on_thumbnails(bool(self._thumbnail_toggle.get()))

    def _related_clicked(self) -> None:
        self._on_related(bool(self._related_toggle.get()))
