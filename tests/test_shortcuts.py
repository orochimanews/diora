from __future__ import annotations

from diora.ui.shortcuts import conflicts, from_event, normalize, parse, to_display, to_tk


class FakeEvent:
    def __init__(self, keysym: str, state: int = 0) -> None:
        self.keysym = keysym
        self.state = state


def test_parse_lowercase_and_aliases():
    assert parse("ctrl+1") == (["Control"], "1")
    assert parse("Control+Shift+K") == (["Control", "Shift"], "k")
    assert parse("space") == ([], "space")
    assert parse("ctrl+right") == (["Control"], "Right")


def test_normalize():
    assert normalize("ctrl + 1") == "Control+1"
    assert normalize("SPACE") == "space"
    assert normalize("ctrl+period") == "Control+period"


def test_to_tk_sequences():
    assert to_tk("Control+1") == "<Control-Key-1>"
    assert to_tk("Control+Right") == "<Control-Right>"
    assert to_tk("space") == "<space>"
    assert to_tk("Alt+p") == "<Alt-Key-p>"
    assert to_tk("Control+Tab") == "<Control-Tab>"
    assert to_tk("Control+Shift+Tab") == "<Control-Shift-Tab>"


def test_to_display_is_human_readable():
    assert to_display("Control+1") == "Ctrl+1"
    assert to_display("Control+Right") == "Ctrl+→"
    assert to_display("space") == "Espace"
    assert to_display("Control+period") == "Ctrl+."
    assert to_display("Alt+p") == "Alt+P"
    assert to_display("Control+Shift+Tab") == "Ctrl+Shift+Tab"


def test_from_event_builds_canonical_combo():
    assert from_event(FakeEvent("1", state=0x4)) == "Control+1"
    assert from_event(FakeEvent("F", state=0x1)) == "Shift+f"
    assert from_event(FakeEvent("space", state=0)) == "space"
    assert from_event(FakeEvent("Right", state=0x4)) == "Control+Right"


def test_from_event_ignores_modifier_keys():
    assert from_event(FakeEvent("Shift_L", state=0x1)) is None
    assert from_event(FakeEvent("Control_L", state=0x4)) is None


def test_conflict_detection():
    duplicates = conflicts({"a": "Control+1", "b": "ctrl+1", "c": "space"})
    assert list(duplicates.values()) == [["a", "b"]]
