"""FR-4: procedural cutscene backdrops, tables, caching and readability."""
from __future__ import annotations

import builtins
import hashlib
import math
import pygame
import pytest

from game import cutscene_art, scenes, settings as S, story
from tests.conftest import advance


def _raw(surface: pygame.Surface) -> bytes:
    return pygame.image.tobytes(surface, "RGB")


def _avg_luma(surface: pygame.Surface, y0: int, y1: int) -> float:
    total = 0.0
    count = 0
    for y in range(y0, y1, 8):
        for x in range(0, S.WIDTH, 8):
            r, g, b, _ = surface.get_at((x, y))
            total += 0.2126 * r + 0.7152 * g + 0.0722 * b
            count += 1
    return total / max(1, count)


def _stage_luma_grid(surface: pygame.Surface, step: int = 2):
    """Luma samples over the bright stage area (between the dark bands)."""
    xs = list(range(0, S.WIDTH, step))
    ys = list(range(28, 296, step))
    return [
        [
            0.2126 * r + 0.7152 * g + 0.0722 * b
            for r, g, b, _ in (
                surface.get_at((x, y)) for x in xs
            )
        ]
        for y in ys
    ]


def _luma_stats(values):
    ordered = sorted(values)
    n = len(ordered)
    p5 = ordered[int(n * 0.05)]
    p95 = ordered[int(n * 0.95)]
    dark = sum(1 for v in ordered if v < 40.0) / n
    bright = sum(1 for v in ordered if v > 140.0) / n
    return p5, p95, ordered[0], ordered[-1], dark, bright


def _zone_detail(surface: pygame.Surface, step: int = 2):
    """Local luma standard deviation in a 4x3 grid of stage zones."""
    xs = list(range(0, S.WIDTH, step))
    ys = list(range(28, 296, step))
    grid = [
        [
            0.2126 * r + 0.7152 * g + 0.0722 * b
            for r, g, b, _ in (surface.get_at((x, y)) for x in xs)
        ]
        for y in ys
    ]
    gh = len(grid)
    gw = len(grid[0])
    zones = []
    for zy in range(3):
        for zx in range(4):
            y0 = zy * gh // 3
            y1 = (zy + 1) * gh // 3
            x0 = zx * gw // 4
            x1 = (zx + 1) * gw // 4
            vals = [grid[y][x] for y in range(y0, y1) for x in range(x0, x1)]
            mean = sum(vals) / len(vals)
            var = sum((v - mean) ** 2 for v in vals) / len(vals)
            zones.append(math.sqrt(var))
    return zones


def _checkerboard_parity(surface: pygame.Surface, step: int) -> float:
    """Correlation of luma with a regular checkerboard parity pattern.

    A full-frame Bayer/checkerboard render scores close to 1; organic pixel
    art with local detail scores close to 0 at several sampling periods.
    """
    xs = list(range(0, S.WIDTH, step))
    ys = list(range(28, 296, step))
    values = []
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            r, g, b, _ = surface.get_at((x, y))
            values.append((
                0.2126 * r + 0.7152 * g + 0.0722 * b,
                1.0 if (i + j) % 2 == 0 else -1.0,
            ))
    mean = sum(v for v, _ in values) / len(values)
    signed = sum((v - mean) * sign for v, sign in values)
    total = sum(abs(v - mean) for v, _ in values)
    return abs(signed) / max(1.0, total)


def test_six_families_build_full_size_and_are_visually_distinct(app) -> None:
    hashes = {}
    for family in cutscene_art.FAMILIES:
        surf = cutscene_art.build_cutscene_backdrop(family, 101)
        assert surf.get_size() == (S.WIDTH, S.HEIGHT)
        colors = {
            tuple(surf.get_at((x, y)))
            for y in range(0, S.HEIGHT, 8)
            for x in range(0, S.WIDTH, 8)
        }
        # Rich, mixed palette ramps rather than a handful of flat colours.
        assert len(colors) >= 64, (family, len(colors))
        hashes[family] = hashlib.sha256(_raw(surf)).hexdigest()
    assert len(set(hashes.values())) == len(cutscene_art.FAMILIES)


@pytest.mark.parametrize("family", cutscene_art.FAMILIES)
def test_backdrops_have_depth_range_and_local_detail(app, family) -> None:
    surf = cutscene_art.build_cutscene_backdrop(family, 101)
    grid = _stage_luma_grid(surf, step=4)
    values = [v for row in grid for v in row]
    p5, p95, low, high, dark, bright = _luma_stats(values)
    # Wide dynamic range: dark cosmos plus luminous focal elements.
    assert low <= 25.0, (family, low)
    assert high >= 200.0, (family, high)
    assert p95 - p5 >= 12.0, (family, p5, p95)
    assert dark >= 0.30, (family, dark)
    assert bright >= 0.003, (family, bright)

    # Several zones must contain real local structure, not a flat fill.
    zones = _zone_detail(surf, step=2)
    assert max(zones) >= 25.0, (family, zones)
    assert sum(1 for z in zones if z >= 12.0) >= 4, (family, zones)


@pytest.mark.parametrize("family", cutscene_art.FAMILIES)
def test_backdrops_avoid_a_full_frame_checkerboard_pattern(app, family) -> None:
    surf = cutscene_art.build_cutscene_backdrop(family, 101)
    for step in (2, 4, 8):
        parity = _checkerboard_parity(surf, step)
        assert parity <= 0.12, (family, step, parity)


@pytest.mark.parametrize("family", cutscene_art.FAMILIES)
def test_backdrops_are_deterministic_and_seed_variants_differ(app, family) -> None:
    cutscene_art.build_cutscene_backdrop.cache_clear()
    a = cutscene_art.build_cutscene_backdrop(family, 501)
    b = cutscene_art.build_cutscene_backdrop(family, 501)
    assert a is b  # served from the cache
    assert _raw(a) == _raw(b)
    other = cutscene_art.build_cutscene_backdrop(family, 777)
    assert _raw(other) != _raw(a)


def test_backdrop_cache_is_bounded_and_reused(app) -> None:
    cutscene_art.build_cutscene_backdrop.cache_clear()
    info = cutscene_art.build_cutscene_backdrop.cache_info()
    assert info.maxsize == 24
    first = cutscene_art.build_cutscene_backdrop("spiral", 42)
    second = cutscene_art.build_cutscene_backdrop("spiral", 42)
    assert first is second
    after = cutscene_art.build_cutscene_backdrop.cache_info()
    assert after.hits == 1 and after.misses == 1
    # Filling past the capacity evicts older entries instead of growing.
    for seed in range(30):
        cutscene_art.build_cutscene_backdrop("eclipse", 1000 + seed)
    assert cutscene_art.build_cutscene_backdrop.cache_info().currsize <= 24


def test_backdrop_generation_reads_no_files_and_no_scene_import(app, monkeypatch) -> None:
    cutscene_art.build_cutscene_backdrop.cache_clear()
    real_open = builtins.open

    def guarded_open(*args, **kwargs):
        raise AssertionError(f"backdrop generation touched a file: {args[0]}")

    monkeypatch.setattr(builtins, "open", guarded_open)
    try:
        for family in cutscene_art.FAMILIES:
            surf = cutscene_art.build_cutscene_backdrop(family, 123)
            assert surf.get_size() == (S.WIDTH, S.HEIGHT)
    finally:
        monkeypatch.setattr(builtins, "open", real_open)


def test_backdrop_tables_match_spec_and_cover_all_families(app) -> None:
    expected = {
        "launch": "deep_field",
        "swarm": "spiral",
        "sweep": "spiral",
        "warning": "accretion_disk",
        "harvester": "ember_clouds",
        "shepherd": "eclipse",
        "archive": "nebula_eye",
        "beacon": "eclipse",
        "aftermath": "ember_clouds",
        "debris": "ember_clouds",
        "boss_defeat": "eclipse",
        "shards": "nebula_eye",
        "ending_true": "eclipse",
        "ending_duty": "spiral",
        "silence": "accretion_disk",
    }
    assert cutscene_art.DEFAULT_BACKDROP_BY_SHOT == expected
    assert set(expected.values()) == set(cutscene_art.FAMILIES)
    assert cutscene_art.family_for_shot("unknown_shot") == "deep_field"
    assert cutscene_art.family_for_shot("") == "deep_field"
    # Explicit campaign keys from the spec.
    keys = (
        ["prologue"]
        + [f"intro:{n}" for n in range(1, 13)]
        + [f"outro:{n}" for n in range(1, 12)]
        + ["boss:harvester", "boss:shepherd", "day:1", "day:2", "day:3"]
        + ["ending:true", "ending:duty", "ending:silence"]
    )
    for key in keys:
        family, seed = cutscene_art.scene_backdrop(key)
        assert family in cutscene_art.FAMILIES
        assert isinstance(seed, int)
    assert cutscene_art.scene_backdrop("prologue") == ("deep_field", 101)
    assert cutscene_art.scene_backdrop("intro:1") == ("deep_field", 102)
    assert cutscene_art.scene_backdrop("intro:2") == ("spiral", 201)
    assert cutscene_art.scene_backdrop("intro:4") == ("ember_clouds", 401)
    assert cutscene_art.scene_backdrop("intro:12") == ("eclipse", 602)
    assert cutscene_art.scene_backdrop("outro:11") == ("nebula_eye", 513)
    assert cutscene_art.scene_backdrop("boss:harvester") == ("eclipse", 620)
    assert cutscene_art.scene_backdrop("boss:shepherd") == ("eclipse", 621)
    assert cutscene_art.scene_backdrop("ending:silence") == ("accretion_disk", 660)
    assert cutscene_art.scene_backdrop("missing") == ("deep_field", 1)


@pytest.mark.parametrize("family", cutscene_art.FAMILIES)
def test_backdrop_dims_the_dialogue_and_caption_edges(app, family) -> None:
    surf = cutscene_art.build_cutscene_backdrop(family, 101)
    stage = _avg_luma(surf, 50, 250)
    top = _avg_luma(surf, 0, 26)
    dialog = _avg_luma(surf, 300, 360)
    assert dialog <= 45.0
    assert top <= 45.0
    assert dialog <= stage
    # No bright feature sits under the dialogue text.
    for y in range(300, 360, 6):
        for x in range(0, S.WIDTH, 6):
            r, g, b, _ = surf.get_at((x, y))
            luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
            assert luma < 120.0, (family, x, y, (r, g, b))


def test_cutscene_scene_does_not_build_the_old_shared_backdrop(app, monkeypatch) -> None:
    from game import art

    def forbidden(*args, **kwargs):
        raise AssertionError("CutsceneScene built the old shared sky/planet")

    monkeypatch.setattr(art, "build_sky", forbidden)
    monkeypatch.setattr(art, "planet_sprite", forbidden)
    scene = scenes.CutsceneScene(
        app, story.PROLOGUE, lambda: None, title="Т", shot="archive",
    )
    assert scene.backdrop_family == "nebula_eye"
    assert scene.backdrop_surface.get_size() == (S.WIDTH, S.HEIGHT)


def test_cutscene_scene_uses_shot_fallback_and_explicit_backdrop(app) -> None:
    scene = scenes.CutsceneScene(
        app, story.PROLOGUE, lambda: None, title="Т", shot="archive",
    )
    assert scene.backdrop_family == "nebula_eye"
    scene.revealed = 999
    scene.draw(app.canvas)
    assert app.canvas.get_size() == (S.WIDTH, S.HEIGHT)

    explicit = scenes.CutsceneScene(
        app, story.PROLOGUE, lambda: None, title="Т", shot="launch",
        backdrop="eclipse", backdrop_seed=640,
    )
    assert explicit.backdrop_family == "eclipse"
    assert explicit.backdrop_seed == 640
    assert explicit.backdrop_surface is cutscene_art.build_cutscene_backdrop("eclipse", 640)
    explicit.revealed = 999
    explicit.draw(app.canvas)


def test_backdrop_stays_stable_when_line_shot_changes(app) -> None:
    lines = [
        story.Line("СОВА-9", "ПЕРВАЯ СТРОКА.", "sova", "launch"),
        story.Line("СОЙКА", "ВТОРАЯ СТРОКА.", "pilot", "shepherd"),
    ]
    scene = scenes.CutsceneScene(
        app, lines, lambda: None, title="Т", shot="launch",
        backdrop="spiral", backdrop_seed=202,
    )
    assert scene.backdrop_family == "spiral"
    assert scene.stage == "launch"
    scene.advance()
    assert scene.stage == "shepherd"
    # Overlay changes, backdrop choice does not.
    assert scene.backdrop_family == "spiral"
    assert scene.backdrop_seed == 202


def test_all_story_shots_and_unknown_shot_render(app) -> None:
    shots = set(cutscene_art.DEFAULT_BACKDROP_BY_SHOT)
    shots.update({"space", "unknown_shot", ""})
    for shot in sorted(shots):
        scene = scenes.CutsceneScene(
            app, [story.Line("СОВА-9", "ПРОВЕРКА.", "sova", shot)],
            lambda: None, title="Т", shot=shot,
        )
        scene.revealed = 999
        scene.draw(app.canvas)
        assert scene.backdrop_family in cutscene_art.FAMILIES


def test_app_cutscene_keys_reach_the_scenes(app, monkeypatch) -> None:
    seen = []

    class Recorder(scenes.CutsceneScene):
        def __init__(self, app, lines, on_done, **kwargs):
            seen.append((kwargs.get("backdrop"), kwargs.get("backdrop_seed")))
            super().__init__(app, lines, on_done, **kwargs)

    monkeypatch.setattr(scenes, "CutsceneScene", Recorder)
    app.new_game()
    advance(app, 0.4)
    assert seen[-1] == ("deep_field", 101)
    seen.clear()
    app.start_watch(1, intro=True)
    advance(app, 0.4)
    assert seen[-1] == ("deep_field", 102)
    seen.clear()
    app.start_watch(2, intro=True)
    advance(app, 0.4)
    assert seen[-1] == ("spiral", 201)
    seen.clear()
    app.show_ending("silence")
    advance(app, 0.4)
    assert seen[-1] == ("accretion_disk", 660)
