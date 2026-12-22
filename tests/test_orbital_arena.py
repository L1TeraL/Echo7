"""FR-1..FR-6 tests: orbital arena, camera, bosses and the Herder mini-boss."""
from __future__ import annotations

import builtins
import hashlib
import math

import pygame
import pytest

from game import arena as A
from game import arena_art as AA
from game import art, save as save_mod, scenes, settings as S, story
from game.entities import (
    Bullet,
    Harvester,
    Herder,
    Meteor,
    Pickup,
    Player,
    RayHazard,
    Shepherd,
)
from game.scenes import PlayScene
from game.waves import LEVEL_BY_INDEX, Spawner


def _raw(surf: pygame.Surface) -> bytes:
    return pygame.image.tobytes(surf, "RGB")


def _scene(app, watch: int = 9) -> PlayScene:
    scene = PlayScene(app, LEVEL_BY_INDEX[watch])
    app.scene = scene
    return scene


def _enter(app, kind: str, watch: int | None = None) -> PlayScene:
    watch = watch if watch is not None else {"harvester": 9, "shepherd": 12, "herder": 4}[kind]
    scene = _scene(app, watch)
    scene.debug_enter_arena(kind)
    scene.boss_warn = 0.0
    scene.arena.grace = 0.0
    return scene


def _run(scene: PlayScene, seconds: float, dt: float = 1.0 / 60.0) -> None:
    for _ in range(max(1, int(round(seconds / dt)))):
        scene.update(dt)


def _fire_ahead(scene: PlayScene) -> list[Bullet]:
    before = len(scene.bullets)
    scene.player.fire(scene)
    return scene.bullets[before:]


# ---------------------------------------------------------------------------
# FR-1: arena constants and camera
# ---------------------------------------------------------------------------

def test_arena_constants_match_spec() -> None:
    assert A.ARENA_W == 1920 and A.ARENA_H == 1080
    assert A.ARENA_BOUNDS == pygame.Rect(32, 32, 1856, 1016)
    assert tuple(A.ARENA_ANCHOR) == (960, 540)
    assert tuple(A.PLAYER_SPAWN) == (960, 880)
    assert A.SHEPHERD_BOUNDS == pygame.Rect(410, 260, 1100, 560)
    assert A.ARENA_BOUNDS.contains(A.SHEPHERD_BOUNDS)
    assert A.SHEPHERD_BOUNDS.width < A.ARENA_W * 0.60
    assert A.SHEPHERD_BOUNDS.height < A.ARENA_H * 0.55
    assert A.ARENA_ZOOM_MIN == pytest.approx(0.66)
    assert A.ARENA_ZOOM_BASE == pytest.approx(0.80)
    assert A.ARENA_ZOOM_MAX == pytest.approx(0.86)
    assert A.MAX_ARENA_ENEMY_BULLETS == 36
    assert A.MAX_ARENA_ADDS == 8
    assert A.MAX_ARENA_ROCKS == 6
    assert A.MAX_ARENA_RAYS == 2


def test_camera_world_screen_roundtrip_and_view_rect_inside_arena() -> None:
    cam = A.ArenaCamera(center=A.ARENA_ANCHOR, zoom=A.ARENA_ZOOM_BASE)
    for zoom in (0.72, 0.80, 0.86):
        cam.snap(center=(640, 360), zoom=zoom)
        for point in ((0, 0), (640, 360), (1280, 720), (123.5, 456.25)):
            screen = cam.world_to_screen(point)
            world = cam.screen_to_world(screen)
            assert world.x == pytest.approx(point[0], abs=0.75)
            assert world.y == pytest.approx(point[1], abs=0.75)
        rect = cam.view_rect()
        assert rect.left >= 0 and rect.top >= 0
        assert rect.right <= A.ARENA_W and rect.bottom <= A.ARENA_H
        assert cam.screen_to_world_bounds() == rect


def test_camera_follows_ship_with_lead_in_fight_and_weighted_midpoint_in_transition() -> None:
    cam = A.ArenaCamera(center=A.ARENA_ANCHOR, zoom=A.ARENA_ZOOM_BASE)
    cam.snap(center=(640, 360), zoom=A.ARENA_ZOOM_BASE, bounds=A.ARENA_BOUNDS)
    player = pygame.Vector2(640, 570)
    vel = pygame.Vector2(1000.0, -1000.0)
    boss = pygame.Vector2(640, 360)
    before = cam.zoom
    cam.update(0.0, player, vel, boss, A.ARENA_BOUNDS, mode="fight")
    assert cam.zoom == before  # dt=0 does nothing
    for _ in range(300):
        cam.update(1 / 60, player, vel, boss, A.ARENA_BOUNDS, mode="fight")
    assert A.ARENA_ZOOM_MIN <= cam.zoom <= A.ARENA_ZOOM_BASE
    expected = player + vel.normalize() * S.ARENA_LEAD_MAX
    # Boss-fight mode tracks the ship itself with a capped velocity lead,
    # instead of staying tethered to a midpoint with the boss.
    assert cam.center.x == pytest.approx(expected.x, abs=12.0)
    assert cam.center.y == pytest.approx(expected.y, abs=12.0)
    assert (cam.center - boss).length() > 50.0

    # Transition/dying compositions still frame the boss and the ship together.
    tcam = A.ArenaCamera(center=(640, 360), zoom=A.ARENA_ZOOM_BASE)
    tcam.snap(center=(640, 360), zoom=A.ARENA_ZOOM_BASE, bounds=A.ARENA_BOUNDS)
    for _ in range(300):
        tcam.update(1 / 60, player, vel, boss, A.ARENA_BOUNDS, mode="transition")
    weighted = (
        boss * S.ARENA_CENTER_WEIGHT_BOSS
        + player * S.ARENA_CENTER_WEIGHT_PLAYER
        + vel.normalize() * S.ARENA_LEAD_MAX
    )
    assert tcam.center.x == pytest.approx(weighted.x, abs=12.0)
    assert tcam.center.y == pytest.approx(weighted.y, abs=12.0)


def test_camera_zoom_is_smooth_and_clamped_in_every_mode() -> None:
    cam = A.ArenaCamera(center=(640, 360), zoom=A.ARENA_ZOOM_BASE)
    cam.snap(center=(640, 360), zoom=A.ARENA_ZOOM_BASE)
    prev = cam.zoom
    near = pygame.Vector2(640, 500)
    boss = pygame.Vector2(640, 360)
    for _ in range(200):
        cam.update(1 / 60, near, pygame.Vector2(), boss, A.ARENA_BOUNDS, "fight")
        assert abs(cam.zoom - prev) <= 0.0081
        assert A.ARENA_ZOOM_MIN <= cam.zoom <= A.ARENA_ZOOM_BASE
        prev = cam.zoom

    far = pygame.Vector2(180, 180)
    for _ in range(240):
        cam.update(1 / 60, far, pygame.Vector2(), boss, A.ARENA_BOUNDS, "fight")
        assert A.ARENA_ZOOM_MIN - 1e-9 <= cam.zoom <= A.ARENA_ZOOM_BASE + 1e-9
        prev2 = cam.zoom
    assert cam.zoom <= 0.79

    cam.start_transition(player_pos=(320, 297), bounds=A.ARENA_BOUNDS)
    assert cam.zoom == pytest.approx(1.0)
    prev = cam.zoom
    for _ in range(180):
        cam.update(1 / 60, near, pygame.Vector2(), boss, A.ARENA_BOUNDS, "transition")
        assert cam.zoom <= prev + 1e-9
        assert prev - cam.zoom <= 0.021
        prev = cam.zoom
    assert cam.zoom <= 0.805

    cam.snap(center=(640, 360), zoom=A.ARENA_ZOOM_BASE)
    for _ in range(240):
        cam.update(1 / 60, near, pygame.Vector2(), boss, A.ARENA_BOUNDS, "dying")
    assert cam.zoom == pytest.approx(A.ARENA_ZOOM_MAX, abs=0.01)


def test_camera_keeps_view_inside_bounds_and_ship_hud_safe_at_grid_positions() -> None:
    cam = A.ArenaCamera(center=A.ARENA_ANCHOR, zoom=A.ARENA_ZOOM_BASE)
    cam.snap(center=A.ARENA_ANCHOR, zoom=A.ARENA_ZOOM_BASE, bounds=A.ARENA_BOUNDS)
    # Corners of the most restrictive (minimum-zoom) HUD-safe movement box are
    # reachable at every fight zoom.
    pb = cam.player_bounds(A.ARENA_ZOOM_MIN)
    xs = (pb.left, 640, 960, 1280, pb.right)
    ys = (pb.top, 360, 540, 720, pb.bottom)
    positions = [(px, py) for px in xs for py in ys]
    for px, py in positions:
        for _ in range(240):
            cam.update(1 / 60, (px, py), pygame.Vector2(), A.ARENA_ANCHOR,
                       A.ARENA_BOUNDS, "fight")
        rect = cam.view_rect()
        assert A.ARENA_BOUNDS.contains(rect)
        assert A.ARENA_ZOOM_MIN <= cam.zoom <= A.ARENA_ZOOM_BASE
        p_screen = cam.world_to_screen((px, py))
        hull = pygame.Rect(
            p_screen.x - A.PLAYER_SHIP_HALF * cam.zoom,
            p_screen.y - A.PLAYER_SHIP_HALF * cam.zoom,
            A.PLAYER_SHIP_HALF * 2 * cam.zoom,
            A.PLAYER_SHIP_HALF * 2 * cam.zoom,
        )
        assert hull.left >= A.HUD_SAFE_SIDE - 1.5, (px, py, hull, cam.zoom)
        assert hull.right <= S.WIDTH - A.HUD_SAFE_SIDE + 1.5, (px, py, hull, cam.zoom)
        assert hull.top >= A.HUD_SAFE_TOP - 1.5, (px, py, hull, cam.zoom)
        assert hull.bottom <= S.HEIGHT - A.HUD_SAFE_BOTTOM + 1.5, (px, py, hull, cam.zoom)


def test_camera_update_is_dt_independent() -> None:
    a = A.ArenaCamera(center=(500, 420), zoom=0.82)
    b = A.ArenaCamera(center=(500, 420), zoom=0.82)
    player = pygame.Vector2(900, 200)
    vel = pygame.Vector2(120, -80)
    boss = pygame.Vector2(640, 360)
    a.update(1 / 30, player, vel, boss, A.ARENA_BOUNDS, "fight")
    for _ in range(2):
        b.update(1 / 60, player, vel, boss, A.ARENA_BOUNDS, "fight")
    assert a.center.x == pytest.approx(b.center.x, abs=1e-4)
    assert a.center.y == pytest.approx(b.center.y, abs=1e-4)
    assert a.zoom == pytest.approx(b.zoom, abs=1e-5)


# ---------------------------------------------------------------------------
# FR-3: deep-space arena background
# ---------------------------------------------------------------------------

def test_arena_backdrop_is_cached_deterministic_and_visually_distinct(app) -> None:
    AA.build_arena_backdrop.cache_clear()
    assert AA.build_arena_backdrop.cache_info().maxsize is not None
    first = AA.build_arena_backdrop(17)
    second = AA.build_arena_backdrop(17)
    assert first is second
    assert first.get_size() == (S.WIDTH, S.HEIGHT)
    assert AA.build_arena_backdrop.cache_info().hits >= 1
    other = AA.build_arena_backdrop(33)
    assert _raw(first) != _raw(other)

    sky = art.build_sky(S.NEBULA_A, seed=49, watch=True)
    assert _raw(first) != _raw(sky)
    raw = _raw(first)
    lumas = []
    for y in range(0, S.HEIGHT, 4):
        for x in range(0, S.WIDTH, 4):
            i = (y * S.WIDTH + x) * 3
            lumas.append(0.2126 * raw[i] + 0.7152 * raw[i + 1] + 0.0722 * raw[i + 2])
    assert sum(lumas) / len(lumas) < 15.0


def test_arena_star_layers_parallax_and_no_file_reads(monkeypatch) -> None:
    layers = AA.build_star_layers(17)
    assert len(layers) == 4
    factors = [factor for factor, _ in layers]
    assert factors == sorted(factors) and len(set(factors)) == 4
    total = sum(len(stars) for _, stars in layers)
    assert 180 <= total <= 320

    cam_a = A.ArenaCamera(center=(420, 360), zoom=0.8)
    cam_b = A.ArenaCamera(center=(900, 360), zoom=0.8)
    surf_a = pygame.Surface((S.WIDTH, S.HEIGHT))
    surf_b = pygame.Surface((S.WIDTH, S.HEIGHT))
    AA.draw_arena_background(surf_a, cam_a, 0.0, 17)
    AA.draw_arena_background(surf_b, cam_b, 0.0, 17)
    assert _raw(surf_a) != _raw(surf_b)
    AA.draw_arena_background(surf_a, cam_a, 0.0, 17)
    surf_a2 = pygame.Surface((S.WIDTH, S.HEIGHT))
    AA.draw_arena_background(surf_a2, cam_a, 0.0, 17)
    assert _raw(surf_a) == _raw(surf_a2)

    # Drawing/generating the backdrop must not read files.
    real_open = builtins.open

    def guarded(*args, **kwargs):
        raise AssertionError(f"arena backdrop touched a file: {args[0]}")

    monkeypatch.setattr(builtins, "open", guarded)
    try:
        AA.build_arena_backdrop.cache_clear()
        AA.build_star_layers.cache_clear()
        AA.build_arena_backdrop(5)
        AA.build_star_layers(5)
        tmp = pygame.Surface((S.WIDTH, S.HEIGHT))
        AA.draw_arena_background(tmp, cam_a, 0.5, 5)
        AA.draw_warp_overlay(tmp, 0.5, 0.5)
    finally:
        monkeypatch.setattr(builtins, "open", real_open)


# ---------------------------------------------------------------------------
# FR-3: boss_intro -> arena_enter -> play
# ---------------------------------------------------------------------------

def test_boss_intro_does_not_draw_boss_in_vertical_world_and_blocks_damage(app) -> None:
    scene = _scene(app, 9)
    scene.state = "play"
    scene.spawn_boss("harvester")
    assert scene.state == "boss_intro"
    assert scene.arena.active is False
    called = []
    scene.boss.draw = lambda surf: called.append(True)
    scene.draw(app.canvas)
    assert not called
    hp = scene.boss.hp
    scene.boss.damage(999, scene)
    assert scene.boss.alive and scene.boss.hp == hp


def test_arena_transition_clears_vertical_leftovers_and_locks_input(app, monkeypatch) -> None:
    scene = _scene(app, 9)
    scene.state = "play"
    # Leftovers from the vertical phase.
    scene.bullets.append(Bullet(100, 100, 0, 100))
    scene.meteors.append(Meteor(100, "small"))
    scene.enemies.append(__import__("game.entities", fromlist=["Seeker"]).Seeker(120))
    scene.hazards.append(scenes.BeamHazard(200, warn=0.0, active=2.0))
    scene.pickups.append(Pickup(120, 120, "repair"))
    scene.colony_hull = 71
    before_score = scene.score
    before_sparks = scene.sparks
    before_shards = scene.shards
    scene.spawn_boss("harvester")
    scene.finish_boss_intro()
    assert scene.state == "arena_enter"
    assert scene.arena.active is True
    assert scene.player.arena is True
    assert scene.arena.transition_duration == pytest.approx(A.ARENA_ENTER_TIME)
    assert not scene.bullets and not scene.meteors and not scene.enemies
    assert not scene.hazards and not scene.pickups
    assert scene.score == before_score and scene.sparks == before_sparks
    assert scene.shards == before_shards
    assert scene.colony_hull == 71
    assert scene.boss.entering is True
    hp = scene.boss.hp
    scene.boss.damage(999, scene)
    assert scene.boss.hp == hp

    # Input and pause are ignored during the transition.
    app.held = {pygame.K_SPACE, pygame.K_RIGHT, pygame.K_d}
    monkeypatch.setattr(app, "mouse_canvas", lambda clamp=False: (600.0, 200.0))
    scene.bullets.append(Bullet(640, 300, 0, 0))
    start_pos = scene.player.pos.copy()
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert scene.paused is False
    scene.update(1 / 60)
    assert scene.state == "arena_enter"
    assert len(scene.bullets) <= 1
    assert scene.player.pos != start_pos or scene.arena.progress > 0.0
    app.held = set()


def test_arena_transition_timeline_zoom_and_finish_state(app) -> None:
    scene = _scene(app, 9)
    scene.state = "play"
    scene.spawn_boss("harvester")
    scene.finish_boss_intro()
    assert scene.camera.zoom == pytest.approx(1.0)
    prev_zoom = scene.camera.zoom
    seen_play_at = None
    steps = int(round(A.ARENA_ENTER_TIME / (1 / 60))) + 30
    for i in range(steps):
        scene.update(1 / 60)
        if scene.state == "arena_enter":
            assert scene.camera.zoom <= prev_zoom + 1e-9
            assert prev_zoom - scene.camera.zoom <= 0.021
            prev_zoom = scene.camera.zoom
        elif scene.state == "play" and seen_play_at is None:
            seen_play_at = (i + 1) / 60
            break
    assert seen_play_at is not None
    assert seen_play_at == pytest.approx(A.ARENA_ENTER_TIME, abs=0.1)
    assert scene.arena.active is True
    assert scene.boss.entering is False
    assert tuple(scene.player.pos) == pytest.approx(A.PLAYER_SPAWN, abs=0.01)
    assert scene.boss.pos.x == pytest.approx(A.ARENA_ANCHOR[0], abs=0.5)
    assert scene.boss.pos.y == pytest.approx(A.ARENA_ANCHOR[1], abs=0.5)
    assert scene.boss_warn == pytest.approx(A.ARENA_GRACE, abs=0.05)
    assert scene.arena.grace == pytest.approx(A.ARENA_GRACE, abs=0.05)
    assert scene.camera.zoom == pytest.approx(A.ARENA_ZOOM_BASE, abs=0.02)
    assert scene.wants_cursor_hidden() is True


def test_herder_transition_is_shorter_and_debug_helper_is_clean(app) -> None:
    scene = _scene(app, 4)
    scene.state = "play"
    scene.spawn_boss("herder")
    assert scene.state == "boss_intro"
    assert scene.boss_intro_lines == story.BOSS_INTROS["herder"]
    scene.finish_boss_intro()
    assert scene.arena.transition_duration == pytest.approx(A.ARENA_ENTER_TIME_HERDER)
    assert scene.arena.active and scene.state == "arena_enter"
    _run(scene, A.ARENA_ENTER_TIME_HERDER + 0.15)
    assert scene.state == "play"

    clean = _scene(app, 4)
    assert clean.arena.active is False
    assert clean.arena.zoom if hasattr(clean.arena, "zoom") else True
    clean.debug_enter_arena("herder")
    assert clean.state == "play" and clean.arena.active
    assert clean.boss.kind == "herder" and clean.boss.entering is False


def test_boss_does_not_attack_during_grace_but_is_vulnerable(app) -> None:
    scene = _scene(app, 9)
    scene.state = "play"
    scene.spawn_boss("harvester")
    scene.finish_boss_intro()
    for _ in range(180):
        scene.update(1 / 60)
        if scene.state == "play":
            break
    assert scene.state == "play" and scene.boss_warn > 0
    _run(scene, 0.5)
    assert not any(not b.friendly for b in scene.bullets)
    assert not scene.meteors
    hp = scene.boss.hp
    scene.boss.damage(1, scene)
    assert scene.boss.hp == hp - 1


# ---------------------------------------------------------------------------
# FR-2: arena flight, aim, weapons, pickups
# ---------------------------------------------------------------------------

def test_player_arena_flight_clamps_all_directions_and_dash_fallback(app) -> None:
    scene = _enter(app, "harvester")
    player = scene.player
    player.pos.update(640, 500)
    keys = {"left": False, "right": False, "up": False, "down": False,
            "fire": False, "focus": False, "dash": False}
    # Diagonal movement is normalised and stays inside the arena margins.
    player.update(1 / 30, {**keys, "left": True, "up": True}, scene, pygame.Vector2(0, -1))
    assert player.pos.x < 640 and player.pos.y < 500
    assert player.vel.length() <= S.PLAYER_SPEED + 1
    for _ in range(240):
        player.update(1 / 60, {**keys, "left": True, "down": True}, scene, pygame.Vector2(0, -1))
    b = scene.arena_camera.player_bounds()
    assert player.pos.x == pytest.approx(b.left, abs=0.01)
    assert player.pos.y == pytest.approx(b.bottom, abs=0.01)
    # Focus slows movement.
    player.pos.update(640, 500)
    player.vel.update(0, 0)
    player.update(1 / 10, {**keys, "right": True, "focus": True}, scene, pygame.Vector2(1, 0))
    assert 0 < player.vel.x <= S.PLAYER_FOCUS_SPEED + 1
    # Dash with no directional input goes along the current aim vector.
    player.pos.update(640, 500)
    player.dash_cd = 0.0
    player.dash_t = 0.0
    player.update(1 / 60, {**keys, "dash": True}, scene, pygame.Vector2(1, 0))
    assert player.dash_t > 0
    assert player.dash_dir.x > 0.9 and abs(player.dash_dir.y) < 0.1

    # Vertical mode still clamps to the old corridor.
    vertical = Player()
    ctx = type("Ctx", (), {"fx": scene.fx, "sfx": lambda *a, **k: None})()
    vertical.update(1 / 30, {**keys, "down": True}, ctx, pygame.Vector2(0, -1))
    assert S.PLAYER_MIN_Y <= vertical.pos.y <= S.PLAYER_MAX_Y
    assert S.PLAYER_MIN_X <= vertical.pos.x <= S.PLAYER_MAX_X


def test_arena_aim_uses_camera_world_coordinates_and_fallback(app, monkeypatch) -> None:
    scene = _enter(app, "harvester")
    boss = scene.boss
    scene.player.pos.update(500, 600)
    cam = scene.camera
    cam.snap(center=(520, 430), zoom=0.78, bounds=A.ARENA_BOUNDS)
    screen = cam.world_to_screen((820, 280))
    monkeypatch.setattr(app, "mouse_canvas", lambda clamp=False: (screen.x, screen.y))
    target = scene.aim_target()
    assert target is not None
    assert target.x == pytest.approx(820.0, abs=1.0)
    assert target.y == pytest.approx(280.0, abs=1.0)
    aim = scene.aim_vector()
    expected = pygame.Vector2(820 - 500, 280 - 600).normalize()
    assert aim.x == pytest.approx(expected.x, abs=0.01)
    assert aim.y == pytest.approx(expected.y, abs=0.01)

    # Unavailable cursor falls back towards the living boss.
    monkeypatch.setattr(app, "mouse_canvas", lambda clamp=False: None)
    boss.pos.update(700, 300)
    aim = scene.aim_vector()
    expected_boss = (boss.pos - scene.player.pos).normalize()
    assert aim.x == pytest.approx(expected_boss.x, abs=0.01)
    assert aim.y == pytest.approx(expected_boss.y, abs=0.01)
    # Dead-zone near the ship uses the same fallback.
    near = cam.world_to_screen(scene.player.pos + pygame.Vector2(2, 0))
    monkeypatch.setattr(app, "mouse_canvas", lambda clamp=False: (near.x, near.y))
    aim = scene.aim_vector()
    assert aim.x == pytest.approx(expected_boss.x, abs=0.01)
    assert aim.y == pytest.approx(expected_boss.y, abs=0.01)
    # Without a boss the last non-zero direction is kept.
    scene.boss = None
    last = pygame.Vector2(-0.6, 0.8)
    scene.player.last_aim = last.copy()
    monkeypatch.setattr(app, "mouse_canvas", lambda clamp=False: None)
    assert tuple(scene.aim_vector()) == pytest.approx(tuple(last), abs=0.01)


def test_arena_ship_rotates_and_aimed_sprites_are_cached(app) -> None:
    scene = _enter(app, "harvester")
    player = scene.player
    player.pos.update(600, 550)
    keys = {"left": False, "right": False, "up": False, "down": False,
            "fire": False, "focus": False, "dash": False}
    for _ in range(60):
        player.update(1 / 60, keys, scene, pygame.Vector2(1, 0))
    assert player.ship_angle == pytest.approx(90.0, abs=2.0)
    art.ship_aimed.cache_clear()
    a = art.ship_aimed(90)
    b = art.ship_aimed(90)
    assert a is b
    assert art.ship_aimed.cache_info().hits >= 1
    assert a.get_size() != art.ship_aimed(0).get_size() or a is not art.ship_aimed(0)
    # Vertical mode keeps its +-22 degree nose limit.
    vertical = Player()
    assert abs(vertical.nose_tilt) <= math.radians(S.PLAYER_AIM_TILT_DEG) + 1e-9


@pytest.mark.parametrize("weapon", ["impulse", "fan", "lancet", "plasma"])
def test_all_weapons_fire_at_arbitrary_angles_in_arena(app, monkeypatch, weapon) -> None:
    app.progress["owned_weapons"] = ["impulse", "fan", "lancet", "plasma"]
    scene = _enter(app, "harvester")
    scene.player.pos.update(500, 500)
    scene.player.weapon = weapon
    scene.player.fire_t = 0.0
    scene.player.triple_t = 0.0
    aim_dir = pygame.Vector2(1.0, 1.0).normalize()
    monkeypatch.setattr(app, "mouse_canvas", lambda clamp=False: tuple(
        scene.camera.world_to_screen(scene.player.pos + aim_dir * 80)
    ))
    scene.player.aim = scene.aim_vector()
    fired = _fire_ahead(scene)
    assert fired
    for bullet in fired:
        assert bullet.friendly
        assert bullet.vel.length() > 0
        assert bullet.vel.normalize().dot(aim_dir) > 0.75
        if weapon == "fan":
            assert len(fired) == 3
        if weapon == "plasma":
            assert bullet.kind == "plasma"
    # A bullet can travel below the old 360 px screen and live in the arena.
    scene.bullets.clear()
    probe = Bullet(500, 330, 0, 120)
    scene.bullets = [probe]
    scene.update_bullets(0.5)
    assert probe.alive and probe.pos.y > S.HEIGHT


def test_bullet_and_plasma_bounds_respect_arena_and_vertical_modes(app) -> None:
    old = Bullet(100, 200, 0, 0)
    old.update(1.0)
    assert old.alive
    # Default vertical bounds: leaving old screen kills plasma without explosion.
    plasma_old = Bullet(-0.5, 200, 0, 0, kind="plasma", damage=2)
    plasma_old.update(0.1)
    assert not plasma_old.alive and not plasma_old.expired

    scene = _enter(app, "harvester")
    scene.bullets.clear()
    scene.fx.rings.clear()
    far = Bullet(1000, 600, 0, 0)
    far.update(0.1, A.ARENA_BOUNDS)
    assert far.alive  # outside old 640x360 but inside the arena
    out = Bullet(ARENA_LEFT := A.ARENA_BOUNDS.left - 20, 200, 0, 0)
    out.update(0.1, A.ARENA_BOUNDS)
    assert not out.alive
    plasma = Bullet(A.ARENA_BOUNDS.left - 5, 200, -100, 0, kind="plasma",
                    damage=2, life=2.0, splash_radius=36)
    scene.bullets = [plasma]
    scene.update_bullets(1 / 60)
    assert not plasma.alive and not plasma.expired
    assert not scene.fx.rings


def test_pickups_float_in_arena_and_still_fall_vertically(app, monkeypatch) -> None:
    scene = _enter(app, "harvester")
    scene.player.pos.update(1100, 200)
    scene.pickups.clear()
    p = Pickup(200, 200, "shield")
    p.vel.update(0, 0)
    scene.pickups = [p]
    for _ in range(30):
        scene.update_pickups(1 / 60)
    assert p.alive
    assert p.pos.y == pytest.approx(200.0, abs=6.0)
    # Magnet works in 2D.
    scene.player.pos.update(p.pos.x + 40, p.pos.y + 20)
    before = pygame.Vector2(p.pos)
    scene.update_pickups(0.2)
    assert (p.pos - before).length() > 0.5
    # Out of bounds disappears; lifetime caps at 14 s.
    p.pos.update(A.ARENA_BOUNDS.right + 60, 300)
    scene.update_pickups(1 / 60)
    assert not p.alive
    p2 = Pickup(640, 500, "repair")
    p2.vel.update(0, 0)
    scene.player.pos.update(100, 100)
    scene.pickups = [p2]
    _run(scene, 0.2)
    # Vertical mode still falls down.
    vertical = _scene(app, 1)
    vp = Pickup(200, 100, "repair")
    vertical.pickups = [vp]
    vp.update(0.5, vertical)
    assert vp.pos.y > 100


def test_spawn_arena_limits_and_rock_behaviour(app) -> None:
    scene = _enter(app, "harvester")
    scene.meteors.clear()
    scene.enemies.clear()
    scene.hazards.clear()
    scene.bullets.clear()
    rocks = []
    for i in range(8):
        r = scene.spawn_arena_rock(300 + i * 20, 300, 10, 0, "small")
        if r is not None:
            rocks.append(r)
    assert len(rocks) == A.MAX_ARENA_ROCKS
    assert scene.spawn_arena_rock(300, 300, 0, 0, "small") is None
    for i in range(A.MAX_ARENA_ADDS):
        assert scene.spawn_arena_add("seeker" if i % 2 == 0 else "ram", 300 + i * 10, 400)
        assert scene.enemies[-1].elite is None
    assert scene.spawn_arena_add("seeker", 300, 400) is None
    for i in range(4):
        ray = scene.spawn_ray(640, 360, i * 0.4)
        if i < A.MAX_ARENA_RAYS:
            assert ray is not None
        else:
            assert ray is None
    assert scene.hazards and len(scene.hazards) <= A.MAX_ARENA_RAYS
    # Arena rocks never split into children and never hurt the colony.
    colony = scene.colony_hull
    rock = rocks[0]
    rock.pos.update(A.ARENA_BOUNDS.left - 60, 200)
    rock.update(1 / 60, scene)
    assert not rock.alive
    assert scene.colony_hull == colony
    big = Meteor(640, "medium", speed=0, drift=0, arena=True)
    big.pos.update(640, 360)
    scene.meteors = [big]
    before = len(scene.meteors)
    scene.kill_meteor(big)
    assert len(scene.meteors) == before
    assert scene.colony_hull == colony


def test_arena_enemy_bullet_cap_and_rock_contact(app) -> None:
    scene = _enter(app, "harvester")
    scene.bullets.clear()
    scene.player.pos.update(1200, 650)
    for _ in range(60):
        scene.enemy_bullet(200, 200, 10, 0, damage=8)
    hostile = [b for b in scene.bullets if not b.friendly]
    assert len(hostile) == A.MAX_ARENA_ENEMY_BULLETS
    # Bullets spawned too close to the player are skipped.
    scene.bullets.clear()
    scene.enemy_bullet(scene.player.pos.x, scene.player.pos.y, 0, 0)
    assert not scene.bullets
    # An arena rock deals 12 on contact and disappears without hit rewards.
    scene.bullets.clear()
    scene.meteors.clear()
    scene.player.pos.update(640, 500)
    scene.player.invuln = 0.0
    scene.player.shield = 0
    hull = scene.player.hull
    rock = scene.spawn_arena_rock(640, 500, 0, 0, "small")
    scene.collide()
    assert scene.player.hull == hull - 12
    assert not rock.alive


# ---------------------------------------------------------------------------
# FR-4: Harvester / Shepherd / phases / rays / rewards
# ---------------------------------------------------------------------------

def test_boss_stats_tables_match_spec() -> None:
    assert (Harvester.max_hp, Harvester.radius, Harvester.contact_damage) == (143, 32, 26)
    assert (Shepherd.max_hp, Shepherd.radius, Shepherd.contact_damage) == (403, 36, 30)
    assert (Herder.max_hp, Herder.radius, Herder.contact_damage) == (104, 24, 20)
    assert Herder.name == "ЗАГОНЩИК"
    assert S.BOSS_REWARDS["harvester"] == {"score": 1600, "sparks": 60, "shards": 3, "bonus": 300}
    assert S.BOSS_REWARDS["shepherd"] == {"score": 5000, "sparks": 100, "shards": 3, "bonus": 300}
    assert S.BOSS_REWARDS["herder"] == {"score": 900, "sparks": 40, "shards": 1, "bonus": 150}
    assert "herder" not in story.BOSS_OUTROS


def test_harvester_phase_transition_clears_and_drops_once(app) -> None:
    scene = _enter(app, "harvester")
    boss = scene.boss
    boss.guard_70_used = True
    boss.guard_35_used = True
    scene.bullets = [Bullet(100, 100, 0, 0, friendly=False, damage=8),
                     Bullet(120, 100, 0, 0, friendly=True)]
    scene.hazards = [RayHazard(640, 360, 0, warn=0.9, active=0.3)]
    scene.pickups.clear()
    boss.hp = 55  # <= 50% of 110, still alive
    scene.update(1 / 60)
    assert boss.phase == 2
    assert boss.invuln_t > 0.5 and boss.phase_shift_t > 0.5
    assert not any(not b.friendly for b in scene.bullets)
    assert not scene.hazards
    assert [p.kind for p in scene.pickups] == ["repair"]
    assert any("ЯДРО ОТКРЫТО" in line[0] for line in [(scene.radio_line or ("", ""))])
    hp = boss.hp
    boss.damage(20, scene)
    assert boss.hp == hp  # invulnerable during phase shift
    _run(scene, 0.9)
    assert boss.invuln_t == 0.0
    boss.damage(20, scene)
    assert boss.hp == hp - 20
    # No duplicate phase drop.
    _run(scene, 0.2)
    assert sum(1 for p in scene.pickups if p.kind == "repair") == 1


def test_phase_does_not_trigger_on_death(app) -> None:
    scene = _enter(app, "shepherd")
    boss = scene.boss
    scene.pickups.clear()
    boss.hp = int(boss.max_hp * 0.7)
    boss.damage(9999, scene)
    assert not boss.alive
    assert scene.state == "boss_dying"
    assert not scene.pickups
    assert boss.phase == 1


def test_shepherd_three_phases_thresholds_and_drops(app) -> None:
    scene = _enter(app, "shepherd")
    boss = scene.boss
    scene.pickups.clear()
    boss.hp = int(boss.max_hp * 0.66)  # phase 2 threshold (<= 66%)
    scene.update(1 / 60)
    assert boss.phase == 2
    assert [p.kind for p in scene.pickups] == ["repair"]
    assert boss.invuln_t > 0.5
    _run(scene, 0.9)
    scene.pickups.clear()
    boss.hp = int(boss.max_hp * 0.33)  # phase 3
    scene.update(1 / 60)
    assert boss.phase == 3
    assert [p.kind for p in scene.pickups] == ["triple"]
    assert boss.invuln_t > 0.5
    _run(scene, 0.9)
    assert boss.phase == 3


def test_ray_hazard_telegraph_damage_once_and_tracking(app) -> None:
    scene = _enter(app, "shepherd")
    player = scene.player
    player.pos.update(640, 560)
    player.invuln = 0.0
    player.shield = 0
    hull = player.hull
    ray = RayHazard(640, 360, -math.pi / 2, length=400, width=16,
                    warn=0.5, active=0.3, damage=14, tracking=True)
    scene.hazards = [ray]
    # Warning phase: no damage even if the player stands in the line.
    ray.update(0.2, scene)
    assert not ray.is_active
    assert player.hull == hull
    # Tracking slowly pulls the angle towards the player.
    ray.angle = math.pi  # pointing left while player is below
    ray.update(0.1, scene)
    assert ray.angle != math.pi
    # Active phase hits once, then cannot hit again during the same activation.
    ray.angle = math.pi / 2
    ray.t = 0.5
    ray.update(0.01, scene)
    assert player.hull == hull - 14
    ray.damage_dealt = True
    ray.update(0.01, scene)
    assert player.hull == hull - 14
    # Invulnerable/dashing player avoids damage.
    scene.player.hull = 100
    scene.player.invuln = 0.0
    scene.player.dash_t = 0.1
    ray2 = RayHazard(640, 360, math.pi / 2, length=400, width=16,
                     warn=0.0, active=0.3, damage=14)
    ray2.t = 0.01
    ray2.update(0.01, scene)
    assert scene.player.hull == 100
    # Draw both phases without errors.
    surf = pygame.Surface((640, 360))
    ray2.draw(surf)
    ray3 = RayHazard(640, 360, 0, warn=0.5, active=0.3)
    ray3.draw(surf)


def test_shepherd_ray_lance_and_rings_and_spiral_respect_limits(app) -> None:
    scene = _enter(app, "shepherd")
    boss = scene.boss
    scene.bullets.clear()
    scene.hazards.clear()
    boss.phase = 2
    boss.pos.update(640, 360)
    scene.player.pos.update(640, 620)
    boss._execute_attack(scene, "ray_lance")
    rays = [h for h in scene.hazards if isinstance(h, RayHazard)]
    assert len(rays) == 1
    assert rays[0].warn == pytest.approx(0.9)
    assert rays[0].active == pytest.approx(0.3)
    assert rays[0].width == pytest.approx(19.2)
    assert rays[0].damage == 14
    scene.hazards.clear()
    boss.phase = 3
    boss._execute_attack(scene, "ray_lance")
    assert len([h for h in scene.hazards if isinstance(h, RayHazard)]) == 2

    for phase, expected in ((1, 10), (2, 12), (3, 14)):
        scene.bullets.clear()
        boss.phase = phase
        boss._execute_attack(scene, "ring")
        angles = sorted(
            math.atan2(b.vel.y, b.vel.x)
            for b in scene.bullets if not b.friendly
        )
        assert len(angles) == expected
        gaps = [
            (angles[(i + 1) % len(angles)] - angles[i]) % math.tau
            for i in range(len(angles))
        ]
        assert max(gaps) > 0.45  # visible passable gaps

    # Bullet ceiling holds for every pattern, including the spiral channel.
    scene.bullets.clear()
    scene.enemies.clear()
    boss.phase = 3
    boss._execute_attack(scene, "spiral")
    for _ in range(60):
        boss._update_spiral(1 / 30, scene)
        assert sum(1 for b in scene.bullets if not b.friendly) <= A.MAX_ARENA_ENEMY_BULLETS
    assert scene.bullets
    # Summons never carry elite modifiers.
    scene.enemies.clear()
    scene.bullets.clear()
    boss.phase = 3
    boss._execute_attack(scene, "summon")
    assert 3 <= len(scene.enemies) <= A.MAX_ARENA_ADDS
    assert all(e.elite is None for e in scene.enemies)


def test_harvester_attacks_telegraphs_and_limits(app) -> None:
    scene = _enter(app, "harvester")
    boss = scene.boss
    boss.pos.update(640, 360)
    scene.player.pos.update(640, 650)
    scene.bullets.clear()
    scene.meteors.clear()
    scene.enemies.clear()
    for kind, limit in (("seed_fan", 6), ("aimed_fan", 36), ("ring", 36), ("summon", 4)):
        boss.phase = 1
        boss._execute_attack(scene, kind)
        if kind == "seed_fan":
            assert len(scene.meteors) <= limit
            assert all(m.arena and m.size == "small" for m in scene.meteors)
        elif kind == "summon":
            assert 2 <= len(scene.enemies) <= limit
            assert all(e.elite is None for e in scene.enemies)
        else:
            assert 0 < len([b for b in scene.bullets if not b.friendly]) <= limit
    # Telegraph durations stay in the 0.4..0.9 window and attacks trigger later.
    scene.bullets.clear()
    scene.meteors.clear()
    boss.attack_t = 0.0
    boss.telegraph_kind = None
    boss.telegraph_t = 0.0
    _run(scene, 0.05)
    assert boss.telegraph_kind is not None
    assert 0.35 <= boss.telegraph_t <= 0.9


def test_boss_rewards_are_paid_exactly_once_and_include_bonus(app) -> None:
    for kind, cls, base, sparks, shards in (
        ("harvester", Harvester, 1600, 60, 3),
        ("shepherd", Shepherd, 5000, 100, 3),
        ("herder", Herder, 900, 40, 1),
    ):
        scene = _scene(app, {"harvester": 9, "shepherd": 12, "herder": 4}[kind])
        scene.state = "play"
        boss = cls()
        boss.entering = False
        boss.pos.update(*A.ARENA_ANCHOR)
        scene.score = 0
        scene.sparks = 0
        scene.shards = 0
        scene.boss = boss
        scene.boss_defeated(boss)
        assert scene.score == base + S.BOSS_REWARDS[kind]["bonus"]
        assert scene.sparks == sparks
        assert scene.shards == shards
        assert scene.state == "boss_dying"
        scene.boss = boss
        scene.boss_defeated(boss)
        assert scene.score == base + S.BOSS_REWARDS[kind]["bonus"]
        assert scene.sparks == sparks
        assert scene.shards == shards


def test_arena_death_keeps_colony_frozen_and_ends_on_hull(app) -> None:
    scene = _enter(app, "harvester")
    scene.colony_hull = 71
    scene.player.hull = 1
    scene.player.shield = 0
    scene.player.invuln = 0.0
    scene.player.pos.update(*A.PLAYER_SPAWN)
    scene.player.hit(10)
    scene.update(1 / 60)
    assert scene.state == "dying"
    assert scene.finish_reason == "hull"
    snap = scene.snapshot()
    assert snap["colony"] == 71
    ended = []
    scene.app.game_over = lambda reason, stats: ended.append((reason, stats))
    _run(scene, 1.3)
    assert ended and ended[0][0] == "hull"
    assert ended[0][1]["colony"] == 71


# ---------------------------------------------------------------------------
# FR-5: Herder and flow
# ---------------------------------------------------------------------------

def test_herder_watch_schedule_phase_two_and_flow(app) -> None:
    level = LEVEL_BY_INDEX[4]
    assert level.duration == 40.0
    assert level.boss == "herder" and level.boss_at == 40.0
    spawner = Spawner(level)
    ctx = type("Ctx", (), {
        "enemies": [], "meteors": [], "bosses": [],
        "spawn_meteor": lambda self, *a, **k: None,
        "spawn_enemy": lambda self, *a, **k: None,
        "spawn_boss": lambda self, kind: self.bosses.append(kind),
        "radio": lambda self, *a, **k: None,
        "sfx": lambda self, *a, **k: None,
    })()
    spawner.update(level.boss_at - 0.05, ctx, boss_active=False)
    assert not ctx.bosses
    spawner.update(0.06, ctx, boss_active=False)
    assert ctx.bosses == ["herder"]
    assert "herder" in story.BOSS_INTROS and "herder" in story.BOSS_LINES
    assert story.PHASE_LINES["herder"][2]


def test_herder_phase_dash_summon_and_draw(app) -> None:
    scene = _enter(app, "herder")
    boss = scene.boss
    boss.pos.update(*A.ARENA_ANCHOR)
    scene.player.pos.update(640, 660)
    scene.pickups.clear()
    assert boss.dash_state == "idle"
    # Start a telegraphed dash and advance into the active dash.
    boss._start_dash_warn(scene, 0.75)
    assert boss.dash_state == "warn"
    start = boss.pos.copy()
    _run(scene, 1.0)
    assert boss.dash_state in ("dash", "recover")
    assert (boss.pos - start).length() > 40.0
    # Dash honours arena bounds.
    b = A.ARENA_BOUNDS
    assert b.left - 2 <= boss.pos.x <= b.right + 2
    assert b.top - 2 <= boss.pos.y <= b.bottom + 2
    # Phase 2 transition drops a repair pickup and triggers its summon.
    scene.pickups.clear()
    scene.enemies.clear()
    boss.hp = 40
    scene.update(1 / 60)
    assert boss.phase == 2
    assert boss.invuln_t > 0.5
    assert [p.kind for p in scene.pickups] == ["repair"]
    _run(scene, 0.85)
    assert scene.enemies and all(e.elite is None for e in scene.enemies)
    # Render all visual forms.
    surf = pygame.Surface((640, 360))
    scene.draw(surf)


def test_herder_rewards_and_no_outro_entry(app) -> None:
    assert "herder" not in story.BOSS_OUTROS
    scene = _enter(app, "herder")
    boss = scene.boss
    scene.score = 0
    scene.sparks = 0
    scene.shards = 0
    boss.damage(999, scene)
    assert scene.boss_cleared
    assert scene.score == 900 + 150
    assert scene.sparks == 40
    assert scene.shards == 1


# ---------------------------------------------------------------------------
# FR-6: pause, cursor, weapons, save compatibility, rendering
# ---------------------------------------------------------------------------

def test_arena_pause_freezes_camera_player_boss_and_background(app) -> None:
    scene = _enter(app, "harvester")
    _run(scene, 0.4)
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert scene.paused is True
    assert scene.wants_cursor_hidden() is False
    cam = scene.camera
    center = cam.center.copy()
    zoom = cam.zoom
    t_bg = scene.arena_time
    ppos = scene.player.pos.copy()
    bpos = scene.boss.pos.copy()
    bhp = scene.boss.hp
    _run(scene, 0.5)
    assert cam.center == center and cam.zoom == zoom
    assert scene.arena_time == t_bg
    assert scene.player.pos == ppos
    assert scene.boss.pos == bpos and scene.boss.hp == bhp
    scene.draw(app.canvas)
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert scene.paused is False
    assert scene.wants_cursor_hidden() is True


def test_arena_weapon_hotkeys_and_crosshair(app, monkeypatch) -> None:
    app.progress["owned_weapons"] = ["impulse", "fan"]
    scene = _enter(app, "harvester")
    scene.player.weapon = "impulse"
    scene.player.fire_t = 0.01
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_2))
    assert scene.player.weapon == "fan"
    assert scene.player.fire_t >= 0.10
    # arena_enter ignores weapon hotkeys.
    scene.state = "arena_enter"
    scene.player.weapon = "impulse"
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_2))
    assert scene.player.weapon == "impulse"

    scene.state = "play"
    drawn = []
    monkeypatch.setattr(scenes.art, "draw_crosshair",
                        lambda surf, x, y, t, color: drawn.append((x, y)))
    monkeypatch.setattr(app, "mouse_canvas", lambda clamp=False: (410.0, 190.0))
    scene.draw(app.canvas)
    assert drawn and drawn[0] == pytest.approx((410.0, 190.0))


def test_arena_states_render_without_errors_across_camera_positions(app) -> None:
    scene = _enter(app, "shepherd")
    scene.player.pos.update(640, 620)
    scene.boss.phase = 3
    scene.camera.snap(center=(200, 200), zoom=0.72, bounds=A.ARENA_BOUNDS)
    scene.draw(app.canvas)
    scene.camera.snap(center=(1080, 520), zoom=0.86, bounds=A.ARENA_BOUNDS)
    scene.draw(app.canvas)
    # Transition, paused, dying, boss_dying and cleared states.
    transition = _scene(app, 9)
    transition.state = "play"
    transition.spawn_boss("harvester")
    transition.finish_boss_intro()
    _run(transition, 0.6)
    transition.draw(app.canvas)
    transition.state = "cleared"
    transition.arena.mark_cleared()
    transition.draw(app.canvas)
    transition.state = "boss_dying"
    transition.finale_t = 1.0
    transition.draw(app.canvas)
    transition.state = "dying"
    transition.finish_reason = "hull"
    transition.draw(app.canvas)
    _scene(app, 1).draw(app.canvas)


def test_save_version_and_defaults_unchanged() -> None:
    assert save_mod.SAVE_VERSION == 5
    for new_key in ("arena", "arena_active", "boss_kind", "last_watch_summary"):
        assert new_key not in save_mod.DEFAULTS
    assert "herder" not in story.BOSS_OUTROS


# ---------------------------------------------------------------------------
# Boss-fight camera: ship following, soft edge stop, HUD-safe borders, aim
# ---------------------------------------------------------------------------

def test_fight_camera_follows_ship_across_interior_of_map(app) -> None:
    scene = _enter(app, "harvester")
    cam = scene.camera
    boss = pygame.Vector2(scene.boss.pos)
    for target in (
        pygame.Vector2(720, 320), pygame.Vector2(960, 420),
        pygame.Vector2(1280, 330), pygame.Vector2(760, 760),
        pygame.Vector2(1180, 780), pygame.Vector2(960, 560),
    ):
        for _ in range(150):
            cam.update(1 / 60, target, pygame.Vector2(), boss,
                       A.ARENA_BOUNDS, "fight")
        screen = cam.world_to_screen(target)
        # The boss sits far away at the anchor, yet the camera keeps the ship
        # close to the middle of the HUD-safe screen area instead of pinning
        # the view to a boss/player midpoint.
        assert 120 <= screen.x <= S.WIDTH - 120, (target, screen, cam.center)
        assert 70 <= screen.y <= S.HEIGHT - 70, (target, screen, cam.center)
        assert abs(screen.x - S.WIDTH * 0.5) <= 95
        assert abs(screen.y - S.HEIGHT * 0.5) <= 95
        assert A.ARENA_BOUNDS.contains(cam.view_rect())


def test_fight_camera_decelerates_smoothly_and_stops_at_map_bounds() -> None:
    cam = A.ArenaCamera(center=A.ARENA_ANCHOR, zoom=A.ARENA_ZOOM_BASE)
    cam.snap(center=A.ARENA_ANCHOR, zoom=A.ARENA_ZOOM_BASE, bounds=A.ARENA_BOUNDS)
    boss = pygame.Vector2(A.ARENA_ANCHOR)
    corner = cam.player_bounds(A.ARENA_ZOOM_MIN).bottomright
    target = pygame.Vector2(corner)
    steps: list[float] = []
    prev = cam.center.copy()
    for _ in range(260):
        cam.update(1 / 60, target, pygame.Vector2(), boss,
                   A.ARENA_BOUNDS, "fight")
        steps.append((cam.center - prev).length())
        prev = cam.center.copy()
        # The zoomed viewport never reveals anything outside the arena map.
        assert A.ARENA_BOUNDS.contains(cam.view_rect())
        # The smoothed centre never overshoots the clamped boundary target.
        bound = cam._clamp_point(cam.center, cam.zoom)
        assert cam.center.x == pytest.approx(bound.x, abs=1e-6)
        assert cam.center.y == pytest.approx(bound.y, abs=1e-6)
    # Exponential smoothing toward a pre-clamped target: each step is smaller
    # and the camera creeps to a stop on the wall instead of stopping hard.
    early = max(steps[:20])
    mid = max(steps[60:100])
    late = max(steps[-20:])
    assert late < mid < early
    assert steps[-1] < 0.01
    assert cam.view_rect().right == A.ARENA_BOUNDS.right
    assert cam.view_rect().bottom == A.ARENA_BOUNDS.bottom


def test_ship_stays_hud_safe_at_all_borders_with_camera_following(app) -> None:
    scene = _enter(app, "harvester")
    player = scene.player
    cam = scene.camera
    boss = pygame.Vector2(scene.boss.pos)
    cam.snap(center=A.ARENA_ANCHOR, zoom=A.ARENA_ZOOM_BASE,
             bounds=A.ARENA_BOUNDS)
    keys = {"left": False, "right": False, "up": False, "down": False,
            "fire": False, "focus": False, "dash": False}
    for direction in ("left", "right", "up", "down"):
        player.pos.update(*A.ARENA_ANCHOR)
        player.vel.update(0, 0)
        player.dash_t = 0.0
        dir_keys = {**keys, direction: True}
        prev = cam.center.copy()
        for _ in range(900):
            player.update(1 / 60, dir_keys, scene, pygame.Vector2(0, -1))
            cam.update(1 / 60, player.pos, player.vel, boss,
                       A.ARENA_BOUNDS, "fight")
            prev = cam.center.copy()
        # Camera stopped at the wall and the map still fills the viewport.
        assert (cam.center - prev).length() < 0.1
        rect = cam.view_rect()
        assert A.ARENA_BOUNDS.contains(rect)
        if direction == "left":
            assert rect.left == A.ARENA_BOUNDS.left
        elif direction == "right":
            assert rect.right == A.ARENA_BOUNDS.right
        elif direction == "up":
            assert rect.top == A.ARENA_BOUNDS.top
        else:
            assert rect.bottom == A.ARENA_BOUNDS.bottom
        # Hull (not just its centre point) stays clear of every HUD band.
        screen = cam.world_to_screen(player.pos)
        half = A.PLAYER_SHIP_HALF * cam.zoom
        assert screen.x - half >= A.HUD_SAFE_SIDE - 1.5, (direction, screen, cam.zoom)
        assert screen.x + half <= S.WIDTH - A.HUD_SAFE_SIDE + 1.5, (direction, screen, cam.zoom)
        assert screen.y - half >= A.HUD_SAFE_TOP - 1.5, (direction, screen, cam.zoom)
        assert screen.y + half <= S.HEIGHT - A.HUD_SAFE_BOTTOM + 1.5, (direction, screen, cam.zoom)


def test_aim_and_shooting_use_moving_camera_coordinates(app, monkeypatch) -> None:
    scene = _enter(app, "harvester")
    scene.boss.attack_t = 999.0
    player = scene.player
    cam = scene.camera
    for target in (pygame.Vector2(760, 320), pygame.Vector2(1150, 760)):
        for _ in range(40):
            cam.update(1 / 60, target, pygame.Vector2(), scene.boss.pos,
                       A.ARENA_BOUNDS, "fight")
        player.pos.update(target)
        cursor_world = pygame.Vector2(target.x + 80, target.y - 30)
        screen = cam.world_to_screen(cursor_world)
        monkeypatch.setattr(app, "mouse_canvas", lambda clamp=False, s=screen: (s.x, s.y))
        aim = scene.aim_target()
        assert aim is not None
        assert aim.x == pytest.approx(cursor_world.x, abs=1.0)
        assert aim.y == pytest.approx(cursor_world.y, abs=1.0)
        # Shooting direction matches the world-space aim, independent of the
        # screen-space offset caused by the moving camera.
        vec = scene.aim_vector()
        expected = (cursor_world - player.pos).normalize()
        assert vec.dot(expected) == pytest.approx(1.0, abs=1e-3)
        player.aim = vec.copy()
        scene.bullets.clear()
        player.fire(scene)
        shot = scene.bullets[-1]
        assert shot.vel.normalize().dot(expected) == pytest.approx(1.0, abs=1e-3)
