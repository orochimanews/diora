"""Search view: query box, live status, results list."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

import customtkinter as ctk

from diora.domain.models import MediaMode, Track
from diora.services.search_service import SearchService
from diora.services.thumbnail_service import ThumbnailService
from diora.ui.bridge import UiBridge
from diora.ui.theme import Theme
from diora.ui.widgets.icon_button import IconButton
from diora.ui.widgets.track_row import TrackList


class SearchView(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        service: SearchService,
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
        self._last_query = ""

        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        bar = tk.Frame(self, bg=theme.c("bg"))
        bar.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 6))
        bar.columnconfigure(0, weight=1)

        self._entry = ctk.CTkEntry(
            bar,
            placeholder_text="Rechercher une vidéo, une musique, un artiste...",
            height=42,
            font=theme.font("body"),
            fg_color=theme.c("panel"),
            border_color=theme.c("border"),
            text_color=theme.c("text"),
            placeholder_text_color=theme.c("text_muted"),
            corner_radius=10,
        )
        self._entry.grid(row=0, column=0, sticky="ew")
        self._entry.bind("<Return>", lambda _e: self.search())
        self._entry.bind("<KP_Enter>", lambda _e: self.search())
        self._entry.bind("<Down>", lambda _e: self._focus_results())
        self._entry.bind("<Up>", lambda _e: self._focus_results())

        self._button = IconButton(
            bar,
            theme,
            "search",
            self.search,
            size=42,
            variant="accent",
            tooltip="Rechercher (Entree)",
        )
        self._button.grid(row=0, column=1, padx=(8, 0))

        self._status = tk.Label(
            self,
            text="Ctrl+2 pour revenir ici. Entrée pour chercher.",
            font=theme.font("small"),
            bg=theme.c("bg"),
            fg=theme.c("text_muted"),
            anchor="w",
        )
        self._status.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 6))

        self._results = TrackList(
            self,
            theme,
            self._play_result,
            on_download=on_download,
            empty_text="Cherchez une vidéo pour commencer.",
            thumbnails=thumbnails,
            bridge=bridge,
            show_thumbnails=show_thumbnails,
        )
        self._results.grid(row=2, column=0, sticky="nsew", padx=10, pady=(0, 4))

        bridge.on("search.started", self._on_started)
        bridge.on("search.completed", self._on_completed)
        bridge.on("search.failed", self._on_failed)
        self._results.set_tracks([])

    # ----------------------------------------------------------------- queries
    def search(self, query: str | None = None) -> None:
        text = (query if query is not None else self._entry.get()).strip()
        if not text:
            self.focus_entry()
            self._status.configure(text="Tapez un titre puis Entrée.", fg=self.theme.c("text_muted"))
            return
        self._last_query = text
        self._service.search(text)

    def focus_entry(self) -> None:
        self._entry.focus_set()
        self._entry.select_range(0, "end")

    # ------------------------------------------------------------------ events
    def _on_started(self, query: str) -> None:
        self._status.configure(text=f"Recherche de « {query[:48]} »...", fg=self.theme.c("text_muted"))

    def _on_completed(self, query: str, tracks: list[Track], cached: bool = False) -> None:
        if not tracks:
            self._results.set_empty_text(f"Aucun résultat pour « {query[:40]} ».")
        else:
            self._results.set_empty_text("Cherchez une vidéo pour commencer.")
        self._results.set_tracks(tracks)
        if not tracks:
            self._status.configure(text="Aucun résultat. Essayez d'autres mots.", fg=self.theme.c("text_muted"))
            return
        suffix = " (cache)" if cached else ""
        self._status.configure(
            text=f"{len(tracks)} résultats{suffix} · Entrée pour lire, flèches pour choisir",
            fg=self.theme.c("text_muted"),
        )
        # Keep the typing focus in the entry; pressing Down moves into the list.
        self._results.select(0)

    def _focus_results(self) -> str:
        self._results.focus_first()
        return "break"

    def _on_failed(self, query: str, message: str) -> None:
        self._status.configure(text=message, fg=self.theme.c("danger"))

    # ------------------------------------------------------------------- play
    def _play_result(self, track: Track, index: int) -> None:
        self._on_play(track, self._results.tracks(), index)

    def update_playing(self, track_id: str | None) -> None:
        self._results.set_playing(track_id)

    def set_thumbnails(self, enabled: bool) -> None:
        self._results.set_thumbnails(enabled)

    def on_show(self) -> None:
        self.focus_entry()
