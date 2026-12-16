"""Global configuration: resolution, palette, gameplay tuning."""
from __future__ import annotations

from . import palette as P

# --- Display ---------------------------------------------------------------
WIDTH = 640
HEIGHT = 360
FPS = 60
TITLE = "ECHO-7: THE LAST LIGHT"

# The game is rendered at WIDTH x HEIGHT and upscaled with nearest-neighbour
# filtering, so every pixel stays crisp at any window size.
DEFAULT_SCALE = 3

# Daytime station shifts are authored natively in the 640x360 canvas space:
# rooms, camera and props share one pixel grid, so there is no fractional
# 384x216 -> 640x360 stretch.  The world is still larger than the camera
# viewport and scrolls under the HUD.
STATION_VIEW_W = 640
STATION_VIEW_H = 360

# Coordinate/speed factor from the original 384x216 night-watch playfield.
# Kept as a fixed 5/3 even though the station viewport is now native: night
# meteor/dust speeds and world geometry constants depend on it.
WORLD_SCALE = 5 / 3

# --- Palette ---------------------------------------------------------------
# Single source of truth: the ramps live in ``game.palette``.  These aliases
# keep the older modules working while every colour still comes from a ramp.
VOID = P.VOID[0]
DEEP = P.VOID[1]
DUSK = P.VOID[2]
NEBULA_A = P.VIOLET[3]
NEBULA_B = P.TEAL[3]
NEBULA_C = P.MAGENTA[2]

STAR = (214, 232, 255)
STAR_DIM = (120, 142, 190)
STAR_WARM = (255, 226, 178)

CYAN = P.CYAN[4]
CYAN_DIM = P.CYAN[2]
CYAN_DARK = P.CYAN[0]

AMBER = P.AMBER[4]
AMBER_HOT = P.AMBER[6]
AMBER_DIM = P.AMBER[3]

MAGENTA = P.MAGENTA[4]
MAGENTA_DIM = P.MAGENTA[3]

RED = P.RED[4]
RED_DIM = P.RED[2]

GREEN = P.GREEN[4]
GREEN_DIM = P.GREEN[2]

STEEL = P.STEEL[4]
STEEL_MID = P.STEEL[3]
STEEL_DARK = P.STEEL[2]
INK = (9, 11, 22)

WHITE = (246, 250, 255)

# High-contrast HUD text colours (WCAG contrast >= 7:1 on the dark HUD
# plates, checked by tests/test_visual_acceptance.py).  Icons, bars and
# world lighting keep using the deeper ramp stops above.
HUD_MUTED = P.STEEL[5]
HUD_MAGENTA = P.MAGENTA[5]
HUD_RED = P.mix(P.RED[5], (255, 255, 255), 0.36)
HUD_GREEN = P.GREEN[5]

# --- Gameplay tuning -------------------------------------------------------
PLAYER_SPEED = 333.0          # px / second
PLAYER_FOCUS_SPEED = 173.0    # while holding the focus key
PLAYER_DASH_SPEED = 1167.0
PLAYER_DASH_TIME = 0.13
PLAYER_DASH_COOLDOWN = 1.05
PLAYER_INVULN_ON_HIT = 1.15
PLAYER_INVULN_ON_DASH = 0.30
PLAYER_HULL = 100
PLAYER_MIN_Y = 187
PLAYER_MAX_Y = 327
PLAYER_MIN_X = 13
PLAYER_MAX_X = WIDTH - 13
PLAYER_AIM_TILT_DEG = 22.0

FIRE_COOLDOWN = 0.155
FIRE_COOLDOWN_RAPID = 0.085
BULLET_SPEED = 717.0
BULLET_DAMAGE = 1

RAPID_TIME = 12.0
TRIPLE_TIME = 16.0
# On the hardest watches the first few kills guarantee a triple-shot drop, so
# the late game is not decided by a lucky 12% roll.
TRIPLE_PITY_KILLS = 6
# Hard ceiling on hostile projectiles: even a crowded late watch must stay
# readable and dodgeable instead of turning into a wall of magenta dots.
MAX_ENEMY_BULLETS = 18
# Live cap for splitter children and elite modifiers in the night watches.
MAX_FRAGMENTS = 6
MAX_ELITES = 2

COMBO_WINDOW = 2.6            # seconds to keep the combo alive
COMBO_STEP = 8                # kills per multiplier step
COMBO_MAX = 8

COLONY_HULL = 100
COLONY_DAMAGE_METEOR = 7
COLONY_DAMAGE_ENEMY = 11

GROUND_Y = 337

# --- Misc ------------------------------------------------------------------
WATCH_COUNT = 12
TRUE_ENDING_SHARDS = 12
SAVE_FILE = "save.json"
