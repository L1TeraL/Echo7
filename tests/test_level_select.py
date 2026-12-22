"""Tests for the temporary test-only level selector (F2)."""
from __future__ import annotations

import pygame

from conftest import advance
from game import font, level_select, scenes, station, station_story, story
from game.scenes import PlayScene


def _key(app, key: int) -> None:
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))


def test_selector_lists_every_watch_and_day_with_supported_glyphs(app) -> None:
    entries = level_select.build_entries()
    assert len(entries) == 32
    assert [(kind, index) for kind, index, _ in entries[:26]] == [("watch", i) for i in range(1, 27)]
    assert [(kind, index) for kind, index, _ in entries[26:]] == [("day", i) for i in (1, 2, 3, 4, 5, 6)]
    for _kind, _index, label in entries:
        assert label and label == label.upper()
        missing = {ch for ch in label if ch not in font.GLYPHS and ch != " "}
        assert not missing, (label, missing)
    scene = level_select.LevelSelectScene(app)
    assert scene.selected == 0
    for _ in range(len(entries) - 1):
        scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN))
    assert scene.selected == len(entries) - 1


def test_f2_opens_the_temporary_selector_and_escape_returns_to_title(app) -> None:
    assert isinstance(app.scene, scenes.TitleScene)
    _key(app, pygame.K_F2)
    assert isinstance(app.scene, level_select.LevelSelectScene)
    app.scene.draw(app.canvas)
    assert app.canvas.get_at((0, 0)) != (0, 0, 0, 255)
    _key(app, pygame.K_ESCAPE)
    assert isinstance(app.scene, scenes.TitleScene)


def test_selector_jumps_directly_into_any_watch_without_touching_progress(app) -> None:
    progress_before = dict(app.progress)
    _key(app, pygame.K_F2)
    selector = app.scene
    assert isinstance(selector, level_select.LevelSelectScene)

    for index in (1, 6, 12):
        selector.selected = index - 1
        _key(app, pygame.K_RETURN)
        scene = app.scene
        assert isinstance(scene, PlayScene)
        assert scene.level.index == index
        assert app.current_watch == index
        assert app.progress == progress_before
        assert app.progress.get("days_done", []) == []
        _key(app, pygame.K_F2)
        selector = app.scene
        assert isinstance(selector, level_select.LevelSelectScene)


def test_selector_jumps_directly_into_any_day_without_briefing(app) -> None:
    _key(app, pygame.K_F2)
    selector = app.scene
    assert isinstance(selector, level_select.LevelSelectScene)
    for day in (1, 2, 3, 4, 5, 6):
        selector.selected = 26 + day - 1
        _key(app, pygame.K_RETURN)
        scene = app.scene
        assert isinstance(scene, station.DayShiftScene)
        assert scene.day == day
        assert scene.next_watch == level_select.DAY_NEXT_WATCH[day]
        from game import campaign
        assert campaign.day_before_watch(scene.next_watch) == day
        assert scene.state == "play"
        assert scene.rooms is scene.geometry.rooms
        assert scene.rooms["a"].collidepoint(*scene.player_start)
        scene.draw(app.canvas)
        _key(app, pygame.K_F2)
        selector = app.scene
        assert isinstance(selector, level_select.LevelSelectScene)


def test_selector_wraps_with_arrow_keys(app) -> None:
    _key(app, pygame.K_F2)
    selector = app.scene
    assert isinstance(selector, level_select.LevelSelectScene)
    _key(app, pygame.K_UP)
    assert selector.selected == len(selector.entries) - 1
    _key(app, pygame.K_DOWN)
    assert selector.selected == 0
    advance(app, 0.1)
