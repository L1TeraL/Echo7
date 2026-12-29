"""Chapter 2 bosses: Armored Fortress, Space Distorter, Leviathan Leader.

All fights are 2D arena fights using the same context contract as the rest of
the chapter (``player``, ``enemy_bullet``, ``player_took_hit``, ``fx``, ``sfx``,
``handle_boss_phase``, ``boss_defeated``).  Bosses are runtime objects owned by
a battle scene and are never stored in the save file.
"""
from __future__ import annotations

import math
import random

import pygame

from .. import art
from .. import palette as P
from .. import settings as S
from ..arena import ARENA_ANCHOR, ARENA_BOUNDS
from ..fx import Ring
from . import art as A2

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

_mix = P.mix


def _clamp_arena(pos, margin: float = 24.0) -> None:
    pos.x = max(ARENA_BOUNDS.left + margin, min(ARENA_BOUNDS.right - margin, pos.x))
    pos.y = max(ARENA_BOUNDS.top + margin, min(ARENA_BOUNDS.bottom - margin, pos.y))


def _add_hazard(ctx, hazard) -> None:
    adder = getattr(ctx, "add_boss_hazard", None)
    if callable(adder):
        adder(hazard)
        return
    hazards = getattr(ctx, "boss_hazards", None)
    if hazards is None:
        hazards = []
        ctx.boss_hazards = hazards
    hazards.append(hazard)


def _radio(ctx, text: str, who: str = "sova", duration: float = 3.0) -> None:
    fn = getattr(ctx, "radio", None)
    if callable(fn):
        fn(text, who, duration)


class Ch2Boss:
    kind = "boss"
    name = "БОСС"
    max_hp = 100.0
    score = 1000
    sparks = 40
    shards = 3
    bonus = 300
    radius = 40.0
    contact_damage = 20.0
    phases = 1
    phase_thresholds: tuple[float, ...] = ()
    gravity_susceptible = False
    is_leviathan = False

    def __init__(self, tier: float = 1.0, rng: random.Random | None = None):
        self.tier = float(tier)
        self.rng = rng or random.Random(4242)
        self.pos = pygame.Vector2(ARENA_ANCHOR)
        self.max_hp = float(self.max_hp)
        self.hp = float(self.max_hp)
        self.alive = True
        self.entering = False
        self.invuln_t = 0.0
        self.flash = 0.0
        self.t = 0.0
        self.phase = 1
        self.attack_t = 1.2
        self.telegraph = None
        self.state = "idle"
        self.defeated = False
        self.targetable = True

    # -- phases --------------------------------------------------------
    def phase_for(self, ratio: float) -> int:
        phase = 1
        for idx, threshold in enumerate(self.phase_thresholds, start=2):
            if ratio <= threshold:
                phase = idx
        return min(self.phases, phase)

    def _sync_phase(self, ctx=None) -> bool:
        new_phase = max(self.phase, self.phase_for(self.hp / max(1.0, self.max_hp)))
        if new_phase > self.phase:
            self.phase = new_phase
            self.invuln_t = max(self.invuln_t, 0.65)
            self.telegraph = None
            self.on_phase_change(ctx, new_phase)
            if ctx is not None and callable(getattr(ctx, "handle_boss_phase", None)):
                ctx.handle_boss_phase(self.kind, self.phase, self)
            return True
        return False

    def on_phase_change(self, ctx, phase: int) -> None:
        pass

    # -- damage --------------------------------------------------------
    def _blocked(self, ctx, cue: str = "invuln_ping") -> None:
        sfx = getattr(ctx, "sfx", None)
        if callable(sfx):
            sfx(cue, 0.34)

    def damage(self, amount, ctx, *, hit_pos=None, damage_type=None) -> None:
        if not self.alive or self.entering or self.defeated:
            return
        if self.invuln_t > 0.0:
            self._blocked(ctx)
            return
        self._apply_damage(float(amount), ctx, hit_pos=hit_pos, damage_type=damage_type)

    def _apply_damage(self, amount: float, ctx, *, hit_pos=None, damage_type=None) -> None:
        self.hp -= amount
        self.flash = 0.08
        sfx = getattr(ctx, "sfx", None)
        if callable(sfx):
            sfx("hit_boss", 0.32)
        if self.hp <= 0.0:
            self.hp = 0.0
            self.on_depleted(ctx)
            return
        self._sync_phase(ctx)

    def on_depleted(self, ctx) -> None:
        if self.defeated:
            return
        self.defeated = True
        self.alive = False
        ctx.boss_defeated(self)

    def update(self, dt: float, ctx) -> None:
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        self.invuln_t = max(0.0, self.invuln_t - dt)

    def draw(self, surf: pygame.Surface) -> None:
        art.blit_glow(surf, int(self.pos.x), int(self.pos.y), int(self.radius + 12),
                      S.MAGENTA, 50)
        pygame.draw.circle(surf, S.STEEL_DARK, (int(self.pos.x), int(self.pos.y)), int(self.radius))
        pygame.draw.circle(surf, S.MAGENTA, (int(self.pos.x), int(self.pos.y)), int(self.radius), 2)


# ---------------------------------------------------------------------------
# 1. Armored Fortress (watch 3 / global 15)
# ---------------------------------------------------------------------------

class FortressShard:
    """Dangerous shell shard that remains on the arena for a short time."""

    def __init__(self, x, y, vx, vy, ttl: float = 5.2, damage: float = 14.0):
        self.pos = pygame.Vector2(x, y)
        self.vel = pygame.Vector2(vx, vy)
        self.radius = 9.0
        self.ttl = float(ttl)
        self.max_ttl = float(ttl)
        self.damage = float(damage)
        self.alive = True
        self.t = 0.0
        self.rot = 0.0
        self.alive_time = 0.0

    def update(self, dt: float, ctx) -> None:
        if not self.alive:
            return
        self.t += dt
        self.alive_time += dt
        self.ttl -= dt
        self.rot += dt * 4.0
        self.pos += self.vel * dt
        b = ARENA_BOUNDS
        if self.pos.x < b.left + 10 or self.pos.x > b.right - 10:
            self.vel.x *= -1
            self.pos.x = max(b.left + 10, min(b.right - 10, self.pos.x))
        if self.pos.y < b.top + 10 or self.pos.y > b.bottom - 10:
            self.vel.y *= -1
            self.pos.y = max(b.top + 10, min(b.bottom - 10, self.pos.y))
        player = getattr(ctx, "player", None)
        if player is not None and getattr(player, "alive", True):
            if (player.pos - self.pos).length() <= self.radius + 7:
                hurt = getattr(ctx, "player_took_hit", None)
                if callable(hurt):
                    hurt(self.damage)
                self.alive = False
                return
        if self.ttl <= 0.0:
            self.alive = False

    def draw(self, surf: pygame.Surface) -> None:
        if not self.alive:
            return
        x, y = int(self.pos.x), int(self.pos.y)
        ttl_ratio = max(0.0, self.ttl / max(0.01, self.max_ttl))
        col = S.AMBER if ttl_ratio > 0.3 or int(self.t * 10) % 2 == 0 else S.STEEL_MID
        c, s = math.cos(self.rot), math.sin(self.rot)
        pts = [(x + math.cos(a + self.rot) * self.radius, y + math.sin(a + self.rot) * self.radius)
               for a in (0.0, 1.7, 3.3, 4.8)]
        pygame.draw.polygon(surf, S.STEEL_DARK, [(int(px), int(py)) for px, py in pts])
        pygame.draw.polygon(surf, col, [(int(px), int(py)) for px, py in pts], 2)
        pygame.draw.circle(surf, S.AMBER_HOT, (x, y), 2)


class ArmoredFortress(Ch2Boss):
    kind = "fortress"
    name = "ПАНЦИРНАЯ КРЕПОСТЬ"
    max_hp = 310.0
    score = 2600
    sparks = 95
    shards = 3
    bonus = 350
    radius = 82.0
    contact_damage = 24.0
    phases = 3
    phase_thresholds = (0.66, 0.33)
    gravity_susceptible = False

    def __init__(self, tier: float = 1.0, rng: random.Random | None = None):
        super().__init__(tier, rng)
        self.max_hp = 300.0 + self.tier * 16.0
        self.hp = self.max_hp
        self.pos = pygame.Vector2(ARENA_BOUNDS.centerx, ARENA_BOUNDS.top + 300.0)
        # Outer -> inner shell layers.  Breaking them opens new weak zones.
        self.armor_layers = [54.0 + self.tier * 8.0, 68.0 + self.tier * 8.0,
                             82.0 + self.tier * 8.0]
        self.max_armor_layers = len(self.armor_layers)
        self.armor_layers_destroyed = 0
        self.weak_open = True
        self._open_t = self._weak_duration()
        self._closed_t = 0.0
        self._open_duration = self._weak_duration()
        self.cycle = 0
        self.slams: list[dict] = []
        self.pattern = 0
        self.attack_t = 1.0
        self.telegraph = None
        self._fan_telegraph = 0.0

    def _weak_duration(self) -> float:
        return (1.7, 2.2, 999.0)[min(2, self.phase - 1)]

    def _closed_duration(self) -> float:
        return (2.7, 2.0, 0.0)[min(2, self.phase - 1)]

    @property
    def armor_total(self) -> float:
        return sum(self.armor_layers) + self.armor_layers_destroyed * 70.0

    @property
    def armor_ratio(self) -> float:
        total = 70.0 * 3
        left = sum(self.armor_layers)
        return max(0.0, min(1.0, left / max(1.0, total)))

    def _update_weak_cycle(self, dt: float) -> None:
        if self.phase >= 3 or not self.armor_layers:
            self.weak_open = True
            return
        if self.weak_open:
            self._open_t -= dt
            if self._open_t <= 0.0:
                self.weak_open = False
                self._closed_t = self._closed_duration()
        else:
            self._closed_t -= dt
            if self._closed_t <= 0.0:
                self.weak_open = True
                self._open_t = self._weak_duration()

    def _expose_weak_window(self) -> None:
        if self.armor_layers:
            self.weak_open = True
            self._open_t = self._weak_duration()

    def _break_armor_layer(self, ctx) -> None:
        if not self.armor_layers:
            return
        self.armor_layers.pop(0)
        self.armor_layers_destroyed += 1
        fx = getattr(ctx, "fx", None)
        if fx is not None:
            fx.explosion(self.pos.x, self.pos.y - 20, S.AMBER, 1.4, 0.35)
            fx.debris(self.pos.x, self.pos.y, S.STEEL_MID, 14, 160)
        sfx = getattr(ctx, "sfx", None)
        if callable(sfx):
            sfx("explode_big", 0.4)
        self._expose_weak_window()
        self._sync_phase(ctx)

    def _trim_armor_for_phase(self) -> None:
        """Phase 2 has part of the shell destroyed; phase 3 is almost open."""
        keep = (self.max_armor_layers, 2, 1)[min(2, self.phase - 1)]
        while len(self.armor_layers) > keep:
            self.armor_layers.pop(0)
        self.armor_layers_destroyed = max(
            self.armor_layers_destroyed, self.max_armor_layers - len(self.armor_layers)
        )

    def _sync_phase(self, ctx=None) -> bool:
        # Armor destruction also pushes the boss into the next phase.
        by_hp = self.phase_for(self.hp / max(1.0, self.max_hp))
        by_armor = 1 + self.armor_layers_destroyed
        target = max(self.phase, min(self.phases, max(by_hp, by_armor)))
        if target > self.phase:
            self.phase = target
            self.invuln_t = max(self.invuln_t, 0.65)
            self.telegraph = None
            self._trim_armor_for_phase()
            self._expose_weak_window()
            if ctx is not None and callable(getattr(ctx, "handle_boss_phase", None)):
                ctx.handle_boss_phase(self.kind, self.phase, self)
            return True
        return False

    def _apply_damage(self, amount: float, ctx, *, hit_pos=None, damage_type=None) -> None:
        if self.weak_open:
            super()._apply_damage(amount, ctx, hit_pos=hit_pos, damage_type=damage_type)
            return
        # Closed shell: damage chips the current armor layer, not the core.
        if self.armor_layers:
            if damage_type == "beam":
                amount *= 1.5
            elif damage_type == "plasma":
                amount *= 1.25
            self.armor_layers[0] -= amount
            self.flash = 0.08
            sfx = getattr(ctx, "sfx", None)
            if callable(sfx):
                sfx("hit_boss", 0.28)
            fx = getattr(ctx, "fx", None)
            if fx is not None and hit_pos is not None:
                fx.impact(hit_pos[0], hit_pos[1], S.STEEL, 0.6, 0.06)
            if self.armor_layers[0] <= 0.0:
                self._break_armor_layer(ctx)
            else:
                self._sync_phase(ctx)
            return
        super()._apply_damage(amount, ctx, hit_pos=hit_pos, damage_type=damage_type)

    def _choose_attack(self):
        cycle = ("limb", "fan", "shards") if self.phase < 3 else ("limb", "fan", "shards", "fan")
        return cycle[self.pattern % len(cycle)]

    def _begin_telegraph(self, kind: str, ctx) -> None:
        duration = (0.95, 0.80, 0.65)[min(2, self.phase - 1)]
        data = {}
        if kind == "limb":
            ppos = ctx.player.pos
            offs = [(0.0, 0.0), (150.0, -70.0), (-150.0, 70.0)] if self.phase >= 2 else [(0.0, 0.0), (120.0, 60.0)]
            zones = []
            for ox, oy in offs:
                x = max(ARENA_BOUNDS.left + 70, min(ARENA_BOUNDS.right - 70, ppos.x + ox))
                y = max(ARENA_BOUNDS.top + 70, min(ARENA_BOUNDS.bottom - 70, ppos.y + oy))
                zones.append((x, y, 62.0 + 8.0 * self.phase))
            data["zones"] = zones
        elif kind == "fan":
            dx, dy = ctx.player.pos.x - self.pos.x, ctx.player.pos.y - self.pos.y
            data["angle"] = math.atan2(dy, dx)
            data["count"] = 5 + self.phase * 2
        elif kind == "shards":
            data["count"] = 4 + self.phase
        self.telegraph = {"kind": kind, "t": 0.0, "duration": duration, "data": data}
        sfx = getattr(ctx, "sfx", None)
        if callable(sfx):
            sfx("warning", 0.3)

    def _execute_telegraph(self, ctx) -> None:
        tele = self.telegraph
        if tele is None:
            return
        kind = tele["kind"]
        data = tele["data"]
        self.telegraph = None
        if kind == "limb":
            for zx, zy, zr in data.get("zones", ()):
                self.slams.append({"x": zx, "y": zy, "r": zr, "warn": 0.62, "hit": False, "t": 0.0})
            sfx = getattr(ctx, "sfx", None)
            if callable(sfx):
                sfx("explode_big", 0.3)
        elif kind == "fan":
            center = data["angle"]
            count = data["count"]
            spread = 0.34 * (self.phase + 1)
            speed = 175.0 + self.phase * 22.0
            for i in range(count):
                a = center - spread / 2 + spread * (i / max(1, count - 1))
                ctx.enemy_bullet(self.pos.x, self.pos.y + 20,
                                 math.cos(a) * speed, math.sin(a) * speed,
                                 damage=12.0 + self.phase * 2)
            sfx = getattr(ctx, "sfx", None)
            if callable(sfx):
                sfx("enemy_shoot", 0.45)
        elif kind == "shards":
            count = data["count"]
            for i in range(count):
                a = self.rng.uniform(0.0, math.tau)
                speed = self.rng.uniform(85.0, 150.0)
                _add_hazard(ctx, FortressShard(
                    self.pos.x + math.cos(a) * 30, self.pos.y + math.sin(a) * 30,
                    math.cos(a) * speed, math.sin(a) * speed,
                    ttl=4.6 + self.phase * 0.4,
                ))
            sfx = getattr(ctx, "sfx", None)
            if callable(sfx):
                sfx("explode", 0.4)

    def update(self, dt: float, ctx) -> None:
        super().update(dt, ctx)
        if not self.alive or self.defeated:
            return
        self._update_weak_cycle(dt)
        self.cycle += 1
        # Limb sweeps - active hit zones.
        for slam in list(self.slams):
            slam["t"] += dt
            if slam["warn"] > 0.0:
                slam["warn"] -= dt
                if slam["warn"] <= 0.0 and not slam["hit"]:
                    slam["hit"] = True
                    p = getattr(ctx, "player", None)
                    if p is not None and getattr(p, "alive", True):
                        if math.hypot(p.pos.x - slam["x"], p.pos.y - slam["y"]) <= slam["r"]:
                            hurt = getattr(ctx, "player_took_hit", None)
                            if callable(hurt):
                                hurt(22.0 + 4.0 * self.phase)
                    fx = getattr(ctx, "fx", None)
                    if fx is not None:
                        fx.rings.append(Ring(slam["x"], slam["y"], int(slam["r"]), 0.3, S.AMBER, 2))
                        fx.explosion(slam["x"], slam["y"], S.AMBER, 0.8, 0.2)
            if slam["t"] > 1.25:
                self.slams.remove(slam)

        if self.telegraph is not None:
            self.telegraph["t"] += dt
            if self.telegraph["t"] >= self.telegraph["duration"]:
                self._execute_telegraph(ctx)
            return
        self.attack_t -= dt
        if self.attack_t <= 0.0:
            self.attack_t = max(1.35, 2.55 - self.phase * 0.28 - self.tier * 0.03)
            kind = self._choose_attack()
            self.pattern += 1
            self._begin_telegraph(kind, ctx)

    def draw(self, surf: pygame.Surface) -> None:
        x, y = int(self.pos.x), int(self.pos.y)
        pulse = 0.5 + 0.5 * math.sin(self.t * 2.4)
        # Massive shell body with hard ink silhouette and beveled plates.
        art.blit_glow(surf, x, y, 108, S.MAGENTA if self.weak_open else S.STEEL_DARK, 30)
        pygame.draw.ellipse(surf, S.INK, (x - 99, y - 79, 198, 172))
        pygame.draw.ellipse(surf, P.STEEL[1], (x - 96, y - 76, 192, 166))
        pygame.draw.ellipse(surf, S.STEEL_DARK, (x - 88, y - 68, 176, 150))
        pygame.draw.arc(surf, S.STEEL_MID, (x - 92, y - 72, 184, 156), 3.35, 5.65, 3)
        pygame.draw.arc(surf, P.RED[1], (x - 84, y - 62, 168, 136), 0.2, 1.25, 2)
        # Segmented dorsal plates and rivet line.
        for k in range(5):
            px = x - 68 + k * 34
            py = y - 62 + int(abs(k - 2) * 5)
            pygame.draw.polygon(surf, S.STEEL_DARK, [(px, py), (px + 26, py + 2), (px + 22, py + 16), (px + 4, py + 15)])
            pygame.draw.lines(surf, S.STEEL_MID, False, [(px, py), (px + 26, py + 2)], 1)
            surf.fill(S.AMBER_DIM if k % 2 == 0 else S.CYAN_DARK, (px + 11, py + 7, 3, 2))
        # Exposed organic tissue beneath the inner cavity.
        pygame.draw.ellipse(surf, P.RED[1], (x - 58, y - 28, 116, 88))
        pygame.draw.ellipse(surf, S.INK, (x - 58, y - 28, 116, 88), 2)
        for k in range(5):
            a = self.t * 0.5 + k * 1.25
            vx0, vy0 = x + math.cos(a) * 24, y + 14 + math.sin(a) * 16
            vx1, vy1 = x + math.cos(a) * 50, y + 14 + math.sin(a) * 34
            pygame.draw.line(surf, P.RED[2], (int(vx0), int(vy0)), (int(vx1), int(vy1)), 1)
        # Organic core visible as layers are destroyed.
        core_col = S.RED if self.weak_open else S.RED_DIM
        core_r = 42 + self.armor_layers_destroyed * 8
        pygame.draw.circle(surf, S.INK, (x, y + 10), core_r + 2)
        pygame.draw.circle(surf, P.VIOLET[0], (x, y + 10), core_r)
        pygame.draw.circle(surf, core_col, (x, y + 10), core_r, 3)
        # Pulsing inner maw / core orb.
        pygame.draw.circle(surf, S.INK, (x, y + 10), max(8, int(16 + 4 * pulse)))
        pygame.draw.circle(surf, S.AMBER_HOT if self.weak_open else S.AMBER_DIM,
                           (x, y + 10), max(4, int(11 + 4 * pulse)))
        pygame.draw.circle(surf, S.WHITE if self.weak_open and pulse > 0.5 else S.AMBER,
                           (x, y + 10), max(2, int(5 + 2 * pulse)))
        # Inner jaw teeth ring.
        for k in range(8):
            a = self.t * 0.4 + math.tau * k / 8
            t0 = (x + math.cos(a) * (core_r - 8), y + 10 + math.sin(a) * (core_r - 8))
            t1 = (x + math.cos(a) * (core_r - 1), y + 10 + math.sin(a) * (core_r - 1))
            pygame.draw.line(surf, S.STEEL_MID, (int(t0[0]), int(t0[1])), (int(t1[0]), int(t1[1])), 2)
        # Remaining armor plates as thick chitin arcs with ink borders + rivets.
        for i, hp in enumerate(self.armor_layers):
            rr = 72 + i * 14
            col = S.STEEL_MID if i == 0 else S.STEEL
            arcs = 7
            for k in range(arcs):
                a0 = self.t * (0.10 + 0.03 * i) * (1 if i % 2 == 0 else -1) + math.tau * k / arcs
                a1 = a0 + math.tau / arcs * 0.80
                pygame.draw.arc(surf, S.INK, (x - rr - 2, y - rr + 6, (rr + 2) * 2, (rr + 2) * 2),
                                a0 - 0.04, a1 + 0.04, 8)
                pygame.draw.arc(surf, col, (x - rr, y - rr + 8, rr * 2, rr * 2), a0, a1, 6)
                pygame.draw.arc(surf, _mix(col, S.WHITE, 0.35),
                                (x - rr - 4, y - rr + 4, (rr + 4) * 2, (rr + 4) * 2),
                                a0, a1, 1)
                mid_a = (a0 + a1) * 0.5
                rx, ry = int(x + math.cos(mid_a) * (rr + 2)), int(y + 8 + math.sin(mid_a) * (rr + 2))
                surf.fill(S.AMBER_DIM if k % 2 else S.STEEL, (rx, ry, 2, 2))
                if hp < 60:
                    # Damage cracks across the plate.
                    ex, ey = int(x + math.cos(mid_a + 0.18) * (rr - 6)), int(y + 8 + math.sin(mid_a + 0.18) * (rr - 6))
                    pygame.draw.line(surf, S.INK, (rx, ry), (ex, ey), 2)
                    pygame.draw.line(surf, S.AMBER, (rx, ry), (ex, ey), 1)
        # Eye cluster on the upper shell (red/amber alert lights).
        for side in (-1, 1):
            ex, ey = x + side * 38, y - 44
            pygame.draw.circle(surf, S.INK, (ex, ey), 7)
            pygame.draw.circle(surf, S.STEEL_DARK, (ex, ey), 5)
            pygame.draw.circle(surf, S.AMBER_HOT if self.weak_open and int(self.t * 6) % 2 else S.RED,
                               (ex, ey), 3)
            surf.fill(S.WHITE, (ex - 1, ey - 1, 1, 1))
        # Limb silhouettes.
        for i, side in enumerate((-1, 1)):
            base = (x + side * 78, y + 28)
            elbow = (x + side * (120 + 12 * math.sin(self.t * 1.8 + i)),
                     y - 24 + 16 * math.cos(self.t * 1.5 + i))
            tip = (x + side * (140 + 18 * math.sin(self.t * 2.1 + i)),
                   y + 62 + 14 * math.cos(self.t * 2.4 + i))
            pygame.draw.lines(surf, S.INK, False, [base, elbow, tip], 10)
            pygame.draw.lines(surf, S.STEEL_DARK, False, [base, elbow, tip], 7)
            pygame.draw.lines(surf, S.STEEL_MID, False, [base, elbow, tip], 2)
            pygame.draw.circle(surf, S.INK, (int(elbow[0]), int(elbow[1])), 7)
            pygame.draw.circle(surf, S.STEEL_MID, (int(elbow[0]), int(elbow[1])), 5)
            pygame.draw.circle(surf, S.AMBER_DIM, (int(elbow[0]), int(elbow[1])), 2)
            # Three claw talons at the limb tip.
            for j in (-1, 0, 1):
                ang = math.atan2(tip[1] - elbow[1], tip[0] - elbow[0]) + j * 0.35
                t2 = (tip[0] + math.cos(ang) * 16, tip[1] + math.sin(ang) * 16)
                pygame.draw.line(surf, S.INK, (int(tip[0]), int(tip[1])), (int(t2[0]), int(t2[1])), 4)
                pygame.draw.line(surf, S.STEEL, (int(tip[0]), int(tip[1])), (int(t2[0]), int(t2[1])), 2)
            pygame.draw.circle(surf, S.AMBER_DIM, (int(tip[0]), int(tip[1])), 6, 1)
        # Weak point aperture marker.
        if self.weak_open:
            A2.draw_telegraph_ring(surf, (x, y + 10), core_r + 10, S.AMBER, self.t, 2)
            for k in range(3):
                a = self.t * 1.5 + math.tau * k / 3
                pygame.draw.line(surf, S.WHITE,
                                 (x + math.cos(a) * (core_r - 4), y + 10 + math.sin(a) * (core_r - 4)),
                                 (x + math.cos(a + 0.6) * (core_r + 6), y + 10 + math.sin(a + 0.6) * (core_r + 6)), 1)
        # Phase shield shimmer while invulnerable.
        if self.invuln_t > 0.0:
            rr = 112 + int(6 * pulse)
            pygame.draw.circle(surf, S.CYAN, (x, y + 4), rr, 2)
        # Attack telegraphs.
        if self.telegraph is not None:
            kind = self.telegraph["kind"]
            prog = min(1.0, self.telegraph["t"] / max(0.01, self.telegraph["duration"]))
            if kind == "limb":
                for zx, zy, zr in self.telegraph["data"].get("zones", ()):
                    A2.draw_telegraph_zone(surf, (zx - zr, zy - zr, zr * 2, zr * 2), self.t,
                                           S.RED, prog)
                    pygame.draw.circle(surf, S.RED, (int(zx), int(zy)), int(zr), 2)
            elif kind == "fan":
                center = self.telegraph["data"]["angle"]
                spread = 0.34 * (self.phase + 1)
                for i in range(7):
                    a = center - spread / 2 + spread * i / 6
                    pygame.draw.line(surf, S.MAGENTA, (x, y + 20),
                                     (x + math.cos(a) * 260, y + 20 + math.sin(a) * 260), 1)
            elif kind == "shards":
                for i in range(6):
                    a = self.t * 0.6 + math.tau * i / 6
                    pygame.draw.circle(surf, S.AMBER, (x + int(math.cos(a) * 60), y + int(math.sin(a) * 60)), 4)
                    pygame.draw.line(surf, S.AMBER_DIM, (x, y), (x + int(math.cos(a) * 60), y + int(math.sin(a) * 60)), 1)
        for slam in self.slams:
            zx, zy, zr = int(slam["x"]), int(slam["y"]), int(slam["r"])
            if not slam["hit"]:
                A2.draw_telegraph_zone(surf, (zx - zr, zy - zr, zr * 2, zr * 2), self.t, S.RED,
                                       1.0 - max(0.0, slam["warn"]) / 0.62)
                pygame.draw.circle(surf, S.AMBER, (zx, zy), zr, 2)
            else:
                active = 1.0 - max(0.0, min(1.0, (slam["t"] - 0.62) / 0.65))
                art.blit_glow(surf, zx, zy, zr, S.AMBER, int(90 * active))
                pygame.draw.circle(surf, S.AMBER, (zx, zy), max(4, int(zr * active)), 3)
        if self.flash > 0.0:
            art.blit_glow(surf, x, y, 104, S.WHITE, int(240 * self.flash))


# ---------------------------------------------------------------------------
# 2. Space Distorter (watch 9 / global 21)
# ---------------------------------------------------------------------------

DISTORTER_PHASES = {
    1: {"guards": 3, "guard_hp": 30.0, "orbit": 170.0, "orbit_speed": 0.75,
        "fire_cd": 2.3, "core_fire_cd": 2.1, "rift_cd": 6.0},
    2: {"guards": 4, "guard_hp": 36.0, "orbit": 205.0, "orbit_speed": 1.05,
        "fire_cd": 1.85, "core_fire_cd": 1.75, "rift_cd": 4.5},
    3: {"guards": 4, "guard_hp": 42.0, "orbit": 235.0, "orbit_speed": 1.40,
        "fire_cd": 1.45, "core_fire_cd": 1.35, "rift_cd": 3.4},
}


class DistorterFragment:
    """One independently moving/attacking body fragment and guard element."""

    def __init__(self, parent: "SpaceDistorter", angle: float, hp: float, phase: int):
        self.parent = parent
        self.angle = float(angle)
        self.orbit_radius = float(DISTORTER_PHASES[phase]["orbit"])
        self.orbit_speed = float(DISTORTER_PHASES[phase]["orbit_speed"])
        self.max_hp = float(hp)
        self.hp = float(hp)
        self.radius = 21.0
        self.alive = True
        self.flash = 0.0
        self.fire_t = parent.rng.uniform(0.8, 2.0)
        self.pos = parent.pos + pygame.Vector2(math.cos(angle), math.sin(angle)) * self.orbit_radius
        self.t = 0.0
        self.teleport_cd = 0.0

    @property
    def hp_ratio(self) -> float:
        return max(0.0, min(1.0, self.hp / max(1.0, self.max_hp)))

    def damage(self, amount, ctx=None, *, hit_pos=None, damage_type=None) -> None:
        if not self.alive:
            return
        amount = float(amount)
        if damage_type == "beam":
            amount *= 1.25
        self.hp -= amount
        self.flash = 0.14
        if self.hp <= 0.0:
            self.hp = 0.0
            self.alive = False
            self.parent._fragment_destroyed(self, ctx)

    def update(self, dt: float, ctx) -> None:
        if not self.alive:
            return
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        self.teleport_cd = max(0.0, self.teleport_cd - dt)
        self.angle += self.orbit_speed * dt
        desired = self.parent.pos + pygame.Vector2(math.cos(self.angle), math.sin(self.angle)) * self.orbit_radius
        self.pos = self.pos.lerp(desired, min(1.0, dt * 5.0))
        _clamp_arena(self.pos, self.radius + 6)
        # Broken, jagged fragments attack independently from their side.
        self.fire_t -= dt
        if self.fire_t <= 0.0 and not self.parent.defeated:
            cfg = DISTORTER_PHASES[self.parent.phase]
            self.fire_t = cfg["fire_cd"] + self.parent.rng.uniform(-0.2, 0.25)
            player = getattr(ctx, "player", None)
            if player is not None and getattr(player, "alive", True):
                dx, dy = player.pos.x - self.pos.x, player.pos.y - self.pos.y
                dist = math.hypot(dx, dy)
                if dist > 1.0:
                    speed = 200.0 + self.parent.phase * 22.0
                    fire = getattr(ctx, "enemy_bullet", None)
                    if callable(fire):
                        fire(self.pos.x, self.pos.y, dx / dist * speed, dy / dist * speed,
                             damage=9.0 + self.parent.phase * 2.0)
        # Occasionally slip through a rift to the opposite mouth.
        if self.teleport_cd <= 0.0 and getattr(ctx, "anomaly_field", None) is not None:
            field = ctx.anomaly_field
            if field.rifts:
                cfg = DISTORTER_PHASES[self.parent.phase]
                self.teleport_cd = cfg["rift_cd"] + self.parent.rng.uniform(0.0, 1.5)
                rift = self.parent.rng.choice(field.rifts)
                # Move the fragment toward the other mouth and re-anchor its
                # orbit angle around the parent so it visibly teleports.
                exit_ = rift.exit if (self.pos - rift.pos).length() > (self.pos - rift.exit).length() else rift.pos
                rel = exit_ - self.parent.pos
                self.angle = math.atan2(rel.y, rel.x)
                self.orbit_radius = max(95.0, min(250.0, rel.length()))
                self.pos.update(exit_)
                fx = getattr(ctx, "fx", None)
                if fx is not None:
                    fx.rings.append(Ring(exit_.x, exit_.y, 30, 0.3, S.MAGENTA, 2))

    def draw(self, surf: pygame.Surface) -> None:
        if not self.alive:
            return
        x, y = int(self.pos.x), int(self.pos.y)
        px, py = int(self.parent.pos.x), int(self.parent.pos.y)
        edge = S.CYAN if not self.parent.core_vulnerable else S.MAGENTA
        pulse = 0.5 + 0.5 * math.sin(self.t * 4.0)
        # Crackling energy tether to the core (jagged segments, not a blur).
        import random as _r
        rng = _r.Random(int(self.t * 30) + id(self) % 97)
        steps = 5
        pts_line = [(x, y)]
        for k in range(1, steps):
            u = k / steps
            bx = x + (px - x) * u
            by = y + (py - y) * u
            pts_line.append((int(bx + rng.uniform(-5, 5)), int(by + rng.uniform(-5, 5))))
        pts_line.append((px, py))
        pygame.draw.lines(surf, S.INK, False, pts_line, 3)
        pygame.draw.lines(surf, _mix(edge, P.VOID[1], 0.25), False, pts_line, 1)
        art.blit_glow(surf, x, y, 28, edge, 34)
        # Crystalline shield fragment: hard ink silhouette + facets.
        pts = []
        for i in range(6):
            a = self.t * 0.35 + math.tau * i / 6
            r = self.radius * (0.84 + 0.18 * math.sin(a * 3 + self.t * 2))
            pts.append((x + math.cos(a) * r, y + math.sin(a) * r))
        ipts = [(int(a), int(b)) for a, b in pts]
        pygame.draw.polygon(surf, S.INK, [(a + (1 if a >= x else -1), b + (1 if b >= y else -1)) for a, b in ipts])
        pygame.draw.polygon(surf, P.STEEL[1], ipts)
        # Lit upper-left facet and dark lower-right facet.
        _poly = pygame.draw.polygon
        _poly(surf, P.STEEL[2], [ipts[0], ipts[1], (x, y), ipts[5]])
        _poly(surf, P.STEEL[2], [ipts[0], ipts[1], (x, y), ipts[5]])
        _poly(surf, P.STEEL[1], [ipts[2], ipts[3], ipts[4], (x, y)])
        pygame.draw.polygon(surf, edge, ipts, 2)
        # Cracks spreading as the guard weakens.
        cracks = 0 if self.hp_ratio > 0.66 else (1 if self.hp_ratio > 0.33 else 2)
        for k in range(cracks):
            a = 0.7 + k * 1.9 + self.index_angle * 0.3 if hasattr(self, "index_angle") else 0.7 + k * 1.9
            ex, ey = x + math.cos(a) * self.radius * 0.7, y + math.sin(a) * self.radius * 0.7
            pygame.draw.line(surf, S.INK, (x, y), (int(ex), int(ey)), 2)
            pygame.draw.line(surf, S.AMBER, (x, y), (int(ex), int(ey)), 1)
        # Core orb + armour clamp.
        pygame.draw.circle(surf, S.INK, (x, y), 7 + int(pulse * 2))
        pygame.draw.circle(surf, edge, (x, y), 5 + int(pulse))
        pygame.draw.circle(surf, S.WHITE if pulse > 0.35 else edge, (x, y), 2 + int(pulse))
        for k in range(3):
            a = self.t * 1.3 + math.tau * k / 3
            pygame.draw.line(surf, S.STEEL_MID,
                             (x + math.cos(a) * 9, y + math.sin(a) * 9),
                             (x + math.cos(a) * 12, y + math.sin(a) * 12), 1)
        if self.hp_ratio < 1.0:
            w = int(self.radius * 1.7)
            pygame.draw.rect(surf, S.INK, (x - w // 2 - 1, y - int(self.radius) - 11, w + 2, 5))
            pygame.draw.rect(surf, S.STEEL_DARK, (x - w // 2, y - int(self.radius) - 10, w, 3))
            seg = max(1, int(w * self.hp_ratio))
            for k in range(0, seg, 4):
                surf.fill(edge, (x - w // 2 + k, y - int(self.radius) - 10, min(3, seg - k), 3))
        if self.flash > 0.0:
            pygame.draw.circle(surf, S.WHITE, (x, y), int(self.radius) + 2, 2)
            art.blit_glow(surf, x, y, 26, S.WHITE, int(180 * self.flash))


class SpaceDistorter(Ch2Boss):
    kind = "distorter"
    name = "ИСКАЖАТЕЛЬ ПРОСТРАНСТВА"
    max_hp = 330.0
    score = 3000
    sparks = 115
    shards = 3
    bonus = 400
    radius = 38.0
    contact_damage = 22.0
    phases = 3
    phase_thresholds = (0.66, 0.33)
    gravity_susceptible = True
    PHASES = DISTORTER_PHASES

    def __init__(self, tier: float = 1.0, rng: random.Random | None = None):
        super().__init__(tier, rng)
        self.max_hp = 310.0 + self.tier * 14.0
        self.hp = self.max_hp
        self.pos = pygame.Vector2(ARENA_ANCHOR)
        self.core_vulnerable = False
        self.fragments: list[DistorterFragment] = []
        self._spawn_guards()
        self.core_fire_t = 2.0
        self._field_items: list = []
        self._field: object | None = None
        self.invuln_t = 0.5
        self.targetable = False

    @property
    def guards_alive(self) -> int:
        return sum(1 for f in self.fragments if f.alive)

    def _spawn_guards(self) -> None:
        cfg = DISTORTER_PHASES[self.phase]
        count = cfg["guards"]
        base_angle = self.t * 0.4 + (self.phase - 1) * 0.45
        self.fragments = [
            DistorterFragment(self, base_angle + math.tau * i / count,
                              cfg["guard_hp"] + self.tier * 2.0, self.phase)
            for i in range(count)
        ]
        self.core_vulnerable = False
        self.targetable = False

    def bind_field(self, ctx) -> None:
        """Add this boss's anomalies to the scene field (once per boss)."""
        field = getattr(ctx, "anomaly_field", None)
        if field is None:
            return
        self._field = field
        cx, cy = ARENA_BOUNDS.centerx, ARENA_BOUNDS.centery
        self._field_items = [
            field.add("gravity", cx - 320, cy - 120, radius=210, strength=175),
            field.add("funnel", cx + 320, cy + 120, radius=190, strength=190),
            field.add("rift", cx - 420, cy + 180, exit=(cx + 420, cy - 180), radius=34),
            field.add("delay", cx, cy + 260, radius=120, hold_time=0.65),
        ]

    def _add_phase_field(self, ctx, phase: int) -> None:
        field = getattr(ctx, "anomaly_field", None)
        if field is None:
            return
        cx, cy = ARENA_BOUNDS.centerx, ARENA_BOUNDS.centery
        if phase == 2:
            self._field_items.append(field.add("distortion", cx + 80, cy - 60, radius=210, strength=2.4))
        elif phase == 3:
            self._field_items.append(field.add("rift", cx + 420, cy + 180, exit=(cx - 420, cy - 180), radius=34))
            self._field_items.append(field.add("gravity", cx, cy, radius=230, strength=150))

    def hittable_parts(self):
        for fragment in self.fragments:
            if fragment.alive:
                yield fragment

    def _fragment_destroyed(self, fragment: DistorterFragment, ctx) -> None:
        fx = getattr(ctx, "fx", None) if ctx is not None else None
        if fx is not None:
            fx.explosion(fragment.pos.x, fragment.pos.y, S.CYAN, 1.2, 0.3)
        sfx = getattr(ctx, "sfx", None) if ctx is not None else None
        if callable(sfx):
            sfx("explode", 0.42)
        if self.guards_alive == 0 and not self.defeated:
            self.core_vulnerable = True
            self.targetable = True
            self.invuln_t = max(self.invuln_t, 0.35)
            if fx is not None:
                fx.rings.append(Ring(self.pos.x, self.pos.y, 70, 0.5, S.MAGENTA, 2))
            _radio(ctx, "ЗАЩИТА ПАЛА. ЯДРО ОТКРЫТО.", "sova", 2.6)

    def _apply_damage(self, amount: float, ctx, *, hit_pos=None, damage_type=None) -> None:
        if not self.core_vulnerable:
            self._blocked(ctx)
            return
        super()._apply_damage(amount, ctx, hit_pos=hit_pos, damage_type=damage_type)

    def on_phase_change(self, ctx, phase: int) -> None:
        # Reassemble the guards in a new configuration; the core is shielded
        # until the new defensive elements are destroyed.
        self._spawn_guards()
        self._add_phase_field(ctx, phase)
        fx = getattr(ctx, "fx", None)
        if fx is not None:
            fx.rings.append(Ring(self.pos.x, self.pos.y, 120, 0.6, S.MAGENTA, 2))
            fx.flash = max(fx.flash, 0.35)

    def on_depleted(self, ctx) -> None:
        if self.defeated:
            return
        self.defeated = True
        self.alive = False
        self.targetable = False
        self.core_vulnerable = False
        for fragment in self.fragments:
            fragment.alive = False
        ctx.boss_defeated(self)

    def update(self, dt: float, ctx) -> None:
        super().update(dt, ctx)
        if not self.alive or self.defeated:
            return
        if self._field is None:
            self.bind_field(ctx)
        # Slow drift around the arena centre: still 2D, readable and hittable.
        self.pos.x = ARENA_BOUNDS.centerx + math.sin(self.t * 0.35) * 90.0
        self.pos.y = ARENA_BOUNDS.centery + math.cos(self.t * 0.29) * 55.0
        for fragment in self.fragments:
            fragment.update(dt, ctx)
        # Core counter-attacks only while exposed.
        self.core_fire_t -= dt
        if self.core_vulnerable and self.core_fire_t <= 0.0:
            self.core_fire_t = DISTORTER_PHASES[self.phase]["core_fire_cd"]
            count = 10 + self.phase * 2
            offset = self.rng.uniform(0.0, math.tau)
            speed = 155.0 + self.phase * 18.0
            for i in range(count):
                a = offset + math.tau * i / count
                ctx.enemy_bullet(self.pos.x, self.pos.y, math.cos(a) * speed, math.sin(a) * speed,
                                 damage=10.0 + self.phase * 1.5)
            sfx = getattr(ctx, "sfx", None)
            if callable(sfx):
                sfx("enemy_shoot", 0.4)
        if self.invuln_t <= 0.0 and not self.core_vulnerable and self.guards_alive == 0:
            self.core_vulnerable = True
            self.targetable = True

    def draw(self, surf: pygame.Surface) -> None:
        x, y = int(self.pos.x), int(self.pos.y)
        pulse = 0.5 + 0.5 * math.sin(self.t * 3.0)
        # Energy links to live fragments (twisted pair with a bright travelling pip).
        for fi, fragment in enumerate(self.fragments):
            if not fragment.alive:
                continue
            fx, fy = int(fragment.pos.x), int(fragment.pos.y)
            midx = (x + fx) // 2 + int(math.sin(self.t * 3.0 + fi) * 9)
            midy = (y + fy) // 2 + int(math.cos(self.t * 2.4 + fi) * 9)
            pygame.draw.lines(surf, S.INK, False, [(x, y), (midx, midy), (fx, fy)], 3)
            pygame.draw.lines(surf, S.MAGENTA_DIM, False, [(x, y), (midx, midy), (fx, fy)], 1)
            u = (self.t * 0.8 + fi * 0.27) % 1.0
            if u < 0.5:
                px = x + (midx - x) * (u * 2)
                py = y + (midy - y) * (u * 2)
            else:
                px = midx + (fx - midx) * ((u - 0.5) * 2)
                py = midy + (fy - midy) * ((u - 0.5) * 2)
            surf.fill(S.WHITE, (int(px), int(py), 2, 2))
        # Shattered-space halo arcs around the core.
        for k in range(4):
            rr = 58 + k * 9 + int(3 * math.sin(self.t * 2.0 + k))
            a0 = self.t * (0.8 + k * 0.17) + k * 1.3
            pygame.draw.arc(surf, S.MAGENTA_DIM if k % 2 else P.VIOLET[2],
                            (x - rr, y - rr, rr * 2, rr * 2), a0, a0 + 1.05, 1)
        # Core.
        if self.core_vulnerable:
            art.blit_glow(surf, x, y, 68, S.AMBER, int(44 + 22 * pulse))
            pygame.draw.circle(surf, S.INK, (x, y), 36)
            pygame.draw.circle(surf, P.VIOLET[0], (x, y), 34)
            # Organic iris petals around the exposed core.
            for k in range(6):
                a = self.t * 1.2 + math.tau * k / 6
                p0 = (x + math.cos(a) * 16, y + math.sin(a) * 16)
                p1 = (x + math.cos(a - 0.32) * 35, y + math.sin(a - 0.32) * 35)
                p2 = (x + math.cos(a + 0.32) * 35, y + math.sin(a + 0.32) * 35)
                _poly = pygame.draw.polygon
                _poly(surf, S.INK, [(int(p0[0]) + (1 if p0[0] >= x else -1), int(p0[1]) + (1 if p0[1] >= y else -1)),
                                    (int(p1[0]) + (1 if p1[0] >= x else -1), int(p1[1]) + (1 if p1[1] >= y else -1)),
                                    (int(p2[0]) + (1 if p2[0] >= x else -1), int(p2[1]) + (1 if p2[1] >= y else -1))])
                _poly(surf, S.AMBER_DIM if k % 2 else S.MAGENTA, [(int(p0[0]), int(p0[1])),
                                                                 (int(p1[0]), int(p1[1])),
                                                                 (int(p2[0]), int(p2[1]))])
                pygame.draw.line(surf, S.INK, (int(p0[0]), int(p0[1])), (int(p1[0]), int(p1[1])), 2)
                pygame.draw.line(surf, S.AMBER, (int(p0[0]), int(p0[1])), (int(p1[0]), int(p1[1])), 1)
            pygame.draw.circle(surf, S.AMBER, (x, y), 34, 3)
            pygame.draw.circle(surf, S.INK, (x, y), 18 + int(pulse * 3))
            pygame.draw.circle(surf, S.AMBER_HOT, (x, y), 15 + int(pulse * 3))
            pygame.draw.circle(surf, S.WHITE if pulse > 0.35 else S.AMBER_HOT, (x, y), 8 + int(pulse * 3))
            # Cracked pupil slit.
            pygame.draw.ellipse(surf, S.INK, (x - 3, y - 15, 6, 30))
            pygame.draw.ellipse(surf, S.WHITE, (x - 1, y - 8, 2, 6))
            A2.draw_telegraph_ring(surf, (x, y), 48, S.AMBER, self.t, 2)
        else:
            art.blit_glow(surf, x, y, 62, S.CYAN, 36)
            pygame.draw.circle(surf, S.INK, (x, y), 37)
            pygame.draw.circle(surf, P.STEEL[1], (x, y), 35)
            pygame.draw.circle(surf, S.STEEL_MID, (x, y), 34, 1)
            # Armoured cage plates: hexagonal shield seal.
            for k in range(6):
                a = self.t * 0.35 + math.tau * k / 6
                a1 = a + math.tau / 6 * 0.78
                pts = [(x + math.cos(a) * 25, y + math.sin(a) * 25),
                       (x + math.cos(a) * 35, y + math.sin(a) * 35),
                       (x + math.cos(a1) * 35, y + math.sin(a1) * 35),
                       (x + math.cos(a1) * 25, y + math.sin(a1) * 25)]
                pygame.draw.polygon(surf, S.STEEL_DARK, [(int(a2), int(b2)) for a2, b2 in pts])
                pygame.draw.polygon(surf, S.CYAN_DIM, [(int(a2), int(b2)) for a2, b2 in pts], 1)
                surf.fill(S.CYAN, (int(x + math.cos(a + 0.2) * 31), int(y + math.sin(a + 0.2) * 31), 2, 2))
            for k in range(3):
                a = self.t * 1.2 + math.tau * k / 3
                pygame.draw.arc(surf, S.CYAN, (x - 44, y - 44, 88, 88), a, a + 1.2, 2)
            pygame.draw.circle(surf, S.INK, (x, y), 12)
            pygame.draw.circle(surf, S.CYAN, (x, y), 8)
            pygame.draw.circle(surf, S.WHITE, (x - 2, y - 2), 2)
            pygame.draw.line(surf, S.INK, (x - 10, y + 2), (x + 10, y - 2), 2)
            pygame.draw.line(surf, S.CYAN, (x - 9, y + 2), (x + 9, y - 2), 1)
        for fragment in self.fragments:
            fragment.draw(surf)
        if self.invuln_t > 0.0:
            rr = 72 + int(5 * pulse)
            pygame.draw.circle(surf, S.CYAN, (x, y), rr, 2)
            for k in range(8):
                a = self.t * 2.0 + math.tau * k / 8
                surf.fill(S.WHITE, (int(x + math.cos(a) * rr), int(y + math.sin(a) * rr), 2, 2))
        if self.flash > 0.0:
            pygame.draw.circle(surf, S.WHITE, (x, y), 40, 2)
            art.blit_glow(surf, x, y, 50, S.WHITE, int(170 * self.flash))


# ---------------------------------------------------------------------------
# 3. Leviathan Leader (first meeting watch 7 / final watch 14)
# ---------------------------------------------------------------------------

LEVIATHAN_MODES = {
    "first": {
        "name": "ПРЕДВОДИТЕЛЬ ЛЕВИАФАНОВ",
        "max_hp": 250.0,
        "segments": 15,
        "gap": 24.0,
        "head_radius": 26.0,
        "speed": 1.0,
        "phases": 1,
        "thresholds": (),
        "cycle": ("direct", "arc", "segments", "series"),
        "telegraph": 0.95,
        "attack_times": {"direct": 2.1, "arc": 2.4, "spiral": 2.8, "series": 3.2, "segments": 2.5},
        "vulnerable": 1.45,
        "cooldown": 0.85,
        "minion_cap": 2,
        "minion_interval": 7.5,
        "emit_interval": 0.46,
        "score": 2100,
        "sparks": 75,
        "shards": 2,
        "bonus": 320,
    },
    "final": {
        "name": "ПРЕДВОДИТЕЛЬ ЛЕВИАФАНОВ",
        "max_hp": 560.0,
        "segments": 21,
        "gap": 26.0,
        "head_radius": 32.0,
        "speed": 1.15,
        "phases": 3,
        "thresholds": (0.66, 0.33),
        "cycle": ("direct", "arc", "spiral", "series", "segments", "arc"),
        "telegraph": 0.78,
        "attack_times": {"direct": 1.75, "arc": 2.05, "spiral": 2.5, "series": 2.9, "segments": 2.15},
        "vulnerable": 0.95,
        "cooldown": 0.55,
        "minion_cap": 3,
        "minion_interval": 6.0,
        "emit_interval": 0.38,
        "score": 5200,
        "sparks": 160,
        "shards": 3,
        "bonus": 500,
    },
}


class LeviathanSegment:
    """A body segment that can be hit by player projectiles."""

    def __init__(self, parent: "LeviathanLeader", index: int):
        self.parent = parent
        self.index = index
        self.pos = pygame.Vector2(parent.pos)
        self.radius = max(8.0, parent.head_radius - (index + 1) * (parent.head_radius * 0.035 + 0.95))
        self.alive = True
        self.flash = 0.0

    def damage(self, amount, ctx=None, *, hit_pos=None, damage_type=None) -> None:
        self.parent.damage(amount, ctx, hit_pos=hit_pos, damage_type=damage_type)

    def draw(self, surf: pygame.Surface) -> None:
        body = self.parent.body
        ref = self.parent.pos if self.index == 0 else body[self.index - 1].pos
        nxt = self.pos
        angle = math.atan2(self.pos.y - ref.y, self.pos.x - ref.x)
        A2.draw_leviathan_segment(surf, self.pos, self.radius, self.parent.t,
                                  head=False, flash=self.flash,
                                  wounded=self.parent.wounded, index=self.index + 1,
                                  angle=angle)


class LeviathanLeader(Ch2Boss):
    kind = "leviathan"
    name = "ПРЕДВОДИТЕЛЬ ЛЕВИАФАНОВ"
    score = 5200
    sparks = 160
    shards = 3
    bonus = 500
    contact_damage = 26.0
    is_leviathan = True
    gravity_susceptible = False
    MODES = LEVIATHAN_MODES

    def __init__(self, mode: str = "first", tier: float = 1.0, rng: random.Random | None = None):
        self.mode = "final" if mode == "final" else "first"
        cfg = LEVIATHAN_MODES[self.mode]
        super().__init__(tier, rng)
        self.cfg = cfg
        self.name = cfg["name"]
        self.max_hp = cfg["max_hp"] + self.tier * 12.0
        self.hp = self.max_hp
        self.score = cfg["score"]
        self.sparks = cfg["sparks"]
        self.shards = cfg["shards"]
        self.bonus = cfg["bonus"]
        self.phases = cfg["phases"]
        self.phase_thresholds = cfg["thresholds"]
        self.head_radius = cfg["head_radius"]
        self.radius = self.head_radius
        self.gap = cfg["gap"]
        self.base_speed = cfg["speed"]
        self.pos = pygame.Vector2(ARENA_BOUNDS.left - 80, ARENA_BOUNDS.centery)
        self.entering = False
        self.vulnerable = False
        self.targetable = False
        self.wounded = False
        self.retreated = False
        self.defeated = False
        self.body: list[LeviathanSegment] = [LeviathanSegment(self, i) for i in range(cfg["segments"])]
        for i, seg in enumerate(self.body):
            seg.pos.update(self.pos.x - (i + 1) * self.gap, self.pos.y)
        self.state = "cooldown"
        self.state_t = 0.0
        self.cooldown = 0.8
        self.attack_kind = None
        self.attack_time = 0.0
        self.telegraph_t = 0.0
        self.telegraph_duration = cfg["telegraph"]
        self.telegraph_line = []
        self._path = None
        self.emit_t = 0.0
        self.minion_t = 2.5
        self.minion_cap = cfg["minion_cap"]
        self.pattern = 0
        self.speed_mult = 1.0
        self.window_mult = 1.0
        self.hits_player_cd = 0.0
        self._phase_spawned = {1: False, 2: False, 3: False}

    # -- hitbox helpers ------------------------------------------------
    @property
    def vulnerable_window(self) -> float:
        return max(0.35, self.cfg["vulnerable"] * self.window_mult)

    def activate_combat(self) -> None:
        """Place the leader on the arena edge ready for the first attack."""
        self._place_at_edge()
        self.state = "cooldown"
        self.state_t = 0.0
        self.cooldown = 0.6

    def _place_at_edge(self) -> None:
        side = self.rng.randrange(4)
        b = ARENA_BOUNDS
        if side == 0:
            self.pos.update(b.left - 90, self.rng.uniform(b.top + 180, b.bottom - 180))
        elif side == 1:
            self.pos.update(b.right + 90, self.rng.uniform(b.top + 180, b.bottom - 180))
        elif side == 2:
            self.pos.update(self.rng.uniform(b.left + 180, b.right - 180), b.top - 90)
        else:
            self.pos.update(self.rng.uniform(b.left + 180, b.right - 180), b.bottom + 90)
        for i, seg in enumerate(self.body):
            seg.pos.update(self.pos.x, self.pos.y) if i == 0 else seg.pos.update(
                self.pos.x, self.pos.y + (i + 1) * self.gap)

    def hittable_parts(self):
        for seg in self.body:
            if seg.alive:
                yield seg

    # -- damage --------------------------------------------------------
    def _blocked(self, ctx, cue: str = "invuln_ping") -> None:
        super()._blocked(ctx, cue)

    def damage(self, amount, ctx, *, hit_pos=None, damage_type=None) -> None:
        if not self.alive or self.entering or self.defeated or self.retreated:
            return
        if self.invuln_t > 0.0 or not self.vulnerable:
            self._blocked(ctx, "invuln_ping" if self.invuln_t > 0 else "hit_shield")
            return
        self._apply_damage(float(amount), ctx, hit_pos=hit_pos, damage_type=damage_type)

    def _apply_damage(self, amount: float, ctx, *, hit_pos=None, damage_type=None) -> None:
        self.hp -= amount
        self.flash = 0.08
        for seg in self.body:
            seg.flash = max(seg.flash, 0.08)
        sfx = getattr(ctx, "sfx", None)
        if callable(sfx):
            sfx("hit_boss_open", 0.34)
        if self.hp <= 0.0:
            self.hp = 0.0
            self.on_depleted(ctx)
            return
        self._sync_phase(ctx)

    def on_phase_change(self, ctx, phase: int) -> None:
        self.speed_mult = 1.0 + 0.16 * (phase - 1)
        self.window_mult = max(0.55, 1.0 - 0.18 * (phase - 1))
        self.minion_cap = min(5, self.cfg["minion_cap"] + (phase - 1))
        self.cooldown = max(0.25, self.cfg["cooldown"] - 0.12 * (phase - 1))
        self.telegraph_duration = max(0.55, self.cfg["telegraph"] - 0.08 * (phase - 1))
        self.invuln_t = max(self.invuln_t, 0.9)
        self.state = "cooldown"
        self.state_t = 0.0
        self.vulnerable = False
        self.targetable = False
        self._spawn_kin(ctx, count=1 + (phase >= 3))

    def on_depleted(self, ctx) -> None:
        """The leader is never killed: he is wounded and withdraws."""
        if self.defeated:
            return
        self.defeated = True
        self.retreated = True
        self.alive = True
        self.vulnerable = False
        self.targetable = False
        self.wounded = True
        self.state = "retreat"
        self.state_t = 0.0
        self.hp = 0.0
        fx = getattr(ctx, "fx", None)
        if fx is not None:
            fx.explosion(self.pos.x, self.pos.y, S.MAGENTA, 2.2, 0.7)
            fx.rings.append(Ring(self.pos.x, self.pos.y, 160, 0.9, S.AMBER, 3))
            fx.flash = max(fx.flash, 0.65)
        sfx = getattr(ctx, "sfx", None)
        if callable(sfx):
            sfx("explode_big", 0.55)
        ctx.boss_defeated(self)

    # -- movement / attacks -------------------------------------------
    def _spawn_kin(self, ctx, count: int = 1) -> None:
        if self.mode != "final" and self.minion_cap <= 0:
            return
        spawn = getattr(ctx, "spawn_boss_add", None)
        if not callable(spawn):
            return
        live = getattr(ctx, "live_boss_adds", None)
        live_count = live() if callable(live) else 0
        for i in range(count):
            if live_count + i >= self.minion_cap:
                break
            x = self.pos.x + self.rng.uniform(-120, 120)
            y = self.pos.y + self.rng.uniform(-120, 120)
            spawn("kin", max(ARENA_BOUNDS.left + 30, min(ARENA_BOUNDS.right - 30, x)),
                  max(ARENA_BOUNDS.top + 30, min(ARENA_BOUNDS.bottom - 30, y)))

    def _make_path(self, kind: str):
        b = ARENA_BOUNDS
        p = self.pos.copy()
        player = None
        # Start from the current edge position; choose exit/control points.
        if kind in ("direct", "series"):
            # Cross the arena roughly through the player's side.
            opposite = pygame.Vector2(b.centerx, b.centery) * 2 - p
            # random endpoints on the opposite side
            if abs(opposite.x) > abs(opposite.y):
                ex = b.left - 80 if opposite.x < b.centerx else b.right + 80
                ey = self.rng.uniform(b.top + 150, b.bottom - 150)
            else:
                ex = self.rng.uniform(b.left + 160, b.right - 160)
                ey = b.top - 80 if opposite.y < b.centery else b.bottom + 80
            end = pygame.Vector2(ex, ey)
            if kind == "direct":
                return lambda u: p.lerp(end, u)
            # series: two passes with a reposition jump between them.
            p2 = pygame.Vector2(b.left - 90 if p.x > b.centerx else b.right + 90,
                                b.top + 180 + self.rng.uniform(0, 200))
            end2 = pygame.Vector2(b.right + 90 if p2.x < b.centerx else b.left - 90,
                                  b.bottom - 180 - self.rng.uniform(0, 200))
            def series_path(u):
                if u < 0.5:
                    return p.lerp(end, min(1.0, u / 0.5))
                return p2.lerp(end2, min(1.0, (u - 0.5) / 0.5))
            return series_path
        if kind == "arc":
            # Control point pulls the bezier into a readable arc.
            end = pygame.Vector2(b.centerx, b.centery) * 2 - p
            perp = pygame.Vector2(-(end.y - p.y), end.x - p.x)
            if perp.length_squared() > 1e-6:
                perp = perp.normalize()
            control = (p + end) * 0.5 + perp * self.rng.choice((-1, 1)) * 230.0
            def arc_path(u):
                a = p.lerp(control, u)
                c = control.lerp(end, u)
                return a.lerp(c, u)
            return arc_path
        if kind == "spiral":
            center = pygame.Vector2(b.centerx, b.centery)
            start_r = 430.0
            start_a = math.atan2(p.y - center.y, p.x - center.x)
            turns = 1.45
            def spiral_path(u):
                # spiral inward to a tight turn near the centre, then spiral out
                r = start_r * (1.0 - 0.72 * math.sin(math.pi * u))
                a = start_a + math.tau * turns * u
                return pygame.Vector2(center.x + math.cos(a) * r, center.y + math.sin(a) * r)
            return spiral_path
        # segments: slow arc near the arena centre while the body lashes.
        center = pygame.Vector2(b.centerx, b.centery)
        start_a = math.atan2(p.y - center.y, p.x - center.x)
        def seg_path(u):
            a = start_a + math.pi * 0.9 * u
            r = 230.0 - 40.0 * math.sin(math.pi * u)
            return pygame.Vector2(center.x + math.cos(a) * r, center.y + math.sin(a) * r)
        return seg_path

    def start_attack(self, ctx=None, kind: str | None = None) -> str:
        if kind is None:
            cycle = self.cfg["cycle"]
            kind = cycle[self.pattern % len(cycle)]
            self.pattern += 1
        self.attack_kind = kind
        self.attack_time = self.cfg["attack_times"].get(kind, 2.2) / max(0.3, self.speed_mult)
        self.telegraph_duration = max(0.5, self.cfg["telegraph"] - 0.08 * (self.phase - 1))
        self._path = self._make_path(kind)
        # Preview samples for telegraph drawing.
        self.telegraph_line = [self._path(i / 18.0) for i in range(19)]
        self.pos.update(self._path(0.0))
        self.body[0].pos.update(self.pos)
        # Reset trail behind the head at the edge so the body follows cleanly.
        for i, seg in enumerate(self.body):
            seg.pos.update(self.pos.x - self.gap * (i + 1), self.pos.y)
        self.state = "telegraph"
        self.state_t = 0.0
        self.telegraph_t = self.telegraph_duration
        self.vulnerable = False
        self.targetable = False
        sfx = getattr(ctx, "sfx", None) if ctx is not None else None
        if callable(sfx):
            sfx("warning", 0.34)
        return kind

    def _follow_body(self, dt: float) -> None:
        prev = self.pos
        for i, seg in enumerate(self.body):
            # Preferred spacing behind the previous body part.
            delta = prev - seg.pos
            dist = delta.length()
            if dist > 1e-4:
                target = prev - delta / dist * self.gap
                seg.pos += (target - seg.pos) * min(1.0, dt * 13.0)
            # Tail lash during segment attacks adds readable segment motion.
            if self.attack_kind == "segments" and self.state == "attack":
                wave = math.sin(self.t * 6.0 - i * 0.65) * (4.5 + 2.5 * (i / max(1, len(self.body))))
                perp = pygame.Vector2(-delta.y, delta.x)
                if perp.length_squared() > 1e-6:
                    seg.pos += perp.normalize() * wave * dt * 6.0
            seg.radius = max(8.0, self.head_radius - (i + 1) * (self.head_radius * 0.035 + 0.95))
            seg.flash = max(0.0, seg.flash - dt)
            prev = seg.pos

    def _emit_from_segments(self, ctx, count: int = 1) -> None:
        player = getattr(ctx, "player", None)
        fire = getattr(ctx, "enemy_bullet", None)
        if player is None or not callable(fire):
            return
        for _ in range(count):
            if not self.body:
                return
            seg = self.rng.choice(self.body)
            dx, dy = player.pos.x - seg.pos.x, player.pos.y - seg.pos.y
            dist = math.hypot(dx, dy)
            if dist < 1.0:
                continue
            speed = (185.0 + self.phase * 22.0) * (1.0 + 0.08 * (self.phase - 1))
            # Aim with a slight fan so passes stay dodgeable.
            angle = math.atan2(dy, dx) + self.rng.uniform(-0.09, 0.09)
            fire(seg.pos.x, seg.pos.y, math.cos(angle) * speed, math.sin(angle) * speed,
                 damage=10.0 + self.phase * 2.0)

    def _check_body_contact(self, ctx, dt: float) -> None:
        self.hits_player_cd = max(0.0, self.hits_player_cd - dt)
        if self.hits_player_cd > 0.0:
            return
        player = getattr(ctx, "player", None)
        if player is None or not getattr(player, "alive", True):
            return
        # Head contact.
        if (player.pos - self.pos).length() <= self.head_radius + 7:
            hurt = getattr(ctx, "player_took_hit", None)
            if callable(hurt):
                hurt(self.contact_damage + self.phase * 2.0)
            self.hits_player_cd = 0.45
            return
        for seg in self.body:
            if (player.pos - seg.pos).length() <= seg.radius + 6:
                hurt = getattr(ctx, "player_took_hit", None)
                if callable(hurt):
                    hurt(self.contact_damage * 0.72 + self.phase * 2.0)
                self.hits_player_cd = 0.45
                return

    def update(self, dt: float, ctx) -> None:
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        self.invuln_t = max(0.0, self.invuln_t - dt)
        if self.retreated:
            # Withdraw into open space during the victory beat.
            self.state_t += dt
            self.pos.y -= 160.0 * dt
            self._follow_body(dt)
            return
        if self.defeated:
            return
        self._check_body_contact(ctx, dt)
        # Minions: escalate with phase, capped to avoid a crowded arena.
        self.minion_t -= dt
        if self.minion_t <= 0.0:
            self.minion_t = max(3.6, self.cfg["minion_interval"] - self.phase * 0.5)
            self._spawn_kin(ctx, count=1)

        if self.state == "cooldown":
            self.state_t += dt
            self.vulnerable = False
            self.targetable = False
            self._follow_body(dt)
            if self.state_t >= self.cooldown:
                self.start_attack(ctx)
            return
        if self.state == "telegraph":
            self.state_t += dt
            self._follow_body(dt)
            if self.state_t >= self.telegraph_duration:
                self.state = "attack"
                self.state_t = 0.0
                self.emit_t = 0.0
            return
        if self.state == "attack":
            self.state_t += dt
            u = min(1.0, self.state_t / max(0.05, self.attack_time))
            self.pos.update(self._path(u))
            # Vulnerable while crossing the arena, never during telegraph.
            self.vulnerable = u >= 0.22
            self.targetable = self.vulnerable
            self._follow_body(dt)
            self.emit_t -= dt
            if self.emit_t <= 0.0 and u > 0.10:
                self.emit_t = self.cfg["emit_interval"] / max(0.6, self.speed_mult)
                self._emit_from_segments(ctx, 1 + (self.phase >= 3))
            if u >= 1.0:
                self.state = "recovery"
                self.state_t = 0.0
                self.vulnerable = True
                self.targetable = True
            return
        if self.state == "recovery":
            self.state_t += dt
            self._follow_body(dt)
            self.vulnerable = True
            self.targetable = True
            if self.state_t >= self.vulnerable_window:
                self.state = "cooldown"
                self.state_t = 0.0
                self.vulnerable = False
                self.targetable = False
                self.cooldown = max(0.28, self.cfg["cooldown"] - 0.08 * (self.phase - 1))
            return

    def draw(self, surf: pygame.Surface) -> None:
        # Telegraph preview first (under the body).
        if self.state == "telegraph" and self.telegraph_line:
            col = {"direct": S.AMBER, "arc": S.CYAN, "spiral": S.MAGENTA,
                   "series": S.AMBER_HOT, "segments": S.RED}.get(self.attack_kind, S.AMBER)
            prog = min(1.0, self.state_t / max(0.01, self.telegraph_duration))
            for i in range(len(self.telegraph_line) - 1):
                if i % 2 == 0:
                    p0, p1 = self.telegraph_line[i], self.telegraph_line[i + 1]
                    pygame.draw.line(surf, col, (int(p0.x), int(p0.y)), (int(p1.x), int(p1.y)), 2)
            if self.attack_kind == "segments":
                for seg in self.body:
                    pygame.draw.circle(surf, S.RED, (int(seg.pos.x), int(seg.pos.y)), int(seg.radius + 5), 1)
            A2.draw_telegraph_ring(surf, self.telegraph_line[-1], 26, col, self.t, 2)
        # Draw body from tail to head.
        for seg in reversed(self.body):
            seg.draw(surf)
        x, y = int(self.pos.x), int(self.pos.y)
        if self.body:
            prev = self.body[0].pos
            head_angle = math.atan2(self.pos.y - prev.y, self.pos.x - prev.x)
        else:
            head_angle = -math.pi / 2
        A2.draw_leviathan_segment(surf, self.pos, self.head_radius, self.t, head=True,
                                  flash=self.flash, wounded=self.wounded, index=0,
                                  angle=head_angle)
        if self.vulnerable and self.alive and not self.retreated:
            # Readable vulnerable core on the head and nearest segments.
            pulse = 0.5 + 0.5 * math.sin(self.t * 8.0)
            art.blit_glow(surf, x, y, int(self.head_radius + 8 + 4 * pulse), S.AMBER, 55)
            A2.draw_telegraph_ring(surf, (x, y), int(self.head_radius + 6), S.AMBER, self.t, 2)
            for seg in self.body[:5]:
                pygame.draw.circle(surf, S.AMBER_HOT, (int(seg.pos.x), int(seg.pos.y)), 3)
        if self.invuln_t > 0.0:
            A2.draw_telegraph_ring(surf, (x, y), int(self.head_radius + 14), S.CYAN, self.t, 2)
        if self.wounded:
            # The leader is wounded but alive; never removed from the scene by
            # the boss defeat handler.
            pygame.draw.circle(surf, S.RED, (x, y), int(self.head_radius + 4), 2)


__all__ = [
    "ArmoredFortress", "FortressShard", "SpaceDistorter", "DistorterFragment",
    "LeviathanLeader", "LeviathanSegment", "DISTORTER_PHASES", "LEVIATHAN_MODES",
]
