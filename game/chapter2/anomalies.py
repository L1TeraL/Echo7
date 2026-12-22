"""Spatial anomalies for chapter 2 battles.

All anomalies are pure 2D fields built from plain data:
  * ``gravity``  – attraction point (also used for local gravity funnels);
  * ``distortion`` – curves projectile trajectories;
  * ``rift`` – a two-mouth portal transporting bullets and body parts;
  * ``delay`` – a zone where projectiles temporarily freeze, then vanish by TTL.

``AnomalyField`` is owned by a battle scene, never global, so leaving or
re-entering a scene always starts with a clean field.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

import pygame

from .. import art
from .. import settings as S
from ..arena import ARENA_BOUNDS

MAX_BULLET_DELAY_HOLD = 1.4
MAX_RIFT_COOLDOWN = 0.45


@dataclass
class GravityAnomaly:
    pos: pygame.Vector2
    radius: float = 210.0
    strength: float = 165.0
    kind: str = "gravity"          # "gravity" | "funnel"
    color: tuple = S.MAGENTA
    t: float = 0.0

    def update(self, dt: float) -> None:
        self.t += dt


@dataclass
class DistortionAnomaly:
    pos: pygame.Vector2
    radius: float = 180.0
    strength: float = 2.6         # rad/s applied to bullets
    color: tuple = S.CYAN
    t: float = 0.0

    def update(self, dt: float) -> None:
        self.t += dt


@dataclass
class RiftAnomaly:
    pos: pygame.Vector2
    exit: pygame.Vector2
    radius: float = 34.0
    color: tuple = S.MAGENTA
    t: float = 0.0


@dataclass
class DelayAnomaly:
    pos: pygame.Vector2
    radius: float = 120.0
    hold_time: float = 0.65
    slow: float = 1.0
    color: tuple = S.AMBER
    t: float = 0.0

    def update(self, dt: float) -> None:
        self.t += dt


def _vector(value) -> pygame.Vector2:
    if isinstance(value, pygame.Vector2):
        return value.copy()
    return pygame.Vector2(value)


class AnomalyField:
    """A collection of anomalies plus per-projectile transient bookkeeping."""

    def __init__(self, bounds: pygame.Rect | None = None):
        self.bounds = pygame.Rect(bounds) if bounds is not None else ARENA_BOUNDS.copy()
        self.gravity: list[GravityAnomaly] = []
        self.distortions: list[DistortionAnomaly] = []
        self.rifts: list[RiftAnomaly] = []
        self.delays: list[DelayAnomaly] = []
        self.t = 0.0
        # bullet id -> [hold_left, total_budget]
        self._delays: dict[int, list[float]] = {}
        self._delay_spent: set[int] = set()
        # bullet id -> absolute field time until which its rift is locked
        self._rift_cd: dict[int, float] = {}

    # -- construction --------------------------------------------------
    def add(self, kind: str, x: float, y: float, **kwargs):
        kind = str(kind).lower()
        pos = pygame.Vector2(float(x), float(y))
        if kind in ("gravity", "attraction", "funnel", "gravity_funnel"):
            if kind == "gravity_funnel":
                kind = "funnel"
            elif kind == "attraction":
                kind = "gravity"
            radius = float(kwargs.get("radius", 220.0 if kind == "funnel" else 260.0))
            strength = float(kwargs.get("strength", 230.0 if kind == "funnel" else 160.0))
            item = GravityAnomaly(pos, radius, strength, kind)
            self.gravity.append(item)
            return item
        if kind in ("distortion", "trajectory"):
            item = DistortionAnomaly(
                pos, float(kwargs.get("radius", 190.0)),
                float(kwargs.get("strength", 2.6)),
            )
            self.distortions.append(item)
            return item
        if kind == "rift":
            ex, ey = kwargs.get("exit", (pos.x + 320.0, pos.y))
            item = RiftAnomaly(pos, pygame.Vector2(float(ex), float(ey)),
                               float(kwargs.get("radius", 34.0)))
            self.rifts.append(item)
            return item
        if kind in ("delay", "slow"):
            item = DelayAnomaly(
                pos, float(kwargs.get("radius", 120.0)),
                float(kwargs.get("hold_time", 0.65)),
            )
            self.delays.append(item)
            return item
        raise ValueError(f"unknown anomaly kind: {kind}")

    def add_config(self, entries) -> None:
        """Add anomalies from level/boss config dicts or tuples."""
        for entry in entries or ():
            if isinstance(entry, dict):
                data = dict(entry)
                kind = data.pop("kind", data.pop("type", ""))
                x = data.pop("x", ARENA_BOUNDS.centerx)
                y = data.pop("y", ARENA_BOUNDS.centery)
                if "at" in data:
                    x, y = data.pop("at")
                self.add(kind, x, y, **data)
            else:
                self.add(*entry)

    def clear(self) -> None:
        self.gravity.clear()
        self.distortions.clear()
        self.rifts.clear()
        self.delays.clear()
        self._delays.clear()
        self._delay_spent.clear()
        self._rift_cd.clear()

    def is_empty(self) -> bool:
        return not (self.gravity or self.distortions or self.rifts or self.delays)

    # -- simulation ----------------------------------------------------
    def update(self, dt: float) -> None:
        self.t += dt
        for item in self.gravity:
            item.update(dt)
        for item in self.distortions:
            item.t += dt
        for item in self.rifts:
            item.t += dt
        for item in self.delays:
            item.update(dt)
        # Forget stale bookkeeping so dictionaries never grow forever.
        if len(self._delays) > 128:
            live = {k: v for k, v in self._delays.items() if v[0] > 0 or v[1] > 0}
            self._delays = live
        if len(self._rift_cd) > 128:
            self._rift_cd = {k: v for k, v in self._rift_cd.items() if v > self.t}

    def pull_acceleration(self, pos, *, bullets: bool = False) -> pygame.Vector2:
        pos = _vector(pos)
        acc = pygame.Vector2()
        for g in self.gravity:
            delta = g.pos - pos
            dist = delta.length()
            if dist <= 0.001 or dist >= g.radius:
                continue
            falloff = (1.0 - dist / g.radius) ** 1.25
            strength = g.strength * (0.55 if bullets else 1.0)
            if g.kind == "funnel":
                strength *= 1.25
            acc += delta.normalize() * strength * falloff
        return acc

    def player_pull(self, player, dt: float) -> pygame.Vector2:
        """Apply attraction to the ship, returning the world delta applied."""
        if not self.gravity:
            return pygame.Vector2()
        acc = self.pull_acceleration(player.pos)
        if acc.length_squared() <= 0.0:
            return pygame.Vector2()
        # The ship's own controls stay authoritative: the anomaly adds a
        # readable drift, not a teleport.  Position drift is applied here;
        # Player.update on the next frame can always counter it.
        step = acc * (dt * 0.55)
        player.pos += step
        player.pos.x = max(self.bounds.left + 14, min(self.bounds.right - 14, player.pos.x))
        player.pos.y = max(self.bounds.top + 14, min(self.bounds.bottom - 14, player.pos.y))
        return step

    def distortion_force(self, pos) -> float:
        pos = _vector(pos)
        total = 0.0
        for d in self.distortions:
            if (pos - d.pos).length() < d.radius:
                total += d.strength
        return total

    def delay_zone_at(self, pos):
        pos = _vector(pos)
        for d in self.delays:
            if (pos - d.pos).length() <= d.radius:
                return d
        return None

    def step_bullet(self, bullet, dt: float, bounds=None) -> bool:
        """Advance ``bullet`` through the field.

        Returns ``True`` if the bullet was advanced by its own ``update`` and
        ``False`` if it was frozen/removed by a delay zone.  Every frozen
        projectile has a hard TTL budget so nothing can hang forever.
        """
        if not bullet.alive:
            return False
        ident = id(bullet)
        # 1. Delay zones freeze projectiles for a configurable time, then the
        #    remaining TTL budget burns off and the projectile disappears.
        delay = self.delay_zone_at(bullet.pos)
        if delay is None:
            self._delay_spent.discard(ident)
        state = self._delays.get(ident)
        if state is None and delay is not None and ident not in self._delay_spent:
            state = [float(delay.hold_time), float(delay.hold_time) + 0.75]
            self._delays[ident] = state
        if state is not None:
            state[0] -= dt
            state[1] -= dt
            if state[1] <= 0.0:
                bullet.alive = False
                self._delays.pop(ident, None)
                self._delay_spent.discard(ident)
                return False
            if state[0] > 0.0:
                # Keep the projectile visible and frozen in space.
                return False
            self._delays.pop(ident, None)
            self._delay_spent.add(ident)
        if state is not None and delay is not None:
            # Released but still inside the zone: slow drift, never a second
            # indefinite hold.
            dt = dt * 0.35

        # 2. Continuous forces change the trajectory.
        acc = self.pull_acceleration(bullet.pos, bullets=True)
        if acc.length_squared() > 0.0:
            bullet.vel += acc * dt
        curve = self.distortion_force(bullet.pos)
        if abs(curve) > 1e-6:
            # Bend around the anomaly centre, plus a small rotation that makes
            # the change in direction clearly visible.
            delta = bullet.pos - self._nearest_distortion(bullet.pos).pos
            if delta.length_squared() > 1e-6:
                tangent = pygame.Vector2(-delta.y, delta.x)
                bullet.vel += tangent.normalize() * (abs(curve) * 60.0 * dt)
            bullet.vel = bullet.vel.rotate(math.degrees(curve * dt))

        # 3. Advance with the regular Bullet logic (life, bounds, movement).
        bullet.update(dt, bounds)

        # 4. Rift transport after movement; a short lock prevents ping-pong.
        if bullet.alive and self.rifts:
            if self._rift_cd.get(ident, 0.0) > self.t:
                return True
            for rift in self.rifts:
                if (bullet.pos - rift.pos).length() <= rift.radius:
                    bullet.pos.update(rift.exit)
                    self._rift_cd[ident] = self.t + MAX_RIFT_COOLDOWN
                    break
        return True

    def _nearest_distortion(self, pos):
        pos = _vector(pos)
        best = self.distortions[0]
        best_d = float("inf")
        for d in self.distortions:
            dd = (pos - d.pos).length_squared()
            if dd < best_d:
                best, best_d = d, dd
        return best

    def rift_teleport(self, pos, *, radius: float = 26.0):
        """Return the paired rift exit for a body part, or ``None``."""
        pos = _vector(pos)
        for rift in self.rifts:
            if (pos - rift.pos).length() <= rift.radius + radius:
                return rift.exit.copy()
        return None

    # -- drawing -------------------------------------------------------
    def draw(self, surf: pygame.Surface, t: float | None = None) -> None:
        t = self.t if t is None else t
        for g in self.gravity:
            x, y = int(g.pos.x), int(g.pos.y)
            r = int(g.radius)
            # Outer influence ring + pulsing converging rings.
            col = S.MAGENTA if g.kind == "funnel" else S.AMBER
            pygame.draw.circle(surf, col, (x, y), r, 1)
            art.blit_glow(surf, x, y, max(18, int(g.radius * 0.35)), col, 22)
            for k in range(3):
                rr = r - ((t * 55.0 + k * g.radius / 3.0) % max(1.0, g.radius))
                if rr > 4:
                    pygame.draw.circle(surf, S.AMBER_DIM if g.kind == "gravity" else S.MAGENTA_DIM,
                                       (x, y), int(rr), 1)
            # Central singularity.
            pygame.draw.circle(surf, S.INK, (x, y), 9)
            pygame.draw.circle(surf, col, (x, y), 7, 2)
            pygame.draw.circle(surf, S.WHITE, (x, y), 2)
            # Direction ticks pulling inward.
            for i in range(4):
                a = t * 0.9 + math.tau * i / 4
                p0 = (x + math.cos(a) * (r * 0.55), y + math.sin(a) * (r * 0.55))
                p1 = (x + math.cos(a) * (r * 0.45), y + math.sin(a) * (r * 0.45))
                pygame.draw.line(surf, col, p0, p1, 2)
        for d in self.distortions:
            x, y = int(d.pos.x), int(d.pos.y)
            r = int(d.radius)
            pygame.draw.circle(surf, S.CYAN, (x, y), r, 1)
            # Warped grid arcs inside the zone.
            for k in range(4):
                rr = int(r * (0.30 + k * 0.18))
                start = t * 0.8 + k * 0.7
                pygame.draw.arc(surf, S.CYAN_DIM, (x - rr, y - rr, rr * 2, rr * 2),
                                start, start + 1.8, 1)
            for k in range(3):
                a = -t * 1.4 + math.tau * k / 3
                px = x + math.cos(a) * r * 0.62
                py = y + math.sin(a) * r * 0.62
                pygame.draw.line(surf, S.CYAN_DIM,
                                 (px, py), (px + math.cos(a + 0.8) * 10, py + math.sin(a + 0.8) * 10), 1)
            pygame.draw.circle(surf, S.CYAN, (x, y), 3, 0)
        for rift in self.rifts:
            x0, y0 = int(rift.pos.x), int(rift.pos.y)
            x1, y1 = int(rift.exit.x), int(rift.exit.y)
            pygame.draw.line(surf, S.MAGENTA_DIM, (x0, y0), (x1, y1), 1)
            for x, y in ((x0, y0), (x1, y1)):
                r = int(rift.radius)
                art.blit_glow(surf, x, y, r + 8, S.MAGENTA, 46)
                pygame.draw.ellipse(surf, S.INK, (x - r, y - r, r * 2, r * 2))
                pygame.draw.ellipse(surf, S.MAGENTA, (x - r, y - r, r * 2, r * 2), 2)
                pygame.draw.arc(surf, S.WHITE, (x - r + 3, y - r + 3, (r - 3) * 2, (r - 3) * 2),
                                t * 2.2, t * 2.2 + 1.8, 1)
        for d in self.delays:
            x, y = int(d.pos.x), int(d.pos.y)
            r = int(d.radius)
            overlay = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            pygame.draw.circle(overlay, (*S.CYAN, 16), (r, r), r)
            pygame.draw.circle(overlay, (*S.CYAN, 46), (r, r), r, 1)
            pygame.draw.circle(overlay, (*S.AMBER, 26), (r, r), int(r * 0.72), 1)
            surf.blit(overlay, (x - r, y - r))
            # Clock-like spokes: visually reads as "slow / stopped here".
            for k in range(8):
                a = t * 0.15 + math.tau * k / 8
                p0 = (x + math.cos(a) * r * 0.50, y + math.sin(a) * r * 0.50)
                p1 = (x + math.cos(a) * r * 0.80, y + math.sin(a) * r * 0.80)
                pygame.draw.line(surf, S.AMBER_DIM, p0, p1, 1)
            pygame.draw.circle(surf, S.AMBER, (x, y), 2)


def make_anomaly_field(entries=None, bounds=None) -> AnomalyField:
    field_ = AnomalyField(bounds)
    field_.add_config(entries)
    return field_
