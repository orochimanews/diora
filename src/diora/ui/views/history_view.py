"""History view: what was played recently, with a clear action."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from diora.domain.models import MediaMode, Track
from diora.services.history_service import HistoryService
from diora.services.thumbnail_service import ThumbnailService
from diora.ui.bridge import UiBridge
from diora.ui.format import format_date, format_duration
from diora.ui.theme import Theme
from diora.ui.widgets.icon_button import IconButton
from diora.ui.widgets.track_row import TrackList


class HistoryView(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        service: HistoryService,
        bridge: UiBridge,
        on_play: Callable[[Track, list[Track], int], None],
        *,
        on_download: Callable[[Track, MediaMode], None] | None = None,
        thumbnails: ThumbnailService | None = None,
        show_thumbnails: bool = False,
    ) -> None:
        super().__init__(master, bg=theme.c("bg"), bd=0, highlightthickness=0)
        self.theme = theme
        self._service = service
        self._on_play = on_play

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        header = tk.Frame(self, bg=theme.c("bg"))
        header.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 4))
        header.columnconfigure(0, weight=1)

        self._summary = tk.Label(
            header,
            text="",
            font=theme.font("small"),
            bg=theme.c("bg"),
            fg=theme.c("text_muted"),
            anchor="w",
        )
        self._summary.grid(row=0, column=0, sticky="w")

        self._clear = IconButton(
            header,
            theme,
            "remove",
            self._confirm_clear,
            size=34,
            variant="danger",
            tooltip="Effacer l'historique",
        )
        self._clear.grid(row=0, column=1, sticky="e")

        self._list = TrackList(
            self,
            theme,
            self._play,
            on_download=on_download,
            empty_text="Aucune lecture pour le moment.",
            thumbnails=thumbnails,
            bridge=bridge,
            show_thumbnails=show_thumbnails,
        )
        self._list.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 4))

        bridge.on("history.changed", self.refresh)
        self.refresh()

    def refresh(self) -> None:
        entries = self._service.recent(80)
        tracks = [track for _played_at, track in entries]
        dates = {track.id: format_date(played_at) for played_at, track in entries}
        self._list.set_tracks(
            tracks,
            subtitle=lambda track: f"{track.channel} · {dates.get(track.id, '')}".strip(" ·"),
            trailing=lambda track: format_duration(track.duration),
        )
        count = len(tracks)
        self._summary.configure(
            text=f"{count} lecture{'s' if count > 1 else ''} récente{'s' if count > 1 else ''}" if count else "Votre historique apparaîtra ici."
        )

    def _confirm_clear(self) -> None:
        from tkinter import messagebox

        if messagebox.askyesno("Historique", "Effacer tout l'historique de lecture ?", parent=self):
            self._service.clear()

    def _play(self, track: Track, index: int) -> None:
        self._on_play(track, self._list.tracks(), index)

    def update_playing(self, track_id: str | None) -> None:
        self._list.set_playing(track_id)

    def set_thumbnails(self, enabled: bool) -> None:
        self._list.set_thumbnails(enabled)

    def on_show(self) -> None:
        self.refresh()
