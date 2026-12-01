"""Video panel: the widget mpv draws into when the user plays a video.

mpv does not share our toolkit: it renders into a child window of the OS, which
we point at ``surface`` (``--wid``). That means the movie is *inside* Diora, with
our own controls under it, and mpv handles scaling/letterboxing on a black
background. The title strip above the picture stays ours, so the panel still
makes sense when nothing is loaded.
"""

from __future__ import annotations

import tkinter as tk

from diora.domain.models import PlaybackState, PlaybackStatus
from diora.ui import icons
from diora.ui.theme import Theme
from diora.ui.widgets.elided_label import ElidedLabel

HEADER_HEIGHT = 34
IDLE_TEXT = "Sélectionnez un titre puis lancez la lecture"
BLACK = "#000000"


class VideoStage(tk.Frame):
    def __init__(self, master: tk.Misc, theme: Theme) -> None:
        super().__init__(master, bg=theme.c("panel"), bd=0, highlightthickness=0)
        self.theme = theme
        self.visible = False
        # The stage has a height set by the window: children must fill it
        # instead of dictating it (16:9 height is computed in MainWindow).
        self.grid_propagate(False)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        header = tk.Frame(self, bg=theme.c("panel"), height=HEADER_HEIGHT)
        header.grid(row=0, column=0, sticky="ew", padx=12)
        header.grid_propagate(False)
        header.columnconfigure(1, weight=1)

        tk.Label(
            header,
            text=icons.icon("video"),
            font=theme.icon_font("small"),
            bg=theme.c("panel"),
            fg=theme.c("accent"),
        ).grid(row=0, column=0, padx=(0, 6))
        self._title = ElidedLabel(
            header, theme, "Aucune vidéo", size="small", color=theme.c("text_muted")
        )
        self._title.grid(row=0, column=1, sticky="ew")

        self.surface_frame = tk.Frame(self, bg=BLACK, bd=0, highlightthickness=0)
        self.surface_frame.grid(row=1, column=0, sticky="nsew")
        self._hint = tk.Label(
            self.surface_frame,
            text=IDLE_TEXT,
            font=theme.font("small"),
            bg=BLACK,
            fg=theme.c("text_muted"),
            wraplength=420,
            justify="center",
        )
        self._hint.place(relx=0.5, rely=0.5, anchor="center")
        self.surface_frame.bind("<Configure>", self._on_surface_configure, add="+")

    # ------------------------------------------------------------------ api
    def surface(self) -> int:
        """OS window handle mpv embeds its video output into."""
        return int(self.surface_frame.winfo_id())

    def set_visible(self, visible: bool) -> None:
        self.visible = visible
        if visible:
            self.grid()
        else:
            self.grid_remove()

    def set_state(self, state: PlaybackState) -> None:
        if state.track is None:
            text, color = "Aucune vidéo", self.theme.c("text_muted")
        elif state.status is PlaybackStatus.LOADING:
            text, color = "Préparation de la vidéo...", self.theme.c("text_muted")
        elif state.status is PlaybackStatus.ERROR:
            text, color = state.error or "Vidéo indisponible", self.theme.c("danger")
        else:
            text, color = state.track.title, self.theme.c("text")
        self._title.set_text(text)
        self._title.set_color(color)

    def _on_surface_configure(self, event: tk.Event) -> None:
        # Keep the idle hint inside the panel whatever the window size.
        self._hint.configure(wraplength=max(160, int(event.width) - 48))
