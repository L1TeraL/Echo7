"""Localised hazards for chapter 2 station shifts (days 5-6).

None of these give Soyka new combat abilities: they are avoidance hazards.
The large creatures patrol separate rooms and cannot be removed by shooting;
the player hides, waits for windows and finds safe routes.
"""
from __future__ import annotations

import math
import random

import pygame

from .. import art
from .. import palette as P
from .. import settings as S
from ..station_art import WALL
from . import art as A2


class OrganicTrap:
    """A pulsing organic trap on the floor; avoid the trigger ring."""

    kind = "trap"

    def __init__(self, x: float, y: float, radius: float = 24.0, damage: float = 16.0):
        self.pos = pygame.Vector2(x, y)
        self.radius = float(radius)
        self.damage = float(damage)
        self.t = random.uniform(0, 2)
        self.cooldown = 0.0
        self.flash = 0.0
        self.alive = True

    @property
    def sort_y(self) -> float:
        return self.pos.y - 999  # floor decal, always under characters

    def update(self, dt: float, scene) -> None:
        self.t += dt
        self.cooldown = max(0.0, self.cooldown - dt)
        self.flash = max(0.0, self.flash - dt)
        p = scene.player
        if p.alive and self.cooldown <= 0.0 and (p.pos - self.pos).length() <= self.radius:
            self.cooldown = 2.4
            self.flash = 0.35
            p.hit(int(self.damage), scene)
            scene.fx.spark(self.pos.x, self.pos.y, S.AMBER, 6, 60, 0.3, 1)
            scene.sfx("dust_lunge", 0.35)

    def draw(self, surf, ox, oy, t) -> None:
        x, y = int(self.pos.x - ox), int(self.pos.y - oy)
        pulse = 0.5 + 0.5 * math.sin(self.t * 4.0)
        pygame.draw.circle(surf, S.AMBER if self.cooldown <= 0 else S.STEEL_DARK,
                           (x, y), int(self.radius), 1)
        art.blit_glow(surf, x, y, int(self.radius * 0.8), S.MAGENTA, int(24 + 20 * pulse))
        for k in range(5):
            a = self.t * 0.7 + math.tau * k / 5
            r0 = self.radius * 0.25
            r1 = self.radius * (0.55 + 0.2 * pulse)
            pygame.draw.line(surf, S.MAGENTA if self.cooldown <= 0 else S.STEEL_DARK,
                             (x + math.cos(a) * r0, y + math.sin(a) * r0),
                             (x + math.cos(a) * r1, y + math.sin(a) * r1), 2)
        pygame.draw.circle(surf, S.AMBER_HOT if pulse > 0.5 else S.RED, (x, y), 3)


class StationGrowth:
    """Static organic growth; touching it hurts and it blocks a safe tile."""

    kind = "growth"

    def __init__(self, x: float, y: float, radius: float = 30.0, damage: float = 14.0):
        self.pos = pygame.Vector2(x, y)
        self.radius = float(radius)
        self.damage = float(damage)
        self.t = random.uniform(0, 3)
        self.cooldown = 0.0
        self.alive = True

    @property
    def sort_y(self) -> float:
        return self.pos.y

    def update(self, dt: float, scene) -> None:
        self.t += dt
        self.cooldown = max(0.0, self.cooldown - dt)
        p = scene.player
        if p.alive and self.cooldown <= 0.0 and (p.pos - self.pos).length() <= self.radius + 8:
            self.cooldown = 1.8
            p.hit(int(self.damage), scene)
            scene.fx.spark(self.pos.x, self.pos.y, S.MAGENTA, 5, 50, 0.3, 1)

    def draw(self, surf, ox, oy, t) -> None:
        A2.draw_growth(surf, (self.pos.x - ox, self.pos.y - oy), self.t + t,
                       int(self.radius), 1.0, 0.0, hostile=True)


class LargeCreature:
    """A large infected creature patrolling one room.  Avoid, do not shoot."""

    kind = "large_creature"

    def __init__(self, x: float, y: float, room_rect, axis: str = "x",
                 span: float = 110.0, speed: float = 34.0, detection: float = 135.0):
        self.pos = pygame.Vector2(x, y)
        self.home = pygame.Vector2(x, y)
        self.room_rect = pygame.Rect(room_rect).inflate(-WALL * 2 - 34, -WALL * 2 - 34)
        self.axis = axis
        self.span = float(span)
        self.speed = float(speed)
        self.detection = float(detection)
        self.dir = 1.0
        self.radius = 25.0
        self.t = random.uniform(0, 4)
        self.phase = random.uniform(0, math.tau)
        self.cooldown = 0.0
        self.alert = 0.0
        self.trapped = False
        self.damage = 24.0
        self.angle = 0.0
        self.last_pos = self.pos.copy()

    @property
    def sort_y(self) -> float:
        return self.pos.y

    def update(self, dt: float, scene) -> None:
        self.t += dt
        self.cooldown = max(0.0, self.cooldown - dt)
        self.alert = max(0.0, self.alert - dt)
        p = scene.player
        delta = p.pos - self.pos
        dist = delta.length()
        target = self.home.copy()
        before = self.pos.copy()
        # Patrol, unless the player enters the creature's room and gets close.
        patrol_x = self.home.x + (math.sin(self.t * self.speed / max(1.0, self.span) + self.phase) * self.span
                                  if self.axis == "x" else 0.0)
        patrol_y = self.home.y + (math.sin(self.t * self.speed / max(1.0, self.span) + self.phase) * self.span
                                  if self.axis == "y" else 0.0)
        target.update(patrol_x, patrol_y)
        if dist < self.detection and p.alive and getattr(scene, "current_room", "") == scene._room_at(self.pos):
            self.alert = 0.8
            if dist > self.radius + 8:
                target = p.pos.copy()
                step = 58.0 * dt
                move = pygame.Vector2(target.x - self.pos.x, target.y - self.pos.y)
                if move.length() > 1e-4:
                    move = move.normalize() * step
                    self._try_move(move, scene)
        else:
            move = target - self.pos
            if move.length() > 0.5:
                self._try_move(move.normalize() * self.speed * dt, scene)
        moved = self.pos - before
        if moved.length_squared() > 0.04:
            self.angle = math.atan2(moved.y, moved.x)
        if p.alive and self.cooldown <= 0.0 and dist <= self.radius + 9:
            self.cooldown = 2.0
            p.hit(int(self.damage), scene)
            scene.fx.spark(p.pos.x, p.pos.y - 8, S.RED, 8, 80, 0.35, 1)

    def _try_move(self, step: pygame.Vector2, scene) -> None:
        nx = self.pos.x + step.x
        ny = self.pos.y + step.y
        if self.room_rect.collidepoint(nx, self.pos.y):
            self.pos.x = nx
        if self.room_rect.collidepoint(self.pos.x, ny):
            self.pos.y = ny

    def draw(self, surf, ox, oy, t) -> None:
        x, y = int(round(self.pos.x - ox)), int(round(self.pos.y - oy))
        r = int(self.radius)
        pulse = 0.5 + 0.5 * math.sin(self.t * 3.0)
        # Dashed detection ring (readable stealth radius, less visual noise).
        det = int(self.detection)
        for k in range(0, 24, 2):
            a0 = k * math.tau / 24 + self.t * 0.1
            a1 = a0 + math.tau / 24
            col = S.RED if self.alert > 0 else S.AMBER_DIM
            pygame.draw.arc(surf, col, (x - det, y - det, det * 2, det * 2), a0, a1, 1)
        if self.alert > 0:
            pygame.draw.circle(surf, S.RED if int(self.t * 8) % 2 == 0 else S.AMBER,
                               (x, y), r + 12, 1)
        # Spore / slime trail behind the creature.
        for k in range(3):
            tx = x - math.cos(self.angle) * (r + 8 + k * 10) + int(math.sin(self.t * 3 + k) * 4)
            ty = y - math.sin(self.angle) * (r + 8 + k * 10) + int(math.cos(self.t * 2 + k) * 4)
            pygame.draw.circle(surf, P.VIOLET[0], (tx, ty), max(2, 5 - k), 1)
        art.blit_glow(surf, x, y, r + 20, S.RED, int(32 + 18 * pulse))
        # Trailing tail segments.
        for i in range(3, 0, -1):
            bx = x - math.cos(self.angle) * i * r * 0.72
            by = y - math.sin(self.angle) * i * r * 0.72
            rr = max(5, r - i * 5)
            pygame.draw.circle(surf, S.INK, (int(bx), int(by)), rr + 2)
            pygame.draw.circle(surf, P.VIOLET[1] if i % 2 else S.STEEL_DARK, (int(bx), int(by)), rr)
            pygame.draw.arc(surf, S.STEEL_MID, (int(bx - rr), int(by - rr), rr * 2, rr * 2), 0.4 + i, 2.2 + i, 2)
        # Main infected body: dark shell, ribbed carapace plates.
        pygame.draw.circle(surf, S.INK, (x, y), r + 2)
        pygame.draw.circle(surf, P.STEEL[1], (x, y), r + 1)
        pygame.draw.circle(surf, S.STEEL_DARK, (x, y), r)
        for k in range(6):
            a = self.t * 0.25 + math.tau * k / 6
            a1 = a + math.tau / 6 * 0.72
            pts = [(x + math.cos(a) * (r - 4), y + math.sin(a) * (r - 4)),
                   (x + math.cos(a) * r, y + math.sin(a) * r),
                   (x + math.cos(a1) * r, y + math.sin(a1) * r),
                   (x + math.cos(a1) * (r - 4), y + math.sin(a1) * (r - 4))]
            pygame.draw.polygon(surf, S.STEEL_MID if k % 2 == 0 else P.VIOLET[1],
                                [(int(a2), int(b2)) for a2, b2 in pts])
            pygame.draw.polygon(surf, S.INK, [(int(a2), int(b2)) for a2, b2 in pts], 1)
            surf.fill(S.AMBER if k % 2 == 0 else S.MAGENTA, (int(x + math.cos(a + 0.3) * (r - 2)),
                                                             int(y + math.sin(a + 0.3) * (r - 2)), 2, 2))
        # Organic sacs and jaws.
        for side in (-1, 1):
            sac = (x + math.cos(self.angle + side * 0.85) * r * 0.55,
                   y + math.sin(self.angle + side * 0.85) * r * 0.55)
            pygame.draw.circle(surf, S.INK, (int(sac[0]), int(sac[1])), 7)
            pygame.draw.circle(surf, S.MAGENTA if side > 0 else S.RED, (int(sac[0]), int(sac[1])), 5)
            pygame.draw.circle(surf, S.WHITE if pulse > 0.5 else S.AMBER_HOT,
                               (int(sac[0]), int(sac[1])), 2)
        # Bone tusks pointing along motion.
        for side in (-1, 1):
            b0 = (x + math.cos(self.angle) * r * 0.72 - math.sin(self.angle) * side * r * 0.45,
                  y + math.sin(self.angle) * r * 0.72 + math.cos(self.angle) * side * r * 0.45)
            b1 = (x + math.cos(self.angle) * (r + 12) - math.sin(self.angle) * side * r * 0.75,
                  y + math.sin(self.angle) * (r + 12) + math.cos(self.angle) * side * r * 0.75)
            b2 = (x + math.cos(self.angle) * r * 1.02 - math.sin(self.angle) * side * r * 0.30,
                  y + math.sin(self.angle) * r * 1.02 + math.cos(self.angle) * side * r * 0.30)
            pygame.draw.polygon(surf, S.INK, [(int(b0[0]), int(b0[1])), (int(b1[0]), int(b1[1])),
                                             (int(b2[0]), int(b2[1]))])
            pygame.draw.line(surf, S.STEEL, b0, b1, 2)
        # Central burning eye / weak sac.
        pygame.draw.circle(surf, S.INK, (x, y), 12)
        pygame.draw.circle(surf, S.RED if self.alert > 0 else S.AMBER_HOT,
                           (x, y), 7 + int(pulse * 2))
        pygame.draw.circle(surf, S.WHITE, (x - 2, y - 2), 2)
        if self.alert > 0:
            # Alert marker (!) above the creature: clear stealth feedback.
            pygame.draw.rect(surf, S.INK, (x - 2, y - r - 20, 5, 12))
            surf.fill(S.RED, (x - 1, y - r - 19, 3, 8))
            surf.fill(S.RED, (x - 1, y - r - 9, 3, 2))


def make_creatures(day: int, geometry):
    """Return ``(small_hazards, large_creatures)`` for a chapter 2 day."""
    hazards: list = []
    large: list[LargeCreature] = []
    rooms = geometry.rooms

    def center(room, dx=0.0, dy=0.0):
        r = rooms[room]
        return r.centerx + dx, r.centery + dy

    if day == 4:
        # «Следы»: only small organic traces (tasks/logs); no large creatures.
        return hazards, large
    if day == 5:
        # «Заражение»: large creatures stay in separate rooms b and d, while
        # c has organic traps/growths and a safe lane around them.
        rb = rooms["b"]
        rd = rooms["d"]
        rc = rooms["c"]
        large.append(LargeCreature(rb.centerx - 80, rb.centery + 10, rb, axis="x", span=90.0))
        large.append(LargeCreature(rd.centerx + 50, rd.centery - 24, rd, axis="y", span=70.0))
        hazards.append(OrganicTrap(rc.x + 130, rc.y + 120, 22.0))
        hazards.append(OrganicTrap(rc.right - 120, rc.bottom - 100, 22.0))
        hazards.append(StationGrowth(rc.centerx, rc.centery + 20, 28.0))
        return hazards, large
    if day == 6:
        # «То, что внутри»: forbidden archives; no creatures, only one dormant
        # organic trace in the corridor for atmosphere.
        ra = rooms["a"]
        hazards.append(OrganicTrap(ra.centerx, ra.bottom - 130, 18.0, 10.0))
        return hazards, large
    return hazards, large
