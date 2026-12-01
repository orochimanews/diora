"""Radio tab: search stations, favourites, play and record the live stream.

The catalogue search and the favourite list are two independent panes, so a
station can be found on the right and kept on the left. Playback itself uses the
global player bar: clicking a station puts the visible list in the queue, and
the play/pause button, the keyboard shortcuts and the volume are the same as for
YouTube tracks.

Recording is a radio-only action: the button is enabled while a radio plays and
writes mpv's live stream into ``data/recordings`` (see ``RadioService``).
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from pathlib import Path

import customtkinter as ctk

from diora.domain.models import PlaybackState, PlaybackStatus, Track
from diora.services.radio_service import RadioService
from diora.services.thumbnail_service import ThumbnailService
from diora.ui.bridge import UiBridge
from diora.ui.format import short
from diora.ui.theme import Theme
from diora.ui.widgets.elided_label import ElidedLabel
from diora.ui.widgets.icon_button import IconButton, Tooltip
from diora.ui.widgets.track_row import TrackList

DEFAULT_COUNTRY = "Tous les pays"
DEFAULT_LANGUAGE = "Toutes les langues"
DEFAULT_TAG = "Toutes les catégories"

# Pinned menu labels: the catalogue uses English names, but France and Japan
# are shown in French and placed first so they are easy to find.
COUNTRY_LABELS = {"Japan": "Japon"}
LANGUAGE_LABELS = {"french": "Français", "japanese": "Japonais"}


def _capitalized(name: str) -> str:
    return name.title() if name else name


def _country_label(name: str) -> str:
    return COUNTRY_LABELS.get(name, name)


def _language_label(name: str) -> str:
    return LANGUAGE_LABELS.get(name, _capitalized(name))


def _ensure_values(values: list[str], pinned: tuple[str, ...]) -> list[str]:
    """Add pinned raw values when the API top-N list does not contain them."""
    result = list(values)
    known = {value.casefold() for value in result}
    for value in pinned:
        if value.casefold() not in known:
            result.append(value)
            known.add(value.casefold())
    return result


class RadioView(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        service: RadioService,
        bridge: UiBridge,
        on_play: Callable[[Track, list[Track], int], None],
        *,
        thumbnails: ThumbnailService | None = None,
        show_thumbnails: bool = False,
        on_open_recordings: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(master, bg=theme.c("bg"), bd=0, highlightthickness=0)
        self.theme = theme
        self._service = service
        self._on_play = on_play
        self._state: PlaybackState | None = None
        self._recording = False
        self._recording_path: str | None = None
        self._menu: tk.Menu | None = None
        self._syncing_filters = False
        self._initial_loaded = False
        self._country_map: dict[str, str] = {}
        self._language_map: dict[str, str] = {}
        self._tag_map: dict[str, str] = {}

        self.columnconfigure(0, weight=1)
        self.rowconfigure(4, weight=1)

        # --- search -------------------------------------------------------
        bar = tk.Frame(self, bg=theme.c("bg"))
        bar.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 6))
        bar.columnconfigure(0, weight=1)

        self._entry = ctk.CTkEntry(
            bar,
            placeholder_text="Rechercher une radio (nom, genre, mot-clé...)",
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

        IconButton(
            bar,
            theme,
            "search",
            self.search,
            size=42,
            variant="accent",
            tooltip="Chercher une radio (Entrée)",
        ).grid(row=0, column=1, padx=(8, 0))

        # --- filters ------------------------------------------------------
        filters = tk.Frame(self, bg=theme.c("bg"))
        filters.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 6))
        self._country = self._filter_menu(filters, DEFAULT_COUNTRY, 152)
        self._country.grid(row=0, column=0, sticky="w")
        Tooltip(self._country, "Filtrer par pays (les plus représentés)")
        self._language = self._filter_menu(filters, DEFAULT_LANGUAGE, 152)
        self._language.grid(row=0, column=1, padx=(8, 0))
        Tooltip(self._language, "Filtrer par langue (les plus utilisées)")
        self._tag = self._filter_menu(filters, DEFAULT_TAG, 168)
        self._tag.grid(row=0, column=2, padx=(8, 0))
        Tooltip(self._tag, "Filtrer par catégorie / tag (les plus utilisés)")
        self._popular = ctk.CTkButton(
            filters,
            text="Populaires",
            font=theme.font("small", "bold"),
            height=34,
            width=108,
            corner_radius=8,
            fg_color=theme.c("panel_alt"),
            hover_color=theme.c("panel_hover"),
            text_color=theme.c("text"),
            command=self._show_popular,
        )
        self._popular.grid(row=0, column=3, padx=(8, 0))
        Tooltip(self._popular, "Afficher les stations les plus écoutées")
        self._clear_filters = IconButton(
            filters,
            theme,
            "remove",
            self._reset_filters,
            size=34,
            variant="danger",
            tooltip="Effacer la recherche et les filtres",
        )
        self._clear_filters.grid(row=0, column=4, padx=(6, 0))

        self._status = tk.Label(
            self,
            text=(
                "Cherchez une radio puis cliquez pour l'écouter. "
                "Clic droit : favoris."
            ),
            font=theme.font("small"),
            bg=theme.c("bg"),
            fg=theme.c("text_muted"),
            anchor="w",
        )
        self._status.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 6))

        # --- live strip: what plays, record and favourite it ---------------
        live = tk.Frame(self, bg=theme.c("panel"), bd=0, highlightthickness=0)
        live.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 8))
        live.columnconfigure(0, weight=1)

        self._live = ElidedLabel(
            live,
            theme,
            "Aucune radio en lecture",
            size="body",
            weight="bold",
            background=theme.c("panel"),
        )
        self._live.grid(row=0, column=0, sticky="ew", padx=(12, 8), pady=10)

        self._now_heart = IconButton(
            live,
            theme,
            "heart_outline",
            self._toggle_playing_favorite,
            size=34,
            tooltip="Ajouter ou retirer la radio en cours des favoris",
        )
        self._now_heart.grid(row=0, column=1, padx=(0, 4), pady=6)

        self._folder = IconButton(
            live,
            theme,
            "folder",
            on_open_recordings or (lambda: None),
            size=34,
            tooltip="Ouvrir le dossier des enregistrements",
        )
        self._folder.grid(row=0, column=2, padx=(0, 4), pady=6)
        if on_open_recordings is None:
            self._folder.configure(state="disabled")

        self._record = ctk.CTkButton(
            live,
            text="● Enregistrer",
            font=theme.font("small", "bold"),
            height=34,
            width=150,
            corner_radius=8,
            fg_color=theme.c("panel_alt"),
            hover_color=theme.c("panel_hover"),
            text_color=theme.c("danger"),
            command=self._toggle_recording,
        )
        self._record.grid(row=0, column=3, padx=(0, 12), pady=6)
        Tooltip(self._record, f"Enregistrer le flux dans {service.recordings_dir}")

        # --- favourites and results ---------------------------------------
        content = tk.Frame(self, bg=theme.c("bg"))
        content.grid(row=4, column=0, sticky="nsew", padx=16, pady=(0, 4))
        content.columnconfigure(0, weight=0, minsize=290)
        content.columnconfigure(1, weight=1)
        content.rowconfigure(1, weight=1)

        favorites = tk.Frame(content, bg=theme.c("bg"))
        favorites.grid(row=0, column=0, rowspan=2, sticky="nsew", padx=(0, 10))
        favorites.columnconfigure(0, weight=1)
        favorites.rowconfigure(1, weight=1)
        fav_header = tk.Frame(favorites, bg=theme.c("bg"))
        fav_header.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        fav_header.columnconfigure(0, weight=1)
        tk.Label(
            fav_header,
            text="Radios favorites",
            font=theme.font("title", "bold"),
            bg=theme.c("bg"),
            fg=theme.c("text"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        self._remove_favorite = IconButton(
            fav_header,
            theme,
            "remove",
            self._remove_selected_favorite,
            size=32,
            variant="danger",
            tooltip="Retirer des favoris",
        )
        self._remove_favorite.grid(row=0, column=1, sticky="e")

        self._favorites = TrackList(
            favorites,
            theme,
            self._play_favorite,
            on_select=lambda _index: self._update_actions(),
            on_context=self._favorite_context,
            empty_text=(
                "Aucune radio favorite.\n"
                "Cherchez une radio puis cliquez sur le cœur ou faites un clic droit."
            ),
            empty_wraplength=240,
            thumbnails=thumbnails,
            bridge=bridge,
            show_thumbnails=show_thumbnails,
        )
        self._favorites.canvas.configure(width=272)
        self._favorites.grid(row=1, column=0, sticky="nsew")

        results = tk.Frame(content, bg=theme.c("bg"))
        results.grid(row=0, column=1, rowspan=2, sticky="nsew")
        results.columnconfigure(0, weight=1)
        results.rowconfigure(1, weight=1)
        res_header = tk.Frame(results, bg=theme.c("bg"))
        res_header.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        res_header.columnconfigure(0, weight=1)
        tk.Label(
            res_header,
            text="Résultats",
            font=theme.font("title", "bold"),
            bg=theme.c("bg"),
            fg=theme.c("text"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        self._add_favorite = IconButton(
            res_header,
            theme,
            "heart_outline",
            self._toggle_selected_favorite,
            size=32,
            tooltip="Ajouter ou retirer le résultat sélectionné des favoris",
        )
        self._add_favorite.grid(row=0, column=1, sticky="e")

        self._results = TrackList(
            results,
            theme,
            self._play_result,
            on_select=lambda _index: self._update_actions(),
            on_context=self._result_context,
            empty_text="Cherchez une radio pour commencer.",
            thumbnails=thumbnails,
            bridge=bridge,
            show_thumbnails=show_thumbnails,
        )
        self._results.grid(row=1, column=0, sticky="nsew")

        bridge.on("radio.started", self._on_started)
        bridge.on("radio.completed", self._on_completed)
        bridge.on("radio.failed", self._on_failed)
        bridge.on("radio.filters_ready", self._on_filters_ready)
        bridge.on("radio.favorites_changed", self.refresh)
        bridge.on("player.state", self.update_state)
        bridge.on("player.recording", self.set_recording)

        self.refresh()
        self._update_actions()

    # ------------------------------------------------------------------ search
    def search(self, query: str | None = None) -> None:
        text = (query if query is not None else self._entry.get()).strip()
        self._initial_loaded = True
        country, language, tag = self._filter_values()
        self._service.search(
            text,
            country=country,
            language=language,
            tag=tag,
        )

    def focus_entry(self) -> None:
        self._entry.focus_set()
        self._entry.select_range(0, "end")

    def _focus_results(self) -> str:
        self._results.focus_first()
        return "break"

    # ----------------------------------------------------------------- filters
    def _filter_menu(
        self, parent: tk.Misc, default: str, width: int
    ) -> ctk.CTkOptionMenu:
        menu = ctk.CTkOptionMenu(
            parent,
            values=[default],
            width=width,
            height=34,
            font=self.theme.font("small"),
            dropdown_font=self.theme.font("small"),
            fg_color=self.theme.c("panel_alt"),
            button_color=self.theme.c("panel_alt"),
            button_hover_color=self.theme.c("panel_hover"),
            text_color=self.theme.c("text"),
            dropdown_fg_color=self.theme.c("panel_alt"),
            dropdown_hover_color=self.theme.c("panel_hover"),
            dropdown_text_color=self.theme.c("text"),
            corner_radius=8,
            command=lambda _value: self._filter_changed(),
        )
        menu.set(default)
        return menu

    def _filter_values(self) -> tuple[str, str, str]:
        return (
            self._country_map.get(self._country.get(), ""),
            self._language_map.get(self._language.get(), ""),
            self._tag_map.get(self._tag.get(), ""),
        )

    def _active_filter_text(self) -> str:
        values: list[str] = []
        if self._country.get() != DEFAULT_COUNTRY:
            values.append(self._country.get())
        if self._language.get() != DEFAULT_LANGUAGE:
            values.append(self._language.get())
        if self._tag.get() != DEFAULT_TAG:
            values.append(self._tag.get())
        return " · ".join(values)

    def _filter_changed(self) -> None:
        if self._syncing_filters:
            return
        self.search()

    def _show_popular(self) -> None:
        """Load the most listened stations, keeping the active filters."""
        self._entry.delete(0, "end")
        self.search()

    def _reset_filters(self) -> None:
        self._entry.delete(0, "end")
        self._syncing_filters = True
        try:
            self._country.set(DEFAULT_COUNTRY)
            self._language.set(DEFAULT_LANGUAGE)
            self._tag.set(DEFAULT_TAG)
        finally:
            self._syncing_filters = False
        self.search()

    def _on_filters_ready(
        self,
        countries: list[str],
        languages: list[str],
        tags: list[str],
    ) -> None:
        self._syncing_filters = True
        try:
            countries = _ensure_values(countries, ("France", "Japan"))
            languages = _ensure_values(languages, ("french", "japanese"))
            self._set_filter_options(
                self._country,
                DEFAULT_COUNTRY,
                countries,
                self._country_map,
                _country_label,
                priority=("France", "Japon"),
            )
            self._set_filter_options(
                self._language,
                DEFAULT_LANGUAGE,
                languages,
                self._language_map,
                _language_label,
                priority=("Français", "Japonais"),
            )
            self._set_filter_options(
                self._tag, DEFAULT_TAG, tags, self._tag_map, lambda value: value
            )
        finally:
            self._syncing_filters = False

    @staticmethod
    def _set_filter_options(
        menu: ctk.CTkOptionMenu,
        default: str,
        values: list[str],
        mapping: dict[str, str],
        display: Callable[[str], str],
        priority: tuple[str, ...] = (),
    ) -> None:
        current = menu.get()
        mapping.clear()
        mapping[default] = ""
        options = [default]
        seen: set[str] = set()
        for value in values:
            text = display(value)
            if not text or text in seen:
                continue
            seen.add(text)
            mapping[text] = value
            options.append(text)
        ordered = [label for label in priority if label in mapping]
        if ordered:
            rest = [option for option in options[1:] if option not in ordered]
            options = [default, *ordered, *rest]
        menu.configure(values=options)
        menu.set(current if current in options else default)

    # ------------------------------------------------------------------ events
    def _on_started(self, query: str) -> None:
        if query:
            text = f"Recherche de « {query[:48]} »..."
        elif self._active_filter_text():
            text = "Chargement des stations filtrées..."
        else:
            text = "Chargement des stations populaires..."
        self._status.configure(text=text, fg=self.theme.c("text_muted"))

    def _on_completed(self, query: str, tracks: list[Track], cached: bool = False) -> None:
        if not tracks and query:
            self._results.set_empty_text(f"Aucune radio pour « {query[:40]} ».")
        elif not tracks and self._active_filter_text():
            self._results.set_empty_text("Aucune station pour ces filtres.")
        elif not tracks:
            self._results.set_empty_text("Aucune station disponible pour le moment.")
        else:
            self._results.set_empty_text("Cherchez une radio pour commencer.")
        self._results.set_tracks(tracks, trailing=lambda _track: "Direct")
        if not tracks:
            message = (
                "Aucune radio. Essayez d'autres mots ou filtres."
                if query or self._active_filter_text()
                else "Aucune station disponible pour le moment."
            )
            self._status.configure(text=message, fg=self.theme.c("text_muted"))
            return
        suffix = " (cache)" if cached else ""
        if query:
            base = f"{len(tracks)} résultats{suffix} pour « {query[:32]} »"
        elif self._active_filter_text():
            base = f"{len(tracks)} stations{suffix}"
        else:
            base = f"{len(tracks)} stations populaires{suffix}"
        filters = self._active_filter_text()
        if filters:
            base += f" · {short(filters, 48)}"
        self._status.configure(
            text=f"{base} · Entrée pour écouter, clic droit pour les favoris",
            fg=self.theme.c("text_muted"),
        )
        self._results.select(0)
        self._update_actions()

    def _on_failed(self, query: str, message: str) -> None:
        self._status.configure(text=message, fg=self.theme.c("danger"))

    def set_recording(self, recording: bool, path: str | None = None) -> None:
        was_recording = self._recording
        self._recording = recording
        self._recording_path = path
        if self._state is not None:
            self.update_state(self._state)
        if recording:
            self._status.configure(
                text=f"Enregistrement en cours : {path or ''}", fg=self.theme.c("danger")
            )
        elif was_recording:
            name = Path(self._recording_path).name if self._recording_path else ""
            self._status.configure(
                text=f"Enregistrement terminé : {name}" if name else "Enregistrement terminé.",
                fg=self.theme.c("text_muted"),
            )

    # ------------------------------------------------------------------- state
    def update_state(self, state: PlaybackState) -> None:
        self._state = state
        track = state.track
        is_radio = track is not None and track.source == "radio"

        if is_radio and track is not None:
            label = f"En direct · {track.title}"
            self._live.set_text(label)
            self._live.set_color(
                self.theme.c("accent")
                if state.status in (PlaybackStatus.PLAYING, PlaybackStatus.PAUSED)
                else self.theme.c("text_muted")
            )
            self._sync_now_heart()
            self._now_heart.configure(state="normal")
        else:
            self._live.set_text("Aucune radio en lecture")
            self._live.set_color(self.theme.c("text_muted"))
            self._sync_now_heart()
            self._now_heart.configure(state="disabled")

        can_record = is_radio and (
            state.status in (PlaybackStatus.PLAYING, PlaybackStatus.PAUSED)
            or self._recording
        )
        self._record.configure(state="normal" if can_record else "disabled")
        self._update_record_button()

    def _update_record_button(self) -> None:
        self._record.configure(
            text="■ Arrêter" if self._recording else "● Enregistrer",
            text_color=self.theme.c("danger"),
        )

    # ----------------------------------------------------------------- actions
    def _toggle_recording(self) -> None:
        self._service.toggle_recording()

    def _toggle_playing_favorite(self) -> None:
        track = self._state.track if self._state is not None else None
        if track is None or track.source != "radio":
            return
        self._service.toggle_favorite(track)

    def _toggle_selected_favorite(self) -> None:
        track = self._selected_result()
        if track is None:
            return
        self._service.toggle_favorite(track)

    def _remove_selected_favorite(self) -> None:
        index = self._favorites.selected_index()
        if index is None:
            return
        track = self._favorites.tracks()[index]
        self._service.remove_favorite(track.id)
        self._update_actions()

    # ------------------------------------------------------------- right-click
    def _result_context(self, track: Track, _index: int, event: tk.Event) -> None:
        favorite = self._service.is_favorite(track.id)
        label = "Retirer des favoris" if favorite else "Ajouter aux favoris"
        self._menu_at(event, label, lambda: self._service.toggle_favorite(track))

    def _favorite_context(self, track: Track, _index: int, event: tk.Event) -> None:
        self._menu_at(event, "Retirer des favoris", lambda: self._service.remove_favorite(track.id))

    def _menu_at(self, event: tk.Event, label: str, command: Callable[[], object]) -> None:
        # The menu is destroyed on the next right-click: on Windows Tk dispatches
        # the chosen command after ``tk_popup`` returns, so a ``finally`` destroy
        # would swallow the click (same reason as the playlist menu).
        if self._menu is not None:
            try:
                self._menu.destroy()
            except tk.TclError:
                pass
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
        menu.add_command(label=label, command=command)
        self._menu = menu
        try:
            menu.tk_popup(event.x_root, event.y_root)
        except tk.TclError:
            pass

    def _selected_result(self) -> Track | None:
        index = self._results.selected_index()
        if index is None:
            return None
        tracks = self._results.tracks()
        return tracks[index] if index < len(tracks) else None

    # ------------------------------------------------------------------- lists
    def refresh(self) -> None:
        favorites = self._service.favorites()
        self._favorites.set_tracks(favorites, trailing=lambda _track: "Direct")
        self._sync_now_heart()
        self._update_actions()

    def _sync_now_heart(self) -> None:
        track = self._state.track if self._state is not None else None
        favorite = (
            track is not None
            and track.source == "radio"
            and self._service.is_favorite(track.id)
        )
        self._set_heart(self._now_heart, favorite)

    def _update_actions(self) -> None:
        selected = self._selected_result()
        self._add_favorite.configure(state="normal" if selected is not None else "disabled")
        self._set_heart(
            self._add_favorite,
            selected is not None and self._service.is_favorite(selected.id),
        )
        favorite_index = self._favorites.selected_index()
        self._remove_favorite.configure(state="normal" if favorite_index is not None else "disabled")

    @staticmethod
    def _set_heart(button: IconButton, favorite: bool) -> None:
        button.set_icon("heart" if favorite else "heart_outline")

    # -------------------------------------------------------------------- play
    def _play_favorite(self, track: Track, index: int) -> None:
        self._on_play(track, self._favorites.tracks(), index)

    def _play_result(self, track: Track, index: int) -> None:
        self._on_play(track, self._results.tracks(), index)

    def update_playing(self, track_id: str | None) -> None:
        self._favorites.set_playing(track_id)
        self._results.set_playing(track_id)

    def set_thumbnails(self, enabled: bool) -> None:
        self._favorites.set_thumbnails(enabled)
        self._results.set_thumbnails(enabled)

    def on_show(self) -> None:
        self._service.load_filters()
        if not self._initial_loaded:
            self._initial_loaded = True
            self.search()
        # Do not steal the keyboard while a radio plays: Space must keep
        # toggling playback instead of typing into the search field.
        playing_radio = (
            self._state is not None
            and self._state.track is not None
            and self._state.track.source == "radio"
        )
        if not playing_radio:
            self.focus_entry()
