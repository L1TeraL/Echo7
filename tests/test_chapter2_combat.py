"""Chapter 2 combat: 2D controls, biomech enemies, objects, anomalies, weapons."""
from __future__ import annotations

import math
import random

import pygame
import pytest

from game import progression, scenes, settings as S, workshop
from game.arena import ARENA_BOUNDS
from game.chapter2 import anomalies, arena_objects, battle, enemies, levels, weapons
from game.chapter2.anomalies import AnomalyField
from game.entities import Bullet
from game.waves import LEVEL_BY_INDEX as CH1_LEVELS


def _scene(app, index=13, *, no_spawn=True):
    app.progress["unlocked"] = 26
    lv = levels.LEVEL_BY_INDEX[index] if isinstance(index, int) else index
    sc = battle.Chapter2BattleScene(app, lv)
    sc.debug_no_spawn = no_spawn
    app.scene = sc
    return sc


def _run_until(sc, predicate, *, limit=600, dt=1 / 60, setup=None):
    for i in range(limit):
        if setup is not None:
            setup()
        sc.update(dt)
        if predicate():
            return i + 1
    return None


# ---------------------------------------------------------------------------
# 2D flight / aim / no meteors
# ---------------------------------------------------------------------------

def test_battle_is_free_2d_arena_without_meteors(app) -> None:
    sc = _scene(app, 13)
    assert sc.player.arena is True
    assert not hasattr(sc, "meteors")
    assert sc.arena_bounds == ARENA_BOUNDS
    x0, y0 = sc.player.pos.x, sc.player.pos.y
    # Move right + up diagonally: both X and Y change freely.
    sc.app.held = {pygame.K_d, pygame.K_w}
    for _ in range(30):
        sc.update(1 / 60)
    sc.app.held = set()
    assert sc.player.pos.x > x0
    assert sc.player.pos.y < y0
    # Move left + down.
    x1, y1 = sc.player.pos.x, sc.player.pos.y
    sc.app.held = {pygame.K_a, pygame.K_s}
    for _ in range(30):
        sc.update(1 / 60)
    sc.app.held = set()
    assert sc.player.pos.x < x1
    assert sc.player.pos.y > y1
    # Player stays inside the arena bounds.
    assert ARENA_BOUNDS.left <= sc.player.pos.x <= ARENA_BOUNDS.right
    assert ARENA_BOUNDS.top <= sc.player.pos.y <= ARENA_BOUNDS.bottom


def test_aim_and_fire_in_all_360_directions(app) -> None:
    sc = _scene(app, 13)
    sc.player.pos.update(ARENA_BOUNDS.center)
    for angle in (0, 45, 90, 135, 180, 225, 270, 315):
        e = sc.spawn_enemy("parasite", 0, 0)
        e.dash_interval = 999
        e.mine_interval = 999
        v = pygame.Vector2(1, 0).rotate(angle)
        e.pos.update(sc.player.pos + v * 120)
        got = sc.aim_vector()
        assert abs(got.x - v.x) < 0.05 and abs(got.y - v.y) < 0.05
        e.alive = False
    # Firing creates a bullet along the chosen direction.
    sc.bullets.clear()
    e = sc.spawn_enemy("heavy", sc.player.pos.x + 150, sc.player.pos.y)
    e.attack_t = 999
    sc.player.aim.update(1, 0)
    sc.player.last_aim.update(1, 0)
    sc.app.held = {pygame.K_SPACE}
    for _ in range(8):
        sc.update(1 / 60)
    sc.app.held = set()
    assert sc.bullets
    assert any(b.vel.x > 0 and abs(b.vel.y) < 1e-6 for b in sc.bullets)


def test_waves_only_spawn_biomech_enemies_and_respect_cap(app) -> None:
    sc = _scene(app, 25, no_spawn=False)
    seen = set()
    peak = 0
    for _ in range(60 * 45):
        sc.update(1 / 60)
        sc.player.hit = lambda *_: False  # keep the observer alive
        alive = [e for e in sc.enemies if getattr(e, "alive", True)]
        peak = max(peak, len(alive))
        for e in alive:
            seen.add(e.kind)
        assert not hasattr(sc, "meteors")
        if sc._queue_idx >= len(sc._spawn_queue) and peak:
            break
    assert seen <= set(enemies.ENEMY_CLASSES)
    assert seen & {"parasite", "heavy", "support", "hunter"}
    assert peak <= sc.level.max_enemies


# ---------------------------------------------------------------------------
# Four enemy categories
# ---------------------------------------------------------------------------

def test_parasite_is_fast_drops_temporary_mines_and_respects_caps(app) -> None:
    sc = _scene(app, 13)
    p = sc.spawn_enemy("parasite", 600, 500)
    assert p.speed > 120
    p.dash_interval = 0.4
    p.mine_interval = 0.08
    for _ in range(60 * 4):
        sc.update(1 / 60)
        sc.player.invuln = 99
    assert len(sc.mines) <= enemies.MAX_ORGANIC_MINES
    assert sc.mines  # mines were actually dropped
    assert all(0.0 < m.ttl <= enemies.MINE_TTL + 2.0 for m in sc.mines)
    # All mines expire by TTL and never accumulate forever.
    mine_ttl = max(m.ttl for m in sc.mines)
    p.alive = False
    for _ in range(int((mine_ttl + 0.2) * 60)):
        p.mine_t = 999
        sc.update(1 / 60)
        sc.player.invuln = 99
    assert not sc.mines


def test_heavy_is_slow_armored_and_beam_plasma_hurt_it_more(app) -> None:
    sc = _scene(app, 13)
    h = sc.spawn_enemy("heavy", 700, 500)
    p = sc.spawn_enemy("parasite", 700, 600)
    assert h.speed < p.speed
    hp = h.hp
    h.damage(10, sc)
    normal = hp - h.hp
    hp = h.hp
    h.damage(10, sc, damage_type="beam")
    beam = hp - h.hp
    hp = h.hp
    h.damage(10, sc, damage_type="plasma")
    plasma = hp - h.hp
    assert h.armor > 0
    assert beam > normal * 2
    assert plasma > normal
    # Heavy telegraphs a fan before executing it.
    h2 = sc.spawn_enemy("heavy", 750, 500)
    h2.attack_t = 0.01
    sc.enemies[:] = [h2]
    h2.warn_t = 0.0
    for _ in range(3):
        sc.update(1 / 60)
    assert h2.state == "warn" and h2.warn_t > 0
    assert any(b.friendly is False for b in sc.bullets) is False
    for _ in range(80):
        sc.update(1 / 60)
        if h2.state == "attack":
            break
    assert any(not b.friendly for b in sc.bullets)


def test_support_buffs_allies_with_shell_without_healing(app) -> None:
    sc = _scene(app, 13)
    ally = sc.spawn_enemy("parasite", 700, 500)
    ally.dash_interval = 999
    ally.mine_interval = 999
    support = sc.spawn_enemy("support", 760, 500)
    support.fire_t = 999
    support.shield_t = 0.01
    for _ in range(4):
        sc.update(1 / 60)
    assert ally.support_shield > 0
    assert ally.support_source == id(support)
    hp_before = ally.hp
    # Shell absorbs damage; HP does not change until the shell breaks.
    ally.damage(4, sc)
    assert ally.hp == hp_before
    assert ally.support_shield < ally.support_shield_max
    # No healing ability: support updates never restore ally.hp.
    ally.hp = hp_before - 2.0
    hurt_hp = ally.hp
    support.shield_t = 0.01
    for _ in range(20):
        sc.update(1 / 60)
    assert ally.hp == hurt_hp
    # Killing the support clears its shell immediately.
    support.damage(9999, sc)
    assert ally.support_shield == 0.0
    assert ally.support_source is None
    # Support itself never applies a shell to itself.
    support2 = sc.spawn_enemy("support", 800, 400)
    support2.shield_t = 0.01
    support2.fire_t = 999
    for _ in range(5):
        sc.update(1 / 60)
    assert support2.support_shield == 0.0


def test_hunter_cycle_approach_telegraph_attack_retreat(app) -> None:
    sc = _scene(app, 13)
    sc.player.pos.update(ARENA_BOUNDS.center)
    hunter = sc.spawn_enemy("hunter", sc.player.pos.x + 600, sc.player.pos.y)
    hunter.warn_time = 0.25
    hunter.lunge_time = 0.20
    hunter.retreat_time = 0.35
    states = []
    for _ in range(60 * 8):
        sc.player.invuln = 99
        hunter.update(1 / 60, sc)
        if not states or states[-1] != hunter.state:
            states.append(hunter.state)
    # It approaches, telegraphs, attacks, retreats and starts another cycle.
    for expected in ("approach", "telegraph", "attack", "retreat"):
        assert expected in states, states
    assert hunter.cycles >= 1
    # After retreat it returns to approach.
    retreat_idx = states.index("retreat")
    assert "approach" in states[retreat_idx + 1:] or hunter.state == "approach"
    # During telegraph movement is stopped and a warning line is active.
    hunter2 = sc.spawn_enemy("hunter", sc.player.pos.x + 100, sc.player.pos.y)
    sc.enemies[:] = [hunter2]
    hunter2.warn_time = 0.5
    for _ in range(80):
        sc.player.invuln = 99
        hunter2.update(1 / 60, sc)
        if hunter2.state == "telegraph":
            break
    assert hunter2.telegraphing
    assert hunter2.state == "telegraph"


def test_enemy_bullets_and_mines_are_capped(app) -> None:
    sc = _scene(app, 13)
    for _ in range(battle.MAX_CH2_BULLETS * 3):
        sc.enemy_bullet(100, 100, 10, 0)
    assert sum(1 for b in sc.bullets if not b.friendly) == battle.MAX_CH2_BULLETS
    for _ in range(enemies.MAX_ORGANIC_MINES * 3):
        sc.spawn_mine(200, 200)
    assert len(sc.mines) == enemies.MAX_ORGANIC_MINES


def test_killing_enemy_rewards_sparks_score_and_cleans_up(app) -> None:
    sc = _scene(app, 13)
    e = sc.spawn_enemy("parasite", 900, 500)
    before = sc.sparks
    e.damage(9999, sc)
    assert not e.alive
    assert sc.sparks == before + e.sparks
    assert sc.score > 0 and sc.kills == 1
    sc.update(1 / 60)
    assert e not in sc.enemies


# ---------------------------------------------------------------------------
# Watch objectives and arena objects
# ---------------------------------------------------------------------------

def test_defense_objective_takes_damage_and_fails_if_destroyed(app) -> None:
    sc = _scene(app, 16)
    assert isinstance(sc.defense_target, arena_objects.DefenseTarget)
    assert sc.defense_target.alive
    hp = sc.defense_target.hp
    sc.enemy_bullet(sc.defense_target.pos.x, sc.defense_target.pos.y, 0, 0, damage=12)
    sc._collide()
    assert sc.defense_target.hp < hp
    sc.defense_target.damage(99999, sc)
    assert not sc.defense_target.alive
    sc.update(1 / 60)
    assert sc.state == "dying" and sc.finish_reason == "object"


def test_defense_watch_clears_when_waves_dead_and_target_alive(app) -> None:
    sc = _scene(app, 16)
    sc._queue_idx = len(sc._spawn_queue)
    sc.enemies.clear()
    sc.update(1 / 60)
    assert sc.state == "cleared" and sc.boss_cleared is False
    assert 60 <= sc.defense_target.hp <= sc.defense_target.max_hp


def test_escort_moves_along_route_and_does_not_end_early(app) -> None:
    sc = _scene(app, 20)
    assert isinstance(sc.escort, arena_objects.EscortObject)
    sc._queue_idx = len(sc._spawn_queue)
    sc.enemies.clear()
    start = sc.escort.pos.copy()
    for _ in range(60):
        sc.update(1 / 60)
    assert sc.state == "play"
    assert sc.escort.progress > 0.0
    assert (sc.escort.pos - start).length() > 20
    # Destroying the escort fails the watch.
    sc.escort.damage(99999, sc)
    sc.update(1 / 60)
    assert sc.state == "dying" and sc.finish_reason == "escort"


def test_escort_arrival_clears_watch(app) -> None:
    sc = _scene(app, 20)
    sc._queue_idx = len(sc._spawn_queue)
    sc.enemies.clear()
    sc.escort.progress = 0.999
    for _ in range(10):
        sc.update(1 / 60)
        if sc.state == "cleared":
            break
    assert sc.escort.arrived
    assert sc.state == "cleared"


def test_arena_objects_damage_and_cleanup(app) -> None:
    sc = _scene(app, 15)
    assert sc.covers and all(c.alive for c in sc.covers)
    cover = sc.covers[0]
    hp = cover.hp
    # Hostile bullets are intercepted by covers.
    cover_center = cover.rect.center
    sc.enemy_bullet(cover_center[0], cover_center[1], 0, 0, damage=10)
    sc._collide()
    assert cover.hp < hp
    cover.damage(99999, sc)
    assert not cover.alive
    sc.update(1 / 60)
    assert cover not in sc.covers
    # Growth watch.
    sc2 = _scene(app, 14)
    assert sc2.growths
    g = sc2.growths[0]
    sparks = sc2.sparks
    g.damage(99999, sc2)
    assert sc2.sparks > sparks
    # Hazard structure watch 11.
    sc3 = _scene(app, 23)
    assert sc3.hazard_structures
    hs = sc3.hazard_structures[0]
    hs.pulse_t = 0.01
    sc3.player.pos.update(hs.pos.x + 5, hs.pos.y)
    sc3.player.hull = 100
    sc3.player.invuln = 0
    for _ in range(50):
        sc3.update(1 / 60)
    assert sc3.player.hull < 100


def test_leader_arenas_have_no_arena_objects_or_anomalies(app) -> None:
    for index in (19, 26):
        sc = _scene(app, index)
        assert sc.growths == []
        assert sc.covers == []
        assert sc.hazard_structures == []
        assert sc.defense_target is None and sc.escort is None
        if index == 26:
            assert sc.anomaly_field.is_empty()


# ---------------------------------------------------------------------------
# Spatial anomalies
# ---------------------------------------------------------------------------

def test_gravity_pulls_ship_but_controls_stay_authoritative(app) -> None:
    sc = _scene(app, 18)
    sc.anomaly_field.clear()
    sc.anomaly_field.add("gravity", 960, 540, radius=300, strength=220)
    sc.player.pos.update(1100, 540)
    sc.player.vel.update(0, 0)
    dist0 = (sc.player.pos - pygame.Vector2(960, 540)).length()
    for _ in range(30):
        sc.update(1 / 60)
    dist1 = (sc.player.pos - pygame.Vector2(960, 540)).length()
    assert dist1 < dist0
    # Flying away under player control still works.
    sc.app.held = {pygame.K_d}
    for _ in range(40):
        sc.update(1 / 60)
    sc.app.held = set()
    assert sc.player.pos.x > 960
    assert ARENA_BOUNDS.left <= sc.player.pos.x <= ARENA_BOUNDS.right


def test_gravity_funnel_is_stronger_than_regular_attraction() -> None:
    field = AnomalyField()
    field.add("gravity", 500, 500, radius=240, strength=100)
    field.add("funnel", 1100, 500, radius=240, strength=100)
    near_gravity = field.pull_acceleration((650, 500))
    near_funnel = field.pull_acceleration((1250, 500))
    assert near_gravity.length() < near_funnel.length()
    assert near_gravity.x < 0 and near_funnel.x < 0  # both pull inward
    # A body left of an anomaly is pulled to the right (+x).
    assert field.pull_acceleration((350, 500)).x > 0
    assert field.pull_acceleration((900, 500)).x > 0


def test_distortion_changes_bullet_trajectory(app) -> None:
    field = AnomalyField()
    field.add("distortion", 960, 540, radius=240, strength=3.0)
    straight = Bullet(960, 540, 200, 0, friendly=True, life=3)
    field.step_bullet(straight, 1 / 60, ARENA_BOUNDS)
    curved = Bullet(960, 540, 200, 0, friendly=True, life=3)
    field.step_bullet(curved, 1 / 60, ARENA_BOUNDS)
    assert abs(straight.vel.y) > 0.1


def test_delay_zone_holds_then_expires_projectiles(app) -> None:
    field = AnomalyField()
    field.add("delay", 960, 540, radius=160, hold_time=0.35)
    b = Bullet(960, 540, 160, 0, friendly=True, life=3.0)
    start = b.pos.copy()
    for _ in range(10):
        field.step_bullet(b, 1 / 60, ARENA_BOUNDS)
        field.update(1 / 60)
    assert b.alive and b.pos == start  # frozen in space
    # After the hold it resumes, and the hard TTL budget removes it.
    for _ in range(240):
        field.step_bullet(b, 1 / 60, ARENA_BOUNDS)
        field.update(1 / 60)
        if not b.alive:
            break
    assert not b.alive
    # No per-bullet delay bookkeeping remains after the projectile is gone.
    assert len(field._delays) == 0


def test_delay_zone_never_accumulates_forever_for_many_bullets() -> None:
    field = AnomalyField()
    field.add("delay", 960, 540, radius=180, hold_time=1.4)
    bullets = [Bullet(960 + i, 540, 10, 0, friendly=True, life=4.0) for i in range(12)]
    for _ in range(60 * 8):
        for b in bullets:
            if b.alive:
                field.step_bullet(b, 1 / 60, ARENA_BOUNDS)
        field.update(1 / 60)
    assert all(not b.alive for b in bullets)
    assert len(field._delays) == 0


def test_rift_transports_bullets_to_paired_exit(app) -> None:
    field = AnomalyField()
    field.add("rift", 400, 300, exit=(1400, 700), radius=30)
    b = Bullet(380, 300, 120, 0, friendly=True, life=2.0)
    for _ in range(20):
        field.step_bullet(b, 1 / 60, ARENA_BOUNDS)
        field.update(1 / 60)
    assert b.pos.x > 1200  # teleported to the far mouth, not drifting locally


def test_anomaly_field_draws_every_type(app) -> None:
    sc = _scene(app, 18)
    assert not sc.anomaly_field.is_empty()
    surf = pygame.Surface((S.ARENA_W, S.ARENA_H), pygame.SRCALPHA)
    sc.anomaly_field.draw(surf, 1.0)
    sc.draw(app.canvas)
    # All four anomaly families exist in watch 6.
    assert sc.anomaly_field.gravity and sc.anomaly_field.distortions
    assert sc.anomaly_field.delays and sc.anomaly_field.rifts


# ---------------------------------------------------------------------------
# Weapons: beam, gravity plasma, alien modifications
# ---------------------------------------------------------------------------

def _equip_beam(app):
    app.progress["unlocked"] = 26
    app.progress["owned_weapons"] = ["impulse", "beam"]
    app.progress["active_weapon"] = "beam"


def test_plasma_beam_pierces_targets_drains_and_recharges(app) -> None:
    _equip_beam(app)
    sc = _scene(app, 13)
    assert sc.player.weapon == "beam"
    sc.player.pos.update(900, 700)
    e1 = sc.spawn_enemy("parasite", 900, 520)
    e2 = sc.spawn_enemy("parasite", 900, 360)
    for e in (e1, e2):
        e.dash_interval = 999
        e.mine_interval = 999
    hp1, hp2 = e1.hp, e2.hp
    app.held = {pygame.K_SPACE}
    for _ in range(45):
        sc.update(1 / 60)
        sc.player.pos.update(900, 700)  # hold position for a clean line
    app.held = set()
    # Both targets along the beam path were damaged (piercing).
    assert (not e1.alive) or e1.hp < hp1
    assert (not e2.alive) or e2.hp < hp2
    assert sc.beam_state.charge < 1.0
    assert sc.beam_state.charge > 0.0
    # Hold until the emitter overheats and starts recharging.
    app.held = {pygame.K_SPACE}
    for _ in range(int(260)):
        sc.update(1 / 60)
        if sc.beam_state.recharging:
            break
    assert sc.beam_state.recharging
    assert sc.beam_state.recharge_t > 0.0
    # While recharging other weapons remain available.
    assert sc._switch_weapon("impulse") is True
    assert sc.player.weapon == "impulse"
    app.held = {pygame.K_SPACE}
    sc.bullets.clear()
    for _ in range(10):
        sc.update(1 / 60)
    app.held = set()
    assert any(b.friendly for b in sc.bullets)
    # Wait for the recharge to finish, switch back and fire again.
    for _ in range(int(3.0 * 60)):
        sc.update(1 / 60)
    assert not sc.beam_state.recharging
    assert sc.beam_state.charge == pytest.approx(1.0)
    assert sc._switch_weapon("beam") is True
    app.held = {pygame.K_SPACE}
    before = sc.beam_state.charge
    for _ in range(10):
        sc.update(1 / 60)
    app.held = set()
    assert sc.beam_state.charge < before


def test_plasma_beam_is_strong_against_armored_enemies(app) -> None:
    _equip_beam(app)
    sc = _scene(app, 13)
    sc.player.pos.update(900, 760)
    h = sc.spawn_enemy("heavy", 900, 500)
    h.attack_t = 999
    hp = h.hp
    app.held = {pygame.K_SPACE}
    for _ in range(30):
        sc.update(1 / 60)
        sc.player.pos.update(900, 760)
        h.pos.update(900, 500)
    app.held = set()
    beam_damage = hp - h.hp
    # Compare with the same duration of impulse fire on a fresh heavy's HP.
    h2 = sc.spawn_enemy("heavy", 900, 500)
    h2.attack_t = 999
    hp2 = h2.hp
    sc._switch_weapon("impulse")
    sc.bullets.clear()
    app.held = {pygame.K_SPACE}
    for _ in range(30):
        sc.update(1 / 60)
        sc.player.pos.update(900, 760)
        h2.pos.update(900, 500)
    app.held = set()
    assert beam_damage > (hp2 - h2.hp)


def test_plasma_beam_also_works_in_chapter_one(app) -> None:
    _equip_beam(app)
    scene = scenes.PlayScene(app, CH1_LEVELS[1])
    app.scene = scene
    scene.state = "play"
    scene.cursor_screen = lambda: None
    scene.spawner.stopped = True
    scene.meteors.clear()
    scene.enemies.clear()
    enemy = scene.enemies[0] if scene.enemies else None
    enemy = __import__("game.entities", fromlist=["make_enemy"]).make_enemy("seeker", 320, 1.0)
    enemy.pos.update(320, 180)
    scene.enemies.append(enemy)
    enemy_hp = enemy.hp
    app.held = {pygame.K_SPACE}
    for _ in range(30):
        enemy.pos.update(320, 180)
        scene.update(1 / 60)
    app.held = set()
    assert (not enemy.alive) or enemy.hp < enemy_hp
    assert not any(b.friendly for b in scene.bullets)  # beam spawns no bullets
    scene.draw(app.canvas)


def test_gravity_plasma_pulls_enemies_and_respects_boss_immunity(app) -> None:
    app.progress["unlocked"] = 26
    app.progress["owned_weapons"] = ["impulse", "plasma"]
    app.progress["active_weapon"] = "plasma"
    assert progression.grant_alien_mod(app.progress, "gravity_plasma")
    assert progression.gravity_plasma_enabled(app.progress)
    sc = _scene(app, 13)
    assert sc.player.gravity_plasma is True
    # Enemy near a plasma burst is pulled toward its centre.
    e = sc.spawn_enemy("parasite", 1120, 540)
    e.dash_interval = 999
    e.mine_interval = 999
    d0 = (e.pos - pygame.Vector2(960, 540)).length()
    sc._explode_plasma(960, 540, 64.8, 2)
    assert sc.gravity_pulls
    for _ in range(20):
        e.pos.update(1120, 540)  # neutralise its own AI for a pure pull test
        sc.update(1 / 60)
        e.pos.update(e.pos)
    # Check the pull moved it closer within a controlled step.
    sc2 = _scene(app, 13)
    e2 = sc2.spawn_enemy("parasite", 1120, 540)
    e2.dash_interval = 999
    e2.mine_interval = 999
    weapons.spawn_gravity_pull(sc2, 960, 540, radius=200, strength=300, duration=1.0)
    for _ in range(20):
        weapons.update_gravity_pulls(sc2, 1 / 60)
    assert (e2.pos - pygame.Vector2(960, 540)).length() < d0
    # Bosses are immune unless their config explicitly allows gravity.
    b = sc2.debug_spawn_boss("fortress")
    assert b.gravity_susceptible is False
    bpos = b.pos.copy()
    weapons.spawn_gravity_pull(sc2, b.pos.x + 80, b.pos.y, radius=200, strength=300, duration=1.0)
    for _ in range(20):
        weapons.update_gravity_pulls(sc2, 1 / 60)
    assert b.pos == bpos
    sc3 = _scene(app, 21)
    distorter = sc3.debug_spawn_boss("distorter")
    assert distorter.gravity_susceptible is True
    distorter.core_vulnerable = True
    distorter.targetable = True
    distorter.pos.update(1000, 600)
    start = distorter.pos.copy()
    weapons.spawn_gravity_pull(sc3, 900, 600, radius=220, strength=300, duration=1.0)
    for _ in range(20):
        weapons.update_gravity_pulls(sc3, 1 / 60, ARENA_BOUNDS)
    assert distorter.pos.x < start.x


@pytest.mark.parametrize("mod_id", [
    "amplified_impulse", "warped_shot", "biomech_engine", "rebuilt_hull",
    "gravity_plasma",
])
def test_alien_mods_have_positive_and_negative_effects(app, mod_id) -> None:
    app.progress["unlocked"] = 26
    spec = progression.ALIEN_MODS[mod_id]
    assert spec.positive and spec.negative
    base_stats = progression.ship_stats(app.progress)
    base_alien = progression.alien_stats(app.progress)
    assert progression.grant_alien_mod(app.progress, mod_id) is True
    assert mod_id in app.progress["alien_mods_owned"]
    assert progression.alien_slot(app.progress, spec.slot) == mod_id
    new_stats = progression.ship_stats(app.progress)
    new_alien = progression.alien_stats(app.progress)
    changed = (new_stats != base_stats) or (new_alien != base_alien)
    assert changed
    # Each mod carries both a positive and a drawback in its effect table.
    assert set(spec.effects)
    assert spec.positive != spec.negative


def test_alien_mods_apply_in_battle_and_persist(app) -> None:
    app.progress["unlocked"] = 26
    base_armor = progression.ship_stats(app.progress)["armor_bonus"]
    progression.grant_alien_mod(app.progress, "biomech_engine")
    stats = progression.ship_stats(app.progress)
    alien = progression.alien_stats(app.progress)
    assert stats["armor_bonus"] == base_armor - 15
    assert alien["speed_mult"] == pytest.approx(1.20)
    sc = _scene(app, 13)
    assert sc.player.speed_mult == pytest.approx(1.20)
    assert sc.player.max_hull == pytest.approx(sc.level.player_hull + stats["armor_bonus"])
    # Wrong-slot installation and duplicates are rejected/sanitized.
    assert progression.install_alien_mod(app.progress, "warped_shot") is False
    assert progression.grant_alien_mod(app.progress, "biomech_engine") is False
    # Uninstall works, save/load keeps inventory and slots.
    app.progress["alien_mods_owned"].append("amplified_impulse")
    assert progression.install_alien_mod(app.progress, "amplified_impulse") is True
    assert progression.alien_slot(app.progress, "weapon") == "amplified_impulse"
    assert progression.uninstall_alien_mod(app.progress, "hull") is True
    assert progression.alien_slot(app.progress, "hull") is None
    app._save()
    loaded = __import__("game.save", fromlist=["load"]).load(app.save_path)
    assert loaded["alien_mods_owned"] == ["biomech_engine", "amplified_impulse"]
    assert loaded["alien_mods"] == {"weapon": "amplified_impulse", "hull": None}


def test_warped_shot_gives_bullets_curved_paths(app) -> None:
    app.progress["unlocked"] = 26
    progression.grant_alien_mod(app.progress, "warped_shot")
    sc = _scene(app, 13)
    assert sc.player.warped_shot is True
    sc.player.aim.update(0, -1)
    sc.player.last_aim.update(0, -1)
    sc.app.held = set()
    sc.player.fire(sc)
    sc.player.fire_t = 0
    sc.player.fire(sc)
    assert len(sc.bullets) == 2
    assert sc.bullets[0].curve != 0.0 and sc.bullets[1].curve == -sc.bullets[0].curve
    b = sc.bullets[0]
    vx0, vy0 = b.vel.x, b.vel.y
    for _ in range(10):
        b.update(1 / 60, ARENA_BOUNDS)
    assert abs(b.vel.x - vx0) > 0.1 or abs(b.vel.y - vy0) > 0.1


def test_amplified_impulse_adds_damage_and_slows_dash(app) -> None:
    app.progress["unlocked"] = 26
    base = progression.ship_stats(app.progress)["dash_cd_mult"]
    progression.grant_alien_mod(app.progress, "amplified_impulse")
    assert progression.ship_stats(app.progress)["dash_cd_mult"] > base
    sc = _scene(app, 13)
    assert sc.player.impulse_bonus == 1
    sc.player.weapon = "impulse"
    sc.player.aim.update(0, -1)
    sc.player.last_aim.update(0, -1)
    sc.player.fire(sc)
    assert sc.bullets[-1].damage == 2


def test_special_heavy_drops_alien_mod_and_completion_is_safe(app) -> None:
    app.progress["unlocked"] = 26
    sc = _scene(app, 16)
    # Watch 16 carries the biomech engine mod; first special heavy drops it.
    e = sc.spawn_enemy("heavy", 900, 500, special=True, drop_mod="biomech_engine")
    sc.kill_enemy(e)
    assert "biomech_engine" in progression.alien_mods_owned(app.progress)
    assert any(mp.mod_id == "biomech_engine" for mp in sc.mod_pickups)
    # Finishing the watch grants any missed special mod exactly once.
    sc2 = _scene(app, 17)
    sc2._queue_idx = len(sc2._spawn_queue)
    sc2.enemies.clear()
    sc2.update(1 / 60)
    assert sc2.state == "cleared"
    assert "amplified_impulse" in progression.alien_mods_owned(app.progress)


# ---------------------------------------------------------------------------
# Workshop UI for beam and alien tab
# ---------------------------------------------------------------------------

def test_workshop_alien_tab_equips_unequips_and_persists(app) -> None:
    app.progress["unlocked"] = 26
    app.progress["sparks"] = 500
    panel = workshop.WorkshopPanel(app)
    panel.tab = list(workshop.TAB_KEYS).index("alien")
    assert panel.row_ids() == progression.ALIEN_MOD_ORDER
    mod_id = "gravity_plasma"
    panel.row_index = list(panel.row_ids()).index(mod_id)
    # Not owned: cannot equip.
    assert panel.activate() == "locked"
    panel.draw(app.canvas)
    # Drop -> owned -> workshop equips and persists.
    progression.grant_alien_mod(app.progress, mod_id)
    progression.uninstall_alien_mod(app.progress, "weapon")
    assert panel.activate() == "equipped"
    assert progression.alien_slot(app.progress, "weapon") == mod_id
    panel.draw(app.canvas)
    assert panel.activate() == "unequipped"
    assert progression.alien_slot(app.progress, "weapon") is None
    assert __import__("game.save", fromlist=["load"]).load(app.save_path)["alien_mods"]["weapon"] is None
    # Draw every row of all tabs without errors.
    for tab in range(len(workshop.TAB_KEYS)):
        panel.tab = tab
        for row in range(len(panel.row_ids())):
            panel.row_index = row
            panel.update(1 / 60)
            panel.draw(app.canvas)


def test_fifth_weapon_buy_and_ui_rows(app) -> None:
    app.progress["unlocked"] = 13
    app.progress["sparks"] = 200
    app.progress["owned_weapons"] = ["impulse"]
    app.progress["active_weapon"] = "impulse"
    spec = progression.WEAPONS["beam"]
    assert spec.beam and spec.beam_dps > 0 and spec.beam_duration > 0 and spec.beam_recharge > 0
    assert progression.weapon_unlocked(app.progress, "beam")
    assert progression.buy_weapon(app.progress, "beam") is True
    assert app.progress["active_weapon"] == "beam"
    assert app.progress["sparks"] == 20
    panel = workshop.WorkshopPanel(app)
    assert "beam" in panel.row_ids(0)
    panel.tab = 0
    panel.row_index = list(panel.row_ids()).index("beam")
    panel.update(1 / 60)
    panel.draw(app.canvas)
    # Locked before chapter 2.
    fresh = {"unlocked": 12, "owned_weapons": ["impulse"], "active_weapon": "impulse",
             "sparks": 999, "ship_upgrades": {}, "station_upgrades": {}}
    assert progression.buy_weapon(fresh, "beam") is False


# ---------------------------------------------------------------------------
# Leviathan interventions (watch 10-13 escalation)
# ---------------------------------------------------------------------------

def test_intervention_stages_escalate_and_respect_saved_flags() -> None:
    from game.chapter2.interventions import STAGES, effective_stage
    # Baseline configs: early signals -> silhouettes -> raids -> presence ->
    # constant before the finale.
    assert levels.LEVEL_BY_INDEX[13].intervention == "signals"
    assert levels.LEVEL_BY_INDEX[16].intervention == "silhouette"
    assert levels.LEVEL_BY_INDEX[18].intervention == "raids"
    assert levels.LEVEL_BY_INDEX[22].intervention == "presence"
    assert levels.LEVEL_BY_INDEX[25].intervention == "constant"
    assert effective_stage("signals", 1, {}) == "signals"
    assert effective_stage("silhouette", 4, {}) == "silhouette"
    # Saved story flags escalate later watches after load.
    flags = {"leviathan_met": True, "alien_memories_seen": True,
             "sova_stage": 4, "beacon_activity": True,
             "forbidden_section_signal": True}
    assert effective_stage("signals", 8, flags) == "presence"
    assert effective_stage("silhouette", 10, flags) in ("presence", "raids")
    assert effective_stage("raids", 13, flags) == "constant"
    assert effective_stage("presence", 13, flags) == "constant"
    assert effective_stage(None, 14, flags) is None
    assert STAGES == ("signals", "silhouette", "raids", "presence", "constant")


def test_interventions_gradual_and_do_not_turn_watches_into_boss_fights(app) -> None:
    # Early watch: only distant signals, no hostile volleys and no boss.
    sc = _scene(app, 13, no_spawn=True)
    sc.player.invuln = 99
    for _ in range(60 * 9):
        sc.update(1 / 60)
    assert sc.boss is None and not sc.boss_spawned
    assert sc.intervention.stage == "signals"
    assert sc.intervention.blips or sc.intervention.silhouette_t >= 0
    assert sc.intervention.attacks == []
    assert not any(not b.friendly for b in sc.bullets)
    # Late ordinary watch: constant presence, off-screen attacks and a small
    # kin escort, but still not a boss fight.
    sc2 = _scene(app, 25, no_spawn=True)
    sc2.player.invuln = 99
    saw_attack = False
    for _ in range(60 * 15):
        sc2.update(1 / 60)
        if sc2.intervention.attacks:
            saw_attack = True
    assert sc2.intervention.stage == "constant"
    assert saw_attack
    assert sc2.live_boss_adds() >= 1
    assert sc2.live_boss_adds() <= 2
    assert sc2.boss is None and not sc2.boss_spawned
    sc2.draw(app.canvas)


def test_flags_escalate_intervention_after_reload(app) -> None:
    app.progress["unlocked"] = 26
    app.progress["story_flags"] = {
        "leviathan_met": True, "alien_memories_seen": True,
        "beacon_activity": True, "forbidden_section_signal": True,
        "sova_stage": 5,
    }
    sc = _scene(app, 24, no_spawn=True)   # before the forbidden section
    assert sc.intervention.stage == "presence"
    sc2 = _scene(app, 25, no_spawn=True)  # immediate pre-finale presence
    assert sc2.intervention.stage == "constant"
