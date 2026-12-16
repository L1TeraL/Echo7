"""Automated checks for the visual acceptance checklist (audit §8.2)."""
from __future__ import annotations

import statistics
import time

import pygame
import pytest

from game import art, scenes, settings as S, station, station_art
from game.waves import LEVEL_BY_INDEX
from tools import shots


def _channel(v: int) -> float:
    v = v / 255.0
    return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4


def contrast(a, b) -> float:
    la = 0.2126 * _channel(a[0]) + 0.7152 * _channel(a[1]) + 0.0722 * _channel(a[2])
    lb = 0.2126 * _channel(b[0]) + 0.7152 * _channel(b[1]) + 0.0722 * _channel(b[2])
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def test_hud_text_contrast_meets_seven_to_one() -> None:
    # Worst realistic HUD plate: VOID at alpha 214 over a fairly bright scene.
    plate = tuple(
        int(round(bg * (214 / 255) + scene_c * (41 / 255)))
        for bg, scene_c in zip(S.VOID, (60, 60, 90))
    )
    for color in (S.WHITE, S.HUD_MUTED, S.CYAN, S.AMBER, S.HUD_MAGENTA, S.HUD_RED, S.HUD_GREEN):
        assert contrast(color, plate) >= 7.0, color
    # The old muted colours were below the threshold; document why the HUD
    # uses dedicated bright text variants.
    assert contrast(S.STEEL_MID, plate) < 7.0


def test_postprocess_fits_budget(app) -> None:
    scene = scenes.PlayScene(app, LEVEL_BY_INDEX[8])
    shots.populate_play(scene, watch=8, aim_target=(556, 148))
    app.scene = scene
    for _ in range(5):
        scene.draw(app.canvas)
        app._postprocess()
    post_times: list[float] = []
    total_times: list[float] = []
    for _ in range(30):
        t0 = time.perf_counter()
        scene.draw(app.canvas)
        t1 = time.perf_counter()
        app._postprocess()
        t2 = time.perf_counter()
        post_times.append((t2 - t1) * 1000.0)
        total_times.append((t2 - t0) * 1000.0)
    assert statistics.median(post_times) <= 2.5
    assert statistics.median(total_times) <= 16.67


def test_watch_background_is_calmer_than_splash_sky() -> None:
    watch = art.build_sky(S.NEBULA_B, seed=48, watch=True)
    splash = art.build_sky(S.NEBULA_A, seed=5)

    def stats(surf):
        lum = 0.0
        bright = 0
        chroma = 0.0
        peak = 0
        channels = [0, 0, 0]
        n = 0
        for y in range(0, S.HEIGHT, 4):
            for x in range(0, S.WIDTH, 4):
                r, g, b, _ = surf.get_at((x, y))
                lum += 0.2126 * r + 0.7152 * g + 0.0722 * b
                bright += 1 if max(r, g, b) > 140 else 0
                c = max(r, g, b) - min(r, g, b)
                chroma += c
                peak = max(peak, c)
                for i, v in enumerate((r, g, b)):
                    channels[i] += v
                n += 1
        return lum / n, bright / n, chroma / n, peak, tuple(v / n for v in channels)

    w_l, w_bright, w_chroma, w_peak, w_rgb = stats(watch)
    s_l, s_bright, _s_chroma, s_peak, _s_rgb = stats(splash)
    assert w_l < s_l * 0.82
    assert w_bright < s_bright * 0.35
    # Deep blue space: blue clearly dominates, with deep violet clouds.
    assert w_rgb[2] > w_rgb[0] * 2.0
    assert w_rgb[2] > w_rgb[1] * 1.8
    # Still colourful, but without the splash sky's high-contrast patches.
    assert w_chroma > 14
    assert w_peak < s_peak * 0.7


def test_title_beacon_draws_a_bright_volumetric_beam(app) -> None:
    tower = art.build_beacon_tower()
    assert tower.get_width() >= 70 and tower.get_height() >= 80
    surf = pygame.Surface((S.WIDTH, S.HEIGHT))
    surf.fill((0, 0, 0))
    art.draw_beacon(surf, 1.0, S.WIDTH // 2, S.HEIGHT - 4, tower)

    def lum(x, y):
        r, g, b, _ = surf.get_at((x, y))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    # The shaft is clearly brighter than the empty sky beside it.
    assert lum(S.WIDTH // 2, 120) > lum(S.WIDTH // 2 + 160, 120) + 30
    # The lamp itself is the hottest point of the whole composition.
    lamp_y = S.HEIGHT - 4 - tower.get_height() + 21
    assert lum(S.WIDTH // 2, lamp_y) > 150
    # And the tower body is actually drawn (not an empty sprite).
    assert lum(S.WIDTH // 2, S.HEIGHT - 10) > 6


def test_title_scene_uses_dark_beacon_backdrop(app) -> None:
    scene = scenes.TitleScene(app)
    assert scene.sky.get_size() == (S.WIDTH, S.HEIGHT)
    assert scene.stars.comets == []
    assert len(scene.meteors) == 3
    assert scene.beacon.get_height() >= 80
    # Pitch-dark mood: the base sky (before grade/bloom) stays dark.
    total = 0.0
    n = 0
    for y in range(0, S.HEIGHT, 8):
        for x in range(0, S.WIDTH, 8):
            r, g, b, _ = scene.sky.get_at((x, y))
            total += 0.2126 * r + 0.7152 * g + 0.0722 * b
            n += 1
    assert total / n < 32


def test_title_beacon_beam_foot_is_pinned_to_the_lamp() -> None:
    def centre(cone: pygame.Surface, y: int) -> float:
        xs = [x for x in range(cone.get_width()) if any(cone.get_at((x, y))[:3])]
        return sum(xs) / len(xs)

    ref = art._beacon_cone(140, 40, 0)
    base0 = centre(ref, ref.get_height() - 1)
    for shear in (-4, 4):
        cone = art._beacon_cone(140, 40, shear)
        # The foot never drifts: only the top leans by `shear` pixels.
        assert abs(centre(cone, cone.get_height() - 1) - (base0 + abs(shear))) <= 1.0
        assert abs(centre(cone, 0) - (base0 + abs(shear) + shear)) <= 1.0

    core = art._beacon_cone(140, 46, 0)
    mid = core.get_at((core.get_width() // 2, 70))
    foot = core.get_at((core.get_width() // 2, 139))
    assert min(mid[:3]) > 150          # hot white core in the middle of the shaft
    assert sum(mid[:3]) > sum(foot[:3])  # not just a bulb glow at the lamp
    # And the glow reaches past the geometric cone, so it fades smoothly.
    assert core.get_at((core.get_width() // 2 + 70, 139))[0] < 40


def test_title_beacon_light_is_completely_static() -> None:
    tower = art.build_beacon_tower()

    def frame(t: float) -> bytes:
        surf = pygame.Surface((S.WIDTH, S.HEIGHT))
        surf.fill((0, 0, 0))
        art.draw_beacon(surf, t, S.WIDTH // 2, S.HEIGHT - 4, tower)
        return pygame.image.tobytes(surf, "RGB")

    assert frame(0.0) == frame(7.3)


def test_title_meteors_streak_diagonally_with_a_fading_trail(app) -> None:
    scene = scenes.TitleScene(app)
    assert all(m["vx"] and m["vy"] for m in scene.meteors)
    scene.update(0.1)
    live = [m for m in scene.meteors if len(m["trail"]) >= 2]
    assert live
    for m in scene.meteors:
        assert all(p[2] <= m["ttl"] for p in m["trail"])
        assert m["trail"][-1][2] == 0.0

    surf = pygame.Surface((S.WIDTH, S.HEIGHT))
    surf.fill((0, 0, 0))
    art.draw_fast_meteor(surf, [[100, 100, 0.2], [130, 115, 0.1], [160, 130, 0.0]], 0.2)
    assert sum(surf.get_at((160, 130))[:3]) > sum(surf.get_at((104, 102))[:3]) + 90


def test_title_logo_has_crisp_letters_and_a_shimmer_frame() -> None:
    letters = art._title_logo_letters()
    assert len(letters) == len("ЭХО-7")
    for base, flash in letters:
        assert base.get_size() == flash.get_size()
        assert base.get_width() > 30 and base.get_height() > 40
    base, flash = letters[1]
    lit_base = max(base.get_at((x, y))[1] for x in range(base.get_width()) for y in range(base.get_height()))
    assert lit_base > 150
    # The shimmer frame carries a much brighter contour than the base.
    ring = [flash.get_at((x, y)) for x in range(flash.get_width()) for y in range(flash.get_height())]
    assert max(c[0] for c in ring) >= 250 and max(c[2] for c in ring) >= 190


def test_title_logo_shimmer_sweeps_then_rests() -> None:
    def frame(t: float) -> bytes:
        surf = pygame.Surface((S.WIDTH, 150))
        surf.fill((0, 0, 0))
        art.draw_title_logo(surf, t, S.WIDTH / 2)
        return pygame.image.tobytes(surf, "RGB")

    # The sweep is quick; the rest between sweeps is 3-5 seconds long.
    assert 3.0 <= art._TITLE_PAUSE <= 5.0
    assert frame(art._TITLE_SWEEP * 0.5) != frame(art._TITLE_SWEEP + 2.0)
    assert frame(art._TITLE_SWEEP + 0.2) == frame(art._TITLE_SWEEP + 2.0)


def test_hero_planet_rings_clear_the_surface(app) -> None:
    radius = 58
    surf = art.build_hero_planet(radius)
    cx = surf.get_width() // 2
    cy = surf.get_height() // 2
    xs = [x for x in range(surf.get_width()) if surf.get_at((x, cy))[3] > 40]
    outer = (max(xs) - min(xs)) / 2
    assert outer >= radius * 1.6


def test_title_scene_has_hero_planet_and_docked_ship(app) -> None:
    scene = scenes.TitleScene(app)
    # A large, detailed world, but one that leaves the frame breathing room.
    assert 150 <= scene.planet.get_width() <= 260
    # The passing ship is gone; the only ship is docked on the colony pad.
    assert not hasattr(scene, "ship_x")
    surf = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 0))
    art.draw_docked_ship(surf, 448, 330, 1.0)
    assert surf.get_at((448, 300))[3] > 0      # hull above the pad
    assert surf.get_at((448, 329))[3] > 0      # pad under it


def test_play_scene_uses_clean_watch_backdrop(app) -> None:
    scene = scenes.PlayScene(app, LEVEL_BY_INDEX[8])
    assert scene.far_haze is None
    assert scene.stars.comets == []
    assert scene.sky.get_size() == (S.WIDTH, S.HEIGHT)


def test_hero_ship_has_hd_pixel_size_and_engine_glow() -> None:
    ship = art.ship(0)
    assert 32 <= ship.get_width() <= 40
    assert 32 <= ship.get_height() <= 40
    surf = pygame.Surface((120, 120))
    surf.fill((0, 0, 0))
    art.draw_engine(surf, 60, 40, 0.4, 1.0)
    lit = sum(
        1
        for y in range(120)
        for x in range(120)
        if surf.get_at((x, y)).r + surf.get_at((x, y)).g + surf.get_at((x, y)).b > 90
    )
    assert lit > 20


def test_station_uses_native_canvas_field() -> None:
    assert (station.VIEW_W, station.VIEW_H) == (S.WIDTH, S.HEIGHT) == (640, 360)
    assert (station.VIEW_SCALE_X, station.VIEW_SCALE_Y) == (1.0, 1.0)
    assert S.STATION_VIEW_W == S.WIDTH
    assert (station.WORLD_W, station.WORLD_H) == (1068, 640)


def test_station_art_sprites_draw_native_detail() -> None:
    # Sprite drawing uses the native sprite pen, so the 34px Soyka sample is
    # rendered at 5/3 scale (about 56px tall) with crisp primitive edges.
    surf = pygame.Surface((120, 120), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 0))
    station_art.draw_soyka(surf, 60, 80, "down", 0.0, False, 0.0, 0.0, 1.0)
    opaque = [
        (x, y)
        for y in range(120)
        for x in range(120)
        if surf.get_at((x, y)).a > 40
    ]
    assert opaque
    ys = [p[1] for p in opaque]
    assert max(ys) - min(ys) >= 32


def test_title_quality_settings_toggle(app) -> None:
    scene = scenes.TitleScene(app)
    app.scene = scene
    assert "НАСТРОЙКИ" in scene.options
    scene.settings_open = True
    before = dict(app.quality)
    scene.settings_index = 0
    scene._toggle_setting(scene.setting_items[0][0])
    assert app.quality["bloom"] != before["bloom"]
    scene._toggle_setting(scene.setting_items[0][0])
    assert app.quality["bloom"] == before["bloom"]
    scan_before = app.scanlines_on
    scene._toggle_setting("scanlines")
    assert app.scanlines_on != scan_before
    scene._toggle_setting("scanlines")
    # Rendering still works with effects disabled.
    app.quality.update({"bloom": False, "chroma": False, "grain": False})
    surf = pygame.Surface((S.WIDTH, S.HEIGHT))
    scene.draw(surf)
    app._postprocess()
    assert app.canvas.get_size() == (S.WIDTH, S.HEIGHT)


def test_quality_disabled_does_not_crash_play(app) -> None:
    scene = scenes.PlayScene(app, LEVEL_BY_INDEX[8])
    shots.populate_play(scene, watch=8, aim_target=(556, 148))
    app.scene = scene
    app.quality.update({"bloom": False, "chroma": True, "grain": False})
    scene.fx.chroma = 0.2
    scene.draw(app.canvas)
    app._postprocess()
    assert app.canvas.get_size() == (S.WIDTH, S.HEIGHT)
    app.quality.update({"bloom": True, "chroma": True, "grain": True})
