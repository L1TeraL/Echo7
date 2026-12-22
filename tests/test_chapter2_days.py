"""Chapter 2 station shifts (days 4-6) and story flags."""
from __future__ import annotations

import pygame
import pytest

from conftest import advance
from game import campaign, scenes, station, station_fx, station_story, story
from game.chapter2 import day_data, day_entities, story as story2
from game.chapter2.finale import FinaleScene


def _skip_briefing(scene: station.DayShiftScene) -> None:
    for _ in range(40):
        if scene.state != "briefing":
            return
        scene.advance_briefing()


def _finish_all_tasks_but_final(scene: station.DayShiftScene) -> None:
    for task in scene.tasks[:-1]:
        task.done = True
        task.progress = task.need
        if task.kind == "socket":
            task.filled = True


def _finish_day(scene: station.DayShiftScene, app, choice: int = 0) -> None:
    _finish_all_tasks_but_final(scene)
    final = scene.final_task
    scene.player.pos.update(final.x, final.y)
    scene.keys = scene.build_keys()
    scene.interact()
    assert scene.state == "choice"
    options = scene._sd.DAY_CHOICES[scene.day]
    scene.finish_day(options[choice][0])


def _solved_day(app, day: int, choice: int = 0) -> station.DayShiftScene:
    scene = station.DayShiftScene(app, day, campaign.day_next_watch(day), briefing=False)
    app.scene = scene
    _finish_day(scene, app, choice)
    return scene


# ---------------------------------------------------------------------------
# Plans, geometry, hazards
# ---------------------------------------------------------------------------

def test_chapter_two_day_plans_fit_connected_decks() -> None:
    for day, next_watch in ((4, 17), (5, 21), (6, 25)):
        assert next_watch == campaign.day_next_watch(day)
        g = station.geometry_for(day)
        plan = station.build_plan(day)
        assert plan.day == day and plan.tasks and plan.o2 > 0
        assert plan.final_task is plan.tasks[-1]
        assert g.rooms["a"].collidepoint(*g.player_start)
        assert g.inner["a"].collidepoint(*g.player_start)
        # All rooms are connected through doors.
        adj = {r: set() for r in g.rooms}
        for a, b, _rect in g.doors:
            adj[a].add(b)
            adj[b].add(a)
        seen = {"a"}
        stack = ["a"]
        while stack:
            node = stack.pop()
            for nxt in adj[node]:
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        assert seen == set(g.rooms)
        for task in plan.tasks:
            assert g.inner[task.room].collidepoint(task.x, task.y), (day, task)
        for log in plan.logs:
            assert g.inner[log.room].collidepoint(log.x, log.y), (day, log)
        for x, y in plan.shards:
            assert any(r.collidepoint(x, y) for r in g.inner.values())
        assert plan.enemies or day in (5, 6)
        for room, squad in plan.enemies.items():
            assert room in g.rooms
            for _kind, x, y in squad:
                assert g.inner[room].collidepoint(x, y)


def test_chapter_two_days_have_story_barks_choices_and_logs() -> None:
    for day in (4, 5, 6):
        assert day_data.DAY_TITLES[day]
        assert day_data.DAY_TAGLINES[day]
        assert day_data.DAY_INTROS[day]
        assert day_data.DAY_OUTROS[day]
        assert day_data.KIT_OBJECTIVES[day]
        assert len(day_data.DAY_CHOICES[day]) == 2
        for key, _label in day_data.DAY_CHOICES[day]:
            assert key in day_data.CHOICE_LINES[day]
        for room, bark_key in day_data.DAY_ROOM_BARKS[day].items():
            assert room in day_data.ROOM_LABELS[day]
            assert bark_key in day_data.DAY_BARKS[day]
            assert day_data.DAY_BARKS[day][bark_key]
        assert "start" in day_data.DAY_BARKS[day]
        assert "low_o2" in day_data.DAY_BARKS[day]
        assert day in day_data.CREW_LOGS
        assert day_data.CREW_LOGS[day]["lines"]
    # The logs must not invent the nature of the Leader's treasure.
    text6 = " ".join(day_data.CREW_LOGS[6]["lines"])
    assert "НЕ ОПИСАНА" in text6
    assert "ЯДРО" not in " ".join(day_data.CREW_LOGS[6]["lines"]).replace(
        "ПРИРОДА СОКРОВИЩА В АРХИВЕ НЕ ОПИСАНА", "")


def test_shift_four_has_no_large_creatures_and_small_traces_only() -> None:
    g = station.geometry_for(4)
    hazards, large = day_entities.make_creatures(4, g)
    assert large == []
    assert hazards == []
    plan = station.build_plan(4)
    kinds = {t.kind for t in plan.tasks}
    assert "trace" in kinds and "panel" in kinds and "crack" in kinds
    assert all(kind in ("dust", "spark") for squad in plan.enemies.values()
               for kind, _x, _y in squad)
    assert plan.enemies  # only small pests, never large creatures
    # Tasks mention contradictory SOVA instructions and alien memories.
    intro = " ".join(line.text for line in day_data.DAY_INTROS[4])
    assert "ПЛАНОВОЕ" in intro and "СЛЕД" in intro
    outro4 = " ".join(line.text for line in day_data.DAY_OUTROS[4])
    assert "НЕ ТЕБЯ" in outro4 or "НЕ ТОЛЬКО ТЕБЯ" in outro4


def test_shift_five_has_localised_large_creatures_and_safe_stealth_routes() -> None:
    g = station.geometry_for(5)
    hazards, large = day_entities.make_creatures(5, g)
    assert len(large) >= 2
    # Large creatures live only in separated rooms b and d.
    for creature in large:
        in_rooms = [rid for rid, inner in g.inner.items() if inner.collidepoint(creature.home)]
        assert in_rooms and all(rid in ("b", "d") for rid in in_rooms), in_rooms
    assert any(isinstance(h, day_entities.OrganicTrap) for h in hazards)
    assert any(isinstance(h, day_entities.StationGrowth) for h in hazards)
    plan = station.build_plan(5)
    assert plan.enemies == {}  # stealth shift, not a shooter
    kinds = {t.kind for t in plan.tasks}
    assert "sample" in kinds and "kit" in kinds
    # Safe route: room a (start) connects to c/d through a-c without b.
    adj = {r: set() for r in g.rooms}
    for a, b, _rect in g.doors:
        adj[a].add(b)
        adj[b].add(a)
    assert "c" in adj["a"]


def test_shift_six_forbidden_section_reveals_organism_not_treasure() -> None:
    plan = station.build_plan(6)
    kinds = [t.kind for t in plan.tasks]
    assert kinds == ["kit", "console", "console", "core"]
    assert plan.enemies == {}
    text6 = " ".join(line.text for line in day_data.DAY_OUTROS[6])
    assert "ЖИВОЙ ОРГАНИЗМ" in text6
    assert "ОСНОВАТЕЛИ" in text6 or "ОНИ ЗНАЛИ" in text6
    assert "ВОСПОМИНАНИЯМИ" in text6
    assert "СВЯЗАНА С НИМ" in text6
    assert "НЕЯСНО" in text6 and "НЕ РАСКРЫТ" not in text6
    # The nature of the treasure is explicitly left unresolved.
    assert "ПРИРОДА СОКРОВИЩА" in " ".join(day_data.CREW_LOGS[6]["lines"])
    assert "НЕ ОПИСАНА" in " ".join(day_data.CREW_LOGS[6]["lines"])


# ---------------------------------------------------------------------------
# Scene behavior, hazards, completion, failure/retry, flags
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("day,next_watch", [(4, 17), (5, 21), (6, 25)])
def test_every_chapter_two_day_renders_and_has_objective(app, day, next_watch) -> None:
    scene = station.DayShiftScene(app, day, next_watch, briefing=False)
    app.scene = scene
    assert scene.day == day and scene.next_watch == next_watch
    assert scene.objective()
    assert scene.theme in (1, 2, 3)
    for _ in range(10):
        scene.update(1 / 60)
    scene.draw(app.canvas)
    # Briefing variant renders too.
    bscene = station.DayShiftScene(app, day, next_watch, briefing=True)
    app.scene = bscene
    assert bscene.state == "briefing"
    bscene.draw(app.canvas)
    _skip_briefing(bscene)
    assert bscene.state == "play"


def test_day_four_trace_interaction_and_choice(app) -> None:
    scene = station.DayShiftScene(app, 4, 17, briefing=False)
    app.scene = scene
    scene.enemies.clear()
    scene.plan.enemies = {}
    kit = next(t for t in scene.tasks if t.kind == "kit")
    trace = next(t for t in scene.tasks if t.kind == "trace")
    # Without the kit the trace can still be studied only after picking kit.
    scene.player.pos.update(kit.x, kit.y)
    scene.interact()
    assert scene.has_kit
    scene.player.pos.update(trace.x, trace.y)
    scene.interact()
    assert trace.done
    assert scene.objective()
    _finish_day(scene, app, choice=1)
    assert app.progress["days_done"][-1] == 4
    assert app.progress["day_choices"]["4"] == "hide"
    assert "alien_traces_found" in app.progress["story_flags"]
    assert app.progress["chapter"] == 2
    flags = app.progress["story_flags"]
    assert flags["ch2_day4_done"] is True
    assert flags["first_alien_memory"] is True
    assert flags["sova_stage"] >= 1
    assert app.stats.shards >= 1


def test_day_five_samples_traps_and_large_creature_damage(app) -> None:
    scene = station.DayShiftScene(app, 5, 21, briefing=False)
    app.scene = scene
    # Hazard objects and patrolling creatures are built for day 5.
    assert scene.large_creatures
    assert scene.day_hazards
    large = scene.large_creatures[0]
    # A distant player is safe.
    scene.player.pos.update(*scene.player_start)
    scene.player.hull = 100
    for _ in range(60):
        scene.update(1 / 60)
    assert scene.player.hull == 100
    # Standing on a large creature hurts the player (avoidance, not shooting).
    scene.player.pos.update(large.pos.x, large.pos.y)
    scene.player.invuln = 0.0
    for _ in range(5):
        scene.update(1 / 60)
    assert scene.player.hull < 100
    # Collecting samples by E works; shooting is not needed.
    scene.player.pos.update(*scene.player_start)
    kit = next(t for t in scene.tasks if t.kind == "kit")
    scene.player.pos.update(kit.x, kit.y)
    scene.interact()
    assert scene.has_kit
    for sample in [t for t in scene.tasks if t.kind == "sample"]:
        scene.player.pos.update(sample.x, sample.y)
        scene.interact()
        assert sample.done
    assert scene.objective()
    _finish_day(scene, app, choice=0)
    flags = app.progress["story_flags"]
    assert app.progress["days_done"][-1] == 5
    assert app.progress["day_choices"]["5"] == "archive"
    assert flags["station_infected"] is True
    assert flags["samples_collected"] is True
    assert flags["sova_stage"] >= 3


def test_day_six_hold_consoles_core_and_story_flags(app) -> None:
    scene = station.DayShiftScene(app, 6, 25, briefing=False)
    app.scene = scene
    kit = next(t for t in scene.tasks if t.kind == "kit")
    scene.player.pos.update(kit.x, kit.y)
    scene.interact()
    assert scene.has_kit
    # Reading archive consoles requires holding E for their full duration.
    for console in [t for t in scene.tasks if t.kind == "console"]:
        scene.player.pos.update(console.x, console.y)
        scene.keys = {"interact": True}
        for _ in range(int(console.need * 60) + 5):
            scene._update_hold(1 / 60)
            if console.done:
                break
        assert console.done and console.progress == console.need
        scene.keys = {}
    # The optional archive log is readable and freezes the shift.
    assert scene.logs
    log = scene.logs[0]
    scene.player.pos.update(log.x, log.y)
    scene.read_log(log)
    assert scene.reading is log
    scene.close_log()
    assert scene.reading is None
    # Final core opens the choice; finishing saves the reveal flags.
    _finish_day(scene, app, choice=0)
    flags = app.progress["story_flags"]
    assert app.progress["day_choices"]["6"] == "keep"
    for flag in ("organism_inside", "founders_knew", "beacon_uses_memories",
                 "soyka_memory_link"):
        assert flags[flag] is True, flag
    assert flags.get("treasure_revealed") is not True
    assert "treasure_secret" not in flags  # the treasure is named only in the finale


def test_chapter_two_day_failure_restarts_only_the_shift(app) -> None:
    app.progress["unlocked"] = 25
    app.progress["days_done"] = [1, 2, 3, 4]
    app.progress["chapter"] = 2
    app._save()
    scene = station.DayShiftScene(app, 5, 25, briefing=False)
    app.scene = scene
    # Complete one sample, then fail by oxygen / hazard.
    scene.player.pos.update(scene.large_creatures[0].pos.x, scene.large_creatures[0].pos.y)
    scene.fail_day("КОРПУС СКАФАНДРА")
    assert scene.state == "failed"
    scene.draw(app.canvas)
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r))
    advance(app, 0.4)
    retry = app.scene
    assert isinstance(retry, station.DayShiftScene) and retry.day == 5
    assert retry.state == "play"
    assert all(not t.done for t in retry.tasks)
    assert retry.large_creatures and retry.player.hull == retry.player.max_hull
    # Progress before the shift is untouched and day 5 is not marked done.
    assert 5 not in app.progress["days_done"]
    assert app.progress["unlocked"] == 25


def test_sova_stage_arc_is_gradual_and_not_villainous() -> None:
    assert sorted(story2.SOVA_STAGES) == [1, 2, 3, 4, 5, 6]
    # Stages escalate across the chapter (contradictions -> denial -> protocol
    # -> concealment -> awareness -> open but protective breach).
    assert story2.WATCH_FLAGS[1]["sova_stage"] == 1
    assert story2.WATCH_FLAGS[2]["sova_stage"] == 2
    assert story2.WATCH_FLAGS[6]["sova_stage"] == 3
    assert story2.WATCH_FLAGS[10]["sova_stage"] == 4
    assert story2.WATCH_FLAGS[12]["sova_stage"] == 5
    assert story2.WATCH_FLAGS[14]["sova_stage"] == 6
    final_sova = [line.text for line in story2.FINAL_LINES if line.portrait == "sova"]
    assert any("ПРОТОКОЛ" in text and "НЕ СБОЙ" in text for text in final_sova)
    assert all("ЗЛО" not in text for text in final_sova)
    # Day 6 confirms the organism and memory link; day 4 has first alien memory.
    assert day_data.DAY_FLAGS[4]["first_alien_memory"] is True
    for flag in ("organism_inside", "founders_knew", "beacon_uses_memories",
                 "soyka_memory_link"):
        assert day_data.DAY_FLAGS[6][flag] is True


def test_station_chapter_one_days_still_use_original_story_data(app) -> None:
    # Chapter 2 data was not allowed to overwrite chapter 1 entries.
    assert station_story.DAY_TITLES[1] == "ДЕНЬ ПЕРВЫЙ — СВЕТ"
    assert station_story.DAY_CHOICES[2][0][0] == "registry"
    # Non-Line metadata is available for days 4-6, while chapter 1 line
    # prose stays untouched in station_story (chapter 2 lines live in day_data).
    assert station_story.DAY_TITLES[4] == day_data.DAY_TITLES[4]
    assert 4 not in station_story.DAY_INTROS
    assert day_data.DAY_INTROS[4]
    scene = station.DayShiftScene(app, 1, 5, briefing=False)
    app.scene = scene
    assert scene._sd is station_story
    assert scene.day_hazards == [] and scene.large_creatures == []
