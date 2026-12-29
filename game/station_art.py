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


WALL = 18            # wall thickness in native pixels
DOOR = 73            # doorway width in native pixels

THEMES = {
    1: {
        "a": ((44, 42, 62), (70, 68, 96), S.AMBER),
        "b": ((27, 48, 80), (45, 73, 110), S.CYAN),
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

# First shift: each room has a material, not just a colored ambient light.
# Applied only to the original first shift (chapter 2 borrows theme number 1).
_LAST_LIGHT_DAY_ONE = {
    "a": ((49, 39, 38), (76, 62, 53), S.AMBER),       # cargo / worn steel
    "b": ((25, 45, 59), (49, 68, 84), S.CYAN),       # solar / cool glass
    "c": ((53, 38, 40), (86, 62, 53), S.AMBER_HOT), # generator / heat
    "d": ((32, 46, 51), (58, 76, 76), S.CYAN),       # bridge / control deck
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

def build_map(rooms: dict[str, pygame.Rect], doors: list[tuple[str, str, pygame.Rect]],
              day: int, story_day: int | None = None) -> pygame.Surface:
    """Pre-render floors, walls and doors of the native 1068x640 deck.

    ``day`` selects the visual theme (1-3); ``story_day`` optionally adds
    chapter 2 infection/forbidden-section decals without changing the theme
    or the geometry used by chapter 1.
    """
    width = max(r.right for r in rooms.values())
    height = max(r.bottom for r in rooms.values())
    surf = pygame.Surface((width, height))
    surf.fill(S.VOID)

    # Stars outside the hull keep windows and wall gaps readable.
    rng = random.Random(700 + day)
    for _ in range(190):
        x, y = rng.randrange(width), rng.randrange(height)
        surf.set_at((x, y), S.STAR_DIM if rng.random() < 0.7 else S.STAR)

    first_shift = day == 1 and story_day in (None, 1)
    for room_id, rect in rooms.items():
        floor, wall, accent = (_LAST_LIGHT_DAY_ONE[room_id]
                               if first_shift and room_id in _LAST_LIGHT_DAY_ONE
                               else _theme(day, room_id))
        pygame.draw.rect(surf, wall, rect)
        inner = rect.inflate(-WALL * 2, -WALL * 2)
        pygame.draw.rect(surf, floor, inner)
        _floor_detail(surf, inner, floor, accent, day, room_id)
        if first_shift:
            _first_shift_landmarks(surf, inner, room_id, floor, accent)
        _wall_detail(surf, rect, inner, wall, accent, day, room_id)
        _static_props(surf, inner, day, room_id, accent)

    for _a, _b, rect in doors:
        _door(surf, rect)

    if story_day is not None and story_day >= 4:
        _story_decals(surf, rooms, int(story_day))

    return surf


def _first_shift_landmarks(surf: pygame.Surface, inner: pygame.Rect,
                           room_id: str, floor, accent) -> None:
    """Engraved signage and painted infrastructure, never collision or tasks."""
    if room_id == "b":
        # The three solar arrays are linked by a single floor service bus.
        # Low-contrast and grounded, so task cues remain dominant.
        yy = inner.y + 179
        bus_col = (52, 74, 84)
        bus_dark = (21, 33, 40)
        pygame.draw.rect(surf, bus_dark, (inner.x + 37, yy, inner.width - 74, 15))
        pygame.draw.line(surf, bus_col, (inner.x + 37, yy), (inner.right - 37, yy), 1)
        pygame.draw.line(surf, bus_col, (inner.x + 37, yy + 14), (inner.right - 37, yy + 14), 1)
        for i, cx in enumerate((127, 267, 407), start=1):
            if not inner.x + 20 <= cx <= inner.right - 20:
                continue
            pygame.draw.rect(surf, bus_col, (cx - 2, yy - 14, 4, 17))
            pygame.draw.line(surf, (78, 89, 84), (cx, yy - 14), (cx, yy + 2), 1)
            font.draw(surf, f"МАССИВ {i:02d}", cx, yy + 4, (98, 109, 108), 1, "center")
        # Rows of recessed, treaded metal under foot distinguish the solar
        # room from cargo asphalt and the control deck.
        for cx in range(inner.x + 47, inner.right - 38, 56):
            pygame.draw.rect(surf, (30, 43, 48), (cx, yy + 24, 27, 13))
            for dx in range(3, 25, 5):
                pygame.draw.line(surf, (49, 61, 65), (cx + dx, yy + 26), (cx + dx - 2, yy + 34), 1)
    else:
        # A painted sector identifier connects rooms to the map without
        # implying a new interactive object.
        label = {"a": "A / ГРУЗОВОЙ", "c": "C / ЭНЕРГИЯ", "d": "D / МОСТИК"}.get(room_id)
        if label:
            x, y = inner.x + 28, inner.y + 48
            ink = _shade(floor, 23)
            font.draw(surf, label, x, y, ink, 2)
            pygame.draw.line(surf, ink, (x, y + 20), (x + 84, y + 20), 1)


def _story_decals(surf: pygame.Surface, rooms: dict[str, pygame.Rect], story_day: int) -> None:
    """Chapter 2 set dressing: organic infection (day 5) / sealed archive (6)."""
    rng = random.Random(9100 + story_day * 17)
    if story_day == 5:
        # Slime tendrils, spore pods and hazard tags creep in from wall corners.
        for room_id, rect in rooms.items():
            inner = rect.inflate(-WALL * 2, -WALL * 2)
            corners = ((inner.x + 8, inner.y + 8, 1, 1), (inner.right - 8, inner.y + 8, -1, 1),
                       (inner.x + 8, inner.bottom - 8, 1, -1),
                       (inner.right - 8, inner.bottom - 8, -1, -1))
            for cx, cy, sx, sy in corners:
                if rng.random() < 0.25:
                    continue
                length = rng.randint(24, 58)
                px, py = cx, cy
                pts = [(px, py)]
                for step in range(4):
                    px += sx * length // 4 + rng.randint(-5, 5)
                    py += sy * rng.randint(2, 9)
                    pts.append((px, py))
                pygame.draw.lines(surf, S.INK, False, pts, 5)
                pygame.draw.lines(surf, S.MAGENTA_DIM, False, pts, 3)
                pygame.draw.lines(surf, S.AMBER_DIM, False, pts, 1)
                # Pustules along the tendril.
                for j in range(1, len(pts)):
                    if rng.random() < 0.75:
                        bx, by = pts[j]
                        pr = rng.randint(2, 4)
                        pygame.draw.circle(surf, S.INK, (bx + 2, by + 1), pr + 1)
                        pygame.draw.circle(surf, S.MAGENTA if rng.random() < 0.5 else S.AMBER_DIM,
                                           (bx, by), pr)
                        surf.fill(S.WHITE, (bx - 1, by - 1, 1, 1))
            # Floor hazard tape near a door / room edge.
            if room_id in ("b", "c", "d"):
                y = inner.bottom - 30
                for x in range(inner.x + 20, inner.x + 150, 22):
                    pygame.draw.line(surf, S.RED_DIM, (x, y), (x + 12, y - 7), 2)
                    pygame.draw.line(surf, S.AMBER_DIM, (x, y - 7), (x + 12, y), 2)
        return
    if story_day == 6:
        # Forbidden-section archive: numbered floor glyphs, founder seal rings.
        sealed = rooms.get("b") or next(iter(rooms.values()))
        inner = sealed.inflate(-WALL * 2, -WALL * 2)
        cx, cy = inner.centerx, inner.centery
        for r, col in ((92, S.AMBER_DIM), (72, S.CYAN_DARK), (50, S.STEEL_DARK)):
            pygame.draw.ellipse(surf, col, (cx - r, cy - r * 2 // 3, r * 2, r * 4 // 3), 1)
        for k in range(8):
            a = math.tau * k / 8
            x0, y0 = cx + math.cos(a) * 76, cy + math.sin(a) * 50
            x1, y1 = cx + math.cos(a) * 90, cy + math.sin(a) * 59
            pygame.draw.line(surf, S.AMBER_DIM, (int(x0), int(y0)), (int(x1), int(y1)), 2)
            surf.fill(S.AMBER, (int(x1), int(y1), 2, 2))
        core_room = rooms.get("d") or sealed
        inner_d = core_room.inflate(-WALL * 2, -WALL * 2)
        cx, cy = inner_d.centerx, inner_d.centery
        for r in (80, 58, 36):
            pygame.draw.ellipse(surf, S.CYAN_DARK if r != 58 else S.AMBER_DIM,
                                (cx - r, cy - r * 2 // 3, r * 2, r * 4 // 3), 1)
        pygame.draw.line(surf, S.AMBER_DIM, (cx - 70, cy), (cx + 70, cy), 1)
        pygame.draw.line(surf, S.CYAN_DARK, (cx, cy - 46), (cx, cy + 46), 1)
        for x in range(inner_d.x + 18, inner_d.x + 132, 26):
            pygame.draw.rect(surf, S.AMBER_DIM, (x, inner_d.bottom - 34, 12, 8), 1)
            surf.fill(S.INK, (x + 2, inner_d.bottom - 31, 8, 2))


def _floor_detail(surf: pygame.Surface, inner: pygame.Rect, floor, accent,
                  day: int = 1, room_id: str = "a") -> None:
    """Deck plates, inlaid zones, scuffs and room-specific painted work."""
    cell = 40
    line = _shade(floor, 10)
    line_dark = _shade(floor, -9)
    for x in range(inner.x + cell, inner.right, cell):
        pygame.draw.line(surf, line, (x, inner.y), (x, inner.bottom), 1)
    for y in range(inner.y + cell, inner.bottom, cell):
        pygame.draw.line(surf, line, (inner.x, y), (inner.right, y), 1)

    # Rivets and plate insets on a 3x2-cell rhythm.
    for x in range(inner.x + 2, inner.right, cell):
        for y in range(inner.y + 2, inner.bottom, cell):
            if _hash(x, y) % 7 == 0:
                surf.fill(S.STEEL_DARK, (x, y, 1, 2))
    for px in range(inner.x + cell, inner.right - 2 * cell, cell * 3):
        for py in range(inner.y + cell, inner.bottom - 2 * cell, cell * 2):
            h = _hash(px, py, day * 11 + 3)
            if h % 3 == 0:
                pygame.draw.rect(surf, _shade(floor, 6), (px + 3, py + 3, cell * 3 - 6, cell * 2 - 6), 1)
            if h % 5 == 0:
                sx, sy = px + 14 + h % 48, py + 12 + (h >> 6) % 34
                pygame.draw.line(surf, line_dark, (sx, sy), (sx + 14, sy + 3), 1)
                pygame.draw.line(surf, line_dark, (sx + 6, sy + 6), (sx + 24, sy + 8), 1)
            if h % 7 == 0:
                surf.fill(_shade(floor, 18), (px + 56, py + 36, 3, 2))
                surf.fill(_shade(floor, 18), (px + 58, py + 34, 2, 5))
                surf.fill(line_dark, (px + 18, py + 52, 9, 1))

    # Soft ambient occlusion hugging the top and left inner walls.
    shade = pygame.Surface((inner.width, inner.height), pygame.SRCALPHA)
    for i in range(15):
        a = int(86 * (1.0 - i / 15.0) ** 1.7)
        if a > 0:
            pygame.draw.line(shade, (0, 0, 0, a), (0, i), (inner.width, i))
    for i in range(10):
        a = int(52 * (1.0 - i / 10.0) ** 1.5)
        if a > 0:
            pygame.draw.line(shade, (0, 0, 0, a), (i, 0), (i, inner.height))
    for i in range(6):
        a = int(15 * (1.0 - i / 6.0))
        pygame.draw.line(shade, (255, 255, 255, a), (0, inner.height - 1 - i),
                         (inner.width, inner.height - 1 - i))
    surf.blit(shade, inner.topleft)

    # Painted colour zone: a broad, very low-contrast wash down the deck so
    # each room has a recognisable floor identity (P1-6 colour zones).
    tones = {
        (1, "a"): (S.AMBER, 11), (1, "b"): (S.CYAN, 13), (1, "c"): (S.AMBER_HOT, 9), (1, "d"): (S.CYAN, 11),
        (2, "a"): (S.AMBER, 10), (2, "b"): (S.RED, 10), (2, "c"): (S.CYAN, 12), (2, "d"): (S.AMBER, 10),
        (3, "a"): (S.RED, 10), (3, "b"): (S.CYAN, 10), (3, "c"): (S.MAGENTA, 11), (3, "d"): (S.AMBER, 13),
    }
    zone_col, zone_alpha = tones.get((day, room_id), (accent, 9))
    zone = pygame.Surface((inner.width, inner.height), pygame.SRCALPHA)
    for k in range(5):
        a = int(zone_alpha * (1.0 - k / 5.0) * 0.6)
        if a > 0:
            pygame.draw.rect(zone, (*zone_col, a), (0, inner.height // 3 + k * 10, inner.width, inner.height))
    surf.blit(zone, inner.topleft)

    # Hazard strip along the bottom wall.
    y = inner.bottom - 11
    for x in range(inner.x, inner.right, 20):
        col = S.AMBER if (x // 20) % 2 == 0 else S.INK
        pygame.draw.polygon(surf, col, [
            (x, y + 9), (x + 9, y), (x + 15, y), (x + 6, y + 9),
        ])
    # Accent floor mark and a warm guide line.
    pygame.draw.line(surf, accent, (inner.x + 14, inner.bottom - 18),
                     (inner.x + 14 + inner.width // 3, inner.bottom - 18), 1)
    for x in range(inner.x + 24, inner.right - 40, 146):
        pygame.draw.line(surf, S.AMBER_DIM, (x, inner.bottom - 21), (x + 26, inner.bottom - 21), 1)
        surf.fill(S.AMBER_HOT, (x + 10, inner.bottom - 21, 3, 1))

    # Day/room specific work marks, all native pixels.
    if day == 1:
        if room_id == "a":
            # cargo bay lane: rust painted strip with corner bolts
            lane = pygame.Rect(inner.x + 28, inner.bottom - 118, inner.width - 56, 52)
            pygame.draw.rect(surf, (70, 42, 20), lane)
            pygame.draw.rect(surf, S.AMBER_DIM, lane, 1)
            for bx in range(lane.x + 12, lane.right - 8, 44):
                pygame.draw.line(surf, S.INK, (bx, lane.y + 8), (bx, lane.bottom - 8), 2)
            for bx in (lane.x + 6, lane.right - 7):
                for by in (lane.y + 6, lane.bottom - 7):
                    surf.fill(S.AMBER, (bx, by, 2, 2))
        elif room_id == "b":
            # solar bay: cool grid inlays under the three array mounts
            for cx in (127, 267, 407):
                r = pygame.Rect(cx - 58, 130 - 50, 116, 100)
                pygame.draw.rect(surf, _shade(floor, 7), r, 1)
                for yy in range(r.y + 6, r.bottom - 4, 8):
                    surf.fill(S.CYAN_DARK, (r.x + 4, yy, 2, 1))
        elif room_id == "c":
            # generator: red hazard corner stripes and intake grille
            for i in range(8):
                x = inner.x + 26 + i * 13
                pygame.draw.line(surf, S.RED_DIM, (x, inner.bottom - 34), (x + 8, inner.bottom - 54), 2)
            for i in range(5):
                pygame.draw.line(surf, S.INK, (inner.right - 130, inner.bottom - 86 + i * 5),
                                 (inner.right - 40, inner.bottom - 86 + i * 5), 1)
        else:
            # bridge dais: concentric amber/cyan arcs
            cx, cy = inner.centerx, inner.bottom - 74
            for r, col in ((120, S.CYAN_DARK), (88, S.AMBER_DIM), (56, S.STEEL_DARK)):
                pygame.draw.ellipse(surf, col, (cx - r, cy - r // 3, r * 2, r * 2 // 3), 1)
            for dx in (-96, 96):
                pygame.draw.line(surf, S.AMBER_DIM, (cx + dx, inner.y + 40), (cx + dx, inner.bottom - 40), 1)
    elif day == 2:
        if room_id == "b":
            # turret bay: red floor lane between mounts and door
            pygame.draw.line(surf, S.RED_DIM, (inner.x + 20, inner.bottom - 40),
                             (inner.right - 20, inner.bottom - 40), 2)
            for i in range(5):
                pygame.draw.rect(surf, S.INK, (inner.x + 30 + i * 66, inner.bottom - 28, 24, 6))
        elif room_id == "c":
            # archive hall: memory bus lines and data nodes
            bus = _shade(floor, 30)
            mid_y = inner.y + inner.height // 2 + 26
            pygame.draw.line(surf, bus, (inner.x + 26, mid_y), (inner.right - 26, mid_y), 1)
            for i in range(5):
                x = inner.x + 84 + i * 124
                if x >= inner.right - 30:
                    break
                pygame.draw.line(surf, S.CYAN_DARK, (x, mid_y), (x, mid_y + 24), 1)
                surf.fill(S.CYAN_DIM, (x - 2, mid_y - 2, 5, 5))
                surf.fill(S.AMBER_DIM, (x - 2, mid_y + 22, 5, 3))
            # amber archive carpet band
            band_y = inner.bottom - 74
            for x in range(inner.x + 30, inner.right - 30, 8):
                if (x // 8) % 2 == 0:
                    surf.fill(S.AMBER_DIM, (x, band_y, 4, 2))
        elif room_id == "d":
            for dx in (-96, 96):
                x = inner.centerx + dx
                pygame.draw.line(surf, S.AMBER_DIM, (x, inner.y + 54), (x, inner.bottom - 38), 2)
                surf.fill(S.AMBER, (x - 1, inner.y + 50, 4, 4))
            cx, cy = inner.centerx, inner.bottom - 66
            pygame.draw.ellipse(surf, _shade(floor, 14), (cx - 62, cy - 32, 124, 64))
            pygame.draw.ellipse(surf, S.AMBER_DIM, (cx - 62, cy - 32, 124, 64), 1)
        else:
            # cargo column: amber cargo lane
            lane = pygame.Rect(inner.x + 20, inner.bottom - 132, inner.width - 40, 48)
            pygame.draw.rect(surf, (70, 42, 20), lane)
            pygame.draw.rect(surf, S.AMBER_DIM, lane, 1)
    else:
        # day 3: scorch marks, fractures and emergency paint everywhere
        crack = _shade(floor, -16)
        for i in range(5):
            hx = _hash(inner.x + 27 + i * 71, inner.y + 39 + i * 53, day)
            x = inner.x + 34 + hx % max(1, inner.width - 70)
            y = inner.y + 34 + (hx >> 8) % max(1, inner.height - 80)
            pygame.draw.line(surf, crack, (x, y), (x + 12, y + 7), 1)
            pygame.draw.line(surf, crack, (x + 12, y + 7), (x + 20, y + 18), 1)
            pygame.draw.line(surf, crack, (x + 12, y + 7), (x + 23, y + 3), 1)
            pygame.draw.circle(surf, S.RED_DIM, (x + 13, y + 9), 3, 1)
        if room_id == "b":
            # airlock bay: approach rings + chevrons pointing at the airlock
            cx, cy = 742, 214
            for r in (96, 76, 54):
                pygame.draw.ellipse(surf, S.STEEL_DARK if r != 76 else S.CYAN_DARK,
                                    (cx - r, cy - int(r * 0.56), r * 2, int(r * 1.12)), 1)
            for i in range(6):
                x = inner.x + 34 + i * 94
                if x < inner.right - 30:
                    pygame.draw.polygon(surf, S.AMBER_DIM, [
                        (x, inner.bottom - 34), (x + 16, inner.bottom - 34), (x + 8, inner.bottom - 46),
                    ])
        elif room_id == "c":
            cx, cy = 400, inner.bottom - 70
            for r in (72, 46):
                pygame.draw.ellipse(surf, S.RED_DIM, (cx - r, cy - r // 2, r * 2, r), 1)
            pygame.draw.circle(surf, S.INK, (cx, cy), 20)
        elif room_id == "d":
            cx = inner.centerx
            for dx in (-74, 74):
                x = cx + dx
                pygame.draw.line(surf, S.STEEL_DARK, (x, inner.y + 24), (x, inner.bottom - 54), 3)
                pygame.draw.line(surf, S.RED_DIM, (x, inner.y + 30), (x, inner.bottom - 60), 1)
                for y in range(inner.y + 40, inner.bottom - 64, 34):
                    surf.fill(S.AMBER_DIM, (x - 2, y, 5, 4))
            pygame.draw.ellipse(surf, _shade(floor, 12), (cx - 72, inner.bottom - 150, 144, 82))
            pygame.draw.ellipse(surf, S.AMBER_DIM, (cx - 72, inner.bottom - 150, 144, 82), 1)
        else:
            # corridor: red emergency strip down the centre line
            pygame.draw.line(surf, S.RED_DIM, (inner.x + 24, inner.centery + 24),
                             (inner.right - 24, inner.centery + 24), 1)


def _wall_detail(surf, rect, inner, wall, accent, day, room_id) -> None:
    """Front face, ribs, vents, lamps and windows of a native room."""
    face = pygame.Rect(inner.x, inner.bottom - WALL, inner.width, WALL)
    pygame.draw.rect(surf, _shade(wall, 14), face)
    pygame.draw.line(surf, _shade(wall, 36), (face.x, face.y), (face.right - 1, face.y), 1)
    pygame.draw.line(surf, S.INK, (face.x, face.bottom - 3), (face.right - 1, face.bottom - 3), 2)
    pygame.draw.line(surf, _shade(wall, -18), (face.x, face.bottom - 5), (face.right - 1, face.bottom - 5), 1)
    # Accent base strip, broken by warm service segments and red beacons.
    pygame.draw.line(surf, accent, (face.x, face.y + 3), (face.right - 1, face.y + 3), 1)
    for x in range(face.x + 12, face.right - 30, 118):
        pygame.draw.line(surf, S.AMBER, (x, face.y + 3), (x + 30, face.y + 3), 1)
        surf.fill(S.AMBER_HOT, (x + 13, face.y + 3, 5, 1))
    for x in range(face.x + 70, face.right - 30, 236):
        art.blit_glow(surf, x, face.y + 1, 16, S.RED, 50)
        surf.fill(S.RED, (x - 2, face.y + 1, 5, 3))
    for x in range(inner.x + 70, inner.right - 14, 73):
        pygame.draw.line(surf, _shade(wall, -14), (x, face.y + 5), (x, face.bottom - 5), 1)
        surf.fill(_shade(wall, 32), (x - 16, face.y + 8, 3, 3))
    if day == 3:
        for x in range(face.x + 10, face.right - 12, 24):
            col = S.RED_DIM if (x // 24) % 2 else S.AMBER_DIM
            pygame.draw.polygon(surf, col, [
                (x, face.bottom - 6), (x + 8, face.bottom - 6), (x + 13, face.y + 8), (x + 5, face.y + 8),
            ])
    elif day == 2:
        for x in range(face.x + 16, face.right - 16, 146):
            surf.fill(S.AMBER_DIM, (x, face.y + 8, 10, 2))
            surf.fill(S.CYAN_DIM, (x + 13, face.y + 8, 4, 2))

    # Top wall edge, ribs and vents.
    pygame.draw.line(surf, _shade(wall, 30), (inner.x, rect.y + WALL - 1), (inner.right - 1, rect.y + WALL - 1), 1)
    for x in range(inner.x + 34, inner.right - 16, 73):
        pygame.draw.line(surf, _shade(wall, 8), (x, rect.y), (x, rect.y + WALL - 3), 1)
        pygame.draw.line(surf, _shade(wall, 8), (x, inner.bottom), (x, inner.bottom + WALL - 3), 1)
        surf.fill(_shade(wall, 26), (x + 3, rect.y + 5, 2, 2))
    for x in range(inner.x + 18, inner.right - 30, 200):
        vx, vy = x + 92, rect.y + 5
        if vx + 26 < inner.right - 10:
            pygame.draw.rect(surf, S.INK, (vx, vy, 26, 8))
            for gx in range(vx + 3, vx + 24, 5):
                pygame.draw.line(surf, S.STEEL_DARK, (gx, vy + 2), (gx, vy + 5), 1)

    # Side wall inner ribs.
    for side_x in (rect.x + WALL - 1, inner.right - 1):
        for y in range(rect.y + WALL + 20, inner.bottom - 20, 80):
            surf.fill(_shade(wall, 18), (side_x, y, 1, 20))

    # Practical ceiling lamps: every third is warm so blue rooms keep amber.
    for index, x in enumerate(range(inner.x + 56, inner.right - 30, 124)):
        lamp = S.AMBER if index % 3 == 1 else accent
        art.blit_glow(surf, x, rect.y + WALL + 7, 30, lamp, 46)
        pygame.draw.rect(surf, S.INK, (x - 10, rect.y + WALL - 5, 20, 7))
        pygame.draw.rect(surf, S.STEEL_DARK, (x - 9, rect.y + WALL - 4, 18, 5))
        pygame.draw.rect(surf, lamp, (x - 6, rect.y + WALL - 2, 12, 2))
        surf.fill(S.WHITE if _hash(x, day) % 3 else lamp, (x - 2, rect.y + WALL - 3, 4, 2))
        pool = pygame.Surface((106, 26), pygame.SRCALPHA)
        pygame.draw.ellipse(pool, (*lamp, 24), (0, 0, 106, 26))
        surf.blit(pool, (x - 53, inner.y + 54))

    # Warm service strip at the base of the wall.
    strip_y = inner.bottom - 1
    pygame.draw.line(surf, S.AMBER_DIM, (inner.x + 10, strip_y), (inner.right - 10, strip_y), 1)
    for x in range(inner.x + 46, inner.right - 34, 156):
        art.blit_glow(surf, x, strip_y, 18, S.AMBER, 26)
        surf.fill(S.AMBER_HOT, (x, strip_y, 4, 1))

    if room_id == "d":
        # bridge window: colony and beacon visible from the bridge
        win = pygame.Rect(inner.centerx - 76, rect.y + 2, 152, WALL + 14)
        pygame.draw.rect(surf, S.VOID, win)
        pygame.draw.rect(surf, S.STEEL_DARK, win.inflate(6, 6))
        pygame.draw.rect(surf, S.STEEL_DARK, win, 2)
        pygame.draw.line(surf, S.STEEL_DARK, (win.x + 3, win.bottom - 5), (win.right - 4, win.bottom - 5), 1)
        for i in range(7):
            pygame.draw.circle(surf, S.STAR_DIM if i else S.STAR,
                               (win.x + 14 + i * 21, win.y + 6 + (i % 2) * 5), 1)
        pygame.draw.rect(surf, S.STEEL_MID, (win.centerx - 5, win.y + 2, 10, win.h - 4), 1)
        pygame.draw.line(surf, S.AMBER, (win.centerx, win.y + 4), (win.centerx, win.bottom - 4), 1)
        art.blit_glow(surf, win.centerx, win.y + 12, 28, S.AMBER, 52)
        pygame.draw.line(surf, _shade(wall, 36), (win.x - 10, win.bottom + 3), (win.right + 10, win.bottom + 3), 1)
        pygame.draw.line(surf, S.INK, (win.x - 10, win.bottom + 5), (win.right + 10, win.bottom + 5), 1)

    if room_id == "c":
        # trunk pipes along the wall
        pipe_col = S.AMBER_DIM if day == 2 else S.RED_DIM if day == 3 else S.CYAN_DIM
        for i, y in enumerate((rect.y + WALL + 12, rect.y + WALL + 24)):
            pygame.draw.line(surf, S.STEEL_DARK, (inner.x, y), (inner.right, y), 4)
            pygame.draw.line(surf, _shade(S.STEEL_DARK, 26), (inner.x, y - 2), (inner.right, y - 2), 1)
            pygame.draw.line(surf, S.INK, (inner.x, y + 3), (inner.right, y + 3), 1)
        for x in range(inner.x + 30, inner.right, 66):
            pygame.draw.rect(surf, S.STEEL_MID, (x, rect.y + WALL + 8, 5, 30))
            surf.fill(pipe_col if _hash(x, day) % 4 == 0 else S.STEEL_DARK, (x + 2, rect.y + WALL + 16, 1, 3))


def _static_props(surf, inner, day, room_id, accent) -> None:
    """Baked set dressing: work lamps and room-specific furniture."""
    # Shared portable work lamps with a warm pool of light.
    for i, lx in enumerate(range(inner.x + 66, inner.right - 44, 150)):
        ly = inner.y + 62 + (i % 2) * 54
        if ly > inner.bottom - 56:
            continue
        art.blit_glow(surf, lx, ly + 12, 70, S.AMBER, 122)
        art.blit_glow(surf, lx, ly + 12, 28, S.AMBER_HOT, 66)
        pygame.draw.line(surf, S.STEEL_DARK, (lx, ly + 2), (lx, ly + 22), 2)
        pygame.draw.ellipse(surf, S.STEEL_DARK, (lx - 7, ly + 20, 15, 5))
        pygame.draw.rect(surf, S.INK, (lx - 8, ly - 5, 17, 8))
        pygame.draw.rect(surf, S.STEEL_DARK, (lx - 7, ly - 4, 15, 6))
        pygame.draw.rect(surf, S.AMBER, (lx - 5, ly - 3, 11, 3))
        surf.fill(S.AMBER_HOT, (lx - 2, ly - 2, 4, 2))

    if room_id == "a":
        if day == 3:
            # corridor: lockers and emergency cable hatches
            for x in (inner.x + 12, inner.right - 58):
                pygame.draw.rect(surf, _shade(S.STEEL_DARK, 10), (x, inner.y + 12, 44, 58))
                pygame.draw.rect(surf, S.STEEL_MID, (x, inner.y + 12, 44, 58), 2)
                pygame.draw.line(surf, S.INK, (x + 4, inner.y + 26), (x + 40, inner.y + 26), 2)
                surf.fill(S.AMBER_DIM, (x + 18, inner.y + 36, 8, 2))
            for i in range(4):
                x = inner.x + 82 + i * 116
                pygame.draw.rect(surf, S.STEEL_DARK, (x, inner.y + 18, 30, 16))
                pygame.draw.rect(surf, S.STEEL_MID, (x, inner.y + 18, 30, 16), 1)
                pygame.draw.line(surf, S.RED_DIM, (x + 5, inner.y + 26), (x + 25, inner.y + 26), 2)
                surf.fill(S.AMBER_DIM, (x + 2, inner.y + 20, 4, 4))
        elif day == 2:
            # cargo hold: strapped amber containers near the top wall
            for i in range(2):
                cx = inner.right - 86
                cy = inner.y + 28 + i * 46
                body = (84, 48, 18) if i == 0 else (66, 38, 16)
                pygame.draw.rect(surf, body, (cx, cy, 44, 36))
                pygame.draw.rect(surf, S.AMBER_DIM, (cx, cy, 44, 36), 2)
                pygame.draw.line(surf, S.AMBER, (cx + 6, cy + 18), (cx + 38, cy + 18), 2)
                pygame.draw.line(surf, S.INK, (cx + 14, cy), (cx + 14, cy + 36), 2)
                surf.fill(S.AMBER_HOT, (cx + 4, cy + 4, 4, 3))
        else:
            # cargo bay: bolted amber containers along the bottom wall
            for i in range(3):
                x = inner.x + 42 + i * 126
                y = inner.bottom - 96
                body = (86, 50, 18) if i % 2 == 0 else (66, 40, 16)
                pygame.draw.rect(surf, body, (x, y, 56, 42))
                pygame.draw.rect(surf, S.STEEL_DARK, (x, y, 56, 42), 1)
                pygame.draw.rect(surf, _shade(body, 20), (x + 4, y + 4, 48, 4))
                pygame.draw.line(surf, S.AMBER, (x + 8, y + 20), (x + 48, y + 20), 2)
                pygame.draw.line(surf, S.INK, (x + 26, y), (x + 26, y + 42), 2)
                surf.fill(S.AMBER_HOT, (x + 10, y + 30, 4, 3))
                surf.fill(S.STEEL_MID, (x + 4, y + 4, 3, 3))
                surf.fill(S.STEEL_MID, (x + 49, y + 4, 3, 3))
            pygame.draw.rect(surf, S.AMBER_DIM, (inner.x + 16, inner.y + 56, 6, 62))
            pygame.draw.rect(surf, S.AMBER, (inner.x + 16, inner.y + 56, 6, 8))
    elif room_id == "b":
        if day == 1:
            # solar bay: rust-amber insulated pads under the three arrays
            for cx in (127, 267, 407):
                pad = pygame.Rect(cx - 54, 130 - 46, 108, 92)
                pygame.draw.rect(surf, (104, 58, 15), pad)
                pygame.draw.rect(surf, S.AMBER, pad, 2)
                for hx in range(pad.x + 4, pad.right - 10, 16):
                    pygame.draw.line(surf, S.AMBER_DIM, (hx, pad.bottom - 14), (hx + 8, pad.bottom - 14), 2)
                for bx, by in ((pad.x + 4, pad.y + 4), (pad.right - 8, pad.y + 4),
                               (pad.x + 4, pad.bottom - 8), (pad.right - 8, pad.bottom - 8)):
                    surf.fill(S.AMBER_HOT, (bx, by, 3, 3))
                # conduit running from the array pad to the top wall
                pygame.draw.line(surf, S.STEEL_DARK, (cx, pad.y), (cx, inner.y), 3)
                pygame.draw.line(surf, S.AMBER_DIM, (cx - 1, pad.y), (cx - 1, inner.y), 1)
        elif day == 2:
            # turret bay mounts under the three sockets
            for cx in (87, 183, 280):
                r = pygame.Rect(cx - 24, 120 - 24, 48, 42)
                pygame.draw.rect(surf, S.STEEL_DARK, r)
                pygame.draw.rect(surf, S.STEEL_MID, r, 1)
                pygame.draw.line(surf, S.RED_DIM, (r.x + 6, r.bottom - 8), (r.right - 6, r.bottom - 8), 2)
                pygame.draw.rect(surf, S.CYAN_DARK, (cx - 6, r.bottom - 14, 12, 3))
            for bx in (inner.x + 16, inner.right - 54):
                pygame.draw.rect(surf, (78, 46, 18), (bx, inner.bottom - 78, 40, 32))
                pygame.draw.rect(surf, S.AMBER_DIM, (bx, inner.bottom - 78, 40, 32), 1)
                pygame.draw.line(surf, S.AMBER, (bx + 8, inner.bottom - 62), (bx + 32, inner.bottom - 62), 2)
        else:
            # airlock bay: emergency benches near the top wall
            cx, cy = 742, 214
            for x in (inner.x + 24, inner.right - 72):
                pygame.draw.rect(surf, S.STEEL_DARK, (x, inner.y + 18, 46, 26))
                pygame.draw.rect(surf, S.STEEL_MID, (x, inner.y + 18, 46, 26), 1)
                pygame.draw.line(surf, S.AMBER_DIM, (x + 6, inner.y + 28), (x + 40, inner.y + 28), 2)
            for i in range(4):
                x = inner.x + 70 + i * 58
                pygame.draw.polygon(surf, S.AMBER_DIM, [
                    (x, inner.bottom - 30), (x + 20, inner.bottom - 30), (x + 10, inner.bottom - 46),
                ])
    elif room_id == "c":
        if day == 1:
            # generator: bolted machine block, warning paint and cables
            mx, my = inner.right - 174, inner.bottom - 134
            pygame.draw.rect(surf, S.STEEL_DARK, (mx, my, 104, 74))
            pygame.draw.rect(surf, S.STEEL_MID, (mx, my, 104, 74), 1)
            for i in range(5):
                pygame.draw.line(surf, S.INK, (mx + 14, my + 14 + i * 10), (mx + 90, my + 14 + i * 10), 2)
            surf.fill(S.RED, (mx + 8, my + 6, 8, 4))
            surf.fill(S.AMBER, (mx + 88, my + 6, 8, 4))
            for i in range(5):
                pygame.draw.line(surf, S.RED_DIM, (inner.x + 28 + i * 14, inner.bottom - 58),
                                 (inner.x + 40 + i * 14, inner.bottom - 82), 2)
            pygame.draw.line(surf, S.STEEL_DARK, (mx, my + 60), (inner.x + 60, my + 60), 4)
        else:
            # archive: shelves of names along the top wall and terminals
            shelves = 5 if inner.width >= 600 else 4
            step = (inner.width - 50) // shelves
            for i in range(shelves):
                x = inner.x + 20 + i * step
                pygame.draw.rect(surf, S.STEEL_DARK, (x, inner.y + 10, step - 16, 28))
                pygame.draw.rect(surf, S.STEEL_MID, (x, inner.y + 10, step - 16, 28), 1)
                for j in range(5):
                    col = S.AMBER_DIM if (i + j) % 5 == 0 else S.CYAN_DARK
                    pygame.draw.line(surf, col, (x + 6 + j * ((step - 28) // 5), inner.y + 16),
                                     (x + 6 + j * ((step - 28) // 5), inner.y + 32), 2)
                surf.fill(S.AMBER if i % 2 else S.CYAN, (x + 4, inner.y + 12, 4, 2))
            if day == 2:
                # reading plinths and data pedestals mid-hall so the archive
                # reads even when the camera slides past the top shelves
                for i in range(3):
                    px = inner.x + 120 + i * max(150, inner.width // 3)
                    py = inner.centery - 44 + (i % 2) * 30
                    pygame.draw.rect(surf, S.STEEL_DARK, (px - 22, py - 10, 44, 24))
                    pygame.draw.rect(surf, S.STEEL_MID, (px - 22, py - 10, 44, 24), 1)
                    pygame.draw.rect(surf, S.INK, (px - 14, py - 6, 28, 9))
                    pygame.draw.line(surf, S.CYAN, (px - 11, py - 2), (px + 11, py - 2), 1)
                    surf.fill(S.AMBER, (px + 13, py - 6, 3, 2))
                    art.blit_glow(surf, px, py - 2, 34, S.CYAN, 26)
            pygame.draw.rect(surf, S.STEEL_DARK, (inner.right - 44, inner.y + 70, 24, 108))
            pygame.draw.rect(surf, S.STEEL_MID, (inner.right - 44, inner.y + 70, 24, 108), 1)
            for y in range(inner.y + 80, inner.y + 168, 14):
                surf.fill(S.CYAN_DIM if (y // 14) % 3 else S.AMBER, (inner.right - 39, y, 14, 2))
            if day == 3:
                pygame.draw.line(surf, S.STEEL_DARK, (inner.x + 40, inner.bottom - 60),
                                 (inner.x + 154, inner.bottom - 82), 4)
                pygame.draw.line(surf, S.STEEL_DARK, (inner.x + 154, inner.bottom - 82),
                                 (inner.x + 214, inner.bottom - 48), 4)
                pygame.draw.circle(surf, S.INK, (inner.right - 92, inner.bottom - 72), 24, 2)
                pygame.draw.circle(surf, S.RED_DIM, (inner.right - 92, inner.bottom - 72), 14, 2)
    elif room_id == "d":
        # bridge: dais pedestal, cable trunk and amber memory rails
        cx, cy = inner.centerx, inner.bottom - 62
        pygame.draw.ellipse(surf, _shade(S.STEEL_DARK, 12), (cx - 74, cy - 34, 148, 68))
        pygame.draw.ellipse(surf, S.STEEL_DARK, (cx - 74, cy - 34, 148, 68), 1)
        pygame.draw.line(surf, S.CYAN_DARK, (inner.x + 20, inner.bottom - 40), (inner.right - 20, inner.bottom - 40), 2)
        for i in range(3):
            pygame.draw.rect(surf, S.STEEL_DARK, (inner.x + 36 + i * 26, inner.bottom - 36, 18, 12))
            surf.fill(S.CYAN_DIM, (inner.x + 40 + i * 26, inner.bottom - 32, 10, 2))
        if day == 2:
            for dx in (-96, 96):
                x = inner.centerx + dx
                pygame.draw.line(surf, S.AMBER_DIM, (x, inner.bottom - 24), (x, inner.bottom - 66), 2)
                surf.fill(S.AMBER, (x - 2, inner.bottom - 70, 5, 5))
        elif day == 3:
            cx = inner.centerx
            for dx in (-74, 74):
                x = cx + dx
                pygame.draw.line(surf, S.STEEL_DARK, (x, inner.y + 20), (x, inner.bottom - 54), 4)
                pygame.draw.line(surf, S.RED_DIM, (x, inner.y + 26), (x, inner.bottom - 60), 1)
                surf.fill(S.AMBER_DIM, (x - 2, inner.y + 30, 5, 5))


def _door(surf, rect: pygame.Rect) -> None:
    """Cut a walkable threshold through a wall and draw its frame and spill."""
    floor = (34, 34, 50)
    pygame.draw.rect(surf, floor, rect)
    vertical = rect.width < rect.height
    if vertical:
        pygame.draw.rect(surf, _shade(floor, 10), (rect.x + 7, rect.y, rect.width - 14, rect.height))
        pygame.draw.line(surf, S.AMBER_DIM, (rect.x + 5, rect.y + 5), (rect.x + 5, rect.bottom - 6), 3)
        pygame.draw.line(surf, S.AMBER_DIM, (rect.right - 6, rect.y + 5), (rect.right - 6, rect.bottom - 6), 3)
        pygame.draw.line(surf, S.INK, (rect.x, rect.y + 3), (rect.right - 1, rect.y + 3), 3)
        pygame.draw.line(surf, S.INK, (rect.x, rect.bottom - 5), (rect.right - 1, rect.bottom - 5), 3)
        for y in range(rect.y + 12, rect.bottom - 8, 12):
            pygame.draw.line(surf, S.INK, (rect.x + 12, y), (rect.right - 13, y), 1)
            surf.fill(S.STEEL_MID, (rect.x + 7, y - 1, 2, 3))
            surf.fill(S.STEEL_MID, (rect.right - 8, y - 1, 2, 3))
        surf.fill(S.CYAN, (rect.centerx - 2, rect.y + 7, 4, 3))
        surf.fill(S.CYAN, (rect.centerx - 2, rect.bottom - 10, 4, 3))
    else:
        pygame.draw.rect(surf, _shade(floor, 10), (rect.x, rect.y + 7, rect.width, rect.height - 14))
        pygame.draw.line(surf, S.AMBER_DIM, (rect.x + 5, rect.y + 5), (rect.right - 6, rect.y + 5), 3)
        pygame.draw.line(surf, S.AMBER_DIM, (rect.x + 5, rect.bottom - 6), (rect.right - 6, rect.bottom - 6), 3)
        pygame.draw.line(surf, S.INK, (rect.x + 3, rect.y), (rect.x + 3, rect.bottom - 1), 3)
        pygame.draw.line(surf, S.INK, (rect.right - 5, rect.y), (rect.right - 5, rect.bottom - 1), 3)
        for x in range(rect.x + 12, rect.right - 8, 12):
            pygame.draw.line(surf, S.INK, (x, rect.y + 12), (x, rect.bottom - 13), 1)
            surf.fill(S.STEEL_MID, (x - 1, rect.y + 7, 3, 2))
            surf.fill(S.STEEL_MID, (x - 1, rect.bottom - 8, 3, 2))
        surf.fill(S.CYAN, (rect.x + 7, rect.centery - 2, 3, 4))
        surf.fill(S.CYAN, (rect.right - 10, rect.centery - 2, 3, 4))
    pygame.draw.rect(surf, S.STEEL_DARK, rect, 2)

    # Soft light spill on the deck on both sides of the doorway.
    spread = 54
    if vertical:
        area = pygame.Rect(rect.x - spread, rect.y - 6, rect.width + spread * 2, rect.height + 12)
    else:
        area = pygame.Rect(rect.x - 6, rect.y - spread, rect.width + 12, rect.height + spread * 2)
    spill = pygame.Surface(area.size, pygame.SRCALPHA)
    for i in range(5):
        alpha = 16 - i * 3
        if alpha <= 0:
            continue
        if vertical:
            left = pygame.Rect(i * 10, 6 + i * 3, abs(area.x - rect.x) - i * 10, area.height - 12 - i * 6)
            right = pygame.Rect(rect.right - area.x + i * 10, 6 + i * 3,
                                abs(area.right - rect.right) - i * 10, area.height - 12 - i * 6)
            pygame.draw.rect(spill, (*S.CYAN_DIM, alpha), left)
            pygame.draw.rect(spill, (*S.CYAN_DIM, alpha), right)
        else:
            top = pygame.Rect(6 + i * 3, i * 10, area.width - 12 - i * 6, abs(area.y - rect.y) - i * 10)
            bot = pygame.Rect(6 + i * 3, rect.bottom - area.y + i * 10,
                              area.width - 12 - i * 6, abs(area.bottom - rect.bottom) - i * 10)
            pygame.draw.rect(spill, (*S.CYAN_DIM, alpha), top)
            pygame.draw.rect(spill, (*S.CYAN_DIM, alpha), bot)
    surf.blit(spill, area.topleft)


# ---------------------------------------------------------------------------
# Dynamic props and tasks
# ---------------------------------------------------------------------------

K_ART = S.WORLD_SCALE  # native redraw factor for world sprites (5/3)


class _SpritePen:
    """Native-resolution sprite pen.

    The station art was authored in the old logical pixel grid.  Rather than
    bitmap-stretching 1.667x, every primitive is re-drawn at native canvas
    coordinates (anchored at the entity position), so lines stay 1-3 crisp
    pixels and the sprite gains real native resolution instead of soft edges.
    Coordinates are accepted in logical units around the anchor.
    """

    def __init__(self, surf, ax, ay):
        self.surf = surf
        self.ax = float(ax)
        self.ay = float(ay)
        self.k = K_ART

    @property
    def lx(self) -> float:
        return self.ax / self.k

    @property
    def ly(self) -> float:
        return self.ay / self.k

    def nx(self, lx: float) -> int:
        return int(round(lx * self.k))

    def ny(self, ly: float) -> int:
        return int(round(ly * self.k))

    def _r(self, r) -> pygame.Rect:
        x, y, w, h = r
        x0, y0 = self.nx(x), self.ny(y)
        return pygame.Rect(x0, y0, max(1, self.nx(x + w) - x0), max(1, self.ny(y + h) - y0))

    def _p(self, pt):
        return (self.nx(pt[0]), self.ny(pt[1]))

    def _w(self, width):
        return 0 if not width else max(1, int(round(width * self.k)))

    def rect(self, color, r, width=0):
        pygame.draw.rect(self.surf, color, self._r(r), self._w(width))

    def line(self, color, a, b, width=1):
        pygame.draw.line(self.surf, color, self._p(a), self._p(b), self._w(width))

    def lines(self, color, points, width=1):
        pygame.draw.lines(self.surf, color, False, [self._p(p) for p in points], self._w(width))

    def circle(self, color, center, radius, width=0):
        pygame.draw.circle(self.surf, color, self._p(center), max(1, int(round(radius * self.k))), self._w(width))

    def ellipse(self, color, r, width=0):
        pygame.draw.ellipse(self.surf, color, self._r(r), self._w(width))

    def polygon(self, color, points, width=0):
        pygame.draw.polygon(self.surf, color, [self._p(p) for p in points], self._w(width))

    def arc(self, color, r, start, stop, width=1):
        pygame.draw.arc(self.surf, color, self._r(r), start, stop, self._w(width))

    def fill(self, color, r):
        self.surf.fill(color, self._r(r))

    def set_at(self, color, pos):
        self.surf.set_at(self._p(pos), color)

    def glow(self, color, lx, ly, radius, strength):
        art.blit_glow(self.surf, self.nx(lx), self.ny(ly),
                      max(1, int(round(radius * self.k))), color, strength)


def _pen(surf, x, y) -> tuple[_SpritePen, float, float]:
    pen = _SpritePen(surf, x, y)
    return pen, pen.lx, pen.ly


def draw_solar_panel(surf, x: float, y: float, clean: float, t: float, active: bool = False) -> None:
    p, x, y = _pen(surf, x, y)
    w, h = 48, 30
    frame = pygame.Rect(x - w // 2, y - h // 2, w, h)
    p.rect(S.STEEL_DARK, frame.inflate(6, 6))
    p.rect(S.STEEL_MID, frame.inflate(4, 4), 1)
    p.rect(S.CYAN_DARK, frame)
    # native solar cells with a bright top edge and thin busbars
    for cx in range(int(frame.x) + 2, int(frame.right) - 2, 11):
        for cy in range(int(frame.y) + 2, int(frame.bottom) - 2, 9):
            col = S.NEBULA_B if (cx + cy) % 3 else S.CYAN_DIM
            p.rect(col, (cx, cy, 9, 7))
            p.fill(S.CYAN_DARK, (cx + 1, cy + 1, 7, 1))
            p.fill(col, (cx + 1, cy + 2, 7, 1))
            if (cx * 7 + cy * 3) % 4 == 0:
                p.fill(S.CYAN, (cx + 3, cy + 2, 3, 1))
    # dust: the less clean, the more specks
    dust = int((1.0 - clean) * 46)
    for i in range(dust):
        hx = _hash(i, 31, int(x))
        dy = _hash(i, 57, int(y))
        px = frame.x + 2 + hx % (w - 4)
        py = frame.y + 2 + dy % (h - 4)
        p.set_at(S.STEEL_MID if i % 3 else S.STEEL, (px, py))
    if clean >= 0.999:
        p.glow(S.CYAN, x, y, 28, 35)
        p.rect(S.CYAN, frame.inflate(2, 2), 1)
        # Cyan denotes a live system; a green check has one meaning everywhere:
        # completed/recovered.  Shape, not hue alone, conveys completion.
        p.line(S.HUD_GREEN, (frame.right - 12, frame.bottom - 6),
               (frame.right - 9, frame.bottom - 3), 2)
        p.line(S.HUD_GREEN, (frame.right - 9, frame.bottom - 3),
               (frame.right - 4, frame.bottom - 10), 2)
        if int(t * 4) % 2 == 0:
            p.fill(S.WHITE, (frame.right - 5, frame.y + 3, 2, 2))
    elif active:
        p.glow(S.AMBER, x, y, 24, 30)
    p.line(S.STEEL_MID, (frame.x, frame.bottom + 2), (frame.right, frame.bottom + 2), 1)
    p.line(S.STEEL_DARK, (frame.x, frame.bottom + 4), (frame.right, frame.bottom + 4), 1)


def draw_crack(surf, x: float, y: float, weld: float, t: float, breach: bool = False) -> None:
    p, x, y = _pen(surf, x, y)
    size = 18 if breach else 12
    if breach:
        p.glow(S.RED, x, y, 34, 45)
        p.circle(S.INK, (x, y), size)
        p.circle(S.RED_DIM, (x, y), size, 2)
        p.circle(S.RED, (x, y), max(3, size * (1.0 - weld)), 1)
        # torn hull plates around the breach
        for i in range(6):
            a = i * math.tau / 6 + 0.3
            p.line(S.STEEL_DARK, (x + math.cos(a) * (size - 1), y + math.sin(a) * (size - 1)),
                   (x + math.cos(a) * (size + 4), y + math.sin(a) * (size + 4)), 1)
    else:
        p.glow(S.RED, x, y, 24, 34)
    pts = [(x, y)]
    for i in range(1, 5):
        a = 0.6 + i * 0.9
        pts.append((x + math.cos(a) * size * i / 4, y + math.sin(a) * size * i / 4))
    if weld > 0:
        p.lines(S.AMBER_HOT, pts, 1)
        p.lines(S.WHITE, pts[:max(2, int(weld * 4) + 1)], 1)
        for i in range(1, int(weld * 6) + 1):
            px = x + (i - 3) * 3
            p.line(S.AMBER, (px, y - 4), (px + 2, y + 4), 1)
    else:
        p.lines(S.RED, pts, 1)
        if int(t * 9) % 3 == 0:
            p.set_at(S.AMBER_HOT, (x + 4, y - 3))


def draw_console(surf, x: float, y: float, active: bool, t: float, color=S.CYAN) -> None:
    p, x, y = _pen(surf, x, y)
    p.rect(S.STEEL_DARK, (x - 13, y - 8, 26, 18))
    p.rect(S.STEEL_MID, (x - 13, y - 8, 26, 18), 1)
    screen = pygame.Rect(x - 9, y - 6, 18, 10)
    p.rect(S.INK, screen)
    if active:
        p.glow(color, x, y - 1, 16, 45)
        for i in range(3):
            yy = screen.y + 2 + (i * 3 + int(t * 8)) % 8
            p.line(color, (screen.x + 2, yy), (screen.right - 2, yy), 1)
        if int(t * 5) % 2 == 0:
            p.fill(S.WHITE, (screen.x + 1, screen.y + 1, 2, 1))
    else:
        p.line(S.CYAN_DARK, (screen.x + 2, screen.centery), (screen.right - 2, screen.centery), 1)
    for i in range(3):
        col = color if active and i == int(t * 4) % 3 else S.STEEL_DARK
        p.rect(col, (x - 8 + i * 6, y + 5, 3, 2))
    # console legs and a warm status pip
    p.line(S.STEEL_DARK, (x - 10, y + 10), (x - 10, y + 15), 2)
    p.line(S.STEEL_DARK, (x + 10, y + 10), (x + 10, y + 15), 2)
    p.set_at(S.AMBER if active else S.STEEL_MID, (x + 10, y - 6))


def draw_log(surf, x: float, y: float, t: float, found: bool) -> None:
    """A small archive terminal tucked into a corner of a room."""
    p, x, y = _pen(surf, x, y)
    pulse = 0.5 + 0.5 * math.sin(t * 2.6)
    glow = S.AMBER if found else S.CYAN
    p.glow(glow, x, y, 14, 18 + int(18 * pulse))
    p.rect(S.STEEL_DARK, (x - 8, y - 7, 16, 13))
    p.rect(S.STEEL_MID, (x - 8, y - 7, 16, 13), 1)
    screen = pygame.Rect(x - 5, y - 5, 10, 6)
    p.rect(S.INK, screen)
    p.line(glow, (screen.x + 1, screen.centery), (screen.right - 2, screen.centery), 1)
    if not found and int(t * 4) % 2 == 0:
        p.rect(S.WHITE, (screen.x + 1, screen.y + 1, 2, 1))
    p.line(S.STEEL_MID, (x - 6, y + 6), (x + 6, y + 6), 1)
    p.fill(S.AMBER if found else S.CYAN_DIM, (x - 6, y + 7, 3, 1))


def draw_airlock(surf, x: float, y: float, t: float, held: float = 0.0) -> None:
    p, x, y = _pen(surf, x, y)
    p.glow(S.CYAN, x, y, 42, 30 + int(10 * math.sin(t * 3)))
    p.circle(S.STEEL_DARK, (x, y), 26)
    p.circle(S.STEEL_MID, (x, y), 26, 2)
    p.circle(S.INK, (x, y), 20)
    p.circle(S.CYAN_DARK, (x, y), 20, 1)
    for i in range(6):
        a = t * 0.4 + i * math.tau / 6
        p.line(S.STEEL_MID, (x, y), (x + math.cos(a) * 20, y + math.sin(a) * 20), 2)
        p.fill(S.AMBER_DIM, (x + math.cos(a) * 23 - 0.5, y + math.sin(a) * 23 - 0.5, 1.5, 1.5))
    p.circle(S.CYAN, (x, y), 3)
    p.fill(S.WHITE, (x - 1, y - 1, 2, 2))
    if held > 0:
        p.arc(S.CYAN, (x - 23, y - 23, 46, 46), -math.pi / 2, -math.pi / 2 + math.tau * held, 2)


def draw_core(surf, x: float, y: float, t: float, active: bool = False) -> None:
    p, x, y = _pen(surf, x, y)
    p.glow(S.AMBER, x, y, 50, 55 if not active else 95)
    p.rect(S.STEEL_DARK, (x - 12, y - 24, 24, 48))
    p.rect(S.STEEL_MID, (x - 12, y - 24, 24, 48), 1)
    p.rect(S.INK, (x - 7, y - 20, 14, 40))
    for i in range(5):
        yy = y - 18 + i * 8
        col = S.AMBER_HOT if (i + int(t * 3)) % 3 == 0 else S.AMBER_DIM
        p.line(col, (x - 5, yy), (x + 5, yy), 1)
    p.circle(S.AMBER_HOT, (x, y), 4)
    p.circle(S.WHITE, (x, y), 1.5)
    if active:
        for i in range(2):
            r = 16 + ((t * 20 + i * 14) % 28)
            ring = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
            pygame.draw.circle(ring, (*S.AMBER, max(0, 90 - r * 3)), (r + 2, r + 2), int(r), 1)
            surf.blit(ring, (p.nx(x) - r - 2, p.ny(y) - r - 2))


def draw_kit(surf, x: float, y: float, t: float) -> None:
    p, x, y = _pen(surf, x, y)
    bob = math.sin(t * 2.4) * 1.5
    y += bob
    p.glow(S.AMBER, x, y, 16, 38)
    p.rect(S.AMBER_DIM, (x - 8, y - 6, 16, 11))
    p.rect(S.STEEL_DARK, (x - 8, y - 6, 16, 11), 1)
    p.rect(S.STEEL_MID, (x - 5, y - 8, 10, 3))
    p.line(S.AMBER_HOT, (x, y - 4), (x, y + 2), 2)
    p.line(S.AMBER_HOT, (x - 3, y - 1), (x + 3, y - 1), 2)
    p.fill(S.WHITE, (x - 7, y - 5, 2, 1))


def draw_crate(surf, x: float, y: float, t: float, armed: bool = False) -> None:
    p, x, y = _pen(surf, x, y)
    col = S.RED_DIM if armed else S.STEEL_MID
    accent = S.RED if armed else S.AMBER
    p.rect(S.INK, (x - 8, y - 8, 16, 14))
    p.rect(col, (x - 7, y - 7, 14, 12))
    p.rect(accent, (x - 7, y - 7, 14, 12), 1)
    p.line(accent, (x - 5, y - 5), (x + 5, y + 3), 1)
    p.line(accent, (x + 5, y - 5), (x - 5, y + 3), 1)
    p.fill(S.WHITE, (x - 6, y - 6, 2, 1))
    if armed and int(t * 3) % 2 == 0:
        p.fill(S.RED, (x - 1, y - 1, 2, 2))


def draw_socket(surf, x: float, y: float, filled: bool, t: float) -> None:
    p, x, y = _pen(surf, x, y)
    p.ellipse(S.STEEL_DARK, (x - 12, y - 7, 24, 14))
    p.ellipse(S.STEEL_MID, (x - 12, y - 7, 24, 14), 1)
    if filled:
        col = S.RED if int(t * 3) % 2 else S.AMBER
        p.rect(S.INK, (x - 6, y - 6, 12, 12))
        p.rect(col, (x - 5, y - 5, 10, 10), 1)
        p.line(col, (x - 3, y), (x + 3, y), 1)
        p.glow(col, x, y, 10, 30)
    else:
        p.ellipse(S.INK, (x - 6, y - 4, 12, 8), 1)
        p.fill(S.AMBER_DIM, (x - 1, y - 1, 2, 2))


def draw_marker(surf, x: float, y: float, t: float, color=S.AMBER) -> None:
    p, x, y = _pen(surf, x, y)
    y += math.sin(t * 4) * 2
    pulse = 0.5 + 0.5 * math.sin(t * 4)
    p.glow(color, x, y, 9, int(24 + 20 * pulse))
    pts = [(x, y - 6), (x + 5, y), (x, y + 6), (x - 5, y)]
    p.polygon(color, pts, 1)
    if pulse > 0.45:
        p.polygon(color, [(x, y - 2), (x + 1, y), (x, y + 2), (x - 1, y)])
    yy = y + 8 + pulse * 1.5
    p.line(color, (x - 2, yy), (x, yy + 2), 1)
    p.line(color, (x + 2, yy), (x, yy + 2), 1)


# ---------------------------------------------------------------------------
# Characters
# ---------------------------------------------------------------------------

def draw_soyka(surf, x: float, y: float, facing: str, walk: float, moving: bool,
               aim: float, flash: float = 0.0, t: float = 0.0,
               carrying: bool = False, fire: float = 0.0) -> None:
    """Draw Soyka with her feet at native anchor (x, y).

    Every part is re-drawn at native resolution through the sprite pen with an
    extra detail pass: visor glint, chest lamp, suit seams, tank vents and a
    soft cyan rim so the hero stays the brightest, most detailed station actor.
    """
    p, x, y = _pen(surf, x, y)
    step = math.sin(walk) * 1.6 if moving else 0
    bob = -1 if moving and int(walk * 2.0) % 2 == 0 else 0
    lit = S.WHITE if flash > 0 else S.STEEL
    suit = S.CYAN_DIM if flash <= 0 else S.WHITE
    suit_hi = S.STEEL_MID if flash <= 0 else S.WHITE
    dark = S.STEEL_DARK
    ink = S.INK

    # soft ground shadow
    p.ellipse((10, 8, 18), (x - 8, y - 3, 16, 5))
    p.ellipse((6, 5, 14), (x - 5, y - 2, 10, 3))

    # legs and boots (alternating stride)
    for side, off in ((-1, step), (1, -step)):
        lx = x + side * 3 - 1
        p.rect(dark, (lx, y - 6 + off, 3, 4))
        p.rect(S.STEEL_MID if not moving else S.STEEL, (lx, y - 5 + off, 1, 2))
        p.rect(ink, (lx - (1 if side < 0 else 0), y - 2 + off, 4, 2))
        p.fill(S.STEEL_DARK, (lx + (1 if side < 0 else 0), y - 3 + off, 1, 1))

    # backpack / life support
    if facing == "up":
        p.rect(S.AMBER_DIM, (x - 4, y - 15 + bob, 8, 9))
        p.rect(ink, (x - 4, y - 15 + bob, 8, 9), 1)
        p.line(S.AMBER, (x - 2, y - 13 + bob), (x + 2, y - 13 + bob), 1)
        p.rect(S.STEEL_MID, (x - 2, y - 11 + bob, 4, 3))
        p.fill(S.CYAN, (x - 1, y - 10 + bob, 2, 1))
        p.fill(S.AMBER_HOT, (x - 3, y - 14 + bob, 1, 1))
    elif facing == "left":
        bx = x + 3
        p.rect(S.AMBER_DIM, (bx, y - 15 + bob, 4, 9))
        p.rect(ink, (bx, y - 15 + bob, 4, 9), 1)
        p.fill(S.AMBER, (bx + 1, y - 12 + bob, 2, 2))
        p.fill(S.AMBER_HOT, (bx + 1, y - 14 + bob, 1, 1))
    elif facing == "right":
        bx = x - 7
        p.rect(S.AMBER_DIM, (bx, y - 15 + bob, 4, 9))
        p.rect(ink, (bx, y - 15 + bob, 4, 9), 1)
        p.fill(S.AMBER, (bx + 1, y - 12 + bob, 2, 2))
        p.fill(S.AMBER_HOT, (bx + 2, y - 14 + bob, 1, 1))
    else:
        for side in (-1, 1):
            bx = x + (4 if side > 0 else -7)
            p.rect(S.AMBER_DIM, (bx, y - 15 + bob, 3, 8))
            p.rect(ink, (bx, y - 15 + bob, 3, 8), 1)
            p.fill(S.AMBER_HOT, (bx + 1, y - 14 + bob, 1, 1))

    # torso suit with seam lines and a lit rim
    ty = y - 14 + bob
    p.rect(suit, (x - 5, ty, 10, 9))
    p.rect(ink, (x - 5, ty, 10, 9), 1)
    p.rect(lit, (x - 4, ty + 1, 8, 1))
    p.line(suit_hi, (x - 4, ty + 2), (x - 4, ty + 5), 1)
    p.line(ink, (x - 4, ty + 6), (x + 4, ty + 6), 1)
    p.fill(S.AMBER, (x - 2, ty + 2, 2, 1))
    p.fill(S.AMBER_HOT, (x - 2, ty + 2, 1, 1))
    if facing != "up":
        p.fill(S.CYAN, (x + 1, ty + 3, 2, 2))
        p.fill(S.WHITE, (x + 2, ty + 3, 1, 1))
        p.glow(S.CYAN, x + 3, ty + 4, 7, 18 + int(6 * math.sin(t * 5.0)))
    p.fill(S.STEEL_DARK, (x - 4, ty + 7, 8, 1))

    # arms, weapon and optional carried charge
    if carrying:
        cy = ty + 4
        cx = x - 8 if facing == "left" else x + 8 if facing == "right" else x
        pulse = 0.5 + 0.5 * math.sin(t * 7.0)
        p.glow(S.RED, cx, cy, 12, 46 + int(24 * pulse))
        p.circle(ink, (cx, cy), 5)
        p.circle(S.RED_DIM, (cx, cy), 4)
        p.circle(S.AMBER if int(t * 6) % 2 else S.RED, (cx, cy), 3)
        p.circle(S.AMBER_HOT, (cx - 1, cy - 1), 1)
        for side in (-1, 1):
            p.rect(S.STEEL_MID, (cx + side * 5 - 1, cy - 1, 3, 3))
    elif facing == "left":
        p.rect(suit, (x - 8, ty + 1, 3, 6))
        p.rect(S.STEEL_DARK, (x - 11, ty + 3, 5, 2))
        p.fill(S.CYAN_DIM, (x - 10, ty + 3, 2, 1))
        p.fill(S.STEEL, (x - 8, ty + 2, 1, 1))
    elif facing == "right":
        p.rect(suit, (x + 5, ty + 1, 3, 6))
        p.rect(S.STEEL_DARK, (x + 6, ty + 3, 5, 2))
        p.fill(S.CYAN_DIM, (x + 10, ty + 3, 2, 1))
        p.fill(S.STEEL, (x + 7, ty + 2, 1, 1))
    else:
        p.rect(suit, (x - 7, ty + 1, 2, 6))
        p.rect(suit, (x + 5, ty + 1, 2, 6))
        if facing == "up":
            p.rect(S.STEEL_DARK, (x - 2, y - 17 + bob, 5, 4))
            p.fill(S.CYAN_DIM, (x, y - 18 + bob, 1, 1))
        else:
            p.rect(S.STEEL_DARK, (x - 2, ty + 3, 5, 6))
            p.rect(ink, (x - 2, ty + 3, 5, 6), 1)
            p.line(S.CYAN, (x, ty + 4), (x, ty + 7), 1)
            p.fill(S.AMBER, (x - 1, ty + 7, 1, 1))
            p.fill(S.WHITE, (x - 3, ty + 4, 1, 1))

    # helmet with visor glint and headlamp
    hy = y - 22 + bob
    p.rect(lit, (x - 4, hy, 8, 2))
    p.rect(ink, (x - 5, hy + 1, 10, 7))
    p.rect(lit, (x - 4, hy + 2, 8, 6))
    p.rect(S.STEEL_MID, (x - 2, hy + 2, 4, 1))
    p.fill(S.WHITE, (x - 3, hy + 1, 2, 1))
    if facing == "up":
        p.rect(S.CYAN_DARK, (x - 3, hy + 4, 6, 3))
        p.fill(S.STEEL_DARK, (x - 1, hy + 5, 2, 1))
    elif facing == "left":
        p.rect(S.CYAN_DARK, (x - 4, hy + 4, 7, 3))
        p.rect(S.CYAN, (x - 4, hy + 4, 5, 2))
        p.fill(S.WHITE, (x - 3, hy + 4, 1, 1))
        p.glow(S.CYAN, x - 9, hy + 6, 12, 16)
    elif facing == "right":
        p.rect(S.CYAN_DARK, (x - 3, hy + 4, 7, 3))
        p.rect(S.CYAN, (x - 1, hy + 4, 5, 2))
        p.fill(S.WHITE, (x + 2, hy + 4, 1, 1))
        p.glow(S.CYAN, x + 9, hy + 6, 12, 16)
    else:
        p.rect(S.CYAN_DARK, (x - 4, hy + 4, 8, 3))
        p.rect(S.CYAN, (x - 3, hy + 4, 6, 2))
        p.fill(S.WHITE, (x - 2, hy + 4, 2, 1))
        p.fill(S.CYAN_DIM, (x - 3, hy + 6, 6, 1))
        p.glow(S.CYAN, x, hy + 9, 10, 11)

    # antenna + blinking tip
    p.line(S.STEEL_MID, (x + 4, hy + 2), (x + 6, hy - 2), 1)
    tip = S.AMBER if int(t * 3) % 2 else S.AMBER_DIM
    p.fill(tip, (x + 6, hy - 3, 1, 1))
    p.glow(S.AMBER, x + 6, hy - 2, 5, 24 if int(t * 3) % 2 else 8)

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
        p.glow(S.CYAN, fx, fy, 10, 70)
        p.line(S.WHITE, (fx - 2, fy), (fx + 2, fy), 1)
        p.line(S.WHITE, (fx, fy - 2), (fx, fy + 2), 1)


def draw_dustbug(surf, x: float, y: float, t: float, flash: float = 0.0, warn: bool = False) -> None:
    p, x, y = _pen(surf, x, y)
    body = S.WHITE if flash > 0 else S.STEEL_MID
    p.ellipse((10, 8, 18), (x - 7, y, 14, 4))
    for side in (-1, 1):
        for i in range(3):
            phase = math.sin(t * 13 + i * 2.1 + side) * 1.5
            lx = x + side * (3 + i * 2)
            ly = y - 1 + (i - 1)
            p.line(S.STEEL_DARK, (lx, ly), (lx + side * 4, ly - 2 + phase), 1)
            p.line(S.STEEL_DARK, (lx, ly + 1), (lx + side * 3, ly + 3 - phase), 1)
    # spiky hostile silhouette: carapace with plates and antennae
    p.ellipse(S.STEEL_DARK, (x - 6, y - 6, 12, 8))
    p.ellipse(body, (x - 5, y - 5, 10, 6))
    p.line(S.STEEL_DARK, (x - 3, y - 4), (x + 3, y - 4), 1)
    p.line(S.STEEL_DARK, (x - 1, y - 5), (x - 1, y - 1), 1)
    p.line(S.RED_DIM, (x + 1, y - 7), (x + 3, y - 5), 1)
    p.line(S.RED_DIM, (x - 1, y - 7), (x - 3, y - 5), 1)
    p.fill(S.AMBER_DIM, (x + 2, y - 3, 2, 1))
    eye = S.RED if not warn or int(t * 12) % 2 == 0 else S.AMBER_HOT
    p.fill(eye, (x - 3, y - 3, 2, 2))
    p.fill(eye, (x + 2, y - 3, 2, 2))
    p.fill(S.WHITE, (x - 3, y - 3, 1, 1))
    if warn:
        p.glow(S.RED, x, y - 2, 8, 28)
    if int(t * 4) % 3 == 0:
        p.fill(S.STEEL_DARK, (x - 7, y + 2, 1, 1))


def draw_spark(surf, x: float, y: float, t: float, flash: float = 0.0, warn: bool = False) -> None:
    p, x, y = _pen(surf, x, y)
    bob = math.sin(t * 5) * 2
    y += bob
    p.ellipse((10, 8, 18), (x - 5, y + 7 - bob, 10, 3))
    p.glow(S.CYAN, x, y, 16, 38 if not warn else 54)
    p.circle(S.STEEL_DARK, (x, y), 7)
    cage = S.WHITE if flash > 0 else S.STEEL
    p.circle(cage, (x, y), 5)
    p.circle(S.CYAN, (x, y), 3)
    p.circle(S.WHITE, (x - 1, y - 1), 1)
    a = t * 14
    for off in (-7, 7):
        yy = y + off + math.sin(a + off)
        p.line(S.STEEL_MID, (x - 9, yy), (x + 9, yy), 1)
        p.fill(S.AMBER, (x + off, yy, 1, 1))
    p.fill(S.RED if int(t * 8) % 2 else S.AMBER, (x - 1, y - 1, 2, 2))
    if warn:
        # contracting targeting ring telegraphs the next bolt
        r = 10 + (t * 12) % 4
        p.circle(S.MAGENTA, (x, y), r, 1)
        for i in range(4):
            ang = t * 3 + i * math.pi / 2
            px = x + math.cos(ang) * r
            py = y + math.sin(ang) * r
            p.fill(S.WHITE, (px, py, 1, 1))


def draw_bolt(surf, x: float, y: float, t: float = 0.0) -> None:
    p, x, y = _pen(surf, x, y)
    p.glow(S.MAGENTA, x, y, 9, 64)
    p.circle(S.INK, (x, y), 4)
    p.circle(S.MAGENTA_DIM, (x, y), 3, 1)
    p.circle(S.MAGENTA, (x, y), 2)
    p.fill(S.WHITE, (x - 1, y - 1, 2, 2))
    p.fill(S.MAGENTA_DIM, (x, y - 3, 1, 1))
    p.fill(S.MAGENTA_DIM, (x, y + 3, 1, 1))


def draw_shard(surf, x: float, y: float, t: float) -> None:
    p, x, y = _pen(surf, x, y)
    bob = math.sin(t * 2.7) * 1.5
    y += bob
    p.glow(S.MAGENTA, x, y, 12, 34)
    pulse = 0.5 + 0.5 * math.sin(t * 5)
    pts = [(x, y - 7), (x + 4, y - 1), (x + 2, y + 6), (x - 2, y + 6), (x - 4, y - 1)]
    p.polygon(S.MAGENTA_DIM, pts)
    p.polygon(S.MAGENTA, [(x, y - 6), (x + 3, y - 1), (x + 1, y + 4), (x - 2, y + 4), (x - 3, y - 1)], 1)
    p.fill(S.WHITE, (x - 1, y - 4, 1, 2))
    p.fill(S.MAGENTA, (x + 1, y, 1, 2))
    if pulse > 0.55:
        p.set_at(S.WHITE, (x + 4, y - 4))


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
