"""FR-6: between-watch intermission, weapon picker, workshop and exits."""
from __future__ import annotations

import json

import pygame
import pytest

from conftest import advance
from game import font, intermission, progression, save as save_mod, scenes, settings as S, station, story


def _key(target, key: int) -> None:
    target.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))


def _make(app, watch: int = 1, summary: dict | None = None) -> intermission.IntermissionScene:
    app.last_watch_summary = summary or {
        "watch": watch, "score": 4200, "shards": 3, "sparks": 20,
    }
    scene = intermission.IntermissionScene(
        app, watch, on_continue=lambda: app._continue_between_watches(watch),
    )
    app.scene = scene
    scene.on_enter()
    return scene


@pytest.mark.parametrize("watch", range(1, S.WATCH_COUNT))
def test_intermission_follows_watches_one_to_eleven(app, watch) -> None:
    app.progress["days_done"] = []
    app._after_outro(watch)
    advance(app, 0.4)
    assert isinstance(app.scene, intermission.IntermissionScene)
    assert app.scene.watch == watch
    if watch in (4, 8, 11):
        assert app.scene.next_step_text() == "ДАЛЬШЕ: СМЕНА НА СТАНЦИИ"
        assert app.scene.pending_day == {4: 1, 8: 2, 11: 3}[watch]
    else:
        assert app.scene.next_step_text() == f"ДАЛЬШЕ: ВАХТА {watch + 1}"
        assert app.scene.pending_day is None


def test_watch_twelve_goes_to_the_ending_without_intermission(app) -> None:
    app.progress["unlocked"] = 12
    app._after_outro(S.WATCH_COUNT)
    advance(app, 0.4)
    assert isinstance(app.scene, scenes.CutsceneScene)
    assert not isinstance(app.scene, intermission.IntermissionScene)
    assert "КОНЦОВКА" in app.scene.title


def test_test_run_skips_the_intermission_screen(app) -> None:
    app.progress["days_done"] = []
    app.test_run = True
    app._after_outro(4)
    advance(app, 0.4)
    assert isinstance(app.scene, station.DayShiftScene)
    assert app.scene.day == 1


def test_watch_completion_builds_summary_and_never_serializes_it(app) -> None:
    app.progress["sparks"] = 5
    app.start_watch(1, intro=False)
    advance(app, 0.4)
    play = app.scene
    assert isinstance(play, scenes.PlayScene)
    play.state = "play"
    play.spawner.stopped = True
    play.meteors.clear()
    play.enemies.clear()
    play.update(1 / 60)
    assert play.state == "cleared"
    score, shards, earned = play.score, play.shards, play.sparks
    assert earned == 12

    advance(app, 2.4)
    assert isinstance(app.scene, scenes.CutsceneScene)
    app.scene.finish()
    advance(app, 0.4)
    assert isinstance(app.scene, intermission.IntermissionScene)
    summary = app.last_watch_summary
    assert summary == {
        "watch": 1, "score": score, "shards": shards, "sparks": earned,
    }
    assert app.scene.summary == summary
    assert app.progress["sparks"] == 5 + earned
    assert app.progress["unlocked"] >= 2
    # The summary is runtime-only: absent from both disk JSON and save schema.
    save_path = app.save_path or save_mod.DEFAULT_PATH
    with open(save_path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    assert "last_watch_summary" not in raw
    assert save_mod.load(save_path)["version"] == save_mod.SAVE_VERSION == 6
    assert "last_watch_summary" not in save_mod.DEFAULTS

    # Continue does not bank the sparks a second time.
    _key(app.scene, pygame.K_RETURN)
    advance(app, 0.4)
    assert app.progress["sparks"] == 5 + earned

    app.reset_run()
    assert app.last_watch_summary is None
    app.last_watch_summary = {"watch": 1, "score": 1, "shards": 0, "sparks": 1}
    app.new_game()
    assert app.last_watch_summary is None
    app.last_watch_summary = {"watch": 1, "score": 1, "shards": 0, "sparks": 1}
    app.quit_to_menu()
    assert app.last_watch_summary is None


def test_summary_menu_and_weapon_subshield_render_required_text(app, monkeypatch) -> None:
    app.progress["sparks"] = 77
    app.progress["owned_weapons"] = ["impulse", "fan"]
    app.progress["active_weapon"] = "fan"
    scene = _make(app, watch=7, summary={
        "watch": 7, "score": 4200, "shards": 3, "sparks": 20,
    })
    texts: list[str] = []
    orig = font.draw

    def capture(surface, text, x, y, color, scale=1, align="left", shadow=None, shadow_offset=1):
        texts.append(str(text))
        return orig(surface, text, x, y, color, scale, align, shadow, shadow_offset)

    monkeypatch.setattr(font, "draw", capture)
    scene.draw(app.canvas)
    joined = "\n".join(texts)
    for expected in (
        "МЕЖДУ ВАХТАМИ", "ВАХТА 7 ПРОЙДЕНА", "СЧЁТ 4200",
        "ОСКОЛКИ 3   +20 ИСКР", "ИСКРЫ: 77", "ОРУЖИЕ: ТРОЙНОЙ ВЫСТРЕЛ",
        "ДАЛЬШЕ: ВАХТА 8", "ПРОДОЛЖИТЬ", "ВЫБОР ОРУЖИЯ",
        "МАСТЕРСКАЯ", "В ГЛАВНОЕ МЕНЮ",
    ):
        assert expected in joined, expected

    texts.clear()
    _key(scene, pygame.K_DOWN)
    _key(scene, pygame.K_RETURN)
    assert scene.mode == "weapons"
    scene.draw(app.canvas)
    joined = "\n".join(texts)
    for expected in (
        "ВЫБОР ОРУЖИЯ", "ИМПУЛЬС", "ТРОЙНОЙ ВЫСТРЕЛ", "ЛАНЦЕТ", "ПЛАЗМА",
        "АКТИВНО", "КУПЛЕНО", "НЕ КУПЛЕНО", "РОЛЬ:",
    ):
        assert expected in joined, expected
    # Highlighting an unowned weapon explains where to unlock it.
    _key(scene, pygame.K_4)
    texts.clear()
    scene.draw(app.canvas)
    joined = "\n".join(texts)
    assert "ДОСТУПНО В МАСТЕРСКОЙ" in joined


@pytest.mark.parametrize("watch,day,next_watch", [
    (1, None, 2),
    (4, 1, 5),
    (8, 2, 9),
    (11, 3, 12),
])
def test_continue_leads_to_pending_day_or_next_watch_intro(
    app, watch, day, next_watch,
) -> None:
    app.progress["days_done"] = []
    app.progress["unlocked"] = watch
    app._after_outro(watch)
    advance(app, 0.4)
    scene = app.scene
    assert isinstance(scene, intermission.IntermissionScene)
    if day is not None:
        assert scene.next_step_text() == "ДАЛЬШЕ: СМЕНА НА СТАНЦИИ"
    else:
        assert scene.next_step_text() == f"ДАЛЬШЕ: ВАХТА {next_watch}"
    _key(scene, pygame.K_RETURN)
    advance(app, 0.4)
    if day is not None:
        assert isinstance(app.scene, station.DayShiftScene)
        assert app.scene.day == day
        assert app.scene.next_watch == next_watch
    else:
        assert isinstance(app.scene, scenes.CutsceneScene)
        assert app.scene.lines == story.INTROS[next_watch]
        assert f"ВАХТА {next_watch}" in app.scene.title


def test_main_hotkeys_select_only_owned_weapons_and_persist(app) -> None:
    app.progress["sparks"] = 100
    app.progress["owned_weapons"] = ["impulse", "fan"]
    app.progress["active_weapon"] = "impulse"
    scene = _make(app, watch=2)
    # 1-4 quick-select on the main screen.
    _key(scene, pygame.K_2)
    assert app.progress["active_weapon"] == "fan"
    assert scene.message == "ВЫБРАНО"
    assert save_mod.load(app.save_path)["active_weapon"] == "fan"
    # Unowned weapon is ignored and shows a clear message.
    _key(scene, pygame.K_3)
    assert app.progress["active_weapon"] == "fan"
    assert scene.message == "НЕ КУПЛЕНО"
    assert save_mod.load(app.save_path)["active_weapon"] == "fan"
    assert app.progress["sparks"] == 100
    _key(scene, pygame.K_1)
    assert app.progress["active_weapon"] == "impulse"
    assert save_mod.load(app.save_path)["active_weapon"] == "impulse"


def test_next_watch_starts_with_the_weapon_chosen_between_watches(app) -> None:
    app.progress["sparks"] = 100
    app.progress["owned_weapons"] = ["impulse", "fan"]
    app.progress["active_weapon"] = "impulse"
    app.progress["unlocked"] = 2
    scene = _make(app, watch=2)
    _key(scene, pygame.K_2)
    assert app.progress["active_weapon"] == "fan"
    _key(scene, pygame.K_RETURN)
    advance(app, 0.4)
    assert isinstance(app.scene, scenes.CutsceneScene)
    app.scene.finish()
    advance(app, 0.4)
    play = app.scene
    assert isinstance(play, scenes.PlayScene)
    assert play.player.weapon == "fan"


def test_weapon_subscreen_navigation_activation_and_unowned(app) -> None:
    app.progress["sparks"] = 50
    app.progress["owned_weapons"] = ["impulse", "lancet"]
    app.progress["active_weapon"] = "impulse"
    scene = _make(app, watch=1)
    assert scene.selected == 0
    _key(scene, pygame.K_DOWN)
    assert scene.selected == 1
    _key(scene, pygame.K_RETURN)
    assert scene.mode == "weapons"
    assert scene.selected == 1  # main selection preserved while in sub-screen
    assert scene.weapon_index == 0

    # Number keys move the highlight in the sub-screen, not activate.
    _key(scene, pygame.K_3)
    assert scene.weapon_index == 2
    assert app.progress["active_weapon"] == "impulse"
    _key(scene, pygame.K_RETURN)
    assert app.progress["active_weapon"] == "lancet"
    assert scene.mode == "weapons"
    assert scene.message == "ВЫБРАНО"
    assert save_mod.load(app.save_path)["active_weapon"] == "lancet"

    # Arrow navigation wraps around and Enter on an unowned row changes nothing.
    _key(scene, pygame.K_DOWN)
    assert scene.weapon_index == 3
    _key(scene, pygame.K_DOWN)
    assert scene.weapon_index == 4
    _key(scene, pygame.K_DOWN)
    assert scene.weapon_index == 0
    _key(scene, pygame.K_2)
    assert scene.weapon_index == 1  # fan, not owned
    _key(scene, pygame.K_RETURN)
    assert app.progress["active_weapon"] == "lancet"
    assert scene.message == "НЕ КУПЛЕНО"
    assert save_mod.load(app.save_path)["active_weapon"] == "lancet"
    assert app.progress["sparks"] == 50

    _key(scene, pygame.K_ESCAPE)
    assert scene.mode == "main"
    assert scene.selected == 1
    # Main menu selection wraps both ways.
    _key(scene, pygame.K_UP)
    assert scene.selected == 0
    _key(scene, pygame.K_UP)
    assert scene.selected == len(intermission.MENU_ITEMS) - 1


def test_workshop_overlay_preserves_state_and_input_does_not_leak(app) -> None:
    app.progress["unlocked"] = 12
    app.progress["sparks"] = 100
    app.progress["owned_weapons"] = ["impulse"]
    app.progress["active_weapon"] = "impulse"
    scene = _make(app, watch=2)
    _key(scene, pygame.K_b)
    assert scene.workshop is not None
    panel = scene.workshop
    assert panel.tab_key == "weapons"
    assert panel.current_id() == "impulse"

    # While the panel is open all keys belong to it: Enter activates the
    # highlighted weapon row (no intermission continue), numbers do nothing
    # to the intermission, and B closes the panel back onto the same screen.
    _key(scene, pygame.K_RETURN)
    assert scene.workshop is panel
    assert app.scene is scene
    assert panel.message == "АКТИВНО"
    selected_before = scene.selected
    _key(scene, pygame.K_DOWN)
    assert panel.row_index == 1
    assert scene.selected == selected_before
    _key(scene, pygame.K_4)
    assert app.progress["active_weapon"] == "impulse"
    _key(scene, pygame.K_b)
    assert scene.workshop is None
    assert scene.selected == selected_before
    assert scene.mode == "main"

    # Open from the menu item, buy a weapon and close with Esc: state preserved,
    # purchase persisted, summary balance updated.
    scene.selected = 2
    _key(scene, pygame.K_RETURN)
    assert scene.workshop is not None
    panel = scene.workshop
    _key(panel, pygame.K_DOWN)  # fan row
    assert panel.current_id() == "fan"
    _key(panel, pygame.K_RETURN)
    assert app.progress["owned_weapons"] == ["impulse", "fan"]
    assert progression.sparks(app.progress) == 20
    assert app.progress["active_weapon"] == "fan"
    assert save_mod.load(app.save_path)["owned_weapons"] == ["impulse", "fan"]
    _key(scene, pygame.K_ESCAPE)
    assert scene.workshop is None
    assert scene.mode == "main"
    assert scene.selected == 2
    assert scene.balance == 20
    assert scene.active_weapon == "fan"
    scene.draw(app.canvas)


def test_workshop_returns_to_weapon_subshield_and_keeps_state(app) -> None:
    app.progress["sparks"] = 0
    app.progress["owned_weapons"] = ["impulse", "fan", "lancet"]
    app.progress["active_weapon"] = "impulse"
    scene = _make(app, watch=3)
    _key(scene, pygame.K_DOWN)
    _key(scene, pygame.K_RETURN)
    assert scene.mode == "weapons"
    _key(scene, pygame.K_3)
    assert scene.weapon_index == 2
    _key(scene, pygame.K_b)
    assert scene.workshop is not None
    assert scene.workshop.tab_key == "weapons"
    _key(scene, pygame.K_ESCAPE)
    assert scene.workshop is None
    assert scene.mode == "weapons"
    assert scene.weapon_index == 2
    assert scene.selected == 1
    scene.draw(app.canvas)


def test_exit_to_menu_and_continue_resumes_pending_day_or_next_watch(app) -> None:
    # Quitting from a watch with a pending station day resumes that day.
    app.progress.update({
        "unlocked": 5, "days_done": [], "sparks": 33,
        "owned_weapons": ["impulse", "fan"], "active_weapon": "fan",
    })
    save_mod.save(app.progress)
    scene = _make(app, watch=4)
    _key(scene, pygame.K_ESCAPE)
    assert isinstance(app.scene, scenes.TitleScene)
    assert app.last_watch_summary is None
    assert app.progress["sparks"] == 33
    assert app.progress["active_weapon"] == "fan"
    app.continue_game()
    advance(app, 0.4)
    assert isinstance(app.scene, station.DayShiftScene)
    assert app.scene.day == 1
    assert app.scene.next_watch == 5

    # Q also exits; continuing then reaches the next watch with saved weapon.
    app.progress.update({"unlocked": 3, "days_done": [], "sparks": 33})
    save_mod.save(app.progress)
    scene = _make(app, watch=2)
    _key(scene, pygame.K_q)
    assert isinstance(app.scene, scenes.TitleScene)
    app.continue_game()
    advance(app, 0.4)
    assert isinstance(app.scene, scenes.CutsceneScene)
    assert app.scene.lines == story.INTROS[3]
    app.scene.finish()
    advance(app, 0.4)
    assert isinstance(app.scene, scenes.PlayScene)
    assert app.scene.player.weapon == "fan"

    # The menu item "В ГЛАВНОЕ МЕНЮ" works the same way.
    save_mod.save(app.progress)
    scene = _make(app, watch=2)
    scene.selected = len(intermission.MENU_ITEMS) - 1
    _key(scene, pygame.K_RETURN)
    assert isinstance(app.scene, scenes.TitleScene)


def test_intermission_draw_variants_and_cursor_visible(app) -> None:
    scene = _make(app, watch=5)
    app.draw()
    app.present()
    assert app.canvas.get_size() == (S.WIDTH, S.HEIGHT)
    scene.open_weapons()
    app.draw()
    scene.open_workshop()
    assert scene.workshop is not None
    scene.draw(app.canvas)
    _key(scene, pygame.K_ESCAPE)
    assert scene.workshop is None
    assert app.set_cursor_visible(True) is None
