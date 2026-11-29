"""Persistent bottom player bar: title, transport controls, seek and volume.

The bar is built once and updated in place: no widget is recreated on each
position event, which keeps playback smooth at 4 updates per second.
"""

from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from diora.domain.models import PlaybackState, PlaybackStatus
from diora.services.playback_service import PlaybackService
from diora.ui.format import format_position
from diora.ui.theme import Theme
from diora.ui.widgets.elided_label import ElidedLabel
from diora.ui.widgets.icon_button import IconButton

BAR_HEIGHT = 84
SLIDER_RANGE = 1000


class PlayerBar(tk.Frame):
    def __init__(self, master: tk.Misc, theme: Theme, service: PlaybackService) -> None:
        super().__init__(master, bg=theme.c("panel"), height=BAR_HEIGHT, bd=0, highlightthickness=0)
        self.theme = theme
        self._service = service
        self._state = service.state
        self._duration = 0.0
        self._syncing = False
        self._seek_job: str | None = None
        self._compact = False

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

        # --- center: transport -------------------------------------------
        controls = tk.Frame(self, bg=theme.c("panel"))
        controls.grid(row=2, column=1, pady=(0, 8))
        self._prev = IconButton(controls, theme, "previous", service.previous, size=36, tooltip="Précédent (Ctrl+flèche gauche)")
        self._prev.pack(side="left", padx=2)
        self._play = IconButton(
            controls,
            theme,
            "play",
            self._toggle,
            size=44,
            icon_size="icon_large",
            variant="accent",
            tooltip="Lecture / pause (Espace)",
        )
        self._play.pack(side="left", padx=6)
        self._next = IconButton(controls, theme, "next", service.next, size=36, tooltip="Suivant (Ctrl+flèche droite)")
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
        self._mute = IconButton(self._volume_box, theme, "volume", service.toggle_mute, size=34, tooltip="Couper le son (Ctrl+M)")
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

        if state.track is None:
            self._title.set_text("Aucune lecture")
            self._subtitle.set_text("Choisissez une vidéo dans Recherche")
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
                channel = state.track.channel or "YouTube"
                self._subtitle.set_text(channel)
                self._subtitle.set_color(self.theme.c("text_muted"))

        playing = state.status is PlaybackStatus.PLAYING
        self._play.set_icon("pause" if playing else "play")
        self._mute.set_icon("mute" if state.muted else "volume")
        self._set_time(state.position, self._duration)
        if not self._seek_job:
            self._set_slider(state.position, self._duration)

    def update_position(self, position: float, duration: float) -> None:
        self._duration = duration or self._duration
        self._set_time(position, self._duration)
        if not self._seek_job:
            self._set_slider(position, self._duration)

    # -------------------------------------------------------------- internals
    def _toggle(self) -> None:
        self._service.toggle()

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
        self._time.configure(text=f"{format_position(position)} / {format_position(duration)}")

    def _on_seek(self, value: float) -> None:
        if self._syncing:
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
        if compact:
            self._time.pack_forget()
            self._volume.pack_forget()
        else:
            if not self._time.winfo_ismapped():
                self._time.pack(side="left")
            if not self._volume.winfo_ismapped():
                self._volume.pack(side="left", padx=(4, 0))
