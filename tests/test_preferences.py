"""Preferences persist separately from campaign saves and tolerate bad input."""
from __future__ import annotations

import json
from types import SimpleNamespace

from conftest import SilentAudio
from game import preferences as prefs
from game import save as campaign_save


def test_defaults_and_path_resolve_with_actual_campaign_file(tmp_path, monkeypatch):
    save_path = tmp_path / "campaign" / "slot-1.json"
    assert prefs.path_for_save(save_path) == save_path.with_name("slot-1.preferences.json")
    monkeypatch.setattr(campaign_save, "DEFAULT_PATH", str(save_path))
    path = prefs.path_for_save()
    data = prefs.load(path)
    assert data == prefs.DEFAULTS
    assert path != save_path and not path.exists()
    data["music"] = 0.1
    assert prefs.load(path)["music"] == 0.62


def test_sanitize_uses_strict_types_clamps_and_supports_only_known_modes():
    clean = prefs.sanitize({
        "version": 999,
        "bloom": False,
        "chroma": "false",
        "grain": 0,
        "scanlines": True,
        "reduced_fx": True,
        "music": -4,
        "ambience": 4,
        "sfx": float("NaN"),
        "voice": True,
        "ambience_intensity": "normal",
        "muted": True,
        "unlocked": 26,
    })
    assert clean == {
        **prefs.DEFAULTS, "bloom": False, "scanlines": True,
        "reduced_fx": True, "music": 0.0, "ambience": 1.0,
        "ambience_intensity": "normal", "muted": True,
    }
    assert prefs.sanitize({"voice": "0.5", "ambience_intensity": []}) == prefs.DEFAULTS
    assert prefs.sanitize({"voice": 10 ** 400}) == prefs.DEFAULTS
    assert prefs.sanitize(None) == prefs.DEFAULTS


def test_round_trip_preferences_and_reset_campaign_are_separate(tmp_path):
    save_path = tmp_path / "save.json"
    save_path.write_text('{"unlocked":12,"sparks":30}', encoding="utf-8")
    before = save_path.read_bytes()
    path = prefs.path_for_save(save_path)
    values = {**prefs.DEFAULTS, "music": 0.4, "ambience_intensity": "minimal",
              "reduced_fx": True, "chroma": False, "muted": True}
    assert prefs.save(values, path)
    assert prefs.load(path) == values
    assert save_path.read_bytes() == before
    # A new campaign overwrites only the campaign file, retaining preferences.
    assert campaign_save.save(campaign_save.DEFAULTS.copy(), str(save_path))
    assert prefs.load(path) == values
    assert not list(tmp_path.glob(".preferences-*.tmp"))


def test_corrupt_json_and_partial_settings_use_defaults(tmp_path):
    path = tmp_path / "preferences.json"
    path.write_text("{", encoding="utf-8")
    assert prefs.load(path) == prefs.DEFAULTS
    path.write_text(json.dumps({"bloom": False, "voice": 0.5}), encoding="utf-8")
    assert prefs.load(path) == {**prefs.DEFAULTS, "bloom": False, "voice": 0.5}
    path.write_text('{"music":NaN,"ambience":Infinity}', encoding="utf-8")
    assert prefs.load(path) == prefs.DEFAULTS


def test_atomic_replace_failure_preserves_previous_preferences(tmp_path, monkeypatch):
    path = tmp_path / "preferences.json"
    assert prefs.save({"voice": 0.3}, path)
    previous = path.read_bytes()

    def fail(_src, _dst):
        raise OSError("replace denied")

    monkeypatch.setattr(prefs.os, "replace", fail)
    assert not prefs.save({"voice": 0.9}, path)
    assert path.read_bytes() == previous
    assert not list(tmp_path.glob(".preferences-*.tmp"))


def test_runtime_apply_capture_and_muted_state_do_not_write_disk(tmp_path):
    app = SimpleNamespace(quality={"other": True}, progress={"unlocked": 12},
                          audio=SilentAudio())
    desired = {**prefs.DEFAULTS, "bloom": False, "grain": False, "scanlines": True,
               "reduced_fx": True, "music": 0.2, "ambience": 0.3, "sfx": 0.4,
               "voice": 0.5, "ambience_intensity": "minimal", "muted": True}
    assert prefs.apply(app, desired) == desired
    assert prefs.capture(app) == desired
    assert app.quality["other"] is True
    assert app.progress == {"unlocked": 12}
    prefs.apply(app, desired)  # idempotent, already muted
    assert app.audio.muted is True
    prefs.apply(app, prefs.DEFAULTS)
    assert prefs.capture(app) == prefs.DEFAULTS
    assert list(tmp_path.iterdir()) == []


def test_apply_capture_tolerate_uninitialized_graphics_and_audio():
    app = SimpleNamespace(quality=None)
    assert prefs.capture(app) == prefs.DEFAULTS
    assert prefs.apply(app, {"bloom": False}) == {**prefs.DEFAULTS, "bloom": False}
    assert prefs.capture(app) == {**prefs.DEFAULTS, "bloom": False}


def _key(app, key):
    import pygame
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))
    app.handle_event(pygame.event.Event(pygame.KEYUP, key=key))


def _click(app, point):
    import pygame
    pos = tuple(map(int, app.canvas_to_window(point)))
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=pos))


def test_title_settings_keyboard_and_mouse_persist_and_reload(app):
    import pygame
    from game import app as app_mod
    from game import scenes
    title = app.scene
    assert isinstance(title, scenes.TitleScene)
    assert not app.preferences_path.exists()
    before = dict(app.progress)
    # Open settings by clicking the rendered menu row.
    idx = title.options.index("НАСТРОЙКИ")
    _click(app, (320, 176 + idx * 19))
    assert title.settings_open
    assert title.settings_index == 0
    _key(app, pygame.K_RETURN)  # Enter toggles, doesn't close
    assert title.settings_open and app.quality["bloom"] is False
    _key(app, pygame.K_TAB)
    assert title.settings_ui.tab == 1
    # Slider click selects a precise value, then keyboard nudges it by 10%.
    track = title.settings_ui.slider_rect(1)
    _click(app, (track.x + track.width * 0.4, track.centery))
    assert app.audio.music_volume == 0.4
    _key(app, pygame.K_RIGHT)
    assert app.audio.music_volume == 0.5
    # Cycle the background from Soft -> Normal -> Minimal.
    row = title.settings_ui.row_rect(5)
    _click(app, row.center)
    _key(app, pygame.K_RIGHT)
    assert app.audio.ambience_intensity == "minimal"
    _click(app, title.settings_ui.BACK.center)
    assert not title.settings_open
    assert app.progress == before
    assert prefs.load(app.preferences_path)["music"] == 0.5
    assert not app.preferences_path.with_name("save.json").exists()
    reloaded = app_mod.App(scale=1, headless=True)
    assert reloaded.preferences_path == app.preferences_path
    assert reloaded.quality["bloom"] is False
    assert reloaded.audio.music_volume == 0.5
    assert reloaded.audio.ambience_intensity == "minimal"


def test_pause_settings_keeps_battle_paused_and_consumes_gameplay_input(app):
    import pygame
    from game import scenes
    from game.waves import LEVEL_BY_INDEX
    scene = scenes.PlayScene(app, LEVEL_BY_INDEX[3])
    app.scene = scene
    scene.state = "play"
    _key(app, pygame.K_p)
    assert scene.paused
    app.held.add(pygame.K_a)
    _click(app, scenes.SettingsPanel.PAUSE_BUTTON.center)
    assert app.pause_settings is not None
    assert scene.paused and not app.held
    _key(app, pygame.K_q)
    assert app.scene is scene
    assert scene.paused and app.pause_settings is not None
    panel = app.pause_settings
    _click(app, panel.row_rect(4).center)
    assert app.reduced_fx and scene.fx.reduced_fx
    assert app.held == set()
    app.draw()  # overlay renders through full frame pipeline
    _key(app, pygame.K_ESCAPE)
    assert app.pause_settings is None and scene.paused
    _key(app, pygame.K_o)
    assert app.pause_settings is not None and scene.paused
    _key(app, pygame.K_ESCAPE)
    _key(app, pygame.K_ESCAPE)
    assert app.pause_settings is None and not scene.paused


def test_reduced_fx_suppresses_shake_flash_and_rgb_split_only(app, monkeypatch):
    import pygame
    from game.fx import Fx
    fx = Fx()
    fx.shake.offset = (3, -4)
    fx.flash = 1.0
    fx.chroma = 0.25
    fx.flash_color = (255, 255, 255)
    surf = pygame.Surface((32, 32))
    surf.fill((0, 0, 0))
    fx.draw_flash(surf)
    assert surf.get_at((8, 8))[:3] != (0, 0, 0)
    fx.set_reduced_fx(True)
    surf.fill((0, 0, 0))
    fx.draw_flash(surf)
    assert surf.get_at((8, 8))[:3] == (0, 0, 0)
    assert fx.shake.offset == (0, 0)
    # Effects still tick; only their rendering changes.
    assert fx.flash == 1.0 and fx.chroma == 0.25
    fx.set_reduced_fx(False)
    assert fx.shake.offset == (3, -4)
    called = []
    monkeypatch.setattr(app, "_apply_chroma", lambda *_: called.append("chroma"))
    app.quality["chroma"] = True
    app.reduced_fx = True
    app._postprocess()
    assert called == []
    app.reduced_fx = False
    app._postprocess()
    assert called == ["chroma"]
