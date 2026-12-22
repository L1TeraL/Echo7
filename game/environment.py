"""Per-watch deep-space environment layers.

Each watch gets its own cached, low-contrast backdrop dressing: distant
planets/moons, star clusters, faint nebula veils and slowly drifting
asteroid silhouettes.  Everything is generated procedurally from the shared
palette, stays darker than gameplay objects (so readability is preserved)
and is cached per watch so the per-frame cost is just a few blits.
"""
from __future__ import annotations

import math
import random
from functools import lru_cache

import pygame

from . import art
from . import palette as P
from . import settings as S
from . import arena as A

# watch -> environment recipe.  Each entry is intentionally distinct so the
# twelve watches do not all look the same.
WATCH_STYLES: dict[int, dict] = {
    1: {"bodies": [("giant", 500, 68, 11, "cool")], "moons": [(126, 58, 6)], "clusters": [(205, 42, 10), (574, 118, 8)], "asteroids": 4, "veil": (P.WATCH_BLUE, P.WATCH_VIOLET)},
    2: {"bodies": [("crater", 112, 84, 17, "steel")], "moons": [(590, 118, 6)], "clusters": [(470, 46, 9), (300, 130, 6)], "asteroids": 3, "veil": (P.WATCH_VIOLET, P.WATCH_BLUE)},
    3: {"bodies": [("giant", 560, 66, 13, "warm")], "moons": [(214, 60, 5)], "clusters": [(260, 132, 9), (60, 130, 7)], "asteroids": 6, "veil": (P.CYAN[1], P.WATCH_BLUE)},
    4: {"bodies": [("ice", 150, 74, 14, "cyan")], "moons": [(602, 94, 8)], "clusters": [(382, 40, 11), (474, 142, 7)], "asteroids": 5, "veil": (P.VIOLET[2], P.WATCH_VIOLET)},
    5: {"bodies": [("crater", 520, 82, 19, "violet")], "moons": [(304, 52, 5)], "clusters": [(132, 50, 8), (590, 150, 6)], "asteroids": 4, "veil": (P.WATCH_VIOLET, P.VIOLET[1])},
    6: {"bodies": [("giant", 118, 70, 12, "cool")], "moons": [(574, 58, 6), (540, 104, 4)], "clusters": [(330, 46, 10), (452, 118, 8)], "asteroids": 8, "veil": (P.WATCH_BLUE, P.TEAL[1])},
    7: {"bodies": [("crater", 566, 66, 14, "rust")], "moons": [(206, 74, 7)], "clusters": [(248, 46, 10), (74, 124, 7)], "asteroids": 5, "veil": (P.AMBER[1], P.WATCH_VIOLET)},
    8: {"bodies": [("ice", 104, 80, 16, "cyan")], "moons": [(592, 116, 8)], "clusters": [(300, 40, 11), (468, 128, 7)], "asteroids": 6, "veil": (P.TEAL[2], P.WATCH_BLUE)},
    9: {"bodies": [("eclipse", 556, 74, 15, "violet")], "moons": [(128, 54, 6)], "clusters": [(262, 58, 9), (392, 136, 6)], "asteroids": 5, "veil": (P.MAGENTA[1], P.WATCH_VIOLET)},
    10: {"bodies": [("crater", 156, 68, 11, "steel"), ("ice", 578, 88, 15, "violet")], "moons": [(352, 48, 4)], "clusters": [(450, 44, 9), (70, 142, 7)], "asteroids": 7, "veil": (P.VIOLET[2], P.WATCH_BLUE)},
    11: {"bodies": [("giant", 512, 72, 14, "warm")], "moons": [(286, 118, 5)], "clusters": [(148, 46, 10), (602, 148, 6)], "asteroids": 4, "veil": (P.MAGENTA[1], P.VIOLET[2])},
    12: {"bodies": [("giant", 588, 62, 15, "amber"), ("eclipse", 96, 86, 11, "violet")], "moons": [(176, 48, 5)], "clusters": [(320, 38, 11), (476, 136, 8)], "asteroids": 3, "veil": (P.VIOLET[2], P.AMBER[1])},
}

_TINTS = {
    "cool": (206, 226, 255),
    "warm": (255, 224, 196),
    "cyan": (190, 242, 250),
    "violet": (226, 198, 255),
    "steel": (216, 226, 242),
    "rust": (255, 204, 168),
    "amber": (255, 214, 170),
}

_BACK_PAD_X = 40
_BACK_PAD_Y = 16


def _tint_sprite(sprite: pygame.Surface, tint, dim: float) -> pygame.Surface:
    out = sprite.copy()
    mul = (
        max(0, min(255, int(tint[0] * dim))),
        max(0, min(255, int(tint[1] * dim))),
        max(0, min(255, int(tint[2] * dim))),
    )
    out.fill(mul, special_flags=pygame.BLEND_RGB_MULT)
    return out


@lru_cache(maxsize=64)
def _moon_sprite(radius: int, kind: str, tint) -> pygame.Surface:
    r = max(3, int(radius))
    pad = 3
    dim = r * 2 + pad * 2
    surf = pygame.Surface((dim, dim), pygame.SRCALPHA)
    cx = cy = dim // 2
    rng = random.Random(r * 131 + (hash(kind) & 0xFF))
    base = P.mix(P.STEEL[2], tint, 0.35)
    dark = P.mix(P.VOID[2], base, 0.35)
    lit = P.mix(base, tint, 0.45)
    # Outer atmosphere hint.
    pygame.draw.circle(surf, (*P.mix(base, P.WATCH_BLUE, 0.5), 54), (cx, cy), r + 2)
    # Pixel-shaded sphere: scanline spans with upper-left key light.
    lx, ly = -0.55, -0.6
    for dy in range(-r, r + 1):
        half = int(math.sqrt(max(0.0, r * r - dy * dy)))
        for dx in range(-half, half + 1):
            nx, ny = dx / r, dy / r
            nz = math.sqrt(max(0.0, 1.0 - nx * nx - ny * ny))
            lam = max(0.0, nx * lx + ny * ly + nz * 0.62)
            col = P.mix(dark, lit, 0.18 + 0.82 * lam)
            surf.set_at((cx + dx, cy + dy), (*col, 255))
            # Subtle step-banded gradient for pixel art feel.
            if lam > 0.8 and (dx + dy) % 3 == 0:
                surf.set_at((cx + dx, cy + dy), (*P.mix(col, tint, 0.28), 255))
    if kind == "crater":
        for _ in range(max(3, r // 3)):
            a = rng.uniform(0, math.tau)
            d = rng.uniform(0.0, r * 0.58)
            cr = rng.randint(1, max(2, r // 4))
            px, py = cx + int(math.cos(a) * d), cy + int(math.sin(a) * d)
            pygame.draw.circle(surf, (*P.mix(dark, P.VOID[0], 0.35), 235), (px, py), cr)
            pygame.draw.circle(surf, (*P.mix(lit, tint, 0.3), 170), (px - 1, py - 1), max(1, cr - 1), 1)
    elif kind == "ice":
        for _ in range(max(2, r // 4)):
            a = rng.uniform(0, math.tau)
            d = rng.uniform(0, r * 0.55)
            px, py = cx + int(math.cos(a) * d), cy + int(math.sin(a) * d)
            pygame.draw.line(surf, P.mix(P.CYAN[3], tint, 0.4), (px, py - 2), (px + rng.randint(-2, 2), py + 2), 1)
    elif kind == "eclipse":
        pygame.draw.circle(surf, (*P.AMBER[3], 190), (cx, cy), r + 1, 1)
        pygame.draw.circle(surf, (*P.AMBER[5], 150), (cx - 1, cy - 1), r, 1)
    # Upper-left rim light.
    pygame.draw.arc(surf, (*P.mix(lit, tint, 0.4), 200),
                    (cx - r, cy - r, r * 2, r * 2), 1.7, 3.35, 1)
    return surf


@lru_cache(maxsize=32)
def _asteroid_sprite(radius: int, seed: int, tint) -> pygame.Surface:
    r = max(2, int(radius))
    pad = 3
    dim = r * 2 + pad * 2
    surf = pygame.Surface((dim, dim), pygame.SRCALPHA)
    cx = cy = dim // 2
    rng = random.Random(seed * 733 + r * 29)
    pts = []
    steps = 8
    for i in range(steps):
        a = math.tau * i / steps
        wob = rng.uniform(0.72, 1.08)
        pts.append((cx + math.cos(a) * r * wob, cy + math.sin(a) * r * wob))
    base = P.mix(P.STEEL[2], tint, 0.25)
    pygame.draw.polygon(surf, (*P.mix(base, P.VOID[1], 0.35), 230), pts)
    inner = [(cx + (x - cx) * 0.7, cy + (y - cy) * 0.7) for x, y in pts]
    pygame.draw.polygon(surf, (*P.mix(base, P.STEEL[4], 0.35), 230), inner)
    # One lit facet and one darker facet.
    pygame.draw.line(surf, (*P.mix(base, tint, 0.55), 220), pts[4], pts[0], 1)
    pygame.draw.line(surf, (*P.mix(base, tint, 0.55), 220), pts[0], pts[1], 1)
    pygame.draw.line(surf, (*P.mix(P.VOID[1], base, 0.35), 220), pts[2], pts[3], 1)
    return surf


@lru_cache(maxsize=64)
def _body_sprite(kind: str, radius: int, tint_name: str) -> pygame.Surface:
    tint = _TINTS.get(tint_name, _TINTS["cool"])
    if kind == "giant":
        radius = max(7, min(16, int(radius)))
        # Reuse the shared planet builder at a small radius (78..120 px with
        # rings), dimmed and tinted so it stays background dressing.
        spr = art.planet_sprite(radius)
        return _tint_sprite(spr, tint, 0.44)
    if kind == "crater":
        return _moon_sprite(int(radius), "crater", tint)
    if kind == "ice":
        return _moon_sprite(int(radius), "ice", tint)
    # eclipse / dark giant with a bright crescent rim
    return _moon_sprite(int(radius), "eclipse", tint)


@lru_cache(maxsize=64)
def _cluster_sprite(radius: int, seed: int) -> pygame.Surface:
    rng = random.Random(seed * 517 + radius * 43)
    dim = radius * 2 + 14
    surf = pygame.Surface((dim, dim), pygame.SRCALPHA)
    cx = cy = dim // 2
    art.blit_glow(surf, cx, cy, radius + 4, P.WATCH_BLUE, 34)
    # Tight core stars and a wider halo of pinpoints.
    for i in range(radius * 3):
        a = rng.uniform(0, math.tau)
        d = abs(rng.gauss(0.0, radius * 0.42))
        px = int(cx + math.cos(a) * d)
        py = int(cy + math.sin(a) * d * rng.uniform(0.55, 1.0))
        if not (0 <= px < dim and 0 <= py < dim):
            continue
        col = rng.choice((P.STEEL[3], P.STEEL[4], P.CYAN[3], P.STEEL[5], P.AMBER[3]))
        alpha = rng.randrange(90, 190)
        surf.set_at((px, py), (*col, alpha))
        if rng.random() < 0.12:
            surf.set_at((max(0, px - 1), py), (*col, alpha // 2))
            surf.set_at((min(dim - 1, px + 1), py), (*col, alpha // 2))
    return surf


class WatchEnvironment:
    """Cached layers and a few drifting asteroids for one watch."""

    def __init__(self, index: int):
        self.index = int(index)
        style = WATCH_STYLES.get(self.index, WATCH_STYLES[1])
        rng = random.Random(4100 + self.index * 97)
        bw = S.WIDTH + _BACK_PAD_X * 2
        bh = S.HEIGHT + _BACK_PAD_Y * 2
        self._back = pygame.Surface((bw, bh), pygame.SRCALPHA)
        # Soft nebula veils in two muted hues, kept above mid-screen.
        veil_a, veil_b = style["veil"]
        for i in range(5):
            cx = rng.randrange(40, S.WIDTH - 40) + _BACK_PAD_X
            cy = rng.randrange(28, 178) + _BACK_PAD_Y
            rr = rng.randrange(54, 108)
            col = veil_a if i % 2 == 0 else veil_b
            art.blit_glow(self._back, cx, cy, rr, col, rng.randrange(20, 34))
        # Distant bodies.
        for kind, x, y, radius, tint_name in style["bodies"]:
            spr = _body_sprite(kind, radius, tint_name)
            alpha = 210 if kind == "giant" else 190
            spr = spr.copy()
            # Per-instance alpha without touching the cached sprite.
            if alpha < 255:
                spr.fill((alpha, alpha, alpha, 255), special_flags=pygame.BLEND_RGBA_MULT)
            self._back.blit(spr, (int(x) + _BACK_PAD_X - spr.get_width() // 2,
                                  int(y) + _BACK_PAD_Y - spr.get_height() // 2))
        # Small moons.
        tint_name = style["bodies"][0][4] if style["bodies"] else "steel"
        tint = _TINTS.get(tint_name, _TINTS["steel"])
        for mx, my, mr in style.get("moons", ()):
            spr = _moon_sprite(int(mr), "moon", tint)
            spr2 = spr.copy()
            spr2.fill((200, 200, 200, 255), special_flags=pygame.BLEND_RGBA_MULT)
            self._back.blit(spr2, (int(mx) + _BACK_PAD_X - spr2.get_width() // 2,
                                   int(my) + _BACK_PAD_Y - spr2.get_height() // 2))
        # Star clusters.
        for ci, (cx, cy, cr) in enumerate(style.get("clusters", ())):
            spr = _cluster_sprite(int(cr), self.index * 13 + ci)
            self._back.blit(spr, (int(cx) + _BACK_PAD_X - spr.get_width() // 2,
                                  int(cy) + _BACK_PAD_Y - spr.get_height() // 2))
        # Drifting mid-ground asteroid silhouettes (kept dim and near edges).
        self._asteroids: list[tuple[pygame.Surface, float, float, float, float]] = []
        count = int(style.get("asteroids", 4))
        for i in range(count):
            ar = rng.randint(2, 5) if i % 3 else rng.randint(4, 7)
            spr = _asteroid_sprite(ar, self.index * 31 + i, tint)
            # Dim a copy once for the whole watch.
            dimmed = spr.copy()
            dimmed.fill((150, 156, 176, 255), special_flags=pygame.BLEND_RGBA_MULT)
            # Prefer upper sky and far left/right edges so the playfield stays
            # uncluttered: central lower lanes are left clear.
            if i % 2 == 0:
                x = rng.uniform(18, S.WIDTH - 18)
                y = rng.uniform(28, 150)
            else:
                side = rng.choice((0, 1))
                x = rng.uniform(14, 110) if side == 0 else rng.uniform(S.WIDTH - 110, S.WIDTH - 14)
                y = rng.uniform(120, 215)
            speed = rng.uniform(2.0, 7.0)
            drift = rng.uniform(-5.0, 5.0)
            self._asteroids.append((dimmed, x, y, speed, drift))

    def draw_back(self, surf: pygame.Surface, t: float, parallax: float = 0.0) -> None:
        ox = -_BACK_PAD_X - int(round(parallax * 0.035)) + int(round(math.sin(t * 0.07 + self.index) * 3))
        oy = -_BACK_PAD_Y
        surf.blit(self._back, (ox, oy))

    def draw_mid(self, surf: pygame.Surface, t: float, parallax: float = 0.0) -> None:
        for spr, x, y, speed, drift in self._asteroids:
            wy = (y + t * speed) % (S.HEIGHT + 40) - 20
            wx = x + math.sin(t * 0.12 + y) * drift - parallax * 0.06
            surf.blit(spr, (int(round(wx)) - spr.get_width() // 2,
                            int(round(wy)) - spr.get_height() // 2))

    def draw_back_ext(self, surf: pygame.Surface, t: float, parallax: float,
                      fw: int, fh: int, ox: int, oy: int) -> None:
        """Frame-aware backdrop: same cached layer anchored to the safe area."""
        dx = -_BACK_PAD_X - int(round(parallax * 0.035)) + int(round(math.sin(t * 0.07 + self.index) * 3))
        surf.blit(self._back, (ox + dx, oy - _BACK_PAD_Y))

    def draw_mid_ext(self, surf: pygame.Surface, t: float, parallax: float,
                     ox: int, oy: int) -> None:
        for spr, x, y, speed, drift in self._asteroids:
            wy = (y + t * speed) % (S.HEIGHT + 40) - 20
            wx = x + math.sin(t * 0.12 + y) * drift - parallax * 0.06
            surf.blit(spr, (ox + int(round(wx)) - spr.get_width() // 2,
                            oy + int(round(wy)) - spr.get_height() // 2))


@lru_cache(maxsize=16)
def get_environment(index: int) -> WatchEnvironment:
    return WatchEnvironment(int(index))


def draw_arena_dressing(surf: pygame.Surface, seed: int, t: float, camera_center) -> None:
    """Tiny distant-body overlay for the orbital arena backdrop (cached)."""
    base = _arena_dressing(seed)
    cx, cy = camera_center if camera_center is not None else A.ARENA_ANCHOR
    dx = ((cx - A.ARENA_ANCHOR[0]) * 0.03 + t * 0.5) % 32
    surf.blit(base, (-int(dx), 0), special_flags=pygame.BLEND_RGB_ADD)


@lru_cache(maxsize=16)
def _arena_dressing(seed: int) -> pygame.Surface:
    """Low-contrast additive dust and one tiny distant galaxy per arena."""
    rng = random.Random(int(seed) * 911 + 5)
    w = S.WIDTH + 32
    surf = pygame.Surface((w, S.HEIGHT))
    surf.fill((0, 0, 0))
    # Tiny tilted galaxy.
    gx = rng.randrange(90, w - 120)
    gy = rng.randrange(44, 120)
    col = P.mix(P.VIOLET[2], P.STEEL[2], 0.45)
    for i in range(18):
        a = i * 0.35
        x = gx + int(math.cos(a) * (5 + i * 0.5))
        y = gy + int(math.sin(a) * (2 + i * 0.18))
        if 0 <= x < w and 0 <= y < S.HEIGHT:
            surf.set_at((x, y), col)
    # Faint dust specks.
    for _ in range(28):
        x = rng.randrange(w)
        y = rng.randrange(24, S.HEIGHT - 24)
        v = rng.randrange(6, 15)
        surf.set_at((x, y), (v, v + 2, min(255, v + 6)))
    return surf


def draw_arena_dressing_ext(surf: pygame.Surface, seed: int, t: float,
                            camera_center, fw: int, fh: int) -> None:
    """Extended additive dressing for the full-bleed arena frame."""
    base = _arena_dressing_ext(seed, int(fw), int(fh))
    cx, cy = camera_center if camera_center is not None else A.ARENA_ANCHOR
    dx = ((cx - A.ARENA_ANCHOR[0]) * 0.03 + t * 0.5) % 32
    surf.blit(base, (-int(dx), 0), special_flags=pygame.BLEND_RGB_ADD)


@lru_cache(maxsize=16)
def _arena_dressing_ext(seed: int, fw: int, fh: int) -> pygame.Surface:
    rng = random.Random(int(seed) * 911 + 5)
    w = fw + 32
    surf = pygame.Surface((w, fh))
    surf.fill((0, 0, 0))
    gx = rng.randrange(90, max(91, w - 120))
    gy = rng.randrange(44, max(45, min(fh - 20, 160)))
    col = P.mix(P.VIOLET[2], P.STEEL[2], 0.45)
    for i in range(18):
        a = i * 0.35
        x = gx + int(math.cos(a) * (5 + i * 0.5))
        y = gy + int(math.sin(a) * (2 + i * 0.18))
        if 0 <= x < w and 0 <= y < fh:
            surf.set_at((x, y), col)
    for _ in range(int(28 * fw * fh / (S.WIDTH * S.HEIGHT)) + 8):
        x = rng.randrange(w)
        y = rng.randrange(24, max(25, fh - 24))
        v = rng.randrange(6, 15)
        surf.set_at((x, y), (v, v + 2, min(255, v + 6)))
    return surf
