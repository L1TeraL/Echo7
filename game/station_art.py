"""Procedural art for the daytime station shifts.

The station keeps the same palette and pixel grid as the space game, but adds
the pieces a third-person interior needs: metal floors, thick walls with a
visible front face, doors, solar panels, hull cracks, consoles and a small
walking Soyka sprite.
"""
from __future__ import annotations

import math
import random

import pygame

from . import art
from . import font
from . import settings as S


WALL = 12            # wall thickness in pixels
DOOR = 44            # doorway width

THEMES = {
    1: {
        "a": ((44, 42, 62), (70, 68, 96), S.AMBER),
        "b": ((32, 48, 68), (50, 74, 102), S.CYAN),
        "c": ((52, 38, 52), (80, 56, 72), S.AMBER_HOT),
        "d": ((36, 38, 64), (58, 60, 96), S.CYAN),
    },
    2: {
        "a": ((44, 42, 62), (70, 68, 96), S.AMBER),
        "b": ((46, 38, 54), (74, 58, 76), S.RED),
        "c": ((34, 42, 66), (54, 66, 100), S.CYAN),
        "d": ((36, 38, 64), (58, 60, 96), S.CYAN),
    },
    3: {
        "a": ((38, 38, 54), (64, 64, 88), S.RED),
        "b": ((36, 44, 58), (58, 70, 92), S.CYAN),
        "c": ((44, 34, 50), (70, 54, 74), S.MAGENTA),
        "d": ((40, 32, 52), (66, 54, 82), S.AMBER),
    },
}


def _hash(x: int, y: int, seed: int = 0) -> int:
    return (x * 374761393 + y * 668265263 + seed * 1442695041) & 0xFFFFFFFF


def _theme(day: int, room: str):
    return THEMES.get(day, THEMES[1]).get(room, THEMES[1]["a"])


def _shade(color, amount: int):
    return tuple(max(0, min(255, c + amount)) for c in color)


def hud_panel(surf: pygame.Surface, rect, fill=S.VOID, alpha=224, border=S.CYAN_DIM,
              cut=4, accent=None) -> pygame.Rect:
    """Chamfered corner panel used by the station HUD and overlays."""
    r = pygame.Rect(rect)
    cut = min(cut, r.width // 2, r.height // 2)
    pts = [
        (r.x + cut, r.y), (r.right - cut, r.y), (r.right, r.y + cut),
        (r.right, r.bottom - cut), (r.right - cut, r.bottom),
        (r.x + cut, r.bottom), (r.x, r.bottom - cut), (r.x, r.y + cut),
    ]
    shadow = pygame.Surface((r.width + 4, r.height + 4), pygame.SRCALPHA)
    pygame.draw.polygon(
        shadow, (0, 0, 0, 110),
        [(px - r.x + 2, py - r.y + 2) for px, py in pts],
    )
    surf.blit(shadow, (r.x - 2, r.y - 2))
    box = pygame.Surface(r.size, pygame.SRCALPHA)
    pygame.draw.polygon(box, (*fill, alpha), [(px - r.x, py - r.y) for px, py in pts])
    surf.blit(box, r.topleft)
    pygame.draw.lines(surf, border, True, pts, 2)
    pygame.draw.line(surf, S.CYAN_DARK, (r.x + cut + 2, r.y + 1),
                     (r.right - cut - 2, r.y + 1), 1)
    if accent is not None:
        pygame.draw.line(surf, accent, (r.x + cut + 2, r.y), (r.right - cut - 2, r.y), 1)
        for cx, cy, dx, dy in (
            (r.x + 1, r.y + cut + 1, 1, 1),
            (r.right - 2, r.bottom - cut - 2, -1, -1),
        ):
            surf.fill(accent, (cx, cy, 1, 1))
            surf.fill(accent, (cx + dx, cy, 1, 1))
            surf.fill(accent, (cx, cy + dy, 1, 1))
    return r


# ---------------------------------------------------------------------------
# Static map
# ---------------------------------------------------------------------------

def build_map(rooms: dict[str, pygame.Rect], doors: list[tuple[str, str, pygame.Rect]], day: int) -> pygame.Surface:
    """Pre-render floors, walls and doors of the four-room station deck."""
    width = max(r.right for r in rooms.values())
    height = max(r.bottom for r in rooms.values())
    surf = pygame.Surface((width, height))
    surf.fill(S.VOID)

    # A few stars outside the hull keep the windows and wall gaps readable.
    rng = random.Random(700 + day)
    for _ in range(110):
        x, y = rng.randrange(width), rng.randrange(height)
        surf.set_at((x, y), S.STAR_DIM if rng.random() < 0.7 else S.STAR)

    for room_id, rect in rooms.items():
        floor, wall, accent = _theme(day, room_id)
        pygame.draw.rect(surf, wall, rect)
        inner = rect.inflate(-WALL * 2, -WALL * 2)
        pygame.draw.rect(surf, floor, inner)
        _floor_detail(surf, inner, floor, accent, day, room_id)
        _wall_detail(surf, rect, inner, wall, accent, day, room_id)
        _static_props(surf, inner, day, room_id, accent)

    for _a, _b, rect in doors:
        _door(surf, rect)

    return surf


def _floor_detail(surf: pygame.Surface, inner: pygame.Rect, floor, accent,
                  day: int = 1, room_id: str = "a") -> None:
    line = _shade(floor, 10)
    for x in range(inner.x + 24, inner.right, 24):
        pygame.draw.line(surf, line, (x, inner.y), (x, inner.bottom), 1)
    for y in range(inner.y + 24, inner.bottom, 24):
        pygame.draw.line(surf, line, (inner.x, y), (inner.right, y), 1)
    # rivets at panel corners
    for x in range(inner.x + 2, inner.right, 24):
        for y in range(inner.y + 2, inner.bottom, 24):
            if _hash(x, y) % 7 == 0:
                surf.fill(S.STEEL_DARK, (x, y, 1, 2))
    for i, alpha in enumerate((90, 55, 28)):
        shade = pygame.Surface((inner.width, inner.height), pygame.SRCALPHA)
        pygame.draw.rect(shade, (0, 0, 0, alpha), (0, 0, inner.width, 5 + i * 3))
        surf.blit(shade, inner.topleft)
    # hazard strip near the bottom wall
    y = inner.bottom - 7
    for x in range(inner.x, inner.right, 12):
        col = S.AMBER if (x // 12) % 2 == 0 else S.INK
        pygame.draw.polygon(surf, col, [(x, y + 6), (x + 6, y), (x + 10, y), (x + 4, y + 6)])
    # accent floor marks
    pygame.draw.line(surf, accent, (inner.x + 8, inner.bottom - 12), (inner.x + 8 + inner.width // 3, inner.bottom - 12), 1)

    # large floor panel insets and worn scuffs so the deck is not a flat grid
    for px in range(inner.x + 24, inner.right - 20, 72):
        for py in range(inner.y + 24, inner.bottom - 20, 48):
            h = _hash(px, py, day * 11 + 3)
            if h % 3 == 0:
                pygame.draw.rect(surf, _shade(floor, 5), (px + 2, py + 2, 68, 44), 1)
            if h % 5 == 0:
                sx, sy = px + 8 + h % 30, py + 8 + (h >> 6) % 20
                pygame.draw.line(surf, _shade(floor, -7), (sx, sy), (sx + 9, sy + 2), 1)
                pygame.draw.line(surf, _shade(floor, -7), (sx + 4, sy + 4), (sx + 15, sy + 5), 1)
            if h % 7 == 0:
                surf.fill(_shade(floor, 16), (px + 34, py + 22, 2, 1))
                surf.fill(_shade(floor, 16), (px + 35, py + 21, 1, 3))

    # Day-specific floor work.  These marks are purely decorative and sit
    # under every prop and actor, so they never change walkability.
    if day == 2:
        if room_id == "c":
            # Archive hall: memory bus lines and small data nodes.
            bus = _shade(floor, 26)
            mid_y = inner.y + inner.height // 2 + 18
            pygame.draw.line(surf, bus, (inner.x + 16, mid_y), (inner.right - 16, mid_y), 1)
            for i in range(4):
                x = inner.x + 52 + i * 92
                if x >= inner.right - 20:
                    break
                pygame.draw.line(surf, S.CYAN_DARK, (x, mid_y), (x, mid_y + 14), 1)
                surf.fill(S.CYAN_DIM, (x - 1, mid_y - 1, 3, 3))
                surf.fill(S.AMBER_DIM, (x - 1, mid_y + 13, 3, 2))
        elif room_id == "d":
            # Bridge: two amber guide rails leading to the console dais.
            for dx in (-58, 58):
                x = inner.centerx + dx
                pygame.draw.line(surf, S.AMBER_DIM, (x, inner.y + 34), (x, inner.bottom - 24), 1)
        elif room_id == "b":
            # Turret bay: red floor lane between the mounts and the door.
            pygame.draw.line(surf, S.RED_DIM, (inner.x + 12, inner.bottom - 28),
                             (inner.right - 12, inner.bottom - 28), 1)
    elif day == 3:
        # Breached deck: scorch marks and hairline cracks scattered by hash.
        crack = _shade(floor, -14)
        for i in range(2):
            hx = _hash(inner.x + 17 + i * 61, inner.y + 29 + i * 43, day)
            x = inner.x + 24 + hx % max(1, inner.width - 48)
            y = inner.y + 26 + (hx >> 8) % max(1, inner.height - 52)
            pygame.draw.line(surf, crack, (x, y), (x + 7, y + 4), 1)
            pygame.draw.line(surf, crack, (x + 7, y + 4), (x + 11, y + 10), 1)
            pygame.draw.line(surf, crack, (x + 7, y + 4), (x + 13, y + 2), 1)
            pygame.draw.circle(surf, S.RED_DIM, (x + 7, y + 5), 2, 1)
        if room_id == "b":
            # Airlock bay: hazard chevrons pointing at the airlock.
            for i in range(5):
                x = inner.x + 24 + i * 70
                pygame.draw.polygon(surf, S.AMBER_DIM, [
                    (x, inner.y + 26), (x + 8, inner.y + 26), (x + 4, inner.y + 20),
                ])
        elif room_id == "d":
            # Core room: red conduits converging on the core dais.
            for dx in (-42, 42):
                x = inner.centerx + dx
                pygame.draw.line(surf, S.RED_DIM, (x, inner.y + 30), (x, inner.bottom - 40), 1)
                for y in range(inner.y + 38, inner.bottom - 46, 22):
                    surf.fill(S.AMBER_DIM, (x - 1, y, 3, 2))

    # soft ambient occlusion hugging the top and left inner walls; props and
    # actors are drawn afterwards, so wall contact shadows read as depth.
    shade = pygame.Surface((inner.width, inner.height), pygame.SRCALPHA)
    for i in range(9):
        a = int(78 * (1.0 - i / 9.0) ** 1.7)
        if a > 0:
            pygame.draw.line(shade, (0, 0, 0, a), (0, i), (inner.width, i))
    for i in range(6):
        a = int(46 * (1.0 - i / 6.0) ** 1.5)
        if a > 0:
            pygame.draw.line(shade, (0, 0, 0, a), (i, 0), (i, inner.height))
    # slightly brighter centre so lamps feel like pools of light
    for i in range(4):
        a = int(14 * (1.0 - i / 4.0))
        pygame.draw.line(shade, (255, 255, 255, a), (0, inner.height - 1 - i), (inner.width, inner.height - 1 - i))
    surf.blit(shade, inner.topleft)


def _wall_detail(surf, rect, inner, wall, accent, day, room_id) -> None:
    # front face of the bottom wall (2.5D depth) with trim, seams and bolts
    face = pygame.Rect(inner.x, inner.bottom - WALL, inner.width, WALL)
    pygame.draw.rect(surf, _shade(wall, 14), face)
    pygame.draw.line(surf, _shade(wall, 34), (face.x, face.y), (face.right - 1, face.y), 1)
    pygame.draw.line(surf, S.INK, (face.x, face.bottom - 2), (face.right - 1, face.bottom - 2), 1)
    pygame.draw.line(surf, _shade(wall, -18), (face.x, face.bottom - 3), (face.right - 1, face.bottom - 3), 1)
    # accent strip along the base, broken at regular panel seams
    pygame.draw.line(surf, accent, (face.x, face.y + 2), (face.right - 1, face.y + 2), 1)
    # warm service segments and a red emergency light: two more colour
    # families inside the cyan room.
    for x in range(face.x + 8, face.right - 20, 72):
        pygame.draw.line(surf, S.AMBER, (x, face.y + 2), (x + 18, face.y + 2), 1)
        surf.fill(S.AMBER_HOT, (x + 8, face.y + 2, 3, 1))
    for x in range(face.x + 44, face.right - 20, 144):
        art.blit_glow(surf, x, face.y + 1, 10, S.RED, 46)
        surf.fill(S.RED, (x - 1, face.y + 1, 3, 2))
    for x in range(inner.x + 44, inner.right - 8, 44):
        pygame.draw.line(surf, _shade(wall, -14), (x, face.y + 3), (x, face.bottom - 3), 1)
        surf.fill(_shade(wall, 30), (x - 10, face.y + 5, 2, 2))
    if day == 3:
        # hazard chevrons on the emergency bulkhead face
        for x in range(face.x + 6, face.right - 8, 14):
            col = S.RED_DIM if (x // 14) % 2 else S.AMBER_DIM
            pygame.draw.polygon(surf, col, [(x, face.bottom - 4), (x + 5, face.bottom - 4), (x + 8, face.y + 5), (x + 3, face.y + 5)])
    elif day == 2:
        for x in range(face.x + 10, face.right - 10, 88):
            surf.fill(S.AMBER_DIM, (x, face.y + 5, 6, 1))
            surf.fill(S.CYAN_DIM, (x + 8, face.y + 5, 2, 1))

    # top wall: highlighted inner edge, panel ribs and vent slots
    pygame.draw.line(surf, _shade(wall, 30), (inner.x, rect.y + WALL - 1), (inner.right - 1, rect.y + WALL - 1), 1)
    for x in range(inner.x + 20, inner.right - 10, 44):
        pygame.draw.line(surf, _shade(wall, 8), (x, rect.y), (x, rect.y + WALL - 2), 1)
        pygame.draw.line(surf, _shade(wall, 8), (x, inner.bottom), (x, inner.bottom + WALL - 2), 1)
        surf.fill(_shade(wall, 24), (x + 2, rect.y + 3, 1, 1))
    for x in range(inner.x + 10, inner.right - 20, 120):
        # vent grille
        vx, vy = x + 54, rect.y + 3
        if vx + 16 < inner.right - 6:
            pygame.draw.rect(surf, S.INK, (vx, vy, 16, 5))
            for gx in range(vx + 2, vx + 15, 3):
                pygame.draw.line(surf, S.STEEL_DARK, (gx, vy + 1), (gx, vy + 3), 1)

    # side wall inner faces (subtle vertical ribs)
    for side_x in (rect.x + WALL - 1, inner.right - 1):
        for y in range(rect.y + WALL + 12, inner.bottom - 12, 48):
            surf.fill(_shade(wall, 18), (side_x, y, 1, 12))

    # lamps on the top wall: fixture, glow and a faint floor reflection.
    # Every third lamp is a warm work light, so a cyan room still has amber
    # pools and the palette never collapses into one hue family.
    for index, x in enumerate(range(inner.x + 34, inner.right - 20, 76)):
        lamp = S.AMBER if index % 3 == 1 else accent
        art.blit_glow(surf, x, rect.y + WALL + 4, 18, lamp, 42)
        pygame.draw.rect(surf, S.INK, (x - 6, rect.y + WALL - 3, 12, 4))
        pygame.draw.rect(surf, S.STEEL_DARK, (x - 5, rect.y + WALL - 2, 10, 3))
        pygame.draw.rect(surf, lamp, (x - 3, rect.y + WALL - 1, 6, 1))
        surf.fill(S.WHITE if _hash(x, day) % 3 else lamp, (x - 1, rect.y + WALL - 2, 2, 1))
        pool = pygame.Surface((64, 16), pygame.SRCALPHA)
        pygame.draw.ellipse(pool, (*lamp, 22), (0, 0, 64, 16))
        surf.blit(pool, (x - 32, inner.y + 34))

    # Warm service strip at the base of the wall: a cheap practical light
    # that keeps the blue room from reading as a single monochrome block.
    strip_y = inner.bottom - 1
    pygame.draw.line(surf, S.AMBER_DIM, (inner.x + 6, strip_y), (inner.right - 6, strip_y), 1)
    for x in range(inner.x + 28, inner.right - 20, 96):
        art.blit_glow(surf, x, strip_y, 11, S.AMBER, 24)
        surf.fill(S.AMBER_HOT, (x, strip_y, 2, 1))

    if room_id == "d":
        # bridge window: the colony and the beacon are always visible from here
        win = pygame.Rect(inner.centerx - 46, rect.y + 1, 92, WALL + 8)
        pygame.draw.rect(surf, S.VOID, win)
        pygame.draw.rect(surf, S.STEEL_DARK, win.inflate(4, 4))
        pygame.draw.rect(surf, S.STEEL_DARK, win, 1)
        # distant colony ridge inside the glass
        pygame.draw.line(surf, S.STEEL_DARK, (win.x + 2, win.bottom - 3), (win.right - 3, win.bottom - 3), 1)
        for i in range(5):
            pygame.draw.circle(surf, S.STAR_DIM if i else S.STAR, (win.x + 9 + i * 18, win.y + 4 + (i % 2) * 3), 1)
        pygame.draw.rect(surf, S.STEEL_MID, (win.centerx - 3, win.y + 1, 6, win.h - 2), 1)
        pygame.draw.line(surf, S.AMBER, (win.centerx, win.y + 2), (win.centerx, win.bottom - 2), 1)
        art.blit_glow(surf, win.centerx, win.y + 7, 18, S.AMBER, 48)
        # window sill
        pygame.draw.line(surf, _shade(wall, 34), (win.x - 6, win.bottom + 2), (win.right + 5, win.bottom + 2), 1)
        pygame.draw.line(surf, S.INK, (win.x - 6, win.bottom + 3), (win.right + 5, win.bottom + 3), 1)

    if room_id == "c":
        # generator/archive trunk pipes running along the wall
        pipe_col = S.AMBER_DIM if day == 2 else S.RED_DIM if day == 3 else S.CYAN_DIM
        for i, y in enumerate((rect.y + WALL + 8, rect.y + WALL + 16)):
            pygame.draw.line(surf, S.STEEL_DARK, (inner.x, y), (inner.right, y), 3)
            pygame.draw.line(surf, _shade(S.STEEL_DARK, 24), (inner.x, y - 1), (inner.right, y - 1), 1)
            pygame.draw.line(surf, S.INK, (inner.x, y + 2), (inner.right, y + 2), 1)
        for x in range(inner.x + 18, inner.right, 40):
            pygame.draw.rect(surf, S.STEEL_MID, (x, rect.y + WALL + 5, 3, 20))
            surf.fill(pipe_col if _hash(x, day) % 4 == 0 else S.STEEL_DARK, (x + 1, rect.y + WALL + 10, 1, 2))


def _static_props(surf, inner, day, room_id, accent) -> None:
    # Shared practicals: warm work lamps with a fixture, a short stand and a
    # floor pool.  They keep the blue hull from collapsing into one hue
    # family and give every room a warm anchor the eye can navigate by.
    for i, lx in enumerate(range(inner.x + 40, inner.right - 26, 96)):
        ly = inner.y + 40 + (i % 2) * 34
        if ly > inner.bottom - 30:
            continue
        art.blit_glow(surf, lx, ly + 8, 46, S.AMBER, 128)
        pygame.draw.line(surf, S.STEEL_DARK, (lx, ly + 1), (lx, ly + 13), 1)
        pygame.draw.ellipse(surf, S.STEEL_DARK, (lx - 4, ly + 12, 9, 3))
        pygame.draw.rect(surf, S.INK, (lx - 5, ly - 3, 11, 5))
        pygame.draw.rect(surf, S.AMBER_DIM, (lx - 4, ly - 2, 9, 3))
        surf.fill(S.AMBER_HOT, (lx - 2, ly - 1, 4, 1))

    if room_id == "a":
        if day == 3:
            # corridor: floor stripe, lockers and cable trays
            pygame.draw.line(surf, S.STEEL_DARK, (inner.centerx, inner.y), (inner.centerx, inner.bottom), 1)
            for x in (inner.x + 8, inner.right - 30):
                pygame.draw.rect(surf, _shade(S.STEEL_DARK, 10), (x, inner.y + 8, 22, 34))
                pygame.draw.rect(surf, S.STEEL_MID, (x, inner.y + 8, 22, 34), 1)
                pygame.draw.line(surf, S.INK, (x + 3, inner.y + 15), (x + 19, inner.y + 15), 1)
            for y in (inner.y + 60, inner.bottom - 22):
                pygame.draw.line(surf, S.STEEL_DARK, (inner.x + 12, y), (inner.right - 12, y), 1)
            # emergency cable hatches along the corridor wall
            for i in range(3):
                x = inner.x + 44 + i * 44
                pygame.draw.rect(surf, S.STEEL_DARK, (x, inner.y + 12, 18, 9))
                pygame.draw.line(surf, S.RED_DIM, (x + 3, inner.y + 16), (x + 15, inner.y + 16), 1)
        elif day == 2:
            # narrow cargo hold: strapped crates near the top wall
            for i in range(2):
                cx = inner.right - 30
                cy = inner.y + 18 + i * 22
                pygame.draw.rect(surf, _shade(S.STEEL_DARK, 8), (cx, cy, 20, 16))
                pygame.draw.rect(surf, S.STEEL_DARK, (cx, cy, 20, 16), 1)
                pygame.draw.line(surf, accent, (cx + 3, cy + 8), (cx + 17, cy + 8), 1)
            pygame.draw.line(surf, S.AMBER_DIM, (inner.x + 10, inner.bottom - 14),
                             (inner.x + 48, inner.bottom - 14), 1)
        else:
            # cargo bay: floor markings and a couple of bolted containers
            for i in range(3):
                x = inner.x + 18 + i * 70
                body = (78, 46, 18) if i % 2 == 0 else (60, 36, 16)
                pygame.draw.rect(surf, body, (x, inner.bottom - 42, 30, 22))
                pygame.draw.rect(surf, S.AMBER_DIM, (x, inner.bottom - 42, 30, 22), 1)
                pygame.draw.rect(surf, _shade(body, 18), (x + 2, inner.bottom - 40, 26, 2))
                pygame.draw.line(surf, S.AMBER, (x + 4, inner.bottom - 32), (x + 26, inner.bottom - 32), 1)
                surf.fill(S.AMBER_HOT, (x + 6, inner.bottom - 28, 2, 2))
            pygame.draw.rect(surf, S.AMBER_DIM, (inner.x + 8, inner.y + 38, 3, 28))
    elif room_id == "b":
        if day == 1:
            # solar bay: floor rails where the panels are mounted, each on a
            # rust-amber insulated pad so the bay has a warm counterpoint.
            for i in range(3):
                x = inner.x + 34 + i * 88
                pygame.draw.rect(surf, (92, 52, 16), (x - 6, inner.y + 30, 56, 44))
                pygame.draw.rect(surf, S.AMBER, (x - 6, inner.y + 30, 56, 44), 1)
                for hx in range(x + 1, x + 46, 10):
                    pygame.draw.line(surf, S.AMBER_DIM, (hx, inner.y + 68), (hx + 5, inner.y + 68), 1)
                pygame.draw.rect(surf, S.STEEL_DARK, (x - 4, inner.y + 34, 52, 40), 1)
                pygame.draw.line(surf, S.AMBER, (x, inner.y + 72), (x + 44, inner.y + 72), 1)
        elif day == 2:
            # turret bay: short mounts under the three sockets
            for i in range(3):
                mx = inner.x + 40 + i * 58
                pygame.draw.rect(surf, S.STEEL_DARK, (mx - 16, inner.y + 34, 32, 22), 1)
                pygame.draw.line(surf, S.RED_DIM, (mx - 12, inner.y + 52), (mx + 12, inner.y + 52), 1)
                pygame.draw.rect(surf, S.CYAN_DARK, (mx - 3, inner.y + 56, 6, 2))
            for bx in (inner.x + 14, inner.right - 30):
                pygame.draw.rect(surf, _shade(S.STEEL_DARK, 8), (bx, inner.bottom - 34, 24, 18))
                pygame.draw.rect(surf, S.STEEL_DARK, (bx, inner.bottom - 34, 24, 18), 1)
                pygame.draw.line(surf, S.AMBER_DIM, (bx + 5, inner.bottom - 25), (bx + 19, inner.bottom - 25), 1)
        else:
            # airlock bay: painted approach rings and emergency benches
            cx, cy = inner.centerx, inner.centery
            pygame.draw.circle(surf, S.STEEL_DARK, (cx, cy), 38, 1)
            pygame.draw.circle(surf, S.CYAN_DARK, (cx, cy), 29, 1)
            for i in range(8):
                a = i * math.tau / 8 + 0.2
                x1 = cx + math.cos(a) * 40
                y1 = cy + math.sin(a) * 40
                x2 = cx + math.cos(a) * 46
                y2 = cy + math.sin(a) * 46
                pygame.draw.line(surf, S.AMBER_DIM, (int(x1), int(y1)), (int(x2), int(y2)), 1)
            for i in range(4):
                x = inner.x + 36 + i * 28
                pygame.draw.polygon(surf, S.AMBER_DIM, [
                    (x, inner.bottom - 18), (x + 10, inner.bottom - 18),
                    (x + 5, inner.bottom - 24),
                ])
            for x in (inner.x + 14, inner.right - 38):
                pygame.draw.rect(surf, _shade(S.STEEL_DARK, 10), (x, inner.y + 12, 24, 14))
                pygame.draw.rect(surf, S.STEEL_DARK, (x, inner.y + 12, 24, 14), 1)
    elif room_id == "c":
        if day == 1:
            # generator: bolted plates, warning paint
            pygame.draw.rect(surf, S.STEEL_DARK, (inner.right - 54, inner.bottom - 46, 40, 30), 1)
            for i in range(4):
                pygame.draw.line(surf, S.RED_DIM, (inner.x + 10 + i * 7, inner.bottom - 12), (inner.x + 16 + i * 7, inner.bottom - 20), 1)
        else:
            # archive: shelves of names along the walls
            shelves = 4 if inner.width >= 330 else 3
            for i in range(shelves):
                x = inner.x + 12 + i * 76
                pygame.draw.rect(surf, S.STEEL_DARK, (x, inner.y + 6, 58, 16))
                pygame.draw.rect(surf, S.STEEL_MID, (x, inner.y + 6, 58, 16), 1)
                for j in range(4):
                    pygame.draw.line(surf, S.CYAN_DARK, (x + 4 + j * 14, inner.y + 10), (x + 4 + j * 14, inner.y + 18), 1)
            pygame.draw.rect(surf, S.STEEL_DARK, (inner.right - 22, inner.y + 40, 14, 62))
            pygame.draw.rect(surf, S.STEEL_MID, (inner.right - 22, inner.y + 40, 14, 62), 1)
            for y in range(inner.y + 46, inner.y + 100, 9):
                surf.fill(S.CYAN_DIM, (inner.right - 19, y, 8, 1))
            if day == 2:
                # memory bus terminals along the bottom wall
                for i in range(5):
                    x = inner.x + 48 + i * 76
                    if x + 6 >= inner.right - 8:
                        break
                    pygame.draw.rect(surf, S.STEEL_DARK, (x, inner.bottom - 13, 10, 6))
                    surf.fill(S.CYAN_DIM, (x + 2, inner.bottom - 11, 6, 1))
            else:
                # fallen cables and a scorch mark from the breach
                pygame.draw.line(surf, S.STEEL_DARK, (inner.x + 24, inner.bottom - 34),
                                 (inner.x + 92, inner.bottom - 46), 2)
                pygame.draw.line(surf, S.STEEL_DARK, (inner.x + 92, inner.bottom - 46),
                                 (inner.x + 128, inner.bottom - 28), 2)
                pygame.draw.circle(surf, S.INK, (inner.right - 44, inner.bottom - 38), 14, 1)
                pygame.draw.circle(surf, S.RED_DIM, (inner.right - 44, inner.bottom - 38), 8, 1)
    elif room_id == "d":
        # bridge: console dais and cable trunk
        pygame.draw.ellipse(surf, _shade(S.STEEL_DARK, 10), (inner.centerx - 42, inner.bottom - 52, 84, 34))
        pygame.draw.ellipse(surf, S.STEEL_DARK, (inner.centerx - 42, inner.bottom - 52, 84, 34), 1)
        pygame.draw.line(surf, S.CYAN_DARK, (inner.x + 10, inner.bottom - 24), (inner.right - 10, inner.bottom - 24), 1)
        if day == 2:
            # archive bridge: amber memory rails flanking the dais
            for dx in (-64, 64):
                x = inner.centerx + dx
                pygame.draw.line(surf, S.AMBER_DIM, (x, inner.bottom - 14), (x, inner.bottom - 40), 1)
                surf.fill(S.AMBER, (x - 1, inner.bottom - 42, 3, 3))
        elif day == 3:
            # core room: conduits climbing to the beacon dais
            for dx in (-52, 52):
                x = inner.centerx + dx
                pygame.draw.line(surf, S.STEEL_DARK, (x, inner.y + 12), (x, inner.bottom - 34), 2)
                pygame.draw.line(surf, S.RED_DIM, (x, inner.y + 16), (x, inner.bottom - 40), 1)
                surf.fill(S.AMBER_DIM, (x - 1, inner.y + 20, 3, 3))


def _door(surf, rect: pygame.Rect) -> None:
    """Cut a walkable threshold through a wall and draw its frame and spill."""
    floor = (30, 30, 44)
    pygame.draw.rect(surf, floor, rect)
    # recessed threshold with tread marks
    if rect.width < rect.height:
        pygame.draw.rect(surf, _shade(floor, 10), (rect.x + 4, rect.y, rect.width - 8, rect.height))
        pygame.draw.line(surf, S.AMBER_DIM, (rect.x + 3, rect.y + 3), (rect.x + 3, rect.bottom - 4), 2)
        pygame.draw.line(surf, S.AMBER_DIM, (rect.right - 4, rect.y + 3), (rect.right - 4, rect.bottom - 4), 2)
        pygame.draw.line(surf, S.INK, (rect.x, rect.y + 2), (rect.right - 1, rect.y + 2), 2)
        pygame.draw.line(surf, S.INK, (rect.x, rect.bottom - 3), (rect.right - 1, rect.bottom - 3), 2)
        for y in range(rect.y + 7, rect.bottom - 5, 7):
            pygame.draw.line(surf, S.INK, (rect.x + 7, y), (rect.right - 8, y), 1)
            surf.fill(S.STEEL_MID, (rect.x + 4, y - 1, 1, 2))
            surf.fill(S.STEEL_MID, (rect.right - 5, y - 1, 1, 2))
        # threshold edge lights
        surf.fill(S.CYAN, (rect.centerx - 1, rect.y + 4, 2, 2))
        surf.fill(S.CYAN, (rect.centerx - 1, rect.bottom - 6, 2, 2))
    else:
        pygame.draw.rect(surf, _shade(floor, 10), (rect.x, rect.y + 4, rect.width, rect.height - 8))
        pygame.draw.line(surf, S.AMBER_DIM, (rect.x + 3, rect.y + 3), (rect.right - 4, rect.y + 3), 2)
        pygame.draw.line(surf, S.AMBER_DIM, (rect.x + 3, rect.bottom - 4), (rect.right - 4, rect.bottom - 4), 2)
        pygame.draw.line(surf, S.INK, (rect.x + 2, rect.y), (rect.x + 2, rect.bottom - 1), 2)
        pygame.draw.line(surf, S.INK, (rect.right - 3, rect.y), (rect.right - 3, rect.bottom - 1), 2)
        for x in range(rect.x + 7, rect.right - 5, 7):
            pygame.draw.line(surf, S.INK, (x, rect.y + 7), (x, rect.bottom - 8), 1)
            surf.fill(S.STEEL_MID, (x - 1, rect.y + 4, 2, 1))
            surf.fill(S.STEEL_MID, (x - 1, rect.bottom - 5, 2, 1))
        surf.fill(S.CYAN, (rect.x + 4, rect.centery - 1, 2, 2))
        surf.fill(S.CYAN, (rect.right - 6, rect.centery - 1, 2, 2))
    pygame.draw.rect(surf, S.STEEL_DARK, rect, 1)

    # soft light spill on the floor on both sides of the doorway
    spread = 34
    if rect.width < rect.height:
        area = pygame.Rect(rect.x - spread, rect.y - 4, rect.width + spread * 2, rect.height + 8)
    else:
        area = pygame.Rect(rect.x - 4, rect.y - spread, rect.width + 8, rect.height + spread * 2)
    spill = pygame.Surface(area.size, pygame.SRCALPHA)
    for i in range(4):
        alpha = 14 - i * 3
        if alpha <= 0:
            continue
        if rect.width < rect.height:
            left = pygame.Rect(i * 6, 4 + i * 2, abs(area.x - rect.x) - i * 6, area.height - 8 - i * 4)
            right = pygame.Rect(rect.right - area.x + i * 6, 4 + i * 2,
                                abs(area.right - rect.right) - i * 6, area.height - 8 - i * 4)
            pygame.draw.rect(spill, (*S.CYAN_DIM, alpha), left)
            pygame.draw.rect(spill, (*S.CYAN_DIM, alpha), right)
        else:
            top = pygame.Rect(4 + i * 2, i * 6, area.width - 8 - i * 4, abs(area.y - rect.y) - i * 6)
            bot = pygame.Rect(4 + i * 2, rect.bottom - area.y + i * 6,
                              area.width - 8 - i * 4, abs(area.bottom - rect.bottom) - i * 6)
            pygame.draw.rect(spill, (*S.CYAN_DIM, alpha), top)
            pygame.draw.rect(spill, (*S.CYAN_DIM, alpha), bot)
    surf.blit(spill, area.topleft)


# ---------------------------------------------------------------------------
# Dynamic props and tasks
# ---------------------------------------------------------------------------

def draw_solar_panel(surf, x: float, y: float, clean: float, t: float, active: bool = False) -> None:
    x, y = int(x), int(y)
    w, h = 48, 30
    frame = pygame.Rect(x - w // 2, y - h // 2, w, h)
    pygame.draw.rect(surf, S.STEEL_DARK, frame.inflate(4, 4))
    pygame.draw.rect(surf, S.CYAN_DARK, frame)
    for cx in range(frame.x + 2, frame.right - 2, 11):
        for cy in range(frame.y + 2, frame.bottom - 2, 9):
            col = S.NEBULA_B if (cx + cy) % 3 else S.CYAN_DIM
            pygame.draw.rect(surf, col, (cx, cy, 9, 7))
    # dust: the less clean, the more specks
    dust = int((1.0 - clean) * 46)
    for i in range(dust):
        hx = _hash(i, 31, x)
        dy = _hash(i, 57, y)
        px = frame.x + 2 + hx % (w - 4)
        py = frame.y + 2 + dy % (h - 4)
        surf.set_at((px, py), S.STEEL_MID if i % 3 else S.STEEL)
    if clean >= 0.999:
        art.blit_glow(surf, x, y, 28, S.CYAN, 35)
        pygame.draw.rect(surf, S.CYAN, frame.inflate(2, 2), 1)
        if int(t * 4) % 2 == 0:
            surf.fill(S.WHITE, (frame.right - 5, frame.y + 3, 2, 2))
    elif active:
        art.blit_glow(surf, x, y, 24, S.AMBER, 30)
    pygame.draw.line(surf, S.STEEL_MID, (frame.x, frame.bottom + 2), (frame.right, frame.bottom + 2), 1)


def draw_crack(surf, x: float, y: float, weld: float, t: float, breach: bool = False) -> None:
    x, y = int(x), int(y)
    size = 18 if breach else 12
    if breach:
        art.blit_glow(surf, x, y, 34, S.RED, 45)
        pygame.draw.circle(surf, S.INK, (x, y), size)
        pygame.draw.circle(surf, S.RED_DIM, (x, y), size, 2)
        pygame.draw.circle(surf, S.RED, (x, y), max(3, int(size * (1.0 - weld))), 1)
    else:
        art.blit_glow(surf, x, y, 24, S.RED, 34)
    pts = [(x, y)]
    for i in range(1, 5):
        a = 0.6 + i * 0.9
        pts.append((x + int(math.cos(a) * size * i / 4), y + int(math.sin(a) * size * i / 4)))
    if weld > 0:
        pygame.draw.lines(surf, S.AMBER_HOT, False, pts, 1)
        for i in range(1, int(weld * 6) + 1):
            px = x + (i - 3) * 3
            pygame.draw.line(surf, S.AMBER, (px, y - 4), (px + 2, y + 4), 1)
    else:
        pygame.draw.lines(surf, S.RED, False, pts, 1)
        if int(t * 9) % 3 == 0:
            surf.set_at((x + 4, y - 3), S.AMBER_HOT)


def draw_console(surf, x: float, y: float, active: bool, t: float, color=S.CYAN) -> None:
    x, y = int(x), int(y)
    pygame.draw.rect(surf, S.STEEL_DARK, (x - 13, y - 8, 26, 18))
    pygame.draw.rect(surf, S.STEEL_MID, (x - 13, y - 8, 26, 18), 1)
    screen = pygame.Rect(x - 9, y - 6, 18, 10)
    pygame.draw.rect(surf, S.INK, screen)
    if active:
        art.blit_glow(surf, x, y - 1, 16, color, 45)
        for i in range(3):
            yy = screen.y + 2 + (i * 3 + int(t * 8)) % 8
            pygame.draw.line(surf, color, (screen.x + 2, yy), (screen.right - 2, yy), 1)
        if int(t * 5) % 2 == 0:
            surf.fill(S.WHITE, (screen.x + 1, screen.y + 1, 2, 1))
    else:
        pygame.draw.line(surf, S.CYAN_DARK, (screen.x + 2, screen.centery), (screen.right - 2, screen.centery), 1)
    for i in range(3):
        pygame.draw.rect(surf, color if active and i == int(t * 4) % 3 else S.STEEL_DARK, (x - 8 + i * 6, y + 5, 3, 2))


def draw_log(surf, x: float, y: float, t: float, found: bool) -> None:
    """A small archive terminal tucked into a corner of a room."""
    x, y = int(x), int(y)
    pulse = 0.5 + 0.5 * math.sin(t * 2.6)
    glow = S.AMBER if found else S.CYAN
    art.blit_glow(surf, x, y, 14, glow, 18 + int(18 * pulse))
    pygame.draw.rect(surf, S.STEEL_DARK, (x - 8, y - 7, 16, 13))
    pygame.draw.rect(surf, S.STEEL_MID, (x - 8, y - 7, 16, 13), 1)
    screen = pygame.Rect(x - 5, y - 5, 10, 6)
    pygame.draw.rect(surf, S.INK, screen)
    pygame.draw.line(surf, glow, (screen.x + 1, screen.centery), (screen.right - 2, screen.centery), 1)
    if not found and int(t * 4) % 2 == 0:
        pygame.draw.rect(surf, S.WHITE, (screen.x + 1, screen.y + 1, 2, 1))
    pygame.draw.line(surf, S.STEEL_MID, (x - 6, y + 6), (x + 6, y + 6), 1)


def draw_airlock(surf, x: float, y: float, t: float, held: float = 0.0) -> None:
    x, y = int(x), int(y)
    art.blit_glow(surf, x, y, 42, S.CYAN, 30 + int(10 * math.sin(t * 3)))
    pygame.draw.circle(surf, S.STEEL_DARK, (x, y), 26)
    pygame.draw.circle(surf, S.STEEL_MID, (x, y), 26, 2)
    pygame.draw.circle(surf, S.INK, (x, y), 20)
    pygame.draw.circle(surf, S.CYAN_DARK, (x, y), 20, 1)
    for i in range(6):
        a = t * 0.4 + i * math.tau / 6
        pygame.draw.line(surf, S.STEEL_MID, (x, y), (x + math.cos(a) * 20, y + math.sin(a) * 20), 2)
    pygame.draw.circle(surf, S.CYAN, (x, y), 3)
    if held > 0:
        pygame.draw.arc(surf, S.CYAN, (x - 23, y - 23, 46, 46), -math.pi / 2, -math.pi / 2 + math.tau * held, 2)


def draw_core(surf, x: float, y: float, t: float, active: bool = False) -> None:
    x, y = int(x), int(y)
    art.blit_glow(surf, x, y, 50, S.AMBER, 55 if not active else 95)
    pygame.draw.rect(surf, S.STEEL_DARK, (x - 12, y - 24, 24, 48))
    pygame.draw.rect(surf, S.STEEL_MID, (x - 12, y - 24, 24, 48), 1)
    pygame.draw.rect(surf, S.INK, (x - 7, y - 20, 14, 40))
    for i in range(5):
        yy = y - 18 + i * 8
        col = S.AMBER_HOT if (i + int(t * 3)) % 3 == 0 else S.AMBER_DIM
        pygame.draw.line(surf, col, (x - 5, yy), (x + 5, yy), 1)
    pygame.draw.circle(surf, S.AMBER_HOT, (x, y), 4)
    if active:
        for i in range(2):
            r = 16 + ((t * 20 + i * 14) % 28)
            ring = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
            pygame.draw.circle(ring, (*S.AMBER, max(0, 90 - r * 3)), (r + 2, r + 2), int(r), 1)
            surf.blit(ring, (x - r - 2, y - r - 2))


def draw_kit(surf, x: float, y: float, t: float) -> None:
    x, y = int(x), int(y)
    bob = int(math.sin(t * 2.4) * 1.5)
    y += bob
    art.blit_glow(surf, x, y, 16, S.AMBER, 38)
    pygame.draw.rect(surf, S.AMBER_DIM, (x - 8, y - 6, 16, 11))
    pygame.draw.rect(surf, S.STEEL_DARK, (x - 8, y - 6, 16, 11), 1)
    pygame.draw.rect(surf, S.STEEL_MID, (x - 5, y - 8, 10, 3))
    pygame.draw.line(surf, S.AMBER_HOT, (x, y - 4), (x, y + 2), 2)
    pygame.draw.line(surf, S.AMBER_HOT, (x - 3, y - 1), (x + 3, y - 1), 2)


def draw_crate(surf, x: float, y: float, t: float, armed: bool = False) -> None:
    x, y = int(x), int(y)
    col = S.RED_DIM if armed else S.STEEL_MID
    accent = S.RED if armed else S.AMBER
    pygame.draw.rect(surf, S.INK, (x - 8, y - 8, 16, 14))
    pygame.draw.rect(surf, col, (x - 7, y - 7, 14, 12))
    pygame.draw.rect(surf, accent, (x - 7, y - 7, 14, 12), 1)
    pygame.draw.line(surf, accent, (x - 5, y - 5), (x + 5, y + 3), 1)
    pygame.draw.line(surf, accent, (x + 5, y - 5), (x - 5, y + 3), 1)
    if armed and int(t * 3) % 2 == 0:
        surf.fill(S.RED, (x - 1, y - 1, 2, 2))


def draw_socket(surf, x: float, y: float, filled: bool, t: float) -> None:
    x, y = int(x), int(y)
    pygame.draw.ellipse(surf, S.STEEL_DARK, (x - 12, y - 7, 24, 14))
    pygame.draw.ellipse(surf, S.STEEL_MID, (x - 12, y - 7, 24, 14), 1)
    if filled:
        col = S.RED if int(t * 3) % 2 else S.AMBER
        pygame.draw.rect(surf, S.INK, (x - 6, y - 6, 12, 12))
        pygame.draw.rect(surf, col, (x - 5, y - 5, 10, 10), 1)
        pygame.draw.line(surf, col, (x - 3, y), (x + 3, y), 1)
    else:
        pygame.draw.ellipse(surf, S.INK, (x - 6, y - 4, 12, 8), 1)


def draw_marker(surf, x: float, y: float, t: float, color=S.AMBER) -> None:
    y += math.sin(t * 4) * 2
    pulse = 0.5 + 0.5 * math.sin(t * 4)
    art.blit_glow(surf, x, y, 9, color, int(24 + 20 * pulse))
    pts = [(x, y - 6), (x + 5, y), (x, y + 6), (x - 5, y)]
    pygame.draw.polygon(surf, color, pts, 1)
    if pulse > 0.45:
        pygame.draw.polygon(surf, color, [(x, y - 2), (x + 1, y), (x, y + 2), (x - 1, y)])
    # small down chevron pointing at the task
    yy = y + 8 + int(pulse * 1.5)
    pygame.draw.line(surf, color, (x - 2, yy), (x, yy + 2), 1)
    pygame.draw.line(surf, color, (x + 2, yy), (x, yy + 2), 1)


# ---------------------------------------------------------------------------
# Characters
# ---------------------------------------------------------------------------

def draw_soyka(surf, x: float, y: float, facing: str, walk: float, moving: bool,
               aim: float, flash: float = 0.0, t: float = 0.0,
               carrying: bool = False, fire: float = 0.0) -> None:
    """Draw Soyka with her feet at (x, y).

    Layered pixel sprite: shadow, animated legs, suit torso with chest lamp,
    glowing backpack, helmet with visor, headlamp beam and weapon.  Optional
    flags show a carried charge and a short muzzle flash.
    """
    x, y = int(x), int(y)
    step = int(round(math.sin(walk) * 1.6)) if moving else 0
    bob = -1 if moving and int(walk * 2.0) % 2 == 0 else 0
    lit = S.WHITE if flash > 0 else S.STEEL
    suit = S.CYAN_DIM if flash <= 0 else S.WHITE
    dark = S.STEEL_DARK
    ink = S.INK

    # soft ground shadow
    pygame.draw.ellipse(surf, (10, 8, 18), (x - 8, y - 3, 16, 5))
    pygame.draw.ellipse(surf, (6, 5, 14), (x - 5, y - 2, 10, 3))

    # legs and boots (alternating stride)
    for side, off in ((-1, step), (1, -step)):
        lx = x + side * 3 - 1
        pygame.draw.rect(surf, dark, (lx, y - 6 + off, 3, 4))
        pygame.draw.rect(surf, S.STEEL_MID if not moving else S.STEEL, (lx, y - 5 + off, 1, 2))
        pygame.draw.rect(surf, ink, (lx - (1 if side < 0 else 0), y - 2 + off, 4, 2))
        surf.fill(S.STEEL_DARK, (lx + (1 if side < 0 else 0), y - 3 + off, 1, 1))

    # backpack / life support
    if facing == "up":
        pygame.draw.rect(surf, S.AMBER_DIM, (x - 4, y - 15 + bob, 8, 9))
        pygame.draw.rect(surf, ink, (x - 4, y - 15 + bob, 8, 9), 1)
        pygame.draw.line(surf, S.AMBER, (x - 2, y - 13 + bob), (x + 2, y - 13 + bob), 1)
        pygame.draw.rect(surf, S.STEEL_MID, (x - 2, y - 11 + bob, 4, 3))
        surf.fill(S.CYAN, (x - 1, y - 10 + bob, 2, 1))
    elif facing == "left":
        bx = x + 3
        pygame.draw.rect(surf, S.AMBER_DIM, (bx, y - 15 + bob, 4, 9))
        pygame.draw.rect(surf, ink, (bx, y - 15 + bob, 4, 9), 1)
        surf.fill(S.AMBER, (bx + 1, y - 12 + bob, 2, 2))
    elif facing == "right":
        bx = x - 7
        pygame.draw.rect(surf, S.AMBER_DIM, (bx, y - 15 + bob, 4, 9))
        pygame.draw.rect(surf, ink, (bx, y - 15 + bob, 4, 9), 1)
        surf.fill(S.AMBER, (bx + 1, y - 12 + bob, 2, 2))
    else:
        # tank edges visible behind the shoulders from the front
        for side in (-1, 1):
            bx = x + (4 if side > 0 else -7)
            pygame.draw.rect(surf, S.AMBER_DIM, (bx, y - 15 + bob, 3, 8))
            pygame.draw.rect(surf, ink, (bx, y - 15 + bob, 3, 8), 1)

    # torso suit
    ty = y - 14 + bob
    pygame.draw.rect(surf, suit, (x - 5, ty, 10, 9))
    pygame.draw.rect(surf, ink, (x - 5, ty, 10, 9), 1)
    pygame.draw.rect(surf, lit, (x - 4, ty + 1, 8, 1))
    # belt and chest lamp
    pygame.draw.line(surf, ink, (x - 4, ty + 6), (x + 4, ty + 6), 1)
    surf.fill(S.AMBER, (x - 2, ty + 2, 2, 1))
    if facing != "up":
        surf.fill(S.CYAN, (x + 1, ty + 3, 2, 2))
        surf.fill(S.WHITE, (x + 2, ty + 3, 1, 1))
        # shoulder lamp glow
        art.blit_glow(surf, x + 3, ty + 4, 7, S.CYAN, 18 + int(6 * math.sin(t * 5.0)))

    # arms, weapon and optional carried charge
    if carrying:
        cy = ty + 4
        if facing == "left":
            cx = x - 8
        elif facing == "right":
            cx = x + 8
        else:
            cx = x
        pulse = 0.5 + 0.5 * math.sin(t * 7.0)
        art.blit_glow(surf, cx, cy, 12, S.RED, 46 + int(24 * pulse))
        pygame.draw.circle(surf, ink, (cx, cy), 5)
        pygame.draw.circle(surf, S.RED_DIM, (cx, cy), 4)
        pygame.draw.circle(surf, S.AMBER if int(t * 6) % 2 else S.RED, (cx, cy), 3)
        pygame.draw.circle(surf, S.AMBER_HOT, (cx - 1, cy - 1), 1)
        for side in (-1, 1):
            pygame.draw.rect(surf, S.STEEL_MID, (cx + side * 5 - 1, cy - 1, 3, 3))
    elif facing == "left":
        pygame.draw.rect(surf, suit, (x - 8, ty + 1, 3, 6))
        pygame.draw.rect(surf, S.STEEL_DARK, (x - 11, ty + 3, 5, 2))
        surf.fill(S.CYAN_DIM, (x - 10, ty + 3, 2, 1))
    elif facing == "right":
        pygame.draw.rect(surf, suit, (x + 5, ty + 1, 3, 6))
        pygame.draw.rect(surf, S.STEEL_DARK, (x + 6, ty + 3, 5, 2))
        surf.fill(S.CYAN_DIM, (x + 10, ty + 3, 2, 1))
    else:
        pygame.draw.rect(surf, suit, (x - 7, ty + 1, 2, 6))
        pygame.draw.rect(surf, suit, (x + 5, ty + 1, 2, 6))
        if facing == "up":
            pygame.draw.rect(surf, S.STEEL_DARK, (x - 2, y - 17 + bob, 5, 4))
            surf.fill(S.CYAN_DIM, (x, y - 18 + bob, 1, 1))
        else:
            pygame.draw.rect(surf, S.STEEL_DARK, (x - 2, ty + 3, 5, 6))
            pygame.draw.rect(surf, ink, (x - 2, ty + 3, 5, 6), 1)
            pygame.draw.line(surf, S.CYAN, (x, ty + 4), (x, ty + 7), 1)
            surf.fill(S.AMBER, (x - 1, ty + 7, 1, 1))

    # helmet
    hy = y - 22 + bob
    pygame.draw.rect(surf, lit, (x - 4, hy, 8, 2))
    pygame.draw.rect(surf, ink, (x - 5, hy + 1, 10, 7))
    pygame.draw.rect(surf, lit, (x - 4, hy + 2, 8, 6))
    pygame.draw.rect(surf, S.STEEL_MID, (x - 2, hy + 2, 4, 1))
    if facing == "up":
        pygame.draw.rect(surf, S.CYAN_DARK, (x - 3, hy + 4, 6, 3))
        surf.fill(S.STEEL_DARK, (x - 1, hy + 5, 2, 1))
    elif facing == "left":
        pygame.draw.rect(surf, S.CYAN_DARK, (x - 4, hy + 4, 7, 3))
        pygame.draw.rect(surf, S.CYAN, (x - 4, hy + 4, 5, 2))
        surf.fill(S.WHITE, (x - 3, hy + 4, 1, 1))
        # headlamp beam
        art.blit_glow(surf, x - 9, hy + 6, 12, S.CYAN, 16)
    elif facing == "right":
        pygame.draw.rect(surf, S.CYAN_DARK, (x - 3, hy + 4, 7, 3))
        pygame.draw.rect(surf, S.CYAN, (x - 1, hy + 4, 5, 2))
        surf.fill(S.WHITE, (x + 2, hy + 4, 1, 1))
        art.blit_glow(surf, x + 9, hy + 6, 12, S.CYAN, 16)
    else:
        pygame.draw.rect(surf, S.CYAN_DARK, (x - 4, hy + 4, 8, 3))
        pygame.draw.rect(surf, S.CYAN, (x - 3, hy + 4, 6, 2))
        surf.fill(S.WHITE, (x - 2, hy + 4, 2, 1))
        surf.fill(S.CYAN_DIM, (x - 3, hy + 6, 6, 1))
        art.blit_glow(surf, x, hy + 9, 10, S.CYAN, 11)

    # antenna + blinking tip
    pygame.draw.line(surf, S.STEEL_MID, (x + 4, hy + 2), (x + 6, hy - 2), 1)
    tip = S.AMBER if int(t * 3) % 2 else S.AMBER_DIM
    surf.fill(tip, (x + 6, hy - 3, 1, 1))
    art.blit_glow(surf, x + 6, hy - 2, 5, S.AMBER, 24 if int(t * 3) % 2 else 8)

    # muzzle flash in the aim direction
    if fire > 0:
        if facing == "left":
            fx, fy = x - 12, ty + 4
        elif facing == "right":
            fx, fy = x + 12, ty + 4
        elif facing == "up":
            fx, fy = x, hy - 7
        else:
            fx, fy = x, ty + 11
        art.blit_glow(surf, fx, fy, 10, S.CYAN, 70)
        pygame.draw.line(surf, S.WHITE, (fx - 2, fy), (fx + 2, fy), 1)
        pygame.draw.line(surf, S.WHITE, (fx, fy - 2), (fx, fy + 2), 1)


def draw_dustbug(surf, x: float, y: float, t: float, flash: float = 0.0, warn: bool = False) -> None:
    x, y = int(x), int(y)
    body = S.WHITE if flash > 0 else S.STEEL_MID
    # ground shadow and scuttling legs
    pygame.draw.ellipse(surf, (10, 8, 18), (x - 7, y, 14, 4))
    for side in (-1, 1):
        for i in range(3):
            phase = int(math.sin(t * 13 + i * 2.1 + side) * 1.5)
            lx = x + side * (3 + i * 2)
            ly = y - 1 + (i - 1)
            pygame.draw.line(surf, S.STEEL_DARK, (lx, ly), (lx + side * 4, ly - 2 + phase), 1)
            pygame.draw.line(surf, S.STEEL_DARK, (lx, ly + 1), (lx + side * 3, ly + 3 - phase), 1)
    # dusty carapace with plates
    pygame.draw.ellipse(surf, S.STEEL_DARK, (x - 6, y - 6, 12, 8))
    pygame.draw.ellipse(surf, body, (x - 5, y - 5, 10, 6))
    pygame.draw.line(surf, S.STEEL_DARK, (x - 3, y - 4), (x + 3, y - 4), 1)
    pygame.draw.line(surf, S.STEEL_DARK, (x - 1, y - 5), (x - 1, y - 1), 1)
    surf.fill(S.AMBER_DIM, (x + 2, y - 3, 2, 1))
    # red eyes, brighter before a lunge
    eye = S.RED if not warn or int(t * 12) % 2 == 0 else S.AMBER_HOT
    surf.fill(eye, (x - 3, y - 3, 2, 2))
    surf.fill(eye, (x + 2, y - 3, 2, 2))
    if warn:
        art.blit_glow(surf, x, y - 2, 8, S.RED, 28)
    # drifting dust puffs under the belly
    if int(t * 4) % 3 == 0:
        surf.fill(S.STEEL_DARK, (x - 7, y + 2, 1, 1))


def draw_spark(surf, x: float, y: float, t: float, flash: float = 0.0, warn: bool = False) -> None:
    x, y = int(x), int(y)
    bob = int(math.sin(t * 5) * 2)
    y += bob
    # shadow below the hovering core
    pygame.draw.ellipse(surf, (10, 8, 18), (x - 5, y + 7 - bob, 10, 3))
    art.blit_glow(surf, x, y, 16, S.CYAN, 38 if not warn else 54)
    # outer cage ring with rotating arcs
    pygame.draw.circle(surf, S.STEEL_DARK, (x, y), 7)
    cage = S.WHITE if flash > 0 else S.STEEL
    pygame.draw.circle(surf, cage, (x, y), 5)
    pygame.draw.circle(surf, S.CYAN, (x, y), 3)
    pygame.draw.circle(surf, S.WHITE, (x - 1, y - 1), 1)
    a = t * 14
    for off in (-7, 7):
        yy = y + off + int(math.sin(a + off))
        pygame.draw.line(surf, S.STEEL_MID, (x - 9, yy), (x + 9, yy), 1)
        surf.fill(S.AMBER, (x + off, yy, 1, 1))
    surf.fill(S.RED if int(t * 8) % 2 else S.AMBER, (x - 1, y - 1, 2, 2))
    if warn:
        # contracting targeting ring telegraphs the next bolt
        r = 10 + int((t * 12) % 4)
        pygame.draw.circle(surf, S.MAGENTA, (x, y), r, 1)
        for i in range(4):
            ang = t * 3 + i * math.pi / 2
            px = x + int(math.cos(ang) * r)
            py = y + int(math.sin(ang) * r)
            surf.fill(S.WHITE, (px, py, 1, 1))


def draw_bolt(surf, x: float, y: float, t: float = 0.0) -> None:
    x, y = int(x), int(y)
    art.blit_glow(surf, x, y, 9, S.MAGENTA, 64)
    pygame.draw.circle(surf, S.INK, (x, y), 4)
    pygame.draw.circle(surf, S.MAGENTA_DIM, (x, y), 3, 1)
    pygame.draw.circle(surf, S.MAGENTA, (x, y), 2)
    surf.fill(S.WHITE, (x - 1, y - 1, 2, 2))
    # short magenta tail
    surf.fill(S.MAGENTA_DIM, (x, y - 3, 1, 1))
    surf.fill(S.MAGENTA_DIM, (x, y + 3, 1, 1))


def draw_shard(surf, x: float, y: float, t: float) -> None:
    art.draw_shard(surf, x, y, t)
    art.blit_glow(surf, x, y, 10, S.MAGENTA, 25)


def draw_prompt(surf, x: float, y: float, text: str, t: float) -> None:
    bob = int(math.sin(t * 4) * 1)
    surf.blit(font.render("E", S.INK, 1), (int(x) - 2, int(y) - 28 + bob))
    font.draw(surf, "E", int(x) - 1, int(y) - 29 + bob, S.AMBER, 1)
    font.draw(surf, text, int(x), int(y) - 18 + bob, S.WHITE, 1, "center", shadow=S.INK)


# ---------------------------------------------------------------------------
# Overlays
# ---------------------------------------------------------------------------

def minimap(surf, rooms, doors, player, tasks, day: int, choice_open=False,
            current_room=None, visited=None, t: float = 0.0) -> None:
    """Compact station map: true room proportions, doors, tasks and player."""
    import time
    now = t if t else time.monotonic()
    accent = S.CYAN if day == 1 else S.AMBER if day == 2 else S.RED
    box = pygame.Rect(S.WIDTH - 120, 42, 114, 82)
    # title chip above the frame
    hud_panel(surf, (box.x, box.y - 11, 46, 12), S.VOID, 214, S.CYAN_DARK, 3, accent)
    font.draw(surf, "КАРТА", box.x + 7, box.y - 8, S.CYAN, 1, shadow=S.INK)
    hud_panel(surf, box, S.VOID, 216, accent if choice_open else S.CYAN_DIM, 4)
    max_r = max(r.right for r in rooms.values())
    max_b = max(r.bottom for r in rooms.values())
    pad = 6
    scale = min((box.width - pad * 2) / max_r, (box.height - pad * 2) / max_b)
    map_w, map_h = max_r * scale, max_b * scale
    ox = box.x + (box.width - map_w) / 2
    oy = box.y + pad * 0.5 + (box.height - pad - map_h) / 2 + 1
    # faint scan sweep behind the rooms
    scan_y = oy + (now * 14.0) % max(1.0, map_h)
    pygame.draw.line(surf, S.CYAN_DARK, (int(ox), int(scan_y)), (int(ox + map_w), int(scan_y)), 1)
    for rid, rect in rooms.items():
        rr = pygame.Rect(int(ox + rect.x * scale), int(oy + rect.y * scale),
                         max(2, int(rect.width * scale)), max(2, int(rect.height * scale)))
        seen = visited is None or rid in visited
        is_cur = rid == current_room
        if is_cur:
            fill = (34, 58, 82) if day != 2 else (66, 48, 34)
            border = accent
        elif seen:
            fill, border = S.STEEL_DARK, S.STEEL_MID
        else:
            fill, border = S.DEEP, S.STEEL_DARK
        pygame.draw.rect(surf, fill, rr)
        if is_cur and int(now * 4) % 2 == 0:
            pygame.draw.rect(surf, S.WHITE, (rr.x, rr.y, 1, 1))
        pygame.draw.rect(surf, border, rr, 1)
        label = font.render(rid.upper(), accent if is_cur else (S.STEEL_MID if seen else S.STEEL_DARK), 1)
        surf.blit(label, (rr.centerx - label.get_width() // 2, rr.centery - 3))
    for _a, _b, drect in doors:
        dx = int(ox + drect.centerx * scale)
        dy = int(oy + drect.centery * scale)
        surf.fill(S.AMBER_DIM, (dx - 1, dy - 1, 2, 2))
        surf.fill(S.AMBER, (dx, dy, 1, 1))
    pulse = 0.5 + 0.5 * math.sin(now * 5.0)
    for task in tasks:
        if task.done:
            continue
        tx = int(ox + task.pos.x * scale)
        ty = int(oy + task.pos.y * scale)
        surf.fill(S.AMBER, (tx - 1, ty - 1, 2, 2))
        if pulse > 0.55:
            pygame.draw.circle(surf, S.AMBER_DIM, (tx, ty), 3, 1)
    px = int(ox + player.pos.x * scale)
    py = int(oy + player.pos.y * scale)
    art.blit_glow(surf, px, py, 6, S.CYAN, 60)
    pygame.draw.polygon(surf, S.CYAN, [(px, py - 3), (px + 3, py), (px, py + 3), (px - 3, py)])
    surf.fill(S.WHITE, (px, py - 1, 1, 2))
