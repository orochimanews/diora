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
from typing import TYPE_CHECKING

from diora.domain.models import MediaMode, Track
from diora.ui import icons
from diora.ui.theme import Theme
from diora.ui.widgets.elided_label import ElidedLabel
from diora.ui.widgets.icon_button import Tooltip
from diora.ui.widgets.scroll_frame import ScrollFrame

if TYPE_CHECKING:
    from PIL import ImageTk

    from diora.services.thumbnail_service import ThumbnailService
    from diora.ui.bridge import UiBridge

ROW_HEIGHT = 54
THUMB_WIDTH = 78
THUMB_HEIGHT = 44
PLAY_WIDTH = 34
MAX_PHOTOS = 300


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
        thumbnails: bool = False,
        on_download: Callable[[Track, MediaMode], None] | None = None,
        on_context: Callable[[tk.Event], None] | None = None,
    ) -> None:
        self.theme = theme
        self.track = track
        self._on_click = on_click
        self._on_download = on_download if track.source == "youtube" else None
        self._on_context = on_context
        self._menu: tk.Menu | None = None
        self._playing = playing
        self._selected = False
        self._hover = False
        self._thumbnails = thumbnails
        self._photo: ImageTk.PhotoImage | None = None

        super().__init__(master, bg=theme.c("panel"), height=ROW_HEIGHT, bd=0, highlightthickness=0)
        self.grid_propagate(False)
        self.columnconfigure(1, weight=1)

        # A fixed-size media cell hosts either the play glyph or the cover. The
        # cover area is reserved as soon as thumbnails are on, so replacing the
        # placeholder with the downloaded image never shifts the title text.
        self._media = tk.Frame(
            self,
            bg=theme.c("panel"),
            width=THUMB_WIDTH if thumbnails else PLAY_WIDTH,
            height=THUMB_HEIGHT,
            bd=0,
            highlightthickness=0,
        )
        self._media.grid(
            row=0,
            column=0,
            rowspan=2,
            sticky="w",
            padx=(8, 6),
            pady=(ROW_HEIGHT - THUMB_HEIGHT) // 2,
        )
        self._media.grid_propagate(False)

        self._play = tk.Label(
            self._media,
            text=icons.icon("volume" if playing else "play"),
            font=theme.icon_font("icon"),
            bg=theme.c("panel"),
            fg=theme.c("accent") if playing else theme.c("text_muted"),
            width=3,
            bd=0,
            cursor="hand2",
        )
        self._play.place(relx=0.5, rely=0.5, anchor="center")

        self._thumb = tk.Label(
            self._media,
            text=icons.icon("music"),
            font=theme.icon_font("icon"),
            bg=theme.c("panel_alt"),
            fg=theme.c("text_muted"),
            bd=0,
            compound="center",
            cursor="hand2",
        )
        if thumbnails:
            self._thumb.place(x=0, y=0, relwidth=1, relheight=1)
            self._play.place_forget()
        else:
            self._thumb.place_forget()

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
        self._trailing.grid(
            row=0,
            column=2,
            rowspan=2,
            sticky="e",
            padx=(4, 8 if self._on_download is not None else 14),
        )

        self._download: tk.Label | None = None
        if self._on_download is not None:
            self._download = tk.Label(
                self,
                text=icons.icon("download"),
                font=theme.icon_font("icon"),
                bg=theme.c("panel"),
                fg=theme.c("text_muted"),
                bd=0,
                padx=4,
                cursor="hand2",
            )
            self._download.grid(row=0, column=3, rowspan=2, sticky="e", padx=(0, 10))
            self._download.bind("<Button-1>", self._download_clicked, add="+")
            self._download.bind("<Enter>", self._enter, add="+")
            self._download.bind("<Leave>", self._leave, add="+")
            Tooltip(self._download, "Enregistrer en local")

        for widget in (self, self._media, self._play, self._thumb, self._text, self._trailing):
            widget.bind("<Button-1>", self._click, add="+")
            widget.bind("<Enter>", self._enter, add="+")
            widget.bind("<Leave>", self._leave, add="+")
            if self._on_context is not None:
                widget.bind("<Button-3>", self._on_context, add="+")
        for label in (self._title, self._subtitle):
            label.bind_recursive("<Button-1>", self._click)
            label.bind_recursive("<Enter>", self._enter)
            label.bind_recursive("<Leave>", self._leave)
            if self._on_context is not None:
                label.bind_recursive("<Button-3>", self._on_context)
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
        for widget in (self._media, self._play, self._text, self._trailing, self._download):
            if widget is not None:
                widget.configure(bg=color)
        self._title.set_background(color)
        self._subtitle.set_background(color)

    def set_selected(self, selected: bool) -> None:
        if self._selected != selected:
            self._selected = selected
            self._apply_background()

    # -------------------------------------------------------------- thumbnails
    def set_thumbnail(self, photo: ImageTk.PhotoImage | None) -> None:
        """Show a cover, or keep the music-note placeholder when there is none."""
        self._photo = photo
        if not self._thumbnails:
            return
        if photo is None:
            self._thumb.configure(
                image="",
                text=icons.icon("music"),
                bg=self.theme.c("panel_alt"),
                fg=self.theme.c("text_muted"),
            )
        else:
            self._thumb.configure(
                image=photo,
                text="",
                bg=self.theme.c("panel"),
            )

    def set_thumbnails_enabled(self, enabled: bool) -> None:
        if self._thumbnails == enabled:
            return
        self._thumbnails = enabled
        self._media.configure(width=THUMB_WIDTH if enabled else PLAY_WIDTH)
        if enabled:
            self._play.place_forget()
            self._thumb.place(x=0, y=0, relwidth=1, relheight=1)
            self.set_thumbnail(self._photo)
        else:
            self._thumb.place_forget()
            self._thumb.configure(image="", text=icons.icon("music"))
            self._play.place(relx=0.5, rely=0.5, anchor="center")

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

    def _download_clicked(self, event: tk.Event) -> str:
        if self._on_download is None:
            return "break"
        # Destroy the previous menu only now: on Windows Tk dispatches the chosen
        # command *after* ``tk_popup`` returns, so destroying it in a ``finally``
        # silently swallowed every click (same reason as the playlist menu).
        if self._menu is not None:
            try:
                self._menu.destroy()
            except tk.TclError:
                pass
            self._menu = None
        menu = tk.Menu(
            self,
            tearoff=0,
            bg=self.theme.c("panel"),
            fg=self.theme.c("text"),
            activebackground=self.theme.c("accent"),
            activeforeground=self.theme.c("on_accent"),
            bd=0,
            relief="flat",
        )
        menu.add_command(
            label="Enregistrer en audio (MP3)",
            command=lambda: self._on_download(self.track, MediaMode.AUDIO),
        )
        menu.add_command(
            label="Enregistrer en vidéo (MP4)",
            command=lambda: self._on_download(self.track, MediaMode.VIDEO),
        )
        self._menu = menu
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            try:
                menu.grab_release()
            except tk.TclError:
                pass
        return "break"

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
        on_select: Callable[[int | None], None] | None = None,
        on_download: Callable[[Track, MediaMode], None] | None = None,
        on_context: Callable[[Track, int, tk.Event], None] | None = None,
        empty_text: str = "Aucun résultat.",
        empty_wraplength: int = 0,
        thumbnails: ThumbnailService | None = None,
        bridge: UiBridge | None = None,
        show_thumbnails: bool = False,
    ) -> None:
        super().__init__(master, theme, background=theme.c("bg"))
        self.theme = theme
        self._on_play = on_play
        self._on_select = on_select
        self._on_download = on_download
        self._on_context = on_context
        self._empty_wraplength = empty_wraplength
        self._rows: list[TrackRow] = []
        self._tracks: list[Track] = []
        self._selected = -1
        self._playing_id: str | None = None
        self._empty_text = empty_text
        self._empty: tk.Frame | None = None
        self._empty_label: tk.Label | None = None
        self._thumbnails = thumbnails
        self._show_thumbnails = bool(show_thumbnails and thumbnails is not None)
        self._photos: dict[str, ImageTk.PhotoImage] = {}
        self._rows_by_id: dict[str, list[TrackRow]] = {}
        if thumbnails is not None and bridge is not None:
            bridge.on("thumbnail.ready", self._on_thumbnail_ready)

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
        self._rows_by_id.clear()
        self._tracks = list(tracks)
        self._selected = -1
        self._notify_select()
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
                wraplength=self._empty_wraplength,
                justify="center",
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
                thumbnails=self._show_thumbnails,
                on_download=self._on_download,
                on_context=(
                    (lambda event, i=index: self._context(i, event))
                    if self._on_context is not None
                    else None
                ),
            )
            row.pack(fill="x", padx=2, pady=1)
            self._rows.append(row)
            self._rows_by_id.setdefault(track.id, []).append(row)
            if self._show_thumbnails:
                self._apply_thumbnail(row)

    def set_thumbnails(self, enabled: bool) -> None:
        """Turn covers on or off without rebuilding the list."""
        enabled = bool(enabled and self._thumbnails is not None)
        if self._show_thumbnails == enabled:
            return
        self._show_thumbnails = enabled
        for row in self._rows:
            row.set_thumbnails_enabled(enabled)
            if enabled:
                self._apply_thumbnail(row)

    def _apply_thumbnail(self, row: TrackRow) -> None:
        photo = self._photos.get(row.track.id)
        if photo is not None:
            row.set_thumbnail(photo)
        elif self._thumbnails is not None:
            self._thumbnails.request(row.track)

    def _on_thumbnail_ready(self, track_id: str, path: str) -> None:
        if not self._show_thumbnails:
            return
        photo = self._photos.get(track_id)
        if photo is None:
            photo = _load_photo(path)
            if photo is None:
                return
            self._photos[track_id] = photo
            while len(self._photos) > MAX_PHOTOS:
                self._photos.pop(next(iter(self._photos)))
        for row in self._rows_by_id.get(track_id, ()):
            row.set_thumbnail(photo)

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
        self._notify_select()

    def selected_index(self) -> int | None:
        return self._selected if 0 <= self._selected < len(self._tracks) else None

    def _notify_select(self) -> None:
        if self._on_select is not None:
            self._on_select(self.selected_index())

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

    def _context(self, index: int, event: tk.Event) -> str:
        """Right-click: select the row without playing it, then notify the view."""
        self.select(index)
        self._focus_anchor.focus_set()
        if self._on_context is not None and 0 <= index < len(self._tracks):
            self._on_context(self._tracks[index], index, event)
        return "break"


def _load_photo(path: str) -> ImageTk.PhotoImage | None:
    """Decode a cached cover on the Tk thread, at exactly the row size."""
    from PIL import Image, ImageTk

    try:
        with Image.open(path) as image:
            resized = image.convert("RGB").resize(
                (THUMB_WIDTH, THUMB_HEIGHT), Image.Resampling.LANCZOS
            )
        return ImageTk.PhotoImage(resized)
    except (OSError, ValueError):
        return None


def _duration_text(track: Track) -> str:
    from diora.ui.format import format_duration

    return format_duration(track.duration)

