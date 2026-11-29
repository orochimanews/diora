from __future__ import annotations

import sqlite3

from diora.adapters.youtube.browser_cookies import _read_firefox
from diora.adapters.youtube.cookies import (
    Cookie,
    _authorization_header,
    _parse_account_menu,
    check_login,
    keep_auth_cookies,
    load_cookies,
    parse_netscape,
    save_cookies,
)

NETSCAPE = """# Netscape HTTP Cookie File
.youtube.com\tTRUE\t/\tTRUE\t1999999999\tSID\tsecret-value
#HttpOnly_.google.com\tTRUE\t/\tFALSE\t0\tSAPISID\tabc\tdef
example.com\tFALSE\t/\tFALSE\t0\tother\tnope
"""


def test_parse_netscape_format():
    cookies = parse_netscape(NETSCAPE)
    assert len(cookies) == 3
    first = cookies[0]
    assert first.domain == ".youtube.com"
    assert first.include_subdomains is True
    assert first.secure is True
    assert first.expires == 1999999999
    assert first.name == "SID"
    assert first.value == "secret-value"


def test_httponly_prefix_and_tabs_in_value():
    cookies = parse_netscape("#HttpOnly_.google.com\tTRUE\t/\tFALSE\t0\tSAPISID\tabc\tdef")
    assert cookies[0].http_only is True
    assert cookies[0].value == "abc\tdef"


def test_save_then_load_round_trip(tmp_path):
    path = tmp_path / "cookies.txt"
    cookies = parse_netscape(NETSCAPE)
    save_cookies(path, cookies)
    reloaded = load_cookies(path)
    assert [(c.domain, c.name, c.value, c.http_only) for c in reloaded] == [
        (c.domain, c.name, c.value, c.http_only) for c in cookies
    ]


def test_keep_only_auth_domains():
    cookies = parse_netscape(NETSCAPE)
    kept = keep_auth_cookies(cookies)
    assert {cookie.name for cookie in kept} == {"SID", "SAPISID"}


def test_domain_matching():
    cookie = Cookie(".youtube.com", True, "/", True, 0, "SID", "x")
    assert cookie.matches("www.youtube.com")
    assert cookie.matches("youtube.com")
    assert not cookie.matches("example.com")


def test_read_firefox_sqlite(tmp_path):
    db = tmp_path / "cookies.sqlite"
    connection = sqlite3.connect(db)
    connection.execute(
        "CREATE TABLE moz_cookies (host TEXT, path TEXT, isSecure INTEGER, expiry INTEGER, "
        "name TEXT, value TEXT, isHttpOnly INTEGER)"
    )
    connection.execute(
        "INSERT INTO moz_cookies VALUES ('.youtube.com', '/', 1, 123, 'SID', 'v', 1)"
    )
    connection.execute(
        "INSERT INTO moz_cookies VALUES ('.example.com', '/', 0, 0, 'x', 'y', 0)"
    )
    connection.commit()
    connection.close()

    cookies = _read_firefox(db)
    assert len(cookies) == 1
    assert cookies[0].name == "SID"
    assert cookies[0].http_only is True


def test_authorization_header_is_a_sapisidhash():
    header = _authorization_header("secret", timestamp=1700000000)
    assert header.startswith("SAPISIDHASH 1700000000_")
    assert len(header.split("_")[1]) == 40  # sha1 hex digest


def test_parse_account_menu_detects_the_account_name():
    payload = {
        "actions": [
            {
                "openPopupAction": {
                    "popup": {
                        "accountSectionListRenderer": {
                            "header": {"accountItem": {"accountName": {"simpleText": "Camille"}}}
                        }
                    }
                }
            }
        ]
    }
    assert _parse_account_menu(payload) == (True, "Camille")


def test_parse_account_menu_without_name_still_detects_login():
    assert _parse_account_menu({"accountName": {}}) == (True, None)


def test_parse_account_menu_for_signed_out():
    assert _parse_account_menu({"actions": [], "responseContext": {}}) == (False, None)


def test_check_login_without_sapisid_never_hits_the_network():
    cookies = [Cookie(".youtube.com", True, "/", True, 0, "SID", "x")]
    assert check_login(cookies, timeout=0.01) == (False, None)
