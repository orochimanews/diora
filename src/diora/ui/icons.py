"""Icon glyphs from the Windows "Segoe MDL2 Assets" font.

Using the system icon font keeps the UI crisp at any scale, costs no asset
download, and avoids colour-emoji rendering problems in Tk. Each glyph has a
single meaning; a cross in a circle is used for remove, never a trash can.
"""

from __future__ import annotations

GLYPHS = {
    "search": "\uE721",
    "history": "\uE81C",
    "account": "\uE77B",
    "settings": "\uE713",
    "list": "\uE8FD",
    "edit": "\uE70F",
    "play": "\uE768",
    "pause": "\uE769",
    "stop": "\uE71A",
    "previous": "\uE892",
    "next": "\uE893",
    "volume": "\uE767",
    "mute": "\uE74F",
    "close": "\uE711",
    "remove": "\uE894",  # cross inside a circle
    "check": "\uE73E",
    "refresh": "\uE72C",
    "download": "\uE896",
    "folder": "\uE8B7",
    "heart": "\uEB51",
    "heart_outline": "\uEB52",
    "chevron_down": "\uE70D",
    "chevron_up": "\uE70E",
    "chevron_left": "\uE76B",
    "chevron_right": "\uE76C",
    "info": "\uE946",
    "warning": "\uE7BA",
    "error": "\uE783",
    "link": "\uE71B",
    "add": "\uE710",
    "plus": "\uE710",
    "minus": "\uE738",
    "music": "\uE8D6",
    "video": "\uE714",
    "lock": "\uE72E",
    "globe": "\uE774",
}


def icon(name: str) -> str:
    return GLYPHS.get(name, GLYPHS["info"])
