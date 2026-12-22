"""Ships, bullets, meteors, enemies, bosses, pickups and hazards."""
from __future__ import annotations

import math
import random

import pygame

from . import arena as A
from . import arena_art as AA
from . import art
from . import palette as P
from . import progression
from . import settings as S
from .fx import Ring


# ---------------------------------------------------------------------------
# Projectiles
# ---------------------------------------------------------------------------

class Bullet:
    __slots__ = (
        "pos", "vel", "friendly", "damage", "color", "radius", "life", "alive",
        "kind", "pierce", "hit_ids", "splash_radius", "direct_damage", "expired",
        "curve",
    )

    def __init__(self, x, y, vx, vy, friendly=True, damage=1, color=None, radius=None,
                 life=2.4, kind="basic", pierce=0, hit_ids=None, splash_radius=0,
                 direct_damage=None, curve=0.0):
        self.pos = pygame.Vector2(x, y)
        self.vel = pygame.Vector2(vx, vy)
        self.friendly = friendly
        self.damage = damage
        self.color = color or (S.CYAN if friendly else S.MAGENTA)
        if radius is None:
            if kind == "plasma":
                radius = 5.0
            elif friendly and (pierce > 0 or damage >= 2):
                radius = 2.0 * 1.2
            else:
                radius = 2.0
        self.radius = float(radius)
        self.life = life
        self.alive = True
        self.kind = kind
        self.pierce = max(0, int(pierce))
        self.hit_ids = set(hit_ids) if hit_ids is not None else set()
        self.splash_radius = max(0.0, float(splash_radius))
        if direct_damage is None:
            direct_damage = 0 if kind == "plasma" else damage
        self.direct_damage = direct_damage
        self.expired = False
        self.curve = float(curve or 0.0)

    def update(self, dt: float, bounds=None) -> None:
        if self.curve:
            # Warped alien rounds bend smoothly along an arc (rad/s).
            self.vel = self.vel.rotate(math.degrees(self.curve * dt))
        self.pos += self.vel * dt
        self.life -= dt
        if bounds is not None:
            if self.kind == "plasma":
                # Leaving the arena burns out the blob without a detonation.
                out = not (
                    bounds.left <= self.pos.x <= bounds.right
                    and bounds.top <= self.pos.y <= bounds.bottom
                )
            else:
                out = (
                    self.pos.x < bounds.left - 12
                    or self.pos.x > bounds.right + 12
                    or self.pos.y < bounds.top - 12
                    or self.pos.y > bounds.bottom + 12
                )
        elif self.kind == "plasma":
            # A plasma slug that leaves the canvas vanishes without a blast.
            out = (
                self.pos.x < 0 or self.pos.x > S.WIDTH
                or self.pos.y < 0 or self.pos.y > S.HEIGHT
            )
        else:
            out = (
                self.pos.y < -12 or self.pos.y > S.HEIGHT + 12
                or self.pos.x < -12 or self.pos.x > S.WIDTH + 12
            )
        if out:
            self.alive = False
        elif self.life <= 0:
            self.alive = False
            self.expired = True

    def draw(self, surf: pygame.Surface) -> None:
        x, y = int(self.pos.x), int(self.pos.y)
        if self.friendly and self.kind == "plasma":
            pulse = 0.5 + 0.5 * math.sin(self.life * 15.0 + self.pos.x * 0.01)
            art.blit_glow(surf, x, y, 16, S.CYAN, int(72 + 30 * pulse))
            art.blit_glow(surf, x, y, 9, S.WHITE, 74)
            pygame.draw.circle(surf, S.CYAN_DARK, (x, y), 5)
            pygame.draw.circle(surf, S.CYAN, (x, y), 4)
            pygame.draw.circle(surf, S.WHITE, (x, y), 2)
            ring_r = 6 + int(round(pulse * 2.0))
            pygame.draw.circle(surf, S.WHITE if pulse > 0.5 else S.CYAN_DIM, (x, y), ring_r, 1)
            if pulse > 0.35:
                surf.fill(S.CYAN, (x - ring_r - 1, y, 2, 1))
                surf.fill(S.CYAN, (x + ring_r, y, 2, 1))
                surf.fill(S.CYAN_DIM, (x, y - ring_r - 1, 1, 2))
                surf.fill(S.CYAN_DIM, (x, y + ring_r, 1, 2))
            # two orbiting energy motes around the plasma core
            for k in range(2):
                ma = self.life * 9.0 + k * math.pi
                mx = x + int(round(math.cos(ma) * (ring_r + 1)))
                my = y + int(round(math.sin(ma) * (ring_r + 1)))
                surf.set_at((mx, my), P.CYAN[5] if k == 0 else S.WHITE)
        elif self.friendly:
            # The tail trails along -vel so diagonal and downward shots read
            # correctly; straight-up bullets keep the familiar vertical look.
            speed = self.vel.length()
            direction = self.vel / speed if speed > 1e-6 else pygame.Vector2(0, -1)
            cx, cy = self.pos.x, self.pos.y
            is_lancet = self.pierce > 0 or self.damage >= 2
            tail = 17 if is_lancet else 10
            glow = 10 if is_lancet else 7
            art.blit_glow(surf, x, y, glow, S.CYAN, 82 if is_lancet else 62)

            def along(dist: float) -> tuple[int, int]:
                return int(round(cx + direction.x * dist)), int(round(cy + direction.y * dist))

            if is_lancet:
                wscale = max(1.0, self.radius / 2.0)
                w_main = max(1, int(round(3 * wscale)))
                w_core = max(1, int(round(1 * wscale)))
                w_tip = max(1, int(round(2 * wscale)))
                pygame.draw.line(surf, S.CYAN, along(-tail), along(-2), w_main)
                pygame.draw.line(surf, S.WHITE, along(-tail + 3), along(1), w_core)
                pygame.draw.line(surf, S.CYAN_DIM, along(-tail - 3), along(-6), w_core)
                pygame.draw.line(surf, S.WHITE, along(0), along(4), w_tip)
            else:
                pygame.draw.line(surf, S.CYAN_DARK, along(-10), along(-2), 1)
                pygame.draw.line(surf, S.CYAN_DIM, along(-8), along(-1), 1)
                pygame.draw.line(surf, S.CYAN, along(-5), along(0), 2)
                # white-hot tip at the head
                pygame.draw.line(surf, S.WHITE, along(1), along(3), 1)
            hx, hy = along(2.5)
            surf.fill(S.WHITE, (hx, hy, 2, 2))
            if int(self.life * 30) % 3 == 0:
                px, py = along(1)
                nx, ny = int(round(-direction.y)), int(round(direction.x))
                surf.fill(S.CYAN, (px + nx, py + ny, 2, 1))
                surf.fill(S.CYAN, (px - nx, py - ny, 2, 1))
        else:
            pulse = 0.5 + 0.5 * math.sin(self.life * 22.0)
            art.blit_glow(surf, x, y, 8, S.MAGENTA, int(48 + 26 * pulse))
            pygame.draw.circle(surf, S.INK, (x, y), 4)
            pygame.draw.circle(surf, self.color, (x, y), 3, 1)
            pygame.draw.circle(surf, S.MAGENTA, (x, y), 2)
            surf.set_at((x, y), S.WHITE)
            if pulse > 0.6:
                surf.fill(S.MAGENTA_DIM, (x - 1, y - 4, 1, 1))
                surf.fill(S.MAGENTA_DIM, (x + 1, y + 4, 1, 1))


# ---------------------------------------------------------------------------
# Player
# ---------------------------------------------------------------------------

class Player:
    def __init__(self, x: float = S.WIDTH / 2, y: float = 297.0,
                 weapon="impulse", fire_rate_mult: float = 1.0,
                 bullet_speed_mult: float = 1.0, dash_cooldown_mult: float = 1.0,
                 shield_cap: int = 2, start_shield: int = 0,
                 arena: bool = False, speed_mult: float = 1.0,
                 impulse_bonus: int = 0, warped_shot: bool = False,
                 gravity_plasma: bool = False, plasma_splash_mult: float = 1.0):
        self.pos = pygame.Vector2(x, y)
        self.vel = pygame.Vector2()
        self.arena = bool(arena)
        self.ship_angle = 0.0
        self.last_aim = pygame.Vector2(0, -1)
        self.hull = S.PLAYER_HULL
        self.max_hull = S.PLAYER_HULL
        self.weapon = progression.weapon_spec(weapon).id
        self.fire_rate_mult = self._positive_mult(fire_rate_mult)
        self.bullet_speed_mult = self._positive_mult(bullet_speed_mult)
        self.dash_cooldown_mult = self._positive_mult(dash_cooldown_mult)
        try:
            shield_cap = int(shield_cap)
        except (TypeError, ValueError):
            shield_cap = 2
        self.shield_cap = max(1, shield_cap)
        try:
            start_shield = int(start_shield)
        except (TypeError, ValueError):
            start_shield = 0
        self.shield = max(0, min(self.shield_cap, start_shield))
        # Outcome of the most recent hit() call: "shield", "hull" or "none".
        # Audio reads it to tell a shield absorb from a hull impact without
        # changing the boolean return contract of hit().
        self.last_hit_kind = "none"
        self.invuln = 0.0
        self.hit_flash = 0.0
        self.dash_t = 0.0
        self.dash_cd = 0.0
        self.dash_dir = pygame.Vector2()
        self.fire_t = 0.0
        self.rapid_t = 0.0
        self.triple_t = 0.0
        self.t = 0.0
        self.alive = True
        self.lean = 0
        self.aim = pygame.Vector2(0, -1)
        self.nose_tilt = 0.0
        self.last_horizontal = 1.0
        self.engine_t = 0.0
        self.afterimages: list[tuple[float, float, float, float, float]] = []
        self.after_t = 0.0
        # Alien modification effects (all default to neutral values).
        self.speed_mult = self._positive_mult(speed_mult)
        self.impulse_bonus = max(0, int(impulse_bonus or 0))
        self.warped_shot = bool(warped_shot)
        self.gravity_plasma = bool(gravity_plasma)
        self.plasma_splash_mult = self._positive_mult(plasma_splash_mult)
        self._shot_counter = 0

    @staticmethod
    def _positive_mult(value, default: float = 1.0) -> float:
        try:
            value = float(value)
        except (TypeError, ValueError):
            return default
        if value != value or value <= 0:
            return default
        return value

    # -- verbs ---------------------------------------------------------
    def hit(self, amount: int) -> bool:
        self.last_hit_kind = "none"
        if self.invuln > 0 or self.dash_t > 0 or not self.alive:
            return False
        if self.shield > 0:
            self.shield -= 1
            self.invuln = 0.55
            self.hit_flash = 0.25
            self.last_hit_kind = "shield"
            return False
        self.hull -= amount
        self.invuln = S.PLAYER_INVULN_ON_HIT
        self.hit_flash = 0.35
        self.last_hit_kind = "hull"
        if self.hull <= 0:
            self.hull = 0
            self.alive = False
        return True

    def heal(self, amount: int) -> None:
        self.hull = min(self.max_hull, self.hull + amount)

    def add_powerup(self, kind: str) -> None:
        if kind == "repair":
            self.heal(30)
        elif kind == "rapid":
            self.rapid_t = S.RAPID_TIME
        elif kind == "triple":
            self.triple_t = S.TRIPLE_TIME
        elif kind == "shield":
            self.shield = min(self.shield_cap, self.shield + 1)

    # -- simulation ----------------------------------------------------
    def update(self, dt: float, keys: dict, ctx, aim: pygame.Vector2 | None = None) -> None:
        self.t += dt
        self.invuln = max(0.0, self.invuln - dt)
        self.hit_flash = max(0.0, self.hit_flash - dt)
        self.dash_cd = max(0.0, self.dash_cd - dt)
        self.rapid_t = max(0.0, self.rapid_t - dt)
        self.triple_t = max(0.0, self.triple_t - dt)
        self.fire_t = max(0.0, self.fire_t - dt)

        move = pygame.Vector2(
            (1 if keys.get("right") else 0) - (1 if keys.get("left") else 0),
            (1 if keys.get("down") else 0) - (1 if keys.get("up") else 0),
        )
        if move.length_squared() > 0:
            move = move.normalize()
            if abs(move.x) > 0.1:
                self.last_horizontal = 1.0 if move.x > 0 else -1.0

        # dash
        if keys.get("dash") and self.dash_cd <= 0 and self.dash_t <= 0:
            d = move.copy()
            if d.length_squared() == 0:
                if self.arena:
                    if aim is not None:
                        d = pygame.Vector2(aim).copy()
                    if d.length_squared() == 0:
                        d = self.last_aim.copy()
                    if d.length_squared() == 0:
                        d = pygame.Vector2(0, -1)
                else:
                    d = pygame.Vector2(self.last_horizontal, 0)
            self.dash_dir = d.normalize()
            self.dash_t = S.PLAYER_DASH_TIME
            self.dash_cd = S.PLAYER_DASH_COOLDOWN * self.dash_cooldown_mult
            self.invuln = max(self.invuln, S.PLAYER_INVULN_ON_DASH)
            ctx.fx.spark(self.pos.x, self.pos.y, S.CYAN, 10, 120, 0.35, 1)
            ctx.fx.shake.add(0.12)
            ctx.sfx("dash")
        if self.dash_t > 0:
            self.dash_t -= dt
            self.pos += self.dash_dir * S.PLAYER_DASH_SPEED * dt
            ctx.fx.trail(self.pos.x - self.dash_dir.x * 6, self.pos.y - self.dash_dir.y * 6, S.CYAN_DIM, 2, 3, 0.28)
        else:
            speed = (S.PLAYER_FOCUS_SPEED if keys.get("focus") else S.PLAYER_SPEED) * self.speed_mult
            self.vel = self.vel.move_towards(move * speed, 1400 * dt)
            self.pos += self.vel * dt

        if self.arena:
            cam = getattr(ctx, "arena_camera", None)
            if cam is not None and hasattr(cam, "player_bounds"):
                b = cam.player_bounds()
            else:
                m = A.PLAYER_ARENA_MARGIN
                base = A.ARENA_BOUNDS
                b = pygame.Rect(base.left + m, base.top + m,
                                base.width - 2 * m, base.height - 2 * m)
            self.pos.x = max(b.left, min(b.right, self.pos.x))
            self.pos.y = max(b.top, min(b.bottom, self.pos.y))
        else:
            self.pos.x = max(S.PLAYER_MIN_X, min(S.PLAYER_MAX_X, self.pos.x))
            self.pos.y = max(S.PLAYER_MIN_Y, min(S.PLAYER_MAX_Y, self.pos.y))
        target_lean = int(round(self.vel.x / max(1.0, S.PLAYER_SPEED) * 1.5))
        self.lean = max(-1, min(1, target_lean))

        # Aim direction and the ship's visual nose turn.  Vertical mode keeps
        # the limited +-22 degree bank; the arena rotates the whole hull.
        if aim is not None:
            aim_vec = pygame.Vector2(aim)
            if aim_vec.length_squared() > 1e-9:
                self.aim = aim_vec.normalize()
                self.last_aim = self.aim.copy()
            elif not self.arena:
                self.aim = pygame.Vector2(0, -1)
        elif not self.arena:
            self.aim = pygame.Vector2(0, -1)
        limit = math.radians(S.PLAYER_AIM_TILT_DEG)
        target_tilt = max(-limit, min(limit, math.asin(max(-1.0, min(1.0, self.aim.x)))))
        diff = target_tilt - self.nose_tilt
        if abs(diff) < 0.002:
            self.nose_tilt = target_tilt
        else:
            self.nose_tilt += diff * min(1.0, dt * 12.0)
            self.nose_tilt = max(-limit, min(limit, self.nose_tilt))
        if self.arena:
            target_angle = math.degrees(math.atan2(self.aim.x, -self.aim.y))
            delta = (target_angle - self.ship_angle + 180.0) % 360.0 - 180.0
            max_step = math.degrees(12.0 * dt)
            if abs(delta) <= max_step:
                self.ship_angle = target_angle % 360.0
            else:
                self.ship_angle = (self.ship_angle + math.copysign(max_step, delta)) % 360.0

        # engine trail + afterimage ghosts
        self.engine_t += dt
        if self.engine_t > 0.035:
            self.engine_t = 0.0
            if self.arena:
                ang = math.radians(self.ship_angle)
                bx, by = -math.sin(ang), math.cos(ang)
                tx, ty = self.pos.x + bx * 12, self.pos.y + by * 12
            else:
                tx, ty = self.pos.x, self.pos.y + 12
            ctx.fx.trail(tx, ty, S.AMBER_DIM, 1, 4, 0.22)
            ctx.fx.trail(tx, ty, S.CYAN_DIM, 1, 2, 0.14)
        self.afterimages = [
            (gx, gy, gt, gl - dt, gln) for gx, gy, gt, gl, gln in self.afterimages if gl - dt > 0
        ]
        self.after_t += dt
        if self.after_t > 0.035 and (self.dash_t > 0 or self.vel.length_squared() > 900):
            self.after_t = 0.0
            ghost_angle = self.ship_angle if self.arena else math.degrees(self.nose_tilt)
            self.afterimages.append((self.pos.x, self.pos.y, ghost_angle, 0.26, self.lean))
            if len(self.afterimages) > 5:
                self.afterimages.pop(0)

        # shooting
        if keys.get("fire") and self.fire_t <= 0:
            self.fire(ctx)

    def shot_pattern(self, spec: progression.WeaponSpec | None = None) -> list[tuple[float, float]]:
        """Return ``(angle_offset_deg, lateral_offset_px)`` pairs for one shot.

        * Base impulse/lancet/plasma: one straight shot.
        * Base triple shot: three parallel rays straight along the aim.
        * Temporary triple pickup (all weapons, same 11° rule):
          - single central shot -> centre + two extra rays at -11° and +11°;
          - base triple shot -> the three original parallel rays plus one
            outer ray 11° beyond each extreme ray (exactly five rays total),
            keeping each ray's own reduced base damage/stats;
          - any other multi-pellet pattern -> its own rays plus two outer rays
            11° beyond its extreme angles.
        """
        if spec is None:
            spec = progression.weapon_spec(self.weapon)
        pellets = max(1, int(spec.pellets))
        spacing = float(spec.parallel_spacing or 0.0)
        if pellets > 1 and spacing > 0.0:
            half = (pellets - 1) / 2.0
            base = [(0.0, (i - half) * spacing) for i in range(pellets)]
            if self.triple_t > 0.0:
                angle = float(progression.TRIPLE_BUFF_ANGLE_DEG)
                extra_left = (-angle, base[0][1])
                extra_right = (angle, base[-1][1])
                return [extra_left] + base + [extra_right]
            return base
        if pellets > 1:
            spread = float(spec.spread)
            if pellets == 2:
                base = [(-spread, 0.0), (spread, 0.0)]
            else:
                base = [(spread * (2.0 * i / (pellets - 1) - 1.0), 0.0)
                        for i in range(pellets)]
            if self.triple_t > 0.0:
                angle = float(progression.TRIPLE_BUFF_ANGLE_DEG)
                lo = min(a for a, _ in base)
                hi = max(a for a, _ in base)
                return [(lo - angle, 0.0)] + base + [(hi + angle, 0.0)]
            return base
        if self.triple_t > 0.0:
            angle = float(progression.TRIPLE_BUFF_ANGLE_DEG)
            return [(-angle, 0.0), (0.0, 0.0), (angle, 0.0)]
        return [(0.0, 0.0)]

    def fire(self, ctx) -> None:
        spec = progression.weapon_spec(self.weapon)
        if getattr(spec, "beam", False):
            # The beam is continuous and driven by the scene while fire is
            # held; it never spawns projectile bullets.
            self.fire_t = 0.0
            return
        base_cd = spec.rapid_cd if self.rapid_t > 0 else spec.cooldown
        self.fire_t = base_cd / self.fire_rate_mult
        aim = self.aim if self.aim.length_squared() > 1e-9 else pygame.Vector2(0, -1)
        aim = aim.normalize()
        # Muzzle sits ahead of the ship along the aim; the classic vertical
        # fallback keeps the exact old launch point.
        if abs(aim.x) < 1e-6 and aim.y < 0:
            x, y = self.pos.x, self.pos.y - 8
        else:
            x, y = self.pos.x + aim.x * 9, self.pos.y + aim.y * 9
        ctx.fx.muzzle(x, y, S.CYAN, aim.x, aim.y)
        shots = self.shot_pattern(spec)
        speed = spec.speed * self.bullet_speed_mult
        self._shot_counter += 1
        for angle, lateral in shots:
            d = aim if abs(angle) < 1e-9 else aim.rotate(angle)
            curve = 0.0
            if self.warped_shot and spec.id not in ("plasma", "beam"):
                # Alternating curvature + lower fire rate (negative effect)
                # gives a readable, unstable alien trajectory.
                curve = 1.55 if self._shot_counter % 2 else -1.55
            # Parallel lanes of the base triple-shot leave from laterally
            # shifted muzzles so the three rays never overlap at the start.
            # The shift is measured perpendicular to the aim (not to the
            # individual ray), so buffed outer rays start exactly on the
            # extreme lanes and fan 11 degrees further out from there.
            if lateral:
                sx = x - aim.y * lateral
                sy = y + aim.x * lateral
            else:
                sx, sy = x, y
            if spec.id == "plasma":
                splash = spec.splash_radius * (self.plasma_splash_mult if self.gravity_plasma else 1.0)
                ctx.bullets.append(
                    Bullet(
                        sx, sy, d.x * speed, d.y * speed,
                        damage=spec.damage, radius=5, life=spec.life,
                        kind="plasma", splash_radius=splash,
                    )
                )
            else:
                dmg = spec.damage + (self.impulse_bonus if spec.id == "impulse" else 0)
                ctx.bullets.append(
                    Bullet(
                        sx, sy, d.x * speed, d.y * speed,
                        damage=dmg, pierce=spec.pierce,
                        radius=spec.radius, curve=curve,
                    )
                )
        ctx.fx.spark(x, y, S.CYAN, 2, 40, 0.12, 1, spread=1.2,
                     direction=math.atan2(aim.y, aim.x))
        ctx.sfx("shoot")

    def draw(self, surf: pygame.Surface) -> None:
        if not self.alive:
            return
        if self.invuln > 0 and int(self.t * 24) % 2 == 0 and self.dash_t <= 0:
            return
        x, y = int(self.pos.x), int(self.pos.y)
        tilt = float(self.ship_angle) if self.arena else math.degrees(self.nose_tilt)
        # Engine afterimages: short fading cyan-wing ghosts trail every move
        # and become a tight streak during a dash.
        for fx, fy, ftilt, flife, flean in self.afterimages:
            fade = max(0.0, flife / 0.26)
            ghost = (art.ship_aimed(int(round(ftilt))) if self.arena else art.ship(int(flean), ftilt)).copy()
            ghost.fill((*S.CYAN, int(120 * fade)), special_flags=pygame.BLEND_RGBA_MULT)
            ghost.set_alpha(int(120 * fade))
            surf.blit(ghost, (int(fx) - ghost.get_width() // 2, int(fy) - ghost.get_height() // 2))
        if self.dash_t > 0:
            for i in range(1, 4):
                ghost = (art.ship_aimed(int(round(tilt))) if self.arena else art.ship(self.lean, tilt)).copy()
                ghost.fill((*S.CYAN, 150), special_flags=pygame.BLEND_RGBA_MULT)
                ghost.set_alpha(96 - i * 20)
                surf.blit(ghost, (x - ghost.get_width() // 2 - int(self.dash_dir.x * i * 10),
                                  y - ghost.get_height() // 2 - int(self.dash_dir.y * i * 10)))
        thrust = 1.0 if self.vel.length_squared() > 0 else 0.55
        if self.arena:
            ang = math.radians(self.ship_angle)
            back_x, back_y = -math.sin(ang), math.cos(ang)
            engine_x = x + back_x * 14
            engine_y = y + back_y * 14
            art.draw_engine(surf, engine_x, engine_y, self.t, thrust, tilt)
            art.draw_ship_hit(surf, (x, y), self.lean, self.hit_flash,
                              tilt, sprite=art.ship_aimed(int(round(tilt))))
        else:
            # Keep the exhaust anchored to the rotated tail instead of a fixed
            # screen-down offset, and pass the tilt so the jets lean with the hull.
            engine_x = x - math.sin(self.nose_tilt) * 14
            engine_y = y + math.cos(self.nose_tilt) * 14
            art.draw_engine(surf, engine_x, engine_y, self.t, thrust, tilt)
            art.draw_ship_hit(surf, (x, y), self.lean, self.hit_flash, tilt)
        if self.shield > 0:
            art.draw_shield(surf, (x, y), self.t, self.shield)


# ---------------------------------------------------------------------------
# Meteors
# ---------------------------------------------------------------------------

class Meteor:
    def __init__(self, x: float, size: str = "medium", speed: float = 87.0,
                 drift: float = 0.0, variant: int | None = None,
                 arena: bool = False):
        self.pos = pygame.Vector2(x, 0.0 if arena else -30)
        self.size = size
        self.vel = pygame.Vector2(drift, speed)
        self.radius = art.meteor_radius(size)
        self.hp = {"small": 1, "medium": 2, "large": 3}[size]
        self.max_hp = self.hp
        self.variant = random.randrange(art._METEOR_VARIANTS) if variant is None else variant
        self.spin = random.uniform(0, 16)
        self.alive = True
        self.flash = 0.0
        self.score = {"small": 20, "medium": 45, "large": 80}[size]
        self.angle = random.uniform(0, math.tau)
        self.arena = bool(arena)

    def update(self, dt: float, ctx, arena=None) -> None:
        self.pos += self.vel * dt
        self.spin = (self.spin + dt * (1.4 + self.vel.length() / 90.0)) % 16
        self.flash = max(0.0, self.flash - dt)
        self.angle += dt * 2.4
        if random.random() < dt * 14:
            ctx.fx.smoke(self.pos.x, self.pos.y - 2, 1, S.AMBER_DIM, 5, 0.4)
        arena_mode = getattr(ctx, "arena_active", False) if arena is None else bool(arena)
        if self.arena or arena_mode:
            self.arena = True
            if not A.ARENA_BOUNDS.inflate(30, 30).collidepoint(self.pos):
                self.alive = False
            return
        if self.pos.y > S.GROUND_Y + 6:
            self.alive = False
            ctx.meteor_impact(self.pos.x)

    def damage(self, amount: int, ctx, *, cause: str = "bullet") -> None:
        if not self.alive:
            return
        self.hp -= amount
        self.flash = 0.08
        shattered = cause == "plasma" and self.size in ("medium", "large")
        if shattered or self.hp <= 0:
            self.alive = False
            if shattered:
                self.hp = 0
                ctx.kill_meteor(self, shattered=True)
            else:
                ctx.kill_meteor(self)

    def draw(self, surf: pygame.Surface) -> None:
        frame = int(self.spin) % 16
        spr = art.meteor_sprite(self.size, self.variant, frame)
        if self.flash > 0:
            spr = spr.copy()
            spr.fill((200, 200, 200, 90), special_flags=pygame.BLEND_RGBA_ADD)
        x = int(self.pos.x) - spr.get_width() // 2
        y = int(self.pos.y) - spr.get_height() // 2
        cx, cy = int(self.pos.x), int(self.pos.y)
        # Warm back-light keeps meteors popping off the calm watch sky
        # without an ink outline around the rock.
        art.blit_glow(surf, self.pos.x, self.pos.y, self.radius + 7, S.AMBER, 42)
        surf.blit(spr, (x, y))
        if self.size == "large":
            # burning core peeking through cracks
            pulse = 0.5 + 0.5 * math.sin(self.spin * 2.2 + self.variant)
            if pulse > 0.55:
                surf.set_at((int(self.pos.x), int(self.pos.y)), S.AMBER_HOT)


# ---------------------------------------------------------------------------
# Enemies
# ---------------------------------------------------------------------------

# Allowed elite modifiers per base enemy kind.  Uniform choice among the
# listed modifiers is made by the spawn director.
ELITE_MODIFIERS: dict[str, tuple[str, ...]] = {
    "seeker": ("armored", "splitter"),
    "herald": ("armored", "splitter", "burst"),
    "ram": ("armored",),
}


class Enemy:
    kind = "enemy"
    contact_damage = 14
    score = 50
    radius = 8
    drop_table = (("repair", 0.06), ("rapid", 0.07), ("triple", 0.12), ("shield", 0.05))
    shard_chance = 0.0

    def __init__(self, x: float, y: float = -27.0):
        self.pos = pygame.Vector2(x, y)
        self.vel = pygame.Vector2()
        self.hp = 2
        self.max_hp = 2
        self.alive = True
        self.elite: str | None = None
        self._elite_score_applied = False
        self.t = random.uniform(0, 6)
        self.flash = 0.0
        self.age = 0.0

    def apply_armored(self) -> None:
        """Hook for base enemies whose movement speed must slow down."""

    def update(self, dt: float, ctx) -> None:
        raise NotImplementedError

    def damage(self, amount: int, ctx) -> None:
        self.hp -= amount
        self.flash = 0.08
        if self.hp <= 0 and self.alive:
            self.alive = False
            ctx.kill_enemy(self)
        else:
            ctx.fx.spark(self.pos.x, self.pos.y, S.WHITE, 2, 40, 0.1, 1)

    def drop(self, ctx) -> None:
        if random.random() < self.shard_chance:
            ctx.drop_shard(self.pos.x, self.pos.y)
            return
        roll = random.random()
        acc = 0.0
        for kind, chance in self.drop_table:
            acc += chance
            if roll < acc:
                ctx.drop_pickup(self.pos.x, self.pos.y, kind)
                return

    def draw(self, surf: pygame.Surface) -> None:
        raise NotImplementedError


class Seeker(Enemy):
    kind = "seeker"
    score = 55
    radius = 7
    contact_damage = 15

    def __init__(self, x, y=-27.0, speed=113.0, arena: bool = False):
        super().__init__(x, y)
        self.hp = self.max_hp = 2
        self.base_x = x
        self.speed = speed
        self.amp = random.uniform(14, 30) * S.WORLD_SCALE
        self.freq = random.uniform(1.4, 2.4)
        self.phase = random.uniform(0, math.tau)
        self.arena = bool(arena)

    def apply_armored(self) -> None:
        # Armored elites move at 80% pace; attack cadence is unchanged.
        self.speed *= 0.8

    def update(self, dt, ctx):
        self.t += dt
        self.age += dt
        self.flash = max(0.0, self.flash - dt)
        if self.arena or getattr(ctx, "arena_active", False):
            self.arena = True
            target = ctx.player.pos
            delta = target - self.pos
            if delta.length_squared() > 1e-6:
                chase = delta.normalize()
                side = pygame.Vector2(-chase.y, chase.x)
                weave = math.sin(self.t * 2.4 + self.phase) * 0.32
                self.pos += (chase + side * weave).normalize() * 92.0 * dt
            b = A.ARENA_BOUNDS
            self.pos.x = max(b.left + 10, min(b.right - 10, self.pos.x))
            self.pos.y = max(b.top + 10, min(b.bottom - 10, self.pos.y))
            return
        self.pos.y += self.speed * dt
        self.pos.x = self.base_x + math.sin(self.t * self.freq + self.phase) * self.amp
        if self.pos.y > S.HEIGHT + 20:
            self.alive = False

    def draw(self, surf):
        art.draw_seeker(surf, self.pos.x, self.pos.y, self.t, self.flash,
                        warn=self.age < 0.35, elite=self.elite)


class Herald(Enemy):
    kind = "herald"
    score = 110
    radius = 8
    contact_damage = 18
    shard_chance = 0.5

    def __init__(self, x, y=-30.0, hover_y=None):
        super().__init__(x, y)
        self.hp = self.max_hp = 4
        self.hover_y = hover_y if hover_y is not None else random.uniform(44, 74) * S.WORLD_SCALE
        self.fire_t = random.uniform(0.8, 1.6)
        # Heralds are raiders, not turrets: they hover for a short while and
        # then retreat.  Without this they pile up and turn the screen into an
        # impassable bullet wall when the player focuses on meteors and rams.
        self.life = 9.0
        self.leaving = False
        # Movement speeds kept as attributes so the armored elite can slow
        # all of them by 20% without touching its firing cooldown.
        self.approach_rate = 1.8
        self.sway_speed = 15.0
        self.retreat_speed = 137.0
        self.burst_left = 0
        self.burst_t = 0.0
        self.burst_flash = 0.0

    def apply_armored(self) -> None:
        self.approach_rate *= 0.8
        self.sway_speed *= 0.8
        self.retreat_speed *= 0.8

    def _aimed_shot(self, ctx) -> bool:
        target = ctx.player.pos
        direction = target - self.pos
        if direction.length_squared() == 0:
            return False
        direction = direction.normalize()
        speed = 160 + 40 * ctx.difficulty
        ctx.enemy_bullet(self.pos.x, self.pos.y + 10, direction.x * speed, direction.y * speed)
        return True

    def _burst_shot(self, ctx) -> None:
        if self._aimed_shot(ctx):
            self.burst_flash = 0.12
            ctx.sfx("enemy_shoot")

    def update(self, dt, ctx):
        self.t += dt
        self.age += dt
        self.flash = max(0.0, self.flash - dt)
        self.burst_flash = max(0.0, self.burst_flash - dt)
        if not self.alive:
            self.burst_left = 0
            return
        if not self.leaving:
            self.pos.y += (self.hover_y - self.pos.y) * min(1.0, dt * self.approach_rate)
            self.pos.x += math.sin(self.t * 1.1) * self.sway_speed * dt
            self.life -= dt
            self.fire_t -= dt
            if self.elite == "burst":
                if self.life <= 0:
                    # Retreat cancels any queued burst shot before it fires.
                    self.leaving = True
                    self.burst_left = 0
                else:
                    if self.burst_left > 0:
                        self.burst_t -= dt
                        if self.burst_t <= 1e-9:
                            self.burst_left -= 1
                            self.burst_t = 0.14 if self.burst_left > 0 else 0.0
                            self._burst_shot(ctx)
                    if self.fire_t <= 0:
                        base = max(1.15, 1.9 - ctx.difficulty * 0.07)
                        self.fire_t = base * 1.35
                        self.shoot(ctx)
            else:
                if self.fire_t <= 0:
                    self.fire_t = max(1.15, 1.9 - ctx.difficulty * 0.07)
                    self.shoot(ctx)
                if self.life <= 0:
                    self.leaving = True
        else:
            self.burst_left = 0
            self.pos.y -= self.retreat_speed * dt
            if self.pos.y < -24:
                self.alive = False

    def shoot(self, ctx):
        if self.elite == "burst":
            self._burst_shot(ctx)
            self.burst_left = 1
            self.burst_t = 0.14
            return
        target = ctx.player.pos
        direction = (target - self.pos)
        if direction.length_squared() == 0:
            return
        direction = direction.normalize()
        speed = 160 + 40 * ctx.difficulty
        for offset in (-0.16, 0.0, 0.16) if ctx.difficulty >= 2 else (0.0,):
            a = math.atan2(direction.y, direction.x) + offset
            ctx.enemy_bullet(self.pos.x, self.pos.y + 10, math.cos(a) * speed, math.sin(a) * speed)
        ctx.sfx("enemy_shoot")

    def damage(self, amount: int, ctx) -> None:
        super().damage(amount, ctx)
        if not self.alive:
            self.burst_left = 0

    def draw(self, surf):
        art.draw_herald(surf, self.pos.x, self.pos.y, self.t, self.flash,
                        warn=self.fire_t < 0.34 and not self.leaving,
                        elite=self.elite, burst_pending=self.burst_left > 0,
                        burst_flash=self.burst_flash)


class Ram(Enemy):
    kind = "ram"
    score = 90
    radius = 7
    contact_damage = 24

    def __init__(self, x, y=-30.0, arena: bool = False):
        super().__init__(x, y)
        self.hp = self.max_hp = 2
        self.arena = bool(arena)
        self.state = "aim" if self.arena else "descend"
        self.timer = 0.65 if self.arena else 0.0
        self.target = pygame.Vector2(x, y)
        self.speed = 100.0
        self.dive_speed_mult = 1.0
        self.windup = 1.0 if self.arena else 0.0

    def apply_armored(self) -> None:
        self.speed *= 0.8
        self.dive_speed_mult *= 0.8

    def update(self, dt, ctx):
        self.t += dt
        self.age += dt
        self.flash = max(0.0, self.flash - dt)
        if self.arena or getattr(ctx, "arena_active", False):
            self.arena = True
            if self.state == "aim":
                self.timer -= dt
                self.windup = 1.0
                self.target.lerp(ctx.player.pos, min(1.0, dt * 2.2))
                if self.timer <= 0:
                    self.state = "dive"
                    d = self.target - self.pos
                    if d.length_squared() == 0:
                        d = ctx.player.pos - self.pos
                    if d.length_squared() == 0:
                        d = pygame.Vector2(0, 1)
                    self.vel = d.normalize() * 440.0 * self.dive_speed_mult
                    self.windup = 0.0
                    ctx.sfx("dash")
            else:
                self.pos += self.vel * dt
                ctx.fx.trail(self.pos.x - self.vel.x * 0.025,
                             self.pos.y - self.vel.y * 0.025,
                             S.RED_DIM, 1, 2, 0.25)
                if not A.ARENA_BOUNDS.inflate(30, 30).collidepoint(self.pos):
                    self.alive = False
            return
        if self.state == "descend":
            self.pos.y += self.speed * dt
            if self.pos.y > 160:
                self.state = "aim"
                self.timer = 0.55
                self.target = ctx.player.pos.copy()
                ctx.sfx("warning")
        elif self.state == "aim":
            self.timer -= dt
            self.windup = 1.0
            # track a little, then commit
            self.target.lerp(ctx.player.pos, min(1.0, dt * 2.0))
            if self.timer <= 0:
                self.state = "dive"
                d = self.target - self.pos
                if d.length_squared() == 0:
                    d = pygame.Vector2(0, 1)
                self.vel = d.normalize() * (500 + 50 * ctx.difficulty) * self.dive_speed_mult
                self.windup = 0.0
                ctx.sfx("dash")
        else:
            self.pos += self.vel * dt
            ctx.fx.trail(self.pos.x, self.pos.y - 10, S.RED_DIM, 1, 2, 0.25)
            if self.pos.y > S.HEIGHT + 20 or self.pos.x < -20 or self.pos.x > S.WIDTH + 20:
                self.alive = False

    def draw(self, surf):
        if self.windup > 0:
            # Aim line and contracting reticle telegraph the dive path.
            tx, ty = self.target
            dx, dy = tx - self.pos.x, ty - self.pos.y
            dist = max(1.0, math.hypot(dx, dy))
            ux, uy = dx / dist, dy / dist
            for i in range(0, int(min(dist, 420)), 18):
                if (i // 18) % 2 == 0:
                    pygame.draw.line(surf, S.RED, (self.pos.x + ux * i, self.pos.y + uy * i),
                                     (self.pos.x + ux * (i + 10), self.pos.y + uy * (i + 10)), 1)
            r = 11 + int((self.t * 20) % 4)
            pygame.draw.circle(surf, S.RED, (int(tx), int(ty)), r, 1)
            pygame.draw.line(surf, S.AMBER_HOT, (int(tx) - 4, int(ty)), (int(tx) + 4, int(ty)), 1)
            pygame.draw.line(surf, S.AMBER_HOT, (int(tx), int(ty) - 4), (int(tx), int(ty) + 4), 1)
        art.draw_ram(surf, self.pos.x, self.pos.y, self.t, self.windup, elite=self.elite)


class Fragment(Enemy):
    """Tiny inherited shard left by a splitter; no shooting, drops or splits."""

    kind = "fragment"
    score = 10
    radius = 5
    contact_damage = 10
    drop_table = ()
    shard_chance = 0.0

    def __init__(self, x, y=-30.0, drift=0.0):
        super().__init__(x, y)
        self.hp = self.max_hp = 1
        self.vel = pygame.Vector2(drift, 180.0)

    def update(self, dt, ctx):
        self.t += dt
        self.age += dt
        self.flash = max(0.0, self.flash - dt)
        self.pos += self.vel * dt
        if self.pos.y > S.HEIGHT + 20:
            self.alive = False

    def drop(self, ctx) -> None:
        return None

    def draw(self, surf):
        art.draw_fragment(surf, self.pos.x, self.pos.y, self.t, self.flash)


# ---------------------------------------------------------------------------
# Bosses (orbital arena)
# ---------------------------------------------------------------------------

def _dim_color(color, factor: float):
    return (
        int(max(0, min(255, color[0] * factor))),
        int(max(0, min(255, color[1] * factor))),
        int(max(0, min(255, color[2] * factor))),
    )


def _clamp_actor_pos(pos: pygame.Vector2, margin: float = 12.0,
                     bounds: pygame.Rect | None = None) -> None:
    b = A.ARENA_BOUNDS if bounds is None else bounds
    pos.x = max(b.left + margin, min(b.right - margin, pos.x))
    pos.y = max(b.top + margin, min(b.bottom - margin, pos.y))


def _shepherd_center_bounds() -> pygame.Rect:
    """Area where the Shepherd's orbit centre may sit (body stays in zone)."""
    b = A.SHEPHERD_BOUNDS
    margin_x = int(92.0 + 40.0)          # max orbit radius + body radius
    margin_y = int(92.0 * 0.78 + 40.0)
    return b.inflate(-2 * margin_x, -2 * margin_y)


def _ring_angles(count: int, offset: float, gaps: int = 2,
                 gap_width: float = 0.55) -> list[float]:
    """Angles evenly spread over the circle with opposite passable gaps."""
    count = max(1, int(count))
    if gaps <= 0:
        return [offset + math.tau * i / count for i in range(count)]
    usable = max(0.5, math.tau - gaps * gap_width)
    arc = usable / gaps
    counts = [count // gaps + (1 if g < count % gaps else 0) for g in range(gaps)]
    out = []
    for g in range(gaps):
        start = offset + g * (arc + gap_width) + gap_width * 0.5
        n = counts[g]
        for j in range(n):
            frac = (j + 0.5) / n if n else 0.0
            out.append(start + frac * arc)
    return out


def _fire_bullet(ctx, x: float, y: float, angle: float, speed: float,
                 damage: int = 8) -> None:
    if not hasattr(ctx, "enemy_bullet"):
        return
    ctx.enemy_bullet(x, y, math.cos(angle) * speed, math.sin(angle) * speed,
                     damage=damage)


def _spawn_add(ctx, kind: str, x: float, y: float):
    if getattr(ctx, "arena_active", False) and hasattr(ctx, "spawn_arena_add"):
        return ctx.spawn_arena_add(kind, x, y)
    try:
        return ctx.spawn_enemy(kind, x, y)
    except TypeError:
        return ctx.spawn_enemy(kind, x)


def _boss_phase_fallback(ctx, boss, kind: str, phase: int) -> None:
    """Graceful fallback for lightweight test contexts without PlayScene."""
    if hasattr(ctx, "bullets"):
        ctx.bullets[:] = [b for b in ctx.bullets if getattr(b, "friendly", False)]
    if hasattr(ctx, "hazards"):
        ctx.hazards.clear()
    fx = getattr(ctx, "fx", None)
    if fx is not None:
        fx.flash = max(getattr(fx, "flash", 0.0), 0.45)
        if hasattr(fx, "shake"):
            fx.shake.add(0.5)
        if hasattr(fx, "rings"):
            fx.rings.append(Ring(boss.pos.x, boss.pos.y, 92, 0.6, S.MAGENTA, 2))
    if hasattr(ctx, "sfx"):
        ctx.sfx("boss_phase")
    drop_kind = S.BOSS_PHASE_DROPS.get(kind, {}).get(phase)
    if drop_kind and hasattr(ctx, "drop_pickup"):
        ctx.drop_pickup(boss.pos.x, boss.pos.y, drop_kind)


class _ArenaBoss:
    kind = ""
    name = ""
    max_hp = 1
    score = 0
    radius = 24
    contact_damage = 20
    sparks = 0
    shards = 0
    bonus_score = 0
    shift_time = 0.7
    guard_time = 5.0
    boss_scale = 1.0
    visible = True
    targetable = True

    def _setup(self) -> None:
        self.pos = pygame.Vector2(A.ARENA_ANCHOR)
        self.hp = self.max_hp
        self.alive = True
        self.entering = True
        self.t = 0.0
        self.flash = 0.0
        self.phase = 1
        self.attack_t = 0.0
        self.pattern = 0
        self.warning = 2.0
        self.invuln_t = 0.0
        self.phase_shift_t = 0.0
        self.telegraph_t = 0.0
        self.telegraph_kind = None
        self.telegraph_data = None
        self.ray_glow_t = 0.0
        self.cancel_t = 0.0
        self.amp_scale = 1.0
        self.rate_scale = 1.0
        # Additional temporary invulnerability phases (70% / 35% HP, once per fight).
        self.guard_70_used = False
        self.guard_35_used = False
        self.guard_t = 0.0

    def phase_for(self, ratio: float) -> int:
        return 1

    def _cancel_channels(self) -> None:
        pass

    def _maybe_enter_phase(self, ctx) -> bool:
        if not self.alive or self.hp <= 0:
            return False
        new_phase = self.phase_for(self.hp / self.max_hp)
        if new_phase > self.phase:
            self.phase = new_phase
            self.invuln_t = max(self.invuln_t, self.shift_time)
            self.phase_shift_t = self.shift_time
            self.telegraph_t = 0.0
            self.telegraph_kind = None
            self.telegraph_data = None
            self.attack_t = max(0.25, self.attack_t)
            self._cancel_channels()
            if hasattr(ctx, "handle_boss_phase"):
                ctx.handle_boss_phase(self.kind, self.phase, self)
            else:
                _boss_phase_fallback(ctx, self, self.kind, self.phase)
            return True
        return False

    def _maybe_enter_guard(self, ctx=None) -> bool:
        if not self.alive or self.hp <= 0:
            return False
        ratio = self.hp / self.max_hp if self.max_hp > 0 else 0.0
        triggered = False
        for threshold, attr in ((0.70, "guard_70_used"), (0.35, "guard_35_used")):
            if getattr(self, attr) or ratio > threshold:
                continue
            setattr(self, attr, True)
            triggered = True
        if not triggered:
            return False
        self.invuln_t = max(self.invuln_t, self.guard_time)
        self.guard_t = max(self.guard_t, self.guard_time)
        if ctx is not None:
            fx = getattr(ctx, "fx", None)
            if fx is not None:
                if hasattr(fx, "rings"):
                    fx.rings.append(Ring(self.pos.x, self.pos.y, 74, 0.55,
                                         S.CYAN, 2))
                if hasattr(fx, "flash"):
                    fx.flash = max(getattr(fx, "flash", 0.0), 0.28)
            sfx = getattr(ctx, "sfx", None)
            if callable(sfx):
                # Invulnerability (70% / 35% HP guard) has its own crystal
                # shimmer, distinct from phase shifts and from core exposure.
                sfx("boss_guard", 0.55)
        return True

    def _tick_common(self, dt: float, ctx) -> bool:
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        self.ray_glow_t = max(0.0, self.ray_glow_t - dt)
        self.invuln_t = max(0.0, self.invuln_t - dt)
        self.guard_t = max(0.0, self.guard_t - dt)
        if self.phase_shift_t > 0.0:
            self.phase_shift_t = max(0.0, self.phase_shift_t - dt)
            return True
        return False

    def _grace_active(self, ctx) -> bool:
        if getattr(ctx, "boss_warn", 0.0) > 0.0:
            return True
        arena = getattr(ctx, "arena", None)
        if arena is not None and getattr(arena, "grace", 0.0) > 0.0:
            return True
        return False

    def _hit_blocked(self, hit_pos, ctx=None) -> bool:
        """Hook for subclasses with directional shields/vulnerable points."""
        return False

    # Cue used when a protective mechanism absorbs a hit; the Shepherd's
    # rotating aperture shield overrides it with a distinct ricochet.
    blocked_sfx = "hit"
    open_hit_sfx = "hit_boss"

    def _on_blocked_hit(self, ctx, hit_pos) -> None:
        """Readable feedback when a protective mechanism absorbs a hit."""
        fx = getattr(ctx, "fx", None)
        if hit_pos is not None:
            hx, hy = float(hit_pos[0]), float(hit_pos[1])
        else:
            hx, hy = self.pos.x, self.pos.y
        if fx is not None:
            if hasattr(fx, "spark"):
                fx.spark(hx, hy, S.CYAN, 4, 90, 0.18, 1)
                fx.spark(hx, hy, S.STEEL, 2, 60, 0.14, 1)
            if hasattr(fx, "rings"):
                fx.rings.append(Ring(hx, hy, 12, 0.16, S.CYAN, 1))
        sfx = getattr(ctx, "sfx", None)
        if callable(sfx):
            sfx(self.blocked_sfx, 0.45)

    def damage(self, amount: int, ctx, hit_pos=None) -> None:
        if not self.alive or self.entering:
            return
        if not getattr(self, "targetable", True):
            return
        if self.invuln_t > 0.0:
            # Invulnerable guard/phase window: dull blocked tick, never a
            # ricochet or an open-core hit.
            sfx = getattr(ctx, "sfx", None)
            if callable(sfx):
                sfx("invuln_ping", 0.32)
            return
        if hit_pos is not None and self._hit_blocked(hit_pos, ctx):
            self._on_blocked_hit(ctx, hit_pos)
            return
        self.hp -= amount
        self.flash = 0.07
        sfx = getattr(ctx, "sfx", None)
        if callable(sfx):
            # Shepherd: through the aperture is a separate cue from the
            # metallic ricochet of the closed shield arcs.
            cue = self.open_hit_sfx
            if self.kind == "shepherd" and getattr(self, "shield_active", False):
                cue = "hit_boss_open"
            sfx(cue, 0.34)
        if self.hp <= 0 and self.alive:
            self.hp = 0
            self.alive = False
            ctx.boss_defeated(self)
            return
        if self.alive and self.hp > 0:
            self._maybe_enter_guard(ctx)
            self._maybe_enter_phase(ctx)

    def _aim_at_player(self, ctx) -> float:
        target = ctx.player.pos
        return math.atan2(target.y - self.pos.y, target.x - self.pos.x)

    def _begin_telegraph(self, kind: str, duration: float, cooldown: float,
                         data=None) -> None:
        self.telegraph_kind = kind
        self.telegraph_t = duration
        self.telegraph_data = data
        self.attack_t = max(0.25, cooldown - duration)

    def _tick_telegraph(self, dt: float, ctx) -> bool:
        if self.telegraph_t <= 0.0:
            return False
        self.telegraph_t -= dt
        if self.telegraph_t <= 0.0:
            kind = self.telegraph_kind
            data = self.telegraph_data
            self.telegraph_t = 0.0
            self.telegraph_kind = None
            self.telegraph_data = None
            if kind:
                self._execute_attack(ctx, kind, data)
        return True

    def _execute_attack(self, ctx, kind: str, data=None) -> None:
        pass

    def attack(self, ctx) -> None:
        cycle = self._cycle()
        kind = cycle[self.pattern % len(cycle)]
        self.pattern += 1
        self._execute_attack(ctx, kind)

    def _cycle(self):
        return ()

    def draw(self, surf: pygame.Surface) -> None:
        if self.invuln_t > 0.0:
            AA.draw_telegraph_ring(surf, self.pos, self.radius + 12, S.MAGENTA,
                                   self.t, 2)
            art.blit_glow(surf, self.pos.x, self.pos.y, self.radius + 8,
                          S.MAGENTA, 55)
            if self.guard_t > 0.0:
                pulse = 0.5 + 0.5 * math.sin(self.t * 10.0)
                AA.draw_telegraph_ring(surf, self.pos,
                                       self.radius + 18 + int(pulse * 3),
                                       S.CYAN, self.t * 1.7, 2)
                art.blit_glow(surf, self.pos.x, self.pos.y, self.radius + 12,
                              S.CYAN, 64)


class Harvester(_ArenaBoss):
    kind = "harvester"
    name = "СБОРЩИК"
    phases = 2
    max_hp = 143
    score = 1600
    radius = 32
    contact_damage = 26
    sparks = 60
    shards = 3
    bonus_score = 300
    shift_time = 0.7

    def __init__(self):
        self._setup()
        self.warning = 1.2
        self.ring_offset = random.uniform(0.0, math.tau)
        # Long arena-crossing sweep: telegraphed lane, fast pass through a
        # large part of the arena, then a short exposed-core recovery.
        self.move_state = "idle"          # idle | sweep_warn | sweep | sweep_recover
        self.sweep_dir = pygame.Vector2(1.0, 0.0)
        self.sweep_start = pygame.Vector2(A.ARENA_ANCHOR)
        self.sweep_end = pygame.Vector2(A.ARENA_ANCHOR)
        self.sweep_warn_t = 0.0
        self.sweep_warn_duration = 1.05
        self.sweep_t = 0.0
        self.sweep_duration = 0.8
        self.sweep_recover_t = 0.0
        self.sweep_recover_duration = 0.62
        self.sweep_speed = 600.0
        self.sweep_offset = pygame.Vector2()
        self.sweep_count = 0

    def phase_for(self, ratio: float) -> int:
        return 2 if ratio <= 0.5 else 1

    def _cycle(self):
        if self.phase == 2:
            return ("seed_fan", "sweep", "aimed_fan", "summon", "ring",
                    "seed_fan", "ring", "aimed_fan")
        return ("seed_fan", "sweep", "aimed_fan", "summon", "ring",
                "seed_fan", "ring")

    def update(self, dt: float, ctx) -> None:
        if self.entering:
            self.t += dt
            self.flash = max(0.0, self.flash - dt)
            return
        if self._tick_common(dt, ctx):
            return
        if not self.alive:
            return
        if self._maybe_enter_phase(ctx):
            return
        self._maybe_enter_guard(ctx)
        self._move(dt, ctx)
        if self._grace_active(ctx):
            return
        if self.move_state != "idle":
            # Attack timers pause while the long sweep telegraph / pass /
            # exposed-core recovery plays out.
            return
        if self._tick_telegraph(dt, ctx):
            return
        if self.attack_t > 0.0:
            self.attack_t -= dt
        if self.attack_t <= 0.0:
            self._choose_attack(ctx)

    @property
    def weak_point_open(self) -> bool:
        return self.move_state == "sweep_recover"

    def _sweep_target(self, ctx) -> tuple[pygame.Vector2, pygame.Vector2, float]:
        """Pick a start/end pair spanning a large part of the arena.

        The lane aims through the player's current side where possible so the
        player has to read the telegraph and step off the predicted corridor,
        then clamps the endpoint to the inner arena bounds.
        """
        inner = A.ARENA_BOUNDS.inflate(-90, -90)
        start = pygame.Vector2(self.pos)
        start.x = max(inner.left, min(inner.right, start.x))
        start.y = max(inner.top, min(inner.bottom, start.y))
        to_player = ctx.player.pos - start
        if to_player.length_squared() < 90.0 ** 2:
            # Player is hugging the boss: sweep across the arena centre.
            to_player = pygame.Vector2(A.ARENA_ANCHOR) - start
        if to_player.length_squared() < 1.0:
            to_player = pygame.Vector2(1.0, 0.0)
        direction = to_player.normalize()
        # Try the direct lane first, then mirrored/perp lanes if it is short.
        candidates = [direction, pygame.Vector2(-direction.x, direction.y),
                      pygame.Vector2(direction.x, -direction.y),
                      pygame.Vector2(-direction.y, direction.x)]
        best = None
        for cand in candidates:
            if cand.length_squared() < 1e-6:
                continue
            cand = cand.normalize()
            tx = float("inf")
            if cand.x > 1e-6:
                tx = (inner.right - start.x) / cand.x
            elif cand.x < -1e-6:
                tx = (inner.left - start.x) / cand.x
            ty = float("inf")
            if cand.y > 1e-6:
                ty = (inner.bottom - start.y) / cand.y
            elif cand.y < -1e-6:
                ty = (inner.top - start.y) / cand.y
            travel = max(0.0, min(tx, ty))
            end = start + cand * travel
            if best is None or travel > best[2]:
                best = (cand, end, travel)
        if best is None:
            return start, start, 0.0
        cand, end, travel = best
        if travel < 360.0:
            # Fallback: go through the arena centre to guarantee a long move.
            cand = (pygame.Vector2(A.ARENA_ANCHOR) - start)
            if cand.length_squared() < 1.0:
                cand = pygame.Vector2(1.0, 0.0)
            cand = cand.normalize()
            end = start + cand * 520.0
            end.x = max(inner.left, min(inner.right, end.x))
            end.y = max(inner.top, min(inner.bottom, end.y))
            travel = (end - start).length()
        return start, end, travel

    def _start_sweep_warn(self, ctx) -> None:
        start, end, travel = self._sweep_target(ctx)
        if travel < 24.0:
            # Degenerate position: nudge horizontally.
            end = start + pygame.Vector2(420.0, 0.0)
            end.x = min(A.ARENA_BOUNDS.right - 90, end.x)
            travel = (end - start).length()
        self.sweep_start = start
        self.sweep_end = end
        self.sweep_dir = (end - start).normalize() if travel > 1e-6 else pygame.Vector2(1.0, 0.0)
        self.sweep_warn_duration = 0.90 if self.phase == 2 else 1.08
        self.sweep_warn_t = self.sweep_warn_duration
        self.sweep_speed = 690.0 if self.phase == 2 else 600.0
        self.sweep_duration = max(0.45, travel / self.sweep_speed)
        self.sweep_t = 0.0
        self.sweep_recover_duration = 0.55 if self.phase == 2 else 0.68
        self.move_state = "sweep_warn"
        self.telegraph_kind = None
        self.telegraph_t = 0.0
        # Hold position for the readable telegraph.
        self.pos.update(start)
        self.sweep_count += 1
        # Long rising tone for the whole telegraph (0.9-1.08 s), distinct
        # from short enemy warnings: it audibly builds up to the arena pass.
        ctx.sfx("harvester_sweep_charge", 0.62)

    def _move(self, dt: float, ctx) -> None:
        target_amp = 1.18 if self.phase == 2 else 1.0
        target_rate = 1.18 if self.phase == 2 else 1.0
        k = min(1.0, dt * 3.0)
        if self.move_state == "sweep_warn":
            self.pos.update(self.sweep_start)
            self.sweep_warn_t -= dt
            pulse = 0.5 + 0.5 * math.sin(self.t * 18.0)
            ctx.fx.trail(self.pos.x + random.uniform(-16, 16),
                         self.pos.y + random.uniform(-12, 12),
                         S.AMBER, 1, 2, 0.22)
            if self.sweep_warn_t <= 0.0:
                self.move_state = "sweep"
                self.sweep_t = 0.0
                ctx.sfx("harvester_sweep_pass", 0.55)
            return
        if self.move_state == "sweep":
            self.sweep_t += dt
            u = max(0.0, min(1.0, self.sweep_t / max(0.05, self.sweep_duration)))
            # Accelerate out of the telegraph and brake into the endpoint.
            ease = u * u * (3.0 - 2.0 * u)
            self.pos.x = self.sweep_start.x + (self.sweep_end.x - self.sweep_start.x) * ease
            self.pos.y = self.sweep_start.y + (self.sweep_end.y - self.sweep_start.y) * ease
            _clamp_actor_pos(self.pos, self.radius * 0.6)
            ctx.fx.trail(self.pos.x - self.sweep_dir.x * 18.0,
                         self.pos.y - self.sweep_dir.y * 18.0,
                         S.AMBER, 2, 4, 0.24)
            ctx.fx.trail(self.pos.x - self.sweep_dir.x * 28.0,
                         self.pos.y - self.sweep_dir.y * 28.0,
                         S.STEEL_DARK, 1, 3, 0.18)
            if u >= 1.0:
                self.move_state = "sweep_recover"
                self.sweep_recover_t = self.sweep_recover_duration
                ctx.fx.rings.append(Ring(self.pos.x, self.pos.y, 44, 0.35, S.AMBER, 2))
                ctx.fx.shake.add(0.12)
                # Exposed core after the pass: vulnerability cue.
                ctx.sfx("core_open", 0.55)
            return
        if self.move_state == "sweep_recover":
            self.pos.update(self.sweep_end)
            self.sweep_recover_t -= dt
            if self.sweep_recover_t <= 0.0:
                self.move_state = "idle"
                # Smoothly slide back onto the orbital path from the new spot.
                base = self._orbit_pos()
                self.sweep_offset.x = self.pos.x - base.x
                self.sweep_offset.y = self.pos.y - base.y
                self.attack_t = 0.35
            return
        # Idle orbital drift.
        self.amp_scale += (target_amp - self.amp_scale) * k
        self.rate_scale += (target_rate - self.rate_scale) * k
        if self.sweep_offset.length_squared() > 0.01:
            self.sweep_offset *= max(0.0, 1.0 - dt * 1.5)
            if self.sweep_offset.length_squared() < 0.04:
                self.sweep_offset.update(0.0, 0.0)
        base = self._orbit_pos()
        self.pos.x = base.x + self.sweep_offset.x
        self.pos.y = base.y + self.sweep_offset.y
        _clamp_actor_pos(self.pos, self.radius * 0.6)
        self.sweep_offset.x = self.pos.x - base.x
        self.sweep_offset.y = self.pos.y - base.y

    def _orbit_pos(self) -> pygame.Vector2:
        anchor = A.ARENA_ANCHOR
        return pygame.Vector2(
            anchor[0] + math.sin(self.t * 0.55 * self.rate_scale) * 120.0 * self.amp_scale,
            anchor[1] + math.sin(self.t * 0.9 * self.rate_scale) * 38.0 * self.amp_scale,
        )

    def _choose_attack(self, ctx) -> None:
        cycle = self._cycle()
        kind = cycle[self.pattern % len(cycle)]
        self.pattern += 1
        cooldown = 1.65 if self.phase == 2 else 2.2
        if kind == "sweep":
            self._start_sweep_warn(ctx)
            return
        duration = {
            "seed_fan": 0.5, "aimed_fan": 0.4,
            "ring": 0.5, "summon": 0.45,
        }[kind]
        if kind in ("seed_fan", "ring"):
            ctx.sfx("warning")
        self._begin_telegraph(kind, duration, cooldown, data=self._aim_at_player(ctx))

    def _execute_attack(self, ctx, kind: str, data=None) -> None:
        if kind == "sweep":
            self._start_sweep_warn(ctx)
            return
        base = data if data is not None else self._aim_at_player(ctx)
        if kind == "seed_fan":
            count = 5 if self.phase == 2 else 4
            spread = 0.4
            angles = [
                base + spread * (2.0 * i / (count - 1) - 1.0)
                for i in range(count)
            ]
            for a in angles:
                px = self.pos.x + math.cos(a) * (self.radius * 0.55)
                py = self.pos.y + math.sin(a) * (self.radius * 0.55)
                speed = random.uniform(150.0, 185.0)
                spawned = None
                if hasattr(ctx, "spawn_arena_rock"):
                    spawned = ctx.spawn_arena_rock(
                        px, py, math.cos(a) * speed, math.sin(a) * speed,
                        size="small",
                    )
                if spawned is None:
                    _fire_bullet(ctx, px, py, a, 174.0, damage=9)
            ctx.sfx("enemy_shoot")
        elif kind == "aimed_fan":
            count = 7 if self.phase == 2 else 5
            spread = 0.46 if self.phase == 2 else 0.34
            for i in range(count):
                a = base + spread * (2.0 * i / (count - 1) - 1.0)
                _fire_bullet(ctx, self.pos.x, self.pos.y, a,
                             random.uniform(205.0, 225.0), damage=10)
            ctx.sfx("enemy_shoot")
        elif kind == "ring":
            count = 12 if self.phase == 2 else 10
            for a in _ring_angles(count, self.ring_offset, gaps=2, gap_width=0.55):
                _fire_bullet(ctx, self.pos.x, self.pos.y, a,
                             random.uniform(150.0, 175.0), damage=8)
            self.ring_offset += 0.41
            ctx.sfx("enemy_shoot")
        elif kind == "summon":
            perp = pygame.Vector2(-math.sin(base), math.cos(base))
            adds = ["seeker"] * 4 + (["ram"] * 2 if self.phase == 2 else [])
            for i, add_kind in enumerate(adds):
                side = -1.0 if i % 2 == 0 else 1.0
                layer = i // 2
                dist = 74.0 + layer * 36.0
                px = self.pos.x + perp.x * side * dist
                py = self.pos.y + perp.y * side * dist
                _spawn_add(ctx, add_kind, px, py)
            ctx.sfx("warning")

    def damage(self, amount: int, ctx, hit_pos=None) -> None:
        # Exposed core window after a long sweep: hits deal +1 bonus damage.
        if self.weak_point_open and amount > 0:
            amount += 1
        super().damage(amount, ctx, hit_pos=hit_pos)

    def draw(self, surf: pygame.Surface) -> None:
        super().draw(surf)
        t = self.t
        # Readable long-sweep telegraph: dashed corridor edges, direction
        # chevrons and a destination reticle, all in warm amber/red.
        if self.move_state == "sweep_warn":
            start, end = self.sweep_start, self.sweep_end
            dx, dy = end.x - start.x, end.y - start.y
            dist = max(1.0, math.hypot(dx, dy))
            ux, uy = dx / dist, dy / dist
            nx, ny = -uy, ux
            col = S.AMBER if self.phase == 1 else S.RED
            for side in (-1.0, 1.0):
                ox, oy = nx * self.radius * 0.92 * side, ny * self.radius * 0.92 * side
                for i in range(0, int(dist), 22):
                    a = i + 4
                    b = min(dist, i + 15)
                    if b <= a:
                        continue
                    pygame.draw.line(
                        surf, col,
                        (int(start.x + ox + ux * a), int(start.y + oy + uy * a)),
                        (int(start.x + ox + ux * b), int(start.y + oy + uy * b)),
                        1,
                    )
            blink = int(t * 12) % 2 == 0
            AA.draw_telegraph_line(surf, start, end, col, t, 2 if blink else 1)
            # Destination reticle showing where the sweep will end.
            r = 22 + int((t * 16) % 6)
            AA.draw_telegraph_ring(surf, end, r, col, t * 1.3, 2)
            pygame.draw.line(surf, col, (int(end.x) - 10, int(end.y)),
                             (int(end.x) + 10, int(end.y)), 2)
            pygame.draw.line(surf, col, (int(end.x), int(end.y) - 10),
                             (int(end.x), int(end.y) + 10), 2)
            charged = 1.0 - max(0.0, self.sweep_warn_t) / max(0.05, self.sweep_warn_duration)
            art.blit_glow(surf, self.pos.x, self.pos.y, self.radius + 10, col,
                          int(40 + 60 * charged))
        elif self.move_state == "sweep":
            art.blit_glow(surf, self.pos.x, self.pos.y, self.radius + 8, S.AMBER, 60)
            pygame.draw.line(surf, S.AMBER_DIM,
                             (int(self.sweep_start.x), int(self.sweep_start.y)),
                             (int(self.sweep_end.x), int(self.sweep_end.y)), 1)
        elif self.move_state == "sweep_recover":
            # Exposed glowing core signals the vulnerable window.
            art.blit_glow(surf, self.pos.x, self.pos.y, self.radius + 14, S.CYAN, 60)
            AA.draw_telegraph_ring(surf, self.pos, self.radius + 10, S.CYAN, t * 2.2, 1)
        art.draw_harvester(surf, self.pos.x, self.pos.y, self.t,
                           self.hp / self.max_hp, self.flash, scale=1.3,
                           phase=self.phase)
        if self.telegraph_kind == "ring":
            AA.draw_telegraph_ring(surf, self.pos, self.radius + 22,
                                   S.MAGENTA, t, 2)
        elif self.telegraph_kind == "seed_fan":
            base = self.telegraph_data if self.telegraph_data is not None else -math.pi / 2
            for off in (-0.4, 0.4):
                a = base + off
                end = (self.pos.x + math.cos(a) * 74,
                       self.pos.y + math.sin(a) * 74)
                AA.draw_telegraph_line(surf, self.pos, end, S.AMBER, t, 1)
            art.blit_glow(surf, self.pos.x, self.pos.y, 22, S.AMBER, 52)
        elif self.telegraph_kind == "aimed_fan":
            art.blit_glow(surf, self.pos.x, self.pos.y, 26, S.RED, 62)
        elif self.telegraph_kind == "summon":
            AA.draw_telegraph_ring(surf, self.pos, self.radius + 16,
                                   S.AMBER, t, 1)


class Shepherd(_ArenaBoss):
    kind = "shepherd"
    name = "ПАСТЫРЬ"
    phases = 3
    max_hp = 403
    score = 5000
    radius = 36
    contact_damage = 30
    sparks = 100
    shards = 3
    bonus_score = 300
    shift_time = 0.8
    blocked_sfx = "shield_ricochet"

    def __init__(self):
        self._setup()
        self.warning = 2.0
        self.ring_offset = random.uniform(0.0, math.tau)
        self.orbit_angle = random.uniform(0.0, math.tau)
        self.orbit_center = pygame.Vector2(A.ARENA_ANCHOR)
        self.spiral_t = 0.0
        self.spiral_spawn_t = 0.0
        self.spiral_angle = 0.0
        self.spiral_interval = 0.11
        self.spiral_rate = 1.4
        self.spiral_duration = 1.5
        # Rotating shield with a clear aperture: only hits arriving through
        # the glowing opening damage the boss; other angles are deflected.
        # Start with the aperture pointing left (deterministic), then rotate.
        self.shield_angle = math.pi
        self.shield_gap_half = 0.78
        self.shield_radius = self.radius + 17.0
        self.shield_flash_t = 0.0
        self.shield_flash_angle = 0.0
        # Sharp teleport to another part of the arena (no zigzag movement).
        self.teleport_state = "idle"      # idle | charge | gone
        self.teleport_t = 0.0
        self.teleport_charge = 0.30
        self.teleport_gone = 0.16
        self.teleport_count = 0

    def phase_for(self, ratio: float) -> int:
        if ratio > 0.66:
            return 1
        if ratio > 0.33:
            return 2
        return 3

    @property
    def visible(self) -> bool:
        return bool(self.alive) and self.teleport_state != "gone"

    @property
    def targetable(self) -> bool:
        return (
            bool(self.alive)
            and not self.entering
            and self.teleport_state != "gone"
        )

    @property
    def shield_active(self) -> bool:
        """Rotating aperture shield exists only in phases 2 and 3."""
        return self.visible and not self.entering and int(self.phase) >= 2

    def _cycle(self):
        if self.phase == 1:
            return ("aimed_fan", "teleport", "ring", "summon")
        if self.phase == 2:
            return ("aimed_fan", "ring", "teleport", "ray_lance",
                    "spiral", "summon")
        return ("aimed_fan", "ray_lance", "teleport", "ring", "spiral",
                "summon", "ray_lance", "aimed_fan", "ring", "teleport")

    def _cancel_channels(self) -> None:
        self.spiral_t = 0.0
        self.spiral_spawn_t = 0.0
        self.telegraph_t = 0.0
        self.telegraph_kind = None
        self.ray_glow_t = 0.0

    def update(self, dt: float, ctx) -> None:
        if self.entering:
            self.t += dt
            self.flash = max(0.0, self.flash - dt)
            return
        if self._tick_common(dt, ctx):
            return
        if not self.alive:
            return
        if self._maybe_enter_phase(ctx):
            return
        self._maybe_enter_guard(ctx)
        self._tick_shield(dt)
        self._move(dt, ctx)
        if self._update_teleport(dt, ctx):
            return
        if self._grace_active(ctx):
            return
        if self.spiral_t > 0.0:
            self._update_spiral(dt, ctx)
            return
        if self._tick_telegraph(dt, ctx):
            return
        if self.attack_t > 0.0:
            self.attack_t -= dt
        if self.attack_t <= 0.0:
            self._choose_attack(ctx)

    def _tick_shield(self, dt: float) -> None:
        if self.phase < 2:
            self.shield_flash_t = 0.0
            return
        speed = {2: 1.55, 3: 1.85}[self.phase]
        self.shield_angle = (self.shield_angle + speed * dt) % math.tau
        self.shield_flash_t = max(0.0, self.shield_flash_t - dt)

    def _move(self, dt: float, ctx) -> None:
        if self.teleport_state != "idle":
            return
        speed = {1: 0.42, 2: 0.46, 3: 0.52}[self.phase]
        self.orbit_angle += speed * dt
        center = self.orbit_center
        radius = 85.0 + 7.0 * math.sin(self.t * 0.6)
        self.pos.x = center.x + math.cos(self.orbit_angle) * radius
        self.pos.y = center.y + math.sin(self.orbit_angle) * radius * 0.78
        _clamp_actor_pos(self.pos, self.radius * 0.6, A.SHEPHERD_BOUNDS)

    # -- teleport --------------------------------------------------------
    def _start_teleport(self, ctx) -> None:
        if self.teleport_state != "idle":
            return
        self.teleport_state = "charge"
        self.teleport_t = self.teleport_charge
        self.telegraph_kind = None
        self.telegraph_t = 0.0
        self.spiral_t = 0.0
        # Teleport beat 1/3: compression (0.30 s shrink).
        ctx.sfx("shepherd_tp_compress", 0.58)

    def _pick_teleport_spot(self, ctx) -> tuple[pygame.Vector2, float]:
        """Choose an orbit centre far from the player inside the boss zone.

        Candidate centres are spread across the Shepherd's own bounded area
        (never the arena corners) and extreme zone corners are skipped so the
        boss never parks in a spot that is awkward to hit.
        """
        player = ctx.player.pos
        zone = _shepherd_center_bounds()
        cx0, cy0 = zone.center
        hw, hh = zone.width * 0.5, zone.height * 0.5
        centers: list[tuple[float, float]] = [(float(A.ARENA_ANCHOR[0]),
                                               float(A.ARENA_ANCHOR[1]))]
        for u in (-0.82, -0.41, 0.0, 0.41, 0.82):
            for v in (-0.78, 0.0, 0.78):
                # Skip the four extreme corners of the zone.
                if abs(u) > 0.6 and abs(v) > 0.5:
                    continue
                centers.append((cx0 + u * hw, cy0 + v * hh))
        for v in (-0.5, 0.5):
            centers.append((cx0, cy0 + v * hh))
        best_center = pygame.Vector2(self.orbit_center)
        best_angle = self.orbit_angle
        best_score = -1e9
        body_zone = A.SHEPHERD_BOUNDS.inflate(-self.radius - 8, -self.radius - 8)
        for ci, (cx, cy) in enumerate(centers):
            center = pygame.Vector2(cx, cy)
            # Try a few orbit phases so the appearing body stays inside the
            # boss zone and away from the player.
            for ai, angle in enumerate((self.orbit_angle,
                                        self.orbit_angle + math.pi * 0.5,
                                        self.orbit_angle + math.pi,
                                        self.orbit_angle - math.pi * 0.5)):
                radius = 85.0
                px = cx + math.cos(angle) * radius
                py = cy + math.sin(angle) * radius * 0.78
                if not body_zone.collidepoint(px, py):
                    continue
                pos = pygame.Vector2(px, py)
                dist_player = (pos - player).length()
                dist_old = (pos - pygame.Vector2(self.pos)).length()
                score = min(dist_player, 430.0) + 0.35 * min(dist_old, 420.0)
                if dist_player < 190.0:
                    score -= 260.0
                if dist_old < 140.0:
                    score -= 200.0
                # Deterministic tiny tie-breaker per candidate.
                score += ((ci * 7 + ai * 3) % 5) * 2.0
                if score > best_score:
                    best_score = score
                    best_center = center
                    best_angle = angle
        _clamp_actor_pos(best_center, 1.0, zone)
        return best_center, best_angle

    def _update_teleport(self, dt: float, ctx) -> bool:
        if self.teleport_state == "idle":
            return False
        self.teleport_t -= dt
        if self.teleport_state == "charge":
            if self.teleport_t <= 0.0:
                old = pygame.Vector2(self.pos)
                ctx.fx.rings.append(Ring(old.x, old.y, 36, 0.24, S.MAGENTA, 2))
                ctx.fx.rings.append(Ring(old.x, old.y, 18, 0.18, S.WHITE, 1))
                ctx.fx.spark(old.x, old.y, S.MAGENTA, 14, 130, 0.26, 1)
                center, angle = self._pick_teleport_spot(ctx)
                self.orbit_center = center
                self.orbit_angle = angle
                radius = 85.0 + 7.0 * math.sin(self.t * 0.6)
                self.pos.x = center.x + math.cos(angle) * radius
                self.pos.y = center.y + math.sin(angle) * radius * 0.78
                _clamp_actor_pos(self.pos, self.radius * 0.6, A.SHEPHERD_BOUNDS)
                self.teleport_state = "gone"
                self.teleport_t = self.teleport_gone
                # Teleport beat 2/3: disappearance snip (0.16 s absence).
                ctx.sfx("shepherd_tp_vanish", 0.58)
            return True
        # "gone" — brief absence, then visible burst at the new location.
        if self.teleport_t <= 0.0:
            self.teleport_state = "idle"
            self.teleport_count += 1
            ctx.fx.rings.append(Ring(self.pos.x, self.pos.y, 74, 0.42, S.MAGENTA, 2))
            ctx.fx.rings.append(Ring(self.pos.x, self.pos.y, 38, 0.30, S.CYAN, 1))
            ctx.fx.spark(self.pos.x, self.pos.y, S.MAGENTA, 10, 120, 0.3, 1)
            ctx.fx.spark(self.pos.x, self.pos.y, S.CYAN, 6, 90, 0.22, 1)
            ctx.fx.impact(self.pos.x, self.pos.y, S.MAGENTA, 0.7, 0.04)
            self.attack_t = max(self.attack_t, 0.45)
            # Teleport beat 3/3: return pop at the new position.
            ctx.sfx("shepherd_tp_return", 0.58)
        return True

    def _hit_blocked(self, hit_pos, ctx=None) -> bool:
        if not self.shield_active or hit_pos is None:
            return False
        dx = float(hit_pos[0]) - self.pos.x
        dy = float(hit_pos[1]) - self.pos.y
        if dx * dx + dy * dy < 1e-6:
            return False
        ang = math.atan2(dy, dx)
        diff = abs((ang - self.shield_angle + math.pi) % math.tau - math.pi)
        if diff <= self.shield_gap_half:
            return False
        self.shield_flash_t = 0.22
        self.shield_flash_angle = ang
        return True

    def damage(self, amount: int, ctx, hit_pos=None) -> None:
        super().damage(amount, ctx, hit_pos=hit_pos)

    def _choose_attack(self, ctx) -> None:
        cycle = self._cycle()
        kind = cycle[self.pattern % len(cycle)]
        self.pattern += 1
        cooldown = {1: 2.1, 2: 1.7, 3: 1.3}[self.phase]
        if kind == "teleport":
            self._start_teleport(ctx)
            self.attack_t = cooldown + self.teleport_charge + self.teleport_gone
            return
        if kind == "ray_lance":
            self._execute_attack(ctx, "ray_lance")
            self.attack_t = cooldown
            return
        duration = {
            "aimed_fan": 0.45, "ring": 0.5,
            "summon": 0.45, "spiral": 0.5,
        }[kind]
        if kind == "ring":
            ctx.sfx("warning")
        self._begin_telegraph(kind, duration, cooldown)

    def _execute_attack(self, ctx, kind: str, data=None) -> None:
        if kind == "teleport":
            self._start_teleport(ctx)
            return
        base = self._aim_at_player(ctx)
        if kind == "aimed_fan":
            for off in (-0.2, 0.0, 0.2):
                _fire_bullet(ctx, self.pos.x, self.pos.y, base + off, 217.0,
                             damage=10)
            if self.phase >= 2:
                perp = pygame.Vector2(-math.sin(base), math.cos(base))
                for side, off in ((-1.0, -0.35), (1.0, 0.35)):
                    ox = self.pos.x + perp.x * side * 34.0
                    oy = self.pos.y + perp.y * side * 34.0
                    _fire_bullet(ctx, ox, oy, base + off, 183.0, damage=10)
            ctx.sfx("enemy_shoot")
        elif kind == "ring":
            count = {1: 10, 2: 12, 3: 14}[self.phase]
            for a in _ring_angles(count, self.ring_offset, gaps=2, gap_width=0.55):
                _fire_bullet(ctx, self.pos.x, self.pos.y, a, 155.0, damage=8)
            self.ring_offset += 0.37
            ctx.sfx("enemy_shoot")
        elif kind == "summon":
            perp = pygame.Vector2(-math.sin(base), math.cos(base))
            for side, dist in ((-1.0, 78.0), (1.0, 78.0),
                               (-1.0, 116.0), (1.0, 116.0)):
                _spawn_add(ctx, "seeker",
                           self.pos.x + perp.x * side * dist,
                           self.pos.y + perp.y * side * dist)
            if self.phase == 3:
                for side in (-1.0, 1.0):
                    _spawn_add(ctx, "ram",
                               self.pos.x - perp.x * side * 96.0,
                               self.pos.y - perp.y * side * 96.0)
            ctx.sfx("warning")
        elif kind == "ray_lance":
            offsets = (0.0,) if self.phase == 2 else (0.0, 0.30)
            col = S.MAGENTA if self.phase == 2 else S.RED
            for off in offsets:
                if hasattr(ctx, "spawn_ray"):
                    ctx.spawn_ray(
                        self.pos.x, self.pos.y, base + off,
                        length=900.0, width=19.2, warn=0.9, active=0.3,
                        damage=14, color=col, tracking=True,
                    )
            self.ray_glow_t = 0.9
            # Ray charge rises for the 0.9 s warning; the beam itself fires
            # with its own cue when RayHazard crosses from warn to active.
            ctx.sfx("shepherd_ray_charge", 0.62)
        elif kind == "spiral":
            self.spiral_t = 1.55 if self.phase == 3 else 1.45
            self.spiral_spawn_t = 0.0
            self.spiral_angle = base
            self.spiral_interval = 0.095 if self.phase == 3 else 0.115
            self.spiral_rate = 1.55 if self.phase == 3 else 1.35
            self.spiral_duration = self.spiral_t
            ctx.sfx("enemy_shoot")

    def _update_spiral(self, dt: float, ctx) -> None:
        self.spiral_t -= dt
        self.spiral_angle += self.spiral_rate * dt
        self.spiral_spawn_t -= dt
        while self.spiral_spawn_t <= 0.0 and self.spiral_t > 0.0:
            self.spiral_spawn_t += self.spiral_interval
            for off in (0.0, math.pi):
                _fire_bullet(ctx, self.pos.x, self.pos.y,
                             self.spiral_angle + off, 155.0, damage=8)
        if self.spiral_t <= 0.0:
            self.spiral_t = 0.0

    def _draw_shield_arcs(self, surf: pygame.Surface) -> None:
        """Rotating protective ring with a bright open aperture."""
        cx, cy = self.pos.x, self.pos.y
        r = self.shield_radius
        gap = self.shield_gap_half
        # Covered arc runs from one lip of the opening all the way around to
        # the other, leaving the aperture centred on ``shield_angle``.
        start = self.shield_angle + gap
        span = math.tau - gap * 2.0
        if span <= 0.0:
            return
        segments = 34
        prev = None
        base_cols = (S.CYAN, S.STEEL, S.AMBER) if self.phase < 3 else (S.MAGENTA, S.AMBER, S.CYAN)
        for i in range(segments + 1):
            a = start + span * i / segments
            x = cx + math.cos(a) * r
            y = cy + math.sin(a) * r
            pt = (int(round(x)), int(round(y)))
            if prev is not None:
                col = base_cols[(i // 6) % len(base_cols)]
                if self.phase >= 2 and i % 8 == 0:
                    col = S.WHITE
                pygame.draw.line(surf, col, prev, pt, 3)
                pygame.draw.line(surf, S.INK, (prev[0], prev[1] - 1), (pt[0], pt[1] - 1), 1)
            prev = pt
        # Thin inner track and glowing aperture lips.
        r_in = r - 4.0
        for i in range(0, segments, 2):
            a0 = start + span * i / segments
            a1 = start + span * (i + 1) / segments
            pygame.draw.line(
                surf, S.CYAN_DARK if self.phase < 3 else S.MAGENTA_DIM,
                (int(cx + math.cos(a0) * r_in), int(cy + math.sin(a0) * r_in)),
                (int(cx + math.cos(a1) * r_in), int(cy + math.sin(a1) * r_in)), 1,
            )
        for edge in (self.shield_angle - gap, self.shield_angle + gap):
            ex = cx + math.cos(edge) * r
            ey = cy + math.sin(edge) * r
            art.blit_glow(surf, ex, ey, 12, S.AMBER_HOT, 74)
            pygame.draw.circle(surf, S.WHITE, (int(ex), int(ey)), 2)
        # Bright marker on the open side tells the player where to shoot.
        pulse = 0.5 + 0.5 * math.sin(self.t * 8.0)
        ox = cx + math.cos(self.shield_angle) * (r + 7.0)
        oy = cy + math.sin(self.shield_angle) * (r + 7.0)
        art.blit_glow(surf, ox, oy, 10, S.AMBER, int(48 + 30 * pulse))
        if self.shield_flash_t > 0.0:
            a = self.shield_flash_angle
            fx0 = cx + math.cos(a) * r
            fy0 = cy + math.sin(a) * r
            glow_r = 14 + int(10 * (self.shield_flash_t / 0.22))
            art.blit_glow(surf, fx0, fy0, glow_r, S.CYAN, 90)
            pygame.draw.circle(surf, S.WHITE, (int(fx0), int(fy0)), 3, 1)

    def draw(self, surf: pygame.Surface) -> None:
        if not self.visible:
            return
        super().draw(surf)
        art.draw_shepherd(surf, self.pos.x, self.pos.y, self.t,
                          self.phase, self.flash, scale=0.82)
        if self.shield_active:
            self._draw_shield_arcs(surf)
        t = self.t
        if self.teleport_state == "charge":
            denom = max(0.05, self.teleport_charge)
            frac = max(0.0, min(1.0, self.teleport_t / denom))
            r = int(12 + 54 * frac)
            AA.draw_telegraph_ring(surf, self.pos, r, S.MAGENTA, t * 2.2, 2)
            AA.draw_telegraph_ring(surf, self.pos, max(8, r - 12), S.WHITE, -t * 2.2, 1)
            art.blit_glow(surf, self.pos.x, self.pos.y, 44, S.MAGENTA,
                          int(48 + 70 * (1.0 - frac)))
        if self.telegraph_kind == "ring":
            AA.draw_telegraph_ring(surf, self.pos, self.radius + 26,
                                   S.MAGENTA, t, 2)
        elif self.telegraph_kind in ("aimed_fan", "spiral"):
            art.blit_glow(surf, self.pos.x, self.pos.y, 34,
                          S.AMBER if self.phase >= 2 else S.MAGENTA, 64)
        elif self.telegraph_kind == "summon":
            AA.draw_telegraph_ring(surf, self.pos, self.radius + 18,
                                   S.AMBER, t, 1)
        if self.ray_glow_t > 0.0:
            art.blit_glow(surf, self.pos.x, self.pos.y, 30, S.RED, 70)
        if self.spiral_t > 0.0:
            art.blit_glow(surf, self.pos.x, self.pos.y, 30, S.MAGENTA, 48)


class Herder(_ArenaBoss):
    kind = "herder"
    name = "ЗАГОНЩИК"
    phases = 2
    max_hp = 104
    score = 900
    radius = 24
    contact_damage = 20
    sparks = 40
    shards = 1
    bonus_score = 150
    shift_time = 0.7

    def __init__(self):
        self._setup()
        self.warning = 1.9
        self.ring_offset = random.uniform(0.0, math.tau)
        self.dash_state = "idle"
        self.dash_dir = pygame.Vector2(-1.0, 0.0)
        self.dash_offset = pygame.Vector2()
        self.dash_warn_t = 0.0
        self.dash_range = 380.0
        self.dash_left = 0.0
        self.dash_recover_t = 0.0
        self.dash_speed = 445.0
        self.dash_followup_done = True
        self.summon_cd = 0.0
        self._phase_summon_pending = False
        # Short sharp lunge (additional movement type) alongside the classic
        # long dash_charge.  ``dash_mode`` distinguishes the two while both
        # share the same readable wind-up / move / recovery state machine.
        self.dash_mode = "dash"
        self.dash_total_warn = 0.75
        self.lunge_range = 132.0
        self.lunge_speed = 640.0
        self.lunge_warn = 0.48
        self.lunge_recover = 0.58
        self.last_lunge_dir = pygame.Vector2(-1.0, 0.0)

    def phase_for(self, ratio: float) -> int:
        return 2 if ratio <= 0.5 else 1

    def _cycle(self):
        if self.phase == 2:
            return ("fan", "dash_charge", "ring", "lunge", "summon",
                    "fan", "lunge", "ring")
        return ("fan", "lunge", "dash_charge", "ring", "fan", "lunge", "ring")

    def _cancel_channels(self) -> None:
        if self.dash_state in ("warn", "dash"):
            self.dash_state = "recover"
            self.dash_recover_t = 0.4
        self.telegraph_t = 0.0
        self.telegraph_kind = None
        self.telegraph_data = None

    def update(self, dt: float, ctx) -> None:
        if self.entering:
            self.t += dt
            self.flash = max(0.0, self.flash - dt)
            return
        if self._tick_common(dt, ctx):
            return
        if not self.alive:
            return
        if self._maybe_enter_phase(ctx):
            self._phase_summon_pending = self.phase == 2
            self.summon_cd = 0.0
            return
        self._maybe_enter_guard(ctx)
        self._update_movement(dt, ctx)
        if self.summon_cd > 0.0:
            self.summon_cd = max(0.0, self.summon_cd - dt)
        if self._grace_active(ctx):
            return
        if self._phase_summon_pending:
            self._phase_summon_pending = False
            self._do_summon(ctx)
            return
        if self.dash_state == "warn":
            self.dash_warn_t -= dt
            if self.dash_warn_t <= 0.0:
                self.dash_state = "dash"
                self.dash_left = self.dash_range
                if self.dash_mode == "lunge":
                    self.dash_speed = self.lunge_speed * (1.08 if self.phase == 2 else 1.0)
                else:
                    self.dash_speed = 450.0 if self.phase == 2 else 435.0
                ctx.sfx("dash")
            return
        if self.dash_state == "dash":
            return
        if self.dash_state == "recover":
            self.dash_recover_t -= dt
            if self.dash_recover_t <= 0.0:
                was_lunge = self.dash_mode == "lunge"
                self.dash_state = "idle"
                self.dash_mode = "dash"
                if self.phase == 2 and not self.dash_followup_done and not was_lunge:
                    self.dash_followup_done = True
                    self._start_dash_warn(ctx, 0.60)
                    ctx.sfx("herder_dash_warn", 0.58)
            return
        if self._tick_telegraph(dt, ctx):
            return
        if self.attack_t > 0.0:
            self.attack_t -= dt
        if self.attack_t <= 0.0:
            self._choose_attack(ctx)

    def _update_movement(self, dt: float, ctx) -> None:
        mult = 1.18 if self.phase == 2 else 1.0
        anchor = A.ARENA_ANCHOR
        base_x = anchor[0] + math.sin(self.t * 0.7 * mult) * 130.0
        base_y = anchor[1] + math.sin(self.t * 1.1 * mult) * 55.0

        if self.dash_state == "dash":
            step = min(self.dash_left, self.dash_speed * dt)
            self.dash_offset += self.dash_dir * step
            self.dash_left -= step
            ctx.fx.trail(self.pos.x - self.dash_dir.x * 14,
                         self.pos.y - self.dash_dir.y * 14,
                         S.RED_DIM, 2, 3, 0.24)
            if self.dash_left <= 1e-6:
                self.dash_state = "recover"
                if self.dash_mode == "lunge":
                    self.dash_recover_t = self.lunge_recover
                else:
                    self.dash_recover_t = 0.72 if self.phase == 2 else 0.95
                # Small landing burst sells the abrupt stop.
                ctx.fx.rings.append(Ring(self.pos.x, self.pos.y, 20, 0.24,
                                         S.AMBER if self.dash_mode == "lunge" else S.RED, 1))
                # Recovery exposes the core: its own vulnerability cue.
                ctx.sfx("core_open", 0.55)
        elif self.dash_state in ("idle", "recover", "warn"):
            # Smoothly rejoin the orbit after a dash (no teleportation).
            if self.dash_offset.length_squared() > 0.01 and self.dash_state != "warn":
                self.dash_offset *= max(0.0, 1.0 - dt * 2.8)
                if self.dash_offset.length_squared() < 0.04:
                    self.dash_offset.update(0.0, 0.0)
        self.pos.x = base_x + self.dash_offset.x
        self.pos.y = base_y + self.dash_offset.y
        _clamp_actor_pos(self.pos, self.radius + 2.0)
        # Keep the offset from storing out-of-bounds movement.
        self.dash_offset.x = self.pos.x - base_x
        self.dash_offset.y = self.pos.y - base_y

    def _start_dash_warn(self, ctx, duration: float, *, mode: str = "dash") -> None:
        base = self._aim_at_player(ctx)
        # Slight lead prediction, capped so a full dash can be dodged.
        target = ctx.player.pos + ctx.player.vel * 0.18
        lead = math.atan2(target.y - self.pos.y, target.x - self.pos.x)
        diff = (lead - base + math.pi) % math.tau - math.pi
        angle = base + max(-0.28, min(0.28, diff))
        self.dash_dir = pygame.Vector2(math.cos(angle), math.sin(angle))
        self.dash_mode = "lunge" if mode == "lunge" else "dash"
        if self.dash_mode == "lunge":
            self.dash_range = self.lunge_range
            self.last_lunge_dir = self.dash_dir.copy()
            self.dash_total_warn = max(0.05, duration)
            self.dash_warn_t = duration
            self.dash_recover_t = self.lunge_recover
            cooldown = 1.55 if self.phase == 2 else 2.05
        else:
            self.dash_range = 380.0
            self.dash_total_warn = max(0.05, duration)
            self.dash_warn_t = duration
            cooldown = 1.72 if self.phase == 2 else 2.3
        self.dash_state = "warn"
        self.telegraph_kind = None
        self.telegraph_t = 0.0
        self.dash_followup_done = True if self.dash_mode == "lunge" else self.dash_followup_done
        self.attack_t = max(0.4, cooldown - duration)

    def _start_lunge_warn(self, ctx, duration: float | None = None) -> None:
        """Telegraphed short sharp lunge: shorter range and faster recovery."""
        duration = self.lunge_warn if duration is None else duration
        if self.phase == 2:
            duration *= 0.9
        self._start_dash_warn(ctx, duration, mode="lunge")
        # Short sharp signal before the lunge (0.48 s / 0.43 s in phase 2).
        ctx.sfx("herder_lunge_warn", 0.62)

    @property
    def lunge_ready(self) -> bool:
        return self.dash_state == "idle"

    @property
    def weak_point_open(self) -> bool:
        """Core is exposed during recovery after a dash or lunge."""
        return self.dash_state == "recover"

    def attack(self, ctx) -> None:
        cycle = self._cycle()
        kind = cycle[self.pattern % len(cycle)]
        self.pattern += 1
        if kind == "dash_charge":
            self.dash_followup_done = self.phase != 2
            self.dash_mode = "dash"
            self._start_dash_warn(ctx, 0.60 if self.phase == 2 else 0.75)
            ctx.sfx("herder_dash_warn", 0.58)
            return
        if kind == "lunge":
            self._start_lunge_warn(ctx)
            return
        self._execute_attack(ctx, kind)

    def _choose_attack(self, ctx) -> None:
        cycle = self._cycle()
        kind = cycle[self.pattern % len(cycle)]
        self.pattern += 1
        cooldown = 1.72 if self.phase == 2 else 2.3
        if kind == "summon" and (self.phase != 2 or self.summon_cd > 0.0):
            kind = "fan"
        if kind == "dash_charge":
            self.dash_followup_done = self.phase != 2
            self.dash_mode = "dash"
            self._start_dash_warn(ctx, 0.60 if self.phase == 2 else 0.75)
            ctx.sfx("herder_dash_warn", 0.58)
            return
        if kind == "lunge":
            self._start_lunge_warn(ctx)
            return
        duration = {"fan": 0.45, "ring": 0.5, "summon": 0.45}[kind]
        if kind == "ring":
            ctx.sfx("warning")
        self._begin_telegraph(kind, duration, cooldown)

    def _execute_attack(self, ctx, kind: str, data=None) -> None:
        base = self._aim_at_player(ctx)
        if kind == "fan":
            if self.phase == 2:
                offs = (-0.30, -0.15, 0.0, 0.15, 0.30)
                speed, damage = 195.0, 9
            else:
                offs = (-0.18, 0.0, 0.18)
                speed, damage = 190.0, 8
            for off in offs:
                _fire_bullet(ctx, self.pos.x, self.pos.y, base + off,
                             speed, damage=damage)
            ctx.sfx("enemy_shoot")
        elif kind == "ring":
            count = 10 if self.phase == 2 else 8
            for a in _ring_angles(count, self.ring_offset, gaps=2, gap_width=0.65):
                _fire_bullet(ctx, self.pos.x, self.pos.y, a, 148.0, damage=6)
            self.ring_offset += 0.44
            ctx.sfx("enemy_shoot")
        elif kind == "summon":
            self._do_summon(ctx)

    def _do_summon(self, ctx) -> None:
        perp = pygame.Vector2(-math.sin(self._aim_at_player(ctx)),
                              math.cos(self._aim_at_player(ctx)))
        for side, dist in ((1.0, 70.0), (-1.0, 70.0),
                           (1.0, 108.0), (-1.0, 108.0)):
            _spawn_add(ctx, "seeker",
                       self.pos.x + perp.x * side * dist,
                       self.pos.y + perp.y * side * dist)
        for dx in (-30.0, 30.0):
            _spawn_add(ctx, "ram", self.pos.x + dx, self.pos.y + 52.0)
        self.summon_cd = 8.0
        ctx.sfx("warning")

    def damage(self, amount: int, ctx, hit_pos=None) -> None:
        # Weak point: the glowing core opens for a short window after each
        # dash/lunge recovery, so hits then deal +1 bonus damage.
        if self.weak_point_open and amount > 0:
            amount += 1
        super().damage(amount, ctx, hit_pos=hit_pos)

    def draw(self, surf: pygame.Surface) -> None:
        super().draw(surf)
        charge = 0.0
        if self.dash_state == "warn":
            denom = max(0.05, self.dash_total_warn)
            charge = 1.0 - max(0.0, self.dash_warn_t) / denom
            end = (self.pos.x + self.dash_dir.x * self.dash_range,
                   self.pos.y + self.dash_dir.y * self.dash_range)
            is_lunge = self.dash_mode == "lunge"
            col = S.AMBER if is_lunge else S.RED
            AA.draw_telegraph_line(surf, self.pos, end, col, self.t, 2 if not is_lunge else 3)
            if is_lunge:
                # Short sharp lunge: compact dashed arrow and landing reticle.
                for i in range(1, 5):
                    frac = i / 5.0
                    px = self.pos.x + self.dash_dir.x * self.dash_range * frac
                    py = self.pos.y + self.dash_dir.y * self.dash_range * frac
                    nx, ny = -self.dash_dir.y, self.dash_dir.x
                    w = 4 * frac
                    pygame.draw.line(surf, col, (px - nx * w, py - ny * w),
                                     (px + nx * w, py + ny * w), 1)
                r = int(10 + 6 * charge)
                pygame.draw.circle(surf, col, (int(end[0]), int(end[1])), r, 2)
            art.blit_glow(surf, end[0], end[1], 16 if not is_lunge else 22,
                          col, 46 if not is_lunge else 62)
        exposed = self.weak_point_open
        art.draw_herder(surf, self.pos.x, self.pos.y, self.t,
                        self.hp / self.max_hp, self.flash, charge=charge,
                        phase=self.phase, exposed=exposed)
        if exposed:
            AA.draw_telegraph_ring(surf, self.pos, self.radius + 10, S.CYAN, self.t * 2.4, 1)
            art.blit_glow(surf, self.pos.x, self.pos.y, self.radius + 8, S.CYAN, 48)
        t = self.t
        if self.telegraph_kind == "ring":
            AA.draw_telegraph_ring(surf, self.pos, self.radius + 18,
                                   S.AMBER, t, 2)
        elif self.telegraph_kind == "fan":
            art.blit_glow(surf, self.pos.x, self.pos.y, 24, S.AMBER, 58)
        elif self.telegraph_kind == "summon":
            AA.draw_telegraph_ring(surf, self.pos, self.radius + 14,
                                   S.AMBER, t, 1)


# ---------------------------------------------------------------------------
# Pickups and hazards
# ---------------------------------------------------------------------------

class Pickup:
    def __init__(self, x, y, kind="repair"):
        self.pos = pygame.Vector2(x, y)
        self.kind = kind
        self.vel = pygame.Vector2(random.uniform(-13, 13), 43 if kind != "shard" else 23)
        self.t = random.uniform(0, 5)
        self.alive = True
        self.radius = 8
        self.age = 0.0

    def update(self, dt, ctx, arena=None):
        self.t += dt
        self.age += dt
        arena_mode = getattr(ctx, "arena_active", False) if arena is None else bool(arena)
        if arena_mode:
            # Arena pickups float and slowly damp instead of falling away.
            self.vel *= max(0.0, 1.0 - dt * 1.9)
            self.pos += self.vel * dt
            d = ctx.player.pos - self.pos
            if 0 < d.length() < 97:
                self.pos += d.normalize() * (183 - d.length()) * dt
            bounds = getattr(ctx, "arena_bounds", A.ARENA_BOUNDS)
            if not bounds.inflate(24, 24).collidepoint(self.pos):
                self.alive = False
            if self.age > 14:
                self.alive = False
            return
        self.vel.y = min(63, self.vel.y + 27 * dt)
        self.pos += self.vel * dt
        # gentle magnet
        d = ctx.player.pos - self.pos
        if 0 < d.length() < 97:
            self.pos += d.normalize() * (183 - d.length()) * dt
        if self.pos.y > S.HEIGHT + 12:
            self.alive = False
        if self.age > 14:
            self.alive = False

    def draw(self, surf):
        bob = math.sin(self.t * 4.0) * 2
        x, y = int(self.pos.x), int(self.pos.y + bob)
        if self.kind == "shard":
            art.draw_shard(surf, x, y, self.t)
            # orbiting sparkle pixel around the crystal
            a = self.t * 3.2
            sx = x + int(round(math.cos(a) * 9))
            sy = y + int(round(math.sin(a) * 6))
            surf.set_at((sx, sy), P.MAGENTA[5] if int(self.t * 6) % 2 else S.WHITE)
        else:
            glow_col = {
                "repair": S.GREEN,
                "rapid": S.AMBER,
                "triple": S.CYAN,
                "shield": S.CYAN,
            }.get(self.kind, S.CYAN)
            pulse = 0.5 + 0.5 * math.sin(self.t * 5.0)
            art.blit_glow(surf, x, y, 12 + int(pulse * 2), glow_col, 46 + int(18 * pulse))
            spr = art.pickup_sprite(self.kind)
            surf.blit(spr, (x - spr.get_width() // 2, y - spr.get_height() // 2))
            # tiny rotating rim highlight
            if int(self.t * 4.0) % 3 == 0:
                surf.set_at((x + 7, y - 6), glow_col)
                surf.set_at((x - 7, y + 6), S.WHITE)


class BeamHazard:
    """Telegraphed vertical beam used by the final boss."""

    def __init__(self, x, warn=1.0, active=1.2):
        self.x = x
        self.width = 19.2
        self.warn = warn
        self.active_t = active
        self.t = 0.0
        self.alive = True
        self.damage_dealt = False

    @property
    def is_active(self) -> bool:
        return self.t >= self.warn

    def update(self, dt, ctx):
        was = self.t
        self.t += dt
        if was < self.warn <= self.t:
            sfx = getattr(ctx, "sfx", None)
            if callable(sfx):
                sfx("ray_fire", 0.55)
        if self.is_active and not self.damage_dealt:
            if abs(ctx.player.pos.x - self.x) < self.width / 2 + 4 and ctx.player.pos.y > 0:
                if ctx.player.hit(12):
                    ctx.on_player_hit()
                elif getattr(ctx.player, "last_hit_kind", "") == "shield":
                    sfx = getattr(ctx, "sfx", None)
                    if callable(sfx):
                        sfx("hit_shield", 0.45)
                self.damage_dealt = True
        if self.t > self.warn + self.active_t:
            self.alive = False

    def draw(self, surf):
        if not self.is_active:
            if int(self.t * 22) % 2 == 0:
                y = 0
                while y < S.HEIGHT:
                    pygame.draw.line(surf, S.MAGENTA_DIM, (int(self.x), y), (int(self.x), min(S.HEIGHT, y + 4)), 1)
                    y += 8
                for side in (-1, 1):
                    pygame.draw.polygon(
                        surf, S.MAGENTA,
                        [(int(self.x + side * 6), 0), (int(self.x + side * 3), 4), (int(self.x + side * 6), 8)],
                    )
            return
        x = int(self.x)
        pulse = 0.7 + 0.3 * math.sin(self.t * 18)
        for yy in range(0, S.HEIGHT, 30):
            art.blit_glow(surf, x, yy, 13, S.MAGENTA, int(55 * pulse))
            art.blit_glow(surf, x, yy + 15, 8, S.MAGENTA, int(40 * pulse))
        overlay = pygame.Surface((self.width, S.HEIGHT), pygame.SRCALPHA)
        overlay.fill((*S.MAGENTA, 70))
        surf.blit(overlay, (x - self.width // 2, 0))
        pygame.draw.line(surf, S.MAGENTA, (x - self.width // 2, 0), (x - self.width // 2, S.HEIGHT), 1)
        pygame.draw.line(surf, S.MAGENTA, (x + self.width // 2, 0), (x + self.width // 2, S.HEIGHT), 1)
        pygame.draw.line(surf, S.WHITE, (x, 0), (x, S.HEIGHT), 1)
        # scanning bands
        for i in range(6):
            yy = int((self.t * 433 + i * 67) % S.HEIGHT)
            pygame.draw.line(surf, S.MAGENTA, (x - self.width // 2, yy), (x + self.width // 2, yy), 1)
        pygame.draw.ellipse(surf, S.WHITE, (x - 9, S.GROUND_Y - 2, 18, 4))
        art.blit_glow(surf, x, S.GROUND_Y - 2, 20, S.MAGENTA, 80)


class RayHazard:
    """World-space 2D lance with a blinking warning phase and one damaging hit."""

    def __init__(self, x, y, angle, length=900.0, width=19.2,
                 warn=0.9, active=0.3, damage=14, color=None,
                 tracking=True, max_turn=0.65):
        self.pos = pygame.Vector2(x, y)
        self.angle = float(angle)
        self.length = float(length)
        self.width = float(width)
        self.warn = float(warn)
        self.active = float(active)
        self.t = 0.0
        self.damage = int(damage)
        self.color = color if color is not None else S.MAGENTA
        self.tracking = bool(tracking)
        self.max_turn = float(max_turn)
        self.alive = True
        self.damage_dealt = False

    @property
    def active_t(self) -> float:
        return self.active

    @property
    def is_active(self) -> bool:
        return self.t >= self.warn

    @property
    def direction(self) -> pygame.Vector2:
        return pygame.Vector2(math.cos(self.angle), math.sin(self.angle))

    @property
    def end_point(self) -> pygame.Vector2:
        return self.pos + self.direction * self.length

    def update(self, dt, ctx):
        if self.t < self.warn and self.tracking:
            to = ctx.player.pos - self.pos
            if to.length_squared() > 1e-6:
                target = math.atan2(to.y, to.x)
                diff = (target - self.angle + math.pi) % math.tau - math.pi
                step = self.max_turn * dt
                self.angle += max(-step, min(step, diff))
        was = self.t
        self.t += dt
        if was < self.warn <= self.t:
            # The beam becomes dangerous exactly now: fire cue after charge.
            sfx = getattr(ctx, "sfx", None)
            if callable(sfx):
                sfx("ray_fire", 0.55)
        if self.is_active and not self.damage_dealt:
            p = ctx.player.pos
            start = self.pos
            v = self.direction * self.length
            l2 = max(1e-6, v.length_squared())
            tpar = ((p.x - start.x) * v.x + (p.y - start.y) * v.y) / l2
            tpar = max(0.0, min(1.0, tpar))
            cx = start.x + v.x * tpar
            cy = start.y + v.y * tpar
            if math.hypot(p.x - cx, p.y - cy) <= self.width * 0.5 + 5.0:
                self.damage_dealt = True
                if ctx.player.hit(self.damage):
                    if hasattr(ctx, "on_player_hit"):
                        ctx.on_player_hit()
                elif getattr(ctx.player, "last_hit_kind", "") == "shield":
                    sfx = getattr(ctx, "sfx", None)
                    if callable(sfx):
                        sfx("hit_shield", 0.45)
        if self.t > self.warn + self.active_t:
            self.alive = False

    def draw(self, surf):
        sx, sy = int(round(self.pos.x)), int(round(self.pos.y))
        ex, ey = int(round(self.end_point.x)), int(round(self.end_point.y))
        if not self.is_active:
            blink = int(self.t * 18) % 2 == 0
            col = self.color if blink else _dim_color(self.color, 0.50)
            step = 20
            dist = int(self.length)
            ux = math.cos(self.angle)
            uy = math.sin(self.angle)
            for i in range(0, dist, step):
                if (i // step) % 2 == 0:
                    pygame.draw.line(
                        surf, col,
                        (int(sx + ux * (i + 2)), int(sy + uy * (i + 2))),
                        (int(sx + ux * (i + 13)), int(sy + uy * (i + 13))),
                        1,
                    )
            pulse = 0.5 + 0.5 * math.sin(self.t * 20)
            art.blit_glow(surf, sx, sy, int(self.width + 4), self.color,
                          int(34 + 30 * pulse))
            pygame.draw.circle(surf, self.color, (sx, sy), max(2, int(self.t * 8) % 5 + 2), 1)
            return
        # Active phase: bright core, thin side walls and soft local glow.
        ux, uy = math.cos(self.angle), math.sin(self.angle)
        nx, ny = -uy, ux
        half = self.width * 0.5
        col_soft = _dim_color(self.color, 0.55)
        col_main = self.color
        for off, col, width_px in (
            (-half, col_soft, 1),
            (half, col_soft, 1),
            (-half * 0.35, col_main, 2),
            (half * 0.35, col_main, 2),
            (0.0, S.WHITE, 1),
        ):
            p0 = (int(sx + nx * off), int(sy + ny * off))
            p1 = (int(ex + nx * off), int(ey + ny * off))
            pygame.draw.line(surf, col, p0, p1, width_px)
        pulse = 0.7 + 0.3 * math.sin(self.t * 24)
        for i in range(0, int(self.length), 46):
            art.blit_glow(surf, sx + ux * i, sy + uy * i,
                          int(self.width * 0.75 + 6), col_main,
                          int(46 * pulse))
        art.blit_glow(surf, sx, sy, int(self.width + 8), col_main, 86)


def _apply_elite(e: Enemy, elite: str | None) -> None:
    """Apply an elite modifier once; invalid pairings leave the enemy normal."""
    if not isinstance(elite, str):
        return
    if elite not in ELITE_MODIFIERS.get(e.kind, ()):
        return
    if e.elite is not None:
        return
    e.elite = elite
    e.score = int(round(e.score * 1.5))
    e._elite_score_applied = True
    if elite == "armored":
        e.max_hp += 2
        e.hp = e.max_hp
        e.apply_armored()


def make_enemy(kind: str, x: float, difficulty: float = 1.0,
               elite: str | None = None) -> Enemy:
    if kind == "herald":
        e = Herald(x)
        if difficulty >= 4:
            # Late heralds die in three hits instead of four: keeps the sky
            # clear when the player also has meteors and rams to handle.
            e.hp = e.max_hp = 3
    elif kind == "ram":
        e = Ram(x)
    else:
        e = Seeker(x)
        e.speed = (60 + difficulty * 7) * S.WORLD_SCALE
    if elite is not None:
        _apply_elite(e, elite)
    return e
