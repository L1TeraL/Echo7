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

# Safe framing margins (screen px) used by the adaptive zoom.
_MARGIN_X = 40.0
_MARGIN_TOP = 56.0
_MARGIN_BOTTOM = 38.0
_FULL_ARENA = pygame.Rect(0, 0, ARENA_W, ARENA_H)


class ArenaCamera:
    """Smooth follow camera with world/screen conversion and safe framing."""

    def __init__(self, center=None, zoom: float = ARENA_ZOOM_BASE):
        self.center = pygame.Vector2(center if center is not None else ARENA_ANCHOR)
        self.zoom = float(zoom)
        self._bounds = _FULL_ARENA.copy()
        self._clamp_center()

    # -- viewport geometry ---------------------------------------------
    @property
    def view_w(self) -> float:
        return S.WIDTH / self.zoom

    @property
    def view_h(self) -> float:
        return S.HEIGHT / self.zoom

    def _clamp_center(self) -> None:
        r = self._bounds
        hw = self.view_w * 0.5
        hh = self.view_h * 0.5
        min_x = r.left + hw
        max_x = r.right - hw
        min_y = r.top + hh
        max_y = r.bottom - hh
        if min_x > max_x:
            self.center.x = r.centerx
        else:
            self.center.x = max(min_x, min(max_x, self.center.x))
        if min_y > max_y:
            self.center.y = r.centery
        else:
            self.center.y = max(min_y, min(max_y, self.center.y))

    def _keep_player_in_view(self, center: pygame.Vector2, player: pygame.Vector2,
                             zoom: float) -> pygame.Vector2:
        """Bias a camera centre so the player ship never leaves the viewport.

        The weighted boss/player midpoint can lag far behind when the player
        uses the expanded arena to circle or retreat; clamping the centre to a
        safe box around the player keeps flying readable while the boss still
        gets framed whenever it is within reach.  Pure function of its inputs
        (no dt), so camera smoothing stays frame-rate independent.
        """
        zoom = max(0.05, float(zoom))
        rx = max(1.0, (S.WIDTH * 0.5 - _MARGIN_X) / zoom)
        top = max(1.0, (S.HEIGHT * 0.5 - _MARGIN_TOP) / zoom)
        bottom = max(1.0, (S.HEIGHT * 0.5 - _MARGIN_BOTTOM) / zoom)
        cx = max(player.x - rx, min(player.x + rx, center.x))
        cy = max(player.y - bottom, min(player.y + top, center.y))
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
                zoom = min(zoom, (S.WIDTH * 0.5 - _MARGIN_X) / dx)
            dy = p.y - center.y
            if dy < 0:
                avail = S.HEIGHT * 0.5 - _MARGIN_TOP
            else:
                avail = S.HEIGHT * 0.5 - _MARGIN_BOTTOM
            if abs(dy) > 1e-6:
                zoom = min(zoom, avail / abs(dy))
        return max(ARENA_ZOOM_MIN, min(ARENA_ZOOM_BASE, zoom))

    def update(self, dt: float, player_pos, player_vel, boss_pos,
               bounds=None, mode: str = "fight") -> None:
        if dt <= 0.0:
            return
        if bounds is not None:
            self._bounds = pygame.Rect(bounds)
        player = pygame.Vector2(player_pos)
        boss = pygame.Vector2(boss_pos if boss_pos is not None else ARENA_ANCHOR)
        vel = pygame.Vector2(player_vel)

        lead = vel * S.ARENA_LEAD_FACTOR
        if lead.length_squared() > S.ARENA_LEAD_MAX ** 2:
            lead.scale_to_length(S.ARENA_LEAD_MAX)
        target_center = (
            boss * S.ARENA_CENTER_WEIGHT_BOSS
            + player * S.ARENA_CENTER_WEIGHT_PLAYER
            + lead
        )
        target_zoom = self._target_zoom(player, boss, target_center, mode)
        target_center = self._keep_player_in_view(target_center, player, target_zoom)

        # Exponential smoothing is frame-rate independent; the zoom rate cap
        # keeps large changes from popping while still composing by dt.
        a_center = 1.0 - math.exp(-S.ARENA_CENTER_K * dt)
        self.center += (target_center - self.center) * a_center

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
            pass
        elif mode == "dying":
            new_zoom = min(ARENA_ZOOM_MAX, new_zoom)
        else:
            new_zoom = min(ARENA_ZOOM_BASE, new_zoom)
        self.zoom = new_zoom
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
