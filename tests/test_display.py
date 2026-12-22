from __future__ import annotations

import pygame
import pytest

from game import app as app_mod
from game import art
from game import settings as S
from game.scenes import PlayScene
from game.waves import LEVEL_BY_INDEX
from conftest import advance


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
    "desktop",
    [(1920, 1080), (2560, 1440), (3440, 1440), (1366, 768), (1512, 982)],
)
def test_compute_initial_window_size_fills_desktop_windowed(desktop) -> None:
    dw, dh = desktop
    w, h = app_mod.compute_initial_window_size(*desktop)
    # Framed window hugging the whole desktop (only title/menu bar allowance).
    assert w >= int(dw * 0.95) and w <= dw
    assert h >= int(dh * 0.80) and h <= dh
    assert w >= S.WIDTH and h >= S.HEIGHT
    # The window is not forced to the old 16:9 letterboxed rectangle.
    assert w / h != pytest.approx(S.WIDTH / S.HEIGHT, rel=0.005)


def test_compute_initial_window_size_small_desktop_still_fits() -> None:
    w, h = app_mod.compute_initial_window_size(800, 600)
    assert w == 798 and h == 520
    assert w <= 800 and h <= 600
    assert w >= S.WIDTH and h >= S.HEIGHT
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


def test_present_mapping_round_trip_and_no_black_bars(app) -> None:
    app.pixel_perfect = False
    app.quality = {"bloom": False, "chroma": False, "grain": False}
    app.grade.fill((0, 0, 0))
    app.vignette.fill((0, 0, 0, 0))

    class _FlatScene:
        punch = 0
        bloom = 0

        def draw(self, surf):
            surf.fill((10, 200, 30))

    app.scene = _FlatScene()
    for size in ((800, 600), (1280, 720), (1920, 1200), (1680, 1050), (1024, 768)):
        w, h = size
        app.window = pygame.Surface(size)
        app.scene.draw(app.canvas)
        app.present()
        rect = app.view_rect
        assert rect.width <= w and rect.height <= h
        assert rect.center == (w // 2, h // 2) or abs(rect.centerx - w // 2) <= 1
        assert rect.width / rect.height == pytest.approx(S.WIDTH / S.HEIGHT, rel=0.01)
        assert app.view_scale == pytest.approx(min(w / S.WIDTH, h / S.HEIGHT))
        # Centre of the window maps to the centre of the canvas; view corners
        # map exactly to canvas corners, and the round-trip is stable.
        cx, cy = app.window_to_canvas((rect.x + rect.width / 2, rect.y + rect.height / 2))
        assert cx == pytest.approx(S.WIDTH / 2, abs=0.01)
        assert cy == pytest.approx(S.HEIGHT / 2, abs=0.01)
        tl = app.window_to_canvas((rect.left, rect.top))
        br = app.window_to_canvas((rect.right, rect.bottom))
        assert tl == pytest.approx((0.0, 0.0), abs=0.05)
        assert br == pytest.approx((float(S.WIDTH), float(S.HEIGHT)), abs=0.05)
        wx, wy = app.canvas_to_window((123.5, 77.25))
        assert app.window_to_canvas((wx, wy)) == pytest.approx((123.5, 77.25), abs=0.001)
        # No unused black bars: every corner and edge midpoint is filled with
        # the scene's edge colour, including non-16:9 windows.
        probes = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1),
                  (w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2),
                  (w // 2, h // 2)]
        for px, py in probes:
            assert app.window.get_at((px, py))[:3] == (10, 200, 30), (size, px, py)
    # A 16:9 window fills completely without any filler strips.
    app.window = pygame.Surface((1280, 720))
    app.scene.draw(app.canvas)
    app.present()
    assert app.view_rect == pygame.Rect(0, 0, 1280, 720)
    assert app.view_scale == pytest.approx(2.0)
    # Final presentation uses nearest-neighbour scaling (no blur).
    real_smooth = pygame.transform.smoothscale

    def _no_smooth(*a, **k):
        raise AssertionError("present must not smooth/blur the pixel art")

    pygame.transform.smoothscale = _no_smooth
    try:
        app.window = pygame.Surface((1680, 1050))
        app.present()
    finally:
        pygame.transform.smoothscale = real_smooth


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
    assert S.FIRE_COOLDOWN_RAPID == 0.099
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


def test_no_in_game_fullscreen_or_small_window_toggle(app) -> None:
    app.start_watch(1, intro=False)
    advance(app, 0.3)
    size_before = app.window.get_size()
    flags_before = app._windowed_size
    assert app.fullscreen is False
    # F11 is consumed and must not switch to fullscreen or shrink the window.
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11))
    assert app.fullscreen is False
    assert app.window.get_size() == size_before
    assert app._windowed_size == flags_before
    app.toggle_fullscreen()
    assert app.fullscreen is False


@pytest.mark.parametrize(
    "size,expected",
    [
        ((800, 600), (640, 480, 0, 60)),
        ((1024, 768), (640, 480, 0, 60)),
        ((1280, 720), (640, 360, 0, 0)),
        ((1920, 1200), (640, 400, 0, 20)),
        ((1680, 1050), (640, 400, 0, 20)),
        ((2560, 1080), (854, 360, 107, 0)),
        ((1512, 944), (640, 400, 0, 20)),
    ],
)
def test_full_bleed_frame_geometry_matches_window_aspect(app, size, expected) -> None:
    app.pixel_perfect = False
    app.window = pygame.Surface(size)
    app._sync_view_rect()
    assert (*app.frame_size, *app.frame_origin) == expected
    fw, fh = app.frame_size
    ox, oy = app.frame_origin
    assert (fw - 2 * ox, fh - 2 * oy) == (S.WIDTH, S.HEIGHT)
    assert app.frame.get_size() == (fw, fh)
    # The safe 640x360 canvas stays mapped onto the physical 16:9 view_rect.
    r = app.view_rect
    assert r.width / r.height == pytest.approx(S.WIDTH / S.HEIGHT, rel=0.01)


def test_pixel_perfect_frame_geometry_adds_symmetric_margins(app) -> None:
    app.pixel_perfect = True
    app.window = pygame.Surface((1366, 768))
    app._sync_view_rect()
    assert app.frame_size == (684, 384)
    assert app.frame_origin == (22, 12)
    assert app.view_scale == pytest.approx(2.0)


def test_extended_frame_background_is_continuous_without_edge_strips(app) -> None:
    from game import scenes

    scene = scenes.TitleScene(app)
    app.scene = scene
    app.pixel_perfect = False
    for size in ((800, 600), (1920, 1200), (2560, 1080)):
        app.window = pygame.Surface(size)
        app._sync_view_rect()
        fw, fh = app.frame_size
        ox, oy = app.frame_origin
        frame = app.frame
        frame.fill((0, 0, 0))
        scene.draw_frame(frame, (ox, oy))
        # The extended sky/colony/foreground is drawn as real progressive art
        # over the whole frame: the outermost rows/columns are not single-
        # colour strips copied from the safe canvas edge.
        row_colors = {frame.get_at((x, 0))[:3] for x in range(0, fw, 2)}
        bottom_colors = {frame.get_at((x, fh - 1))[:3] for x in range(0, fw, 2)}
        col_colors = {frame.get_at((0, y))[:3] for y in range(0, fh, 2)}
        assert len(row_colors) > 8, (size, len(row_colors))
        assert len(bottom_colors) > 1, (size, len(bottom_colors))
        assert len(col_colors) > 8, (size, len(col_colors))
        # Pixels just outside the safe crop are painted from the extended art,
        # not copied verbatim from the canvas edge (old filler behaviour).
        safe = frame.subsurface((ox, oy, S.WIDTH, S.HEIGHT))
        if oy > 0:
            edge = pygame.image.tobytes(safe.subsurface((0, 0, S.WIDTH, 1)), "RGB")
            margin = pygame.image.tobytes(frame.subsurface((ox, oy - 1, S.WIDTH, 1)), "RGB")
            assert margin != edge
        elif ox > 0:
            edge = pygame.image.tobytes(safe.subsurface((0, 0, 1, S.HEIGHT)), "RGB")
            margin = pygame.image.tobytes(frame.subsurface((ox - 1, oy, 1, S.HEIGHT)), "RGB")
            assert margin != edge
        # The safe crop is pixel-exact from the same frame, and overlays still
        # land on the 640x360 gameplay canvas.
        app.canvas.fill((1, 2, 3))
        app._render_frame((fw, fh, ox, oy))
        assert app.canvas.get_size() == (S.WIDTH, S.HEIGHT)
        safe = frame.subsurface((ox, oy, S.WIDTH, S.HEIGHT))
        assert pygame.image.tobytes(safe, "RGB") == pygame.image.tobytes(app.canvas, "RGB")


def test_all_frame_scenes_render_on_non_16_9_window(app) -> None:
    from game import intermission, level_select, station, story, workshop, scenes

    app.pixel_perfect = False
    app.quality = {"bloom": False, "chroma": False, "grain": False}
    app.window = pygame.Surface((800, 600))
    app._sync_view_rect()
    play = scenes.PlayScene(app, LEVEL_BY_INDEX[1])
    arena = scenes.PlayScene(app, LEVEL_BY_INDEX[9])
    arena.debug_enter_arena("harvester")
    entries = [
        scenes.TitleScene(app),
        scenes.DialogueScene(app, [story.Line("СОВА", "ТЕКСТ", "sova")], lambda: None),
        play,
        arena,
        scenes.CreditsScene(app, {"score": 1, "shards": 2, "kills": 3}),
        workshop.WorkshopScene(app),
        intermission.IntermissionScene(app, 2),
        level_select.LevelSelectScene(app),
        station.DayShiftScene(app, 1, 2, briefing=False),
    ]
    for scene in entries:
        app.scene = scene
        assert callable(getattr(scene, "draw_frame", None))
        assert callable(getattr(scene, "draw_overlay", None))
        app.frame.fill((0, 0, 0))
        app.draw()
        assert app.frame_size == (640, 480)
        assert app.frame_origin == (0, 60)
        # Non-trivial rendered content in both frame and canvas.
        frame_bytes = pygame.image.tobytes(app.frame, "RGB")
        assert frame_bytes != b"\x00" * len(frame_bytes), type(scene).__name__
        assert app.canvas.get_size() == (S.WIDTH, S.HEIGHT)


def test_title_help_rows_readable_without_removed_explanations(app) -> None:
    from game import font, scenes

    title = scenes.TitleScene(app)
    calls: list[tuple[str, pygame.Rect]] = []
    real_draw = font.draw

    def tracking_draw(surface, text, x, y, color, scale=1, align="left",
                      shadow=None, shadow_offset=1):
        rect = real_draw(surface, text, x, y, color, scale, align, shadow, shadow_offset)
        calls.append((str(text), rect.copy()))
        return rect

    font.draw = tracking_draw
    try:
        title.draw_help(app.canvas, shade=False)
    finally:
        font.draw = real_draw
    texts = [text for text, _rect in calls]
    joined = "\n".join(texts)
    assert "ЦЕЛЬ:" not in joined
    assert "КОМБО РАСТЁТ БЕЗ УРОНА" not in joined
    required = [
        "← → / A D", "↑ ↓ / W S", "ПРОБЕЛ / Z / ЛКМ", "МЫШЬ", "SHIFT",
        "CTRL / X", "1–5 — СМЕНА ОРУЖИЯ", "P", "Q", "M", "ESC", "F2",
        "ДВИЖЕНИЕ", "ВЫСОТА", "ОГОНЬ В СТОРОНУ ПРИЦЕЛА",
        "ПРИЦЕЛ 360 ГРАДУСОВ", "РЫВОК (НЕУЯЗВИМОСТЬ)", "ТОЧНЫЙ ХОД",
        "В АКТИВНОМ БОЮ", "ПАУЗА", "ВЫХОД В МЕНЮ ИЗ ПАУЗЫ", "ЗВУК",
        "НАЗАД / ПАУЗА / ПРОПУСК / В МЕНЮ", "ВЫБОР УРОВНЯ (ВРЕМЕННО)",
        "ENTER — НАЗАД",
    ]
    for text in required:
        assert text in texts, text
    panel = pygame.Rect(40, 26, S.WIDTH - 80, S.HEIGHT - 52)
    for text, rect in calls:
        assert panel.contains(rect), (text, rect, panel)
    # No text boxes overlap each other.
    for i in range(len(calls)):
        for j in range(i + 1, len(calls)):
            r1, r2 = calls[i][1], calls[j][1]
            assert not r1.colliderect(r2), (calls[i][0], calls[j][0], r1, r2)
