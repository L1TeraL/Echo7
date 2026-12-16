"""Ships, bullets, meteors, enemies, bosses, pickups and hazards."""
from __future__ import annotations

import math
import random

import pygame

from . import art
from . import progression
from . import settings as S


# ---------------------------------------------------------------------------
# Projectiles
# ---------------------------------------------------------------------------

class Bullet:
    __slots__ = (
        "pos", "vel", "friendly", "damage", "color", "radius", "life", "alive",
        "kind", "pierce", "hit_ids", "splash_radius", "direct_damage", "expired",
    )

    def __init__(self, x, y, vx, vy, friendly=True, damage=1, color=None, radius=2,
                 life=2.4, kind="basic", pierce=0, hit_ids=None, splash_radius=0,
                 direct_damage=None):
        self.pos = pygame.Vector2(x, y)
        self.vel = pygame.Vector2(vx, vy)
        self.friendly = friendly
        self.damage = damage
        self.color = color or (S.CYAN if friendly else S.MAGENTA)
        self.radius = radius
        self.life = life
        self.alive = True
        self.kind = kind
        self.pierce = max(0, int(pierce))
        self.hit_ids = set(hit_ids) if hit_ids is not None else set()
        self.splash_radius = max(0, int(splash_radius))
        if direct_damage is None:
            direct_damage = 0 if kind == "plasma" else damage
        self.direct_damage = direct_damage
        self.expired = False

    def update(self, dt: float) -> None:
        self.pos += self.vel * dt
        self.life -= dt
        if self.kind == "plasma":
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
                pygame.draw.line(surf, S.CYAN, along(-tail), along(-2), 3)
                pygame.draw.line(surf, S.WHITE, along(-tail + 3), along(1), 1)
                pygame.draw.line(surf, S.CYAN_DIM, along(-tail - 3), along(-6), 1)
                pygame.draw.line(surf, S.WHITE, along(0), along(4), 2)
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
                 shield_cap: int = 2, start_shield: int = 0):
        self.pos = pygame.Vector2(x, y)
        self.vel = pygame.Vector2()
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
        if self.invuln > 0 or self.dash_t > 0 or not self.alive:
            return False
        if self.shield > 0:
            self.shield -= 1
            self.invuln = 0.55
            self.hit_flash = 0.25
            return False
        self.hull -= amount
        self.invuln = S.PLAYER_INVULN_ON_HIT
        self.hit_flash = 0.35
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
            speed = S.PLAYER_FOCUS_SPEED if keys.get("focus") else S.PLAYER_SPEED
            self.vel = self.vel.move_towards(move * speed, 1400 * dt)
            self.pos += self.vel * dt

        self.pos.x = max(S.PLAYER_MIN_X, min(S.PLAYER_MAX_X, self.pos.x))
        self.pos.y = max(S.PLAYER_MIN_Y, min(S.PLAYER_MAX_Y, self.pos.y))
        target_lean = int(round(self.vel.x / max(1.0, S.PLAYER_SPEED) * 1.5))
        self.lean = max(-1, min(1, target_lean))

        # Aim direction and the ship's limited visual nose turn.  The body
        # never rotates fully: the horizontal component of the aim vector
        # gives a clamped, smoothly interpolated bank towards the cursor.
        if aim is not None:
            aim_vec = pygame.Vector2(aim)
            if aim_vec.length_squared() > 1e-9:
                self.aim = aim_vec.normalize()
            else:
                self.aim = pygame.Vector2(0, -1)
        else:
            self.aim = pygame.Vector2(0, -1)
        limit = math.radians(S.PLAYER_AIM_TILT_DEG)
        target_tilt = max(-limit, min(limit, math.asin(max(-1.0, min(1.0, self.aim.x)))))
        diff = target_tilt - self.nose_tilt
        if abs(diff) < 0.002:
            self.nose_tilt = target_tilt
        else:
            self.nose_tilt += diff * min(1.0, dt * 12.0)
            self.nose_tilt = max(-limit, min(limit, self.nose_tilt))

        # engine trail + afterimage ghosts
        self.engine_t += dt
        if self.engine_t > 0.035:
            self.engine_t = 0.0
            ctx.fx.trail(self.pos.x, self.pos.y + 12, S.AMBER_DIM, 1, 4, 0.22)
            ctx.fx.trail(self.pos.x, self.pos.y + 12, S.CYAN_DIM, 1, 2, 0.14)
        self.afterimages = [
            (gx, gy, gt, gl - dt, gln) for gx, gy, gt, gl, gln in self.afterimages if gl - dt > 0
        ]
        self.after_t += dt
        if self.after_t > 0.035 and (self.dash_t > 0 or self.vel.length_squared() > 900):
            self.after_t = 0.0
            self.afterimages.append((self.pos.x, self.pos.y, math.degrees(self.nose_tilt), 0.26, self.lean))
            if len(self.afterimages) > 5:
                self.afterimages.pop(0)

        # shooting
        if keys.get("fire") and self.fire_t <= 0:
            self.fire(ctx)

    def fire(self, ctx) -> None:
        spec = progression.weapon_spec(self.weapon)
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
        if self.triple_t > 0:
            if spec.pellets > 1:
                angles = (-spec.spread, -11, 0, 11, spec.spread)
            else:
                angles = (-11, 0, 11)
        elif spec.pellets > 1:
            angles = (-spec.spread, 0, spec.spread)
        else:
            angles = (0,)
        speed = spec.speed * self.bullet_speed_mult
        for angle in angles:
            d = aim if angle == 0 else aim.rotate(angle)
            if spec.id == "plasma":
                ctx.bullets.append(
                    Bullet(
                        x, y, d.x * speed, d.y * speed,
                        damage=spec.damage, radius=5, life=spec.life,
                        kind="plasma", splash_radius=spec.splash_radius,
                    )
                )
            else:
                ctx.bullets.append(
                    Bullet(
                        x, y, d.x * speed, d.y * speed,
                        damage=spec.damage, pierce=spec.pierce,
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
        tilt = math.degrees(self.nose_tilt)
        # Engine afterimages: short fading cyan-wing ghosts trail every move
        # and become a tight streak during a dash.
        for fx, fy, ftilt, flife, flean in self.afterimages:
            fade = max(0.0, flife / 0.26)
            ghost = art.ship(int(flean), ftilt).copy()
            ghost.fill((*S.CYAN, int(120 * fade)), special_flags=pygame.BLEND_RGBA_MULT)
            ghost.set_alpha(int(120 * fade))
            surf.blit(ghost, (int(fx) - ghost.get_width() // 2, int(fy) - ghost.get_height() // 2))
        if self.dash_t > 0:
            for i in range(1, 4):
                ghost = art.ship(self.lean, tilt).copy()
                ghost.fill((*S.CYAN, 150), special_flags=pygame.BLEND_RGBA_MULT)
                ghost.set_alpha(96 - i * 20)
                surf.blit(ghost, (x - ghost.get_width() // 2 - int(self.dash_dir.x * i * 10),
                                  y - ghost.get_height() // 2 - int(self.dash_dir.y * i * 10)))
        thrust = 1.0 if self.vel.length_squared() > 0 else 0.55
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
    def __init__(self, x: float, size: str = "medium", speed: float = 87.0, drift: float = 0.0, variant: int | None = None):
        self.pos = pygame.Vector2(x, -30)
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

    def update(self, dt: float, ctx) -> None:
        self.pos += self.vel * dt
        self.spin = (self.spin + dt * (1.4 + self.vel.length() / 90.0)) % 16
        self.flash = max(0.0, self.flash - dt)
        self.angle += dt * 2.4
        if random.random() < dt * 14:
            ctx.fx.smoke(self.pos.x, self.pos.y - 2, 1, S.AMBER_DIM, 5, 0.4)
        if self.pos.y > S.GROUND_Y + 6:
            self.alive = False
            ctx.meteor_impact(self.pos.x)

    def damage(self, amount: int, ctx) -> None:
        self.hp -= amount
        self.flash = 0.08
        if self.hp <= 0:
            self.alive = False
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

    def __init__(self, x, y=-27.0, speed=113.0):
        super().__init__(x, y)
        self.hp = self.max_hp = 2
        self.base_x = x
        self.speed = speed
        self.amp = random.uniform(14, 30) * S.WORLD_SCALE
        self.freq = random.uniform(1.4, 2.4)
        self.phase = random.uniform(0, math.tau)

    def apply_armored(self) -> None:
        # Armored elites move at 80% pace; attack cadence is unchanged.
        self.speed *= 0.8

    def update(self, dt, ctx):
        self.t += dt
        self.age += dt
        self.pos.y += self.speed * dt
        self.pos.x = self.base_x + math.sin(self.t * self.freq + self.phase) * self.amp
        self.flash = max(0.0, self.flash - dt)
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

    def __init__(self, x, y=-30.0):
        super().__init__(x, y)
        self.hp = self.max_hp = 2
        self.state = "descend"
        self.timer = 0.0
        self.target = pygame.Vector2(x, 0)
        self.speed = 100.0
        self.dive_speed_mult = 1.0
        self.windup = 0.0

    def apply_armored(self) -> None:
        self.speed *= 0.8
        self.dive_speed_mult *= 0.8

    def update(self, dt, ctx):
        self.t += dt
        self.age += dt
        self.flash = max(0.0, self.flash - dt)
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
# Bosses
# ---------------------------------------------------------------------------

class Harvester:
    kind = "harvester"
    name = "СБОРЩИК"
    max_hp = 110
    score = 1600
    radius = 30
    contact_damage = 26

    def __init__(self):
        self.pos = pygame.Vector2(S.WIDTH / 2, -67)
        self.hp = self.max_hp
        self.alive = True
        self.entering = True
        self.t = 0.0
        self.flash = 0.0
        self.phase = 1
        self.attack_t = 2.2
        self.pattern = 0
        self.radius = self.radius
        self.warning = 1.2

    def update(self, dt: float, ctx) -> None:
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        if self.entering:
            self.pos.y += (100 - self.pos.y) * min(1.0, dt * 2.2)
            if self.pos.y > 97:
                self.entering = False
            return
        ratio = self.hp / self.max_hp
        self.phase = 2 if ratio <= 0.5 else 1
        self.pos.x = S.WIDTH / 2 + math.sin(self.t * 0.8) * 160
        self.pos.y = 100 + math.sin(self.t * 1.3) * 10
        self.attack_t -= dt
        if self.attack_t <= 0:
            self.attack_t = 1.65 if self.phase == 2 else 2.2
            self.pattern = (self.pattern + 1) % 3
            self.attack(ctx)

    def attack(self, ctx) -> None:
        if self.pattern == 0:
            # seed volley
            for i in range(3):
                x = self.pos.x + (i - 1) * 37
                ctx.spawn_meteor(x, "medium", speed=107)
            ctx.sfx("warning")
        elif self.pattern == 1:
            # aimed fan
            target = ctx.player.pos
            base = math.atan2(target.y - self.pos.y, target.x - self.pos.x)
            for off in (-0.34, -0.17, 0.0, 0.17, 0.34):
                a = base + off
                ctx.enemy_bullet(self.pos.x, self.pos.y + 20, math.cos(a) * 197, math.sin(a) * 197, damage=10)
            ctx.sfx("enemy_shoot")
        else:
            if self.phase == 2:
                ctx.spawn_enemy("seeker", self.pos.x - 67)
                ctx.spawn_enemy("seeker", self.pos.x + 67)
                ctx.sfx("warning")
            else:
                # ring burst downward
                for i in range(7):
                    a = math.pi * 0.15 + i * math.pi * 0.7 / 6
                    ctx.enemy_bullet(self.pos.x, self.pos.y + 17, math.cos(a) * 167, math.sin(a) * 167, damage=8)
                ctx.sfx("enemy_shoot")

    def damage(self, amount: int, ctx) -> None:
        self.hp -= amount
        self.flash = 0.06
        if self.hp <= 0 and self.alive:
            self.hp = 0
            self.alive = False
            ctx.boss_defeated(self)

    def draw(self, surf: pygame.Surface) -> None:
        art.draw_harvester(surf, self.pos.x, self.pos.y, self.t, self.hp / self.max_hp, self.flash)
        if self.entering:
            for i in range(3):
                x = self.pos.x + (i - 1) * 50
                pygame.draw.line(surf, S.RED if int(self.t * 8) % 2 else S.RED_DIM, (x, 0), (x, 67), 1)


class Shepherd:
    kind = "shepherd"
    name = "ПАСТЫРЬ"
    # The final boss should feel like a wall, but not like a chore.  310 hp is
    # long enough for all three phases to breathe and short enough that the
    # final watch is still a battle, not a siege.  The sprite is drawn at two
    # thirds of its old size, so the hitbox shrinks with it.
    max_hp = 310
    score = 5000
    radius = 30
    contact_damage = 30

    def __init__(self):
        self.pos = pygame.Vector2(S.WIDTH / 2, -117)
        self.hp = self.max_hp
        self.alive = True
        self.entering = True
        self.t = 0.0
        self.flash = 0.0
        self.phase = 1
        self.attack_t = 2.0
        self.pattern = 0
        self.warning = 2.0

    def update(self, dt: float, ctx) -> None:
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        if self.entering:
            self.pos.y += (123 - self.pos.y) * min(1.0, dt * 1.6)
            if self.pos.y > 120:
                self.entering = False
            return
        ratio = self.hp / self.max_hp
        new_phase = 1 if ratio > 0.66 else (2 if ratio > 0.33 else 3)
        if new_phase != self.phase:
            self.phase = new_phase
            ctx.fx.shake.add(0.6)
            ctx.fx.flash = 0.5
            ctx.fx.explosion(self.pos.x, self.pos.y, S.MAGENTA, 2.0, 0.4)
            ctx.sfx("boss_phase")
        self.pos.x = S.WIDTH / 2 + math.sin(self.t * 0.45) * 123
        self.pos.y = 123 + math.sin(self.t * 0.9) * 8
        self.attack_t -= dt
        if self.attack_t <= 0:
            base = {1: 2.1, 2: 1.7, 3: 1.3}[self.phase]
            self.attack_t = base
            self.pattern = (self.pattern + 1) % 4
            self.attack(ctx)

    def attack(self, ctx) -> None:
        p = self.phase
        if self.pattern == 0:
            target = ctx.player.pos
            base = math.atan2(target.y - self.pos.y, target.x - self.pos.x)
            for off in (-0.2, 0.0, 0.2):
                ctx.enemy_bullet(self.pos.x, self.pos.y + 40, math.cos(base + off) * 217, math.sin(base + off) * 217, damage=10)
            if p >= 2:
                for off in (-0.1, 0.1):
                    ctx.enemy_bullet(self.pos.x + 50, self.pos.y + 33, math.cos(base + off) * 183, math.sin(base + off) * 183, damage=10)
            ctx.sfx("enemy_shoot")
        elif self.pattern == 1:
            for _ in range(2 + p):
                x = random.uniform(40, S.WIDTH - 40)
                ctx.spawn_meteor(x, random.choice(("small", "medium")), speed=(58 + p * 8) * S.WORLD_SCALE)
            ctx.sfx("warning")
        elif self.pattern == 2:
            if p >= 2:
                ctx.spawn_hazard(random.uniform(83, S.WIDTH - 83), warn=1.1, active=1.3)
                if p == 3:
                    ctx.spawn_hazard(random.uniform(83, S.WIDTH - 83), warn=1.4, active=1.3)
                ctx.sfx("boss_laser")
            else:
                ctx.spawn_enemy("seeker", self.pos.x - 83)
                ctx.spawn_enemy("seeker", self.pos.x + 83)
        else:
            count = 8 + p * 3
            for i in range(count):
                a = math.tau * i / count + self.t
                ctx.enemy_bullet(self.pos.x, self.pos.y, math.cos(a) * 153, math.sin(a) * 153, damage=8)
            ctx.sfx("enemy_shoot")
            if p == 3:
                ctx.spawn_enemy("ram", self.pos.x + random.choice((-100, 100)))

    def damage(self, amount: int, ctx) -> None:
        self.hp -= amount
        self.flash = 0.05
        if self.hp <= 0 and self.alive:
            self.hp = 0
            self.alive = False
            ctx.boss_defeated(self)

    def draw(self, surf: pygame.Surface) -> None:
        art.draw_shepherd(surf, self.pos.x, self.pos.y, self.t, self.phase, self.flash)
        if self.entering:
            for i in range(5):
                x = int((i + 0.5) * S.WIDTH / 5)
                pygame.draw.line(surf, S.MAGENTA if int(self.t * 8) % 2 else S.MAGENTA_DIM, (x, 0), (x, 50), 1)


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

    def update(self, dt, ctx):
        self.t += dt
        self.age += dt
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
        else:
            pygame.draw.circle(surf, S.INK, (x, y), 9)
            art.blit_glow(surf, x, y, 12, S.CYAN, 55)
            spr = art.pickup_sprite(self.kind)
            surf.blit(spr, (x - spr.get_width() // 2, y - spr.get_height() // 2))


class BeamHazard:
    """Telegraphed vertical beam used by the final boss."""

    def __init__(self, x, warn=1.0, active=1.2):
        self.x = x
        self.width = 16
        self.warn = warn
        self.active_t = active
        self.t = 0.0
        self.alive = True
        self.damage_dealt = False

    @property
    def is_active(self) -> bool:
        return self.t >= self.warn

    def update(self, dt, ctx):
        self.t += dt
        if self.is_active and not self.damage_dealt:
            if abs(ctx.player.pos.x - self.x) < self.width / 2 + 4 and ctx.player.pos.y > 0:
                if ctx.player.hit(12):
                    ctx.on_player_hit()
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
