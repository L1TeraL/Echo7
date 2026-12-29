"""Regression tests for the active campaign save and isolated practice mode."""
from __future__ import annotations

import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pygame
import pytest

from game import campaign, level_select, save as save_mod, scenes, settings as S, station_story
from game.waves import LEVEL_BY_INDEX


def _watch(index, shards=1, score=100, boss=False):
    return SimpleNamespace(snapshot=lambda: {
        "watch": index, "score": score, "shards": shards, "kills": 4,
        "best_combo": 2, "sparks": 5, "boss_cleared": boss,
    })


@pytest.mark.parametrize("index", [3, 8, 11])
def test_resume_keeps_run_totals_and_final_outcome(app, monkeypatch, index):
    # Historical records must never be treated as this campaign's totals.
    app.progress["best_shards"] = 99
    app.stats.score = 800
    app.stats.shards = S.TRUE_ENDING_SHARDS - 2
    app.stats.kills = 10
    app.stats.best_combo = 5
    monkeypatch.setattr(app, "_go_cutscene", lambda *args, **kwargs: None)
    app.finish_watch(_watch(index, shards=2))
    before = app.stats.as_dict()
    cp = app.progress["run_checkpoint"]
    assert cp["watch"] == index + 1
    assert cp["stats"]["shards"] == S.TRUE_ENDING_SHARDS
    app.progress = save_mod.load(app.save_path)
    app.reset_run()
    # Ignore actual scene rendering: the resume routing still chooses it.
    app.continue_game()
    after = app.stats.as_dict()
    assert {k: v for k, v in before.items() if k != "watch"} == {
        k: v for k, v in after.items() if k != "watch"}
    assert app.current_watch == index + 1
    app.show_ending()
    assert "true" in app.progress["endings"]


@pytest.mark.parametrize("index", [12, 26])
def test_final_pending_resumes_finale_not_next_watch(app, monkeypatch, index):
    app.progress["unlocked"] = index
    app.stats.shards = 11
    monkeypatch.setattr(app, "_go_cutscene", lambda *args, **kwargs: None)
    scene = _watch(index, shards=2, boss=True)
    app.finish_watch(scene)
    assert app.progress["run_checkpoint"]["stage"] == "final_pending"
    assert app.progress["unlocked"] == index
    saved = save_mod.load(app.save_path)
    app.progress = saved
    app.reset_run()
    calls = []
    monkeypatch.setattr(app, "_after_watch", calls.append)
    app.continue_game()
    assert calls == [index]
    assert app.stats.shards == 13
    assert app.last_boss_cleared


def test_chapter_one_ending_pending_resumes_until_epilogue_done(app, monkeypatch):
    app.stats.shards = S.TRUE_ENDING_SHARDS
    app.current_watch = 12
    monkeypatch.setattr(app, "_go_cutscene", lambda *args, **kwargs: None)
    app.show_ending()
    assert app.progress["run_checkpoint"]["stage"] == "ending_pending"
    assert app.progress["unlocked"] == 13
    app.progress = save_mod.load(app.save_path)
    app.reset_run()
    app.continue_game()
    assert app.stats.shards == S.TRUE_ENDING_SHARDS
    assert app.progress["run_checkpoint"]["ending_kind"] == "true"
    app.show_credits()
    assert app.progress["run_checkpoint"]["stage"] == "watch"
    assert app.progress["run_checkpoint"]["watch"] == 13


def test_completed_day_banks_collectibles_once_including_checkpoint(app, monkeypatch):
    app.progress["unlocked"] = 5
    scene = SimpleNamespace(day=1, next_watch=5, choice=None, sparks=20, collected_shards=2)
    monkeypatch.setattr(app, "_go_cutscene", lambda *args, **kwargs: None)
    app.complete_day(scene)
    first = app.stats.as_dict()
    assert first["shards"] == station_story.DAY_REWARD_SHARDS + 2
    assert app.progress["sparks"] == 20
    app.complete_day(scene)
    # A recreated instance of an already-completed day is no additional reward.
    app.complete_day(SimpleNamespace(day=1, next_watch=5, choice=None, sparks=20, collected_shards=2))
    assert app.stats.as_dict() == first
    saved = save_mod.load(app.save_path)
    assert saved["run_checkpoint"]["stats"]["shards"] == first["shards"]
    assert saved["sparks"] == 20


def test_practice_mode_isolates_nested_profile_and_all_transitions(app, monkeypatch):
    app.progress["sparks"] = 40
    app.progress["unlocked"] = 8
    app._save()
    path = Path(app.save_path or save_mod.DEFAULT_PATH)
    disk_before = path.read_bytes()
    profile_before = copy.deepcopy(app.progress)
    selector = level_select.LevelSelectScene(app)
    selector.selected = 12  # chapter 2
    selector.jump()
    assert app.test_run
    app.progress["ship_upgrades"]["armor"] = 3
    monkeypatch.setattr(app, "_go_cutscene", lambda *args, **kwargs: None)
    app.finish_watch(_watch(13))
    app.start_watch(14)
    assert app.test_run
    app.start_day(4, 17)
    assert app.test_run
    app.complete_day(SimpleNamespace(day=4, next_watch=17, choice=None, sparks=15, collected_shards=1))
    app._complete_chapter2()
    assert path.read_bytes() == disk_before
    app.quit_to_menu()
    assert not app.test_run
    assert app.progress == profile_before
    assert path.read_bytes() == disk_before


def test_legacy_checkpoint_does_not_import_historical_totals(tmp_path):
    path = tmp_path / "legacy.json"
    path.write_text(json.dumps({"version": 5, "unlocked": 8, "best_shards": 99}), encoding="utf-8")
    data = save_mod.load(str(path))
    assert data["version"] == 6
    assert data["best_shards"] == 99
    assert data["run_checkpoint"] is None


def test_new_campaign_preserves_historical_ending_but_not_completion(app, monkeypatch):
    app.progress["endings"] = ["true"]
    app.progress["unlocked"] = 26
    monkeypatch.setattr(app, "_go_cutscene", lambda *args, **kwargs: None)
    app.new_game()
    data = save_mod.load(app.save_path)
    assert data["endings"] == ["true"]
    assert data["chapters_completed"] == []
    assert data["unlocked"] == 1
    assert data["run_checkpoint"]["stats"]["shards"] == 0


def test_focus_loss_clears_keys_and_pauses_active_scene(app):
    app.scene = scenes.PlayScene(app, LEVEL_BY_INDEX[1])
    app.scene.state = "play"
    app.held.update((pygame.K_a, pygame.K_SPACE))
    app.handle_event(pygame.event.Event(pygame.WINDOWFOCUSLOST))
    assert not app.held
    assert app.scene.paused
    assert app.audio.paused
    app._advance_simulation(0.1)
    assert app._simulation_accumulator == 0.0
    app.handle_event(pygame.event.Event(pygame.WINDOWFOCUSGAINED))
    assert app.scene.paused  # resume is explicit, never shoot by accident


@pytest.mark.parametrize("fps", [30, 60, 144])
def test_fixed_step_matches_elapsed_time(app, monkeypatch, fps):
    calls = []
    monkeypatch.setattr(app, "update", calls.append)
    for _ in range(fps):
        app._advance_simulation(1 / fps)
    assert len(calls) == S.FPS
    assert all(dt == 1 / S.FPS for dt in calls)


def test_save_failure_surfaces_a_toast_without_damaging_old_file(app, monkeypatch):
    app._save()
    path = Path(app.save_path or save_mod.DEFAULT_PATH)
    before = path.read_bytes()
    def denied(*args):
        raise OSError("permission denied")
    monkeypatch.setattr(save_mod.os, "replace", denied)
    app._save()
    assert path.read_bytes() == before
    assert app.toast == "ОШИБКА СОХРАНЕНИЯ"
    assert list(path.parent.glob(".save-*")) == []

def test_silence_ending_can_be_acknowledged_and_final_watch_retried(app, monkeypatch):
    app.progress["unlocked"] = 12
    app.progress["days_done"] = [1, 2, 3]
    app.current_watch = 12
    app.stats.shards = S.TRUE_ENDING_SHARDS - 2
    before = app.stats.as_dict()
    monkeypatch.setattr(app, "_go_cutscene", lambda *args, **kwargs: None)
    app.game_over("hull", _watch(12, shards=1).snapshot())
    assert app.stats.shards == before["shards"] + 1
    assert app.progress["run_checkpoint"]["stage"] == "silence_pending"
    app.progress = save_mod.load(app.save_path)
    app.reset_run()
    app.continue_game()
    assert app.stats.shards == before["shards"] + 1
    app.show_credits()
    assert app.progress["run_checkpoint"]["stage"] == "watch"
    assert app.progress["run_checkpoint"]["stats"]["shards"] == before["shards"]
    app.quit_to_menu()
    app.continue_game()
    assert app.current_watch == 12
    assert app.stats.shards == before["shards"]
