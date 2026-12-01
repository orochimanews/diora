"""Related-videos panel shown on the right while a track plays.

The panel is a pure renderer of ``FeedService`` events. It asks for suggestions
only when it is visible and the track changes, so leaving the checkbox off costs
nothing: no request, no rows, no thumbnails.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from diora.domain.models import MediaMode, Track
from diora.services.feed_service import FeedService
from diora.services.thumbnail_service import ThumbnailService
from diora.ui.bridge import UiBridge
from diora.ui.theme import Theme
from diora.ui.widgets.icon_button import IconButton
from diora.ui.widgets.track_row import TrackList

RELATED_WIDTH = 320


class RelatedPanel(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        feed: FeedService,
        bridge: UiBridge,
        on_play: Callable[[Track, list[Track], int], None],
        *,
        on_download: Callable[[Track, MediaMode], None] | None = None,
        thumbnails: ThumbnailService | None = None,
        show_thumbnails: bool = False,
    ) -> None:
        super().__init__(
            master,
            bg=theme.c("bg"),
            width=RELATED_WIDTH,
            bd=0,
            highlightthickness=0,
        )
        self.theme = theme
        self._feed = feed
        self._on_play = on_play
        self._track_id: str | None = None
        self._loaded_for: str | None = None
        self._visible = False
        self._bridge = bridge
        self._on_download = on_download
        # A fixed width keeps the results column stable when the suggestions
        # change; without this a long error message would resize the panel.
        self.grid_propagate(False)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        self._build(thumbnails, show_thumbnails)

        bridge.on("feed.started", self._on_feed_started)
        bridge.on("feed.related", self._on_related)
        bridge.on("feed.failed", self._on_feed_failed)

    # ------------------------------------------------------------------ build
    def _build(
        self,
        thumbnails: ThumbnailService | None,
        show_thumbnails: bool,
    ) -> None:
        theme = self.theme

        header = tk.Frame(self, bg=theme.c("bg"))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)
        tk.Label(
            header,
            text="Recommandations",
            font=theme.font("body", "bold"),
            bg=theme.c("bg"),
            fg=theme.c("text"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        self._refresh = IconButton(
            header,
            theme,
            "refresh",
            self._refresh_now,
            size=30,
            tooltip="Actualiser les recommandations",
        )
        self._refresh.grid(row=0, column=1, sticky="e")

        self._status = tk.Label(
            self,
            text="",
            font=theme.font("small"),
            bg=theme.c("bg"),
            fg=theme.c("text_muted"),
            anchor="w",
            justify="left",
            wraplength=RELATED_WIDTH - 8,
        )
        self._status.grid(row=1, column=0, sticky="ew", pady=(2, 6))

        self._tracks = TrackList(
            self,
            theme,
            self._play_track,
            on_download=self._on_download,
            empty_text="Lancez une musique pour voir des recommandations.",
            empty_wraplength=RELATED_WIDTH - 56,
            thumbnails=thumbnails,
            bridge=self._bridge,
            show_thumbnails=show_thumbnails,
        )
        self._tracks.grid(row=2, column=0, sticky="nsew")

    # ----------------------------------------------------------------- state
    def set_visible(self, visible: bool) -> None:
        if visible == self._visible:
            return
        self._visible = visible
        if not visible:
            self.grid_remove()
            return
        self.grid()
        if self._track_id is None:
            self._show_idle()
        elif self._loaded_for != self._track_id:
            self._request(self._track_id)

    def set_track(self, track_id: str | None) -> None:
        track_id = track_id or None
        changed = track_id != self._track_id
        self._track_id = track_id
        self._tracks.set_playing(track_id)
        if changed:
            self._loaded_for = None
        if not self._visible:
            return
        if track_id is None:
            self._show_idle()
        elif changed or self._loaded_for != track_id:
            self._request(track_id)

    def set_thumbnails(self, enabled: bool) -> None:
        self._tracks.set_thumbnails(enabled)

    def _show_idle(self) -> None:
        self._tracks.set_empty_text("Lancez une musique pour voir des recommandations.")
        self._tracks.set_tracks([])
        self._status.configure(text="", fg=self.theme.c("text_muted"))

    # ---------------------------------------------------------------- events
    def _on_feed_started(self, section: str) -> None:
        if section == "related" and self._visible:
            self._status.configure(text="Chargement…", fg=self.theme.c("text_muted"))

    def _on_related(self, video_id: str, tracks: list[Track], cached: bool = False) -> None:
        if not self._visible or video_id != self._track_id:
            return
        self._loaded_for = video_id
        self._tracks.set_empty_text("Aucune recommandation pour ce morceau.")
        self._tracks.set_tracks(tracks)
        suffix = " (cache)" if cached else ""
        count = len(tracks)
        label = "suggestion" if count == 1 else "suggestions"
        self._status.configure(
            text=f"{count} {label}{suffix} · cliquez pour lire",
            fg=self.theme.c("text_muted"),
        )

    def _on_feed_failed(self, section: str, message: str) -> None:
        if section != "related" or not self._visible:
            return
        self._loaded_for = None
        self._tracks.set_empty_text(message)
        self._tracks.set_tracks([])
        self._status.configure(text=message, fg=self.theme.c("danger"))

    # ----------------------------------------------------------------- actions
    def _refresh_now(self) -> None:
        if self._track_id is None or not self._visible:
            return
        self._request(self._track_id, force=True)

    def _request(self, video_id: str, force: bool = False) -> None:
        self._loaded_for = None
        self._tracks.set_empty_text("Chargement des recommandations…")
        self._tracks.set_tracks([])
        self._status.configure(text="Chargement…", fg=self.theme.c("text_muted"))
        self._feed.related(video_id, force=force)

    def _play_track(self, track: Track, index: int) -> None:
        self._on_play(track, self._tracks.tracks(), index)
