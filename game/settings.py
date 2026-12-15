"""Global configuration: resolution, palette, gameplay tuning."""
from __future__ import annotations

# --- Display ---------------------------------------------------------------
WIDTH = 640
HEIGHT = 360
FPS = 60
TITLE = "ECHO-7: THE LAST LIGHT"

# The game is rendered at WIDTH x HEIGHT and upscaled with nearest-neighbour
# filtering, so every pixel stays crisp at any window size.
DEFAULT_SCALE = 3

# Logical viewport of the daytime station shifts.  The station world stays
# 640x384 and its camera still follows Soyka through this 384x216 window; the
# world layer is then scaled nearest-neighbour to the 640x360 canvas.  HUD,
# briefings, repair overlays and mouse coordinates work in canvas space.
STATION_VIEW_W = 384
STATION_VIEW_H = 216

# Coordinate/speed factor from the former 384x216 night-watch playfield.
WORLD_SCALE = WIDTH / STATION_VIEW_W

# --- Palette ---------------------------------------------------------------
VOID = (8, 6, 20)
DEEP = (14, 12, 34)
DUSK = (26, 20, 54)
NEBULA_A = (46, 30, 82)
NEBULA_B = (22, 54, 88)
NEBULA_C = (58, 24, 72)

STAR = (214, 232, 255)
STAR_DIM = (120, 142, 190)
STAR_WARM = (255, 226, 178)

CYAN = (92, 228, 255)
CYAN_DIM = (40, 116, 150)
CYAN_DARK = (18, 52, 74)

AMBER = (255, 186, 74)
AMBER_HOT = (255, 242, 196)
AMBER_DIM = (168, 104, 36)

MAGENTA = (255, 92, 158)
MAGENTA_DIM = (150, 44, 104)

RED = (236, 66, 84)
RED_DIM = (128, 34, 52)

GREEN = (126, 242, 166)
GREEN_DIM = (48, 130, 92)

STEEL = (176, 190, 222)
STEEL_MID = (112, 126, 160)
STEEL_DARK = (62, 72, 102)
INK = (18, 16, 30)

WHITE = (246, 250, 255)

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
