"""Procedural pixel-art backdrops for staged cutscenes (FR-4).

Six visual families inspired by the reference mood boards are generated
entirely in code at a compact internal resolution of 320x180 and enlarged
x2 with nearest-neighbour sampling to 640x360.  Every colour is drawn from
the project palette (``game.palette``) or a mix of two palette colours.

The renderer is layered like a matte painting rather than being quantised
through one full-screen dithering pass: a deep gradient sky, nebula/dust
fields, luminous cores, crisp pixel stars and foreground silhouettes.  Each
pixel is built from palette ramp mixes, so there is no full-frame Bayer
checkerboard pattern; fine grain and detail are painted locally.

Nothing here reads files or imports scenes, so the module stays safe for
headless tests and asset-free builds.
"""
from __future__ import annotations

import math
import random
from functools import lru_cache

import pygame

from . import palette as P
from . import settings as S

# ---------------------------------------------------------------------------
# Public tables
# ---------------------------------------------------------------------------

FAMILIES: tuple[str, ...] = (
    "deep_field",
    "spiral",
    "nebula_eye",
    "ember_clouds",
    "accretion_disk",
    "eclipse",
)

FALLBACK_FAMILY = "deep_field"

# Base family for a staged shot when no explicit scene key is supplied.
DEFAULT_BACKDROP_BY_SHOT: dict[str, str] = {
    "launch": "deep_field",
    "swarm": "spiral",
    "sweep": "spiral",
    "warning": "accretion_disk",
    "harvester": "ember_clouds",
    "shepherd": "eclipse",
    "archive": "nebula_eye",
    "beacon": "eclipse",
    "aftermath": "ember_clouds",
    "debris": "ember_clouds",
    "boss_defeat": "eclipse",
    "shards": "nebula_eye",
    "ending_true": "eclipse",
    "ending_duty": "spiral",
    "silence": "accretion_disk",
}

DEFAULT_BACKDROP_SEED = 1

# Explicit campaign keys used by app.py: key -> (family, seed).
SCENE_BACKDROPS: dict[str, tuple[str, int]] = {
    "prologue": ("deep_field", 101),
    **{f"intro:{n}": cfg for n, cfg in {
        1: ("deep_field", 102),
        2: ("spiral", 201),
        3: ("accretion_disk", 301),
        4: ("ember_clouds", 401),
        5: ("nebula_eye", 501),
        6: ("deep_field", 103),
        7: ("spiral", 202),
        8: ("ember_clouds", 402),
        9: ("accretion_disk", 302),
        10: ("nebula_eye", 502),
        11: ("eclipse", 601),
        12: ("eclipse", 602),
    }.items()},
    **{f"outro:{n}": cfg for n, cfg in {
        1: ("ember_clouds", 411),
        2: ("deep_field", 111),
        3: ("spiral", 211),
        4: ("eclipse", 611),
        5: ("nebula_eye", 511),
        6: ("spiral", 212),
        7: ("ember_clouds", 412),
        8: ("nebula_eye", 512),
        9: ("accretion_disk", 311),
        10: ("deep_field", 112),
        11: ("nebula_eye", 513),
    }.items()},
    "boss:harvester": ("eclipse", 620),
    "boss:shepherd": ("eclipse", 621),
    "day:1": ("eclipse", 630),
    "day:2": ("spiral", 230),
    "day:3": ("ember_clouds", 430),
    "ending:true": ("eclipse", 640),
    "ending:duty": ("spiral", 650),
    "ending:silence": ("accretion_disk", 660),
}


def family_for_shot(shot: str) -> str:
    """Return the family matched to a cutscene ``shot`` (safe fallback)."""
    return DEFAULT_BACKDROP_BY_SHOT.get(shot, FALLBACK_FAMILY)


def backdrop_for_shot(shot: str, seed: int | None = None) -> tuple[str, int]:
    return family_for_shot(shot), (DEFAULT_BACKDROP_SEED if seed is None else int(seed))


def scene_backdrop(key: str) -> tuple[str, int]:
    """Resolve an app-level scene key to ``(family, seed)``."""
    return SCENE_BACKDROPS.get(key, (FALLBACK_FAMILY, DEFAULT_BACKDROP_SEED))


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

W, H = 320, 180
SCALE = 2

Color = tuple[int, int, int]


def _mix(a, b, t: float) -> Color:
    """Fast palette-colour mix (same linear blend as ``palette.mix``)."""
    if t <= 0.0:
        return (int(a[0]), int(a[1]), int(a[2]))
    if t >= 1.0:
        return (int(b[0]), int(b[1]), int(b[2]))
    inv = 1.0 - t
    r = int(a[0] * inv + b[0] * t + 0.5)
    g = int(a[1] * inv + b[1] * t + 0.5)
    bl = int(a[2] * inv + b[2] * t + 0.5)
    if r > 255:
        r = 255
    elif r < 0:
        r = 0
    if g > 255:
        g = 255
    elif g < 0:
        g = 0
    if bl > 255:
        bl = 255
    elif bl < 0:
        bl = 0
    return (r, g, bl)


def _clamp01(value: float) -> float:
    return 0.0 if value <= 0.0 else (1.0 if value >= 1.0 else value)


def _smoothstep(a: float, b: float, value: float) -> float:
    if a == b:
        return 1.0 if value >= b else 0.0
    if b < a:
        return 1.0 - _smoothstep(b, a, value)
    t = _clamp01((value - a) / (b - a))
    return t * t * (3.0 - 2.0 * t)


def _hash01(ix: int, iy: int, seed: int) -> float:
    n = (ix * 374761393 + iy * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFFFFFF) / 4294967295.0


def _value_noise(x: float, y: float, seed: int) -> float:
    ix = math.floor(x)
    iy = math.floor(y)
    fx = x - ix
    fy = y - iy
    u = fx * fx * (3.0 - 2.0 * fx)
    v = fy * fy * (3.0 - 2.0 * fy)
    a = _hash01(ix, iy, seed)
    b = _hash01(ix + 1, iy, seed)
    c = _hash01(ix, iy + 1, seed)
    d = _hash01(ix + 1, iy + 1, seed)
    top = a + (b - a) * u
    bottom = c + (d - c) * u
    return top + (bottom - top) * v


def _fbm(x: float, y: float, seed: int, scale_x: float, scale_y: float,
         octaves: int = 3, gain: float = 0.5) -> float:
    total = 0.0
    amp = 1.0
    norm = 0.0
    fx = x / max(0.001, scale_x)
    fy = y / max(0.001, scale_y)
    for octave in range(octaves):
        total += _value_noise(fx, fy, seed + octave * 1013) * amp
        norm += amp
        amp *= gain
        fx *= 2.0
        fy *= 2.0
    return total / max(0.0001, norm)


def _fbm_grid(seed: int, scale_x: float, scale_y: float,
              octaves: int = 3, gain: float = 0.5) -> list[list[float]]:
    """Fractal noise on the pixel grid, evaluated at half resolution and
    bilinearly expanded (noise fields are low-frequency and smooth)."""
    cw = W // 2 + 2
    ch = H // 2 + 2
    coarse = [
        [
            _fbm(cx * 2, cy * 2, seed, scale_x, scale_y, octaves, gain)
            for cx in range(cw)
        ]
        for cy in range(ch)
    ]
    out: list[list[float]] = []
    last_row = coarse[-1]
    for y in range(H):
        cy = y >> 1
        fy = 0.5 if (y & 1) else 0.0
        r0 = coarse[cy]
        r1 = coarse[cy + 1] if cy + 1 < ch else last_row
        row = [0.0] * W
        for x in range(W):
            cx = x >> 1
            top = r0[cx]
            bot = r1[cx]
            if x & 1:
                top = (top + r0[cx + 1]) * 0.5
                bot = (bot + r1[cx + 1]) * 0.5
            row[x] = top + (bot - top) * fy
        out.append(row)
    return out


def _in_bounds(x: int, y: int) -> bool:
    return 0 <= x < W and 0 <= y < H


def _put(surface: pygame.Surface, x: int, y: int, color) -> None:
    if 0 <= x < W and 0 <= y < H:
        surface.set_at((x, y), color)


def _fill_ellipse(surface: pygame.Surface, cx: float, cy: float,
                  rx: float, ry: float, angle: float, color,
                  alpha: float = 1.0) -> None:
    """Draw a crisp rotated ellipse, optionally blended over the surface."""
    if rx <= 0.0 or ry <= 0.0 or alpha <= 0.0:
        return
    ca, sa = math.cos(angle), math.sin(angle)
    ex = abs(rx * ca) + abs(ry * sa)
    ey = abs(rx * sa) + abs(ry * ca)
    x0 = max(0, int(cx - ex) - 1)
    x1 = min(W - 1, int(cx + ex) + 1)
    y0 = max(0, int(cy - ey) - 1)
    y1 = min(H - 1, int(cy + ey) + 1)
    inv_rx2 = 1.0 / (rx * rx)
    inv_ry2 = 1.0 / (ry * ry)
    a = _clamp01(alpha)
    for py in range(y0, y1 + 1):
        dy = py - cy
        for px in range(x0, x1 + 1):
            dx = px - cx
            xr = dx * ca + dy * sa
            yr = -dx * sa + dy * ca
            if xr * xr * inv_rx2 + yr * yr * inv_ry2 <= 1.0:
                if a >= 1.0:
                    surface.set_at((px, py), color)
                else:
                    old = surface.get_at((px, py))
                    surface.set_at((px, py), _mix(old, color, a))


def _blend_pixel(surface: pygame.Surface, x: int, y: int, color,
                 alpha: float = 1.0) -> None:
    if not _in_bounds(x, y):
        return
    if alpha >= 1.0:
        surface.set_at((x, y), color)
    else:
        old = surface.get_at((x, y))
        surface.set_at((x, y), _mix(old, color, _clamp01(alpha)))


def _draw_glint(surface: pygame.Surface, x: int, y: int, length: int,
                core, ray, dim_ray=None, diagonal: int = 0,
                halo_color=None, halo_radius: int = 0) -> None:
    """A crisp pixel-art four-point star glint with an optional soft halo."""
    if halo_color is not None and halo_radius > 0:
        _fill_ellipse(surface, x, y, halo_radius, halo_radius, 0.0,
                      halo_color, 0.18)
        _fill_ellipse(surface, x, y, halo_radius * 0.55, halo_radius * 0.55,
                      0.0, halo_color, 0.28)
    if dim_ray is None:
        dim_ray = ray
    for d in range(-length, length + 1):
        ad = abs(d)
        if ad == 0:
            continue
        col = core if ad <= 1 else (ray if ad <= max(2, length - 2) else dim_ray)
        _put(surface, x + d, y, col)
        col_v = core if ad <= 1 else (ray if ad <= max(2, length - 2) else dim_ray)
        _put(surface, x, y + d, col_v)
    _put(surface, x, y, core)
    if diagonal:
        for d in range(1, diagonal + 1):
            _put(surface, x + d, y + d, dim_ray)
            _put(surface, x - d, y - d, dim_ray)
            _put(surface, x + d, y - d, dim_ray)
            _put(surface, x - d, y + d, dim_ray)


def _scatter_stars(surface: pygame.Surface, rng: random.Random, count: int,
                   y0: int = 16, y1: int = 146, colors=None,
                   reject=None, size_chance: float = 0.06) -> None:
    """Scatter crisp 1-2 px stars, optionally rejecting covered zones."""
    if colors is None:
        colors = (
            P.STEEL[2], P.STEEL[2], P.STEEL[3], P.STEEL[3],
            P.STEEL[4], P.STEEL[4], P.STEEL[5], P.CYAN[3],
            P.CYAN[4], P.AMBER[3], P.AMBER[4], P.TEAL[3],
            P.VIOLET[3], P.RED[3], P.STEEL[6],
        )
    placed = 0
    attempts = 0
    limit = count * 12
    while placed < count and attempts < limit:
        attempts += 1
        x = rng.randrange(2, W - 2)
        y = rng.randrange(y0, y1)
        if reject is not None and reject(x, y):
            continue
        col = rng.choice(colors)
        if rng.random() < size_chance:
            _put(surface, x, y, col)
            _put(surface, x + 1, y, col)
            if rng.random() < 0.4:
                _put(surface, x, y - 1, col)
        elif rng.random() < 0.10:
            _put(surface, x, y, P.STEEL[5] if rng.random() < 0.5 else col)
        else:
            _put(surface, x, y, col)
        placed += 1


def _draw_far_galaxy(surface: pygame.Surface, rng: random.Random,
                     x: float, y: float, rx: float, ry: float,
                     angle: float, kind: str | None = None) -> None:
    """Small distant galaxy: warm elliptical, blue spiral, red smudge or streak."""
    if kind is None:
        kind = rng.choice(("warm", "warm", "cool", "cool", "red", "streak"))
    if kind == "warm":
        outer = _mix(P.AMBER[1], P.AMBER[2], rng.uniform(0.25, 0.85))
        mid = _mix(P.AMBER[2], P.AMBER[4], rng.uniform(0.35, 0.9))
        core = P.AMBER[5] if rng.random() < 0.6 else P.AMBER[6]
        _fill_ellipse(surface, x, y, rx, ry, angle, outer, 0.78)
        _fill_ellipse(surface, x, y, rx * 0.62, ry * 0.62, angle, mid, 0.92)
        if rx >= 2.0:
            _fill_ellipse(surface, x, y, max(0.8, rx * 0.26),
                          max(0.7, ry * 0.26), angle, core, 0.98)
            _put(surface, int(round(x)), int(round(y)), core)
        else:
            _put(surface, int(round(x)), int(round(y)), core)
    elif kind == "cool":
        ca, sa = math.cos(angle), math.sin(angle)
        outer = _mix(P.STEEL[1], P.VIOLET[2], rng.uniform(0.3, 0.7))
        arm_col = _mix(P.STEEL[3], P.CYAN[3], rng.uniform(0.15, 0.55))
        core = P.STEEL[6] if rng.random() < 0.7 else _mix(P.STEEL[6], P.CYAN[4], 0.4)
        _fill_ellipse(surface, x, y, rx, ry, angle, outer, 0.72)
        # Suggestion of two spiral arms: small offset smudges along the minor axis.
        off = max(1.0, ry * 0.55)
        for sign in (-1.0, 1.0):
            ax = x - sa * off * sign + ca * rx * 0.18 * sign
            ay = y + ca * off * sign + sa * rx * 0.18 * sign
            col = _mix(arm_col, P.VIOLET[3], 0.25 if sign > 0 else 0.0)
            _fill_ellipse(surface, ax, ay, max(1.0, rx * 0.52),
                          max(0.8, ry * 0.36), angle + sign * 0.5,
                          col, 0.88)
        _put(surface, int(round(x)), int(round(y)), core)
        if rx >= 2.5:
            _put(surface, int(round(x)) + 1, int(round(y)), core)
    elif kind == "red":
        outer = _mix(P.RED[1], P.MAGENTA[1], rng.uniform(0.2, 0.7))
        mid = _mix(P.RED[3], P.MAGENTA[3], rng.uniform(0.15, 0.6))
        core = P.MAGENTA[4] if rng.random() < 0.55 else P.AMBER[4]
        _fill_ellipse(surface, x, y, rx * 0.9, ry * 0.8, angle, outer, 0.74)
        _fill_ellipse(surface, x, y, rx * 0.5, ry * 0.45, angle, mid, 0.9)
        _put(surface, int(round(x)), int(round(y)), core)
    else:  # elongated streak / edge-on galaxy
        base = rng.choice((P.STEEL[2], P.AMBER[1], P.AMBER[2], P.STEEL[1]))
        core = rng.choice((P.STEEL[5], P.AMBER[4], P.CYAN[3], P.STEEL[4]))
        _fill_ellipse(surface, x, y, rx * 1.7, max(0.6, ry * 0.34),
                      angle, base, 0.82)
        _fill_ellipse(surface, x, y, max(0.9, rx * 0.8), max(0.6, ry * 0.24),
                      angle, core, 0.88)


def _apply_frame_lighting(surface: pygame.Surface) -> None:
    """Vignette and readability bands for the caption/dialogue edges."""
    # Internal coordinates: final y = internal y * 2.  Top readability strip
    # is final y < 26 (internal y < 13); dialogue zone starts at final y=300
    # (internal y=150).
    for y in range(H):
        if y < 14:
            vf = 0.14 + 0.56 * _smoothstep(0.0, 14.0, float(y))
        elif y >= 132:
            # Ramp into darkness before the dialogue box; below y=150 the
            # brightest possible pixel stays well under luma 120.
            vf = 1.0 - 0.74 * _smoothstep(132.0, 149.0, float(y))
            if y > 149:
                vf *= 1.0 - 0.58 * _smoothstep(149.0, 180.0, float(y))
        else:
            vf = 1.0
        ny = (y - H * 0.5) / (H * 0.5)
        for x in range(W):
            nx = (x - W * 0.5) / (W * 0.5)
            # Soft rounded vignette; never a flat grey wash.
            corner = _smoothstep(0.58, 1.22, math.hypot(nx * 0.92, ny * 0.82))
            f = vf * (1.0 - 0.22 * corner)
            if f >= 0.999:
                continue
            r, g, b, _ = surface.get_at((x, y))
            surface.set_at((x, y), (
                P.clamp8(r * f),
                P.clamp8(g * f),
                P.clamp8(b * f),
            ))


def _new_surface() -> pygame.Surface:
    return pygame.Surface((W, H))


# ---------------------------------------------------------------------------
# 1. Deep field (fon1) — almost-black indigo with dozens of distant galaxies
# ---------------------------------------------------------------------------

def _build_deep_field(rng: random.Random) -> pygame.Surface:
    seed = rng.randrange(1 << 30)
    haze = _fbm_grid(seed, 92.0, 58.0, 3)
    lane_phase = rng.uniform(0.0, math.tau)
    surf = _new_surface()
    setp = surf.set_at

    for y in range(H):
        nrow = haze[y]
        for x in range(W):
            n = nrow[x]
            base_t = _clamp01(0.16 + 0.34 * (y / H) + (n - 0.5) * 0.55)
            col = _mix(P.VOID[0], P.VOID[1], 0.35 + 0.55 * base_t)
            # Large violet-indigo and faint teal veils.
            violet = _clamp01((n - 0.50) * 2.4)
            col = _mix(col, P.VIOLET[1], violet * 0.34)
            teal = _clamp01((0.46 - n) * 2.2)
            col = _mix(col, P.TEAL[0], teal * 0.30)
            # Dark diagonal dust lane, kept subtle so the field stays deep.
            lane_y = 66.0 - 0.16 * (x - W * 0.35) + 11.0 * math.sin(
                x * 0.019 + lane_phase
            )
            lane = math.exp(-((y - lane_y) / 19.0) ** 2)
            col = _mix(col, P.VOID[0], 0.42 * lane)
            setp((x, y), col)

    # Faint dust of background stars, then foreground galaxies on top.
    _scatter_stars(surf, rng, 300, y0=15, y1=146, size_chance=0.03)
    _scatter_stars(
        surf, rng, 110, y0=15, y1=146,
        colors=(P.STEEL[2], P.STEEL[3], P.STEEL[4], P.TEAL[3],
                P.VIOLET[3], P.AMBER[3], P.RED[3]),
        size_chance=0.02,
    )

    # 58-72 distant galaxies of mixed scale, shape and colour.
    galaxy_count = rng.randint(58, 72)
    for i in range(galaxy_count):
        x = rng.uniform(8.0, W - 8.0)
        y = rng.uniform(17.0, H - 34.0)
        level = i / galaxy_count
        if level < 0.42:
            rx = rng.uniform(0.8, 2.1)
            ry = rng.uniform(0.6, 1.4)
            alpha_scale = 0.75
        elif level < 0.82:
            rx = rng.uniform(2.1, 5.0)
            ry = rng.uniform(1.2, 3.1)
            alpha_scale = 0.95
        else:
            rx = rng.uniform(4.6, 8.6)
            ry = rng.uniform(2.2, 4.6)
            alpha_scale = 1.0
        angle = rng.uniform(0.0, math.tau)
        kind = rng.choice((
            "warm", "warm", "warm", "cool", "cool", "red", "streak", "streak",
        ))
        _draw_far_galaxy(surf, rng, x, y, rx, ry, angle, kind)
        if alpha_scale < 1.0:
            pass

    # A few larger, more detailed anchor galaxies (warm lens + cool spiral).
    anchors = [
        (rng.uniform(36.0, 110.0), rng.uniform(44.0, 112.0), "warm", 10.0, 4.4, -0.45),
        (rng.uniform(205.0, 286.0), rng.uniform(34.0, 96.0), "cool", 9.0, 3.8, 0.55),
        (rng.uniform(80.0, 240.0), rng.uniform(80.0, 126.0), "red", 6.4, 2.8, 0.25),
    ]
    for ax, ay, kind, rx, ry, ang in anchors:
        _draw_far_galaxy(surf, rng, ax, ay, rx, ry, ang, kind)
        # Inner highlight for the anchor galaxies.
        if kind == "warm":
            _fill_ellipse(surf, ax, ay, rx * 0.34, ry * 0.34, ang,
                          P.AMBER[6], 0.95)
        elif kind == "cool":
            _put(surf, int(ax), int(ay), P.STEEL[6])
            _put(surf, int(ax) + 1, int(ay), P.STEEL[5])
        else:
            _put(surf, int(ax), int(ay), P.MAGENTA[4])

    # 1-2 bright foreground stars with long four-ray glints.
    stars = [
        (rng.uniform(46.0, 132.0), rng.uniform(30.0, 122.0), 9,
         P.STEEL[6], P.CYAN[4], P.CYAN[3], P.CYAN[2], 9, 3),
        (rng.uniform(190.0, 282.0), rng.uniform(28.0, 116.0), 7,
         P.AMBER[6], P.AMBER[5], P.AMBER[4], P.AMBER[2], 8, 2),
    ]
    for x, y, length, core, ray, dim, halo, hr, diag in stars:
        _draw_glint(surf, int(x), int(y), length, core, ray, dim,
                    diagonal=diag, halo_color=halo, halo_radius=hr)

    _apply_frame_lighting(surf)
    return surf


# ---------------------------------------------------------------------------
# 2. Spiral (fon2) — big diagonal blue-violet galaxy with golden core
# ---------------------------------------------------------------------------

def _build_spiral(rng: random.Random) -> pygame.Surface:
    seed = rng.randrange(1 << 30)
    noise = _fbm_grid(seed, 48.0, 32.0, 3)
    cx = rng.uniform(148.0, 172.0)
    cy = rng.uniform(70.0, 84.0)
    tilt = rng.uniform(0.46, 0.68)
    rx = rng.uniform(116.0, 130.0)
    ry = rng.uniform(45.0, 55.0)
    arms = rng.choice((2, 2, 2, 3))
    twist = rng.uniform(5.6, 8.0)
    phase = rng.uniform(0.0, math.tau)
    ct, st = math.cos(tilt), math.sin(tilt)
    corner_col = _mix(P.VOID[2], P.VIOLET[1], 0.55)
    outer_a = _mix(P.STEEL[2], P.VIOLET[3], 0.55)
    outer_b = _mix(P.STEEL[3], P.VIOLET[4], 0.45)
    warm_arm_col = _mix(P.AMBER[3], P.STEEL[4], 0.42)
    core_white = _mix(P.AMBER[6], P.STEEL[6], 0.45)
    dust_base = _mix(P.VOID[0], P.AMBER[0], 0.48)

    surf = _new_surface()
    setp = surf.set_at

    for y in range(H):
        nrow = noise[y]
        for x in range(W):
            dx = x - cx
            dy = y - cy
            n = nrow[x]
            col = _mix(P.VOID[0], P.VOID[1], 0.32 + 0.25 * (y / H) + 0.25 * (n - 0.5))
            # Subtle cold outer haze in the corners.
            corner_haze = _clamp01((n - 0.45) * 1.8)
            col = _mix(col, corner_col, corner_haze * 0.28)

            xr = dx * ct + dy * st
            yr = -dx * st + dy * ct
            nx = xr / rx
            ny = yr / ry
            r = math.hypot(nx, ny)
            if r < 1.62:
                theta = math.atan2(ny, nx)
                lr = math.log(r + 0.11)
                ang = arms * theta - twist * lr + phase + (n - 0.5) * 1.7
                arm = 0.5 + 0.5 * math.cos(ang)
                arm_pow = arm ** 1.75
                lane = 0.5 + 0.5 * math.cos(ang - 0.80 + (n - 0.5) * 0.8)
                radial_cut = 1.0 - _smoothstep(1.04, 1.62, r)
                disk_env = math.exp(-r * 1.08) * radial_cut
                clump = _clamp01((n - 0.30) * 1.9)

                # Spiral arm colours: vivid violet-blue outer, steel/cyan
                # star clouds, golden inner arms wrapping the bulge.
                outer_base = _mix(outer_a, outer_b,
                                  _clamp01(arm_pow * 0.9 + 0.22 * n))
                outer_base = _mix(outer_base, P.STEEL[3], 0.38 * arm_pow)
                outer_base = _mix(outer_base, P.STEEL[4],
                                  0.42 * _clamp01(arm_pow * 1.5 - 0.52) * clump)
                outer_base = _mix(outer_base, P.CYAN[3],
                                  0.32 * _clamp01((arm_pow - 0.35) * 1.8)
                                  * math.exp(-r * 0.75) * clump)
                outer_base = _mix(outer_base, P.VIOLET[4],
                                  0.28 * _clamp01((arm_pow - 0.55) * 2.0)
                                  * _clamp01(r * 1.1) * (1.0 - clump * 0.5))
                arm_col = outer_base
                warm = math.exp(-((r / 0.42) ** 1.55))
                arm_col = _mix(arm_col, warm_arm_col, warm * 0.62)

                disk_amt = _clamp01(disk_env * (0.24 + 1.75 * arm_pow
                                                * (0.50 + 0.70 * n)) * 1.26)
                col = _mix(col, arm_col, disk_amt)

                # Warm bulge glow and hot white-gold core.
                bulge_glow = math.exp(-((r / 0.38) ** 1.65)) * (0.58 + 0.42 * n)
                glow_col = _mix(P.AMBER[2], P.AMBER[4], _clamp01(0.16 + bulge_glow * 0.84))
                col = _mix(col, glow_col, _clamp01(bulge_glow * 0.78))

                # Dark brown dust lanes wind between the arms.
                dust_amt = (lane ** 2.5) * (0.50 + 0.72 * n) * radial_cut
                dust_amt *= _smoothstep(0.08, 0.28, r)
                dust_amt *= 1.0 - math.exp(-((r / 0.19) ** 2))
                col = _mix(col, dust_base, _clamp01(dust_amt * 0.92))

                # Luminous nucleus.
                core = math.exp(-((r / 0.135) ** 2))
                if core > 0.008:
                    core_col = _mix(P.AMBER[5], P.AMBER[6], _clamp01(core * 1.55))
                    core_col = _mix(core_col, core_white,
                                    _clamp01(core * 1.65 - 0.25))
                    col = _mix(col, core_col, _clamp01(core * 1.35))

                # Warm-pink star-forming tint on some arm crests.
                hii = max(0.0, math.sin(arms * theta * 1.8 + r * 24.0 + phase * 1.3) - 0.80)
                if hii > 0.0 and arm_pow > 0.35 and r > 0.28:
                    col = _mix(col, P.RED[3], _clamp01(hii * 2.2 * arm_pow * 0.35))
            setp((x, y), col)

    # --- Depth layers over the field -------------------------------------
    dust_layer = pygame.Surface((W, H), pygame.SRCALPHA)
    dust_col = (*_mix(P.VOID[0], P.AMBER[0], 0.48), 70)
    fine_dust = (*_mix(P.VOID[0], P.VIOLET[1], 0.42), 42)
    for branch in range(arms):
        for strand, (offset, width, col) in enumerate((
            (0.0, 2, dust_col),
            (0.22, 1, fine_dust),
        )):
            for pass_no in range(2):
                pts = []
                r0 = 0.13 + strand * 0.06
                steps = 34
                for step in range(steps + 1):
                    rr = r0 + (0.92 - r0) * (step / steps)
                    theta = (
                        math.tau * branch
                        + twist * math.log(rr + 0.11)
                        - phase + 0.76
                    ) / arms + offset + pass_no * 0.05
                    nxx = rr * math.cos(theta)
                    nyy = rr * math.sin(theta)
                    xr = nxx * rx
                    yr = nyy * ry
                    px = cx + xr * ct - yr * st
                    py = cy + xr * st + yr * ct
                    pts.append((int(px), int(py)))
                if len(pts) >= 2:
                    pygame.draw.lines(dust_layer, col, False, pts, width)
    surf.blit(dust_layer, (0, 0))

    # Clumpy dust knots and bright star-forming clouds along the arms.
    for i in range(120):
        rr = rng.uniform(0.18, 1.02)
        branch = rng.randrange(arms)
        theta = (
            math.tau * branch
            + twist * math.log(rr + 0.11)
            - phase
        ) / arms + rng.uniform(-0.15, 0.15)
        nxx = rr * math.cos(theta)
        nyy = rr * math.sin(theta)
        xr = nxx * rx
        yr = nyy * ry
        px = cx + xr * ct - yr * st + rng.uniform(-2.0, 2.0)
        py = cy + xr * st + yr * ct + rng.uniform(-2.0, 2.0)
        if i % 5 == 0:
            # Clumpy dark dust smudge.
            dust_rgb = _mix(P.VOID[0], P.AMBER[0], 0.46)
            _blend_pixel(surf, int(px), int(py), dust_rgb, 0.42)
            if rng.random() < 0.55:
                _blend_pixel(surf, int(px) + rng.randint(-1, 1), int(py) + 1,
                             dust_rgb, 0.30)
        elif i % 4 == 0:
            # Pink/red HII knot.
            col = rng.choice((P.MAGENTA[4], P.RED[4], P.MAGENTA[3], P.RED[3]))
            _fill_ellipse(surf, px, py, rng.uniform(1.1, 2.1),
                          rng.uniform(0.7, 1.4), rng.uniform(0, math.tau),
                          col, 0.86)
        elif i % 3 == 0:
            # Blue-white star cloud.
            cloud_col = rng.choice((P.STEEL[4], P.STEEL[3], P.CYAN[3], P.VIOLET[4]))
            _blend_pixel(surf, int(px), int(py), cloud_col, 0.64)
            _blend_pixel(surf, int(px) + 1, int(py), cloud_col, 0.45)
            _blend_pixel(surf, int(px), int(py) + 1, cloud_col, 0.45)
            _put(surf, int(px), int(py), rng.choice((P.STEEL[6], P.STEEL[5], P.CYAN[4])))
        else:
            col = rng.choice((P.STEEL[6], P.STEEL[5], P.CYAN[4],
                              P.AMBER[5], P.STEEL[4]))
            _put(surf, int(px), int(py), col)
            if rng.random() < 0.42:
                _put(surf, int(px) + 1, int(py), col)
                _put(surf, int(px), int(py) - 1, col)

    # Core sparkle and gentle four-ray glint.
    _draw_glint(surf, int(cx), int(cy), 5, P.AMBER[6],
                _mix(P.AMBER[5], P.STEEL[6], 0.4), P.AMBER[4],
                diagonal=2, halo_color=P.AMBER[4], halo_radius=10)

    # Bright foreground stars, mostly in the darker outskirts.
    def in_core(x: int, y: int) -> bool:
        return math.hypot(x - cx, y - cy) < 22.0

    _scatter_stars(surf, rng, 150, y0=15, y1=146, reject=in_core,
                   size_chance=0.10)
    _scatter_stars(surf, rng, 46, y0=15, y1=146,
                   colors=(P.STEEL[6], P.STEEL[5], P.CYAN[4], P.AMBER[5]),
                   reject=in_core, size_chance=0.25)
    # A couple of tiny distant galaxies in the corners.
    for _ in range(3):
        gx = rng.choice((rng.uniform(14, 54), rng.uniform(W - 58, W - 14)))
        gy = rng.uniform(22, 124)
        _draw_far_galaxy(surf, rng, gx, gy, rng.uniform(2.5, 4.8),
                         rng.uniform(1.2, 2.2), rng.uniform(0, math.tau),
                         rng.choice(("warm", "cool", "red")))

    _apply_frame_lighting(surf)
    return surf


# ---------------------------------------------------------------------------
# 3. Nebula eye (fon3) — turquoise ring, dark pupil, ragged amber-red rim
# ---------------------------------------------------------------------------

def _build_nebula_eye(rng: random.Random) -> pygame.Surface:
    seed = rng.randrange(1 << 30)
    noise = _fbm_grid(seed, 32.0, 32.0, 3)
    fine = _fbm_grid(seed + 77, 14.0, 14.0, 2)
    cx = rng.uniform(136.0, 184.0)
    cy = rng.uniform(70.0, 82.0)
    sx = rng.uniform(1.02, 1.14)
    sy = rng.uniform(0.92, 1.02)
    radius = rng.uniform(33.0, 39.0)
    pupil_n = rng.uniform(0.52, 0.58)
    phase = rng.uniform(0.0, math.tau)
    spin = rng.choice((-1.0, 1.0))
    haze_col = _mix(P.VIOLET[1], P.TEAL[1], 0.58)
    flank_col = _mix(P.AMBER[0], P.RED[1], 0.45)
    rust_col = _mix(P.RED[1], P.AMBER[2], 0.52)
    inner_rim_col = _mix(P.CYAN[3], P.CYAN[5], 0.60)
    pupil_base = _mix(P.TEAL[0], P.VIOLET[1], 0.40)
    rust_wisp = _mix(P.RED[1], P.AMBER[1], 0.5)

    surf = _new_surface()
    setp = surf.set_at

    for y in range(H):
        nrow = noise[y]
        frow = fine[y]
        for x in range(W):
            n = nrow[x]
            f = frow[x]
            dx = (x - cx) / sx
            dy = (y - cy) / sy
            r = math.hypot(dx, dy)
            ang = math.atan2(dy, dx)
            rr = r / radius

            # Deep space with violet/teal haze.
            col = _mix(P.VOID[0], P.VOID[1], 0.20 + 0.38 * n)
            outer_haze = math.exp(-((rr / 1.78) ** 1.65)) * (0.28 + 0.72 * f)
            col = _mix(col, haze_col, _clamp01(outer_haze * 0.62))
            # Faint long dusty veil stretching into the dark flanks.
            flank = math.exp(-((rr / 2.2) ** 1.4)) * _clamp01((n - 0.46) * 2.4)
            col = _mix(col, flank_col, _clamp01(flank * 0.32))

            wisp1 = 0.5 + 0.5 * math.sin(3.0 * ang + spin * r * 0.09 + phase + 2.6 * (f - 0.5))
            wisp2 = 0.5 + 0.5 * math.sin(5.0 * ang - spin * r * 0.08 - phase * 1.4 + 2.4 * (n - 0.5))

            # Outer amber/rust cloud, concentrated in broken lobes above/below.
            rim_ang = 0.16 + 0.84 * (abs(math.sin(ang)) ** 1.55)
            cloud_r = math.exp(-(((rr - 1.38) / 0.25) ** 2))
            lobe = _clamp01((f - 0.40) * 2.4 + (n - 0.44) * 1.4 + 0.18 * wisp2)
            rust_amt = cloud_r * rim_ang * lobe
            col = _mix(col, rust_col, _clamp01(rust_amt * 0.92))
            col = _mix(col, P.AMBER[3], _clamp01(rust_amt * wisp1 * 0.38))
            col = _mix(col, P.RED[2],
                       _clamp01(math.exp(-(((rr - 1.17) / 0.22) ** 2))
                                * (0.20 + 0.80 * wisp2) * 0.26))

            # Ragged outer amber-red rim, broken into clumps.
            rim_r = 1.23 + 0.065 * math.sin(3.0 * ang + phase * 1.2) \
                + 0.060 * math.sin(6.0 * ang - phase) \
                + 0.15 * (n - 0.5) + 0.09 * (f - 0.5)
            rim = math.exp(-(((rr - rim_r) / 0.060) ** 2))
            rim *= 0.14 + 0.86 * (abs(math.sin(ang)) ** 1.55) + 0.14 * cloud_r
            rim *= _clamp01((f - 0.28) * 2.1 + (n - 0.38) * 1.1)
            rim_col = _mix(P.RED[2], P.AMBER[3], _clamp01(0.22 + 0.58 * wisp2))
            rim_col = _mix(rim_col, P.AMBER[4], _clamp01(rim * 1.55 - 0.32))
            col = _mix(col, rim_col, _clamp01(rim * 1.15))
            # A few hot amber knots on the rim.
            col = _mix(col, P.AMBER[5],
                       _clamp01((rim - 0.55) * 2.5 * wisp1 * f))

            # Turquoise/cyan ring around the dark pupil.
            ring_lo = 0.57
            ring_hi = 1.06
            ragged = 1.0 + 0.045 * math.sin(3.0 * ang + phase) \
                + 0.030 * math.sin(5.0 * ang - phase * 1.4) \
                + 0.16 * (n - 0.5) + 0.08 * (f - 0.5)
            band = _smoothstep(ring_lo - 0.07, ring_lo + 0.08, rr / ragged)
            band *= 1.0 - _smoothstep(ring_hi - 0.06, ring_hi + 0.17, rr / ragged)
            filaments = _clamp01(
                0.10 + 0.62 * n + 0.58 * (f - 0.5)
                + 0.16 * math.sin(4.0 * ang + spin * rr * 5.0 + phase)
                + 0.10 * math.sin(7.0 * ang - rr * 3.0 - phase * 1.3)
            )
            strands = 0.5 + 0.5 * math.sin(rr * 24.0 + 3.0 * ang + phase + 2.0 * (f - 0.5))
            ring_amt = band * (0.26 + 0.92 * filaments) * (0.58 + 0.42 * strands)
            ring_col = _mix(P.TEAL[1], P.TEAL[3], _clamp01(filaments * 1.05))
            ring_col = _mix(ring_col, P.TEAL[4], _clamp01(ring_amt * 0.85))
            ring_col = _mix(ring_col, P.CYAN[3], _clamp01((ring_amt - 0.22) * 1.35))
            ring_col = _mix(ring_col, P.CYAN[4], _clamp01((ring_amt - 0.48) * 1.70))
            ring_col = _mix(ring_col, P.CYAN[5], _clamp01((ring_amt - 0.78) * 2.3))
            col = _mix(col, ring_col, _clamp01(ring_amt * 1.38))

            # Bright inner edge where the ring meets the pupil.
            pupil_wobble = 1.0 + 0.055 * math.sin(5.0 * ang + phase) \
                + 0.040 * math.sin(8.0 * ang - phase * 1.3) \
                + 0.14 * (n - 0.5) + 0.06 * (f - 0.5)
            pupil_r = pupil_n * pupil_wobble
            inner_rim = math.exp(-(((rr - pupil_r) / 0.070) ** 2))
            inner_rim *= 0.35 + 0.65 * filaments + 0.25 * strands
            col = _mix(col, inner_rim_col, _clamp01(inner_rim * 0.62))

            # Dark pupil occludes the inner part of the nebula.
            in_pupil = 1.0 - _smoothstep(pupil_r - 0.015, pupil_r + 0.045, rr)
            if in_pupil > 0.0:
                pupil_col = _mix(
                    P.VOID[0], pupil_base,
                    _clamp01(0.14 + 0.30 * n + 0.10 * (f - 0.5)),
                )
                # Faint rust wisps near the lower inner edge.
                lower = _clamp01(0.5 + 0.5 * math.sin(ang - 1.95))
                wisp_in = math.exp(-(((rr - pupil_r * 0.76) / 0.12) ** 2))
                wisp_in *= lower * (0.30 + 0.70 * wisp1)
                pupil_col = _mix(pupil_col, rust_wisp,
                                 _clamp01(wisp_in * 0.30))
                col = _mix(col, pupil_col, in_pupil)

            setp((x, y), col)

    # Crisp cyan-white knots on the ring.
    for _ in range(34):
        a = rng.uniform(0.0, math.tau)
        rr = radius * rng.uniform(0.72, 0.98)
        px = cx + math.cos(a) * rr * sx
        py = cy + math.sin(a) * rr * sy
        col = rng.choice((P.CYAN[5], P.STEEL[6], P.CYAN[4], P.TEAL[4]))
        _put(surf, int(px), int(py), col)
        if rng.random() < 0.28:
            _put(surf, int(px) + 1, int(py), col)

    # Dark dust flecks in the outer cloud add depth.
    dust_layer = pygame.Surface((W, H), pygame.SRCALPHA)
    for i in range(5):
        a = phase + i * math.tau / 5.0 + rng.uniform(-0.3, 0.3)
        rr = radius * rng.uniform(1.28, 1.48)
        px = cx + math.cos(a) * rr * sx
        py = cy + math.sin(a) * rr * sy
        w = rng.uniform(12.0, 24.0)
        h = rng.uniform(3.0, 7.0)
        _fill_ellipse(dust_layer, px, py, w, h, a + 1.5,
                      (P.VOID[0][0], P.VOID[0][1], P.VOID[0][2], 56), 1.0)
    surf.blit(dust_layer, (0, 0))

    # Outer star dust and a few faint stars inside the pupil.
    def reject_ring(x: int, y: int) -> bool:
        dx = (x - cx) / sx
        dy = (y - cy) / sy
        rr = math.hypot(dx, dy) / radius
        return 0.56 < rr < 1.18

    _scatter_stars(surf, rng, 230, y0=15, y1=146, reject=reject_ring,
                   size_chance=0.08)
    _scatter_stars(
        surf, rng, 22, y0=16, y1=140,
        colors=(P.STEEL[2], P.STEEL[3], P.CYAN[2], P.CYAN[3],
                P.VIOLET[2], P.TEAL[2]),
        reject=lambda x, y: math.hypot((x - cx) / sx, (y - cy) / sy) > radius * pupil_n * 0.86,
        size_chance=0.0,
    )
    # Small bright glints in the dark corners.
    for _ in range(3):
        gx = rng.choice((rng.uniform(18, 62), rng.uniform(W - 66, W - 18)))
        gy = rng.uniform(24, 124)
        _draw_glint(surf, int(gx), int(gy), rng.randint(3, 5),
                    P.STEEL[6], P.CYAN[4], P.CYAN[3],
                    diagonal=1, halo_color=P.CYAN[2], halo_radius=5)

    _apply_frame_lighting(surf)
    return surf


# ---------------------------------------------------------------------------
# 4. Ember clouds (fon4) — diagonal dark cloud banks with golden backlight
# ---------------------------------------------------------------------------

def _build_ember_clouds(rng: random.Random) -> pygame.Surface:
    seed = rng.randrange(1 << 30)
    coarse = _fbm_grid(seed, 76.0, 48.0, 4)
    detail = _fbm_grid(seed + 301, 21.0, 15.0, 2)
    fine = _fbm_grid(seed + 702, 8.0, 6.0, 2)
    phase = rng.uniform(0.0, math.tau)
    band_shift = rng.uniform(-7.0, 8.0)
    sky_teal = _mix(P.TEAL[0], P.VOID[2], 0.45)
    backlight_col = _mix(P.AMBER[2], P.RED[1], 0.35)
    body_base = _mix(P.VIOLET[1], P.AMBER[0], 0.58)
    body_warm = _mix(P.AMBER[0], P.RED[1], 0.55)
    body_subsurface = _mix(P.AMBER[1], P.RED[1], 0.48)

    surf = _new_surface()
    setp = surf.set_at
    cloud_map = [[0.0] * W for _ in range(H)]
    v_map = [[0.0] * W for _ in range(H)]

    # Band direction: lower-left to upper-right.  Normal points down-right.
    nx_dir, ny_dir = 0.57, 0.82

    for y in range(H):
        crow = coarse[y]
        drow = detail[y]
        frow = fine[y]
        for x in range(W):
            c = crow[x]
            d = drow[x]
            f = frow[x]
            v = (x - W * 0.5) * nx_dir + (y - H * 0.5) * ny_dir + band_shift
            # Domain-warped edge creates billowing lobes instead of a stripe.
            warp = (c - 0.5) * 78.0 + (d - 0.5) * 24.0 + (f - 0.5) * 7.0
            V = v + warp
            width = 72.0 + 9.0 * math.sin((x - y) * 0.013 + phase)
            edge = abs(V)
            cloud = 1.0 - _smoothstep(56.0, 78.0, edge)
            # Internal translucent billows shape the bank silhouette.
            cloud_vis = cloud * (0.72 + 0.28 * _smoothstep(0.22, 0.78, d))
            cloud_map[y][x] = cloud_vis
            v_map[y][x] = V

            # Deep indigo/teal night sky.
            col = _mix(P.VOID[0], P.VOID[1], 0.20 + 0.34 * (y / H) + (c - 0.5) * 0.44)
            col = _mix(col, sky_teal, _clamp01((c - 0.42) * 1.9) * 0.24)
            col = _mix(col, P.VIOLET[1], _clamp01((0.50 - c) * 2.0) * 0.20)

            # Backlight bloom just outside the cloud crest.
            lit_side = _smoothstep(-0.22, 0.18, -V / max(18.0, width))
            skyward = 1.0 - cloud_vis
            glow = math.exp(-(((edge - 54.0) / 25.0) ** 2)) * skyward
            col = _mix(col, backlight_col,
                       _clamp01(glow * (0.28 + 0.44 * lit_side)
                                * (0.45 + 0.75 * f)))

            if cloud_vis > 0.002:
                depth = _smoothstep(78.0, 32.0, edge)
                # Dark umber cloud body, mottled with cool pockets and warm depth.
                shade = _clamp01(0.24 + 0.42 * depth + 0.58 * (d - 0.5)
                                 + 0.30 * (f - 0.5))
                body = _mix(P.VOID[0], body_base, shade)
                body = _mix(body, body_warm,
                            _clamp01((d - 0.42) * 1.9) * 0.42)
                # Subsurface warm light bleeding into the lit cloud edge.
                inner_warm = math.exp(-(((edge - 38.0) / 23.0) ** 2)) * depth
                inner_warm *= (0.35 + 0.75 * lit_side) * (0.25 + 0.95 * d)
                body = _mix(body, body_subsurface,
                            _clamp01(inner_warm * 0.80))
                # Dark foreground pockets inside the cloud.
                pocket = _clamp01((0.50 - d) * 2.3 + (0.46 - f) * 1.3) * depth
                body = _mix(body, P.VOID[0], _clamp01(pocket * 0.78))
                col = _mix(col, body, cloud_vis)

                # Bright broken golden-white crest on the upper edge.
                lump = _clamp01(0.14 + 1.30 * (d - 0.28) + 0.90 * (f - 0.32))
                rim_top = math.exp(-(((edge - 65.0) / 7.5) ** 2)) * lit_side
                rim_top *= lump * (0.82 + 0.36 * (c - 0.5))
                hot = _clamp01(rim_top * 1.22)
                col = _mix(col, P.AMBER[3], _clamp01(hot * 1.10))
                col = _mix(col, P.AMBER[4], _clamp01((hot - 0.20) * 1.45))
                col = _mix(col, P.AMBER[5], _clamp01((hot - 0.48) * 1.75))
                col = _mix(col, P.AMBER[6], _clamp01((hot - 0.72) * 2.8))

                # Red-orange underlight on the lower edge, softer and redder.
                under_lump = _clamp01(0.16 + 1.10 * (d - 0.32) + 0.55 * (f - 0.35))
                rim_bottom = math.exp(-(((edge - 61.0) / 10.0) ** 2))
                rim_bottom *= (1.0 - lit_side) * under_lump
                under = _clamp01(rim_bottom * 0.92)
                col = _mix(col, P.RED[2], _clamp01(under * 0.84))
                col = _mix(col, P.RED[3], _clamp01((under - 0.32) * 0.95))
                col = _mix(col, P.AMBER[3], _clamp01((under - 0.44) * 1.10))
                col = _mix(col, P.AMBER[4], _clamp01((under - 0.74) * 1.20))

            setp((x, y), col)

    # Starfield and a few tiny galaxies in the dark sky corners.
    def in_cloud(x: int, y: int) -> bool:
        return cloud_map[y][x] > 0.16

    _scatter_stars(surf, rng, 230, y0=15, y1=120, reject=in_cloud,
                   size_chance=0.12)
    _scatter_stars(
        surf, rng, 50, y0=15, y1=120,
        colors=(P.STEEL[6], P.STEEL[5], P.AMBER[5], P.CYAN[4], P.AMBER[4]),
        reject=in_cloud, size_chance=0.35,
    )
    galaxy_spots = []
    for _ in range(7):
        for _attempt in range(80):
            gx = rng.uniform(14.0, W - 14.0)
            gy = rng.uniform(18.0, 132.0)
            if cloud_map[int(gy)][int(gx)] < 0.12:
                galaxy_spots.append((gx, gy))
                break
    for gx, gy in galaxy_spots:
        _draw_far_galaxy(surf, rng, gx, gy, rng.uniform(2.4, 5.6),
                         rng.uniform(1.2, 2.8), rng.uniform(0, math.tau),
                         rng.choice(("warm", "cool", "red", "streak")))

    # One or two bright stars above the cloud bank.
    bright = 0
    for _ in range(120):
        if bright >= 2:
            break
        bx = rng.uniform(36.0, W - 36.0)
        by = rng.uniform(20.0, 96.0)
        if cloud_map[int(by)][int(bx)] > 0.08:
            continue
        if bright == 0:
            _draw_glint(surf, int(bx), int(by), 8, P.STEEL[6],
                        P.CYAN[4], P.CYAN[3], diagonal=2,
                        halo_color=P.CYAN[2], halo_radius=8)
        else:
            _draw_glint(surf, int(bx), int(by), 5, P.AMBER[6],
                        P.AMBER[5], P.AMBER[4], diagonal=1,
                        halo_color=P.AMBER[3], halo_radius=6)
        bright += 1

    # A handful of crisp gold/red rim flecks on the bank boundaries.
    for _ in range(120):
        x = rng.randrange(2, W - 2)
        y = rng.randrange(16, 142)
        cm = cloud_map[y][x]
        if 0.10 < cm < 0.55:
            left = cloud_map[y][max(0, x - 2)]
            right = cloud_map[y][min(W - 1, x + 2)]
            if abs(left - right) > 0.12:
                if v_map[y][x] < 0 and rng.random() < 0.6:
                    _put(surf, x, y, rng.choice((P.AMBER[5], P.AMBER[6], P.AMBER[4])))

    _apply_frame_lighting(surf)
    return surf


# ---------------------------------------------------------------------------
# 5. Accretion disk (fon5) — black hole, bright striped disk, lensed arcs
# ---------------------------------------------------------------------------

def _build_accretion_disk(rng: random.Random) -> pygame.Surface:
    seed = rng.randrange(1 << 30)
    noise = _fbm_grid(seed, 48.0, 32.0, 3)
    cx = 160.0 + rng.uniform(-8.0, 8.0)
    cy = 78.0 + rng.uniform(-4.0, 4.0)
    sphere_r = rng.uniform(17.0, 20.0)
    rx = rng.uniform(142.0, 152.0)
    tilt = rng.uniform(-0.13, 0.13)
    phase = rng.uniform(0.0, math.tau)
    ct, st = math.cos(tilt), math.sin(tilt)
    sky_haze = _mix(P.VOID[2], P.TEAL[1], 0.38)
    disk_outer = _mix(P.AMBER[2], P.RED[2], 0.35)
    disk_white = _mix(P.AMBER[6], P.STEEL[6], 0.45)
    disk_bloom = _mix(P.AMBER[2], P.RED[2], 0.48)
    dust_lane = _mix(P.VOID[0], P.AMBER[0], 0.46)
    dust_lane_soft = _mix(P.VOID[0], P.AMBER[0], 0.40)
    arc_outer = _mix(P.AMBER[3], P.RED[2], 0.30)
    arc_white = _mix(P.AMBER[6], P.STEEL[6], 0.35)
    bot_outer_col = _mix(P.AMBER[2], P.RED[2], 0.42)
    photon_col = _mix(P.AMBER[4], P.AMBER[5], 0.60)

    surf = _new_surface()
    setp = surf.set_at

    for y in range(H):
        nrow = noise[y]
        for x in range(W):
            n = nrow[x]
            dx = x - cx
            dy = y - cy
            # Cold dark-blue star field with a subtle teal haze.
            col = _mix(P.VOID[0], P.VOID[1], 0.24 + 0.38 * n + 0.16 * (y / H))
            col = _mix(col, sky_haze, _clamp01((n - 0.36) * 1.8) * 0.30)

            xr = dx * ct + dy * st
            yr = -dx * st + dy * ct
            u = xr / rx
            au = abs(u)
            if au < 1.06:
                env = 1.0 - _smoothstep(0.90, 1.04, au)
                heat = math.exp(-((au / 0.32) ** 2))
                h = 1.7 + 4.7 * heat + 2.3 * math.exp(-((au / 0.72) ** 2))
                vy = yr / h
                vert = math.exp(-(abs(vy) ** 2.0))
                rings = 0.60 + 0.40 * math.sin(au * 44.0 + phase + 3.0 * (n - 0.5))
                gaps = 0.55 + 0.45 * math.sin(au * 21.0 - phase * 1.7 + n * 3.2)
                disk_i = env * vert * (0.52 + 0.72 * heat)
                disk_i *= (0.58 + 0.50 * rings) * (0.55 + 0.45 * gaps)
                disk_i *= 0.78 + 0.40 * n

                inner_hot = _clamp01((heat - 0.38) / 0.62)
                disk_col = _mix(disk_outer, P.AMBER[4],
                                _clamp01(0.25 + heat * 1.1))
                disk_col = _mix(disk_col, P.AMBER[5], inner_hot * 0.95)
                disk_col = _mix(disk_col, P.AMBER[6],
                                _clamp01((heat - 0.66) * 2.6))
                disk_col = _mix(disk_col, disk_white,
                                _clamp01((heat - 0.86) * 4.0))

                # Wide warm bloom around the disk plane.
                glow = env * math.exp(-((yr / (h * 2.8)) ** 2))
                glow *= 0.16 + 0.46 * heat
                col = _mix(col, disk_bloom, _clamp01(glow * 0.38))
                col = _mix(col, disk_col, _clamp01(disk_i * 1.32))

                # Dark dust lanes cutting the outer disk.
                dust_band = math.exp(-(((au - 0.58) / 0.10) ** 2))
                dust_band *= math.exp(-((yr / (h * 0.58)) ** 2))
                dust_band *= 0.45 + 0.55 * n
                col = _mix(col, dust_lane, _clamp01(dust_band * 0.62))
                mid_gap = math.exp(-(((yr + h * 0.15) / (h * 0.22)) ** 2))
                mid_gap *= _clamp01(1.0 - abs(au - 0.45) * 2.4)
                col = _mix(col, dust_lane_soft, _clamp01(mid_gap * 0.35))

            # Gravitational-lensing arcs above and below the shadow.
            r = math.hypot(dx, dy)
            if r > 0.1:
                top_side = _clamp01((-dy / r - 0.04) / 0.60)
                bot_side = _clamp01((dy / r - 0.06) / 0.58)
                if top_side > 0.0:
                    arc_r = sphere_r + 6.4 + 0.9 * abs(dx) / max(1.0, r)
                    top1 = math.exp(-((r - arc_r) / 1.9) ** 2) * top_side
                    top2 = math.exp(-((r - (sphere_r + 11.5)) / 3.4) ** 2)
                    top2 *= top_side * (0.68 + 0.62 * n)
                    col = _mix(col, arc_outer, _clamp01(top2 * 0.78))
                    col = _mix(col, P.AMBER[5], _clamp01(top2 * 0.82))
                    col = _mix(col, P.AMBER[5],
                               _clamp01(top1 * 0.95))
                    col = _mix(col, P.AMBER[6],
                               _clamp01((top1 - 0.25) * 1.5))
                    col = _mix(col, arc_white,
                               _clamp01((top1 - 0.62) * 2.0))
                if bot_side > 0.0:
                    bot_r = sphere_r + 6.8 + 0.6 * abs(dx) / max(1.0, r)
                    bot = math.exp(-((r - bot_r) / 2.2) ** 2) * bot_side
                    bot *= 0.55 + 0.55 * n
                    bot_outer = math.exp(-((r - (sphere_r + 11.0)) / 3.6) ** 2)
                    bot_outer *= bot_side * 0.7
                    col = _mix(col, bot_outer_col, _clamp01(bot_outer * 0.55))
                    col = _mix(col, P.AMBER[4], _clamp01(bot * 0.78))
                    col = _mix(col, P.AMBER[5],
                               _clamp01((bot - 0.42) * 1.6))

            # Dark sphere / event horizon in front of the disk.
            if r < sphere_r + 1.6:
                inside = 1.0 - _smoothstep(sphere_r - 0.8, sphere_r + 0.8, r)
                if inside > 0.0:
                    limb = r / sphere_r
                    dark = _mix(P.VOID[0], P.VOID[2], 0.10 * (limb ** 6))
                    col = _mix(col, dark, inside)
                # Thin photon ring hugging the shadow.
                pr = math.exp(-((r - (sphere_r + 0.9)) / 1.32) ** 2)
                pr *= 0.68 + 0.32 * _clamp01(-dy / max(1.0, r))
                col = _mix(col, photon_col, _clamp01(pr * 0.92))
                col = _mix(col, P.AMBER[6],
                           _clamp01((pr - 0.64) * 2.1))

            setp((x, y), col)

    # Sparkling dust and stars along the disk.
    for _ in range(90):
        u = rng.uniform(-0.96, 0.96)
        xr = u * rx
        yr = rng.gauss(0.0, 2.2 + 5.0 * math.exp(-((abs(u) / 0.35) ** 2)))
        px = cx + xr * ct - yr * st
        py = cy + xr * st + yr * ct
        col = rng.choice((P.AMBER[6], P.AMBER[5], P.STEEL[6],
                          P.AMBER[4], P.RED[3], P.AMBER[3]))
        _blend_pixel(surf, int(px), int(py), col, rng.uniform(0.55, 1.0))
    for _ in range(34):
        u = rng.uniform(-0.86, 0.86)
        xr = u * rx
        yr = rng.gauss(0.0, 2.0 + 4.0 * math.exp(-((abs(u) / 0.40) ** 2)))
        px = cx + xr * ct - yr * st
        py = cy + xr * st + yr * ct
        _blend_pixel(surf, int(px), int(py),
                     _mix(P.VOID[0], P.AMBER[0], 0.5), rng.uniform(0.35, 0.65))

    # Cool stars in the empty space, avoiding the black hole and inner disk.
    def reject_disk(x: int, y: int) -> bool:
        dx = x - cx
        dy = y - cy
        if math.hypot(dx, dy) < sphere_r + 14.0:
            return True
        xr = dx * ct + dy * st
        yr = -dx * st + dy * ct
        return abs(xr) < rx * 0.88 and abs(yr) < 9.0

    _scatter_stars(surf, rng, 200, y0=15, y1=146, reject=reject_disk,
                   colors=(P.STEEL[2], P.STEEL[3], P.STEEL[4], P.STEEL[5],
                           P.CYAN[3], P.CYAN[4], P.TEAL[3], P.VIOLET[3],
                           P.AMBER[4], P.STEEL[6]),
                   size_chance=0.08)
    for _ in range(2):
        gx = rng.choice((rng.uniform(18, 62), rng.uniform(W - 66, W - 18)))
        gy = rng.uniform(24, 122)
        if not reject_disk(int(gx), int(gy)):
            _draw_glint(surf, int(gx), int(gy), rng.randint(3, 5),
                        P.STEEL[6], P.CYAN[4], P.CYAN[3],
                        diagonal=1, halo_color=P.CYAN[2], halo_radius=5)

    _apply_frame_lighting(surf)
    return surf


# ---------------------------------------------------------------------------
# 6. Eclipse (fon6) — symmetrical dark disc, white-gold ring, lens flare
# ---------------------------------------------------------------------------

def _build_eclipse(rng: random.Random) -> pygame.Surface:
    seed = rng.randrange(1 << 30)
    noise = _fbm_grid(seed, 66.0, 44.0, 3)
    cx = 160.0 + rng.uniform(-7.0, 7.0)
    cy = 78.0 + rng.uniform(-4.0, 4.0)
    disc_r = rng.uniform(42.0, 46.0)
    ring_r = disc_r + 3.4
    phase = rng.uniform(0.0, math.tau)
    flare_tilt = rng.uniform(-0.010, 0.010)
    bg_teal = _mix(P.VOID[1], P.TEAL[0], 0.62)
    halo_teal = _mix(P.TEAL[1], P.VOID[1], 0.25)
    warm_halo_col = _mix(P.AMBER[2], P.RED[1], 0.35)
    ring_white = _mix(P.AMBER[6], P.STEEL[6], 0.55)
    disc_teal = _mix(P.VOID[1], P.TEAL[0], 0.40)
    disc_warm = _mix(P.AMBER[1], P.RED[1], 0.40)
    bloom_col = _mix(P.AMBER[2], P.AMBER[3], 0.55)
    flare_white = _mix(P.AMBER[6], P.STEEL[6], 0.45)

    surf = _new_surface()
    setp = surf.set_at

    for y in range(H):
        nrow = noise[y]
        for x in range(W):
            n = nrow[x]
            dx = x - cx
            dy = y - cy
            r = math.hypot(dx, dy)
            ang = math.atan2(dy, dx)

            # Deep teal-blue background with broad cold halo.
            col = _mix(P.VOID[0], bg_teal,
                       0.34 + 0.42 * n + 0.18 * (y / H))
            halo_wide = math.exp(-((r / (disc_r * 2.45)) ** 1.75))
            halo_wide *= 0.55 + 0.45 * n
            col = _mix(col, halo_teal, _clamp01(halo_wide * 0.88))
            col = _mix(col, P.TEAL[2],
                       _clamp01(math.exp(-((r / (disc_r * 1.55)) ** 2))
                                * 0.42 * (0.45 + 0.55 * n)))

            # Warm halo around the bright ring.
            warm_glow = math.exp(-(((r - ring_r) / 19.0) ** 2))
            warm_glow *= 0.55 + 0.45 * n
            col = _mix(col, warm_halo_col,
                       _clamp01(warm_glow * 0.55))
            col = _mix(col, P.AMBER[3],
                       _clamp01(warm_glow * 0.45 * (0.75 + 0.25 * n)))

            # Slight asymmetry: the ring burns brightest on the lower-left.
            wobble = 1.0 + 0.012 * math.sin(3.0 * ang + phase)
            rw = r / wobble
            side = 0.88 + 0.12 * math.cos(ang - 2.35)
            ring_core = math.exp(-((rw - ring_r) / 3.6) ** 2) * side
            ring_hot = math.exp(-((rw - (ring_r - 0.8)) / 2.1) ** 2) * side
            ring_outer = math.exp(-((rw - (ring_r + 4.6)) / 5.6) ** 2)
            ring_outer *= side * (0.72 + 0.28 * n)

            col = _mix(col, P.AMBER[4], _clamp01(ring_outer * 0.56))
            col = _mix(col, P.AMBER[2], _clamp01(ring_outer * 0.34))
            col = _mix(col, P.AMBER[4], _clamp01(ring_core * 0.92))
            col = _mix(col, P.AMBER[5], _clamp01(ring_core * 0.96))
            col = _mix(col, P.AMBER[6], _clamp01(ring_hot * 0.96))
            white_hot = math.exp(-((rw - (ring_r - 1.5)) / 1.25) ** 2) * side
            col = _mix(col, ring_white, _clamp01(white_hot * 0.86))
            inner_cyan = math.exp(-((rw - (disc_r + 0.3)) / 2.0) ** 2)
            inner_cyan *= 0.30 + 0.40 * n
            col = _mix(col, P.CYAN[2], _clamp01(inner_cyan * 0.35))

            # Dark occulting disc in front of the inner halo.
            inside = 1.0 - _smoothstep(disc_r - 1.2, disc_r + 0.6, rw)
            if inside > 0.0:
                limb = rw / disc_r
                dark = _mix(P.VOID[0], disc_teal, 0.12 + 0.10 * limb)
                dark = _mix(dark, disc_warm,
                            _clamp01((limb - 0.86) / 0.14) * 0.30)
                col = _mix(col, dark, inside)

            # Lensed horizontal disk/flare cutting across the frame.
            ty = dy - dx * flare_tilt
            f_narrow = math.exp(-((ty / 1.45) ** 2))
            f_narrow *= 0.35 + 0.65 * math.exp(-abs(dx) / 110.0)
            f_mid = math.exp(-((abs(ty) / 4.0) ** 1.5))
            f_mid *= math.exp(-abs(dx) / 150.0)
            f_wide = math.exp(-((ty / 11.0) ** 2))
            f_wide *= math.exp(-abs(dx) / 120.0)
            tail_h = 1.5 + 2.2 * (abs(dx) / W)
            tail = math.exp(-((ty / tail_h) ** 2)) * 0.36
            flare = max(f_narrow, tail)

            # Broad golden bloom where the lensed disk crosses the centre.
            bloom = math.exp(-((dx / 92.0) ** 2 + (ty / 17.0) ** 2))
            bloom *= 0.22 + 0.34 * n
            col = _mix(col, bloom_col, _clamp01(bloom * 0.42))
            col = _mix(col, P.AMBER[3],
                       _clamp01(f_wide * 0.28 + f_mid * 0.40))
            col = _mix(col, P.AMBER[4], _clamp01(f_mid * 0.72))
            col = _mix(col, P.AMBER[5], _clamp01(flare * 0.88))
            col = _mix(col, P.AMBER[6], _clamp01((flare - 0.36) * 1.18))
            hot_core = math.exp(-((ty / 0.85) ** 2))
            hot_core *= math.exp(-abs(dx) / 155.0)
            col = _mix(col, flare_white, _clamp01(hot_core * 0.86))

            setp((x, y), col)

    # Rare cold stars in the dark teal field and a soft outer dust arc.
    def reject_eclipse(x: int, y: int) -> bool:
        return math.hypot(x - cx, y - cy) < disc_r + 20.0

    _scatter_stars(surf, rng, 120, y0=15, y1=146, reject=reject_eclipse,
                   colors=(P.STEEL[2], P.STEEL[3], P.STEEL[4], P.STEEL[5],
                           P.CYAN[3], P.CYAN[4], P.TEAL[3], P.VIOLET[3],
                           P.AMBER[4]),
                   size_chance=0.08)
    for _ in range(3):
        gx = rng.choice((rng.uniform(18, 64), rng.uniform(W - 68, W - 18)))
        gy = rng.uniform(24, 122)
        if not reject_eclipse(int(gx), int(gy)):
            _draw_glint(surf, int(gx), int(gy), rng.randint(3, 5),
                        P.STEEL[6], P.CYAN[4], P.CYAN[3],
                        diagonal=1, halo_color=P.CYAN[2], halo_radius=5)

    _apply_frame_lighting(surf)
    return surf


_BUILDERS = {
    "deep_field": _build_deep_field,
    "spiral": _build_spiral,
    "nebula_eye": _build_nebula_eye,
    "ember_clouds": _build_ember_clouds,
    "accretion_disk": _build_accretion_disk,
    "eclipse": _build_eclipse,
}


def _make_rng(family: str, seed: int) -> random.Random:
    # Mix the family name into the seed so the same seed still gives a
    # different composition for each family.
    tag = sum((i + 1) * ord(ch) for i, ch in enumerate(family))
    return random.Random((int(seed) * 7919 + tag * 104729 + 17) & 0xFFFFFFFF)


# ---------------------------------------------------------------------------
# Public cached surface builder
# ---------------------------------------------------------------------------

@lru_cache(maxsize=24)
def build_cutscene_backdrop(family: str, seed: int = DEFAULT_BACKDROP_SEED) -> pygame.Surface:
    """Return a cached 640x360 cutscene backdrop for ``(family, seed)``.

    Generates at 320x180 and scales x2 nearest-neighbour.  Unknown family ids
    fall back safely to ``deep_field``.
    """
    if family not in _BUILDERS:
        family = FALLBACK_FAMILY
    rng = _make_rng(family, int(seed))
    internal = _BUILDERS[family](rng)
    return pygame.transform.scale(internal, (W * SCALE, H * SCALE))


# Short alias used by scenes/tools.
backdrop_surface = build_cutscene_backdrop
