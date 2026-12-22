"""Atmosphere for the daytime station shifts.

The station world is pre-rendered once, so mood has to come from cheap
per-frame layers: a colour grade, a darkness mask with light holes, animated
glows, weather motes, lightning and danger edges.  Everything world-space is
drawn natively on the 640x360 canvas grid, matching the night watch.  Use the
station's 1:1 viewport; no fractional upscale is involved.

``DayShiftScene`` owns the geometry and passes a list of light sources; this
module only knows how to make them feel like light.
"""
from __future__ import annotations

import math
import random
from functools import lru_cache

import pygame

from . import art
from . import settings as S

VIEW_W = S.STATION_VIEW_W
VIEW_H = S.STATION_VIEW_H
from .fx import Particle


# day -> colour grade, ambient darkness and weather behaviour
LAMP_RADIUS = 124

MOODS = {
    1: {
        "tint": (212, 226, 255),
        "add": (8, 14, 30),
        "dark": (84, 38),
        "accent": S.CYAN,
        "lightning": None,
        "motes": 44,
    },
    2: {
        "tint": (255, 232, 204),
        "add": (32, 18, 5),
        "dark": (50, 24),
        "accent": S.AMBER,
        "lightning": (13.0, 26.0),
        "motes": 36,
    },
    3: {
        "tint": (255, 204, 210),
        "add": (28, 5, 10),
        "dark": (86, 58),
        "accent": S.RED,
        "lightning": (4.0, 9.0),
        "motes": 56,
    },
}


@lru_cache(maxsize=64)
def shadow(radius: int, strength: int = 240) -> pygame.Surface:
    """Radial alpha mask used to punch holes in the darkness layer."""
    radius = max(2, int(radius))
    surf = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
    for r in range(radius, 0, -1):
        t = 1.0 - r / radius
        a = int(strength * (t ** 2.1))
        if a > 0:
            pygame.draw.circle(surf, (0, 0, 0, a), (radius, radius), r)
    return surf


@lru_cache(maxsize=1)
def _edge_mask(w: int = VIEW_W, h: int = VIEW_H, depth: int = 9) -> pygame.Surface:
    """Transparent centre with a red gradient along all four screen edges."""
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    for i in range(depth):
        a = int(180 * ((depth - i) / depth) ** 1.5)
        if a <= 0:
            continue
        pygame.draw.rect(surf, (*S.RED, a), (i, i, w - i * 2, h - i * 2), 1)
    return surf


@lru_cache(maxsize=1)
def _corner_mask(w: int = VIEW_W, h: int = VIEW_H) -> pygame.Surface:
    """Soft black corner falloff that frames the tiny pixel viewport."""
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    for i in range(7):
        a = int(36 * ((7 - i) / 7) ** 1.8)
        if a > 0:
            pygame.draw.rect(surf, (0, 0, 0, a), (i, i, w - i * 2, h - i * 2), 1)
    return surf


class Atmosphere:
    """Colour grade, dynamic lights, weather and alarm feedback for one day."""

    def __init__(self, day: int):
        self.day = max(1, min(3, day))
        mood = MOODS[self.day]
        self.tint = mood["tint"]
        self.add = mood["add"]
        self.accent = mood["accent"]
        self.dark_start, self.dark_lit = mood["dark"]
        self.lightning_range = mood["lightning"]
        self.motes = mood["motes"]
        self.t = 0.0
        self.power = 0.0
        self.danger = 0.0
        self.pulse = 0.0
        self.flash = 0.0
        self.next_bolt = random.uniform(2.0, 5.0) if self.lightning_range else 999.0
        self.bolt: list[tuple[int, int]] = []
        self.dark = pygame.Surface((VIEW_W, VIEW_H), pygame.SRCALPHA)
        self.cone_layer = pygame.Surface((VIEW_W, VIEW_H), pygame.SRCALPHA)
        self.weather_layer = pygame.Surface((VIEW_W, VIEW_H), pygame.SRCALPHA)
        self.rng = random.Random(900 + self.day)
        self.emit_t = 0.25

    # -- update --------------------------------------------------------
    def update(self, dt: float, scene, power: float, danger: float) -> None:
        self.t += dt
        self.power += (power - self.power) * min(1.0, dt * 2.4)
        self.danger += (danger - self.danger) * min(1.0, dt * 4.0)
        self.pulse = 0.5 + 0.5 * math.sin(self.t * (3.4 if self.day == 3 else 2.1))
        self.flash = max(0.0, self.flash - dt * 2.8)

        if self.lightning_range:
            self.next_bolt -= dt
            if self.next_bolt <= 0:
                low, high = self.lightning_range
                self.next_bolt = self.rng.uniform(low, high)
                self.flash = 1.0
                self.bolt = self._make_bolt()
                # Thunder follows the visual strike: close crack on day 3,
                # distant rumble behind the archive rain on day 2.
                if self.day == 3:
                    scene.sfx("thunder_near", 0.55)
                else:
                    scene.sfx("thunder_far", 0.34)
                scene.fx.shake.add(0.06, direction=math.pi / 2)

        if self.day == 3 and self.rng.random() < dt * 0.55:
            scene.fx.shake.add(0.012)
            sx = self.rng.uniform(0, VIEW_W)
            scene.fx.spark(sx + scene.camera.x, scene.camera.y + self.rng.uniform(0, 24),
                           S.AMBER_DIM, 2, 24, 0.4, 1)
            if self.rng.random() < 0.35:
                # Stressed hull shudders: low metal groan under the tremor.
                scene.sfx("hull_groan", 0.32)

        if scene.state == "play":
            self._emit(dt, scene)

    def _emit(self, dt: float, scene) -> None:
        """Spawn small world-space motes so rooms feel ventilated and damaged."""
        self.emit_t -= dt
        if self.emit_t > 0:
            return
        self.emit_t = {1: 0.20, 2: 0.13, 3: 0.07}[self.day]
        rng = self.rng
        cx, cy = scene.camera
        x = cx + rng.uniform(10, VIEW_W - 10)
        y = cy + rng.uniform(36, VIEW_H - 18)
        if self.day == 1:
            # cold dust drifting through the cleaned rooms
            scene.fx.particles.append(
                Particle(x, y, rng.uniform(-5, 5), rng.uniform(-4, 3),
                         rng.uniform(0.9, 1.9), S.STEEL_DARK, 1, drag=0.5)
            )
            if rng.random() < 0.16:
                scene.fx.smoke(x, y, 1, S.STEEL_DARK, 4, 1.1)
        elif self.day == 2:
            # warm embers rising from the archive floor vents
            if rng.random() < 0.6:
                scene.fx.particles.append(
                    Particle(x, y + 6, rng.uniform(-4, 4), rng.uniform(-18, -8),
                             rng.uniform(0.6, 1.5), rng.choice((S.AMBER_DIM, S.AMBER)),
                             1, drag=0.7)
                )
            else:
                scene.fx.particles.append(
                    Particle(x, y, rng.uniform(-6, 6), rng.uniform(-5, 2),
                             rng.uniform(1.0, 2.2), S.STEEL_DARK, 1, drag=0.4)
                )
            if rng.random() < 0.22:
                scene.fx.smoke(x, y, 1, S.STEEL_DARK, 5, 1.2)
        else:
            # storm air: hot sparks near open hull damage
            scene.fx.particles.append(
                Particle(x, y + 8, rng.uniform(-14, 14), rng.uniform(-30, -9),
                         rng.uniform(0.35, 0.95),
                         rng.choice((S.AMBER_DIM, S.RED_DIM, S.AMBER)),
                         1, drag=0.9)
            )
            broken = [t for t in scene.tasks if t.kind in ("crack", "breach") and not t.done]
            if broken and rng.random() < 0.55:
                task = rng.choice(broken)
                scene.fx.spark(task.x + rng.uniform(-5, 5), task.y + rng.uniform(-7, 7),
                               S.AMBER, 2, 46, 0.34, 1)
            if rng.random() < 0.3:
                scene.fx.smoke(x, y, 1, S.STEEL_DARK, 7, 1.0)

    def _make_bolt(self) -> list[tuple[int, int]]:
        x = self.rng.randint(60, VIEW_W - 60)
        y = -4
        points = [(x, y)]
        while y < int(VIEW_H * 0.42):
            y += self.rng.randint(7, 16)
            x = max(10, min(VIEW_W - 10, x + self.rng.randint(-14, 14)))
            points.append((x, y))
        return points

    # -- drawing -------------------------------------------------------
    def draw(self, surf: pygame.Surface, scene, cx: int, cy: int,
             lights: list[tuple[float, float, int, tuple[int, int, int], int]],
             windows: list[pygame.Rect] = ()) -> None:
        # soft corner falloff is baked in before the grade so even the
        # darkest corner keeps the day's colour temperature
        surf.blit(_corner_mask(), (0, 0))
        # colour grade first, so every later glow sits on top of it
        surf.fill(self.tint, special_flags=pygame.BLEND_RGB_MULT)
        add = list(self.add)
        if self.day == 3:
            add[0] = min(255, add[0] + int(10 * self.pulse))
        surf.fill(tuple(add), special_flags=pygame.BLEND_RGB_ADD)

        self._draw_lights(surf, scene, cx, cy, lights)
        self._draw_windows(surf, cx, cy, windows)
        self._draw_weather(surf, cx, cy)
        self._draw_steam(surf, scene, cx, cy, windows)
        self._draw_lightning(surf)
        self._draw_edges(surf)

    def _draw_steam(self, surf, scene, cx: int, cy: int, windows) -> None:
        """Rising vent steam and window condensation (P1-6 atmosphere)."""
        wash = self.weather_layer
        wash.fill((0, 0, 0, 0))
        rooms = getattr(scene, "rooms", None) or {}
        for idx, (rid, rect) in enumerate(rooms.items()):
            inner = rect.inflate(-36, -36)
            if inner.width < 120:
                continue
            for j, frac in enumerate((0.2, 0.72)):
                vx = inner.x + int(inner.width * frac) - cx
                vy = inner.y + 16 - cy
                if vx < -30 or vx > VIEW_W + 30 or vy > VIEW_H + 30 or vy < -40:
                    continue
                for k in range(5):
                    age = (self.t * 0.35 + idx * 0.17 + j * 0.31 + k * 0.2) % 1.0
                    sx = vx + int(math.sin(self.t * 1.3 + k * 1.7 + idx) * (2 + age * 7))
                    sy = vy - int(age * 34)
                    a = int((1.0 - age) * (52 if self.day != 3 else 34))
                    if a <= 2:
                        continue
                    col = S.STEEL_MID if self.day != 3 else S.STEEL_DARK
                    if k % 2:
                        pygame.draw.line(wash, (*col, a), (sx, sy), (sx + 2, sy - 2), 1)
                    else:
                        wash.fill((*col, a), (sx, sy, 2, 2))
        # condensation droplets tracking down the cold bridge glass
        for world in windows:
            rect = pygame.Rect(int(world.x - cx), int(world.y - cy), world.w, world.h)
            if not rect.colliderect(surf.get_rect()):
                continue
            for i in range(7):
                dx = rect.x + 4 + int((i * 31) % max(1, rect.w - 8))
                dy = rect.y + 2 + int((i * 13 + self.t * (7 + i % 3)) % max(1, rect.h - 4))
                wash.fill((*S.CYAN_DIM, 90), (dx, dy, 1, 2))
                wash.fill((*S.STAR, 130), (dx, dy, 1, 1))
        surf.blit(wash, (0, 0))

    def _draw_windows(self, surf, cx: int, cy: int, windows) -> None:
        """Weather behind the bridge glass: calm stars, rain, then a storm."""
        if not windows:
            return
        for world in windows:
            rect = pygame.Rect(int(world.x - cx), int(world.y - cy), world.w, world.h)
            if not rect.colliderect(surf.get_rect()):
                continue
            surf.set_clip(rect)
            if self.day == 1:
                for i in range(6):
                    px = rect.x + int((i * 19 + self.t * 2.5) % max(1, rect.w - 1))
                    py = rect.y + 3 + (i * 5) % max(1, rect.h - 4)
                    surf.fill(S.STAR if i % 2 else S.STAR_DIM, (px, py, 1, 1))
            else:
                count = 20 if self.day == 3 else 11
                speed = 95 if self.day == 3 else 52
                slant = -2 if self.day == 3 else -1
                color = S.STAR if self.day == 3 else S.CYAN_DIM
                for i in range(count):
                    px = rect.x + int((i * 29 + self.t * speed * 0.55) % max(1, rect.w - 2))
                    py = rect.y + int((i * 17 + self.t * speed) % max(1, rect.h))
                    length = 3 if self.day == 3 else 2
                    pygame.draw.line(
                        surf, color,
                        (px, py), (px + slant, max(rect.y, py - length)), 1,
                    )
                if self.flash > 0.12:
                    overlay = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
                    overlay.fill((*S.STAR, int(110 * self.flash)))
                    surf.blit(overlay, rect.topleft)
                if self.day == 3 and self.flash > 0.4 and int(self.t * 9) % 3 == 0:
                    px = rect.x + int(self.t * 97) % max(1, rect.w)
                    py = rect.y + int(self.t * 53) % max(1, rect.h)
                    surf.fill(S.WHITE, (px, py, 1, 1))
            surf.set_clip(None)

    def _draw_lights(self, surf, scene, cx, cy, lights) -> None:
        alpha = int(self.dark_start + (self.dark_lit - self.dark_start) * self.power)
        if self.day == 3:
            alpha = int(alpha + 8 * self.pulse)
        self.dark.fill((0, 0, 0, max(0, min(255, alpha))))
        for i, (wx, wy, radius, _color, _strength) in enumerate(lights):
            x, y = int(wx - cx), int(wy - cy)
            if x < -radius or y < -radius or x > VIEW_W + radius or y > VIEW_H + radius:
                continue
            flicker = 1.0
            if self.day == 3:
                # occasional emergency-light stutter
                flicker = 0.35 if int(self.t * 5.0 + i * 3) % 29 == 0 else 1.0
            elif self.day == 2:
                # archive terminals breathe gently
                flicker = 0.93 + 0.07 * math.sin(self.t * 2.4 + i * 0.9)
            mask = shadow(radius)
            if flicker < 1.0:
                mask = mask.copy()
                mask.set_alpha(int(255 * flicker))
            self.dark.blit(mask, (x - radius, y - radius),
                           special_flags=pygame.BLEND_RGBA_SUB)
        surf.blit(self.dark, (0, 0))
        self._draw_cones(surf, cx, cy, lights)

        for i, (wx, wy, radius, color, strength) in enumerate(lights):
            x, y = int(wx - cx), int(wy - cy)
            if x < -radius or y < -radius or x > VIEW_W + radius or y > VIEW_H + radius:
                continue
            flicker = 0.35 if self.day == 3 and int(self.t * 5.0 + i * 3) % 29 == 0 else 1.0
            if self.day == 2:
                flicker = 0.93 + 0.07 * math.sin(self.t * 2.4 + i * 0.9)
            art.blit_glow(surf, x, y, min(104, radius), color, int(strength * flicker))
            art.blit_glow(surf, x, y, max(16, radius // 3), color, int(strength * 2.4 * flicker))
            if radius >= LAMP_RADIUS:
                # warm reflection pool thrown down onto the deck plates
                art.blit_glow(surf, x, y + 26, 30, color, int(strength * 0.55 * flicker))

    def _draw_cones(self, surf, cx: int, cy: int, lights) -> None:
        """Soft ceiling cones so work lights have direction, not just halos."""
        overlay = self.cone_layer
        overlay.fill((0, 0, 0, 0))
        gain = 0.55 + 0.65 * self.power
        for wx, wy, radius, color, _strength in lights:
            if radius < LAMP_RADIUS:
                continue
            x, y = int(wx - cx), int(wy - cy)
            if x < -66 or x > VIEW_W + 66 or y > VIEW_H + 16:
                continue
            flicker = 0.45 if self.day == 3 and int(self.t * 5.0 + wx) % 29 == 0 else 1.0
            for pad_top, pad_bottom, alpha in ((0, 0, 8), (7, 14, 6), (13, 28, 4), (20, 40, 2)):
                level = int(alpha * gain * flicker)
                if level <= 0:
                    continue
                points = [
                    (x - 12 + pad_top, y),
                    (x + 12 - pad_top, y),
                    (x + 54 - pad_bottom, y + 250),
                    (x - 54 + pad_bottom, y + 250),
                ]
                pygame.draw.polygon(overlay, (*color, level), points)
            # bright hot spot under the fixture plus a soft floor pool
            pygame.draw.ellipse(overlay, (*color, int(14 * gain * flicker)), (x - 13, y - 3, 26, 8))
            pygame.draw.ellipse(overlay, (*color, int(5 * gain * flicker)), (x - 40, y + 70, 80, 26))
        surf.blit(overlay, (0, 0))

    def _draw_weather(self, surf, cx: int, cy: int) -> None:
        if self.day == 1:
            for i in range(self.motes):
                x = int((i * 73 + self.t * (7 + i % 3) - cx * 0.2) % VIEW_W)
                y = int((i * 131 + self.t * (3 + i % 2) - cy * 0.12) % VIEW_H)
                surf.fill(S.STAR_DIM if i % 4 else S.CYAN_DIM, (x, y, 1, 1))
            # faint cool scan line sliding down the clean deck
            sy = int((self.t * 18.0) % VIEW_H)
            wash = self.weather_layer
            wash.fill((0, 0, 0, 0))
            pygame.draw.line(wash, (*S.CYAN_DIM, 16), (0, sy), (VIEW_W, sy), 1)
            surf.blit(wash, (0, 0))
        elif self.day == 2:
            for i in range(self.motes):
                x = int((i * 89 + self.t * (4 + i % 4) - cx * 0.16) % VIEW_W)
                y = int((i * 127 - self.t * (5 + i % 3) - cy * 0.1) % VIEW_H)
                surf.fill(S.AMBER_DIM if i % 3 else S.AMBER, (x, y, 1, 1))
            # memory-bus sparks: short amber ticks drifting toward the archive
            wash = self.weather_layer
            wash.fill((0, 0, 0, 0))
            for i in range(9):
                tx = int((i * 113 + self.t * (12 + i % 4) - cx * 0.25) % VIEW_W)
                ty = int((i * 61 - self.t * (8 + i % 3) - cy * 0.14) % VIEW_H)
                alpha = 60 + (i % 3) * 20
                pygame.draw.line(wash, (*S.AMBER, alpha), (tx, ty), (tx + 4 + i % 3, ty), 1)
                wash.fill((*S.AMBER_HOT, 110), (tx, ty, 1, 1))
            # slow archive sweep band
            band_y = int((self.t * 24.0) % (VIEW_H + 40)) - 20
            for k in range(3):
                pygame.draw.line(wash, (*S.AMBER_DIM, 8 - k * 2), (0, band_y + k), (VIEW_W, band_y + k), 1)
            surf.blit(wash, (0, 0))
        else:
            for i in range(self.motes):
                speed = 26 + (i % 5) * 9
                x = int((i * 67 + self.t * (5 + i % 3) - cx * 0.24) % VIEW_W)
                y = int((i * 113 + self.t * speed - cy * 0.18) % VIEW_H)
                color = S.RED_DIM if i % 3 else S.AMBER_DIM
                surf.fill(color, (x, y, 1, 1))
            for i in range(8):
                x = int((i * 149 + self.t * 3 - cx * 0.1) % VIEW_W)
                y = int((i * 83 + self.t * 11 - cy * 0.08) % VIEW_H)
                surf.fill(S.STEEL_DARK, (x, y, 1, 1))
            # emergency strobe sweeping the damaged deck
            wash = self.weather_layer
            wash.fill((0, 0, 0, 0))
            pulse = max(0.0, math.sin(self.t * 2.7))
            pulse = pulse ** 6
            if pulse > 0.08:
                sx = int((1.0 - pulse) * VIEW_W * 0.9)
                band_w = 54
                for k in range(band_w):
                    a = int(26 * pulse * (1.0 - k / band_w) ** 1.6)
                    if a > 0:
                        xx = min(VIEW_W - 1, sx + k)
                        pygame.draw.line(wash, (*S.RED, a), (xx, 22), (xx, VIEW_H - 30), 1)
                wash.fill((*S.RED, int(46 * pulse)), (0, 0, VIEW_W, 2))
            # drifting ash / smoke wisps
            for i in range(6):
                wx = int((i * 79 + self.t * 9 - cx * 0.3) % VIEW_W)
                wy = int((i * 97 + self.t * 17 - cy * 0.2) % (VIEW_H - 40)) + 22
                pygame.draw.line(wash, (*S.STEEL_DARK, 42), (wx, wy), (wx + 3, wy + 1), 1)
            surf.blit(wash, (0, 0))

    def _draw_lightning(self, surf) -> None:
        if self.flash <= 0:
            return
        overlay = pygame.Surface((VIEW_W, VIEW_H), pygame.SRCALPHA)
        alpha = int(70 * self.flash)
        overlay.fill((*S.STAR, alpha))
        surf.blit(overlay, (0, 0))
        if self.bolt and self.flash > 0.35:
            pygame.draw.lines(surf, S.CYAN_DIM, False, self.bolt, 2)
            pygame.draw.lines(surf, S.WHITE, False, self.bolt, 1)

    def _draw_edges(self, surf) -> None:
        alarm = 0.0
        if self.day == 3:
            alarm = 24 + 36 * self.pulse
        danger = self.danger * (60 + 90 * self.pulse)
        alpha = int(min(180, max(alarm, danger)))
        if alpha <= 0:
            return
        mask = _edge_mask()
        mask.set_alpha(alpha)
        surf.blit(mask, (0, 0))
