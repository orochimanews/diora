"""Windows helpers that Tk cannot express (work area, title bar colour)."""

from __future__ import annotations

import ctypes
import logging
import tkinter as tk
from ctypes import wintypes

logger = logging.getLogger(__name__)

SPI_GETWORKAREA = 0x0030
DWMWA_USE_IMMERSIVE_DARK_MODE = 20


def work_area(root: tk.Misc) -> tuple[int, int, int, int]:
    """Desktop area available to windows, in physical pixels.

    ``winfo_screenwidth`` is unreliable under Windows DPI virtualisation (it can
    report logical pixels while widget sizes are physical), so the Win32 work
    area is used instead. Falls back to Tk values if the call fails.
    """
    try:
        rect = wintypes.RECT()
        ok = ctypes.windll.user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0)
        if ok:
            return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top
    except Exception:  # noqa: BLE001 - not running on Windows
        logger.debug("Could not read the desktop work area", exc_info=True)
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


def set_dark_titlebar(root: tk.Misc, dark: bool) -> None:
    if not hasattr(ctypes, "windll"):
        return
    try:
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        value = ctypes.c_int(1 if dark else 0)
        for attribute in (DWMWA_USE_IMMERSIVE_DARK_MODE, 19):  # 19 = older Win10 builds
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)
            ) == 0:
                return
    except Exception:  # noqa: BLE001 - cosmetic only
        logger.debug("Could not theme the title bar", exc_info=True)


def window_scaling(root: tk.Misc) -> float:
    """Effective CTk scaling (user scale × DPI scale).

    CustomTkinter multiplies ``geometry`` sizes by this factor, while window
    positions and ``winfo_width`` stay in physical pixels. Sizes must therefore
    be stored in logical units to avoid a window that grows or shrinks on every
    launch.
    """
    import customtkinter as ctk

    try:
        return float(ctk.ScalingTracker.get_window_scaling(root)) or 1.0
    except Exception:  # noqa: BLE001
        return 1.0


def to_logical(root: tk.Misc, pixels: int) -> int:
    return max(1, int(round(pixels / window_scaling(root))))


def to_physical(root: tk.Misc, pixels: int) -> int:
    return int(round(pixels * window_scaling(root)))
