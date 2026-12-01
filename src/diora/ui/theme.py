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
    bg="#101220",
    panel="#181B2C",
    panel_alt="#212538",
    panel_hover="#2A2F45",
    text="#F2F3FA",
    text_muted="#9AA0B8",
    accent="#6366F1",
    accent_hover="#575AEA",
    accent_soft="#2E3168",
    on_accent="#FFFFFF",
    border="#2B3046",
    danger="#F0736A",
    success="#4ADE80",
    slider_track="#373C54",
)

LIGHT = Palette(
    bg="#F4F5FB",
    panel="#FFFFFF",
    panel_alt="#E9EBF7",
    panel_hover="#DFE2F2",
    text="#171927",
    text_muted="#5B6079",
    accent="#4F52E0",
    accent_hover="#4346CC",
    accent_soft="#E5E6FF",
    on_accent="#FFFFFF",
    border="#D7DAE9",
    danger="#C0392B",
    success="#177245",
    slider_track="#D3D7E9",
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
