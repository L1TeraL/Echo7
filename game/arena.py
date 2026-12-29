"""Orbital boss arena: constants, camera and runtime state.

The arena is a 1920x1080 world observed through a 640x360 viewport.  The
camera follows a weighted midpoint between the boss anchor and the player,
leads slightly with the player's velocity and zooms out just enough to keep
the fight readable.  Nothing here imports scenes or reads files.
"""
from __future__ import annotations

import math

import pygame

from . import settings as S

ARENA_W = S.ARENA_W
ARENA_H = S.ARENA_H
ARENA_BOUNDS = pygame.Rect(
    S.ARENA_MARGIN,
    S.ARENA_MARGIN,
    S.ARENA_W - 2 * S.ARENA_MARGIN,
    S.ARENA_H - 2 * S.ARENA_MARGIN,
)
SHEPHERD_BOUNDS = pygame.Rect(S.SHEPHERD_AREA)
SHEPHERD_BOUNDS = SHEPHERD_BOUNDS.clip(ARENA_BOUNDS)
ARENA_ANCHOR = S.ARENA_ANCHOR
PLAYER_SPAWN = S.PLAYER_SPAWN
ARENA_ZOOM_BASE = S.ARENA_ZOOM_BASE
ARENA_ZOOM_MIN = S.ARENA_ZOOM_MIN
ARENA_ZOOM_MAX = S.ARENA_ZOOM_MAX
ARENA_ENTER_TIME = S.ARENA_ENTER_TIME
ARENA_ENTER_TIME_HERDER = S.ARENA_ENTER_TIME_HERDER
ARENA_GRACE = S.ARENA_GRACE
MAX_ARENA_ENEMY_BULLETS = S.MAX_ARENA_ENEMY_BULLETS
MAX_ARENA_ADDS = S.MAX_ARENA_ADDS
MAX_ARENA_ROCKS = S.MAX_ARENA_ROCKS
MAX_ARENA_RAYS = S.MAX_ARENA_RAYS
PLAYER_ARENA_MARGIN = S.PLAYER_ARENA_MARGIN

# Ship footprint in world pixels: the 360-degree aimed interceptor fits a
# 51x51 box at its widest rotation.  The camera and the movement clamp both
# use this half-size so the whole hull (not just its centre point) stays
# clear of the HUD and inside the visible viewport.
PLAYER_SHIP_HALF = 26.0
# Screen-space HUD safety bands (canvas pixels).  The top band clears the
# hull/colony plate, the boss bar and the weapon plate (bottom edge y=64);
# the bottom band clears the radio ticker and the bottom shade; the side
# padding keeps the hull inside the viewport when the camera is clamped.
HUD_SAFE_TOP = 66.0
HUD_SAFE_BOTTOM = 28.0
HUD_SAFE_SIDE = 8.0

# Legacy aliases kept for callers/tests that inspect the framing margins.
_MARGIN_X = HUD_SAFE_SIDE
_MARGIN_TOP = HUD_SAFE_TOP
_MARGIN_BOTTOM = HUD_SAFE_BOTTOM
_FULL_ARENA = pygame.Rect(0, 0, ARENA_W, ARENA_H)


class ArenaCamera:
    """Smooth ship-following arena camera with HUD-aware safe framing.

    During the boss fight the camera tracks the player's ship over the whole
    arena with a small velocity lead; the boss stays reachable through the
    adaptive zoom and the off-screen pointer.  The desired centre is clamped
    to the arena bounds *before* smoothing, so approaching a wall decelerates
    exponentially and stops at the edge without ever revealing the void
    outside the map.  A pure screen-space safety box accounts for the HUD
    bands and the rotated ship hull so the ship never slides under a plate.
    """

    def __init__(self, center=None, zoom: float = ARENA_ZOOM_BASE):
        self.center = pygame.Vector2(center if center is not None else ARENA_ANCHOR)
        self.zoom = float(zoom)
        self._bounds = _FULL_ARENA.copy()
        self.hud_safe_top = HUD_SAFE_TOP
        self.hud_safe_bottom = HUD_SAFE_BOTTOM
        self.hud_safe_side = HUD_SAFE_SIDE
        self._clamp_center()

    # -- viewport geometry ---------------------------------------------
    @property
    def view_w(self) -> float:
        return S.WIDTH / self.zoom

    @property
    def view_h(self) -> float:
        return S.HEIGHT / self.zoom

    def _clamp_point(self, point: pygame.Vector2, zoom: float,
                     bounds: pygame.Rect | None = None) -> pygame.Vector2:
        """Clamp a camera centre so the zoomed viewport stays in ``bounds``."""
        r = self._bounds if bounds is None else bounds
        z = max(0.05, float(zoom))
        hw = S.WIDTH / z * 0.5
        hh = S.HEIGHT / z * 0.5
        px, py = float(point[0]), float(point[1])
        min_x, max_x = r.left + hw, r.right - hw
        if min_x > max_x:
            px = r.centerx
        else:
            px = max(min_x, min(max_x, px))
        min_y, max_y = r.top + hh, r.bottom - hh
        if min_y > max_y:
            py = r.centery
        else:
            py = max(min_y, min(max_y, py))
        return pygame.Vector2(px, py)

    def _clamp_center(self) -> None:
        self.center = self._clamp_point(self.center, self.zoom)

    def safe_screen_rect(self, zoom: float | None = None) -> pygame.Rect:
        """Screen-space box the ship's centre must stay inside (HUD-safe)."""
        z = max(0.05, float(self.zoom if zoom is None else zoom))
        half = PLAYER_SHIP_HALF * z
        left = self.hud_safe_side + half
        top = self.hud_safe_top + half
        right = S.WIDTH - self.hud_safe_side - half
        bottom = S.HEIGHT - self.hud_safe_bottom - half
        if right < left:
            left = right = S.WIDTH * 0.5
        if bottom < top:
            top = bottom = S.HEIGHT * 0.5
        return pygame.Rect(int(math.ceil(left)), int(math.ceil(top)),
                           max(1, int(math.floor(right)) - int(math.ceil(left))),
                           max(1, int(math.floor(bottom)) - int(math.ceil(top))))

    def player_bounds(self, zoom: float | None = None,
                      bounds: pygame.Rect | None = None) -> pygame.Rect:
        """Movement rectangle that keeps the hull HUD-safe even at the walls.

        When the camera is clamped to a map edge the ship's screen distance
        from that edge equals its world distance from the edge times zoom.
        The inset below is the exact minimum needed for the hull half-size
        plus the HUD safety band at the given zoom, so the interior of the
        arena remains completely unrestricted.
        """
        r = self._bounds if bounds is None else pygame.Rect(bounds)
        z = max(0.05, float(self.zoom if zoom is None else zoom))
        left = r.left + PLAYER_SHIP_HALF + self.hud_safe_side / z
        right = r.right - PLAYER_SHIP_HALF - self.hud_safe_side / z
        top = r.top + PLAYER_SHIP_HALF + self.hud_safe_top / z
        bottom = r.bottom - PLAYER_SHIP_HALF - self.hud_safe_bottom / z
        if right < left:
            left = right = r.centerx
        if bottom < top:
            top = bottom = r.centery
        return pygame.Rect(int(math.ceil(left)), int(math.ceil(top)),
                           max(0, int(math.floor(right)) - int(math.ceil(left))),
                           max(0, int(math.floor(bottom)) - int(math.ceil(top))))

    def _keep_player_in_view(self, center: pygame.Vector2, player: pygame.Vector2,
                             zoom: float) -> pygame.Vector2:
        """Bias a camera centre so the hull never enters a HUD band.

        Pure function of its inputs (no dt), so camera smoothing stays
        frame-rate independent.
        """
        z = max(0.05, float(zoom))
        half = PLAYER_SHIP_HALF
        room_x = max(1.0, (S.WIDTH * 0.5 - self.hud_safe_side) / z - half)
        room_top = max(1.0, (S.HEIGHT * 0.5 - self.hud_safe_top) / z - half)
        room_bottom = max(1.0, (S.HEIGHT * 0.5 - self.hud_safe_bottom) / z - half)
        cx = max(player.x - room_x, min(player.x + room_x, center.x))
        cy = max(player.y - room_bottom, min(player.y + room_top, center.y))
        return pygame.Vector2(cx, cy)

    def view_rect(self) -> pygame.Rect:
        self._clamp_center()
        w = max(1, int(round(self.view_w)))
        h = max(1, int(round(self.view_h)))
        r = self._bounds
        left = int(round(self.center.x - w * 0.5))
        top = int(round(self.center.y - h * 0.5))
        left = max(r.left, min(r.right - w, left))
        top = max(r.top, min(r.bottom - h, top))
        return pygame.Rect(left, top, w, h)

    def world_to_screen(self, point) -> pygame.Vector2:
        r = self.view_rect()
        x = float(point[0])
        y = float(point[1])
        return pygame.Vector2(
            (x - r.left) * S.WIDTH / r.width,
            (y - r.top) * S.HEIGHT / r.height,
        )

    def screen_to_world(self, point) -> pygame.Vector2:
        r = self.view_rect()
        x = float(point[0])
        y = float(point[1])
        return pygame.Vector2(
            r.left + x * r.width / S.WIDTH,
            r.top + y * r.height / S.HEIGHT,
        )

    def screen_to_world_bounds(self) -> pygame.Rect:
        return self.view_rect()

    def framing(self) -> dict:
        """Current framing snapshot (handy for tests and debug overlays)."""
        return {
            "center": self.center.copy(),
            "zoom": self.zoom,
            "view_rect": self.view_rect(),
            "view_w": self.view_w,
            "view_h": self.view_h,
            "safe_screen": self.safe_screen_rect(),
        }

    # -- control --------------------------------------------------------
    def snap(self, center=None, zoom=None, bounds=None,
             allow_transition_zoom: bool = False) -> None:
        if bounds is not None:
            self._bounds = pygame.Rect(bounds)
        if zoom is not None:
            z = float(zoom)
            if not allow_transition_zoom:
                z = max(ARENA_ZOOM_MIN, min(ARENA_ZOOM_MAX, z))
            self.zoom = max(0.5, z)
        if center is not None:
            self.center = pygame.Vector2(center)
        self._clamp_center()

    def start_transition(self, player_pos=None, bounds=None) -> None:
        """Snap to the vertical-mode player area with zoom 1.0."""
        self._bounds = pygame.Rect(bounds) if bounds is not None else _FULL_ARENA.copy()
        self.zoom = S.ARENA_ZOOM_TRANSITION
        if player_pos is not None:
            self.center = pygame.Vector2(player_pos)
        else:
            self.center = pygame.Vector2(ARENA_ANCHOR)
        self._clamp_center()

    def _raw_target(self, player: pygame.Vector2, vel: pygame.Vector2,
                    boss: pygame.Vector2, mode: str) -> pygame.Vector2:
        lead = vel * S.ARENA_LEAD_FACTOR
        if lead.length_squared() > S.ARENA_LEAD_MAX ** 2:
            lead.scale_to_length(S.ARENA_LEAD_MAX)
        if mode == "fight":
            # Ship-following camera: the player's ship is the anchor; only a
            # capped velocity lead looks ahead along the flight path.
            return player + lead
        # The transition shot and the death spectacle keep the boss and ship
        # in one composition; the ship safety box below still protects the
        # hull from slipping under the HUD.
        return (
            boss * S.ARENA_CENTER_WEIGHT_BOSS
            + player * S.ARENA_CENTER_WEIGHT_PLAYER
            + lead
        )

    def _target_zoom(self, player: pygame.Vector2, boss: pygame.Vector2,
                     center: pygame.Vector2, mode: str) -> float:
        if mode == "transition":
            return ARENA_ZOOM_BASE
        if mode == "dying":
            return ARENA_ZOOM_MAX
        zoom = ARENA_ZOOM_BASE
        for p in (player, boss):
            dx = abs(p.x - center.x)
            if dx > 1e-6:
                zoom = min(zoom, (S.WIDTH * 0.5 - self.hud_safe_side) / dx)
            dy = p.y - center.y
            if dy < 0:
                avail = S.HEIGHT * 0.5 - self.hud_safe_top
            else:
                avail = S.HEIGHT * 0.5 - self.hud_safe_bottom
            if abs(dy) > 1e-6:
                zoom = min(zoom, avail / abs(dy))
        return max(ARENA_ZOOM_MIN, min(ARENA_ZOOM_BASE, zoom))

    def desired_center(self, player_pos, player_vel=None, boss_pos=None,
                       bounds=None, mode: str = "fight",
                       zoom: float | None = None) -> pygame.Vector2:
        """Final camera centre target for the given state (no smoothing)."""
        player = pygame.Vector2(player_pos)
        boss = pygame.Vector2(boss_pos if boss_pos is not None else ARENA_ANCHOR)
        vel = pygame.Vector2(player_vel) if player_vel is not None else pygame.Vector2()
        r = self._bounds if bounds is None else pygame.Rect(bounds)
        raw = self._raw_target(player, vel, boss, mode)
        z = float(zoom) if zoom is not None else self._target_zoom(player, boss, raw, mode)
        centered = self._keep_player_in_view(raw, player, z)
        return self._clamp_point(centered, z, r)

    def update(self, dt: float, player_pos, player_vel, boss_pos,
               bounds=None, mode: str = "fight") -> None:
        if dt <= 0.0:
            return
        if bounds is not None:
            self._bounds = pygame.Rect(bounds)
        player = pygame.Vector2(player_pos)
        boss = pygame.Vector2(boss_pos if boss_pos is not None else ARENA_ANCHOR)
        vel = pygame.Vector2(player_vel)

        raw = self._raw_target(player, vel, boss, mode)
        target_zoom = self._target_zoom(player, boss, raw, mode)

        # Zoom smoothing with the existing frame-rate independent rate cap.
        a_zoom = 1.0 - math.exp(-S.ARENA_ZOOM_K * dt)
        dz = (target_zoom - self.zoom) * a_zoom
        if mode == "transition":
            rate = 1.2
        elif mode == "dying":
            rate = 0.6
        else:
            rate = 0.48
        limit = rate * dt
        if abs(dz) > limit:
            dz = math.copysign(limit, dz)
        new_zoom = self.zoom + dz
        new_zoom = max(ARENA_ZOOM_MIN, new_zoom)
        if mode == "transition":
            new_zoom = max(ARENA_ZOOM_MIN, new_zoom)
        elif mode == "dying":
            new_zoom = min(ARENA_ZOOM_MAX, new_zoom)
        else:
            new_zoom = min(ARENA_ZOOM_BASE, new_zoom)
        # Never zoom out while the ship would leave the HUD-safe box at the
        # wall it is hugging: hold the current zoom until it moves inward.
        if new_zoom < self.zoom and not self.player_bounds(new_zoom).inflate(2, 2).collidepoint(player):
            new_zoom = self.zoom
        self.zoom = new_zoom

        # Clamp the target to the arena bounds *before* smoothing so a wall
        # acts as a soft stop: the camera decelerates exponentially onto the
        # boundary instead of hitting it at speed.
        target_center = self._keep_player_in_view(raw, player, self.zoom)
        target_center = self._clamp_point(target_center, self.zoom)

        a_center = 1.0 - math.exp(-S.ARENA_CENTER_K * dt)
        self.center += (target_center - self.center) * a_center
        self._clamp_center()


class ArenaState:
    """Runtime state of the orbital arena (not serialised)."""

    def __init__(self):
        self.active = False
        self.phase = "idle"
        self.transition_t = 0.0
        self.transition_duration = ARENA_ENTER_TIME
        self.grace = 0.0
        self.camera = ArenaCamera()
        self.boss_kind = ""
        self.seed = 0
        self.player_start = pygame.Vector2(S.WIDTH * 0.5, S.HEIGHT * 0.5)
        self.last_boss_pos = pygame.Vector2(ARENA_ANCHOR)
        self.dissolve_strength = 0.0

    @property
    def entering(self) -> bool:
        return self.active and self.phase == "enter"

    @property
    def in_fight(self) -> bool:
        return self.active and self.phase == "play"

    @property
    def progress(self) -> float:
        if self.transition_duration <= 0:
            return 1.0
        return max(0.0, min(1.0, self.transition_t / self.transition_duration))

    def start_transition(self, boss_kind: str, seed: int = 0,
                         player_pos=None) -> None:
        self.active = True
        self.phase = "enter"
        self.transition_t = 0.0
        self.transition_duration = (
            ARENA_ENTER_TIME_HERDER if boss_kind == "herder" else ARENA_ENTER_TIME
        )
        self.grace = 0.0
        self.boss_kind = boss_kind
        self.seed = int(seed)
        self.dissolve_strength = 1.0
        if player_pos is not None:
            self.player_start = pygame.Vector2(player_pos)
        self.camera.start_transition(self.player_start, ARENA_BOUNDS)

    def update(self, dt: float) -> bool:
        """Advance transition/grace timers; returns True on transition end."""
        if not self.active:
            return False
        if self.phase == "enter":
            self.transition_t += dt
            if self.transition_t >= self.transition_duration:
                self.transition_t = self.transition_duration
                self.phase = "play"
                self.grace = ARENA_GRACE
                self.dissolve_strength = 0.0
                return True
        elif self.phase == "play":
            self.grace = max(0.0, self.grace - dt)
        return False

    def start_fight(self) -> None:
        self.phase = "play"
        self.grace = ARENA_GRACE

    def mark_dying(self) -> None:
        if self.active and self.phase not in ("dying",):
            self.phase = "dying"

    def mark_cleared(self) -> None:
        if self.active:
            self.phase = "cleared"

    def mark_done(self) -> None:
        if self.active:
            self.phase = "done"

    def screen_to_world(self, point) -> pygame.Vector2:
        return self.camera.screen_to_world(point)

    def world_to_screen(self, point) -> pygame.Vector2:
        return self.camera.world_to_screen(point)

    def view_rect(self) -> pygame.Rect:
        return self.camera.view_rect()
