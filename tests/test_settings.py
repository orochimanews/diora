from __future__ import annotations

import tomllib

from diora.config.settings import SHORTCUTS, Settings


def test_creates_file_with_comments(tmp_path):
    path = tmp_path / "settings.toml"
    settings = Settings.load(path)
    assert path.is_file()
    text = path.read_text(encoding="utf-8")
    assert "# Diora settings" in text
    assert "[app]" in text
    assert "[shortcuts]" in text
    assert settings.get("app", "theme") == "dark"


def test_round_trip_preserves_values(tmp_path):
    path = tmp_path / "settings.toml"
    settings = Settings.load(path)
    settings.set("app", "theme", "light")
    settings.set("app", "ui_scale", 1.25)
    settings.set("playback", "volume", 42)
    settings.set("shortcuts", "play_pause", "Control+space")
    settings.save(path)

    reloaded = Settings.load(path)
    assert reloaded.get("app", "theme") == "light"
    assert reloaded.get("app", "ui_scale") == 1.25
    assert reloaded.get("playback", "volume") == 42
    assert reloaded.get("shortcuts", "play_pause") == "Control+space"


def test_invalid_values_fall_back_to_defaults(tmp_path):
    path = tmp_path / "settings.toml"
    path.write_text(
        "[app]\ntheme = \"neon\"\nui_scale = 99\n[playback]\nvolume = \"loud\"\n",
        encoding="utf-8",
    )
    settings = Settings.load(path)
    assert settings.get("app", "theme") == "dark"
    assert settings.get("app", "ui_scale") == 1.6  # clamped
    assert settings.get("playback", "volume") == 70


def test_unknown_keys_are_preserved(tmp_path):
    path = tmp_path / "settings.toml"
    path.write_text(
        "[app]\ntheme = \"light\"\nfuture_flag = true\n\n[custom]\nanswer = 42\n",
        encoding="utf-8",
    )
    settings = Settings.load(path)
    settings.set("playback", "volume", 55)
    settings.save(path)

    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    assert raw["app"]["future_flag"] is True
    assert raw["custom"]["answer"] == 42
    assert raw["playback"]["volume"] == 55


def test_corrupted_file_is_quarantined(tmp_path):
    path = tmp_path / "settings.toml"
    path.write_text("this is not toml = = =", encoding="utf-8")
    settings = Settings.load(path)
    assert settings.get("app", "theme") == "dark"
    assert path.with_suffix(".toml.broken").is_file()
    assert path.is_file()


def test_all_shortcuts_have_a_default(tmp_path):
    settings = Settings.load(tmp_path / "settings.toml")
    assert set(settings.shortcuts()) == set(SHORTCUTS)
    assert all(settings.shortcuts().values())
