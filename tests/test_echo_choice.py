"""Day one choice: persisted effects, honest forecasts and choice preview."""
from __future__ import annotations

from copy import deepcopy

import pygame
import pytest

from game import echo_choice, font, save, settings as S, station, station_story
from game.waves import LEVEL_BY_INDEX, Spawner


@pytest.mark.parametrize("choice", ["habitat", "sensors"])
def test_echo_choice_survives_saved_profile(tmp_path, choice):
    p = deepcopy(save.DEFAULTS)
    p["day_choices"] = {"1": choice}
    p["days_done"] = [1]
    p["unlocked"] = 5
    file = str(tmp_path / "echo.json")
    save.save(p, file)
    restored = save.load(file)
    assert echo_choice.watch_effect(restored, 5) == echo_choice.DAY_ONE_EFFECTS[choice]
    assert echo_choice.watch_effect(restored, 4) == echo_choice.NO_EFFECT
    assert echo_choice.watch_effect(restored, 6) == echo_choice.NO_EFFECT


def test_day_one_branches_do_not_stack_and_unknown_choice_is_neutral():
    habitat = echo_choice.watch_effect({"day_choices": {"1": "habitat"}}, 5)
    sensors = echo_choice.watch_effect({"day_choices": {"1": "sensors"}}, 5)
    assert habitat.colony_bonus == 2 * S.COLONY_DAMAGE_METEOR
    assert habitat.sensor_lead == 0
    assert sensors.colony_bonus == 0
    assert sensors.sensor_lead == pytest.approx(0.9)
    for profile in ({}, {"day_choices": None}, {"day_choices": []},
                    {"day_choices": {"1": "legacy"}}, {"day_choices": {"1": []}}):
        assert echo_choice.watch_effect(profile, 5) == echo_choice.NO_EFFECT


def test_sensor_forecast_uses_real_timers_without_advancing_rng():
    effect = echo_choice.DAY_ONE_EFFECTS["sensors"]
    spawner = Spawner(LEVEL_BY_INDEX[5])
    spawner.meteor_t = 0.6
    spawner.enemy_t = 0.35
    before = (spawner.rng.getstate(), spawner.meteor_t, spawner.enemy_t, spawner.time, spawner.opening_index)
    alerts = echo_choice.sensor_alerts(effect, spawner, 0)
    assert [(a.kind, a.eta) for a in alerts] == [("enemy", 0.35), ("meteor", 0.6)]
    assert alerts[0].urgency > alerts[1].urgency
    assert 0 < alerts[1].urgency < 1
    assert before == (spawner.rng.getstate(), spawner.meteor_t, spawner.enemy_t, spawner.time, spawner.opening_index)
    assert echo_choice.sensor_alerts(echo_choice.DAY_ONE_EFFECTS["habitat"], spawner, 0) == ()
    spawner.meteor_t = 1.0
    spawner.enemy_t = 1.0
    assert echo_choice.sensor_alerts(effect, spawner, 0) == ()


def test_sensor_forecast_respects_end_of_watch_and_enemy_cap():
    effect = echo_choice.DAY_ONE_EFFECTS["sensors"]
    level = LEVEL_BY_INDEX[5]
    spawner = Spawner(level)
    spawner.meteor_t = 0.4
    spawner.enemy_t = 0.5
    # Fixed tutorial entries always precede the usual crowd limit.
    assert {a.kind for a in echo_choice.sensor_alerts(effect, spawner, level.max_enemies)} == {"meteor", "enemy"}
    spawner.opening_index = len(level.opening)
    assert [a.kind for a in echo_choice.sensor_alerts(effect, spawner, level.max_enemies)] == ["meteor"]
    spawner.time = level.duration - 0.2
    assert echo_choice.sensor_alerts(effect, spawner, 0) == ()
    spawner.time = 0
    spawner.stopped = True
    assert echo_choice.sensor_alerts(effect, spawner, 0) == ()
    assert echo_choice.sensor_alerts(effect, Spawner(LEVEL_BY_INDEX[6]), 0) == ()


def test_day_one_sheet_explains_both_branches_before_confirming(app, monkeypatch):
    scene = station.DayShiftScene(app, 1, 5, briefing=False)
    scene.state = "choice"
    calls = []
    draw = font.draw

    def spy(surf, text, x, y, color, *args, **kwargs):
        result = draw(surf, text, x, y, color, *args, **kwargs)
        calls.append((text, color, result))
        return result

    monkeypatch.setattr(font, "draw", spy)
    surf = pygame.Surface((S.WIDTH, S.HEIGHT))
    for selected in (0, 1):
        calls.clear()
        scene.choice_index = selected
        scene._draw_choice(surf)
        assert scene.choice == ""  # inspection was not confirmation
        for i, (key, label) in enumerate(station_story.DAY_CHOICES[1]):
            desc = echo_choice.DAY_ONE_EFFECTS[key].description
            assert all(ch in font.GLYPHS for ch in desc)
            matches = [(color, rect) for text, color, rect in calls if text == desc]
            assert len(matches) == 1
            assert matches[0][0] == (S.CYAN if i == selected else S.HUD_MUTED)
            assert surf.get_rect().contains(matches[0][1])
            assert any(text == label for text, _, _ in calls)


@pytest.mark.parametrize("choice", ["habitat", "sensors"])
def test_echo_choice_day_to_checkpoint_to_real_watch_and_retry(app, monkeypatch, choice):
    from conftest import advance
    from game import scenes

    app.progress["unlocked"] = 5
    app.stats.shards = 7
    app.start_day(1, 5, briefing=False)
    advance(app, 0.5)
    day = app.scene
    assert isinstance(day, station.DayShiftScene)
    # Complete the short prerequisites; enter the actual choice menu via E.
    for task in day.tasks[:-1]:
        task.done = True
        task.progress = task.need
        if task.kind == "socket":
            task.filled = True
    day.player.pos.update(day.final_task.x, day.final_task.y)
    day.keys = day.build_keys()
    day.interact()
    assert day.state == "choice"
    day.choice_index = 0 if choice == "habitat" else 1
    day.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e))
    # Quit before viewing the completed shift cutscene. The choice and current
    # campaign totals must already be on disk, not just in a live scene.
    before = app.stats.as_dict()
    assert app.progress["day_choices"]["1"] == choice
    assert app.progress["run_checkpoint"]["watch"] == 5
    app.quit_to_menu()
    app.continue_game()
    advance(app, 0.5)
    assert app.current_watch == 5
    assert app.stats.as_dict() == before
    assert isinstance(app.scene, scenes.CutsceneScene)
    app.scene.finish()
    advance(app, 0.5)
    play = app.scene
    assert isinstance(play, scenes.PlayScene)
    assert play.level.index == 5
    effect = echo_choice.DAY_ONE_EFFECTS[choice]
    assert play.echo_effect == effect
    assert play.colony_hull == play.colony_max == play.level.colony_hull + effect.colony_bonus
    play.state = "play"
    play.spawner.meteor_t = 0.6
    play.spawner.enemy_t = 0.35
    calls = []
    draw = font.draw

    def spy(surf, text, *args, **kwargs):
        calls.append(text)
        return draw(surf, text, *args, **kwargs)

    monkeypatch.setattr(font, "draw", spy)
    play.draw_hud(app.canvas)
    assert effect.hud_label in calls
    # Both actual timers are approaching their spawn, but only the scanner
    # branch displays advance warning. No changes were made to spawn timings.
    assert any(text.startswith("МЕТЕОРЫ ") for text in calls) == (choice == "sensors")
    assert any(text.startswith("РОЙ ") for text in calls) == (choice == "sensors")
    assert play.spawner.meteor_t == pytest.approx(0.6)
    assert play.spawner.enemy_t == pytest.approx(0.35)
    app.retry_watch()
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.PlayScene)
    assert app.scene.echo_effect == effect
    assert app.scene.colony_max == app.scene.level.colony_hull + effect.colony_bonus
    assert app.stats.as_dict() == before
