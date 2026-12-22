"""Close-up interactive repairs for the station shifts.

The station world keeps its logical viewport pixel look; opening a repair
dims the station and puts a large, readable workbench on the 640x360 canvas.
Three mini-games live here:

* ``weld``  - trace a crack with a torch, watching the heat gauge;
* ``panel`` - sweep dust off a solar panel cell by cell;
* ``valve`` - hold the airlock pressure inside the green band.

All three are deterministic for a given task, so they can be tested
headlessly.
"""
from __future__ import annotations

import math
import random

import pygame

from . import art
from . import font
from . import settings as S

# Canvas-space workbench rectangle.  Gameplay coordinates (cursor, weld
# points, dust blobs, sparks) stay relative to this area, while the mouse is
# already delivered to the scene in canvas space via App.window_to_canvas.
AREA = pygame.Rect(110, 38, 420, 190)
WELD_SEGMENTS = 10
CURSOR_SPEED = 173.0
WELD_RATE = 1.35
HEAT_CAPACITY = 70.0
HEAT_RATE = 34.0
COOL_RATE = 46.0
OVERHEAT_COOL = 55.0
CLEAN_RATE = 2.2
WIND_INTERVAL = 5.2
WIND_AMOUNT = 0.16
START_GRACE = 0.28
PRESSURE_UP = 44.0
PRESSURE_DOWN = 30.0
PRESSURE_BAND = (52.5, 69.5)
PRESSURE_RUPTURE = 94.0
PRESSURE_LOW = 34.0
LOCK_TIME = 1.15
LOCKS = 3


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _mix(a, b, k: float):
    k = _clamp(k, 0.0, 1.0)
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def _point_segment_distance(px, py, ax, ay, bx, by) -> float:
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = _clamp(((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy), 0.0, 1.0)
    return math.hypot(px - (ax + dx * t), py - (ay + dy * t))


class FocusRepair:
    """One interactive repair session attached to a station task."""

    def __init__(self, scene, task):
        self.scene = scene
        self.task = task
        self.mode = "weld" if task.kind in ("crack", "breach") else "panel"
        if task.kind == "airlock":
            self.mode = "valve"
        if self.mode == "panel":
            self.title = "ОЧИСТКА ПАНЕЛИ"
        elif self.mode == "valve":
            self.title = "ШЛЮЗ — ДАВЛЕНИЕ"
        elif task.kind == "breach":
            self.title = "ЗАВАРКА ПРОБОИНЫ"
        else:
            self.title = "СВАРКА ТРЕЩИНЫ"
        self.t = 0.0
        self.intro = 0.0
        self.heat = 0.0
        self.overheated = False
        self.holding = False
        self.welding = False
        self.cleaning = False
        self.done = False
        self.applied = False
        self.ready = False
        self.done_t = 0.0
        self.flash = 0.0
        self.message = ""
        self.message_t = 0.0
        self.sfx_t = 0.0
        self.hot_warn_t = 0.0
        self.valve_warn_t = 0.0
        self.wind_t = WIND_INTERVAL
        self.pressure = 20.0
        self.locks = 0
        self.lock_t = 0.0
        self.lock_flash = 0.0
        self.sparks: list[list[float]] = []

        rng = random.Random(int(task.x) * 131 + int(task.y) * 17 + len(task.kind))
        w, h = AREA.w, AREA.h
        initial = 0.0
        if task.need > 0:
            initial = _clamp(task.progress / task.need, 0.0, 1.0)

        if self.mode == "weld":
            segments = 12 if task.kind == "breach" else WELD_SEGMENTS
            self.points: list[tuple[float, float]] = []
            for i in range(segments + 1):
                x = 8 + (w - 16) * i / segments
                y = h * 0.5 + math.sin(i * 1.15) * h * 0.15 + rng.uniform(-6.0, 6.0)
                self.points.append((x, y))
            self.values: list[float] = [0.0] * segments
            filled = initial * segments
            for i in range(segments):
                self.values[i] = _clamp(filled - i, 0.0, 1.0)
            self.cursor = pygame.Vector2(10, h * 0.5)
        elif self.mode == "valve":
            self.locks = int(initial * LOCKS)
            self.lock_t = _clamp(initial * LOCKS - self.locks, 0.0, 1.0) * LOCK_TIME
            self.cursor = pygame.Vector2(w * 0.5, h * 0.5)
        else:
            self.blobs: list[dict] = []
            cols, rows = 4, 3
            for row in range(rows):
                for col in range(cols):
                    x = 22 + (w - 44) * col / (cols - 1) + rng.uniform(-7.0, 7.0)
                    y = 18 + (h - 36) * row / (rows - 1) + rng.uniform(-6.0, 6.0)
                    radius = rng.choice((8, 9, 10))
                    motes = [
                        (rng.randint(-radius + 2, radius - 2), rng.randint(-radius + 2, radius - 2))
                        for _ in range(9)
                    ]
                    self.blobs.append({
                        "x": x, "y": y, "r": radius, "clean": 0.0, "motes": motes,
                    })
            total = len(self.blobs)
            cleared = initial * total
            for i, blob in enumerate(self.blobs):
                blob["clean"] = _clamp(cleared - i, 0.0, 1.0)
            self.cursor = pygame.Vector2(w * 0.25, h * 0.5)

    # -- state ---------------------------------------------------------
    @property
    def overall(self) -> float:
        if self.mode == "weld":
            return sum(self.values) / len(self.values)
        if self.mode == "valve":
            if self.locks >= LOCKS:
                return 1.0
            return _clamp((self.locks + self.lock_t / LOCK_TIME) / LOCKS, 0.0, 1.0)
        return sum(blob["clean"] for blob in self.blobs) / len(self.blobs)

    def _message(self, text: str, duration: float = 1.5) -> None:
        self.message = text
        self.message_t = duration

    def _spawn_sparks(self, x: float, y: float, count: int, color=S.AMBER, power: float = 55.0) -> None:
        for _ in range(count):
            angle = random.uniform(0, math.tau)
            speed = random.uniform(power * 0.35, power)
            self.sparks.append([
                x, y,
                math.cos(angle) * speed, math.sin(angle) * speed - random.uniform(4, 22),
                random.uniform(0.25, 0.55), color,
            ])

    def _complete(self) -> None:
        if self.done:
            return
        self.done = True
        self.done_t = 0.55
        self.flash = 1.0
        self.task.progress = self.task.need
        self.scene.fx.shake.add(0.22)
        self._spawn_sparks(AREA.w * 0.5, AREA.h * 0.5, 22, S.AMBER_HOT, 90.0)

    # -- update --------------------------------------------------------
    def update(self, dt: float, scene) -> None:
        self.t += dt
        self.intro = min(1.0, self.intro + dt * 5.0)
        self.flash = max(0.0, self.flash - dt * 2.6)
        self.lock_flash = max(0.0, self.lock_flash - dt * 1.8)
        self.message_t = max(0.0, self.message_t - dt)
        self._update_particles(dt)
        if self.done:
            self.done_t -= dt
            if self.done_t <= 0:
                self.ready = True
            return

        keys = scene.keys
        mx = int(bool(keys.get("aim_right") or keys.get("right"))) - int(
            bool(keys.get("aim_left") or keys.get("left"))
        )
        my = int(bool(keys.get("aim_down") or keys.get("down"))) - int(
            bool(keys.get("aim_up") or keys.get("up"))
        )
        moving = bool(mx or my)
        mouse = scene.focus_mouse()
        if mouse is not None and not moving:
            self.cursor.update(mouse.x - AREA.x, mouse.y - AREA.y)
        if moving:
            step = pygame.Vector2(mx, my)
            step.scale_to_length(CURSOR_SPEED * dt)
            self.cursor += step
        self.cursor.x = _clamp(self.cursor.x, 5, AREA.w - 5)
        self.cursor.y = _clamp(self.cursor.y, 5, AREA.h - 5)

        self.holding = self.t > START_GRACE and bool(
            keys.get("interact") or keys.get("fire")
        )
        self.welding = False
        self.cleaning = False
        if self.mode == "weld":
            self._update_weld(dt)
        elif self.mode == "valve":
            self._update_valve(dt)
        else:
            self._update_panel(dt, scene)

        self.task.progress = self.overall * self.task.need
        if self.overall >= 0.999:
            self._complete()

    def _update_weld(self, dt: float) -> None:
        self.sfx_t = max(0.0, self.sfx_t - dt)
        self.hot_warn_t = max(0.0, self.hot_warn_t - dt)
        if self.overheated:
            self.heat = max(0.0, self.heat - COOL_RATE * dt)
            if self.heat <= OVERHEAT_COOL:
                self.overheated = False
                self._message("МЕТАЛЛ ОСТЫЛ", 0.9)
            return

        if self.holding:
            px, py = self.cursor.x, self.cursor.y
            for i in range(len(self.points) - 1):
                if self.values[i] >= 1:
                    continue
                ax, ay = self.points[i]
                bx, by = self.points[i + 1]
                if _point_segment_distance(px, py, ax, ay, bx, by) <= 9:
                    self.values[i] = min(1.0, self.values[i] + WELD_RATE * dt)
                    self.welding = True
                    if random.random() < dt * 30:
                        self._spawn_sparks(px, py, 1, S.AMBER_HOT, 45.0)
            if self.welding:
                self.heat = min(HEAT_CAPACITY, self.heat + HEAT_RATE * dt)
                if self.sfx_t <= 0:
                    # Torch arc crackle (replaces the old generic "hit" tick).
                    self.scene.sfx("torch_weld", 0.18)
                    self.sfx_t = random.uniform(0.12, 0.22)
                # Audible overheat warning once the gauge enters the red zone.
                if self.heat > HEAT_CAPACITY * 0.72 and self.hot_warn_t <= 0.0:
                    self.scene.sfx("torch_hot_warn", 0.42)
                    self.hot_warn_t = 0.42
                if self.heat >= HEAT_CAPACITY:
                    self._overheat()
        if not self.welding:
            self.heat = max(0.0, self.heat - COOL_RATE * dt)

    def _overheat(self) -> None:
        self.overheated = True
        self.flash = 1.0
        self._message("ПЕРЕГРЕВ — ОТПУСТИ", 1.6)
        self.scene.fx.shake.add(0.18, direction=random.uniform(0.0, math.tau))
        # Seam rupture has its own torch blow-out cue, not the hull "hurt".
        self.scene.sfx("torch_rupture", 0.55)
        px, py = self.cursor.x, self.cursor.y
        self._spawn_sparks(px, py, 14, S.RED, 80.0)
        for i in range(len(self.points) - 1):
            if self.values[i] < 1:
                ax, ay = self.points[i]
                bx, by = self.points[i + 1]
                if _point_segment_distance(px, py, ax, ay, bx, by) <= 12:
                    self.values[i] = max(0.0, self.values[i] - 0.3)
                    break

    def _update_panel(self, dt: float, scene) -> None:
        self.sfx_t = max(0.0, self.sfx_t - dt)
        self.wind_t -= dt
        if self.wind_t <= 0:
            self.wind_t = WIND_INTERVAL
            candidates = [b for b in self.blobs if 0.0 < b["clean"] < 1.0]
            if candidates:
                for blob in random.sample(candidates, min(2, len(candidates))):
                    blob["clean"] = max(0.0, blob["clean"] - WIND_AMOUNT)
                self._message("ВЕТЕР ПОДНИМАЕТ ПЫЛЬ", 1.2)
                # Wind carries dust back onto cleaned cells: its own cue.
                scene.sfx("dust_return", 0.42)
                for _ in range(6):
                    self._spawn_sparks(
                        random.uniform(10, AREA.w - 10),
                        random.uniform(8, AREA.h - 8),
                        1, S.STEEL_MID, 22.0,
                    )

        if not self.holding:
            return
        px, py = self.cursor.x, self.cursor.y
        for blob in self.blobs:
            if blob["clean"] >= 1:
                continue
            if math.hypot(px - blob["x"], py - blob["y"]) <= blob["r"] + 7:
                blob["clean"] = min(1.0, blob["clean"] + CLEAN_RATE * dt)
                self.cleaning = True
                if random.random() < dt * 12:
                    self._spawn_sparks(
                        blob["x"] + random.uniform(-6, 6),
                        blob["y"] + random.uniform(-6, 6),
                        1, S.STEEL_MID, 20.0,
                    )
        if self.cleaning and self.sfx_t <= 0:
            # Brush strokes across the dusty cells.
            scene.sfx("brush", 0.22)
            self.sfx_t = random.uniform(0.28, 0.42)

    def _update_valve(self, dt: float) -> None:
        self.sfx_t = max(0.0, self.sfx_t - dt)
        self.valve_warn_t = max(0.0, self.valve_warn_t - dt)
        if self.holding:
            self.pressure = min(100.0, self.pressure + PRESSURE_UP * dt)
        else:
            self.pressure = max(0.0, self.pressure - PRESSURE_DOWN * dt)

        if self.pressure >= PRESSURE_RUPTURE:
            self._rupture()
            return

        low, high = PRESSURE_BAND
        if low <= self.pressure <= high:
            self.lock_t += dt
            if self.sfx_t <= 0:
                # Soft pressure hiss while the needle sits in the green band.
                self.scene.sfx("valve_pressure", 0.16)
                self.sfx_t = 0.6
            if random.random() < dt * 9:
                self._spawn_sparks(
                    AREA.w * 0.5 + random.uniform(-8, 8),
                    AREA.h * 0.5,
                    1, S.CYAN, 22.0,
                )
            if self.lock_t >= LOCK_TIME:
                self.locks = min(LOCKS, self.locks + 1)
                self.lock_t = 0.0
                self.lock_flash = 1.0
                # Three separate lock clicks: each lock has its own pitch.
                self.scene.sfx(f"airlock_lock_{self.locks}", 0.55)
                self._message(f"ЗАМОК {self.locks}/{LOCKS}", 0.9)
        elif self.pressure < PRESSURE_LOW:
            self.lock_t = max(0.0, self.lock_t - dt * 0.7)
            if self.valve_warn_t <= 0.0:
                self.scene.sfx("valve_low", 0.4)
                self.valve_warn_t = 0.9

    def _rupture(self) -> None:
        self.pressure = 18.0
        self.lock_t = 0.0
        self.flash = 0.9
        self.lock_flash = 1.0
        self._message("КЛАПАН СОРВАЛО — ДАВЛЕНИЕ СБРОШЕНО", 1.8)
        self.scene.fx.shake.add(0.25, direction=math.pi / 2)
        # Valve burst is distinct from torch rupture and generic hurt.
        self.scene.sfx("valve_burst", 0.6)
        self._spawn_sparks(AREA.w * 0.55, AREA.h * 0.4, 18, S.RED, 90.0)

    def _update_particles(self, dt: float) -> None:
        kept = []
        for p in self.sparks:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[3] += 90 * dt
            p[4] -= dt
            if p[4] > 0:
                kept.append(p)
        self.sparks = kept

    # -- drawing -------------------------------------------------------
    def draw(self, surf: pygame.Surface, scene, shade: bool = True) -> None:
        if shade:
            dim = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            dim.fill((*S.VOID, 64 + int(38 * self.intro)))
            surf.blit(dim, (0, 0))

        sx, sy = scene.fx.shake.offset
        sx //= 2
        sy //= 2
        slide = int((1.0 - self.intro) * 18)
        outer = pygame.Rect(
            AREA.x - 12 + sx,
            AREA.y - 18 + sy + slide,
            AREA.w + 24,
            AREA.h + 30,
        )
        area = pygame.Rect(AREA.x + sx, AREA.y + sy + slide, AREA.w, AREA.h)
        accent = S.AMBER if self.mode == "weld" else S.CYAN

        pygame.draw.rect(surf, S.DEEP, outer)
        pygame.draw.rect(surf, S.INK, outer, 2)
        pygame.draw.rect(surf, accent, outer, 1)
        pygame.draw.rect(surf, S.INK, area)
        pygame.draw.rect(surf, S.STEEL_DARK, area, 1)
        # corner bolts, so the close-up reads as part of the station
        for corner in (
            (outer.x + 4, outer.y + 4), (outer.right - 6, outer.y + 4),
            (outer.x + 4, outer.bottom - 6), (outer.right - 6, outer.bottom - 6),
        ):
            pygame.draw.rect(surf, S.STEEL_MID, (corner[0], corner[1], 2, 2))

        font.draw(surf, self.title, outer.x + 2, outer.y + 2, accent, 1, shadow=S.INK)
        percent = int(self.overall * 100)
        if self.mode == "weld":
            label = f"ШОВ {percent}%"
        elif self.mode == "valve":
            label = f"ЗАМОК {self.locks}/{LOCKS}"
        else:
            label = f"ЧИСТО {percent}%"
        font.draw(surf, label, outer.right - 2, outer.y + 2, S.WHITE, 1, "right", shadow=S.INK)

        surf.set_clip(area)
        if self.mode == "weld":
            self._draw_weld(surf, area)
        elif self.mode == "valve":
            self._draw_valve(surf, area)
        else:
            self._draw_panel(surf, area)
        for p in self.sparks:
            color = p[5]
            x, y = int(area.x + p[0]), int(area.y + p[1])
            surf.fill(color, (x, y, 1, 1))
        surf.set_clip(None)

        if self.mode == "weld":
            label = "ЖАР"
            bar = pygame.Rect(area.x + 24, area.bottom + 5, 126, 4)
            pygame.draw.rect(surf, S.INK, bar)
            heat_color = S.RED if self.heat > HEAT_CAPACITY * 0.72 else S.AMBER
            pygame.draw.rect(
                surf, heat_color,
                (bar.x, bar.y, int(bar.w * self.heat / HEAT_CAPACITY), bar.h),
            )
            pygame.draw.line(
                surf, S.RED_DIM,
                (bar.x + int(bar.w * 0.72), bar.y - 1),
                (bar.x + int(bar.w * 0.72), bar.bottom),
                1,
            )
            font.draw(surf, label, area.x, bar.y - 2, S.STEEL, 1)
            font.draw(surf, f"{int(round(self.heat / HEAT_CAPACITY * 100))}", bar.right + 4, bar.y - 2, heat_color, 1)
        elif self.mode == "valve":
            label = "ДАВЛ"
            bar = pygame.Rect(area.x + 30, area.bottom + 5, 116, 4)
            pygame.draw.rect(surf, S.INK, bar)
            low, high = PRESSURE_BAND
            band = pygame.Rect(
                bar.x + int(bar.w * low / 100.0), bar.y,
                max(1, int(bar.w * (high - low) / 100.0)), bar.h,
            )
            pygame.draw.rect(surf, S.GREEN_DIM, band)
            color = self._pressure_color()
            pygame.draw.rect(
                surf, color,
                (bar.x, bar.y, int(bar.w * self.pressure / 100.0), bar.h),
            )
            font.draw(surf, label, area.x, bar.y - 2, S.STEEL, 1)
            font.draw(surf, f"{int(self.pressure)}", bar.right + 4, bar.y - 2, color, 1)
        else:
            label = "ПЫЛЬ"
            bar = pygame.Rect(area.x + 26, area.bottom + 5, 126, 4)
            pygame.draw.rect(surf, S.INK, bar)
            pygame.draw.rect(surf, S.CYAN, (bar.x, bar.y, int(bar.w * self.overall), bar.h))
            font.draw(surf, label, area.x, bar.y - 2, S.STEEL, 1)
            font.draw(surf, f"{int(self.overall * 100)}", bar.right + 4, bar.y - 2, S.CYAN, 1)

        if self.message_t > 0:
            if self.flash > 0.5 and not self.done:
                msg_color = S.RED
            elif self.mode == "valve":
                msg_color = S.GREEN
            else:
                msg_color = S.AMBER_HOT
            font.draw(
                surf, self.message, area.centerx, area.bottom + 12,
                msg_color, 1, "center", shadow=S.INK,
            )
        if self.mode == "valve":
            hint = "E / ЛКМ — ДЕРЖАТЬ ДАВЛЕНИЕ   ОТПУСТИ — СБРОС"
        else:
            hint = "E / ЛКМ — ДЕРЖАТЬ   МЫШЬ / СТРЕЛКИ — ИНСТРУМЕНТ"
        font.draw(surf, hint, S.WIDTH // 2, S.HEIGHT - 24, S.STEEL_MID, 1, "center")
        font.draw(surf, f"O2 {int(scene.oxygen)}", 8, S.HEIGHT - 12, S.CYAN_DIM, 1)
        font.draw(surf, f"КОРПУС {scene.player.hull}", 84, S.HEIGHT - 12, S.STEEL_MID, 1)
        font.draw(surf, "ESC — ВЫЙТИ", S.WIDTH - 8, S.HEIGHT - 12, S.STEEL_MID, 1, "right")

        if self.flash > 0:
            alpha = int(150 * self.flash)
            flash = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            flash.fill((*S.AMBER_HOT, alpha) if self.done else (*S.RED, alpha))
            surf.blit(flash, (0, 0))
        if self.done:
            font.draw(surf, "ГОТОВО", area.centerx, area.centery - 5, S.WHITE, 2, "center", shadow=S.INK)

    def _pressure_color(self):
        low, high = PRESSURE_BAND
        if low <= self.pressure <= high:
            return S.GREEN
        if self.pressure >= PRESSURE_RUPTURE - 6:
            return S.RED
        return S.AMBER

    def _draw_valve(self, surf: pygame.Surface, area: pygame.Rect) -> None:
        low, high = PRESSURE_BAND
        cx = area.x + 132
        cy = area.y + 112
        gauge_w = 26
        gauge_x = area.right - 68
        gauge = pygame.Rect(gauge_x, area.y + 24, gauge_w, area.h - 46)

        # main pipe running across the bench behind the wheel
        pipe_y = cy - 8
        pipe = pygame.Rect(area.x + 12, pipe_y, gauge.x - area.x - 28, 16)
        pygame.draw.rect(surf, S.INK, pipe)
        pygame.draw.rect(surf, S.STEEL_DARK, (pipe.x, pipe.y + 3, pipe.w, pipe.h - 6), 1)
        for x in range(pipe.x + 8, pipe.right - 6, 22):
            pygame.draw.rect(surf, S.STEEL_MID, (x, pipe.y + 5, 3, 6))
        # flanges where the pipe meets the wheel and the pressure column
        for fx in (pipe.x - 2, pipe.right - 4):
            pygame.draw.rect(surf, S.STEEL_DARK, (fx, pipe.y - 4, 8, pipe.h + 8))
            pygame.draw.rect(surf, S.STEEL_MID, (fx + 2, pipe.y - 2, 4, pipe.h + 4), 1)

        # three pressure locks above the wheel
        for i in range(LOCKS):
            x = cx + (i - 1) * 38
            y = area.y + 24
            active = i < self.locks
            if active:
                art.blit_glow(surf, x, y, 10, S.GREEN, 45)
            pygame.draw.circle(surf, S.INK, (x, y), 10)
            pygame.draw.circle(
                surf, S.GREEN if active else S.STEEL_DARK, (x, y), 10, 2,
            )
            if active:
                pygame.draw.circle(surf, S.GREEN, (x, y), 5)
            elif i == self.locks and self.lock_t > 0:
                pygame.draw.circle(surf, S.STEEL, (x, y), 2 + int(4 * self.lock_t / LOCK_TIME))
            # short stem down towards the wheel
            pygame.draw.line(surf, S.STEEL_DARK, (x, y + 10), (x, y + 16), 1)

        # broad valve wheel
        spin = self.t * (2.6 if self.holding else 0.5)
        pygame.draw.circle(surf, S.INK, (cx, cy), 40)
        pygame.draw.circle(surf, S.STEEL_MID, (cx, cy), 38, 3)
        pygame.draw.circle(surf, S.STEEL_DARK, (cx, cy), 28, 1)
        for i in range(4):
            angle = spin + i * math.pi / 2
            x2 = cx + math.cos(angle) * 34
            y2 = cy + math.sin(angle) * 34
            pygame.draw.line(surf, S.STEEL, (cx, cy), (int(x2), int(y2)), 3)
            cap_x, cap_y = int(cx + math.cos(angle) * 34), int(cy + math.sin(angle) * 34)
            pygame.draw.circle(surf, S.STEEL_MID, (cap_x, cap_y), 3)
        pygame.draw.circle(surf, S.AMBER if self.holding else S.STEEL_MID, (cx, cy), 7)
        pygame.draw.circle(surf, S.INK, (cx, cy), 3)

        # tall pressure column on the right
        pygame.draw.rect(surf, S.INK, gauge)
        band_rect = pygame.Rect(
            gauge.x,
            gauge.bottom - int(gauge.h * high / 100.0),
            gauge.w,
            max(1, int(gauge.h * (high - low) / 100.0)),
        )
        pygame.draw.rect(surf, S.GREEN_DIM, band_rect)
        fill_h = int(gauge.h * self.pressure / 100.0)
        color = self._pressure_color()
        if fill_h > 0:
            pygame.draw.rect(
                surf, color,
                (gauge.x, gauge.bottom - fill_h, gauge.w, fill_h),
            )
        pygame.draw.rect(surf, S.STEEL_MID, gauge, 1)
        pygame.draw.line(
            surf, S.GREEN,
            (gauge.x - 2, band_rect.y), (gauge.right + 2, band_rect.y), 1,
        )
        pygame.draw.line(
            surf, S.GREEN,
            (gauge.x - 2, band_rect.bottom), (gauge.right + 2, band_rect.bottom), 1,
        )
        zone = pygame.Rect(gauge.right + 4, band_rect.y, 4, band_rect.h)
        pygame.draw.rect(surf, S.GREEN_DIM, zone)
        pygame.draw.rect(surf, S.GREEN, zone, 1)
        rupture_y = gauge.bottom - int(gauge.h * PRESSURE_RUPTURE / 100.0)
        pygame.draw.line(
            surf, S.RED, (gauge.x - 4, rupture_y), (gauge.right + 4, rupture_y), 1,
        )
        font.draw(surf, "ДАВЛ", gauge.x - 1, gauge.y - 10, S.STEEL_MID, 1)
        pygame.draw.line(
            surf, S.WHITE, (gauge.x - 2, gauge.bottom - fill_h),
            (gauge.right + 2, gauge.bottom - fill_h), 1,
        )
        font.draw(
            surf, "ДЕРЖИ" if self.holding else "СБРОС",
            cx, area.bottom - 14, S.AMBER if self.holding else S.STEEL_MID, 1, "center",
        )

    def _draw_weld(self, surf: pygame.Surface, area: pygame.Rect) -> None:
        # Warm lit steel workbench: the close-up is part of the amber-lit
        # station, not a black void.  Lamp glow + heated plate texture give the
        # seam real contrast and saturation.
        surf.fill((54, 30, 12), area)
        art.blit_glow(surf, area.centerx, area.centery, 210, S.AMBER, 48 + int(14 * self.heat / HEAT_CAPACITY))
        art.blit_glow(surf, area.centerx, area.centery - 8, 104, S.AMBER_HOT, 34)
        for gx in range(area.x, area.right, 28):
            pygame.draw.line(surf, (96, 52, 18), (gx, area.y), (gx, area.bottom), 1)
        for gy in range(area.y, area.bottom, 28):
            pygame.draw.line(surf, (78, 42, 16), (area.x, gy), (area.right, gy), 1)
        # hot plate seams and rivets around the fracture
        for x in range(area.x + 12, area.right - 8, 42):
            surf.fill((140, 76, 24), (x, area.y + 8, 16, 2))
            surf.fill((140, 76, 24), (x, area.bottom - 10, 16, 2))
            surf.fill(S.STEEL_MID, (x + 4, area.y + 5, 2, 2))
            surf.fill(S.STEEL_MID, (x + 4, area.bottom - 7, 2, 2))
        for i in range(0, area.w, 9):
            pygame.draw.line(
                surf, (40, 24, 10),
                (area.x + i, area.y), (area.x + i - 18, area.bottom), 1,
            )
        for i in range(len(self.points) - 1):
            ax, ay = self.points[i]
            bx, by = self.points[i + 1]
            a = (int(area.x + ax), int(area.y + ay))
            b = (int(area.x + bx), int(area.y + by))
            value = self.values[i]
            if value <= 0:
                pygame.draw.line(surf, S.INK, a, b, 7)
                pygame.draw.line(surf, S.RED_DIM, a, b, 2)
                mx, my = (a[0] + b[0]) // 2, (a[1] + b[1]) // 2
                art.blit_glow(surf, mx, my, 10, S.RED, 34)
                pygame.draw.line(surf, S.RED, (mx - 2, my - 2), (mx + 2, my + 2), 1)
            else:
                mx, my = (a[0] + b[0]) // 2, (a[1] + b[1]) // 2
                color = _mix(S.RED, S.AMBER_HOT, value)
                art.blit_glow(surf, mx, my, 12 + int(16 * value), S.AMBER, int(30 + 80 * value))
                pygame.draw.line(surf, S.INK, a, b, 7)
                pygame.draw.line(surf, color, a, b, 3)
                if value > 0.25:
                    pygame.draw.line(surf, S.WHITE, a, b, 1)

        px, py = int(area.x + self.cursor.x), int(area.y + self.cursor.y)
        torch_color = S.RED if self.overheated else S.AMBER_HOT
        if self.welding:
            art.blit_glow(surf, px, py, 34, S.AMBER, 70)
            art.blit_glow(surf, px, py, 18, S.WHITE, 70)
            # radial welding sparks
            for i in range(10):
                ang = i * math.tau / 10 + self.t * 7.0
                dist = 8 + int((self.t * 60 + i * 5) % 22)
                surf.fill(S.AMBER_HOT if i % 2 else S.WHITE,
                          (px + int(math.cos(ang) * dist), py + int(math.sin(ang) * dist), 2, 2))
        art.blit_glow(surf, px, py, 16, torch_color, 80)
        pygame.draw.circle(surf, S.INK, (px, py), 5)
        pygame.draw.circle(surf, S.AMBER if not self.overheated else S.RED, (px, py), 3)
        if self.welding:
            pygame.draw.line(surf, S.WHITE, (px, py), (px + 8, py - 4), 2)
            pygame.draw.line(surf, S.WHITE, (px, py), (px + 4, py + 8), 2)
        pygame.draw.circle(surf, torch_color, (px, py), 9, 1)

    def _draw_panel(self, surf: pygame.Surface, area: pygame.Rect) -> None:
        cell_w = area.w / 4
        cell_h = area.h / 3
        for row in range(3):
            for col in range(4):
                cell = pygame.Rect(
                    int(area.x + col * cell_w) + 1,
                    int(area.y + row * cell_h) + 1,
                    int(cell_w) - 2,
                    int(cell_h) - 2,
                )
                pygame.draw.rect(surf, S.DEEP, cell)
                pygame.draw.rect(surf, S.CYAN_DARK, cell, 1)
                for i in range(2):
                    x = cell.x + 5 + i * 14
                    pygame.draw.line(surf, S.CYAN_DARK, (x, cell.centery - 4), (x, cell.centery + 4), 1)
                    pygame.draw.line(surf, S.CYAN_DARK, (x - 3, cell.centery), (x + 3, cell.centery), 1)

        for blob in self.blobs:
            x, y = int(area.x + blob["x"]), int(area.y + blob["y"])
            radius = blob["r"]
            clean = blob["clean"]
            base = _mix(S.STEEL_MID, S.CYAN_DARK, clean)
            pygame.draw.circle(surf, base, (x, y), radius)
            if clean > 0.25:
                pygame.draw.circle(
                    surf, _mix(S.STEEL, S.CYAN, clean), (x, y), max(2, radius - 3), 1,
                )
            if clean >= 1:
                art.blit_glow(surf, x, y, 5, S.CYAN, 45)
            else:
                left = int(len(blob["motes"]) * (1.0 - clean))
                for mx, my in blob["motes"][:left]:
                    surf.fill(S.STEEL, (x + mx, y + my, 1, 1))

        px, py = int(area.x + self.cursor.x), int(area.y + self.cursor.y)
        pygame.draw.rect(surf, S.INK, (px - 13, py - 4, 26, 9))
        pygame.draw.rect(surf, S.CYAN if not self.holding else S.WHITE, (px - 12, py - 3, 24, 7), 1)
        pygame.draw.line(surf, S.STEEL_MID, (px, py + 5), (px, py + 11), 2)
        if self.cleaning:
            pygame.draw.line(surf, S.CYAN_DIM, (px - 18, py), (px - 9, py), 1)
            pygame.draw.line(surf, S.CYAN_DIM, (px + 9, py), (px + 18, py), 1)
