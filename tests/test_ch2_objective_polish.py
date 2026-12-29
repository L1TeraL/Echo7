"""Objective rules and HUD/retreat regression tests for chapter 2."""
from __future__ import annotations

import pygame
import pytest

from game import font, settings as S
from game import arena as A
from game.chapter2 import battle, levels


def _scene(app, index):
    app.progress["unlocked"] = 26
    scene = battle.Chapter2BattleScene(app, levels.LEVEL_BY_INDEX[index])
    scene.debug_no_spawn = True
    app.scene = scene
    return scene


def test_anomaly_survival_uses_countdown_not_enemy_clear(app):
    sc = _scene(app, 18)
    assert sc.level.duration == 46.0
    assert sc.survival_remaining == 46.0
    sc._queue_idx = len(sc._spawn_queue)
    sc.enemies.clear()
    sc.play_t = 45.9
    sc._check_objective()
    assert sc.state == "play"
    assert sc.survival_remaining == pytest.approx(0.1)
    enemy = sc.spawn_enemy("parasite", 800, 300)
    sc.play_t = 46.0
    sc._check_objective()
    assert enemy.alive and sc.state == "cleared"
    assert sc.survival_remaining == 0


def test_survival_requires_alive_player_and_stops_spawning(app):
    sc = _scene(app, 18)
    sc.debug_no_spawn = False
    sc.play_t = 46.0
    sc._update_spawns(1 / 60)
    assert sc.enemies == [] and sc._queue_idx == 0
    sc.player.alive = False
    sc._check_objective()
    assert sc.state == "dying"


def test_combo_only_freezes_during_safe_scheduled_gap(app):
    sc = _scene(app, 13)
    sc.play_t = 2.0
    sc._queue_idx = 2  # initial wave is over; the next one is at 9s
    # No economy/balance multiplier changes: the eight-kill threshold now
    # becomes reachable across two or more scheduled waves.
    assert battle.CH2_COMBO_STEP == S.COMBO_STEP == 8
    for _ in range(2):
        sc.add_kill(10, 0, 0)
    before = sc.combo_t
    sc._update_combo(5.0)
    assert sc.combo_t == before and sc.combo == 2
    for _ in range(6):
        sc.add_kill(10, 0, 0)
    assert sc.multiplier == 2
    enemy = sc.spawn_enemy("parasite", 800, 300)
    sc._update_combo(before + 1)
    assert sc.combo_t == 0 and sc.combo == 0
    enemy.alive = False
    sc.enemies.clear()
    sc.add_kill(10, 0, 0)
    sc.enemy_bullet(700, 300, 0, 1, damage=1)
    sc._update_combo(S.COMBO_WINDOW + 1)
    assert sc.combo == 0


def test_leviathan_retreat_does_not_depend_on_draw_calls(app):
    sc = _scene(app, 19)
    boss = sc.debug_spawn_boss()
    if boss is None:
        boss = sc.boss
    boss.on_depleted(sc)
    assert sc.state == "cleared" and sc.last_boss is boss and boss.retreated
    before = boss.pos.copy(), boss.t, tuple(seg.pos.copy() for seg in boss.body)
    sc._populate_world()
    sc._populate_world()
    assert (boss.pos, boss.t, tuple(seg.pos for seg in boss.body)) == before
    dt = 0.125
    sc._update_cleared(dt)
    assert boss.pos.y == pytest.approx(before[0].y - 160 * dt)
    assert boss.t == pytest.approx(before[1] + dt)
    assert tuple(seg.pos for seg in boss.body) != before[2]


@pytest.mark.parametrize("index", [15, 16, 18, 19, 20, 26])
@pytest.mark.parametrize("corner", [(0, 0), (0, 1), (1, 0), (1, 1)])
def test_camera_keeps_ship_outside_top_bottom_hud(app, index, corner):
    sc = _scene(app, index)
    if sc.level.boss:
        sc.debug_spawn_boss()
    sc.radio_line = ("ПРОВЕРКА РАДИО. ДВЕ СТРОКИ " * 5, "sova")
    b = A.ARENA_BOUNDS
    sc.player.pos.update(b.left if not corner[0] else b.right,
                         b.top if not corner[1] else b.bottom)
    # Deliberately test the frame immediately after camera motion and a pull
    # or dash at the map edge, not just settled camera framing.
    sc._update_camera(1 / 60)
    p = sc.camera.world_to_screen(sc.player.pos)
    half = A.PLAYER_SHIP_HALF * sc.camera.zoom
    assert p.y - half >= sc.camera.hud_safe_top - 2
    assert p.y + half <= S.HEIGHT - sc.camera.hud_safe_bottom + 2
    assert p.x - half >= sc.camera.hud_safe_side - 2
    assert p.x + half <= S.WIDTH - sc.camera.hud_safe_side + 2


def test_target_pointer_prioritises_protected_object_and_nearest_enemy(app):
    sc = _scene(app, 16)
    sc.camera.snap(center=(300, 300), zoom=0.8, bounds=A.ARENA_BOUNDS)
    sc.player.pos.update(300, 300)
    sc.spawn_enemy("parasite", 1600, 300)
    assert sc._offscreen_target()[1] == "ЦЕЛЬ"
    sc.defense_target.pos.update(300, 300)
    nearer = sc.spawn_enemy("parasite", 900, 300)
    point, label, _ = sc._offscreen_target()
    assert label == "ВРАГ"
    assert point == sc.camera.world_to_screen(nearer.pos)
    sc.enemies.clear()
    assert sc._offscreen_target() is None


@pytest.mark.parametrize("index", [15, 16, 18, 20, 24, 26])
def test_hud_text_fits_and_bottom_controls_do_not_overlap_radio(app, index, monkeypatch):
    sc = _scene(app, index)
    if sc.level.boss:
        sc.debug_spawn_boss()
    sc.player.weapon = "beam"
    sc.beam_state.recharging = True
    sc.beam_state.recharge_t = 2.4
    sc.player.dash_cd = 0.8
    sc.player.rapid_t = 11
    sc.player.triple_t = 15
    sc.radio_line = ("ДЛИННАЯ РАДИОГРАММА СИГНАЛА СОВЫ. " * 4, "shepherd")
    seen = []
    original = font.draw
    def record(*args, **kwargs):
        rect = original(*args, **kwargs)
        seen.append((str(args[1]), rect))
        return rect
    monkeypatch.setattr(font, "draw", record)
    sc._draw_hud(pygame.Surface((S.WIDTH, S.HEIGHT)))
    assert all(0 <= r.left <= r.right <= S.WIDTH and 0 <= r.top <= r.bottom <= S.HEIGHT
               for _, r in seen), seen
    labels = [text for text, _ in seen]
    assert sum(text.startswith("ВАХТА ") for text in labels) == 1
    assert any(text.startswith("РЫВОК ") for text in labels)
    if index == 18:
        assert any("46 С" in text for text in labels)
    for i, (text, rect) in enumerate(seen):
        for other_text, other_rect in seen[i + 1:]:
            assert not rect.colliderect(other_rect), (text, other_text, rect, other_rect)


@pytest.mark.parametrize("index", [15, 16, 18, 19, 20, 26])
def test_camera_does_not_move_player_inside_arena(app, index):
    sc = _scene(app, index)
    if sc.level.boss:
        sc.debug_spawn_boss()
    sc.player.pos.update(A.ARENA_BOUNDS.center)
    before = sc.player.pos.copy()
    for _ in range(10):
        sc._update_camera(1 / 60)
    assert sc.player.pos == before
