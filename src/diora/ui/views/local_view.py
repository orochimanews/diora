"""Local tab: the files downloaded on this computer.

Nothing here talks to YouTube. The view renders ``DownloadService.all()`` and
refreshes on ``downloads.changed``, so a download started from any list shows
up as soon as it finishes.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox

from diora.domain.models import LocalMedia, MediaMode, Track
from diora.services.download_service import DownloadService
from diora.services.thumbnail_service import ThumbnailService
from diora.ui.bridge import UiBridge
from diora.ui.format import format_duration, format_size, short
from diora.ui.theme import Theme
from diora.ui.widgets.icon_button import IconButton
from diora.ui.widgets.track_row import TrackList


class LocalView(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        service: DownloadService,
        bridge: UiBridge,
        on_play: Callable[[Track, list[Track], int], None],
        on_delete: Callable[[LocalMedia], None],
        on_open_folder: Callable[[], None],
        *,
        thumbnails: ThumbnailService | None = None,
        show_thumbnails: bool = False,
    ) -> None:
        super().__init__(master, bg=theme.c("bg"), bd=0, highlightthickness=0)
        self.theme = theme
        self._service = service
        self._on_play = on_play
        self._on_delete = on_delete
        self._on_open_folder = on_open_folder
        self._media: dict[str, LocalMedia] = {}

        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        header = tk.Frame(self, bg=theme.c("bg"))
        header.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 2))
        header.columnconfigure(0, weight=1)
        tk.Label(
            header,
            text="Médias locaux",
            font=theme.font("title", "bold"),
            bg=theme.c("bg"),
            fg=theme.c("text"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w")

        actions = tk.Frame(header, bg=theme.c("bg"))
        actions.grid(row=0, column=1, sticky="e")
        self._folder = IconButton(
            actions,
            theme,
            "folder",
            self._open_folder,
            size=34,
            tooltip="Ouvrir le dossier des téléchargements",
        )
        self._folder.pack(side="left", padx=(0, 4))
        self._delete = IconButton(
            actions,
            theme,
            "remove",
            self._delete_selected,
            size=34,
            variant="danger",
            tooltip="Supprimer le fichier du disque",
        )
        self._delete.pack(side="left")

        self._status = tk.Label(
            self,
            text="",
            font=theme.font("small"),
            bg=theme.c("bg"),
            fg=theme.c("text_muted"),
            anchor="w",
        )
        self._status.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 6))

        self._list = TrackList(
            self,
            theme,
            self._play,
            on_select=lambda _index: self._update_actions(),
            empty_text="Aucun média local. Utilisez l'icône de téléchargement dans une liste.",
            thumbnails=thumbnails,
            bridge=bridge,
            show_thumbnails=show_thumbnails,
        )
        self._list.grid(row=2, column=0, sticky="nsew", padx=10, pady=(0, 4))

        bridge.on("downloads.changed", self.refresh)
        bridge.on("downloads.started", self._on_started)
        self.refresh()

    # ------------------------------------------------------------------ data
    def refresh(self) -> None:
        media = self._service.all()
        self._media = {item.path: item for item in media}
        tracks = [item.to_track() for item in media]
        self._list.set_tracks(
            tracks,
            subtitle=self._subtitle,
            trailing=lambda track: format_duration(track.duration),
        )
        total = sum(item.size_bytes for item in media)
        if media:
            count = len(media)
            label = "média" if count == 1 else "médias"
            details = [f"{count} {label}", format_size(total), "cliquez pour lire"]
            self._status.configure(
                text=" · ".join(part for part in details if part),
                fg=self.theme.c("text_muted"),
            )
        else:
            self._status.configure(
                text="Les titres enregistrés restent sur cet ordinateur, même sans connexion.",
                fg=self.theme.c("text_muted"),
            )
        self._update_actions()

    def _subtitle(self, track: Track) -> str:
        media = self._media.get(track.id)
        if media is None:
            return ""
        parts = [
            "Vidéo" if media.mode is MediaMode.VIDEO else "Audio",
            format_size(media.size_bytes),
            media.channel,
        ]
        return " · ".join(part for part in parts if part)

    # --------------------------------------------------------------- actions
    def _play(self, track: Track, index: int) -> None:
        self._on_play(track, self._list.tracks(), index)

    def _open_folder(self) -> None:
        self._on_open_folder()

    def _delete_selected(self) -> None:
        media = self._selected_media()
        if media is None:
            return
        if not messagebox.askyesno(
            "Médias locaux",
            f"Supprimer « {short(media.title, 48)} » du disque ?",
            parent=self,
        ):
            return
        self._on_delete(media)

    def _selected_media(self) -> LocalMedia | None:
        index = self._list.selected_index()
        if index is None:
            return None
        tracks = self._list.tracks()
        if not 0 <= index < len(tracks):
            return None
        return self._media.get(tracks[index].id)

    def _update_actions(self) -> None:
        self._delete.configure(state="normal" if self._selected_media() else "disabled")

    # ---------------------------------------------------------------- events
    def _on_started(self, video_id: str, mode: str, title: str) -> None:
        self._status.configure(
            text=f"Téléchargement de « {short(title, 48)} » en cours…",
            fg=self.theme.c("text_muted"),
        )

    def update_playing(self, track_id: str | None) -> None:
        self._list.set_playing(track_id)

    def set_thumbnails(self, enabled: bool) -> None:
        self._list.set_thumbnails(enabled)

    def on_show(self) -> None:
        self.refresh()
