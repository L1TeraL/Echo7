"""Biomechanical swarm of chapter 2.

Four mandatory categories (parasite, heavy, support, hunter) plus the small
Leviathan kin used by the leader fights and temporary organic mines.  Every
class keeps its tuning in attributes so tests and level configs can inspect
and adjust it; all movement is freely 2D inside the arena bounds.
"""
from __future__ import annotations

import math
import random

import pygame

from .. import settings as S
from ..fx import Ring
from . import art as A2

MAX_ORGANIC_MINES = 10
MINE_TTL = 6.5
SUPPORT_SHIELD_RADIUS = 205.0
SUPPORT_SHIELD_CAP = 16.0
SUPPORT_SHIELD_REFRESH = 1.6


def _clamp_arena(pos, ctx, margin: float = 14.0):
    bounds = getattr(ctx, "arena_bounds", None)
    if bounds is None:
        return
    pos.x = max(bounds.left + margin, min(bounds.right - margin, pos.x))
    pos.y = max(bounds.top + margin, min(bounds.bottom - margin, pos.y))


def _dist(a, b) -> float:
    return (a - b).length()


class BiomechEnemy:
    kind = "parasite"
    name = "ПАРАЗИТ"
    radius = 8
    contact_damage = 10
    score = 30
    sparks = 3
    armor = 0.0
    shards = 0
    targets_objective = False

    def __init__(self, x: float, y: float, tier: float = 1.0, rng: random.Random | None = None):
        self.pos = pygame.Vector2(float(x), float(y))
        self.vel = pygame.Vector2()
        self.tier = float(tier)
        self.rng = rng or random.Random(int(x * 13 + y * 7))
        self.t = self.rng.uniform(0.0, 4.0)
        self.alive = True
        self.flash = 0.0
        self.angle = 0.0
        self.max_hp = 1.0
        self.hp = 1.0
        self.support_shield = 0.0
        self.support_shield_max = SUPPORT_SHIELD_CAP
        self.support_source: int | None = None
        self.dash_warn = 0.0
        self.objective_fire_t = self.rng.uniform(1.8, 3.2)

    # -- damage / lifecycle -------------------------------------------
    def damage(self, amount, ctx, *, hit_pos=None, damage_type=None) -> None:
        if not self.alive:
            return
        amount = float(amount)
        if amount <= 0:
            return
        if self.support_shield > 0.0:
            absorbed = min(self.support_shield, amount)
            self.support_shield -= absorbed
            amount -= absorbed
            self.flash = max(self.flash, 0.10)
            if self.support_shield <= 1e-6:
                self.support_shield = 0.0
                self.support_source = None
                self._on_shield_break(ctx)
            if amount <= 1e-6:
                return
        if self.armor > 0.0:
            if damage_type == "beam":
                amount *= 1.75
            elif damage_type == "plasma":
                amount *= 1.25
            else:
                amount *= (1.0 - self.armor)
        self.hp -= amount
        self.flash = 0.14
        if self.hp <= 0.0:
            self.hp = 0.0
            self._die(ctx)

    def _on_shield_break(self, ctx) -> None:
        fx = getattr(ctx, "fx", None)
        if fx is not None:
            fx.rings.append(Ring(self.pos.x, self.pos.y, 24, 0.24, S.CYAN, 1))
            fx.spark(self.pos.x, self.pos.y, S.CYAN, 5, 80, 0.22, 1)

    def _die(self, ctx) -> None:
        if not self.alive:
            return
        self.alive = False
        self._break_shells(ctx)
        killer = getattr(ctx, "kill_enemy", None)
        if callable(killer):
            killer(self)

    def _break_shells(self, ctx) -> None:
        for other in getattr(ctx, "enemies", ()) or ():
            if other is self:
                continue
            if getattr(other, "support_source", None) == id(self):
                other.support_shield = 0.0
                other.support_source = None
                fx = getattr(ctx, "fx", None)
                if fx is not None:
                    fx.rings.append(Ring(other.pos.x, other.pos.y, 26, 0.28, S.CYAN, 1))

    def on_hit_player(self, ctx) -> None:
        self._die_no_reward(ctx)

    def _die_no_reward(self, ctx) -> None:
        if not self.alive:
            return
        self.alive = False
        self._break_shells(ctx)
        fx = getattr(ctx, "fx", None)
        if fx is not None:
            fx.explosion(self.pos.x, self.pos.y, S.MAGENTA, 0.8, 0.25)
        sfx = getattr(ctx, "sfx", None)
        if callable(sfx):
            sfx("explode", 0.4)

    # -- common helpers -----------------------------------------------
    def _player_vec(self, ctx) -> pygame.Vector2:
        return ctx.player.pos - self.pos

    def _steer(self, direction: pygame.Vector2, speed: float, dt: float, ctx, accel: float = 700.0):
        if direction.length_squared() > 1e-9:
            direction = direction.normalize()
        self.vel = self.vel.move_towards(direction * speed, accel * dt)
        self.pos += self.vel * dt
        _clamp_arena(self.pos, ctx, self.radius + 4)
        if self.vel.length_squared() > 4.0:
            self.angle = math.atan2(self.vel.y, self.vel.x)

    def _fire_at(self, ctx, tx: float, ty: float, speed: float, damage: float = 8.0) -> None:
        dx, dy = tx - self.pos.x, ty - self.pos.y
        if abs(dx) + abs(dy) < 1e-6:
            return
        dist = math.hypot(dx, dy)
        fire = getattr(ctx, "enemy_bullet", None)
        if callable(fire):
            fire(self.pos.x, self.pos.y, dx / dist * speed, dy / dist * speed, damage=damage)

    def _fire_fan(self, ctx, center: float, count: int, spread: float, speed: float, damage: float) -> None:
        fire = getattr(ctx, "enemy_bullet", None)
        if not callable(fire):
            return
        for i in range(count):
            if count == 1:
                a = center
            else:
                a = center - spread / 2.0 + spread * i / (count - 1)
            fire(self.pos.x, self.pos.y, math.cos(a) * speed, math.sin(a) * speed, damage=damage)

    def _objective_fire(self, dt: float, ctx) -> None:
        """Some enemies periodically shoot the protected/escorted object."""
        if not self.targets_objective:
            return
        obj = None
        getter = getattr(ctx, "objective_target", None)
        if callable(getter):
            obj = getter()
        if obj is None or not getattr(obj, "alive", True):
            return
        self.objective_fire_t -= dt
        if self.objective_fire_t <= 0.0:
            self.objective_fire_t = max(1.2, 3.0 - self.tier * 0.12)
            self._fire_at(ctx, obj.pos.x, obj.pos.y, 170.0, damage=7.0)

    def update(self, dt: float, ctx) -> None:
        self.t += dt
        self.flash = max(0.0, self.flash - dt)

    def draw(self, surf: pygame.Surface) -> None:
        A2.draw_parasite(surf, self.pos, self.t, self.angle, self.flash, radius=self.radius)


class Parasite(BiomechEnemy):
    kind = "parasite"
    name = "ПАРАЗИТ"
    radius = 8
    contact_damage = 12
    score = 35
    sparks = 3
    targets_objective = True
    dash_interval = 1.75
    mine_interval = 2.7

    def __init__(self, x, y, tier=1.0, rng=None):
        super().__init__(x, y, tier, rng)
        self.max_hp = 6.0 + self.tier * 1.8
        self.hp = self.max_hp
        self.speed = 150.0 + self.tier * 12.0
        self.dash_cd = self.rng.uniform(0.7, 1.6)
        self.dash_warn = 0.0
        self.dash_t = 0.0
        self.dash_dir = pygame.Vector2(0, -1)
        self.mine_t = self.rng.uniform(0.8, 2.0)
        self.state = "chase"

    def update(self, dt: float, ctx) -> None:
        super().update(dt, ctx)
        delta = self._player_vec(ctx)
        dist = delta.length()
        self.dash_cd -= dt
        self.dash_warn = max(0.0, self.dash_warn - dt)
        self.mine_t -= dt
        self._objective_fire(dt, ctx)

        if self.mine_t <= 0.0:
            self.mine_t = self.mine_interval
            spawner = getattr(ctx, "spawn_mine", None)
            if callable(spawner):
                spawner(self.pos.x, self.pos.y, owner=self)
            elif hasattr(ctx, "mines"):
                if len(ctx.mines) < MAX_ORGANIC_MINES:
                    ctx.mines.append(OrganicMine(self.pos.x, self.pos.y))

        if self.dash_t > 0.0:
            self.dash_t -= dt
            self.state = "dash"
            self.pos += self.dash_dir * (430.0 + self.tier * 12.0) * dt
            _clamp_arena(self.pos, ctx, self.radius + 4)
            self.angle = math.atan2(self.dash_dir.y, self.dash_dir.x)
            fx = getattr(ctx, "fx", None)
            if fx is not None and int(self.t * 30) % 2 == 0:
                fx.trail(self.pos.x, self.pos.y, S.AMBER, 1, 3, 0.16)
            return

        if self.dash_warn > 0.0:
            self.state = "dash_warn"
            self.vel *= max(0.0, 1.0 - dt * 6.0)
            self.pos += self.vel * dt
            _clamp_arena(self.pos, ctx, self.radius + 4)
            if dist > 1.0:
                self.dash_dir = delta / dist
            self.angle = math.atan2(self.dash_dir.y, self.dash_dir.x)
            return

        if self.dash_cd <= 0.0 and dist < 360.0 and dist > 30.0:
            self.dash_cd = self.dash_interval + self.rng.uniform(-0.25, 0.35)
            self.dash_warn = 0.34
            self.state = "dash_warn"
            self.dash_dir = delta.normalize() if dist > 1e-6 else pygame.Vector2(0, -1)
            sfx = getattr(ctx, "sfx", None)
            if callable(sfx):
                sfx("warning", 0.22)
            return
        self.state = "chase"
        direction = delta if dist > 1e-6 else pygame.Vector2(0, -1)
        # Sharp jitter in the approach keeps the parasite hard to track.
        wobble = math.sin(self.t * 7.3 + self.pos.x * 0.03) * 0.55
        self._steer(direction.rotate(math.degrees(wobble)), self.speed, dt, ctx, accel=900.0)

    def draw(self, surf: pygame.Surface) -> None:
        if self.dash_warn > 0.0:
            start = (int(self.pos.x), int(self.pos.y))
            end = (int(self.pos.x + self.dash_dir.x * 70), int(self.pos.y + self.dash_dir.y * 70))
            pygame.draw.line(surf, S.AMBER, start, end, 1)
            pygame.draw.circle(surf, S.AMBER, start, 12, 1)
        A2.draw_parasite(surf, self.pos, self.t, self.angle, self.flash,
                         warn=self.dash_warn > 0.0, radius=self.radius)
        if self.support_shield > 0:
            A2.draw_shell(surf, self.pos, self.radius + 5, self.t,
                          self.support_shield / max(1.0, self.support_shield_max))


class Heavy(BiomechEnemy):
    kind = "heavy"
    name = "ТЯЖЁЛЫЙ"
    radius = 18
    contact_damage = 20
    score = 110
    sparks = 9
    armor = 0.45
    targets_objective = True

    def __init__(self, x, y, tier=1.0, rng=None):
        super().__init__(x, y, tier, rng)
        self.max_hp = 38.0 + self.tier * 14.0
        self.hp = self.max_hp
        self.speed = 48.0 + self.tier * 4.0
        self.attack_t = self.rng.uniform(1.4, 2.4)
        self.warn_t = 0.0
        self.warn_dir = pygame.Vector2(0, -1)
        self.state = "advance"
        self.special = False
        self.drop_mod: str | None = None

    def update(self, dt: float, ctx) -> None:
        super().update(dt, ctx)
        delta = self._player_vec(ctx)
        dist = delta.length()
        self._objective_fire(dt, ctx)
        if self.warn_t > 0.0:
            self.state = "warn"
            self.warn_t -= dt
            self.vel *= max(0.0, 1.0 - dt * 5.0)
            self.pos += self.vel * dt
            _clamp_arena(self.pos, ctx, self.radius + 4)
            if self.warn_t <= 0.0:
                self.state = "attack"
                center = math.atan2(self.warn_dir.y, self.warn_dir.x) if self.warn_dir.length_squared() else 0.0
                self._fire_fan(ctx, center, 5, 0.72, 170.0 + self.tier * 8.0,
                               damage=11.0 + self.tier)
                fx = getattr(ctx, "fx", None)
                if fx is not None:
                    fx.rings.append(Ring(self.pos.x, self.pos.y, 42, 0.28, S.RED, 2))
                sfx = getattr(ctx, "sfx", None)
                if callable(sfx):
                    sfx("explode", 0.3)
            return
        self.attack_t -= dt
        if self.attack_t <= 0.0 and dist < 520.0:
            self.attack_t = max(2.2, 3.6 - self.tier * 0.10)
            self.warn_t = 0.85
            self.warn_dir = delta.normalize() if dist > 1e-6 else pygame.Vector2(0, -1)
            self.state = "warn"
            sfx = getattr(ctx, "sfx", None)
            if callable(sfx):
                sfx("warning", 0.3)
            return
        self.state = "advance"
        direction = delta if dist > 1e-6 else pygame.Vector2(0, -1)
        self._steer(direction, self.speed, dt, ctx, accel=220.0)

    def draw(self, surf: pygame.Surface) -> None:
        if self.warn_t > 0.0:
            # Wide fan telegraph.
            center = math.atan2(self.warn_dir.y, self.warn_dir.x) if self.warn_dir.length_squared() else 0.0
            r = 150
            for off in (-0.36, 0.0, 0.36):
                a = center + off
                pygame.draw.line(surf, S.RED, (int(self.pos.x), int(self.pos.y)),
                                 (int(self.pos.x + math.cos(a) * r), int(self.pos.y + math.sin(a) * r)), 1)
            A2.draw_telegraph_zone(surf, (int(self.pos.x - self.radius - 5),
                                          int(self.pos.y - self.radius - 5),
                                          int((self.radius + 5) * 2), int((self.radius + 5) * 2)),
                                   self.t, S.AMBER, 1.0 - self.warn_t / 0.85)
        A2.draw_heavy(surf, self.pos, self.t, self.angle, self.flash,
                      radius=self.radius, armor_ratio=1.0)
        if self.special:
            pygame.draw.circle(surf, S.AMBER_HOT, (int(self.pos.x), int(self.pos.y)),
                               self.radius + 7, 1)
        if self.support_shield > 0:
            A2.draw_shell(surf, self.pos, self.radius + 6, self.t,
                          self.support_shield / max(1.0, self.support_shield_max))


class Support(BiomechEnemy):
    kind = "support"
    name = "ПОДДЕРЖКА"
    radius = 11
    contact_damage = 8
    score = 75
    sparks = 6
    targets_objective = False

    def __init__(self, x, y, tier=1.0, rng=None):
        super().__init__(x, y, tier, rng)
        self.max_hp = 13.0 + self.tier * 3.5
        self.hp = self.max_hp
        self.speed = 92.0
        self.shield_t = self.rng.uniform(0.3, 0.9)
        self.shield_cap = SUPPORT_SHIELD_CAP + self.tier * 1.5
        self.shield_range = SUPPORT_SHIELD_RADIUS
        self.fire_t = self.rng.uniform(1.5, 2.8)
        self.pulse = 0.0
        self.state = "support"

    def shielded_allies(self, ctx) -> list:
        allies = []
        for other in getattr(ctx, "enemies", ()) or ():
            if other is self or not getattr(other, "alive", True):
                continue
            if (other.pos - self.pos).length() <= self.shield_range:
                allies.append(other)
        return allies

    def update(self, dt: float, ctx) -> None:
        super().update(dt, ctx)
        delta = self._player_vec(ctx)
        dist = delta.length()
        self.pulse = max(0.0, self.pulse - dt)
        # Keep a comfortable stand-off distance and strafe.
        direction = pygame.Vector2()
        if dist > 0.0 and dist < 220.0:
            direction = -delta / dist
        elif dist > 330.0:
            direction = delta / dist
        else:
            strafe = pygame.Vector2(-delta.y, delta.x)
            if strafe.length_squared() > 1e-6:
                direction = strafe.normalize() * (1 if int(self.t / 3.0) % 2 == 0 else -1)
        self._steer(direction, self.speed * 0.7, dt, ctx, accel=320.0)

        self.shield_t -= dt
        if self.shield_t <= 0.0:
            self.shield_t = SUPPORT_SHIELD_REFRESH
            applied = False
            for ally in self.shielded_allies(ctx):
                if getattr(ally, "support_shield", 0.0) > 0.0:
                    continue
                ally.support_shield_max = self.shield_cap
                ally.support_shield = self.shield_cap
                ally.support_source = id(self)
                applied = True
                fx = getattr(ctx, "fx", None)
                if fx is not None:
                    fx.rings.append(Ring(ally.pos.x, ally.pos.y, 26, 0.24, S.CYAN, 1))
            if applied and hasattr(ctx, "radio"):
                # Rare combat bark; the battle scene deduplicates radio spam.
                pass
            self.pulse = 0.35

        self.fire_t -= dt
        if self.fire_t <= 0.0 and dist < 620.0:
            self.fire_t = 3.1
            self._fire_at(ctx, ctx.player.pos.x, ctx.player.pos.y, 185.0, damage=8.0)
            sfx = getattr(ctx, "sfx", None)
            if callable(sfx):
                sfx("enemy_shoot", 0.28)

    def draw(self, surf: pygame.Surface) -> None:
        A2.draw_support(surf, self.pos, self.t, self.flash, self.radius, self.pulse)
        if self.shield_t < 0.4:
            # Charging pulse: a thin dashed radius ring instead of a large
            # filled square, which would dominate the whole playfield.
            rr = int(self.shield_range)
            A2.draw_telegraph_ring(surf, self.pos, rr, S.CYAN, self.t * 1.5, 1)
            A2.draw_telegraph_ring(surf, self.pos, max(18, rr - 10), S.CYAN_DIM, self.t * 1.2, 1)
            pygame.draw.circle(surf, S.CYAN, (int(self.pos.x), int(self.pos.y)), 18 + int(self.pulse * 8), 1)
        if self.support_shield > 0:
            A2.draw_shell(surf, self.pos, self.radius + 5, self.t,
                          self.support_shield / max(1.0, self.support_shield_max))


class Hunter(BiomechEnemy):
    kind = "hunter"
    name = "ОХОТНИК"
    radius = 12
    contact_damage = 15
    score = 90
    sparks = 7
    targets_objective = True
    approach_speed = 190.0
    retreat_speed = 235.0
    lunge_speed = 540.0
    warn_time = 0.55
    lunge_time = 0.28
    retreat_time = 1.05

    def __init__(self, x, y, tier=1.0, rng=None):
        super().__init__(x, y, tier, rng)
        self.max_hp = 11.0 + self.tier * 2.6
        self.hp = self.max_hp
        self.state = "approach"
        self.state_t = 0.0
        self.lunge_dir = pygame.Vector2(0, -1)
        self.cycles = 0
        self.attack_done = False
        self.state_t = 0.0

    @property
    def telegraphing(self) -> bool:
        return self.state == "telegraph"

    def update(self, dt: float, ctx) -> None:
        super().update(dt, ctx)
        delta = self._player_vec(ctx)
        dist = delta.length()
        self.state_t += dt
        self._objective_fire(dt, ctx)
        if self.state == "approach":
            if dist < 155.0 and dist > 0.0:
                self.state = "telegraph"
                self.state_t = 0.0
                self.lunge_dir = delta / dist
                self.attack_done = False
                sfx = getattr(ctx, "sfx", None)
                if callable(sfx):
                    sfx("warning", 0.28)
            else:
                direction = delta if dist > 1e-6 else pygame.Vector2(0, -1)
                self._steer(direction, self.approach_speed + self.tier * 8.0, dt, ctx, accel=900.0)
            return
        if self.state == "telegraph":
            self.vel *= max(0.0, 1.0 - dt * 8.0)
            self.pos += self.vel * dt
            _clamp_arena(self.pos, ctx, self.radius + 4)
            if dist > 1.0:
                self.lunge_dir = delta / dist
            self.angle = math.atan2(self.lunge_dir.y, self.lunge_dir.x)
            if self.state_t >= self.warn_time:
                self.state = "attack"
                self.state_t = 0.0
                self.attack_done = False
            return
        if self.state == "attack":
            self.pos += self.lunge_dir * self.lunge_speed * dt
            _clamp_arena(self.pos, ctx, self.radius + 4)
            self.angle = math.atan2(self.lunge_dir.y, self.lunge_dir.x)
            fx = getattr(ctx, "fx", None)
            if fx is not None and int(self.t * 40) % 2 == 0:
                fx.trail(self.pos.x, self.pos.y, S.MAGENTA, 1, 4, 0.16)
            if not self.attack_done and dist <= self.radius + 14.0:
                self.attack_done = True
                hurt = getattr(ctx, "player_took_hit", None)
                if callable(hurt):
                    hurt(self.contact_damage)
            if self.state_t >= self.lunge_time:
                self.state = "retreat"
                self.state_t = 0.0
                self.cycles += 1
            return
        if self.state == "retreat":
            direction = -delta.normalize() if dist > 1e-6 else -self.lunge_dir
            self._steer(direction, self.retreat_speed, dt, ctx, accel=1100.0)
            if self.state_t >= self.retreat_time:
                self.state = "approach"
                self.state_t = 0.0
            return

    def draw(self, surf: pygame.Surface) -> None:
        if self.state == "telegraph":
            end = (int(self.pos.x + self.lunge_dir.x * 175),
                   int(self.pos.y + self.lunge_dir.y * 175))
            A2.draw_telegraph_zone(
                surf,
                (int(self.pos.x - 12), int(self.pos.y - 12), 24, 24),
                self.t, S.AMBER, self.state_t / self.warn_time,
            )
            # Dashed lance corridor.
            for k in range(0, 160, 16):
                p0 = (self.pos.x + self.lunge_dir.x * k, self.pos.y + self.lunge_dir.y * k)
                p1 = (self.pos.x + self.lunge_dir.x * (k + 9), self.pos.y + self.lunge_dir.y * (k + 9))
                pygame.draw.line(surf, S.AMBER, (int(p0[0]), int(p0[1])),
                                 (int(p1[0]), int(p1[1])), 1)
            pygame.draw.line(surf, S.RED, (int(self.pos.x), int(self.pos.y)), end, 1)
        A2.draw_hunter(surf, self.pos, self.t, self.angle, self.flash,
                       self.radius, self.state)
        if self.support_shield > 0:
            A2.draw_shell(surf, self.pos, self.radius + 5, self.t,
                          self.support_shield / max(1.0, self.support_shield_max))


class LeviathanKin(BiomechEnemy):
    """Small Leviathan escort used by the leader encounters."""

    kind = "kin"
    name = "ЛЕВИАФАН-СПУТНИК"
    radius = 16
    contact_damage = 14
    score = 80
    sparks = 5
    targets_objective = False

    def __init__(self, x, y, tier=1.0, rng=None):
        super().__init__(x, y, tier, rng)
        self.max_hp = 20.0 + self.tier * 4.0
        self.hp = self.max_hp
        self.speed = 125.0 + self.tier * 6.0
        self.fire_t = self.rng.uniform(0.8, 2.0)
        self.orbit_sign = 1 if self.rng.random() < 0.5 else -1
        self.state = "escort"

    def update(self, dt: float, ctx) -> None:
        super().update(dt, ctx)
        delta = self._player_vec(ctx)
        dist = delta.length()
        boss = getattr(ctx, "boss", None)
        anchor = boss.pos if boss is not None and getattr(boss, "alive", True) else pygame.Vector2(ctx.arena_bounds.center)
        to_anchor = anchor - self.pos
        if to_anchor.length() > 320.0:
            direction = to_anchor
        elif dist > 260.0:
            direction = delta
        elif dist < 150.0:
            direction = -delta
        else:
            direction = pygame.Vector2(-delta.y, delta.x) * self.orbit_sign
        self._steer(direction, self.speed, dt, ctx, accel=520.0)
        self.fire_t -= dt
        if self.fire_t <= 0.0 and dist < 760.0:
            self.fire_t = max(1.6, 2.6 - self.tier * 0.09)
            self._fire_at(ctx, ctx.player.pos.x, ctx.player.pos.y, 220.0, damage=10.0)
            sfx = getattr(ctx, "sfx", None)
            if callable(sfx):
                sfx("enemy_shoot", 0.3)

    def draw(self, surf: pygame.Surface) -> None:
        A2.draw_kin(surf, self.pos, self.t, self.angle, self.flash, self.radius)
        if self.support_shield > 0:
            A2.draw_shell(surf, self.pos, self.radius + 5, self.t,
                          self.support_shield / max(1.0, self.support_shield_max))


class OrganicMine:
    """Temporary organic mine dropped by parasites; expires on its own."""

    def __init__(self, x: float, y: float, ttl: float = MINE_TTL, damage: float = 14.0, radius: float = 8.0):
        self.pos = pygame.Vector2(float(x), float(y))
        self.ttl = float(ttl)
        self.max_ttl = float(ttl)
        self.damage = float(damage)
        self.radius = float(radius)
        self.alive = True
        self.t = 0.0
        self.flash = 0.0

    def update(self, dt: float, ctx) -> None:
        self.t += dt
        self.ttl -= dt
        if self.ttl <= 0.0:
            self.alive = False

    def draw(self, surf: pygame.Surface) -> None:
        A2.draw_mine(surf, self.pos, self.t, max(0.0, self.ttl / max(0.01, self.max_ttl)),
                     int(self.radius))


ENEMY_CLASSES = {
    "parasite": Parasite,
    "heavy": Heavy,
    "support": Support,
    "hunter": Hunter,
    "kin": LeviathanKin,
}


def make_ch2_enemy(kind: str, x: float, y: float, tier: float = 1.0,
                   rng: random.Random | None = None, **kwargs) -> BiomechEnemy:
    cls = ENEMY_CLASSES.get(kind, Parasite)
    enemy = cls(x, y, tier, rng)
    for key, value in kwargs.items():
        setattr(enemy, key, value)
    return enemy
