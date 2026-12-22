"""Procedural deep-space backdrop and helpers for the orbital arena.

Everything is generated in code from the shared palette.  The static base is
cached per seed and the star layers are rendered as wrapped parallax points,
so no per-pixel Python loops run during gameplay frames.
"""
from __future__ import annotations

import math
import random
from functools import lru_cache

import pygame

from . import arena as A
from . import palette as P
from . import settings as S

STAR_PARALLAX = (0.06, 0.16, 0.32, 0.45)

# Muted star colours: no bright magenta/red points that could read as bullets.
_STAR_COLORS = (
    P.STEEL[2], P.STEEL[3], P.STEEL[3], P.STEEL[4],
    P.STEEL[4], P.STEEL[5], P.TEAL[3], P.TEAL[4],
    P.CYAN[3], P.CYAN[4], S.STAR_DIM, S.STAR, S.STAR_WARM,
)
_STAR_WEIGHTS = (
    18, 20, 18, 13, 10, 6, 6, 4, 3, 2, 8, 6, 3,
)


def _mix(a, b, t: float):
    return P.mix(tuple(a), tuple(b), t)


def _soft_blob(radius: int, color, strength: float) -> pygame.Surface:
    """Low-contrast radial smudge (pre-multiplied for additive blending)."""
    radius = max(2, int(radius))
    size = radius * 2
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    for r in range(radius, 0, -1):
        t = 1.0 - r / radius
        f = (t ** 2.4) * strength
        if f <= 0.003:
            continue
        col = (
            int(color[0] * f),
            int(color[1] * f),
            int(color[2] * f),
        )
        if col == (0, 0, 0):
            continue
        pygame.draw.circle(surf, col, (radius, radius), r)
    return surf


@lru_cache(maxsize=32)
def _nebula_surface(seed: int) -> pygame.Surface:
    rng = random.Random(int(seed) * 7919 + 31)
    surf = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
    # A few very dark indigo/teal clouds; they add depth without lighting up
    # the playfield or competing with hostile projectiles.
    for i in range(5):
        cx = rng.uniform(40, S.WIDTH - 40)
        cy = rng.uniform(50, S.HEIGHT - 40)
        rx = rng.uniform(90, 190)
        ry = rng.uniform(45, 100)
        if i % 3 == 0:
            col = _mix(P.TEAL[0], P.VOID[2], 0.55)
            strength = 0.20
        elif i % 3 == 1:
            col = _mix(P.VIOLET[1], P.VOID[2], 0.45)
            strength = 0.18
        else:
            col = _mix(P.STEEL[1], P.VOID[2], 0.4)
            strength = 0.16
        blob = _soft_blob(max(rx, ry), col, strength)
        if blob.get_width() != int(rx * 2) or blob.get_height() != int(ry * 2):
            blob = pygame.transform.scale(blob, (max(2, int(rx * 2)), max(2, int(ry * 2))))
        layer = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
        layer.blit(blob, (int(cx - rx), int(cy - ry)), special_flags=pygame.BLEND_RGB_ADD)
        surf.blit(layer, (0, 0))
    # One or two tiny distant galaxies / clusters (10-25 px).
    for _ in range(rng.randint(1, 2)):
        gx = rng.uniform(70, S.WIDTH - 70)
        gy = rng.uniform(54, S.HEIGHT - 64)
        rx = rng.uniform(6, 12)
        ry = rng.uniform(2.5, 5.5)
        angle = rng.uniform(0, math.tau)
        base = _mix(P.STEEL[2], P.VIOLET[2], 0.45)
        core = _mix(P.STEEL[4], P.STEEL[5], 0.4)
        ca, sa = math.cos(angle), math.sin(angle)
        for layer, scale_r, col, alpha in (
            (base, 1.0, base, 80),
            (core, 0.45, core, 110),
        ):
            ov = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            pts = []
            for i in range(24):
                a = math.tau * i / 24
                ex = math.cos(a) * rx * scale_r
                ey = math.sin(a) * ry * scale_r
                px = gx + ex * ca - ey * sa
                py = gy + ex * sa + ey * ca
                pts.append((int(px), int(py)))
            pygame.draw.polygon(ov, (*col, alpha), pts)
            surf.blit(ov, (0, 0))
    return surf


@lru_cache(maxsize=32)
def build_arena_backdrop(seed: int = 0) -> pygame.Surface:
    """Static 640x360 deep-space base (deterministic, cached)."""
    seed = int(seed)
    rng = random.Random(seed * 104729 + 17)
    surf = pygame.Surface((S.WIDTH, S.HEIGHT))
    top = _mix(P.VOID[0], P.VOID[1], 0.45)
    mid = _mix(P.VOID[0], P.WATCH_SKY_MID if hasattr(P, "WATCH_SKY_MID") else P.VOID[2], 0.38)
    bottom = P.VOID[0]
    for y in range(S.HEIGHT):
        t = y / max(1, S.HEIGHT - 1)
        if t < 0.55:
            col = _mix(top, mid, t / 0.55)
        else:
            col = _mix(mid, bottom, (t - 0.55) / 0.45)
        pygame.draw.line(surf, col, (0, y), (S.WIDTH, y))
    # Faint colour washes and distant objects.
    neb = _nebula_surface(seed)
    surf.blit(neb, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
    # Sparse dark dust grain (very low contrast, avoids a flat gradient).
    for _ in range(70):
        x = rng.randrange(S.WIDTH)
        y = rng.randrange(S.HEIGHT)
        col = _mix(P.VOID[0], P.STEEL[1], rng.uniform(0.15, 0.4))
        surf.set_at((x, y), col)
    return surf


@lru_cache(maxsize=32)
def build_star_layers(seed: int = 0) -> tuple:
    """Return parallax star layers: ((factor, stars), ...)."""
    rng = random.Random(int(seed) * 7919 + 101)
    counts = (96, 84, 54, 26)
    layers = []
    for idx, (factor, count) in enumerate(zip(STAR_PARALLAX, counts)):
        stars = []
        for _ in range(count):
            x = rng.uniform(0.0, S.WIDTH)
            y = rng.uniform(0.0, S.HEIGHT)
            # Far layers are dimmer/smaller; the nearest layer has a few
            # slightly larger glints.
            size = 1
            if idx == 1 and rng.random() < 0.16:
                size = 2
            elif idx == 2 and rng.random() < 0.35:
                size = 2
            col = rng.choices(_STAR_COLORS, weights=_STAR_WEIGHTS, k=1)[0]
            if idx == 0:
                col = _mix(col, P.VOID[1], 0.42)
            elif idx == 1:
                col = _mix(col, P.VOID[1], 0.20)
            glint = 0
            if idx >= 2 and rng.random() < (0.10 if idx == 2 else 0.16):
                glint = rng.choice((2, 2, 3))
            twinkle = rng.uniform(0.0, math.tau)
            stars.append((x, y, size, tuple(col), twinkle, glint))
        layers.append((factor, tuple(stars)))
    return tuple(layers)


def _star_render_color(star, t: float):
    x, y, size, col, twinkle, glint = star
    pulse = 0.82 + 0.18 * math.sin(t * 1.4 + twinkle)
    return (
        P.clamp8(col[0] * pulse),
        P.clamp8(col[1] * pulse),
        P.clamp8(col[2] * pulse),
    )


def draw_arena_background(surf: pygame.Surface, camera, t: float,
                          seed: int = 0) -> None:
    """Draw the static base and wrapped parallax star layers in screen space."""
    surf.blit(build_arena_backdrop(seed), (0, 0))
    center = getattr(camera, "center", None)
    if center is None:
        cx, cy = A.ARENA_ANCHOR
    else:
        cx, cy = center[0], center[1]
    dx = cx - A.ARENA_ANCHOR[0]
    dy = cy - A.ARENA_ANCHOR[1]
    layers = build_star_layers(seed)
    for idx, (factor, stars) in enumerate(layers):
        # Per-layer drift, subtle and slow.
        drift_x = t * (1.2 + idx * 1.4)
        drift_y = t * (0.4 + idx * 0.28)
        shift_x = -dx * factor - drift_x
        shift_y = -dy * factor - drift_y
        w = S.WIDTH
        h = S.HEIGHT
        for star in stars:
            sx = (star[0] + shift_x) % w
            sy = (star[1] + shift_y) % h
            col = _star_render_color(star, t)
            ix, iy = int(sx), int(sy)
            if star[2] >= 2:
                surf.fill(col, (ix, iy, 2, 2))
            else:
                surf.set_at((ix, iy), col)
            glint = star[5]
            if glint and 0 < ix < w - glint and 0 < iy < h - glint:
                ray = _mix(col, P.STEEL[3], 0.45)
                for d in range(1, glint + 1):
                    surf.set_at((ix - d, iy), ray)
                    surf.set_at((ix + d, iy), ray)
                    surf.set_at((ix, iy - d), ray)
                    surf.set_at((ix, iy + d), ray)
    # Low-contrast distant dressing (tiny galaxy + dust) layered additively.
    try:
        from . import environment
        environment.draw_arena_dressing(surf, seed, t, (cx, cy))
    except Exception:
        pass


_FRAME_BACKDROP_CACHE: dict = {}


def draw_arena_background_ext(surf: pygame.Surface, camera, t: float, seed: int,
                              fw: int, fh: int, ox: int = 0, oy: int = 0) -> None:
    """Full-bleed arena deep-space background for the extended frame.

    The static gradient/nebula base is cover-scaled once (cached) so it
    stays continuous, while the parallax star layers and distant dressing
    are drawn directly in frame coordinates.
    """
    from . import environment, frame as frame_mod

    base = build_arena_backdrop(seed)
    frame_mod.cover_fill(surf, base, cache=_FRAME_BACKDROP_CACHE,
                         key=(int(seed), int(fw), int(fh)))
    center = getattr(camera, "center", None)
    if center is None:
        cx, cy = A.ARENA_ANCHOR
    else:
        cx, cy = center[0], center[1]
    dx = cx - A.ARENA_ANCHOR[0]
    dy = cy - A.ARENA_ANCHOR[1]
    kx = fw / S.WIDTH
    ky = fh / S.HEIGHT
    layers = build_star_layers(seed)
    for idx, (factor, stars) in enumerate(layers):
        drift_x = t * (1.2 + idx * 1.4)
        drift_y = t * (0.4 + idx * 0.28)
        shift_x = (-dx * factor - drift_x) * kx
        shift_y = (-dy * factor - drift_y) * ky
        for star in stars:
            sx = (star[0] * kx + shift_x) % fw
            sy = (star[1] * ky + shift_y) % fh
            col = _star_render_color(star, t)
            ix, iy = int(sx), int(sy)
            if star[2] >= 2:
                surf.fill(col, (ix, iy, 2, 2))
            else:
                surf.set_at((ix, iy), col)
            glint = star[5]
            if glint and 0 < ix < fw - glint and 0 < iy < fh - glint:
                ray = _mix(col, P.STEEL[3], 0.45)
                for d in range(1, glint + 1):
                    surf.set_at((ix - d, iy), ray)
                    surf.set_at((ix + d, iy), ray)
                    surf.set_at((ix, iy - d), ray)
                    surf.set_at((ix, iy + d), ray)
    try:
        environment.draw_arena_dressing_ext(surf, seed, t, (cx, cy), fw, fh)
    except Exception:
        pass


def draw_warp_overlay(surf: pygame.Surface, progress: float, t: float,
                      center=None, strength: float = 1.0, size=None) -> None:
    """Radial warp streaks for the vertical -> arena transition."""
    prog = max(0.0, min(1.0, float(progress)))
    env = math.sin(math.pi * prog)
    if env <= 0.02 or strength <= 0.0:
        return
    ow, oh = (int(size[0]), int(size[1])) if size is not None else (S.WIDTH, S.HEIGHT)
    cx, cy = center if center is not None else (ow * 0.5, oh * 0.5)
    rng = random.Random(9117)
    overlay = pygame.Surface((ow, oh), pygame.SRCALPHA)
    max_r = math.hypot(ow, oh) * 0.55
    for i in range(72):
        ang = rng.uniform(0.0, math.tau)
        base_r = rng.uniform(0.08, 0.55)
        speed = rng.uniform(0.6, 1.2)
        r0 = max_r * (base_r + prog * speed)
        length = max_r * (0.05 + 0.18 * env * speed) * strength
        r1 = r0 + length
        sx = cx + math.cos(ang) * r0
        sy = cy + math.sin(ang) * r0
        ex = cx + math.cos(ang) * r1
        ey = cy + math.sin(ang) * r1
        col = (P.STEEL[4], P.CYAN[4], P.STEEL[5], P.AMBER[4])[i % 4]
        alpha = int((110 + 90 * env) * env * strength * rng.uniform(0.45, 0.9))
        if alpha <= 4:
            continue
        pygame.draw.line(overlay, (*col, min(220, alpha)),
                         (int(sx), int(sy)), (int(ex), int(ey)),
                         1 if i % 4 else 2)
    surf.blit(overlay, (0, 0))


def draw_telegraph_line(surf: pygame.Surface, start, end, color, t: float,
                        width: int = 1) -> None:
    """Blinking dashed telegraph line in world coordinates."""
    x0, y0 = float(start[0]), float(start[1])
    x1, y1 = float(end[0]), float(end[1])
    dx, dy = x1 - x0, y1 - y0
    dist = math.hypot(dx, dy)
    if dist < 1.0:
        return
    ux, uy = dx / dist, dy / dist
    bright = int(t * 14) % 2 == 0
    col = color if bright else _mix(color, P.VOID[0], 0.45)
    step = 16
    for i in range(0, int(dist), step):
        d0 = i + 2
        d1 = min(dist, i + 11)
        if d1 <= d0:
            break
        pygame.draw.line(surf, col,
                         (int(x0 + ux * d0), int(y0 + uy * d0)),
                         (int(x0 + ux * d1), int(y0 + uy * d1)), width)


def draw_telegraph_ring(surf: pygame.Surface, center, radius: int, color,
                        t: float, width: int = 1) -> None:
    """Rotating dashed warning ring in world coordinates."""
    cx, cy = int(center[0]), int(center[1])
    radius = max(4, int(radius))
    col = color if int(t * 12) % 2 == 0 else _mix(color, P.VOID[0], 0.45)
    segs = 12
    offset = t * 1.8
    for i in range(segs):
        a0 = offset + math.tau * i / segs
        a1 = a0 + math.tau / segs * 0.55
        pygame.draw.arc(surf, col,
                        (cx - radius, cy - radius, radius * 2, radius * 2),
                        a0, a1, width)


def draw_bounds_hint(surf: pygame.Surface, camera, player_pos) -> None:
    """Soft edge glow when the player approaches the arena boundary."""
    if camera is None or player_pos is None:
        return
    px, py = float(player_pos[0]), float(player_pos[1])
    b = A.ARENA_BOUNDS
    near = 60.0
    edges = []
    if px - b.left <= near:
        edges.append(("left", 1.0 - max(0.0, px - b.left) / near))
    if b.right - px <= near:
        edges.append(("right", 1.0 - max(0.0, b.right - px) / near))
    if py - b.top <= near:
        edges.append(("top", 1.0 - max(0.0, py - b.top) / near))
    if b.bottom - py <= near:
        edges.append(("bottom", 1.0 - max(0.0, b.bottom - py) / near))
    if not edges:
        return
    overlay = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
    for side, strength in edges:
        alpha = int(max(0.0, min(1.0, strength)) * 42)
        if alpha <= 0:
            continue
        col = (*P.TEAL[3], alpha)
        if side == "left":
            for x in range(0, 22):
                a = int(alpha * (1.0 - x / 22.0) ** 2)
                if a > 0:
                    overlay.fill((*P.TEAL[3], a), (x, 0, 1, S.HEIGHT))
        elif side == "right":
            for x in range(0, 22):
                a = int(alpha * (1.0 - x / 22.0) ** 2)
                if a > 0:
                    overlay.fill((*P.TEAL[3], a), (S.WIDTH - 1 - x, 0, 1, S.HEIGHT))
        elif side == "top":
            for y in range(0, 16):
                a = int(alpha * (1.0 - y / 16.0) ** 2)
                if a > 0:
                    overlay.fill((*P.TEAL[3], a), (0, y, S.WIDTH, 1))
        else:
            for y in range(0, 16):
                a = int(alpha * (1.0 - y / 16.0) ** 2)
                if a > 0:
                    overlay.fill((*P.TEAL[3], a), (0, S.HEIGHT - 1 - y, S.WIDTH, 1))
    surf.blit(overlay, (0, 0))


def draw_offscreen_pointer(surf: pygame.Surface, camera, world_pos, color,
                           t: float = 0.0) -> bool:
    """Draw a small edge arrow if ``world_pos`` is outside the viewport."""
    if camera is None or world_pos is None:
        return False
    sp = camera.world_to_screen(world_pos)
    margin = 12.0
    if margin <= sp.x <= S.WIDTH - margin and margin <= sp.y <= S.HEIGHT - margin:
        return False
    cx, cy = S.WIDTH * 0.5, S.HEIGHT * 0.5
    # Clamp the pointer onto an inset screen rectangle.
    vx, vy = sp.x - cx, sp.y - cy
    if abs(vx) < 1e-6 and abs(vy) < 1e-6:
        return False
    scale = min((S.WIDTH * 0.5 - 14) / max(1e-6, abs(vx)),
                (S.HEIGHT * 0.5 - 18) / max(1e-6, abs(vy)))
    px = cx + vx * scale
    py = cy + vy * scale
    ang = math.atan2(vy, vx)
    size = 5
    pts = [
        (px + math.cos(ang) * size, py + math.sin(ang) * size),
        (px + math.cos(ang + 2.4) * size, py + math.sin(ang + 2.4) * size),
        (px + math.cos(ang - 2.4) * size, py + math.sin(ang - 2.4) * size),
    ]
    pulse = 0.75 + 0.25 * math.sin(t * 5.0)
    col = _mix(color, S.WHITE, 0.25 * pulse)
    pygame.draw.polygon(surf, col, pts)
    return True
