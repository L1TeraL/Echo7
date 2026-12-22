"""Gradual Leviathan interventions during chapter 2 watches 1-13.

Stages escalate from distant signals to silhouettes, off-screen raids, direct
threats and finally the leader's constant presence.  Ordinary watches never
turn into a full boss fight: attacks are periodic, capped and telegraphed.
"""
from __future__ import annotations

import math

import pygame

from .. import art
from .. import settings as S
from ..arena import ARENA_BOUNDS

STAGES = ("signals", "silhouette", "raids", "presence", "constant")
STAGE_INDEX = {name: i for i, name in enumerate(STAGES)}

STAGE_INTERVALS = {
    "signals": 5.5,
    "silhouette": 5.0,
    "raids": 6.8,
    "presence": 5.6,
    "constant": 4.6,
}

STAGE_KIN_INTERVALS = {
    "signals": None,
    "silhouette": None,
    "raids": None,
    "presence": 14.0,
    "constant": 10.0,
}

STAGE_KIN_CAPS = {"raids": 1, "presence": 1, "constant": 2}


def effective_stage(base_stage: str | None, local: int, flags: dict | None) -> str | None:
    """Escalate the configured stage according to saved story flags.

    The level config remains the baseline; later story beats (the first
    meeting, alien memories, beacon activity, SOVA's protocol breaches and the
    forbidden section) make the Leader's presence more tangible after load.
    """
    if base_stage not in STAGE_INDEX:
        return None
    flags = flags if isinstance(flags, dict) else {}
    idx = STAGE_INDEX[base_stage]
    local = int(local)
    if local < 7:
        return STAGES[idx]
    if flags.get("leviathan_met") and local >= 8:
        idx = max(idx, STAGE_INDEX["presence"])
    if flags.get("alien_memories_seen") and local >= 10:
        idx = max(idx, STAGE_INDEX["presence"])
    if flags.get("beacon_activity") and local >= 11:
        idx = max(idx, STAGE_INDEX["presence"])
    if flags.get("sova_stage", 0) >= 4 and local >= 10:
        idx = max(idx, STAGE_INDEX["raids"])
    if flags.get("forbidden_section_signal") and local >= 13:
        idx = max(idx, STAGE_INDEX["constant"])
    if flags.get("leviathan_swarm_gathering") and local >= 13:
        idx = max(idx, STAGE_INDEX["constant"])
    return STAGES[min(idx, len(STAGES) - 1)]


class InterventionDirector:
    def __init__(self, stage: str | None, rng, level=None):
        self.stage = stage if stage in STAGE_INDEX else None
        self.level = STAGE_INDEX.get(self.stage, -1)
        self.rng = rng
        self.t = 0.0
        self.attack_t = 2.4 if self.stage else 1e9
        self.kin_t = (STAGE_KIN_INTERVALS.get(self.stage) or 1e9) + 4.0
        self.blips: list[dict] = []
        self.attacks: list[dict] = []
        self.silhouette_t = 0.0
        self.silhouette_side = 0
        self.barks = 0

    @property
    def active(self) -> bool:
        return self.stage is not None

    def _edge_point(self, side: int):
        b = ARENA_BOUNDS
        if side == 0:
            return pygame.Vector2(b.left - 120, self.rng.uniform(b.top + 120, b.bottom - 120))
        if side == 1:
            return pygame.Vector2(b.right + 120, self.rng.uniform(b.top + 120, b.bottom - 120))
        if side == 2:
            return pygame.Vector2(self.rng.uniform(b.left + 160, b.right - 160), b.top - 120)
        return pygame.Vector2(self.rng.uniform(b.left + 160, b.right - 160), b.bottom + 120)

    def update(self, dt: float, ctx) -> None:
        if not self.active or getattr(ctx, "boss", None) is not None:
            return
        if getattr(ctx, "state", "play") != "play":
            return
        self.t += dt
        self.silhouette_t = max(0.0, self.silhouette_t - dt)
        for blip in self.blips:
            blip["t"] += dt
        self.blips[:] = [b for b in self.blips if b["t"] < b["life"]]
        # Telegraph timers -> volleys.
        for attack in list(self.attacks):
            attack["t"] += dt
            if not attack["fired"] and attack["t"] >= attack["warn"]:
                attack["fired"] = True
                self._fire_volley(ctx, attack)
            if attack["t"] >= attack["warn"] + 0.55:
                self.attacks.remove(attack)

        # Ambient signal blips / silhouette at every stage (escalating count).
        self.attack_t -= dt
        if self.attack_t <= 0.0:
            interval = STAGE_INTERVALS.get(self.stage, 6.0)
            self.attack_t = interval + self.rng.uniform(-0.7, 0.9)
            if self.stage == "signals":
                side = self.rng.randrange(4)
                p = self._edge_point(side)
                self.blips.append({"x": p.x, "y": p.y, "t": 0.0, "life": 2.6, "kind": "signal"})
            elif self.stage == "silhouette":
                self.silhouette_side = self.rng.randrange(4)
                self.silhouette_t = 4.2
                side = self.rng.randrange(4)
                p = self._edge_point(side)
                self.blips.append({"x": p.x, "y": p.y, "t": 0.0, "life": 2.8, "kind": "signal"})
            else:
                # Raids / presence / constant: telegraphed off-screen volley.
                side = self.rng.randrange(4)
                origin = self._edge_point(side)
                player = getattr(ctx, "player", None)
                if player is not None:
                    aim = pygame.Vector2(player.pos)
                    self.attacks.append({
                        "origin": origin, "aim": aim, "t": 0.0,
                        "warn": 1.05 if self.stage == "raids" else 0.9,
                        "fired": False,
                        "count": {"raids": 3, "presence": 4, "constant": 5}.get(self.stage, 3),
                    })
                    sfx = getattr(ctx, "sfx", None)
                    if callable(sfx):
                        sfx("warning", 0.3)
                if self.stage in ("silhouette", "raids", "presence", "constant"):
                    self.silhouette_side = side
                    self.silhouette_t = 3.0 if self.stage != "constant" else 4.5

        # Kin appear only in late stages, in small capped numbers.
        kin_interval = STAGE_KIN_INTERVALS.get(self.stage)
        if kin_interval is not None:
            self.kin_t -= dt
            if self.kin_t <= 0.0:
                self.kin_t = kin_interval + self.rng.uniform(-1.5, 2.0)
                cap = STAGE_KIN_CAPS.get(self.stage, 1)
                live = getattr(ctx, "live_boss_adds", None)
                live_count = live() if callable(live) else 0
                spawn = getattr(ctx, "spawn_boss_add", None)
                if live_count < cap and callable(spawn):
                    p = self._edge_point(self.rng.randrange(4))
                    b = ARENA_BOUNDS
                    x = max(b.left + 60, min(b.right - 60, p.x))
                    y = max(b.top + 60, min(b.bottom - 60, p.y))
                    spawn("kin", x, y)

    def _fire_volley(self, ctx, attack) -> None:
        origin = attack["origin"]
        aim = attack["aim"]
        delta = aim - origin
        if delta.length_squared() <= 1e-6:
            return
        base = math.atan2(delta.y, delta.x)
        count = int(attack["count"])
        spread = 0.16 * (count - 1)
        fire = getattr(ctx, "enemy_bullet", None)
        if callable(fire):
            for i in range(count):
                a = base - spread / 2 + (spread * i / max(1, count - 1))
                fire(origin.x, origin.y, math.cos(a) * 215.0, math.sin(a) * 215.0,
                     damage=10.0 if self.stage != "constant" else 12.0)
        fx = getattr(ctx, "fx", None)
        if fx is not None:
            from ..fx import Ring
            fx.rings.append(Ring(origin.x, origin.y, 44, 0.35, S.MAGENTA, 2))

    # -- drawing (world layer, 1920x1080 coordinates) ------------------
    def draw_world(self, surf: pygame.Surface, ctx) -> None:
        if not self.active:
            return
        t = getattr(ctx, "t", self.t)
        # Silhouette sliding along an arena border.
        if self.silhouette_t > 0.0 and self.level >= 1:
            b = ARENA_BOUNDS
            alpha = min(1.0, self.silhouette_t / 0.8)
            if self.silhouette_side in (0, 1):
                x = b.left - 110 if self.silhouette_side == 0 else b.right + 110
                ys = [b.top + 140 + i * 62 for i in range(7)]
                for i, y in enumerate(ys):
                    r = int((30 - i * 2) * (0.8 + 0.2 * alpha))
                    pulse = 0.5 + 0.5 * math.sin(t * 2.0 + i * 0.7)
                    pygame.draw.circle(surf, S.NEBULA_A, (int(x + math.sin(t + i) * 25), int(y)), r)
                    pygame.draw.circle(surf, S.MAGENTA_DIM, (int(x + math.sin(t + i) * 25), int(y)), r, 2)
                for ex in (-12, 12):
                    art.blit_glow(surf, int(x + ex - 40), int(ys[0] - 8), 16, S.AMBER, 90)
            else:
                y = b.top - 110 if self.silhouette_side == 2 else b.bottom + 110
                for i in range(7):
                    x = b.left + 240 + i * 190 + math.sin(t * 1.3 + i) * 24
                    r = max(10, int(30 - i * 2))
                    pygame.draw.circle(surf, S.NEBULA_A, (int(x), int(y + math.sin(t + i) * 20)), r)
                    pygame.draw.circle(surf, S.MAGENTA_DIM, (int(x), int(y + math.sin(t + i) * 20)), r, 2)
        # Signal blips at the edge of the arena.
        for blip in self.blips:
            k = blip["t"] / blip["life"]
            r = int(6 + 26 * k)
            x, y = int(blip["x"]), int(blip["y"])
            col = S.MAGENTA if blip["kind"] == "signal" else S.AMBER
            pygame.draw.circle(surf, col, (x, y), r, 1)
            pygame.draw.circle(surf, col, (x, y), max(2, int(6 * (1 - k))), 1)
            surf.fill(S.WHITE, (x, y, 2, 2))
        # Off-screen attack telegraph lines.
        for attack in self.attacks:
            o = attack["origin"]
            a = attack["aim"]
            blink = int(t * 12) % 2 == 0
            col = S.RED if blink else S.AMBER
            for k in range(0, 260, 26):
                p0 = o.lerp(a, min(1.0, (k + (attack["t"] * 140) % 26) / max(1.0, (a - o).length())))
                p1 = o.lerp(a, min(1.0, (k + 16 + (attack["t"] * 140) % 26) / max(1.0, (a - o).length())))
                pygame.draw.line(surf, col, (int(p0.x), int(p0.y)), (int(p1.x), int(p1.y)), 2)
            if not attack["fired"]:
                pygame.draw.circle(surf, S.AMBER, (int(a.x), int(a.y)), 34, 1)
            else:
                art.blit_glow(surf, int(o.x), int(o.y), 60, S.MAGENTA, 80)

    def draw_overlay(self, surf: pygame.Surface, ctx) -> None:
        # A compact escalation indicator on the HUD for readability.
        if not self.active:
            return
        names = {
            "signals": "СИГНАЛЫ",
            "silhouette": "СИЛУЭТ",
            "raids": "АТАКИ ИЗ-ЗА ГРАНИЦЫ",
            "presence": "ПРИСУТСТВИЕ",
            "constant": "ОН РЯДОМ",
        }
        col = (S.HUD_MUTED, S.CYAN, S.AMBER, S.HUD_MAGENTA, S.HUD_RED)[self.level]
        from .. import font
        font.draw(surf, f"ЛЕВИАФАН: {names[self.stage]}", S.WIDTH // 2, 34,
                  col, 1, "center", shadow=S.INK)
