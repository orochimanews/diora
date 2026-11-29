"""Main window: builds the shell, switches tabs, owns the shortcuts."""

from __future__ import annotations

import logging
import time
import tkinter as tk
from pathlib import Path

import customtkinter as ctk

from diora.app import AppContext, is_frozen, update_ytdlp
from diora.domain.models import PlaybackState, Track
from diora.ui.bridge import UiBridge
from diora.ui.dialogs.settings_dialog import SettingsDialog
from diora.ui.nav_bar import NavBar
from diora.ui.player_bar import PlayerBar
from diora.ui.shortcuts import ShortcutRegistry, is_text_input
from diora.ui.theme import Theme, apply
from diora.ui.toast import ToastManager
from diora.ui.views import AccountView, HistoryView, SearchView
from diora.ui.window_utils import set_dark_titlebar, to_logical, window_scaling, work_area

logger = logging.getLogger(__name__)

TABS = (
    ("search", "Recherche", "search"),
    ("history", "Historique", "history"),
    ("account", "Compte", "account"),
)
MIN_WIDTH = 780
MIN_HEIGHT = 520
COMPACT_WIDTH = 900


class MainWindow:
    def __init__(self, ctx: AppContext) -> None:
        self.ctx = ctx
        self._closing = False
        self._active_tab = "search"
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
        # Build while hidden, then show once: no flicker, no resizing after the
        # first frame (which used to leave the player bar out of view).
        root.update_idletasks()
        self._restore_geometry()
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

        self.nav = NavBar(self.root, theme, list(TABS), self.show_tab, self.open_settings)
        self.nav.grid(row=0, column=0, sticky="ew")

        self.content = tk.Frame(self.root, bg=theme.c("bg"), bd=0, highlightthickness=0)
        self.content.grid(row=1, column=0, sticky="nsew")
        self.content.columnconfigure(0, weight=1)
        self.content.rowconfigure(0, weight=1)

        self.views: dict[str, tk.Frame] = {
            "search": SearchView(self.content, theme, self.ctx.search, self.bridge, self._play_track),
            "history": HistoryView(self.content, theme, self.ctx.history, self.bridge, self._play_track),
            "account": AccountView(self.content, theme, self.ctx.account, self.bridge),
        }
        for view in self.views.values():
            view.grid(row=0, column=0, sticky="nsew")
            view.grid_remove()

        self.player = PlayerBar(self.root, theme, self.ctx.playback)
        self.player.grid(row=2, column=0, sticky="ew")

        self.toaster = ToastManager(self.root, theme)
        self.bridge.on("toast", self._on_toast)
        self.bridge.on("player.state", self._on_player_state)
        self.bridge.on("player.position", self._on_position)

        state = self.ctx.playback.state
        self.player.update_state(state)
        self.player.sync_volume(state.volume, state.muted)
        self._current_track_id = state.track.id if state.track else None
        for view in self.views.values():
            view.update_playing(self._current_track_id)

        self.nav.set_active(self._active_tab)
        self.views[self._active_tab].grid()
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
            clear_cache=self.ctx.search.clear_cache,
            notify=self._notify,
            update_ytdlp=None if is_frozen() else self._update_ytdlp,
            ytdlp_version=self.ctx.source.name,
        )
        self._settings_dialog.bind(
            "<Destroy>", lambda _e: self.nav.set_active(self._active_tab), add="+"
        )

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
        self.ctx.account.default_browser = str(settings.get("youtube", "cookies_browser"))

        if settings_values != current_values:
            self._rebuild()
        else:
            self._install_shortcuts()
            self._apply_compact(force=True)
        self._notify("Paramètres enregistrés.", "success")

    def _rebuild(self) -> None:
        width = to_logical(self.root, self.root.winfo_width())
        height = to_logical(self.root, self.root.winfo_height())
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
            "nav_search": lambda: self.show_tab("search"),
            "nav_history": lambda: self.show_tab("history"),
            "nav_account": lambda: self.show_tab("account"),
            "nav_settings": self.open_settings,
            "quit": self.close,
        }
        self._shortcuts = ShortcutRegistry(self.root, self.ctx.settings.shortcuts(), actions)
        self._shortcuts.install()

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
        self.ctx.playback.play(track, queue, index)

    def _on_player_state(self, state: PlaybackState) -> None:
        self.player.update_state(state)
        self.player.sync_volume(state.volume, state.muted)
        track_id = state.track.id if state.track else None
        if track_id != self._current_track_id:
            self._current_track_id = track_id
            for view in self.views.values():
                view.update_playing(track_id)
        self.root.title(f"{state.track.title} · Diora" if state.track else "Diora")

    def _on_position(self, position: float, duration: float) -> None:
        self.player.update_position(position, duration)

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
        compact = bool(self.ctx.settings.get("app", "compact_nav")) or logical_width < COMPACT_WIDTH
        if compact == self._compact and not force:
            return
        self._compact = compact
        self.nav.set_compact(compact)
        self.player.set_compact(logical_width < 860)

    # ------------------------------------------------------------------ window
    def _set_icon(self) -> None:
        icon = self.ctx.paths.app_icon
        if icon.is_file():
            try:
                self.root.iconbitmap(str(icon))
            except tk.TclError:
                logger.debug("Could not load the window icon", exc_info=True)

    def _restore_geometry(self) -> None:
        """Restore the saved size/position, clamped to the current desktop.

        Sizes are stored in logical units (CTk scales geometry strings) and
        positions in physical pixels, which is how Windows and CustomTkinter
        report them. Clamping avoids a window larger than the screen after a
        resolution change, which would hide the player bar.
        """
        area_x, area_y, area_w, area_h = work_area(self.root)
        scale = window_scaling(self.root)
        logical_w = area_w / scale
        logical_h = area_h / scale

        settings = self.ctx.settings
        width = min(max(MIN_WIDTH, int(settings.get("app", "window_width") or 1100)), max(MIN_WIDTH, int(logical_w) - 40))
        height = min(
            max(MIN_HEIGHT, int(settings.get("app", "window_height") or 760)),
            max(MIN_HEIGHT, int(logical_h) - 60),
        )
        x = int(settings.get("app", "window_x"))
        y = int(settings.get("app", "window_y"))
        if x < 0 or y < 0 or not (area_x - 40 <= x <= area_x + area_w - 200):
            x = area_x + max(0, int((area_w - width * scale) // 2))
            y = area_y + max(0, int((area_h - height * scale) // 3))
        self.root.geometry(f"{width}x{height}+{x}+{y}")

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
        self.ctx.playback.shutdown()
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
