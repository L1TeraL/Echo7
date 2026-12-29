"""Visual pilot: composition, restrained landmarks and clear station states."""
from __future__ import annotations

import pygame

from game import arena_art, art, scenes, settings as S, station, station_art


def _luma(pixel):
    r, g, b = pixel[:3]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def test_title_shaft_is_bright_but_outside_the_title_and_menu(app):
    title = scenes.TitleScene(app)
    target = pygame.Surface((S.WIDTH, S.HEIGHT))
    title.draw_frame(target, (0, 0))
    assert title.BEACON_X < S.WIDTH // 2 - 112  # central 224px menu
    assert _luma(target.get_at((title.BEACON_X, 120))) > 120
    assert _luma(target.get_at((S.WIDTH // 2, 120))) < 70


def test_watch_landmarks_have_distinct_acts_clear_central_playfield_and_cache():
    surfaces = [art.build_watch_landmarks(watch) for watch in (1, 5, 9)]
    assert surfaces[0] is art.build_watch_landmarks(1)
    assert len({pygame.image.tobytes(s, "RGBA") for s in surfaces}) == 3
    for surface in surfaces:
        assert surface.get_size() == (S.WIDTH, S.HEIGHT)
        assert surface.get_at((10, 220)).a > 0
        for x in range(120, S.WIDTH - 120, 20):
            for y in range(0, S.HEIGHT, 20):
                assert surface.get_at((x, y)).a == 0


def test_arena_landmark_does_not_spoil_the_dark_combat_budget():
    for seed in (100 + 4 * 17, 100 + 9 * 17, 100 + 12 * 17, 400 + 15 * 19):
        sky = arena_art.build_arena_backdrop(seed)
        pixels = [sky.get_at((x, y)) for y in range(0, S.HEIGHT, 6)
                  for x in range(0, S.WIDTH, 6)]
        assert sum(map(_luma, pixels)) / len(pixels) < 15
        assert _luma(sky.get_at((10, 240))) < 50  # clipped far body, not a threat
    assert pygame.image.tobytes(arena_art.build_arena_backdrop(168), "RGB") != \
        pygame.image.tobytes(arena_art.build_arena_backdrop(304), "RGB")


def test_station_first_shift_has_distinct_materials_and_keeps_native_geometry():
    geom = station.geometry_for(1)
    old_materials = station_art.build_map(geom.rooms, geom.doors, 1, story_day=4)
    first_shift = station_art.build_map(geom.rooms, geom.doors, 1)
    assert first_shift.get_size() == old_materials.get_size() == (station.WORLD_W, station.WORLD_H)
    assert pygame.image.tobytes(first_shift, "RGB") != pygame.image.tobytes(old_materials, "RGB")
    assert len({station_art._LAST_LIGHT_DAY_ONE[k][0] for k in geom.rooms}) == 4


def test_clean_solar_panel_adds_green_completion_shape_not_just_hue():
    incomplete = pygame.Surface((150, 100), pygame.SRCALPHA)
    completed = incomplete.copy()
    station_art.draw_solar_panel(incomplete, 75, 50, 0.5, 0.0)
    station_art.draw_solar_panel(completed, 75, 50, 1.0, 0.0)
    def green_pixels(surf):
        return sum(surf.get_at((x, y))[:3] == S.HUD_GREEN
                   for y in range(surf.get_height()) for x in range(surf.get_width()))
    assert green_pixels(incomplete) == 0
    assert green_pixels(completed) >= 8
