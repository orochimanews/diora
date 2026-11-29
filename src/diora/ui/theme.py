"""Visual identity: two palettes (dark / light) and the font scale.

All widgets ask this module for colours and font tuples, so switching theme or
font size is a single place to change. Nothing hardcodes a colour.
"""

from __future__ import annotations

from dataclasses import dataclass

import customtkinter as ctk

FONT_FAMILY = "Segoe UI"
MONO_FAMILY = "Consolas"


@dataclass(frozen=True)
class Palette:
    bg: str
    panel: str
    panel_alt: str
    panel_hover: str
    text: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_soft: str
    on_accent: str
    border: str
    danger: str
    success: str
    slider_track: str


DARK = Palette(
    bg="#121216",
    panel="#1A1A21",
    panel_alt="#23232D",
    panel_hover="#2C2C38",
    text="#F3F3F7",
    text_muted="#9C9CAD",
    accent="#8B5CF6",
    accent_hover="#7C4DF7",
    accent_soft="#3B2E63",
    on_accent="#FFFFFF",
    border="#2E2E3A",
    danger="#F0736A",
    success="#4ADE80",
    slider_track="#3A3A48",
)

LIGHT = Palette(
    bg="#F5F5F9",
    panel="#FFFFFF",
    panel_alt="#ECECF3",
    panel_hover="#E2E2EC",
    text="#191920",
    text_muted="#5F5F70",
    accent="#6D4AFF",
    accent_hover="#5B39E8",
    accent_soft="#E7E1FF",
    on_accent="#FFFFFF",
    border="#DADAE4",
    danger="#C0392B",
    success="#177245",
    slider_track="#D6D6E2",
)

PALETTES = {"dark": DARK, "light": LIGHT}

# Base sizes in pixels at scale 1.0 (before the user's ui_scale).
SIZES = {
    "small": 12,
    "body": 14,
    "nav": 15,
    "title": 17,
    "hero": 21,
    "icon": 18,
    "icon_large": 22,
}


class Theme:
    def __init__(self, mode: str = "dark", scale: float = 1.0) -> None:
        self.mode = mode if mode in PALETTES else "dark"
        self.scale = max(0.8, min(1.6, float(scale)))
        self.p = PALETTES[self.mode]

    def font(self, size: str | int = "body", weight: str = "normal") -> tuple:
        pixels = SIZES[size] if isinstance(size, str) else int(size)
        return (FONT_FAMILY, max(9, int(round(pixels * self.scale))), weight)

    def mono(self, size: str | int = "small") -> tuple:
        pixels = SIZES[size] if isinstance(size, str) else int(size)
        return (MONO_FAMILY, max(9, int(round(pixels * self.scale))))

    def icon_font(self, size: str | int = "icon") -> tuple:
        pixels = SIZES[size] if isinstance(size, str) else int(size)
        return (ICON_FAMILY, max(10, int(round(pixels * self.scale))))

    # Shortcut used everywhere: theme.c("accent") reads better than theme.p.accent.
    def c(self, name: str) -> str:
        return getattr(self.p, name)


ICON_FAMILY = "Segoe MDL2 Assets"


def apply(theme: Theme) -> None:
    ctk.set_appearance_mode(theme.mode)
    ctk.set_widget_scaling(theme.scale)
    ctk.set_window_scaling(theme.scale)
