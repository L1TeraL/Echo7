"""Shared colour system: ramps, mixing and light/shadow helpers.

The game is still fully procedural, but every material now comes from a
short ramp instead of a single flat constant.  Ramps are ordered from the
darkest shadow to the brightest highlight and deliberately shift hue:
shadows lean blue/violet, highlights lean warm.
"""
from __future__ import annotations

Color = tuple[int, int, int]

# --- Ramps -----------------------------------------------------------------

VOID: tuple[Color, ...] = (
    (5, 6, 13), (9, 12, 24), (14, 20, 40), (20, 29, 61),
    (29, 42, 86), (40, 58, 114),
)

TEAL: tuple[Color, ...] = (
    (7, 24, 32), (12, 44, 56), (18, 69, 84), (27, 100, 116),
    (42, 140, 153), (84, 196, 198),
)

VIOLET: tuple[Color, ...] = (
    (21, 10, 30), (36, 16, 48), (56, 24, 74), (82, 35, 102),
    (116, 52, 138), (164, 91, 174),
)

STEEL: tuple[Color, ...] = (
    (20, 24, 39), (35, 42, 63), (56, 67, 95), (85, 100, 132),
    (127, 145, 174), (183, 200, 221), (237, 245, 255),
)

CYAN: tuple[Color, ...] = (
    (6, 34, 44), (10, 65, 80), (16, 107, 124), (26, 158, 176),
    (53, 214, 226), (155, 255, 255),
)

AMBER: tuple[Color, ...] = (
    (36, 16, 4), (74, 34, 6), (124, 60, 12), (179, 95, 20),
    (232, 148, 40), (255, 201, 104), (255, 243, 210),
)

MAGENTA: tuple[Color, ...] = (
    (38, 6, 15), (69, 11, 29), (110, 18, 48), (160, 28, 73),
    (217, 53, 108), (255, 127, 163),
)

RED: tuple[Color, ...] = (
    (38, 8, 13), (68, 13, 21), (108, 20, 31), (156, 29, 44),
    (208, 47, 62), (255, 106, 116),
)

GREEN: tuple[Color, ...] = (
    (6, 23, 15), (11, 45, 29), (18, 72, 47), (29, 112, 71),
    (47, 166, 102), (116, 227, 155), (200, 255, 217),
)

RAMPS: dict[str, tuple[Color, ...]] = {
    "void": VOID,
    "teal": TEAL,
    "violet": VIOLET,
    "steel": STEEL,
    "cyan": CYAN,
    "amber": AMBER,
    "magenta": MAGENTA,
    "red": RED,
    "green": GREEN,
}

# --- Sky anchors -----------------------------------------------------------

SKY_TOP: Color = (6, 8, 20)
SKY_MID: Color = (12, 16, 38)
SKY_BOTTOM: Color = (5, 6, 12)
NEBULA_TEAL: Color = (22, 149, 140)
NEBULA_VIOLET: Color = (130, 44, 157)
NEBULA_WARM: Color = (160, 72, 28)
DUST: Color = (2, 3, 8)

# Calm watch-sky anchors: deep blue space with deep-violet clouds.  Values
# stay close together so the backdrop never outshines gameplay objects.
WATCH_SKY_TOP: Color = (7, 10, 26)
WATCH_SKY_MID: Color = (13, 20, 48)
WATCH_SKY_BOTTOM: Color = (6, 9, 22)
WATCH_BLUE: Color = (36, 56, 112)
WATCH_VIOLET: Color = (62, 40, 112)

STAR_COOL: Color = (176, 198, 235)
STAR_WARM: Color = (255, 224, 176)


def clamp8(value: float) -> int:
    return max(0, min(255, int(round(value))))


def mix(a: Color, b: Color, t: float) -> Color:
    """Linear blend between two colours; ``t`` is clamped to 0..1."""
    t = 0.0 if t < 0 else (1.0 if t > 1 else t)
    return (
        clamp8(a[0] + (b[0] - a[0]) * t),
        clamp8(a[1] + (b[1] - a[1]) * t),
        clamp8(a[2] + (b[2] - a[2]) * t),
    )


def ramp(name: str, t: float) -> Color:
    """Sample a ramp with linear interpolation between its stops."""
    stops = RAMPS[name]
    t = 0.0 if t < 0 else (1.0 if t > 1 else t)
    pos = t * (len(stops) - 1)
    i = int(pos)
    if i >= len(stops) - 1:
        return stops[-1]
    return mix(stops[i], stops[i + 1], pos - i)


def pick(name: str, index: int) -> Color:
    stops = RAMPS[name]
    return stops[max(0, min(len(stops) - 1, int(index)))]


def shade(color: Color, amount: float) -> Color:
    """Lighten (``amount > 0``) toward white or darken toward black."""
    target = (255, 255, 255) if amount >= 0 else (0, 0, 0)
    return mix(color, target, abs(amount))


def with_alpha(color: Color, alpha: int) -> tuple[int, int, int, int]:
    return (color[0], color[1], color[2], max(0, min(255, int(alpha))))


def temperature(color: Color, warm: float) -> Color:
    """Push a colour toward warm amber or cool cyan without changing value."""
    if warm >= 0:
        return mix(color, (255, 196, 120), warm)
    return mix(color, (90, 140, 210), -warm)
