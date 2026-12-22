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
PLAYER_HULL = 70
PLAYER_MIN_Y = 187
PLAYER_MAX_Y = 327
PLAYER_MIN_X = 13
PLAYER_MAX_X = WIDTH - 13
PLAYER_AIM_TILT_DEG = 22.0

FIRE_COOLDOWN = 0.155
FIRE_COOLDOWN_RAPID = 0.099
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

COLONY_HULL = 80
COLONY_DAMAGE_METEOR = 7
COLONY_DAMAGE_ENEMY = 11

GROUND_Y = 337

# --- Orbital boss arena -----------------------------------------------------
ARENA_W = 1920
ARENA_H = 1080
ARENA_MARGIN = 32
ARENA_ANCHOR = (960, 540)
PLAYER_SPAWN = (960, 880)
# Bounded combat area for the Shepherd (last boss): a spacious central zone,
# far from the arena corners, in which it moves and teleports freely.
SHEPHERD_AREA = (410, 260, 1100, 560)
PLAYER_ARENA_MARGIN = 14
ARENA_ZOOM_BASE = 0.80
ARENA_ZOOM_MIN = 0.66
ARENA_ZOOM_MAX = 0.86
ARENA_ZOOM_TRANSITION = 1.0
ARENA_CENTER_WEIGHT_BOSS = 0.55
ARENA_CENTER_WEIGHT_PLAYER = 0.45
ARENA_LEAD_FACTOR = 0.22
ARENA_LEAD_MAX = 46.0
ARENA_CENTER_K = 5.0
ARENA_ZOOM_K = 2.8
ARENA_ENTER_TIME = 2.2
ARENA_ENTER_TIME_HERDER = 1.9
ARENA_GRACE = 0.9
MAX_ARENA_ENEMY_BULLETS = 36
MAX_ARENA_ADDS = 8
MAX_ARENA_ROCKS = 6
MAX_ARENA_RAYS = 2
ARENA_ROCK_DAMAGE = 12

# Boss rewards are centralised so cutscenes, HUD and tests share one table.
BOSS_REWARDS = {
    "harvester": {"score": 1600, "sparks": 60, "shards": 3, "bonus": 300},
    "shepherd": {"score": 5000, "sparks": 100, "shards": 3, "bonus": 300},
    "herder": {"score": 900, "sparks": 40, "shards": 1, "bonus": 150},
    # Chapter 2 bosses.
    "fortress": {"score": 2600, "sparks": 95, "shards": 3, "bonus": 350},
    "distorter": {"score": 3000, "sparks": 115, "shards": 3, "bonus": 400},
    "leviathan_first": {"score": 2100, "sparks": 75, "shards": 2, "bonus": 320},
    "leviathan_final": {"score": 5200, "sparks": 160, "shards": 3, "bonus": 500},
}
BOSS_PHASE_DROPS = {
    "harvester": {2: "repair"},
    "shepherd": {2: "repair", 3: "triple"},
    "herder": {2: "repair"},
}

# --- Misc ------------------------------------------------------------------
# Chapter 1 still owns watches 1..12 (kept as WATCH_COUNT for old callers and
# tests).  Chapter 2 appends watches 13..26; campaign.total_watches() is the
# single source of truth for the whole campaign.
WATCH_COUNT = 12
CHAPTER_1_WATCH_COUNT = 12
CHAPTER_2_WATCH_COUNT = 14
TOTAL_WATCH_COUNT = CHAPTER_1_WATCH_COUNT + CHAPTER_2_WATCH_COUNT
TRUE_ENDING_SHARDS = 12
SAVE_FILE = "save.json"
