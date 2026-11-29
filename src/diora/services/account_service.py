"""Account use case: connect through browser cookies, stay connected, log out.

"Staying connected" simply means the Netscape cookie file survives restarts.
Google can invalidate it at any time (password change, logout elsewhere, policy
change); then the user imports again. There is no refresh token to keep, which
is also why no secret ever leaves the machine.
"""

from __future__ import annotations

import datetime as dt
import logging
from pathlib import Path

from diora.adapters.storage.account_repo import FileAccountRepository
from diora.adapters.youtube.browser_cookies import BrowserProfile, detect_browsers, import_cookies
from diora.adapters.youtube.cookies import (
    AUTH_DOMAINS,
    Cookie,
    check_login,
    load_cookies,
    parse_netscape,
)
from diora.core.errors import AccountError
from diora.core.events import EventBus
from diora.core.tasks import TaskRunner
from diora.domain.models import AccountInfo

logger = logging.getLogger(__name__)


class AccountService:
    def __init__(
        self,
        repo: FileAccountRepository,
        bus: EventBus,
        runner: TaskRunner,
        default_browser: str = "firefox",
    ) -> None:
        self._repo = repo
        self._bus = bus
        self._runner = runner
        self.default_browser = default_browser
        self._info = repo.load()
        self._busy = False

    @property
    def info(self) -> AccountInfo:
        return self._info

    @property
    def busy(self) -> bool:
        return self._busy

    def browsers(self) -> list[BrowserProfile]:
        return detect_browsers()

    # --------------------------------------------------------------- commands
    def connect_from_browser(self, browser: str | None = None) -> None:
        browser = (browser or self.default_browser).lower()
        if browser in ("", "none"):
            self._bus.publish(
                "toast",
                message="Choisissez un navigateur dans les paramètres.",
                kind="error",
            )
            return
        self._set_busy(True, f"Import des cookies {browser}...")
        self._runner.submit(self._import_browser, browser, name=f"account:{browser}")

    def connect_from_file(self, path: Path) -> None:
        self._set_busy(True, "Lecture du fichier cookies...")
        self._runner.submit(self._import_file, Path(path), name="account:file")

    def disconnect(self) -> None:
        self._repo.clear()
        self._info = AccountInfo()
        self._bus.publish("account.changed", info=self._info)
        self._bus.publish("toast", message="Compte déconnecté.", kind="success")
        logger.info("Account disconnected, cookies deleted")

    # ---------------------------------------------------------------- workers
    def _import_browser(self, browser: str) -> None:
        try:
            cookies, source = import_cookies(browser)
        except AccountError as exc:
            self._fail(str(exc))
            return
        self._finish_import(cookies, browser, source)

    def _import_file(self, path: Path) -> None:
        if not path.is_file():
            self._fail("Fichier cookies.txt introuvable.")
            return
        try:
            cookies = [
                cookie
                for cookie in parse_netscape(path.read_text(encoding="utf-8", errors="replace"))
                if cookie.name and any(cookie.domain.lstrip(".").endswith(d) for d in AUTH_DOMAINS)
            ]
        except OSError as exc:
            self._fail(f"Impossible de lire le fichier : {exc}")
            return
        if not cookies:
            self._fail("Ce fichier ne contient aucun cookie YouTube/Google lisible.")
            return
        self._finish_import(cookies, "fichier", path.name)

    def _finish_import(self, cookies: list[Cookie], browser: str, source: str) -> None:
        try:
            logged_in, display_name = check_login(cookies)
        except AccountError as exc:
            self._fail(str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            logger.exception("Cookie check failed")
            self._fail(f"Vérification impossible : {exc}")
            return

        if not logged_in:
            self._fail(
                "Ces cookies ne correspondent pas à une session YouTube connectée. "
                "Connectez-vous sur youtube.com dans le navigateur, puis réessayez."
            )
            return

        self._repo.write_cookies(cookies)
        self._info = AccountInfo(
            connected=True,
            display_name=display_name,
            browser=browser,
            imported_at=dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            cookie_count=len(cookies),
        )
        self._repo.save(self._info)
        self._set_busy(False)
        self._bus.publish("account.changed", info=self._info)
        self._bus.publish(
            "toast",
            message=f"Connecté via {source} ({len(cookies)} cookies).",
            kind="success",
        )
        logger.info("Account connected via %s with %d cookies", source, len(cookies))

    def _fail(self, message: str) -> None:
        self._set_busy(False)
        logger.warning("Account import failed: %s", message)
        self._bus.publish("toast", message=message, kind="error")

    def _set_busy(self, busy: bool, message: str | None = None) -> None:
        self._busy = busy
        self._bus.publish("account.busy", busy=busy, message=message)

    # ------------------------------------------------------------------ utils
    def cookies_for_player(self) -> list[Cookie]:
        return load_cookies(self._repo.cookies_file) if self._repo.has_cookies() else []
