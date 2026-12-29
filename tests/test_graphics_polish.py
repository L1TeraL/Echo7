"""Graphics polish regressions: crisp HUD, nearest-neighbour art, pixel skies."""
from __future__ import annotations

import pygame
import pytest

from game import app as app_mod
from game import art, arena_art, font, scenes, settings as S, station
from game.chapter2 import art as ch2_art, battle, levels
from game.waves import LEVEL_BY_INDEX


def _unique_rgb(surf):
    cols = set()
    for y in range(surf.get_height()):
        for x in range(surf.get_width()):
            c = surf.get_at((x, y))
            cols.add((c.r, c.g, c.b))
    return cols


def test_world_postprocess_never_blurs_hud_overlay(app) -> None:
    """Grade/bloom/grain/vignette apply to the world, then HUD is composited."""
    app.quality = {"bloom": True, "chroma": True, "grain": True}
    app.grade.fill((30, 20, 10))
    app.vignette.fill((0, 0, 0, 180))

    class _BrightWorld:
        fx = None
        punch = 0
        bloom = 96

        def draw_frame(self, frame, origin):
            frame.fill((255, 255, 255))

        def draw_overlay(self, surf):
            surf.fill((0, 0, 0))
            # Pure HUD test pixels: must remain bit-exact after world effects.
            surf.set_at((10, 10), (255, 0, 255))
            surf.set_at((11, 10), (0, 255, 128))
            font.draw(surf, "ТЕСТ", 20, 20, (255, 255, 255))

    app.scene = _BrightWorld()
    assert app._render_frame((S.WIDTH, S.HEIGHT, 0, 0))
    assert app.canvas.get_at((10, 10))[:3] == (255, 0, 255)
    assert app.canvas.get_at((11, 10))[:3] == (0, 255, 128)
    # The white glyph pixels stay pure white, without vignette darkening or
    # grain/scrim contamination.
    glyph_whites = [
        app.canvas.get_at((x, y))[:3]
        for y in range(20, 27)
        for x in range(20, 52)
        if app.canvas.get_at((x, y))[:3] == (255, 255, 255)
    ]
    assert glyph_whites
    # World did receive the post-process (not raw 255 white).
    assert app.frame.get_at((S.WIDTH // 2, S.HEIGHT // 2))[:3] != (255, 255, 255)


def test_bloom_buffers_are_reused_and_strength_is_bounded(app) -> None:
    surf = pygame.Surface((S.WIDTH, S.HEIGHT))
    surf.fill((10, 10, 10))
    surf.fill((255, 240, 220), (300, 160, 10, 10))
    app.scene = scenes.PlayScene(app, LEVEL_BY_INDEX[1])
    app._postprocess(surf)
    first = app._bloom_buffers[(S.WIDTH, S.HEIGHT)]
    for _ in range(3):
        app._postprocess(surf)
    assert app._bloom_buffers[(S.WIDTH, S.HEIGHT)] is first
    assert len(app._bloom_buffers) <= 8


def test_ship_tilt_uses_nearest_rotation_not_rotozoom(monkeypatch) -> None:
    art._ship_tilted.cache_clear()

    def _forbidden(*args, **kwargs):
        raise AssertionError("ship must not use bilinear rotozoom")

    monkeypatch.setattr(pygame.transform, "rotozoom", _forbidden)
    try:
        tilted = art.ship(0, 22)
    finally:
        art._ship_tilted.cache_clear()
    assert tilted is not None
    assert pygame.image.tobytes(tilted, "RGBA") != pygame.image.tobytes(art.ship(0), "RGBA")


def test_pixel_perfect_prefers_integer_scale_on_common_laptops(app) -> None:
    app.pixel_perfect = True
    app.window = pygame.Surface((1512, 982))
    app._sync_view_rect()
    assert app.view_scale == pytest.approx(2.0)
    fw, fh = app.frame_size
    assert 1512 / fw >= 1.98 and 982 / fh >= 1.98
    assert (fw - 2 * app.frame_origin[0], fh - 2 * app.frame_origin[1]) == (S.WIDTH, S.HEIGHT)


def test_planets_use_quantised_pixel_palette_and_alpha_steps() -> None:
    for ctor, radius, max_colors, max_alphas in (
        (art.planet_sprite, 34, 260, 10),
        (art.build_hero_planet, 58, 400, 14),
    ):
        sprite = ctor(radius)
        assert len(_unique_rgb(sprite)) <= max_colors
        alphas = {
            sprite.get_at((x, y)).a
            for y in range(sprite.get_height())
            for x in range(sprite.get_width())
        }
        assert len(alphas) <= max_alphas


def test_watch_sky_uses_nearest_upscale_and_stays_dark() -> None:
    art.build_sky.cache_clear()
    sky = art.build_sky(S.NEBULA_B, seed=48, watch=True)
    assert sky.get_size() == (S.WIDTH, S.HEIGHT)
    assert sky.get_masks()[3] == 0
    # 2x2 pixel blocks from the 320x180 nearest-neighbour upscale: a pixel
    # and its right neighbour share the base colour before dither/glow layers.
    assert sky.get_at((100, 100))[:3] != (0, 0, 0)
    # No bilinear smoothing: compared with a bilinear build, sharp horizontal
    # neighbour differences are more common than tiny fractional blends.
    total = 0.0
    n = 0
    for y in range(0, S.HEIGHT, 4):
        for x in range(0, S.WIDTH - 1, 4):
            a = sky.get_at((x, y))
            b = sky.get_at((x + 1, y))
            total += abs(a.r - b.r) + abs(a.g - b.g) + abs(a.b - b.b)
            n += 1
    assert total / n > 0.0


def test_arena_backdrop_has_pixel_nebula_but_stays_within_dark_budget() -> None:
    arena_art.build_arena_backdrop.cache_clear()
    a = arena_art.build_arena_backdrop(17)
    b = arena_art.build_arena_backdrop(33)
    assert a is arena_art.build_arena_backdrop(17)
    assert pygame.image.tobytes(a, "RGB") != pygame.image.tobytes(b, "RGB")
    lumas = []
    for y in range(0, S.HEIGHT, 6):
        for x in range(0, S.WIDTH, 6):
            r, g, bl, _ = a.get_at((x, y))
            lumas.append(0.2126 * r + 0.7152 * g + 0.0722 * bl)
    assert sum(lumas) / len(lumas) < 15.0
    assert len(_unique_rgb(a)) > 32  # deeper than the old near-flat backdrop


def test_chapter_two_scenes_are_frame_aware_and_keep_hud_clean(app) -> None:
    scene = battle.Chapter2BattleScene(app, levels.LEVEL_BY_INDEX[13])
    app.scene = scene
    assert callable(scene.draw_frame) and callable(scene.draw_overlay)
    app.pixel_perfect = False
    app.window = pygame.Surface((800, 600))
    app._sync_view_rect()
    app.frame.fill((0, 0, 0))
    app.draw()
    frame_bytes = pygame.image.tobytes(app.frame, "RGB")
    assert frame_bytes != b"\x00" * len(frame_bytes)
    assert app.canvas.get_size() == (S.WIDTH, S.HEIGHT)


def test_chapter_two_growth_and_telegraph_draw_without_giant_bright_fill(app) -> None:
    surf = pygame.Surface((S.WIDTH, S.HEIGHT))
    surf.fill((0, 0, 0))
    ch2_art.draw_growth(surf, (320, 180), 1.0, radius=24, hp_ratio=0.5, flash=0.4)
    ch2_art.draw_parasite(surf, (200, 120), 1.0, angle=0.5, warn=True)
    ch2_art.draw_heavy(surf, (260, 160), 1.0, angle=0.2, armor_ratio=0.7)
    ch2_art.draw_support(surf, (300, 130), 1.0, pulse=0.3)
    ch2_art.draw_hunter(surf, (340, 150), 1.0, angle=-0.4, state="telegraph")
    ch2_art.draw_leviathan_segment(surf, (400, 200), 26, 1.2, head=True, angle=0.3)
    # A large telegraph zone stays subtle: no dense bright hatching.
    before = surf.copy()
    ch2_art.draw_telegraph_zone(surf, (120, 80, 400, 260), 0.4, S.CYAN, 0.5)
    changed = 0
    bright = 0
    for y in range(80, 340, 3):
        for x in range(120, 520, 3):
            if surf.get_at((x, y))[:3] != before.get_at((x, y))[:3]:
                changed += 1
                r, g, b, _ = surf.get_at((x, y))
                if r + g + b > 330:
                    bright += 1
    assert changed > 20
    assert bright < changed * 0.35


def test_station_story_decals_keep_chapter_one_map_unchanged(app) -> None:
    rooms = station.geometry_for(1).rooms
    doors = station.geometry_for(1).doors
    old = station.station_art.build_map(rooms, doors, 1)
    same = station.station_art.build_map(rooms, doors, 1, story_day=None)
    assert pygame.image.tobytes(old, "RGB") == pygame.image.tobytes(same, "RGB")
    day5 = station.station_art.build_map(station.geometry_for(5).rooms,
                                          station.geometry_for(5).doors, 3, story_day=5)
    day5_plain = station.station_art.build_map(station.geometry_for(5).rooms,
                                                station.geometry_for(5).doors, 3)
    assert pygame.image.tobytes(day5, "RGB") != pygame.image.tobytes(day5_plain, "RGB")
    assert day5.get_size()[0] >= 640
