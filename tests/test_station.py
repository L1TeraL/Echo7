from __future__ import annotations

import pygame
import pytest

from conftest import advance
from game import intermission
from game import save as save_mod
from game import scenes, settings as S, station, station_fx, station_repair, station_story, story
from game.scenes import PlayScene


def _skip_briefing(scene: station.DayShiftScene) -> None:
    for _ in range(40):
        if scene.state != "briefing":
            return
        scene.advance_briefing()


def _solve_day(scene: station.DayShiftScene, choice_index: int = 0) -> None:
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
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT if choice_index else pygame.K_LEFT))
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e))


def test_room_barks_follow_the_station_deck(app) -> None:
    for day in (1, 2, 3):
        for room, key in station_story.DAY_ROOM_BARKS[day].items():
            assert key in station_story.DAY_BARKS[day]
            assert station_story.DAY_BARKS[day][key]
            assert room in station_story.ROOM_LABELS[day]

    scene = station.DayShiftScene(app, 1, 5, briefing=False)
    app.scene = scene
    scene.radio_line = None
    scene.radio_queue.clear()
    scene._enter_room("b")
    assert scene.radio_line == (station_story.DAY_BARKS[1]["solar"], "sova")


def test_wasd_walks_while_arrows_aim(app) -> None:
    scene = station.DayShiftScene(app, 1, 5, briefing=False)
    app.scene = scene
    sx, sy = scene.player_start
    scene.player.pos.update(sx, sy)
    app.held.add(pygame.K_d)
    scene.update(1 / 60)
    assert scene.player.pos.x > sx
    app.held.clear()

    scene.player.pos.update(sx, sy)
    scene.player.vel.update(0, 0)
    app.held.add(pygame.K_LEFT)
    scene.update(1 / 60)
    assert abs(scene.player.pos.x - sx) < 0.01
    assert scene.aim_vector().x < 0


def test_player_can_fire_in_any_direction(app) -> None:
    scene = station.DayShiftScene(app, 1, 5, briefing=False)
    app.scene = scene
    scene.player.aim.update(1, 0)
    app.held.update({pygame.K_RIGHT, pygame.K_SPACE})
    scene.update(1 / 60)
    app.held.clear()
    assert scene.bullets
    bullet = scene.bullets[-1]
    assert bullet.vel.x > 0
    assert bullet.vel.length() > 100


def test_projectiles_can_be_drawn_while_moving(app) -> None:
    scene = station.DayShiftScene(app, 2, 9, briefing=False)
    app.scene = scene
    scene.bolts.append(station.Bolt(120.5, 130.25, -60.0, 30.0))
    scene.bullets.append(station.StationBullet(130.5, 120.25, 50.0, -20.0))
    scene.draw(app.canvas)
    for _ in range(30):
        scene.update(1 / 60)
    scene.draw(app.canvas)


def test_all_three_days_have_story_and_plans() -> None:
    for day in (1, 2, 3):
        assert station_story.DAY_TITLES[day]
        assert station_story.DAY_TAGLINES[day]
        assert station_story.DAY_INTROS[day]
        assert station_story.DAY_OUTROS[day]
        assert len(station_story.DAY_CHOICES[day]) == 2
        plan = station.build_plan(day)
        assert plan.tasks
        assert plan.final_task is plan.tasks[-1]
        assert plan.o2 > 0


def test_day_scene_opens_with_a_briefing_then_play(app) -> None:
    scene = station.DayShiftScene(app, 1, 5, briefing=True)
    app.scene = scene
    assert scene.state == "briefing"
    scene.draw(app.canvas)
    _skip_briefing(scene)
    assert scene.state == "play"
    scene.update(1 / 60)
    scene.draw(app.canvas)
    assert scene.objective()


def test_every_day_renders_and_exposes_an_objective(app) -> None:
    for day, next_watch in ((1, 5), (2, 9), (3, 12)):
        scene = station.DayShiftScene(app, day, next_watch, briefing=False)
        app.scene = scene
        scene.draw(app.canvas)
        assert scene.state == "play"
        assert scene.objective()
        assert scene.plan.day == day


def _weld_crack(scene: station.DayShiftScene, app) -> None:
    """Play the welding mini-game: trace every seam, easing off at high heat."""
    focus = scene.focus
    assert focus is not None
    for index in range(len(focus.values)):
        ax, ay = focus.points[index]
        bx, by = focus.points[index + 1]
        focus.cursor.update((ax + bx) / 2, (ay + by) / 2)
        for _ in range(240):
            app.held = {pygame.K_SPACE} if focus.heat < 70 else set()
            scene.update(1 / 60)
            if focus.values[index] >= 1.0:
                break
        app.held = set()
        for _ in range(180):
            if focus.heat <= 1.0:
                break
            scene.update(1 / 60)
    for _ in range(90):
        if scene.focus is None:
            break
        scene.update(1 / 60)
    app.held = set()


def test_welding_a_crack_needs_the_repair_kit(app) -> None:
    scene = station.DayShiftScene(app, 1, 5, briefing=False)
    app.scene = scene
    scene.enemies.clear()
    kit = next(t for t in scene.tasks if t.kind == "kit")
    crack = next(t for t in scene.tasks if t.kind == "crack")

    scene.player.pos.update(crack.x, crack.y)
    scene.interact()
    assert scene.focus is None
    assert crack.progress == 0

    scene.player.pos.update(kit.x, kit.y)
    scene.interact()
    assert scene.has_kit

    scene.player.pos.update(crack.x, crack.y)
    scene.interact()
    assert scene.focus is not None
    _weld_crack(scene, app)
    assert crack.done


def test_panel_focus_cleans_dust_without_losing_the_task(app) -> None:
    scene = station.DayShiftScene(app, 1, 5, briefing=False)
    app.scene = scene
    panel = next(t for t in scene.tasks if t.kind == "panel")

    scene.player.pos.update(panel.x, panel.y)
    scene.interact()
    focus = scene.focus
    assert focus is not None and focus.mode == "panel"
    focus.wind_t = 999.0

    for blob in focus.blobs:
        focus.cursor.update(blob["x"], blob["y"])
        for _ in range(90):
            app.held = {pygame.K_SPACE}
            scene.update(1 / 60)
            if blob["clean"] >= 1.0:
                break
    app.held = set()
    for _ in range(90):
        if scene.focus is None:
            break
        scene.update(1 / 60)
    assert panel.done


def test_overheating_the_torch_costs_progress_and_recovers(app) -> None:
    scene = station.DayShiftScene(app, 1, 5, briefing=False)
    app.scene = scene
    scene.enemies.clear()
    kit = next(t for t in scene.tasks if t.kind == "kit")
    crack = next(t for t in scene.tasks if t.kind == "crack")
    scene.player.pos.update(kit.x, kit.y)
    scene.interact()
    scene.player.pos.update(crack.x, crack.y)
    scene.interact()
    focus = scene.focus
    assert focus is not None

    app.held = {pygame.K_SPACE}
    for _ in range(60 * 7):
        index = min(
            range(len(focus.values)),
            key=lambda i: focus.values[i],
        )
        ax, ay = focus.points[index]
        bx, by = focus.points[index + 1]
        focus.cursor.update((ax + bx) / 2, (ay + by) / 2)
        scene.update(1 / 60)
        if focus.overheated:
            break
    assert focus.overheated
    assert focus.heat >= 55
    assert sum(focus.values) < len(focus.values)
    assert not crack.done

    app.held = set()
    for _ in range(180):
        scene.update(1 / 60)
        if not focus.overheated:
            break
    assert not focus.overheated
    assert focus.heat < 55


def test_closing_repair_during_the_finish_beat_keeps_task_done(app) -> None:
    scene = station.DayShiftScene(app, 1, 5, briefing=False)
    app.scene = scene
    panel = next(t for t in scene.tasks if t.kind == "panel")
    scene.player.pos.update(panel.x, panel.y)
    scene.interact()
    focus = scene.focus
    assert focus is not None
    for blob in focus.blobs:
        blob["clean"] = 1.0
    scene.update(1 / 60)
    assert focus.done
    assert panel.done

    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert scene.focus is None
    assert panel.done
    assert panel.progress == panel.need


def test_airlock_valve_holds_pressure_in_the_green_band(app) -> None:
    scene = station.DayShiftScene(app, 3, 12, briefing=False)
    app.scene = scene
    airlock = next(t for t in scene.tasks if t.kind == "airlock")
    scene.player.pos.update(airlock.x, airlock.y)
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e))
    focus = scene.focus
    assert focus is not None and focus.mode == "valve"

    low, high = station_repair.PRESSURE_BAND
    for _ in range(60 * 30):
        focus = scene.focus
        if focus is None:
            break
        app.held = {pygame.K_SPACE} if focus.pressure < 66 else set()
        scene.update(1 / 60)
        if focus.pressure > 0:
            assert focus.pressure < station_repair.PRESSURE_RUPTURE
    app.held = set()
    assert airlock.done
    assert airlock.progress == airlock.need


def test_charges_are_carried_to_turret_sockets(app) -> None:
    scene = station.DayShiftScene(app, 2, 9, briefing=False)
    app.scene = scene
    scene.enemies.clear()
    crate = next(t for t in scene.tasks if t.kind == "crate")
    socket = next(t for t in scene.tasks if t.kind == "socket")
    scene.player.pos.update(crate.x, crate.y)
    scene.interact()
    assert scene.carrying
    scene.player.pos.update(socket.x, socket.y)
    scene.interact()
    assert socket.done
    assert not scene.carrying


def test_completing_a_day_saves_the_choice_and_reward(app) -> None:
    app.start_day(1, 5, briefing=False)
    advance(app, 0.5)
    scene = app.scene
    assert isinstance(scene, station.DayShiftScene)
    _solve_day(scene, choice_index=1)
    assert app.progress["days_done"] == [1]
    assert app.progress["day_choices"]["1"] == "sensors"
    assert app.stats.shards >= station_story.DAY_REWARD_SHARDS
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.CutsceneScene)


def test_clearing_watch_four_leads_to_day_one_then_watch_five(app) -> None:
    app.start_watch(4, intro=False)
    advance(app, 0.5)
    play = app.scene
    assert isinstance(play, PlayScene)
    # Phase 2 of watch 4 is the orbital arena fight with the Herder.
    play.debug_enter_arena("herder")
    assert play.state == "play" and play.arena.active
    boss = play.boss
    assert boss is not None and boss.kind == "herder"
    boss.damage(999, play)
    assert play.boss_cleared and play.state == "boss_dying"
    # boss_dying (1.9 s) -> cleared card (1.7 s) -> finish_watch -> OUTROS[4]
    advance(app, 4.2)
    assert isinstance(app.scene, scenes.CutsceneScene)
    app.scene.finish()
    advance(app, 0.5)
    assert isinstance(app.scene, intermission.IntermissionScene)
    assert app.scene.watch == 4
    assert app.scene.next_step_text() == "ДАЛЬШЕ: СМЕНА НА СТАНЦИИ"
    app.scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    advance(app, 0.5)
    day = app.scene
    assert isinstance(day, station.DayShiftScene)
    assert day.day == 1
    _skip_briefing(day)
    _solve_day(day, choice_index=0)
    assert app.progress["days_done"] == [1]

    advance(app, 0.5)
    assert isinstance(app.scene, scenes.CutsceneScene)
    app.scene.finish()
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.CutsceneScene)
    assert app.scene.lines[:-1] == story.INTROS[5]
    assert app.scene.lines[-1] == story.choice_echo_line(5, app.progress["day_choices"])
    app.scene.finish()
    advance(app, 0.5)
    assert isinstance(app.scene, PlayScene)
    assert app.scene.level.index == 5


def test_a_failed_day_can_be_retried(app) -> None:
    app.start_day(1, 5, briefing=False)
    advance(app, 0.5)
    scene = app.scene
    assert isinstance(scene, station.DayShiftScene)
    scene.fail_day("КОРПУС СКАФАНДРА")
    assert scene.state == "failed"
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r))
    advance(app, 0.5)
    assert isinstance(app.scene, station.DayShiftScene)
    assert app.scene.state == "play"
    assert app.scene.player.hull == app.scene.player.max_hull


@pytest.mark.parametrize(
    "watch,day",
    [(5, 1), (9, 2), (12, 3)],
)
def test_continuing_at_a_watch_starts_its_missing_day(app, watch, day) -> None:
    app.progress["unlocked"] = watch
    app.progress["days_done"] = [d for d in (1, 2, 3) if d < day]
    app.continue_game()
    advance(app, 0.5)
    assert isinstance(app.scene, station.DayShiftScene)
    assert app.scene.day == day
    assert app.scene.next_watch == watch


@pytest.mark.parametrize(
    "watch,day,next_watch",
    [(8, 2, 9), (11, 3, 12)],
)
def test_later_watches_lead_into_their_days(app, watch, day, next_watch) -> None:
    app.progress["days_done"] = []
    app._after_outro(watch)
    advance(app, 0.5)
    assert isinstance(app.scene, intermission.IntermissionScene)
    app.scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    advance(app, 0.5)
    scene = app.scene
    assert isinstance(scene, station.DayShiftScene)
    assert scene.day == day
    assert scene.next_watch == next_watch


def test_a_completed_day_is_skipped_on_a_later_pass(app) -> None:
    app.progress["days_done"] = [2]
    app._after_outro(8)
    advance(app, 0.5)
    assert isinstance(app.scene, intermission.IntermissionScene)
    assert app.scene.next_step_text() == "ДАЛЬШЕ: ВАХТА 9"
    app.scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.CutsceneScene)
    assert app.scene.lines == story.INTROS[9]


def test_screen_shake_can_be_kicked_in_a_direction(app) -> None:
    scene = station.DayShiftScene(app, 1, 5, briefing=False)
    shake = scene.fx.shake
    shake.add(0.9, direction=0.0)
    shake.update(1 / 60)
    assert shake.offset[0] > 0


def test_work_lights_react_to_repaired_panels(app) -> None:
    scene = station.DayShiftScene(app, 1, 5, briefing=False)
    before = len(scene._lights())
    panel = next(task for task in scene.tasks if task.kind == "panel")
    panel.done = True
    assert len(scene._lights()) == before + 1
    assert scene._windows()


@pytest.mark.parametrize("day,next_watch", [(1, 5), (2, 9), (3, 12)])
def test_atmosphere_draws_for_every_day(app, day, next_watch) -> None:
    scene = station.DayShiftScene(app, day, next_watch, briefing=False)
    for _ in range(6):
        scene.update(1 / 60)
    scene.atmo.flash = 0.8
    surf = pygame.Surface((station.S.WIDTH, station.S.HEIGHT))
    scene.draw(surf)
    assert surf.get_at((0, 0)) != (0, 0, 0, 255)
    assert scene.bloom > 40


def test_quitting_during_a_day_resumes_the_same_day(app) -> None:
    # Finishing watch 4 has already saved the next watch number.
    app.progress["unlocked"] = 5
    app.progress["days_done"] = []
    save_mod.save(app.progress)
    app.start_day(1, 5, briefing=False)
    advance(app, 0.5)
    assert isinstance(app.scene, station.DayShiftScene)

    app.quit_to_menu()
    app.continue_game()
    advance(app, 0.5)
    assert isinstance(app.scene, station.DayShiftScene)
    assert app.scene.day == 1
    assert app.scene.next_watch == 5


def test_quitting_during_the_day_outro_does_not_replay_it(app) -> None:
    app.progress["unlocked"] = 5
    app.progress["days_done"] = []
    save_mod.save(app.progress)
    app.start_day(1, 5, briefing=False)
    advance(app, 0.5)
    scene = app.scene
    assert isinstance(scene, station.DayShiftScene)
    _solve_day(scene, choice_index=0)
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.CutsceneScene)  # day outro

    app.quit_to_menu()
    app.continue_game()
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.CutsceneScene)
    assert app.scene.lines[:-1] == story.INTROS[5]
    assert app.scene.lines[-1] == story.choice_echo_line(5, app.progress["day_choices"])
    assert app.progress["days_done"] == [1]


@pytest.mark.parametrize("day,next_watch", [(1, 5), (2, 9), (3, 12)])
def test_crew_logs_can_be_read_and_freeze_the_shift(app, day, next_watch) -> None:
    scene = station.DayShiftScene(app, day, next_watch, briefing=False)
    assert scene.logs
    log = scene.logs[0]
    assert log.room in station.geometry_for(day).rooms
    assert scene.inner[log.room].collidepoint(log.x, log.y)
    scene.radio_line = None
    scene.radio_queue.clear()
    scene.player.pos.update(log.x, log.y)
    scene.interact()
    assert scene.reading is log
    assert log.found

    oxygen = scene.oxygen
    scene.update(0.5)
    assert scene.oxygen == oxygen

    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e))
    assert scene.reading is None
    assert scene.radio_line is not None
    assert scene.radio_line[0] == log.reaction


@pytest.mark.parametrize("day,next_watch", [(1, 5), (2, 9), (3, 12)])
def test_crew_logs_have_archive_text(app, day, next_watch) -> None:
    info = station_story.CREW_LOGS[day]
    assert info["title"]
    assert info["lines"]
    assert info["reaction"]
    scene = station.DayShiftScene(app, day, next_watch, briefing=False)
    log = scene.logs[0]
    scene.player.pos.update(log.x, log.y)
    scene.read_log(log)
    surf = pygame.Surface((station.S.WIDTH, station.S.HEIGHT))
    scene.draw(surf)
    assert surf.get_at((0, 0)) != (0, 0, 0, 255)


def test_day_outro_contains_a_sova_memory_flash(app) -> None:
    app.start_day(1, 5, briefing=False)
    advance(app, 0.5)
    scene = app.scene
    assert isinstance(scene, station.DayShiftScene)
    scene.finish_day("habitat")
    advance(app, 0.5)
    outro = app.scene
    assert isinstance(outro, scenes.CutsceneScene)
    for line in story.MEMORY_FLASHES[1]:
        assert line in outro.lines


def test_shepherd_intrusions_enter_the_late_watch_radio(app) -> None:
    app.start_watch(10, intro=False)
    advance(app, 0.5)
    play = app.scene
    assert isinstance(play, PlayScene)
    shepherd_cues = [cue for cue in play.radio_cues if cue[2] == "shepherd"]
    assert shepherd_cues
    assert shepherd_cues[0][0] == pytest.approx(play.level.duration * 0.50)
    play.radio_cue_index = play.radio_cues.index(shepherd_cues[0])
    play.play_t = shepherd_cues[0][0] - 0.01
    play.radio_line = None
    play.radio_queue.clear()
    play.update_radio_cues(0.05)
    assert play.radio_line == (shepherd_cues[0][1], "shepherd")

    app.start_watch(1, intro=False)
    advance(app, 0.5)
    assert isinstance(app.scene, PlayScene)
    assert not [cue for cue in app.scene.radio_cues if cue[2] == "shepherd"]


def test_choice_echoes_only_fire_for_the_remembering_watch() -> None:
    choices = {"1": "habitat", "2": "personal", "3": "archive"}
    assert story.choice_echo_line(5, choices).text == story.CHOICE_ECHOES[1]["habitat"]
    assert story.choice_echo_line(9, choices).text == story.CHOICE_ECHOES[2]["personal"]
    assert story.choice_echo_line(12, choices).text == story.CHOICE_ECHOES[3]["archive"]
    assert story.choice_echo_line(6, choices) is None
    assert story.choice_echo_line(5, {}) is None


def test_epilogue_records_the_day_choices(app) -> None:
    app.progress["day_choices"] = {"1": "sensors", "2": "personal", "3": "archive"}
    app.stats.shards = station.S.TRUE_ENDING_SHARDS
    app.show_ending()
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.CutsceneScene)
    app.scene.finish()
    advance(app, 0.5)
    epilogue = app.scene
    assert isinstance(epilogue, scenes.EpilogueScene)
    assert epilogue.echo == story.epilogue_echo(app.progress["day_choices"])
    assert "ЭХО ДНЕЙ" in epilogue.echo[0]
    epilogue.draw(app.canvas)



# ---------------------------------------------------------------------------
# Pack D: unique decks, decor and identity for days 2 and 3
# ---------------------------------------------------------------------------

def _deck_signature(geometry: station.StationGeometry) -> tuple:
    return (
        tuple(sorted((rid, tuple(rect)) for rid, rect in geometry.rooms.items())),
        tuple((a, b, tuple(rect)) for a, b, rect in geometry.doors),
        geometry.player_start,
    )


def test_each_day_has_a_distinct_connected_deck() -> None:
    signatures = [_deck_signature(station.geometry_for(day)) for day in (1, 2, 3)]
    assert len(set(signatures)) == 3

    for day, geo in station.GEOMETRIES.items():
        assert set(geo.rooms) == {"a", "b", "c", "d"}
        # Rooms tile the whole 640x384 world without gaps or overlaps.
        assert sum(rect.width * rect.height for rect in geo.rooms.values()) == station.WORLD_W * station.WORLD_H
        for rid, rect in geo.rooms.items():
            assert rect.left >= 0 and rect.top >= 0
            assert rect.right <= station.WORLD_W and rect.bottom <= station.WORLD_H
            for other_id, other in geo.rooms.items():
                if rid < other_id:
                    assert not rect.colliderect(other)
        # Every door joins two real rooms, cuts both inner areas, and the
        # room graph is fully connected.
        adjacency = {rid: set() for rid in geo.rooms}
        for a, b, rect in geo.doors:
            assert a in geo.rooms and b in geo.rooms and a != b
            assert rect.colliderect(geo.inner[a]), (day, a, b, "door misses room a")
            assert rect.colliderect(geo.inner[b]), (day, a, b, "door misses room b")
            adjacency[a].add(b)
            adjacency[b].add(a)
        seen = {"a"}
        frontier = ["a"]
        while frontier:
            room = frontier.pop()
            for neighbor in adjacency[room]:
                if neighbor not in seen:
                    seen.add(neighbor)
                    frontier.append(neighbor)
        assert seen == {"a", "b", "c", "d"}, f"day {day} has unreachable rooms"
        # Spawn point is walkable and starts in room a.
        assert geo.inner["a"].collidepoint(*geo.player_start)


@pytest.mark.parametrize("day,next_watch", [(1, 5), (2, 9), (3, 12)])
def test_day_plan_points_fit_their_rooms_and_are_reachable(app, day, next_watch) -> None:
    scene = station.DayShiftScene(app, day, next_watch, briefing=False)
    geo = scene.geometry
    assert scene.inner is geo.inner
    assert scene.player_start == geo.player_start
    assert scene.walkable(*scene.player_start)
    assert geo.inner["a"].collidepoint(scene.player.pos)

    for task in scene.tasks:
        assert scene.walkable(task.x, task.y), (day, task.kind, task.x, task.y)
        assert geo.inner[task.room].collidepoint(task.x, task.y), (day, task.kind, task.room)
    for log in scene.logs:
        assert scene.walkable(log.x, log.y)
        assert geo.inner[log.room].collidepoint(log.x, log.y)
    for room, enemies in scene.plan.enemies.items():
        for _kind, x, y in enemies:
            assert scene.walkable(x, y), (day, room, x, y)
            assert geo.inner[room].collidepoint(x, y)
    for shard in scene.shards:
        assert scene.walkable(shard.pos.x, shard.pos.y)


@pytest.mark.parametrize("day,next_watch", [(1, 5), (2, 9), (3, 12)])
def test_each_day_uses_its_own_prebaked_map(app, day, next_watch) -> None:
    scene = station.DayShiftScene(app, day, next_watch, briefing=False)
    assert scene.map.get_size() == (station.WORLD_W, station.WORLD_H)
    assert scene.rooms is scene.geometry.rooms
    assert scene.doors is scene.geometry.doors
    for task in scene.tasks:
        scene.player.pos.update(task.x, task.y)
        scene.draw(app.canvas)
    # The temporary map panel also works on the asymmetric decks.
    scene.map_open = True
    scene.draw(app.canvas)
    scene.map_open = False
    assert station_story.ROOM_LABELS[day]


def test_station_maps_and_decor_differ_between_days() -> None:
    raw_maps = []
    for day in (1, 2, 3):
        geo = station.geometry_for(day)
        surf = station.station_art.build_map(geo.rooms, geo.doors, day)
        assert surf.get_size() == (station.WORLD_W, station.WORLD_H)
        raw_maps.append(pygame.image.tobytes(surf, "RGB"))
    assert len(set(raw_maps)) == 3


@pytest.mark.parametrize("day,next_watch", [(1, 5), (2, 9), (3, 12)])
def test_every_day_can_be_finished_on_its_new_deck(app, day, next_watch) -> None:
    app.start_day(day, next_watch, briefing=False)
    advance(app, 0.5)
    scene = app.scene
    assert isinstance(scene, station.DayShiftScene)
    _solve_day(scene, choice_index=1)
    assert scene.finished
    assert day in app.progress["days_done"]
    assert app.progress["day_choices"][str(day)] == station_story.DAY_CHOICES[day][1][0]


def test_room_banner_appears_on_entry_and_fades(app) -> None:
    scene = station.DayShiftScene(app, 1, 5, briefing=False)
    assert scene.room_banner == ""
    scene.player.pos.update(scene.inner["b"].center)
    scene._enter_room("b")
    assert scene.room_banner == station_story.ROOM_LABELS[1]["b"]
    assert scene.room_banner_t > 0
    for _ in range(160):
        scene.update(1 / 60)
    assert scene.room_banner_t == 0


def test_soyka_carry_and_muzzle_flash_layers_draw(app) -> None:
    surf = pygame.Surface((120, 120))
    surf.fill((0, 0, 0))
    before = pygame.image.tobytes(surf, "RGB")
    station.station_art.draw_soyka(
        surf, 60, 70, "left", 0.0, False, 0.0, 0.0, 1.0,
        carrying=True, fire=0.05,
    )
    assert pygame.image.tobytes(surf, "RGB") != before


@pytest.mark.parametrize("day,next_watch", [(1, 5), (2, 9), (3, 12)])
def test_minimap_marks_current_room_and_player(app, day, next_watch) -> None:
    scene = station.DayShiftScene(app, day, next_watch, briefing=False)
    frames = []
    for room in ("a", "c"):
        surf = pygame.Surface((station.S.WIDTH, station.S.HEIGHT))
        surf.fill((0, 0, 0))
        station.station_art.minimap(
            surf, scene.rooms, scene.doors, scene.player, scene.tasks, day,
            current_room=room, visited={"a", "b", "c", "d"}, t=1.0,
        )
        frames.append(pygame.image.tobytes(surf, "RGB"))
    assert frames[0] != frames[1]
    assert frames[0] != bytes(len(frames[0]))


def test_station_world_and_logical_viewport_geometry_are_preserved() -> None:
    assert (station.WORLD_W, station.WORLD_H) == (1068, 640)
    assert (station.VIEW_W, station.VIEW_H) == (S.STATION_VIEW_W, S.STATION_VIEW_H) == (640, 360)
    assert station.VIEW_SCALE_X == pytest.approx(1.0)
    assert station.VIEW_SCALE_Y == pytest.approx(1.0)
    assert station_fx.VIEW_W == S.STATION_VIEW_W == 640
    assert station_fx.VIEW_H == S.STATION_VIEW_H == 360
    assert S.WORLD_SCALE == pytest.approx(5 / 3)

    expected_rooms = {
        1: {
            "a": (0, 320, 534, 320),
            "b": (0, 0, 534, 320),
            "c": (534, 0, 534, 320),
            "d": (534, 320, 534, 320),
        },
        2: {
            "a": (0, 250, 367, 390),
            "b": (0, 0, 367, 250),
            "c": (367, 0, 701, 383),
            "d": (367, 383, 701, 257),
        },
        3: {
            "a": (0, 0, 417, 320),
            "b": (417, 0, 651, 320),
            "c": (0, 320, 650, 320),
            "d": (650, 320, 418, 320),
        },
    }
    expected_doors = {
        1: [
            ("a", "b", (230, 280, 73, 80)),
            ("b", "c", (493, 123, 80, 73)),
            ("c", "d", (763, 280, 73, 80)),
            ("a", "d", (493, 443, 80, 73)),
        ],
        2: [
            ("a", "b", (130, 213, 80, 73)),
            ("b", "c", (330, 93, 73, 80)),
            ("c", "d", (680, 347, 80, 73)),
            ("a", "d", (330, 490, 73, 80)),
        ],
        3: [
            ("a", "b", (380, 103, 73, 80)),
            ("a", "c", (147, 283, 80, 73)),
            ("b", "d", (820, 283, 80, 73)),
            ("c", "d", (613, 477, 73, 80)),
        ],
    }
    expected_starts = {
        1: (267.0, 533.0),
        2: (93.0, 575.0),
        3: (67.0, 267.0),
    }
    for day in (1, 2, 3):
        geo = station.geometry_for(day)
        assert {rid: tuple(rect) for rid, rect in geo.rooms.items()} == expected_rooms[day]
        assert [(a, b, tuple(rect)) for a, b, rect in geo.doors] == expected_doors[day]
        assert geo.player_start == expected_starts[day]


def test_station_camera_and_world_layer_keep_logical_framing(app) -> None:
    for day, next_watch in ((1, 5), (2, 9), (3, 12)):
        scene = station.DayShiftScene(app, day, next_watch, briefing=False)
        app.scene = scene
        assert scene.view.get_size() == (station.VIEW_W, station.VIEW_H) == (640, 360)
        assert scene.map.get_size() == (1068, 640)

        scene.player.pos.update(*scene.player_start)
        for _ in range(90):
            scene._update_camera(1 / 30)
        start_x = scene.camera.x
        start_y = scene.camera.y
        assert 0 <= start_x <= station.WORLD_W - station.VIEW_W
        assert 0 <= start_y <= station.WORLD_H - station.VIEW_H

        # Moving to the opposite side pulls the camera inside the world bounds.
        far_room = scene.inner["d"]
        scene.player.pos.update(far_room.center)
        for _ in range(180):
            scene._update_camera(1 / 30)
        assert scene.camera.x > start_x or far_room.centerx <= station.WORLD_W / 2
        assert 0 <= scene.camera.x <= station.WORLD_W - station.VIEW_W
        assert 0 <= scene.camera.y <= station.WORLD_H - station.VIEW_H
        cx, cy = scene._render_world()
        assert 0 <= cx <= station.WORLD_W - station.VIEW_W
        assert 0 <= cy <= station.WORLD_H - station.VIEW_H
        scene.draw(app.canvas)
        assert app.canvas.get_size() == (S.WIDTH, S.HEIGHT)


@pytest.mark.parametrize(
    "day,next_watch,mode",
    [(1, 5, "panel"), (1, 5, "weld"), (3, 12, "weld"), (3, 12, "valve")],
)
def test_focus_repair_draws_on_the_canvas(app, day, next_watch, mode) -> None:
    assert (station_repair.AREA.width, station_repair.AREA.height) == (420, 190)
    assert 0 <= station_repair.AREA.left < station_repair.AREA.right <= S.WIDTH
    assert 0 <= station_repair.AREA.top < station_repair.AREA.bottom <= S.HEIGHT

    scene = station.DayShiftScene(app, day, next_watch, briefing=False)
    app.scene = scene
    scene.enemies.clear()
    kind = {"weld": "crack" if day == 1 else "breach", "panel": "panel", "valve": "airlock"}[mode]
    task = next(t for t in scene.tasks if t.kind == kind)
    scene.player.pos.update(task.x, task.y)
    scene.enter_focus(task)
    focus = scene.focus
    assert focus is not None
    assert focus.mode == mode

    scene.focus = None
    scene.draw(app.canvas)
    base = pygame.image.tobytes(app.canvas, "RGB")
    scene.focus = focus
    scene.draw(app.canvas)
    assert pygame.image.tobytes(app.canvas, "RGB") != base

    # Update and redraw each mini-game once to cover its animated layers.
    app.held = set()
    scene.update(1 / 60)
    scene.draw(app.canvas)


def test_station_overlays_draw_without_errors(app) -> None:
    for day, next_watch in ((1, 5), (2, 9), (3, 12)):
        scene = station.DayShiftScene(app, day, next_watch, briefing=False)
        app.scene = scene
        scene.player.pos.update(scene.player_start)

        scene.paused = True
        scene.draw(app.canvas)
        scene.paused = False

        scene.state = "choice"
        scene.choice_index = 0
        scene.draw(app.canvas)

        scene.state = "failed"
        scene.fail_reason = "КИСЛОРОД"
        scene.draw(app.canvas)

        scene.state = "play"
        scene.map_open = True
        scene.draw(app.canvas)
        scene.map_open = False

        line = station_story.DAY_INTROS[day][0]
        scene.briefing_lines = [line]
        scene.briefing_index = 0
        scene.briefing_reveal = len(line.text)
        scene.state = "briefing"
        scene.draw(app.canvas)


def test_station_mouse_mapping_canvas_logical_viewport_and_repair(app, monkeypatch) -> None:
    scene = station.DayShiftScene(app, 1, 5, briefing=False)
    app.scene = scene
    scene.state = "play"
    scene.mouse_active = True
    scene.camera.update(120, 160)
    scene.player.pos.update(220, 300)

    app.window = pygame.Surface((800, 600))
    app.present()
    monkeypatch.setattr(pygame.mouse, "get_focused", lambda: True)
    monkeypatch.setattr(pygame.mouse, "get_pressed", lambda: (False, False, False))

    calls = []
    original = app.window_to_canvas

    def spy(pos):
        calls.append(pos)
        return original(pos)

    monkeypatch.setattr(app, "window_to_canvas", spy)

    # World target = player + (60, 0) -> native viewport (1:1) -> canvas -> window.
    canvas_point = ((220 + 60 - 120) * station.VIEW_SCALE_X,
                    (300 - 160) * station.VIEW_SCALE_Y)
    wx, wy = app.canvas_to_window(canvas_point)
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (int(round(wx)), int(round(wy))))

    mouse = scene.focus_mouse()
    assert mouse is not None
    assert mouse.x == pytest.approx(canvas_point[0], abs=1.5)
    assert mouse.y == pytest.approx(canvas_point[1], abs=1.5)
    assert calls  # canvas conversion goes through App.window_to_canvas
    aim = scene.aim_vector()
    assert aim.x > 0.99 and abs(aim.y) < 0.03

    # Arrow aiming remains independent of the mouse.
    scene.keys = {"aim_left": True}
    assert tuple(scene.aim_vector()) == pytest.approx((-1.0, 0.0))

    # No focus or keyboard-only mode means no mouse cursor.
    monkeypatch.setattr(pygame.mouse, "get_focused", lambda: False)
    assert scene.focus_mouse() is None
    monkeypatch.setattr(pygame.mouse, "get_focused", lambda: True)
    scene.mouse_active = False
    assert scene.focus_mouse() is None

    # Repair mini-game receives canvas-space mouse coordinates and maps them
    # relative to the canvas-space workbench area.
    task = next(t for t in scene.tasks if t.kind == "panel")
    focus = station_repair.FocusRepair(scene, task)
    scene.focus = focus
    scene.mouse_active = True
    target = (station_repair.AREA.x + 140, station_repair.AREA.y + 80)
    wx, wy = app.canvas_to_window(target)
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (int(round(wx)), int(round(wy))))
    scene.keys = scene.build_keys()
    focus.update(1 / 60, scene)
    assert focus.cursor.x == pytest.approx(140, abs=2.0)
    assert focus.cursor.y == pytest.approx(80, abs=2.0)

    # With mouse inactive, arrows still move the repair tool.
    scene.mouse_active = False
    scene.keys = {"aim_right": True, "aim_down": False, "aim_left": False, "aim_up": False}
    before = focus.cursor.copy()
    focus.update(1 / 60, scene)
    assert focus.cursor.x > before.x



# ---------------------------------------------------------------------------
# Station sparks (FR-1)
# ---------------------------------------------------------------------------

def test_station_enemy_and_task_sparks_are_awarded_once(app) -> None:
    scene = station.DayShiftScene(app, 1, 5, briefing=False)
    app.scene = scene
    scene.enemies.clear()

    dust = station.StationEnemy("dust", 100, 100, 1)
    spark = station.StationEnemy("spark", 120, 100, 1)
    scene.kill_enemy(dust)
    scene.kill_enemy(spark)
    assert scene.sparks == 5

    kit = next(t for t in scene.tasks if t.kind == "kit")
    scene.player.pos.update(kit.x, kit.y)
    scene.interact()
    assert kit.done and kit.rewarded
    assert scene.sparks == 7
    scene._award_task(kit)
    assert scene.sparks == 7

    panel = next(t for t in scene.tasks if t.kind == "panel")
    scene.complete_task(panel)
    assert scene.sparks == 9
    scene.complete_task(panel)
    scene._award_task(panel)
    assert scene.sparks == 9

    # Complete the prerequisites, then open the choice screen: the final task
    # pays its 2 sparks exactly once.
    for task in scene.tasks[:-1]:
        task.done = True
        task.progress = task.need
    final = scene.final_task
    scene.player.pos.update(final.x, final.y)
    scene.keys = scene.build_keys()
    scene.interact()
    assert scene.state == "choice"
    assert scene.sparks == 11
    scene.open_choice()
    assert scene.sparks == 11

    # finish_day adds the 30-shift bonus and App.complete_day banks it once.
    assert app.progress["sparks"] == 0
    scene.finish_day("habitat")
    assert scene.sparks == 41
    assert app.progress["sparks"] == 41
    scene.finish_day("habitat")
    app.complete_day(scene)
    assert app.progress["sparks"] == 41
    assert save_mod.load(app.save_path)["sparks"] == 41


def test_station_failure_does_not_bank_and_draws_spark_lines(app) -> None:
    app.start_day(1, 5, briefing=False)
    advance(app, 0.5)
    scene = app.scene
    assert isinstance(scene, station.DayShiftScene)
    scene.sparks = 13
    scene.draw(app.canvas)
    scene.state = "choice"
    scene.draw(app.canvas)
    scene.state = "play"
    scene.fail_day("КОРПУС СКАФАНДРА")
    assert app.progress["sparks"] == 0
    scene.draw(app.canvas)
