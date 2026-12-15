"""Procedural pixel art.

Everything is drawn in code: the ship, meteors, enemies, bosses, portraits,
the colony skyline and the parallax sky. Sprites are generated once at startup
and cached, which keeps the look consistent and the repo asset-free.
"""
from __future__ import annotations

import math
import random
from functools import lru_cache

import pygame

from . import palette as P
from . import settings as S

# ---------------------------------------------------------------------------
# Low level helpers
# ---------------------------------------------------------------------------

_SPRITE_PALETTE = {
    "w": S.WHITE,
    "s": S.STEEL,
    "m": S.STEEL_MID,
    "d": S.STEEL_DARK,
    "k": S.INK,
    "c": S.CYAN,
    "C": S.CYAN_DIM,
    "a": S.AMBER,
    "A": S.AMBER_DIM,
    "g": S.GREEN,
    "r": S.RED,
    "p": S.MAGENTA,
    "P": S.MAGENTA_DIM,
    "o": S.VOID,
}


def sprite_from_rows(rows: list[str], palette: dict[str, tuple[int, int, int]] | None = None) -> pygame.Surface:
    pal = dict(_SPRITE_PALETTE)
    if palette:
        pal.update(palette)
    width = max(len(r) for r in rows)
    surf = pygame.Surface((width, len(rows)), pygame.SRCALPHA)
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch != "." and ch in pal:
                surf.set_at((x, y), pal[ch])
    return surf


def _new(w: int, h: int) -> pygame.Surface:
    return pygame.Surface((int(w), int(h)), pygame.SRCALPHA)


@lru_cache(maxsize=256)
def glow(radius: int, color: tuple[int, int, int], strength: int = 120) -> pygame.Surface:
    """Soft radial blob for additive bloom.

    Colours are pre-multiplied by the falloff so ``BLEND_ADD`` (which ignores
    alpha) still produces a smooth gradient instead of a flat disc.
    """
    radius = max(1, int(radius))
    size = radius * 2
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    k = max(0.0, min(1.0, strength / 255.0))
    for r in range(radius, 0, -1):
        t = 1.0 - r / radius
        f = (t ** 2.2) * k
        if f <= 0.004:
            continue
        col = (int(color[0] * f), int(color[1] * f), int(color[2] * f))
        if col == (0, 0, 0):
            continue
        pygame.draw.circle(surf, col, (radius, radius), r)
    return surf


def blit_glow(target: pygame.Surface, x: float, y: float, radius: int, color, strength: int = 120) -> None:
    g = glow(radius, color, strength)
    target.blit(g, (int(x) - radius, int(y) - radius), special_flags=pygame.BLEND_ADD)


def star_sprite(color=S.STAR) -> pygame.Surface:
    rows = [".w.", "www", ".w."]
    return sprite_from_rows(rows, {"w": color})


# ---------------------------------------------------------------------------
# Player ship
# ---------------------------------------------------------------------------

# 25x24 twin-engine interceptor.  Each row stores its left 12 pixels plus the
# centre pixel and is mirrored, giving a crisp arrowhead silhouette with swept
# wings, a cyan canopy and two separated engine pods.
_SHIP_HALF = [
    ("............", "w"),
    ("...........l", "w"),
    ("...........l", "l"),
    ("..........lm", "l"),
    ("..........lm", "C"),
    (".........lmc", "C"),
    (".........lms", "c"),
    ("........lmss", "S"),
    (".......lmssS", "S"),
    ("......lmssSS", "S"),
    ("....lmmsSSSS", "S"),
    ("...lmssSSSSS", "S"),
    ("..lmsssSSSSS", "S"),
    (".kmssassSSSS", "S"),
    ("kmmssssSSSSS", "S"),
    (".kmmssddsSSS", "S"),
    ("..kmssddsSSS", "S"),
    ("...kmmdd#sSS", "s"),
    ("....kkmdd#sS", "s"),
    (".....kkmdd#.", "."),
    ("......kkmd#.", "."),
    (".......kk#e.", "."),
    ("........k#e.", "."),
    (".........kk.", "."),
]
_SHIP_ROWS = [left + mid + left[::-1] for left, mid in _SHIP_HALF]
_SHIP_W = len(_SHIP_ROWS[0])
_SHIP_H = len(_SHIP_ROWS)
_SHIP_PALETTE = {
    "l": (174, 190, 222),
    "S": (110, 128, 164),
    "s": (78, 94, 128),
    "m": (50, 60, 90),
    "d": (30, 38, 64),
    "k": (9, 11, 22),
    "#": (9, 11, 22),
    "c": (64, 160, 188),
    "C": (122, 240, 255),
    "a": S.AMBER,
    "e": S.AMBER_DIM,
    "w": S.WHITE,
}


@lru_cache(maxsize=4)
def _ship_base(lean: int = 0) -> pygame.Surface:
    lean = max(-1, min(1, int(lean)))
    pad = 2
    surf = _new(_SHIP_W + pad * 2, _SHIP_H + pad * 2)
    for y, row in enumerate(_SHIP_ROWS):
        if lean and y < 13:
            shift = int(round(lean * (13 - y) / 13.0 * 2.0))
        else:
            shift = 0
        for x, ch in enumerate(row):
            col = _SHIP_PALETTE.get(ch)
            if col is None:
                continue
            surf.set_at((pad + x + shift, pad + y), col)
    # wing tip navigation lights: red to port, amber to starboard
    surf.set_at((pad, pad + 14), S.RED)
    surf.set_at((pad + _SHIP_W - 1, pad + 14), S.AMBER)
    # hot nozzle pixels just above the plasma jets
    for x in (10, 14):
        surf.set_at((pad + x, pad + 22), S.AMBER_HOT)

    # Hull panelling: a darker centre spine, wing seams and a framed canopy.
    # Only opaque hull pixels are repainted, so the silhouette stays intact.
    def paint(hx: int, hy: int, color) -> None:
        if 0 <= hx < _SHIP_W and 0 <= hy < _SHIP_H and surf.get_at((pad + hx, pad + hy)).a >= 40:
            surf.set_at((pad + hx, pad + hy), color)

    for y in range(7, 19):
        paint(12, y, (66, 80, 110))
    for x in range(7, 11):
        paint(x, 14, (44, 54, 82))
        paint(x, 16, (44, 54, 82))
    for x in range(15, 19):
        paint(x, 14, (44, 54, 82))
        paint(x, 16, (44, 54, 82))
    for x in (10, 14):
        paint(x, 5, (18, 36, 52))
        paint(x, 6, (18, 36, 52))
    for x in (11, 12, 13):
        paint(x, 7, (46, 128, 156))
    paint(12, 8, (36, 104, 130))
    paint(11, 9, (24, 60, 82))
    paint(13, 9, (24, 60, 82))

    # Directional rim light on the upper-left silhouette.  Steel/cyan pixels
    # get a cool highlight; navigation lights are left untouched.
    w, h = surf.get_size()
    for y in range(1, h):
        for x in range(1, w):
            pixel = surf.get_at((x, y))
            if pixel.a < 40:
                continue
            left = surf.get_at((x - 1, y))
            up = surf.get_at((x, y - 1))
            if left.a >= 40 and up.a >= 40:
                continue
            if pixel.b < pixel.r * 1.02:
                continue
            if pixel.r + pixel.g + pixel.b > 560:
                continue
            surf.set_at((x, y), P.mix((pixel.r, pixel.g, pixel.b), (198, 228, 252), 0.42))
    return surf


@lru_cache(maxsize=96)
def _ship_tilted(lean: int, tilt_deg: int) -> pygame.Surface:
    base = _ship_base(lean)
    if tilt_deg == 0:
        return base
    # Positive tilt turns the nose towards screen-right (clockwise).
    return pygame.transform.rotozoom(base, -tilt_deg, 1.0)


def ship(lean: int = 0, tilt_deg: float = 0.0) -> pygame.Surface:
    """Banking delta-wing interceptor, optionally aimed towards the cursor.

    ``tilt_deg`` is quantised to whole degrees and cached.  The default
    ``tilt_deg=0`` preserves the classic sprite and all old callers.
    """
    lean = max(-1, min(1, int(lean)))
    try:
        tilt = int(round(float(tilt_deg)))
    except (TypeError, ValueError):
        tilt = 0
    tilt = max(-35, min(35, tilt))
    return _ship_tilted(lean, tilt)


def draw_ship_hit(surf: pygame.Surface, pos, lean: int, flash: float,
                  tilt_deg: float = 0.0) -> None:
    base = ship(lean, tilt_deg)
    x = int(round(pos[0])) - base.get_width() // 2
    y = int(round(pos[1])) - base.get_height() // 2
    if flash > 0:
        # white-hot impact frame: brighten the hull, keep the silhouette crisp
        hot = base.copy()
        hot.fill((120, 140, 170, int(210 * min(1.0, flash * 3.0))), special_flags=pygame.BLEND_RGBA_ADD)
        surf.blit(hot, (x, y))
    else:
        surf.blit(base, (x, y))


def draw_crosshair(surf: pygame.Surface, x: float, y: float, t: float,
                   color=S.CYAN) -> None:
    """Procedural aiming reticle: breathing ring, four ticks, white centre."""
    cx, cy = int(round(x)), int(round(y))
    pulse = 0.5 + 0.5 * math.sin(t * 5.0)
    r = 6 + int(round(pulse * 1.4))
    # subtle dark backing keeps the reticle readable over the bright colony
    pygame.draw.circle(surf, S.INK, (cx, cy), r + 1, 1)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        p0 = (cx + dx * (r + 2), cy + dy * (r + 2))
        p1 = (cx + dx * (r + 6), cy + dy * (r + 6))
        pygame.draw.line(surf, S.INK, (p0[0] + dx, p0[1] + dy), (p1[0] + dx, p1[1] + dy), 1)
        pygame.draw.line(surf, color if dx == 0 else S.WHITE, p0, p1, 1)
    # four-corner bracket pixels on the ring
    for dx, dy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        p0 = (cx + dx * (r - 1), cy + dy * r)
        p1 = (cx + dx * r, cy + dy * (r - 1))
        pygame.draw.line(surf, color, p0, p1, 1)
    pygame.draw.circle(surf, color, (cx, cy), r, 1)
    surf.fill(S.INK, (cx - 2, cy - 2, 5, 5))
    surf.fill(S.WHITE, (cx - 1, cy - 1, 2, 2))


def draw_engine(surf: pygame.Surface, x: float, y: float, t: float, thrust: float = 1.0) -> None:
    """Twin flickering plasma jets with a soft additive bloom."""
    flick = 0.62 + 0.28 * math.sin(t * 44.0) + 0.12 * math.sin(t * 97.0 + 1.3)
    flick = max(0.35, min(1.0, flick))
    for dx in (-3, 3):
        length = max(2, int(7 * thrust * flick))
        cx = int(x + dx)
        # outer flame
        pygame.draw.polygon(
            surf, S.AMBER_DIM,
            [(cx - 2, int(y)), (cx + 2, int(y)), (cx, int(y + length + 1))],
        )
        # hot core
        core = max(2, length - 2)
        pygame.draw.polygon(
            surf, S.AMBER,
            [(cx - 1, int(y)), (cx + 1, int(y)), (cx, int(y + core))],
        )
        if length >= 4:
            pygame.draw.line(surf, S.AMBER_HOT, (cx, int(y)), (cx, int(y + max(2, length // 2))))
            surf.fill(S.WHITE, (cx, int(y), 1, 2))
    blit_glow(surf, x, y + 3, 13, S.AMBER, 46 if thrust > 0.4 else 26)
    blit_glow(surf, x, y + 1, 5, S.AMBER_HOT, 50 if thrust > 0.4 else 30)


def draw_shield(surf: pygame.Surface, pos, t: float, charges: int) -> None:
    """Layered hexagonal deflector bubble around the ship."""
    x, y = int(pos[0]), int(pos[1])
    r = 17 + int(math.sin(t * 5.0) * 1.2)
    col = S.CYAN if charges > 1 else S.CYAN_DIM
    # faint additive halo
    blit_glow(surf, x, y, r + 4, col, 26 if charges > 1 else 16)
    # segmented hex-style ring
    for i in range(6):
        a0 = t * 1.4 + i * math.tau / 6 + 0.12
        a1 = a0 + math.tau / 6 - 0.26
        p0 = (x + int(math.cos(a0) * r), y + int(math.sin(a0) * r * 0.82))
        p1 = (x + int(math.cos(a1) * r), y + int(math.sin(a1) * r * 0.82))
        pygame.draw.line(surf, col, p0, p1, 1)
        # bright vertex spark
        ang = t * 2.4 + i * math.tau / 6
        vx = x + int(math.cos(ang) * (r + 1))
        vy = y + int(math.sin(ang) * (r + 1) * 0.84)
        if i % 2 == 0:
            surf.fill(S.WHITE, (vx, vy, 1, 1))
    if charges > 1:
        pygame.draw.arc(surf, S.CYAN_DARK, (x - r - 2, y - r - 2, (r + 2) * 2, (r + 2) * 2), 0.4 + t, 2.2 + t, 1)


# ---------------------------------------------------------------------------
# Meteors
# ---------------------------------------------------------------------------

METEOR_SIZES = {"small": 6, "medium": 10, "large": 16}
_METEOR_VARIANTS = 4
_METEOR_ROT_CACHE: dict[tuple[int, int, int, int], pygame.Surface] = {}


def _meteor_base(size: str, variant: int, seed_extra: int = 0) -> pygame.Surface:
    radius = METEOR_SIZES[size]
    rng = random.Random(hash((size, variant, seed_extra)) & 0xFFFFFFFF)
    pad = 3
    dim = radius * 2 + pad * 2
    surf = _new(dim, dim)
    cx = cy = dim / 2
    points = []
    steps = 11
    for i in range(steps):
        ang = math.tau * i / steps
        wob = 1.0 + rng.uniform(-0.26, 0.18)
        points.append((cx + math.cos(ang) * radius * wob, cy + math.sin(ang) * radius * wob))
    pygame.draw.polygon(surf, S.STEEL_DARK, points)
    pygame.draw.polygon(surf, S.INK, points, 1)
    inner = [(cx + (px - cx) * 0.72, cy + (py - cy) * 0.72) for px, py in points]
    pygame.draw.polygon(surf, S.STEEL_MID, inner)
    # craters
    craters = []
    for _ in range(max(2, radius // 4)):
        a = rng.uniform(0, math.tau)
        d = rng.uniform(0, radius * 0.45)
        rr = max(1, int(radius * rng.uniform(0.14, 0.3)))
        pos = (cx + math.cos(a) * d, cy + math.sin(a) * d)
        craters.append((pos, rr))
    for (px, py), rr in craters:
        pygame.draw.circle(surf, S.STEEL_DARK, (int(px), int(py)), rr)
        pygame.draw.circle(surf, S.STEEL_DARK, (int(px), int(py)), rr, 1)
    # rim light upper-left
    rim = [(cx + (px - cx) * 0.94, cy + (py - cy) * 0.94) for px, py in points]
    pygame.draw.lines(surf, S.STEEL, False, rim[: max(3, len(rim) // 2)])
    # bright dust specks
    for _ in range(3):
        x = int(cx + rng.uniform(-radius * 0.6, radius * 0.6))
        y = int(cy + rng.uniform(-radius * 0.6, radius * 0.6))
        surf.set_at((x, y), S.STEEL)
    # hot fissures for a burning look
    if variant % 2 == 0:
        for _ in range(3):
            x = int(cx + rng.uniform(-radius * 0.5, radius * 0.5))
            y = int(cy + rng.uniform(-radius * 0.5, radius * 0.5))
            pygame.draw.line(surf, S.AMBER_DIM, (x, y), (x + rng.randint(-2, 2), y + rng.randint(1, 3)))
            pygame.draw.circle(surf, S.AMBER, (x, y), 1)
    return surf


@lru_cache(maxsize=64)
def meteor_sprite(size: str, variant: int, frame: int = 0) -> pygame.Surface:
    """Cached rotating frames (16 steps) of a rocky meteor."""
    angle = (frame % 16) * 22.5
    base = _meteor_base(size, variant % _METEOR_VARIANTS)
    key = (size, variant, frame, 0)
    cached = _METEOR_ROT_CACHE.get(key)
    if cached is None:
        cached = pygame.transform.rotate(base, angle)
        _METEOR_ROT_CACHE[key] = cached
    return cached


def meteor_radius(size: str) -> int:
    return METEOR_SIZES[size] + 1


# ---------------------------------------------------------------------------
# Enemies
# ---------------------------------------------------------------------------

def draw_seeker(surf: pygame.Surface, x: float, y: float, t: float, flash: float = 0.0) -> None:
    """Small magenta crab-drone with a bright eye."""
    x, y = int(x), int(y)
    blit_glow(surf, x, y, 15, P.MAGENTA[3], 30)
    wob = math.sin(t * 7.0) * 1.5
    wing = [(x - 9, y - 1 + wob), (x - 3, y - 4), (x - 3, y + 3)]
    pygame.draw.polygon(surf, S.MAGENTA_DIM, wing)
    pygame.draw.polygon(surf, S.INK, wing, 1)
    wing = [(x + 9, y - 1 - wob), (x + 3, y - 4), (x + 3, y + 3)]
    pygame.draw.polygon(surf, S.MAGENTA_DIM, wing)
    pygame.draw.polygon(surf, S.INK, wing, 1)
    body = [(x, y - 6), (x + 5, y), (x, y + 6), (x - 5, y)]
    pygame.draw.polygon(surf, S.MAGENTA, body)
    pygame.draw.polygon(surf, S.INK, body, 1)
    pygame.draw.circle(surf, S.INK, (x, y), 3)
    pygame.draw.circle(surf, S.AMBER_HOT if flash <= 0 else S.WHITE, (x, y), 2)
    pygame.draw.circle(surf, S.MAGENTA_DIM, (x, y), 2, 1)


def draw_herald(surf: pygame.Surface, x: float, y: float, t: float, flash: float = 0.0) -> None:
    """Hovering eye that spits aimed bolts."""
    x, y = int(x), int(y)
    blit_glow(surf, x, y, 17, P.MAGENTA[3], 28)
    for i in range(3):
        sway = math.sin(t * 3.0 + i * 2.1) * 4
        pygame.draw.line(surf, S.MAGENTA_DIM, (x - 4 + i * 4, y + 5), (x - 4 + i * 4 + sway, y + 12), 1)
    pygame.draw.ellipse(surf, S.MAGENTA_DIM, (x - 8, y - 7, 16, 14))
    pygame.draw.ellipse(surf, S.INK, (x - 8, y - 7, 16, 14), 1)
    pygame.draw.ellipse(surf, S.MAGENTA, (x - 6, y - 5, 12, 10))
    pygame.draw.ellipse(surf, S.INK, (x - 4, y - 4, 8, 8))
    look = int(math.sin(t * 1.6) * 1.5)
    pygame.draw.circle(surf, S.AMBER_HOT if flash <= 0 else S.WHITE, (x + look, y), 2)
    pygame.draw.circle(surf, S.AMBER, (x + look, y), 1)
    # brow
    pygame.draw.line(surf, S.STEEL_DARK, (x - 6, y - 3), (x - 2, y - 5))
    pygame.draw.line(surf, S.STEEL_DARK, (x + 6, y - 3), (x + 2, y - 5))


def draw_ram(surf: pygame.Surface, x: float, y: float, t: float, windup: float = 0.0) -> None:
    """Arrowhead that telegraphs, then dives."""
    x, y = int(x), int(y)
    blit_glow(surf, x, y, 15, P.RED[3], 26)
    body = [(x, y + 8), (x - 6, y - 1), (x - 3, y - 1), (x - 3, y - 7), (x + 3, y - 7), (x + 3, y - 1), (x + 6, y - 1)]
    col = S.RED
    if windup > 0 and int(t * 22) % 2 == 0:
        col = S.WHITE
    pygame.draw.polygon(surf, col, body)
    pygame.draw.polygon(surf, S.INK, body, 1)
    pygame.draw.line(surf, S.RED_DIM, (x - 2, y - 5), (x - 2, y + 3))
    pygame.draw.line(surf, S.RED_DIM, (x + 2, y - 5), (x + 2, y + 3))
    pygame.draw.circle(surf, S.AMBER_HOT, (x, y + 1), 1)


def draw_shard(surf: pygame.Surface, x: float, y: float, t: float) -> None:
    """Memory shard pickup — a slowly turning crystal."""
    x, y = int(x), int(y)
    pulse = 0.7 + 0.3 * math.sin(t * 6.0)
    blit_glow(surf, x, y, int(12 * pulse), S.MAGENTA, 70)
    pts = [(x, y - 7), (x + 4, y - 1), (x, y + 7), (x - 4, y - 1)]
    pygame.draw.polygon(surf, S.MAGENTA, pts)
    pygame.draw.polygon(surf, S.WHITE, [(x, y - 6), (x + 2, y - 2), (x, y + 2), (x - 2, y - 2)])
    pygame.draw.polygon(surf, S.INK, pts, 1)


@lru_cache(maxsize=8)
def pickup_sprite(kind: str) -> pygame.Surface:
    size = 13
    surf = _new(size, size)
    surf.fill((0, 0, 0, 0))
    cx = cy = size // 2
    diamond = [(cx, 0), (size - 1, cy), (cx, size - 1), (0, cy)]
    pygame.draw.polygon(surf, S.INK, diamond)
    pygame.draw.polygon(surf, S.DEEP, [(cx, 1), (size - 2, cy), (cx, size - 2), (1, cy)])
    pygame.draw.polygon(surf, S.STEEL, diamond, 1)
    if kind == "repair":
        pygame.draw.rect(surf, S.GREEN, (cx - 1, cy - 4, 3, 9))
        pygame.draw.rect(surf, S.GREEN, (cx - 4, cy - 1, 9, 3))
        pygame.draw.rect(surf, S.WHITE, (cx, cy - 2, 1, 5))
    elif kind == "rapid":
        pts = [(cx + 1, cy - 4), (cx - 2, cy + 1), (cx, cy + 1), (cx - 1, cy + 4), (cx + 3, cy - 1), (cx + 1, cy - 1)]
        pygame.draw.polygon(surf, S.AMBER_HOT, pts)
        pygame.draw.polygon(surf, S.INK, pts, 1)
    elif kind == "triple":
        for dx in (-3, 0, 3):
            pygame.draw.line(surf, S.CYAN, (cx + dx, cy + 3), (cx + dx, cy - 3), 1)
            pygame.draw.line(surf, S.WHITE, (cx + dx, cy - 3), (cx + dx, cy - 1), 1)
    elif kind == "shield":
        pygame.draw.arc(surf, S.CYAN, (cx - 4, cy - 4, 8, 9), 0.3, math.pi - 0.3, 2)
        pygame.draw.line(surf, S.CYAN, (cx - 4, cy), (cx, cy + 4), 1)
        pygame.draw.line(surf, S.CYAN, (cx + 4, cy), (cx, cy + 4), 1)
    return surf


# ---------------------------------------------------------------------------
# Bosses
# ---------------------------------------------------------------------------

def draw_harvester(surf: pygame.Surface, x: float, y: float, t: float, hp_ratio: float, flash: float = 0.0) -> None:
    """Watch-3 mini boss: a mechanical maw with claws and a glowing core."""
    x, y = int(x), int(y)
    bob = math.sin(t * 1.2) * 3
    y = int(y + bob)
    open_amt = 0.5 + 0.5 * math.sin(t * 2.2)
    # hull
    pygame.draw.ellipse(surf, S.STEEL_DARK, (x - 30, y - 16, 60, 32))
    pygame.draw.ellipse(surf, S.STEEL_MID, (x - 26, y - 13, 52, 26))
    pygame.draw.ellipse(surf, S.INK, (x - 30, y - 16, 60, 32), 1)
    # armour plates
    for side in (-1, 1):
        for i in range(3):
            px = x + side * (16 + i * 5)
            pygame.draw.rect(surf, S.STEEL_DARK, (px - 3, y - 10 + i * 6, 6, 4))
    # claws
    for side in (-1, 1):
        tip = 20 + open_amt * 8
        pygame.draw.line(surf, S.STEEL, (x + side * 22, y - 2), (x + side * tip, y - 10 - open_amt * 4), 3)
        pygame.draw.line(surf, S.STEEL_MID, (x + side * 22, y + 2), (x + side * tip, y + 8 + open_amt * 3), 3)
        pygame.draw.circle(surf, S.INK, (x + side * tip, y - 10 - int(open_amt * 4)), 2)
    # maw
    maw_h = int(6 + open_amt * 5)
    pygame.draw.ellipse(surf, S.INK, (x - 12, y - maw_h // 2, 24, maw_h))
    for i in range(-2, 3):
        pygame.draw.polygon(surf, S.STEEL, [(x + i * 4 - 1, y - maw_h // 2), (x + i * 4 + 1, y - maw_h // 2), (x + i * 4, y - maw_h // 2 + 3)])
    core_col = S.MAGENTA if hp_ratio > 0.5 else S.RED
    r = int(5 + 2 * math.sin(t * 5))
    blit_glow(surf, x, y, 18, core_col, 60)
    pygame.draw.circle(surf, S.INK, (x, y), r + 2)
    pygame.draw.circle(surf, core_col, (x, y), r)
    pygame.draw.circle(surf, S.WHITE if flash > 0 else S.AMBER_HOT, (x, y), max(2, r - 2))
    # antennae
    for side in (-1, 1):
        pygame.draw.line(surf, S.STEEL, (x + side * 10, y - 13), (x + side * 14, y - 22), 1)
        pygame.draw.circle(surf, S.RED if int(t * 4) % 2 else S.RED_DIM, (x + side * 14, y - 22), 1)


def draw_shepherd(surf: pygame.Surface, x: float, y: float, t: float, phase: int, flash: float = 0.0) -> None:
    """Final boss: a vast eye wrapped in petals of dead light.

    The eye used to fill the whole arena and hid every meteor behind its
    petals.  It is drawn at two thirds of the old size, which keeps the
    battle readable without making the Shepherd look harmless.
    """
    x, y = int(x), int(y)
    scale = 2.0 / 3.0
    pulse = 1.0 + 0.04 * math.sin(t * 1.7)
    base_r = 46 * pulse * scale
    # outer aura
    blit_glow(surf, x, y, int(95 * pulse * scale), S.NEBULA_A, 55)
    # petals
    petal_count = 7
    open_amt = {1: 0.55, 2: 0.8, 3: 1.0}.get(phase, 0.5)
    for i in range(petal_count):
        ang = math.tau * i / petal_count + t * 0.12
        length = base_r * (1.45 + 0.22 * open_amt)
        w = int((12 + 8 * open_amt) * scale)
        tipx = x + math.cos(ang) * length
        tipy = y + math.sin(ang) * length
        midx = x + math.cos(ang) * length * 0.55
        midy = y + math.sin(ang) * length * 0.55
        perp = ang + math.pi / 2
        pts = [
            (x + math.cos(perp) * w * 0.5, y + math.sin(perp) * w * 0.5),
            (midx + math.cos(perp) * w, midy + math.sin(perp) * w),
            (tipx + math.cos(perp) * w * 0.35, tipy + math.sin(perp) * w * 0.35),
            (tipx - math.cos(perp) * w * 0.35, tipy - math.sin(perp) * w * 0.35),
            (midx - math.cos(perp) * w, midy - math.sin(perp) * w),
            (x - math.cos(perp) * w * 0.5, y - math.sin(perp) * w * 0.5),
        ]
        pygame.draw.polygon(surf, S.NEBULA_C, pts)
        inner_pts = [(x + (px - x) * 0.82, y + (py - y) * 0.82) for px, py in pts]
        pygame.draw.polygon(surf, S.DUSK, inner_pts)
        pygame.draw.polygon(surf, S.MAGENTA_DIM, pts, 1)
        pygame.draw.circle(surf, S.MAGENTA if flash <= 0 else S.WHITE, (int(tipx), int(tipy)), 2)
    # iris rings
    for i, rr in enumerate((36, 30, 24, 18)):
        col = (S.NEBULA_C, S.DUSK, S.INK, S.MAGENTA_DIM)[i % 4]
        pygame.draw.circle(surf, col, (x, y), int(rr * pulse * scale), 2 if i < 3 else 1)
    # sclera glow
    blit_glow(surf, x, y, int(26 * scale), S.AMBER if phase >= 2 else S.MAGENTA, 60)
    # slit pupil, widening with phase
    pupil_h = max(3, int((9 + phase * 4) * pulse * scale))
    pupil_w = max(3, int((5 + phase) * scale))
    pygame.draw.ellipse(surf, S.AMBER_HOT if flash <= 0 else S.WHITE, (x - pupil_w // 2, y - pupil_h, pupil_w, pupil_h * 2))
    pygame.draw.ellipse(surf, S.INK, (x - max(1, pupil_w // 4), y - pupil_h // 2, max(2, pupil_w // 2), pupil_h))
    pygame.draw.circle(surf, S.WHITE, (x - 1, y - 4), 1)
    # orbiting debris
    for i in range(5):
        ang = t * 0.5 + i * math.tau / 5
        d = (58 + 6 * math.sin(t + i)) * scale
        px, py = x + math.cos(ang) * d, y + math.sin(ang) * d * 0.6
        pygame.draw.rect(surf, S.STEEL_DARK, (int(px), int(py), 2, 2))


# ---------------------------------------------------------------------------
# Portraits (dialogue)
# ---------------------------------------------------------------------------

def portrait_pilot(t: float) -> pygame.Surface:
    surf = _new(34, 34)
    surf.fill((0, 0, 0, 0))
    pygame.draw.rect(surf, S.CYAN_DARK, (2, 2, 30, 30), border_radius=2)
    pygame.draw.rect(surf, S.STEEL_DARK, (6, 24, 22, 8))
    helmet = (8, 6, 20, 18)
    pygame.draw.ellipse(surf, S.STEEL_MID, helmet)
    pygame.draw.ellipse(surf, S.INK, helmet, 1)
    pygame.draw.ellipse(surf, S.CYAN_DARK, (10, 10, 16, 10))
    pygame.draw.ellipse(surf, S.CYAN, (11, 11, 14, 7))
    pygame.draw.ellipse(surf, S.WHITE, (14, 12, 5, 2))
    pygame.draw.rect(surf, S.STEEL, (9, 21, 18, 3))
    pygame.draw.circle(surf, S.AMBER if int(t * 2) % 2 else S.AMBER_DIM, (27, 8), 2)
    return surf


def portrait_sova(t: float) -> pygame.Surface:
    surf = _new(34, 34)
    surf.fill((0, 0, 0, 0))
    pygame.draw.rect(surf, S.CYAN_DARK, (2, 2, 30, 30), border_radius=2)
    pulse = 1 + 1.6 * (0.5 + 0.5 * math.sin(t * 3.0))
    pygame.draw.circle(surf, S.STEEL_DARK, (17, 17), 11)
    pygame.draw.circle(surf, S.DUSK, (17, 17), 10)
    pygame.draw.circle(surf, S.CYAN_DIM, (17, 17), int(pulse), 1)
    pygame.draw.circle(surf, S.CYAN, (17, 17), 7, 1)
    pygame.draw.circle(surf, S.INK, (17, 17), 5)
    pygame.draw.circle(surf, S.CYAN, (17, 17), 4)
    pygame.draw.circle(surf, S.WHITE, (16, 16), 1)
    pygame.draw.line(surf, S.STEEL, (17, 6), (17, 3), 1)
    pygame.draw.circle(surf, S.AMBER if int(t * 3) % 2 else S.AMBER_DIM, (17, 3), 1)
    return surf


def portrait_shepherd(t: float) -> pygame.Surface:
    surf = _new(34, 34)
    surf.fill((0, 0, 0, 0))
    pygame.draw.rect(surf, S.MAGENTA_DIM, (2, 2, 30, 30), border_radius=2)
    pygame.draw.rect(surf, S.DEEP, (3, 3, 28, 28), border_radius=2)
    for i in range(6):
        ang = math.tau * i / 6 + t * 0.3
        px, py = 17 + math.cos(ang) * 12, 17 + math.sin(ang) * 12
        pygame.draw.line(surf, S.NEBULA_C, (17, 17), (px, py), 1)
    pygame.draw.circle(surf, S.INK, (17, 17), 9)
    pygame.draw.circle(surf, S.MAGENTA, (17, 17), 7, 1)
    pygame.draw.ellipse(surf, S.AMBER, (13, 12, 8, 10))
    pygame.draw.ellipse(surf, S.INK, (15, 13, 4, 8))
    pygame.draw.circle(surf, S.WHITE, (15, 14), 1)
    return surf


def portrait_harvester(t: float) -> pygame.Surface:
    surf = _new(34, 34)
    surf.fill((0, 0, 0, 0))
    pygame.draw.rect(surf, S.MAGENTA_DIM, (2, 2, 30, 30), border_radius=2)
    pygame.draw.rect(surf, S.DEEP, (3, 3, 28, 28), border_radius=2)
    # hull and claws
    pygame.draw.ellipse(surf, S.STEEL_DARK, (7, 12, 20, 13))
    pygame.draw.ellipse(surf, S.STEEL_MID, (9, 14, 16, 9))
    open_amt = 0.5 + 0.5 * math.sin(t * 2.0)
    for side in (-1, 1):
        tip = 25 + open_amt * 3
        pygame.draw.line(surf, S.STEEL, (17 + side * 8, 18), (17 + side * tip, 12 - open_amt * 2), 2)
        pygame.draw.line(surf, S.STEEL_MID, (17 + side * 8, 20), (17 + side * tip, 25 + open_amt), 2)
    # glowing core in the maw
    pygame.draw.ellipse(surf, S.INK, (12, 15, 10, 7))
    r = 2 + int(open_amt)
    pygame.draw.circle(surf, S.MAGENTA if int(t * 4) % 2 else S.RED, (17, 18), r + 1)
    pygame.draw.circle(surf, S.WHITE, (17, 18), max(1, r - 1))
    return surf


def portrait_static(t: float) -> pygame.Surface:
    surf = _new(34, 34)
    surf.fill((0, 0, 0, 0))
    pygame.draw.rect(surf, S.STEEL_DARK, (2, 2, 30, 30), border_radius=2)
    rng = random.Random(int(t * 20))
    for _ in range(90):
        x, y = rng.randrange(3, 31), rng.randrange(3, 31)
        surf.set_at((x, y), rng.choice((S.STEEL_MID, S.STEEL_DARK, S.CYAN_DIM, S.INK)))
    return surf


def draw_portrait(surf: pygame.Surface, kind: str, x: int, y: int, t: float) -> None:
    if kind == "sova":
        art = portrait_sova(t)
    elif kind == "shepherd":
        art = portrait_shepherd(t)
    elif kind == "harvester":
        art = portrait_harvester(t)
    elif kind == "static":
        art = portrait_static(t)
    else:
        art = portrait_pilot(t)
    surf.blit(art, (x, y))


# ---------------------------------------------------------------------------
# Background: sky, planet, colony, beam
# ---------------------------------------------------------------------------

def _smoothstep(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def _fbm_grid(width: int, height: int, seed: int, octaves: int = 5,
              cells: int = 3, persistence: float = 0.5) -> list[list[float]]:
    """Cheap 2D fractal value noise, generated once and cached by the caller."""
    total = [[0.0] * width for _ in range(height)]
    amplitude = 1.0
    norm = 0.0
    for octave in range(octaves):
        cell_count = max(2, cells * (2 ** octave))
        rng = random.Random(seed + octave * 101)
        grid_w = cell_count
        grid_h = max(2, int(cell_count * height / width))
        grid = [[rng.random() for _ in range(grid_w + 1)] for _ in range(grid_h + 1)]
        for y in range(height):
            gy = y / height * grid_h
            iy = min(grid_h - 1, int(gy))
            fy = _smoothstep(gy - iy)
            row = total[y]
            for x in range(width):
                gx = x / width * grid_w
                ix = min(grid_w - 1, int(gx))
                fx = _smoothstep(gx - ix)
                a = grid[iy][ix]
                b = grid[iy][ix + 1]
                c = grid[iy + 1][ix]
                d = grid[iy + 1][ix + 1]
                top = a + (b - a) * fx
                bottom = c + (d - c) * fx
                row[x] += (top + (bottom - top) * fy) * amplitude
        norm += amplitude
        amplitude *= persistence
    inv = 1.0 / norm if norm else 1.0
    for row in total:
        for x in range(width):
            row[x] *= inv
    return total


@lru_cache(maxsize=24)
def build_sky(accent: tuple[int, int, int] = S.NEBULA_A, seed: int = 1,
              clear_center: bool = False) -> pygame.Surface:
    """Pre-rendered deep-space backdrop: gradient, fBm nebula and dust.

    The nebula is generated at 160x90 and smoothly enlarged, so it stays
    cheap while the starfield, planet and foreground keep the pixel grid.
    """
    lw, lh = 160, 90
    clouds = _fbm_grid(lw, lh, seed, octaves=5, cells=3)
    detail = _fbm_grid(lw, lh, seed + 77, octaves=4, cells=5)
    low = pygame.Surface((lw, lh), 0, 32)
    accent_mix = max(0.0, min(1.0, accent[2] / 255.0))

    for y in range(lh):
        ty = y / (lh - 1)
        if ty < 0.55:
            base = P.mix(P.SKY_TOP, P.SKY_MID, ty / 0.55)
        else:
            base = P.mix(P.SKY_MID, P.SKY_BOTTOM, (ty - 0.55) / 0.45)
        for x in range(lw):
            tx = x / (lw - 1)
            a = clouds[y][x]
            b = detail[y][x]
            # Diagonal galactic band: the nebula is thickest across the frame.
            band = 1.0 - min(1.0, abs(ty - 0.42 - 0.18 * (tx - 0.5)) * 2.4)
            mask = _smoothstep((a - 0.22) / 0.52) * (0.30 + 0.70 * band)
            # Keep teal and violet as distinct cloud families instead of
            # averaging them into a single desaturated blue.  A hard selector
            # gives each patch one hue; only the borders blend.
            hue_sel = _smoothstep((b - 0.46) / 0.07)
            color = P.mix(P.NEBULA_VIOLET, P.NEBULA_TEAL, hue_sel)
            color = P.mix(color, accent, 0.04 + 0.07 * accent_mix)
            if ty > 0.66:
                color = P.mix(color, P.NEBULA_WARM, (ty - 0.66) / 0.34 * 0.55)
            col = P.mix(base, color, mask * 0.97)
            # Dark dust lanes carve depth through the bright clouds.
            dust = _smoothstep((b - 0.56) / 0.30) * band
            col = P.mix(col, P.DUST, dust * 0.62)
            low.set_at((x, y), col)

    sky = pygame.transform.smoothscale(low, (S.WIDTH, S.HEIGHT))

    # Ordered 4x4 dither: a fine pixel texture that also breaks up banding in
    # the large nebula gradients.  Additive values stay in the 0..3 range.
    bayer = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))
    tile = pygame.Surface((4, 4))
    for ty in range(4):
        for tx in range(4):
            v = bayer[ty][tx] // 5
            tile.set_at((tx, ty), (v, v, min(3, v + 1)))
    dither = pygame.Surface((S.WIDTH, S.HEIGHT))
    dither.fill((0, 0, 0))
    for dy in range(0, S.HEIGHT, 4):
        for dx in range(0, S.WIDTH, 4):
            dither.blit(tile, (dx, dy))
    sky.blit(dither, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

    # Faint diagonal starlight band, added without alpha so the surface stays
    # opaque (the display regression test checks for a missing alpha mask).
    band_low = pygame.Surface((lw, lh))
    band_low.fill((0, 0, 0))
    for y in range(lh):
        for x in range(lw):
            d = abs((y - lh * 0.44) - 0.17 * (x - lw * 0.5))
            if d < 26:
                halo = max(0.0, 1.0 - d / 26.0) ** 2.2
                core = max(0.0, 1.0 - d / 11.0) ** 2.6
                # Broad grey starlight plus a warm-white core: the core lifts
                # the brightest cloud lanes into genuine highlights.
                v = halo * 15 + core * 46
                if v > 0.5:
                    band_low.set_at(
                        (x, y),
                        (min(255, int(v * 1.14)), min(255, int(v * 1.04)), min(255, int(v))),
                    )
    sky.blit(pygame.transform.smoothscale(band_low, (S.WIDTH, S.HEIGHT)), (0, 0),
             special_flags=pygame.BLEND_RGB_ADD)

    # A handful of brighter knots keeps the nebula from looking like a wash.
    rng = random.Random(seed + 991)
    for _ in range(11):
        cx = rng.randrange(20, S.WIDTH - 20)
        cy = rng.randrange(30, S.HEIGHT - 90)
        radius = rng.randrange(22, 58)
        color = rng.choice((P.NEBULA_TEAL, P.NEBULA_VIOLET, accent))
        blit_glow(sky, cx, cy, radius, color, rng.randrange(26, 48))
    # Two warm knots give the backdrop a third colour family and a sense of
    # nearby suns, instead of an all-blue field.
    for cx, cy, radius in ((112, 58, 46), (506, 206, 58)):
        blit_glow(sky, cx, cy, radius, P.NEBULA_WARM, 30)
    # Star-forming cores: compact hot highlights the bloom pass can pick up.
    core_rng = random.Random(seed + 441)
    for _ in range(7):
        cx = core_rng.randrange(40, S.WIDTH - 40)
        cy = core_rng.randrange(30, S.HEIGHT - 110)
        if clear_center and 190 < cx < 450 and cy < 150:
            continue
        radius = core_rng.randrange(14, 26)
        tint = core_rng.choice(((255, 236, 214), (190, 255, 250), (255, 214, 236)))
        blit_glow(sky, cx, cy, radius, tint, core_rng.randrange(80, 120))
    # A handful of hero stars with crisp pixel cross-flares: the brightest
    # points in the sky, and the source of most of the frame's true
    # highlights once bloom is applied.
    flare_rng = random.Random(seed + 1723)
    for _ in range(7):
        cx = flare_rng.randrange(60, S.WIDTH - 60)
        cy = flare_rng.randrange(34, S.HEIGHT - 100)
        if clear_center and 190 < cx < 450 and cy < 155:
            continue
        tint = flare_rng.choice(((214, 244, 255), (255, 232, 196), (255, 210, 236)))
        blit_glow(sky, cx, cy, flare_rng.randrange(34, 48), tint,
                  flare_rng.randrange(195, 240))
        arm = flare_rng.randrange(7, 12)
        for d in range(1, arm + 1):
            f = 1.0 - d / (arm + 1)
            col = tuple(int(c * (0.35 + 0.65 * f)) for c in tint)
            for dx, dy in ((d, 0), (-d, 0), (0, d), (0, -d)):
                x, y = cx + dx, cy + dy
                if 0 <= x < S.WIDTH and 0 <= y < S.HEIGHT:
                    sky.set_at((x, y), col)
        sky.fill((255, 255, 255), (cx - 1, cy - 1, 3, 3))
    # The system's primary sun: a compact white-hot disc with a warm corona
    # and a crisp cross flare.  It anchors the upper-left and supplies a
    # large, readable highlight without flattening the dark sky.
    sx, sy = 112, 62
    blit_glow(sky, sx, sy, 64, (255, 224, 184), 170)
    blit_glow(sky, sx, sy, 32, (255, 244, 226), 160)
    pygame.draw.circle(sky, (255, 250, 236), (sx, sy), 9)
    pygame.draw.circle(sky, (255, 255, 250), (sx, sy), 6)
    for d in range(1, 30):
        f = 1.0 - d / 31.0
        col = (int(255 * (0.28 + 0.72 * f)), int(232 * (0.28 + 0.72 * f)), int(192 * (0.28 + 0.72 * f)))
        for px, py in ((sx - d, sy), (sx + d, sy), (sx, sy - d), (sx, sy + d)):
            if 0 <= px < S.WIDTH and 0 <= py < S.HEIGHT:
                sky.set_at((px, py), col)
    return sky


@lru_cache(maxsize=8)
def planet_sprite(radius: int = 34) -> pygame.Surface:
    """A banded gas giant with atmosphere, ring shadow and night-side lights."""
    pad = 22
    dim = radius * 2 + pad * 2
    surf = _new(dim, dim)
    cx = cy = dim // 2
    light = (-0.55, -0.62, 0.56)  # upper-left key light
    lx, ly, lz = light

    # Soft atmosphere halo behind the body.
    for step in range(7, 0, -1):
        alpha = 8 + (7 - step) * 5
        pygame.draw.circle(surf, (*P.CYAN[3], alpha), (cx, cy), radius + step)
    pygame.draw.circle(surf, (*P.CYAN[2], 26), (cx, cy), radius + 1)

    # Ring (back half).
    ring_rect = (pad - 12, cy - 15, radius * 2 + 24, 30)
    pygame.draw.ellipse(surf, (*P.STEEL[3], 80), ring_rect, 2)
    pygame.draw.ellipse(surf, (*P.CYAN[2], 54), (pad - 4, cy - 10, radius * 2 + 8, 20), 1)

    # Body: latitude bands, terminator and a warm lit limb.
    for y in range(radius * 2 + 1):
        for x in range(radius * 2 + 1):
            dx = (x - radius) / radius
            dy = (y - radius) / radius
            d2 = dx * dx + dy * dy
            if d2 > 1.0:
                continue
            nz = math.sqrt(max(0.0, 1.0 - d2))
            lam = max(0.0, dx * lx + dy * ly + nz * lz)
            band = 0.5 + 0.5 * math.sin(dy * 9.5 + 0.8 + math.sin(dy * 3.2) * 0.4)
            base = P.mix((34, 64, 118), (92, 54, 132), band * 0.65)
            shade = 0.16 + 1.08 * (lam ** 0.85)
            col = (
                min(255, int(base[0] * shade)),
                min(255, int(base[1] * shade)),
                min(255, int(base[2] * shade)),
            )
            if lam > 0.52:
                col = P.mix(col, (255, 238, 209), (lam - 0.52) * 1.08)
            # Hot specular glint on the lit upper-left limb.
            if lam > 0.86:
                col = P.mix(col, (255, 252, 240), (lam - 0.86) * 2.1)
            surf.set_at((pad + x, pad + y), col)

    # Storms and cloud belts.
    rng = random.Random(radius * 31 + 7)
    for _ in range(7):
        a = rng.uniform(0, math.tau)
        dd = rng.uniform(0, radius * 0.72)
        sx = int(cx + math.cos(a) * dd)
        sy = int(cy + math.sin(a) * dd * 0.7)
        rr = rng.randint(2, max(3, radius // 11))
        shade = P.mix((26, 44, 82), (128, 72, 140), rng.random() * 0.5)
        pygame.draw.ellipse(surf, (*shade, 150), (sx - rr, sy - rr // 2, rr * 2, rr))

    # Night-side city lights: tiny warm pixels, only on the dark hemisphere.
    for _ in range(max(18, radius * 2)):
        a = rng.uniform(0, math.tau)
        dd = math.sqrt(rng.random()) * radius * 0.86
        sx = int(cx + math.cos(a) * dd)
        sy = int(cy + math.sin(a) * dd * 0.9)
        dx = (sx - cx) / radius
        dy = (sy - cy) / radius
        d2 = dx * dx + dy * dy
        if d2 > 0.90:
            continue
        nz = math.sqrt(max(0.0, 1.0 - d2))
        if dx * lx + dy * ly + nz * lz > 0.12:
            continue
        surf.set_at((sx, sy), rng.choice((P.AMBER[4], P.AMBER[5], P.CYAN[3])))

    # Ring shadow across the body.
    pygame.draw.arc(surf, (*P.DUST, 90), ring_rect, math.pi * 1.02, math.tau * 0.98, 3)

    # Rim light on the lit limb.
    pygame.draw.arc(surf, (*P.CYAN[4], 180), (pad, pad, radius * 2, radius * 2), 1.45, 3.55, 1)
    pygame.draw.arc(surf, (*P.AMBER[5], 120), (pad, pad, radius * 2, radius * 2), 3.45, 4.15, 1)

    # Ring (front half over the body).
    pygame.draw.arc(surf, (*P.STEEL[5], 180), ring_rect, math.pi, math.tau, 2)
    pygame.draw.arc(surf, (*P.CYAN[3], 130), (pad - 4, cy - 10, radius * 2 + 8, 20), math.pi, math.tau, 1)

    # A small moon catches the same key light.
    mx = pad + int(radius * 1.42)
    my = pad + int(radius * 0.42)
    pygame.draw.circle(surf, (*P.STEEL[2], 60), (mx, my), max(2, radius // 12) + 1)
    pygame.draw.circle(surf, P.STEEL[4], (mx, my), max(2, radius // 12))
    pygame.draw.circle(surf, P.STEEL[6], (mx - 1, my - 1), max(1, radius // 26))
    return surf


def build_colony() -> pygame.Surface:
    """Silhouette of the colony at the bottom edge, with lights, domes and
    a lit docking gantry.  All landmarks scale with the canvas width so the
    skyline keeps its old proportions at 640x360."""
    k = S.WORLD_SCALE
    def sx(v):
        return int(round(v * k))
    def sr(v):
        return int(round(v * k))
    base_h = 26
    base_ground = 17
    h = max(base_h, sr(base_h))
    ground = sr(base_ground)
    surf = _new(S.WIDTH, h)
    # distant ridge / antenna forest behind the ground line
    for rx, rh, rw in ((16, 3, 22), (72, 4, 22), (150, 2, 22), (228, 4, 22), (312, 3, 22), (360, 5, 22)):
        pygame.draw.rect(surf, S.DEEP, (sx(rx), ground - sr(rh), sx(rw), sr(rh)))
    pygame.draw.rect(surf, S.VOID, (0, ground, S.WIDTH, h - ground))
    pygame.draw.line(surf, S.AMBER_DIM, (0, ground), (S.WIDTH, ground))
    # domes with inner ribs and a rim highlight
    for cx, r in ((44, 11), (92, 7), (300, 13), (344, 8), (262, 6)):
        cx, r = sx(cx), sr(r)
        pygame.draw.circle(surf, S.VOID, (cx, ground), r)
        pygame.draw.circle(surf, S.STEEL_DARK, (cx, ground), r, 1)
        pygame.draw.arc(surf, S.AMBER_DIM, (cx - r, ground - r, r * 2, r * 2), 0.25, math.pi - 0.25, 1)
        pygame.draw.arc(surf, S.STEEL_DARK, (cx - r + 2, ground - r + 2, r * 2 - 4, r * 2 - 4), 0.6, 2.4, 1)
        if r >= 8:
            pygame.draw.line(surf, S.STEEL_DARK, (cx, ground - r + 1), (cx, ground - 2), 1)
            pygame.draw.line(surf, S.STEEL_DARK, (cx - r + 3, ground - 3), (cx + r - 3, ground - 3), 1)
    # habitat blocks with window strips
    for bx, bw, bh in ((128, 18, 8), (214, 12, 6), (270, 9, 5)):
        bx, bw, bh = sx(bx), sx(bw), sr(bh)
        pygame.draw.rect(surf, S.VOID, (bx, ground - bh, bw, bh))
        pygame.draw.rect(surf, S.STEEL_DARK, (bx, ground - bh, bw, bh), 1)
        for wx in range(bx + 3, bx + bw - 2, 4):
            surf.set_at((wx, ground - bh + 3), S.AMBER_DIM)
    # antennae
    for ax, ah in ((120, 12), (196, 9), (238, 14), (326, 11)):
        ax, ah = sx(ax), sr(ah)
        pygame.draw.line(surf, S.STEEL_DARK, (ax, ground - 1), (ax, ground - 1 - ah), 1)
        pygame.draw.circle(surf, S.CYAN_DIM, (ax, ground - 1 - ah), 1)
        if ax in (sx(120), sx(326)):
            pygame.draw.line(surf, S.STEEL_DARK, (ax - 2, ground - 5), (ax, ground - 7), 1)
    # beacon tower (centre of the canvas) with buttresses and core
    cx = S.WIDTH // 2
    tower = [(cx - 11, ground), (cx - 8, 0), (cx + 8, 0), (cx + 11, ground)]
    pygame.draw.polygon(surf, S.VOID, tower)
    pygame.draw.line(surf, S.STEEL_DARK, (cx - 8, 1), (cx - 11, ground - 1), 1)
    pygame.draw.line(surf, S.STEEL_DARK, (cx + 8, 1), (cx + 11, ground - 1), 1)
    pygame.draw.rect(surf, S.STEEL_MID, (cx - 4, 0, 8, 6))
    pygame.draw.rect(surf, S.AMBER, (cx - 1, 0, 2, 2))
    for ty in (sr(6), sr(11), sr(15)):
        pygame.draw.line(surf, S.STEEL_DARK, (cx - 5, ty), (cx + 5, ty), 1)
    # docking gantry arm
    pygame.draw.line(surf, S.STEEL_DARK, (sx(304), ground - sr(13)), (sx(322), ground - sr(13)), 2)
    pygame.draw.line(surf, S.STEEL_DARK, (sx(318), ground - sr(13)), (sx(318), ground - sr(5)), 1)
    surf.set_at((min(S.WIDTH - 1, sx(322)), ground - sr(14)), S.RED)
    # window lights (density grows with the larger bottom strip)
    rng = random.Random(12)
    for _ in range(140):
        x = rng.randrange(8, max(9, S.WIDTH - 8))
        y = rng.randrange(min(h - 1, ground + 1), h)
        col = rng.choice((S.AMBER_DIM, S.AMBER, S.CYAN_DIM, S.STEEL_DARK))
        surf.set_at((x, y), col)
    # perimeter lamps
    for lx in range(sx(18), S.WIDTH, max(1, sx(36))):
        surf.set_at((lx, ground), S.AMBER)
    return surf


def build_orbital_station(accent: tuple[int, int, int] = S.CYAN) -> pygame.Surface:
    """Distant orbital relay drifting behind the playfield.

    A pre-rendered silhouette with a ring truss, solar wings and a small hub.
    The animated beacon and running lights are added at draw time.
    """
    w, h = 132, 46
    surf = _new(w, h)
    body = S.VOID
    edge = S.STEEL_DARK
    mid = S.STEEL_MID
    # ring truss (flattened ellipse)
    pygame.draw.ellipse(surf, edge, (8, 11, 116, 28), 2)
    pygame.draw.ellipse(surf, body, (12, 14, 108, 22), 1)
    pygame.draw.arc(surf, S.STEEL_DARK, (8, 11, 116, 28), 3.4, 5.6, 1)
    # hub
    pygame.draw.rect(surf, body, (52, 15, 28, 18))
    pygame.draw.rect(surf, edge, (52, 15, 28, 18), 1)
    pygame.draw.rect(surf, mid, (58, 19, 16, 10))
    pygame.draw.rect(surf, body, (61, 22, 10, 4))
    # solar wings
    for x0 in (18, 88):
        pygame.draw.rect(surf, body, (x0, 19, 26, 10))
        pygame.draw.rect(surf, edge, (x0, 19, 26, 10), 1)
        for gx in range(x0 + 5, x0 + 26, 6):
            pygame.draw.line(surf, S.CYAN_DARK, (gx, 20), (gx, 27), 1)
        pygame.draw.line(surf, S.CYAN_DARK, (x0 + 1, 24), (x0 + 25, 24), 1)
    # spokes and spine
    pygame.draw.line(surf, edge, (66, 14), (66, 4), 1)
    pygame.draw.line(surf, edge, (66, 4), (80, 7), 1)
    pygame.draw.circle(surf, accent, (80, 7), 1)
    pygame.draw.line(surf, edge, (40, 25), (52, 25), 2)
    pygame.draw.line(surf, edge, (80, 25), (92, 25), 2)
    # docking pods
    pygame.draw.rect(surf, body, (42, 21, 10, 8))
    pygame.draw.rect(surf, edge, (42, 21, 10, 8), 1)
    pygame.draw.rect(surf, body, (80, 21, 10, 8))
    pygame.draw.rect(surf, edge, (80, 21, 10, 8), 1)
    return surf


def draw_orbital_station(surf: pygame.Surface, sprite: pygame.Surface, x: int, y: int,
                         t: float, accent: tuple[int, int, int] = S.CYAN) -> None:
    """Blit the relay and animate its beacon/running lights."""
    surf.blit(sprite, (x, y))
    blink = 0.45 + 0.55 * math.sin(t * 2.2)
    art_x, art_y = x + 80, y + 7
    blit_glow(surf, art_x, art_y, 10, accent, int(26 + 26 * blink))
    surf.fill(S.WHITE if blink > 0.55 else accent, (art_x, art_y, 1, 1))
    # warm habitat windows on the hub
    win = int(t * 1.4) % 9
    for i, wx in enumerate((55, 58, 61, 64, 67, 70, 73, 76)):
        if i == win:
            continue
        surf.fill(S.AMBER_DIM if i % 2 else S.CYAN_DIM, (x + wx, y + 17, 2, 1))
    # wing tip strobes
    if int(t * 2.6) % 2 == 0:
        surf.fill(S.RED, (x + 17, y + 23, 1, 1))
    else:
        surf.fill(S.AMBER, (x + 114, y + 23, 1, 1))


def build_beam() -> pygame.Surface:
    """Additive-ish vertical light shaft from the beacon (alpha blitted)."""
    w, h = 54, S.HEIGHT
    surf = _new(w, h)
    for y in range(h):
        t = y / h
        base_alpha = 10 + 64 * t
        for x in range(w):
            d = abs(x - w / 2) / (w / 2)
            a = int(base_alpha * (1 - d) ** 2.6)
            if a > 0:
                surf.set_at((x, y), (*S.AMBER, a))
    # hot core, with a white-hot filament brightening toward the beacon
    for y in range(0, h, 1):
        t = y / h
        a = int(26 + 128 * t)
        pygame.draw.line(surf, (*S.AMBER_HOT, a), (w // 2 - 1, y), (w // 2 + 1, y))
    for y in range(h // 3, h):
        t = (y - h / 3) / (2 * h / 3)
        surf.set_at((w // 2, y), (255, 252, 240, int(60 + 150 * t)))
    return surf


@lru_cache(maxsize=4)
def build_grade(w: int = S.WIDTH, h: int = S.HEIGHT) -> pygame.Surface:
    """Additive split-tone grade: cool space above, warm deck light below.

    The values stay low (5-20 per channel) so the grade lifts the mids without
    turning the black of space grey.  It is applied before the vignette and
    after the threshold bloom.
    """
    surf = pygame.Surface((w, h))
    for y in range(h):
        t = y / max(1, h - 1)
        # Cool indigo in the sky, a warm amber kiss near the colony line.
        # The lift is deliberately stronger in the mids than in the shadows:
        # the matching scene "punch" subtracts a flat value first, so black
        # space stays black while ships, nebula and UI gain presence.
        r = int(10 + 10 * t * t + 3 * t)
        g = int(11 + 5 * t)
        b = int(18 - 11 * t)
        pygame.draw.line(surf, (min(255, r), min(255, g), min(255, b)), (0, y), (w, y))
    return surf


def build_vignette(w: int = S.WIDTH, h: int = S.HEIGHT) -> pygame.Surface:
    """Soft corner darkening, generated at low resolution for speed."""
    lw, lh = max(2, w // 4), max(2, h // 4)
    low = _new(lw, lh)
    cx, cy = lw / 2, lh / 2
    max_d = math.hypot(cx, cy)
    for y in range(lh):
        for x in range(lw):
            d = math.hypot(x - cx, y - cy) / max_d
            if d > 0.66:
                a = int(64 * ((d - 0.66) / 0.34) ** 1.45)
                if a > 0:
                    low.set_at((x, y), (0, 0, 0, min(72, a)))
    return pygame.transform.smoothscale(low, (w, h))


def build_scanlines(w: int, h: int, step: int = 3) -> pygame.Surface:
    surf = _new(w, h)
    for y in range(0, h, step):
        pygame.draw.line(surf, (0, 0, 0, 18), (0, y), (w, y))
    return surf


def build_ship_icon() -> pygame.Surface:
    """Tiny ship used by the HUD / logo."""
    return pygame.transform.scale(ship(0), (11, 10))


def mission_badge(t: float, color=S.AMBER) -> pygame.Surface:
    surf = _new(13, 13)
    ang = t * 2
    for i in range(6):
        a = ang + math.tau * i / 6
        pygame.draw.line(surf, color, (6, 6), (6 + math.cos(a) * 6, 6 + math.sin(a) * 6), 1)
    pygame.draw.circle(surf, S.INK, (6, 6), 3)
    pygame.draw.circle(surf, color, (6, 6), 2)
    return surf
