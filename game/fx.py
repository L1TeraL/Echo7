"""Particles, shockwaves, floating text, starfield and screen shake."""
from __future__ import annotations

import math
import random

import pygame

from . import art
from . import palette as P
from . import settings as S


class Particle:
    __slots__ = ("x", "y", "vx", "vy", "life", "max_life", "size", "color", "drag", "gravity", "fade")

    def __init__(self, x, y, vx, vy, life, color, size=1, drag=0.0, gravity=0.0, fade=True):
        self.x, self.y = x, y
        self.vx, self.vy = vx, vy
        self.life = self.max_life = life
        self.size = size
        self.color = color
        self.drag = drag
        self.gravity = gravity
        self.fade = fade

    def update(self, dt: float) -> bool:
        self.life -= dt
        if self.life <= 0:
            return False
        self.x += self.vx * dt
        self.y += self.vy * dt
        if self.drag:
            damp = max(0.0, 1.0 - self.drag * dt)
            self.vx *= damp
            self.vy *= damp
        self.vy += self.gravity * dt
        return True

    def draw(self, surf: pygame.Surface) -> None:
        t = max(0.0, self.life / self.max_life)
        if self.fade and t < 0.35:
            # shrink instead of alpha-blending for a crunchy pixel look
            size = max(1, int(self.size * (t / 0.35)))
        else:
            size = self.size
        if size <= 1:
            surf.set_at((int(self.x), int(self.y)), self.color)
        elif size == 2:
            surf.fill(self.color, (int(self.x), int(self.y), 2, 2))
        else:
            pygame.draw.circle(surf, self.color, (int(self.x), int(self.y)), size // 2)


class Ring:
    __slots__ = ("x", "y", "r", "r1", "life", "max_life", "color", "width")

    def __init__(self, x, y, r1, life, color, width=2, r=2):
        self.x, self.y, self.r, self.r1 = x, y, r, r1
        self.life = self.max_life = life
        self.color = color
        self.width = width

    def update(self, dt: float) -> bool:
        self.life -= dt
        if self.life <= 0:
            return False
        t = 1.0 - self.life / self.max_life
        self.r = 2 + (self.r1 - 2) * (t ** 0.55)
        return True

    def draw(self, surf: pygame.Surface) -> None:
        t = max(0.0, self.life / self.max_life)
        w = max(1, int(self.width * t))
        pygame.draw.circle(surf, self.color, (int(self.x), int(self.y)), int(self.r), w)


class Floater:
    __slots__ = ("x", "y", "text", "color", "life", "max_life", "scale", "vy")

    def __init__(self, x, y, text, color, life=0.9, scale=1, vy=-18.0):
        self.x, self.y = x, y
        self.text = text
        self.color = color
        self.life = self.max_life = life
        self.scale = scale
        self.vy = vy

    def update(self, dt: float) -> bool:
        self.life -= dt
        self.y += self.vy * dt
        self.vy *= max(0.0, 1.0 - 2.0 * dt)
        return self.life > 0

    def draw(self, surf: pygame.Surface) -> None:
        from . import font

        t = max(0.0, self.life / self.max_life)
        if t < 0.4 and int(t * 30) % 2 == 0:
            return
        font.draw(surf, self.text, int(self.x), int(self.y), self.color, self.scale, align="center")


class ShatterChunk:
    """A rotating polygon of rock thrown out by a plasma shatter."""

    __slots__ = ("x", "y", "vx", "vy", "angle", "spin", "size", "shape",
                 "color", "life", "max_life", "gravity", "drag")

    def __init__(self, x, y, vx, vy, color, size, gravity, drag, life, shape):
        self.x, self.y = x, y
        self.vx, self.vy = vx, vy
        self.angle = random.uniform(0, math.tau)
        self.spin = random.uniform(-9.0, 9.0)
        self.size = size
        self.shape = shape
        self.color = color
        self.life = self.max_life = life
        self.gravity = gravity
        self.drag = drag

    def update(self, dt: float) -> bool:
        self.life -= dt
        if self.life <= 0:
            return False
        self.vy += self.gravity * dt
        damp = max(0.0, 1.0 - self.drag * dt)
        self.vx *= damp
        self.vy *= damp
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.angle += self.spin * dt
        if self.y > S.HEIGHT + 8:
            return False
        return True

    def draw(self, surf: pygame.Surface) -> None:
        c = math.cos(self.angle)
        s = math.sin(self.angle)
        pts = [
            (int(round(self.x + px * c - py * s)),
             int(round(self.y + px * s + py * c)))
            for px, py in self.shape
        ]
        if len(pts) >= 3:
            pygame.draw.polygon(surf, self.color, pts)


class ShatterCrack:
    """Short radial crack/flash line for the first frames of a shatter."""

    __slots__ = ("x", "y", "vx", "vy", "life", "max_life", "color", "size")

    def __init__(self, x, y, vx, vy, life, color, size=1):
        self.x, self.y = x, y
        self.vx, self.vy = vx, vy
        self.life = self.max_life = life
        self.color = color
        self.size = size

    def update(self, dt: float) -> bool:
        self.life -= dt
        if self.life <= 0:
            return False
        self.x += self.vx * dt
        self.y += self.vy * dt
        return True

    def draw(self, surf: pygame.Surface) -> None:
        pygame.draw.line(surf, self.color,
                         (int(self.x), int(self.y)),
                         (int(self.x + self.vx * 0.045), int(self.y + self.vy * 0.045)),
                         self.size)


class ElectricArc:
    """Short jagged lightning arc between two points (very short lifetime)."""

    __slots__ = ("points", "color", "life", "max_life", "width")

    def __init__(self, x1, y1, x2, y2, color, life=0.12, width=1, seed=0):
        rng = random.Random(int(seed) ^ 0x5A17)
        dx, dy = x2 - x1, y2 - y1
        length = max(1.0, math.hypot(dx, dy))
        nx, ny = -dy / length, dx / length
        pts = [(float(x1), float(y1))]
        for i in range(1, 6):
            u = i / 6.0
            off = rng.uniform(-1.0, 1.0) * min(7.0, 1.5 + length * 0.08)
            pts.append((x1 + dx * u + nx * off, y1 + dy * u + ny * off))
        pts.append((float(x2), float(y2)))
        self.points = tuple((int(round(px)), int(round(py))) for px, py in pts)
        self.color = color
        self.life = self.max_life = float(life)
        self.width = max(1, int(width))

    def update(self, dt: float) -> bool:
        self.life -= dt
        return self.life > 0.0

    def draw(self, surf: pygame.Surface) -> None:
        if self.life <= 0:
            return
        # Two-pass arc: dark ink backing + bright core.
        pygame.draw.lines(surf, P.VOID[1], False, self.points, self.width + 2)
        pygame.draw.lines(surf, self.color, False, self.points, self.width)
        if self.width >= 2:
            pygame.draw.lines(surf, (255, 255, 255), False, self.points, 1)


class ScreenShake:
    def __init__(self):
        self.trauma = 0.0
        self._offset = (0, 0)
        self.reduced_fx = False
        self._t = 0.0
        self.kick = [0.0, 0.0]

    @property
    def offset(self):
        # Shake is render-only. Keep its decay and directional state intact
        # while exposing a stable camera in the reduced-effects mode.
        return (0, 0) if self.reduced_fx else self._offset

    @offset.setter
    def offset(self, value):
        self._offset = value

    def add(self, amount: float, direction: float | None = None) -> None:
        """Add trauma; ``direction`` adds a short shove along that angle."""
        self.trauma = min(1.0, self.trauma + amount)
        if direction is not None:
            self.kick[0] += math.cos(direction) * amount * 5.0
            self.kick[1] += math.sin(direction) * amount * 5.0
            limit = 5.0
            self.kick[0] = max(-limit, min(limit, self.kick[0]))
            self.kick[1] = max(-limit, min(limit, self.kick[1]))

    def update(self, dt: float) -> None:
        self._t += dt
        self.trauma = max(0.0, self.trauma - dt * 1.9)
        damp = max(0.0, 1.0 - dt * 7.5)
        self.kick[0] *= damp
        self.kick[1] *= damp
        power = self.trauma ** 2
        if power <= 0.001 and abs(self.kick[0]) + abs(self.kick[1]) < 0.2:
            self.offset = (0, 0)
            return
        amp = 7.0 * power
        dx = math.sin(self._t * 47.0) * amp + math.sin(self._t * 91.0) * amp * 0.4
        dy = math.cos(self._t * 53.0) * amp + math.cos(self._t * 83.0) * amp * 0.4
        self.offset = (int(dx + self.kick[0]), int(dy + self.kick[1]))


class Starfield:
    """Three parallax layers; speed can be boosted for warp transitions."""

    def __init__(self, seed: int = 3, density: float = 1.0):
        rng = random.Random(seed)
        self.layers: list[dict] = []
        # Counts follow the larger 640x360 canvas so the sky keeps roughly
        # the same star density instead of thinning out; parallax speeds use
        # the same 5/3 world-scale factor to preserve crossing time.
        k = S.WORLD_SCALE
        specs = [
            (70, 5.0 * k, 1, S.STAR_DIM),
            (90, 12.0 * k, 1, S.STAR),
            (44, 24.0 * k, 2, S.STAR),
            (26, 32.0 * k, 1, S.STAR_WARM),
            (12, 36.0 * k, 2, S.STAR_WARM),
        ]
        for count, speed, size, color in specs:
            stars = []
            for _ in range(int(count * density)):
                stars.append(
                    [
                        rng.uniform(0, S.WIDTH),
                        rng.uniform(0, S.HEIGHT),
                        rng.uniform(0.55, 1.35),
                        rng.uniform(0, math.tau),
                        rng.random() < 0.18,
                    ]
                )
            self.layers.append({"speed": speed, "size": size, "color": color, "stars": stars})
        # a couple of slowly drifting comets
        self.comets = [[rng.uniform(0, S.WIDTH), rng.uniform(-20, S.HEIGHT), rng.uniform(0, 6)] for _ in range(2)]

    def update(self, dt: float, speed_mult: float = 1.0) -> None:
        for layer in self.layers:
            v = layer["speed"] * speed_mult
            for st in layer["stars"]:
                st[1] += v * st[2] * dt
                st[3] += dt * (0.6 + st[2])
                if st[1] > S.HEIGHT + 2:
                    st[1] -= S.HEIGHT + 4
                    st[0] = random.uniform(0, S.WIDTH)
        for c in self.comets:
            c[2] += dt
            if c[2] > 9:
                c[0] = random.uniform(0, S.WIDTH)
                c[1] = random.uniform(-30, 40)
                c[2] = 0.0

    def draw(self, surf: pygame.Surface, t: float = 0.0, frame=None) -> None:
        """Draw the parallax layers.

        ``frame`` may be ``(fw, fh)`` for an extended full-bleed frame: star
        positions are mapped proportionally onto that larger sky so the
        starfield continues naturally beyond the safe 640x360 area.
        """
        if frame is not None:
            fw, fh = max(1, int(frame[0])), max(1, int(frame[1]))
        else:
            fw, fh = surf.get_size()
        kx = fw / S.WIDTH
        ky = fh / S.HEIGHT
        for layer in self.layers:
            size = layer["size"]
            base = layer["color"]
            for x, y, speed, phase, bright in layer["stars"]:
                sx = int(x * kx)
                sy = int(y * ky)
                tw = 0.65 + 0.35 * math.sin(t * 2.2 + phase)
                col = base if tw > 0.8 else S.STEEL_DARK
                if bright and size >= 2:
                    pygame.draw.line(surf, col, (sx - 1, sy), (sx + 1, sy))
                    pygame.draw.line(surf, col, (sx, sy - 1), (sx, sy + 1))
                else:
                    surf.fill(col, (sx, sy, size, size))
        for x, y, age in self.comets:
            if age < 8.5:
                trail = 9
                for i in range(trail):
                    a = 1.0 - i / trail
                    aug = max(0.0, age * 1.2 - i * 0.15)
                    if aug > 1:
                        continue
                    px = int((x - i * 2) * kx)
                    py = int((y - i * 1.2) * ky)
                    col = S.STEEL if a > 0.6 else S.STEEL_DARK
                    if 0 <= px < fw and 0 <= py < fh:
                        surf.fill(col, (px, py, 1, 1))


class Fx:
    """Bundle of all transient effects owned by a scene."""

    def __init__(self):
        self.particles: list[Particle] = []
        self.rings: list[Ring] = []
        self.floaters: list[Floater] = []
        self.chunks: list[ShatterChunk] = []
        self.cracks: list[ShatterCrack] = []
        self.arcs: list[ElectricArc] = []
        self._arc_seed = 0
        self.shake = ScreenShake()
        self.flash = 0.0
        self.flash_color = (255, 255, 255)
        self.chroma = 0.0
        self.impact_frame = 0.0
        self.reduced_fx = False

    def set_reduced_fx(self, enabled: bool) -> None:
        self.reduced_fx = bool(enabled)
        self.shake.reduced_fx = self.reduced_fx

    # -- emitters ------------------------------------------------------
    def spark(self, x, y, color, count=6, speed=70.0, life=0.45, size=1, spread=math.tau, direction=0.0):
        for _ in range(count):
            a = direction + random.uniform(-spread / 2, spread / 2)
            sp = random.uniform(speed * 0.35, speed)
            self.particles.append(
                Particle(x, y, math.cos(a) * sp, math.sin(a) * sp, random.uniform(life * 0.5, life), color, size, drag=2.2)
            )

    def splat(self, x, y, color=S.MAGENTA, count=6, speed=58.0, life=0.65, dark=None):
        """Organic droplets: gravity-bound two-pixel blobs with a dark core."""
        dark = dark or P.VIOLET[1]
        for _ in range(max(1, int(count))):
            a = random.uniform(0.0, math.tau)
            sp = random.uniform(speed * 0.35, speed)
            col = color if random.random() < 0.65 else dark
            self.particles.append(
                Particle(x, y, math.cos(a) * sp, math.sin(a) * sp,
                         random.uniform(life * 0.55, life), col, 2,
                         drag=2.0, gravity=110.0)
            )
        self.particles.append(
            Particle(x, y, 0.0, -4.0, life * 0.7, dark, 3, drag=3.0)
        )

    def electric_arc(self, x1, y1, x2, y2, color=S.CYAN, life=0.12, width=1):
        """Add a bounded jagged arc; older arcs are dropped at the cap."""
        if len(self.arcs) >= 48:
            del self.arcs[: len(self.arcs) - 32]
        self._arc_seed += 1
        self.arcs.append(ElectricArc(x1, y1, x2, y2, color, life, width, self._arc_seed))

    def explosion(self, x, y, color=S.AMBER, power=1.0, shake=0.35):
        count = int(16 * power) + 6
        self.spark(x, y, S.WHITE, count // 3, 120 * power, 0.3, 1)
        self.spark(x, y, color, count, 95 * power, 0.55, 2 if power > 1 else 1)
        self.spark(x, y, S.STEEL_DARK, count // 2, 55 * power, 0.9, 1)
        self.rings.append(Ring(x, y, 10 + 14 * power, 0.35 + 0.1 * power, color, 2))
        self.rings.append(Ring(x, y, 5 + 7 * power, 0.22, S.WHITE, 1))
        self.debris(x, y, S.STEEL_MID if power < 1.5 else color, int(4 + 4 * power), 80 * power)
        self.shake.add(shake)
        self.flash = max(self.flash, 0.12 * power)
        if power >= 0.8:
            self.chroma = max(self.chroma, min(0.25, 0.09 * power))
        self.impact_frame = max(self.impact_frame, 0.06)

    def impact(self, x, y, color=S.WHITE, power=0.8, chroma=0.10):
        """Short hit-confirm: white core flash, crisp ring and shrapnel.

        Also arms the brief RGB-split pulse in the app post-process so heavy
        hits get a one-to-three frame chromatic aberration kick.
        """
        self.spark(x, y, S.WHITE, 4 + int(3 * power), 90 * power, 0.16, 1)
        self.spark(x, y, color, 5 + int(3 * power), 120 * power, 0.3, 1)
        self.rings.append(Ring(x, y, 8 + 10 * power, 0.18, S.WHITE, 1))
        self.rings.append(Ring(x, y, 5 + 6 * power, 0.26, color, 1))
        self.debris(x, y, color, 3 + int(2 * power), 65 * power)
        self.chroma = max(self.chroma, chroma)
        self.impact_frame = max(self.impact_frame, 0.045)
        self.flash = max(self.flash, 0.05 * power)
        self.flash_color = color

    def debris(self, x, y, color=S.STEEL_MID, count=6, speed=70.0):
        """Tumbling metal shards thrown outward by a kill or impact."""
        for _ in range(count):
            a = random.uniform(0, math.tau)
            sp = random.uniform(speed * 0.35, speed)
            life = random.uniform(0.35, 0.9)
            self.particles.append(
                Particle(x, y, math.cos(a) * sp, math.sin(a) * sp, life,
                         color if random.random() < 0.7 else S.STEEL_DARK,
                         2 if random.random() < 0.45 else 1, drag=1.6, gravity=45.0)
            )

    def muzzle(self, x, y, color=S.CYAN, dx=0.0, dy=-1.0):
        """A compact directional flash at the gun port."""
        self.spark(x, y, S.WHITE, 2, 46, 0.09, 1, spread=0.7, direction=math.atan2(dy, dx))
        self.rings.append(Ring(x, y, 6, 0.10, color, 1))
        self.impact_frame = max(self.impact_frame, 0.035)

    def smoke(self, x, y, count=2, color=S.STEEL_DARK, speed=14.0, life=0.8):
        for _ in range(count):
            self.particles.append(
                Particle(
                    x + random.uniform(-2, 2), y + random.uniform(-2, 2),
                    random.uniform(-speed, speed), random.uniform(-speed, 4),
                    random.uniform(life * 0.6, life), color, 2, drag=1.2,
                )
            )

    def trail(self, x, y, color, count=1, spread=6.0, life=0.3, size=1):
        for _ in range(count):
            self.particles.append(
                Particle(
                    x + random.uniform(-spread, spread), y + random.uniform(-1, 3),
                    random.uniform(-8, 8), random.uniform(10, 30),
                    random.uniform(life * 0.5, life), color, size, drag=1.5,
                )
            )

    def shard_burst(self, x, y):
        self.spark(x, y, S.MAGENTA, 14, 80, 0.6, 1)
        self.rings.append(Ring(x, y, 18, 0.5, S.MAGENTA, 1))
        self.floater(x, y - 8, "ОСКОЛОК ПАМЯТИ", S.MAGENTA, 1.2, 1, -12)

    def floater(self, x, y, text, color=S.WHITE, life=0.9, scale=1, vy=-18.0):
        self.floaters.append(Floater(x, y, text, color, life, scale, vy))

    def shatter_meteor(self, x: float, y: float, radius: float, size: str) -> None:
        """Plasma shatter: brief flash, radial cracks, rock chunks, dust/sparks."""
        if size == "large":
            chunk_count = random.randint(13, 16)
            dust_count = 8
            spark_count = 14
            crack_count = 5
        elif size == "medium":
            chunk_count = random.randint(9, 11)
            dust_count = 7
            spark_count = 12
            crack_count = 4
        else:
            chunk_count = random.randint(6, 8)
            dust_count = 5
            spark_count = 10
            crack_count = 3

        # Brief white-amber flash and radial crack streaks (0-0.08 s).
        white = P.STEEL[6]
        amber_hot = P.AMBER[6]
        self.flash = max(self.flash, min(0.07, 0.06 if size == "large" else 0.05))
        self.flash_color = (255, 236, 190)
        for _ in range(crack_count):
            a = random.uniform(0, math.tau)
            dist = random.uniform(radius * 0.25, radius * 0.75)
            speed = random.uniform(95.0, 150.0)
            self.cracks.append(ShatterCrack(
                x + math.cos(a) * dist, y + math.sin(a) * dist,
                math.cos(a) * speed, math.sin(a) * speed,
                random.uniform(0.05, 0.08),
                white if random.random() < 0.55 else amber_hot,
                1,
            ))

        # Rock chunks: irregular small polygons, radial velocities and gravity.
        palette = (
            P.STEEL[2], P.STEEL[3], P.AMBER[3], P.AMBER[4],
            P.AMBER[3], P.STEEL[3], P.AMBER[6], P.STEEL[6],
        )
        for _ in range(chunk_count):
            a = random.uniform(0, math.tau)
            speed = random.uniform(55.0, 160.0)
            half = random.uniform(1.2, 2.9)  # 2-6 px across
            sides = random.choice((4, 5, 4, 3))
            shape = []
            for i in range(sides):
                ang = math.tau * i / sides + random.uniform(-0.35, 0.35)
                rr = half * random.uniform(0.55, 1.0)
                shape.append((math.cos(ang) * rr, math.sin(ang) * rr))
            color = random.choice(palette)
            gravity = random.uniform(220.0, 260.0)
            drag = random.uniform(0.25, 0.55)
            life = random.uniform(0.45, 0.85)
            self.chunks.append(ShatterChunk(
                x + math.cos(a) * radius * 0.35,
                y + math.sin(a) * radius * 0.35,
                math.cos(a) * speed, math.sin(a) * speed,
                color, half, gravity, drag, life, tuple(shape),
            ))

        # Grey-steel and dark-amber dust.
        self.smoke(x, y, dust_count // 2, P.STEEL[3], 22.0, 0.8)
        self.smoke(x, y, dust_count - dust_count // 2, P.AMBER[2], 18.0, 0.9)

        # Amber and white sparks.
        self.spark(x, y, P.AMBER[4], spark_count - 4, 140.0, 0.42, 1)
        self.spark(x, y, P.STEEL[6], 4, 165.0, 0.30, 1)

        # One expanding shock ring sized to the rock.
        self.rings.append(Ring(x, y, int(radius) + 7, 0.30, P.AMBER[5], 2))
        self.shake.add(0.12 if size == "medium" else (0.15 if size == "large" else 0.08))
        self.chroma = max(self.chroma, 0.12)
        self.impact_frame = max(self.impact_frame, 0.04)
        if len(self.chunks) > 112:
            del self.chunks[: len(self.chunks) - 112]

    # -- lifecycle -----------------------------------------------------
    def update(self, dt: float) -> None:
        self.particles = [p for p in self.particles if p.update(dt)]
        self.rings = [r for r in self.rings if r.update(dt)]
        self.floaters = [f for f in self.floaters if f.update(dt)]
        self.chunks = [c for c in self.chunks if c.update(dt)]
        self.cracks = [c for c in self.cracks if c.update(dt)]
        self.arcs = [a for a in self.arcs if a.update(dt)]
        if len(self.chunks) > 112:
            del self.chunks[: len(self.chunks) - 112]
        self.shake.update(dt)
        self.flash = max(0.0, self.flash - dt * 2.4)
        self.chroma = max(0.0, self.chroma - dt * 1.1)
        self.impact_frame = max(0.0, self.impact_frame - dt)
        if len(self.particles) > 900:
            del self.particles[: len(self.particles) - 900]

    def draw(self, surf: pygame.Surface) -> None:
        for c in self.chunks:
            c.draw(surf)
        for p in self.particles:
            p.draw(surf)
        for c in self.cracks:
            c.draw(surf)
        for a in self.arcs:
            a.draw(surf)
        for r in self.rings:
            r.draw(surf)
        for f in self.floaters:
            f.draw(surf)

    def draw_flash(self, surf: pygame.Surface) -> None:
        if self.reduced_fx or self.flash <= 0:
            return
        alpha = int(90 * self.flash)
        if alpha <= 0:
            return
        overlay = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        overlay.fill((*self.flash_color, alpha))
        surf.blit(overlay, (0, 0))


def explosion_burst(fx: Fx, x: float, y: float, size: str) -> None:
    if size == "large":
        fx.explosion(x, y, S.AMBER, 1.4, 0.5)
        fx.smoke(x, y, 5, life=1.2)
    elif size == "medium":
        fx.explosion(x, y, S.AMBER, 1.0, 0.35)
        fx.smoke(x, y, 3, life=0.9)
    else:
        fx.explosion(x, y, S.STEEL, 0.65, 0.22)


def draw_pixel_text_outline(surf, text, x, y, color, scale=1, align="center"):
    from . import font

    font.draw(surf, text, x + scale, y, S.INK, scale, align=align)
    font.draw(surf, text, x, y + scale, S.INK, scale, align=align)
    font.draw(surf, text, x, y, color, scale, align=align)
