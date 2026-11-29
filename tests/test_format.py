from __future__ import annotations

import datetime as dt

from diora.ui.format import format_date, format_duration, format_position, short
from diora.ui.shortcuts import to_display


def test_duration_formatting():
    assert format_duration(None) == "--:--"
    assert format_duration(0) == "--:--"
    assert format_duration(59) == "0:59"
    assert format_duration(125) == "2:05"
    assert format_duration(3725) == "1:02:05"


def test_position_formatting():
    assert format_position(0) == "0:00"
    assert format_position(-3) == "0:00"
    assert format_position(3725) == "1:02:05"


def test_dates_use_the_local_timezone():
    now = dt.datetime.now().astimezone()
    text = format_date(now.timestamp())
    assert text == now.strftime("%H:%M")


def test_short_truncates_on_one_line():
    assert short("a\n b   c", 20) == "a b c"
    assert short("x" * 30, 10).endswith("…")
    assert len(short("x" * 30, 10)) == 10


def test_shortcut_display_for_arrows():
    assert to_display("Left") == "←"
    assert to_display("Control+Up") == "Ctrl+↑"
