"""Account feed panel: personalised recommendations and saved playlists.

The panel is a pure renderer of ``FeedService`` events. It owns the two lists
and the small mode switch ("Pour vous" / "Playlists"), and it only enables
itself once the account is connected.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

import customtkinter as ctk

from diora.domain.models import MediaMode, Playlist, Track
from diora.services.feed_service import FeedService
from diora.services.thumbnail_service import ThumbnailService
from diora.ui.bridge import UiBridge
from diora.ui.theme import Theme
from diora.ui.widgets.icon_button import IconButton
from diora.ui.widgets.playlist_list import PlaylistList
from diora.ui.widgets.track_row import TrackList


class FeedPanel(tk.Frame):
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
        super().__init__(master, bg=theme.c("bg"), bd=0, highlightthickness=0)
        self.theme = theme
        self._feed = feed
        self._on_play = on_play
        self._on_download = on_download
        self._thumbnails = thumbnails
        self._bridge = bridge
        self._show_thumbnails = show_thumbnails
        self._connected = False
        self._mode = "home"  # "home" | "playlists"
        self._current_playlist: Playlist | None = None
        self._home_tracks: list[Track] = []

        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)
        self._build()

        bridge.on("feed.started", self._on_feed_started)
        bridge.on("feed.home", self._on_home)
        bridge.on("feed.playlists", self._on_playlists)
        bridge.on("feed.playlist", self._on_playlist)
        bridge.on("feed.failed", self._on_feed_failed)

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        theme = self.theme

        header = tk.Frame(self, bg=theme.c("bg"))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)

        toggles = tk.Frame(header, bg=theme.c("bg"))
        toggles.grid(row=0, column=0, sticky="w")
        self._tab_home = ctk.CTkButton(
            toggles,
            text="Pour vous",
            width=110,
            height=32,
            corner_radius=8,
            font=theme.font("body", "bold"),
            command=lambda: self._set_mode("home"),
        )
        self._tab_home.pack(side="left")
        self._tab_playlists = ctk.CTkButton(
            toggles,
            text="Playlists",
            width=110,
            height=32,
            corner_radius=8,
            font=theme.font("body", "bold"),
            command=lambda: self._set_mode("playlists"),
        )
        self._tab_playlists.pack(side="left", padx=(8, 0))

        self._refresh = IconButton(
            header,
            theme,
            "refresh",
            self._refresh_now,
            size=34,
            tooltip="Actualiser",
        )
        self._refresh.grid(row=0, column=1, sticky="e")

        title_row = tk.Frame(self, bg=theme.c("bg"))
        title_row.grid(row=1, column=0, sticky="ew", pady=(12, 2))
        self._back = IconButton(
            title_row,
            theme,
            "chevron_left",
            self._back_to_playlists,
            size=30,
            tooltip="Retour aux playlists",
        )
        self._title = tk.Label(
            title_row,
            text="Pour vous",
            font=theme.font("title", "bold"),
            bg=theme.c("bg"),
            fg=theme.c("text"),
            anchor="w",
        )
        self._title.pack(side="left")

        self._status = tk.Label(
            self,
            text="",
            font=theme.font("small"),
            bg=theme.c("bg"),
            fg=theme.c("text_muted"),
            anchor="w",
        )
        self._status.grid(row=2, column=0, sticky="ew", pady=(0, 6))

        body = tk.Frame(self, bg=theme.c("bg"), bd=0, highlightthickness=0)
        body.grid(row=3, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        self._tracks = TrackList(
            body,
            theme,
            self._play_track,
            on_download=self._on_download,
            empty_text="Connectez-vous pour voir vos recommandations.",
            thumbnails=self._thumbnails,
            bridge=self._bridge,
            show_thumbnails=self._show_thumbnails,
        )
        self._tracks.grid(row=0, column=0, sticky="nsew")
        self._playlists = PlaylistList(body, theme, self._open_playlist)
        self._playlists.grid(row=0, column=0, sticky="nsew")
        self._playlists.grid_remove()
        self._style_toggler()

    # ----------------------------------------------------------------- state
    def set_connected(self, connected: bool, load: bool = False) -> None:
        was_connected = self._connected
        self._connected = connected
        state = "normal" if connected else "disabled"
        self._tab_home.configure(state=state)
        self._tab_playlists.configure(state=state)
        self._refresh.configure(state=state)

        if not connected:
            self._reset()
            self._tracks.set_empty_text("Connectez-vous pour voir vos recommandations.")
            self._status.configure(
                text="Connectez-vous pour voir votre fil et vos playlists.",
                fg=self.theme.c("text_muted"),
            )
            return

        if was_connected or load:
            self._reset()
        if load:
            self._feed.home()
            self._feed.playlists()

    def on_show(self) -> None:
        if not self._connected or self._current_playlist is not None:
            return
        if self._mode == "home":
            self._feed.home()
        else:
            self._feed.playlists()

    def update_playing(self, track_id: str | None) -> None:
        self._tracks.set_playing(track_id)

    def set_thumbnails(self, enabled: bool) -> None:
        self._tracks.set_thumbnails(enabled)

    def _reset(self) -> None:
        self._home_tracks = []
        self._current_playlist = None
        self._tracks.set_tracks([])
        self._playlists.set_playlists([])
        self._set_mode("home", load=False)
        self._status.configure(text="", fg=self.theme.c("text_muted"))

    def _style_toggler(self) -> None:
        for mode, button in (("home", self._tab_home), ("playlists", self._tab_playlists)):
            active = mode == self._mode
            button.configure(
                fg_color=self.theme.c("accent") if active else "transparent",
                hover_color=self.theme.c("accent_hover")
                if active
                else self.theme.c("panel_hover"),
                text_color=self.theme.c("on_accent") if active else self.theme.c("text_muted"),
            )

    # ---------------------------------------------------------------- events
    def _on_feed_started(self, section: str) -> None:
        if section == "playlist" and self._current_playlist is not None:
            self._tracks.set_empty_text("Chargement de la playlist…")
            self._tracks.set_tracks([])
            self._status.configure(text="Chargement…", fg=self.theme.c("text_muted"))
        elif section == "home" and self._mode == "home" and self._current_playlist is None:
            if not self._tracks.tracks():
                self._tracks.set_empty_text("Chargement de vos recommandations…")
            self._status.configure(text="Chargement…", fg=self.theme.c("text_muted"))
        elif section == "playlists" and self._mode == "playlists" and self._current_playlist is None:
            self._status.configure(text="Chargement…", fg=self.theme.c("text_muted"))

    def _on_home(self, tracks: list[Track], cached: bool = False) -> None:
        self._home_tracks = tracks
        if self._mode != "home" or self._current_playlist is not None:
            return
        self._tracks.set_empty_text("Aucune recommandation pour le moment.")
        self._tracks.set_tracks(tracks)
        suffix = " (cache)" if cached else ""
        self._status.configure(
            text=f"{len(tracks)} recommandations{suffix} · cliquez pour lire",
            fg=self.theme.c("text_muted"),
        )

    def _on_playlists(self, playlists: list[Playlist], cached: bool = False) -> None:
        self._playlists.set_empty_text("Aucune playlist enregistrée.")
        self._playlists.set_playlists(playlists)
        if self._mode == "playlists" and self._current_playlist is None:
            suffix = " (cache)" if cached else ""
            text = f"{len(playlists)} playlist{'s' if len(playlists) > 1 else ''}{suffix}"
            self._status.configure(text=text, fg=self.theme.c("text_muted"))

    def _on_playlist(
        self,
        playlist_id: str,
        title: str,
        tracks: list[Track],
        cached: bool = False,
    ) -> None:
        if self._current_playlist is None or playlist_id != self._current_playlist.id:
            return
        self._tracks.set_empty_text("Cette playlist est vide.")
        self._tracks.set_tracks(tracks)
        suffix = " (cache)" if cached else ""
        self._status.configure(
            text=f"{len(tracks)} vidéos{suffix} · cliquez pour lire",
            fg=self.theme.c("text_muted"),
        )

    def _on_feed_failed(self, section: str, message: str) -> None:
        if section == "home":
            if self._mode != "home" or self._current_playlist is not None:
                return
            self._tracks.set_empty_text(message)
            self._tracks.set_tracks([])
        elif section == "playlist":
            if self._current_playlist is None:
                return
            self._tracks.set_empty_text(message)
            self._tracks.set_tracks([])
        elif section == "playlists":
            if self._mode != "playlists" or self._current_playlist is not None:
                return
            self._playlists.set_empty_text(message)
        self._status.configure(text=message, fg=self.theme.c("danger"))

    # ------------------------------------------------------------------ modes
    def _set_mode(self, mode: str, load: bool = True) -> None:
        if mode not in ("home", "playlists"):
            return
        self._mode = mode
        self._current_playlist = None
        self._back.pack_forget()
        self._style_toggler()
        if mode == "home":
            self._title.configure(text="Pour vous")
            self._playlists.grid_remove()
            self._tracks.grid()
            self._tracks.tkraise()
            if not self._connected:
                self._tracks.set_empty_text("Connectez-vous pour voir vos recommandations.")
            elif load:
                self._tracks.set_empty_text("Chargement de vos recommandations…")
                self._feed.home()
            elif self._home_tracks:
                self._on_home(self._home_tracks)
            else:
                self._tracks.set_empty_text("Vos recommandations apparaîtront ici.")
        else:
            self._title.configure(text="Vos playlists")
            self._tracks.grid_remove()
            self._playlists.grid()
            self._playlists.tkraise()
            if load and self._connected:
                self._playlists.set_empty_text("Chargement de vos playlists…")
                self._feed.playlists()

    def _open_playlist(self, playlist: Playlist) -> None:
        self._current_playlist = playlist
        self._mode = "playlists"
        self._style_toggler()
        self._playlists.grid_remove()
        self._tracks.grid()
        self._tracks.tkraise()
        self._tracks.set_empty_text("Chargement de la playlist…")
        self._tracks.set_tracks([])
        self._back.pack(side="left", padx=(0, 6), before=self._title)
        self._title.configure(text=playlist.title)
        self._status.configure(text="Chargement…", fg=self.theme.c("text_muted"))
        self._feed.playlist(playlist.id, playlist.title)

    def _back_to_playlists(self) -> None:
        self._current_playlist = None
        self._mode = "playlists"
        self._back.pack_forget()
        self._fly_to_playlists()

    def _fly_to_playlists(self) -> None:
        self._title.configure(text="Vos playlists")
        self._tracks.grid_remove()
        self._playlists.grid()
        self._playlists.tkraise()
        if self._connected:
            self._feed.playlists()

    def _refresh_now(self) -> None:
        if self._current_playlist is not None:
            self._feed.playlist(
                self._current_playlist.id, self._current_playlist.title, force=True
            )
        elif self._mode == "home":
            self._feed.home(force=True)
        else:
            self._feed.playlists(force=True)

    def _play_track(self, track: Track, index: int) -> None:
        self._on_play(track, self._tracks.tracks(), index)
