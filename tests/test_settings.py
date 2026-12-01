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


def test_window_size_defaults_to_last(tmp_path):
    settings = Settings.load(tmp_path / "settings.toml")
    assert settings.get("app", "window_size") == "last"


def test_invalid_window_size_falls_back_to_last(tmp_path):
    path = tmp_path / "settings.toml"
    path.write_text('[app]\nwindow_size = "giant"\n', encoding="utf-8")
    assert Settings.load(path).get("app", "window_size") == "last"


def test_window_presets_fit_the_minimum_size():
    from diora.ui.main_window import MIN_HEIGHT, MIN_WIDTH, WINDOW_PRESETS

    for width, height in WINDOW_PRESETS.values():
        assert width >= MIN_WIDTH
        assert height >= MIN_HEIGHT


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


def test_play_pause_default_returns_to_space(tmp_path):
    # The previous build briefly saved Alt+P as the in-app default; Alt+P is
    # now the global shortcut, so that untouched default moves back to Space.
    path = tmp_path / "settings.toml"
    path.write_text('[shortcuts]\nplay_pause = "Alt+p"\n', encoding="utf-8")
    assert Settings.load(path).shortcuts()["play_pause"] == "space"


def test_custom_play_pause_is_kept(tmp_path):
    path = tmp_path / "settings.toml"
    path.write_text('[shortcuts]\nplay_pause = "Control+space"\n', encoding="utf-8")
    assert Settings.load(path).shortcuts()["play_pause"] == "Control+space"


def test_play_pause_and_global_defaults(tmp_path):
    shortcuts = Settings.load(tmp_path / "settings.toml").shortcuts()
    assert shortcuts["play_pause"] == "space"
    assert shortcuts["play_pause_global"] == "Alt+p"


def test_tab_cycling_shortcuts_have_chrome_defaults(tmp_path):
    shortcuts = Settings.load(tmp_path / "settings.toml").shortcuts()
    assert shortcuts["next_tab"] == "Control+Tab"
    assert shortcuts["previous_tab"] == "Control+Shift+Tab"


def test_old_tab_shortcuts_are_shifted_for_the_playlists_tab(tmp_path):
    path = tmp_path / "settings.toml"
    path.write_text(
        '[shortcuts]\n'
        'nav_search = "Control+1"\n'
        'nav_history = "Control+8"\n'
        'nav_account = "Control+3"\n'
        'nav_settings = "Control+9"\n',
        encoding="utf-8",
    )
    shortcuts = Settings.load(path).shortcuts()

    assert shortcuts["nav_playlists"] == "Control+1"
    assert shortcuts["nav_search"] == "Control+2"  # untouched default: shifted
    assert shortcuts["nav_history"] == "Control+8"  # already custom: kept
    assert shortcuts["nav_account"] == "Control+5"  # shifted by Playlists then Radio
    assert shortcuts["nav_settings"] == "Control+9"  # already custom: kept


def test_radio_tab_shortcuts_shift_the_older_tabs(tmp_path):
    path = tmp_path / "settings.toml"
    path.write_text(
        '[shortcuts]\n'
        'nav_search = "Control+2"\n'
        'nav_history = "Control+3"\n'
        'nav_account = "Control+4"\n'
        'nav_local = "Control+5"\n'
        'nav_settings = "Control+6"\n',
        encoding="utf-8",
    )
    shortcuts = Settings.load(path).shortcuts()

    assert shortcuts["nav_search"] == "Control+2"
    assert shortcuts["nav_radio"] == "Control+3"
    assert shortcuts["nav_history"] == "Control+4"
    assert shortcuts["nav_account"] == "Control+5"
    assert shortcuts["nav_local"] == "Control+6"
    assert shortcuts["nav_settings"] == "Control+7"
