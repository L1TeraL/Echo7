"""Procedural pixel art for chapter 2: biomech swarm, anomalies, bosses.

Visual language:
  * cold steel/cyan tech plates bolted onto organic violet/red flesh;
  * crisp 1px ink outlines and hard-edged silhouettes readable at 640x360;
  * tight additive energy glows only around cores, eyes and vents so the
    underlying sprite edges stay sharp.

Everything is drawn from primitives in the shared palette.  No files are read
and nothing here mutates game state.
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
    k = max(0.0, min(1.0, k))
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def _oriented(x, y, angle, fwd, side=0.0):
    return (x + math.cos(angle) * fwd - math.sin(angle) * side,
            y + math.sin(angle) * fwd + math.cos(angle) * side)


def _hard_glow(surf, x, y, radius, color, strength):
    """Tight two-ring energy halo; keeps the dark silhouette readable."""
    art.blit_glow(surf, x, y, radius, color, strength)


def _tech_rivets(surf, x, y, r, t, color=S.STEEL_MID, count=4):
    for k in range(count):
        a = t * 0.6 + math.tau * k / count + 0.4
        px = int(round(x + math.cos(a) * r))
        py = int(round(y + math.sin(a) * r))
        surf.fill(color, (px, py, 1, 1))


def _organic_body(surf, x, y, radius, color, dark, t, flash=0.0, angle=0.0, spikes=6):
    """Core biomech body: ink outline, shaded chitin, pulsing organ, spines."""
    x, y = int(round(x)), int(round(y))
    pulse = 0.5 + 0.5 * math.sin(t * 5.0 + x * 0.02)
    r = max(3, int(round(radius)))
    _hard_glow(surf, x, y, int(r * 1.75), color, int(30 + 14 * pulse))
    # Dark outer carapace with crisp ink rim.
    pygame.draw.circle(surf, S.INK, (x, y), r + 1)
    pygame.draw.circle(surf, dark, (x, y), r)
    # Hard-edged light crescent on the upper-left + shadow underside.
    if r >= 5:
        pygame.draw.arc(surf, _mix(dark, color, 0.55), (x - r, y - r, r * 2, r * 2),
                        1.85, 3.5, 2)
        pygame.draw.arc(surf, S.INK, (x - r + 1, y - r + 1, (r - 1) * 2, (r - 1) * 2),
                        0.1, 1.3, 1)
    # Bolted tech band across one flank.
    if r >= 6:
        a = angle + 0.9
        x0, y0 = x + math.cos(a) * r * 0.86, y + math.sin(a) * r * 0.86
        x1, y1 = x + math.cos(a + 0.55) * r * 0.86, y + math.sin(a + 0.55) * r * 0.86
        pygame.draw.line(surf, S.STEEL_DARK, (int(x0), int(y0)), (int(x1), int(y1)), 2)
        pygame.draw.line(surf, S.STEEL_MID, (int(x0), int(y0 - 1)), (int(x1), int(y1 - 1)), 1)
    # Pulsing inner organ.
    core_r = max(2, int(r * (0.44 + 0.08 * pulse)))
    pygame.draw.circle(surf, S.INK, (x, y), core_r + 1)
    pygame.draw.circle(surf, color, (x, y), core_r)
    hi = S.WHITE if pulse > 0.65 else _mix(color, S.WHITE, 0.45)
    pygame.draw.circle(surf, hi, (x, y), max(1, core_r // 2))
    if r >= 10:
        surf.set_at((x - 1, y - 1), S.WHITE)
    # Spikes/spines: alternating organic thorns and steel implants.
    for i in range(spikes):
        a = angle + math.tau * i / spikes + math.sin(t * 1.7 + i) * 0.10
        r0 = r * 0.82
        r1 = r * (1.28 + 0.08 * pulse)
        x0, y0 = x + math.cos(a) * r0, y + math.sin(a) * r0
        x1, y1 = x + math.cos(a) * r1, y + math.sin(a) * r1
        col = S.STEEL_MID if i % 2 else color
        pygame.draw.line(surf, S.INK, (int(x0), int(y0)), (int(x1), int(y1)), 3 if r > 9 else 2)
        pygame.draw.line(surf, col, (int(x0), int(y0)), (int(x1), int(y1)), 1)
    if flash > 0:
        # Crisp impact flash: hard white rim + small additive core.
        pygame.draw.circle(surf, S.WHITE, (x, y), r + 1, 2)
        _hard_glow(surf, x, y, int(r * 1.5), S.WHITE, min(160, int(260 * flash)))


# ---------------------------------------------------------------------------
# Swarm silhouettes
# ---------------------------------------------------------------------------

def draw_parasite(surf, pos, t, angle=0.0, flash=0.0, warn=False, radius=8):
    """Fast tick: elongated body, four hooked legs, twin needle mandibles."""
    x, y = _p(pos)
    r = max(5, int(round(radius)))
    col = S.AMBER_HOT if warn else S.GREEN
    dark = P.GREEN[1]
    pulse = 0.5 + 0.5 * math.sin(t * 7.0 + x * 0.05)
    _hard_glow(surf, x, y, r + 8, col, int(26 + 14 * pulse))
    # Legs first, under the body, with ink shadow.
    for side in (-1, 1):
        for fwd, spread in ((0.25, 1.35), (-0.55, 1.15)):
            hip = _oriented(x, y, angle, fwd * r, side * r * 0.40)
            knee = _oriented(x, y, angle, fwd * r + 1.5, side * r * spread)
            toe = _oriented(x, y, angle, fwd * r - 2.0, side * (spread + 0.35) * r)
            pygame.draw.lines(surf, S.INK, False, [hip, knee, toe], 3)
            pygame.draw.lines(surf, _mix(dark, col, 0.35), False, [hip, knee, toe], 1)
    # Elongated carapace.
    body = [
        _oriented(x, y, angle, r * 1.15, 0),
        _oriented(x, y, angle, r * 0.25, r * 0.62),
        _oriented(x, y, angle, -r * 0.75, r * 0.48),
        _oriented(x, y, angle, -r * 1.10, 0),
        _oriented(x, y, angle, -r * 0.75, -r * 0.48),
        _oriented(x, y, angle, r * 0.25, -r * 0.62),
    ]
    _poly(surf, S.INK, [(px + (1 if px >= x else -1), py + (1 if py >= y else -1)) for px, py in body])
    _poly(surf, dark, body)
    inner = [_oriented(x, y, angle, r * 0.55, 0),
             _oriented(x, y, angle, -r * 0.15, r * 0.34),
             _oriented(x, y, angle, -r * 0.70, 0),
             _oriented(x, y, angle, -r * 0.15, -r * 0.34)]
    _poly(surf, _mix(dark, col, 0.55), inner)
    # Pulsing abdomen sac + tech clamp.
    sac = _oriented(x, y, angle, -r * 0.35, 0)
    pygame.draw.circle(surf, S.INK, (int(sac[0]), int(sac[1])), max(2, r // 3 + 1))
    pygame.draw.circle(surf, col, (int(sac[0]), int(sac[1])), max(2, r // 3))
    pygame.draw.circle(surf, S.WHITE if pulse > 0.55 else _mix(col, S.WHITE, 0.45),
                       (int(sac[0]), int(sac[1])), 1)
    clamp = _oriented(x, y, angle, -r * 0.72, 0)
    pygame.draw.line(surf, S.STEEL_MID, _oriented(clamp[0], clamp[1], angle, 0, -r * 0.35),
                     _oriented(clamp[0], clamp[1], angle, 0, r * 0.35), 1)
    # Mandibles.
    for side in (-1, 1):
        base = _oriented(x, y, angle, r * 0.75, side * r * 0.34)
        mid = _oriented(x, y, angle, r * 1.35, side * r * 0.42)
        tip = _oriented(x, y, angle, r * 1.72, side * r * 0.10)
        pygame.draw.lines(surf, S.INK, False, [base, mid, tip], 3)
        pygame.draw.lines(surf, S.WHITE if warn else S.STEEL, False, [base, mid, tip], 1)
    # Eyes.
    for side in (-1, 1):
        ex, ey = _oriented(x, y, angle, r * 0.48, side * r * 0.37)
        surf.fill(S.INK, (int(ex) - 1, int(ey) - 1, 3, 3))
        surf.fill(S.WHITE if warn else S.AMBER_HOT, (int(ex), int(ey), 1, 1))
    if flash > 0:
        pygame.draw.circle(surf, S.WHITE, (x, y), r + 2, 2)
        _hard_glow(surf, x, y, r + 6, S.WHITE, min(160, int(260 * flash)))


def draw_heavy(surf, pos, t, angle=0.0, flash=0.0, radius=18, armor_ratio=1.0):
    """Slow juggernaut: layered chitin plates, steel bolted bands, heavy jaw."""
    x, y = _p(pos)
    r = max(10, int(round(radius)))
    pulse = 0.5 + 0.5 * math.sin(t * 3.2 + x * 0.03)
    _organic_body(surf, x, y, r, S.RED, P.RED[1], t, flash, angle=angle, spikes=6)
    # Layered carapace plates around the body.
    if armor_ratio > 0:
        ring_r = r + 3
        plates = 7
        visible = max(1, int(round(plates * max(0.0, min(1.0, armor_ratio)))))
        for i in range(plates):
            a0 = angle + math.tau * i / plates + 0.15
            a1 = a0 + math.tau / plates * 0.74
            if i < visible:
                # Ink under-arc then lit steel plate with amber rivet.
                pygame.draw.arc(surf, S.INK, (x - ring_r, y - ring_r, ring_r * 2, ring_r * 2),
                                a0 - 0.06, a1 + 0.06, 6)
                col = S.STEEL_MID if i % 2 == 0 else S.STEEL_DARK
                pygame.draw.arc(surf, col, (x - ring_r, y - ring_r, ring_r * 2, ring_r * 2),
                                a0, a1, 3)
                mid_a = (a0 + a1) * 0.5
                rivet = (int(x + math.cos(mid_a) * ring_r), int(y + math.sin(mid_a) * ring_r))
                surf.fill(S.AMBER_DIM if i % 2 == 0 else S.STEEL, (rivet[0], rivet[1], 2, 2))
            else:
                # Broken armor stubs show damaged plating.
                pygame.draw.arc(surf, P.RED[2], (x - ring_r + 2, y - ring_r + 2,
                                                 (ring_r - 2) * 2, (ring_r - 2) * 2),
                                a0, a0 + (a1 - a0) * 0.35, 2)
        # Outer tech ring with vents.
        pygame.draw.circle(surf, S.INK, (x, y), ring_r + 2, 1)
        for k in range(4):
            a = angle + math.tau * k / 4 + 0.785
            vx, vy = int(x + math.cos(a) * (r + 1)), int(y + math.sin(a) * (r + 1))
            surf.fill(S.CYAN_DIM if k % 2 == 0 else S.AMBER_DIM, (vx, vy, 3, 1))
    # Heavy jaw and tusks oriented to motion.
    for side in (-1, 1):
        tusk = [_oriented(x, y, angle, r * 0.70, side * r * 0.30),
                _oriented(x, y, angle, r * 1.48, side * r * 0.66),
                _oriented(x, y, angle, r * 1.10, side * r * 0.30)]
        _poly(surf, S.INK, tusk)
        inner = [_oriented(x, y, angle, r * 0.80, side * r * 0.33),
                 _oriented(x, y, angle, r * 1.32, side * r * 0.54),
                 _oriented(x, y, angle, r * 1.02, side * r * 0.30)]
        _poly(surf, S.STEEL_MID, inner)
    _poly(surf, S.STEEL_DARK, [
        _oriented(x, y, angle, r * 1.15, 0),
        _oriented(x, y, angle, r * 0.55, r * 0.42),
        _oriented(x, y, angle, r * 0.55, -r * 0.42),
    ])
    _poly(surf, S.STEEL, [
        _oriented(x, y, angle, r * 1.02, 0),
        _oriented(x, y, angle, r * 0.58, r * 0.22),
        _oriented(x, y, angle, r * 0.58, -r * 0.22),
    ])
    # Twin furnace eyes.
    for side in (-1, 1):
        ex, ey = _oriented(x, y, angle, r * 0.34, side * r * 0.32)
        pygame.draw.circle(surf, S.INK, (int(ex), int(ey)), 3)
        pygame.draw.circle(surf, S.AMBER_HOT if pulse > 0.35 else S.RED, (int(ex), int(ey)), 2)
        surf.set_at((int(ex), int(ey)), S.WHITE)
    if flash > 0:
        pygame.draw.circle(surf, S.WHITE, (x, y), r + 5, 2)


def draw_support(surf, pos, t, flash=0.0, radius=11, pulse=0.0):
    """Jellyfish-like emitter drone: dome, dangling conduit tendrils, dish."""
    x, y = _p(pos)
    r = max(6, int(round(radius)))
    glow = 0.5 + 0.5 * math.sin(t * 4.0)
    _hard_glow(surf, x, y, r + 12, S.CYAN, int(34 + 22 * pulse + 8 * glow))
    # Trailing organic/energy tendrils.
    for i, dx in enumerate((-5, -1, 3, 6)):
        phase = t * 2.6 + i * 1.4
        x0, y0 = x + dx, y + r // 2
        x1, y1 = x0 + int(math.sin(phase) * 3), y0 + r // 2 + 3
        x2, y2 = x1 + int(math.sin(phase + 1.1) * 4), y1 + r // 2 + 4
        pygame.draw.lines(surf, P.TEAL[1], False, [(x0, y0), (x1, y1), (x2, y2)], 2)
        pygame.draw.line(surf, S.CYAN_DIM, (x1, y1), (x2, y2), 1)
        surf.fill(S.CYAN, (x2, y2, 1, 1))
    # Dome shell (half-ellipse) with ink rim and panel seams.
    rect = pygame.Rect(x - r, y - r, r * 2, r * 2)
    pygame.draw.ellipse(surf, S.INK, rect.inflate(2, 2))
    pygame.draw.ellipse(surf, P.TEAL[1], rect)
    # Lit upper dome as a hard polygon (no anti-aliased pie slice).
    dome = [(x + math.cos(a) * (r - 1), y + math.sin(a) * (r - 1))
            for a in [math.pi + math.pi * k / 10 for k in range(11)]]
    dome.append((x + r - 1, y))
    dome.append((x - r + 1, y))
    _poly(surf, _mix(P.TEAL[2], S.CYAN_DIM, 0.35), dome)
    pygame.draw.arc(surf, S.CYAN, rect, 3.25, 6.15, 2)
    # Dome seam + rivets.
    pygame.draw.line(surf, S.INK, (x, y - r + 1), (x, y + 1), 1)
    pygame.draw.arc(surf, _mix(S.CYAN, S.WHITE, 0.35), (x - r + 2, y - r + 2, (r - 2) * 2, (r - 2) * 2),
                    3.45, 5.8, 1)
    _tech_rivets(surf, x, y - 1, r * 0.72, t, S.STEEL_MID, 4)
    # Underside emitter core.
    pygame.draw.circle(surf, S.INK, (x, y + 1), max(3, r // 2 + 1))
    pygame.draw.circle(surf, P.TEAL[2], (x, y + 1), max(2, r // 2))
    pygame.draw.circle(surf, S.WHITE if pulse > 0.15 else S.CYAN, (x, y + 1), max(2, r // 4 + 1))
    # Hover ring / shield emitter.
    rr = r + 4 + int(2 * pulse)
    pygame.draw.circle(surf, S.CYAN_DARK, (x, y), rr, 2)
    pygame.draw.arc(surf, S.CYAN, (x - rr, y - rr, rr * 2, rr * 2), t * 1.6, t * 1.6 + 1.8, 1)
    pygame.draw.arc(surf, S.WHITE, (x - rr, y - rr, rr * 2, rr * 2), t * 1.6 + 3.0, t * 1.6 + 3.9, 1)
    # Tiny antenna mast.
    pygame.draw.line(surf, S.STEEL_MID, (x + r - 2, y - r + 2), (x + r + 2, y - r - 4), 1)
    surf.fill(S.CYAN if int(t * 6) % 2 else S.WHITE, (x + r + 2, y - r - 5, 1, 1))
    if flash > 0:
        pygame.draw.circle(surf, S.WHITE, (x, y), r + 3, 2)


def draw_hunter(surf, pos, t, angle=0.0, flash=0.0, radius=12, state="approach"):
    """Sleek arrowhead predator: swept fins, long lance, visible engine surge."""
    x, y = _p(pos)
    r = max(7, int(round(radius)))
    hot = state in ("telegraph", "attack")
    col = S.AMBER_HOT if hot else S.MAGENTA
    dark = P.MAGENTA[1]
    pulse = 0.5 + 0.5 * math.sin(t * (10.0 if hot else 4.0))
    _hard_glow(surf, x, y, r + 10, col, int(28 + (26 if hot else 10) * pulse))
    # Swept side fins behind the body.
    for side in (-1, 1):
        fin = [_oriented(x, y, angle, r * 0.35, side * r * 0.35),
               _oriented(x, y, angle, -r * 0.55, side * r * 1.35),
               _oriented(x, y, angle, -r * 0.85, side * r * 0.35)]
        _poly(surf, S.INK, fin)
        inner = [_oriented(x, y, angle, r * 0.25, side * r * 0.38),
                 _oriented(x, y, angle, -r * 0.50, side * r * 1.15),
                 _oriented(x, y, angle, -r * 0.70, side * r * 0.38)]
        _poly(surf, _mix(dark, col, 0.45), inner)
        pygame.draw.line(surf, col,
                         _oriented(x, y, angle, -r * 0.10, side * r * 0.55),
                         _oriented(x, y, angle, -r * 0.55, side * r * 1.25), 1)
    # Arrowhead body.
    body = [_oriented(x, y, angle, r * 1.20, 0),
            _oriented(x, y, angle, r * 0.15, r * 0.62),
            _oriented(x, y, angle, -r * 0.95, r * 0.42),
            _oriented(x, y, angle, -r * 0.65, 0),
            _oriented(x, y, angle, -r * 0.95, -r * 0.42),
            _oriented(x, y, angle, r * 0.15, -r * 0.62)]
    _poly(surf, S.INK, [(px + (1 if px >= x else -1), py + (1 if py >= y else -1)) for px, py in body])
    _poly(surf, dark, body)
    core = [_oriented(x, y, angle, r * 0.72, 0),
            _oriented(x, y, angle, r * 0.05, r * 0.36),
            _oriented(x, y, angle, -r * 0.55, 0),
            _oriented(x, y, angle, r * 0.05, -r * 0.36)]
    _poly(surf, _mix(dark, col, 0.55), core)
    # Segmented spine plates.
    for fwd in (-0.1, -0.42):
        a = _oriented(x, y, angle, r * fwd, -r * 0.34)
        b = _oriented(x, y, angle, r * fwd, r * 0.34)
        pygame.draw.line(surf, S.STEEL_DARK, (int(a[0]), int(a[1])), (int(b[0]), int(b[1])), 1)
    # Long forward lance with bright edge.
    base = _oriented(x, y, angle, r * 0.78, 0)
    tip = _oriented(x, y, angle, r + (19 if hot else 10), 0)
    pygame.draw.line(surf, S.INK, base, tip, 4)
    pygame.draw.line(surf, S.STEEL_MID, base, tip, 2)
    pygame.draw.line(surf, S.WHITE if hot else S.CYAN, base, tip, 1)
    # Barbs at the lance root.
    for side in (-1, 1):
        b0 = _oriented(x, y, angle, r * 0.62, 0)
        b1 = _oriented(x, y, angle, r * 0.30, side * r * 0.42)
        pygame.draw.line(surf, S.INK, b0, b1, 3)
        pygame.draw.line(surf, col, b0, b1, 1)
    # Engine vent and eye.
    vent = _oriented(x, y, angle, -r * 0.92, 0)
    pygame.draw.circle(surf, S.INK, (int(vent[0]), int(vent[1])), 3)
    pygame.draw.circle(surf, S.CYAN if not hot else S.AMBER_HOT, (int(vent[0]), int(vent[1])),
                       2 if not hot else 3)
    eye = _oriented(x, y, angle, r * 0.48, 0)
    surf.fill(S.INK, (int(eye[0]) - 1, int(eye[1]) - 1, 3, 3))
    surf.fill(S.WHITE if hot else S.AMBER_HOT, (int(eye[0]), int(eye[1]), 1, 1))
    if hot:
        # Twin lance charge sparks.
        side = _oriented(x, y, angle, r * 0.95, r * 0.18)
        side2 = _oriented(x, y, angle, r * 0.95, -r * 0.18)
        surf.fill(S.WHITE, (int(side[0]), int(side[1]), 2, 2))
        surf.fill(S.WHITE, (int(side2[0]), int(side2[1]), 2, 2))
    if flash > 0:
        pygame.draw.circle(surf, S.WHITE, (x, y), r + 2, 2)
        _hard_glow(surf, x, y, r + 6, S.WHITE, min(160, int(260 * flash)))


def draw_kin(surf, pos, t, angle=0.0, flash=0.0, radius=16):
    """Small Leviathan: chained armored coils, glowing spine nodes, horned head."""
    x, y = _p(pos)
    r = max(8, int(round(radius)))
    # Tail coils.
    for i in range(4, 0, -1):
        wave = math.sin(t * 4.0 + i * 1.2) * (2.0 + i * 0.8)
        bx = x - math.cos(angle) * i * r * 0.72 - math.sin(angle) * wave
        by = y - math.sin(angle) * i * r * 0.72 + math.cos(angle) * wave
        rr = max(3, r - i * 3)
        pygame.draw.circle(surf, S.INK, (int(bx), int(by)), rr + 1)
        pygame.draw.circle(surf, P.VIOLET[1] if i % 2 else P.VIOLET[2], (int(bx), int(by)), rr)
        # Armor rib.
        pygame.draw.arc(surf, S.STEEL_DARK, (int(bx - rr), int(by - rr), rr * 2, rr * 2),
                        0.5 + i, 2.4 + i, 1)
        if i <= 2:
            surf.fill(S.CYAN if i == 1 else S.MAGENTA, (int(bx), int(by), 1, 1))
    # Head body.
    _organic_body(surf, x, y, r, S.MAGENTA, P.VIOLET[1], t, flash, angle=angle, spikes=5)
    # Forward snout oriented along motion.
    snout = [_oriented(x, y, angle, r * 1.45, 0),
             _oriented(x, y, angle, r * 0.70, r * 0.32),
             _oriented(x, y, angle, r * 0.70, -r * 0.32)]
    _poly(surf, S.INK, snout)
    _poly(surf, P.VIOLET[2], [_oriented(x, y, angle, r * 1.28, 0),
                              _oriented(x, y, angle, r * 0.74, r * 0.22),
                              _oriented(x, y, angle, r * 0.74, -r * 0.22)])
    # Crown horns.
    for side in (-1, 1):
        base = _oriented(x, y, angle, r * 0.35, side * r * 0.55)
        tip = _oriented(x, y, angle, -r * 0.25, side * r * 1.15)
        pygame.draw.line(surf, S.INK, base, tip, 3)
        pygame.draw.line(surf, S.AMBER_DIM, base, tip, 1)
    for side in (-1, 1):
        ex, ey = _oriented(x, y, angle, r * 0.70, side * r * 0.30)
        surf.fill(S.INK, (int(ex) - 1, int(ey) - 1, 3, 3))
        surf.fill(S.AMBER_HOT, (int(ex), int(ey), 1, 1))
    # Glowing dorsal node.
    top = _oriented(x, y, angle, -r * 0.15, 0)
    pygame.draw.circle(surf, S.MAGENTA, (int(top[0]), int(top[1])), max(2, r // 4))
    surf.set_at((int(top[0]), int(top[1])), S.WHITE)
    if flash > 0:
        pygame.draw.circle(surf, S.WHITE, (x, y), r + 2, 2)


def draw_mine(surf, pos, t, ttl_ratio=1.0, radius=8):
    """Organic mine: thorned pod, tech collar, blinking central charge."""
    x, y = _p(pos)
    r = max(5, int(round(radius)))
    pulse = 0.5 + 0.5 * math.sin(t * 9.0)
    col = S.RED if ttl_ratio > 0.25 else S.AMBER
    _hard_glow(surf, x, y, r + 7, col, int(34 + 24 * pulse))
    # Thorns.
    for i in range(7):
        a = t * 0.7 + math.tau * i / 7
        p0 = (x + math.cos(a) * r * 0.72, y + math.sin(a) * r * 0.72)
        p1 = (x + math.cos(a) * (r + 5), y + math.sin(a) * (r + 5))
        pygame.draw.line(surf, S.INK, p0, p1, 3)
        pygame.draw.line(surf, S.AMBER_DIM if i % 2 else col, p0, p1, 1)
    # Pod shell.
    pygame.draw.circle(surf, S.INK, (x, y), r + 1)
    pygame.draw.circle(surf, P.GREEN[1], (x, y), r)
    pygame.draw.arc(surf, P.GREEN[3], (x - r, y - r, r * 2, r * 2), 1.8, 3.6, 2)
    # Bolted collar.
    pygame.draw.circle(surf, S.STEEL_DARK, (x, y), r, 1)
    for k in range(4):
        a = math.tau * k / 4 + 0.785
        px, py = int(round(x + math.cos(a) * r)), int(round(y + math.sin(a) * r))
        surf.fill(S.STEEL_MID, (px, py, 2, 2))
    # Pulse sac.
    pygame.draw.circle(surf, S.INK, (x, y), max(2, r // 2))
    pygame.draw.circle(surf, col, (x, y), max(1, r // 2 - 1))
    pygame.draw.circle(surf, S.WHITE if pulse > 0.45 else _mix(col, S.WHITE, 0.5),
                       (x, y), 1 + int(pulse * 2))
    # Fuse sparks on the top.
    if ttl_ratio > 0.15:
        fx, fy = x + int(math.sin(t * 13.0) * 3), y - r - 3 - int(pulse * 2)
        surf.fill(S.AMBER_HOT, (fx, fy, 1, 2))
        surf.fill(S.WHITE, (fx, fy, 1, 1))


def draw_shell(surf, pos, radius, t, ratio=1.0):
    """Hex-deflector style shell segments around a shielded ally."""
    x, y = _p(pos)
    r = int(radius)
    if ratio <= 0:
        return
    pulse = 0.5 + 0.5 * math.sin(t * 6.0)
    arc_col = S.CYAN if ratio > 0.45 else S.AMBER
    _hard_glow(surf, x, y, r + 5, arc_col, int(14 + 6 * pulse))
    for k in range(2):
        rr = r + k * 3 + int(pulse)
        pygame.draw.circle(surf, S.INK, (x, y), rr + 1, 2)
        pygame.draw.arc(surf, arc_col, (x - rr, y - rr, rr * 2, rr * 2),
                        t * 1.2 + k, t * 1.2 + k + 2.6, 2 if k == 0 else 1)
        pygame.draw.arc(surf, S.WHITE if ratio > 0.6 else S.CYAN_DIM,
                        (x - rr, y - rr, rr * 2, rr * 2),
                        t * 1.2 + k + 3.3, t * 1.2 + k + 4.6, 1)
    # Hex node pips rotating with the shell.
    for k in range(4):
        a = t * 1.6 + math.tau * k / 4
        nx, ny = int(round(x + math.cos(a) * (r + 2))), int(round(y + math.sin(a) * (r + 2)))
        surf.fill(S.WHITE if k % 2 == 0 else arc_col, (nx, ny, 2, 2))


def draw_growth(surf, pos, t, radius=20, hp_ratio=1.0, flash=0.0, hostile=True):
    """Organic growth: root mass, bulging pods, veins, pulsing sac and ring."""
    x, y = _p(pos)
    r = max(8, int(round(radius)))
    base = P.VIOLET[1] if hostile else P.TEAL[1]
    edge = S.MAGENTA if hostile else S.CYAN
    pulse = 0.5 + 0.5 * math.sin(t * 4.0)
    # Shadow/root puddle under the growth.
    pygame.draw.ellipse(surf, S.INK, (x - int(r * 1.05), y + int(r * 0.25),
                                     int(r * 2.1), int(r * 0.95)))
    # Roots/tendrils creeping outward.
    for i in range(6):
        a = math.tau * i / 6 + math.sin(t * 0.8 + i) * 0.15
        p0 = (x + math.cos(a) * r * 0.35, y + math.sin(a) * r * 0.35)
        p1 = (x + math.cos(a) * r * 0.85, y + math.sin(a) * r * 0.70)
        p2 = (x + math.cos(a + 0.25) * r * 1.08, y + math.sin(a + 0.25) * r * 0.92)
        pygame.draw.lines(surf, S.INK, False, [p0, p1, p2], 4)
        pygame.draw.lines(surf, base, False, [p0, p1, p2], 2)
        pygame.draw.line(surf, edge, p1, p2, 1)
    # Bulging pods around the rim.
    for i in range(7):
        a = math.tau * i / 7 + math.sin(t * 1.1 + i) * 0.12
        bx = x + math.cos(a) * r * 0.56
        by = y + math.sin(a) * r * 0.52
        pr = max(3, int(r * (0.32 + 0.08 * math.sin(t * 3 + i))))
        pygame.draw.circle(surf, S.INK, (int(bx), int(by)), pr + 1)
        pygame.draw.circle(surf, base, (int(bx), int(by)), pr)
        pygame.draw.arc(surf, edge, (int(bx - pr), int(by - pr), pr * 2, pr * 2), 3.4, 5.2, 1)
        if i % 2 == 0:
            surf.fill(_mix(edge, S.WHITE, 0.35), (int(bx - 1), int(by - 1), 2, 1))
    # Central fleshy sac.
    pygame.draw.circle(surf, S.INK, (x, y), int(r * 0.62))
    pygame.draw.circle(surf, P.VIOLET[0] if hostile else P.TEAL[0], (x, y), int(r * 0.55))
    pygame.draw.circle(surf, base, (x, y), int(r * 0.42))
    pygame.draw.circle(surf, S.INK, (x, y), int(r * 0.26))
    core = S.AMBER_HOT if hostile else S.CYAN
    pygame.draw.circle(surf, core, (x, y), max(2, int(2 + 2 * pulse)))
    surf.set_at((x, y), S.WHITE)
    # Tech clamp/injector on hostile growths.
    if hostile:
        pygame.draw.rect(surf, S.STEEL_DARK, (x - 3, y - int(r * 0.72), 6, 4))
        pygame.draw.line(surf, S.STEEL_MID, (x - 3, y - int(r * 0.72)), (x + 2, y - int(r * 0.72)), 1)
        surf.fill(S.RED, (x - 1, y - int(r * 0.72) + 1, 2, 1))
    if hp_ratio < 1.0:
        # Crisp segmented health arc.
        for k in range(8):
            a0 = -math.pi / 2 + math.tau * k / 8
            a1 = a0 + math.tau / 8 * 0.62
            col = S.AMBER if (k + 0.5) / 8 <= hp_ratio else S.STEEL_DARK
            pygame.draw.arc(surf, col, (x - r - 3, y - r - 3, (r + 3) * 2, (r + 3) * 2),
                            a0, a1, 2)
    if flash > 0:
        pygame.draw.circle(surf, S.WHITE, (x, y), int(r * 0.7), 2)
        _hard_glow(surf, x, y, r + 6, S.WHITE, min(160, int(260 * flash)))


def draw_leviathan_segment(surf, pos, radius, t, *, head=False, flash=0.0,
                           wounded=False, index=0, angle=None):
    """Armoured Leviathan segment (or head) with scales, ribs and biolume."""
    x, y = _p(pos)
    r = max(4, int(round(radius)))
    base = P.VIOLET[1] if not head else P.VIOLET[2]
    edge = S.MAGENTA if not head else S.AMBER
    pulse = 0.5 + 0.5 * math.sin(t * 3.0 + index * 0.7)
    # Tight glow under the silhouette.
    _hard_glow(surf, x, y, r + (10 if head else 5), edge, int(24 + 10 * pulse))
    # Side fins on alternating body segments (oriented perpendicular to body).
    if not head:
        a = 0.35 if angle is None else float(angle)
        for side in (-1, 1):
            fin = [
                (x + math.cos(a) * r * 0.35 - math.sin(a) * side * r * 0.55,
                 y + math.sin(a) * r * 0.35 + math.cos(a) * side * r * 0.55),
                (x - math.cos(a) * r * 0.50 - math.sin(a) * side * r * (1.35 if index % 2 else 1.05),
                 y - math.sin(a) * r * 0.50 + math.cos(a) * side * r * (1.35 if index % 2 else 1.05)),
                (x - math.cos(a) * r * 0.85 - math.sin(a) * side * r * 0.20,
                 y - math.sin(a) * r * 0.85 + math.cos(a) * side * r * 0.20),
            ]
            if index % 3 == 0:
                _poly(surf, S.INK, fin)
                _poly(surf, P.VIOLET[1], fin)
                pygame.draw.line(surf, edge, fin[0], fin[1], 1)
    # Armored ring.
    pygame.draw.circle(surf, S.INK, (x, y), r + 2)
    pygame.draw.circle(surf, P.VIOLET[0], (x, y), r + 1)
    pygame.draw.circle(surf, base, (x, y), r)
    # Overlapping chitin bands (discrete arcs, alternating steel fittings).
    bands = 3 if r >= 12 else 2
    for k in range(bands):
        off = (k - (bands - 1) * 0.5) * (r * 0.46) + math.sin(t * 2.2 + index * 0.5 + k * 2.0) * 1.5
        col = S.STEEL_MID if k == 0 else (S.STEEL_DARK if k == bands - 1 else edge)
        if wounded and k == 1:
            col = S.RED_DIM
        # Curved plate line across the segment.
        left = (x - r * 0.82, y + off)
        mid = (x, y + off + (r * 0.18 if not head else 0))
        right = (x + r * 0.82, y + off)
        pygame.draw.lines(surf, S.INK, False, [left, mid, right], 3)
        pygame.draw.lines(surf, col, False, [left, mid, right], 1)
    # Bioluminescent dorsal vein.
    vein = (x, y - r * 0.30)
    if angle is not None:
        vein = (x - math.cos(angle) * r * 0.15, y - math.sin(angle) * r * 0.15)
    pygame.draw.circle(surf, S.INK, (int(vein[0]), int(vein[1])), max(2, r // 4 + 1))
    pygame.draw.circle(surf, edge, (int(vein[0]), int(vein[1])), max(1, r // 5))
    surf.fill(S.WHITE, (int(vein[0]), int(vein[1]), 1, 1))
    # Bolted tech nodes.
    if r >= 10:
        _tech_rivets(surf, x, y, r * 0.74, index * 0.8, S.STEEL_MID, 3)

    if head:
        # Head direction defaults to "up" when no angle is supplied.
        a = -math.pi / 2 if angle is None else float(angle)
        # Heavy snout.
        snout = [_oriented(x, y, a, r * 1.65, 0),
                 _oriented(x, y, a, r * 0.72, r * 0.66),
                 _oriented(x, y, a, r * 0.20, r * 0.85),
                 _oriented(x, y, a, r * 0.20, -r * 0.85),
                 _oriented(x, y, a, r * 0.72, -r * 0.66)]
        _poly(surf, S.INK, snout)
        _poly(surf, P.VIOLET[2], [_oriented(x, y, a, r * 1.46, 0),
                                  _oriented(x, y, a, r * 0.72, r * 0.48),
                                  _oriented(x, y, a, r * 0.38, 0),
                                  _oriented(x, y, a, r * 0.72, -r * 0.48)])
        # Jaw plates and nostril vents.
        for side in (-1, 1):
            jaw = [_oriented(x, y, a, r * 1.18, side * r * 0.26),
                   _oriented(x, y, a, r * 0.55, side * r * 0.74),
                   _oriented(x, y, a, r * 0.40, side * r * 0.34)]
            _poly(surf, S.STEEL_DARK, jaw)
            pygame.draw.line(surf, S.STEEL_MID,
                             _oriented(x, y, a, r * 1.05, side * r * 0.28),
                             _oriented(x, y, a, r * 0.62, side * r * 0.64), 1)
        # Horn crown (steel-tipped amber horns).
        for side, length in ((-1, 1.55), (-0.35, 1.35), (0.35, 1.35), (1, 1.55)):
            base_pt = _oriented(x, y, a, r * 0.12, side * r * 0.72)
            tip_pt = _oriented(x, y, a, -r * 0.42, side * r * length)
            root = _oriented(x, y, a, r * 0.45, side * r * 0.78)
            pygame.draw.polygon(surf, S.INK, [root, tip_pt, base_pt, _oriented(x, y, a, r * 0.48, side * r * 0.52)])
            pygame.draw.line(surf, S.AMBER_DIM, root, tip_pt, 2)
            pygame.draw.line(surf, S.STEEL_MID, _oriented(x, y, a, r * 0.25, side * r * 0.72), tip_pt, 1)
            surf.fill(S.AMBER_HOT, (int(tip_pt[0]), int(tip_pt[1]), 2, 2))
        # Eyes: burning amber slits with ink sockets.
        for side in (-1, 1):
            eye = _oriented(x, y, a, r * 0.62, side * r * 0.48)
            ex, ey = int(eye[0]), int(eye[1])
            pygame.draw.circle(surf, S.INK, (ex, ey), max(2, r // 6 + 1))
            pygame.draw.circle(surf, S.AMBER_HOT, (ex, ey), max(1, r // 7))
            surf.fill(S.WHITE, (ex, ey, 1, 1))
            brow0 = _oriented(x, y, a, r * 0.88, side * r * 0.26)
            brow1 = _oriented(x, y, a, r * 0.48, side * r * 0.72)
            pygame.draw.line(surf, S.STEEL_DARK, brow0, brow1, 2)
        # Teeth along the maw.
        for side in (-1, 1):
            for fwd in (0.86, 1.04, 1.22):
                tooth = _oriented(x, y, a, r * fwd, side * r * 0.26)
                surf.fill(S.WHITE if not wounded else S.AMBER, (int(tooth[0]), int(tooth[1]), 2, 2))
        # Dorsal crest / armor ridges.
        for k in (-0.2, 0.05, 0.3):
            ridge = _oriented(x, y, a, r * k, 0)
            pygame.draw.circle(surf, S.STEEL_DARK, (int(ridge[0]), int(ridge[1])), max(2, r // 5))
            pygame.draw.circle(surf, S.STEEL_MID, (int(ridge[0]), int(ridge[1]) - 1), max(1, r // 8))

    if wounded:
        # Open glowing wound with a hard white slash (he is alive).
        wx, wy = x - r // 3, y + r // 3
        wr = max(3, r // 3)
        pygame.draw.circle(surf, S.INK, (int(wx), int(wy)), wr + 2)
        pygame.draw.circle(surf, S.RED, (int(wx), int(wy)), wr)
        pygame.draw.circle(surf, S.AMBER_HOT, (int(wx), int(wy)), max(1, wr // 2))
        pygame.draw.line(surf, S.WHITE, (int(wx - wr), int(wy - wr // 2)),
                         (int(wx + wr // 2), int(wy + wr)), 1)
    if flash > 0:
        pygame.draw.circle(surf, S.WHITE, (x, y), r + 3, 2)
        _hard_glow(surf, x, y, r + 4, S.WHITE, min(150, int(240 * flash)))


def draw_mod_pickup(surf, pos, t, color=S.CYAN, radius=8):
    """Alien modification pickup: bolted hexagonal data core."""
    x, y = _p(pos)
    pulse = 0.5 + 0.5 * math.sin(t * 6.0)
    _hard_glow(surf, x, y, radius + 11, color, int(40 + 28 * pulse))
    pts = [(x, y - radius - 2), (x + radius, y - 2), (x + radius, y + 2),
           (x, y + radius + 2), (x - radius, y + 2), (x - radius, y - 2)]
    _poly(surf, S.INK, pts)
    _poly(surf, _mix(P.VOID[1], color, 0.35), pts)
    _poly(surf, color, pts, 1)
    inner = [(x, y - radius + 2), (x + radius - 4, y), (x, y + radius - 2), (x - radius + 4, y)]
    _poly(surf, S.INK, inner)
    _poly(surf, _mix(color, S.WHITE, 0.35), inner, 1)
    pygame.draw.circle(surf, S.WHITE, (x, y), 2)
    for k in range(3):
        a = t * 2.0 + math.tau * k / 3
        x0, y0 = x + math.cos(a) * (radius - 1), y + math.sin(a) * (radius - 1)
        x1, y1 = x + math.cos(a) * (radius + 5), y + math.sin(a) * (radius + 5)
        surf.fill(S.WHITE, (int(x1), int(y1), 1, 1))
        pygame.draw.line(surf, S.INK, (int(x0), int(y0)), (int(x1), int(y1)), 3)
        pygame.draw.line(surf, color, (int(x0), int(y0)), (int(x1), int(y1)), 1)


def draw_telegraph_zone(surf, rect, t, color=S.AMBER, progress=0.0):
    """Danger zone: crisp dashed border, corner brackets and diagonal hatching."""
    x, y, w, h = (int(v) for v in rect)
    w = max(1, w)
    h = max(1, h)
    blink = int(t * 14) % 2 == 0
    col = color if blink else _mix(color, S.VOID, 0.42)
    # Subtle translucent fill marks the whole danger area; hatching is kept
    # sparse and low-contrast on small hit zones only (large support-radius
    # telegraphs must not turn into a bright wall of lines).
    alpha = 14 + int(26 * max(0.0, min(1.0, progress)))
    overlay = pygame.Surface((w, h), pygame.SRCALPHA)
    overlay.fill((*col, alpha))
    surf.blit(overlay, (x, y))
    if w <= 220 and h <= 220:
        step = 18
        hatch = _mix(col, S.VOID, 0.72)
        for off in range(-h + 6, w, step):
            t0 = max(0, -off)
            t1 = min(h, w - off)
            if t1 - t0 > 3:
                pygame.draw.line(surf, hatch, (x + off + t0, y + t0),
                                 (x + off + t1, y + t1), 1)
    pygame.draw.rect(surf, col, (x, y, w, h), 1)
    if w > 10 and h > 10:
        # Corner brackets get a second bright pixel for readability.
        for cx, cy, dx, dy in ((x, y, 1, 1), (x + w - 1, y, -1, 1),
                               (x, y + h - 1, 1, -1), (x + w - 1, y + h - 1, -1, -1)):
            pygame.draw.line(surf, S.WHITE if blink else col, (cx, cy), (cx + dx * 6, cy), 1)
            pygame.draw.line(surf, S.WHITE if blink else col, (cx, cy), (cx, cy + dy * 6), 1)
        if progress > 0.0:
            fw = max(1, int(w * max(0.0, min(1.0, progress))))
            pygame.draw.line(surf, col, (x, y + h - 1), (x + fw, y + h - 1), 2)


def draw_telegraph_ring(surf, center, radius, color, t, width=1):
    from .. import arena_art as _AA
    return _AA.draw_telegraph_ring(surf, center, radius, color, t, width)


def draw_telegraph_line(surf, start, end, color, t, width=1):
    from .. import arena_art as _AA
    return _AA.draw_telegraph_line(surf, start, end, color, t, width)
