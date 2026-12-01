"""Persistent bottom player bar: title, transport controls, seek and volume.

The bar is built once and updated in place: no widget is recreated on each
position event, which keeps playback smooth at 4 updates per second.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, simpledialog

import customtkinter as ctk

from diora.domain.models import PlaybackState, PlaybackStatus, Track
from diora.services.playback_service import PlaybackService
from diora.services.playlist_service import PlaylistService
from diora.ui.format import format_position
from diora.ui.shortcuts import to_display
from diora.ui.theme import Theme
from diora.ui.widgets.elided_label import ElidedLabel
from diora.ui.widgets.icon_button import IconButton

BAR_HEIGHT = 84
SLIDER_RANGE = 1000


class PlayerBar(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        service: PlaybackService,
        playlists: PlaylistService | None = None,
        shortcuts: dict[str, str] | None = None,
    ) -> None:
        super().__init__(master, bg=theme.c("panel"), height=BAR_HEIGHT, bd=0, highlightthickness=0)
        self.theme = theme
        self._service = service
        self._playlists = playlists
        self._shortcuts = dict(shortcuts or {})
        self._menu: tk.Menu | None = None
        self._state = service.state
        self._duration = 0.0
        self._syncing = False
        self._seek_job: str | None = None
        self._compact = False
        self._live = False
        self._recording = service.is_recording

        # Equal thirds keep the transport centred in the window; the title area
        # still gets a minimum width so it never collapses.
        self.columnconfigure(0, weight=1, minsize=180)
        self.columnconfigure(1, weight=1)
        self.columnconfigure(2, weight=1)

        # A one pixel border on top, then the seek bar, then the controls.
        tk.Frame(self, bg=theme.c("border"), height=1).grid(
            row=0, column=0, columnspan=3, sticky="ew"
        )
        # --- progress -----------------------------------------------------
        self._progress = ctk.CTkSlider(
            self,
            from_=0,
            to=SLIDER_RANGE,
            height=16,
            fg_color=theme.c("slider_track"),
            progress_color=theme.c("accent"),
            button_color=theme.c("accent"),
            button_hover_color=theme.c("accent_hover"),
            command=self._on_seek,
            border_width=0,
        )
        self._progress.grid(row=1, column=0, columnspan=3, sticky="ew", padx=14, pady=(8, 0))

        # --- left: what is playing ---------------------------------------
        info = tk.Frame(self, bg=theme.c("panel"))
        info.grid(row=2, column=0, sticky="ew", padx=(18, 10), pady=(2, 10))
        info.columnconfigure(0, weight=1)
        self._title = ElidedLabel(info, theme, "Aucune lecture", size="body", weight="bold")
        self._title.grid(row=0, column=0, sticky="ew")
        self._subtitle = ElidedLabel(
            info, theme, "Choisissez une vidéo dans Recherche", size="small", color=theme.c("text_muted")
        )
        self._subtitle.grid(row=1, column=0, sticky="ew")

        self._add = IconButton(
            info,
            theme,
            "add",
            self._open_add_menu,
            size=32,
            tooltip="Ajouter à une playlist",
        )
        self._add.grid(row=0, column=1, rowspan=2, sticky="e", padx=(6, 0))

        # --- center: transport -------------------------------------------
        controls = tk.Frame(self, bg=theme.c("panel"))
        controls.grid(row=2, column=1, pady=(0, 8))
        self._prev = IconButton(
            controls,
            theme,
            "previous",
            service.previous,
            size=36,
            tooltip=self._hint("previous_track", "Précédent"),
        )
        self._prev.pack(side="left", padx=2)
        self._play = IconButton(
            controls,
            theme,
            "play",
            self._toggle,
            size=44,
            icon_size="icon_large",
            variant="accent",
            tooltip=self._hint("play_pause", "Lecture / pause"),
        )
        self._play.pack(side="left", padx=6)
        self._next = IconButton(
            controls,
            theme,
            "next",
            service.next,
            size=36,
            tooltip=self._hint("next_track", "Suivant"),
        )
        self._next.pack(side="left", padx=2)

        self._time = tk.Label(
            controls,
            text="0:00 / 0:00",
            font=theme.mono("small"),
            bg=theme.c("panel"),
            fg=theme.c("text_muted"),
            padx=12,
        )
        self._time.pack(side="left")

        # --- right: volume ------------------------------------------------
        self._volume_box = tk.Frame(self, bg=theme.c("panel"))
        self._volume_box.grid(row=2, column=2, sticky="e", padx=(6, 18), pady=(0, 8))
        self._mute = IconButton(
            self._volume_box,
            theme,
            "volume",
            service.toggle_mute,
            size=34,
            tooltip=self._hint("mute", "Couper le son"),
        )
        self._mute.pack(side="left")
        self._volume = ctk.CTkSlider(
            self._volume_box,
            from_=0,
            to=100,
            width=104,
            height=16,
            fg_color=theme.c("slider_track"),
            progress_color=theme.c("accent"),
            button_color=theme.c("accent"),
            button_hover_color=theme.c("accent_hover"),
            command=self._on_volume,
            border_width=0,
        )
        self._volume.pack(side="left", padx=(4, 0))
        self._volume.set(service.state.volume)

        self.update_state(service.state)

    # ------------------------------------------------------------------ state
    def update_state(self, state: PlaybackState) -> None:
        self._state = state
        self._duration = state.duration or (state.track.duration if state.track else 0.0) or 0.0
        self._live = state.track is not None and state.track.source == "radio"

        if state.track is None:
            self._title.set_text("Aucune lecture")
            self._subtitle.set_text("Choisissez un titre ou une radio")
            self._subtitle.set_color(self.theme.c("text_muted"))
        else:
            self._title.set_text(state.track.title)
            if state.status is PlaybackStatus.LOADING:
                self._subtitle.set_text("Chargement du flux...")
                self._subtitle.set_color(self.theme.c("text_muted"))
            elif state.status is PlaybackStatus.ERROR:
                self._subtitle.set_text(state.error or "Lecture impossible")
                self._subtitle.set_color(self.theme.c("danger"))
            else:
                channel = state.track.channel or (
                    "Radio" if self._live else "YouTube"
                )
                if self._recording:
                    self._subtitle.set_text(f"● Enregistrement · {channel}")
                    self._subtitle.set_color(self.theme.c("danger"))
                else:
                    self._subtitle.set_text(channel)
                    self._subtitle.set_color(self.theme.c("text_muted"))

        playing = state.status is PlaybackStatus.PLAYING
        self._play.set_icon("pause" if playing else "play")
        self._mute.set_icon("mute" if state.muted else "volume")
        self._add.configure(state="normal" if state.track is not None else "disabled")
        # A live stream has no timeline: the seek slider is disabled and the
        # clock shows "Direct" instead of a position that never advances.
        self._progress.configure(state="disabled" if self._live else "normal")
        self._set_time(state.position, self._duration)
        if not self._seek_job:
            self._set_slider(state.position, self._duration)

    def set_recording(self, recording: bool, path: str | None = None) -> None:
        self._recording = recording
        self.update_state(self._state)

    def update_position(self, position: float, duration: float) -> None:
        self._duration = duration or self._duration
        self._set_time(position, self._duration)
        if not self._seek_job and not self._live:
            self._set_slider(position, self._duration)

    # -------------------------------------------------------------- internals
    def _hint(self, action: str, label: str) -> str:
        """Tooltip text with the shortcut in force, customisable in Settings."""
        combo = self._shortcuts.get(action)
        return f"{label} ({to_display(combo)})" if combo else label

    def set_shortcuts(self, shortcuts: dict[str, str]) -> None:
        self._shortcuts = dict(shortcuts)
        for button, action, label in (
            (self._prev, "previous_track", "Précédent"),
            (self._play, "play_pause", "Lecture / pause"),
            (self._next, "next_track", "Suivant"),
            (self._mute, "mute", "Couper le son"),
        ):
            button.set_tooltip(self._hint(action, label))

    def _toggle(self) -> None:
        self._service.toggle()

    def _open_add_menu(self) -> None:
        """Offer the current track to one of the local playlists."""
        track = self._state.track
        if track is None or self._playlists is None:
            return
        # The previous menu is only destroyed here: on Windows Tk dispatches the
        # selected command *after* ``tk_popup`` returns, so destroying the menu
        # in a ``finally`` silently swallowed every click.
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
            disabledforeground=self.theme.c("text_muted"),
            bd=0,
            relief="flat",
        )
        playlists = self._playlists.all()
        if not playlists:
            menu.add_command(label="Aucune playlist", state="disabled")
        for playlist in playlists:
            mark = "  ✓" if any(item.id == track.id for item in playlist.tracks) else ""
            menu.add_command(
                label=f"{playlist.name}{mark}",
                command=lambda playlist_id=playlist.id: self._playlists.add_track(
                    playlist_id, track
                ),
            )
        menu.add_separator()
        menu.add_command(label="Nouvelle playlist…", command=lambda: self._create_and_add(track))
        self._menu = menu
        try:
            menu.tk_popup(
                self._add.winfo_rootx(),
                self._add.winfo_rooty() + self._add.winfo_height(),
            )
        finally:
            try:
                menu.grab_release()
            except tk.TclError:
                pass

    def _create_and_add(self, track: Track) -> None:
        if self._playlists is None:
            return
        name = simpledialog.askstring(
            "Nouvelle playlist", "Nom de la playlist :", parent=self
        )
        if name is None:
            return
        playlist = self._playlists.create(name)
        if playlist is None:
            messagebox.showinfo(
                "Playlist", "Le nom de la playlist ne peut pas être vide.", parent=self
            )
            return
        self._playlists.add_track(playlist.id, track)

    def _set_slider(self, position: float, duration: float) -> None:
        if duration <= 0:
            value = 0.0
        else:
            value = max(0.0, min(1.0, position / duration)) * SLIDER_RANGE
        self._syncing = True
        try:
            self._progress.set(value)
        finally:
            self._syncing = False

    def _set_time(self, position: float, duration: float) -> None:
        if self._live:
            self._time.configure(text="Direct")
            return
        self._time.configure(text=f"{format_position(position)} / {format_position(duration)}")

    def _on_seek(self, value: float) -> None:
        if self._syncing or self._live:
            return
        position = (float(value) / SLIDER_RANGE) * self._duration
        self._set_time(position, self._duration)
        if self._seek_job:
            try:
                self.after_cancel(self._seek_job)
            except tk.TclError:
                pass
        self._seek_job = self.after(140, lambda: self._commit_seek(position))

    def _commit_seek(self, position: float) -> None:
        self._seek_job = None
        self._service.seek_absolute(position)

    def _on_volume(self, value: float) -> None:
        self._service.set_volume(int(round(float(value))))

    def sync_volume(self, volume: int, muted: bool) -> None:
        self._volume.set(volume)
        self._mute.set_icon("mute" if muted else "volume")

    def set_compact(self, compact: bool) -> None:
        self._compact = compact
        # Only the clock is dropped: the volume slider stays reachable, it still
        # fits in a narrow window.
        if compact:
            self._time.pack_forget()
        elif not self._time.winfo_ismapped():
            self._time.pack(side="left")
