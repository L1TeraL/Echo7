"""Chapter 2 campaign integration, schedule, save migration and full flow."""
from __future__ import annotations

import json

import pygame
import pytest

from conftest import advance
from game import app as app_mod
from game import campaign, intermission, level_select, progression, save as save_mod
from game import scenes, settings as S, station, station_story
from game.chapter2 import battle, levels, story as story2
from game.chapter2.finale import FinaleScene


def _settle(app, limit: int = 50):
    """Advance through dialogues/intermission until a playable scene."""
    for _ in range(limit):
        sc = app.scene
        if isinstance(sc, scenes.DialogueScene):
            sc.finish()
            advance(app, 0.35)
            continue
        if isinstance(sc, intermission.IntermissionScene):
            sc.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
            advance(app, 0.35)
            continue
        break
    return app.scene


def _solve_battle(scene: battle.Chapter2BattleScene) -> None:
    if scene.level.boss:
        boss = scene.debug_spawn_boss()
        boss.invuln_t = 0.0
        if hasattr(boss, "fragments"):
            for fragment in list(boss.fragments):
                fragment.damage(99999, scene)
            boss.core_vulnerable = True
            boss.targetable = True
            boss.invuln_t = 0.0
        if getattr(boss, "is_leviathan", False):
            boss.vulnerable = True
            boss.targetable = True
            boss.invuln_t = 0.0
        boss.damage(999999, scene)
    else:
        scene._queue_idx = len(scene._spawn_queue)
        scene.enemies.clear()
        if scene.escort is not None:
            scene.escort.progress = 0.99999
        if scene.level.objective == "anomaly_survival":
            # This watch requires surviving the clock, not emptying the swarm.
            scene.play_t = scene.level.duration
        scene.update(1 / 60)
        if scene.state != "cleared" and scene.escort is not None:
            scene.escort.progress = 1.0
            scene.update(1 / 60)
    assert scene.state == "cleared"


def _solve_day(scene: station.DayShiftScene) -> None:
    if scene.state == "briefing":
        scene.start_play()
    for task in scene.tasks[:-1]:
        task.done = True
        task.progress = task.need
        if task.kind == "socket":
            task.filled = True
    final = scene.final_task
    scene.player.pos.update(final.x, final.y)
    scene.keys = scene.build_keys()
    scene.interact()
    assert scene.state == "choice"
    scene.finish_day(scene._sd.DAY_CHOICES[scene.day][0][0])


# ---------------------------------------------------------------------------
# Structure and configuration
# ---------------------------------------------------------------------------

def test_two_chapters_and_global_numbering() -> None:
    assert [c.id for c in campaign.CHAPTERS] == [1, 2]
    assert campaign.CHAPTER_1.watches == tuple(range(1, 13))
    assert campaign.CHAPTER_2.watches == tuple(range(13, 27))
    assert campaign.total_watches() == 26
    assert campaign.chapter_for_watch(1) is campaign.CHAPTER_1
    assert campaign.chapter_for_watch(12) is campaign.CHAPTER_1
    assert campaign.chapter_for_watch(13) is campaign.CHAPTER_2
    assert campaign.chapter_for_watch(26) is campaign.CHAPTER_2
    assert campaign.chapter_for_watch(27) is None
    assert campaign.local_watch_index(13) == 1
    assert campaign.local_watch_index(26) == 14
    assert campaign.watch_from_chapter(2, 1) == 13
    assert campaign.watch_from_chapter(2, 14) == 26
    assert campaign.is_chapter_final_watch(12)
    assert campaign.is_chapter_final_watch(26)
    assert not campaign.is_chapter_final_watch(25)


def test_day_schedule_is_configured_in_campaign() -> None:
    assert campaign.CHAPTER_1.days == ((4, 1), (8, 2), (11, 3))
    assert campaign.CHAPTER_2.days == ((16, 4), (20, 5), (24, 6))
    assert campaign.day_after_watch(4) == 1
    assert campaign.day_after_watch(16) == 4
    assert campaign.day_after_watch(20) == 5
    assert campaign.day_after_watch(24) == 6
    assert campaign.day_before_watch(17) == 4
    assert campaign.day_next_watch(4) == 17
    assert campaign.day_next_watch(6) == 25
    assert campaign.days_for_chapter(2) == (4, 5, 6)
    assert campaign.chapter_for_day(4) is campaign.CHAPTER_2
    # Chapter 1 placement stays unchanged.
    assert station_story.DAY_AFTER_WATCH[4] == 1
    assert station_story.DAY_BEFORE_WATCH[12] == 3


def test_fourteen_chapter_two_watches_with_required_milestones() -> None:
    assert len(levels.LEVELS) == 14
    assert sorted(levels.LEVEL_BY_INDEX) == list(range(13, 27))
    assert sorted(levels.LEVEL_BY_LOCAL) == list(range(1, 15))
    assert [lv.local for lv in levels.LEVELS] == list(range(1, 15))
    by_local = {lv.local: lv for lv in levels.LEVELS}
    assert by_local[3].boss == "fortress"
    assert by_local[7].boss == "leviathan_first"
    assert by_local[9].boss == "distorter"
    assert by_local[14].boss == "leviathan_final"
    assert by_local[4].objective == "defense"
    assert by_local[8].objective == "escort"
    assert by_local[6].objective == "anomaly_survival"
    assert by_local[11].objective == "defense"
    # No meteors anywhere in chapter 2 configs.
    for lv in levels.LEVELS:
        assert "meteor" not in repr(lv).lower()
        assert lv.waves
    # Clean arenas for both Leader fights.
    for local in (7, 14):
        assert by_local[local].arena_objects == ()
        assert not by_local[local].allows_arena_objects
    # First meeting is smaller than the final fight.
    assert by_local[7].tier < by_local[14].tier
    # Every chapter 2 watch has a name/tagline/intro.
    for local in range(1, 15):
        assert story2.WATCH_NAMES[local]
        assert story2.WATCH_TAGLINES[local]
        assert story2.INTROS[local]
    for local in range(1, 14):
        assert story2.OUTROS[local]


def test_chapter_two_days_have_titles_and_three_shift_ids() -> None:
    from game.chapter2 import day_data
    assert sorted(day_data.DAY_TITLES) == [4, 5, 6]
    assert "СЛЕДЫ" in day_data.DAY_TITLES[4]
    assert "ЗАРАЖЕНИЕ" in day_data.DAY_TITLES[5]
    assert "ВНУТРИ" in day_data.DAY_TITLES[6]
    assert story2.DAY_FLAGS[6]["organism_inside"] is True


# ---------------------------------------------------------------------------
# Save compatibility
# ---------------------------------------------------------------------------

def test_old_completed_chapter_one_save_migrates_to_chapter_two(tmp_path) -> None:
    path = tmp_path / "save.json"
    path.write_text(json.dumps({
        "version": 4, "unlocked": 12, "best_score": 53165, "best_shards": 32,
        "best_combo": 7, "endings": ["duty", "silence", "true"],
        "days_done": [1], "day_choices": {"1": "habitat"},
        "sparks": 3639, "owned_weapons": ["impulse", "fan"],
        "active_weapon": "fan",
        "ship_upgrades": {"armor": 3, "engine": 3, "shield": 3, "weapon": 3},
        "station_upgrades": {"oxygen": 2, "manipulator": 2, "circuit": 1},
    }), encoding="utf-8")
    data = save_mod.load(str(path))
    assert data["version"] == save_mod.SAVE_VERSION == 6
    assert data["unlocked"] == 13
    assert data["chapter"] == 2
    assert data["chapters_completed"] == [1]
    # Nothing from chapter 1 is reset.
    assert data["best_score"] == 53165
    assert data["best_shards"] == 32
    assert data["days_done"] == [1]
    assert data["day_choices"] == {"1": "habitat"}
    assert data["sparks"] == 3639
    assert data["owned_weapons"] == ["impulse", "fan"]
    assert data["active_weapon"] == "fan"
    assert data["ship_upgrades"] == {"armor": 3, "engine": 3, "shield": 3, "weapon": 3}
    assert data["station_upgrades"] == {"oxygen": 2, "manipulator": 2, "circuit": 1}
    assert data["alien_mods"] == {"weapon": None, "hull": None}
    assert data["story_flags"] == {}


def test_old_save_without_chapter_one_win_does_not_skip_it(tmp_path) -> None:
    path = tmp_path / "save.json"
    path.write_text(json.dumps({
        "version": 4, "unlocked": 12, "endings": ["silence"], "days_done": [1, 2],
    }), encoding="utf-8")
    data = save_mod.load(str(path))
    assert data["unlocked"] == 12
    assert data["chapter"] == 1
    assert data["chapters_completed"] == []
    # An old unfinished save at watch 8 remains in chapter 1.
    path.write_text(json.dumps({"version": 2, "unlocked": 8, "endings": ["duty"]}),
                    encoding="utf-8")
    data = save_mod.load(str(path))
    assert data["unlocked"] == 8
    assert data["chapter"] == 1


def test_new_save_fields_round_trip_and_sanitize(tmp_path) -> None:
    path = tmp_path / "save.json"
    payload = {
        "version": 5, "unlocked": 26, "chapter": 2,
        "chapters_completed": [1, 2, 7, True],
        "days_done": [1, 4, 5, 6, 9],
        "day_choices": {"4": "log", "6": "keep", "9": "x", "5": 3},
        "sparks": 80, "owned_weapons": ["impulse", "beam"],
        "active_weapon": "beam",
        "ship_upgrades": {"armor": 2, "engine": 1, "shield": 0, "weapon": 1},
        "station_upgrades": {"oxygen": 1, "manipulator": 0, "circuit": 0},
        "alien_mods_owned": ["gravity_plasma", "biomech_engine", "nope",
                             "gravity_plasma"],
        "alien_mods": {"weapon": "gravity_plasma", "hull": "gravity_plasma",
                       "extra": "x"},
        "story_flags": {
            "organism_inside": True, "sova_stage": 5, "note": "ok",
            "bad key": True, "huge": 10 ** 12, "nested": {"x": 1},
        },
        "endings": ["true"],
    }
    save_mod.save(payload, path)
    data = save_mod.load(str(path))
    assert data["unlocked"] == 26 and data["chapter"] == 2
    assert data["chapters_completed"] == [1, 2]
    assert data["days_done"] == [1, 4, 5, 6]
    assert data["day_choices"] == {"4": "log", "6": "keep"}
    assert data["owned_weapons"] == ["impulse", "beam"]
    assert data["active_weapon"] == "beam"
    # gravity_plasma is a weapon mod and cannot be installed in the hull slot.
    assert data["alien_mods"] == {"weapon": "gravity_plasma", "hull": None}
    assert data["alien_mods_owned"] == ["gravity_plasma", "biomech_engine"]
    assert data["story_flags"]["organism_inside"] is True
    assert data["story_flags"]["sova_stage"] == 5
    assert "bad key" not in data["story_flags"]
    assert "nested" not in data["story_flags"]
    assert data["story_flags"]["huge"] == 1000000


def test_saving_does_not_serialize_runtime_summary(app) -> None:
    app.last_watch_summary = {"watch": 13, "score": 1, "shards": 0, "sparks": 1}
    app._save()
    save_path = app.save_path or save_mod.DEFAULT_PATH
    with open(save_path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    assert "last_watch_summary" not in raw
    assert raw["version"] == save_mod.SAVE_VERSION == 6


# ---------------------------------------------------------------------------
# App integration and full chapter flow
# ---------------------------------------------------------------------------

def test_continue_after_old_save_enters_chapter_two(app) -> None:
    app.progress.update({
        "unlocked": 13, "chapter": 2, "days_done": [1, 2, 3],
        "chapters_completed": [1],
    })
    app._save()
    app.continue_game()
    advance(app, 0.4)
    assert app.current_watch == 13
    assert isinstance(app.scene, scenes.CutsceneScene)
    assert "ГЛАВА 2" in app.scene.title and "ВАХТА 1" in app.scene.title
    app.scene.finish()
    advance(app, 0.4)
    assert isinstance(app.scene, battle.Chapter2BattleScene)
    assert app.scene.level.index == 13


def test_chapter_one_completion_unlocks_chapter_two_without_erasing_endings(app) -> None:
    app.progress["unlocked"] = 12
    app.progress["days_done"] = [1]
    app.stats.shards = S.TRUE_ENDING_SHARDS
    app.show_ending("true")
    advance(app, 0.3)
    assert "true" in app.progress["endings"]
    assert 1 in app.progress["chapters_completed"]
    assert app.progress["chapter"] == 2
    assert app.progress["unlocked"] >= 13


def test_new_game_resets_chapter_two_fields_but_keeps_meta(app) -> None:
    app.progress.update({
        "unlocked": 26, "chapter": 2, "chapters_completed": [1, 2],
        "story_flags": {"organism_inside": True, "sova_stage": 6},
        "alien_mods_owned": ["gravity_plasma"],
        "alien_mods": {"weapon": "gravity_plasma", "hull": None},
        "best_score": 9999, "endings": ["true", "duty"],
    })
    app.new_game()
    assert app.progress["unlocked"] == 1
    assert app.progress["chapter"] == 1
    assert app.progress["chapters_completed"] == []
    assert app.progress["story_flags"] == {}
    assert app.progress["alien_mods_owned"] == []
    assert app.progress["alien_mods"] == {"weapon": None, "hull": None}
    assert app.progress["best_score"] == 9999
    assert app.progress["endings"] == ["true", "duty"]


def test_chapter_two_intermission_reports_configured_day(app) -> None:
    for watch, day in ((16, 4), (20, 5), (24, 6)):
        app.last_watch_summary = {"watch": watch, "score": 10, "shards": 0, "sparks": 5}
        sc = intermission.IntermissionScene(app, watch)
        assert sc.pending_day == day
        assert sc.next_step_text() == "ДАЛЬШЕ: СМЕНА НА СТАНЦИИ"
    sc = intermission.IntermissionScene(app, 15)
    assert sc.pending_day is None
    assert "ВАХТА 4" in sc.next_step_text() and "ГЛАВА 2" in sc.next_step_text()
    sc = intermission.IntermissionScene(app, 25)
    assert "ВАХТА 14" in sc.next_step_text()


def test_f2_selector_lists_and_jumps_to_chapter_two(app) -> None:
    entries = level_select.build_entries()
    assert len(entries) == 32
    assert [e[1] for e in entries if e[0] == "watch"] == list(range(1, 27))
    assert [e[1] for e in entries if e[0] == "day"] == [1, 2, 3, 4, 5, 6]
    before = dict(app.progress)
    app.open_level_select()
    selector = app.scene
    assert isinstance(selector, level_select.LevelSelectScene)
    selector.draw(app.canvas)
    # Jump to chapter 2 watch 1 without changing progress.
    selector.selected = 12
    selector.jump()
    assert app.test_run is True
    assert isinstance(app.scene, battle.Chapter2BattleScene)
    assert app.scene.level.index == 13
    assert app.progress == before
    app.scene.draw(app.canvas)
    # Jump to day 4 (index 26 + 3).
    app.open_level_select()
    selector = app.scene
    selector.selected = 26 + 3
    selector.jump()
    assert isinstance(app.scene, station.DayShiftScene)
    assert app.scene.day == 4 and app.scene.next_watch == 17
    assert app.scene.state == "play"
    app.scene.draw(app.canvas)
    assert app.progress == before


def test_full_chapter_two_sequence_runs_and_finishes(app) -> None:
    """Drive all 14 watches, 3 station shifts and the finale sequentially."""
    app.progress["unlocked"] = 13
    app.progress["chapter"] = 2
    app.progress["days_done"] = [1, 2, 3]
    app._save()
    app.start_watch(13, intro=False)
    advance(app, 0.4)
    seen_days = []
    for step in range(40):
        sc = _settle(app)
        if isinstance(sc, battle.Chapter2BattleScene):
            idx = sc.level.index
            assert 13 <= idx <= 26
            if sc.level.boss:
                # Make the boss reachable immediately and remove its guards.
                _solve_battle(sc)
            else:
                _solve_battle(sc)
            advance(app, 1.7)
            _settle(app)
            sc = app.scene
            if isinstance(sc, station.DayShiftScene):
                seen_days.append(sc.day)
                _solve_day(sc)
                advance(app, 0.5)
                _settle(app)
            if app.progress["unlocked"] >= 26 and 2 in app.progress["chapters_completed"]:
                break
            continue
        if isinstance(sc, station.DayShiftScene):
            seen_days.append(sc.day)
            _solve_day(sc)
            advance(app, 0.5)
            continue
        if isinstance(sc, FinaleScene):
            # Run through every line and finish the scene once.
            while isinstance(app.scene, FinaleScene) and not app.scene.done:
                fs = app.scene
                fs.revealed = float(len(fs.line.text))
                fs.advance()
            advance(app, 0.5)
            _settle(app)
            break
        break
    assert seen_days == [4, 5, 6]
    assert app.progress["unlocked"] == 26
    assert 2 in app.progress["chapters_completed"]
    flags = app.progress["story_flags"]
    for flag in ("ch2_day4_done", "ch2_day5_done", "ch2_day6_done",
                 "alien_traces_found", "station_infected", "samples_collected",
                 "organism_inside", "founders_knew", "beacon_uses_memories",
                 "soyka_memory_link", "leviathan_wounded", "leviathan_alive",
                 "treasure_secret", "chapter2_complete", "chapter3_setup"):
        assert flags.get(flag) is True, flag
    assert flags.get("sova_stage") == 6
    # Finale -> chapter complete screen -> credits.
    if isinstance(app.scene, scenes.ChapterCompleteScene):
        assert app.scene.title_text == "Глава 2 завершена"
        app.scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
        advance(app, 0.5)
    assert isinstance(app.scene, scenes.CreditsScene)
    # Saved on disk exactly once with the completed progress.
    loaded = save_mod.load(app.save_path)
    assert loaded["unlocked"] == 26
    assert 2 in loaded["chapters_completed"]
    assert loaded["story_flags"]["chapter2_complete"] is True


def test_chapter_two_failure_retries_instead_of_chapter_one_ending(app) -> None:
    app.current_watch = 26
    app.game_over("hull", {"watch": 26, "score": 10, "kills": 1, "shards": 0, "best_combo": 1})
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.GameOverScene)
    assert not isinstance(app.scene, scenes.CutsceneScene)
    app.scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r))
    advance(app, 0.5)
    assert app.current_watch == 26
    # Retry starts the watch without replaying its intro cutscene.
    assert isinstance(app.scene, battle.Chapter2BattleScene)
    assert app.scene.level.index == 26
    assert app.scene.state == "play"
