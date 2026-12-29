"""Application shell: window, scaling, input, scene flow and progress."""
from __future__ import annotations

import argparse
import copy
import math
import os
import random

import pygame

from . import art
from . import campaign
from . import cutscene_art
from . import progression
from . import preferences as prefs
from . import save as save_mod
from . import scenes
from . import settings as S
from . import station
from . import station_story
from . import story
from .audio import Audio
from .waves import LEVEL_BY_INDEX


def fit_integer_window_size(desktop_w: int, desktop_h: int) -> tuple[int, int]:
    """Pick the largest whole-number pixel scale that fits the desktop.

    A fractional scale (for example 2.7x) makes one source pixel occupy a
    different number of screen pixels from frame to frame, which shows up as
    shimmering edges.  The HD-pixel look depends on a stable grid, so the
    default window is always an integer multiple of 640x360.
    """
    try:
        dw, dh = int(desktop_w), int(desktop_h)
    except (TypeError, ValueError):
        return S.WIDTH * S.DEFAULT_SCALE, S.HEIGHT * S.DEFAULT_SCALE
    if dw <= 0 or dh <= 0:
        return S.WIDTH * S.DEFAULT_SCALE, S.HEIGHT * S.DEFAULT_SCALE
    usable_w = int(dw * 0.96)
    usable_h = int(dh * 0.94)
    scale = min(usable_w // S.WIDTH, usable_h // S.HEIGHT)
    scale = max(1, scale)
    return S.WIDTH * scale, S.HEIGHT * scale


def compute_initial_window_size(desktop_w: int, desktop_h: int) -> tuple[int, int]:
    """Initial client size for the framed window filling the desktop.

    The game launches as a normal window with the native OS frame, not in
    exclusive fullscreen.  The initial size hugs the desktop edges leaving
    just enough room for the title bar / menu bar (the real desktop run then
    lets SDL maximise the window to the exact usable work area).  Pure helper
    so sizing rules can be tested without a display.
    """
    fallback = (S.WIDTH * S.DEFAULT_SCALE, S.HEIGHT * S.DEFAULT_SCALE)
    try:
        dw, dh = int(desktop_w), int(desktop_h)
    except (TypeError, ValueError):
        return fallback
    if dw <= 0 or dh <= 0:
        return fallback
    if dw < S.WIDTH or dh < S.HEIGHT:
        return S.WIDTH, S.HEIGHT
    w = max(S.WIDTH, dw - 2)
    h = max(S.HEIGHT, dh - 80)
    return w, h


# SDL scancodes describe physical key positions, while ``event.key`` follows
# the active keyboard layout.  On a Russian (or any non-US) layout letter keys
# therefore stop matching pygame.K_* constants.  Normalising by scancode keeps
# WASD, Q, P, M, H, Z and X working on every layout.
_KEY_FROM_SCANCODE: dict[int, int] = {
    getattr(pygame, f"KSCAN_{ch}"): getattr(pygame, f"K_{ch.lower()}")
    for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    if hasattr(pygame, f"KSCAN_{ch}") and hasattr(pygame, f"K_{ch.lower()}")
}
_KEY_FROM_SCANCODE.update(
    {
        pygame.KSCAN_ESCAPE: pygame.K_ESCAPE,
        pygame.KSCAN_RETURN: pygame.K_RETURN,
        pygame.KSCAN_KP_ENTER: pygame.K_KP_ENTER,
        pygame.KSCAN_SPACE: pygame.K_SPACE,
        pygame.KSCAN_LEFT: pygame.K_LEFT,
        pygame.KSCAN_RIGHT: pygame.K_RIGHT,
        pygame.KSCAN_UP: pygame.K_UP,
        pygame.KSCAN_DOWN: pygame.K_DOWN,
        pygame.KSCAN_LCTRL: pygame.K_LCTRL,
        pygame.KSCAN_RCTRL: pygame.K_RCTRL,
        pygame.KSCAN_LSHIFT: pygame.K_LSHIFT,
        pygame.KSCAN_RSHIFT: pygame.K_RSHIFT,
        pygame.KSCAN_F3: pygame.K_F3,
        pygame.KSCAN_F11: pygame.K_F11,
    }
)


def canonical_key(event: pygame.event.Event) -> int:
    """Return a US-layout key constant for a KEYDOWN/KEYUP event."""
    scancode = getattr(event, "scancode", None)
    if scancode is not None:
        mapped = _KEY_FROM_SCANCODE.get(scancode)
        if mapped is not None:
            return mapped
    return int(getattr(event, "key", 0))


def normalize_key_event(event: pygame.event.Event) -> pygame.event.Event:
    """Rewrite letter keys to their US-layout constants.

    Scenes only ever see the normalised event, so ``K_q``, ``K_h`` and the
    WASD cluster keep working no matter which keyboard layout produced them.
    """
    if event.type not in (pygame.KEYDOWN, pygame.KEYUP):
        return event
    key = canonical_key(event)
    if key == getattr(event, "key", None):
        return event
    data = dict(event.dict)
    data["key"] = key
    return pygame.event.Event(event.type, data)


class RunStats:
    def __init__(self):
        self.score = 0
        self.shards = 0
        self.kills = 0
        self.best_combo = 1
        self.watch = 1

    def as_dict(self) -> dict:
        return {
            "score": self.score,
            "shards": self.shards,
            "kills": self.kills,
            "best_combo": self.best_combo,
            "watch": self.watch,
        }


class App:
    def __init__(
        self,
        scale: int | None = None,
        fullscreen: bool = False,
        headless: bool = False,
        save_path: str | None = None,
        pixel_perfect: bool = False,
    ):
        # Ask SDL to centre the window on the primary monitor before the
        # video subsystem is initialised.  Failure to honour this is harmless.
        os.environ.setdefault("SDL_VIDEO_CENTERED", "1")
        pygame.init()
        pygame.display.set_caption(S.TITLE)
        self.headless = headless
        self.pixel_perfect = bool(pixel_perfect)
        self._explicit_scale = scale is not None
        # The game always launches in a standard framed window, never in
        # exclusive fullscreen.  On a real desktop the window fills the
        # available screen area; headless/CI runs keep a small virtual window
        # so tests can address pixels without a display.
        if self.headless:
            if scale is not None:
                self.scale = max(1, int(scale))
                self._windowed_size = (S.WIDTH * self.scale, S.HEIGHT * self.scale)
            else:
                self.scale = S.DEFAULT_SCALE
                desktop = self._desktop_size()
                if desktop is None:
                    self._windowed_size = (S.WIDTH * S.DEFAULT_SCALE, S.HEIGHT * S.DEFAULT_SCALE)
                elif self.pixel_perfect:
                    self._windowed_size = fit_integer_window_size(*desktop)
                    self.scale = self._windowed_size[0] // S.WIDTH
                else:
                    self._windowed_size = compute_initial_window_size(*desktop)
        else:
            desktop = self._desktop_size()
            if desktop is not None:
                dw, dh = desktop
            else:
                dw, dh = S.WIDTH * S.DEFAULT_SCALE, S.HEIGHT * S.DEFAULT_SCALE
            self._windowed_size = compute_initial_window_size(dw, dh)
            self.scale = max(1, min(dw // S.WIDTH, dh // S.HEIGHT) or 1)
        self.fullscreen = False
        self.window = self._make_window()
        self.view_rect = pygame.Rect(0, 0, self.window.get_width(), self.window.get_height())
        self.view_scale = 1.0
        # Full-bleed frame pipeline: the 640x360 ``canvas`` stays the
        # gameplay/input space, while scenes also paint a continuous extended
        # backdrop on a larger logical ``frame`` surface (fw x fh) with the
        # canvas centred at ``frame_origin``.  The whole frame is scaled to
        # the window, so non-16:9 windows show extended artwork instead of
        # black bars or stretched edges.
        self.frame: pygame.Surface | None = None
        self.frame_size = (S.WIDTH, S.HEIGHT)
        self.frame_origin = (0, 0)
        self._frame_ctx = None
        self._canvas_ctx = None
        self._frame_geom = None
        self._grade_cache: dict = {}
        self._vignette_cache: dict = {}
        self._grain_cache: dict = {}
        self._bloom_buffers: dict = {}
        self._sync_view_rect()
        # Explicit 32-bit depth without SRCALPHA: on macOS a plain Surface can
        # pick up an alpha channel whose value stays 0, which turns every blit
        # to the window transparent (a black screen with working sound).
        self.canvas = pygame.Surface((S.WIDTH, S.HEIGHT), 0, 32)
        self.clock = pygame.time.Clock()
        self.audio = Audio()
        self.save_path = save_path
        self.progress = save_mod.load(save_path)
        self.stats = RunStats()
        # Runtime-only summary for the intermission screen; never serialized.
        self.last_watch_summary: dict | None = None
        self.last_boss_cleared = False
        self.current_watch = 1
        self.test_run = False
        self._campaign_profile = None
        self._simulation_accumulator = 0.0
        self._input_focused = True
        self.held: set[int] = set()
        self.running = True
        self.fade = 0.0
        self.fade_dir = 0.0
        self._pending = None
        self.frames = 0
        self.fps_visible = False
        self._cursor_visible = True
        self.vignette = art.build_vignette()
        self.grade = art.build_grade()
        self.scanlines: pygame.Surface | None = None
        self._scan_size = (0, 0)
        self.scanlines_on = False
        # Quality settings exposed from the title menu (P2).
        self.quality = {"bloom": True, "chroma": True, "grain": True}
        self.preferences_path = prefs.path_for_save(self.save_path)
        self.reduced_fx = False
        self.pause_settings: scenes.SettingsPanel | None = None
        prefs.apply(self, prefs.load(self.preferences_path))
        self._grain_big = None
        self._grain_t = 0
        self.scene = scenes.TitleScene(self)
        self.scene.on_enter()

    # ------------------------------------------------------------------
    def _desktop_size(self) -> tuple[int, int] | None:
        """Return the primary desktop size, or None when unavailable."""
        if self.headless:
            return None
        try:
            if pygame.display.get_driver().lower() == "dummy":
                return None
            sizes = pygame.display.get_desktop_sizes()
        except (pygame.error, AttributeError):
            return None
        if not sizes:
            return None
        try:
            dw, dh = int(sizes[0][0]), int(sizes[0][1])
        except (TypeError, ValueError, IndexError):
            return None
        if dw <= 0 or dh <= 0:
            return None
        return dw, dh

    def _maximise_window(self) -> None:
        """Ask SDL to fit the framed window to the desktop work area."""
        try:
            from pygame._sdl2.video import Window

            window = Window.from_display_module()
            if window is not None:
                window.maximize()
        except Exception:
            # Maximising is a nicety; the computed initial size still fills
            # the desktop even if the SDL window API is unavailable.
            pass

    def _make_window(self) -> pygame.Surface:
        # Standard framed window (RESIZABLE keeps native title bar, frame and
        # macOS zoom/fullscreen controls fully functional).  Never FULLSCREEN.
        flags = pygame.RESIZABLE
        try:
            window = pygame.display.set_mode(self._windowed_size, flags)
        except pygame.error:
            window = pygame.display.set_mode(self._windowed_size)
        if not self.headless:
            self._maximise_window()
            surf = pygame.display.get_surface()
            if surf is not None:
                window = surf
                self._windowed_size = window.get_size()
        return window

    def _compute_view(self, w: int, h: int) -> tuple[int, int, int, int, float]:
        scale = min(w / S.WIDTH, h / S.HEIGHT)
        if scale <= 0:
            scale = 1.0
        if self.pixel_perfect and scale >= 1.0:
            # Prefer a crisp whole-number pixel grid, but only while it does
            # not waste most of a non-16:9 screen (e.g. 4:3 or 16:10).
            whole = float(int(scale))
            if whole >= 1.0 and whole / scale >= 0.80:
                scale = whole
        view_w = max(1, round(S.WIDTH * scale))
        view_h = max(1, round(S.HEIGHT * scale))
        ox = (w - view_w) // 2
        oy = (h - view_h) // 2
        return ox, oy, view_w, view_h, scale

    def _frame_geometry(self, w: int, h: int):
        """Logical frame size, safe origin and physical safe rect.

        Returns ``(scale, fw, fh, ox, oy, view_rect)``.  The frame keeps the
        game's pixel scale from :meth:`_compute_view`; extra logical rows and
        columns are added symmetrically around the 640x360 safe area (in even
        steps) so the frame maps cleanly onto the full window.
        """
        _, _, _, _, scale = self._compute_view(w, h)
        if scale <= 0:
            scale = 1.0
        extra_w = max(0.0, w / scale - S.WIDTH) / 2.0
        extra_h = max(0.0, h / scale - S.HEIGHT) / 2.0
        ex = int(math.ceil(extra_w - 1e-6)) if extra_w > 1e-6 else 0
        ey = int(math.ceil(extra_h - 1e-6)) if extra_h > 1e-6 else 0
        fw = S.WIDTH + 2 * ex
        fh = S.HEIGHT + 2 * ey
        ox, oy = ex, ey
        sx = w / fw
        sy = h / fh
        rx = ox * sx
        ry = oy * sy
        rw = S.WIDTH * sx
        rh = S.HEIGHT * sy
        x = int(round(rx))
        y = int(round(ry))
        vw = max(1, int(round(rw)))
        vh = max(1, int(round(rh)))
        vw = min(vw, max(1, w - x))
        vh = min(vh, max(1, h - y))
        rect = pygame.Rect(x, y, vw, vh)
        return scale, fw, fh, ox, oy, rect

    def _sync_view_rect(self) -> None:
        w, h = self.window.get_size()
        scale, fw, fh, ox, oy, rect = self._frame_geometry(w, h)
        self.view_rect = rect
        self.view_scale = scale
        self.frame_size = (fw, fh)
        self.frame_origin = (ox, oy)
        self._frame_geom = (w, h, scale, fw, fh, ox, oy, rect)
        if self.frame is None or self.frame.get_size() != (fw, fh):
            self.frame = pygame.Surface((fw, fh), 0, 32)
            self._canvas_ctx = None

    def window_to_canvas(self, pos) -> tuple[float, float]:
        """Map a window-space point into canvas coordinates.

        Coordinates may fall slightly outside the canvas when the cursor is
        over the extended full-bleed frame margin; callers clamp when they
        need a point inside.
        """
        mx, my = pos[0], pos[1]
        rect = self.view_rect
        vw = max(1, rect.width)
        vh = max(1, rect.height)
        x = (mx - rect.x) * S.WIDTH / vw
        y = (my - rect.y) * S.HEIGHT / vh
        return float(x), float(y)

    def canvas_to_window(self, pos) -> tuple[float, float]:
        """Inverse of :meth:`window_to_canvas`."""
        cx, cy = pos[0], pos[1]
        rect = self.view_rect
        vw = max(1, rect.width)
        vh = max(1, rect.height)
        x = rect.x + cx * vw / S.WIDTH
        y = rect.y + cy * vh / S.HEIGHT
        return float(x), float(y)

    def mouse_canvas(self, clamp: bool = False) -> tuple[float, float] | None:
        """Canvas-space cursor position, or None when unavailable/unfocused."""
        try:
            if not pygame.mouse.get_focused():
                return None
            pos = pygame.mouse.get_pos()
        except pygame.error:
            return None
        if pos is None:
            return None
        x, y = self.window_to_canvas(pos)
        if clamp:
            x = max(0.0, min(float(S.WIDTH), x))
            y = max(0.0, min(float(S.HEIGHT), y))
        return x, y

    def set_cursor_visible(self, visible: bool) -> None:
        """Show/hide the OS cursor safely; headless/dummy drivers ignore it."""
        visible = bool(visible)
        try:
            pygame.mouse.set_visible(visible)
        except (pygame.error, AttributeError):
            pass
        self._cursor_visible = visible

    def _scanlines_for(self, size: tuple[int, int]) -> pygame.Surface:
        if self.scanlines is None or self._scan_size != size:
            self.scanlines = art.build_scanlines(size[0], size[1], 3)
            self._scan_size = size
        return self.scanlines

    # ------------------------------------------------------------------
    def run(self, max_frames: int | None = None) -> None:
        while self.running:
            elapsed = self.clock.tick(S.FPS) / 1000.0
            for event in pygame.event.get():
                self.handle_event(event)
            self._advance_simulation(elapsed)
            self.draw()
            self.present()
            self.frames += 1
            if max_frames is not None and self.frames >= max_frames:
                break
        self.set_cursor_visible(True)
        pygame.quit()

    def _advance_simulation(self, elapsed: float) -> None:
        """Run physics on a fixed grid, even when rendering runs slower."""
        if not self._input_focused:
            return
        step = 1.0 / S.FPS
        self._simulation_accumulator += max(0.0, min(0.25, elapsed))
        while self._simulation_accumulator + 1e-10 >= step:
            self._simulation_accumulator = max(0.0, self._simulation_accumulator - step)
            self.update(step)

    def _focus_lost(self) -> None:
        self._input_focused = False
        self.held.clear()
        self._simulation_accumulator = 0.0
        scene = self.scene
        if getattr(scene, "state", None) in ("play", "title", "boss_warning") and hasattr(scene, "paused"):
            scene.paused = True
            if hasattr(scene, "map_open"):
                scene.map_open = False
            pause = getattr(self.audio, "set_paused", None)
            if callable(pause):
                pause(True)
            self.set_cursor_visible(True)

    def _handle_pause_settings(self, event: pygame.event.Event) -> bool:
        """Route modal input before gameplay's held-key/mouse processing."""
        if not getattr(self.scene, "paused", False):
            self.pause_settings = None
            return False
        if self.pause_settings is not None:
            if self.pause_settings.handle_event(event):
                self.pause_settings = None
                self.held.clear()
            return True
        key_open = event.type == pygame.KEYDOWN and event.key == pygame.K_o
        mouse_open = (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                      and scenes.SettingsPanel.PAUSE_BUTTON.collidepoint(
                          self.window_to_canvas(event.pos)))
        if not (key_open or mouse_open):
            return False
        self.held.clear()
        self.pause_settings = scenes.SettingsPanel(self)
        self.audio.play("ui")
        self.set_cursor_visible(True)
        return True

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.QUIT:
            self.running = False
            return
        if event.type == pygame.WINDOWFOCUSLOST:
            self._focus_lost()
            return
        if event.type == pygame.WINDOWFOCUSGAINED:
            self._input_focused = True
            return
        if event.type == pygame.VIDEORESIZE:
            size = (max(S.WIDTH, event.w), max(S.HEIGHT, event.h))
            self._windowed_size = size
            try:
                self.window = pygame.display.set_mode(size, pygame.RESIZABLE)
            except pygame.error:
                pass
            self._scan_size = (0, 0)
            self._sync_view_rect()
            return
        if not self._input_focused:
            return
        event = normalize_key_event(event)
        if self._handle_pause_settings(event):
            return
        if event.type == pygame.KEYDOWN:
            self.held.add(event.key)
            if event.key == pygame.K_F11:
                # Windowed-only build: no in-game switch to fullscreen or a
                # small window; the native OS window controls own the window.
                return
            if event.key == pygame.K_m:
                muted = self.audio.toggle_mute()
                self.toast = "ЗВУК ВЫКЛЮЧЕН" if muted else "ЗВУК ВКЛЮЧЁН"
                self.toast_t = 1.4
                self.save_preferences()
                return
            if event.key == pygame.K_F3:
                self.fps_visible = not self.fps_visible
                return
            if event.key == pygame.K_F4:
                self.scanlines_on = not self.scanlines_on
                self.toast = "СКАН-ЛИНИИ ВКЛ" if self.scanlines_on else "СКАН-ЛИНИИ ВЫКЛ"
                self.toast_t = 1.2
                self.save_preferences()
                return
            if event.key == pygame.K_F2:
                self.open_level_select()
                return
        elif event.type == pygame.KEYUP:
            self.held.discard(event.key)
            return
        if self.fade_dir <= 0:
            self.scene.handle_event(event)

    def toggle_fullscreen(self) -> None:
        """Legacy no-op: the game no longer leaves its framed window."""
        self.fullscreen = False

    # ------------------------------------------------------------------
    def _audio_tick(self, dt: float) -> None:
        tick = getattr(self.audio, "update", None)
        if callable(tick):
            tick(dt)

    def _audio_scene_change(self) -> None:
        reset = getattr(self.audio, "scene_change", None)
        if callable(reset):
            reset()

    def _sync_reduced_fx(self) -> None:
        fx = getattr(self.scene, "fx", None)
        set_reduced = getattr(fx, "set_reduced_fx", None)
        if callable(set_reduced):
            set_reduced(self.reduced_fx)

    def update(self, dt: float) -> None:
        self._sync_reduced_fx()
        self._audio_tick(dt)
        if self.fade_dir > 0:
            self.fade = min(1.0, self.fade + dt * 5.0)
            if self.fade >= 1.0 and self._pending is not None:
                factory = self._pending
                self._pending = None
                self.scene.on_exit()
                self.set_cursor_visible(True)
                self.scene = factory()
                self._sync_reduced_fx()
                self.scene.on_enter()
                self._canvas_ctx = None
                self.fade_dir = -1.0
            return
        if self.fade_dir < 0:
            self.fade = max(0.0, self.fade - dt * 4.0)
            if self.fade <= 0:
                self.fade_dir = 0
        self.scene.update(dt)
        if hasattr(self, "toast_t"):
            self.toast_t -= dt
            if self.toast_t <= 0:
                del self.toast_t

    def _draw_app_overlays(self, surf: pygame.Surface) -> None:
        if getattr(self.scene, "paused", False):
            if self.pause_settings is not None:
                self.pause_settings.draw(surf)
            else:
                scenes.SettingsPanel.draw_pause_button(surf)
        if self.fps_visible:
            from . import font

            font.draw(surf, f"{int(self.clock.get_fps())} FPS", S.WIDTH - 4, 2, S.STEEL_MID, 1, "right")
        if hasattr(self, "toast_t") and self.toast_t > 0:
            from . import font

            font.draw(surf, self.toast, S.WIDTH // 2, S.HEIGHT - 44, S.AMBER, 1, "center", shadow=S.INK)

    def _render_frame(self, ctx) -> bool:
        """Render a frame-aware scene into ``self.frame`` and its safe canvas.

        Returns ``False`` for legacy scenes that only implement ``draw`` so
        the caller can fall back to scaling the 640x360 canvas.
        """
        self._sync_reduced_fx()
        scene = self.scene
        draw_frame = getattr(scene, "draw_frame", None)
        draw_overlay = getattr(scene, "draw_overlay", None)
        if not (callable(draw_frame) and callable(draw_overlay)):
            return False
        fw, fh, ox, oy = ctx
        draw_frame(self.frame, (ox, oy))
        # Tone/bloom/grain/vignette belong to the world layer only.  The HUD
        # is composited afterwards so pixel fonts and bar edges stay razor
        # sharp instead of receiving an additive glow halo or film grain.
        self._postprocess(self.frame)
        self.canvas.blit(self.frame, (0, 0), (ox, oy, S.WIDTH, S.HEIGHT))
        draw_overlay(self.canvas)
        self._draw_app_overlays(self.canvas)
        self.frame.blit(self.canvas, (ox, oy))
        return True

    def draw(self) -> None:
        self._sync_view_rect()
        ctx = (*self.frame_size, *self.frame_origin)
        self._frame_ctx = None
        if not self._render_frame(ctx):
            self.scene.draw(self.canvas)
            self._draw_app_overlays(self.canvas)
        self._canvas_ctx = ctx
        self._canvas_scene = self.scene

    def present(self) -> None:
        self._sync_view_rect()
        w, h = self.window.get_size()
        fw, fh = self.frame_size
        ox, oy = self.frame_origin
        ctx = (fw, fh, ox, oy)
        frame = self.frame
        scene = self.scene
        draw_frame = getattr(scene, "draw_frame", None)
        draw_overlay = getattr(scene, "draw_overlay", None)
        has_frame = callable(draw_frame) and callable(draw_overlay)
        if has_frame:
            if self._canvas_ctx != ctx or getattr(self, "_canvas_scene", None) is not scene:
                # The canvas was rendered directly (tools/tests) or the window
                # geometry changed: refresh the full frame and safe canvas so
                # both always come from the same continuous image.
                self._render_frame(ctx)
                self._canvas_ctx = ctx
                self._canvas_scene = scene
        else:
            from . import frame as frame_mod

            frame_mod.cover_fill(frame, self.canvas)
            # Legacy scenes draw their world and HUD onto one canvas; the
            # fallback still gets the post-process, while all shipped scenes
            # use the frame/overlay split above.
            self._postprocess(frame)
        self._frame_ctx = None

        if self.fade > 0:
            overlay = pygame.Surface((fw, fh), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, int(255 * self.fade)))
            frame.blit(overlay, (0, 0))

        scaled = pygame.transform.scale(frame, (w, h))
        self.window.blit(scaled, (0, 0))
        if self.scanlines_on:
            self.window.blit(self._scanlines_for((w, h)), (0, 0))
        pygame.display.flip()

    def _graded_surface(self, target_size: tuple[int, int]) -> tuple[pygame.Surface, pygame.Surface]:
        """Return grade and vignette scaled to the postprocess target."""
        if target_size == (S.WIDTH, S.HEIGHT):
            return self.grade, self.vignette
        gsig = tuple(self.grade.get_at((0, 0))[:3])
        vsig = tuple(self.vignette.get_at((0, 0)))
        gkey = (target_size, gsig)
        grade = self._grade_cache.get(gkey)
        if grade is None:
            grade = pygame.transform.scale(self.grade, target_size)
            self._grade_cache = {gkey: grade}
        vkey = (target_size, vsig)
        vignette = self._vignette_cache.get(vkey)
        if vignette is None:
            vignette = pygame.transform.scale(self.vignette, target_size)
            self._vignette_cache = {vkey: vignette}
        return grade, vignette

    def _postprocess(self, target: pygame.Surface | None = None) -> None:
        # Tone first, then bloom: the shadow crush runs before the threshold
        # pass, so the glow is added on top of the darkened frame instead of
        # being clipped by it.  Deep blacks stay black, highlights stay hot.
        target = self.canvas if target is None else target
        grade, vignette = self._graded_surface(target.get_size())
        target.blit(grade, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        punch = int(getattr(self.scene, "punch", 0))
        if punch > 0:
            target.fill((punch, punch, punch), special_flags=pygame.BLEND_RGB_SUB)
        settings = getattr(self, "quality", {})
        if settings.get("bloom", True):
            self._apply_bloom(target)
        if settings.get("chroma", True) and not self.reduced_fx:
            self._apply_chroma(target)
        if settings.get("grain", True):
            self._apply_grain(target)
        target.blit(vignette, (0, 0))

    def _apply_chroma(self, target: pygame.Surface | None = None) -> None:
        """Short RGB-split pulse on heavy impacts (P2 chromatic aberration)."""
        target = self.canvas if target is None else target
        fx = getattr(self.scene, "fx", None)
        amount = float(getattr(fx, "chroma", 0.0)) if fx is not None else 0.0
        if amount <= 0.075:
            return
        dx = 2 if amount > 0.20 else 1
        red = target.copy()
        red.fill((255, 0, 0), special_flags=pygame.BLEND_RGB_MULT)
        green = target.copy()
        green.fill((0, 255, 0), special_flags=pygame.BLEND_RGB_MULT)
        blue = target.copy()
        blue.fill((0, 0, 255), special_flags=pygame.BLEND_RGB_MULT)
        target.fill((0, 0, 0))
        target.blit(red, (dx, 0))
        target.blit(green, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        target.blit(blue, (-dx, 0), special_flags=pygame.BLEND_RGB_ADD)

    def _grain_surface(self, size: tuple[int, int]) -> pygame.Surface:
        key = (int(size[0]), int(size[1]))
        grain = self._grain_cache.get(key)
        if grain is None:
            rng = random.Random(1411)
            tile = pygame.Surface((16, 16))
            tile.fill((0, 0, 0))
            for _ in range(46):
                x, y = rng.randrange(16), rng.randrange(16)
                v = rng.choice((3, 4, 5, 6))
                tile.set_at((x, y), (v, v, v))
            tw, th = key
            grain = pygame.Surface((tw + 16, th + 16))
            grain.fill((0, 0, 0))
            for gy in range(0, th + 16, 16):
                for gx in range(0, tw + 16, 16):
                    grain.blit(tile, (gx, gy))
            self._grain_cache[key] = grain
        self._grain_big = grain
        return grain

    def _apply_grain(self, target: pygame.Surface | None = None) -> None:
        """Very light scrolling film grain (one tiled additive blit)."""
        target = self.canvas if target is None else target
        tw, th = target.get_size()
        grain = self._grain_surface((tw, th))
        self._grain_t = (self._grain_t + 1) % 16
        target.blit(
            grain, (0, 0),
            (self._grain_t, (self._grain_t * 3) % 16, tw, th),
            special_flags=pygame.BLEND_RGB_ADD,
        )

    @staticmethod
    def _down_up(src: pygame.Surface, small: pygame.Surface,
                 dst: pygame.Surface) -> None:
        """Smooth downsample/upsample into pre-allocated bloom buffers."""
        try:
            pygame.transform.smoothscale(src, small.get_size(), small)
            pygame.transform.smoothscale(small, dst.get_size(), dst)
        except TypeError:  # older pygame without dest-surface overload
            small = pygame.transform.smoothscale(src, small.get_size())
            dst.blit(pygame.transform.smoothscale(small, dst.get_size()), (0, 0))

    def _bloom_buffer_set(self, size: tuple[int, int]):
        tw, th = size
        key = (int(tw), int(th))
        buf = self._bloom_buffers.get(key)
        if buf is None:
            # Bounded to a handful of frame sizes (window resizes / tests).
            if len(self._bloom_buffers) > 8:
                self._bloom_buffers.clear()
            buf = {
                "bright": pygame.Surface((tw, th)),
                "small_near": pygame.Surface((max(1, tw // 4), max(1, th // 4))),
                "near": pygame.Surface((tw, th)),
                "small_far": pygame.Surface((max(1, tw // 12), max(1, th // 12))),
                "far": pygame.Surface((tw, th)),
            }
            self._bloom_buffers[key] = buf
        return buf

    def _apply_bloom(self, target: pygame.Surface | None = None) -> None:
        """Tight threshold bloom added over the world layer only.

        Only genuinely hot pixels (energy bolts, engines, explosions, stars)
        pass a high threshold; the blurred source is then added at a modest
        gain so it forms a tight halo instead of washing out sprite edges.
        All scratch surfaces are reused, so there is no per-frame allocation.
        """
        target = self.canvas if target is None else target
        tw, th = target.get_size()
        strength = int(getattr(self.scene, "bloom", 58))
        strength = max(0, min(96, strength))
        if strength <= 0:
            return
        threshold = 152
        buf = self._bloom_buffer_set((tw, th))
        bright = buf["bright"]
        bright.blit(target, (0, 0))
        bright.fill((threshold, threshold, threshold), special_flags=pygame.BLEND_RGB_SUB)
        self._down_up(bright, buf["small_near"], buf["near"])
        self._down_up(bright, buf["small_far"], buf["far"])
        # Subtle gains: a compact core and a very faint wide halo.
        near_gain = max(1, int(strength * 0.52))
        far_gain = max(1, int(strength * 0.30))
        buf["near"].fill((near_gain, near_gain, near_gain), special_flags=pygame.BLEND_RGB_MULT)
        buf["far"].fill((far_gain, far_gain, far_gain), special_flags=pygame.BLEND_RGB_MULT)
        target.blit(buf["near"], (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        target.blit(buf["far"], (0, 0), special_flags=pygame.BLEND_RGB_ADD)

    def capture(self, path: str, scale: int = 3) -> None:
        """Render the current scene to a PNG (clean HUD, world post-process)."""
        self._sync_view_rect()
        ctx = (*self.frame_size, *self.frame_origin)
        self._frame_ctx = None
        if not self._render_frame(ctx):
            self.scene.draw(self.canvas)
            self._draw_app_overlays(self.canvas)
            self._postprocess(self.canvas)
        self._canvas_ctx = ctx
        self._canvas_scene = self.scene
        big = pygame.transform.scale(self.canvas, (S.WIDTH * scale, S.HEIGHT * scale))
        pygame.image.save(big, path)

    # ------------------------------------------------------------------
    def save_preferences(self) -> bool:
        """Persist only explicit settings changes, separately from progress."""
        self._sync_reduced_fx()
        self._canvas_ctx = None
        ok = prefs.save(prefs.capture(self), self.preferences_path)
        if not ok:
            self.toast = "ОШИБКА СОХРАНЕНИЯ НАСТРОЕК"
            self.toast_t = 4.0
        return ok

    def _save(self) -> None:
        if self.test_run:
            return
        if not save_mod.save(self.progress, self.save_path):
            self.toast = "ОШИБКА СОХРАНЕНИЯ"
            self.toast_t = 4.0

    def begin_test_run(self) -> None:
        """Use an isolated copy even across retries, days and chapter endings."""
        if self._campaign_profile is None:
            self._campaign_profile = self.progress
        self.progress = copy.deepcopy(self._campaign_profile)
        self.reset_run()
        self.test_run = True

    def _leave_test_run(self) -> None:
        if self._campaign_profile is not None:
            self.progress = self._campaign_profile
            self._campaign_profile = None
        self.test_run = False

    def _checkpoint(self, stage: str, watch: int, boss_cleared: bool = False, ending_kind: str | None = None) -> None:
        self.progress["run_checkpoint"] = {
            "stage": stage,
            "watch": int(watch),
            "stats": {**self.stats.as_dict(), "watch": int(watch)},
            "boss_cleared": bool(boss_cleared),
        }
        if ending_kind is not None:
            self.progress["run_checkpoint"]["ending_kind"] = ending_kind

    def go(self, factory, fade: bool = True) -> None:
        # Leaving any scene clears per-scene voice/preview/duck/pause state
        # without touching the music bed itself (the next scene decides it).
        self.pause_settings = None
        self._audio_scene_change()
        if fade:
            self._pending = factory
            self.fade_dir = 1.0
        else:
            self.scene.on_exit()
            self.set_cursor_visible(True)
            self.scene = factory()
            self._sync_reduced_fx()
            self.scene.on_enter()
            self._canvas_ctx = None
            self.fade = 0.0
            self.fade_dir = 0.0

    def reset_run(self) -> None:
        self.stats = RunStats()
        self.last_watch_summary = None
        self.last_boss_cleared = False

    def _bank_sparks(self, scene, amount) -> None:
        """Add a finished run's provisional sparks to the wallet exactly once."""
        if getattr(scene, "_sparks_banked", False):
            return
        scene._sparks_banked = True
        if getattr(self, "test_run", False):
            return
        amount = max(0, int(amount or 0))
        if amount:
            self.progress["sparks"] = progression.sparks(self.progress) + amount

    # -- flow ----------------------------------------------------------
    def _go_cutscene(self, key: str, lines, on_done, *, title: str = "",
                     subtitle: str = "", music: str = "space", shot: str = "space") -> None:
        """Start a staged cutscene with its FR-4 backdrop key and seed."""
        family, seed = cutscene_art.scene_backdrop(key)
        self.go(lambda: scenes.CutsceneScene(
            self, lines, on_done, title=title, subtitle=subtitle,
            music=music, shot=shot, backdrop=family, backdrop_seed=seed,
        ))

    def new_game(self) -> None:
        self._leave_test_run()
        self.reset_run()
        self.last_watch_summary = None
        self.current_watch = 1
        self.test_run = False
        # A fresh campaign starts from the first watch again; otherwise the
        # menu's "continue" would jump straight back to the furthest watch.
        self.progress["unlocked"] = 1
        # A fresh campaign plays every station day again.
        self.progress["days_done"] = []
        self.progress["day_choices"] = {}
        # Workshop progress belongs to the campaign being replaced.
        progression.reset_workshop(self.progress)
        self.progress["chapter"] = 1
        self.progress["chapters_completed"] = []
        self.progress["story_flags"] = {}
        self._checkpoint("watch", 1)
        self._save()
        self._go_cutscene(
            "prologue", story.PROLOGUE, lambda: self.start_watch(1),
            title="ПРОЛОГ", subtitle="ЭХО-7", music="space",
            shot=story.INTRO_SHOTS.get(0, "launch"),
        )

    def continue_game(self) -> None:
        self._leave_test_run()
        self.reset_run()
        total = campaign.total_watches()
        start = max(1, min(total, int(self.progress.get("unlocked", 1))))
        cp = save_mod.sanitize_checkpoint(self.progress.get("run_checkpoint"))
        if cp is not None and cp["watch"] <= start:
            for field, value in cp["stats"].items():
                setattr(self.stats, field, value)
            start = cp["watch"]
            self.current_watch = start
            if cp["stage"] == "final_pending":
                self.last_boss_cleared = cp["boss_cleared"]
                self._after_watch(start)
                return
            if cp["stage"] == "ending_pending":
                self.show_ending(cp["ending_kind"])
                return
            if cp["stage"] == "silence_pending":
                self.show_ending("silence")
                return
            if cp["stage"] == "complete":
                self.show_chapter_complete(campaign.CHAPTER_2)
                return
        self.current_watch = start
        # A day belongs to the watch it leads into.  Days whose window is
        # already behind the player are considered done, so an old save never
        # gets sent back to the first station shift.
        done = set(self.progress.get("days_done", []))
        pending = campaign.day_before_watch(start)
        if pending is not None and pending not in done:
            self.start_day(pending, start, briefing=True)
        else:
            self.start_watch(start, intro=True)

    def _watch_definition(self, index: int):
        """Level config for a global watch index (chapter 1 or chapter 2)."""
        chapter = campaign.chapter_for_watch(index)
        if chapter is not None and chapter.id == 2:
            from .chapter2.levels import level_for_watch
            return level_for_watch(index)
        return LEVEL_BY_INDEX.get(int(index))

    def _chapter2_story(self):
        from .chapter2 import story as story2
        return story2

    def _apply_story_flags(self, updates: dict) -> None:
        if not updates:
            return
        flags = self.progress.get("story_flags")
        if not isinstance(flags, dict):
            flags = {}
            self.progress["story_flags"] = flags
        flags.update(updates)

    def start_watch(self, index: int, intro: bool = True) -> None:
        total = campaign.total_watches()
        index = max(1, min(total, int(index)))
        self.current_watch = index
        self.stats.watch = index
        chapter = campaign.chapter_for_watch(index)
        p = self.progress
        p["unlocked"] = max(int(p.get("unlocked", 1)), index)
        p["chapter"] = chapter.id if chapter is not None else 1
        if chapter is not None and chapter.id == 2:
            story2 = self._chapter2_story()
            local = campaign.local_watch_index(index)
            stage = story2.WATCH_FLAGS.get(local, {}).get("sova_stage")
            if stage is not None:
                self._apply_story_flags({"sova_stage": stage})
            lines = story2.intro_for(index)
            title = story2.title_for(index)
            subtitle = story2.tagline_for(index)
            shot = "beacon" if local in (11, 14) else ("swarm" if local in (7, 13) else "space")
        else:
            lines = story.INTROS.get(index)
            title = f"ВАХТА {index} — {story.WATCH_NAMES.get(index, '')}"
            subtitle = story.WATCH_TAGLINES.get(index, "")
            shot = story.INTRO_SHOTS.get(index, "space")
        self._checkpoint("watch", index)
        self._save()
        if intro and lines:
            lines = list(lines)
            if chapter is not None and chapter.id == 1:
                echo = story.choice_echo_line(index, p.get("day_choices", {}))
                if echo is not None:
                    lines.append(echo)
            self._go_cutscene(
                f"intro:{index}", lines, lambda: self._enter_play(index),
                title=title, subtitle=subtitle, music="space", shot=shot,
            )
        else:
            self._enter_play(index)

    def _enter_play(self, index: int) -> None:
        chapter = campaign.chapter_for_watch(index)
        if chapter is not None and chapter.id == 2:
            from .chapter2.battle import Chapter2BattleScene
            level = self._watch_definition(index)
            self.go(lambda: Chapter2BattleScene(self, level))
            return
        self.go(lambda: scenes.PlayScene(self, LEVEL_BY_INDEX[index]))

    def finish_watch(self, scene: "scenes.PlayScene") -> None:
        if getattr(scene, "_watch_banked", False):
            return
        scene._watch_banked = True
        result = scene.snapshot()
        watch = result["watch"]
        self.last_watch_summary = {
            "watch": watch,
            "score": int(result.get("score", 0)),
            "shards": int(result.get("shards", 0)),
            "sparks": max(0, int(result.get("sparks", 0) or 0)),
        }
        self.last_boss_cleared = bool(result.get("boss_cleared", False))
        self.stats.score += result["score"]
        self.stats.shards += result["shards"]
        self.stats.kills += result["kills"]
        self.stats.best_combo = max(self.stats.best_combo, result["best_combo"])
        self.stats.watch = watch

        p = self.progress
        chapter = campaign.chapter_for_watch(watch)
        self._bank_sparks(scene, result.get("sparks", 0))
        final = campaign.is_chapter_final_watch(watch)
        next_watch = watch if final else min(campaign.total_watches(), watch + 1)
        p["unlocked"] = max(int(p.get("unlocked", 1)), next_watch)
        if chapter is not None:
            p["chapter"] = chapter.id
        p["best_score"] = max(p["best_score"], self.stats.score)
        p["best_shards"] = max(p["best_shards"], self.stats.shards)
        p["best_combo"] = max(p["best_combo"], self.stats.best_combo)
        if chapter is not None and chapter.id == 2:
            self._apply_story_flags(self._chapter2_story().flags_for_watch(watch))
        self._checkpoint("final_pending" if final else "watch", next_watch, self.last_boss_cleared)
        self._save()

        definition = self._watch_definition(watch)
        boss_kind = getattr(definition, "boss", None)
        if boss_kind and result.get("boss_cleared"):
            if chapter is not None and chapter.id == 2:
                boss_outro = self._chapter2_story().boss_outro_lines(boss_kind)
                subtitle = "ПРЕДВОДИТЕЛЬ РАНЕН" if boss_kind == "leviathan_final" else "СИГНАЛ ОСЛАБЕЛ"
            else:
                boss_outro = story.BOSS_OUTROS.get(boss_kind)
                subtitle = "ПАМЯТЬ ВОЗВРАЩАЕТСЯ"
            if boss_outro:
                title = f"ВАХТА {watch} — ПОСЛЕ БОЯ"
                shot = "beacon" if boss_kind == "leviathan_final" else "boss_defeat"
                self._go_cutscene(
                    f"boss:{boss_kind}", boss_outro, lambda: self._after_watch(watch),
                    title=title, subtitle=subtitle, music="space", shot=shot,
                )
                return
        self._after_watch(watch)

    def _after_watch(self, watch: int) -> None:
        """Continue the campaign after an optional boss epilogue cutscene."""
        chapter = campaign.chapter_for_watch(watch)
        if chapter is not None and campaign.is_chapter_final_watch(watch):
            if chapter.id == 1:
                if getattr(self, "last_boss_cleared", False):
                    self.show_chapter_complete(chapter)
                else:
                    self.show_ending()
            else:
                self.show_chapter2_finale()
            return
        if chapter is not None and chapter.id == 2:
            outro = self._chapter2_story().outro_for(watch)
            title = self._chapter2_story().title_for(watch) + " — ЗАВЕРШЕНА"
            subtitle = "РАДИО ПОМНИТ"
            shot = "aftermath"
        else:
            outro = story.OUTROS.get(watch)
            title = f"ВАХТА {watch} — ЗАВЕРШЕНА"
            subtitle = "РАДИО ПОМНИТ"
            shot = story.OUTRO_SHOTS.get(watch, "aftermath")
        if outro:
            self._go_cutscene(
                f"outro:{watch}", outro, lambda: self._after_outro(watch),
                title=title, subtitle=subtitle, music="space", shot=shot,
            )
        else:
            self._after_outro(watch)

    def _after_outro(self, watch: int) -> None:
        """After all cutscenes of a watch: intermission, day or next watch."""
        chapter = campaign.chapter_for_watch(watch)
        if chapter is not None and campaign.is_chapter_final_watch(watch):
            if chapter.id == 1:
                self.show_ending()
            else:
                self.show_chapter2_finale()
            return
        if getattr(self, "test_run", False):
            self._continue_between_watches(watch)
            return
        from . import intermission

        self.go(lambda: intermission.IntermissionScene(
            self, watch, on_continue=lambda: self._continue_between_watches(watch),
        ))

    def _continue_between_watches(self, watch: int) -> None:
        """Run the station day that follows a watch, or start the next one."""
        day = campaign.day_after_watch(watch)
        done = set(self.progress.get("days_done", []))
        total = campaign.total_watches()
        if day is not None and day not in done:
            self.start_day(day, min(total, watch + 1))
        else:
            nxt = campaign.next_watch(watch)
            if nxt is not None:
                self.start_watch(nxt)
            else:
                chapter = campaign.chapter_for_watch(watch)
                if chapter is not None and chapter.id == 2:
                    self.show_chapter2_finale()
                else:
                    self.show_ending()

    # -- station days --------------------------------------------------
    def start_day(self, day: int, next_watch: int, briefing: bool = True) -> None:
        valid_days = {d for chapter in campaign.CHAPTERS for _after, d in chapter.days}
        try:
            day = int(day)
        except (TypeError, ValueError):
            day = 1
        if day not in valid_days:
            day = 1
        next_watch = max(1, min(campaign.total_watches(), int(next_watch)))
        self.current_watch = next_watch
        self.stats.watch = next_watch
        self.progress["unlocked"] = max(int(self.progress.get("unlocked", 1)), next_watch)
        self._checkpoint("watch", next_watch)
        self._save()
        self.go(lambda: station.DayShiftScene(self, day, next_watch, briefing=briefing))

    def retry_day(self, day: int, next_watch: int) -> None:
        self.start_day(day, next_watch, briefing=False)

    def complete_day(self, scene: "station.DayShiftScene") -> None:
        """Bank a finished station shift and return to the campaign."""
        day = scene.day
        p = self.progress
        days = set(p.get("days_done", []))
        if getattr(scene, "_day_banked", False):
            return
        first_completion = day not in days or self.test_run
        scene._day_banked = True
        days.add(day)
        p["days_done"] = sorted(days)
        choices = p.setdefault("day_choices", {})
        choices[str(day)] = scene.choice or "none"
        if first_completion:
            self._bank_sparks(scene, getattr(scene, "sparks", 0))
            self.stats.shards += station_story.DAY_REWARD_SHARDS + max(0, int(getattr(scene, "collected_shards", 0)))
            self.stats.score += station_story.DAY_REWARD_SCORE
        if day >= 4:
            from .chapter2 import story as _story2
            day_flags = _story2.DAY_FLAGS.get(day)
        else:
            day_flags = getattr(station_story, "DAY_FLAGS", {}).get(day)
        if day_flags:
            self._apply_story_flags(day_flags)
        day_chapter = campaign.chapter_for_day(day)
        if day_chapter is not None:
            p["chapter"] = max(int(p.get("chapter", 1)), day_chapter.id)
        p["best_score"] = max(p["best_score"], self.stats.score)
        p["best_shards"] = max(p["best_shards"], self.stats.shards)
        self._checkpoint("watch", scene.next_watch)
        self._save()

        if day >= 4:
            from .chapter2 import day_data as _day_data
            day_src = _day_data
        else:
            day_src = station_story
        lines = list(day_src.DAY_OUTROS[day])
        if day <= 3:
            lines.extend(story.MEMORY_FLASHES.get(day, ()))
        extra = day_src.CHOICE_LINES[day].get(scene.choice)
        if extra is not None:
            lines.append(extra)
        title = f"{day_src.DAY_TITLES[day]} — ЗАВЕРШЁН"
        shot = {1: "beacon", 2: "archive", 3: "debris",
                4: "beacon", 5: "archive", 6: "beacon"}.get(day, "aftermath")
        self._go_cutscene(
            f"day:{day}", lines, lambda: self.start_watch(scene.next_watch),
            title=title, subtitle="СВЕТ ВОЗВРАЩАЕТСЯ",
            music="space", shot=shot,
        )

    def _merge_snapshot(self, snapshot: dict) -> None:
        self.stats.score += snapshot.get("score", 0)
        self.stats.shards += snapshot.get("shards", 0)
        self.stats.kills += snapshot.get("kills", 0)
        self.stats.best_combo = max(self.stats.best_combo, snapshot.get("best_combo", 1))
        self.stats.watch = snapshot.get("watch", self.current_watch)

    def game_over(self, reason: str, snapshot: dict) -> None:
        if self.current_watch == campaign.CHAPTER_1.final_watch:
            # Losing the chapter 1 final watch means the beacon goes dark:
            # the third ending.  Chapter 2 failures are retried normally.
            retry_stats = self.stats.as_dict()
            self._merge_snapshot(snapshot)
            p = self.progress
            p["best_score"] = max(p["best_score"], self.stats.score)
            p["best_shards"] = max(p["best_shards"], self.stats.shards)
            p["best_combo"] = max(p["best_combo"], self.stats.best_combo)
            self._checkpoint("silence_pending", self.current_watch)
            self.progress["run_checkpoint"]["retry_stats"] = retry_stats
            self._save()
            self.show_ending("silence")
            return
        display = {
            "watch": snapshot.get("watch", self.current_watch),
            "score": self.stats.score + snapshot.get("score", 0),
            "kills": self.stats.kills + snapshot.get("kills", 0),
            "shards": self.stats.shards + snapshot.get("shards", 0),
            "best_combo": max(self.stats.best_combo, snapshot.get("best_combo", 1)),
            "sparks": snapshot.get("sparks", 0),
            "reason": reason,
        }
        p = self.progress
        p["best_score"] = max(p["best_score"], display["score"])
        p["best_shards"] = max(p["best_shards"], display["shards"])
        p["best_combo"] = max(p["best_combo"], display["best_combo"])
        self._save()
        self.go(lambda: scenes.GameOverScene(self, reason, display))

    def retry_watch(self) -> None:
        self.start_watch(self.current_watch, intro=False)

    def show_ending(self, kind: str | None = None) -> None:
        if kind is None:
            kind = "true" if self.stats.shards >= S.TRUE_ENDING_SHARDS else "duty"
        info = story.ENDING_INFO[kind]
        endings = set(self.progress.get("endings", []))
        endings.add(kind)
        self.progress["endings"] = sorted(endings)
        self.progress["best_score"] = max(self.progress["best_score"], self.stats.score)
        if kind in ("true", "duty"):
            completed = set(self.progress.get("chapters_completed", []))
            completed.add(1)
            self.progress["chapters_completed"] = sorted(completed)
            if len(campaign.CHAPTERS) > 1:
                self.progress["chapter"] = max(int(self.progress.get("chapter", 1)), 2)
                self.progress["unlocked"] = max(int(self.progress.get("unlocked", 1)), 13)
                self._apply_story_flags({"chapter1_complete": True})
                self._checkpoint("ending_pending", campaign.CHAPTER_1.final_watch, ending_kind=kind)
        elif kind == "silence":
            # Preserve the defeat scene until acknowledged, then retry with
            # pre-failure stats (the failed attempt must not award shards).
            cp = self.progress.get("run_checkpoint")
            if not isinstance(cp, dict) or cp.get("stage") != "silence_pending":
                self._checkpoint("silence_pending", campaign.CHAPTER_1.final_watch)
                self.progress["run_checkpoint"]["retry_stats"] = self.stats.as_dict()
        self._save()
        title = f"КОНЦОВКА — {info['title']}"
        self._go_cutscene(
            f"ending:{kind}", info["lines"], lambda: self._show_epilogue(kind),
            title=title, subtitle=info["subtitle"], music=f"ending_{kind}",
            shot=info.get("shot", "space"),
        )

    def show_chapter_complete(self, chapter, on_done=None) -> None:
        """Milestone screen after the chapter's final boss is defeated."""
        if on_done is None:
            is_first = getattr(chapter, "id", 1) == 1
            on_done = (lambda: self.show_ending()) if is_first else self._after_chapter2_complete
        self.go(lambda: scenes.ChapterCompleteScene(self, chapter, on_done=on_done))

    def show_chapter2_finale(self) -> None:
        """Post-battle finale of chapter 2: ten mandatory beats, then chapter 3."""
        from .chapter2.finale import FinaleScene
        if self.progress.get("chapters_completed") and 2 in self.progress["chapters_completed"]:
            # Replaying the final watch still shows the finale; progression is
            # idempotent and already recorded.
            pass
        self.go(lambda: FinaleScene(self, on_done=self._complete_chapter2))

    def _complete_chapter2(self) -> None:
        p = self.progress
        completed = set(p.get("chapters_completed", []))
        completed.add(2)
        p["chapters_completed"] = sorted(completed)
        p["chapter"] = 2
        p["unlocked"] = max(int(p.get("unlocked", 1)), campaign.CHAPTER_2.final_watch)
        self._apply_story_flags({
            "chapter2_complete": True,
            "leviathan_wounded": True,
            "leviathan_alive": True,
            "treasure_secret": True,
            "sova_stage": 6,
            "chapter3_setup": True,
        })
        self._checkpoint("complete", campaign.CHAPTER_2.final_watch)
        self._save()
        self.show_chapter_complete(campaign.CHAPTER_2)

    def _after_chapter2_complete(self) -> None:
        self.show_credits()

    def _show_epilogue(self, kind: str) -> None:
        snapshot = self.stats.as_dict()
        echo = story.epilogue_echo(self.progress.get("day_choices", {}))
        self.go(lambda: scenes.EpilogueScene(self, kind, snapshot, echo))

    def show_credits(self) -> None:
        cp = self.progress.get("run_checkpoint")
        snapshot = self.stats.as_dict()
        if isinstance(cp, dict) and cp.get("stage") == "ending_pending":
            self._checkpoint("watch", 13)
            self._save()
        elif isinstance(cp, dict) and cp.get("stage") == "silence_pending":
            retry = cp.get("retry_stats", snapshot)
            watch = campaign.CHAPTER_1.final_watch
            self._checkpoint("watch", watch)
            self.progress["run_checkpoint"]["stats"] = {**retry, "watch": watch}
            self._save()
        self.go(lambda: scenes.CreditsScene(self, snapshot))

    def quit_to_menu(self) -> None:
        self.reset_run()
        self.last_watch_summary = None
        was_test = self.test_run
        self._leave_test_run()
        if not was_test:
            self.progress = save_mod.load(self.save_path)
        self.go(lambda: scenes.TitleScene(self), fade=False)

    # TEMPORARY: test-only F2 level selector, see game/level_select.py.
    def open_level_select(self) -> None:
        from . import level_select

        self.audio.play("ui")
        self.go(lambda: level_select.LevelSelectScene(self), fade=False)

    # ------------------------------------------------------------------
    def screenshot(self, path: str, scale: int = 3) -> None:
        self.capture(path, scale)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="ECHO-7: The Last Light")
    parser.add_argument("--headless", action="store_true", help="hidden/dummy run for CI")
    parser.add_argument("--frames", type=int, default=None, help="quit after N frames (CI)")
    parser.add_argument("--skip-menu", action="store_true", help="jump straight into watch 1")
    args = parser.parse_args(argv)

    save_path = None
    if args.headless:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        # Headless runs are for CI and smoke tests: keep them away from the
        # player's real save file unless a data directory was chosen explicitly.
        if not os.environ.get("ECHO7_DATA_DIR"):
            import tempfile

            save_path = os.path.join(tempfile.mkdtemp(prefix="echo7-headless-"), S.SAVE_FILE)

    app = App(
        scale=None,
        headless=args.headless,
        save_path=save_path,
        pixel_perfect=True,
    )
    if args.skip_menu:
        from . import scenes

        app.go(lambda: scenes.PlayScene(app, LEVEL_BY_INDEX[1]), fade=False)
    app.run(max_frames=args.frames)
