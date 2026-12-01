"""Main window: builds the shell, switches tabs, owns the shortcuts."""

from __future__ import annotations

import logging
import time
import tkinter as tk
from pathlib import Path

import customtkinter as ctk

from diora.app import AppContext, is_frozen, open_in_explorer, update_ytdlp
from diora.domain.models import LocalMedia, MediaMode, PlaybackState, Track
from diora.ui.bridge import UiBridge
from diora.ui.dialogs.settings_dialog import SettingsDialog
from diora.ui.nav_bar import NAV_HEIGHT, NavBar
from diora.ui.player_bar import BAR_HEIGHT, PlayerBar
from diora.ui.shortcuts import ShortcutRegistry, is_text_input, to_display
from diora.ui.theme import Theme, apply
from diora.ui.toast import ToastManager
from diora.ui.views import (
    AccountView,
    HistoryView,
    LocalView,
    PlaylistsView,
    RadioView,
    SearchView,
)
from diora.ui.widgets.related_panel import RelatedPanel
from diora.ui.widgets.video_stage import HEADER_HEIGHT, VideoStage
from diora.ui.window_utils import set_dark_titlebar, to_logical, window_scaling, work_area

logger = logging.getLogger(__name__)

TABS = (
    ("playlists", "Playlists", "list"),
    ("search", "Recherche", "search"),
    ("radio", "Radio", "globe"),
    ("history", "Historique", "history"),
    ("account", "Compte", "account"),
    ("local", "Local", "folder"),
)
MIN_WIDTH = 780
MIN_HEIGHT = 520
COMPACT_WIDTH = 1060

# Startup presets, in logical units (CustomTkinter scales geometry strings).
# ``small`` still fits the navigation bar and the player bar without hiding
# anything: it sits just above the minimum size.
WINDOW_PRESETS: dict[str, tuple[int, int]] = {
    "large": (1100, 760),
    "medium": (980, 690),
    "small": (860, 600),
}


class MainWindow:
    def __init__(self, ctx: AppContext) -> None:
        self.ctx = ctx
        self._closing = False
        self._active_tab = "playlists"
        self._compact: bool | None = None
        self._current_track_id: str | None = None
        self._settings_dialog: SettingsDialog | None = None
        self._shortcuts: ShortcutRegistry | None = None
        self._resize_job: str | None = None

        # Scaling must be configured before the window exists: CustomTkinter
        # re-applies min/max sizes to existing windows and that would override
        # the restored geometry right after startup.
        apply(ctx.theme)

        root = ctk.CTk()
        self.root = root
        root.withdraw()
        root.title("Diora")
        root.minsize(MIN_WIDTH, MIN_HEIGHT)
        root.configure(fg_color=ctx.theme.c("bg"))
        self._set_icon()
        set_dark_titlebar(root, ctx.theme.mode == "dark")
        self._restore_geometry()

        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Escape>", self._on_escape)
        root.bind("<Configure>", self._on_configure)

        self.bridge = UiBridge(root, ctx.bus)
        self._build()
        self.bridge.start()
        self._install_shortcuts()
        self._apply_global_hotkey()
        # Build while hidden, then show once: no flicker, no resizing after the
        # first frame (which used to leave the player bar out of view).
        root.update_idletasks()
        self._restore_geometry()
        # CTk.mainloop() re-applies the titlebar colour only while its private
        # ``_window_exists`` flag is False, and that routine withdraws the
        # window before skipping deiconify (we withdrew it ourselves), which
        # used to leave Diora running with no visible window. update() marks the
        # window as existing while it is still hidden, so mainloop leaves it be.
        root.update()
        root.deiconify()
        root.update_idletasks()
        # CustomTkinter re-applies its own size when the window is mapped for the
        # first time; restoring once more after that keeps the saved geometry.
        self._restore_geometry()

    # ------------------------------------------------------------------- build
    def _build(self) -> None:
        self.bridge.reset()
        for child in self.root.winfo_children():
            child.destroy()

        theme = self.ctx.theme
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        show_thumbnails = bool(self.ctx.settings.get("app", "show_thumbnails"))
        show_related = bool(self.ctx.settings.get("app", "show_related"))
        combos = self.ctx.settings.shortcuts()
        self.nav = NavBar(
            self.root,
            theme,
            list(TABS),
            self.show_tab,
            self.open_settings,
            self._set_mode,
            self._set_thumbnails,
            self._set_related,
            self.ctx.playback.mode,
            show_thumbnails,
            show_related,
            hints=self._nav_hints(combos),
        )
        self.nav.grid(row=0, column=0, sticky="ew")

        self.content = tk.Frame(self.root, bg=theme.c("bg"), bd=0, highlightthickness=0)
        self.content.grid(row=1, column=0, sticky="nsew")
        self.content.columnconfigure(0, weight=1)
        self.content.columnconfigure(1, weight=0)
        self.content.rowconfigure(0, weight=1)

        self.views: dict[str, tk.Frame] = {
            "playlists": PlaylistsView(
                self.content,
                theme,
                self.ctx.playlists,
                self.bridge,
                self._play_track,
                on_download=self._download_track,
                thumbnails=self.ctx.thumbnails,
                show_thumbnails=show_thumbnails,
            ),
            "search": SearchView(
                self.content,
                theme,
                self.ctx.search,
                self.bridge,
                self._play_track,
                on_download=self._download_track,
                thumbnails=self.ctx.thumbnails,
                show_thumbnails=show_thumbnails,
            ),
            "radio": RadioView(
                self.content,
                theme,
                self.ctx.radio,
                self.bridge,
                self._play_track,
                thumbnails=self.ctx.thumbnails,
                show_thumbnails=show_thumbnails,
                on_open_recordings=self._open_recordings_folder,
            ),
            "history": HistoryView(
                self.content,
                theme,
                self.ctx.history,
                self.bridge,
                self._play_track,
                on_download=self._download_track,
                thumbnails=self.ctx.thumbnails,
                show_thumbnails=show_thumbnails,
            ),
            "account": AccountView(
                self.content,
                theme,
                self.ctx.account,
                self.ctx.feed,
                self.bridge,
                self._play_track,
                on_download=self._download_track,
                thumbnails=self.ctx.thumbnails,
                show_thumbnails=show_thumbnails,
            ),
            "local": LocalView(
                self.content,
                theme,
                self.ctx.downloads,
                self.bridge,
                self._play_track,
                self._delete_local_media,
                self._open_downloads_folder,
                thumbnails=self.ctx.thumbnails,
                show_thumbnails=show_thumbnails,
            ),
        }
        for view in self.views.values():
            view.grid(row=0, column=0, sticky="nsew")
            view.grid_remove()

        self.related = RelatedPanel(
            self.content,
            theme,
            self.ctx.feed,
            self.bridge,
            self._play_track,
            on_download=self._download_track,
            thumbnails=self.ctx.thumbnails,
            show_thumbnails=show_thumbnails,
        )
        self.related.grid(row=0, column=1, sticky="nsew", padx=(8, 16), pady=(0, 4))
        self.related.grid_remove()
        if show_related:
            self.related.set_visible(True)

        self.stage = VideoStage(self.root, theme)
        self.stage.grid(row=2, column=0, sticky="ew")
        self.stage.set_visible(self.ctx.playback.mode is MediaMode.VIDEO)

        self.player = PlayerBar(
            self.root, theme, self.ctx.playback, self.ctx.playlists, combos
        )
        self.player.grid(row=3, column=0, sticky="ew")

        self.toaster = ToastManager(self.root, theme)
        self.bridge.on("toast", self._on_toast)
        self.bridge.on("hotkey.play_pause", self._on_global_play_pause)
        self.bridge.on("player.state", self._on_player_state)
        self.bridge.on("player.position", self._on_position)
        self.bridge.on("player.recording", self._on_recording)

        state = self.ctx.playback.state
        self.player.update_state(state)
        self.player.sync_volume(state.volume, state.muted)
        self.stage.set_state(state)
        # mpv needs the handle before it starts: the stage exists from now on,
        # even while hidden, so a switch to video mode finds it ready.
        self.ctx.playback.attach_surface(self.stage.surface())
        self._current_track_id = state.track.id if state.track else None
        self.related.set_track(
            self._current_track_id
            if state.track is not None and state.track.source == "youtube"
            else None
        )
        for view in self.views.values():
            view.update_playing(self._current_track_id)
        radio_view = self.views.get("radio")
        if radio_view is not None and hasattr(radio_view, "update_state"):
            radio_view.update_state(state)
            radio_view.set_recording(
                self.ctx.playback.is_recording, self.ctx.playback.recording_path
            )

        self.nav.set_active(self._active_tab)
        self.views[self._active_tab].grid()
        self.views[self._active_tab].on_show()
        self._apply_compact(force=True)

    # -------------------------------------------------------------------- tabs
    def show_tab(self, key: str) -> None:
        if key == "settings":
            self.open_settings()
            return
        if key not in self.views:
            return
        if self.views[key].winfo_manager() == "":
            self.views[key].grid()
        self.views[key].tkraise()
        for other_key, view in self.views.items():
            if other_key != key:
                view.grid_remove()
        self._active_tab = key
        self.nav.set_active(key)
        self.views[key].on_show()

    def open_settings(self) -> None:
        existing = self._settings_dialog
        if existing is not None and existing.winfo_exists():
            existing.lift()
            existing.focus_force()
            return
        self.nav.set_active("settings")
        self._settings_dialog = SettingsDialog(
            self.root,
            self.ctx.theme,
            self.ctx.settings,
            self.ctx.paths,
            on_saved=self._on_settings_saved,
            clear_cache=self._clear_cache,
            notify=self._notify,
            apply_window_size=self.apply_window_size,
            update_ytdlp=None if is_frozen() else self._update_ytdlp,
            ytdlp_version=self.ctx.source.name,
        )
        self._settings_dialog.bind(
            "<Destroy>", lambda _e: self._restore_nav_after_dialog(), add="+"
        )

    def _restore_nav_after_dialog(self) -> None:
        # When the app closes, the dialog is destroyed with the root and the
        # tab buttons no longer exist: painting them would raise a TclError.
        if not self._closing:
            self.nav.set_active(self._active_tab)

    def _clear_cache(self) -> None:
        self.ctx.search.clear_cache()
        self.ctx.radio.clear_cache()
        self.ctx.thumbnails.clear()

    def _on_settings_saved(self) -> None:
        settings = self.ctx.settings
        settings_values = (str(settings.get("app", "theme")), float(settings.get("app", "ui_scale")))
        current_values = (self.ctx.theme.mode, self.ctx.theme.scale)

        self.ctx.playback.apply_settings(
            volume=int(settings.get("playback", "volume")),
            seek_seconds=int(settings.get("playback", "seek_seconds")),
            autoplay_next=bool(settings.get("playback", "autoplay_next")),
        )
        self.ctx.search.limit = int(settings.get("youtube", "search_results"))

        if settings_values != current_values:
            self._rebuild()
        else:
            self._install_shortcuts()
            self._apply_compact(force=True)
        self._apply_global_hotkey()
        self._apply_thumbnails(bool(settings.get("app", "show_thumbnails")), persist=False)
        self._apply_related(bool(settings.get("app", "show_related")), persist=False)
        self._notify("Paramètres enregistrés.", "success")

    def _rebuild(self) -> None:
        width = to_logical(self.root, self.root.winfo_width())
        height = to_logical(self.root, self.root.winfo_height())
        # A maximised window keeps its state: re-applying a geometry string
        # would shrink it back to a normal window.
        zoomed = self.root.state() == "zoomed"
        self.ctx.theme = Theme(
            str(self.ctx.settings.get("app", "theme")),
            float(self.ctx.settings.get("app", "ui_scale")),
        )
        apply(self.ctx.theme)
        self.root.configure(fg_color=self.ctx.theme.c("bg"))
        set_dark_titlebar(self.root, self.ctx.theme.mode == "dark")
        self._compact = None
        self._build()
        self._install_shortcuts()
        if zoomed:
            self.root.state("zoomed")
        else:
            _, _, area_w, area_h = work_area(self.root)
            scale = window_scaling(self.root)
            self.root.geometry(
                f"{min(width, max(MIN_WIDTH, int(area_w / scale) - 40))}"
                f"x{min(height, max(MIN_HEIGHT, int(area_h / scale) - 60))}"
            )
        logger.info("UI rebuilt (theme=%s, scale=%.2f)", self.ctx.theme.mode, self.ctx.theme.scale)

    # --------------------------------------------------------------- shortcuts
    def _install_shortcuts(self) -> None:
        if self._shortcuts is not None:
            self._shortcuts.uninstall()
        combos = self.ctx.settings.shortcuts()
        actions = {
            "play_pause": self.ctx.playback.toggle,
            "stop": self.ctx.playback.stop,
            "next_track": self.ctx.playback.next,
            "previous_track": self.ctx.playback.previous,
            "seek_forward": lambda: self.ctx.playback.seek_relative(self.ctx.playback.seek_seconds),
            "seek_backward": lambda: self.ctx.playback.seek_relative(-self.ctx.playback.seek_seconds),
            "volume_up": lambda: self._bump_volume(+5),
            "volume_down": lambda: self._bump_volume(-5),
            "mute": self.ctx.playback.toggle_mute,
            "focus_search": self._focus_search,
            "next_tab": lambda: self._cycle_tab(1),
            "previous_tab": lambda: self._cycle_tab(-1),
            "nav_playlists": lambda: self.show_tab("playlists"),
            "nav_search": lambda: self.show_tab("search"),
            "nav_radio": lambda: self.show_tab("radio"),
            "nav_history": lambda: self.show_tab("history"),
            "nav_account": lambda: self.show_tab("account"),
            "nav_local": lambda: self.show_tab("local"),
            "nav_settings": self.open_settings,
            "quit": self.close,
        }
        self._shortcuts = ShortcutRegistry(self.root, combos, actions)
        self._shortcuts.install()
        # Tooltips advertise the default combos: refresh them after a change.
        self.player.set_shortcuts(combos)
        self.nav.set_hints(self._nav_hints(combos))

    @staticmethod
    def _nav_hints(combos: dict[str, str]) -> dict[str, str]:
        hints = {key: to_display(combos.get(f"nav_{key}", "")) for key, _, _ in TABS}
        hints["settings"] = to_display(combos.get("nav_settings", ""))
        return hints

    def _apply_global_hotkey(self) -> None:
        """Register the system-wide play/pause combo (Windows ``RegisterHotKey``).

        The combo is *not* part of the Tk bindings: Windows swallows it system
        wide and the listener publishes a bus event, so Alt+P also works while
        another window is focused.
        """
        combo = str(self.ctx.settings.get("shortcuts", "play_pause_global"))
        error = self.ctx.hotkeys.apply(combo)
        if error:
            self._notify(error, "error")

    def _on_global_play_pause(self) -> None:
        """Global play/pause: with nothing loaded, start the first playlist.

        The queue lives in memory, so after a restart (or when Diora has never
        played anything) the hotkey would otherwise do nothing.
        """
        if self.ctx.playback.toggle():
            return
        playlist = self.ctx.playlists.first_playable()
        if playlist is None:
            return
        tracks = list(playlist.tracks)
        self._play_track(tracks[0], tracks, 0)

    def _cycle_tab(self, step: int) -> None:
        """Ctrl+Tab / Ctrl+Shift+Tab, like Chrome, over the visible tabs."""
        keys = [key for key, _, _ in TABS]
        try:
            index = keys.index(self._active_tab)
        except ValueError:
            index = 0
        self.show_tab(keys[(index + step) % len(keys)])

    def _bump_volume(self, delta: int) -> None:
        self.ctx.playback.set_volume(self.ctx.playback.state.volume + delta)

    def _focus_search(self) -> None:
        self.show_tab("search")
        view = self.views.get("search")
        focus = getattr(view, "focus_entry", None)
        if callable(focus):
            focus()

    def _on_escape(self, event: tk.Event) -> str | None:
        if is_text_input(event.widget):
            self.root.focus_set()
            return "break"
        return None

    # ------------------------------------------------------------------ events
    def _play_track(self, track: Track, queue: list[Track], index: int) -> None:
        # A radio has no picture: leave video mode before loading it so the
        # empty video stage disappears and no misleading "no video" toast appears.
        if track.source == "radio" and self.ctx.playback.mode is MediaMode.VIDEO:
            self._set_mode(MediaMode.AUDIO)
        self.ctx.playback.play(track, queue, index)

    def _download_track(self, track: Track, mode: MediaMode) -> None:
        self.ctx.downloads.download(track, mode)

    def _delete_local_media(self, media: LocalMedia) -> None:
        state = self.ctx.playback.state
        if state.track is not None and state.track.id == media.path:
            self.ctx.playback.stop()
        self.ctx.downloads.remove(media)

    def _open_downloads_folder(self) -> None:
        open_in_explorer(self.ctx.paths.downloads_dir)

    def _open_recordings_folder(self) -> None:
        open_in_explorer(self.ctx.paths.recordings_dir)

    def _set_mode(self, mode: MediaMode) -> None:
        if mode is self.ctx.playback.mode:
            return
        self.ctx.playback.set_mode(mode)
        self.nav.set_mode(mode)
        self.stage.set_visible(mode is MediaMode.VIDEO)
        self._apply_stage_size()

    def _set_thumbnails(self, enabled: bool) -> None:
        self._apply_thumbnails(enabled, persist=True)

    def _apply_thumbnails(self, enabled: bool, *, persist: bool) -> None:
        """Switch covers on every list, immediately, and remember the choice."""
        self.ctx.thumbnails.enabled = enabled
        if persist:
            self.ctx.settings.set("app", "show_thumbnails", enabled)
            try:
                self.ctx.settings.save(self.ctx.paths.settings_file)
            except OSError:
                logger.exception("Could not save settings")
        for view in self.views.values():
            view.set_thumbnails(enabled)
        self.related.set_thumbnails(enabled)
        self.nav.set_thumbnails(enabled)

    def _set_related(self, enabled: bool) -> None:
        self._apply_related(enabled, persist=True)

    def _apply_related(self, enabled: bool, *, persist: bool) -> None:
        """Show or hide the right-hand recommendations panel."""
        if persist:
            self.ctx.settings.set("app", "show_related", enabled)
            try:
                self.ctx.settings.save(self.ctx.paths.settings_file)
            except OSError:
                logger.exception("Could not save settings")
        self.nav.set_related(enabled)
        self.related.set_visible(enabled)

    def _on_player_state(self, state: PlaybackState) -> None:
        self.player.update_state(state)
        self.player.sync_volume(state.volume, state.muted)
        self.stage.set_state(state)
        track_id = state.track.id if state.track else None
        if track_id != self._current_track_id:
            self._current_track_id = track_id
            # Related videos only exist for YouTube ids; radio and local files
            # would leave the panel stuck on "Chargement".
            related_id = (
                track_id
                if state.track is not None and state.track.source == "youtube"
                else None
            )
            self.related.set_track(related_id)
            for view in self.views.values():
                view.update_playing(track_id)
        self.root.title(f"{state.track.title} · Diora" if state.track else "Diora")

    def _on_position(self, position: float, duration: float) -> None:
        self.player.update_position(position, duration)

    def _on_recording(self, recording: bool, path: str | None = None) -> None:
        self.player.set_recording(recording, path)

    def _on_toast(self, message: str, kind: str = "info") -> None:
        self.toaster.show(message, kind)

    def _notify(self, message: str, kind: str = "info") -> None:
        self.toaster.show(message, kind)

    # ------------------------------------------------------------- responsive
    def _on_configure(self, event: tk.Event) -> None:
        if event.widget is not self.root:
            return
        if self._resize_job is not None:
            try:
                self.root.after_cancel(self._resize_job)
            except tk.TclError:
                pass
        self._resize_job = self.root.after(120, self._apply_compact)

    def _apply_compact(self, force: bool = False) -> None:
        self._resize_job = None
        # Thresholds are expressed in logical pixels (the units used by the
        # layout), while Tk reports physical ones on a scaled display.
        logical_width = to_logical(self.root, self.root.winfo_width())
        # Labels grow with the theme scale, so the switch point grows too.
        compact = (
            bool(self.ctx.settings.get("app", "compact_nav"))
            or logical_width < COMPACT_WIDTH * self.ctx.theme.scale
        )
        self._apply_stage_size()
        if compact == self._compact and not force:
            return
        self._compact = compact
        self.nav.set_compact(compact)
        self.player.set_compact(logical_width < 860)

    def _apply_stage_size(self) -> None:
        """Give the video panel a 16:9 height without starving the list.

        Tk reports physical pixels here and plain ``tk`` frames take physical
        sizes, so no CTk scaling is involved: the panel grows with the window
        width up to about 60% of the vertical space left by the nav bar and the
        player bar, which keeps search results usable while a video plays.
        """
        if not getattr(self, "stage", None) or not self.stage.visible:
            return
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        free = max(0, height - NAV_HEIGHT - BAR_HEIGHT)
        target = int(max(0.0, width - 24) * 9 / 16) + HEADER_HEIGHT
        self.stage.configure(height=max(HEADER_HEIGHT + 120, min(target, int(free * 0.6))))

    # ------------------------------------------------------------------ window
    def _set_icon(self) -> None:
        icon = self.ctx.paths.app_icon
        if icon.is_file():
            try:
                self.root.iconbitmap(str(icon))
            except tk.TclError:
                logger.debug("Could not load the window icon", exc_info=True)

    def _restore_geometry(self) -> None:
        """Restore the saved size/position, or the chosen startup preset.

        Sizes are stored in logical units (CTk scales geometry strings) and
        positions in physical pixels, which is how Windows and CustomTkinter
        report them. Clamping avoids a window larger than the screen after a
        resolution change, which would hide the player bar.
        """
        mode = str(self.ctx.settings.get("app", "window_size") or "last")
        if mode == "maximized":
            # Still give the window a sane restore size for the day the user
            # un-maximises it.
            self.root.geometry(self._saved_geometry())
            self.root.state("zoomed")
            return
        if mode in WINDOW_PRESETS:
            self.root.geometry(self._centred_geometry(*WINDOW_PRESETS[mode]))
            return
        self.root.geometry(self._saved_geometry())

    def _saved_geometry(self) -> str:
        """Geometry stored at the last close, centred when it is off-screen."""
        settings = self.ctx.settings
        area_x, area_y, area_w, area_h = work_area(self.root)
        scale = window_scaling(self.root)
        logical_w = area_w / scale
        logical_h = area_h / scale

        width = min(max(MIN_WIDTH, int(settings.get("app", "window_width") or 1100)), max(MIN_WIDTH, int(logical_w) - 40))
        height = min(
            max(MIN_HEIGHT, int(settings.get("app", "window_height") or 760)),
            max(MIN_HEIGHT, int(logical_h) - 60),
        )
        x = int(settings.get("app", "window_x"))
        y = int(settings.get("app", "window_y"))
        if x < 0 or y < 0 or not (area_x - 40 <= x <= area_x + area_w - 200):
            x = area_x + max(0, int((area_w - width * scale) // 2))
            y = area_y + max(0, int((area_h - height * scale) // 2))
        return f"{width}x{height}+{x}+{y}"

    def _centred_geometry(self, width: int, height: int) -> str:
        """Clamp a logical size to the desktop and centre it on the work area."""
        area_x, area_y, area_w, area_h = work_area(self.root)
        scale = window_scaling(self.root)
        width = min(max(MIN_WIDTH, width), max(MIN_WIDTH, int(area_w / scale) - 40))
        height = min(max(MIN_HEIGHT, height), max(MIN_HEIGHT, int(area_h / scale) - 60))
        x = area_x + max(0, int((area_w - width * scale) // 2))
        y = area_y + max(0, int((area_h - height * scale) // 2))
        return f"{width}x{height}+{x}+{y}"

    def apply_window_size(self, mode: str) -> None:
        """Resize the window right now (the startup preset is a setting)."""
        if mode == "maximized":
            self.root.state("zoomed")
            return
        if mode not in WINDOW_PRESETS:
            return
        if self.root.state() == "zoomed":
            self.root.state("normal")
        self.root.geometry(self._centred_geometry(*WINDOW_PRESETS[mode]))

    def _update_ytdlp(self) -> None:
        self._notify("Mise à jour de yt-dlp en cours…", "info")

        def work() -> None:
            try:
                version = update_ytdlp(self.ctx.paths)
            except Exception as exc:  # noqa: BLE001
                logger.exception("yt-dlp update failed")
                self.ctx.bus.publish("toast", message=f"Mise à jour impossible : {exc}", kind="error")
                return
            self.ctx.bus.publish("toast", message=f"yt-dlp {version} installé. Redémarrez Diora.", kind="success")

        self.ctx.runner.submit(work, name="update-ytdlp")

    # ------------------------------------------------------------------- close
    def _save_state(self) -> None:
        settings = self.ctx.settings
        try:
            if self.root.state() == "normal":
                settings.set("app", "window_width", to_logical(self.root, self.root.winfo_width()))
                settings.set("app", "window_height", to_logical(self.root, self.root.winfo_height()))
                settings.set("app", "window_x", self.root.winfo_x())
                settings.set("app", "window_y", self.root.winfo_y())
        except tk.TclError:
            pass
        if settings.get("playback", "remember_volume"):
            settings.set("playback", "volume", self.ctx.playback.state.volume)
        try:
            settings.save(self.ctx.paths.settings_file)
        except OSError:
            logger.exception("Could not save settings")

    def close(self) -> None:
        if self._closing:
            return
        self._closing = True
        logger.info("Closing Diora")
        self._save_state()
        if self._shortcuts is not None:
            self._shortcuts.uninstall()
        self.bridge.stop()
        self.ctx.hotkeys.shutdown()
        self.ctx.playback.shutdown()
        self.ctx.thumbnails.shutdown()
        self.ctx.downloads.shutdown()
        self.ctx.runner.shutdown(wait=False)
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def run(self) -> None:
        self.root.mainloop()

    # --------------------------------------------------------------- selftest
    def capture(self, path: Path) -> Path:
        """Save a screenshot of the main window (used by ``--selftest``)."""
        return self.capture_widget(self.root, path)

    def capture_widget(self, widget: tk.Misc, path: Path) -> Path:
        """Save a screenshot of one window, waiting for it to settle.

        The process is DPI-aware but CustomTkinter scales geometry strings, so
        the window is brought to front and its physical rectangle is used.
        """
        from PIL import ImageGrab

        widget.deiconify() if hasattr(widget, "deiconify") else None
        widget.lift()
        widget.attributes("-topmost", True)
        widget.focus_force()
        widget.update_idletasks()
        # Wait for the window manager to settle the final client size.
        stable = 0
        previous = (-1, -1)
        for _ in range(20):
            widget.update()
            size = (widget.winfo_width(), widget.winfo_height())
            stable = stable + 1 if size == previous else 0
            previous = size
            if stable >= 3:
                break
            time.sleep(0.08)
        time.sleep(0.2)
        widget.update()

        screen = ImageGrab.grab()
        x = max(0, widget.winfo_rootx())
        y = max(0, widget.winfo_rooty())
        width = min(widget.winfo_width(), screen.width - x)
        height = min(widget.winfo_height(), screen.height - y)

        path.parent.mkdir(parents=True, exist_ok=True)
        screen.crop((x, y, x + width, y + height)).save(path)
        widget.attributes("-topmost", False)
        return path
