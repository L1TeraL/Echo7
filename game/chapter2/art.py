"""Procedural pixel art for chapter 2: biomech swarm, anomalies, bosses.

Everything is drawn on the fly from primitives in the shared palette.  No
files are read, no external assets are used, and nothing here mutates game
state.
"""
from __future__ import annotations

import math

import pygame

from .. import art
from .. import palette as P
from .. import settings as S


def _p(pos) -> tuple[int, int]:
    return int(round(float(pos[0]))), int(round(float(pos[1])))


def _poly(surf, color, points, width=0):
    pygame.draw.polygon(surf, color, [(int(round(x)), int(round(y))) for x, y in points], width)


def _mix(a, b, k: float):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def _organic_body(surf, x, y, radius, color, dark, t, flash=0.0, angle=0.0, spikes=6):
    pulse = 0.5 + 0.5 * math.sin(t * 5.0 + x * 0.02)
    art.blit_glow(surf, x, y, int(radius * 1.8), color, int(34 + 16 * pulse))
    pygame.draw.circle(surf, dark, (x, y), int(radius))
    pygame.draw.circle(surf, S.INK, (x, y), int(radius), 1)
    # Pulsing inner organ.
    core_r = max(2, int(radius * (0.42 + 0.08 * pulse)))
    pygame.draw.circle(surf, color, (x, y), core_r)
    pygame.draw.circle(surf, S.WHITE if pulse > 0.65 else _mix(color, S.WHITE, 0.4),
                       (x, y), max(1, core_r // 2))
    # Biomechanical spikes/spines.
    for i in range(spikes):
        a = angle + math.tau * i / spikes + math.sin(t * 1.7 + i) * 0.12
        r0 = radius * 0.75
        r1 = radius * (1.25 + 0.10 * pulse)
        x0, y0 = x + math.cos(a) * r0, y + math.sin(a) * r0
        x1, y1 = x + math.cos(a) * r1, y + math.sin(a) * r1
        pygame.draw.line(surf, S.STEEL_MID if i % 2 else color, (int(x0), int(y0)),
                         (int(x1), int(y1)), 2 if radius > 8 else 1)
    if flash > 0:
        art.blit_glow(surf, x, y, int(radius * 1.6), S.WHITE, min(180, int(320 * flash)))


def draw_parasite(surf, pos, t, angle=0.0, flash=0.0, warn=False, radius=8):
    x, y = _p(pos)
    col = S.AMBER if warn else S.GREEN
    _organic_body(surf, x, y, radius, col, P.GREEN[1], t, flash,
                  angle=angle, spikes=4)
    # Needle mandibles pointing along motion.
    mx, my = math.cos(angle), math.sin(angle)
    px, py = -my, mx
    _poly(surf, S.WHITE, [
        (x + mx * (radius + 4), y + my * (radius + 4)),
        (x + mx * radius * 0.3 + px * 2, y + my * radius * 0.3 + py * 2),
        (x + mx * radius * 0.3 - px * 2, y + my * radius * 0.3 - py * 2),
    ])


def draw_heavy(surf, pos, t, angle=0.0, flash=0.0, radius=18, armor_ratio=1.0):
    x, y = _p(pos)
    _organic_body(surf, x, y, radius, S.RED, P.RED[1], t, flash, angle=angle, spikes=8)
    # Layered chitin plates around the core (readable heavy armour).
    if armor_ratio > 0:
        ring_r = radius + 2
        plates = 6
        for i in range(plates):
            a0 = angle + math.tau * i / plates
            a1 = a0 + math.tau / plates * 0.72
            if i / plates < armor_ratio:
                pygame.draw.arc(surf, S.STEEL, (x - ring_r, y - ring_r,
                                                ring_r * 2, ring_r * 2), a0, a1, 3)
                pygame.draw.arc(surf, S.AMBER_DIM, (x - ring_r - 3, y - ring_r - 3,
                                                    (ring_r + 3) * 2, (ring_r + 3) * 2),
                                a0, a1, 1)
    # Heavy jaw.
    mx, my = math.cos(angle), math.sin(angle)
    _poly(surf, S.STEEL_MID, [
        (x + mx * (radius + 5), y + my * (radius + 5)),
        (x + mx * radius * 0.4 - my * 7, y + my * radius * 0.4 + mx * 7),
        (x + mx * radius * 0.4 + my * 7, y + my * radius * 0.4 - mx * 7),
    ])


def draw_support(surf, pos, t, flash=0.0, radius=11, pulse=0.0):
    x, y = _p(pos)
    _organic_body(surf, x, y, radius, S.CYAN, P.TEAL[1], t, flash,
                  angle=t * 0.7, spikes=5)
    # Antenna dish/dome -> support silhouette.
    rr = radius + 4 + int(2 * pulse)
    pygame.draw.circle(surf, S.CYAN, (x, y), rr, 1)
    pygame.draw.arc(surf, S.WHITE, (x - rr, y - rr, rr * 2, rr * 2),
                    t * 1.6, t * 1.6 + 1.8, 2)


def draw_hunter(surf, pos, t, angle=0.0, flash=0.0, radius=12, state="approach"):
    x, y = _p(pos)
    col = S.AMBER if state in ("telegraph", "attack") else S.MAGENTA
    _organic_body(surf, x, y, radius, col, P.MAGENTA[1], t, flash,
                  angle=angle, spikes=5)
    # Long forward lance.
    mx, my = math.cos(angle), math.sin(angle)
    px, py = -my, mx
    length = radius + (14 if state in ("telegraph", "attack") else 7)
    pygame.draw.line(surf, S.WHITE if state in ("telegraph", "attack") else S.STEEL,
                     (x + mx * radius * 0.4, y + my * radius * 0.4),
                     (x + mx * length, y + my * length), 2)
    pygame.draw.line(surf, col,
                     (x + mx * radius * 0.4 + px * 3, y + my * radius * 0.4 + py * 3),
                     (x + mx * radius * 0.4 - px * 3, y + my * radius * 0.4 - py * 3), 2)


def draw_kin(surf, pos, t, angle=0.0, flash=0.0, radius=16):
    """A small Leviathan kin: serpentine silhouette, teal-violet."""
    x, y = _p(pos)
    for i in range(3, 0, -1):
        bx = x - math.cos(angle) * i * radius * 0.8 + math.sin(t * 4 + i) * 3
        by = y - math.sin(angle) * i * radius * 0.8 - math.cos(t * 4 + i) * 3
        r = max(3, radius - i * 3)
        pygame.draw.circle(surf, P.VIOLET[2], (int(bx), int(by)), r)
        pygame.draw.circle(surf, S.MAGENTA_DIM, (int(bx), int(by)), r, 1)
    _organic_body(surf, x, y, radius, S.MAGENTA, P.VIOLET[1], t, flash,
                  angle=angle, spikes=6)
    art.blit_glow(surf, x, y, radius + 8, S.MAGENTA, 42)


def draw_mine(surf, pos, t, ttl_ratio=1.0, radius=8):
    x, y = _p(pos)
    pulse = 0.5 + 0.5 * math.sin(t * 9.0)
    col = S.RED if ttl_ratio > 0.25 else S.AMBER
    art.blit_glow(surf, x, y, radius + 6, col, int(30 + 28 * pulse))
    pygame.draw.circle(surf, P.GREEN[1], (x, y), radius)
    pygame.draw.circle(surf, col, (x, y), radius, 1)
    for i in range(6):
        a = t * 0.8 + math.tau * i / 6
        pygame.draw.line(surf, S.AMBER if pulse > 0.4 else col,
                         (x + math.cos(a) * radius * 0.7, y + math.sin(a) * radius * 0.7),
                         (x + math.cos(a) * (radius + 4), y + math.sin(a) * (radius + 4)), 1)
    pygame.draw.circle(surf, S.WHITE, (x, y), 1 + int(pulse * 2))


def draw_shell(surf, pos, radius, t, ratio=1.0):
    x, y = _p(pos)
    r = int(radius)
    if ratio <= 0:
        return
    pulse = 0.5 + 0.5 * math.sin(t * 6.0)
    arc_col = S.CYAN if ratio > 0.45 else S.AMBER
    for k in range(2):
        rr = r + k * 3 + int(pulse)
        pygame.draw.arc(surf, arc_col, (x - rr, y - rr, rr * 2, rr * 2),
                        t * 1.2 + k, t * 1.2 + k + 2.6, 2 if k == 0 else 1)
        pygame.draw.arc(surf, S.WHITE if ratio > 0.6 else S.CYAN_DIM,
                        (x - rr, y - rr, rr * 2, rr * 2),
                        t * 1.2 + k + 3.3, t * 1.2 + k + 4.6, 1)


def draw_growth(surf, pos, t, radius=20, hp_ratio=1.0, flash=0.0, hostile=True):
    x, y = _p(pos)
    base = P.VIOLET[1] if hostile else P.TEAL[1]
    edge = S.MAGENTA if hostile else S.CYAN
    for i in range(7):
        a = math.tau * i / 7 + math.sin(t * 1.1 + i) * 0.2
        bx = x + math.cos(a) * radius * 0.55
        by = y + math.sin(a) * radius * 0.55
        r = max(3, int(radius * (0.35 + 0.10 * math.sin(t * 3 + i))))
        pygame.draw.circle(surf, base, (int(bx), int(by)), r)
        pygame.draw.circle(surf, edge, (int(bx), int(by)), r, 1)
    pygame.draw.circle(surf, P.VIOLET[0], (x, y), int(radius * 0.55))
    pygame.draw.circle(surf, edge, (x, y), int(radius * 0.55), 1)
    pulse = 0.5 + 0.5 * math.sin(t * 4.0)
    pygame.draw.circle(surf, S.AMBER if hostile else S.CYAN, (x, y), max(2, int(3 + 2 * pulse)))
    if hp_ratio < 1.0:
        pygame.draw.arc(surf, S.AMBER, (x - radius, y - radius, radius * 2, radius * 2),
                        -math.pi / 2, -math.pi / 2 + math.tau * max(0.0, hp_ratio), 2)
    if flash > 0:
        art.blit_glow(surf, x, y, radius + 8, S.WHITE, min(180, int(300 * flash)))


def draw_leviathan_segment(surf, pos, radius, t, *, head=False, flash=0.0,
                           wounded=False, index=0):
    x, y = _p(pos)
    r = max(3, int(radius))
    base = P.VIOLET[1] if not head else P.VIOLET[2]
    edge = S.MAGENTA if not head else S.AMBER
    pulse = 0.5 + 0.5 * math.sin(t * 3.0 + index * 0.7)
    art.blit_glow(surf, x, y, r + (12 if head else 8), edge, int(26 + 12 * pulse))
    pygame.draw.circle(surf, P.VIOLET[0], (x, y), r + 1)
    pygame.draw.circle(surf, base, (x, y), r)
    pygame.draw.circle(surf, edge, (x, y), r, 2)
    # Organic ribs / tech plates.
    for k in range(3):
        off = int(r * 0.55 * math.sin(t * 2.2 + index * 0.5 + k * 2.0))
        pygame.draw.arc(surf, S.STEEL_MID if not wounded else S.RED_DIM,
                        (x - r + 2, y - r + 2, (r - 2) * 2, (r - 2) * 2),
                        k * 2.0 + 0.2, k * 2.0 + 1.1, 1)
        if off == 0:
            break
    if head:
        # Elongated snout and two burning eyes oriented upward (overwritten
        # by the boss using the real head angle when desired).
        _poly(surf, P.VIOLET[2], [(x, y - r - 10), (x - r * 0.7, y - r * 0.2),
                                   (x + r * 0.7, y - r * 0.2)])
        pygame.draw.circle(surf, S.AMBER_HOT, (x - max(2, r // 3), y - max(1, r // 4)), 2)
        pygame.draw.circle(surf, S.AMBER_HOT, (x + max(2, r // 3), y - max(1, r // 4)), 2)
        # Crown spines.
        for a in (-0.8, -0.3, 0.3, 0.8):
            _poly(surf, S.AMBER_DIM, [(x + math.sin(a) * r * 0.6, y - r * 0.7),
                                      (x + math.sin(a) * r * 1.05, y - r * 1.55),
                                      (x + math.sin(a) * r * 0.95, y - r * 0.6)])
    if wounded:
        # An open glowing wound marks the wounded leader (he stays alive).
        pygame.draw.circle(surf, S.RED, (x - r // 3, y + r // 3), max(2, r // 3))
        pygame.draw.line(surf, S.WHITE, (x - r // 2, y + r // 4), (x + r // 4, y + r // 2), 1)
    if flash > 0:
        art.blit_glow(surf, x, y, r + 6, S.WHITE, min(180, int(300 * flash)))


def draw_mod_pickup(surf, pos, t, color=S.CYAN, radius=8):
    x, y = _p(pos)
    pulse = 0.5 + 0.5 * math.sin(t * 6.0)
    art.blit_glow(surf, x, y, radius + 10, color, int(45 + 30 * pulse))
    pts = [(x, y - radius - 2), (x + radius, y), (x, y + radius + 2), (x - radius, y)]
    _poly(surf, S.INK, pts)
    _poly(surf, color, pts, 1)
    pygame.draw.circle(surf, S.WHITE, (x, y), 2)
    for k in range(3):
        a = t * 2.0 + math.tau * k / 3
        pygame.draw.line(surf, S.WHITE, (x, y),
                         (x + math.cos(a) * (radius + 4), y + math.sin(a) * (radius + 4)), 1)


def draw_telegraph_zone(surf, rect, t, color=S.AMBER, progress=0.0):
    x, y, w, h = rect
    blink = int(t * 14) % 2 == 0
    col = color if blink else _mix(color, S.VOID, 0.45)
    overlay = pygame.Surface((max(1, int(w)), max(1, int(h))), pygame.SRCALPHA)
    overlay.fill((*col, 26 + int(40 * max(0.0, min(1.0, progress)))))
    surf.blit(overlay, (int(x), int(y)))
    pygame.draw.rect(surf, col, (int(x), int(y), int(w), int(h)), 1)
    if w > 10 and h > 10:
        pygame.draw.line(surf, col, (int(x), int(y)), (int(x + w), int(y + h)), 1)
        pygame.draw.line(surf, col, (int(x + w), int(y)), (int(x), int(y + h)), 1)


def draw_telegraph_ring(surf, center, radius, color, t, width=1):
    from .. import arena_art as _AA
    return _AA.draw_telegraph_ring(surf, center, radius, color, t, width)


def draw_telegraph_line(surf, start, end, color, t, width=1):
    from .. import arena_art as _AA
    return _AA.draw_telegraph_line(surf, start, end, color, t, width)
