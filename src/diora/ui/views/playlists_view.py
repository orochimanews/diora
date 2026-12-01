"""Playlists tab: local playlists on the left, the selected one on the right.

Everything here is local: nothing calls YouTube and nothing requires a connected
account. The view only talks to ``PlaylistService``; it is refreshed by the
``playlists.changed`` event, so adding a track from the player bar updates the
list without any direct wiring.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, simpledialog

from diora.domain.models import LocalPlaylist, MediaMode, Playlist, Track
from diora.services.playlist_service import PlaylistService
from diora.services.thumbnail_service import ThumbnailService
from diora.ui.bridge import UiBridge
from diora.ui.theme import Theme
from diora.ui.widgets.elided_label import ElidedLabel
from diora.ui.widgets.icon_button import IconButton
from diora.ui.widgets.playlist_list import PlaylistList
from diora.ui.widgets.track_row import TrackList


class PlaylistsView(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        service: PlaylistService,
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
        self._selected_id: str | None = None
        self._pending_index: int | None = None

        self.columnconfigure(0, weight=0, minsize=250)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        # --- left: the list of playlists ----------------------------------
        side = tk.Frame(self, bg=theme.c("bg"))
        side.grid(row=0, column=0, sticky="nsew", padx=(16, 8), pady=(14, 4))
        side.columnconfigure(0, weight=1)
        side.rowconfigure(1, weight=1)

        side_header = tk.Frame(side, bg=theme.c("bg"))
        side_header.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        side_header.columnconfigure(0, weight=1)
        tk.Label(
            side_header,
            text="Playlists",
            font=theme.font("title", "bold"),
            bg=theme.c("bg"),
            fg=theme.c("text"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        self._playlist_up = IconButton(
            side_header,
            theme,
            "chevron_up",
            lambda: self._move_playlist(-1),
            size=30,
            tooltip="Monter la playlist",
        )
        self._playlist_down = IconButton(
            side_header,
            theme,
            "chevron_down",
            lambda: self._move_playlist(1),
            size=30,
            tooltip="Descendre la playlist",
        )
        self._new = IconButton(
            side_header,
            theme,
            "add",
            self._create,
            size=34,
            variant="accent",
            tooltip="Nouvelle playlist",
        )
        self._playlist_up.grid(row=0, column=1, padx=(0, 2))
        self._playlist_down.grid(row=0, column=2, padx=(0, 6))
        self._new.grid(row=0, column=3, sticky="e")

        self._list = PlaylistList(side, theme, self._select)
        self._list.set_empty_text("Aucune playlist. Cliquez sur + pour en créer une.")
        # The canvas defaults to a wide requested size; pin it so the list keeps
        # a stable column and the right pane gets the rest of the window.
        self._list.canvas.configure(width=232)
        self._list.grid(row=1, column=0, sticky="nsew")

        # --- right: the selected playlist ---------------------------------
        detail = tk.Frame(self, bg=theme.c("bg"))
        detail.grid(row=0, column=1, sticky="nsew", padx=(8, 16), pady=(14, 4))
        detail.columnconfigure(0, weight=1)
        detail.rowconfigure(2, weight=1)

        header = tk.Frame(detail, bg=theme.c("bg"))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)

        self._title = ElidedLabel(
            header,
            theme,
            "Aucune playlist",
            size="title",
            weight="bold",
            background=theme.c("bg"),
        )
        self._title.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        actions = tk.Frame(header, bg=theme.c("bg"))
        actions.grid(row=0, column=1, sticky="e")
        self._rename = IconButton(
            actions, theme, "edit", self._rename_playlist, size=32,
            tooltip="Renommer la playlist",
        )
        self._delete = IconButton(
            actions, theme, "remove", self._delete_playlist, size=32,
            variant="danger", tooltip="Supprimer la playlist",
        )
        self._up = IconButton(
            actions, theme, "chevron_up", lambda: self._move_track(-1), size=32,
            tooltip="Monter le titre",
        )
        self._down = IconButton(
            actions, theme, "chevron_down", lambda: self._move_track(1), size=32,
            tooltip="Descendre le titre",
        )
        self._remove = IconButton(
            actions, theme, "remove", self._remove_track, size=32,
            variant="danger", tooltip="Retirer le titre de la playlist",
        )
        for column, button in enumerate(
            (self._rename, self._delete, self._up, self._down, self._remove)
        ):
            button.grid(row=0, column=column, padx=(2, 0))

        self._status = tk.Label(
            detail,
            text="",
            font=theme.font("small"),
            bg=theme.c("bg"),
            fg=theme.c("text_muted"),
            anchor="w",
        )
        self._status.grid(row=1, column=0, sticky="ew", pady=(4, 6))

        self._track_list = TrackList(
            detail,
            theme,
            self._play_track,
            on_select=lambda _index: self._update_actions(),
            on_download=on_download,
            empty_text="Sélectionnez une playlist ou créez-en une.",
            thumbnails=thumbnails,
            bridge=bridge,
            show_thumbnails=show_thumbnails,
        )
        self._track_list.grid(row=2, column=0, sticky="nsew")

        bridge.on("playlists.changed", self.refresh)
        self.refresh()

    # ------------------------------------------------------------------ data
    def refresh(self) -> None:
        playlists = self._service.all()
        self._list.set_playlists(
            [Playlist(id=item.id, title=item.name, count=item.count) for item in playlists]
        )
        if self._selected_id is not None and not any(
            item.id == self._selected_id for item in playlists
        ):
            self._selected_id = None
        self._load_detail()

    def _load_detail(self) -> None:
        if self._selected_id is None:
            self._show_empty()
            return
        playlists = self._service.all()
        index = next(
            (i for i, item in enumerate(playlists) if item.id == self._selected_id), None
        )
        if index is None:
            self._selected_id = None
            self._show_empty()
            return
        playlist = playlists[index]
        self._list.select(index)
        self._title.set_text(playlist.name)
        self._track_list.set_tracks(list(playlist.tracks))
        if self._pending_index is not None:
            if self._pending_index < len(playlist.tracks):
                self._track_list.select(self._pending_index)
            self._pending_index = None
        count = playlist.count
        self._status.configure(
            text=(
                f"{count} titre{'s' if count > 1 else ''} · "
                "cliquez pour écouter, flèches pour choisir"
                if count
                else "Cette playlist est vide. Ajoutez un titre depuis la barre de lecture."
            ),
            fg=self.theme.c("text_muted"),
        )
        self._update_actions()

    def _show_empty(self) -> None:
        self._title.set_text("Playlists")
        self._track_list.set_empty_text("Sélectionnez une playlist ou créez-en une.")
        self._track_list.set_tracks([])
        self._status.configure(
            text="Vos playlists et leurs titres restent sur cet ordinateur.",
            fg=self.theme.c("text_muted"),
        )
        self._update_actions()

    def _select(self, playlist: Playlist) -> None:
        self._selected_id = playlist.id
        self._pending_index = None
        self._load_detail()

    # --------------------------------------------------------------- actions
    def _create(self) -> None:
        name = simpledialog.askstring(
            "Nouvelle playlist", "Nom de la playlist :", parent=self
        )
        if name is None:
            return
        playlist = self._service.create(name)
        if playlist is None:
            messagebox.showinfo(
                "Playlist", "Le nom de la playlist ne peut pas être vide.", parent=self
            )
            return
        self._selected_id = playlist.id
        self.refresh()

    def _rename_playlist(self) -> None:
        playlist = self._selected()
        if playlist is None:
            return
        name = simpledialog.askstring(
            "Renommer la playlist",
            "Nouveau nom :",
            initialvalue=playlist.name,
            parent=self,
        )
        if name is None:
            return
        if not self._service.rename(playlist.id, name):
            messagebox.showinfo(
                "Playlist", "Le nom de la playlist ne peut pas être vide.", parent=self
            )
            return

    def _delete_playlist(self) -> None:
        playlist = self._selected()
        if playlist is None:
            return
        if not messagebox.askyesno(
            "Playlist",
            f"Supprimer « {playlist.name} » et tous ses titres ?",
            parent=self,
        ):
            return
        self._service.delete(playlist.id)
        self._selected_id = None
        self.refresh()

    def _move_playlist(self, delta: int) -> None:
        if self._selected_id is None:
            return
        # The new order arrives through the bus; the selection follows the id.
        self._service.move_playlist(self._selected_id, delta)

    def _move_track(self, delta: int) -> None:
        playlist = self._selected()
        index = self._track_list.selected_index()
        if playlist is None or index is None:
            return
        target = self._service.move_track(playlist.id, index, delta)
        if target is None:
            return
        self._pending_index = target
        self._track_list.select(target)

    def _remove_track(self) -> None:
        playlist = self._selected()
        index = self._track_list.selected_index()
        if playlist is None or index is None:
            return
        tracks = self._track_list.tracks()
        self._service.remove_track(playlist.id, tracks[index].id)
        # The refresh arrives through the bus; keep a sensible neighbour selected.
        self._pending_index = min(index, len(tracks) - 2) if len(tracks) > 1 else None

    # ------------------------------------------------------------------ play
    def _play_track(self, track: Track, index: int) -> None:
        self._on_play(track, self._track_list.tracks(), index)

    def update_playing(self, track_id: str | None) -> None:
        self._track_list.set_playing(track_id)

    def set_thumbnails(self, enabled: bool) -> None:
        self._track_list.set_thumbnails(enabled)

    def on_show(self) -> None:
        self.refresh()

    # -------------------------------------------------------------- internals
    def _selected(self) -> LocalPlaylist | None:
        if self._selected_id is None:
            return None
        return self._service.get(self._selected_id)

    def _update_actions(self) -> None:
        playlists = self._service.all()
        position = next(
            (i for i, item in enumerate(playlists) if item.id == self._selected_id), None
        )
        has_playlist = position is not None
        self._rename.configure(state="normal" if has_playlist else "disabled")
        self._delete.configure(state="normal" if has_playlist else "disabled")
        self._playlist_up.configure(
            state="normal" if position is not None and position > 0 else "disabled"
        )
        self._playlist_down.configure(
            state="normal"
            if position is not None and position < len(playlists) - 1
            else "disabled"
        )
        index = self._track_list.selected_index()
        count = len(self._track_list.tracks())
        self._up.configure(state="normal" if index is not None and index > 0 else "disabled")
        self._down.configure(
            state="normal" if index is not None and index < count - 1 else "disabled"
        )
        self._remove.configure(state="normal" if index is not None else "disabled")
