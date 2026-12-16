from __future__ import annotations

import pygame
import pytest

from game import app as app_mod
from game import art
from game import settings as S
from game.scenes import PlayScene
from game.waves import LEVEL_BY_INDEX


def test_offscreen_buffers_have_no_alpha_channel(app) -> None:
    """Regression: on macOS a plain Surface got a zeroed alpha channel.

    Blitting such a buffer to the window made the whole game transparent
    (black screen with working music/SFX).  All opaque buffers must use an
    explicit 32-bit depth without SRCALPHA, i.e. they must have no alpha mask.
    """
    assert app.canvas.get_masks()[3] == 0
    sky = art.build_sky()
    assert sky.get_masks()[3] == 0
    scene = PlayScene(app, LEVEL_BY_INDEX[1])
    assert scene.world.get_masks()[3] == 0


def test_ship_banking_engine_and_shield_effects_render() -> None:
    neutral = pygame.image.tobytes(art.ship(0), "RGBA")
    assert pygame.image.tobytes(art.ship(-1), "RGBA") != neutral
    assert pygame.image.tobytes(art.ship(1), "RGBA") != neutral

    surf = pygame.Surface((96, 96))
    surf.fill((0, 0, 0))
    before = pygame.image.tobytes(surf, "RGB")
    art.draw_engine(surf, 48, 40, 0.4, 1.0)
    art.draw_ship_hit(surf, (48, 34), 0, 0.0)
    art.draw_shield(surf, (48, 34), 0.4, 2)
    after = pygame.image.tobytes(surf, "RGB")
    assert after != before


def test_engine_jets_lean_with_the_ship_and_default_is_unchanged() -> None:
    neutral = pygame.Surface((120, 120))
    neutral.fill((0, 0, 0))
    explicit = pygame.Surface((120, 120))
    explicit.fill((0, 0, 0))
    art.draw_engine(neutral, 60, 40, 0.4, 1.0)
    art.draw_engine(explicit, 60, 40, 0.4, 1.0, 0.0)
    assert pygame.image.tobytes(neutral, "RGB") == pygame.image.tobytes(explicit, "RGB")

    def mean_x(tilt: float) -> float:
        surf = pygame.Surface((160, 160))
        surf.fill((0, 0, 0))
        art.draw_engine(surf, 80, 60, 0.4, 1.0, tilt)
        xs = [
            x for y in range(160) for x in range(160)
            if sum(surf.get_at((x, y))[:3]) > 90
        ]
        return sum(xs) / len(xs)

    # Positive tilt leans the nose right, so the exhaust swings left.
    assert mean_x(20.0) < 80.0 < mean_x(-20.0)
    leaning = pygame.Surface((120, 120))
    leaning.fill((0, 0, 0))
    art.draw_engine(leaning, 60, 40, 0.4, 1.0, 20.0)
    assert pygame.image.tobytes(leaning, "RGB") != pygame.image.tobytes(neutral, "RGB")


def test_player_passes_nose_tilt_and_rotated_engine_anchor(monkeypatch) -> None:
    import math

    from game.entities import Player

    player = Player()
    player.pos.update(100, 200)
    player.t = 0.5
    player.nose_tilt = math.radians(20.0)
    captured = {}

    def fake_engine(surf, x, y, t, thrust=1.0, tilt_deg=0.0):
        captured.update(x=x, y=y, thrust=thrust, tilt=tilt_deg)

    monkeypatch.setattr(art, "draw_engine", fake_engine)
    world = pygame.Surface((S.WIDTH, S.HEIGHT))
    player.draw(world)
    assert captured["tilt"] == pytest.approx(20.0)
    assert captured["x"] == pytest.approx(100 - math.sin(math.radians(20.0)) * 14)
    assert captured["y"] == pytest.approx(200 + math.cos(math.radians(20.0)) * 14)


def test_meteors_render_without_a_black_ink_outline() -> None:
    from game.entities import Meteor

    for size in ("small", "medium", "large"):
        for variant in range(art._METEOR_VARIANTS):
            spr = art.meteor_sprite(size, variant, 0)
            ink = sum(
                1
                for y in range(spr.get_height())
                for x in range(spr.get_width())
                if spr.get_at((x, y)).a > 0 and spr.get_at((x, y))[:3] == S.INK
            )
            assert ink == 0, (size, variant)
    surf = pygame.Surface((120, 120))
    surf.fill(S.DEEP)
    meteor = Meteor(60, "large")
    meteor.pos.update(60, 60)
    meteor.draw(surf)
    assert all(
        surf.get_at((x, y))[:3] != S.INK
        for y in range(120) for x in range(120)
    )


def test_orbital_station_and_colony_background_sprites_build() -> None:
    relay = art.build_orbital_station(S.CYAN)
    assert relay.get_size()[0] > 80
    screen = pygame.Surface((200, 80))
    screen.fill(S.VOID)
    before = pygame.image.tobytes(screen, "RGB")
    art.draw_orbital_station(screen, relay, 20, 10, 1.2, S.AMBER)
    assert pygame.image.tobytes(screen, "RGB") != before
    colony = art.build_colony()
    assert colony.get_width() == S.WIDTH


@pytest.mark.parametrize(
    "desktop,expected",
    [
        ((1920, 1080), (1728, 972)),
        ((2560, 1440), (2304, 1296)),
        ((3440, 1440), (2304, 1296)),
        ((1366, 768), (1228, 691)),
    ],
)
def test_compute_initial_window_size_matches_desktop_ratio(desktop, expected) -> None:
    w, h = app_mod.compute_initial_window_size(*desktop)
    assert (w, h) == expected
    assert w / h == pytest.approx(S.WIDTH / S.HEIGHT, rel=0.01)
    assert w <= int(desktop[0] * 0.95) and h <= desktop[1]
    assert w >= S.WIDTH and h >= S.HEIGHT


def test_compute_initial_window_size_small_desktop_still_fits() -> None:
    w, h = app_mod.compute_initial_window_size(800, 600)
    assert w <= 800 and h <= 600
    assert w >= S.WIDTH and h >= S.HEIGHT
    assert w / h == pytest.approx(S.WIDTH / S.HEIGHT, rel=0.01)
    # Tiny or invalid desktops fall back to a sane minimum.
    assert app_mod.compute_initial_window_size(100, 80) == (S.WIDTH, S.HEIGHT)
    assert app_mod.compute_initial_window_size(0, 0) == (
        S.WIDTH * S.DEFAULT_SCALE, S.HEIGHT * S.DEFAULT_SCALE,
    )


def test_explicit_scale_window_and_canvas_sizes(app) -> None:
    assert app.window.get_size() == (S.WIDTH, S.HEIGHT)
    assert app.canvas.get_size() == (S.WIDTH, S.HEIGHT)
    assert app._windowed_size == (S.WIDTH, S.HEIGHT)
    assert S.WIDTH == 640 and S.HEIGHT == 360


def test_explicit_scale_two_uses_double_window(tmp_path, monkeypatch) -> None:
    from conftest import SilentAudio

    monkeypatch.setattr(app_mod, "Audio", SilentAudio)
    application = app_mod.App(
        scale=2,
        headless=True,
        save_path=str(tmp_path / "save.json"),
    )
    try:
        assert application._windowed_size == (S.WIDTH * 2, S.HEIGHT * 2)
        assert application.window.get_size() == (1280, 720)
        assert application.canvas.get_size() == (640, 360)
        assert application.view_rect.size == (1280, 720)
    finally:
        pygame.quit()


def test_headless_auto_window_falls_back_to_default_scale(tmp_path, monkeypatch) -> None:
    from conftest import SilentAudio

    monkeypatch.setattr(app_mod, "Audio", SilentAudio)
    application = app_mod.App(
        scale=None,
        headless=True,
        save_path=str(tmp_path / "save.json"),
    )
    try:
        fallback = (S.WIDTH * S.DEFAULT_SCALE, S.HEIGHT * S.DEFAULT_SCALE)
        assert application._windowed_size == fallback
        assert application.window.get_size() == fallback
        assert application.view_rect.size == fallback
    finally:
        pygame.quit()


def test_present_letterbox_mapping_and_round_trip(app) -> None:
    app.window = pygame.Surface((800, 600))
    app.present()
    rect = app.view_rect
    assert rect.width <= 800 and rect.height <= 600
    assert rect.center == (400, 300)
    assert app.view_scale == pytest.approx(min(800 / S.WIDTH, 600 / S.HEIGHT))

    # Centre of the window maps to the centre of the canvas.
    cx, cy = app.window_to_canvas((rect.x + rect.width / 2, rect.y + rect.height / 2))
    assert cx == pytest.approx(S.WIDTH / 2, abs=0.01)
    assert cy == pytest.approx(S.HEIGHT / 2, abs=0.01)
    # View-rect corners map to canvas corners.
    tl = app.window_to_canvas((rect.left, rect.top))
    br = app.window_to_canvas((rect.right, rect.bottom))
    assert tl == pytest.approx((0.0, 0.0), abs=0.01)
    assert br == pytest.approx((float(S.WIDTH), float(S.HEIGHT)), abs=0.01)
    # Round-trip at an arbitrary point.
    wx, wy = app.canvas_to_window((123.5, 77.25))
    back = app.window_to_canvas((wx, wy))
    assert back == pytest.approx((123.5, 77.25), abs=0.001)

    # A 16:9 window fills completely without letterboxing.
    app.window = pygame.Surface((1280, 720))
    app.present()
    assert app.view_rect == pygame.Rect(0, 0, 1280, 720)
    assert app.view_scale == pytest.approx(2.0)


def test_mouse_canvas_focus_clamp_and_fallback(app, monkeypatch) -> None:
    app.window = pygame.Surface((1280, 720))
    app.present()
    monkeypatch.setattr(pygame.mouse, "get_focused", lambda: True)
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (640, 360))
    pos = app.mouse_canvas()
    assert pos == pytest.approx((S.WIDTH / 2, S.HEIGHT / 2), abs=0.01)
    monkeypatch.setattr(pygame.mouse, "get_pos", lambda: (-50, 9999))
    raw = app.mouse_canvas(clamp=False)
    assert raw[0] < 0 and raw[1] > S.HEIGHT
    clamped = app.mouse_canvas(clamp=True)
    assert clamped == (0.0, float(S.HEIGHT))
    monkeypatch.setattr(pygame.mouse, "get_focused", lambda: False)
    assert app.mouse_canvas() is None


def test_maneuver_tuning_matches_the_scaled_playfield() -> None:
    assert (S.WIDTH, S.HEIGHT) == (640, 360)
    assert S.WORLD_SCALE == pytest.approx(5 / 3)
    assert S.PLAYER_SPEED == 333.0
    assert S.PLAYER_FOCUS_SPEED == 173.0
    assert S.PLAYER_DASH_SPEED == 1167.0
    assert S.BULLET_SPEED == 717.0
    assert S.GROUND_Y == 337
    assert S.PLAYER_MIN_Y == 187
    assert S.PLAYER_MAX_Y == 327
    assert S.PLAYER_MIN_X == 13
    assert S.PLAYER_MAX_X == S.WIDTH - 13 == 627
    assert S.PLAYER_AIM_TILT_DEG == 22.0
    # Balance timings and limits stay unchanged.
    assert S.FIRE_COOLDOWN == 0.155
    assert S.FIRE_COOLDOWN_RAPID == 0.085
    assert S.PLAYER_DASH_TIME == 0.13
    assert S.PLAYER_DASH_COOLDOWN == 1.05
    assert S.COMBO_WINDOW == 2.6
    assert S.RAPID_TIME == 12.0
    assert S.TRIPLE_TIME == 16.0
    assert S.PLAYER_INVULN_ON_HIT == 1.15
    assert S.PLAYER_INVULN_ON_DASH == 0.30
    assert S.MAX_ENEMY_BULLETS == 18
    from game.entities import Player

    player = Player()
    assert player.pos == pygame.Vector2(S.WIDTH / 2, 297)


def test_toggle_fullscreen_restores_windowed_size(app) -> None:
    resized = pygame.event.Event(pygame.VIDEORESIZE, w=900, h=506)
    app.handle_event(resized)
    assert app.window.get_size() == (900, 506)
    app.toggle_fullscreen()
    assert app.fullscreen is True
    app.toggle_fullscreen()
    assert app.fullscreen is False
    assert app.window.get_size() == (900, 506)
    assert app._windowed_size == (900, 506)
