"""FR-5 tests: mouse aiming, limited ship tilt, crosshair and cursor state."""
from __future__ import annotations

import math

import pygame
import pytest

from game import art
from game import scenes
from game import settings as S
from game.entities import Bullet, Player
from game.fx import Fx
from game.scenes import PlayScene
from game.waves import LEVEL_BY_INDEX


class Ctx:
    def __init__(self) -> None:
        self.fx = Fx()
        self.bullets: list[Bullet] = []
        self.player = Player()
        self.sounds: list[str] = []

    def sfx(self, name: str, volume: float = 0.55) -> None:
        self.sounds.append(name)


def _keys(**overrides) -> dict:
    keys = {
        "left": False, "right": False, "up": False, "down": False,
        "fire": False, "focus": False, "dash": False,
    }
    keys.update(overrides)
    return keys


@pytest.mark.parametrize("aim", [(1.0, 0.0), (0.0, -1.0), (-1.0, 0.0), (0.0, 1.0)])
def test_player_fire_follows_aim_direction(aim) -> None:
    ctx = Ctx()
    player = ctx.player
    player.pos.update(320, 250)
    player.triple_t = 0.0
    player.aim = pygame.Vector2(aim)
    player.fire(ctx)

    assert len(ctx.bullets) == 1
    bullet = ctx.bullets[0]
    assert bullet.friendly
    assert tuple(bullet.vel) == pytest.approx(
        (aim[0] * S.BULLET_SPEED, aim[1] * S.BULLET_SPEED), abs=0.01
    )
    if aim == (0.0, -1.0):
        # The classic vertical fallback keeps its old muzzle point.
        assert tuple(bullet.pos) == pytest.approx((320, 242), abs=0.01)
    else:
        assert tuple(bullet.pos) == pytest.approx(
            (320 + aim[0] * 9, 250 + aim[1] * 9), abs=0.01
        )
    assert "shoot" in ctx.sounds


@pytest.mark.parametrize("aim", [(1.0, 0.0), (0.0, -1.0), (-1.0, 0.0), (0.0, 1.0)])
def test_triple_shot_fans_around_aim(aim) -> None:
    ctx = Ctx()
    player = ctx.player
    player.pos.update(300, 240)
    player.aim = pygame.Vector2(aim)
    player.triple_t = 1.0
    player.fire(ctx)
    assert len(ctx.bullets) == 3

    base = pygame.Vector2(aim)
    angles = []
    for bullet in ctx.bullets:
        speed = bullet.vel.length()
        assert speed == pytest.approx(S.BULLET_SPEED, abs=0.01)
        cos_value = max(-1.0, min(1.0, bullet.vel.normalize().dot(base)))
        angles.append(math.degrees(math.acos(cos_value)))
    angles.sort()
    assert angles[0] == pytest.approx(0.0, abs=1e-4)
    assert angles[1] == pytest.approx(11.0, abs=1e-4)
    assert angles[2] == pytest.approx(11.0, abs=1e-4)


def test_aim_update_normalises_fallback_and_limits_smooth_tilt() -> None:
    ctx = Ctx()
    player = ctx.player
    player.pos.update(320, 250)
    limit = math.radians(S.PLAYER_AIM_TILT_DEG)
    assert 20.0 <= S.PLAYER_AIM_TILT_DEG <= 25.0
    assert tuple(player.aim) == pytest.approx((0.0, -1.0))
    assert player.nose_tilt == pytest.approx(0.0)

    # A single frame moves the nose towards the target without snapping.
    player.update(1 / 60, _keys(), ctx, aim=pygame.Vector2(1, 0))
    assert tuple(player.aim) == pytest.approx((1.0, 0.0))
    assert 0.0 < player.nose_tilt < limit

    # Repeated frames converge to the clamped limit, never past it.
    for _ in range(120):
        player.update(1 / 60, _keys(), ctx, aim=pygame.Vector2(3, 4))
    assert tuple(player.aim) == pytest.approx((0.6, 0.8))
    assert player.nose_tilt == pytest.approx(limit, abs=0.002)
    assert abs(player.nose_tilt) <= limit + 1e-9

    # Cursor under the ship (no horizontal component) means zero tilt.
    for _ in range(180):
        player.update(1 / 60, _keys(), ctx, aim=pygame.Vector2(0, 1))
    assert tuple(player.aim) == pytest.approx((0.0, 1.0))
    assert player.nose_tilt == pytest.approx(0.0, abs=0.002)
    assert abs(player.nose_tilt) <= limit

    # Left aim turns towards the negative limit smoothly as well.
    player.update(1 / 60, _keys(), ctx, aim=pygame.Vector2(-1, 0))
    assert -limit < player.nose_tilt < 0.0
    for _ in range(180):
        player.update(1 / 60, _keys(), ctx, aim=pygame.Vector2(-1, 0))
    assert player.nose_tilt == pytest.approx(-limit, abs=0.002)

    # No aim / zero aim falls back straight up.
    player.update(1 / 60, _keys(), ctx, aim=None)
    assert tuple(player.aim) == pytest.approx((0.0, -1.0))
    assert abs(player.nose_tilt) < limit
    player.update(1 / 60, _keys(), ctx, aim=pygame.Vector2(0, 0))
    assert tuple(player.aim) == pytest.approx((0.0, -1.0))
    for _ in range(180):
        player.update(1 / 60, _keys(), ctx, aim=None)
    assert player.nose_tilt == pytest.approx(0.0, abs=0.002)


def test_art_ship_tilt_cache_and_hit_render() -> None:
    neutral = pygame.image.tobytes(art.ship(0), "RGBA")
    tilted = art.ship(0, 22)
    assert pygame.image.tobytes(tilted, "RGBA") != neutral
    assert art.ship(0, 22) is tilted  # cached by quantised tilt
    surf = pygame.Surface((120, 120))
    surf.fill((0, 0, 0))
    before = pygame.image.tobytes(surf, "RGB")
    art.draw_ship_hit(surf, (60, 50), 0, 0.0, 22)
    assert pygame.image.tobytes(surf, "RGB") != before


def test_crosshair_procedural_draw() -> None:
    surf = pygame.Surface((80, 80))
    surf.fill((0, 0, 0))
    before = pygame.image.tobytes(surf, "RGB")
    art.draw_crosshair(surf, 40, 40, 1.2, S.CYAN)
    after = pygame.image.tobytes(surf, "RGB")
    assert after != before
    changed = sum(1 for a, b in zip(before, after) if a != b)
    assert changed > 0


def test_diagonal_bullet_tail_orientation(app) -> None:
    bullets = [
        Bullet(40, 40, 500, -500),
        Bullet(40, 40, -500, 500),
        Bullet(40, 40, 500, 0),
        Bullet(40, 40, 0, -500),
    ]
    surfaces = []
    for bullet in bullets:
        surf = pygame.Surface((80, 80))
        surf.fill((0, 0, 0))
        before = pygame.image.tobytes(surf, "RGB")
        bullet.draw(surf)
        after = pygame.image.tobytes(surf, "RGB")
        assert after != before
        surfaces.append(after)
    # Horizontal and vertical shots must not share the old vertical tail.
    assert surfaces[2] != surfaces[3]
    assert surfaces[0] != surfaces[3]


def test_play_scene_aim_uses_window_to_canvas_and_clamps(app, monkeypatch) -> None:
    scene = PlayScene(app, LEVEL_BY_INDEX[1])
    app.scene = scene
    scene.state = "play"
    scene.paused = False
    scene.player.pos.update(320, 260)
    app.window = pygame.Surface((800, 600))
    app.present()

    calls = []
    original = app.window_to_canvas

    def spy(pos):
        calls.append(pos)
        return original(pos)

    monkeypatch.setattr(app, "window_to_canvas", spy)
    monkeypatch.setattr(pygame.mouse, "get_focused", lambda: True)

    wx, wy = app.canvas_to_window((600, 260))
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (int(round(wx)), int(round(wy))))
    assert tuple(scene.aim_target()) == pytest.approx((600, 260), abs=1.0)
    aim = scene.aim_vector()
    assert tuple(aim) == pytest.approx((1.0, 0.0), abs=0.02)
    assert calls  # window_to_canvas is the single conversion path

    # A cursor beyond the right letterbox clamps to the canvas edge.
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (1000, int(round(wy))))
    target = scene.aim_target()
    assert target is not None
    assert target.x == pytest.approx(float(S.WIDTH), abs=0.01)
    assert target.y == pytest.approx(260, abs=1.0)
    assert tuple(scene.aim_vector()) == pytest.approx((1.0, 0.0), abs=0.02)

    # The dead zone around the ship falls back straight up.
    monkeypatch.setattr(app, "mouse_canvas", lambda clamp=False: (322.0, 258.0))
    assert tuple(scene.aim_vector()) == pytest.approx((0.0, -1.0))

    # mouse_canvas is asked for clamped canvas coordinates.
    seen = []

    def fake_mouse_canvas(clamp=False):
        seen.append(clamp)
        return (560.0, 200.0)

    monkeypatch.setattr(app, "mouse_canvas", fake_mouse_canvas)
    assert scene.aim_target() == pygame.Vector2(560.0, 200.0)
    assert seen and all(seen)

    # Lost focus / mouse unavailable -> fallback straight up.
    monkeypatch.setattr(app, "mouse_canvas", lambda clamp=False: None)
    assert scene.aim_target() is None
    assert tuple(scene.aim_vector()) == pytest.approx((0.0, -1.0))


@pytest.mark.parametrize(
    "state,paused",
    [
        ("title", False),
        ("play", True),
        ("boss_intro", False),
        ("arena_enter", False),
        ("boss_warning", False),
        ("dying", False),
        ("boss_dying", False),
        ("cleared", False),
        ("done", False),
    ],
)
def test_aim_disabled_outside_active_play(app, monkeypatch, state, paused) -> None:
    scene = PlayScene(app, LEVEL_BY_INDEX[1])
    scene.state = state
    scene.paused = paused
    monkeypatch.setattr(app, "mouse_canvas", lambda clamp=False: (500.0, 100.0))
    assert scene.aim_target() is None
    assert tuple(scene.aim_vector()) == pytest.approx((0.0, -1.0))


def test_play_scene_update_wires_mouse_aim(app, monkeypatch) -> None:
    scene = PlayScene(app, LEVEL_BY_INDEX[1])
    app.scene = scene
    scene.state = "play"
    scene.paused = False
    scene.player.pos.update(320, 260)
    monkeypatch.setattr(app, "mouse_canvas", lambda clamp=False: (600.0, 260.0))
    scene.update(1 / 60)
    assert tuple(scene.player.aim) == pytest.approx((1.0, 0.0), abs=0.02)
    assert scene.player.nose_tilt > 0.0


def test_lmb_fires_only_in_active_play(app, monkeypatch) -> None:
    scene = PlayScene(app, LEVEL_BY_INDEX[1])
    monkeypatch.setattr(pygame.mouse, "get_pressed", lambda: (True, False, False))
    scene.state = "play"
    scene.paused = False
    assert scene.build_keys()["fire"] is True
    scene.paused = True
    assert scene.build_keys()["fire"] is False
    scene.paused = False
    for state in ("title", "boss_intro", "arena_enter", "boss_warning", "dying", "boss_dying", "cleared", "done"):
        scene.state = state
        assert scene.build_keys()["fire"] is False, state

    # Keyboard fire still works during active play.
    monkeypatch.setattr(pygame.mouse, "get_pressed", lambda: (False, False, False))
    scene.state = "play"
    app.held = {pygame.K_SPACE}
    assert scene.build_keys()["fire"] is True
    app.held = set()

    # Mouse errors are treated as "not pressed".
    def broken():
        raise pygame.error("no mouse")

    monkeypatch.setattr(pygame.mouse, "get_pressed", broken)
    assert scene.build_keys()["fire"] is False


@pytest.mark.parametrize(
    "state,paused,expected",
    [
        ("play", False, True),
        ("play", True, False),
        ("title", False, False),
        ("boss_intro", False, False),
        ("arena_enter", False, False),
        ("boss_warning", False, False),
        ("dying", False, False),
        ("boss_dying", False, False),
        ("cleared", False, False),
        ("done", False, False),
    ],
)
def test_crosshair_only_drawn_in_active_play(app, monkeypatch, state, paused, expected) -> None:
    scene = PlayScene(app, LEVEL_BY_INDEX[1])
    app.scene = scene
    scene.t = 1.0
    monkeypatch.setattr(app, "mouse_canvas", lambda clamp=False: (520.0, 140.0))
    drawn = []
    monkeypatch.setattr(
        scenes.art,
        "draw_crosshair",
        lambda surf, x, y, t, color: drawn.append((x, y, color)),
    )
    scene.state = state
    scene.paused = paused
    scene.draw(app.canvas)
    assert bool(drawn) is expected
    if expected:
        assert drawn[0][:2] == (520.0, 140.0)


def test_cursor_visibility_follows_scene_state_and_exit(app, monkeypatch) -> None:
    calls = []

    def fake_set_visible(visible):
        calls.append(bool(visible))

    monkeypatch.setattr(pygame.mouse, "set_visible", fake_set_visible)
    scene = PlayScene(app, LEVEL_BY_INDEX[1])
    app.scene = scene

    for state in ("title", "boss_intro", "arena_enter", "boss_warning", "dying", "boss_dying", "cleared", "done"):
        scene.state = state
        scene.paused = False
        assert scene.wants_cursor_hidden() is False
        scene._sync_cursor()
        assert calls[-1] is True
    scene.state = "play"
    scene.paused = True
    assert scene.wants_cursor_hidden() is False
    scene.paused = False
    assert scene.wants_cursor_hidden() is True
    scene._sync_cursor()
    assert calls[-1] is False

    # Pausing restores the cursor; resuming hides it again.
    scene.state = "play"
    scene.paused = False
    scene._sync_cursor()
    assert calls[-1] is False
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert scene.paused is True
    assert calls[-1] is True
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert scene.paused is False
    assert calls[-1] is False

    # Leaving the scene to the menu always restores the cursor.
    scene.on_exit()
    assert calls[-1] is True
    scene._sync_cursor()
    assert calls[-1] is False
    app.quit_to_menu()
    assert isinstance(app.scene, scenes.TitleScene)
    assert calls[-1] is True
    assert app._cursor_visible is True


def test_set_cursor_visible_handles_pygame_errors(app, monkeypatch) -> None:
    def broken(visible):
        raise pygame.error("cursor unavailable")

    monkeypatch.setattr(pygame.mouse, "set_visible", broken)
    app.set_cursor_visible(False)
    assert app._cursor_visible is False
    app.set_cursor_visible(True)
    assert app._cursor_visible is True
