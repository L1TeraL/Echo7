"""Chapter 2 weapon mechanics shared by both battle scenes.

* ``BeamState`` + ``update_beam``/``draw_beam`` — the held plasma beam.
* ``spawn_gravity_pull`` network — the gravitational plasma modification.
* ``deal_damage`` — small compatibility adapter for old/new target classes.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import pygame

from .. import art
from .. import progression
from .. import settings as S
from ..fx import Ring

WORLD_LAYER = None  # documentation marker: all helpers draw on the caller's world layer
WEAPON_SPEC_BEAM = progression.WEAPONS["beam"]


def deal_damage(target, amount, scene, *, hit_pos=None, damage_type=None) -> None:
    """Call ``target.damage`` across the old and chapter 2 signatures."""
    if target is None or not getattr(target, "alive", True):
        return
    if getattr(target, "dead", False):
        return
    try:
        target.damage(amount, scene, hit_pos=hit_pos, damage_type=damage_type)
        return
    except TypeError:
        pass
    try:
        target.damage(amount, scene, hit_pos=hit_pos)
        return
    except TypeError:
        pass
    try:
        target.damage(amount, scene)
        return
    except TypeError:
        # Meteor.damage(amount, ctx, cause=...)
        target.damage(amount, scene, cause=damage_type or "beam")


def _ray_segment_distance(origin, direction, point):
    """Distance from ``point`` to a forward ray plus its projection length."""
    rel = point - origin
    proj = rel.dot(direction)
    if proj <= 0.0:
        return rel.length(), proj
    closest = origin + direction * proj
    return (point - closest).length(), proj


class BeamState:
    """Runtime state of the plasma beam (never saved)."""

    def __init__(self):
        self.charge = 1.0
        self.active = False
        self.recharging = False
        self.overheated = False
        self.recharge_t = 0.0
        self.aim = pygame.Vector2(0.0, -1.0)
        self.origin = pygame.Vector2()
        self.hit_t = 0.0
        self.fx_t = 0.0
        self.range = 760.0

    def reset(self) -> None:
        self.charge = 1.0
        self.active = False
        self.recharging = False
        self.overheated = False
        self.recharge_t = 0.0
        self.hit_t = 0.0
        self.fx_t = 0.0

    @property
    def ready(self) -> bool:
        return not self.recharging and self.charge > 0.02

    @property
    def charge_ratio(self) -> float:
        return max(0.0, min(1.0, self.charge))

    def update(self, dt: float, spec, firing: bool) -> bool:
        """Advance timers; return True while the beam should deal damage."""
        if self.recharging:
            self.active = False
            self.recharge_t = max(0.0, self.recharge_t - dt)
            if self.recharge_t <= 0.0:
                self.recharging = False
                self.overheated = False
                self.charge = 1.0
            return False
        if firing and self.charge > 0.0:
            self.active = True
            duration = max(0.05, float(spec.beam_duration))
            self.charge -= dt / duration
            if self.charge <= 0.0:
                self.charge = 0.0
                self.active = False
                self.recharging = True
                self.overheated = True
                self.recharge_t = max(0.05, float(spec.beam_recharge))
            return self.active
        self.active = False
        if not firing and self.charge < 1.0:
            # Released before overheat: the emitter slowly cools down.  This
            # never blocks other weapons and never triggers a forced reload.
            self.charge = min(1.0, self.charge + dt / max(0.05, float(spec.beam_recharge)) * 0.55)
        return False


def beam_spec(player):
    spec = progression.weapon_spec(getattr(player, "weapon", "impulse"))
    if not getattr(spec, "beam", False):
        return None
    return spec


def _beam_targets(scene):
    """Yield (kind, target) for everything a beam can pass through."""
    for e in list(getattr(scene, "enemies", ()) or ()):
        if getattr(e, "alive", True) and not getattr(e, "dead", False):
            yield "enemy", e
    for g in list(getattr(scene, "growths", ()) or ()):
        if getattr(g, "alive", True):
            yield "growth", g
    for m in list(getattr(scene, "meteors", ()) or ()):
        if getattr(m, "alive", True):
            yield "meteor", m
    boss = getattr(scene, "boss", None)
    if boss is not None and getattr(boss, "alive", True):
        if hasattr(boss, "hittable_parts"):
            try:
                parts = list(boss.hittable_parts())
            except Exception:
                parts = []
            for part in parts:
                if getattr(part, "alive", True):
                    yield "part", part
        if getattr(boss, "targetable", True):
            yield "boss", boss


def update_beam(scene, dt: float, keys: dict) -> bool:
    """Drive the plasma beam for the current scene; returns whether it fired."""
    state = getattr(scene, "beam_state", None)
    if state is None:
        return False
    player = getattr(scene, "player", None)
    spec = beam_spec(player) if player is not None else None
    if spec is None:
        state.active = False
        # The emitter keeps cooling down / recharging even while the pilot
        # has switched to another weapon, so the beam does not get stuck in
        # a permanent reload state.
        if player is not None and (state.recharging or state.charge < 1.0):
            state.update(dt, WEAPON_SPEC_BEAM, False)
        return False
    firing = bool(keys.get("fire")) and getattr(player, "alive", True) and getattr(scene, "state", "play") == "play"
    if getattr(scene, "paused", False):
        firing = False
    aim = getattr(scene, "aim_vector", None)
    if callable(aim):
        direction = aim()
        if direction is not None and pygame.Vector2(direction).length_squared() > 1e-6:
            state.aim = pygame.Vector2(direction).normalize()
    elif getattr(player, "aim", None) is not None and player.aim.length_squared() > 1e-6:
        state.aim = player.aim.normalize()
    was_overheated = state.overheated
    active = state.update(dt, spec, firing)
    if state.overheated and not was_overheated:
        sfx = getattr(scene, "sfx", None)
        if callable(sfx):
            sfx("beam_overheat", 0.55)
    if not active:
        return False

    origin = pygame.Vector2(player.pos.x, player.pos.y)
    # Beam origin sits slightly ahead of the ship along the aim.
    origin += state.aim * 10.0
    state.origin.update(origin)
    state.range = float(spec.beam_range)
    damage = float(spec.beam_dps) * dt
    half_width = float(spec.beam_width) * 0.5
    hit_any = False
    for kind, target in _beam_targets(scene):
        try:
            tpos = pygame.Vector2(target.pos)
            tradius = float(getattr(target, "radius", 8.0))
        except Exception:
            continue
        dist, proj = _ray_segment_distance(origin, state.aim, tpos)
        if proj < 0.0 or proj > state.range:
            continue
        if dist > tradius + half_width:
            continue
        hit_any = True
        if kind == "boss":
            deal_damage(target, damage, scene, hit_pos=origin + state.aim * proj, damage_type="beam")
        elif kind == "part":
            deal_damage(target, damage, scene, hit_pos=tpos, damage_type="beam")
        elif kind == "meteor":
            deal_damage(target, damage, scene, hit_pos=tpos, damage_type="beam")
        else:
            deal_damage(target, damage, scene, hit_pos=tpos, damage_type="beam")

    state.fx_t -= dt
    state.hit_t -= dt
    if state.fx_t <= 0.0:
        state.fx_t = 0.07
        sfx = getattr(scene, "sfx", None)
        if callable(sfx):
            sfx("shoot_beam", 0.34)
        if hit_any and state.hit_t <= 0.0:
            state.hit_t = 0.10
            fx = getattr(scene, "fx", None)
            if fx is not None:
                # Impact flicker along the ray on the first target-ish point.
                t = state.range * 0.7
                fx.spark(origin.x + state.aim.x * t, origin.y + state.aim.y * t,
                         S.CYAN, 2, 60, 0.12, 1)
    return True


def draw_beam(scene, surf: pygame.Surface) -> None:
    """Draw the active plasma beam (call inside the world-space layer)."""
    state = getattr(scene, "beam_state", None)
    if state is None or not state.active:
        return
    player = getattr(scene, "player", None)
    if player is None or not getattr(player, "alive", True):
        return
    spec = beam_spec(player)
    if spec is None:
        return
    ox, oy = float(player.pos.x), float(player.pos.y)
    dx, dy = float(state.aim.x), float(state.aim.y)
    length = float(state.range)
    ex, ey = ox + dx * length, oy + dy * length
    px, py = -dy, dx  # perpendicular
    t = float(getattr(scene, "t", 0.0))
    ratio = state.charge_ratio
    hot = ratio < 0.25
    core_col = S.WHITE if not hot else S.AMBER_HOT
    mid_col = S.CYAN if not hot else S.AMBER
    edge_col = S.CYAN_DARK if not hot else S.RED_DIM
    width = max(4.0, float(spec.beam_width))
    # Wide unstable outer stream.
    for k, wmul in enumerate((1.45, 1.05, 0.70, 0.36)):
        w = max(1, int(round(width * wmul * (0.90 + 0.10 * math.sin(t * 18 + k)))))
        col = (edge_col, mid_col, S.CYAN, core_col)[k]
        pts = []
        steps = 14
        for i in range(steps + 1):
            u = i / steps
            wobble = math.sin(u * 19.0 + t * 22.0 + k * 1.3) * (1.4 + 1.8 * (1.0 - wmul))
            # Unstable edges: more wobble toward the muzzle and tip.
            wobble *= 0.65 + 0.5 * abs(u - 0.5) * 2.0
            cxx = ox + dx * (length * u) + px * wobble
            cyy = oy + dy * (length * u) + py * wobble
            pts.append((int(round(cxx)), int(round(cyy))))
        pygame.draw.lines(surf, col, False, pts, w)
    # Hot core glow along the beam.
    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        gx, gy = ox + dx * length * frac, oy + dy * length * frac
        art.blit_glow(surf, int(gx), int(gy), int(width * 1.8), mid_col, 30)
    # Electric discharges branching off the edges.
    for k in range(4):
        a = math.sin(t * 33.0 + k * 2.1)
        u = 0.20 + 0.17 * k + 0.06 * a
        bx, by = ox + dx * length * u, oy + dy * length * u
        side = 1 if k % 2 == 0 else -1
        tx = bx + px * side * (width * 1.8 + 8) + dx * 14
        ty = by + py * side * (width * 1.8 + 8) + dy * 14
        pygame.draw.lines(surf, S.CYAN if not hot else S.AMBER_HOT, False,
                          [(int(bx), int(by)), (int((bx + tx) / 2 + px * side * 5), int((by + ty) / 2 + py * side * 5)),
                           (int(tx), int(ty))], 1)
    # Muzzle heat flare.
    art.blit_glow(surf, int(ox), int(oy), int(width * 2.0 + 4), mid_col, 64)
    pygame.draw.circle(surf, core_col, (int(ox), int(oy)), max(2, int(width * 0.25)))


# ---------------------------------------------------------------------------
# Gravity plasma pull field
# ---------------------------------------------------------------------------

@dataclass
class GravityPull:
    x: float
    y: float
    radius: float
    strength: float
    duration: float
    t: float = 0.0
    color: tuple = S.CYAN


def _pull_list(scene) -> list[GravityPull]:
    pulls = getattr(scene, "gravity_pulls", None)
    if pulls is None:
        pulls = []
        scene.gravity_pulls = pulls
    return pulls


def spawn_gravity_pull(scene, x: float, y: float, *,
                       radius: float | None = None,
                       strength: float | None = None,
                       duration: float | None = None) -> GravityPull:
    cfg = progression.GRAVITY_PLASMA
    radius = float(cfg["radius"] if radius is None else radius)
    strength = float(cfg["strength"] if strength is None else strength)
    duration = float(cfg["duration"] if duration is None else duration)
    pulls = _pull_list(scene)
    pull = GravityPull(float(x), float(y), radius, strength, duration)
    pulls.append(pull)
    if len(pulls) > int(cfg.get("max_pulls", 8)):
        del pulls[: len(pulls) - int(cfg.get("max_pulls", 8))]
    fx = getattr(scene, "fx", None)
    if fx is not None:
        fx.rings.append(Ring(x, y, int(radius), 0.45, S.CYAN, 2))
        fx.rings.append(Ring(x, y, int(radius * 0.55), 0.32, S.WHITE, 1))
    return pull


def update_gravity_pulls(scene, dt: float, bounds=None) -> None:
    pulls = getattr(scene, "gravity_pulls", None)
    if not pulls:
        return
    enemies = [e for e in (getattr(scene, "enemies", ()) or ()) if getattr(e, "alive", True)]
    boss = getattr(scene, "boss", None)
    for pull in list(pulls):
        pull.t += dt
        for e in enemies:
            if not getattr(e, "alive", True):
                continue
            delta = pygame.Vector2(pull.x, pull.y) - e.pos
            dist = delta.length()
            if dist <= 1.0 or dist >= pull.radius:
                continue
            falloff = 1.0 - dist / pull.radius
            # Strong enough to visibly gather enemies, capped per frame so low
            # HP targets are not flung through walls.
            step = min(dist - 1.0, pull.strength * falloff * dt)
            e.pos += delta.normalize() * step
            if hasattr(e, "pull_origin"):
                e.pull_origin = (pull.x, pull.y)
            if bounds is not None:
                e.pos.x = max(bounds.left + 14, min(bounds.right - 14, e.pos.x))
                e.pos.y = max(bounds.top + 14, min(bounds.bottom - 14, e.pos.y))
        if (
            boss is not None
            and getattr(boss, "alive", True)
            and getattr(boss, "gravity_susceptible", False)
            and getattr(boss, "targetable", True)
        ):
            delta = pygame.Vector2(pull.x, pull.y) - boss.pos
            dist = delta.length()
            if 1.0 < dist < pull.radius:
                falloff = 1.0 - dist / pull.radius
                step = min(dist - 1.0, pull.strength * 0.55 * falloff * dt)
                boss.pos += delta.normalize() * step
                if bounds is not None:
                    boss.pos.x = max(bounds.left + 24, min(bounds.right - 24, boss.pos.x))
                    boss.pos.y = max(bounds.top + 24, min(bounds.bottom - 24, boss.pos.y))
    pulls[:] = [p for p in pulls if p.t < p.duration]


def draw_gravity_pulls(scene, surf: pygame.Surface) -> None:
    pulls = getattr(scene, "gravity_pulls", None)
    if not pulls:
        return
    for pull in pulls:
        k = max(0.0, min(1.0, pull.t / max(0.01, pull.duration)))
        fade = 1.0 - k
        r = max(4, int(pull.radius * (0.35 + 0.65 * k)))
        x, y = int(pull.x), int(pull.y)
        overlay = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
        pygame.draw.circle(overlay, (*S.CYAN, int(34 * fade)), (r + 2, r + 2), r)
        pygame.draw.circle(overlay, (*S.CYAN, int(120 * fade)), (r + 2, r + 2), r, 2)
        pygame.draw.circle(overlay, (*S.WHITE, int(80 * fade)), (r + 2, r + 2), max(2, r // 3), 1)
        for i in range(6):
            a = pull.t * 5.0 + math.tau * i / 6
            rr = r * 0.7
            p0 = (r + 2 + math.cos(a) * rr, r + 2 + math.sin(a) * rr)
            p1 = (r + 2 + math.cos(a + 0.4) * (rr * 0.55), r + 2 + math.sin(a + 0.4) * (rr * 0.55))
            pygame.draw.line(overlay, (*S.WHITE, int(150 * fade)), p0, p1, 1)
        surf.blit(overlay, (x - r - 2, y - r - 2))
