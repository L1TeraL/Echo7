"""Keyboard layout regressions.

``pygame`` reports ``event.key`` in the active layout.  On a Russian layout a
physical Q arrives as a Cyrillic code point, so the old code (which compared
``event.key`` to ``pygame.K_q``) ignored it.  The app now normalises every key
event by its SDL scancode before scenes see it.
"""
from __future__ import annotations

import pygame

from conftest import advance
from game import app as app_mod
from game import scenes


def key_event(scancode: int, key: int, event_type: int = pygame.KEYDOWN) -> pygame.event.Event:
    return pygame.event.Event(event_type, {"key": key, "scancode": scancode, "unicode": ""})


def test_canonical_key_uses_physical_position() -> None:
    # 0x439 is Cyrillic "й", which shares the physical Q key.
    event = key_event(pygame.KSCAN_Q, 0x439)
    assert app_mod.canonical_key(event) == pygame.K_q
    assert app_mod.canonical_key(key_event(pygame.KSCAN_ESCAPE, pygame.K_ESCAPE)) == pygame.K_ESCAPE
    assert app_mod.canonical_key(key_event(pygame.KSCAN_LEFT, pygame.K_LEFT)) == pygame.K_LEFT


def test_normalize_key_event_keeps_scancode() -> None:
    event = key_event(pygame.KSCAN_A, 0x444)
    normalised = app_mod.normalize_key_event(event)
    assert normalised.key == pygame.K_a
    assert normalised.scancode == pygame.KSCAN_A


def test_q_quits_pause_on_russian_layout(app) -> None:
    app.start_watch(1, intro=False)
    advance(app, 0.5)
    scene = app.scene
    assert isinstance(scene, scenes.PlayScene)
    scene.state = "play"

    app.handle_event(key_event(pygame.KSCAN_ESCAPE, pygame.K_ESCAPE))
    assert scene.paused

    app.handle_event(key_event(pygame.KSCAN_Q, 0x439))
    assert isinstance(app.scene, scenes.TitleScene)
    assert app.running


def test_escape_and_q_never_exit_from_title(app) -> None:
    assert isinstance(app.scene, scenes.TitleScene)
    app.handle_event(key_event(pygame.KSCAN_ESCAPE, pygame.K_ESCAPE))
    app.handle_event(key_event(pygame.KSCAN_Q, 0x439))
    assert app.running is True
    assert isinstance(app.scene, scenes.TitleScene)


def test_h_closes_help_on_russian_layout(app) -> None:
    assert isinstance(app.scene, scenes.TitleScene)
    app.scene.help_open = True
    # Cyrillic "р" is the physical H key.
    app.handle_event(key_event(pygame.KSCAN_H, 0x440))
    assert app.scene.help_open is False


def test_m_shortcut_survives_layout(app) -> None:
    # Cyrillic "ь" is the physical M key.
    app.handle_event(key_event(pygame.KSCAN_M, 0x44C))
    assert hasattr(app, "toast")


def test_q_returns_to_menu_from_game_over_on_russian_layout(app) -> None:
    app.current_watch = 4
    app.game_over("hull", {"watch": 4, "score": 10, "kills": 1, "shards": 0, "best_combo": 1})
    advance(app, 0.6)
    assert isinstance(app.scene, scenes.GameOverScene)
    app.handle_event(key_event(pygame.KSCAN_Q, 0x439))
    assert isinstance(app.scene, scenes.TitleScene)


def test_russian_wasd_is_tracked_as_held(app) -> None:
    app.start_watch(1, intro=False)
    advance(app, 0.5)
    scene = app.scene
    assert isinstance(scene, scenes.PlayScene)

    # Cyrillic "в" is the physical D key.
    app.handle_event(key_event(pygame.KSCAN_D, 0x432))
    assert pygame.K_d in app.held
    assert scene.build_keys()["right"]

    app.handle_event(key_event(pygame.KSCAN_D, 0x432, pygame.KEYUP))
    assert pygame.K_d not in app.held
    assert not scene.build_keys()["right"]
