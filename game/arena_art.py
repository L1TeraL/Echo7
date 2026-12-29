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
from . import art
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


_BAYER4 = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))


def _bayer(x: int, y: int) -> float:
    return (_BAYER4[int(y) & 3][int(x) & 3] + 0.5) / 16.0


def _distant_arena_landmark(surf: pygame.Surface, seed: int) -> None:
    """Quiet, asymmetric silhouettes establish scale without occupying combat.

    Watch arenas get distinct material families.  The edge is intentionally
    open (never a complete circle), the fill very dark, and the rim is far
    dimmer than projectiles or warning markers.
    """
    # Chapter 1 arena seeds follow 100 + watch*17; chapter 2 uses 400 + watch*19.
    if seed == 100 + 4 * 17:
        body, rim, seam = (14, 14, 22), (54, 43, 32), (33, 27, 24)
    elif seed == 100 + 9 * 17:
        body, rim, seam = (9, 17, 26), (31, 51, 65), (22, 33, 44)
    elif seed == 100 + 12 * 17:
        body, rim, seam = (17, 10, 25), (45, 28, 51), (34, 20, 42)
    elif seed >= 400:
        family = (seed // 19) % 3
        body, rim, seam = (
            ((12, 12, 24), (35, 38, 57), (22, 25, 39)),
            ((19, 10, 25), (51, 27, 53), (34, 20, 42)),
            ((9, 17, 24), (29, 47, 56), (19, 31, 40)),
        )[family]
    else:
        body, rim, seam = (11, 12, 21), (33, 39, 50), (23, 28, 40)

    # Crescent of a far satellite or dark world; only a sliver of its disc is
    # visible on the left.  The rightmost 80% of the arena remains unpainted.
    cx, cy = -120, 236 + seed % 37
    r = 190
    pygame.draw.circle(surf, body, (cx, cy), r)
    rect = pygame.Rect(cx - r, cy - r, 2 * r, 2 * r)
    pygame.draw.arc(surf, rim, rect, -0.75, 0.72, 2)
    pygame.draw.arc(surf, seam, rect.inflate(-10, -10), -0.59, 0.55, 2)
    for k in range(3):
        yy = cy - 36 + k * 42
        pygame.draw.lines(surf, seam, False, [(0, yy - 15), (22, yy - 7), (38, yy)], 1)

    # Damaged orbital framework, similarly cropped at right, visible through
    # its weak metallic edges rather than navigational/telegraph markings.
    x, y = S.WIDTH - 32, 255 - seed % 25
    pygame.draw.polygon(surf, body, [(x, y + 34), (x + 18, y - 28),
                                    (S.WIDTH + 24, y - 47), (S.WIDTH + 24, y + 44)])
    pygame.draw.lines(surf, seam, False,
                      [(x, y + 34), (x + 18, y - 28), (S.WIDTH + 7, y - 40)], 3)
    pygame.draw.lines(surf, rim, False,
                      [(x + 3, y + 27), (x + 19, y - 24), (S.WIDTH + 7, y - 33)], 1)
    for k in range(3):
        pygame.draw.line(surf, seam, (x + 14 + k * 5, y + 10 - k * 11),
                         (S.WIDTH + 4, y + 4 - k * 11), 1)


@lru_cache(maxsize=32)
def _nebula_surface(seed: int) -> pygame.Surface:
    """Pixel-sculpted deep-space nebula (160x90 nearest-upscaled to canvas).

    Quantised palette bands + ordered dither replace soft radial smudges, so
    the arena feels deeper without looking blurred or raising overall
    luminance above the dark-space budget.
    """
    lw, lh = 160, 90
    clouds = art._fbm_grid(lw, lh, int(seed) * 7919 + 31, octaves=4, cells=2)
    detail = art._fbm_grid(lw, lh, int(seed) * 7919 + 77, octaves=3, cells=4)
    low = pygame.Surface((lw, lh))
    deep_top = P.mix(P.VOID[0], P.VOID[1], 0.35)
    blue = P.mix(P.VOID[2], P.WATCH_BLUE, 0.34) if hasattr(P, "WATCH_BLUE") else P.VIOLET[1]
    violet = P.mix(P.VOID[2], P.VIOLET[2], 0.30)
    teal = P.mix(P.VOID[1], P.TEAL[2], 0.24)
    for y in range(lh):
        ty = y / (lh - 1)
        deep = P.mix(deep_top, P.VOID[0], ty ** 1.15)
        for x in range(lw):
            tx = x / (lw - 1)
            a = clouds[y][x]
            b = detail[y][x]
            # Diagonal galactic stream with two depth layers.
            band = 1.0 - min(1.0, abs(ty - 0.40 - 0.20 * (tx - 0.5)) * 2.2)
            mask = art._smoothstep((a - 0.42) / 0.42) * (0.25 + 0.75 * band)
            if mask <= 0.02:
                low.set_at((x, y), deep)
                continue
            hue = art._smoothstep((b - 0.46) / 0.08)
            tone = art._smoothstep((mask - 0.25) / 0.55)
            # Five discrete tone bands with ordered dither at the borders.
            q = int(max(0.0, min(0.999, tone + (_bayer(x, y) - 0.5) * 0.22)) * 5) / 5.0
            c0 = P.mix(blue, violet, hue)
            if b > 0.62 and ty > 0.45:
                c0 = P.mix(c0, teal, 0.45)
            col = P.mix(deep, c0, q * 0.72)
            # Dark dust lanes carve crisp depth, like torn cloud edges.
            dust = art._smoothstep((b - 0.56) / 0.22) * band
            if dust > 0.42:
                col = P.mix(col, P.VOID[0], 0.62)
            low.set_at((x, y), col)
    surf = pygame.transform.scale(low, (S.WIDTH, S.HEIGHT))
    # A sparse native-resolution grain of cool dust pixels adds texture
    # without brightening the field.
    rng = random.Random(int(seed) * 4177 + 9)
    for _ in range(46):
        x = rng.randrange(S.WIDTH)
        y = rng.randrange(S.HEIGHT)
        col = rng.choice((P.STEEL[1], P.BLUE[1] if hasattr(P, "BLUE") else P.VIOLET[1], P.TEAL[1]))
        surf.set_at((x, y), col)
    # One tiny distant galaxy / cluster per arena (pixel polygons, not blur).
    for _ in range(rng.randint(1, 2)):
        gx = rng.uniform(70, S.WIDTH - 70)
        gy = rng.uniform(54, S.HEIGHT - 64)
        rx = rng.uniform(5, 10)
        ry = rng.uniform(2.0, 4.0)
        angle = rng.uniform(0, math.tau)
        ca, sa = math.cos(angle), math.sin(angle)
        base = _mix(P.STEEL[2], P.VIOLET[2], 0.45)
        core = _mix(P.STEEL[4], P.STEEL[5], 0.35)
        for rr, col in ((1.0, base), (0.45, core)):
            pts = []
            for i in range(16):
                a = math.tau * i / 16
                ex = math.cos(a) * rx * rr
                ey = math.sin(a) * ry * rr
                pts.append((int(gx + ex * ca - ey * sa), int(gy + ex * sa + ey * ca)))
            pygame.draw.polygon(surf, col, pts)
    # A dim crescent moon near an edge: a readable far-depth anchor.
    mx = rng.choice((90, 150, S.WIDTH - 150, S.WIDTH - 90))
    my = rng.choice((86, 126, 212, 252))
    mr = rng.randint(9, 15)
    pygame.draw.circle(surf, P.mix(P.VOID[1], P.STEEL[1], 0.35), (mx, my), mr)
    pygame.draw.circle(surf, P.mix(P.VOID[0], P.STEEL[2], 0.30), (mx, my), mr, 1)
    pygame.draw.arc(surf, P.mix(P.STEEL[3], P.VIOLET[2], 0.35), (mx - mr, my - mr, mr * 2, mr * 2), 1.8, 3.6, 1)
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
    # The nebula layer already carries its own deep vertical gradient; blit
    # it opaque so the arena stays in the dark-space luminance budget.
    surf.blit(neb, (0, 0))
    _distant_arena_landmark(surf, seed)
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
