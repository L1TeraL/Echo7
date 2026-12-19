"""FR-8 tests: elite modifiers, splitter fragments, burst and rewards."""
from __future__ import annotations

import random
from types import SimpleNamespace

import pygame
import pytest

from game import art, settings as S
from game.entities import (
    Bullet,
    ELITE_MODIFIERS,
    Fragment,
    Herald,
    make_enemy,
)
from game.fx import Fx
from game.scenes import PlayScene
from game.waves import LEVEL_BY_INDEX, Spawner


class CountCtx:
    """Records spawns but never keeps live elites around."""

    def __init__(self, enemies=None) -> None:
        self.enemies = list(enemies or [])
        self.spawns: list[tuple[str, float, str | None]] = []

    def spawn_enemy(self, kind, x, y=None, elite=None) -> None:
        self.spawns.append((kind, x, elite))


class Ghost:
    def __init__(self, elite="armored", alive=True) -> None:
        self.elite = elite
        self.alive = alive


class FixedRng:
    """Minimal deterministic RNG for Spawner tests."""

    def __init__(self, roll=0.0, choice_index=0) -> None:
        self.roll = roll
        self.choice_index = choice_index
        self.random_calls = 0

    def random(self) -> float:
        self.random_calls += 1
        return self.roll

    def uniform(self, a: float, b: float) -> float:
        return (a + b) / 2.0

    def choices(self, kinds, weights, k=1):
        return [kinds[0]] * k

    def choice(self, seq):
        return seq[self.choice_index % len(seq)]


class HeraldCtx:
    def __init__(self, difficulty=1.0, cap=None) -> None:
        self.difficulty = difficulty
        self.player = SimpleNamespace(pos=pygame.Vector2(320, 300))
        self.bullets: list[Bullet] = []
        self.sfx_log: list[str] = []
        self.fx = Fx()
        self.cap = cap

    def enemy_bullet(self, x, y, vx, vy, damage=8):
        if self.cap is not None and len(self.bullets) >= self.cap:
            return None
        bullet = Bullet(x, y, vx, vy, friendly=False, damage=damage, radius=2)
        self.bullets.append(bullet)
        return bullet

    def sfx(self, name: str, volume: float = 0.55) -> None:
        self.sfx_log.append(name)

    def kill_enemy(self, enemy) -> None:
        pass


def _scene(app, watch=8):
    scene = PlayScene(app, LEVEL_BY_INDEX[watch])
    app.scene = scene
    scene.state = "play"
    scene.spawner.stopped = True
    scene.meteors.clear()
    scene.enemies.clear()
    scene.bullets.clear()
    scene.pickups.clear()
    scene.sparks = 0
    scene.score = 0
    scene.combo = 0
    scene.combo_t = 0.0
    scene.kills = 0
    return scene


# ---------------------------------------------------------------------------
# Spawn director
# ---------------------------------------------------------------------------

def test_elite_chances_match_watch_bands() -> None:
    for index in range(1, 6):
        assert Spawner(LEVEL_BY_INDEX[index]).elite_chance() == 0.0
    for index in range(6, 9):
        assert Spawner(LEVEL_BY_INDEX[index]).elite_chance() == pytest.approx(0.10)
    for index in range(9, 13):
        assert Spawner(LEVEL_BY_INDEX[index]).elite_chance() == pytest.approx(0.15)


def test_watches_one_to_five_never_spawn_elites_or_consume_extra_rng() -> None:
    for index in range(1, 6):
        spawner = Spawner(LEVEL_BY_INDEX[index], rng=random.Random(100 + index))
        ctx = CountCtx()
        if LEVEL_BY_INDEX[index].enemy_weights:
            for _ in range(60):
                spawner.spawn_enemy(ctx)
            assert all(elite is None for _kind, _x, elite in ctx.spawns)
        state = spawner.rng.getstate()
        assert spawner.roll_elite(ctx, "seeker") is None
        assert spawner.rng.getstate() == state


def test_elite_frequencies_ten_and_fifteen_percent() -> None:
    for watch, expected, lo, hi in ((6, 0.10, 0.07, 0.13), (8, 0.10, 0.07, 0.13),
                                    (9, 0.15, 0.12, 0.18), (12, 0.15, 0.12, 0.18)):
        spawner = Spawner(LEVEL_BY_INDEX[watch], rng=random.Random(900 + watch))
        ctx = CountCtx()
        total = 3000
        for _ in range(total):
            spawner.spawn_enemy(ctx)
        # Skip fixed opening spawns; they are not part of the random stream.
        opening = len(LEVEL_BY_INDEX[watch].opening)
        random_spawns = ctx.spawns[opening:]
        elites = [elite for _kind, _x, elite in random_spawns if elite]
        ratio = len(elites) / len(random_spawns)
        assert lo <= ratio <= hi, (watch, ratio, expected)
        for kind, _x, elite in ctx.spawns:
            if elite:
                assert elite in ELITE_MODIFIERS[kind]


def test_opening_spawns_are_never_elite_and_skip_elite_roll() -> None:
    level = LEVEL_BY_INDEX[6]
    spawner = Spawner(level, rng=FixedRng(roll=0.0))
    spawner.rng.random_calls = 0
    ctx = CountCtx()
    for _ in range(len(level.opening)):
        spawner.spawn_enemy(ctx)
    assert [kind for kind, _x, _elite in ctx.spawns] == list(level.opening)
    assert all(elite is None for _kind, _x, elite in ctx.spawns)
    assert spawner.rng.random_calls == 0


def test_beat_spawns_are_never_elite_even_on_late_watches() -> None:
    spawner = Spawner(LEVEL_BY_INDEX[10], rng=FixedRng(roll=0.5))
    ctx = CountCtx()
    ctx.radio = lambda *a, **k: None
    ctx.sfx = lambda *a, **k: None
    spawner.beat(ctx)
    assert ctx.spawns
    assert all(elite is None for _kind, _x, elite in ctx.spawns)


def test_boss_summons_pass_no_elite(app) -> None:
    scene = _scene(app, 9)
    scene.enemies.clear()
    scene.debug_enter_arena("harvester")
    scene.enemies.clear()
    boss = scene.boss
    boss.phase = 2
    boss.pattern = 3  # summon in the phase-2 cycle
    boss.pos.update(*__import__("game.arena", fromlist=["ARENA_ANCHOR"]).ARENA_ANCHOR)
    boss.attack(scene)
    assert scene.enemies
    assert all(e.elite is None for e in scene.enemies)
    assert {e.kind for e in scene.enemies} == {"seeker", "ram"}


def test_live_elite_cap_two_skips_roll_until_a_slot_frees() -> None:
    spawner = Spawner(LEVEL_BY_INDEX[9], rng=FixedRng(roll=0.0))
    spawner.elite_chance = lambda: 1.0
    # Two living elites: no roll is made at all.
    ctx = CountCtx([Ghost("armored", True), Ghost("splitter", True)])
    assert spawner.roll_elite(ctx, "seeker") is None
    assert spawner.rng.random_calls == 0
    # Dead elites do not count.
    ctx = CountCtx([Ghost("armored", True), Ghost("splitter", False)])
    assert spawner.roll_elite(ctx, "seeker") == "armored"
    assert spawner.rng.random_calls == 1
    # Only one living elite: a second one may spawn.
    ctx = CountCtx([Ghost("armored", True)])
    spawner.rng.random_calls = 0
    spawner.spawn_enemy(ctx)
    assert ctx.spawns and ctx.spawns[-1][2] == "armored"
    assert spawner.rng.random_calls == 1


def test_spawn_enemy_with_full_elite_slots_creates_regular_enemy() -> None:
    spawner = Spawner(LEVEL_BY_INDEX[9], rng=FixedRng(roll=0.0))
    spawner.elite_chance = lambda: 1.0
    ctx = CountCtx([Ghost("armored", True), Ghost("splitter", True)])
    spawner.spawn_enemy(ctx)
    assert ctx.spawns
    assert ctx.spawns[-1][2] is None
    assert spawner.rng.random_calls == 0


def test_modifier_choice_is_uniform_per_kind_and_valid() -> None:
    assert ELITE_MODIFIERS == {
        "seeker": ("armored", "splitter"),
        "herald": ("armored", "splitter", "burst"),
        "ram": ("armored",),
    }
    for kind, allowed in ELITE_MODIFIERS.items():
        spawner = Spawner(LEVEL_BY_INDEX[9], rng=random.Random(17))
        spawner.elite_chance = lambda: 1.0
        ctx = CountCtx()
        seen = {spawner.roll_elite(ctx, kind) for _ in range(120)}
        assert None not in seen
        assert seen <= set(allowed)
        assert seen == set(allowed)

    # Same seed -> same sequence; different spawner rng is deterministic.
    def sequence(seed):
        spawner = Spawner(LEVEL_BY_INDEX[9], rng=random.Random(seed))
        spawner.elite_chance = lambda: 1.0
        ctx = CountCtx()
        return [spawner.roll_elite(ctx, "herald") for _ in range(20)]

    assert sequence(1234) == sequence(1234)


def test_make_enemy_and_spawn_enemy_optional_elite_api(app) -> None:
    plain = make_enemy("seeker", 100, 1.0)
    assert plain.elite is None
    elite = make_enemy("seeker", 100, 1.0, "armored")
    assert elite.elite == "armored"
    assert make_enemy("seeker", 100, elite="splitter").elite == "splitter"
    # Invalid modifier for a base kind leaves the enemy normal.
    assert make_enemy("ram", 100, elite="burst").elite is None

    scene = _scene(app, 8)
    scene.spawn_enemy("seeker", 100)
    scene.spawn_enemy("herald", 150, elite="burst")
    assert scene.enemies[0].elite is None
    assert scene.enemies[1].elite == "burst"
    assert scene.enemies[1].kind == "herald"


# ---------------------------------------------------------------------------
# Armored
# ---------------------------------------------------------------------------

def test_armored_seeker_stats() -> None:
    base = make_enemy("seeker", 100, 2.0)
    elite = make_enemy("seeker", 100, 2.0, "armored")
    assert elite.max_hp == base.max_hp + 2 == 4
    assert elite.hp == elite.max_hp == 4
    assert elite.speed == pytest.approx(base.speed * 0.8)
    assert elite.contact_damage == base.contact_damage
    assert elite.drop_table == base.drop_table
    assert elite.shard_chance == base.shard_chance
    assert elite.score == round(base.score * 1.5)


def test_armored_herald_stats_and_slowed_movement() -> None:
    for difficulty, base_hp in ((1.0, 4), (4.0, 3)):
        base = make_enemy("herald", 100, difficulty)
        elite = make_enemy("herald", 100, difficulty, "armored")
        assert base.max_hp == base_hp
        assert elite.max_hp == elite.hp == base_hp + 2
        assert elite.score == round(base.score * 1.5)
        assert elite.contact_damage == base.contact_damage
        assert elite.drop_table == base.drop_table
        assert elite.shard_chance == base.shard_chance

    # Hover approach speed is 80% of normal for small steps.
    ctx = HeraldCtx(difficulty=1.0)
    normal = Herald(100, y=0, hover_y=60)
    elite = make_enemy("herald", 100, 1.0, "armored")
    elite.pos.update(100, 0)
    elite.hover_y = 60
    for h in (normal, elite):
        h.t = 0.0
        h.fire_t = 100.0
        h.life = 100.0
    normal.update(0.1, ctx)
    elite.update(0.1, ctx)
    normal_dy = normal.pos.y
    elite_dy = elite.pos.y
    assert elite_dy == pytest.approx(normal_dy * 0.8)

    # Retreat speed is also scaled by 0.8.
    normal = Herald(100, y=120)
    elite = make_enemy("herald", 100, 1.0, "armored")
    elite.pos.update(100, 120)
    for h in (normal, elite):
        h.leaving = True
    normal.update(0.5, ctx)
    elite.update(0.5, ctx)
    assert -normal.pos.y + 120 == pytest.approx((-elite.pos.y + 120) / 0.8)


def test_armored_herald_fire_cadence_is_unchanged() -> None:
    ctx = HeraldCtx(difficulty=2.0)
    normal = make_enemy("herald", 100, 2.0)
    elite = make_enemy("herald", 100, 2.0, "armored")
    for h in (normal, elite):
        h.pos.update(100, 60)
        h.hover_y = 60
        h.fire_t = 0.0
        h.life = 100.0
    normal.update(0.01, ctx)
    elite.update(0.01, ctx)
    assert elite.fire_t == pytest.approx(normal.fire_t)
    assert normal.fire_t == pytest.approx(max(1.15, 1.9 - 2.0 * 0.07))


def test_armored_ram_descent_and_dive_speeds() -> None:
    ctx = HeraldCtx(difficulty=2.0)
    base = make_enemy("ram", 100, 2.0)
    elite = make_enemy("ram", 100, 2.0, "armored")
    assert elite.max_hp == elite.hp == base.max_hp + 2 == 4
    assert elite.speed == pytest.approx(base.speed * 0.8)
    assert elite.score == round(base.score * 1.5)
    assert elite.contact_damage == base.contact_damage
    assert elite.drop_table == base.drop_table

    base.pos.update(100, 0)
    elite.pos.update(100, 0)
    base.update(0.1, ctx)
    elite.update(0.1, ctx)
    assert elite.pos.y == pytest.approx(base.pos.y * 0.8)

    # Diving speed: 500 + 50 * difficulty, slowed by 20% for armored.
    for ram in (base, elite):
        ram.pos.update(300, 100)
        ram.state = "aim"
        ram.timer = 0.001
        ram.target.update(300, 300)
    base.update(0.01, ctx)
    elite.update(0.01, ctx)
    assert base.state == elite.state == "dive"
    assert elite.vel.length() == pytest.approx(base.vel.length() * 0.8)


def test_elite_overlays_draw_and_differ_from_base() -> None:
    for draw, modifier in ((art.draw_seeker, "armored"),
                           (art.draw_seeker, "splitter"),
                           (art.draw_herald, "armored"),
                           (art.draw_herald, "splitter"),
                           (art.draw_herald, "burst"),
                           (art.draw_ram, "armored")):
        plain = pygame.Surface((40, 40))
        plain.fill((0, 0, 0))
        draw(plain, 20, 20, 0.3, 0.0)
        marked = pygame.Surface((40, 40))
        marked.fill((0, 0, 0))
        draw(marked, 20, 20, 0.3, 0.0, elite=modifier)
        assert pygame.image.tobytes(plain, "RGB") != pygame.image.tobytes(marked, "RGB"), modifier

    surf = pygame.Surface((30, 30))
    surf.fill((0, 0, 0))
    art.draw_fragment(surf, 15, 15, 0.4)
    assert any(
        surf.get_at((x, y))[:3] != (0, 0, 0)
        for x in range(30) for y in range(30)
    )


# ---------------------------------------------------------------------------
# Splitter and fragments
# ---------------------------------------------------------------------------

def test_splitter_keeps_base_stats_and_spawns_two_fragments(app) -> None:
    scene = _scene(app, 8)
    splitter = make_enemy("seeker", 200, 1.0, "splitter")
    base = make_enemy("seeker", 200, 1.0)
    splitter.pos.update(200, 150)
    assert splitter.hp == splitter.max_hp == base.hp == 2
    assert splitter.speed == pytest.approx(base.speed)
    assert splitter.score == round(base.score * 1.5)
    assert splitter.drop_table == base.drop_table

    before_sparks = scene.sparks
    splitter.damage(99, scene)
    assert not splitter.alive
    assert scene.sparks == before_sparks + 5  # seeker 2 + elite 3
    frags = [e for e in scene.enemies if getattr(e, "kind", None) == "fragment"]
    assert len(frags) == 2
    assert sorted(f.pos.x for f in frags) == [190, 210]
    assert all(f.pos.y == 150 for f in frags)
    assert sorted(f.vel.x for f in frags) == [-45, 45]
    for frag in frags:
        assert isinstance(frag, Fragment)
        assert frag.kind == "fragment"
        assert frag.elite is None
        assert frag.hp == frag.max_hp == 1
        assert frag.radius == 5
        assert frag.contact_damage == 10
        assert frag.score == 10
        assert frag.vel.y == pytest.approx(180)
        assert frag.drop_table == ()
        assert frag.shard_chance == 0.0


def test_splitter_herald_spawns_two_fragments_too(app) -> None:
    scene = _scene(app, 9)
    herald = make_enemy("herald", 220, 1.0, "splitter")
    herald.pos.update(220, 140)
    herald.damage(99, scene)
    frags = [e for e in scene.enemies if getattr(e, "kind", None) == "fragment"]
    assert len(frags) == 2
    assert scene.sparks == 7  # herald 4 + elite 3


def test_fragments_are_capped_at_six_live(app) -> None:
    scene = _scene(app, 8)
    scene.enemies = [Fragment(100 + i * 10, 100) for i in range(5)]
    splitter = make_enemy("seeker", 300, 1.0, "splitter")
    splitter.pos.update(300, 150)
    splitter.damage(99, scene)
    alive_frags = [e for e in scene.enemies if getattr(e, "kind", None) == "fragment" and e.alive]
    assert len(alive_frags) == 6

    scene = _scene(app, 8)
    scene.enemies = [Fragment(100 + i * 10, 100) for i in range(6)]
    splitter = make_enemy("seeker", 300, 1.0, "splitter")
    splitter.pos.update(300, 150)
    splitter.damage(99, scene)
    alive_frags = [e for e in scene.enemies if getattr(e, "kind", None) == "fragment" and e.alive]
    assert len(alive_frags) == 6

    # Dead fragments do not occupy the cap.
    scene = _scene(app, 8)
    dead = Fragment(50, 100)
    dead.alive = False
    scene.enemies = [Fragment(100 + i * 10, 100) for i in range(5)] + [dead]
    splitter = make_enemy("seeker", 300, 1.0, "splitter")
    splitter.pos.update(300, 150)
    splitter.damage(99, scene)
    alive_frags = [e for e in scene.enemies if getattr(e, "kind", None) == "fragment" and e.alive]
    assert len(alive_frags) == 6


def test_fragment_moves_descends_and_disappears_without_drops_or_splitting(app) -> None:
    scene = _scene(app, 8)
    frag = Fragment(200, 50, drift=45)
    scene.enemies = [frag]
    frag.update(0.5, scene)
    assert frag.pos.x == pytest.approx(222.5)
    assert frag.pos.y == pytest.approx(140)
    frag.update(2.0, scene)
    assert not frag.alive

    frag = Fragment(200, 100)
    scene.enemies = [frag]
    scene.pickups.clear()
    before_sparks = scene.sparks
    before_frags = len(scene.enemies)
    frag.damage(1, scene)
    assert not frag.alive
    assert scene.sparks == before_sparks + 1
    assert scene.pickups == []
    new_frags = [e for e in scene.enemies if getattr(e, "kind", None) == "fragment" and e.alive]
    assert new_frags == []
    assert len(scene.enemies) == before_frags


    # Fragments never trigger the late-watch triple pity pickup, even when
    # the kill would otherwise guarantee one.
    scene = _scene(app, 10)
    scene.kills = S.TRIPLE_PITY_KILLS
    scene.triple_obtained = False
    frag = Fragment(200, 100)
    scene.enemies = [frag]
    frag.damage(1, scene)
    assert scene.pickups == []
    assert scene.sparks == 1

    # But a normal enemy still receives the pity drop under the same state.
    normal = make_enemy("seeker", 200, 1.0)
    scene.kill_enemy(normal)
    assert sum(1 for p in scene.pickups if p.kind == "triple") == 1


def test_fragments_can_be_shot_and_hurt_the_player(app) -> None:
    scene = _scene(app, 8)
    frag = Fragment(200, 200)
    scene.enemies = [frag]
    bullet = Bullet(200, 200, 0, -500, damage=1)
    scene.bullets = [bullet]
    scene.collide()
    assert not frag.alive
    assert scene.sparks == 1

    scene = _scene(app, 8)
    scene.enemies = []
    scene.player.pos.update(320, 200)
    scene.player.invuln = 0.0
    scene.player.shield = 0
    scene.player.hull = 100
    frag = Fragment(320, 200)
    scene.enemies = [frag]
    scene.collide()
    assert not frag.alive
    assert scene.player.hull == 90
    assert scene.sparks == 0
    assert [e for e in scene.enemies if getattr(e, "kind", None) == "fragment"] == [frag]


def test_fragments_occupy_enemy_slots_for_the_director() -> None:
    level = LEVEL_BY_INDEX[8]
    spawner = Spawner(level, rng=random.Random(1))
    spawner.opening_index = len(level.opening)
    spawner.meteor_t = 99.0
    spawner.beat_t = 99.0
    spawner.enemy_t = 0.0
    ctx = CountCtx([Fragment(100 + i * 10, 50) for i in range(level.max_enemies)])
    spawner.update(0.001, ctx, boss_active=False)
    assert ctx.spawns == []


def test_splitter_collisions_with_player_or_colony_do_not_split_or_award(app) -> None:
    scene = _scene(app, 8)
    splitter = make_enemy("seeker", 320, 1.0, "splitter")
    splitter.pos.update(scene.player.pos)
    scene.enemies = [splitter]
    scene.player.invuln = 0.0
    scene.player.shield = 0
    scene.player.hull = 100
    before_colony = scene.colony_hull
    scene.collide()
    assert not splitter.alive
    assert scene.sparks == 0
    assert not any(getattr(e, "kind", None) == "fragment" for e in scene.enemies)
    assert scene.player.hull < 100
    assert scene.colony_hull == before_colony

    scene = _scene(app, 8)
    splitter = make_enemy("seeker", 220, 1.0, "splitter")
    splitter.pos.update(220, S.GROUND_Y - 1)
    scene.enemies = [splitter]
    scene.colony_hull = scene.colony_max
    scene.update_enemies(0.01)
    assert not splitter.alive
    assert scene.sparks == 0
    assert not any(getattr(e, "kind", None) == "fragment" for e in scene.enemies)
    assert scene.colony_hull < scene.colony_max


# ---------------------------------------------------------------------------
# Burst Herald
# ---------------------------------------------------------------------------

def _burst_herald(difficulty=1.0):
    herald = make_enemy("herald", 200, difficulty, "burst")
    herald.pos.update(200, 80)
    herald.hover_y = 80
    herald.fire_t = 0.0
    herald.life = 100.0
    return herald


def test_burst_herald_fires_two_single_aimed_shots_014_apart_with_cooldown_mult() -> None:
    ctx = HeraldCtx(difficulty=1.5)
    herald = _burst_herald(1.5)
    assert herald.hp == herald.max_hp == 4
    assert herald.score == round(110 * 1.5)

    herald.update(0.016, ctx)
    assert len(ctx.bullets) == 1
    bullet = ctx.bullets[0]
    speed = 160 + 40 * 1.5
    assert bullet.vel.length() == pytest.approx(speed)
    aim = (ctx.player.pos - herald.pos).normalize()
    assert bullet.vel.x / speed == pytest.approx(aim.x)
    assert bullet.vel.y / speed == pytest.approx(aim.y)
    assert herald.fire_t == pytest.approx(max(1.15, 1.9 - 1.5 * 0.07) * 1.35)
    assert herald.burst_left == 1

    elapsed = 0.016
    herald.update(0.13, ctx)
    elapsed += 0.13
    assert len(ctx.bullets) == 1
    herald.update(0.02, ctx)
    elapsed += 0.02
    assert len(ctx.bullets) == 2
    assert herald.burst_left == 0
    assert elapsed >= 0.14
    # Both bolts are single aimed shots, not a normal three-bolt herald fan.
    assert all(b.friendly is False for b in ctx.bullets)
    assert ctx.bullets[1].vel.length() == pytest.approx(speed)
    assert ctx.sfx_log.count("enemy_shoot") == 2


def test_burst_herald_second_shot_interval_does_not_fire_early() -> None:
    ctx = HeraldCtx(difficulty=1.0)
    herald = _burst_herald(1.0)
    herald.update(0.016, ctx)
    assert len(ctx.bullets) == 1
    for _ in range(13):  # 13 * 0.01 = 0.13 s total, still short of 0.14
        herald.update(0.01, ctx)
    assert len(ctx.bullets) == 1
    herald.update(0.01, ctx)
    assert len(ctx.bullets) == 2


def test_burst_herald_respects_enemy_bullet_cap() -> None:
    # 17 bullets already alive: the first burst shot fits (18 total), the
    # second is skipped by the cap.
    ctx = HeraldCtx(difficulty=1.0, cap=18)
    for i in range(17):
        ctx.enemy_bullet(10, 10, 0, 1)
    assert len(ctx.bullets) == 17
    herald = _burst_herald(1.0)
    herald.update(0.016, ctx)
    assert len(ctx.bullets) == 18
    herald.update(0.14, ctx)
    assert len(ctx.bullets) == 18

    # Full cap: neither shot is created, but both are attempted via ctx.
    calls = []

    class FullCtx(HeraldCtx):
        def enemy_bullet(self, x, y, vx, vy, damage=8):
            calls.append((x, y))
            return None

    full = FullCtx(difficulty=1.0)
    herald = _burst_herald(1.0)
    herald.update(0.016, full)
    herald.update(0.14, full)
    assert len(full.bullets) == 0
    assert len(calls) == 2


def test_burst_queue_cancels_on_leaving_or_life_expiry() -> None:
    ctx = HeraldCtx(difficulty=1.0)
    herald = _burst_herald(1.0)
    herald.update(0.016, ctx)
    assert len(ctx.bullets) == 1
    herald.leaving = True
    herald.update(0.2, ctx)
    assert len(ctx.bullets) == 1
    assert herald.burst_left == 0
    herald.update(0.5, ctx)
    assert len(ctx.bullets) == 1

    # Life expiry starts retreat and cancels the pending second shot.
    ctx = HeraldCtx(difficulty=1.0)
    herald = _burst_herald(1.0)
    herald.update(0.016, ctx)
    assert len(ctx.bullets) == 1
    herald.life = 0.001
    herald.update(0.01, ctx)
    assert herald.leaving is True
    assert herald.burst_left == 0
    herald.update(0.2, ctx)
    assert len(ctx.bullets) == 1


def test_burst_queue_cancels_on_herald_death() -> None:
    ctx = HeraldCtx(difficulty=1.0)
    herald = _burst_herald(1.0)
    herald.update(0.016, ctx)
    assert len(ctx.bullets) == 1
    herald.hp = 1
    herald.damage(5, ctx)
    assert not herald.alive
    assert herald.burst_left == 0
    herald.update(0.2, ctx)
    assert len(ctx.bullets) == 1

    # Even if an external system flips alive without damage, update clears it.
    ctx = HeraldCtx(difficulty=1.0)
    herald = _burst_herald(1.0)
    herald.update(0.016, ctx)
    herald.alive = False
    herald.update(0.2, ctx)
    assert len(ctx.bullets) == 1
    assert herald.burst_left == 0


# ---------------------------------------------------------------------------
# Rewards, scoring and drawing integration
# ---------------------------------------------------------------------------

def test_elite_scores_sparks_and_drops_follow_base_rules(app) -> None:
    scene = _scene(app, 8)
    cases = [
        ("seeker", 1.0, "armored", 55, 5),
        ("herald", 1.0, "splitter", 110, 7),
        ("herald", 1.0, "burst", 110, 7),
        ("ram", 1.0, "armored", 90, 6),
    ]
    for kind, difficulty, modifier, base_score, elite_reward in cases:
        base = make_enemy(kind, 100, difficulty)
        elite = make_enemy(kind, 100, difficulty, modifier)
        assert elite.score == round(base_score * 1.5)
        assert elite.drop_table == base.drop_table
        assert elite.shard_chance == base.shard_chance
        scene.enemies.clear()
        scene.sparks = 0
        before = scene.sparks
        scene.kill_enemy(elite)
        assert scene.sparks == before + elite_reward
        assert scene.score > 0
        scene.score = 0
        scene.combo = 0
        scene.combo_t = 0.0
        assert scene.score == 0

    # Manual elite assignment is still scored once at kill time.
    scene = _scene(app, 8)
    elite = make_enemy("seeker", 100, 1.0)
    elite.elite = "armored"
    scene.kill_enemy(elite)
    assert scene.score == round(55 * 1.5)
    assert scene.sparks == 5

    # Killing a splitter adds one spark per subsequently killed fragment.
    scene = _scene(app, 8)
    splitter = make_enemy("seeker", 200, 1.0, "splitter")
    splitter.pos.update(200, 150)
    splitter.damage(99, scene)
    assert scene.sparks == 5
    frags = [e for e in scene.enemies if getattr(e, "kind", None) == "fragment" and e.alive]
    for frag in frags:
        frag.damage(1, scene)
    assert scene.sparks == 7
    assert not any(getattr(e, "kind", None) == "fragment" and e.alive for e in scene.enemies)


def test_elite_combine_with_combo_multiplier(app) -> None:
    scene = _scene(app, 8)
    scene.combo = 7
    scene.combo_t = 1.0
    elite = make_enemy("ram", 100, 1.0, "armored")
    scene.kill_enemy(elite)
    # round(90 * 1.5) = 135; combo 8 -> x2 multiplier as before.
    assert scene.score == round(90 * 1.5) * 2


def test_scene_draws_elite_overlays_and_fragments(app) -> None:
    scene = _scene(app, 9)
    scene.enemies = [
        make_enemy("seeker", 120, 1.0, "armored"),
        make_enemy("herald", 220, 1.0, "splitter"),
        make_enemy("ram", 320, 1.0, "armored"),
        make_enemy("herald", 420, 1.0, "burst"),
        Fragment(500, 120, drift=10),
    ]
    for e in scene.enemies:
        e.pos.y = 120
    scene.draw(app.canvas)
    app._postprocess()

    # Elite spawn telegraph uses an amber ring; normal uses magenta.
    scene = _scene(app, 8)
    scene.spawn_enemy("seeker", 100, elite="splitter")
    assert scene.enemies[-1].elite == "splitter"
    assert scene.fx.rings[-1].color == S.AMBER
    scene.spawn_enemy("seeker", 150)
    assert scene.fx.rings[-1].color == S.MAGENTA
