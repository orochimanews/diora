from __future__ import annotations

import pytest

from diora.adapters.windows.global_hotkey import (
    MOD_ALT,
    MOD_CONTROL,
    MOD_NOREPEAT,
    MOD_SHIFT,
    to_native,
)
from diora.services.hotkey_service import GlobalHotkeyService


class FakeListener:
    def __init__(self) -> None:
        self.error: str | None = None
        self.started: list[str] = []
        self.stopped = 0
        self.on_press = None

    def start(self, combo: str, on_press) -> None:
        self.started.append(combo)
        self.on_press = on_press

    def stop(self) -> None:
        self.stopped += 1


def test_alt_p_maps_to_vk_p_with_no_repeat():
    assert to_native("Alt+p") == (MOD_ALT | MOD_NOREPEAT, 0x50)
    assert to_native("ctrl+alt+p") == (MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, 0x50)


def test_named_keys_are_translated():
    assert to_native("Control+Shift+Tab") == (
        MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT,
        0x09,
    )
    assert to_native("Super+Right") == (0x0008 | MOD_NOREPEAT, 0x27)
    assert to_native("Control+F12") == (MOD_CONTROL | MOD_NOREPEAT, 0x7B)


def test_a_global_shortcut_needs_a_modifier():
    with pytest.raises(ValueError, match="Ctrl"):
        to_native("p")


def test_unsupported_keys_are_rejected():
    with pytest.raises(ValueError):
        to_native("Control+Command")


def test_service_registers_once_and_publishes(bus):
    listener = FakeListener()
    service = GlobalHotkeyService(listener, bus)
    pressed: list[bool] = []
    bus.subscribe(GlobalHotkeyService.TOPIC, lambda: pressed.append(True))

    assert service.apply("alt+p") is None
    assert listener.started == ["Alt+p"]

    listener.on_press()
    assert pressed == [True]

    service.apply("Alt+p")  # unchanged: no needless re-registration
    assert listener.started == ["Alt+p"]

    service.apply("Control+Alt+p")
    assert listener.started == ["Alt+p", "Control+Alt+p"]
    assert listener.stopped >= 2

    service.shutdown()
    assert listener.stopped >= 3


def test_service_reports_registration_errors(bus):
    listener = FakeListener()
    listener.error = "déjà utilisé"
    service = GlobalHotkeyService(listener, bus)

    assert service.apply("Alt+p") == "déjà utilisé"
    assert service.error == "déjà utilisé"
