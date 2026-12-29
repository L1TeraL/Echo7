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
