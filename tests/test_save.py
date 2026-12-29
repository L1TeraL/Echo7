from __future__ import annotations

import json

from game import save as save_mod


def test_defaults_when_file_missing(tmp_path) -> None:
    data = save_mod.load(str(tmp_path / "missing.json"))
    assert data["unlocked"] == 1
    assert data["best_score"] == 0
    assert data["endings"] == []


def test_round_trip(tmp_path) -> None:
    path = str(tmp_path / "save.json")
    payload = {
        "version": save_mod.SAVE_VERSION,
        "unlocked": 4,
        "best_score": 12345,
        "best_shards": 9,
        "best_combo": 6,
        "runs": 3,
        "endings": ["true", "duty"],
        "days_done": [1],
        "day_choices": {"1": "habitat"},
        "sparks": 145,
        "owned_weapons": ["impulse", "fan", "lancet"],
        "active_weapon": "lancet",
        "ship_upgrades": {"armor": 2, "engine": 1, "shield": 0, "weapon": 3},
        "station_upgrades": {"oxygen": 2, "manipulator": 1, "circuit": 1},
        "chapter": 1,
        "chapters_completed": [],
        "alien_mods": {"weapon": None, "hull": None},
        "alien_mods_owned": [],
        "story_flags": {},
        "run_checkpoint": None,
    }
    save_mod.save(payload, path)
    loaded = save_mod.load(path)
    # Chapter 1 completion is also inferred from true/duty endings.
    assert loaded["chapters_completed"] == [1]
    payload["chapters_completed"] = [1]
    assert loaded == payload


def test_corrupt_file_falls_back(tmp_path) -> None:
    path = tmp_path / "save.json"
    path.write_text("{not json", encoding="utf-8")
    data = save_mod.load(str(path))
    assert data["unlocked"] == 1
    assert data["endings"] == []


def test_unlocked_is_clamped_and_unknown_fields_ignored(tmp_path) -> None:
    path = tmp_path / "save.json"
    path.write_text(json.dumps({"unlocked": 99, "endings": ["true", 4, "silence"]}), encoding="utf-8")
    data = save_mod.load(str(path))
    assert data["unlocked"] == 26
    assert data["endings"] == ["true", "silence"]


def test_legacy_six_watch_save_does_not_break_the_menu(tmp_path) -> None:
    """A pre-expansion save is clamped into the new twelve-watch range."""
    path = tmp_path / "save.json"
    path.write_text(json.dumps({"unlocked": 2, "best_score": 2310}), encoding="utf-8")
    data = save_mod.load(str(path))
    assert data["version"] == save_mod.SAVE_VERSION
    assert data["unlocked"] == 2
    assert data["best_score"] == 2310


def test_v2_save_migrates_to_day_defaults(tmp_path) -> None:
    path = tmp_path / "save.json"
    path.write_text(json.dumps({
        "version": 2,
        "unlocked": 8,
        "best_score": 9000,
        "endings": ["duty"],
    }), encoding="utf-8")
    data = save_mod.load(str(path))
    assert data["version"] == save_mod.SAVE_VERSION
    assert data["unlocked"] == 8
    assert data["best_score"] == 9000
    assert data["days_done"] == []
    assert data["day_choices"] == {}


def test_day_fields_are_sanitized(tmp_path) -> None:
    path = tmp_path / "save.json"
    path.write_text(json.dumps({
        "days_done": [1, 3, 3, 9, "x"],
        "day_choices": {"1": "habitat", "2": 5, "4": "beacon"},
    }), encoding="utf-8")
    data = save_mod.load(str(path))
    assert data["days_done"] == [1, 3]
    assert data["day_choices"] == {"1": "habitat", "4": "beacon"}


def test_explicit_path_beats_the_default(tmp_path, monkeypatch) -> None:
    """Dev tools and headless runs pass their own throwaway save path."""
    monkeypatch.setattr(save_mod, "DEFAULT_PATH", str(tmp_path / "real.json"))
    target = tmp_path / "throwaway.json"
    save_mod.save({"unlocked": 7}, str(target))
    assert target.exists()
    assert not (tmp_path / "real.json").exists()
    assert save_mod.load(str(target))["unlocked"] == 7


def test_v3_save_migrates_to_default_workshop_profile(tmp_path) -> None:
    path = tmp_path / "save.json"
    path.write_text(json.dumps({
        "version": 3,
        "unlocked": 9,
        "best_score": 4321,
        "best_shards": 11,
        "best_combo": 8,
        "runs": 4,
        "endings": ["duty"],
        "days_done": [1, 2],
        "day_choices": {"1": "habitat", "2": "registry"},
    }), encoding="utf-8")
    data = save_mod.load(str(path))
    assert data["version"] == save_mod.SAVE_VERSION == 6
    assert data["unlocked"] == 9
    assert data["best_score"] == 4321
    assert data["best_shards"] == 11
    assert data["best_combo"] == 8
    assert data["runs"] == 4
    assert data["endings"] == ["duty"]
    assert data["days_done"] == [1, 2]
    assert data["day_choices"] == {"1": "habitat", "2": "registry"}
    assert data["sparks"] == 0
    assert data["owned_weapons"] == ["impulse"]
    assert data["active_weapon"] == "impulse"
    assert data["ship_upgrades"] == {
        "armor": 0, "engine": 0, "shield": 0, "weapon": 0,
    }
    assert data["station_upgrades"] == {"oxygen": 0, "manipulator": 0, "circuit": 0}


def test_workshop_fields_are_sanitized_on_load(tmp_path) -> None:
    path = tmp_path / "save.json"
    path.write_text(json.dumps({
        "sparks": "999",
        "owned_weapons": ["impulse", "fan", "fan", "laser", 7],
        "active_weapon": "plasma",
        "ship_upgrades": {
            "armor": -4, "engine": "3", "shield": True,
            "weapon": 99, "unknown": 2,
        },
        "station_upgrades": {
            "oxygen": 2.9, "manipulator": False, "circuit": "x", "extra": 1,
        },
    }), encoding="utf-8")
    data = save_mod.load(str(path))
    assert data["sparks"] == 0
    assert data["owned_weapons"] == ["impulse", "fan"]
    assert data["active_weapon"] == "impulse"
    assert data["ship_upgrades"] == {
        "armor": 0, "engine": 0, "shield": 0, "weapon": 3,
    }
    assert data["station_upgrades"] == {"oxygen": 2, "manipulator": 0, "circuit": 0}

    path.write_text(json.dumps({
        "sparks": -12,
        "owned_weapons": "fan",
        "active_weapon": "fan",
        "ship_upgrades": "broken",
        "station_upgrades": ["broken"],
    }), encoding="utf-8")
    data = save_mod.load(str(path))
    assert data["sparks"] == 0
    assert data["owned_weapons"] == ["impulse"]
    assert data["active_weapon"] == "impulse"
    assert data["ship_upgrades"] == {
        "armor": 0, "engine": 0, "shield": 0, "weapon": 0,
    }
    assert data["station_upgrades"] == {"oxygen": 0, "manipulator": 0, "circuit": 0}
