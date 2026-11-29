"""Small formatting helpers shared by views."""

from __future__ import annotations

import datetime as dt


def format_duration(seconds: float | int | None) -> str:
    """``3725`` -> ``1:02:05``, ``None`` -> ``--:--``."""
    if seconds is None or seconds <= 0:
        return "--:--"
    total = int(round(float(seconds)))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_position(seconds: float | int | None) -> str:
    if seconds is None or seconds < 0:
        return "0:00"
    total = int(float(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_date(timestamp: float | None) -> str:
    """Local timezone, short French format: ``29/11 14:05``."""
    if not timestamp:
        return ""
    moment = dt.datetime.fromtimestamp(timestamp, tz=dt.UTC).astimezone()
    now = dt.datetime.now().astimezone()
    if moment.date() == now.date():
        return moment.strftime("%H:%M")
    if moment.year == now.year:
        return moment.strftime("%d/%m %H:%M")
    return moment.strftime("%d/%m/%Y")


def short(text: str, limit: int = 60) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"
