"""Scrollable, keyboard-navigable list of tracks.

Plain ``tk`` widgets are used per row on purpose: a CTkButton in every row is
noticeably slower to build and heavier in memory, and a search page can hold
fifty rows.

Interaction model:
- click a row: play it immediately (one click to music);
- click, then Up/Down and Enter: keyboard navigation;
- hover highlights, the playing row is marked with the accent colour.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from diora.domain.models import Track
from diora.ui import icons
from diora.ui.theme import Theme
from diora.ui.widgets.elided_label import ElidedLabel
from diora.ui.widgets.scroll_frame import ScrollFrame

ROW_HEIGHT = 54


class TrackRow(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        track: Track,
        *,
        subtitle: str,
        trailing: str,
        on_click: Callable[[], None],
        playing: bool = False,
    ) -> None:
        self.theme = theme
        self.track = track
        self._on_click = on_click
        self._playing = playing
        self._selected = False
        self._hover = False

        super().__init__(master, bg=theme.c("panel"), height=ROW_HEIGHT, bd=0, highlightthickness=0)
        self.grid_propagate(False)
        self.columnconfigure(1, weight=1)

        self._play = tk.Label(
            self,
            text=icons.icon("volume" if playing else "play"),
            font=theme.icon_font("icon"),
            bg=theme.c("panel"),
            fg=theme.c("accent") if playing else theme.c("text_muted"),
            width=3,
            bd=0,
            cursor="hand2",
        )
        self._play.grid(row=0, column=0, rowspan=2, sticky="w", padx=(8, 0))

        self._text = tk.Frame(self, bg=theme.c("panel"), bd=0, highlightthickness=0)
        self._text.grid(row=0, column=1, rowspan=2, sticky="ew", padx=(4, 8))
        self._text.columnconfigure(0, weight=1)

        self._title = ElidedLabel(
            self._text,
            theme,
            track.title,
            size="body",
            weight="bold" if playing else "normal",
            color=theme.c("accent") if playing else theme.c("text"),
        )
        self._title.grid(row=0, column=0, sticky="ew")

        self._subtitle = ElidedLabel(
            self._text,
            theme,
            subtitle,
            size="small",
            color=theme.c("text_muted"),
        )
        self._subtitle.grid(row=1, column=0, sticky="ew")

        self._trailing = tk.Label(
            self,
            text=trailing,
            font=theme.mono("small"),
            bg=theme.c("panel"),
            fg=theme.c("text_muted"),
            bd=0,
        )
        self._trailing.grid(row=0, column=2, rowspan=2, sticky="e", padx=(4, 14))

        for widget in (self, self._play, self._text, self._trailing):
            widget.bind("<Button-1>", self._click, add="+")
            widget.bind("<Enter>", self._enter, add="+")
            widget.bind("<Leave>", self._leave, add="+")
        for label in (self._title, self._subtitle):
            label.bind_recursive("<Button-1>", self._click)
            label.bind_recursive("<Enter>", self._enter)
            label.bind_recursive("<Leave>", self._leave)
        self.configure(cursor="hand2")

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
        for widget in (self._play, self._text, self._trailing):
            widget.configure(bg=color)
        self._title.set_background(color)
        self._subtitle.set_background(color)

    def set_selected(self, selected: bool) -> None:
        if self._selected != selected:
            self._selected = selected
            self._apply_background()

    def set_playing(self, playing: bool) -> None:
        if self._playing == playing:
            return
        self._playing = playing
        self._play.configure(
            text=icons.icon("volume" if playing else "play"),
            fg=self.theme.c("accent") if playing else self.theme.c("text_muted"),
        )
        self._title.set_color(self.theme.c("accent") if playing else self.theme.c("text"))
        self._title.set_weight("bold" if playing else "normal")

    # ------------------------------------------------------------------ events
    def _click(self, _event: tk.Event) -> None:
        self._on_click()

    def _enter(self, _event: tk.Event) -> None:
        self._hover = True
        self._apply_background()

    def _leave(self, event: tk.Event) -> None:
        # Ignore transitions between children of the same row.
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


class TrackList(ScrollFrame):
    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        on_play: Callable[[Track, int], None],
        *,
        empty_text: str = "Aucun résultat.",
    ) -> None:
        super().__init__(master, theme, background=theme.c("bg"))
        self.theme = theme
        self._on_play = on_play
        self._rows: list[TrackRow] = []
        self._tracks: list[Track] = []
        self._selected = -1
        self._playing_id: str | None = None
        self._empty_text = empty_text
        self._empty: tk.Frame | None = None
        self._empty_label: tk.Label | None = None

        # A real Tk widget is needed to receive keyboard focus. This 1 px frame
        # is placed on top of the scroll area, out of the layout flow.
        self._focus_anchor = tk.Frame(
            self, bg=theme.c("bg"), takefocus=True, bd=0, highlightthickness=0
        )
        self._focus_anchor.place(x=0, y=0, width=1, height=1)
        self._focus_anchor.bind("<Up>", lambda _e: self.move_selection(-1))
        self._focus_anchor.bind("<Down>", lambda _e: self.move_selection(1))
        self._focus_anchor.bind("<Return>", lambda _e: self.activate_selection())
        self._focus_anchor.bind("<Prior>", lambda _e: self.move_selection(-6))
        self._focus_anchor.bind("<Next>", lambda _e: self.move_selection(6))

    # ------------------------------------------------------------------- data
    def set_tracks(self, tracks: list[Track], *, subtitle: Callable[[Track], str] | None = None,
                   trailing: Callable[[Track], str] | None = None) -> None:
        for row in self._rows:
            row.destroy()
        self._rows.clear()
        self._tracks = list(tracks)
        self._selected = -1
        if self._empty is not None:
            self._empty.destroy()
            self._empty = None
            self._empty_label = None
        self.scroll_to_top()

        if not tracks:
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
            )
            self._empty_label.pack()
            self._empty.pack(fill="x", pady=6)
            return

        make_subtitle = subtitle or (lambda track: track.channel)
        make_trailing = trailing or (lambda track: _duration_text(track))
        for index, track in enumerate(tracks):
            row = TrackRow(
                self.body,
                self.theme,
                track,
                subtitle=make_subtitle(track),
                trailing=make_trailing(track),
                on_click=lambda i=index: self._click_row(i),
                playing=track.id == self._playing_id,
            )
            row.pack(fill="x", padx=2, pady=1)
            self._rows.append(row)

    def set_playing(self, track_id: str | None) -> None:
        self._playing_id = track_id
        for row in self._rows:
            row.set_playing(row.track.id == track_id)

    def set_empty_text(self, text: str) -> None:
        self._empty_text = text
        if self._empty_label is not None:
            self._empty_label.configure(text=text)

    def tracks(self) -> list[Track]:
        return list(self._tracks)

    # ------------------------------------------------------------- navigation
    def select(self, index: int) -> None:
        if not self._rows:
            return
        index = max(0, min(index, len(self._rows) - 1))
        if self._selected >= 0 and self._selected < len(self._rows):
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
        if 0 <= self._selected < len(self._tracks):
            self._click_row(self._selected)
        return "break"

    def focus_first(self) -> None:
        if self._rows:
            self.select(0)
        self._focus_anchor.focus_set()

    def _click_row(self, index: int) -> None:
        self.select(index)
        self._focus_anchor.focus_set()
        self._on_play(self._tracks[index], index)


def _duration_text(track: Track) -> str:
    from diora.ui.format import format_duration

    return format_duration(track.duration)

