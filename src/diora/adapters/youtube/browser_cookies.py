"""Import YouTube cookies from a locally installed browser.

Firefox is read directly: its cookie database is a plain SQLite file, so no
decryption is involved. Chromium-based browsers (Chrome, Edge, Brave) encrypt
their cookies; since version 127 Chrome even binds the key to the application
(App-Bound Encryption), which makes silent import unreliable. Instead of
shipping a half-working decryptor, Diora detects those browsers and explains
how to export a ``cookies.txt`` file.

Firefox support is deliberately the only "one click" path: it is the one that
works today on every setup we tested.
"""

from __future__ import annotations

import logging
import os
import shutil
import sqlite3
import tempfile
from dataclasses import dataclass
from pathlib import Path

from diora.adapters.youtube.cookies import Cookie, keep_auth_cookies
from diora.core.errors import AccountError

logger = logging.getLogger(__name__)

COOKIE_QUERY = """
SELECT host, path, isSecure, expiry, name, value, isHttpOnly
FROM moz_cookies
WHERE host LIKE '%youtube.com' OR host LIKE '%google.com'
"""


@dataclass(frozen=True)
class BrowserProfile:
    browser: str
    label: str
    path: Path
    supported: bool


def _local_appdata() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))


def _roaming_appdata() -> Path:
    return Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))


def detect_browsers() -> list[BrowserProfile]:
    """List browsers that have a cookie database on this machine."""
    found: list[BrowserProfile] = []

    firefox_root = _roaming_appdata() / "Mozilla" / "Firefox" / "Profiles"
    if firefox_root.is_dir():
        for profile in sorted(firefox_root.iterdir()):
            db = profile / "cookies.sqlite"
            if db.is_file():
                found.append(BrowserProfile("firefox", f"Firefox - {profile.name}", db, True))

    chromium = {
        "chrome": ("Chrome", _local_appdata() / "Google" / "Chrome" / "User Data"),
        "edge": ("Edge", _local_appdata() / "Microsoft" / "Edge" / "User Data"),
        "brave": ("Brave", _local_appdata() / "BraveSoftware" / "Brave-Browser" / "User Data"),
        "opera": ("Opera", _roaming_appdata() / "Opera Software" / "Opera Stable"),
    }
    for key, (label, root) in chromium.items():
        if not root.is_dir():
            continue
        candidates = [root / "Network" / "Cookies", root / "Cookies"]
        candidates += [profile / "Network" / "Cookies" for profile in root.glob("Profile *")]
        for candidate in candidates:
            if candidate.is_file():
                found.append(BrowserProfile(key, label, candidate, False))
                break
    return found


def import_cookies(browser: str) -> tuple[list[Cookie], str]:
    """Return the best available cookie set for ``browser``.

    For Firefox every profile is scanned and the one holding the most
    YouTube/Google cookies wins: that is usually the profile the user actually
    browses with.
    """
    profiles = [profile for profile in detect_browsers() if profile.browser == browser]
    if not profiles:
        raise AccountError(
            f"Aucun profil {browser} trouvé. Installez le navigateur ou importez un fichier cookies.txt."
        )

    best: tuple[list[Cookie], str] = ([], "")
    errors: list[str] = []
    for profile in profiles:
        if not profile.supported:
            continue
        try:
            cookies = keep_auth_cookies(_read_firefox(profile.path))
        except AccountError as exc:
            errors.append(str(exc))
            continue
        if len(cookies) > len(best[0]):
            best = (cookies, profile.label)

    if not best[0]:
        detail = errors[0] if errors else "aucun cookie YouTube/Google dans ce navigateur"
        raise AccountError(
            f"Import impossible : {detail}. "
            "Ouvrez YouTube dans ce navigateur et connectez-vous, puis réessayez."
        )
    return best


def _read_firefox(db_path: Path) -> list[Cookie]:
    rows = _query_sqlite(db_path)
    cookies: list[Cookie] = []
    for host, path, secure, expiry, name, value, http_only in rows:
        cookies.append(
            Cookie(
                domain=str(host),
                include_subdomains=str(host).startswith("."),
                path=str(path or "/"),
                secure=bool(secure),
                expires=int(expiry or 0),
                name=str(name),
                value=str(value),
                http_only=bool(http_only),
            )
        )
    return cookies


def _query_sqlite(db_path: Path) -> list[tuple]:
    # immutable=1 reads without taking locks, which matters while Firefox runs.
    uri = f"file:{db_path.as_posix()}?mode=ro&immutable=1"
    try:
        with sqlite3.connect(uri, uri=True, timeout=3.0) as connection:
            return list(connection.execute(COOKIE_QUERY))
    except sqlite3.Error as exc:
        logger.debug("Direct read of %s failed (%s), copying it", db_path, exc)

    with tempfile.TemporaryDirectory(prefix="diora-cookies-") as tmp:
        copy = Path(tmp) / "cookies.sqlite"
        try:
            shutil.copy2(db_path, copy)
        except OSError as exc:
            raise AccountError(
                "Le fichier de cookies est verrouillé. Fermez le navigateur et réessayez."
            ) from exc
        try:
            with sqlite3.connect(f"file:{copy.as_posix()}?mode=ro", uri=True) as connection:
                return list(connection.execute(COOKIE_QUERY))
        except sqlite3.Error as exc:
            raise AccountError(f"Base de cookies illisible : {exc}") from exc
