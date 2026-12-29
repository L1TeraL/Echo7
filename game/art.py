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

from . import font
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
    radius = max(1, int(round(radius)))
    g = glow(radius, color, strength)
    target.blit(g, (int(x) - radius, int(y) - radius), special_flags=pygame.BLEND_ADD)


def dim_sprite(sprite: pygame.Surface, factor: float) -> pygame.Surface:
    """Return a darkened copy of a sprite (keeps alpha, scales RGB only)."""
    out = sprite.copy()
    v = max(0, min(255, int(round(255 * factor))))
    out.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
    return out


def star_sprite(color=S.STAR) -> pygame.Surface:
    rows = [".w.", "www", ".w."]
    return sprite_from_rows(rows, {"w": color})


# ---------------------------------------------------------------------------
# Player ship
# ---------------------------------------------------------------------------

# 25x24 twin-engine interceptor.  Each row stores its left 12 pixels plus the
# centre pixel and is mirrored, giving a crisp arrowhead silhouette with swept
# wings, a cyan canopy and two separated engine pods.
_SHIP_W = 33
_SHIP_H = 32
_SHIP_HALF = []  # kept for backwards compatibility; the hull is drawn procedurally below.

_SHIP_PALETTE = {
    "light": P.STEEL[5],
    "hi": P.STEEL[4],
    "mid": P.STEEL[3],
    "low": P.STEEL[2],
    "dark": P.STEEL[1],
    "ink": P.STEEL[0],
    "glass": P.CYAN[2],
    "glass_hi": P.CYAN[3],
    "glass_hot": P.CYAN[4],
    "amber": P.AMBER[4],
    "amber_hot": P.AMBER[5],
    "red": P.RED[4],
}


def _mirror_x(pts, w: int = _SHIP_W):
    return [(w - 1 - x, y) for x, y in pts]


def _draw_outline(surf: pygame.Surface, color, pad: int = 2) -> None:
    """Crisp 1px ink outline around an opaque silhouette (no anti-aliasing)."""
    w, h = surf.get_size()
    edge: list[tuple[int, int]] = []
    for y in range(h):
        for x in range(w):
            if surf.get_at((x, y)).a < 40:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and surf.get_at((nx, ny)).a < 40:
                    edge.append((x, y))
                    break
    for x, y in edge:
        surf.set_at((x, y), color)


@lru_cache(maxsize=4)
def _ship_base(lean: int = 0) -> pygame.Surface:
    """Native 37x36 hero interceptor: 33x32 hull plus a 2px outline pad.

    Layered pixel art drawn with polygons and explicit pixel passes: swept
    delta wings, twin engine pods with hot nozzles, a glass canopy with a
    highlight, armour seams, amber squadron stripes, nav lights, rivets,
    scuffs and a cool rim light on the upper-left silhouette.
    """
    lean = max(-1, min(1, int(lean)))
    pad = 2
    w, h = _SHIP_W, _SHIP_H
    surf = _new(w + pad * 2, h + pad * 2)

    def draw_poly(color, pts, width=0):
        pygame.draw.polygon(surf, color, [(x + pad, y + pad) for x, y in pts], width)

    def draw_line(color, a, b, width=1):
        pygame.draw.line(surf, color, (a[0] + pad, a[1] + pad), (b[0] + pad, b[1] + pad), width)

    # -- swept delta wings (dark under-layer + main plates) ----------------
    for side in (0, 1):
        m = (lambda pts: _mirror_x(pts)) if side else (lambda pts: pts)
        # wing root shadow layer
        draw_poly(P.STEEL[1], m([(11, 11), (4, 21), (7, 26), (12, 23), (15, 20)]))
        # main wing plate
        draw_poly(P.STEEL[3], m([(12, 13), (2, 24), (3, 28), (9, 29), (14, 25), (16, 21)]))
        # inner wing highlight panel
        draw_poly(P.STEEL[4], m([(12, 15), (6, 23), (7, 25), (12, 23), (15, 20)]))
        # wing tip fin
        draw_poly(P.STEEL[2], m([(3, 26), (1, 30), (6, 30), (9, 28)]))
        # leading edge highlight
        draw_line(P.STEEL[5], m([(12, 13)])[0], m([(2, 24)])[0])
        # panel seams
        draw_line(P.STEEL[1], m([(11, 17)])[0], m([(4, 25)])[0])
        draw_line(P.STEEL[1], m([(10, 23)])[0], m([(13, 22)])[0])
        # amber squadron stripes
        draw_line(P.AMBER[4], m([(7, 26)])[0], m([(10, 25)])[0], 1)
        mm = m([(8, 24)])[0]
        surf.set_at((mm[0] + pad, mm[1] + pad), P.AMBER[5])

    # -- twin engine pods ---------------------------------------------------
    for side in (0, 1):
        m = (lambda pts: _mirror_x(pts)) if side else (lambda pts: pts)
        pod = m([(10, 22), (15, 22), (15, 30), (12, 30), (10, 28)])
        draw_poly(P.STEEL[1], pod)
        xs = [p[0] for p in pod]
        ys = [p[1] for p in pod]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        pygame.draw.rect(surf, P.STEEL[2], (x0 + pad + 1, y0 + pad + 1, x1 - x0, y1 - y0 - 1))
        pygame.draw.line(surf, P.STEEL[4], (x0 + pad + 1, y0 + pad + 1), (x1 - 1 + pad, y0 + pad + 1))
        pygame.draw.rect(surf, S.INK, (x0 + pad + 2, y1 - 3 + pad, x1 - x0 - 2, 3))
        nozzle_x = (x0 + x1) // 2 + pad
        surf.fill(P.AMBER[4], (nozzle_x - 1, y1 - 2 + pad, 3, 2))
        surf.fill(S.AMBER_HOT, (nozzle_x, y1 - 2 + pad, 1, 2))
        # intake vent
        vx = (x0 + x1) // 2 - 1 + pad
        surf.fill(P.STEEL[1], (vx, y0 + 2 + pad, 3, 2))

    # -- fuselage -----------------------------------------------------------
    body = [(16, 1), (20, 7), (22, 14), (21, 22), (19, 28), (17, 31), (14, 31), (12, 28), (10, 22), (9, 14), (11, 7)]
    draw_poly(P.STEEL[3], body)
    # lit left face / shaded right face (key light upper-left)
    draw_poly(P.STEEL[4], [(16, 2), (19, 8), (20, 14), (19, 22), (17, 28), (16, 30), (14, 26), (12, 18), (12, 10), (14, 5)])
    draw_poly(P.STEEL[2], [(17, 7), (20, 10), (21, 16), (20, 23), (18, 29), (16, 30), (18, 21), (18, 13)])
    # central spine and nose highlight
    draw_line(P.STEEL[2], (16, 4), (16, 27))
    draw_line(P.STEEL[5], (15, 3), (15, 7))
    surf.fill(S.WHITE, (16 - 1 + pad, 3 + pad, 2, 2))
    # armour seams
    for yy, hw in ((13, 4), (20, 5), (26, 4)):
        draw_line(P.STEEL[1], (16 - hw, yy), (16 + hw, yy))
    draw_line(P.STEEL[4], (16 - 4, 14), (16 + 4, 14))
    # amber tactical stripe across the nose flank
    draw_line(P.AMBER[4], (14, 10), (14, 12))
    draw_line(P.AMBER[4], (18, 10), (18, 12))
    # wing root amber chevrons
    draw_line(P.AMBER[4], (12, 19), (10, 21))
    draw_line(P.AMBER[4], (20, 19), (22, 21))

    # -- glass canopy -------------------------------------------------------
    glass = [(16, 8), (19, 11), (19, 16), (16, 20), (13, 16), (13, 11)]
    draw_poly(P.CYAN[1], glass)
    draw_poly(P.CYAN[2], [(16, 9), (18, 12), (18, 16), (16, 18), (14, 16), (14, 12)])
    draw_poly(P.CYAN[3], [(16, 10), (17, 13), (17, 15), (16, 16), (15, 15), (15, 13)])
    draw_poly(P.CYAN[4], [(15, 11), (16, 11), (16, 12), (15, 12)])
    draw_line(S.WHITE, (15, 11), (16, 11))
    # canopy frame
    draw_line(P.STEEL[1], (13, 16), (16, 20))
    draw_line(P.STEEL[1], (19, 16), (16, 20))
    draw_line(P.STEEL[4], (16, 8), (16, 10))

    # -- rivets, scuffs and wear (deterministic) ----------------------------
    rng = random.Random(707)
    wear_dark = (P.STEEL[1], P.STEEL[2])
    wear_light = (P.STEEL[4], P.STEEL[5])
    scuffs = 0
    for _ in range(90):
        if scuffs >= 12:
            break
        x = rng.randrange(pad + 2, pad + w - 2)
        y = rng.randrange(pad + 4, pad + h - 3)
        px = surf.get_at((x, y))
        if px.a < 40 or (px.r, px.g, px.b) in (S.INK,):
            continue
        # only scuff steel hull, never the glass, lights or stripes
        if px.b < px.r * 1.1:
            continue
        col = rng.choice(wear_dark if rng.random() < 0.6 else wear_light)
        surf.set_at((x, y), col)
        scuffs += 1
    for rx, ry in ((13, 24), (19, 24), (14, 28), (18, 28), (12, 16), (20, 16)):
        surf.set_at((rx + pad, ry + pad), P.STEEL[5])

    # -- extra HD-pixel detail pass: additional seams, vents and glints -----
    for side in (0, 1):
        m = (lambda pts: _mirror_x(pts)) if side else (lambda pts: pts)
        # secondary wing panel seam + inner rivet glint
        draw_line(P.STEEL[2], m([(13, 18)])[0], m([(9, 27)])[0])
        draw_line(P.STEEL[5], m([(12, 15)])[0], m([(9, 20)])[0])
        rv = m([(9, 26)])[0]
        surf.set_at((rv[0] + pad, rv[1] + pad), P.STEEL[5])
        # small intake glow on each wing root
        iv = m([(13, 20)])[0]
        surf.set_at((iv[0] + pad, iv[1] + pad), P.AMBER[5])
    # dorsal spine highlight ticks and an extra cockpit reflection pixel
    draw_line(P.STEEL[5], (16, 22), (16, 25))
    surf.set_at((17 + pad, 11 + pad), P.CYAN[5])
    surf.set_at((14 + pad, 15 + pad), P.CYAN[1])
    # engine pod heat-sink bands
    for side in (0, 1):
        for yy in (24, 26):
            sx = (11 if side == 0 else w - 13)
            surf.fill(P.STEEL[1], (sx + pad, yy + pad, 2, 1))
    # sensor dome glint near the nose
    surf.set_at((16 + pad, 6 + pad), P.CYAN[4])

    # -- navigation lights: red to port (left), amber/green to starboard --
    surf.fill(P.RED[4], (1 + pad, 27 + pad, 2, 2))
    surf.fill(S.WHITE, (1 + pad, 27 + pad, 1, 1))
    surf.fill(P.AMBER[4], (w - 3 + pad, 27 + pad, 2, 2))
    surf.fill(S.WHITE, (w - 2 + pad, 27 + pad, 1, 1))
    # bright wing tip pixels
    surf.set_at((2 + pad, 25 + pad), P.RED[4])
    surf.set_at((w - 3 + pad, 25 + pad), S.AMBER_HOT)

    # -- crisp ink outline around the whole silhouette ----------------------
    _draw_outline(surf, S.INK)

    # -- directional rim light on the upper-left silhouette -----------------
    pw, ph = surf.get_size()
    for y in range(1, ph):
        for x in range(1, pw):
            pixel = surf.get_at((x, y))
            if pixel.a < 40:
                continue
            left = surf.get_at((x - 1, y))
            up = surf.get_at((x, y - 1))
            if left.a >= 40 and up.a >= 40:
                continue
            if (pixel.r, pixel.g, pixel.b) == S.INK:
                continue
            if pixel.b < pixel.r * 1.02:
                continue
            if pixel.r + pixel.g + pixel.b > 560:
                continue
            surf.set_at((x, y), P.mix((pixel.r, pixel.g, pixel.b), (198, 228, 252), 0.42))

    # -- banking lean: shift the nose rows sideways -------------------------
    if lean:
        banked = _new(pw, ph)
        for y in range(ph):
            if y < pad + 16:
                shift = int(round(lean * (pad + 16 - y) / 16.0 * 2.0))
            else:
                shift = 0
            if shift == 0:
                banked.blit(surf, (0, y), (0, y, pw, 1))
            else:
                if shift > 0:
                    banked.blit(surf, (shift, y), (0, y, pw - shift, 1))
                else:
                    banked.blit(surf, (0, y), (-shift, y, pw + shift, 1))
        surf = banked
    return surf


@lru_cache(maxsize=96)
def _ship_tilted(lean: int, tilt_deg: int) -> pygame.Surface:
    base = _ship_base(lean)
    tilt = int(round(tilt_deg))
    if tilt == 0:
        return base
    # Positive tilt turns the nose towards screen-right (clockwise).
    # ``rotate`` is nearest-neighbour and keeps the pixel edges razor sharp;
    # ``rotozoom`` would resample with bilinear filtering and soften the hull.
    return pygame.transform.rotate(base, -tilt)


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
                  tilt_deg: float = 0.0, sprite: pygame.Surface | None = None) -> None:
    base = sprite if sprite is not None else ship(lean, tilt_deg)
    x = int(round(pos[0])) - base.get_width() // 2
    y = int(round(pos[1])) - base.get_height() // 2
    if flash > 0:
        # white-hot impact frame: brighten the hull, keep the silhouette crisp
        hot = base.copy()
        hot.fill((120, 140, 170, int(210 * min(1.0, flash * 3.0))), special_flags=pygame.BLEND_RGBA_ADD)
        surf.blit(hot, (x, y))
    else:
        surf.blit(base, (x, y))


@lru_cache(maxsize=361)
def ship_aimed(angle_deg: float) -> pygame.Surface:
    """Nearest-neighbour rotated ship sprite for the 360-degree arena."""
    base = _ship_base(0)
    try:
        deg = int(round(float(angle_deg))) % 360
    except (TypeError, ValueError):
        deg = 0
    if deg == 0:
        return base
    # Positive clockwise aim angle from straight up; pygame.rotate uses
    # counter-clockwise degrees, hence the minus sign.  rotate() is a
    # nearest-neighbour transform (no smoothscale).
    return pygame.transform.rotate(base, -deg)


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


def draw_engine(surf: pygame.Surface, x: float, y: float, t: float, thrust: float = 1.0,
                tilt_deg: float = 0.0) -> None:
    """Twin flickering plasma jets with a hot core and soft additive bloom.

    ``tilt_deg`` rotates the twin nozzles and flame direction with the hull
    (positive leans the nose towards screen-right).  The default ``0.0``
    preserves the classic straight-down exhaust.
    """
    tilt = float(tilt_deg or 0.0)
    if abs(tilt) > 0.05:
        ang = math.radians(tilt)
        sin_a, cos_a = math.sin(ang), math.cos(ang)

        def rot(dx: float, dy: float) -> tuple[float, float]:
            return dx * cos_a - dy * sin_a, dx * sin_a + dy * cos_a

    else:
        ang = 0.0
        sin_a, cos_a = 0.0, 1.0

        def rot(dx: float, dy: float) -> tuple[float, float]:
            return dx, dy

    flick = 0.62 + 0.28 * math.sin(t * 44.0) + 0.12 * math.sin(t * 97.0 + 1.3)
    flick = max(0.35, min(1.0, flick))
    for dx in (-4, 4):
        length = max(3, int((8 + 3 * thrust) * flick * thrust))
        # Local nozzle offset rotates with the hull; flames point along the
        # local +y axis rotated by the same tilt.
        ox, oy = rot(dx, 0.0)
        bx, by = x + ox, y + oy
        # Perpendicular (local +x) and exhaust axis (local +y) in screen space.
        px, py = cos_a, sin_a
        fx, fy = -sin_a, cos_a
        if abs(tilt) <= 0.05:
            cx = int(round(bx))
            iy = int(round(by))
            pygame.draw.polygon(
                surf, P.CYAN[2],
                [(cx - 3, iy), (cx + 3, iy), (cx, iy + length + 3)],
            )
            pygame.draw.polygon(
                surf, S.AMBER_DIM,
                [(cx - 2, iy), (cx + 2, iy), (cx, iy + length + 1)],
            )
            core = max(2, length - 1)
            pygame.draw.polygon(
                surf, S.AMBER,
                [(cx - 1, iy), (cx + 1, iy), (cx, iy + core)],
            )
            if length >= 4:
                pygame.draw.line(surf, S.AMBER_HOT, (cx, iy), (cx, iy + max(2, length // 2 + 1)), 2)
                surf.fill(S.WHITE, (cx - 1, iy, 2, 3))
            if (int(t * 31) + dx) % 3 == 0:
                surf.fill(P.CYAN[4], (cx, iy + length + 2, 1, 2))
        else:

            def pt(off: float, along: float) -> tuple[int, int]:
                sx = bx + px * off + fx * along
                sy = by + py * off + fy * along
                return int(round(sx)), int(round(sy))

            pygame.draw.polygon(surf, P.CYAN[2], [pt(-3, 0), pt(3, 0), pt(0, length + 3)])
            pygame.draw.polygon(surf, S.AMBER_DIM, [pt(-2, 0), pt(2, 0), pt(0, length + 1)])
            core = max(2, length - 1)
            pygame.draw.polygon(surf, S.AMBER, [pt(-1, 0), pt(1, 0), pt(0, core)])
            if length >= 4:
                pygame.draw.line(surf, S.AMBER_HOT, pt(0, 0), pt(0, max(2, length // 2 + 1)), 2)
                hx, hy = pt(0, 0)
                pygame.draw.line(surf, S.WHITE, (hx - 1, hy), (hx + 1, hy), 1)
                pygame.draw.line(surf, S.WHITE, (hx, hy), (hx, hy + 2), 1)
            if (int(t * 31) + dx) % 3 == 0:
                sx, sy = pt(0, length + 2)
                surf.fill(P.CYAN[4], (sx, sy, 1, 2))
    gx, gy = rot(0.0, 4.0)
    gx2, gy2 = rot(0.0, 2.0)
    gx3, gy3 = rot(0.0, 1.0)
    blit_glow(surf, x + gx, y + gy, 17, S.AMBER, 52 if thrust > 0.4 else 28)
    blit_glow(surf, x + gx2, y + gy2, 8, P.CYAN[3], 42 if thrust > 0.4 else 22)
    blit_glow(surf, x + gx3, y + gy3, 5, S.AMBER_HOT, 56 if thrust > 0.4 else 32)


def draw_fast_meteor(surf: pygame.Surface, points, ttl: float, alive: bool = True) -> None:
    """Fast diagonal shooting star with a short, fading incandescent tail.

    ``points`` is a newest-last list of ``[x, y, age]`` samples.  The tail is
    deliberately short: a meteor should read as a spark racing across the
    frame, not as a long scratch.  It keeps glowing for ``ttl`` seconds after
    the head has left the screen, then fades into the dark.
    """
    n = len(points)
    if n < 2:
        return
    for i in range(1, n):
        x0, y0, a0 = points[i - 1]
        x1, y1, a1 = points[i]
        k = 1.0 - max(a0, a1) / max(0.001, ttl)
        if k <= 0.04:
            continue
        k = k ** 2.1
        # White-hot near the head, cooling to ember orange at the tip.
        col = P.mix((255, 244, 208), (255, 138, 46), 1.0 - k)
        col = (min(255, int(col[0] * k) + 8),
               min(255, int(col[1] * k) + 6),
               min(255, int(col[2] * k) + 4))
        width = 3 if k > 0.68 else 2 if k > 0.30 else 1
        pygame.draw.line(surf, col, (int(x0), int(y0)), (int(x1), int(y1)), width)
    # A few embers peeling off the tail.
    for idx in range(3, min(n, 13), 3):
        x, y, a = points[-idx]
        k = max(0.0, 1.0 - a / max(0.001, ttl)) ** 2.0
        if k > 0.18:
            surf.fill((int(255 * k), int(186 * k), int(104 * k)),
                      (int(x), int(y), 1, 1))
    if alive:
        hx, hy, _ = points[-1]
        blit_glow(surf, hx, hy, 12, P.AMBER[4], 64)
        blit_glow(surf, hx, hy, 5, P.AMBER[5], 132)
        surf.fill((255, 253, 240), (int(hx) - 1, int(hy) - 1, 3, 3))
        surf.fill((255, 246, 214), (int(hx) - 2, int(hy), 5, 1))


def draw_docked_ship(surf: pygame.Surface, x: int, y: int, t: float) -> None:
    """A ship parked nose-up on a colony pad, warming its engines.

    Sits on a small service platform above the colony roof line: pad,
    struts, gantry arm and fuel line, an idle amber glow around the nozzles
    and a warm rim from the beacon on the hull's lit side.
    """
    pad_y = int(y)
    # support struts down into the colony roof
    for sx_ in (x - 18, x + 16):
        pygame.draw.line(surf, P.STEEL[0], (sx_, pad_y + 2), (sx_ + (2 if sx_ < x else -2), pad_y + 14), 2)
        pygame.draw.line(surf, P.STEEL[1], (sx_, pad_y + 2), (sx_ + (2 if sx_ < x else -2), pad_y + 14), 1)
    # landing pad with hazard lip and edge lights
    pygame.draw.rect(surf, P.STEEL[0], (x - 26, pad_y - 2, 52, 4))
    pygame.draw.line(surf, P.STEEL[1], (x - 26, pad_y - 2), (x + 25, pad_y - 2))
    pygame.draw.line(surf, P.VOID[1], (x - 26, pad_y + 1), (x + 25, pad_y + 1))
    for i in range(4):
        surf.fill(P.AMBER[2] if i % 2 == 0 else P.STEEL[0], (x - 22 + i * 12, pad_y, 6, 2))
    for lx in (x - 24, x + 23):
        surf.fill(P.AMBER[3], (lx, pad_y - 3, 1, 1))
    blit_glow(surf, x, pad_y, 26, P.AMBER[3], 26)

    # gantry arm and a drooping fuel line
    pygame.draw.line(surf, P.STEEL[1], (x + 24, pad_y - 16), (x + 24, pad_y - 2), 1)
    pygame.draw.line(surf, P.STEEL[1], (x + 24, pad_y - 16), (x + 9, pad_y - 13), 1)
    surf.fill(P.RED[4], (x + 24, pad_y - 18, 1, 1))
    pygame.draw.lines(surf, P.STEEL[0], False,
                      [(x - 22, pad_y - 3), (x - 17, pad_y - 9), (x - 13, pad_y - 13)], 1)

    # hull, nose up and slightly canted towards the beacon
    hull = ship(0)
    hx = x - hull.get_width() // 2
    hy = pad_y - 2 - hull.get_height()
    surf.blit(hull, (hx, hy))
    # beacon rim light washing the port side of the hull
    blit_glow(surf, x - 9, hy + 16, 20, P.AMBER[3], 30)
    pygame.draw.line(surf, P.AMBER[2], (x - 10, hy + 10), (x - 8, hy + 25), 1)

    # idle nozzles: a small breathing glow, not a launch flame yet
    pulse = 0.55 + 0.45 * math.sin(t * 3.2)
    blit_glow(surf, x, pad_y - 3, 12, P.AMBER[4], int(30 + 26 * pulse))
    blit_glow(surf, x, pad_y - 2, 6, P.CYAN[3], int(16 + 14 * pulse))
    for dx in (-4, 4):
        b = int(120 + 90 * pulse)
        surf.fill((min(255, b + 60), b, int(b * 0.5)), (x + dx, pad_y - 3, 1, 2),
                  special_flags=pygame.BLEND_RGB_ADD)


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
METEOR_SIZE_MULT = 1.4
_METEOR_VARIANTS = 4
_METEOR_ROT_CACHE: dict[tuple[int, int, int, int], pygame.Surface] = {}


def _meteor_base(size: str, variant: int, seed_extra: int = 0) -> pygame.Surface:
    radius = METEOR_SIZES[size] * METEOR_SIZE_MULT
    rng = random.Random(hash((size, variant, seed_extra)) & 0xFFFFFFFF)
    pad = max(3, int(round(3 * METEOR_SIZE_MULT)))
    dim = int(round(radius * 2 + pad * 2))
    surf = _new(dim, dim)
    cx = cy = dim / 2
    points = []
    steps = 11
    for i in range(steps):
        ang = math.tau * i / steps
        wob = 1.0 + rng.uniform(-0.26, 0.18)
        points.append((cx + math.cos(ang) * radius * wob, cy + math.sin(ang) * radius * wob))
    pygame.draw.polygon(surf, S.STEEL_DARK, points)
    inner = [(cx + (px - cx) * 0.72, cy + (py - cy) * 0.72) for px, py in points]
    pygame.draw.polygon(surf, S.STEEL_MID, inner)
    # craters
    craters = []
    for _ in range(max(2, int(radius // 4))):
        a = rng.uniform(0, math.tau)
        d = rng.uniform(0, radius * 0.45)
        rr = max(1, int(radius * rng.uniform(0.14, 0.3)))
        pos = (cx + math.cos(a) * d, cy + math.sin(a) * d)
        craters.append((pos, rr))
    # Faceted light/dark patches give the rock a more detailed volume.
    facet_rng = random.Random(hash((size, variant, seed_extra, "facet")) & 0xFFFFFFFF)
    for _ in range(3):
        a = facet_rng.uniform(0, math.tau)
        d = facet_rng.uniform(radius * 0.18, radius * 0.52)
        fx = cx + math.cos(a) * d
        fy = cy + math.sin(a) * d
        fr = max(1.5, radius * facet_rng.uniform(0.16, 0.28))
        pts = [
            (fx + math.cos(a + k * math.tau / 3) * fr,
             fy + math.sin(a + k * math.tau / 3) * fr * 0.8)
            for k in range(3)
        ]
        col = S.STEEL_DARK if facet_rng.random() < 0.5 else P.STEEL[3]
        pygame.draw.polygon(surf, col, pts)
    for (px, py), rr in craters:
        pygame.draw.circle(surf, S.STEEL_DARK, (int(px), int(py)), rr)
        pygame.draw.circle(surf, (int(P.STEEL[2][0]), int(P.STEEL[2][1]), int(P.STEEL[2][2])),
                           (int(px), int(py)), rr, 1)
        if rr >= 2:
            pygame.draw.circle(surf, P.STEEL[4], (int(px) - 1, int(py) - 1), 1)
    # rim light upper-left
    rim = [(cx + (px - cx) * 0.94, cy + (py - cy) * 0.94) for px, py in points]
    pygame.draw.lines(surf, S.STEEL_MID, False, rim[: max(3, len(rim) // 2)])
    # crisp upper-left rim highlight so rocks read against dark space
    for px, py in rim[: max(2, len(rim) // 4)]:
        surf.set_at((int(px), int(py)), P.STEEL[5])
    # bright dust specks
    for _ in range(3):
        x = int(cx + rng.uniform(-radius * 0.6, radius * 0.6))
        y = int(cy + rng.uniform(-radius * 0.6, radius * 0.6))
        surf.set_at((x, y), S.STEEL)
    # hot fissures for a burning look (with a hot core pixel and cooled end)
    if variant % 2 == 0:
        for _ in range(4 if radius > 14 else 3):
            x = int(cx + rng.uniform(-radius * 0.55, radius * 0.55))
            y = int(cy + rng.uniform(-radius * 0.55, radius * 0.55))
            ex, ey = x + rng.randint(-3, 3), y + rng.randint(1, 4)
            pygame.draw.line(surf, P.AMBER[2], (x, y), (ex, ey))
            pygame.draw.line(surf, S.AMBER_DIM, (ex, ey), (ex + rng.randint(-3, 3), ey + rng.randint(1, 3)))
            pygame.draw.circle(surf, S.AMBER, (x, y), 1)
            if radius > 12:
                surf.set_at((x, y), P.AMBER[6])
    # tiny outer dust chips
    for _ in range(2):
        ang = rng.uniform(0, math.tau)
        d = radius * rng.uniform(0.72, 0.9)
        x = int(cx + math.cos(ang) * d)
        y = int(cy + math.sin(ang) * d)
        if 0 <= x < dim and 0 <= y < dim:
            surf.set_at((x, y), P.STEEL[3])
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


def meteor_radius(size: str) -> float:
    return (METEOR_SIZES[size] + 1) * METEOR_SIZE_MULT


# ---------------------------------------------------------------------------
# Enemies
# ---------------------------------------------------------------------------

def draw_seeker(surf: pygame.Surface, x: float, y: float, t: float, flash: float = 0.0,
                warn: bool = False, elite: str | None = None) -> None:
    """Small magenta crab-drone with a bright eye and an emissive core."""
    x, y = int(x), int(y)
    pulse = 0.5 + 0.5 * math.sin(t * 9.0)
    blit_glow(surf, x, y, 15 + int(pulse * 3), P.MAGENTA[3], 34)
    wob = math.sin(t * 7.0) * 1.5
    # hostile silhouette spikes on the wing tips
    for side, wy in ((-1, wob), (1, -wob)):
        wing = [(x + side * 9, y - 1 + wy), (x + side * 3, y - 4), (x + side * 3, y + 3)]
        pygame.draw.polygon(surf, S.MAGENTA_DIM, wing)
        pygame.draw.polygon(surf, S.INK, wing, 1)
        pygame.draw.line(surf, S.MAGENTA, (x + side * 10, y - 2 + wy), (x + side * 7, y - 1 + wy), 1)
    # armoured carapace with a lit upper rim
    body = [(x, y - 6), (x + 5, y), (x, y + 6), (x - 5, y)]
    pygame.draw.polygon(surf, S.MAGENTA, body)
    pygame.draw.polygon(surf, P.MAGENTA[5], [(x, y - 6), (x + 3, y - 2), (x, y - 1), (x - 3, y - 2)])
    pygame.draw.polygon(surf, S.INK, body, 1)
    pygame.draw.circle(surf, S.INK, (x, y), 3)
    eye = S.AMBER_HOT if flash <= 0 else S.WHITE
    if warn and int(t * 16) % 2:
        eye = S.WHITE
    blit_glow(surf, x, y, 8, eye, 46 + int(30 * pulse))
    pygame.draw.circle(surf, eye, (x, y), 2)
    pygame.draw.circle(surf, S.MAGENTA_DIM, (x, y), 2, 1)
    # extra carapace detail: vents, core ring and wing-tip blinker
    pygame.draw.line(surf, P.MAGENTA[5], (x - 2, y - 4), (x + 2, y - 4), 1)
    pygame.draw.line(surf, P.MAGENTA[4], (x - 2, y + 4), (x + 2, y + 4), 1)
    pygame.draw.circle(surf, P.MAGENTA[5], (x, y), 4, 1)
    if int(t * 6) % 2 == 0:
        surf.set_at((x - 9, y - 2 + int(wob)), S.RED)
        surf.set_at((x + 9, y - 2 - int(wob)), S.AMBER)
    # thin targeting arc telegraphs an imminent lunge
    if warn:
        r = 10 + int((t * 14) % 4)
        pygame.draw.circle(surf, S.RED, (x, y), r, 1)
    if elite:
        draw_elite_overlay(surf, x, y, t, elite)


def draw_herald(surf: pygame.Surface, x: float, y: float, t: float, flash: float = 0.0,
                warn: bool = False, elite: str | None = None,
                burst_pending: bool = False, burst_flash: float = 0.0) -> None:
    """Hovering eye that spits aimed bolts; glows and locks on before firing."""
    x, y = int(x), int(y)
    pulse = 0.5 + 0.5 * math.sin(t * (14.0 if warn else 4.0))
    blit_glow(surf, x, y, 17 + (5 if warn else 0), P.MAGENTA[3], 30 + int(18 * pulse))
    for i in range(3):
        sway = math.sin(t * 3.0 + i * 2.1) * 4
        pygame.draw.line(surf, S.MAGENTA_DIM, (x - 4 + i * 4, y + 5), (x - 4 + i * 4 + sway, y + 12), 1)
    # spiked brow crown = hostile family language
    for side in (-1, 1):
        pygame.draw.line(surf, S.MAGENTA_DIM, (x + side * 5, y - 7), (x + side * 9, y - 12), 1)
        pygame.draw.circle(surf, S.AMBER if warn else S.RED_DIM, (x + side * 9, y - 12), 1)
    pygame.draw.ellipse(surf, S.MAGENTA_DIM, (x - 8, y - 7, 16, 14))
    pygame.draw.ellipse(surf, S.INK, (x - 8, y - 7, 16, 14), 1)
    pygame.draw.ellipse(surf, S.MAGENTA, (x - 6, y - 5, 12, 10))
    pygame.draw.arc(surf, P.MAGENTA[5], (x - 6, y - 5, 12, 10), 3.4, 5.8, 1)
    pygame.draw.ellipse(surf, S.INK, (x - 4, y - 4, 8, 8))
    look = int(math.sin(t * 1.6) * 1.5)
    core = S.AMBER_HOT if flash <= 0 else S.WHITE
    if warn:
        core = S.WHITE if int(t * 18) % 2 else S.MAGENTA
    blit_glow(surf, x + look, y, 9 if warn else 6, core, 56 if warn else 32)
    pygame.draw.circle(surf, core, (x + look, y), 2)
    pygame.draw.circle(surf, S.AMBER, (x + look, y), 1)
    # brow
    pygame.draw.line(surf, S.STEEL_DARK, (x - 6, y - 3), (x - 2, y - 5))
    pygame.draw.line(surf, S.STEEL_DARK, (x + 6, y - 3), (x + 2, y - 5))
    # additional HD-pixel detail: armour ribs, side fins and inner eye ring
    pygame.draw.arc(surf, P.MAGENTA[5], (x - 8, y - 7, 16, 14), 0.25, 2.9, 1)
    pygame.draw.line(surf, S.MAGENTA_DIM, (x - 7, y - 1), (x - 9, y + 2), 1)
    pygame.draw.line(surf, S.MAGENTA_DIM, (x + 7, y - 1), (x + 9, y + 2), 1)
    pygame.draw.circle(surf, P.AMBER[5] if not warn else S.WHITE, (x + look, y), 5, 1)
    surf.set_at((x + look, y - 4), P.STEEL[4])
    if warn:
        r = 12 + int((t * 16) % 3)
        pygame.draw.circle(surf, S.WHITE, (x, y), r, 1)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            pygame.draw.line(surf, S.MAGENTA, (x + dx * (r - 2), y + dy * (r - 2)),
                             (x + dx * (r + 3), y + dy * (r + 3)), 1)
    if elite:
        draw_elite_overlay(surf, x, y, t, elite,
                           pending=burst_pending, flash=burst_flash)


def draw_ram(surf: pygame.Surface, x: float, y: float, t: float, windup: float = 0.0,
             elite: str | None = None) -> None:
    """Arrowhead that telegraphs, then dives."""
    x, y = int(x), int(y)
    pulse = 0.5 + 0.5 * math.sin(t * 16.0)
    blit_glow(surf, x, y, 15 + int(pulse * 4), P.RED[3], 28 + int(24 * pulse))
    body = [(x, y + 8), (x - 6, y - 1), (x - 3, y - 1), (x - 3, y - 7), (x + 3, y - 7), (x + 3, y - 1), (x + 6, y - 1)]
    col = S.RED
    if windup > 0 and int(t * 22) % 2 == 0:
        col = S.WHITE
    pygame.draw.polygon(surf, col, body)
    pygame.draw.polygon(surf, P.RED[5], [(x, y + 7), (x - 2, y + 1), (x, y - 2), (x + 2, y + 1)])
    pygame.draw.polygon(surf, S.INK, body, 1)
    # side stabiliser spikes
    pygame.draw.line(surf, S.RED_DIM, (x - 7, y - 2), (x - 3, y - 1), 1)
    pygame.draw.line(surf, S.RED_DIM, (x + 7, y - 2), (x + 3, y - 1), 1)
    pygame.draw.line(surf, P.RED[5], (x - 2, y - 5), (x - 2, y + 3))
    pygame.draw.line(surf, P.RED[5], (x + 2, y - 5), (x + 2, y + 3))
    blit_glow(surf, x, y + 1, 6, S.AMBER_HOT, 40 + int(30 * pulse))
    pygame.draw.circle(surf, S.AMBER_HOT, (x, y + 1), 2 if windup else 1)
    # extra detail: hull chevrons, nose glint and glowing stabilisers
    pygame.draw.line(surf, P.RED[3], (x - 4, y + 2), (x, y + 5), 1)
    pygame.draw.line(surf, P.RED[3], (x + 4, y + 2), (x, y + 5), 1)
    surf.set_at((x, y - 5), S.WHITE if windup <= 0 else S.AMBER_HOT)
    if int(t * 10) % 2 == 0:
        surf.set_at((x - 7, y - 3), S.AMBER)
        surf.set_at((x + 7, y - 3), S.AMBER)
    if elite:
        draw_elite_overlay(surf, x, y, t, elite)


def draw_elite_overlay(surf: pygame.Surface, x: float, y: float, t: float,
                       elite: str, pending: bool = False,
                       flash: float = 0.0) -> None:
    """Procedural modifier overlay drawn over a base enemy sprite."""
    x, y = int(x), int(y)
    if elite == "armored":
        # Angular steel plates with blinking amber rivets: readable against
        # the magenta, red and amber base sprites without a heavy outline.
        plates = (
            ((x - 9, y - 4), (x - 5, y - 8), (x - 3, y - 6), (x - 7, y - 3)),
            ((x + 9, y - 4), (x + 5, y - 8), (x + 3, y - 6), (x + 7, y - 3)),
            ((x - 9, y + 4), (x - 5, y + 8), (x - 3, y + 6), (x - 7, y + 3)),
            ((x + 9, y + 4), (x + 5, y + 8), (x + 3, y + 6), (x + 7, y + 3)),
        )
        for pts in plates:
            pygame.draw.polygon(surf, S.STEEL_DARK, pts)
            pygame.draw.polygon(surf, S.STEEL, pts, 1)
        rivet = S.AMBER if int(t * 7) % 2 == 0 else S.AMBER_DIM
        for dx, dy in ((-8, -5), (8, -5), (-8, 5), (8, 5)):
            surf.set_at((x + dx, y + dy), rivet)
        surf.set_at((x, y - 9), S.STEEL)
        surf.set_at((x, y + 9), S.STEEL)
    elif elite == "splitter":
        # A bright vertical seam and cyan/magenta fracture spikes signal
        # that the target will break into fragments.
        pulse = 0.5 + 0.5 * math.sin(t * 9.0)
        seam = S.CYAN if pulse > 0.45 else S.WHITE
        pygame.draw.line(surf, S.INK, (x, y - 9), (x, y + 9), 2)
        pygame.draw.line(surf, seam, (x, y - 8), (x, y + 8), 1)
        for side in (-1, 1):
            pygame.draw.line(surf, S.MAGENTA_DIM, (x + side * 6, y - 5),
                             (x + side * 9, y), 1)
            pygame.draw.line(surf, S.MAGENTA_DIM, (x + side * 9, y),
                             (x + side * 6, y + 5), 1)
            surf.set_at((x + side * 7, y - 6), S.CYAN)
            surf.set_at((x + side * 7, y + 6), S.MAGENTA)
    elif elite == "burst":
        # Two cyan/amber charges at the nose; both light up while the
        # queued second bolt is pending.
        hot = pending or flash > 0.0
        for i, dx in enumerate((-3, 3)):
            col = S.WHITE if flash > 0.0 else (
                S.AMBER if hot or int(t * 10 + i) % 2 == 0 else S.CYAN_DIM
            )
            pygame.draw.line(surf, S.INK, (x + dx, y + 7), (x + dx, y + 11), 2)
            pygame.draw.line(surf, col, (x + dx, y + 7), (x + dx, y + 11), 1)
            surf.set_at((x + dx, y + 12), S.CYAN)


def draw_fragment(surf: pygame.Surface, x: float, y: float, t: float,
                  flash: float = 0.0) -> None:
    """Small jagged splinter from a splitter elite."""
    x, y = int(x), int(y)
    pulse = 0.5 + 0.5 * math.sin(t * 18.0)
    blit_glow(surf, x, y, 9, P.MAGENTA[3], 28 + int(pulse * 20))
    pts = [(x - 1, y - 6), (x + 4, y - 2), (x + 1, y + 5), (x - 4, y + 2)]
    pygame.draw.polygon(surf, S.WHITE if flash > 0 else S.MAGENTA, pts)
    pygame.draw.polygon(surf, S.INK, pts, 1)
    pygame.draw.line(surf, S.CYAN, (x - 3, y + 1), (x + 1, y - 4), 1)
    surf.set_at((x + 1, y - 1), S.WHITE)
    if int(t * 14) % 2 == 0:
        surf.fill(S.CYAN_DIM, (x - 3, y - 8, 1, 1))
        surf.fill(S.MAGENTA_DIM, (x + 3, y - 7, 1, 1))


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
    """Transparent-backed 13x13 power-up pictogram (no dark diamond plate)."""
    size = 13
    surf = _new(size, size)
    cx = cy = size // 2
    if kind == "repair":
        # Green cross with a dark-green ramp contour and white glint.
        pygame.draw.rect(surf, P.GREEN[2], (cx - 2, cy - 5, 5, 11))
        pygame.draw.rect(surf, P.GREEN[2], (cx - 5, cy - 2, 11, 5))
        pygame.draw.rect(surf, P.GREEN[4], (cx - 1, cy - 4, 3, 9))
        pygame.draw.rect(surf, P.GREEN[4], (cx - 4, cy - 1, 9, 3))
        surf.fill(P.GREEN[6], (cx - 1, cy - 4, 1, 4))
        surf.fill(P.GREEN[5], (cx - 2, cy - 2, 1, 3))
        surf.fill(S.WHITE, (cx - 1, cy - 2, 1, 2))
    elif kind == "rapid":
        # Amber lightning bolt with a warm dark-amber outline.
        pts = [(cx + 2, cy - 5), (cx - 3, cy + 1), (cx, cy + 1),
               (cx - 2, cy + 5), (cx + 3, cy - 1), (cx, cy - 1)]
        pygame.draw.polygon(surf, P.AMBER[1], [(px + (1 if px >= cx else -1), py + (1 if py >= cy else -1)) for px, py in pts])
        pygame.draw.polygon(surf, P.AMBER[4], pts)
        pygame.draw.line(surf, P.AMBER[6], (cx + 1, cy - 4), (cx - 1, cy), 1)
        surf.fill(P.AMBER[6], (cx - 5, cy - 3, 1, 1))
        surf.fill(S.WHITE, (cx + 1, cy - 3, 1, 1))
    elif kind == "triple":
        # Three cyan volleys with white tips and dark-cyan separation.
        for dx in (-4, 0, 4):
            pygame.draw.line(surf, P.CYAN[1], (cx + dx, cy + 4), (cx + dx, cy - 3), 2)
            pygame.draw.line(surf, P.CYAN[4], (cx + dx, cy + 3), (cx + dx, cy - 2), 1)
            pygame.draw.line(surf, S.WHITE, (cx + dx, cy - 4), (cx + dx, cy - 2), 1)
            surf.fill(P.CYAN[5], (cx + dx, cy + 3, 1, 1))
    elif kind == "shield":
        # Cyan shield/arc with a dark-cyan rim and white inner glint.
        pts = [(cx, cy - 5), (cx + 4, cy - 3), (cx + 4, cy + 1),
               (cx, cy + 5), (cx - 4, cy + 1), (cx - 4, cy - 3)]
        pygame.draw.polygon(surf, P.CYAN[1], pts)
        inner = [(cx, cy - 3), (cx + 2, cy - 2), (cx + 2, cy), (cx, cy + 3),
                 (cx - 2, cy), (cx - 2, cy - 2)]
        pygame.draw.polygon(surf, P.CYAN[3], inner)
        pygame.draw.line(surf, P.CYAN[5], (cx, cy - 3), (cx - 2, cy - 1), 1)
        surf.fill(S.WHITE, (cx - 1, cy - 2, 1, 2))
    return surf


# ---------------------------------------------------------------------------
# Bosses
# ---------------------------------------------------------------------------

def _draw_harvester_base(surf: pygame.Surface, x: float, y: float, t: float, hp_ratio: float, flash: float = 0.0, phase: int | None = None) -> None:
    """Mechanical maw with claws and a glowing core (native scale)."""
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
    hot_phase = (phase == 2) if phase is not None else (hp_ratio <= 0.5)
    core_col = S.RED if hot_phase else S.MAGENTA
    r = int(5 + 2 * math.sin(t * 5))
    blit_glow(surf, x, y, 18, core_col, 60)
    pygame.draw.circle(surf, S.INK, (x, y), r + 2)
    pygame.draw.circle(surf, core_col, (x, y), r)
    pygame.draw.circle(surf, S.WHITE if flash > 0 else S.AMBER_HOT, (x, y), max(2, r - 2))
    # antennae
    for side in (-1, 1):
        pygame.draw.line(surf, S.STEEL, (x + side * 10, y - 13), (x + side * 14, y - 22), 1)
        pygame.draw.circle(surf, S.RED if int(t * 4) % 2 else S.RED_DIM, (x + side * 14, y - 22), 1)
    # extra HD-pixel detail: hull seams, rivets, vents and core rings
    pygame.draw.arc(surf, S.STEEL, (x - 26, y - 13, 52, 26), 0.35, 2.75, 1)
    pygame.draw.arc(surf, S.STEEL_DARK, (x - 20, y - 10, 40, 20), 3.4, 5.7, 1)
    for side in (-1, 1):
        for i in range(3):
            px = x + side * (16 + i * 5)
            surf.set_at((px - 2, y - 9 + i * 6), S.STEEL)
            surf.set_at((px + 2, y - 9 + i * 6), S.STEEL_DARK)
        # claw joint glints
        jx = x + side * 27
        surf.set_at((jx, y - 1), S.AMBER if hot_phase else S.CYAN)
    # glowing vent slits flanking the core
    vent_col = S.RED if hot_phase else S.MAGENTA
    for dx in (-11, 11):
        surf.fill(vent_col, (x + dx, y - 9, 2, 1))
        surf.fill(vent_col, (x + dx, y + 8, 2, 1))
    pygame.draw.circle(surf, S.STEEL if not hot_phase else S.RED,
                       (x, y), r + 4, 1)
    # maw teeth highlights
    for i in range(-2, 3):
        tx = x + i * 4
        surf.set_at((tx, y + maw_h // 2), S.STEEL)


def draw_harvester(surf: pygame.Surface, x: float, y: float, t: float,
                   hp_ratio: float, flash: float = 0.0,
                   scale: float = 1.0, phase: int | None = None) -> None:
    """Boss maw; optional nearest-neighbour scale for the orbital arena."""
    scale = max(0.25, float(scale))
    if abs(scale - 1.0) < 1e-4:
        _draw_harvester_base(surf, x, y, t, hp_ratio, flash, phase=phase)
        return
    # Render at native detail on a transparent pad, then enlarge with a crisp
    # nearest-neighbour transform so the arena silhouette stays pixel-sharp.
    pad_w, pad_h = 180, 120
    layer = pygame.Surface((pad_w, pad_h), pygame.SRCALPHA)
    _draw_harvester_base(layer, pad_w // 2, pad_h // 2, t, hp_ratio, flash, phase=phase)
    out_w = max(1, int(round(pad_w * scale)))
    out_h = max(1, int(round(pad_h * scale)))
    scaled = pygame.transform.scale(layer, (out_w, out_h))
    surf.blit(scaled, (int(round(x)) - out_w // 2, int(round(y)) - out_h // 2))


def draw_shepherd(surf: pygame.Surface, x: float, y: float, t: float,
                  phase: int, flash: float = 0.0,
                  scale: float = 2.0 / 3.0) -> None:
    """Final boss: a vast eye wrapped in petals of dead light.

    The default scale preserves the old 2/3 cutscene/screenshot silhouette;
    the arena passes ``scale=0.82`` for a larger, readable boss.
    """
    x, y = int(x), int(y)
    scale = max(0.25, float(scale))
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
        # petal vein + inner highlight along the lit edge
        pygame.draw.line(surf, S.MAGENTA_DIM, (x, y), (int(tipx), int(tipy)), 1)
        vx = x + math.cos(ang) * length * 0.68
        vy = y + math.sin(ang) * length * 0.68
        pygame.draw.line(surf, P.VIOLET[4], (int(midx), int(midy)), (int(vx), int(vy)), 1)
        pygame.draw.circle(surf, S.AMBER_HOT if phase >= 2 else S.MAGENTA,
                           (int(tipx), int(tipy)), 2)
        if int(t * 4 + i) % 3 == 0:
            surf.set_at((int(midx + math.cos(perp) * w * 0.6),
                         int(midy + math.sin(perp) * w * 0.6)), P.VIOLET[5])
    # iris rings with radial ticks for extra mechanical detail
    for i, rr in enumerate((36, 30, 24, 18)):
        col = (S.NEBULA_C, S.DUSK, S.INK, S.MAGENTA_DIM)[i % 4]
        pygame.draw.circle(surf, col, (x, y), int(rr * pulse * scale), 2 if i < 3 else 1)
    for i in range(12):
        a = t * 0.45 + i * math.tau / 12
        r0 = 33 * scale
        r1 = 38 * scale
        pygame.draw.line(surf, P.MAGENTA[4] if i % 2 else P.VIOLET[4],
                         (int(x + math.cos(a) * r0), int(y + math.sin(a) * r0)),
                         (int(x + math.cos(a) * r1), int(y + math.sin(a) * r1)), 1)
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


def draw_herder(surf: pygame.Surface, x: float, y: float, t: float,
                hp_ratio: float = 1.0, flash: float = 0.0,
                charge: float = 0.0, phase: int | None = None,
                exposed: bool = False) -> None:
    """Mini-boss of the orbital arena: an armoured herding drone (~72x58)."""
    x, y = int(round(x)), int(round(y))
    bob = math.sin(t * 1.6) * 2.0
    cy = y + int(round(bob))
    hot = (phase >= 2) if phase is not None else (hp_ratio <= 0.5)
    pulse = 0.5 + 0.5 * math.sin(t * (7.0 if hot else 4.5))
    body = _mix_hot(S.STEEL_DARK, P.STEEL[2], 0.30) if hot else S.STEEL_DARK
    plate = _mix_hot(S.STEEL_MID, S.AMBER_DIM, 0.18 if not hot else 0.32)
    edge = S.INK
    # engine exhaust behind the chassis
    for side in (-1, 1):
        ex = x + side * 17
        ey = cy + 22
        fl = 7 + int(4 * pulse)
        pygame.draw.polygon(surf, P.CYAN[2] if not hot else P.RED[2],
                            [(ex - 4, ey), (ex + 4, ey), (ex, ey + fl)])
        pygame.draw.polygon(surf, S.AMBER_DIM if not hot else S.RED,
                            [(ex - 2, ey), (ex + 2, ey), (ex, ey + fl - 2)])
    # side ram horns / emitters
    horn_glow = S.AMBER if not hot else S.RED
    for side in (-1, 1):
        inner = x + side * 22
        mid = x + side * 30
        tip = x + side * 37
        tip_y = cy - 8 - int(round(4 * pulse if hot else 2 * pulse))
        pygame.draw.polygon(
            surf, S.STEEL_MID if not hot else S.STEEL,
            [(inner, cy - 12), (inner, cy + 9), (mid, cy + 4), (mid, cy - 16)],
        )
        pygame.draw.lines(
            surf, horn_glow,
            False,
            [(inner, cy - 12), (mid, cy - 16), (tip, tip_y)],
            3,
        )
        pygame.draw.lines(
            surf, edge,
            False,
            [(inner, cy - 14), (mid - side * 2, cy - 20), (tip, tip_y - 3)],
            1,
        )
        pygame.draw.circle(surf, S.WHITE if flash > 0 else horn_glow,
                           (tip, tip_y), 2)
        if charge > 0.0:
            blit_glow(surf, tip, tip_y, 10, S.RED, int(70 + 60 * charge))
    # central armoured chassis (hexagonal drone)
    hull_pts = [
        (x - 23, cy - 10), (x - 14, cy - 22), (x + 14, cy - 22),
        (x + 23, cy - 10), (x + 20, cy + 16), (x + 9, cy + 24),
        (x - 9, cy + 24), (x - 20, cy + 16),
    ]
    pygame.draw.polygon(surf, body, hull_pts)
    inner_pts = [
        (x - 17, cy - 8), (x - 10, cy - 17), (x + 10, cy - 17),
        (x + 17, cy - 8), (x + 14, cy + 11), (x + 6, cy + 17),
        (x - 6, cy + 17), (x - 14, cy + 11),
    ]
    pygame.draw.polygon(surf, plate, inner_pts)
    pygame.draw.polygon(surf, edge, hull_pts, 1)
    # amber/red warning chevrons on the flanks
    stripe = S.AMBER if not hot else S.RED
    for side in (-1, 1):
        for i in range(2):
            sx = x + side * (11 + i * 5)
            pygame.draw.line(surf, stripe, (sx, cy - 12), (sx - side * 4, cy + 8), 2)
    # armour seam / top vent + extra rivets and glowing vents
    pygame.draw.line(surf, S.STEEL_DARK, (x - 12, cy - 15), (x + 12, cy - 15), 1)
    pygame.draw.line(surf, S.STEEL, (x - 8, cy + 14), (x + 8, cy + 14), 1)
    pygame.draw.line(surf, S.STEEL_DARK, (x - 14, cy - 10), (x + 14, cy - 10), 1)
    for rx in (-10, -5, 5, 10):
        surf.set_at((x + rx, cy + 12), S.STEEL)
        surf.set_at((x + rx, cy - 12), S.STEEL_MID)
    for side in (-1, 1):
        surf.fill(S.AMBER_DIM if not hot else P.RED[3], (x + side * 15, cy - 6, 2, 1))
        surf.fill(S.AMBER_DIM if not hot else P.RED[3], (x + side * 15, cy - 2, 2, 1))
    # hip servos under the horns
    for side in (-1, 1):
        pygame.draw.circle(surf, S.STEEL_DARK, (x + side * 20, cy + 11), 3)
        pygame.draw.circle(surf, S.STEEL_MID, (x + side * 20, cy + 11), 1)
    # central core eye
    core_col = S.RED if hot else S.MAGENTA
    core_hi = P.RED[5] if hot else S.AMBER_HOT
    r = 8 + int(round((1.5 if not exposed else 2.6) * pulse))
    if exposed:
        core_col = S.CYAN
        core_hi = S.WHITE
        # Open armour shutters around the weak point.
        for side in (-1, 1):
            pygame.draw.polygon(
                surf, S.CYAN_DIM,
                [(x + side * (r + 3), cy - 2 - r), (x + side * (r + 10), cy - 2 - r + 3),
                 (x + side * (r + 10), cy - 2 + r - 3), (x + side * (r + 3), cy - 2 + r)],
            )
            pygame.draw.polygon(
                surf, S.WHITE,
                [(x + side * (r + 3), cy - 2 - r), (x + side * (r + 10), cy - 2 - r + 3),
                 (x + side * (r + 10), cy - 2 + r - 3), (x + side * (r + 3), cy - 2 + r)], 1,
            )
        pygame.draw.circle(surf, S.WHITE, (x, cy - 2), r + 3, 1)
    blit_glow(surf, x, cy - 2, 20 if not exposed else 28, core_col, 70 if hot else 54)
    pygame.draw.circle(surf, S.INK, (x, cy - 2), r + 2)
    pygame.draw.circle(surf, core_col, (x, cy - 2), r)
    pygame.draw.circle(surf, core_hi, (x, cy - 2), max(3, r - 3))
    # slit iris
    slit_h = 5 + int(round(2 * pulse))
    pygame.draw.ellipse(surf, S.INK, (x - 2, cy - 2 - slit_h, 4, slit_h * 2))
    pygame.draw.circle(surf, S.WHITE, (x - 2, cy - 4), 1)
    # top sensor mast
    pygame.draw.line(surf, S.STEEL_MID, (x, cy - 22), (x, cy - 28), 1)
    pygame.draw.circle(surf, stripe if int(t * 5) % 2 else S.STEEL_DARK,
                       (x, cy - 29), 2)
    if flash > 0:
        overlay = pygame.Surface((80, 66), pygame.SRCALPHA)
        overlay.fill((220, 230, 255, int(min(120, 180 * flash))))
        surf.blit(overlay, (x - 40, cy - 34), special_flags=pygame.BLEND_RGB_ADD)


def _mix_hot(a, b, t: float):
    return P.mix(a, b, max(0.0, min(1.0, t)))


# ---------------------------------------------------------------------------
# Portraits (dialogue)
# ---------------------------------------------------------------------------

def portrait_pilot(t: float) -> pygame.Surface:
    surf = _new(34, 34)
    surf.fill((0, 0, 0, 0))
    bob = 1 if math.sin(t * 1.7) > 0.45 else 0
    blink = int(t * 0.85) % 4 == 0 and (t * 0.85) % 1.0 < 0.14
    pygame.draw.rect(surf, S.CYAN_DARK, (2, 2, 30, 30), border_radius=2)
    pygame.draw.rect(surf, S.STEEL_DARK, (6, 24, 22, 8))
    helmet = (8, 6 + bob, 20, 18)
    pygame.draw.ellipse(surf, S.STEEL_MID, helmet)
    pygame.draw.ellipse(surf, S.INK, helmet, 1)
    pygame.draw.ellipse(surf, S.CYAN_DARK, (10, 10 + bob, 16, 10))
    if blink:
        pygame.draw.line(surf, S.CYAN, (11, 14 + bob), (24, 14 + bob), 1)
    else:
        pygame.draw.ellipse(surf, S.CYAN, (11, 11 + bob, 14, 7))
        pygame.draw.ellipse(surf, S.WHITE, (14, 12 + bob, 5, 2))
        pygame.draw.line(surf, S.CYAN_DIM, (18, 14 + bob), (24, 13 + bob), 1)
    pygame.draw.rect(surf, S.STEEL, (9, 21, 18, 3))
    lamp = S.AMBER if int(t * 2) % 2 else S.AMBER_DIM
    pygame.draw.circle(surf, lamp, (27, 8), 2)
    if int(t * 2) % 2:
        blit_glow(surf, 27, 8, 5, S.AMBER, 40)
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
    # rotating scan line inside the lens
    ang = t * 2.2
    pygame.draw.line(surf, S.CYAN_DIM, (17, 17),
                     (int(17 + math.cos(ang) * 8), int(17 + math.sin(ang) * 8)), 1)
    for i in range(3):
        a = t * 1.4 + i * math.tau / 3
        px, py = int(17 + math.cos(a) * 10), int(17 + math.sin(a) * 10)
        surf.fill(S.CYAN_DIM, (px, py, 1, 1))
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
        if math.sin(t * 4 + i) > 0.4:
            surf.fill(S.MAGENTA, (int(px), int(py), 2, 2))
    pygame.draw.circle(surf, S.INK, (17, 17), 9)
    pygame.draw.circle(surf, S.MAGENTA, (17, 17), 7, 1)
    look = int(round(math.sin(t * 1.1) * 1.5))
    pygame.draw.ellipse(surf, S.AMBER, (13 + look, 12, 8, 10))
    pygame.draw.ellipse(surf, S.INK, (15 + look, 13, 4, 8))
    pygame.draw.circle(surf, S.WHITE, (15 + look, 14), 1)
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
              clear_center: bool = False, watch: bool = False) -> pygame.Surface:
    """Pre-rendered deep-space backdrop: gradient, fBm nebula and dust.

    The nebula is generated at 320x180 and enlarged with nearest-neighbour
    scaling, so cloud edges stay on the pixel grid instead of being softened
    by bilinear filtering.
    ``watch=True`` builds a calmer, much darker variant for the night watches:
    deep blue space with deep-violet clouds, deliberately low-contrast and
    with no hot cores, hero-star halos, sun or bright galactic streak
    competing with meteors, enemies and bullets.
    """
    lw, lh = 320, 180
    clouds = _fbm_grid(lw, lh, seed, octaves=5, cells=3)
    detail = _fbm_grid(lw, lh, seed + 77, octaves=4, cells=5)
    low = pygame.Surface((lw, lh), 0, 32)
    accent_mix = max(0.0, min(1.0, accent[2] / 255.0))

    for y in range(lh):
        ty = y / (lh - 1)
        if watch:
            if ty < 0.55:
                base = P.mix(P.WATCH_SKY_TOP, P.WATCH_SKY_MID, ty / 0.55)
            else:
                base = P.mix(P.WATCH_SKY_MID, P.WATCH_SKY_BOTTOM, (ty - 0.55) / 0.45)
        elif ty < 0.55:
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
            if watch:
                # Deep blue space with deep-violet clouds, straight from the
                # palette.  Low mask strength keeps the backdrop soft and
                # low-contrast, so meteors, ships and bullets stay dominant.
                hue_sel = _smoothstep((b - 0.48) / 0.10)
                color = P.mix(P.WATCH_VIOLET, P.WATCH_BLUE, hue_sel)
                col = P.mix(base, color, mask * 0.58)
            else:
                # Keep teal and violet as distinct cloud families instead of
                # averaging them into a single desaturated blue.  A hard
                # selector gives each patch one hue; only the borders blend.
                hue_sel = _smoothstep((b - 0.46) / 0.07)
                color = P.mix(P.NEBULA_VIOLET, P.NEBULA_TEAL, hue_sel)
                color = P.mix(color, accent, 0.04 + 0.07 * accent_mix)
                if ty > 0.66:
                    color = P.mix(color, P.NEBULA_WARM, (ty - 0.66) / 0.34 * 0.55)
                col = P.mix(base, color, mask * 0.97)
            # Dark dust lanes carve depth through the bright clouds.
            dust = _smoothstep((b - 0.56) / 0.30) * band
            col = P.mix(col, P.DUST, dust * (0.64 if watch else 0.62))
            low.set_at((x, y), col)

    sky = pygame.transform.scale(low, (S.WIDTH, S.HEIGHT))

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
                v = halo * (7 if watch else 15) + (0 if watch else core * 46)
                if v > 0.5:
                    if watch:
                        # Cool blue starlight instead of the warm splash tint.
                        band_low.set_at(
                            (x, y),
                            (min(255, int(v * 0.78)), min(255, int(v * 0.96)), min(255, int(v * 1.24))),
                        )
                    else:
                        band_low.set_at(
                            (x, y),
                            (min(255, int(v * 1.14)), min(255, int(v * 1.04)), min(255, int(v))),
                        )
    sky.blit(pygame.transform.scale(band_low, (S.WIDTH, S.HEIGHT)), (0, 0),
             special_flags=pygame.BLEND_RGB_ADD)

    # A handful of brighter knots keeps the nebula from looking like a wash.
    # In watch mode they are dimmer, fewer and strictly blue/violet, so they
    # add depth without forming bright blobs behind gameplay.
    rng = random.Random(seed + 991)
    for _ in range(7 if watch else 11):
        cx = rng.randrange(20, S.WIDTH - 20)
        cy = rng.randrange(30, S.HEIGHT - 90)
        radius = rng.randrange(22, 52)
        if watch:
            color = rng.choice((P.WATCH_BLUE, P.WATCH_VIOLET))
            strength = rng.randrange(10, 17)
        else:
            color = rng.choice((P.NEBULA_TEAL, P.NEBULA_VIOLET, accent))
            strength = rng.randrange(26, 48)
        blit_glow(sky, cx, cy, radius, color, strength)
    # Two warm knots give the splash backdrop a third colour family and a
    # sense of nearby suns.  The watch sky stays blue/violet on purpose.
    if not watch:
        for cx, cy, radius in ((112, 58, 46), (506, 206, 58)):
            blit_glow(sky, cx, cy, radius, P.NEBULA_WARM, 30)
    if watch:
        # Sparse, faint salt-noise plus a few small cool stars with a short
        # cross flare: enough to feel alive, never bright enough to be
        # mistaken for a meteor or a bullet.
        dust_rng = random.Random(seed + 1723)
        for _ in range(70):
            x = dust_rng.randrange(6, S.WIDTH - 6)
            y = dust_rng.randrange(26, S.HEIGHT - 60)
            v = dust_rng.randrange(70, 125)
            sky.set_at((x, y), (v, v, min(255, v + dust_rng.randrange(10, 30))))
        star_rng = random.Random(seed + 2711)
        for _ in range(5):
            cx = star_rng.randrange(24, S.WIDTH - 24)
            cy = star_rng.randrange(30, S.HEIGHT - 76)
            tint = star_rng.choice(((200, 224, 255), (222, 236, 255), (238, 240, 255)))
            blit_glow(sky, cx, cy, star_rng.randrange(8, 12), tint, star_rng.randrange(92, 118))
            arm = star_rng.randrange(3, 4)
            for d in range(1, arm + 1):
                f = 1.0 - d / (arm + 1.4)
                col = tuple(int(c * (0.35 + 0.55 * f)) for c in tint)
                for dx, dy in ((d, 0), (-d, 0), (0, d), (0, -d)):
                    px, py = cx + dx, cy + dy
                    if 0 <= px < S.WIDTH and 0 <= py < S.HEIGHT:
                        sky.set_at((px, py), col)
            sky.set_at((cx, cy), (255, 255, 255))
        return sky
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


@lru_cache(maxsize=32)
def build_sky_ext(accent: tuple[int, int, int] = S.NEBULA_A, seed: int = 1,
                  clear_center: bool = False, watch: bool = False,
                  fw: int = S.WIDTH, fh: int = S.HEIGHT,
                  ox: int = 0, oy: int = 0) -> pygame.Surface:
    """Full-bleed version of :func:`build_sky` for the extended frame.

    Uses the same palette, nebula fields, galactic band, knots, stars and sun
    as the 640x360 sky, evaluated over the whole ``fw x fh`` frame so the
    safe 640x360 crop and the margins are one continuous image.  The default
    geometry simply delegates to the original cached 640x360 backdrop.
    """
    fw = max(S.WIDTH, int(fw))
    fh = max(S.HEIGHT, int(fh))
    ox, oy = int(ox), int(oy)
    if (fw, fh, ox, oy) == (S.WIDTH, S.HEIGHT, 0, 0):
        return build_sky(accent, seed, clear_center, watch)
    lw = max(2, fw // 2)
    lh = max(2, fh // 2)
    clouds = _fbm_grid(lw, lh, seed, octaves=5, cells=3)
    detail = _fbm_grid(lw, lh, seed + 77, octaves=4, cells=5)
    low = pygame.Surface((lw, lh), 0, 32)
    accent_mix = max(0.0, min(1.0, accent[2] / 255.0))
    for y in range(lh):
        ty = y / (lh - 1)
        if watch:
            if ty < 0.55:
                base = P.mix(P.WATCH_SKY_TOP, P.WATCH_SKY_MID, ty / 0.55)
            else:
                base = P.mix(P.WATCH_SKY_MID, P.WATCH_SKY_BOTTOM, (ty - 0.55) / 0.45)
        elif ty < 0.55:
            base = P.mix(P.SKY_TOP, P.SKY_MID, ty / 0.55)
        else:
            base = P.mix(P.SKY_MID, P.SKY_BOTTOM, (ty - 0.55) / 0.45)
        for x in range(lw):
            tx = x / (lw - 1)
            a = clouds[y][x]
            b = detail[y][x]
            band = 1.0 - min(1.0, abs(ty - 0.42 - 0.18 * (tx - 0.5)) * 2.4)
            mask = _smoothstep((a - 0.22) / 0.52) * (0.30 + 0.70 * band)
            if watch:
                hue_sel = _smoothstep((b - 0.48) / 0.10)
                color = P.mix(P.WATCH_VIOLET, P.WATCH_BLUE, hue_sel)
                col = P.mix(base, color, mask * 0.58)
            else:
                hue_sel = _smoothstep((b - 0.46) / 0.07)
                color = P.mix(P.NEBULA_VIOLET, P.NEBULA_TEAL, hue_sel)
                color = P.mix(color, accent, 0.04 + 0.07 * accent_mix)
                if ty > 0.66:
                    color = P.mix(color, P.NEBULA_WARM, (ty - 0.66) / 0.34 * 0.55)
                col = P.mix(base, color, mask * 0.97)
            dust = _smoothstep((b - 0.56) / 0.30) * band
            col = P.mix(col, P.DUST, dust * (0.64 if watch else 0.62))
            low.set_at((x, y), col)

    sky = pygame.transform.scale(low, (fw, fh))

    bayer = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))
    tile = pygame.Surface((4, 4))
    for ty in range(4):
        for tx in range(4):
            v = bayer[ty][tx] // 5
            tile.set_at((tx, ty), (v, v, min(3, v + 1)))
    for dy in range(0, fh, 4):
        for dx in range(0, fw, 4):
            sky.blit(tile, (dx, dy), special_flags=pygame.BLEND_RGB_ADD)

    band_low = pygame.Surface((lw, lh))
    band_low.fill((0, 0, 0))
    for y in range(lh):
        for x in range(lw):
            d = abs((y - lh * 0.44) - 0.17 * (x - lw * 0.5))
            if d < 26:
                halo = max(0.0, 1.0 - d / 26.0) ** 2.2
                core = max(0.0, 1.0 - d / 11.0) ** 2.6
                v = halo * (7 if watch else 15) + (0 if watch else core * 46)
                if v > 0.5:
                    if watch:
                        band_low.set_at(
                            (x, y),
                            (min(255, int(v * 0.78)), min(255, int(v * 0.96)), min(255, int(v * 1.24))),
                        )
                    else:
                        band_low.set_at(
                            (x, y),
                            (min(255, int(v * 1.14)), min(255, int(v * 1.04)), min(255, int(v))),
                        )
    sky.blit(pygame.transform.scale(band_low, (fw, fh)), (0, 0),
             special_flags=pygame.BLEND_RGB_ADD)

    rng = random.Random(seed + 991)
    for _ in range(7 if watch else 11):
        cx = rng.randrange(20, max(21, fw - 20))
        cy = rng.randrange(30, max(31, fh - 90))
        radius = rng.randrange(22, 52)
        if watch:
            color = rng.choice((P.WATCH_BLUE, P.WATCH_VIOLET))
            strength = rng.randrange(10, 17)
        else:
            color = rng.choice((P.NEBULA_TEAL, P.NEBULA_VIOLET, accent))
            strength = rng.randrange(26, 48)
        blit_glow(sky, cx, cy, radius, color, strength)
    if not watch:
        for vx, vy, radius in ((112, 58, 46), (506, 206, 58)):
            blit_glow(sky, ox + vx, oy + vy, radius, P.NEBULA_WARM, 30)
    if watch:
        dust_rng = random.Random(seed + 1723)
        for _ in range(70):
            x = dust_rng.randrange(6, max(7, fw - 6))
            y = dust_rng.randrange(26, max(27, fh - 60))
            v = dust_rng.randrange(70, 125)
            sky.set_at((x, y), (v, v, min(255, v + dust_rng.randrange(10, 30))))
        star_rng = random.Random(seed + 2711)
        for _ in range(5):
            cx = star_rng.randrange(24, max(25, fw - 24))
            cy = star_rng.randrange(30, max(31, fh - 76))
            tint = star_rng.choice(((200, 224, 255), (222, 236, 255), (238, 240, 255)))
            blit_glow(sky, cx, cy, star_rng.randrange(8, 12), tint, star_rng.randrange(92, 118))
            arm = star_rng.randrange(3, 4)
            for d in range(1, arm + 1):
                f = 1.0 - d / (arm + 1.4)
                col = tuple(int(c * (0.35 + 0.55 * f)) for c in tint)
                for dx, dy in ((d, 0), (-d, 0), (0, d), (0, -d)):
                    px, py = cx + dx, cy + dy
                    if 0 <= px < fw and 0 <= py < fh:
                        sky.set_at((px, py), col)
            sky.set_at((cx, cy), (255, 255, 255))
        return sky

    core_rng = random.Random(seed + 441)
    for _ in range(7):
        cx = core_rng.randrange(40, max(41, fw - 40))
        cy = core_rng.randrange(30, max(31, fh - 110))
        vx, vy = cx - ox, cy - oy
        if clear_center and 190 < vx < 450 and vy < 150:
            continue
        radius = core_rng.randrange(14, 26)
        tint = core_rng.choice(((255, 236, 214), (190, 255, 250), (255, 214, 236)))
        blit_glow(sky, cx, cy, radius, tint, core_rng.randrange(80, 120))
    flare_rng = random.Random(seed + 1723)
    for _ in range(7):
        cx = flare_rng.randrange(60, max(61, fw - 60))
        cy = flare_rng.randrange(34, max(35, fh - 100))
        vx, vy = cx - ox, cy - oy
        if clear_center and 190 < vx < 450 and vy < 155:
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
                if 0 <= x < fw and 0 <= y < fh:
                    sky.set_at((x, y), col)
        sky.fill((255, 255, 255), (cx - 1, cy - 1, 3, 3))
    sx, sy = ox + 112, oy + 62
    blit_glow(sky, sx, sy, 64, (255, 224, 184), 170)
    blit_glow(sky, sx, sy, 32, (255, 244, 226), 160)
    pygame.draw.circle(sky, (255, 250, 236), (sx, sy), 9)
    pygame.draw.circle(sky, (255, 255, 250), (sx, sy), 6)
    for d in range(1, 30):
        f = 1.0 - d / 31.0
        col = (int(255 * (0.28 + 0.72 * f)), int(232 * (0.28 + 0.72 * f)), int(192 * (0.28 + 0.72 * f)))
        for px, py in ((sx - d, sy), (sx + d, sy), (sx, sy - d), (sx, sy + d)):
            if 0 <= px < fw and 0 <= py < fh:
                sky.set_at((px, py), col)
    return sky


# ---------------------------------------------------------------------------
# Shared planet + ring geometry (FR-2)
# ---------------------------------------------------------------------------

PLANET_RING_IN = 2.3
PLANET_RING_OUT = 3.5
PLANET_RING_SQUASH = 0.28
PLANET_RING_TILT_DEG = 5.0
PLANET_RING_MARGIN = 4

_BAYER4 = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)


def _bayer(x: int, y: int) -> float:
    """Ordered 4x4 dither threshold in [0, 1)."""
    return (_BAYER4[int(y) & 3][int(x) & 3] + 0.5) / 16.0


def _quantize(v: float, steps: int) -> float:
    v = max(0.0, min(0.9999, v))
    return int(v * steps) / max(1, steps - 1)

# Relative radial position in R units for the nested narrow ring bands.
_PLANET_RING_BANDS = (
    (0.06, 0.08, P.STEEL[3], 80),
    (0.20, 0.10, P.STEEL[2], 110),
    (0.35, 0.07, P.CYAN[2], 95),
    (0.52, 0.13, P.STEEL[4], 150),
    (0.67, 0.07, P.AMBER[2], 110),
    (0.80, 0.10, P.STEEL[3], 135),
    (0.93, 0.09, P.CYAN[3], 120),
)


def _planet_layout(radius: int) -> dict:
    """Single source of truth for sprite size and ring proportions."""
    radius = int(radius)
    ring_in = radius * PLANET_RING_IN
    ring_out = radius * PLANET_RING_OUT
    half = math.ceil(ring_out) + PLANET_RING_MARGIN
    tilt = math.radians(PLANET_RING_TILT_DEG)
    return {
        "radius": radius,
        "dim": half * 2,
        "cx": half,
        "cy": half,
        "ring_in": ring_in,
        "ring_out": ring_out,
        "squash": PLANET_RING_SQUASH,
        "tilt": tilt,
        "cos_t": math.cos(tilt),
        "sin_t": math.sin(tilt),
    }


def blit_planet(surf: pygame.Surface, sprite: pygame.Surface, cx: float, cy: float) -> None:
    """Blit a planet sprite so its centre of mass lands on ``(cx, cy)``."""
    x = int(round(cx - sprite.get_width() / 2.0))
    y = int(round(cy - sprite.get_height() / 2.0))
    surf.blit(sprite, (x, y))


def _ring_pixel(dx: float, dy: float, layout: dict):
    """Return ``(color, alpha)`` for one ring pixel, or ``None``."""
    ct, st = layout["cos_t"], layout["sin_t"]
    squash = layout["squash"]
    xr = dx * ct + dy * st
    yr = -dx * st + dy * ct
    ys = yr / squash
    q = math.sqrt(xr * xr + ys * ys)
    rin, rout = layout["ring_in"], layout["ring_out"]
    if q < rin or q > rout:
        return None
    t = (q - rin) / (rout - rin)
    edge = min(1.0, t / 0.045, (1.0 - t) / 0.045)
    if edge <= 0.0:
        return None
    ang = math.atan2(ys, xr)
    # Irregular dust lanes, kept away from the exact left/right extremes so
    # the outer silhouette stays crisp and continuous.
    gap = math.sin(ang * 4.0 + 0.9) * 0.5 + 0.5
    if gap > 0.76 and abs(math.sin(ang)) > 0.32 and 0.16 < t < 0.84:
        gap_mul = 0.18
    else:
        gap_mul = 1.0
    best_w = 0.0
    best = None
    for center, width, color, alpha in _PLANET_RING_BANDS:
        d = abs(t - center) / width
        if d >= 1.0:
            continue
        w = (1.0 - d * d) * gap_mul
        if w > best_w:
            best_w = w
            best = (color, alpha)
    if best is None or best_w <= 0.03:
        return None
    color, alpha = best
    # Far side slightly dimmer, near side catches a warm highlight.
    light = 0.80 + 0.20 * (0.5 + 0.5 * math.sin(ang))
    if yr > 0:
        light = min(1.0, light + 0.10)
    col = P.mix(P.STEEL[1], color, min(1.0, light + 0.10))
    if t > 0.86:
        col = P.mix(col, P.AMBER[5], 0.16)
    a_raw = alpha * best_w * edge
    # Quantised alpha steps give rings a crisp banded pixel-art edge instead
    # of a continuous soft gradient (which read as blur at 640x360).
    if a_raw < 38:
        return None
    a = 92 if a_raw < 108 else (150 if a_raw < 190 else 228)
    return col, a


def _draw_planet_rings(surf: pygame.Surface, layout: dict, front_over_body: bool = False) -> None:
    cx, cy = layout["cx"], layout["cy"]
    rout = layout["ring_out"]
    ct, st = layout["cos_t"], layout["sin_t"]
    squash = layout["squash"]
    lim_x = int(math.ceil(rout)) + 2
    lim_y = int(math.ceil(rout * (squash * abs(ct) + abs(st)))) + 2
    for dy in range(-lim_y, lim_y + 1):
        py = cy + dy
        if py < 0 or py >= surf.get_height():
            continue
        for dx in range(-lim_x, lim_x + 1):
            px = cx + dx
            if px < 0 or px >= surf.get_width():
                continue
            if front_over_body:
                # Only overlay the near half on top of the already drawn body.
                yr = -dx * st + dy * ct
                if yr <= 0:
                    continue
                dest = surf.get_at((px, py))
                if dest.a < 250:
                    continue
                sample = _ring_pixel(dx, dy, layout)
                if sample is None:
                    continue
                color, alpha = sample
                blended = P.mix((dest.r, dest.g, dest.b), color, alpha / 255.0)
                surf.set_at((px, py), (*blended, 255))
            else:
                sample = _ring_pixel(dx, dy, layout)
                if sample is None:
                    continue
                color, alpha = sample
                surf.set_at((px, py), (*color, alpha))


@lru_cache(maxsize=8)
def planet_sprite(radius: int = 34) -> pygame.Surface:
    """A banded gas giant with stepped pixel shading, night lights and rings."""
    layout = _planet_layout(radius)
    dim = layout["dim"]
    cx = cy = layout["cx"]
    surf = _new(dim, dim)
    lx, ly, lz = -0.55, -0.62, 0.56  # upper-left key light

    # Crisp pixel atmosphere: four hard stepped rings instead of a continuous
    # semi-transparent gradient.
    for step, alpha in ((4, 8), (3, 14), (2, 22), (1, 34)):
        pygame.draw.circle(surf, (*P.CYAN[3], alpha), (cx, cy), radius + step)
    _draw_planet_rings(surf, layout)

    # Body: quantised latitude bands + ordered dither between tone steps.
    bx0 = cx - radius
    by0 = cy - radius
    band_palette = (
        P.mix((18, 34, 78), (54, 40, 104), 0.0),
        P.mix((22, 44, 92), (74, 48, 122), 0.35),
        P.mix((30, 58, 108), (94, 58, 138), 0.65),
        P.mix((42, 74, 128), (118, 72, 158), 1.0),
    )
    shade_steps = (0.14, 0.24, 0.36, 0.50, 0.66, 0.82, 0.98, 1.12)
    warm = (255, 236, 204)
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
            band_i = int(max(0.0, min(0.999, band + (_bayer(x, y) - 0.5) * 0.45)) * 4)
            base = band_palette[min(3, band_i)]
            dither = (_bayer(x + 1, y) - 0.5) * (1.0 / len(shade_steps))
            step_i = int(max(0.0, min(0.999, lam + dither)) * len(shade_steps))
            shade = shade_steps[step_i]
            col = (min(255, int(base[0] * shade)),
                   min(255, int(base[1] * shade)),
                   min(255, int(base[2] * shade)))
            # Hard two-step warm terminator and crisp white-hot limb.
            if lam > 0.62:
                col = P.mix(col, warm, 0.16)
            if lam > 0.86:
                col = P.mix(col, (255, 250, 236), 0.28)
            surf.set_at((bx0 + x, by0 + y), col)

    # Storm ovals as flat pixel clusters (no alpha washes).
    rng = random.Random(radius * 31 + 7)
    for _ in range(7):
        a = rng.uniform(0, math.tau)
        dd = rng.uniform(0, radius * 0.72)
        sx = int(cx + math.cos(a) * dd)
        sy = int(cy + math.sin(a) * dd * 0.7)
        rr = rng.randint(2, max(3, radius // 11))
        shade = P.mix((22, 40, 78), (112, 64, 132), 0.35 + rng.random() * 0.35)
        for oy in range(-rr // 2, rr // 2 + 1):
            span = int(rr * math.sqrt(max(0.0, 1.0 - (oy / max(1.0, rr / 2.0)) ** 2)))
            if span > 0:
                surf.fill(shade, (sx - span, sy + oy, span * 2, 1))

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

    # Near side of the ring crosses in front of the lower limb.
    _draw_planet_rings(surf, layout, front_over_body=True)

    # Crisp stepped rim light on the lit limb.
    body_rect = (bx0, by0, radius * 2, radius * 2)
    pygame.draw.arc(surf, P.CYAN[4], body_rect, 1.45, 3.55, 1)
    pygame.draw.arc(surf, P.AMBER[4], body_rect, 3.45, 4.15, 1)

    # A small moon catches the same key light, clear of the ring plane.
    mx = cx + int(radius * 2.05)
    my = cy - int(radius * 2.05)
    mr = max(2, radius // 12)
    if 0 <= mx < dim and 0 <= my < dim:
        pygame.draw.circle(surf, P.STEEL[1], (mx, my), mr + 1)
        pygame.draw.circle(surf, P.STEEL[4], (mx, my), mr)
        pygame.draw.circle(surf, P.STEEL[6], (mx - 1, my - 1), max(1, radius // 26))
    return surf


@lru_cache(maxsize=2)
def build_hero_planet(radius: int = 46) -> pygame.Surface:
    """Large pixel-sculpted gas giant for the title screen.

    Stepped cloud decks, ordered dither and a crisp beacon-lit rim replace the
    old continuous gradient so the title planet matches the pixel-art HUD and
    ship instead of looking softly airbrushed.
    """
    layout = _planet_layout(radius)
    dim = layout["dim"]
    cx = cy = layout["cx"]
    surf = _new(dim, dim)
    lx, ly, lz = -0.52, -0.64, 0.57
    rng = random.Random(radius * 131 + 17)

    # Hard stepped atmosphere rings (crisp edges, no airbrushed blur).
    for step, alpha in ((7, 5), (5, 9), (4, 13), (3, 18), (2, 24), (1, 32)):
        pygame.draw.circle(surf, (*P.CYAN[2], alpha), (cx, cy), radius + step)
    pygame.draw.circle(surf, (*P.CYAN[4], 30), (cx, cy), radius + 1, 1)
    _draw_planet_rings(surf, layout)

    # Body: five deep cloud bands, eight stepped light tones, ordered dither.
    bx0 = cx - radius
    by0 = cy - radius
    band_palette = (
        (16, 30, 72),
        (24, 42, 98),
        (38, 52, 118),
        (58, 54, 132),
        (92, 62, 150),
    )
    shade_steps = (0.10, 0.17, 0.25, 0.34, 0.45, 0.57, 0.70, 0.84, 0.98, 1.10)
    warm = (255, 112, 44)
    cool_hi = (214, 232, 255)
    hot = (255, 248, 228)
    for y in range(radius * 2 + 1):
        for x in range(radius * 2 + 1):
            dx = (x - radius) / radius
            dy = (y - radius) / radius
            d2 = dx * dx + dy * dy
            if d2 > 1.0:
                continue
            nz = math.sqrt(max(0.0, 1.0 - d2))
            lam = max(0.0, dx * lx + dy * ly + nz * lz)
            band = 0.5 + 0.5 * math.sin(dy * 10.0 + 0.9 + math.sin(dy * 3.7) * 0.6)
            swirl = math.sin(dy * 15.0 + 2.6 * math.sin(dx * 2.8 + dy * 2.2) + 1.7 * math.cos(dy * 5.1))
            band_f = band + max(0.0, swirl - 0.34) * 0.55
            band_i = int(max(0.0, min(0.999, band_f + (_bayer(x, y) - 0.5) * 0.35)) * len(band_palette))
            base = band_palette[min(len(band_palette) - 1, band_i)]
            dither = (_bayer(x + 2, y) - 0.5) * (1.0 / len(shade_steps))
            # Slight pillow form: brighten the upper-left cloud crests.
            step_i = int(max(0.0, min(0.999, lam + dither + (swirl > 0.5) * 0.04)) * len(shade_steps))
            shade = shade_steps[step_i]
            col = (min(255, max(0, int(base[0] * shade))),
                   min(255, max(0, int(base[1] * shade))),
                   min(255, max(0, int(base[2] * shade))))
            # Discrete warm beacon rim on the lower-left limb, then cool key
            # light and a crisp pale highlight at the hottest edge.
            rim = max(0.0, -dx * 0.55 + dy * 0.84)
            if rim > 0.28 and d2 > 0.62:
                col = P.mix(col, warm, 0.34 if rim > 0.48 else 0.18)
            if lam > 0.62:
                col = P.mix(col, cool_hi, 0.14)
            if lam > 0.86:
                col = P.mix(col, hot, 0.26)
            surf.set_at((bx0 + x, by0 + y), col)

    # Storm ovals as flat pixel clusters with a lit top edge.
    for _ in range(11):
        a = rng.uniform(0, math.tau)
        dd = rng.uniform(0, radius * 0.7)
        sx = int(cx + math.cos(a) * dd)
        sy = int(cy + math.sin(a) * dd * 0.72)
        rr = rng.randint(2, max(3, radius // 10))
        shade = P.mix((24, 40, 86), (128, 72, 146), 0.35 + rng.random() * 0.4)
        hi = P.mix(shade, (186, 198, 246), 0.32)
        for oy in range(-rr // 2, rr // 2 + 1):
            span = int(rr * math.sqrt(max(0.0, 1.0 - (oy / max(1.0, rr / 2.0)) ** 2)))
            if span > 0:
                surf.fill(shade, (sx - span, sy + oy, span * 2, 1))
                if oy == -rr // 2:
                    surf.fill(hi, (sx - span, sy + oy, span * 2, 1))

    # Night-side city lights on the darkened hemisphere.
    for _ in range(max(26, radius * 3)):
        a = rng.uniform(0, math.tau)
        dd = math.sqrt(rng.random()) * radius * 0.9
        sx = int(cx + math.cos(a) * dd)
        sy = int(cy + math.sin(a) * dd * 0.94)
        dx = (sx - cx) / radius
        dy = (sy - cy) / radius
        d2 = dx * dx + dy * dy
        if d2 > 0.92:
            continue
        nz = math.sqrt(max(0.0, 1.0 - d2))
        if dx * lx + dy * ly + nz * lz > 0.10:
            continue
        surf.set_at((sx, sy), rng.choice((P.AMBER[4], P.AMBER[5], P.CYAN[3])))

    # Near side of the wide ring crosses in front of the lower limb.
    _draw_planet_rings(surf, layout, front_over_body=True)

    # Crisp stepped limb arcs.
    body_rect = (bx0, by0, radius * 2, radius * 2)
    pygame.draw.arc(surf, P.CYAN[4], body_rect, 1.42, 3.55, 2)
    pygame.draw.arc(surf, P.CYAN[5], (bx0 - 1, by0 - 1, radius * 2 + 2, radius * 2 + 2), 1.5, 3.4, 1)
    pygame.draw.arc(surf, P.AMBER[4], body_rect, 3.15, 4.35, 1)

    return surf


def build_colony(width: int | None = None, cx: int | None = None,
                 extra_h: int = 0, *, beacon_on: bool = True) -> pygame.Surface:
    """Silhouette of the colony at the bottom edge, with lights, domes and
    a lit docking gantry.  All landmarks scale with the canvas width so the
    skyline keeps its old proportions at 640x360.

    ``width``/``cx``/``extra_h`` let the fullscreen frame build a wider
    colony strip (beacon anchored to the safe centre) that continues the
    same skyline into the window margins and below the safe area.
    """
    k = S.WORLD_SCALE
    width = S.WIDTH if width is None else max(1, int(width))
    cx = width // 2 if cx is None else int(cx)
    extra_h = max(0, int(extra_h))
    def sx(v):
        return int(round(v * k))
    def sr(v):
        return int(round(v * k))
    base_h = 26
    base_ground = 17
    h = max(base_h, sr(base_h))
    ground = sr(base_ground)
    surf = _new(width, h + extra_h)
    old_cx = S.WIDTH // 2

    def px(v):
        """Map a legacy 640-space landmark x onto the centred colony strip."""
        return cx + int(round((sx(v) - old_cx)))

    # distant ridge / antenna forest behind the ground line; only when the
    # strip is wider than the safe canvas does the ridge tile into the margins.
    ridge = ((16, 3, 22), (72, 4, 22), (150, 2, 22), (228, 4, 22), (312, 3, 22), (360, 5, 22))
    if width == S.WIDTH:
        for rx, rh, rw in ridge:
            pygame.draw.rect(surf, S.DEEP, (px(rx), ground - sr(rh), sx(rw), sr(rh)))
    else:
        period = int(round(120 * k))
        for rx, rh, rw in ridge:
            x0 = px(rx)
            j = -3
            while True:
                xx = x0 + j * period
                if xx >= width:
                    break
                if xx + sx(rw) > 0:
                    pygame.draw.rect(surf, S.DEEP, (xx, ground - sr(rh), sx(rw), sr(rh)))
                j += 1
    pygame.draw.rect(surf, S.VOID, (0, ground, width, h + extra_h - ground))
    pygame.draw.line(surf, S.AMBER_DIM, (0, ground), (width, ground))
    # domes with inner ribs and a rim highlight; extra domes in the margins.
    domes = [(44, 11), (92, 7), (300, 13), (344, 8), (262, 6)]
    if width > S.WIDTH:
        domes = [(-110, 9), (-48, 6), (384, 10), (424, 6)] + domes
    for vx, r in domes:
        x, rr = px(vx), sr(r)
        if x + rr < 0 or x - rr > width:
            continue
        pygame.draw.circle(surf, S.VOID, (x, ground), rr)
        pygame.draw.circle(surf, S.STEEL_DARK, (x, ground), rr, 1)
        pygame.draw.arc(surf, S.AMBER_DIM, (x - rr, ground - rr, rr * 2, rr * 2), 0.25, math.pi - 0.25, 1)
        pygame.draw.arc(surf, S.STEEL_DARK, (x - rr + 2, ground - rr + 2, rr * 2 - 4, rr * 2 - 4), 0.6, 2.4, 1)
        if rr >= 8:
            pygame.draw.line(surf, S.STEEL_DARK, (x, ground - rr + 1), (x, ground - 2), 1)
            pygame.draw.line(surf, S.STEEL_DARK, (x - rr + 3, ground - 3), (x + rr - 3, ground - 3), 1)
    # habitat blocks with window strips
    blocks = [(128, 18, 8), (214, 12, 6), (270, 9, 5)]
    if width > S.WIDTH:
        blocks = [(8, 14, 7), (54, 10, 5), (348, 16, 9), (396, 10, 5)] + blocks
    for bx, bw, bh in blocks:
        x0, ww, hh = px(bx), sx(bw), sr(bh)
        if x0 + ww < 0 or x0 > width:
            continue
        pygame.draw.rect(surf, S.VOID, (x0, ground - hh, ww, hh))
        pygame.draw.rect(surf, S.STEEL_DARK, (x0, ground - hh, ww, hh), 1)
        for wx in range(x0 + 3, x0 + ww - 2, 4):
            surf.set_at((wx, ground - hh + 3), S.AMBER_DIM)
    # antennae
    ants = [(120, 12), (196, 9), (238, 14), (326, 11)]
    if width > S.WIDTH:
        ants = [(32, 10), (372, 12), (410, 8)] + ants
    for ax, ah in ants:
        x0, hh = px(ax), sr(ah)
        if not (-2 <= x0 <= width + 2):
            continue
        pygame.draw.line(surf, S.STEEL_DARK, (x0, ground - 1), (x0, ground - 1 - hh), 1)
        pygame.draw.circle(surf, S.CYAN_DIM, (x0, ground - 1 - hh), 1)
        if ax in (120, 326, 32, 372):
            pygame.draw.line(surf, S.STEEL_DARK, (x0 - 2, ground - 5), (x0, ground - 7), 1)
    # beacon tower (centre of the safe canvas) with buttresses and core
    if beacon_on:
        tower = [(cx - 11, ground), (cx - 8, 0), (cx + 8, 0), (cx + 11, ground)]
        pygame.draw.polygon(surf, S.VOID, tower)
        pygame.draw.line(surf, S.STEEL_DARK, (cx - 8, 1), (cx - 11, ground - 1), 1)
        pygame.draw.line(surf, S.STEEL_DARK, (cx + 8, 1), (cx + 11, ground - 1), 1)
        pygame.draw.rect(surf, S.STEEL_MID, (cx - 4, 0, 8, 6))
        pygame.draw.rect(surf, S.AMBER, (cx - 1, 0, 2, 2))
        for ty in (sr(6), sr(11), sr(15)):
            pygame.draw.line(surf, S.STEEL_DARK, (cx - 5, ty), (cx + 5, ty), 1)
    # docking gantry arm
    pygame.draw.line(surf, S.STEEL_DARK, (px(304), ground - sr(13)), (px(322), ground - sr(13)), 2)
    pygame.draw.line(surf, S.STEEL_DARK, (px(318), ground - sr(13)), (px(318), ground - sr(5)), 1)
    surf.set_at((min(width - 1, px(322)), ground - sr(14)), S.RED)
    # window lights across the whole strip (density follows the width)
    rng = random.Random(12)
    for _ in range(int(140 * width / S.WIDTH)):
        x = rng.randrange(8, max(9, width - 8))
        y = rng.randrange(min(h + extra_h - 1, ground + 1), h + extra_h)
        col = rng.choice((S.AMBER_DIM, S.AMBER, S.CYAN_DIM, S.STEEL_DARK))
        surf.set_at((x, y), col)
    # perimeter lamps
    step = max(1, int(round(36 * k)))
    if width == S.WIDTH:
        for lx in range(sx(18), width, step):
            surf.set_at((lx, ground), S.AMBER)
    else:
        # Keep the safe-area lamp phase (30 px at 640) and continue it across
        # both extended margins.
        shift = cx - S.WIDTH // 2
        first = sx(18) + shift
        while first - step >= 0:
            first -= step
        for lx in range(first, width, step):
            if 0 <= lx < width:
                surf.set_at((lx, ground), S.AMBER)
    return surf

@lru_cache(maxsize=24)
def build_watch_landmarks(index: int, fw: int = S.WIDTH, fh: int = S.HEIGHT,
                          ox: int = 0, oy: int = 0) -> pygame.Surface:
    """Distant landmarks, not collidable scenery: large edge-clipped silhouettes.

    Their tones deliberately stay beneath the active meteor/ship palette.
    Progress through the first chapter changes the silhouette and material,
    but the central firefight is always clear.  Pre-rendered once per frame.
    """
    surf = _new(fw, fh)
    act = min(2, max(0, (index - 1) // 4))
    cx = ox - 90
    cy = oy + 236
    r = 180
    body = ((12, 17, 29, 160), (10, 21, 33, 166), (24, 13, 30, 165))[act]
    rim = ((65, 50, 37, 135), (42, 75, 88, 125), (72, 39, 68, 128))[act]
    pygame.draw.circle(surf, body, (cx, cy), r)
    # Lit limb only; no full circle or glow that could look like a hitbox.
    limb = pygame.Rect(cx - r, cy - r, 2 * r, 2 * r)
    pygame.draw.arc(surf, rim, limb, -0.85, 0.88, 2)
    pygame.draw.arc(surf, (*rim[:3], 65), limb.inflate(-8, -8), -0.64, 0.71, 3)
    if act == 0:
        # Ruins of a human observation gantry, cropped by the lower left limb.
        x, y = ox + 24, oy + 282
        pygame.draw.lines(surf, (26, 29, 39, 225), False,
                          [(x - 30, y), (x, y - 64), (x + 25, y - 58), (x + 54, y)], 6)
        pygame.draw.lines(surf, (70, 56, 44, 120), False,
                          [(x - 25, y), (x + 1, y - 63), (x + 25, y - 57), (x + 52, y)], 1)
        for k in range(3):
            pygame.draw.line(surf, (48, 41, 39, 130),
                             (x - 13 + k * 5, y - 14 - 14 * k),
                             (x + 43 - k * 7, y - 14 - 14 * k), 2)
    elif act == 1:
        # Long angular fissures signify an ice-covered outpost in the distance.
        for k in range(3):
            x, y = ox + 17 + k * 18, oy + 167 + k * 30
            pygame.draw.lines(surf, (45, 70, 83, 125), False,
                              [(x - 42, y - 9), (x - 14, y + 3), (x + 2, y - 4), (x + 20, y + 5)], 1)
    else:
        # Through the late watches, a fractured, violet arc looms behind us.
        for k in range(5):
            x, y = ox + 42 - k * 14, oy + 204 + k * 25
            pygame.draw.lines(surf, (54, 28, 54, 150), False,
                              [(x, y - 11), (x + 10, y + 4), (x + 4, y + 17)], 2)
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


@lru_cache(maxsize=4)
def build_haze(seed: int = 1) -> pygame.Surface:
    """Wide soft nebula layer that drifts slowly behind the starfield.

    Rendered at 160x90 and smoothly enlarged, so it reads as an out-of-focus
    far plane (fake depth-of-field) instead of competing with crisp foreground
    pixel art.  Returned at 2x canvas width for seamless wrap scrolling.
    """
    lw, lh = 160, 90
    grid = _fbm_grid(lw, lh, seed + 511, octaves=4, cells=2)
    low = pygame.Surface((lw, lh), 0, 32)
    low.fill((0, 0, 0))
    for y in range(lh):
        ty = y / (lh - 1)
        for x in range(lw):
            v = grid[y][x]
            m = _smoothstep((v - 0.42) / 0.45)
            if m <= 0.02:
                continue
            warm = _smoothstep((ty - 0.35) / 0.5)
            col = P.mix(P.NEBULA_VIOLET, P.NEBULA_TEAL, _smoothstep((v - 0.5) / 0.3))
            col = P.mix(col, P.NEBULA_WARM, warm * 0.5)
            low.set_at((x, y), (int(col[0] * m * 0.19), int(col[1] * m * 0.19), int(col[2] * m * 0.19)))
    tile = pygame.transform.smoothscale(low, (S.WIDTH, S.HEIGHT))
    strip = pygame.Surface((S.WIDTH * 2, S.HEIGHT))
    strip.blit(tile, (0, 0))
    # Mirror the second copy: both seams are continuous, so wrap scrolling
    # has no visible jump.
    strip.blit(pygame.transform.flip(tile, True, False), (S.WIDTH, 0))
    return strip


@lru_cache(maxsize=1)
def build_foreground() -> pygame.Surface:
    """Dark foreground silhouette framing the lower corners (depth layer 8).

    A broken antenna gantry on the left and a torn hull spar on the right.
    Near-black steel with cool structural rim plus a warm rim from the
    beacon, so both pieces read as real hardware lit by the lighthouse.
    Determined purely by code.
    """
    surf = _new(S.WIDTH, S.HEIGHT)
    ink = (*P.VOID[0], 240)
    deep = (*P.STEEL[0], 240)
    mid = (*P.STEEL[1], 235)
    rim = (*P.STEEL[2], 220)
    dark = (*P.STEEL[0], 220)
    warm = (*P.AMBER[2], 200)
    warm_hi = (*P.AMBER[3], 235)

    # Left: broken antenna gantry rising from the bottom corner.
    left = [(0, 360), (0, 292), (14, 286), (20, 250), (26, 232), (28, 190), (31, 232), (36, 250), (48, 280),
            (62, 286), (78, 300), (96, 320), (118, 336), (146, 360)]
    pygame.draw.polygon(surf, ink, left)
    pygame.draw.polygon(surf, deep, [(0, 306), (30, 296), (60, 310), (98, 338), (140, 360), (0, 360)])
    # mast shell, both struts and the lit inner edge
    pygame.draw.line(surf, mid, (20, 292), (28, 196), 2)
    pygame.draw.line(surf, rim, (28, 250), (28, 196), 1)
    pygame.draw.line(surf, dark, (36, 250), (28, 196), 1)
    pygame.draw.line(surf, mid, (14, 306), (40, 272), 2)
    pygame.draw.line(surf, mid, (40, 272), (62, 306), 2)
    # scaffold truss between mast and base
    for y0, y1 in ((268, 286), (252, 270), (236, 254)):
        pygame.draw.line(surf, dark, (24, y0), (46, y1), 1)
        pygame.draw.line(surf, dark, (46, y0), (24, y1), 1)
    # ladder clamped to the mast
    pygame.draw.line(surf, mid, (30, 210), (24, 290), 1)
    pygame.draw.line(surf, dark, (34, 212), (28, 290), 1)
    for y in range(218, 288, 5):
        pygame.draw.line(surf, dark, (30 - (y - 210) // 18, y), (34 - (y - 212) // 18, y), 1)
    # service platform and railing
    pygame.draw.line(surf, mid, (10, 287), (70, 291), 1)
    for px in (22, 42, 62):
        pygame.draw.line(surf, dark, (px, 280), (px + 1, 288), 1)
    pygame.draw.line(surf, dark, (18, 280), (63, 284), 1)
    # guy cables with a slack sag
    for pts in (((28, 202), (12, 250), (2, 292)), ((28, 202), (46, 244), (70, 296))):
        pygame.draw.lines(surf, dark, False, pts, 1)
    # hazard stripes on the base and rivets along the lit edge
    for i, x in enumerate(range(0, 28, 6)):
        surf.fill(warm if i % 2 == 0 else (*P.VOID[1], 235), (x, 332, 4, 6))
    for y in range(206, 292, 7):
        surf.set_at((28 + (y - 206) // 22, y), rim)
    # a lit hatch deep in the gantry
    surf.fill(warm_hi, (21, 300, 2, 3))
    blit_glow(surf, 22, 301, 6, P.AMBER[4], 55)
    # warm rim: the beacon light catches every edge facing centre
    pygame.draw.lines(surf, warm, False, [(36, 250), (48, 280), (62, 286), (78, 300), (96, 320), (118, 336)], 1)
    for px, py in ((78, 300), (96, 320), (118, 336)):
        surf.set_at((px, py), warm_hi)
    # red beacon on the mast
    pygame.draw.circle(surf, (*S.RED, 230), (28, 192), 2)
    blit_glow(surf, 28, 192, 10, S.RED, 90)

    # Right: torn hull spar with hanging cable and a nav lamp.
    right = [(640, 360), (640, 286), (622, 292), (610, 270), (600, 290), (584, 300), (560, 316),
             (536, 330), (506, 342), (480, 360)]
    pygame.draw.polygon(surf, ink, right)
    pygame.draw.polygon(surf, deep, [(640, 300), (606, 300), (574, 322), (540, 342), (510, 360), (640, 360)])
    # hull shell and plate seams
    pygame.draw.line(surf, mid, (640, 296), (606, 304), 2)
    pygame.draw.line(surf, rim, (612, 292), (600, 292), 2)
    pygame.draw.lines(surf, dark, False, [(640, 308), (604, 310), (578, 326), (546, 344)], 1)
    pygame.draw.lines(surf, dark, False, [(640, 322), (600, 324), (572, 340), (540, 356)], 1)
    pygame.draw.line(surf, dark, (626, 292), (622, 312), 1)
    pygame.draw.line(surf, dark, (604, 302), (600, 320), 1)
    # exposed truss bays under the torn lip
    for i, (cx, cy) in enumerate(((600, 292), (592, 304), (580, 314), (566, 322), (550, 332))):
        pygame.draw.rect(surf, mid, (cx - 1, cy - 1, 3, 3))
        if i % 2 == 0:
            pygame.draw.line(surf, dark, (cx - 2, cy + 3), (cx + 3, cy + 7), 1)
    # torn cable with a frayed end
    pygame.draw.line(surf, mid, (604, 300), (574, 352), 1)
    pygame.draw.line(surf, mid, (574, 352), (566, 360), 1)
    pygame.draw.line(surf, dark, (574, 352), (578, 360), 1)
    # hazard chevrons on the hull plate
    for i in range(3):
        pygame.draw.line(surf, warm, (596 + i * 7, 336), (602 + i * 7, 342), 1)
    # porthole with warm interior
    pygame.draw.rect(surf, rim, (584, 300, 3, 2))
    surf.fill(warm_hi, (592, 328, 2, 2))
    blit_glow(surf, 593, 329, 6, P.AMBER[4], 45)
    # window strip and strobe on the upper hull plate
    for i, wx in enumerate((612, 617, 622, 627)):
        surf.fill(warm_hi if i % 2 == 0 else (*P.AMBER[1], 220), (wx, 306, 2, 1))
    blit_glow(surf, 619, 306, 9, P.AMBER[4], 34)
    surf.fill((*S.RED, 230), (610, 269, 1, 2))
    blit_glow(surf, 610, 269, 5, S.RED, 70)
    # warm rim along the edge facing the beacon
    pygame.draw.lines(surf, warm, False, [(640, 300), (606, 300), (584, 300), (560, 316), (536, 330), (506, 342)], 1)
    pygame.draw.line(surf, warm_hi, (606, 300), (584, 300), 1)
    for px, py in ((606, 300), (584, 300), (560, 316), (536, 330), (506, 342)):
        surf.set_at((px, py), warm_hi)
    # rivets along the lit lip
    for x, y in ((628, 288), (618, 289), (602, 294), (590, 302), (574, 310)):
        surf.set_at((x, y), rim)
    pygame.draw.circle(surf, (*S.AMBER, 230), (612, 291), 2)
    blit_glow(surf, 612, 291, 9, S.AMBER, 70)

    # A few dark foreground specks/dust at the edges.
    rng = random.Random(909)
    for _ in range(26):
        if rng.random() < 0.5:
            x = rng.randrange(0, 90)
        else:
            x = rng.randrange(S.WIDTH - 90, S.WIDTH)
        y = rng.randrange(250, S.HEIGHT)
        r = rng.choice((1, 1, 2))
        surf.fill(ink, (x, y, r, r))
    return surf


def draw_foreground(surf: pygame.Surface, t: float, parallax: float = 0.0,
                    alpha_scale: float = 1.0) -> None:
    """Blit the foreground silhouette with a tiny parallax sway."""
    fg = build_foreground()
    ox = int(max(-10, min(10, -parallax * 0.085 + math.sin(t * 0.23) * 1.5)))
    oy = int(math.sin(t * 0.31) * 1.0)
    if alpha_scale < 0.999:
        fg = fg.copy()
        fg.set_alpha(int(255 * max(0.0, min(1.0, alpha_scale))))
    surf.blit(fg, (ox, oy))



@lru_cache(maxsize=16)
def build_foreground_ext(fw: int, fh: int, ox: int = 0, oy: int = 0) -> pygame.Surface:
    """Full-bleed foreground silhouette hugging the extended frame corners.

    Reuses the original hand-drawn gantry (left) and hull spar (right)
    sprites at the outer window corners, so enlarging the window never
    stretches the artwork or leaves a rectangular seam at the safe edge.
    """
    base = build_foreground()
    surf = _new(fw, fh)
    bottom = fh - base.get_height()
    left = base.subsurface((0, 0, 150, base.get_height()))
    right = base.subsurface((base.get_width() - 160, 0, 160, base.get_height()))
    surf.blit(left, (0, bottom))
    surf.blit(right, (fw - 160, bottom))
    # Small foreground dust specks near the outer frame corners.
    rng = random.Random(909)
    ink = (*P.VOID[0], 240)
    for _ in range(26):
        if rng.random() < 0.5:
            x = rng.randrange(0, max(1, min(90, fw)))
        else:
            x = rng.randrange(max(0, fw - 90), fw)
        y = rng.randrange(max(0, fh - 110), fh)
        r = rng.choice((1, 1, 2))
        surf.fill(ink, (x, y, r, r))
    return surf


def draw_foreground_ext(surf: pygame.Surface, t: float, fw: int, fh: int,
                        ox: int = 0, oy: int = 0, alpha_scale: float = 1.0) -> None:
    fg = build_foreground_ext(fw, fh, ox, oy)
    sway = int(math.sin(t * 0.23) * 1.5)
    oyw = int(math.sin(t * 0.31) * 1.0)
    if alpha_scale < 0.999:
        fg = fg.copy()
        fg.set_alpha(int(255 * max(0.0, min(1.0, alpha_scale))))
    surf.blit(fg, (sway, oyw))


def build_beam_ext(height: int) -> pygame.Surface:
    """Beacon shaft matching :func:`build_beam` over an arbitrary height."""
    height = max(1, int(height))
    if height == S.HEIGHT:
        return build_beam()
    w = 54
    surf = _new(w, height)
    for y in range(height):
        t = min(1.0, max(0.0, y / max(1, S.HEIGHT - 1)))
        base_alpha = 10 + 64 * t
        for x in range(w):
            d = abs(x - w / 2) / (w / 2)
            a = int(base_alpha * (1 - d) ** 2.6)
            if a > 0:
                surf.set_at((x, y), (*S.AMBER, a))
    for y in range(height):
        f = min(1.0, y / max(1, S.HEIGHT - 1))
        a = int(26 + 128 * f)
        pygame.draw.line(surf, (*S.AMBER_HOT, a), (w // 2 - 1, y), (w // 2 + 1, y))
        if y > height // 3:
            t2 = (y - height / 3) / max(1.0, 2 * height / 3)
            surf.set_at((w // 2, y), (255, 252, 240, int(60 + 150 * t2)))
    return surf


@lru_cache(maxsize=8)
def _shaft_sprite(w: int, h: int, color: tuple[int, int, int]) -> pygame.Surface:
    """Soft diagonal light shaft, pre-multiplied for additive blitting."""
    low = pygame.Surface((48, 24), pygame.SRCALPHA)
    for y in range(24):
        for x in range(48):
            # slanted band, strongest in the middle, fading toward both edges
            s = (x - y * 0.7 - 6) / 26.0
            if 0 < s < 1:
                a = math.sin(s * math.pi) ** 1.8 * (0.35 + 0.65 * y / 23.0)
                if a > 0.01:
                    low.set_at((x, y), (int(color[0] * a), int(color[1] * a), int(color[2] * a), 255))
    return pygame.transform.smoothscale(low, (w, h))


def draw_light_shafts(surf: pygame.Surface, t: float, color=S.CYAN, intensity: int = 42,
                      origin: tuple[int, int] = (520, -26)) -> None:
    """Volumetric god-rays spilling from an off-screen source (P2)."""
    spr = _shaft_sprite(150, 250, color)
    base = max(4, min(60, intensity))
    for i, (dx, sway, scale) in enumerate(((-34, 5, 1.0), (42, -4, 0.85), (96, 6, 0.65))):
        flick = 0.82 + 0.18 * math.sin(t * 0.9 + i * 1.7)
        layer = spr.copy()
        layer.fill((int(base * flick),) * 3, special_flags=pygame.BLEND_RGB_MULT)
        w = int(150 * scale)
        if abs(w - 150) > 2:
            layer = pygame.transform.scale(layer, (w, 250))
        surf.blit(layer, (int(origin[0] - 60 + dx + math.sin(t * 0.21 + i) * sway),
                          int(origin[1])), special_flags=pygame.BLEND_RGB_ADD)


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


@lru_cache(maxsize=2)
def build_beacon_tower() -> pygame.Surface:
    """Hero lighthouse for the title screen: a lattice mast with a glass
    lamp room, service gallery, dishes and warm rim light.

    Drawn natively at 640x360 scale (78x88) so the silhouette reads as a real
    piece of hardware instead of the old 8-px block.  The animated lens,
    volumetric beam and light spill are added by :func:`draw_beacon`.
    """
    w, h = 78, 88
    surf = _new(w, h)
    cx = w // 2
    ground = h - 1
    ink = P.VOID[0]
    deep = P.VOID[1]
    dusk = P.VOID[2]
    dark = P.STEEL[1]
    mid = P.STEEL[3]
    lite = P.STEEL[4]
    warm = P.AMBER[3]
    hot = P.AMBER[4]

    # --- stepped foundation, hazard stripes, vents and bolts ---------------
    pygame.draw.rect(surf, deep, (7, 75, w - 14, 13))
    pygame.draw.rect(surf, dark, (7, 75, w - 14, 13), 1)
    pygame.draw.rect(surf, dusk, (12, 71, w - 24, 5))
    pygame.draw.rect(surf, dark, (12, 71, w - 24, 5), 1)
    for i, x in enumerate(range(9, w - 12, 8)):
        surf.fill(warm if i % 2 == 0 else P.STEEL[0], (x, 80, 4, 6))
    for vx in (14, w - 22):
        surf.fill(ink, (vx, 77, 8, 2))
        pygame.draw.line(surf, mid, (vx, 77), (vx + 7, 77))
        for by in range(82, 87, 2):
            surf.set_at((vx + 1, by), P.STEEL[2])
    pygame.draw.line(surf, ink, (4, ground), (w - 5, ground))

    # --- four splayed legs with cross bracing ------------------------------
    for x0, x1 in ((16, cx - 7), (26, cx - 4), (w - 17, cx + 6), (w - 27, cx + 3)):
        pygame.draw.line(surf, dark, (x0, 78), (x1, 37), 3)
        pygame.draw.line(surf, mid, (x0, 78), (x1, 37), 1)
    for y0, y1 in ((63, 74), (51, 63), (39, 51)):
        pygame.draw.line(surf, dark, (cx - 11, y0), (cx + 11, y1), 1)
        pygame.draw.line(surf, dark, (cx + 11, y0), (cx - 11, y1), 1)
    # warm rim on the inner faces, lit by the lamp above
    pygame.draw.line(surf, P.AMBER[2], (cx - 6, 74), (cx - 6, 41), 1)
    pygame.draw.line(surf, P.AMBER[1], (cx + 6, 74), (cx + 6, 41), 1)

    # --- service column, panels, ladder, windows and pipes ----------------
    column = [(cx - 5, 77), (cx - 5, 36), (cx - 3, 32), (cx + 3, 32), (cx + 5, 36), (cx + 5, 77)]
    pygame.draw.polygon(surf, deep, column)
    pygame.draw.lines(surf, dark, True, column, 1)
    pygame.draw.line(surf, P.AMBER[2], (cx - 5, 75), (cx - 4, 34), 1)
    pygame.draw.line(surf, lite, (cx + 4, 34), (cx + 4, 75), 1)
    for y in range(40, 74, 7):
        pygame.draw.line(surf, P.STEEL[0], (cx - 5, y), (cx + 5, y))
        surf.set_at((cx - 5, y), mid)
        surf.set_at((cx + 5, y), mid)
    # ladder with rungs
    pygame.draw.line(surf, mid, (cx - 2, 34), (cx - 2, 77))
    pygame.draw.line(surf, dark, (cx + 2, 34), (cx + 2, 77))
    for y in range(37, 77, 4):
        surf.set_at((cx - 1, y), P.STEEL[3])
        surf.set_at((cx, y), P.STEEL[2])
    # lit windows
    for wx, wy in ((cx - 4, 47), (cx + 1, 54), (cx - 4, 62), (cx + 1, 69)):
        surf.fill(P.AMBER[2], (wx, wy, 2, 2))
        surf.set_at((wx + 1, wy), hot)
        surf.set_at((wx, wy + 1), P.AMBER[1])
    # conduits hugging the column
    pygame.draw.line(surf, dark, (cx - 7, 44), (cx - 7, 76))
    pygame.draw.line(surf, dark, (cx + 7, 44), (cx + 7, 76))
    for y in (48, 58, 68):
        surf.set_at((cx - 7, y), mid)
        surf.set_at((cx + 7, y), mid)

    # --- gallery platform with railing and work lamps ---------------------
    pygame.draw.rect(surf, deep, (cx - 20, 32, 40, 4))
    pygame.draw.line(surf, mid, (cx - 20, 32), (cx + 19, 32))
    pygame.draw.line(surf, dark, (cx - 20, 35), (cx + 19, 35))
    for rx in (cx - 19, cx - 12, cx + 11, cx + 18):
        pygame.draw.line(surf, dark, (rx, 25), (rx, 32))
    pygame.draw.line(surf, mid, (cx - 20, 25), (cx + 19, 25))
    for lx in (cx - 15, cx + 13):
        surf.fill(hot, (lx, 34, 2, 1))
        blit_glow(surf, lx + 1, 34, 5, hot, 46)
    # warm ring where the lamp light washes the platform
    pygame.draw.line(surf, P.AMBER[3], (cx - 19, 25), (cx - 12, 25))

    # --- glass lamp room with mullions, reflector and lens ----------------
    pygame.draw.rect(surf, deep, (cx - 11, 13, 22, 17))
    # warm glass gradient, hottest through the middle where the lens sits
    for gy in range(14, 30):
        f = max(0.0, 1.0 - abs(gy - 21) / 8.0) ** 1.3
        surf.fill(P.mix(P.AMBER[1], P.AMBER[4], f), (cx - 10, gy, 20, 1))
    pygame.draw.rect(surf, dark, (cx - 11, 13, 22, 17), 1)
    pygame.draw.line(surf, mid, (cx - 11, 14), (cx + 10, 14))
    pygame.draw.line(surf, dark, (cx - 11, 28), (cx + 10, 28))
    for gx in (cx - 11, cx - 5, cx + 5, cx + 10):
        pygame.draw.line(surf, dark, (gx, 13), (gx, 30))
    # parabolic reflector and the lens stack
    pygame.draw.arc(surf, P.STEEL[4], (cx - 9, 14, 18, 14), 2.55, 6.25, 1)
    pygame.draw.circle(surf, P.AMBER[4], (cx, 21), 5)
    pygame.draw.circle(surf, P.AMBER[5], (cx, 21), 3)
    pygame.draw.ellipse(surf, P.AMBER[6], (cx - 1, 18, 3, 7), 1)
    surf.fill(P.AMBER[6], (cx - 1, 20, 2, 3))
    pygame.draw.circle(surf, (255, 252, 236), (cx, 21), 1)
    # glass specular highlights
    surf.set_at((cx - 7, 17), P.AMBER[4])
    surf.set_at((cx + 6, 19), P.AMBER[3])

    # --- roof cap, vents, dishes, mast and aviation light -----------------
    pygame.draw.rect(surf, deep, (cx - 15, 11, 30, 3))
    pygame.draw.line(surf, mid, (cx - 15, 11), (cx + 14, 11))
    pygame.draw.line(surf, dark, (cx - 15, 13), (cx + 14, 13))
    pygame.draw.polygon(surf, deep, [(cx - 12, 11), (cx + 11, 11), (cx + 6, 5), (cx - 7, 5)])
    pygame.draw.line(surf, mid, (cx - 7, 5), (cx + 6, 5))
    pygame.draw.line(surf, dark, (cx - 12, 11), (cx - 7, 5))
    pygame.draw.line(surf, dark, (cx + 11, 11), (cx + 6, 5))
    for vx in (cx - 10, cx - 3, cx + 4):
        surf.set_at((vx, 8), warm)
    # side dishes on angled feeds
    for dx, r in ((-10, 4), (8, 3)):
        pygame.draw.ellipse(surf, dark, (cx + dx - r, 4, r * 2, 5), 1)
        pygame.draw.line(surf, mid, (cx + dx, 5), (cx + dx, 10))
        surf.set_at((cx + dx, 4), P.STEEL[4])
    # mast, crossbar, aviation light
    pygame.draw.line(surf, mid, (cx, 5), (cx, 1))
    pygame.draw.line(surf, mid, (cx - 3, 3), (cx + 3, 3))
    pygame.draw.circle(surf, P.RED[4], (cx, 1), 1)
    blit_glow(surf, cx, 1, 6, P.RED[4], 80)
    # sagging cables from the cap
    pygame.draw.line(surf, P.STEEL[0], (cx - 15, 13), (cx - 20, 26))
    pygame.draw.line(surf, P.STEEL[0], (cx + 14, 13), (cx + 19, 26))
    pygame.draw.line(surf, P.STEEL[1], (cx - 20, 26), (cx - 19, 30))
    pygame.draw.line(surf, P.STEEL[1], (cx + 19, 26), (cx + 18, 30))

    # --- weathering: chipped paint and grime, never symmetric -------------
    rng = random.Random(97)
    for _ in range(90):
        x = rng.randrange(cx - 9, cx + 10)
        y = rng.randrange(34, 77)
        surf.set_at((x, y), dark if rng.random() < 0.55 else P.STEEL[0])
    for _ in range(26):
        x = rng.randrange(8, w - 8)
        y = rng.randrange(71, 80)
        surf.set_at((x, y), P.STEEL[0])
    return surf


@lru_cache(maxsize=32)
def _beacon_cone(height: int, half_top: int, shear: int = 0) -> pygame.Surface:
    """Pre-multiplied additive cone anchored at the lamp.

    The beam is a powerful shaft, not a flashlight spill: it keeps most of
    its strength along the whole column and has a hot white-hot core down
    the middle.  ``shear`` bends only the upper half sideways, so the foot
    of the beam never leaves the lamp.
    """
    height = max(8, int(height))
    half_top = max(8, int(half_top))
    shear = int(shear)
    # The glow continues well past the geometric cone so the beam dissolves
    # into the night instead of ending on a hard edge.
    span = int(round(half_top * 1.7))
    origin = span + abs(shear)
    w = span * 2 + 1
    surf = pygame.Surface((w, height))
    surf.fill((0, 0, 0))
    for y in range(height):
        u = y / (height - 1)
        half = max(2, int(half_top * (1.0 - u) ** 1.15))
        off = int(round(shear * (1.0 - u) ** 1.7))
        # A sustained column with a gentle swell through the middle; it does
        # not fade to nothing towards the top like a hand torch.
        vert = 0.40 + 0.60 * math.exp(-((u - 0.42) ** 2) / 0.20)
        for dx in range(-span, span + 1):
            d = abs(dx) / half
            i = vert * math.exp(-3.0 * d * d)
            if i < 0.003:
                continue
            core = max(0.0, 1.0 - d * 5.0)
            r = min(255, int(255 * i + 255 * core * i * 0.95))
            g = min(255, int(182 * i + 214 * core * i * 0.95))
            b = min(255, int(104 * i + 194 * core * i * 0.95))
            surf.set_at((origin + off + dx, y), (r, g, b))
    return surf


@lru_cache(maxsize=1)
def _beacon_layers(length: int) -> tuple[pygame.Surface, pygame.Surface, pygame.Surface]:
    """Pre-multiplied static beam layers: outer bloom, halo and hot core."""
    out = []
    for half_top, gain in ((176, 18), (112, 52), (46, 240)):
        layer = _beacon_cone(length, half_top).copy()
        layer.fill((gain, gain, gain), special_flags=pygame.BLEND_RGB_MULT)
        out.append(layer)
    return out[0], out[1], out[2]


@lru_cache(maxsize=1)
def _flare_streak() -> pygame.Surface:
    """Soft horizontal anamorphic streak around the beacon lamp."""
    w, h = 190, 11
    surf = pygame.Surface((w, h))
    surf.fill((0, 0, 0))
    for x in range(w):
        d = abs(x - w / 2) / (w / 2)
        fx = max(0.0, 1.0 - d) ** 3.4
        if fx <= 0.004:
            continue
        for y in range(h):
            vd = abs(y - h / 2) / (h / 2)
            f = fx * max(0.0, 1.0 - vd) ** 1.8
            if f > 0.004:
                surf.set_at((x, y), (min(255, int(255 * f)),
                                     min(255, int(178 * f)),
                                     min(255, int(98 * f))))
    return surf


def draw_beacon(surf: pygame.Surface, t: float, cx: float, ground_y: float,
                tower: pygame.Surface) -> None:
    """Draw the hero beacon: volumetric cone, light spill, motes and lens."""
    cx = int(cx)
    ground_y = int(ground_y)
    h = tower.get_height()
    lamp_y = ground_y - h + 21

    # Light pooling on the colony roof and across the air around the lamp.
    blit_glow(surf, cx, ground_y - 6, 150, P.AMBER[3], 16)
    blit_glow(surf, cx, lamp_y, 108, P.AMBER[4], 64)
    blit_glow(surf, cx, lamp_y, 42, P.AMBER[5], 130)
    blit_glow(surf, cx, lamp_y, 14, P.AMBER[6], 190)

    # The lighthouse is a fixed source: the beam does not sway, breathe or
    # flicker.  Three feathered layers blend it into the dark.
    length = max(8, lamp_y)
    bloom, halo, core = _beacon_layers(length)
    surf.blit(bloom, (cx - bloom.get_width() // 2, 0), special_flags=pygame.BLEND_RGB_ADD)
    surf.blit(halo, (cx - halo.get_width() // 2, 0), special_flags=pygame.BLEND_RGB_ADD)
    surf.blit(core, (cx - core.get_width() // 2, 0), special_flags=pygame.BLEND_RGB_ADD)

    # A handful of fixed dust motes suspended inside the shaft.
    rng = random.Random(404)
    for _ in range(18):
        ph = rng.random()
        y = lamp_y - int(ph * (lamp_y - 14))
        spread = max(1, int(44 * (1.0 - y / length) ** 1.15))
        x = cx + rng.randint(-spread, spread)
        b = rng.randint(80, 150)
        surf.fill((min(255, b + 50), b, int(b * 0.5)), (x, y, 1, 1),
                  special_flags=pygame.BLEND_RGB_ADD)

    # Tower body sits on top of the cone so its silhouette stays crisp.
    surf.blit(tower, (cx - tower.get_width() // 2, ground_y - h))

    # Fixed lens highlight and anamorphic streak.
    surf.fill((255, 255, 255), (cx, lamp_y - 1, 2, 3))
    streak = _flare_streak()
    st = streak.copy()
    st.fill((220, 220, 220), special_flags=pygame.BLEND_RGB_MULT)
    surf.blit(st, (cx - st.get_width() // 2, lamp_y - st.get_height() // 2),
              special_flags=pygame.BLEND_RGB_ADD)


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


# ---------------------------------------------------------------------------
# Title wordmark
# ---------------------------------------------------------------------------

_TITLE_TEXT = "ЭХО-7"
_TITLE_SCALE = 6  # kept for backwards compatibility: vertical scale
_TITLE_SCALE_X = 7
_TITLE_SCALE_Y = 6
_TITLE_DEPTH = 4
_TITLE_MARGIN = 4
_TITLE_MARGIN_TOP = 2
_TITLE_MARGIN_BOTTOM = 4
# One letter lights up per ~0.12 s; then the wordmark rests for close to
# four seconds before the sweep starts again.
_TITLE_SWEEP = 0.62
_TITLE_PAUSE = 3.9


def _logo_ramp(gy: int, flash: bool) -> tuple[int, int, int]:
    """Vertical bevel for one glyph row: hot at the top, deep amber below."""
    u = gy / (font.GLYPH_H - 1)
    if flash:
        top, mid, bot = (255, 252, 236), (255, 230, 168), (247, 190, 104)
    else:
        top, mid, bot = (255, 224, 142), (255, 176, 70), (224, 118, 36)
    return P.mix(top, mid, u / 0.5) if u < 0.5 else P.mix(mid, bot, (u - 0.5) / 0.5)


def _logo_extrusion_color(depth: int) -> tuple[int, int, int]:
    """Dark warm 2.5D side face: amber shadow shifting toward dark steel."""
    if depth <= 1:
        return P.AMBER[2]
    if depth == 2:
        return P.mix(P.AMBER[2], P.AMBER[1], 0.45)
    if depth == 3:
        return P.AMBER[1]
    return P.mix(P.AMBER[1], P.STEEL[1], 0.55)


@lru_cache(maxsize=1)
def _title_logo_letters() -> tuple[tuple[pygame.Surface, pygame.Surface], ...]:
    """Per-letter wordmark: wide bevelled face, warm 2.5D side, no ink ring."""
    sx = _TITLE_SCALE_X
    sy = _TITLE_SCALE_Y
    depth = _TITLE_DEPTH
    margin_x = _TITLE_MARGIN
    margin_top = _TITLE_MARGIN_TOP
    margin_bottom = _TITLE_MARGIN_BOTTOM
    cell_w = font.GLYPH_W * sx
    cell_h = font.GLYPH_H * sy
    surf_w = cell_w + margin_x * 2
    surf_h = cell_h + margin_top + margin_bottom
    letters: list[tuple[pygame.Surface, pygame.Surface]] = []
    for ch in _TITLE_TEXT:
        grid = font.GLYPHS.get(ch)
        if grid is None:
            continue
        lit: set[tuple[int, int]] = set()
        for gy, row in enumerate(grid):
            for gx, bit in enumerate(row):
                if bit != "1":
                    continue
                for yy in range(gy * sy, (gy + 1) * sy):
                    for xx in range(gx * sx, (gx + 1) * sx):
                        lit.add((xx, yy))

        base = _new(surf_w, surf_h)
        flash = _new(surf_w, surf_h)
        # 2.5D extrusion down-right first; the face overwrites any overlap.
        for d in range(depth, 0, -1):
            col = _logo_extrusion_color(d)
            for xx, yy in lit:
                ex = margin_x + xx + d
                ey = margin_top + yy + d
                if 0 <= ex < surf_w and 0 <= ey < surf_h:
                    base.set_at((ex, ey), col)
                    bright = P.mix(col, P.AMBER[4], 0.45 if d == 1 else 0.22)
                    flash.set_at((ex, ey), bright)
        # Face: vertical ramp plus lit top/left bevel and shaded lower/right.
        for xx, yy in lit:
            gy = yy // sy
            col_b = _logo_ramp(gy, False)
            col_f = _logo_ramp(gy, True)
            top = ((xx, yy - 1) not in lit) or ((xx, yy - 2) not in lit)
            left = ((xx - 1, yy) not in lit) or ((xx - 2, yy) not in lit)
            bottom = ((xx, yy + 1) not in lit) or ((xx, yy + 2) not in lit)
            right = ((xx + 1, yy) not in lit) or ((xx + 2, yy) not in lit)
            if top or left:
                col_b = P.mix(col_b, P.AMBER[6], 0.72 if top else 0.58)
                col_f = P.mix(col_f, (255, 255, 242), 0.80)
            elif bottom or right:
                col_b = P.mix(col_b, P.AMBER[2], 0.64)
                col_f = P.mix(col_f, P.AMBER[3], 0.52)
            px = margin_x + xx
            py = margin_top + yy
            base.set_at((px, py), col_b)
            flash.set_at((px, py), col_f)
        letters.append((base, flash))
    return tuple(letters)


def draw_title_logo(surf: pygame.Surface, t: float, cx: float, y: int = 48) -> None:
    """Draw the wordmark with a quick left-to-right bevel shimmer.

    One letter flashes per ~0.12 s, then the logo rests for ~4 s before the
    sweep repeats.
    """
    letters = _title_logo_letters()
    advance = (font.GLYPH_W + font.SPACING) * _TITLE_SCALE_X
    cell_w = font.GLYPH_W * _TITLE_SCALE_X
    total_w = (len(letters) - 1) * advance + cell_w
    x0 = int(round(cx)) - total_w // 2
    blit_glow(surf, cx, y + 28, 140, P.AMBER[3], 24)
    sweep, pause = _TITLE_SWEEP, _TITLE_PAUSE
    ph = t % (sweep + pause)
    for i, (base, flash) in enumerate(letters):
        lx = x0 + i * advance - _TITLE_MARGIN
        surf.blit(base, (lx, y))
        if ph < sweep:
            p = (ph / sweep) * len(letters) - i
            if 0.0 <= p <= 1.0:
                k = math.sin(math.pi * p)
                flash.set_alpha(int(255 * k))
                surf.blit(flash, (lx, y))
                blit_glow(surf, lx + base.get_width() // 2, y + base.get_height() // 2,
                          30, P.AMBER[4], int(85 * k))
