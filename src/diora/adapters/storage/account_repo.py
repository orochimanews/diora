"""Account persistence: the account metadata plus the Netscape cookie file."""

from __future__ import annotations

import logging
from pathlib import Path

from diora.adapters.storage.json_store import JsonStore
from diora.adapters.youtube import cookies as cookie_tools
from diora.adapters.youtube.cookies import Cookie
from diora.domain.models import AccountInfo

logger = logging.getLogger(__name__)


class FileAccountRepository:
    def __init__(self, account_file: Path, cookies_file: Path) -> None:
        self._store = JsonStore(account_file)
        self.cookies_file = cookies_file

    def load(self) -> AccountInfo:
        raw = self._store.read(default={}) or {}
        if not isinstance(raw, dict):
            return AccountInfo()
        info = AccountInfo.from_dict(raw)
        if info.connected and not self.cookies_file.is_file():
            # Metadata without cookies is a lie: report a clean disconnected state.
            logger.warning("Account metadata found without a cookie file, resetting")
            self.clear()
            return AccountInfo()
        return info

    def save(self, info: AccountInfo) -> None:
        self._store.write(info.to_dict())

    def clear(self) -> None:
        try:
            self.cookies_file.unlink(missing_ok=True)
        except OSError:
            logger.warning("Could not delete the cookie file", exc_info=True)
        try:
            self._store.path.unlink(missing_ok=True)
        except OSError:
            logger.warning("Could not delete the account file", exc_info=True)

    # ---------------------------------------------------------------- cookies
    def read_cookies(self) -> list[Cookie]:
        return cookie_tools.load_cookies(self.cookies_file)

    def write_cookies(self, cookies: list[Cookie]) -> None:
        cookie_tools.save_cookies(self.cookies_file, cookies)

    def has_cookies(self) -> bool:
        return self.cookies_file.is_file() and self.cookies_file.stat().st_size > 0
