"""FR-5 / FR-6 tests: weapons, projectiles, switching, HUD and ship modules."""
from __future__ import annotations

import math

import pygame
import pytest

from game import font, progression, scenes, settings as S
from game.entities import Bullet, Meteor, Player
from game.fx import Fx
from game.scenes import PlayScene
from game.waves import LEVEL_BY_INDEX


class Ctx:
    def __init__(self, player: Player | None = None) -> None:
        self.fx = Fx()
        self.bullets: list[Bullet] = []
        self.player = player or Player()
        self.sounds: list[str] = []

    def sfx(self, name: str, volume: float = 0.55) -> None:
        self.sounds.append(name)


class DummyTarget:
    def __init__(self, x: float, y: float, radius: int = 8, hp: int = 99) -> None:
        self.pos = pygame.Vector2(x, y)
        self.radius = radius
        self.hp = hp
        self.alive = True
        self.hits = 0
        self.total_damage = 0
        self.contact_damage = 0

    def damage(self, amount: int, ctx) -> None:
        self.hits += 1
        self.total_damage += amount
        self.hp -= amount
        if self.hp <= 0:
            self.alive = False


def _keys(**overrides) -> dict:
    keys = {
        "left": False, "right": False, "up": False, "down": False,
        "fire": False, "focus": False, "dash": False,
    }
    keys.update(overrides)
    return keys


def _key(target, key: int) -> None:
    target.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))


def _directions(bullets: list[Bullet], base=(0.0, -1.0)) -> list[float]:
    base_v = pygame.Vector2(base)
    angles = []
    for b in bullets:
        v = b.vel.normalize()
        angles.append(math.degrees(math.atan2(base_v.cross(v), base_v.dot(v))))
    angles.sort()
    return angles


def _scene(app, level: int = 1, **progress) -> PlayScene:
    app.progress.update(progress)
    scene = PlayScene(app, LEVEL_BY_INDEX[level])
    app.scene = scene
    scene.state = "play"
    scene.spawner.stopped = True
    return scene


# ---------------------------------------------------------------------------
# Player firing, stats and pickups (FR-5.1–FR-5.4)
# ---------------------------------------------------------------------------

def test_player_defaults_keep_classic_impulse_shot() -> None:
    player = Player()
    assert player.weapon == "impulse"
    assert player.fire_rate_mult == 1.0
    assert player.bullet_speed_mult == 1.0
    assert player.dash_cooldown_mult == 1.0
    assert player.shield_cap == 2
    assert player.shield == 0
    ctx = Ctx(player)
    player.pos.update(320, 250)
    player.fire(ctx)
    assert player.fire_t == pytest.approx(S.FIRE_COOLDOWN)
    assert len(ctx.bullets) == 1
    bullet = ctx.bullets[0]
    assert bullet.kind == "basic"
    assert bullet.damage == S.BULLET_DAMAGE == 1
    assert bullet.pierce == 0
    assert bullet.radius == 2
    assert bullet.life == pytest.approx(2.4)
    assert bullet.vel.y == pytest.approx(-S.BULLET_SPEED)
    assert ctx.sounds == ["shoot"]


@pytest.mark.parametrize(
    "weapon,pellets,cooldown,speed,damage,pierce,splash,life",
    [
        ("impulse", 1, 0.155, 717, 1, 0, 0, 2.4),
        ("fan", 3, 0.34, 717, 1, 0, 0, 2.4),
        ("lancet", 1, 0.19, 740, 2, 2, 0, 2.4),
        ("plasma", 1, 0.66, 360, 2, 0, 64.8, 1.5),
    ],
)
def test_weapon_catalog_shapes_fire_as_specified(
    weapon, pellets, cooldown, speed, damage, pierce, splash, life
) -> None:
    player = Player(weapon=weapon)
    ctx = Ctx(player)
    player.pos.update(320, 250)
    player.aim = pygame.Vector2(0, -1)
    player.fire(ctx)
    assert player.fire_t == pytest.approx(cooldown)
    assert len(ctx.bullets) == pellets
    for b in ctx.bullets:
        assert b.damage == damage
        assert b.pierce == pierce
        assert b.splash_radius == splash
        assert b.life == pytest.approx(life)
        assert b.vel.length() == pytest.approx(speed)
        if weapon == "plasma":
            assert b.kind == "plasma"
            assert b.radius == 5
            assert b.direct_damage == 0
        else:
            assert b.kind == "basic"
    if weapon == "fan":
        # Base triple shot: three parallel rays straight along the aim.
        assert _directions(ctx.bullets) == pytest.approx([0.0, 0.0, 0.0], abs=1e-4)
        xs = sorted(round(b.pos.x, 2) for b in ctx.bullets)
        assert len(set(xs)) == 3
    else:
        assert _directions(ctx.bullets) == pytest.approx([0.0], abs=1e-4)


@pytest.mark.parametrize(
    "weapon,expected",
    [
        ("impulse", [-11.0, 0.0, 11.0]),
        ("fan", [-11.0, 0.0, 0.0, 0.0, 11.0]),
        ("lancet", [-11.0, 0.0, 11.0]),
        ("plasma", [-11.0, 0.0, 11.0]),
    ],
)
def test_triple_pickup_patterns_per_weapon(weapon, expected) -> None:
    player = Player(weapon=weapon)
    ctx = Ctx(player)
    player.pos.update(300, 240)
    player.aim = pygame.Vector2(1, 0)
    player.triple_t = 2.0
    player.fire(ctx)
    assert len(ctx.bullets) == len(expected)
    assert _directions(ctx.bullets, base=(1.0, 0.0)) == pytest.approx(expected, abs=1e-4)
    spec = progression.WEAPONS[weapon]
    if weapon == "fan":
        # Base triple keeps three parallel lanes; the two buff rays start on
        # the extreme lanes and fan 11 degrees beyond them (five rays, not 9).
        spacing = spec.parallel_spacing
        ys = sorted(round(b.pos.y - 240.0, 2) for b in ctx.bullets)
        assert ys == pytest.approx(
            [-spacing, -spacing, 0.0, spacing, spacing], abs=0.01
        )
    for b in ctx.bullets:
        assert b.damage == spec.damage
        assert b.pierce == spec.pierce
        assert b.splash_radius == pytest.approx(spec.splash_radius)
        assert b.vel.length() == pytest.approx(spec.speed)
        if weapon == "plasma":
            assert b.kind == "plasma"
        else:
            assert b.kind == "basic"


@pytest.mark.parametrize(
    "weapon,rapid_cd",
    [("impulse", 0.099), ("fan", 0.22), ("lancet", 0.122), ("plasma", 0.42)],
)
def test_rapid_fire_speeds_every_weapon(weapon, rapid_cd) -> None:
    player = Player(weapon=weapon)
    ctx = Ctx(player)
    player.rapid_t = 1.0
    player.fire(ctx)
    assert player.fire_t == pytest.approx(rapid_cd)


@pytest.mark.parametrize("weapon", progression.WEAPON_ORDER)
def test_weapon_module_scales_rate_and_speed_only(weapon) -> None:
    base = Player(weapon=weapon)
    boosted = Player(weapon=weapon, fire_rate_mult=1.15, bullet_speed_mult=1.15)
    ctx_a, ctx_b = Ctx(base), Ctx(boosted)
    base.fire(ctx_a)
    boosted.fire(ctx_b)
    assert boosted.fire_t == pytest.approx(base.fire_t / 1.15)
    for a, b in zip(ctx_a.bullets, ctx_b.bullets):
        assert b.vel.length() == pytest.approx(a.vel.length() * 1.15)
        assert b.damage == a.damage
        assert b.pierce == a.pierce
        assert b.splash_radius == a.splash_radius
        assert b.radius == a.radius
        assert b.life == pytest.approx(a.life)


def test_player_shield_cap_start_and_dash_cooldown_multiplier() -> None:
    player = Player(shield_cap=5, start_shield=3, dash_cooldown_mult=0.7)
    assert player.shield == 3 and player.shield_cap == 5
    player.add_powerup("shield")
    assert player.shield == 4
    player.add_powerup("shield")
    assert player.shield == 5
    player.add_powerup("shield")
    assert player.shield == 5

    ctx = Ctx(player)
    player.update(1 / 60, _keys(dash=True), ctx)
    assert player.dash_cd == pytest.approx(S.PLAYER_DASH_COOLDOWN * 0.7)


def test_heal_stops_at_armored_max_hull() -> None:
    player = Player()
    player.max_hull = 145
    player.hull = 120
    player.add_powerup("repair")
    assert player.hull == 145
    player.hull = 20
    player.add_powerup("repair")
    assert player.hull == 50


# ---------------------------------------------------------------------------
# Collision rules: pierce and plasma (FR-5.2)
# ---------------------------------------------------------------------------

def test_lancet_pierces_three_targets_once_each(app) -> None:
    scene = _scene(app)
    targets = [DummyTarget(320, 100 + i * 4, hp=99) for i in range(4)]
    scene.enemies = targets
    bullet = Bullet(
        320, 102, 0, 0, damage=2, pierce=2,
    )
    scene.bullets = [bullet]
    scene.collide()
    assert [t.hits for t in targets] == [1, 1, 1, 0]
    assert [t.total_damage for t in targets] == [2, 2, 2, 0]
    assert not bullet.alive
    # Same targets remain in the hitbox: a still-live piercing bolt cannot
    # damage any of them twice.
    bullet2 = Bullet(320, 102, 0, 0, damage=2, pierce=2)
    bullet2.hit_ids.update(id(t) for t in targets[:2])
    scene.enemies = targets[:2] + [DummyTarget(320, 102, hp=99)]
    scene.bullets = [bullet2]
    scene.collide()
    assert targets[0].hits == 1 and targets[1].hits == 1
    assert scene.enemies[-1].hits == 1
    assert bullet2.alive  # used only one of its three allowed hits


def test_basic_bullet_stops_on_first_target(app) -> None:
    scene = _scene(app)
    targets = [DummyTarget(320, 100), DummyTarget(320, 100)]
    scene.enemies = targets
    bullet = Bullet(320, 100, 0, -100)
    scene.bullets = [bullet]
    scene.collide()
    assert targets[0].hits == 1 and targets[0].total_damage == 1
    assert targets[1].hits == 0
    assert not bullet.alive


def test_plasma_contact_explodes_without_direct_damage_or_friendly_fire(app) -> None:
    scene = _scene(app)
    scene.player.pos.update(320, 290)
    contact = DummyTarget(100, 100, radius=7)
    near = DummyTarget(135, 100, radius=7)   # 35 px from blast: hit
    far = DummyTarget(137, 100, radius=7)    # 37 px from blast: spared
    scene.enemies = [contact, near, far]
    hostile = Bullet(100, 100, 0, 100, friendly=False, damage=8)
    scene.bullets = [hostile, Bullet(100, 100, 0, 0, damage=2, kind="plasma",
                                    radius=5, life=1.5, splash_radius=36)]
    hull_before = scene.player.hull
    scene.collide()
    # Ordinary hostile units are vaporised by the plasma blast in this build.
    assert contact.total_damage == 99 and contact.hits == 1
    assert near.total_damage == 99 and near.hits == 1
    assert far.hits == 0
    assert scene.player.hull == hull_before
    assert hostile.alive  # blasts never clear hostile bullets
    assert not any(b.alive and b.kind == "plasma" for b in scene.bullets)
    assert any(r.r1 == 36 for r in scene.fx.rings)


def test_plasma_expires_at_life_and_shatters_large_without_children(app) -> None:
    scene = _scene(app)
    scene.enemies = [DummyTarget(200, 220, hp=99), DummyTarget(200, 257, hp=99)]
    large = Meteor(200, "large")
    large.pos.update(200, 200)
    large.hp = 1  # plasma shatters it regardless of remaining HP
    scene.meteors = [large]
    plasma = Bullet(200, 200, 0, 0, damage=2, kind="plasma", radius=5,
                    life=1.5, splash_radius=36)
    scene.bullets = [plasma]
    scene.update_bullets(1.5)
    assert not scene.bullets
    assert not large.alive
    # A plasma shatter leaves only cosmetic rock chunks: no child meteors.
    assert [m for m in scene.meteors if m.size in ("small", "medium")] == []
    assert scene.fx.chunks
    assert scene.enemies[0].total_damage == 99
    assert scene.enemies[1].hits == 0


def test_plasma_contact_never_explodes_a_second_time_on_expiry(app) -> None:
    scene = _scene(app)
    contact = DummyTarget(200, 150, radius=7)
    scene.enemies = [contact]
    plasma = Bullet(200, 150, 0, 0, damage=2, kind="plasma", radius=5,
                    life=0.05, splash_radius=36)
    scene.bullets = [plasma]
    scene.collide()
    assert not plasma.alive
    assert contact.hits == 1
    rings_after_contact = len(scene.fx.rings)
    # The dead slug lingers until the next bullet update; its timer must not
    # trigger a second blast.
    scene.update_bullets(0.1)
    assert not scene.bullets
    assert contact.hits == 1
    assert len(scene.fx.rings) == rings_after_contact


def test_plasma_offscreen_disappears_without_exploding(app) -> None:
    scene = _scene(app)
    target = DummyTarget(S.WIDTH - 10, 100)
    scene.enemies = [target]
    plasma = Bullet(S.WIDTH - 1, 100, 240, 0, damage=2, kind="plasma",
                    radius=5, life=1.5, splash_radius=36)
    scene.bullets = [plasma]
    scene.update_bullets(0.05)
    assert not plasma.alive
    assert not plasma.expired
    assert not scene.bullets
    assert target.hits == 0
    assert not scene.fx.rings


def test_plasma_boss_uses_its_radius_for_blast(app) -> None:
    from game.entities import Shepherd

    scene = _scene(app)
    boss = Shepherd()
    boss.entering = False
    boss.pos.update(250, 120)  # 50 px > 36, but within 36 + boss radius 30
    scene.boss = boss
    hp_before = boss.hp
    scene.bullets = [Bullet(
        200, 120, 0, 0, damage=2, kind="plasma", radius=5, life=1.5,
        splash_radius=36,
    )]
    scene.update_bullets(1.5)
    assert boss.hp == hp_before - 2


def test_lancet_and_plasma_bullets_draw_visually_distinct() -> None:
    for bullet in (
        Bullet(40, 40, 0, -500, damage=1),
        Bullet(40, 40, 0, -500, damage=2, pierce=2),
        Bullet(40, 40, 0, -360, damage=2, kind="plasma", radius=5,
               life=1.5, splash_radius=36),
    ):
        surf = pygame.Surface((80, 80))
        surf.fill((0, 0, 0))
        before = pygame.image.tobytes(surf, "RGB")
        bullet.draw(surf)
        after = pygame.image.tobytes(surf, "RGB")
        assert after != before
    lancet = pygame.Surface((80, 80))
    plasma = pygame.Surface((80, 80))
    lancet.fill((0, 0, 0))
    plasma.fill((0, 0, 0))
    Bullet(40, 40, 0, -500, damage=2, pierce=2).draw(lancet)
    Bullet(40, 40, 0, -360, damage=2, kind="plasma", radius=5,
           life=1.5, splash_radius=36).draw(plasma)
    assert pygame.image.tobytes(lancet, "RGB") != pygame.image.tobytes(plasma, "RGB")
    assert any(plasma.get_at((x, y))[:3] == S.WHITE
               for y in range(80) for x in range(80))


# ---------------------------------------------------------------------------
# Plasma shatter against dividing meteors (FR-5)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("size,hp,chunks_lo,chunks_hi,score,sparks", [
    ("medium", 2, 9, 11, 45, 2),
    ("large", 3, 13, 16, 80, 4),
])
def test_plasma_shatters_dividing_meteors_for_full_reward(
    app, size, hp, chunks_lo, chunks_hi, score, sparks,
) -> None:
    scene = _scene(app)
    meteor = Meteor(200, size)
    meteor.pos.update(200, 200)
    assert meteor.hp == hp
    scene.meteors = [meteor]
    before_score, before_sparks, before_kills = scene.score, scene.sparks, scene.kills
    scene._explode_plasma(200, 200, 36, 2)
    assert not meteor.alive and meteor.hp == 0
    assert scene.meteors == [meteor] or all(m is meteor for m in scene.meteors)
    assert scene.score == before_score + score
    assert scene.sparks == before_sparks + sparks
    assert scene.kills == before_kills + 1
    assert chunks_lo <= len(scene.fx.chunks) <= chunks_hi
    # The original rock is gone at once; only cosmetic chunks remain.
    scene.cleanup()
    assert scene.meteors == []
    # A second blast over the same spot cannot double-pay or re-kill it.
    scene._explode_plasma(200, 200, 36, 2)
    assert scene.score == before_score + score
    assert scene.sparks == before_sparks + sparks
    assert scene.kills == before_kills + 1
    assert len(scene.fx.chunks) <= chunks_hi


def test_plasma_leaves_small_rocks_to_the_ordinary_explosion(app) -> None:
    scene = _scene(app)
    small = Meteor(200, "small")
    small.pos.update(200, 200)
    scene.meteors = [small]
    scene._explode_plasma(200, 200, 36, 2)
    assert not small.alive
    assert scene.score == 20 and scene.sparks == 1
    assert scene.fx.chunks == []  # small uses explosion_burst, not shatter
    assert any(r.r1 == 36 for r in scene.fx.rings)


def test_plasma_blast_spares_out_of_range_meteors(app) -> None:
    scene = _scene(app)
    near = Meteor(200, "medium")
    near.pos.update(200, 200)
    far = Meteor(260, "large")
    far.pos.update(260, 200)
    scene.meteors = [near, far]
    scene._explode_plasma(200, 200, 36, 2)
    assert not near.alive
    assert far.alive and far.hp == far.max_hp == 3
    scene.cleanup()
    assert scene.meteors == [far]


def test_non_plasma_kills_still_split_like_before(app, monkeypatch) -> None:
    scene = _scene(app)
    # Large killed by an ordinary bullet spawns its two medium children.
    large = Meteor(200, "large")
    large.pos.update(200, 200)
    scene.meteors = [large]
    large.damage(3, scene)
    assert not large.alive
    children = [m for m in scene.meteors if m is not large and m.size == "medium"]
    assert len(children) == 2
    assert all(c.hp == c.max_hp == 2 for c in children)
    assert scene.fx.chunks == []
    # Medium split still honours the 35% roll, and only a non-shattered kill
    # reaches the RNG roll at all.
    medium = Meteor(120, "medium")
    medium.pos.update(120, 120)
    scene.meteors = [medium]
    monkeypatch.setattr("game.scenes.random.random", lambda: 0.0)
    medium.damage(2, scene)
    assert not medium.alive
    assert any(m is not medium and m.size == "small" for m in scene.meteors)
    assert scene.fx.chunks == []


def test_shatter_effect_chunks_expire_and_stay_within_pool(app) -> None:
    from game.fx import Fx

    fx = Fx()
    fx.shatter_meteor(200, 120, 17, "large")
    assert 13 <= len(fx.chunks) <= 16
    assert 3 <= len(fx.cracks) <= 5
    from game import palette as P
    dust_count = sum(1 for p in fx.particles
                     if p.color[:3] in (P.STEEL[3], P.AMBER[2]))
    assert 5 <= dust_count <= 8
    assert fx.rings and 0 < fx.flash <= 0.07
    assert fx.shake.trauma <= 0.15
    # Pool cap: repeated shatters never grow the list past ~120 chunks.
    for _ in range(30):
        fx.shatter_meteor(100, 80, 17, "large")
    assert len(fx.chunks) <= 120
    # Chunks are cosmetic: they update and expire on their timer.
    for _ in range(240):
        fx.update(1 / 60)
    assert fx.chunks == []
    assert fx.cracks == []


def test_shatter_chunks_are_removed_below_the_screen(app) -> None:
    from game.fx import Fx

    fx = Fx()
    fx.shatter_meteor(300, S.HEIGHT + 4, 10, "medium")
    assert fx.chunks
    fx.update(1 / 60)
    assert all(c.y <= S.HEIGHT + 8 for c in fx.chunks)


# ---------------------------------------------------------------------------
# Scene wiring: start weapon, switching and HUD (FR-5.5, FR-5.6)
# ---------------------------------------------------------------------------

def test_play_scene_starts_from_saved_active_weapon_and_falls_back(app) -> None:
    app.progress["owned_weapons"] = ["impulse", "fan"]
    app.progress["active_weapon"] = "fan"
    scene = PlayScene(app, LEVEL_BY_INDEX[1])
    assert scene.player.weapon == "fan"
    app.progress["active_weapon"] = "plasma"  # not owned
    scene = PlayScene(app, LEVEL_BY_INDEX[1])
    assert scene.player.weapon == "impulse"
    app.progress["active_weapon"] = "nonsense"
    scene = PlayScene(app, LEVEL_BY_INDEX[1])
    assert scene.player.weapon == "impulse"


def test_combat_weapon_switch_rules_timers_and_saved_choice(app) -> None:
    app.progress["owned_weapons"] = ["impulse", "fan", "lancet"]
    app.progress["active_weapon"] = "fan"
    scene = _scene(app)
    assert scene.player.weapon == "fan"
    sounds: list[str] = []
    scene.sfx = lambda name, volume=0.55: sounds.append(name)

    scene.player.fire_t = 0.02
    scene.player.rapid_t = 5.0
    scene.player.triple_t = 7.0
    _key(scene, pygame.K_3)  # lancet owned
    assert scene.player.weapon == "lancet"
    assert scene.player.fire_t == pytest.approx(0.10)
    assert scene.player.rapid_t == 5.0 and scene.player.triple_t == 7.0
    assert app.progress["active_weapon"] == "fan"
    assert sounds == ["ui"]

    # A longer pending cooldown is kept, not shortened.
    scene.player.fire_t = 0.25
    _key(scene, pygame.K_2)  # back to fan
    assert scene.player.weapon == "fan"
    assert scene.player.fire_t == pytest.approx(0.25)

    # Same weapon and unowned weapon are complete no-ops.
    sounds.clear()
    scene.player.fire_t = 0.01
    _key(scene, pygame.K_2)
    _key(scene, pygame.K_4)  # plasma not owned
    assert scene.player.weapon == "fan"
    assert scene.player.fire_t == pytest.approx(0.01)
    assert sounds == []
    assert app.progress["active_weapon"] == "fan"


@pytest.mark.parametrize(
    "state,paused,alive",
    [
        ("title", False, True),
        ("boss_intro", False, True),
        ("arena_enter", False, True),
        ("boss_warning", False, True),
        ("dying", False, True),
        ("boss_dying", False, True),
        ("cleared", False, True),
        ("done", False, True),
        ("play", True, True),
        ("play", False, False),
    ],
)
def test_weapon_switch_disabled_outside_active_play(app, state, paused, alive) -> None:
    app.progress["owned_weapons"] = ["impulse", "fan"]
    app.progress["active_weapon"] = "impulse"
    scene = _scene(app)
    scene.state = state
    scene.paused = paused
    scene.player.alive = alive
    sounds: list[str] = []
    scene.sfx = lambda name, volume=0.55: sounds.append(name)
    _key(scene, pygame.K_2)
    assert scene.player.weapon == "impulse"
    assert sounds == []


def test_weapon_hud_plate_updates_and_is_visible_on_pause(app) -> None:
    app.progress["owned_weapons"] = ["impulse", "fan", "plasma"]
    app.progress["active_weapon"] = "impulse"
    scene = _scene(app)
    captured: list[tuple[str, pygame.Rect]] = []
    original = font.draw

    def capture(surface, text, x, y, color, scale=1, align="left", shadow=None, shadow_offset=1):
        rect = original(surface, text, x, y, color, scale, align, shadow, shadow_offset)
        captured.append((text, rect))
        return rect

    font.draw = capture
    try:
        scene.state = "play"
        scene.paused = False
        scene.draw(app.canvas)
        texts = [text for text, _ in captured]
        assert "ОРУЖИЕ: ИМПУЛЬС" in texts
        plate_rects = [r for text, r in captured if text == "ОРУЖИЕ: ИМПУЛЬС"]
        r = plate_rects[-1]
        assert 3 <= r.left and r.right <= 121
        assert 51 <= r.top and r.bottom <= 64

        captured.clear()
        scene.player.weapon = "plasma"
        scene.paused = True
        scene.draw(app.canvas)
        texts = [text for text, _ in captured]
        assert "ОРУЖИЕ: ПЛАЗМА" in texts
    finally:
        font.draw = original


def test_all_four_weapons_render_in_play_with_named_hud_plate(app) -> None:
    app.progress["owned_weapons"] = list(progression.WEAPON_ORDER)
    for weapon_id in progression.WEAPON_ORDER:
        app.progress["active_weapon"] = weapon_id
        scene = _scene(app)
        scene.player.fire(scene)
        if weapon_id == "plasma":
            scene._explode_plasma(320, 160, 36, 2)
        captured: list[tuple[str, pygame.Rect]] = []
        original = font.draw

        def capture(surface, text, x, y, color, scale=1, align="left", shadow=None, shadow_offset=1):
            rect = original(surface, text, x, y, color, scale, align, shadow, shadow_offset)
            captured.append((text, rect))
            return rect

        font.draw = capture
        try:
            scene.draw(app.canvas)
        finally:
            font.draw = original
        expected = f"ОРУЖИЕ: {progression.weapon_name(weapon_id)}"
        rect = [rect for text, rect in captured if text == expected][-1]
        assert rect.left >= 8 and rect.right <= 240
        assert rect.top >= 51 and rect.bottom <= 64


def test_pause_and_help_show_weapon_switch_hint(app) -> None:
    scene = _scene(app)
    captured: list[str] = []
    original = font.draw

    def capture(surface, text, x, y, color, scale=1, align="left", shadow=None, shadow_offset=1):
        captured.append(text)
        return original(surface, text, x, y, color, scale, align, shadow, shadow_offset)

    font.draw = capture
    try:
        scene.draw_pause(app.canvas)
        assert any("1–4 — СМЕНА ОРУЖИЯ" in text for text in captured)
        captured.clear()
        title = scenes.TitleScene(app)
        title.help_open = True
        title.draw_help(app.canvas)
        assert any("1–4 — СМЕНА ОРУЖИЯ" in text for text in captured)
    finally:
        font.draw = original


# ---------------------------------------------------------------------------
# Ship modules (FR-6)
# ---------------------------------------------------------------------------

def test_zero_module_levels_keep_old_ship_defaults(app) -> None:
    scene = PlayScene(app, LEVEL_BY_INDEX[1])
    p = scene.player
    assert p.max_hull == LEVEL_BY_INDEX[1].player_hull
    assert p.hull == p.max_hull
    assert p.weapon == "impulse"
    assert p.fire_rate_mult == 1.0
    assert p.bullet_speed_mult == 1.0
    assert p.dash_cooldown_mult == 1.0
    assert p.shield_cap == 2
    assert p.shield == 0


def test_max_modules_apply_on_play_scene_creation(app) -> None:
    app.progress["ship_upgrades"] = {"armor": 3, "engine": 3, "shield": 3, "weapon": 3}
    scene = _scene(app, level=1)
    p = scene.player
    assert p.max_hull == LEVEL_BY_INDEX[1].player_hull + 45
    assert p.hull == p.max_hull
    assert p.dash_cooldown_mult == pytest.approx(0.7)
    assert p.shield_cap == 5
    assert p.shield == 3
    assert p.fire_rate_mult == pytest.approx(1.15)
    assert p.bullet_speed_mult == pytest.approx(1.15)

    # Watch 12 base hull gets the same additive bonus.
    scene12 = PlayScene(app, LEVEL_BY_INDEX[12])
    assert scene12.player.max_hull == LEVEL_BY_INDEX[12].player_hull + 45


def test_hud_draws_shield_cap_pips_compactly(app, monkeypatch) -> None:
    app.progress["ship_upgrades"] = {"armor": 0, "engine": 0, "shield": 3, "weapon": 0}
    scene = _scene(app)
    calls: list[tuple[list[tuple[int, int]], tuple[int, ...]]] = []
    original = pygame.draw.polygon

    def capture(surface, color, points, width=0):
        pts = list(points)
        if len(pts) == 4:
            calls.append((pts, tuple(color)))
        return original(surface, color, points, width)

    monkeypatch.setattr(pygame.draw, "polygon", capture)
    scene.draw_hud(app.canvas)
    assert len(calls) == 5
    xs = [pts[0][0] for pts, _ in calls]
    assert xs == [85, 92, 99, 106, 113]
    assert all(pts[0][1] == 11 and pts[2][0] <= 120 for pts, _ in calls)
    # 3 charge pips are lit, the remaining 2 are dark.
    assert [color for _, color in calls[:3]] == [S.CYAN] * 3
    assert [color for _, color in calls[3:]] == [S.CYAN_DARK] * 2


def test_default_hud_pips_match_old_two_pip_layout(app, monkeypatch) -> None:
    scene = _scene(app)
    calls: list[list[tuple[int, int]]] = []
    original = pygame.draw.polygon

    def capture(surface, color, points, width=0):
        pts = list(points)
        if len(pts) == 4:
            calls.append(pts)
        return original(surface, color, points, width)

    monkeypatch.setattr(pygame.draw, "polygon", capture)
    scene.draw_hud(app.canvas)
    assert len(calls) == 2
    assert [pts[0][0] for pts in calls] == [85, 93]


def test_armored_critical_threshold_follows_max_hull(app) -> None:
    app.progress["ship_upgrades"] = {"armor": 3, "engine": 0, "shield": 0, "weapon": 0}
    scene = _scene(app)
    scene.fg_dust = []
    scene.t = 0.4
    max_hull = scene.player.max_hull
    assert max_hull == LEVEL_BY_INDEX[1].player_hull + 45
    scene.player.hull = max_hull
    scene.draw(app.canvas)
    normal = app.canvas.get_at((0, 180))
    # Well below 30% of the armored hull triggers the red critical vignette.
    scene.player.hull = max(1, int(max_hull * 0.29))
    scene.draw(app.canvas)
    critical = app.canvas.get_at((0, 180))
    assert critical.r > normal.r


def test_dash_cooldown_module_used_in_play_scene(app) -> None:
    app.progress["ship_upgrades"] = {"armor": 0, "engine": 3, "shield": 0, "weapon": 0}
    scene = _scene(app)
    scene.spawner.stopped = True
    scene.player.update(1 / 60, _keys(dash=True), scene)
    assert scene.player.dash_cd == pytest.approx(0.735)
