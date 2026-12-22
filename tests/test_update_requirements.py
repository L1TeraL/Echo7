"""Acceptance tests for the first-chapter update plus the corrective TZ."""
from __future__ import annotations

import copy
import math

import pygame
import pytest

from game import arena as A
from game import app as app_mod
from game import campaign, environment, intermission, level_select, progression
from game import save as save_mod, scenes, settings as S, story, workshop
from game import station
from game.entities import (
    Bullet,
    Harvester,
    Herder,
    Meteor,
    Pickup,
    Player,
    Seeker,
    Shepherd,
    make_enemy,
)
from game.preview import WorkshopPreview
from game.scenes import PlayScene
from game.waves import LEVEL_BY_INDEX


def _keys(**overrides):
    keys = {"left": False, "right": False, "up": False, "down": False,
            "fire": False, "focus": False, "dash": False}
    keys.update(overrides)
    return keys


class _Ctx:
    def __init__(self, player):
        from game.fx import Fx
        self.fx = Fx()
        self.bullets = []
        self.player = player
        self.sounds = []

    def sfx(self, name, volume=0.55):
        self.sounds.append(name)


def _fire(weapon, *, triple=False, aim=(0.0, -1.0), **player_kw):
    player = Player(weapon=weapon, **player_kw)
    if triple:
        player.add_powerup("triple")
    ctx = _Ctx(player)
    player.pos.update(320, 250)
    player.aim = pygame.Vector2(aim).normalize()
    player.fire(ctx)
    return player, ctx


def _angles(bullets, base=(0.0, -1.0)):
    base_v = pygame.Vector2(base)
    out = []
    for b in bullets:
        v = b.vel.normalize()
        out.append(math.degrees(math.atan2(base_v.cross(v), base_v.dot(v))))
    return sorted(round(a, 4) for a in out)


def _advance(app, seconds: float = 0.5, dt: float = 1 / 60) -> None:
    for _ in range(max(1, int(seconds / dt))):
        app.update(dt)


def _enter(app, kind):
    watch = {"harvester": 9, "shepherd": 12, "herder": 4}[kind]
    scene = PlayScene(app, LEVEL_BY_INDEX[watch])
    app.scene = scene
    scene.debug_enter_arena(kind)
    scene.boss_warn = 0.0
    scene.arena.grace = 0.0
    return scene


# ---------------------------------------------------------------------------
# Chapter 1 structure
# ---------------------------------------------------------------------------

def test_first_twelve_watches_form_chapter_one() -> None:
    assert len(campaign.CHAPTERS) >= 1
    ch = campaign.chapter_for_watch(1)
    assert ch is campaign.CHAPTER_1
    assert ch.watches == tuple(range(1, 13))
    assert campaign.is_chapter_final_watch(12)
    assert not campaign.is_chapter_final_watch(11)
    assert ch.title.lower() == "глава 1 завершена"


def test_chapter_complete_screen_only_after_final_boss(app):
    app.last_watch_summary = {"watch": 11, "score": 0, "shards": 0, "sparks": 0}
    app.last_boss_cleared = True
    app.show_ending = lambda kind=None: None
    app._after_watch(11)
    app.update(0.5)
    assert not isinstance(app.scene, scenes.ChapterCompleteScene)

    app.last_boss_cleared = False
    app._after_watch(12)
    app.update(0.5)
    assert not isinstance(app.scene, scenes.ChapterCompleteScene)

    ended = []
    app.show_ending = lambda kind=None: ended.append(kind)
    app.last_boss_cleared = True
    app._after_watch(12)
    app.update(0.5)
    assert isinstance(app.scene, scenes.ChapterCompleteScene)
    assert app.scene.title_text == "Глава 1 завершена"
    app.scene.draw(app.canvas)
    app.scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    app.update(0.5)
    assert ended == [None]


def test_finish_watch_tracks_boss_clear_without_changing_summary_shape(app) -> None:
    app.start_watch(1, intro=False)
    app.update(0.4)
    scene = app.scene
    scene.state = "play"
    scene.spawner.stopped = True
    scene.meteors.clear()
    scene.enemies.clear()
    scene.update(1 / 60)
    assert scene.state == "cleared"
    app.finish_watch(scene)
    assert set(app.last_watch_summary) == {"watch", "score", "shards", "sparks"}
    assert app.last_boss_cleared is False


# ---------------------------------------------------------------------------
# Temporary triple shot: 11 degrees for every weapon
# ---------------------------------------------------------------------------

def test_base_weapons_keep_distinct_identities() -> None:
    _, ctx = _fire("impulse")
    assert len(ctx.bullets) == 1 and _angles(ctx.bullets) == [0.0]
    _, ctx = _fire("fan")
    assert len(ctx.bullets) == 3
    assert _angles(ctx.bullets) == [0.0, 0.0, 0.0]
    xs = sorted(round(b.pos.x, 2) for b in ctx.bullets)
    assert len(set(xs)) == 3, "parallel rays must start side by side"
    assert progression.weapon_spec("fan").pellets == 3
    imp = progression.weapon_spec("impulse")
    lan = progression.weapon_spec("lancet")
    assert abs(lan.speed - imp.speed) / imp.speed < 0.1
    assert lan.damage > imp.damage
    assert lan.cooldown > imp.cooldown
    assert lan.cooldown < imp.cooldown * 1.5
    assert lan.pierce >= 2
    _, ctx = _fire("lancet")
    assert len(ctx.bullets) == 1 and ctx.bullets[0].pierce == lan.pierce
    pl = progression.weapon_spec("plasma")
    assert pl.splash_radius > 36 and pl.life == pytest.approx(1.5)
    _, ctx = _fire("plasma")
    assert len(ctx.bullets) == 1 and ctx.bullets[0].kind == "plasma"
    assert ctx.bullets[0].splash_radius == pytest.approx(pl.splash_radius)
    assert progression.TRIPLE_BUFF_ANGLE_DEG == pytest.approx(11.0)
    assert not hasattr(progression, "UNIVERSAL_TRIPLE_ANGLES")


@pytest.mark.parametrize(
    "weapon,expected",
    [
        ("impulse", [-11.0, 0.0, 11.0]),
        ("fan", [-11.0, 0.0, 0.0, 0.0, 11.0]),
        ("lancet", [-11.0, 0.0, 11.0]),
        ("plasma", [-11.0, 0.0, 11.0]),
    ],
)
def test_temporary_triple_all_weapons_11_degrees_and_stats(weapon, expected) -> None:
    spec = progression.weapon_spec(weapon)
    # Base shot is unchanged when the temporary buff is inactive.
    _, base_ctx = _fire(weapon)
    assert len(base_ctx.bullets) == (3 if weapon == "fan" else 1)
    assert _angles(base_ctx.bullets) == [0.0] * len(base_ctx.bullets)

    for aim in ((0.0, -1.0), (1.0, 0.0), (1.0, 1.0)):
        player, ctx = _fire(weapon, triple=True, aim=aim)
        assert player.triple_t == pytest.approx(S.TRIPLE_TIME)
        assert len(ctx.bullets) == len(expected)
        assert _angles(ctx.bullets, base=aim) == pytest.approx(expected, abs=1e-4)
        for b in ctx.bullets:
            assert b.damage == spec.damage
            assert b.pierce == spec.pierce
            assert b.splash_radius == pytest.approx(spec.splash_radius)
            assert b.vel.length() == pytest.approx(spec.speed * player.bullet_speed_mult)
            assert b.life == pytest.approx(spec.life if weapon == "plasma" else 2.4)
            assert b.kind == ("plasma" if weapon == "plasma" else "basic")
        if weapon != "fan":
            # Central bullet keeps the exact aim direction.
            center = [b for b in ctx.bullets
                      if b.vel.normalize().dot(pygame.Vector2(aim).normalize()) > 0.9999]
            assert len(center) == 1
        else:
            # Exactly five rays: three parallel base lanes plus two outer rays
            # starting on the extreme lanes and angled 11 degrees further out.
            spacing = spec.parallel_spacing
            aim_v = pygame.Vector2(aim).normalize()
            perp = pygame.Vector2(-aim_v.y, aim_v.x)
            lateral = [(b.pos - ctx.bullets[0].pos) for b in ctx.bullets]
            # Use the player muzzle as the common reference instead.
            muzzle = pygame.Vector2(player.pos.x + aim_v.x * 9,
                                    player.pos.y + aim_v.y * 9)
            if abs(aim_v.x) < 1e-6 and aim_v.y < 0:
                muzzle = pygame.Vector2(player.pos.x, player.pos.y - 8)
            offsets = sorted(round((b.pos - muzzle).dot(perp), 2) for b in ctx.bullets)
            expected_offsets = sorted([-spacing, -spacing, 0.0, spacing, spacing])
            assert offsets == pytest.approx(expected_offsets, abs=0.02)
            assert _angles([ctx.bullets[i] for i in (1, 2, 3)], base=aim) == pytest.approx(
                [0.0, 0.0, 0.0], abs=1e-4
            )
            assert _angles([ctx.bullets[0]], base=aim) == pytest.approx([-11.0], abs=1e-4)
            assert _angles([ctx.bullets[4]], base=aim) == pytest.approx([11.0], abs=1e-4)
            assert lateral  # keep the helper meaningful


class _Target:
    def __init__(self, x, y, radius=70, hp=999):
        self.pos = pygame.Vector2(x, y)
        self.radius = radius
        self.hp = hp
        self.max_hp = hp
        self.alive = True
        self.hits = 0
        self.total_damage = 0
        self.elite = "armored"
        self.kind = "seeker"
        self.score = 0

    def update(self, dt, ctx):
        pass

    def damage(self, amount, ctx, **kwargs):
        self.hits += 1
        self.total_damage += amount
        self.hp -= amount
        if self.hp <= 0:
            self.alive = False


@pytest.mark.parametrize(
    "weapon,shots",
    [("impulse", 3), ("fan", 5), ("lancet", 3), ("plasma", 3)],
)
def test_temporary_triple_works_in_real_combat_collisions_and_effects(app, weapon, shots) -> None:
    scene = PlayScene(app, LEVEL_BY_INDEX[1])
    app.scene = scene
    scene.state = "play"
    scene.spawner.stopped = True
    scene.meteors.clear()
    scene.bullets.clear()
    scene.pickups.clear()
    scene.enemies.clear()
    scene.player.pos.update(320, 290)
    scene.player.vel.update(0, 0)
    scene.player.weapon = weapon
    scene.player.aim = pygame.Vector2(0, -1)
    scene.player.add_powerup("triple")
    # Plasma detonates on first contact and splashes around the impact point,
    # so use a normal-sized enemy for it; the wide dummy catches every outer
    # ray of the buffed fan shot.
    target = _Target(320, 140, radius=24 if weapon == "plasma" else 70)
    scene.enemies = [target]
    scene.player.fire(scene)
    assert len(scene.bullets) == shots
    rings_before = len(scene.fx.rings)
    for _ in range(45):
        scene.update_bullets(0.02)
        scene.collide()
        scene.cleanup()
        if target.hits >= shots:
            break
    spec = progression.weapon_spec(weapon)
    assert target.hits == shots, (weapon, target.hits, shots)
    assert target.total_damage == spec.damage * shots
    # The real plasma blast and impact effects were produced.
    assert len(scene.fx.rings) > rings_before
    # Base identity survived: plasma blobs stay plasma, lancets pierce.
    if weapon == "plasma":
        assert all(b.kind == "plasma" for b in scene.bullets) or not scene.bullets
    if weapon == "lancet":
        assert spec.pierce >= 2


def test_temporary_triple_drop_safe_pickup_pity_and_phase_drop(app) -> None:
    assert S.TRIPLE_TIME == 16.0
    assert S.TRIPLE_PITY_KILLS == 6
    # Pity drop on hard watches.
    scene = PlayScene(app, LEVEL_BY_INDEX[10])
    app.scene = scene
    scene.state = "play"
    scene.spawner.stopped = True
    scene.pickups.clear()
    scene.kills = S.TRIPLE_PITY_KILLS - 1
    e = Seeker(320)
    e.pos.update(320, 120)
    scene.enemies = [e]
    scene.kill_enemy(e)
    triples = [p for p in scene.pickups if p.kind == "triple"]
    assert len(triples) == 1, "pity kill must guarantee one temporary triple pickup"
    # Safe pickup: collecting applies exactly TRIPLE_TIME seconds of the buff.
    scene.player.pos.update(triples[0].pos.x, triples[0].pos.y)
    scene.player.triple_t = 0.0
    scene.player.weapon = "fan"
    scene.collide()
    assert scene.player.triple_t == pytest.approx(S.TRIPLE_TIME)
    assert scene.triple_obtained is True
    scene.bullets.clear()
    scene.player.aim = pygame.Vector2(0, -1)
    scene.player.fire(scene)
    assert len(scene.bullets) == 5
    # The buff expires naturally.
    scene.player.update(1 / 60, _keys(), scene, pygame.Vector2(0, -1))
    scene.player.triple_t = 0.05
    scene.player.update(0.1, _keys(), scene, pygame.Vector2(0, -1))
    assert scene.player.triple_t == 0.0
    scene.bullets.clear()
    scene.player.fire(scene)
    assert len(scene.bullets) == 3

    # Shepherd phase 3 still drops the temporary triple buff and it works there.
    arena_scene = _enter(app, "shepherd")
    boss = arena_scene.boss
    arena_scene.pickups.clear()
    boss.guard_70_used = True
    boss.guard_35_used = True
    boss.hp = int(boss.max_hp * 0.33)
    arena_scene.update(1 / 60)
    assert any(p.kind == "triple" for p in arena_scene.pickups)
    pickup = next(p for p in arena_scene.pickups if p.kind == "triple")
    arena_scene.player.pos.update(pickup.pos.x, pickup.pos.y)
    arena_scene.player.triple_t = 0.0
    arena_scene.player.weapon = "fan"
    arena_scene.collide()
    assert arena_scene.player.triple_t == pytest.approx(S.TRIPLE_TIME)
    arena_scene.bullets.clear()
    arena_scene.player.aim = pygame.Vector2(0, -1)
    arena_scene.player.fire(arena_scene)
    assert len(arena_scene.bullets) == 5


# ---------------------------------------------------------------------------
# Permanent triple upgrade removed from shop / progression / saves
# ---------------------------------------------------------------------------

def test_permanent_triple_upgrade_removed_from_catalog_shop_ui_and_saves(app, tmp_path) -> None:
    assert "triple_beam" not in progression.UPGRADES["ship"]
    assert "triple_beam" not in progression.UPGRADE_ORDER["ship"]
    assert "triple_beam" not in save_mod.DEFAULTS["ship_upgrades"]
    assert "triple_beam" not in progression.ship_stats(app.progress)

    app.progress["unlocked"] = 12
    app.progress["sparks"] = 999
    app.progress["owned_weapons"] = list(progression.WEAPON_ORDER)
    before_sparks = app.progress["sparks"]
    assert progression.buy_upgrade(app.progress, "ship", "triple_beam") is False
    assert app.progress["sparks"] == before_sparks
    assert progression.upgrade_cost("ship", "triple_beam", 0) is None

    # No shipped workshop row or preview item exposes the removed upgrade.
    panel = workshop.WorkshopPanel(app)
    for tab in range(3):
        assert "triple_beam" not in panel.row_ids(tab)
        panel.tab = tab
        for row in range(len(panel.row_ids(tab))):
            panel.row_index = row
            panel.update(1 / 60)
            panel.draw(app.canvas)
            assert panel.preview.item_id != "triple_beam"
    assert all("11" in workshop.TRIPLE_TEXT[w] for w in progression.WEAPON_ORDER if w != "beam")
    assert "Пять лучей" in workshop.TRIPLE_TEXT["fan"]

    # Older saves carrying the removed key load cleanly and drop it.
    old_path = tmp_path / "old-save.json"
    old_path.write_text(
        '{"sparks": 77, "owned_weapons": ["impulse", "fan"], "active_weapon": "fan",'
        ' "ship_upgrades": {"armor": 2, "engine": 1, "shield": 1, "weapon": 1,'
        ' "triple_beam": 1}}',
        encoding="utf-8",
    )
    loaded = save_mod.load(str(old_path))
    assert loaded["sparks"] == 77
    assert loaded["owned_weapons"] == ["impulse", "fan"]
    assert loaded["ship_upgrades"] == {"armor": 2, "engine": 1, "shield": 1, "weapon": 1}
    assert "triple_beam" not in loaded["ship_upgrades"]


# ---------------------------------------------------------------------------
# Workshop preview isolation and switching
# ---------------------------------------------------------------------------

def test_workshop_preview_is_separate_and_switches_with_selection(app, monkeypatch) -> None:
    app.progress["unlocked"] = 12
    app.progress["sparks"] = 999
    app.progress["owned_weapons"] = list(progression.WEAPON_ORDER)
    panel = workshop.WorkshopPanel(app)
    before = copy.deepcopy(app.progress)
    scene_before = app.scene
    panel.update(1 / 60)
    panel.draw(app.canvas)
    first = panel.preview.item_id
    assert isinstance(panel.preview, WorkshopPreview)
    assert workshop.PREVIEW_RECT.width > 100 and workshop.PREVIEW_RECT.height > 100
    assert panel.preview.sandbox is not None
    for tab in range(len(workshop.TAB_KEYS)):
        panel.tab = tab
        for row in range(len(panel.row_ids())):
            panel.row_index = row
            for _ in range(20):
                panel.update(1 / 60)
                panel.draw(app.canvas)
            if tab == 0 and panel.current_id() != "beam":
                assert panel.preview.sandbox is not None
    assert app.progress == before
    assert app.scene is scene_before
    panel.tab = 0
    panel.row_index = 0
    panel.update(1 / 60)
    panel.draw(app.canvas)
    assert panel.preview.sandbox.weapon == "impulse"
    panel.row_index = 1
    panel.update(1 / 60)
    panel.draw(app.canvas)
    assert panel.preview.sandbox.weapon == "fan"
    assert first != panel.preview.item_id


def test_preview_does_not_touch_progress_or_real_player_or_random(app) -> None:
    app.progress["unlocked"] = 12
    app.progress["sparks"] = 500
    app.progress["active_weapon"] = "lancet"
    snapshot = copy.deepcopy(app.progress)
    import random
    random.seed(12345)
    expected_random = random.random()
    random.seed(12345)
    preview = WorkshopPreview()
    items = (
        [("weapons", w) for w in progression.WEAPON_ORDER]
        + [("ship", u) for u in progression.UPGRADE_ORDER["ship"]]
        + [("station", u) for u in progression.UPGRADE_ORDER["station"]]
    )
    for tab, item in items:
        preview.set_item(tab, item, app.progress)
        for _ in range(60):
            preview.update(1 / 60, app.progress)
            preview.draw(app.canvas, workshop.PREVIEW_RECT, app.progress)
    assert random.random() == expected_random
    assert app.progress == snapshot


# ---------------------------------------------------------------------------
# Bosses: movement, teleport, vulnerable points / shields
# ---------------------------------------------------------------------------

def test_herder_short_lunge_recovery_and_weak_point(app) -> None:
    scene = _enter(app, "herder")
    boss = scene.boss
    boss.pos.update(960, 540)
    boss.attack_t = 99.0
    boss.dash_state = "idle"
    start = boss.pos.copy()
    boss._start_lunge_warn(scene)
    assert boss.dash_state == "warn"
    assert boss.dash_mode == "lunge"
    assert boss.dash_range <= 180.0
    saw_dash = False
    for _ in range(30):
        scene.update(1 / 60)
        if boss.dash_state == "dash":
            saw_dash = True
    assert saw_dash
    for _ in range(120):
        scene.update(1 / 60)
        if boss.weak_point_open:
            hp = boss.hp
            boss.damage(1, scene)
            assert boss.hp == hp - 2
            break
    else:
        pytest.fail("herder never entered recovery")
    moved = (boss.pos - start).length()
    assert 40.0 < moved < 240.0, "lunge must be short and sharp"
    boss.dash_state = "idle"
    boss._start_dash_warn(scene, 0.6)
    assert boss.dash_mode == "dash" and boss.dash_range == pytest.approx(380.0)


def test_harvester_long_sweep_crosses_arena_and_exposes_core(app) -> None:
    scene = _enter(app, "harvester")
    boss = scene.boss
    boss.pos.update(*A.ARENA_ANCHOR)
    scene.player.pos.update(*A.PLAYER_SPAWN)
    boss.attack_t = 99.0
    boss._start_sweep_warn(scene)
    assert boss.move_state == "sweep_warn"
    start = boss.sweep_start.copy()
    end = boss.sweep_end.copy()
    assert (end - start).length() > 400.0
    assert A.ARENA_BOUNDS.collidepoint(end)
    seen_states = set()
    for _ in range(240):
        scene.update(1 / 60)
        seen_states.add(boss.move_state)
        if boss.move_state == "sweep_recover":
            hp = boss.hp
            boss.damage(1, scene)
            assert boss.hp == hp - 2
            break
    assert {"sweep_warn", "sweep", "sweep_recover"} <= seen_states
    assert (boss.pos - start).length() > 350.0
    assert A.ARENA_BOUNDS.collidepoint(boss.pos)


def test_expanded_arena_player_movement_collisions_camera_and_bullet_range(app) -> None:
    assert A.ARENA_W > 1280 and A.ARENA_H > 720
    assert A.ARENA_BOUNDS == pygame.Rect(32, 32, 1856, 1016)
    assert A.ARENA_BOUNDS.width > 1232 and A.ARENA_BOUNDS.height > 672
    assert tuple(A.PLAYER_SPAWN) == (960, 880)
    scene = _enter(app, "harvester")
    player = scene.player
    bounds = A.ARENA_BOUNDS
    move_bounds = scene.arena_camera.player_bounds()
    for direction, axis, expected in (
        ("left", 0, move_bounds.left),
        ("right", 0, move_bounds.right),
        ("up", 1, move_bounds.top),
        ("down", 1, move_bounds.bottom),
    ):
        player.pos.update(*A.ARENA_ANCHOR)
        player.vel.update(0, 0)
        player.dash_t = 0.0
        keys = _keys(**{direction: True})
        for _ in range(140):
            player.update(1 / 30, keys, scene, pygame.Vector2(0, -1))
        assert player.pos[axis] == pytest.approx(expected, abs=0.01)
        assert A.ARENA_BOUNDS.collidepoint(player.pos)
        # The movement clamp is only the minimal HUD-safe inset: the hull
        # (not just the centre) stays clear of the HUD bands at the wall.
        assert move_bounds.left >= bounds.left + A.PLAYER_SHIP_HALF
        assert move_bounds.top >= bounds.top + A.PLAYER_SHIP_HALF
    # The player can use the full expanded space, including outside the boss zone.
    assert move_bounds.right > 1500.0
    assert move_bounds.bottom > 900.0
    assert not A.SHEPHERD_BOUNDS.collidepoint(move_bounds.right, move_bounds.bottom)
    # ...and the interior of the arena is not restricted at all.
    assert move_bounds.left < 200 and move_bounds.top < 260
    assert move_bounds.right > 1700 and move_bounds.bottom > 850
    # The player may also fly into the boss area to line up shots through the shield.
    player.pos.update(*A.SHEPHERD_BOUNDS.center)
    player.update(1 / 60, _keys(), scene, pygame.Vector2(0, -1))
    assert A.SHEPHERD_BOUNDS.collidepoint(player.pos)

    # Camera keeps the player framed and its view inside the expanded arena.
    cam = A.ArenaCamera(center=A.ARENA_ANCHOR, zoom=A.ARENA_ZOOM_BASE)
    cam.snap(center=A.ARENA_ANCHOR, zoom=A.ARENA_ZOOM_BASE, bounds=A.ARENA_BOUNDS)
    boss = pygame.Vector2(A.ARENA_ANCHOR)
    playable = cam.player_bounds(A.ARENA_ZOOM_MIN)
    for pos in (
        (playable.left, playable.top),
        (playable.right, playable.top),
        (playable.left, playable.bottom),
        (playable.right, playable.bottom),
        A.PLAYER_SPAWN,
        (playable.centerx, playable.top),
        (playable.left, A.PLAYER_SPAWN[1]),
    ):
        for _ in range(240):
            cam.update(1 / 60, pos, pygame.Vector2(), boss, A.ARENA_BOUNDS, "fight")
        rect = cam.view_rect()
        assert A.ARENA_BOUNDS.contains(rect)
        assert A.ARENA_ZOOM_MIN <= cam.zoom <= A.ARENA_ZOOM_BASE
        screen = cam.world_to_screen(pos)
        assert 0.0 <= screen.x <= S.WIDTH
        assert 0.0 <= screen.y <= S.HEIGHT
        assert screen.x >= A.HUD_SAFE_SIDE + A.PLAYER_SHIP_HALF * cam.zoom - 1.5
        assert screen.x <= S.WIDTH - A.HUD_SAFE_SIDE - A.PLAYER_SHIP_HALF * cam.zoom + 1.5
        assert screen.y >= A.HUD_SAFE_TOP + A.PLAYER_SHIP_HALF * cam.zoom - 1.5
        assert screen.y <= S.HEIGHT - A.HUD_SAFE_BOTTOM - A.PLAYER_SHIP_HALF * cam.zoom + 1.5

    # Shots reach across the bigger arena instead of dying at old screen edges.
    probe = Bullet(1500, 900, 200, 0)
    probe.update(1.0, A.ARENA_BOUNDS)
    assert probe.alive and probe.pos.x == pytest.approx(1700.0)
    probe.update(2.0, A.ARENA_BOUNDS)
    assert not probe.alive
    scene.bullets.clear()
    player.pos.update(*A.PLAYER_SPAWN)
    player.aim = (pygame.Vector2(*A.ARENA_ANCHOR) - player.pos).normalize()
    player.weapon = "impulse"
    player.fire(scene)
    shot = scene.bullets[-1]
    assert shot.vel.normalize().dot(player.aim) == pytest.approx(1.0, abs=1e-4)
    assert shot.life * shot.vel.length() > (
        pygame.Vector2(*A.PLAYER_SPAWN) - pygame.Vector2(*A.ARENA_ANCHOR)
    ).length()


def test_shepherd_stays_in_bounded_zone_and_teleports_only_inside(app) -> None:
    scene = _enter(app, "shepherd")
    boss = scene.boss
    zone = A.SHEPHERD_BOUNDS
    assert zone == pygame.Rect(410, 260, 1100, 560)
    assert A.ARENA_BOUNDS.contains(zone)
    assert zone.width < A.ARENA_W * 0.60 and zone.height < A.ARENA_H * 0.55
    assert zone.left > A.ARENA_BOUNDS.left + 300
    assert zone.top > A.ARENA_BOUNDS.top + 180
    inner = zone.inflate(-2 * boss.radius - 16, -2 * boss.radius - 16)

    boss.entering = False
    boss.attack_t = 999.0
    boss.guard_70_used = True
    boss.guard_35_used = True
    # Free movement inside its own bounded area (no zigzag/teleport tricks).
    samples = []
    for _ in range(900):
        scene.update(1 / 60)
        samples.append((boss.pos.x, boss.pos.y))
    assert all(inner.collidepoint(x, y) for x, y in samples)
    xs = [p[0] for p in samples]
    ys = [p[1] for p in samples]
    assert max(xs) - min(xs) > 140.0
    assert max(ys) - min(ys) > 100.0

    # Teleporting in every phase lands inside the zone, away from its corners,
    # never in the arena corners and never on top of the player.
    for phase, player_pos in (
        (1, (40, 40)),
        (1, (960, 540)),
        (2, (1880, 1040)),
        (2, (960, 1040)),
        (3, (40, 540)),
        (3, (960, 540)),
    ):
        boss.phase = phase
        boss.invuln_t = 0.0
        boss.phase_shift_t = 0.0
        boss.attack_t = 999.0
        boss.teleport_state = "idle"
        boss.teleport_count = 0
        boss.orbit_center.update(*zone.center)
        boss.orbit_angle = 0.0
        boss.pos.update(*zone.center)
        scene.player.pos.update(*player_pos)
        old = boss.pos.copy()
        boss._start_teleport(scene)
        landed = False
        for _ in range(90):
            scene.update(1 / 60)
            if boss.teleport_state == "idle" and boss.teleport_count >= 1:
                landed = True
                break
        assert landed and boss.teleport_count == 1
        assert boss.visible and boss.targetable
        assert inner.collidepoint(boss.pos), (phase, player_pos, tuple(boss.pos))
        assert (boss.pos - old).length() > 150.0
        assert (boss.pos - scene.player.pos).length() > 120.0
        # Far from every arena corner (no inaccessible corner camping).
        for corner in (
            (A.ARENA_BOUNDS.left, A.ARENA_BOUNDS.top),
            (A.ARENA_BOUNDS.right, A.ARENA_BOUNDS.top),
            (A.ARENA_BOUNDS.left, A.ARENA_BOUNDS.bottom),
            (A.ARENA_BOUNDS.right, A.ARENA_BOUNDS.bottom),
        ):
            assert (boss.pos - pygame.Vector2(corner)).length() > 350.0


def test_shepherd_shield_absent_phase1_present_phase2_phase3_and_aperture(app) -> None:
    scene = _enter(app, "shepherd")
    boss = scene.boss
    boss.entering = False
    boss.invuln_t = 0.0
    boss.phase_shift_t = 0.0
    boss.attack_t = 999.0
    boss.guard_70_used = True
    boss.guard_35_used = True
    # Phase 1: no shield at all, damage lands from any direction.
    assert boss.phase == 1
    assert not boss.shield_active
    boss.shield_angle = 0.0
    boss._tick_shield(0.25)
    assert boss.shield_angle == pytest.approx(0.0)
    hp = boss.hp
    boss.damage(3, scene, hit_pos=(boss.pos.x - boss.radius + 1, boss.pos.y))
    assert boss.hp == hp - 3

    # Phase 2: shield appears with a rotating aperture.
    boss.hp = int(boss.max_hp * 0.66)
    scene.update(1 / 60)
    assert boss.phase == 2
    assert boss.shield_active
    boss.invuln_t = 0.0
    boss.phase_shift_t = 0.0
    boss.attack_t = 999.0
    boss.shield_angle = 0.0
    hp = boss.hp
    boss.damage(3, scene, hit_pos=(boss.pos.x - boss.radius + 1, boss.pos.y))
    assert boss.hp == hp, "shield must absorb hits outside the aperture"
    assert boss.shield_flash_t > 0.0
    boss.damage(3, scene, hit_pos=(boss.pos.x + boss.radius - 1, boss.pos.y))
    assert boss.hp == hp - 3, "hits through the aperture must damage"
    angle = boss.shield_angle
    boss._tick_shield(0.2)
    assert boss.shield_angle != pytest.approx(angle)
    assert (boss.shield_angle - angle) % math.tau == pytest.approx(1.55 * 0.2, abs=1e-4)

    # Phase 3: shield and aperture remain, rotating faster.
    boss.hp = int(boss.max_hp * 0.33)
    scene.update(1 / 60)
    assert boss.phase == 3
    assert boss.shield_active
    assert any(p.kind == "triple" for p in scene.pickups)
    boss.invuln_t = 0.0
    boss.phase_shift_t = 0.0
    boss.attack_t = 999.0
    boss.shield_angle = 0.0
    hp = boss.hp
    boss.damage(3, scene, hit_pos=(boss.pos.x - boss.radius + 1, boss.pos.y))
    assert boss.hp == hp
    boss.damage(3, scene, hit_pos=(boss.pos.x + boss.radius - 1, boss.pos.y))
    assert boss.hp == hp - 3
    angle = boss.shield_angle
    boss._tick_shield(0.2)
    assert (boss.shield_angle - angle) % math.tau == pytest.approx(1.85 * 0.2, abs=1e-4)

    # Freeze orbit motion for deterministic projectile checks.
    boss._move = lambda dt, ctx: None
    boss.hp = int(boss.max_hp * 0.40)  # keeps the current phase (no downgrade)
    for phase in (2, 3):
        boss.phase = phase
        boss.invuln_t = 0.0
        boss.phase_shift_t = 0.0
        boss.attack_t = 999.0
        boss.teleport_state = "idle"
        boss.teleport_count = 0
        boss._start_teleport(scene)
        landed = False
        for _ in range(90):
            scene.player.pos.update(*A.PLAYER_SPAWN)
            scene.update(1 / 60)
            if boss.teleport_state == "idle" and boss.teleport_count >= 1:
                landed = True
                break
        assert landed and boss.teleport_count == 1
        assert A.SHEPHERD_BOUNDS.collidepoint(boss.pos)
        assert boss.visible and boss.targetable
        assert boss.shield_active, "shield must work after teleport in phase 2/3"
        boss.invuln_t = 0.0
        boss.phase_shift_t = 0.0
        boss.attack_t = 999.0
        # Real projectile collision through the aperture (shield points right).
        boss.shield_angle = 0.0
        hp = boss.hp
        scene.bullets = [Bullet(boss.pos.x + boss.radius + 1, boss.pos.y, 0, 0,
                                friendly=True, damage=1)]
        scene.collide()
        assert boss.hp == hp - 1, (phase, "projectile through aperture")
        # Opposite side is blocked by the shield.
        hp = boss.hp
        scene.bullets = [Bullet(boss.pos.x - boss.radius - 1, boss.pos.y, 0, 0,
                                friendly=True, damage=1)]
        scene.collide()
        assert boss.hp == hp, (phase, "shield must block opposite side")
        # Rotate the shield by pi: the opening moves to the left.
        boss.shield_angle = math.pi
        hp = boss.hp
        scene.bullets = [Bullet(boss.pos.x - boss.radius - 1, boss.pos.y, 0, 0,
                                friendly=True, damage=1)]
        scene.collide()
        assert boss.hp == hp - 1, (phase, "rotated aperture must be usable")


def test_all_bosses_keep_existing_attacks_and_phases() -> None:
    h = Harvester()
    h.phase = 1
    c1 = h._cycle()
    h.phase = 2
    c2 = h._cycle()
    for move in ("seed_fan", "aimed_fan", "ring", "summon"):
        assert move in c1 and move in c2
    assert "sweep" in c1 and "sweep" in c2
    s = Shepherd()
    for phase in (1, 2, 3):
        s.phase = phase
        cycle = s._cycle()
        assert "aimed_fan" in cycle and "ring" in cycle and "summon" in cycle
        assert "teleport" in cycle
    s.phase = 2
    assert "ray_lance" in s._cycle() and "spiral" in s._cycle()
    s.phase = 3
    assert "ray_lance" in s._cycle() and "spiral" in s._cycle()
    hd = Herder()
    hd.phase = 1
    assert "fan" in hd._cycle() and "ring" in hd._cycle() and "dash_charge" in hd._cycle()
    hd.phase = 2
    assert "summon" in hd._cycle() and "fan" in hd._cycle()
    assert "lunge" in hd._cycle()


# ---------------------------------------------------------------------------
# Progression and economy
# ---------------------------------------------------------------------------

def test_weapon_unlock_schedule_follows_first_chapter_plan() -> None:
    p = copy.deepcopy(save_mod.DEFAULTS)
    p["sparks"] = 10000
    expected = {
        "impulse": 1,
        "fan": 3,
        "lancet": 5,
        "plasma": 7,
    }
    for weapon, unlock in expected.items():
        assert progression.WEAPONS[weapon].unlock_watch == unlock
    p["unlocked"] = 1
    assert progression.weapon_unlocked(p, "impulse")
    assert not progression.weapon_unlocked(p, "fan")
    assert progression.buy_weapon(p, "fan") is False
    p["unlocked"] = 3
    assert progression.buy_weapon(p, "fan") is True
    assert progression.weapon_unlocked(p, "lancet") is False
    p["unlocked"] = 5
    assert progression.buy_weapon(p, "lancet") is True
    p["unlocked"] = 7
    assert progression.buy_weapon(p, "plasma") is True


def test_catalog_cost_requires_choices_and_has_no_permanent_triple() -> None:
    assert "triple_beam" not in progression.UPGRADES["ship"]
    assert progression.TOTAL_WEAPON_COST == 520
    assert progression.TOTAL_SHIP_COST == 1260
    assert progression.TOTAL_CATALOG_COST > 1800
    p = copy.deepcopy(save_mod.DEFAULTS)
    progression.sanitize_profile(p)
    p["sparks"] = 130
    assert progression.buy_upgrade(p, "ship", "triple_beam") is False
    assert progression.upgrade_level(p, "ship", "triple_beam") == 0
    assert "universal_triple" not in progression.ship_stats(p)
    # Normal upgrades still buy and reset correctly.
    assert progression.buy_upgrade(p, "ship", "armor") is True
    assert progression.upgrade_level(p, "ship", "armor") == 1
    progression.reset_workshop(p)
    assert progression.upgrade_level(p, "ship", "armor") == 0


def test_economy_income_supports_planned_weapon_introductions() -> None:
    income = {1: 37, 2: 57, 3: 70, 4: 123, 5: 95, 6: 99, 7: 112,
              8: 154, 9: 168, 10: 144, 11: 153, 12: 203}
    prices = {w: progression.WEAPONS[w].price for w in ("fan", "lancet", "plasma")}

    def cumulative(until):
        return sum(income[w] for w in range(1, until + 1))

    assert cumulative(2) >= prices["fan"]
    assert cumulative(4) - prices["fan"] >= prices["lancet"]
    assert cumulative(6) - prices["fan"] - prices["lancet"] >= prices["plasma"]
    assert sum(income.values()) < progression.TOTAL_CATALOG_COST
    assert sum(income[w] for w in range(1, 7)) < progression.TOTAL_CATALOG_COST * 0.35


# ---------------------------------------------------------------------------
# Windowed display, ESC behaviour, credits and environments
# ---------------------------------------------------------------------------

def test_launch_uses_framed_window_filling_desktop(tmp_path, monkeypatch) -> None:
    from conftest import SilentAudio

    monkeypatch.setattr(app_mod, "Audio", SilentAudio)
    monkeypatch.setattr(app_mod.App, "_desktop_size", lambda self: (1920, 1080))
    calls = []
    real_set_mode = pygame.display.set_mode

    def spy_set_mode(size, flags=0, *args, **kwargs):
        calls.append((size, flags))
        return real_set_mode(size, flags, *args, **kwargs)

    monkeypatch.setattr(app_mod.pygame.display, "set_mode", spy_set_mode)
    application = app_mod.App(scale=None, headless=True, save_path=str(tmp_path / "s.json"))
    try:
        assert application.fullscreen is False
        assert calls, "App must create a real window surface"
        size, flags = calls[0]
        assert not (flags & pygame.FULLSCREEN)
        assert flags & pygame.RESIZABLE
        assert size == app_mod.compute_initial_window_size(1920, 1080)
        assert size[0] >= int(1920 * 0.95) and size[1] >= int(1080 * 0.80)
        assert application.window.get_size() == size
        assert application.canvas.get_size() == (S.WIDTH, S.HEIGHT)
    finally:
        pygame.quit()


def test_real_desktop_launch_auto_maximises_window(tmp_path, monkeypatch) -> None:
    from conftest import SilentAudio

    monkeypatch.setattr(app_mod, "Audio", SilentAudio)
    monkeypatch.setattr(app_mod.App, "_desktop_size", lambda self: (1024, 768))
    called = []
    monkeypatch.setattr(app_mod.App, "_maximise_window", lambda self: called.append(True))
    application = app_mod.App(scale=None, headless=False, save_path=str(tmp_path / "s.json"))
    try:
        assert called == [True]
        assert application.fullscreen is False
        assert application.window.get_size()[0] >= int(1024 * 0.95)
    finally:
        pygame.quit()


@pytest.mark.parametrize(
    "size",
    [(1920, 1080), (1920, 1200), (1680, 1050), (2560, 1080), (1024, 768), (1512, 944)],
)
def test_presentation_fills_window_without_black_bars_or_blur(app, size) -> None:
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
    w, h = size
    app.window = pygame.Surface(size)
    app.scene.draw(app.canvas)
    real_smooth = pygame.transform.smoothscale

    def _no_smooth(*a, **k):
        raise AssertionError("present must not blur the pixel art")

    pygame.transform.smoothscale = _no_smooth
    try:
        app.present()
    finally:
        pygame.transform.smoothscale = real_smooth
    r = app.view_rect
    assert r.width <= w and r.height <= h
    assert abs(r.centerx - w // 2) <= 1 and abs(r.centery - h // 2) <= 1
    assert r.width / r.height == pytest.approx(S.WIDTH / S.HEIGHT, rel=0.01)
    assert app.canvas.get_size() == (S.WIDTH, S.HEIGHT)
    tl = app.window_to_canvas((r.left, r.top))
    br = app.window_to_canvas((r.right, r.bottom))
    assert tl == pytest.approx((0.0, 0.0), abs=0.05)
    assert br == pytest.approx((float(S.WIDTH), float(S.HEIGHT)), abs=0.05)
    wx, wy = app.canvas_to_window((123.5, 77.25))
    assert app.window_to_canvas((wx, wy)) == pytest.approx((123.5, 77.25), abs=0.001)
    for px, py in (
        (0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1),
        (w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2),
        (w // 2, h // 2),
    ):
        assert app.window.get_at((px, py))[:3] == (10, 200, 30), (size, px, py)


def test_no_in_game_small_window_or_fullscreen_toggle(app) -> None:
    app.start_watch(1, intro=False)
    _advance(app, 0.3)
    size_before = app.window.get_size()
    assert app.fullscreen is False
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11))
    assert app.fullscreen is False
    assert app.window.get_size() == size_before
    app.toggle_fullscreen()
    assert app.fullscreen is False
    assert app.window.get_size() == size_before


def _press_escape(app) -> None:
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert app.running is True


def test_escape_never_exits_and_acts_by_context(app) -> None:
    # Title sub-screens: ESC closes the current section, never the app.
    assert isinstance(app.scene, scenes.TitleScene)
    title = app.scene
    title.help_open = True
    _press_escape(app)
    assert title.help_open is False
    title.settings_open = True
    _press_escape(app)
    assert title.settings_open is False
    title.confirm_new_game = True
    _press_escape(app)
    assert title.confirm_new_game is False
    _press_escape(app)
    assert isinstance(app.scene, scenes.TitleScene) and app.running is True

    # Workshop ESC returns to the menu.
    ws = workshop.WorkshopScene(app)
    app.scene = ws
    ws.on_enter()
    _press_escape(app)
    assert isinstance(app.scene, scenes.TitleScene) and app.running is True

    # Gameplay ESC pauses/resumes instead of quitting.
    app.start_watch(1, intro=False)
    _advance(app, 0.3)
    play = app.scene
    play.state = "play"
    _press_escape(app)
    assert play.paused is True and app.running is True
    _press_escape(app)
    assert play.paused is False and app.running is True

    # Cutscene ESC skips the scene via its callback.
    skipped = []
    cut = scenes.CutsceneScene(app, story.PROLOGUE[:1], lambda: skipped.append(True))
    app.scene = cut
    _press_escape(app)
    assert skipped == [True] and app.running is True

    # Credits ESC skips, then returns to the title.
    app.show_credits()
    _advance(app, 0.5)
    assert isinstance(app.scene, scenes.CreditsScene)
    _press_escape(app)
    assert app.scene.finished is True and app.running is True
    _press_escape(app)
    assert isinstance(app.scene, scenes.TitleScene) and app.running is True

    # Game over ESC returns to the menu.
    app.scene = scenes.GameOverScene(app, "hull", {})
    app.scene.on_enter()
    _press_escape(app)
    assert isinstance(app.scene, scenes.TitleScene) and app.running is True

    # Level selector ESC returns to the title.
    selector = level_select.LevelSelectScene(app)
    app.scene = selector
    _press_escape(app)
    assert isinstance(app.scene, scenes.TitleScene) and app.running is True

    # Intermission ESC/Q goes to the menu, not out of the app.
    app.last_watch_summary = {"watch": 1, "score": 10, "shards": 0, "sparks": 0}
    inter = intermission.IntermissionScene(
        app, 1, on_continue=lambda: app._continue_between_watches(1),
    )
    app.scene = inter
    inter.on_enter()
    _press_escape(app)
    assert isinstance(app.scene, scenes.TitleScene) and app.running is True

    # Station ESC pauses/resumes rather than closing the game.
    st = station.DayShiftScene(app, 1, 5, briefing=False)
    app.scene = st
    st.state = "play"
    _press_escape(app)
    assert st.paused is True and app.running is True
    _press_escape(app)
    assert st.paused is False and app.running is True


def test_credits_include_author_technologies_and_reduced_speed() -> None:
    joined = "\n".join(text for text, _ in story.CREDITS)
    assert "L1TeRaL" in joined
    assert "ЭХО-7" in joined
    assert "PYTHON" in joined.upper() and "PYGAME" in joined.upper()
    assert "БЛАГОДАРНОСТИ" in joined
    old_ratio = 22.0 / 360.0
    assert scenes.CreditsScene.CRAWL_SPEED_RATIO == pytest.approx(old_ratio * 0.7)
    assert scenes.CreditsScene.SPEED_SCALE == pytest.approx(0.7)


def test_credits_reworked_scale_width_perspective_and_no_clipping(app) -> None:
    C = scenes.CreditsScene
    assert 0.10 <= C.VANISH_Y_RATIO < 0.25, "vanishing point must move higher"
    assert C.NEAR_OFFSET_RATIO > 0.09
    assert C.ZOOM > 1.45, "stronger approach magnification"
    assert C.BODY_FONT_SCALE >= 2 and C.HEAD_FONT_SCALE >= 3
    app.show_credits()
    _advance(app, 0.5)
    scene = app.scene
    assert isinstance(scene, scenes.CreditsScene)
    assert scene.vanish_y < S.HEIGHT * 0.25
    max_scale = C.ZOOM * (S.HEIGHT - 0.5 - scene.vanish_y) / scene.near_k
    widths = [line.get_width() * max_scale for line in scene._line_surfaces]
    assert len(widths) >= 24
    # Larger, wider text still never clips horizontally at the near edge.
    assert max(widths) <= S.WIDTH - 4
    assert widths[0] >= S.WIDTH * 0.88, "opening title fills most of the width"
    assert widths[1] >= S.WIDTH * 0.65, "second heading is wider than the old block"
    # Early visible line is large and near the edges, then shrinks toward vanish.
    title = scene._line_surfaces[0]
    surf1 = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
    surf1.fill((0, 0, 0, 0))
    scene.scroll = 0.30 * scene.depth_span
    assert scene._draw_crawl_line(surf1, title, scene.offsets[0]) == pytest.approx(1.30, abs=1e-6)
    bbox1 = surf1.get_bounding_rect()
    assert bbox1.width >= int(S.WIDTH * 0.85)
    assert bbox1.left > 0 and bbox1.right < S.WIDTH
    assert bbox1.top >= 0 and bbox1.bottom <= S.HEIGHT

    surf2 = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
    surf2.fill((0, 0, 0, 0))
    scene.scroll = 0.90 * scene.depth_span
    assert scene._draw_crawl_line(surf2, title, scene.offsets[0]) == pytest.approx(1.90, abs=1e-6)
    bbox2 = surf2.get_bounding_rect()
    assert bbox2.width < bbox1.width
    assert bbox2.height < bbox1.height
    assert bbox2.centery < bbox1.centery
    assert bbox2.left > 0 and bbox2.right < S.WIDTH
    # Scrolling completes; the final skip/end flow still works.
    scene.draw(app.canvas)
    scene.scroll = scene.finish_scroll + 1.0
    scene.update(1 / 60)
    assert scene.finished is True


def test_credits_skip_and_end_transition(app) -> None:
    app.show_credits()
    _advance(app, 0.5)
    assert isinstance(app.scene, scenes.CreditsScene)
    app.scene.draw(app.canvas)
    app.scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert app.scene.finished
    app.scene.draw(app.canvas)
    app.scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    _advance(app, 0.5)
    assert isinstance(app.scene, scenes.TitleScene)


def test_graphics_quality_assets_and_resolution_independence(app) -> None:
    from game import art

    # HD procedural sprites keep their native proportions and detail caches.
    ship = art.ship_aimed(90)
    assert ship.get_width() >= 24 and ship.get_height() >= 20
    assert ship.get_width() / ship.get_height() < 2.5
    assert art.ship_aimed(90) is ship
    # Every major scene renders at the native HD canvas without errors.
    for scene in (
        scenes.TitleScene(app),
        PlayScene(app, LEVEL_BY_INDEX[1]),
        scenes.PlayScene(app, LEVEL_BY_INDEX[9]),
        scenes.CreditsScene(app, {"score": 1, "shards": 2, "kills": 3}),
    ):
        scene.draw(app.canvas)
        assert app.canvas.get_size() == (S.WIDTH, S.HEIGHT)
    # Window presentation across resolutions uses crisp nearest-neighbour
    # scaling and keeps the canvas/collision space untouched.
    app.pixel_perfect = False
    for size in ((1280, 720), (1600, 900), (2560, 1440), (1920, 1200), (1024, 768)):
        app.window = pygame.Surface(size)
        app.window.fill((0, 0, 0))
        app.scene = scenes.TitleScene(app)
        app.scene.draw(app.canvas)
        app.present()
        assert app.window.get_size() == size
        assert app.canvas.get_size() == (S.WIDTH, S.HEIGHT)
        corners = [
            app.window.get_at((0, 0))[:3],
            app.window.get_at((size[0] - 1, 0))[:3],
            app.window.get_at((0, size[1] - 1))[:3],
            app.window.get_at((size[0] - 1, size[1] - 1))[:3],
        ]
        assert all(c != (0, 0, 0) for c in corners), (size, corners)


def test_environment_varied_per_watch_cached_and_drawn(app) -> None:
    envs = [environment.get_environment(i) for i in range(1, 13)]
    assert len({id(environment.get_environment(i)) for i in range(1, 13)}) == 12
    signatures = set()
    for env in envs:
        data = pygame.image.tobytes(env._back, "RGBA")
        signatures.add(hash(data))
    assert len(signatures) >= 8, "watches must not all share the same backdrop"
    assert all(not env._asteroids or len(env._asteroids) <= 10 for env in envs)
    for index in range(1, 13):
        scene = PlayScene(app, LEVEL_BY_INDEX[index])
        scene.state = "play"
        scene.draw(app.canvas)


def test_regression_core_mechanics_still_work(app) -> None:
    player = Player()
    player.add_powerup("shield")
    assert player.shield > 0
    player.add_powerup("rapid")
    player.add_powerup("triple")
    player.add_powerup("repair")
    assert player.rapid_t > 0 and player.triple_t > 0
    scene = PlayScene(app, LEVEL_BY_INDEX[1])
    app.scene = scene
    scene.state = "play"
    large = Meteor(200, "large")
    large.pos.update(200, 150)
    scene.meteors = [large]
    large.damage(3, scene)
    assert len([m for m in scene.meteors if m.size == "medium"]) == 2
    scene.enemies.clear()
    elite = make_enemy("seeker", 200, 1.0, elite="splitter")
    scene.enemies = [elite]
    elite.damage(99, scene)
    assert any(e.kind == "fragment" for e in scene.enemies)
    frag = next(e for e in scene.enemies if e.kind == "fragment")
    before_kills = scene.kills
    frag.damage(10, scene)
    assert not frag.alive and scene.kills == before_kills + 1
