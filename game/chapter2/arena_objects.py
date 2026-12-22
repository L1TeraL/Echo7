"""Arena objects for chapter 2 watch types.

Defended colony objects, moving escort ships, organic growths, destructible
covers and hazardous structures.  None of these are spawned in the leader
fights (watches 7 and 14): the final arena is a clean open field.
"""
from __future__ import annotations

import math
import random

import pygame

from .. import art
from .. import settings as S
from ..fx import Ring
from . import art as A2


class DefenseTarget:
    kind = "defense"

    def __init__(self, x: float, y: float, hp: float = 140.0, radius: float = 34.0):
        self.pos = pygame.Vector2(float(x), float(y))
        self.radius = float(radius)
        self.max_hp = float(hp)
        self.hp = float(hp)
        self.alive = True
        self.flash = 0.0
        self.t = 0.0
        self.last_hit_t = -10.0

    def update(self, dt: float, ctx) -> None:
        self.t += dt
        self.flash = max(0.0, self.flash - dt)

    def damage(self, amount: float, ctx, hit_pos=None, damage_type=None) -> None:
        if not self.alive:
            return
        amount = max(0.0, float(amount))
        self.hp -= amount
        self.flash = 0.16
        self.last_hit_t = self.t
        fx = getattr(ctx, "fx", None)
        if fx is not None:
            x = hit_pos[0] if hit_pos is not None else self.pos.x
            y = hit_pos[1] if hit_pos is not None else self.pos.y
            fx.spark(x, y, S.CYAN, 4, 70, 0.25, 1)
        if self.hp <= 0.0:
            self.hp = 0.0
            self.alive = False
            if fx is not None:
                fx.explosion(self.pos.x, self.pos.y, S.CYAN, 1.8, 0.6)
            sfx = getattr(ctx, "sfx", None)
            if callable(sfx):
                sfx("explode_big", 0.6)

    @property
    def hp_ratio(self) -> float:
        return max(0.0, min(1.0, self.hp / max(1.0, self.max_hp)))

    def draw(self, surf: pygame.Surface) -> None:
        if not self.alive:
            return
        A2.draw_growth(surf, self.pos, self.t, int(self.radius), self.hp_ratio,
                       self.flash, hostile=False)
        # Colony beacon rings and shield shimmer.
        pulse = 0.5 + 0.5 * math.sin(self.t * 3.0)
        rr = int(self.radius + 12 + 3 * pulse)
        pygame.draw.circle(surf, S.CYAN, (int(self.pos.x), int(self.pos.y)), rr, 1)
        for k in range(2):
            a = self.t * 0.8 + k * math.pi
            pygame.draw.line(surf, S.CYAN_DIM,
                             (int(self.pos.x + math.cos(a) * rr), int(self.pos.y + math.sin(a) * rr)),
                             (int(self.pos.x + math.cos(a + 0.4) * rr), int(self.pos.y + math.sin(a + 0.4) * rr)), 1)
        art.blit_glow(surf, int(self.pos.x), int(self.pos.y), int(self.radius * 1.6), S.CYAN, 32)


class EscortObject:
    kind = "escort"

    def __init__(self, start, end, hp: float = 160.0, radius: float = 26.0, duration: float = 46.0):
        self.start = pygame.Vector2(start)
        self.end = pygame.Vector2(end)
        self.pos = self.start.copy()
        self.radius = float(radius)
        self.max_hp = float(hp)
        self.hp = float(hp)
        self.alive = True
        self.arrived = False
        self.duration = max(1.0, float(duration))
        self.progress = 0.0
        self.flash = 0.0
        self.t = 0.0

    def update(self, dt: float, ctx) -> None:
        if not self.alive or self.arrived:
            return
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        self.progress = min(1.0, self.progress + dt / self.duration)
        self.pos = self.start.lerp(self.end, self.progress)
        # Gentle serpentine drift makes the escort feel alive without leaving
        # the open corridor.
        perp = self.end - self.start
        if perp.length_squared() > 1e-6:
            n = pygame.Vector2(-perp.y, perp.x).normalize()
            self.pos += n * math.sin(self.progress * math.pi * 4.0) * 14.0
        if self.progress >= 1.0:
            self.arrived = True
            fx = getattr(ctx, "fx", None)
            if fx is not None:
                fx.rings.append(Ring(self.pos.x, self.pos.y, 60, 0.5, S.CYAN, 2))
            sfx = getattr(ctx, "sfx", None)
            if callable(sfx):
                sfx("reward", 0.5)

    def damage(self, amount: float, ctx, hit_pos=None, damage_type=None) -> None:
        if not self.alive or self.arrived:
            return
        self.hp -= max(0.0, float(amount))
        self.flash = 0.16
        fx = getattr(ctx, "fx", None)
        if fx is not None:
            x = hit_pos[0] if hit_pos is not None else self.pos.x
            y = hit_pos[1] if hit_pos is not None else self.pos.y
            fx.spark(x, y, S.AMBER, 4, 70, 0.25, 1)
        if self.hp <= 0.0:
            self.hp = 0.0
            self.alive = False
            if fx is not None:
                fx.explosion(self.pos.x, self.pos.y, S.AMBER, 1.7, 0.55)
            sfx = getattr(ctx, "sfx", None)
            if callable(sfx):
                sfx("explode_big", 0.6)

    @property
    def hp_ratio(self) -> float:
        return max(0.0, min(1.0, self.hp / max(1.0, self.max_hp)))

    def draw(self, surf: pygame.Surface) -> None:
        if not self.alive:
            return
        x, y = int(self.pos.x), int(self.pos.y)
        # Faint route line behind the convoy.
        pygame.draw.line(surf, S.CYAN_DARK, (int(self.start.x), int(self.start.y)),
                         (int(self.end.x), int(self.end.y)), 1)
        pygame.draw.circle(surf, S.CYAN_DIM, (int(self.end.x), int(self.end.y)), 16, 1)
        art.blit_glow(surf, x, y, self.radius + 14, S.CYAN, 36)
        # Armoured transport silhouette.
        pts = [(x, y - self.radius), (x + self.radius, y - 4),
               (x + self.radius * 0.7, y + self.radius * 0.8),
               (x - self.radius * 0.7, y + self.radius * 0.8),
               (x - self.radius, y - 4)]
        pygame.draw.polygon(surf, S.STEEL_DARK, [(int(a), int(b)) for a, b in pts])
        pygame.draw.polygon(surf, S.CYAN, [(int(a), int(b)) for a, b in pts], 2)
        pygame.draw.rect(surf, S.CYAN_DARK, (x - 8, y - 9, 16, 10))
        pygame.draw.circle(surf, S.WHITE if self.flash <= 0 else S.AMBER, (x, y - 2), 3)
        if self.hp_ratio < 1.0:
            w = int(self.radius * 2)
            pygame.draw.rect(surf, S.INK, (x - w // 2, y - self.radius - 10, w, 3))
            pygame.draw.rect(surf, S.CYAN if self.hp_ratio > 0.35 else S.RED,
                             (x - w // 2, y - self.radius - 10, int(w * self.hp_ratio), 3))
        if self.flash > 0.0:
            art.blit_glow(surf, x, y, self.radius + 8, S.WHITE, int(320 * self.flash))


class OrganicGrowth:
    kind = "growth"
    hostile = True

    def __init__(self, x: float, y: float, hp: float = 34.0, radius: float = 22.0,
                 hostile: bool = True, spawns_mines: bool = False):
        self.pos = pygame.Vector2(float(x), float(y))
        self.radius = float(radius)
        self.max_hp = float(hp)
        self.hp = float(hp)
        self.alive = True
        self.flash = 0.0
        self.t = 0.0
        self.hostile = hostile
        self.spawns_mines = spawns_mines
        self.fire_t = 1.8
        self.mine_t = 4.0

    def update(self, dt: float, ctx) -> None:
        if not self.alive:
            return
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        if not self.hostile:
            return
        self.fire_t -= dt
        if self.fire_t <= 0.0:
            self.fire_t = 3.4
            target = getattr(ctx, "player", None)
            fire = getattr(ctx, "enemy_bullet", None)
            if target is not None and callable(fire):
                dx, dy = target.pos.x - self.pos.x, target.pos.y - self.pos.y
                dist = math.hypot(dx, dy)
                if 1.0 < dist < 720.0:
                    fire(self.pos.x, self.pos.y, dx / dist * 150.0, dy / dist * 150.0, damage=9.0)
        if self.spawns_mines:
            self.mine_t -= dt
            if self.mine_t <= 0.0:
                self.mine_t = 5.5
                spawn = getattr(ctx, "spawn_mine", None)
                if callable(spawn):
                    spawn(self.pos.x + math.sin(self.t) * 20, self.pos.y + 14, owner=self)

    def damage(self, amount: float, ctx, hit_pos=None, damage_type=None) -> None:
        if not self.alive:
            return
        amount = float(amount)
        self.hp -= amount
        self.flash = 0.14
        if self.hp <= 0.0:
            self.hp = 0.0
            self.alive = False
            fx = getattr(ctx, "fx", None)
            if fx is not None:
                fx.explosion(self.pos.x, self.pos.y, S.MAGENTA if self.hostile else S.CYAN, 1.0, 0.3)
            killer = getattr(ctx, "kill_growth", None)
            if callable(killer):
                killer(self)

    @property
    def hp_ratio(self) -> float:
        return max(0.0, min(1.0, self.hp / max(1.0, self.max_hp)))

    def draw(self, surf: pygame.Surface) -> None:
        if self.alive:
            A2.draw_growth(surf, self.pos, self.t, int(self.radius), self.hp_ratio,
                           self.flash, hostile=self.hostile)


class DestructibleCover:
    kind = "cover"

    def __init__(self, x: float, y: float, w: float = 70.0, h: float = 52.0, hp: float = 60.0):
        self.pos = pygame.Vector2(float(x), float(y))
        self.rect = pygame.Rect(int(x - w / 2), int(y - h / 2), int(w), int(h))
        self.radius = max(w, h) * 0.45
        self.max_hp = float(hp)
        self.hp = float(hp)
        self.alive = True
        self.flash = 0.0
        self.t = 0.0

    def update(self, dt: float, ctx) -> None:
        self.t += dt
        self.flash = max(0.0, self.flash - dt)

    def contains(self, pos, extra: float = 0.0) -> bool:
        return self.rect.inflate(int(extra * 2), int(extra * 2)).collidepoint(pos.x, pos.y)

    def damage(self, amount: float, ctx, hit_pos=None, damage_type=None) -> None:
        if not self.alive:
            return
        self.hp -= max(0.0, float(amount))
        self.flash = 0.14
        fx = getattr(ctx, "fx", None)
        if fx is not None and hit_pos is not None:
            fx.impact(hit_pos[0], hit_pos[1], S.STEEL, 0.5, 0.05)
        if self.hp <= 0.0:
            self.hp = 0.0
            self.alive = False
            if fx is not None:
                fx.debris(self.pos.x, self.pos.y, S.STEEL_MID, 14, 130)
                fx.smoke(self.pos.x, self.pos.y, 6, S.STEEL_DARK, 30, 0.9)
            sfx = getattr(ctx, "sfx", None)
            if callable(sfx):
                sfx("explode", 0.45)

    @property
    def hp_ratio(self) -> float:
        return max(0.0, min(1.0, self.hp / max(1.0, self.max_hp)))

    def draw(self, surf: pygame.Surface) -> None:
        if not self.alive:
            return
        r = self.rect
        pygame.draw.rect(surf, S.STEEL_DARK, r)
        pygame.draw.rect(surf, S.STEEL_MID, r, 2)
        # Organic / colony shell plating seams.
        for i in range(1, 4):
            y = r.y + int(r.height * i / 4)
            pygame.draw.line(surf, S.STEEL_MID, (r.x + 4, y), (r.right - 4, y), 1)
        for i in range(1, 3):
            x = r.x + int(r.width * i / 3)
            pygame.draw.line(surf, S.INK, (x, r.y + 4), (x, r.bottom - 4), 1)
        # Damage cracks.
        if self.hp_ratio < 0.65:
            pygame.draw.line(surf, S.INK, (r.x + 12, r.y + 8), (r.centerx, r.centery), 2)
        if self.hp_ratio < 0.35:
            pygame.draw.line(surf, S.AMBER_DIM, (r.centerx, r.centery),
                             (r.right - 10, r.bottom - 10), 1)
        if self.hp_ratio < 1.0:
            w = r.width - 8
            pygame.draw.rect(surf, S.INK, (r.x + 4, r.y + 4, w, 3))
            pygame.draw.rect(surf, S.AMBER if self.hp_ratio > 0.4 else S.RED,
                             (r.x + 4, r.y + 4, int(w * self.hp_ratio), 3))
        if self.flash > 0.0:
            art.blit_glow(surf, r.centerx, r.centery, max(r.width, r.height) // 2 + 8,
                          S.WHITE, int(300 * self.flash))


class HazardousStructure:
    kind = "hazard_structure"

    def __init__(self, x: float, y: float, radius: float = 46.0, hp: float = 55.0,
                 pulse_interval: float = 2.2):
        self.pos = pygame.Vector2(float(x), float(y))
        self.radius = float(radius)
        self.max_hp = float(hp)
        self.hp = float(hp)
        self.alive = True
        self.flash = 0.0
        self.t = 0.0
        self.pulse_interval = pulse_interval
        self.pulse_t = pulse_interval
        self.warn_t = 0.0
        self.armed = False

    def update(self, dt: float, ctx) -> None:
        if not self.alive:
            return
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        self.pulse_t -= dt
        if self.pulse_t <= 0.0 and not self.armed:
            self.armed = True
            self.warn_t = 0.65
        if self.armed:
            self.warn_t -= dt
            if self.warn_t <= 0.0:
                self.armed = False
                self.pulse_t = self.pulse_interval
                player = getattr(ctx, "player", None)
                if player is not None and (player.pos - self.pos).length() <= self.radius + 8:
                    hurt = getattr(ctx, "player_took_hit", None)
                    if callable(hurt):
                        hurt(16)
                fx = getattr(ctx, "fx", None)
                if fx is not None:
                    fx.rings.append(Ring(self.pos.x, self.pos.y, int(self.radius), 0.35, S.RED, 2))
                sfx = getattr(ctx, "sfx", None)
                if callable(sfx):
                    sfx("explode", 0.32)

    def damage(self, amount: float, ctx, hit_pos=None, damage_type=None) -> None:
        if not self.alive:
            return
        self.hp -= float(amount)
        self.flash = 0.14
        if self.hp <= 0.0:
            self.hp = 0.0
            self.alive = False
            fx = getattr(ctx, "fx", None)
            if fx is not None:
                fx.explosion(self.pos.x, self.pos.y, S.RED, 1.2, 0.35)
            killer = getattr(ctx, "kill_growth", None)
            if callable(killer):
                killer(self)

    @property
    def hp_ratio(self) -> float:
        return max(0.0, min(1.0, self.hp / max(1.0, self.max_hp)))

    def draw(self, surf: pygame.Surface) -> None:
        if not self.alive:
            return
        x, y = int(self.pos.x), int(self.pos.y)
        pulse = 0.5 + 0.5 * math.sin(self.t * 4.0)
        col = S.RED if not self.armed else S.AMBER_HOT
        art.blit_glow(surf, x, y, int(self.radius * 0.9), col, int(28 + 22 * pulse))
        pygame.draw.circle(surf, S.INK, (x, y), int(self.radius * 0.55))
        pygame.draw.circle(surf, S.RED, (x, y), int(self.radius * 0.55), 2)
        for i in range(7):
            a = self.t * 0.7 + math.tau * i / 7
            r0 = self.radius * 0.5
            r1 = self.radius * (0.75 + 0.10 * pulse)
            pygame.draw.line(surf, S.MAGENTA if i % 2 else S.RED,
                             (int(x + math.cos(a) * r0), int(y + math.sin(a) * r0)),
                             (int(x + math.cos(a) * r1), int(y + math.sin(a) * r1)), 2)
        if self.armed:
            A2.draw_telegraph_zone(
                surf,
                (int(self.pos.x - self.radius), int(self.pos.y - self.radius),
                 int(self.radius * 2), int(self.radius * 2)),
                self.t, S.RED, 1.0 - self.warn_t / 0.65,
            )
            rr = int(self.radius)
            pygame.draw.circle(surf, S.RED, (x, y), rr, 2)
        if self.hp_ratio < 1.0:
            w = int(self.radius * 1.2)
            pygame.draw.rect(surf, S.INK, (x - w // 2, y - int(self.radius) - 10, w, 3))
            pygame.draw.rect(surf, S.AMBER, (x - w // 2, y - int(self.radius) - 10,
                                             int(w * self.hp_ratio), 3))


class ModPickup:
    """A dropped alien modification pickup; homes gently toward the ship."""

    def __init__(self, x: float, y: float, mod_id: str, ttl: float = 24.0):
        self.pos = pygame.Vector2(float(x), float(y))
        self.mod_id = mod_id
        self.radius = 11.0
        self.alive = True
        self.t = 0.0
        self.ttl = float(ttl)
        self.color = S.CYAN

    def update(self, dt: float, ctx) -> None:
        self.t += dt
        self.ttl -= dt
        if self.ttl <= 0.0:
            self.alive = False
            return
        player = getattr(ctx, "player", None)
        if player is not None and self.t > 0.35:
            delta = player.pos - self.pos
            dist = delta.length()
            if 1.0 < dist < 300.0:
                speed = 90.0 + max(0.0, 1.0 - dist / 300.0) * 260.0
                self.pos += delta.normalize() * speed * dt

    def draw(self, surf: pygame.Surface) -> None:
        if self.alive:
            A2.draw_mod_pickup(surf, self.pos, self.t, self.color, int(self.radius))


def make_mod_pickup(x: float, y: float, mod_id: str) -> ModPickup:
    return ModPickup(x, y, mod_id)
