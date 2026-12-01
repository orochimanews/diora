"""Scrollable list of playlists, used by the account view.

Same interaction model as ``TrackList``: one click opens a playlist, hover
highlights the row, and Up/Down + Enter work once the list has focus. Rows are
plain ``tk`` widgets for the same performance reason as track rows.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from diora.domain.models import Playlist
from diora.ui import icons
from diora.ui.theme import Theme
from diora.ui.widgets.elided_label import ElidedLabel
from diora.ui.widgets.scroll_frame import ScrollFrame

ROW_HEIGHT = 56


class PlaylistRow(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        playlist: Playlist,
        on_open: Callable[[], None],
    ) -> None:
        self.theme = theme
        self.playlist = playlist
        self._on_open = on_open
        self._selected = False
        self._hover = False

        super().__init__(master, bg=theme.c("panel"), height=ROW_HEIGHT, bd=0, highlightthickness=0)
        self.grid_propagate(False)
        self.columnconfigure(1, weight=1)

        self._icon = tk.Label(
            self,
            text=icons.icon("music"),
            font=theme.icon_font("icon"),
            bg=theme.c("panel"),
            fg=theme.c("accent"),
            width=3,
            bd=0,
            cursor="hand2",
        )
        self._icon.grid(row=0, column=0, rowspan=2, sticky="w", padx=(8, 0))

        self._text = tk.Frame(self, bg=theme.c("panel"), bd=0, highlightthickness=0)
        self._text.grid(row=0, column=1, rowspan=2, sticky="ew", padx=(4, 8))
        self._text.columnconfigure(0, weight=1)

        self._title = ElidedLabel(
            self._text,
            theme,
            playlist.title,
            size="body",
            weight="bold",
            color=theme.c("text"),
        )
        self._title.grid(row=0, column=0, sticky="ew")

        self._subtitle = ElidedLabel(
            self._text,
            theme,
            self._subtitle_text(),
            size="small",
            color=theme.c("text_muted"),
        )
        self._subtitle.grid(row=1, column=0, sticky="ew")

        self._chevron = tk.Label(
            self,
            text=icons.icon("chevron_right"),
            font=theme.icon_font("icon"),
            bg=theme.c("panel"),
            fg=theme.c("text_muted"),
            bd=0,
        )
        self._chevron.grid(row=0, column=2, rowspan=2, sticky="e", padx=(4, 12))

        for widget in (self, self._icon, self._text, self._chevron):
            widget.bind("<Button-1>", self._click, add="+")
            widget.bind("<Enter>", self._enter, add="+")
            widget.bind("<Leave>", self._leave, add="+")
        for label in (self._title, self._subtitle):
            label.bind_recursive("<Button-1>", self._click)
            label.bind_recursive("<Enter>", self._enter)
            label.bind_recursive("<Leave>", self._leave)
        self.configure(cursor="hand2")

    def _subtitle_text(self) -> str:
        parts: list[str] = []
        if self.playlist.count:
            parts.append(f"{self.playlist.count} vidéos")
        if self.playlist.channel:
            parts.append(self.playlist.channel)
        return " · ".join(parts) or "Playlist"

    # ----------------------------------------------------------------- visuals
    def _background(self) -> str:
        if self._selected:
            return self.theme.c("accent_soft")
        if self._hover:
            return self.theme.c("panel_hover")
        return self.theme.c("panel")

    def _apply_background(self) -> None:
        color = self._background()
        self.configure(bg=color)
        for widget in (self._icon, self._text, self._chevron):
            widget.configure(bg=color)
        self._title.set_background(color)
        self._subtitle.set_background(color)

    def set_selected(self, selected: bool) -> None:
        if self._selected != selected:
            self._selected = selected
            self._apply_background()

    # ------------------------------------------------------------------ events
    def _click(self, _event: tk.Event) -> None:
        self._on_open()

    def _enter(self, _event: tk.Event) -> None:
        self._hover = True
        self._apply_background()

    def _leave(self, event: tk.Event) -> None:
        widget = event.widget
        try:
            x, y = widget.winfo_pointerxy()
            under = widget.winfo_containing(x, y)
        except tk.TclError:
            under = None
        if under is not None and (under is self or str(under).startswith(str(self))):
            return
        self._hover = False
        self._apply_background()


class PlaylistList(ScrollFrame):
    def __init__(self, master: tk.Misc, theme: Theme, on_open: Callable[[Playlist], None]) -> None:
        super().__init__(master, theme, background=theme.c("bg"))
        self.theme = theme
        self._on_open = on_open
        self._rows: list[PlaylistRow] = []
        self._playlists: list[Playlist] = []
        self._selected = -1
        self._empty_text = "Aucune playlist enregistrée."
        self._empty: tk.Frame | None = None
        self._empty_label: tk.Label | None = None

        self._focus_anchor = tk.Frame(
            self, bg=theme.c("bg"), takefocus=True, bd=0, highlightthickness=0
        )
        self._focus_anchor.place(x=0, y=0, width=1, height=1)
        self._focus_anchor.bind("<Up>", lambda _e: self.move_selection(-1))
        self._focus_anchor.bind("<Down>", lambda _e: self.move_selection(1))
        self._focus_anchor.bind("<Return>", lambda _e: self.activate_selection())

    # -------------------------------------------------------------------- data
    def set_playlists(self, playlists: list[Playlist]) -> None:
        for row in self._rows:
            row.destroy()
        self._rows.clear()
        self._playlists = list(playlists)
        self._selected = -1
        if self._empty is not None:
            self._empty.destroy()
            self._empty = None
            self._empty_label = None
        self.scroll_to_top()

        if not playlists:
            self._empty = tk.Frame(self.body, bg=self.theme.c("bg"))
            tk.Label(
                self._empty,
                text=icons.icon("music"),
                font=self.theme.icon_font("hero"),
                bg=self.theme.c("bg"),
                fg=self.theme.c("border"),
            ).pack(pady=(48, 6))
            self._empty_label = tk.Label(
                self._empty,
                text=self._empty_text,
                bg=self.theme.c("bg"),
                fg=self.theme.c("text_muted"),
                font=self.theme.font("body"),
                wraplength=int(200 * self.theme.scale),
                justify="center",
            )
            self._empty_label.pack()
            self._empty.pack(fill="x", pady=6)
            return

        for playlist in playlists:
            row = PlaylistRow(
                self.body,
                self.theme,
                playlist,
                lambda p=playlist: self._open(p),
            )
            row.pack(fill="x", padx=2, pady=1)
            self._rows.append(row)

    def set_empty_text(self, text: str) -> None:
        self._empty_text = text
        if self._empty_label is not None:
            self._empty_label.configure(text=text)

    def playlists(self) -> list[Playlist]:
        return list(self._playlists)

    # -------------------------------------------------------------- navigation
    def select(self, index: int) -> None:
        if not self._rows:
            return
        index = max(0, min(index, len(self._rows) - 1))
        if 0 <= self._selected < len(self._rows):
            self._rows[self._selected].set_selected(False)
        self._selected = index
        self._rows[index].set_selected(True)

    def move_selection(self, delta: int) -> str:
        if not self._rows:
            return "break"
        target = 0 if self._selected < 0 else self._selected + delta
        self.select(target)
        return "break"

    def activate_selection(self) -> str:
        if 0 <= self._selected < len(self._playlists):
            self._open(self._playlists[self._selected])
        return "break"

    def focus_first(self) -> None:
        if self._rows:
            self.select(0)
        self._focus_anchor.focus_set()

    def _open(self, playlist: Playlist) -> None:
        self._focus_anchor.focus_set()
        self._on_open(playlist)
