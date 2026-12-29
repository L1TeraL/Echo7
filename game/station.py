"""The daytime station shift: a compact 2.5D third-person prototype.

One shift is a small four-room deck.  Soyka walks the station, picks up a
repair kit, cleans solar panels, carries charges, welds cracks and keeps the
oxygen flowing while SOVA talks her through it.

The scene is deliberately self-contained: it uses the same palette, font and
``Fx`` particles as the space game, but its movement, camera and combat are
built for walking rather than flying.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

import pygame

from . import art
from . import font
from . import frame as F
from . import progression
from . import settings as S
from . import station_art
from . import station_fx
from . import station_repair
from . import station_story
from . import voice_lines
from . import workshop as workshop_mod
from .fx import Fx
from .scenes import Scene, bar, dialogue_bottom_height, draw_dialogue_box, letterbox


# ---------------------------------------------------------------------------
# World geometry
# ---------------------------------------------------------------------------

# Native 640x360-field station deck.  The room layout is the original 2.5D
# plan scaled by K=5/3 into canvas pixels (1068x640 world), so the camera
# frames the same area the old 384x216 viewport showed, but every pixel is
# drawn 1:1 with no fractional upscale.  Entity sprite sizes stay unchanged.
SCALE = S.WORLD_SCALE
WORLD_W, WORLD_H = 1068, 640
VIEW_W, VIEW_H = S.WIDTH, S.HEIGHT
VIEW_SCALE_X = S.WIDTH / VIEW_W
VIEW_SCALE_Y = S.HEIGHT / VIEW_H
WALL = station_art.WALL

# Each day has its own deck.  Day 1 is the 2x2 tutorial layout; days 2 and 3
# use asymmetric partitions so the archive and the breached station read as
# different places while staying inside the same 1068x640 world.
_ROOM_DATA = {
    1: {
        "a": (0, 320, 534, 320),
        "b": (0, 0, 534, 320),
        "c": (534, 0, 534, 320),
        "d": (534, 320, 534, 320),
    },
    2: {
        "a": (0, 250, 367, 390),
        "b": (0, 0, 367, 250),
        "c": (367, 0, 701, 383),
        "d": (367, 383, 701, 257),
    },
    3: {
        "a": (0, 0, 417, 320),
        "b": (417, 0, 651, 320),
        "c": (0, 320, 650, 320),
        "d": (650, 320, 418, 320),
    },
    # Chapter 2 shifts (days 4-6).  Ids 1-3 above are never touched.
    4: {
        "a": (0, 270, 430, 370),
        "b": (0, 0, 430, 270),
        "c": (430, 0, 638, 360),
        "d": (430, 360, 638, 280),
    },
    5: {
        "a": (0, 0, 480, 300),
        "b": (480, 0, 588, 300),
        "c": (0, 300, 560, 340),
        "d": (560, 300, 508, 340),
    },
    6: {
        "a": (0, 0, 400, 640),
        "b": (400, 0, 668, 300),
        "c": (400, 300, 334, 340),
        "d": (734, 300, 334, 340),
    },
}

_DOOR_DATA = {
    1: [
        ("a", "b", (230, 280, 73, 80)),
        ("b", "c", (493, 123, 80, 73)),
        ("c", "d", (763, 280, 73, 80)),
        ("a", "d", (493, 443, 80, 73)),
    ],
    2: [
        ("a", "b", (130, 213, 80, 73)),
        ("b", "c", (330, 93, 73, 80)),
        ("c", "d", (680, 347, 80, 73)),
        ("a", "d", (330, 490, 73, 80)),
    ],
    3: [
        ("a", "b", (380, 103, 73, 80)),
        ("a", "c", (147, 283, 80, 73)),
        ("b", "d", (820, 283, 80, 73)),
        ("c", "d", (613, 477, 73, 80)),
    ],
    4: [
        ("a", "b", (200, 232, 80, 76)),
        ("b", "c", (390, 100, 80, 73)),
        ("c", "d", (640, 324, 80, 73)),
        ("a", "d", (390, 450, 80, 80)),
    ],
    5: [
        ("a", "b", (440, 110, 80, 73)),
        ("a", "c", (200, 264, 80, 73)),
        ("b", "d", (780, 264, 80, 73)),
        ("c", "d", (520, 450, 80, 73)),
    ],
    6: [
        ("a", "b", (360, 100, 80, 73)),
        ("a", "c", (360, 450, 80, 80)),
        ("b", "c", (520, 264, 80, 73)),
        ("c", "d", (694, 470, 80, 73)),
    ],
}

_START_DATA = {
    1: (267.0, 533.0),
    2: (93.0, 575.0),
    3: (67.0, 267.0),
    4: (120.0, 540.0),
    5: (130.0, 140.0),
    6: (110.0, 540.0),
}

# Chapter 2 shifts borrow the visual theme of an existing deck while keeping
# their own geometry and plans.
_DAY_THEME = {1: 1, 2: 2, 3: 3, 4: 1, 5: 3, 6: 2}
STATION_DAYS = tuple(range(1, 7))


def theme_for_day(day: int) -> int:
    return _DAY_THEME.get(int(day), 1)


def _scaled_plan(plan: "DayPlan") -> "DayPlan":
    """Convert a plan authored in the old 640x384 logical grid to native px."""
    for task in plan.tasks:
        task.x *= SCALE
        task.y *= SCALE
    plan.enemies = {
        room: [(kind, x * SCALE, y * SCALE) for kind, x, y in items]
        for room, items in plan.enemies.items()
    }
    plan.shards = [(x * SCALE, y * SCALE) for x, y in plan.shards]
    for log in plan.logs:
        log.x *= SCALE
        log.y *= SCALE
    return plan


@dataclass
class StationGeometry:
    day: int
    rooms: dict[str, pygame.Rect]
    doors: list[tuple[str, str, pygame.Rect]]
    player_start: tuple[float, float]
    inner: dict[str, pygame.Rect] = field(init=False)
    door_rects: list[pygame.Rect] = field(init=False)
    walk_rects: list[pygame.Rect] = field(init=False)

    def __post_init__(self) -> None:
        self.inner = {
            rid: rect.inflate(-WALL * 2, -WALL * 2)
            for rid, rect in self.rooms.items()
        }
        self.door_rects = [
            rect.inflate(20, 20) for _a, _b, rect in self.doors
        ]
        self.walk_rects = list(self.inner.values())


def _build_geometry(day: int) -> StationGeometry:
    rooms = {
        rid: pygame.Rect(bounds)
        for rid, bounds in _ROOM_DATA[day].items()
    }
    doors = [
        (a, b, pygame.Rect(bounds))
        for a, b, bounds in _DOOR_DATA[day]
    ]
    return StationGeometry(day, rooms, doors, _START_DATA[day])


GEOMETRIES = {day: _build_geometry(day) for day in STATION_DAYS}


def geometry_for(day: int) -> StationGeometry:
    day = int(day)
    if day not in GEOMETRIES:
        day = 1
    return GEOMETRIES[day]


# Day 1 aliases kept for older callers and tests.
ROOMS = GEOMETRIES[1].rooms
DOORS = GEOMETRIES[1].doors
INNER = GEOMETRIES[1].inner
DOOR_RECTS = GEOMETRIES[1].door_rects
WALK_RECTS = GEOMETRIES[1].walk_rects
PLAYER_START = GEOMETRIES[1].player_start


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------

@dataclass
class Task:
    kind: str
    room: str
    x: float
    y: float
    need: float = 0.0
    label: str = ""
    armed: bool = False
    progress: float = 0.0
    done: bool = False
    filled: bool = False
    rewarded: bool = False

    @property
    def pos(self) -> pygame.Vector2:
        return pygame.Vector2(self.x, self.y)

    @property
    def sort_y(self) -> float:
        return self.y

    def draw(self, surf, ox, oy, t: float) -> None:
        x, y = self.x - ox, self.y - oy
        if self.kind == "kit":
            if not self.done:
                station_art.draw_kit(surf, x, y, t)
        elif self.kind == "crate":
            if not self.done:
                station_art.draw_crate(surf, x, y, t, armed=self.armed)
        elif self.kind == "socket":
            station_art.draw_socket(surf, x, y, self.done, t)
        elif self.kind == "panel":
            ratio = 1.0 if self.done else (self.progress / self.need if self.need else 0.0)
            station_art.draw_solar_panel(surf, x, y, ratio, t, active=not self.done)
        elif self.kind in ("crack", "breach"):
            if not self.done:
                ratio = self.progress / self.need if self.need else 0.0
                station_art.draw_crack(surf, x, y, ratio, t, breach=self.kind == "breach")
        elif self.kind == "console":
            active = self.done or self.progress > 0
            station_art.draw_console(surf, x, y, active, t, S.CYAN if self.room != "d" else S.AMBER)
        elif self.kind == "airlock":
            ratio = self.progress / self.need if self.need else 0.0
            station_art.draw_airlock(surf, x, y, t, ratio)
        elif self.kind == "core":
            station_art.draw_core(surf, x, y, t, active=self.done)
        elif self.kind in ("trace", "sample"):
            # Organic trace / sample vial (procedural, readable at 640x360).
            ix, iy = int(x), int(y)
            pulse = 0.5 + 0.5 * math.sin(t * 4.0 + ix * 0.05)
            if self.done:
                pygame.draw.circle(surf, S.CYAN_DIM, (ix, iy), 8, 1)
            else:
                col = S.MAGENTA if self.kind == "trace" else S.CYAN
                art.blit_glow(surf, ix, iy, 18, col, int(34 + 22 * pulse))
                for k in range(5):
                    a = t * 0.9 + math.tau * k / 5
                    r = 9 + 3 * pulse if self.kind == "trace" else 7
                    px = ix + int(math.cos(a) * r)
                    py = iy + int(math.sin(a) * r)
                    pygame.draw.circle(surf, S.AMBER_DIM if self.kind == "trace" else S.CYAN,
                                       (px, py), 3, 1)
                pygame.draw.circle(surf, S.WHITE if self.kind == "sample" else S.MAGENTA,
                                   (ix, iy), 3)
        if not self.done:
            station_art.draw_marker(surf, x, y - 18, t, S.AMBER)


@dataclass
class LogPoint:
    """An optional crew terminal; reading it never blocks the shift."""
    day: int
    room: str
    x: float
    y: float
    title: str
    lines: tuple[str, ...]
    reaction: str
    found: bool = False

    @property
    def pos(self) -> pygame.Vector2:
        return pygame.Vector2(self.x, self.y)

    @property
    def sort_y(self) -> float:
        return self.y

    def draw(self, surf, ox, oy, t: float) -> None:
        station_art.draw_log(surf, self.x - ox, self.y - oy, t, self.found)


@dataclass
class DayPlan:
    day: int
    tasks: list[Task]
    enemies: dict[str, list[tuple[str, float, float]]]
    shards: list[tuple[float, float]]
    o2: float
    logs: list[LogPoint]

    @property
    def final_task(self) -> Task:
        return self.tasks[-1]


def _enemy_squad(day: int, room: str, base: list[tuple[str, float, float]],
                 count: int) -> list[tuple[str, float, float]]:
    """Pad a room's enemy roster to ``count`` inside the room interior."""
    items = list(base)
    if len(items) >= count:
        return items[:count]
    bounds = _ROOM_DATA[day][room]
    inset = WALL * 2 + 30
    left = (bounds[0] + inset) / SCALE
    right = (bounds[0] + bounds[2] - inset) / SCALE
    top = (bounds[1] + inset) / SCALE
    bottom = (bounds[1] + bounds[3] - inset) / SCALE
    candidates: list[tuple[float, float]] = []
    for row in range(3):
        for col in range(3):
            x = left + (right - left) * (col + 0.5) / 3.0
            y = top + (bottom - top) * (row + 0.5) / 3.0
            candidates.append((x, y))
    kinds = [kind for kind, _x, _y in items]
    for x, y in candidates:
        if len(items) >= count:
            break
        if any(abs(x - ox) < 20.0 and abs(y - oy) < 20.0 for _k, ox, oy in items):
            continue
        if kinds:
            kind = kinds[len(items) % len(kinds)]
        else:
            kind = "spark" if (len(items) + day) % 3 == 0 else "dust"
        items.append((kind, x, y))
    if len(items) < count:
        # Defensive fallback: nudge extra spawns around the room centre.
        cx, cy = (left + right) * 0.5, (top + bottom) * 0.5
        while len(items) < count:
            i = len(items)
            items.append(("dust", cx + (i % 3 - 1) * 24.0, cy + (i // 3 - 1) * 24.0))
    return items


def build_plan(day: int) -> DayPlan:
    day = int(day)
    if day not in STATION_DAYS:
        day = 1
    if day >= 4:
        from .chapter2 import day_data
        return day_data.build_plan(day)
    if day == 1:
        tasks = [
            Task("kit", "a", 96, 300, label="РЕМКОМПЛЕКТ"),
            Task("panel", "b", 76, 78, need=1.5, label="ПАНЕЛЬ"),
            Task("panel", "b", 160, 78, need=1.5, label="ПАНЕЛЬ"),
            Task("panel", "b", 244, 78, need=1.5, label="ПАНЕЛЬ"),
            Task("crack", "c", 480, 80, need=2.6, label="ТРЕЩИНА"),
            Task("console", "d", 480, 300, label="РАСПРЕДЕЛЕНИЕ"),
        ]
        enemies = {
            "b": [("dust", 60, 132), ("dust", 250, 132)],
            "c": [("spark", 400, 132), ("dust", 560, 132)],
        }
        shards = [(270, 145)]
        o2 = 220.0
    elif day == 2:
        # Asymmetric archive deck: narrow cargo/turret column on the left,
        # a wide archive hall and a long shallow bridge on the right.
        tasks = [
            Task("kit", "a", 62, 315, label="РЕМКОМПЛЕКТ"),
            Task("crate", "a", 46, 250, armed=True, label="ЗАРЯД"),
            Task("crate", "a", 106, 250, armed=True, label="ЗАРЯД"),
            Task("crate", "a", 166, 250, armed=True, label="ЗАРЯД"),
            Task("socket", "b", 52, 72, label="ГНЕЗДО"),
            Task("socket", "b", 110, 72, label="ГНЕЗДО"),
            Task("socket", "b", 168, 72, label="ГНЕЗДО"),
            Task("crack", "c", 400, 72, need=2.6, label="ТРЕЩИНА"),
            Task("console", "c", 545, 155, need=4.0, label="ИМЕНА"),
            Task("console", "d", 430, 330, label="ЗАГРУЗКА"),
        ]
        enemies = {
            "a": [("dust", 120, 200)],
            "b": [("dust", 48, 118), ("dust", 172, 118)],
            "c": [("spark", 330, 140), ("spark", 565, 120)],
        }
        shards = [(600, 185)]
        o2 = 200.0
    else:
        # Breached deck: corridor and airlock bay on top, archive and a narrow
        # core room on the bottom, with the partitions offset at the middle.
        tasks = [
            Task("kit", "a", 72, 112, label="РЕМКОМПЛЕКТ"),
            Task("breach", "a", 180, 64, need=2.8, label="ПРОБОИНА"),
            Task("breach", "b", 560, 70, need=2.8, label="ПРОБОИНА"),
            Task("breach", "c", 320, 250, need=2.8, label="ПРОБОИНА"),
            Task("airlock", "b", 445, 96, need=5.0, label="ШЛЮЗ"),
            Task("console", "c", 250, 315, need=4.0, label="АРХИВ"),
            Task("core", "d", 515, 320, label="ЯДРО"),
        ]
        enemies = {
            "a": [("dust", 150, 140)],
            "b": [("dust", 310, 130), ("spark", 570, 140)],
            "c": [("spark", 80, 270), ("dust", 180, 232)],
        }
        shards = [(590, 240)]
        o2 = 175.0
    squad_size = day + 2  # dedicated shifts scale 3 / 4 / 5 enemies per room
    enemies = {
        room: _enemy_squad(day, room, enemies.get(room, []), squad_size)
        for room in ("a", "b", "c", "d")
    }
    logs = [
        LogPoint(
            day=day,
            room=info["room"],
            x=info["x"],
            y=info["y"],
            title=info["title"],
            lines=info["lines"],
            reaction=info["reaction"],
        )
        for info in (station_story.CREW_LOGS.get(day, {}),)
        if info
    ]
    return _scaled_plan(DayPlan(day, tasks, enemies, shards, o2, logs))


# ---------------------------------------------------------------------------
# Player
# ---------------------------------------------------------------------------

class Soyka:
    def __init__(self, x: float, y: float):
        self.pos = pygame.Vector2(x, y)
        self.vel = pygame.Vector2()
        self.max_hull = 100
        self.hull = 100
        self.invuln = 0.0
        self.dash_t = 0.0
        self.dash_cd = 0.0
        self.dash_dir = pygame.Vector2(0, 1)
        self.fire_t = 0.0
        self.muzzle = 0.0
        self.carrying = False
        self.flash = 0.0
        self.t = 0.0
        self.walk = 0.0
        self.moving = False
        self._dash_was_cooling = False
        self.facing = "down"
        self.aim = pygame.Vector2(0, 1)
        self.alive = True

    def hit(self, amount: int, scene: "DayShiftScene") -> None:
        if self.invuln > 0 or self.dash_t > 0 or not self.alive:
            return
        self.hull -= amount
        self.invuln = 0.9
        self.flash = 0.35
        scene.fx.shake.add(0.3)
        scene.fx.spark(self.pos.x, self.pos.y - 8, S.RED, 8, 70, 0.4, 1)
        scene.sfx("hurt")
        if self.hull <= 0:
            self.hull = 0
            self.alive = False
            scene.fail_day("КОРПУС СКАФАНДРА")

    def update(self, dt: float, scene: "DayShiftScene") -> None:
        self.t += dt
        self.carrying = scene.carrying
        self.invuln = max(0.0, self.invuln - dt)
        self.dash_cd = max(0.0, self.dash_cd - dt)
        self.fire_t = max(0.0, self.fire_t - dt)
        self.muzzle = max(0.0, self.muzzle - dt)
        self.flash = max(0.0, self.flash - dt)

        keys = scene.keys
        move = pygame.Vector2(
            (1 if keys.get("right") else 0) - (1 if keys.get("left") else 0),
            (1 if keys.get("down") else 0) - (1 if keys.get("up") else 0),
        )
        if move.length_squared() > 0:
            move = move.normalize()

        if keys.get("dash") and self.dash_cd <= 0 and self.dash_t <= 0:
            direction = move.copy()
            if direction.length_squared() == 0:
                direction = self.aim.copy()
            self.dash_dir = direction.normalize() if direction.length_squared() else pygame.Vector2(0, 1)
            self.dash_t = 0.13
            self.dash_cd = 1.0
            self.invuln = max(self.invuln, 0.28)
            scene.fx.spark(self.pos.x, self.pos.y - 12, S.CYAN, 10, 120, 0.3, 1)
            scene.sfx("dash")

        aim = scene.aim_vector()
        if aim.length_squared() > 0:
            self.aim = aim
        if abs(self.aim.x) > abs(self.aim.y):
            self.facing = "right" if self.aim.x > 0 else "left"
        else:
            self.facing = "down" if self.aim.y >= 0 else "up"

        if self.dash_t > 0:
            self.dash_t -= dt
            scene.try_move(self, self.dash_dir.x * 300 * SCALE * dt, self.dash_dir.y * 300 * SCALE * dt)
            scene.fx.trail(self.pos.x, self.pos.y - 12, S.CYAN_DIM, 1, 6, 0.25)
        else:
            speed = (62.0 if scene.carrying else 82.0) * SCALE
            self.vel = self.vel.move_towards(move * speed, 700 * SCALE * dt)
            scene.try_move(self, self.vel.x * dt, self.vel.y * dt)

        self.moving = move.length_squared() > 0 or self.dash_t > 0
        if self.moving:
            before_step = self.walk
            self.walk += dt * 11.0
            # Metal-deck footsteps tied to the walk cycle (heavier when
            # carrying a charge); no sound while dashing.
            if (
                self.dash_t <= 0
                and self.vel.length_squared() > 80.0
                and int(self.walk / 3.1) != int(before_step / 3.1)
            ):
                scene.sfx("step_metal_carry" if scene.carrying else "step_metal", 0.24)

        # Dash readiness chirp once the cooldown finishes.
        cooling = self.dash_cd > 0.0
        if self._dash_was_cooling and not cooling and self.alive:
            scene.sfx("dash_ready", 0.3)
        self._dash_was_cooling = cooling

        if keys.get("fire") and self.fire_t <= 0 and not scene.carrying:
            self.fire(scene)

    def fire(self, scene: "DayShiftScene") -> None:
        self.fire_t = 0.24
        self.muzzle = 0.07
        direction = self.aim.normalize() if self.aim.length_squared() else pygame.Vector2(0, -1)
        start = self.pos + direction * 11 + pygame.Vector2(0, -12)
        scene.bullets.append(StationBullet(start.x, start.y, direction.x * 330 * SCALE, direction.y * 330 * SCALE))
        scene.fx.spark(start.x, start.y, S.CYAN, 2, 64, 0.12, 1)
        scene.fx.shake.add(0.025)
        scene.sfx("shoot")

    @property
    def sort_y(self) -> float:
        return self.pos.y

    def draw(self, surf, ox, oy, t: float) -> None:
        x, y = self.pos.x - ox, self.pos.y - oy
        station_art.draw_soyka(
            surf, x, y, self.facing,
            self.walk, self.moving, 0.0, self.flash, t,
            carrying=self.carrying, fire=self.muzzle,
        )
        if self.invuln > 0 and int(t * 16) % 2 == 0:
            art.blit_glow(surf, x, y - 10, 14, S.CYAN, 36)
            pygame.draw.circle(surf, S.CYAN, (int(x), int(y - 10)), 10, 1)
        if self.dash_t > 0 and int(t * 20) % 2 == 0:
            pygame.draw.arc(surf, S.CYAN_DIM, (int(x) - 12, int(y) - 22, 24, 24), 0.3, 2.2, 1)


# ---------------------------------------------------------------------------
# Projectiles and enemies
# ---------------------------------------------------------------------------

class StationBullet:
    __slots__ = ("pos", "vel", "life", "alive")

    def __init__(self, x: float, y: float, vx: float, vy: float):
        self.pos = pygame.Vector2(x, y)
        self.vel = pygame.Vector2(vx, vy)
        self.life = 1.1
        self.alive = True

    def update(self, dt: float, scene: "DayShiftScene") -> None:
        self.pos += self.vel * dt
        self.life -= dt
        if self.life <= 0 or not scene.walkable(self.pos.x, self.pos.y):
            self.alive = False

    def draw(self, surf, ox, oy, t: float = 0.0) -> None:
        x, y = self.pos.x - ox, self.pos.y - oy
        art.blit_glow(surf, x, y, 8, S.CYAN, 52)
        tail_x, tail_y = x - self.vel.x * 0.016 / SCALE, y - self.vel.y * 0.016 / SCALE
        pygame.draw.line(surf, S.CYAN_DARK, (x, y), (tail_x, tail_y), 1)
        tip_x, tip_y = x - self.vel.x * 0.008 / SCALE, y - self.vel.y * 0.008 / SCALE
        pygame.draw.line(surf, S.CYAN, (x, y), (tip_x, tip_y), 2)
        surf.fill(S.WHITE, (int(x) - 1, int(y) - 1, 2, 2))


class Bolt:
    __slots__ = ("pos", "vel", "life", "alive", "damage")

    def __init__(self, x: float, y: float, vx: float, vy: float, damage: int = 12):
        self.pos = pygame.Vector2(x, y)
        self.vel = pygame.Vector2(vx, vy)
        self.life = 3.0
        self.alive = True
        self.damage = damage

    def update(self, dt: float, scene: "DayShiftScene") -> None:
        self.pos += self.vel * dt
        self.life -= dt
        if self.life <= 0 or not scene.walkable(self.pos.x, self.pos.y):
            self.alive = False

    def draw(self, surf, ox, oy, t: float = 0.0) -> None:
        station_art.draw_bolt(surf, self.pos.x - ox, self.pos.y - oy, t)
        # short magenta trail behind the bolt
        tx, ty = self.pos.x - ox - self.vel.x * 0.026 / SCALE, self.pos.y - oy - self.vel.y * 0.026 / SCALE
        surf.fill(S.MAGENTA_DIM, (int(tx), int(ty), 1, 1))


class StationEnemy:
    def __init__(self, kind: str, x: float, y: float, day: int = 1):
        self.kind = kind
        self.pos = pygame.Vector2(x, y)
        self.t = random.uniform(0, 6)
        self.flash = 0.0
        self.dead = False
        self.fire_t = random.uniform(0.8, 2.2)
        self.melee_t = 0.0
        self.warned = False
        self.day = day
        if kind == "dust":
            self.hp = 1 + (1 if day >= 2 else 0)
            self.radius = 10
            self.speed = (30 + day * 4) * SCALE
        else:
            self.hp = 2 + (1 if day >= 3 else 0)
            self.radius = 11
            self.speed = (26 + day * 3) * SCALE

    @property
    def sort_y(self) -> float:
        return self.pos.y

    def damage(self, amount: int, scene: "DayShiftScene") -> None:
        if self.dead:
            return
        self.hp -= amount
        self.flash = 0.14
        if self.hp <= 0:
            self.dead = True
            scene.kill_enemy(self)

    def update(self, dt: float, scene: "DayShiftScene") -> None:
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        self.fire_t = max(0.0, self.fire_t - dt)
        self.melee_t = max(0.0, self.melee_t - dt)
        player = scene.player
        delta = player.pos - self.pos
        dist = delta.length()
        if self.kind == "dust":
            if dist < 260 * SCALE and dist > 1:
                direction = delta / dist
                wobble = math.sin(self.t * 3.0) * 0.35
                direction = direction.rotate(math.degrees(wobble))
                scene.try_move(self, direction.x * self.speed * dt, direction.y * self.speed * dt)
            if dist < 15 * SCALE and self.melee_t <= 0:
                self.melee_t = 1.1
                scene.sfx("dust_lunge", 0.4)
                player.hit(16, scene)
                scene.fx.spark(player.pos.x, player.pos.y - 10, S.RED, 5, 80, 0.3, 1)
        else:
            # Short audible charge-up before the spark fires (telegraph).
            if not self.warned and self.fire_t < 0.42 and dist < 210 * SCALE:
                self.warned = True
                scene.sfx("spark_warn", 0.45)
            if dist < 230 * SCALE and dist > 1:
                direction = delta / dist
                if dist > 78 * SCALE:
                    scene.try_move(self, direction.x * self.speed * dt, direction.y * self.speed * dt)
                elif dist < 48 * SCALE:
                    scene.try_move(self, -direction.x * self.speed * dt, -direction.y * self.speed * dt)
                else:
                    strafe = pygame.Vector2(-direction.y, direction.x)
                    scene.try_move(self, strafe.x * self.speed * 0.7 * dt, strafe.y * self.speed * 0.7 * dt)
                if self.fire_t <= 0 and dist < 210 * SCALE:
                    self.fire_t = max(1.4, 2.3 - self.day * 0.2)
                    self.warned = False
                    direction = delta.normalize()
                    scene.bolts.append(Bolt(
                        self.pos.x, self.pos.y,
                        direction.x * 92 * SCALE, direction.y * 92 * SCALE,
                        damage=12,
                    ))
                    scene.sfx("enemy_shoot", 0.35)

    def draw(self, surf, ox, oy, t: float) -> None:
        x, y = self.pos.x - ox, self.pos.y - oy
        warn = self.kind == "spark" and self.fire_t < 0.42
        if self.kind == "dust":
            station_art.draw_dustbug(surf, x, y, t, self.flash, warn=False)
        else:
            station_art.draw_spark(surf, x, y, t, self.flash, warn=warn)
        # small durability pips for tougher enemies
        if self.hp > 1:
            for i in range(self.hp):
                surf.fill(S.RED if self.kind == "spark" else S.STEEL_MID,
                          (int(x) - (self.hp - 1) + i * 2, int(y) - 14, 1, 1))


class ShardPickup:
    def __init__(self, x: float, y: float):
        self.pos = pygame.Vector2(x, y)
        self.alive = True

    @property
    def sort_y(self) -> float:
        return self.pos.y

    def draw(self, surf, ox, oy, t: float) -> None:
        station_art.draw_shard(surf, self.pos.x - ox, self.pos.y - oy, t)


# ---------------------------------------------------------------------------
# Scene
# ---------------------------------------------------------------------------

class DayShiftScene(Scene):
    def __init__(self, app, day: int, next_watch: int, briefing: bool = True):
        super().__init__(app)
        try:
            day = int(day)
        except (TypeError, ValueError):
            day = 1
        if day not in STATION_DAYS:
            day = 1
        self.day = day
        self.theme = theme_for_day(day)
        if day >= 4:
            from .chapter2 import day_data
            self._sd = day_data
        else:
            self._sd = station_story
        self.next_watch = next_watch
        self.geometry = geometry_for(self.day)
        self.rooms = self.geometry.rooms
        self.doors = self.geometry.doors
        self.inner = self.geometry.inner
        self.door_rects = self.geometry.door_rects
        self.walk_rects = self.geometry.walk_rects
        self.player_start = self.geometry.player_start
        self.plan = build_plan(self.day)
        self.tasks = self.plan.tasks
        self.final_task = self.plan.final_task
        self.player = Soyka(*self.player_start)
        self.day_hazards: list = []
        self.large_creatures: list = []
        if self.day >= 4:
            from .chapter2.day_entities import make_creatures
            self.day_hazards, self.large_creatures = make_creatures(self.day, self.geometry)
        self.enemies: list[StationEnemy] = []
        self.bullets: list[StationBullet] = []
        self.bolts: list[Bolt] = []
        self.shards = [ShardPickup(x, y) for x, y in self.plan.shards]
        self.logs = self.plan.logs
        self.reading: LogPoint | None = None
        self.carrying = False
        self.has_kit = False
        self.oxygen_max = self.plan.o2 * progression.station_stats(app.progress)["oxygen_mult"]
        self.oxygen = self.oxygen_max
        self.score = 0
        self.kills = 0
        self.sparks = 0
        self._sparks_banked = False
        self.collected_shards = 0
        self.choice = ""
        self.choice_index = 0

        self.state = "briefing" if briefing else "play"
        self.state_t = 0.0
        self.paused = False
        self.map_open = False
        self.elapsed = 0.0
        self.finished = False
        self.fail_reason = ""

        self.briefing_lines = list(self._sd.DAY_INTROS.get(self.day, ()))
        self.briefing_index = 0
        self.briefing_reveal = 0.0
        self.briefing_hold = 0.0

        self.radio_line: tuple[str, str] | None = None
        self.radio_t = 0.0
        self.radio_queue: list[tuple[str, str]] = []
        self.low_o2_warned = False
        # Runtime-only audio state for the shift.
        self._low_o2_active = False
        self._breath_t = 0.0
        self._log_audio_stage = 0
        self._log_audio_t = 0.0
        self._briefing_cued = -1
        self.hold_task: Task | None = None
        self.focus: station_repair.FocusRepair | None = None
        self.mouse_active = False
        self.workshop: workshop_mod.WorkshopPanel | None = None

        self.visited: set[str] = set()
        self.current_room = "a"
        self.room_banner = ""
        self.room_banner_t = 0.0
        self.camera = pygame.Vector2(
            _clamp(self.player_start[0] - VIEW_W / 2, 0, WORLD_W - VIEW_W),
            _clamp(self.player_start[1] - VIEW_H / 2, 0, WORLD_H - VIEW_H),
        )
        self.fx = Fx()
        self.atmo = station_fx.Atmosphere(self.theme)
        self.punch = 10
        self.bloom = 54
        self.keys: dict = {}
        self.view = pygame.Surface((VIEW_W, VIEW_H), 0, 32)
        self.fx_surface = pygame.Surface((WORLD_W, WORLD_H), pygame.SRCALPHA)
        self.map = station_art.build_map(
            self.rooms, self.doors, self.theme,
            story_day=self.day if self.day >= 4 else None,
        )
        self.scanlines = art.build_scanlines(S.WIDTH, S.HEIGHT, 2)
        self.scanlines.set_alpha(34)
        self.vignette = art.build_vignette()
        self.title = self._sd.DAY_TITLES[self.day]
        self.tagline = self._sd.DAY_TAGLINES[self.day]
        if not briefing:
            self.start_play()

    # -- flow ----------------------------------------------------------
    def on_enter(self) -> None:
        self.app.audio.music("station")
        self.app.audio.ambience(f"station_day{self.theme}")
        if self.state == "briefing" and self.briefing_lines:
            self._cue_briefing_line()

    def on_exit(self) -> None:
        stop = getattr(self.app.audio, "stop_voice", None)
        if callable(stop):
            stop()
        clear = getattr(self.app.audio, "clear_radio", None)
        if callable(clear):
            clear()

    def sfx(self, name: str, volume: float = 0.5) -> None:
        if name == "shoot":
            name = "shoot_rifle"
        self.app.audio.play(name, volume)

    def _cue_briefing_line(self) -> None:
        if not self.briefing_lines:
            return
        line = self.briefing_lines[min(self.briefing_index, len(self.briefing_lines) - 1)]
        self._briefing_cued = self.briefing_index
        cue = getattr(self.app.audio, "cue_dialogue_line", None)
        if callable(cue):
            cue(line.text, line.portrait)

    def _radio_started(self, text: str, who: str) -> None:
        cue = getattr(self.app.audio, "radio_cue", None)
        if callable(cue):
            cue(text, who, hold=self.radio_t)

    def _update_audio_state(self, dt: float) -> None:
        """Low-oxygen breathing (only when low!) and dash-ready chirp."""
        ratio = self.oxygen / max(1.0, self.oxygen_max)
        low = ratio <= 0.35
        if low:
            if not self._low_o2_active:
                self._low_o2_active = True
                self.sfx("o2_low", 0.5)
                self._breath_t = 1.2
            self._breath_t -= dt
            if self._breath_t <= 0.0:
                # Straining breath is audible only in the low-oxygen state
                # and spaced out; it is never a constant loop.
                self.sfx("breath_low", 0.42 if ratio > 0.15 else 0.52)
                self._breath_t = 2.3 if ratio > 0.15 else 1.45
        else:
            self._low_o2_active = False

    def add_sparks(self, amount: int, x: float | None = None,
                   y: float | None = None, show: bool = False) -> None:
        amount = max(0, int(amount or 0))
        if amount <= 0:
            return
        self.sparks += amount
        if show and x is not None and y is not None:
            self.fx.floater(x, y - 8, f"+{amount} ИСКР", S.AMBER, 0.7, 1)

    def start_play(self) -> None:
        self.state = "play"
        self.state_t = 0.0
        self.briefing_lines = []
        stop = getattr(self.app.audio, "stop_voice", None)
        if callable(stop):
            stop()
        clear = getattr(self.app.audio, "clear_radio", None)
        if callable(clear):
            clear()
        self.radio(self._sd.DAY_BARKS[self.day]["start"])
        self._enter_room("a")

    def advance_briefing(self) -> None:
        if not self.briefing_lines:
            self.start_play()
            return
        line = self.briefing_lines[self.briefing_index]
        if self.briefing_reveal < len(line.text):
            self.briefing_reveal = float(len(line.text))
            return
        if self.briefing_index + 1 >= len(self.briefing_lines):
            self.start_play()
            return
        self.briefing_index += 1
        self.briefing_reveal = 0.0
        self.briefing_hold = 0.0
        self.sfx("ui")
        self._cue_briefing_line()

    def fail_day(self, reason: str) -> None:
        if self.state in ("failed", "done"):
            return
        self.focus = None
        self.fail_reason = reason
        self.state = "failed"
        self.state_t = 0.0
        self.fx.flash = 1.0
        self.fx.flash_color = S.RED
        self.sfx("day_fail", 0.6)
        self.player.alive = False

    def finish_day(self, choice: str) -> None:
        if self.finished:
            return
        self.finished = True
        self.choice = choice
        self.state = "done"
        self.add_sparks(30)
        self.fx.flash = 0.6
        self.sfx("day_clear", 0.6)
        self.app.complete_day(self)

    # -- input ---------------------------------------------------------
    def build_keys(self) -> dict:
        held = self.app.held
        return {
            "left": pygame.K_a in held,
            "right": pygame.K_d in held,
            "up": pygame.K_w in held,
            "down": pygame.K_s in held,
            "aim_left": pygame.K_LEFT in held,
            "aim_right": pygame.K_RIGHT in held,
            "aim_up": pygame.K_UP in held,
            "aim_down": pygame.K_DOWN in held,
            "fire": bool(held & {pygame.K_SPACE, pygame.K_z}) or self._mouse_fire(),
            "dash": bool(held & {pygame.K_LSHIFT, pygame.K_RSHIFT}),
            "interact": pygame.K_e in held,
        }

    def _mouse_fire(self) -> bool:
        try:
            return bool(pygame.mouse.get_pressed()[0])
        except pygame.error:
            return False

    def aim_vector(self) -> pygame.Vector2:
        ax = (1 if self.keys.get("aim_right") else 0) - (1 if self.keys.get("aim_left") else 0)
        ay = (1 if self.keys.get("aim_down") else 0) - (1 if self.keys.get("aim_up") else 0)
        if ax or ay:
            return pygame.Vector2(ax, ay).normalize()
        try:
            focused = bool(pygame.mouse.get_focused())
        except pygame.error:
            focused = False
        if focused:
            mx, my = self._mouse_canvas()
            # Canvas cursor -> logical station viewport -> world coordinates.
            lx = mx / VIEW_SCALE_X
            ly = my / VIEW_SCALE_Y
            target = pygame.Vector2(lx + self.camera.x, ly + self.camera.y)
            delta = target - self.player.pos
            if delta.length() > 13:
                return delta.normalize()
        return pygame.Vector2(0, 0)

    def _mouse_canvas(self) -> tuple[float, float]:
        try:
            mx, my = pygame.mouse.get_pos()
            return self.app.window_to_canvas((mx, my))
        except (pygame.error, AttributeError, TypeError):
            return S.WIDTH / 2, S.HEIGHT / 2

    def focus_mouse(self) -> pygame.Vector2 | None:
        """Canvas-space mouse position, or None when the player uses keys."""
        if not self.mouse_active:
            return None
        try:
            if not pygame.mouse.get_focused():
                return None
        except pygame.error:
            return None
        x, y = self._mouse_canvas()
        return pygame.Vector2(x, y)

    def enter_focus(self, task: Task) -> None:
        if self.focus is not None or self.state != "play":
            return
        if self.room_has_live_enemies(task.room):
            self.radio("СНАЧАЛА УНИЧТОЖЬ ВРАГОВ В ОТСЕКЕ.")
            return
        self.focus = station_repair.FocusRepair(self, task)
        self.hold_task = None
        self.sfx("ui_big")
        self._message_hint(task)

    def _message_hint(self, task: Task) -> None:
        if task.kind == "panel":
            self.radio(station_story.FOCUS_HINTS["panel"])
        elif task.kind == "breach":
            self.radio(station_story.FOCUS_HINTS["breach"])
        elif task.kind == "airlock":
            self.radio(station_story.FOCUS_HINTS["airlock"])
        else:
            self.radio(station_story.FOCUS_HINTS["crack"])

    # -- workshop overlay ----------------------------------------------
    def can_open_workshop(self) -> bool:
        return (
            self.state in ("briefing", "choice", "failed")
            and not self.paused
            and self.focus is None
            and self.reading is None
        )

    @property
    def workshop_open(self) -> bool:
        return self.workshop is not None

    def open_workshop(self) -> bool:
        if not self.can_open_workshop() or self.workshop is not None:
            return False
        self.workshop = workshop_mod.WorkshopPanel(self.app, on_purchase=self._on_workshop_purchase)
        self.sfx("ui_confirm")
        return True

    def close_workshop(self) -> None:
        if self.workshop is not None:
            self.workshop = None
            stop = getattr(self.app.audio, "stop_preview", None)
            if callable(stop):
                stop()

    def _on_workshop_purchase(self, track: str, item_id: str) -> None:
        # Oxygen bought during the briefing applies to the current shift at
        # once; other station modules and ship/weapon purchases wait for the
        # next shift/watch.
        if self.state == "briefing" and track == "station" and item_id == "oxygen":
            mult = progression.station_stats(self.app.progress)["oxygen_mult"]
            self.oxygen_max = self.plan.o2 * mult
            self.oxygen = self.oxygen_max

    def handle_event(self, event) -> None:
        if self.workshop is not None:
            # The overlay owns all input while open; the shift underneath is
            # frozen and keeps its exact state for when the panel closes.
            if event.type == pygame.KEYDOWN:
                if self.workshop.handle_event(event) == "close":
                    self.close_workshop()
            return
        if event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            self.mouse_active = True
            return
        if event.type != pygame.KEYDOWN:
            return
        if self.focus is not None:
            if event.key == pygame.K_ESCAPE:
                self.focus = None
                self.sfx("ui_back")
            return
        if self.reading is not None:
            if event.key in (pygame.K_e, pygame.K_ESCAPE, pygame.K_SPACE,
                             pygame.K_RETURN, pygame.K_KP_ENTER):
                self.close_log()
            return
        if event.key == pygame.K_b and self.can_open_workshop():
            self.open_workshop()
            return
        if self.state == "briefing":
            if event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_z):
                self.advance_briefing()
            elif event.key == pygame.K_ESCAPE:
                self.start_play()
            return
        if self.state == "failed":
            if event.key in (pygame.K_r, pygame.K_RETURN, pygame.K_SPACE):
                self.app.retry_day(self.day, self.next_watch)
            elif event.key in (pygame.K_ESCAPE, pygame.K_q):
                self.app.quit_to_menu()
            return
        if self.state == "choice":
            if event.key in (pygame.K_LEFT, pygame.K_a):
                self.choice_index = (self.choice_index - 1) % 2
                self.sfx("ui")
            elif event.key in (pygame.K_RIGHT, pygame.K_d):
                self.choice_index = (self.choice_index + 1) % 2
                self.sfx("ui")
            elif event.key in (pygame.K_e, pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                options = self._sd.DAY_CHOICES[self.day]
                self.finish_day(options[self.choice_index][0])
            return
        if event.key in (pygame.K_ESCAPE, pygame.K_p):
            self.paused = not self.paused
            if self.paused:
                self.map_open = False
            set_paused = getattr(self.app.audio, "set_paused", None)
            if callable(set_paused):
                set_paused(self.paused)
            self.sfx("pause_in" if self.paused else "pause_out", 0.5)
            return
        if self.paused:
            if event.key == pygame.K_q:
                self.app.quit_to_menu()
            return
        if event.key == pygame.K_TAB:
            self.map_open = not self.map_open
            self.sfx("ui")
            return
        if event.key in (pygame.K_e,):
            self.interact()

    # -- movement helpers ----------------------------------------------
    def walkable(self, x: float, y: float) -> bool:
        for rect in self.walk_rects:
            if rect.collidepoint(x, y):
                return True
        for rect in self.door_rects:
            if rect.collidepoint(x, y):
                return True
        return False

    def try_move(self, obj, dx: float, dy: float) -> None:
        if self.walkable(obj.pos.x + dx, obj.pos.y):
            obj.pos.x += dx
        if self.walkable(obj.pos.x, obj.pos.y + dy):
            obj.pos.y += dy
        obj.pos.x = _clamp(obj.pos.x, 10, WORLD_W - 10)
        obj.pos.y = _clamp(obj.pos.y, 10, WORLD_H - 10)

    def _room_at(self, pos: pygame.Vector2) -> str | None:
        for rid, rect in self.inner.items():
            if rect.collidepoint(pos.x, pos.y):
                return rid
        return None

    # -- radio ---------------------------------------------------------
    def radio(self, text: str, who: str = "sova", duration: float | None = None) -> None:
        if self.radio_line is not None:
            # A HUD prompt may ask for the same bark every frame while the
            # player stands next to it; never queue duplicate copies.
            if self.radio_line == (text, who):
                return
            self.radio_queue.append((text, who))
            return
        self.radio_line = (text, who)
        self.radio_t = duration or max(2.6, len(text) * 0.06)
        self._radio_started(text, who)

    def _update_radio(self, dt: float) -> None:
        if self.radio_t > 0:
            self.radio_t -= dt
            if self.radio_t <= 0:
                self.radio_line = None
                if self.radio_queue:
                    text, who = self.radio_queue.pop(0)
                    self.radio_line = (text, who)
                    self.radio_t = max(2.6, len(text) * 0.06)
                    self._radio_started(text, who)
                else:
                    clear = getattr(self.app.audio, "clear_radio", None)
                    if callable(clear):
                        clear()

    def _enter_room(self, room: str | None) -> None:
        if room is None:
            return
        if room == self.current_room and room in self.visited:
            self.current_room = room
            return
        if room != self.current_room:
            # Pneumatic door slide whenever Soyka crosses into another room.
            if self.current_room is not None and self.visited:
                self.sfx("door_slide", 0.34)
            self.room_banner = self._sd.ROOM_LABELS[self.day].get(room, "")
            self.room_banner_t = 2.2
        self.current_room = room
        if room in self.visited:
            return
        self.visited.add(room)
        bark_key = self._sd.DAY_ROOM_BARKS[self.day].get(room)
        bark = self._sd.DAY_BARKS[self.day].get(bark_key) if bark_key else None
        if bark:
            self.radio(bark)
        hostiles = self.plan.enemies.get(room, [])
        for kind, x, y in hostiles:
            enemy = StationEnemy(kind, x, y, self.day)
            self.enemies.append(enemy)
            self.fx.spark(x, y, S.RED if kind == "dust" else S.CYAN, 6, 50, 0.35, 1)
        if hostiles:
            self.sfx("enemy_alert", 0.36)
        if self.day == 3 and room in ("b", "c"):
            self.radio(station_story.SHEPHERD_TAUNTS[3].text, "shepherd", 3.2)

    # -- tasks ---------------------------------------------------------
    def room_has_live_enemies(self, room: str | None = None) -> bool:
        """True while the current/requested room still has living enemies."""
        room = self.current_room if room is None else room
        rect = self.inner.get(room)
        if rect is None:
            return False
        return any(
            not enemy.dead and rect.collidepoint(enemy.pos.x, enemy.pos.y)
            for enemy in self.enemies
        )

    def _nearest_task(self, kinds: tuple[str, ...], radius: float = 43.0) -> Task | None:
        best = None
        best_dist = radius
        for task in self.tasks:
            if task.done or task.kind not in kinds:
                continue
            dist = (task.pos - self.player.pos).length()
            if dist <= best_dist:
                best = task
                best_dist = dist
        return best

    def _nearest_log(self, radius: float = 37.0) -> LogPoint | None:
        best = None
        best_dist = radius
        for log in self.logs:
            dist = (log.pos - self.player.pos).length()
            if dist <= best_dist:
                best = log
                best_dist = dist
        return best

    def read_log(self, log: LogPoint) -> None:
        log.found = True
        self.reading = log
        self.map_open = False
        self.sfx("terminal_open", 0.5)
        self._log_audio_stage = 0
        self._log_audio_t = 2.2
        # Archive lines: only the first and last lines of each log are key
        # phrases.  With no local recording a short archive blip plays.
        ids = voice_lines.ARCHIVE_LOG_VOICES.get(self.day)
        cue = getattr(self.app.audio, "cue_archive_line", None)
        if ids and callable(cue):
            first = voice_lines.voice_by_id(ids[0])
            if first is not None and log.lines:
                cue(log.lines[0])
        self.fx.floater(log.x, log.y - 14, "ЖУРНАЛ", S.CYAN, 1.2, 1)

    def _update_log_audio(self, dt: float) -> None:
        if self.reading is None or self._log_audio_stage != 0:
            return
        self._log_audio_t -= dt
        if self._log_audio_t <= 0.0:
            self._log_audio_stage = 1
            ids = voice_lines.ARCHIVE_LOG_VOICES.get(self.day)
            cue = getattr(self.app.audio, "cue_archive_line", None)
            if ids and callable(cue) and len(self.reading.lines) > 1:
                cue(self.reading.lines[-1])

    def close_log(self) -> None:
        if self.reading is None:
            return
        reaction = self.reading.reaction
        self.reading = None
        self.sfx("terminal_close", 0.45)
        self.radio(reaction)

    def interact(self) -> None:
        if self.state != "play" or self.paused or self.reading is not None:
            return
        task = self._nearest_task(("kit", "crate", "socket", "console", "core", "panel", "crack", "breach", "airlock", "trace", "sample"))
        log = self._nearest_log()
        if log is not None and (
            task is None
            or (log.pos - self.player.pos).length() <= (task.pos - self.player.pos).length()
        ):
            self.read_log(log)
            return
        if task is None:
            return
        if self.room_has_live_enemies(task.room):
            self.radio("СНАЧАЛА УНИЧТОЖЬ ВРАГОВ В ОТСЕКЕ.")
            return
        if task.kind == "kit":
            task.done = True
            task.progress = task.need
            self.has_kit = True
            self._award_task(task)
            self.sfx("kit_pickup", 0.5)
            self.fx.floater(task.x, task.y - 12, "РЕМКОМПЛЕКТ", S.AMBER, 1.2, 1)
            self.radio(self._sd.KIT_LINES[self.day])
        elif task.kind == "crate":
            if self.carrying:
                self.radio("СНАЧАЛА УСТАНОВИ ТОТ ЗАРЯД, ЧТО УЖЕ В РУКАХ.")
                return
            task.done = True
            self.carrying = True
            self._award_task(task)
            self.sfx("charge_pickup", 0.5)
            self.fx.floater(task.x, task.y - 12, "ЗАРЯД ВЗЯТ", S.RED, 1.0, 1)
            self.radio("ЗАРЯД В РУКАХ. ОРУЖИЕ ЗАБЛОКИРОВАНО.")
        elif task.kind == "socket":
            if not self.carrying:
                self.radio("ГНЕЗДО ПУСТО. НУЖЕН ЗАРЯД ИЗ ГРУЗОВОГО.")
                return
            task.done = True
            task.filled = True
            self.carrying = False
            self._award_task(task)
            self.sfx("charge_install", 0.55)
            self.fx.explosion(task.x, task.y, S.AMBER, 0.5, 0.12)
            self.radio("ЗАРЯД УСТАНОВЛЕН. ЕЩЁ ЕСТЬ?")
            self._check_ready()
        elif task.kind == "core":
            if self.prereqs_done():
                self.open_choice()
            else:
                self.radio("СНАЧАЛА ЗАВАРИ ПРОБОИНЫ И УДЕРЖИ ШЛЮЗ.")
        elif task.kind == "console" and task is self.final_task:
            if self.prereqs_done():
                self.open_choice()
            else:
                self.radio("СНАЧАЛА ЗАКОНЧИ ОСТАЛЬНЫЕ ЗАДАЧИ.")
        elif task.kind in ("trace", "sample"):
            if task.kind == "sample" and self.room_has_live_enemies(task.room):
                self.radio("В ОТСЕКЕ СЛИШКОМ ШУМНО ДЛЯ СБОРА ОБРАЗЦА.")
                return
            task.done = True
            task.progress = task.need
            self._award_task(task)
            self.sfx("kit_pickup" if task.kind == "sample" else "terminal_open", 0.45)
            if task.kind == "sample":
                self.fx.floater(task.x, task.y - 12, "ОБРАЗЕЦ СОБРАН", S.CYAN, 1.1, 1)
                self.radio("ОБРАЗЕЦ СОБРАН. НЕ ОСТАВАЙСЯ ЗДЕСЬ.")
            else:
                self.fx.floater(task.x, task.y - 12, "СЛЕД ИЗУЧЕН", S.MAGENTA, 1.1, 1)
                self.radio("СЛЕД ИЗУЧЕН. ЭТО НЕ НАШЕ. Я ЗАПИСАЛА ФОРМУ.")
            self._check_ready()
        elif task.kind in ("panel", "crack", "breach", "airlock"):
            if task.kind in ("crack", "breach") and not self.has_kit:
                self.radio("БЕЗ РЕМКОМПЛЕКТА Я ТОЛЬКО ИСПОРЧУ ПАНЕЛЬ.")
                return
            self.enter_focus(task)

    def _hold_target(self) -> Task | None:
        task = self._nearest_task(("console",))
        if task is self.final_task:
            return None
        return task

    def _update_hold(self, dt: float) -> None:
        if not self.keys.get("interact"):
            self.hold_task = None
            return
        task = self._hold_target()
        if task is None or self.room_has_live_enemies(task.room):
            self.hold_task = None
            return
        if task is not self.hold_task:
            self.hold_task = task
            self.sfx("terminal_open", 0.4)
        task.progress = min(task.need, task.progress + dt)
        if random.random() < dt * 8:
            self.fx.spark(task.x, task.y - 4, S.CYAN, 1, 30, 0.25, 1)
        if task.progress >= task.need:
            self.complete_task(task)

    def _award_task(self, task: Task) -> None:
        """Credit the one-time spark reward for a completed station task."""
        if task.rewarded:
            return
        task.rewarded = True
        self.add_sparks(2)

    def complete_task(self, task: Task) -> None:
        if task.done:
            return
        task.done = True
        task.progress = task.need
        self._award_task(task)
        self.sfx("ui_big", 0.55)
        self.sfx("reward", 0.42)
        self.fx.spark(task.x, task.y, S.AMBER, 12, 80, 0.5, 1)
        self.fx.floater(task.x, task.y - 14, "ГОТОВО", S.AMBER, 1.2, 1)
        if task.kind == "panel":
            self.radio("ПАНЕЛЬ ЧИСТАЯ. СВЕТ ИДЁТ.")
            self.fx.flash = max(self.fx.flash, 0.10)
            self.fx.flash_color = S.CYAN
        elif task.kind == "crack" or task.kind == "breach":
            self.radio("ЗАВАРЕНО. ДАВЛЕНИЕ ДЕРЖИТСЯ.")
            if task.kind == "breach":
                self.fx.flash = max(self.fx.flash, 0.18)
                self.fx.flash_color = S.AMBER
                away = math.atan2(task.y - self.player.pos.y, task.x - self.player.pos.x)
                self.fx.shake.add(0.20, direction=away)
        elif task.kind == "console":
            self.radio("ИМЕНА В ЯДРЕ. НЕ ВСЕ, НО САМЫЕ ГРОМКИЕ.")
        elif task.kind == "airlock":
            self.radio("ШЛЮЗ ЗАКРЫТ. Я ДЕРЖУ ЕГО СВОИМИ РУКАМИ.")
        self._check_ready()

    def prereqs_done(self) -> bool:
        return all(task.done for task in self.tasks if task is not self.final_task)

    def _check_ready(self) -> None:
        if self.prereqs_done():
            if self.day == 3:
                self.radio("ВСЁ ГОТОВО. ЯДРО МАЯКА ЖДЁТ ТЕБЯ.")
            else:
                self.radio("ВСЁ ГОТОВО. ВОЗВРАЩАЙСЯ НА МОСТИК.")

    def open_choice(self) -> None:
        if not self.prereqs_done():
            return
        self._award_task(self.final_task)
        self.state = "choice"
        self.state_t = 0.0
        self.choice_index = 0
        self.sfx("ui_confirm", 0.55)
        self.radio("РЕШЕНИЕ ЗА ТОБОЙ. Я ПРИМУ ЛЮБОЕ.")

    # -- update --------------------------------------------------------
    def update(self, dt: float) -> None:
        super().update(dt)
        if self.workshop is not None:
            self.workshop.update(dt)
            return
        self.fx.update(dt)
        self.state_t += dt
        self.room_banner_t = max(0.0, self.room_banner_t - dt)
        if self.paused:
            return
        self.atmo.update(dt, self, self._power_ratio(), self._danger_level())
        self.bloom = 54 + (6 if self.theme == 2 else 14 if self.theme == 3 else 0)
        self.bloom += int(16 * self.atmo.danger) + int(26 * self.atmo.flash)
        if self.state == "briefing":
            self._update_briefing(dt)
            return
        if self.state == "failed":
            return
        if self.state != "play":
            return
        if self.reading is not None:
            self._update_radio(dt)
            self._update_log_audio(dt)
            return
        self.keys = self.build_keys()
        self.elapsed += dt
        self.oxygen = max(0.0, self.oxygen - dt)
        if self.oxygen <= 0:
            self.player.hull = max(0, self.player.hull - dt * 10)
            if self.player.hull <= 0:
                self.fail_day("КИСЛОРОД")
                return
        elif self.oxygen < 35 and not self.low_o2_warned:
            self.low_o2_warned = True
            self.radio(self._sd.DAY_BARKS[self.day]["low_o2"])
        self._update_audio_state(dt)

        if self.focus is not None:
            self.focus.update(dt, self)
            self._update_radio(dt)
            if self.focus.done and not self.focus.applied:
                # Complete the task immediately so closing the overlay during
                # the "ГОТОВО" beat can never leave a finished node unfinished.
                self.focus.applied = True
                self.complete_task(self.focus.task)
                self.fx.flash = 0.32
                self.fx.flash_color = S.AMBER
                self.fx.shake.add(0.24)
            if self.focus.ready:
                self.focus = None
            return

        self.player.update(dt, self)
        self._update_camera(dt)
        self._enter_room(self._room_at(self.player.pos))
        for hazard in self.day_hazards:
            hazard.update(dt, self)
        for creature in self.large_creatures:
            creature.update(dt, self)

        self._update_hold(dt)
        self._update_radio(dt)

        for enemy in self.enemies:
            if not enemy.dead:
                enemy.update(dt, self)
        for bullet in self.bullets:
            bullet.update(dt, self)
        for bolt in self.bolts:
            bolt.update(dt, self)
        for shard in self.shards:
            if shard.alive and (shard.pos - self.player.pos).length() < 18:
                shard.alive = False
                self.collected_shards += 1
                self.sfx("shard")
                self.fx.shard_burst(shard.pos.x, shard.pos.y)
                self.radio("ОСКОЛОК ПАМЯТИ. ОН БЫЛ ЧЕЙ-ТО.")
        self._collide()
        self._cleanup()

    def _update_briefing(self, dt: float) -> None:
        if not self.briefing_lines:
            self.start_play()
            return
        line = self.briefing_lines[min(self.briefing_index, len(self.briefing_lines) - 1)]
        before = int(self.briefing_reveal)
        self.briefing_reveal = min(len(line.text), self.briefing_reveal + dt * 44.0)
        if int(self.briefing_reveal) // 3 != before // 3:
            voice_busy = getattr(self.app.audio, "voice_active", None)
            if not (callable(voice_busy) and voice_busy()):
                self.sfx("type", 0.3)
        if self.briefing_reveal >= len(line.text):
            self.briefing_hold += dt
            if self.briefing_hold > 3.0 + min(3.0, len(line.text) * 0.035):
                self.advance_briefing()

    def _update_camera(self, dt: float) -> None:
        target = pygame.Vector2(
            self.player.pos.x - VIEW_W / 2,
            self.player.pos.y - VIEW_H / 2,
        )
        target.x = _clamp(target.x, 0, WORLD_W - VIEW_W)
        target.y = _clamp(target.y, 0, WORLD_H - VIEW_H)
        self.camera += (target - self.camera) * min(1.0, dt * 7.0)

    def _collide(self) -> None:
        for bullet in self.bullets:
            if not bullet.alive:
                continue
            for enemy in self.enemies:
                if enemy.dead:
                    continue
                if (enemy.pos - bullet.pos).length() <= enemy.radius + 3:
                    bullet.alive = False
                    enemy.damage(1, self)
                    self.fx.spark(bullet.pos.x, bullet.pos.y, S.WHITE, 4, 70, 0.22, 1)
                    break
        for bolt in self.bolts:
            if not bolt.alive:
                continue
            if (bolt.pos - self.player.pos).length() <= 12:
                bolt.alive = False
                self.player.hit(bolt.damage, self)

    def _cleanup(self) -> None:
        self.bullets = [b for b in self.bullets if b.alive]
        self.bolts = [b for b in self.bolts if b.alive]
        self.enemies = [e for e in self.enemies if not e.dead]

    def kill_enemy(self, enemy: StationEnemy) -> None:
        enemy.dead = True
        self.kills += 1
        self.score += 50
        self.sfx("explode", 0.45)
        self.fx.explosion(enemy.pos.x, enemy.pos.y, S.RED if enemy.kind == "dust" else S.CYAN, 0.7, 0.2)
        self.fx.debris(enemy.pos.x, enemy.pos.y, S.STEEL_MID, 5, 70)
        self.add_sparks({"dust": 2, "spark": 3}.get(enemy.kind, 0))
        self.fx.impact(enemy.pos.x, enemy.pos.y, S.WHITE, 0.7, 0.12)

    # -- objective -----------------------------------------------------
    def _count(self, kind: str) -> tuple[int, int]:
        items = [t for t in self.tasks if t.kind == kind]
        return sum(1 for t in items if t.done), len(items)

    def objective(self) -> str:
        kit = next((t for t in self.tasks if t.kind == "kit"), None)
        if kit is not None and not kit.done:
            return self._sd.KIT_OBJECTIVES[self.day]
        if self.day >= 4:
            pending = [t for t in self.tasks if t is not self.final_task and not t.done]
            if self.day == 5:
                samples = [t for t in self.tasks if t.kind == "sample"]
                done = sum(1 for t in samples if t.done)
                if done < len(samples):
                    return f"СОБРАТЬ ОБРАЗЦЫ: {done}/{len(samples)} (КРУПНЫХ ОБХОДИТЬ)"
            if pending:
                t = pending[0]
                return f"{t.label or getattr(self._sd, 'TASK_LABELS', station_story.TASK_LABELS).get(t.kind, 'ЗАДАЧА')}: {sum(1 for x in self.tasks if x.kind == t.kind and x.done)}/{sum(1 for x in self.tasks if x.kind == t.kind)}"
            return f"ЗАВЕРШИТЬ: {self.final_task.label or getattr(self._sd, 'TASK_LABELS', station_story.TASK_LABELS).get(self.final_task.kind, 'ЦЕЛЬ')}"
        if self.day == 1:
            done, total = self._count("panel")
            if done < total:
                return f"ОЧИСТИТЬ ПАНЕЛИ: {done}/{total}"
            crack = next((t for t in self.tasks if t.kind == "crack"), None)
            if crack is not None and not crack.done:
                return "ЗАВАРИТЬ ТРЕЩИНУ В ГЕНЕРАТОРНОЙ"
            return "ЗАПУСТИТЬ РАСПРЕДЕЛЕНИЕ НА МОСТИКЕ"
        if self.day == 2:
            done, total = self._count("socket")
            if done < total:
                return f"УСТАНОВИТЬ ЗАРЯДЫ В ТУРРЕЛЬНОЙ: {done}/{total}"
            crack = next((t for t in self.tasks if t.kind == "crack"), None)
            if crack is not None and not crack.done:
                return "ЗАВАРИТЬ ТРЕЩИНУ В АРХИВЕ"
            archive = [t for t in self.tasks if t.kind == "console" and t.room == "c"]
            if archive and not archive[0].done:
                return "ЗАГРУЗИТЬ ИМЕНА В АРХИВЕ"
            return "ЗАПУСТИТЬ ЗАГРУЗКУ НА МОСТИКЕ"
        done, total = self._count("breach")
        if done < total:
            return f"ЗАВАРИТЬ ПРОБОИНЫ: {done}/{total}"
        airlock = next((t for t in self.tasks if t.kind == "airlock"), None)
        if airlock is not None and not airlock.done:
            return "УДЕРЖАТЬ ШЛЮЗ"
        archive = [t for t in self.tasks if t.kind == "console"]
        if archive and not archive[0].done:
            return "УДЕРЖАТЬ АРХИВ"
        return "ЗАПУСТИТЬ ПОСЛЕДНИЙ РЕЗЕРВ В ЯДРЕ"

    # -- drawing -------------------------------------------------------
    def _frame_buffers(self, fw: int, fh: int) -> dict:
        cache = getattr(self, "_frame_cache", None)
        if cache is None:
            cache = self._frame_cache = {}
        key = (fw, fh)
        if cache.get("key") != key:
            cache.clear()
            cache["key"] = key
            scan = art.build_scanlines(fw, fh, 2)
            scan.set_alpha(34)
            cache["scanlines"] = scan
        return cache

    def _modal_washes(self, ctx) -> list[int]:
        """Alpha values of full-frame modal dims matching the active overlay."""
        alphas: list[int] = []
        if self.focus is not None and self.state == "play":
            alphas.append(64 + int(38 * self.focus.intro))
        else:
            if self.reading is not None:
                alphas.append(208)
            elif self.state == "briefing":
                alphas.append(168)
            elif self.state == "choice":
                alphas.append(190)
            elif self.state == "failed":
                alphas.append(200)
            elif self.paused:
                alphas.append(180)
        if self.workshop is not None:
            alphas.append(188)
        return alphas

    def draw_frame(self, frame: pygame.Surface, origin: tuple[int, int]) -> None:
        fw, fh = frame.get_size()
        ox, oy = origin
        self._frame_ctx = (fw, fh, ox, oy)
        self._render_world()
        buf = self._frame_buffers(fw, fh)
        F.cover_draw(frame, self.view, buffers=buf, key="world")
        frame.blit(buf["scanlines"], (0, 0))
        for alpha in self._modal_washes((fw, fh, ox, oy)):
            wash = pygame.Surface((fw, fh), pygame.SRCALPHA)
            wash.fill((*S.VOID, min(255, int(alpha))))
            frame.blit(wash, (0, 0))
        self.fx.draw_flash(frame)

    def _prompt_mapper(self):
        ctx = getattr(self, "_frame_ctx", None)
        if not ctx:
            return None
        fw, fh, ox, oy = ctx
        if (fw, fh, ox, oy) == (S.WIDTH, S.HEIGHT, 0, 0):
            return None
        w, h, off_x, off_y = F.cover_scale((VIEW_W, VIEW_H), (fw, fh))
        kx = w / VIEW_W
        ky = h / VIEW_H

        def mapper(vx: float, vy: float) -> tuple[float, float]:
            return vx * kx - off_x - ox, vy * ky - off_y - oy

        return mapper

    def draw_overlay(self, surf: pygame.Surface) -> None:
        ctx = getattr(self, "_frame_ctx", None)
        ox, oy = (ctx[2], ctx[3]) if ctx else (0, 0)
        cx = int(_clamp(self.camera.x + self.fx.shake.offset[0], 0, WORLD_W - VIEW_W))
        cy = int(_clamp(self.camera.y + self.fx.shake.offset[1], 0, WORLD_H - VIEW_H))
        if self.focus is not None and self.state == "play":
            self.focus.draw(surf, self, shade=False)
            return
        self._draw_hud(surf)
        if self.state == "play" and self.reading is None and not self.paused:
            self._draw_room_banner(surf)
        self._draw_prompt(surf, cx, cy, mapper=self._prompt_mapper())
        if self.reading is not None:
            self._draw_log(surf, shade=False)
        elif self.state == "briefing":
            self._draw_briefing(surf, shade=False)
        elif self.state == "choice":
            self._draw_choice(surf, shade=False)
        elif self.state == "failed":
            self._draw_failed(surf, shade=False)
        elif self.paused:
            self._draw_pause(surf, shade=False)
        if self.map_open and self.state == "play":
            station_art.minimap(
                surf, self.rooms, self.doors, self.player, self.tasks, self.theme,
                choice_open=self.state == "choice",
                current_room=self.current_room, visited=self.visited, t=self.t,
            )
        if self.workshop is not None:
            self.workshop.draw(surf, shade=False)

    def draw(self, surf: pygame.Surface) -> None:
        cx, cy = self._render_world()
        # Native 640x360 field: the world view is already canvas-sized.
        surf.blit(self.view, (0, 0))
        surf.blit(self.scanlines, (0, 0))
        if self.focus is not None and self.state == "play":
            self.focus.draw(surf, self)
            self.fx.draw_flash(surf)
            return
        self._draw_hud(surf)
        if self.state == "play" and self.reading is None and not self.paused:
            self._draw_room_banner(surf)
        self._draw_prompt(surf, cx, cy)
        if self.reading is not None:
            self._draw_log(surf)
        elif self.state == "briefing":
            self._draw_briefing(surf)
        elif self.state == "choice":
            self._draw_choice(surf)
        elif self.state == "failed":
            self._draw_failed(surf)
        elif self.paused:
            self._draw_pause(surf)
        if self.map_open and self.state == "play":
            station_art.minimap(
                surf, self.rooms, self.doors, self.player, self.tasks, self.theme,
                choice_open=self.state == "choice",
                current_room=self.current_room, visited=self.visited, t=self.t,
            )
        self.fx.draw_flash(surf)
        if self.workshop is not None:
            self.workshop.draw(surf)

    # -- atmosphere ----------------------------------------------------
    def _power_ratio(self) -> float:
        if self.day in (1, 2, 3):
            kind = ("panel", "socket", "breach")[self.day - 1]
            items = [task for task in self.tasks if task.kind == kind]
            if not items:
                return 1.0
            done = sum(1 for task in items if task.done or (task.kind == "socket" and task.filled))
            return done / len(items)
        items = [task for task in self.tasks if task is not self.final_task]
        if not items:
            return 1.0
        return sum(1 for task in items if task.done) / len(items)

    def _danger_level(self) -> float:
        o2 = max(0.0, (38.0 - self.oxygen) / 38.0)
        hull = max(0.0, (55.0 - self.player.hull) / 55.0)
        return _clamp(max(o2, hull), 0.0, 1.0)

    def _windows(self) -> list[pygame.Rect]:
        """World-space glass panes that show the weather outside."""
        return [pygame.Rect(
            self.inner["d"].centerx - 76,
            self.rooms["d"].y + 1,
            152, WALL + 14,
        )]

    def _lights(self) -> list[tuple[float, float, int, tuple[int, int, int], int]]:
        lights: list[tuple[float, float, int, tuple[int, int, int], int]] = []
        accent = self.atmo.accent
        for rect in self.rooms.values():
            inner = rect.inflate(-WALL * 2, -WALL * 2)
            for x in range(inner.x + 48, inner.right - 28, 124):
                lights.append((x, inner.y + WALL + 13, station_fx.LAMP_RADIUS, accent, 24))
                lights.append((x, inner.y + 153, 76, accent, 9))
        for window in self._windows():
            color = S.CYAN if self.theme == 1 else S.AMBER if self.theme == 2 else S.RED
            strength = 9 + int(18 * self.atmo.flash) + (4 if self.theme == 3 else 0)
            lights.append((window.centerx, window.centery, 86, color, strength))
        # warm/cool threshold lights spilling through each doorway
        door_col = S.CYAN if self.theme == 1 else S.AMBER if self.theme == 2 else S.RED
        for _a, _b, door in self.doors:
            lights.append((door.centerx, door.centery, 58, door_col, 7))
        for task in self.tasks:
            if task.kind == "panel" and task.done:
                lights.append((task.x, task.y, 90, S.CYAN, 24))
            elif task.kind == "socket" and task.filled:
                lights.append((task.x, task.y, 74, S.RED, 17))
            elif task.kind == "console":
                color = S.CYAN if task.room != "d" else S.AMBER
                lights.append((task.x, task.y, 88 if task.done else 52, color, 22 if task.done else 8))
            elif task.kind == "core":
                color = S.AMBER if task.done else S.RED
                lights.append((task.x, task.y, 100, color, 26 if task.done else 10))
            elif task.kind in ("crack", "breach") and not task.done:
                lights.append((task.x, task.y, 52, S.RED, 7))
            elif task.kind == "airlock" and not task.done:
                lights.append((task.x, task.y, 56, S.RED, 8))
        for shard in self.shards:
            if shard.alive:
                lights.append((shard.pos.x, shard.pos.y, 32, S.MAGENTA, 8))
        for log in self.logs:
            color = S.CYAN if not log.found else S.AMBER_DIM
            lights.append((log.x, log.y, 38, color, 10 if not log.found else 5))
        bridge = self.rooms["d"]
        lights.append((bridge.centerx, bridge.y + 14, 92, S.AMBER, 10))
        lights.append((self.player.pos.x, self.player.pos.y, 84, S.CYAN, 16))
        return lights

    def _render_world(self) -> tuple[int, int]:
        ox, oy = self.fx.shake.offset
        cx = int(_clamp(self.camera.x + ox, 0, WORLD_W - VIEW_W))
        cy = int(_clamp(self.camera.y + oy, 0, WORLD_H - VIEW_H))
        self.view.fill(S.VOID)
        self.view.blit(self.map, (0, 0), (cx, cy, VIEW_W, VIEW_H))

        items: list = []
        items.extend(t for t in self.tasks if t.kind in (
            "panel", "socket", "crack", "breach", "console", "airlock", "core",
            "trace", "sample") or not t.done)
        items.extend(self.logs)
        items.extend(self.enemies)
        items.extend(self.day_hazards)
        items.extend(self.large_creatures)
        items.extend(s for s in self.shards if s.alive)
        self.player.carrying = self.carrying
        items.append(self.player)
        items.sort(key=lambda item: item.sort_y)
        for item in items:
            item.draw(self.view, cx, cy, self.t)

        for bullet in self.bullets:
            bullet.draw(self.view, cx, cy)
        for bolt in self.bolts:
            bolt.draw(self.view, cx, cy)
        self.fx_surface.fill((0, 0, 0, 0))
        self.fx.draw(self.fx_surface)
        self.view.blit(self.fx_surface, (0, 0), (cx, cy, VIEW_W, VIEW_H))
        self.atmo.draw(self.view, self, cx, cy, self._lights(), self._windows())
        return cx, cy

    def _draw_hud(self, surf: pygame.Surface) -> None:
        accent = S.CYAN if self.theme == 1 else S.AMBER if self.theme == 2 else S.RED
        # top command strip
        strip = pygame.Surface((S.WIDTH, 33), pygame.SRCALPHA)
        strip.fill((*S.VOID, 200))
        surf.blit(strip, (0, 0))
        pygame.draw.line(surf, S.CYAN_DARK, (0, 32), (S.WIDTH, 32), 1)
        surf.fill(accent, (0, 32, 46, 1))
        surf.fill(accent, (S.WIDTH - 46, 32, 46, 1))
        # small corner brackets keep the strip from feeling like a flat crop
        surf.fill(accent, (0, 0, 3, 2))
        surf.fill(accent, (S.WIDTH - 3, 0, 3, 2))

        # day title plate (left)
        title_w = max(112, font.text_width(self.title, 1) + 18)
        station_art.hud_panel(surf, (3, 3, min(title_w, 200), 13), S.DEEP, 214, S.CYAN_DARK, 3, accent)
        font.draw(surf, self.title, 8, 7, S.AMBER, 1, shadow=S.INK)

        # shard plate (right)
        shards_text = f"ОСКОЛКИ {self.collected_shards}"
        sw = font.text_width(shards_text, 1) + 16
        shards_x = S.WIDTH - sw - 3
        station_art.hud_panel(surf, (shards_x, 3, sw, 13), S.DEEP, 214, S.MAGENTA_DIM, 3)
        font.draw(surf, shards_text, S.WIDTH - 9, 7, S.HUD_MAGENTA, 1, "right", shadow=S.INK)

        # sparks plate left of the shards
        sparks_text = f"ИСКРЫ {self.sparks}"
        spw = font.text_width(sparks_text, 1) + 16
        sparks_x = shards_x - spw - 4
        station_art.hud_panel(surf, (sparks_x, 3, spw, 13), S.DEEP, 214, S.AMBER_DIM, 3)
        font.draw(surf, sparks_text, sparks_x + spw - 6, 7, S.AMBER, 1, "right", shadow=S.INK)

        # objective chip just under the top strip, sized to its text
        objective = self.objective()
        ow = min(S.WIDTH - 12, max(120, font.text_width(objective, 1) + 26))
        ox = (S.WIDTH - ow) // 2
        station_art.hud_panel(surf, (ox, 17, ow, 13), S.VOID, 206, S.CYAN_DARK, 3)
        pygame.draw.line(surf, accent, (ox + 6, 22), (ox + 10, 22), 1)
        pygame.draw.line(surf, accent, (ox + ow - 11, 22), (ox + ow - 7, 22), 1)
        # micro-animated telemetry sweep along the objective chip underline
        sweep = ox + 14 + int((self.t * 42) % max(1, ow - 28))
        surf.fill(accent, (sweep, 29, min(8, ox + ow - 8 - sweep), 1))
        font.draw(surf, objective, S.WIDTH // 2, 19, S.WHITE, 1, "center", shadow=S.INK)

        # bottom status plate
        hud_h = 28
        hud = pygame.Surface((S.WIDTH, hud_h), pygame.SRCALPHA)
        hud.fill((*S.VOID, 210))
        surf.blit(hud, (0, S.HEIGHT - hud_h))
        pygame.draw.line(surf, S.CYAN_DARK, (0, S.HEIGHT - hud_h), (S.WIDTH, S.HEIGHT - hud_h), 1)
        surf.fill(accent, (0, S.HEIGHT - hud_h, 46, 1))
        surf.fill(accent, (S.WIDTH - 46, S.HEIGHT - hud_h, 46, 1))
        row1 = S.HEIGHT - 22
        row2 = S.HEIGHT - 11
        # hull
        font.draw(surf, "КОРПУС", 6, row1, S.HUD_MUTED, 1)
        hull_ratio = self.player.hull / self.player.max_hull
        hull_color = S.GREEN if hull_ratio > 0.5 else S.AMBER if hull_ratio > 0.25 else S.RED
        bar(surf, 42, row1 + 1, 32, 4, hull_ratio, hull_color)
        for i in range(1, 4):
            surf.fill(S.INK, (42 + i * 8, row1 + 1, 1, 4))
        # oxygen with low-O2 pulse
        font.draw(surf, "КИСЛОРОД", 80, row1, S.HUD_MUTED, 1)
        o2_ratio = self.oxygen / self.oxygen_max
        if o2_ratio <= 0.35:
            col = S.RED if self.atmo.pulse > 0.5 else S.AMBER
            if int(self.t * 6) % 2 == 0:
                art.blit_glow(surf, 148, row1 + 3, 16, col, 26)
        else:
            col = S.CYAN
        bar(surf, 132, row1 + 1, 32, 4, o2_ratio, col)
        for i in range(1, 4):
            surf.fill(S.INK, (132 + i * 8, row1 + 1, 1, 4))
        # current room chip
        room = self._sd.ROOM_SHORT[self.day].get(self.current_room, "")
        rw = font.text_width(room, 1) + 10
        chip = pygame.Rect(170, row1 - 2, rw, 11)
        pygame.draw.rect(surf, S.CYAN_DARK, chip)
        pygame.draw.rect(surf, S.CYAN_DIM, chip, 1)
        font.draw(surf, room, 170 + 5, row1, S.CYAN, 1, shadow=S.INK)
        # right status
        if self.carrying:
            text, col = "ЗАРЯД В РУКАХ", S.HUD_RED
        elif not self.has_kit and self.day in (1, 3):
            text, col = "НУЖЕН РЕМКОМПЛЕКТ", S.AMBER
        elif self.day >= 4:
            text, col = f"ДЕНЬ {self.day - 3}/3", S.HUD_RED if self.theme == 3 else S.CYAN
        else:
            text, col = f"ДЕНЬ {self.day}/3", S.HUD_RED if self.day == 3 else S.CYAN
        font.draw(surf, text, S.WIDTH - 6, row1, col, 1, "right", shadow=S.INK)
        # key hints
        for label, kx in (("E — ДЕЙСТВИЕ", 6), ("SHIFT — РЫВОК", 84), ("TAB — КАРТА", 170)):
            font.draw(surf, label, kx, row2, S.HUD_MUTED, 1)
        font.draw(surf, "ESC — ПАУЗА", S.WIDTH - 6, row2, S.HUD_MUTED, 1, "right")
        pygame.draw.line(surf, S.DEEP, (162, row2 + 1), (162, row2 + 6), 1)
        pygame.draw.line(surf, S.DEEP, (S.WIDTH - 72, row2 + 1), (S.WIDTH - 72, row2 + 6), 1)

        # SOVA radio panel
        if self.radio_line is not None and self.state == "play" and self.reading is None:
            text, who = self.radio_line
            col = S.CYAN if who == "sova" else S.MAGENTA
            panel_y = S.HEIGHT - 68
            station_art.hud_panel(surf, (4, panel_y, S.WIDTH - 8, 40), S.VOID, 210, col, 4, col)
            art.blit_glow(surf, 26, panel_y + 20, 26, col, 24)
            art.draw_portrait(surf, "sova" if who == "sova" else "shepherd", 9, panel_y + 3, self.t)
            pygame.draw.rect(surf, col, (9, panel_y + 3, 34, 34), 1)
            name = "СОВА-9" if who == "sova" else "ПАСТЫРЬ"
            name_col = S.CYAN if who == "sova" else S.HUD_MAGENTA
            font.draw(surf, name, 50, panel_y + 5, name_col, 1, shadow=S.INK)
            # signal equaliser
            eq_x = S.WIDTH - 34
            for i in range(4):
                hgt = 2 + int((math.sin(self.t * 8.5 + i * 1.6) * 0.5 + 0.5) * 5)
                surf.fill(col, (eq_x + i * 4, panel_y + 11 - hgt, 2, hgt))
            for i, line in enumerate(font.wrap(text, S.WIDTH - 70, 1)[:2]):
                font.draw(surf, line, 50, panel_y + 15 + i * 9, S.WHITE, 1, shadow=S.INK)

    def _draw_room_banner(self, surf: pygame.Surface) -> None:
        if self.room_banner_t <= 0 or not self.room_banner:
            return
        left = self.room_banner_t
        if left < 0.35 and int(self.t * 18) % 2 == 0:
            return
        accent = S.CYAN if self.theme == 1 else S.AMBER if self.theme == 2 else S.RED
        slide = int(max(0.0, (left - 1.9)) * 22)
        w = font.text_width(self.room_banner, 1) + 22
        x = 6 + slide
        y = 36
        station_art.hud_panel(surf, (x, y, w, 15), S.VOID, 188, S.CYAN_DARK, 3)
        pygame.draw.rect(surf, accent, (x + 4, y + 4, 2, 7))
        font.draw(surf, self.room_banner, x + 11, y + 4, S.WHITE, 1, shadow=S.INK)

    def _draw_prompt(self, surf: pygame.Surface, cx: int, cy: int, mapper=None) -> None:
        if self.state != "play" or self.reading is not None:
            return
        task = self._nearest_task(("kit", "crate", "socket", "panel", "crack", "breach", "console", "airlock", "core"))
        log = self._nearest_log()
        def to_canvas(pos) -> tuple[float, float]:
            vx, vy = (pos.x - cx) * VIEW_SCALE_X, (pos.y - cy) * VIEW_SCALE_Y
            return mapper(vx, vy) if mapper is not None else (vx, vy)

        if log is not None and (
            task is None
            or (log.pos - self.player.pos).length() <= (task.pos - self.player.pos).length()
        ):
            text = station_story.LOG_PROMPTS["found" if log.found else "new"]
            px, py = to_canvas(log.pos)
            station_art.draw_prompt(surf, px, py, text, self.t)
            return
        if task is None:
            return
        if self.room_has_live_enemies(task.room):
            self.radio("СНАЧАЛА УНИЧТОЖЬ ВРАГОВ В ОТСЕКЕ.")
            return
        if task.kind == "kit":
            text = "E — ВЗЯТЬ"
        elif task.kind == "crate":
            text = "E — ВЗЯТЬ ЗАРЯД"
        elif task.kind == "socket":
            text = "E — УСТАНОВИТЬ" if self.carrying else "НУЖЕН ЗАРЯД"
        elif task.kind in ("crack", "breach") and not self.has_kit:
            text = "НУЖЕН РЕМКОМПЛЕКТ"
        elif task.kind in ("panel", "crack", "breach"):
            text = "E — БЛИЖНИЙ РЕМОНТ"
        elif task.kind == "airlock":
            text = "E — ДЕРЖАТЬ ДАВЛЕНИЕ"
        elif task.kind == "console" and task is self.final_task:
            text = "E — ЗАПУСТИТЬ" if self.prereqs_done() else "НЕ ВСЁ ГОТОВО"
        elif task.kind == "core":
            text = "E — ЗАПУСТИТЬ" if self.prereqs_done() else "НЕ ВСЁ ГОТОВО"
        else:
            text = "ДЕРЖИ E"
        px, py = to_canvas(task.pos)
        station_art.draw_prompt(surf, px, py, text, self.t)

    def _draw_log(self, surf: pygame.Surface, shade: bool = True) -> None:
        log = self.reading
        if log is None:
            return
        if shade:
            dim = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            dim.fill((*S.VOID, 208))
            surf.blit(dim, (0, 0))
        box = pygame.Rect(24, 30, S.WIDTH - 48, S.HEIGHT - 60)
        panel = pygame.Surface(box.size, pygame.SRCALPHA)
        panel.fill((*S.DEEP, 236))
        surf.blit(panel, box.topleft)
        pygame.draw.rect(surf, S.CYAN_DIM, box, 1)
        font.draw(surf, log.title, box.x + 10, box.y + 9, S.AMBER, 1, shadow=S.INK)
        font.draw(surf, "АРХИВ ЭХО-7", box.right - 10, box.y + 9, S.HUD_MUTED, 1, "right")
        pygame.draw.line(surf, S.CYAN_DARK, (box.x + 10, box.y + 22), (box.right - 10, box.y + 22), 1)
        y = box.y + 30
        for line in log.lines:
            font.draw(surf, line, box.x + 12, y, S.WHITE, 1, shadow=S.INK)
            y += 11
        pygame.draw.line(surf, S.CYAN_DARK, (box.x + 10, box.bottom - 56), (box.right - 10, box.bottom - 56), 1)
        font.draw(surf, "СОВА-9", box.x + 12, box.bottom - 48, S.CYAN, 1)
        font.draw_wrapped(surf, log.reaction, box.x + 12, box.bottom - 38, S.CYAN, box.width - 24, 1, 3, S.INK)
        font.draw(surf, "E — ЗАКРЫТЬ", box.centerx, box.bottom - 12, S.HUD_MUTED, 1, "center")

    def _draw_briefing(self, surf: pygame.Surface, shade: bool = True) -> None:
        if shade:
            dim = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            dim.fill((*S.VOID, 168))
            surf.blit(dim, (0, 0))
        top_h = 26
        line = None
        if self.briefing_lines:
            line = self.briefing_lines[min(self.briefing_index, len(self.briefing_lines) - 1)]
        bot_h = dialogue_bottom_height(line.text if line is not None else "")
        letterbox(surf, top_h, bot_h)
        font.draw(surf, self.title, 8, 8, S.AMBER, 1, shadow=S.INK)
        font.draw(surf, self.tagline, S.WIDTH - 8, 8, S.HUD_MUTED, 1, "right")
        if line is not None:
            draw_dialogue_box(
                surf, line, self.briefing_reveal, self.t,
                index=self.briefing_index, total=len(self.briefing_lines),
                bottom_h=bot_h, hint="ПРОБЕЛ — ДАЛЬШЕ   ESC — ПРОПУСТИТЬ   B — МАСТЕРСКАЯ",
            )

    def _draw_choice(self, surf: pygame.Surface, shade: bool = True) -> None:
        if shade:
            dim = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            dim.fill((*S.VOID, 190))
            surf.blit(dim, (0, 0))
        effects = getattr(self._sd, "CHOICE_EFFECTS", {}).get(self.day, {})
        # Only the day-one pilot has mechanical effects. Make both visible at
        # once, rather than hiding the cost/benefit behind the selected option.
        box = pygame.Rect(48, 85, S.WIDTH - 96, 174) if effects else pygame.Rect(48, 98, S.WIDTH - 96, 136)
        panel = pygame.Surface(box.size, pygame.SRCALPHA)
        panel.fill((*S.DEEP, 230))
        surf.blit(panel, box.topleft)
        pygame.draw.rect(surf, S.AMBER, box, 1)
        font.draw(surf, self._sd.CHOICE_PROMPTS[self.day], box.centerx, box.y + 10, S.AMBER, 1, "center", shadow=S.INK)
        options = self._sd.DAY_CHOICES[self.day]
        for i, (key, label) in enumerate(options):
            selected = i == self.choice_index
            y = box.y + 34 + i * (43 if effects else 20)
            if effects and selected:
                row = pygame.Rect(box.x + 12, y - 5, box.width - 24, 33)
                pygame.draw.rect(surf, S.CYAN_DARK, row)
                pygame.draw.rect(surf, S.CYAN_DIM, row, 1)
            if selected:
                font.draw(surf, "▸", box.x + 18, y, S.AMBER, 1)
            font.draw(surf, label, box.centerx, y, S.WHITE if selected else S.STEEL_MID, 1, "center", shadow=S.INK)
            if effects.get(key):
                font.draw(surf, effects[key], box.centerx, y + 16,
                          S.CYAN if selected else S.HUD_MUTED, 1, "center", shadow=S.INK)
        font.draw(surf, f"ИСКРЫ ЗА СМЕНУ: {self.sparks}", box.centerx, box.y + (124 if effects else 82),
                  S.AMBER, 1, "center", shadow=S.INK)
        font.draw(surf, "СТРЕЛКИ — ВЫБОР   E — ПОДТВЕРДИТЬ   B — МАСТЕРСКАЯ",
                  box.centerx, box.bottom - 14, S.HUD_MUTED, 1, "center")

    def _draw_failed(self, surf: pygame.Surface, shade: bool = True) -> None:
        if shade:
            dim = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            dim.fill((*S.VOID, 200))
            surf.blit(dim, (0, 0))
        font.draw(surf, "СМЕНА ПРОВАЛЕНА", S.WIDTH // 2, 112, S.HUD_RED, 2, "center", shadow=S.INK)
        font.draw(surf, self.fail_reason, S.WIDTH // 2, 142, S.STEEL, 1, "center")
        font.draw(surf, f"ИСКРЫ ЗА СМЕНУ: {self.sparks} — НЕ ЗАЧТЕНЫ",
                  S.WIDTH // 2, 162, S.AMBER, 1, "center", shadow=S.INK)
        font.draw(surf, "R — ПОВТОРИТЬ СМЕНУ", S.WIDTH // 2, 190, S.AMBER, 1, "center")
        font.draw(surf, "ESC — В МЕНЮ", S.WIDTH // 2, 206, S.HUD_MUTED, 1, "center")
        font.draw(surf, "B — МАСТЕРСКАЯ", S.WIDTH // 2, 222, S.CYAN, 1, "center")

    def _draw_pause(self, surf: pygame.Surface, shade: bool = True) -> None:
        if shade:
            dim = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            dim.fill((*S.VOID, 180))
            surf.blit(dim, (0, 0))
        font.draw(surf, "ПАУЗА", S.WIDTH // 2, 124, S.AMBER, 2, "center", shadow=S.INK)
        font.draw(surf, "ESC — ПРОДОЛЖИТЬ", S.WIDTH // 2, 162, S.WHITE, 1, "center")
        font.draw(surf, "Q — В МЕНЮ", S.WIDTH // 2, 178, S.HUD_MUTED, 1, "center")
