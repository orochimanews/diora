"""Entry point: ``python -m diora`` / ``Diora.exe``."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from diora import __version__
from diora.app import build_context
from diora.config.env import env, load_dotenv
from diora.config.paths import get_paths, project_root
from diora.config.settings import Settings
from diora.core.logging_setup import setup_logging

logger = logging.getLogger(__name__)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="diora", description="Diora - YouTube audio player")
    parser.add_argument("--version", action="version", version=f"Diora {__version__}")
    parser.add_argument("--debug", action="store_true", help="verbose logs")
    parser.add_argument(
        "--selftest",
        metavar="DIR",
        nargs="?",
        const="",
        default=None,
        help="build the UI, save screenshots, then exit (development only)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    # .env must be read before Paths, because it can override the data folder.
    load_dotenv(project_root() / ".env")
    paths = get_paths()
    level = "DEBUG" if args.debug else env("DIORA_LOG_LEVEL", "INFO")
    setup_logging(paths.logs_dir, level)
    paths.ensure()

    logger.info("Diora %s starting (root=%s, data=%s)", __version__, paths.root, paths.data)

    settings = Settings.load(paths.settings_file)
    ctx = build_context(paths, settings)

    from diora.ui.main_window import MainWindow

    try:
        window = MainWindow(ctx)
    except Exception:
        logger.exception("Could not open the main window")
        return 1

    if args.selftest is not None:
        return _run_selftest(window, paths, args.selftest or "")

    window.run()
    logger.info("Diora stopped")
    return 0


def _run_selftest(window, paths, target: str) -> int:
    """Render every screen to a PNG so the layout can be reviewed."""

    out_dir = Path(target) if target else paths.data / "_selftest"
    out_dir.mkdir(parents=True, exist_ok=True)
    shots: list[Path] = []

    def snap(name: str) -> None:
        path = window.capture(out_dir / f"{name}.png")
        shots.append(path)
        print(f"screenshot: {path}")

    try:
        window.show_tab("playlists")
        snap("01_playlists_dark")
        window.show_tab("search")
        snap("02_search_dark")
        window.show_tab("radio")
        snap("03_radio_dark")
        window.show_tab("history")
        snap("04_history_dark")
        window.show_tab("account")
        snap("05_account_dark")
        window.show_tab("local")
        snap("06_local_dark")
        window.open_settings()
        dialog = window._settings_dialog
        if dialog is not None:
            dialog.update_idletasks()
            dialog.update()
            tabs = ("Apparence", "Lecture", "YouTube", "Raccourcis", "À propos")
            for index, name in enumerate(tabs, start=1):
                dialog._tabs.set(name)
                dialog.update_idletasks()
                dialog.update()
                path = out_dir / f"07{chr(96 + index)}_{name.lower().replace(' ', '_')}.png"
                window.capture_widget(dialog, path)
                shots.append(path)
                print(f"screenshot: {path}")
            dialog._close()
        window.show_tab("search")
        window.ctx.settings.set("app", "theme", "light")
        window._rebuild()
        snap("08_search_light")
        window.ctx.settings.set("app", "theme", "dark")
        window._rebuild()
    except Exception:
        logger.exception("Selftest failed")
        window.close()
        return 1

    window.close()
    print(f"{len(shots)} screenshots written to {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
