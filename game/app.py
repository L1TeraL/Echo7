"""Application shell: window, scaling, input, scene flow and progress."""
from __future__ import annotations

import argparse
import os
import random

import pygame

from . import art
from . import campaign
from . import cutscene_art
from . import progression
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
            if whole >= 1.0 and whole / scale >= 0.85:
                scale = whole
        view_w = max(1, round(S.WIDTH * scale))
        view_h = max(1, round(S.HEIGHT * scale))
        ox = (w - view_w) // 2
        oy = (h - view_h) // 2
        return ox, oy, view_w, view_h, scale

    def _sync_view_rect(self) -> None:
        w, h = self.window.get_size()
        ox, oy, view_w, view_h, scale = self._compute_view(w, h)
        self.view_rect = pygame.Rect(ox, oy, view_w, view_h)
        self.view_scale = scale

    def window_to_canvas(self, pos) -> tuple[float, float]:
        """Map a window-space point into canvas coordinates.

        Coordinates may fall slightly outside the canvas when the cursor is
        over the edge-fill strip; callers clamp when they need a point inside.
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
            dt = min(1 / 30, self.clock.tick(S.FPS) / 1000.0)
            for event in pygame.event.get():
                self.handle_event(event)
            self.update(dt)
            self.draw()
            self.present()
            self.frames += 1
            if max_frames is not None and self.frames >= max_frames:
                break
        self.set_cursor_visible(True)
        pygame.quit()

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.QUIT:
            self.running = False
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
        event = normalize_key_event(event)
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
                return
            if event.key == pygame.K_F3:
                self.fps_visible = not self.fps_visible
                return
            if event.key == pygame.K_F4:
                self.scanlines_on = not self.scanlines_on
                self.toast = "СКАН-ЛИНИИ ВКЛ" if self.scanlines_on else "СКАН-ЛИНИИ ВЫКЛ"
                self.toast_t = 1.2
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
    def update(self, dt: float) -> None:
        if self.fade_dir > 0:
            self.fade = min(1.0, self.fade + dt * 5.0)
            if self.fade >= 1.0 and self._pending is not None:
                factory = self._pending
                self._pending = None
                self.scene.on_exit()
                self.set_cursor_visible(True)
                self.scene = factory()
                self.scene.on_enter()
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

    def draw(self) -> None:
        self.scene.draw(self.canvas)
        if self.fps_visible:
            from . import font

            font.draw(self.canvas, f"{int(self.clock.get_fps())} FPS", S.WIDTH - 4, 2, S.STEEL_MID, 1, "right")
        if hasattr(self, "toast_t") and self.toast_t > 0:
            from . import font

            font.draw(self.canvas, self.toast, S.WIDTH // 2, S.HEIGHT - 44, S.AMBER, 1, "center", shadow=S.INK)
        if self.fade > 0:
            overlay = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, int(255 * self.fade)))
            self.canvas.blit(overlay, (0, 0))

    def present(self) -> None:
        self._postprocess()
        w, h = self.window.get_size()
        ox, oy, view_w, view_h, scale = self._compute_view(w, h)
        self.view_rect = pygame.Rect(ox, oy, view_w, view_h)
        self.view_scale = scale
        scaled = pygame.transform.scale(self.canvas, (view_w, view_h))
        if ox <= 0 and oy <= 0 and view_w == w and view_h == h:
            self.window.blit(scaled, (0, 0))
        else:
            # No unused black bars: continue the outermost scene pixels into
            # any remaining strip so the picture always fills the window while
            # the crisp 16:9 view keeps its native proportions and mapping.
            self.window.fill((0, 0, 0))
            self.window.blit(scaled, (ox, oy))
            if oy > 0:
                top = scaled.subsurface((0, 0, view_w, 1))
                self.window.blit(pygame.transform.scale(top, (view_w, oy)), (0, 0))
                bot = scaled.subsurface((0, view_h - 1, view_w, 1))
                self.window.blit(
                    pygame.transform.scale(bot, (view_w, max(1, h - oy - view_h))),
                    (0, oy + view_h),
                )
            if ox > 0:
                left = scaled.subsurface((0, 0, 1, view_h))
                right = scaled.subsurface((view_w - 1, 0, 1, view_h))
                self.window.blit(pygame.transform.scale(left, (ox, h)), (0, 0))
                self.window.blit(
                    pygame.transform.scale(right, (max(1, w - ox - view_w), h)),
                    (ox + view_w, 0),
                )
        if self.scanlines_on:
            self.window.blit(self._scanlines_for((view_w, view_h)), (ox, oy))
        pygame.display.flip()

    def _postprocess(self) -> None:
        # Tone first, then bloom: the shadow crush runs before the threshold
        # pass, so the glow is added on top of the darkened frame instead of
        # being clipped by it.  Deep blacks stay black, highlights stay hot.
        settings = getattr(self, "quality", {})
        self.canvas.blit(self.grade, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        punch = int(getattr(self.scene, "punch", 0))
        if punch > 0:
            self.canvas.fill((punch, punch, punch), special_flags=pygame.BLEND_RGB_SUB)
        if settings.get("bloom", True):
            self._apply_bloom()
        if settings.get("chroma", True):
            self._apply_chroma()
        if settings.get("grain", True):
            self._apply_grain()
        self.canvas.blit(self.vignette, (0, 0))

    def _apply_chroma(self) -> None:
        """Short RGB-split pulse on heavy impacts (P2 chromatic aberration)."""
        fx = getattr(self.scene, "fx", None)
        amount = float(getattr(fx, "chroma", 0.0)) if fx is not None else 0.0
        if amount <= 0.02:
            return
        dx = 2 if amount > 0.14 else 1
        canvas = self.canvas
        red = canvas.copy()
        red.fill((255, 0, 0), special_flags=pygame.BLEND_RGB_MULT)
        green = canvas.copy()
        green.fill((0, 255, 0), special_flags=pygame.BLEND_RGB_MULT)
        blue = canvas.copy()
        blue.fill((0, 0, 255), special_flags=pygame.BLEND_RGB_MULT)
        canvas.fill((0, 0, 0))
        canvas.blit(red, (dx, 0))
        canvas.blit(green, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        canvas.blit(blue, (-dx, 0), special_flags=pygame.BLEND_RGB_ADD)

    def _apply_grain(self) -> None:
        """Very light scrolling film grain (one tiled additive blit)."""
        if self._grain_big is None:
            rng = random.Random(1411)
            tile = pygame.Surface((16, 16))
            tile.fill((0, 0, 0))
            for _ in range(46):
                x, y = rng.randrange(16), rng.randrange(16)
                v = rng.choice((3, 4, 5, 6))
                tile.set_at((x, y), (v, v, v))
            self._grain_big = pygame.Surface((S.WIDTH + 16, S.HEIGHT + 16))
            self._grain_big.fill((0, 0, 0))
            for gy in range(0, S.HEIGHT + 16, 16):
                for gx in range(0, S.WIDTH + 16, 16):
                    self._grain_big.blit(tile, (gx, gy))
        self._grain_t = (self._grain_t + 1) % 16
        self.canvas.blit(
            self._grain_big, (0, 0),
            (self._grain_t, (self._grain_t * 3) % 16, S.WIDTH, S.HEIGHT),
            special_flags=pygame.BLEND_RGB_ADD,
        )

    def _apply_bloom(self) -> None:
        """Threshold bloom: only pixels brighter than the cutoff glow.

        The old version blurred the whole frame, which lifted the blacks and
        flattened the contrast.  Subtracting a threshold first keeps deep space
        black while muzzle flashes, engines, stars and HUD accents still bloom.
        Two radii give a tight core plus a soft halo.
        """
        strength = int(getattr(self.scene, "bloom", 58))
        strength = max(0, min(110, strength))
        if strength <= 0:
            return
        threshold = 118
        bright = self.canvas.copy()
        bright.fill((threshold, threshold, threshold), special_flags=pygame.BLEND_RGB_SUB)
        small = pygame.transform.smoothscale(
            bright, (max(1, S.WIDTH // 3), max(1, S.HEIGHT // 3))
        )
        near = pygame.transform.smoothscale(small, (S.WIDTH, S.HEIGHT))
        tiny = pygame.transform.smoothscale(
            bright, (max(1, S.WIDTH // 12), max(1, S.HEIGHT // 12))
        )
        far = pygame.transform.smoothscale(tiny, (S.WIDTH, S.HEIGHT))
        near.fill((int(strength * 0.95),) * 3, special_flags=pygame.BLEND_RGB_MULT)
        far.fill((int(strength * 0.75),) * 3, special_flags=pygame.BLEND_RGB_MULT)
        self.canvas.blit(near, (0, 0), special_flags=pygame.BLEND_ADD)
        self.canvas.blit(far, (0, 0), special_flags=pygame.BLEND_ADD)

    def capture(self, path: str, scale: int = 3) -> None:
        """Render the current scene to a PNG (used by the screenshot tool)."""
        self.scene.draw(self.canvas)
        self._postprocess()
        big = pygame.transform.scale(self.canvas, (S.WIDTH * scale, S.HEIGHT * scale))
        pygame.image.save(big, path)

    # ------------------------------------------------------------------
    def _save(self) -> None:
        save_mod.save(self.progress, self.save_path)

    def go(self, factory, fade: bool = True) -> None:
        if fade:
            self._pending = factory
            self.fade_dir = 1.0
        else:
            self.scene.on_exit()
            self.set_cursor_visible(True)
            self.scene = factory()
            self.scene.on_enter()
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
        self._save()
        self._go_cutscene(
            "prologue", story.PROLOGUE, lambda: self.start_watch(1),
            title="ПРОЛОГ", subtitle="ЭХО-7", music="space",
            shot=story.INTRO_SHOTS.get(0, "launch"),
        )

    def continue_game(self) -> None:
        self.reset_run()
        self.test_run = False
        start = max(1, min(S.WATCH_COUNT, self.progress["unlocked"]))
        self.current_watch = start
        # A day belongs to the watch it leads into.  Days whose window is
        # already behind the player are considered done, so an old save never
        # gets sent back to the first station shift.
        done = set(self.progress.get("days_done", []))
        pending = station_story.DAY_BEFORE_WATCH.get(start)
        if pending is not None and pending not in done:
            self.start_day(pending, start, briefing=True)
        else:
            self.start_watch(start, intro=True)

    def start_watch(self, index: int, intro: bool = True) -> None:
        index = max(1, min(S.WATCH_COUNT, index))
        self.test_run = False
        self.current_watch = index
        self.stats.watch = index
        lines = story.INTROS.get(index)
        self.progress["unlocked"] = max(self.progress["unlocked"], index)
        self._save()
        if intro and lines:
            lines = list(lines)
            echo = story.choice_echo_line(index, self.progress.get("day_choices", {}))
            if echo is not None:
                lines.append(echo)
            title = f"ВАХТА {index} — {story.WATCH_NAMES.get(index, '')}"
            self._go_cutscene(
                f"intro:{index}", lines, lambda: self._enter_play(index),
                title=title, subtitle=story.WATCH_TAGLINES.get(index, ""),
                music="space", shot=story.INTRO_SHOTS.get(index, "space"),
            )
        else:
            self._enter_play(index)

    def _enter_play(self, index: int) -> None:
        self.go(lambda: scenes.PlayScene(self, LEVEL_BY_INDEX[index]))

    def finish_watch(self, scene: "scenes.PlayScene") -> None:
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
        self._bank_sparks(scene, result.get("sparks", 0))
        p["unlocked"] = max(p["unlocked"], min(S.WATCH_COUNT, watch + 1))
        p["best_score"] = max(p["best_score"], self.stats.score)
        p["best_shards"] = max(p["best_shards"], self.stats.shards)
        p["best_combo"] = max(p["best_combo"], self.stats.best_combo)
        self._save()

        boss_kind = LEVEL_BY_INDEX[watch].boss
        if boss_kind and result.get("boss_cleared"):
            boss_outro = story.BOSS_OUTROS.get(boss_kind)
            if boss_outro:
                title = f"ВАХТА {watch} — ПОСЛЕ БОЯ"
                self._go_cutscene(
                    f"boss:{boss_kind}", boss_outro, lambda: self._after_watch(watch),
                    title=title, subtitle="ПАМЯТЬ ВОЗВРАЩАЕТСЯ",
                    music="space", shot="boss_defeat",
                )
                return
        self._after_watch(watch)

    def _after_watch(self, watch: int) -> None:
        """Continue the campaign after an optional boss epilogue cutscene."""
        if watch >= S.WATCH_COUNT:
            chapter = campaign.chapter_for_watch(watch)
            if (
                chapter is not None
                and campaign.is_chapter_final_watch(watch)
                and getattr(self, "last_boss_cleared", False)
            ):
                self.show_chapter_complete(chapter)
                return
            self.show_ending()
            return
        outro = story.OUTROS.get(watch)
        if outro:
            title = f"ВАХТА {watch} — ЗАВЕРШЕНА"
            self._go_cutscene(
                f"outro:{watch}", outro, lambda: self._after_outro(watch),
                title=title, subtitle="РАДИО ПОМНИТ",
                music="space", shot=story.OUTRO_SHOTS.get(watch, "aftermath"),
            )
        else:
            self._after_outro(watch)

    def _after_outro(self, watch: int) -> None:
        """After all cutscenes of a watch: intermission, day or next watch."""
        if watch >= S.WATCH_COUNT:
            self.show_ending()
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
        day = station_story.DAY_AFTER_WATCH.get(watch)
        done = set(self.progress.get("days_done", []))
        if day is not None and day not in done:
            self.start_day(day, min(S.WATCH_COUNT, watch + 1))
        else:
            self.start_watch(watch + 1)

    # -- station days --------------------------------------------------
    def start_day(self, day: int, next_watch: int, briefing: bool = True) -> None:
        day = max(1, min(3, day))
        next_watch = max(1, min(S.WATCH_COUNT, next_watch))
        self.test_run = False
        self.current_watch = next_watch
        self.stats.watch = next_watch
        self.go(lambda: station.DayShiftScene(self, day, next_watch, briefing=briefing))

    def retry_day(self, day: int, next_watch: int) -> None:
        self.start_day(day, next_watch, briefing=False)

    def complete_day(self, scene: "station.DayShiftScene") -> None:
        """Bank a finished station shift and return to the campaign."""
        day = scene.day
        p = self.progress
        days = set(p.get("days_done", []))
        days.add(day)
        p["days_done"] = sorted(days)
        choices = p.setdefault("day_choices", {})
        choices[str(day)] = scene.choice or "none"
        self._bank_sparks(scene, getattr(scene, "sparks", 0))

        self.stats.shards += station_story.DAY_REWARD_SHARDS
        self.stats.score += station_story.DAY_REWARD_SCORE
        p["best_score"] = max(p["best_score"], self.stats.score)
        p["best_shards"] = max(p["best_shards"], self.stats.shards)
        self._save()

        lines = list(station_story.DAY_OUTROS[day])
        lines.extend(story.MEMORY_FLASHES.get(day, ()))
        extra = station_story.CHOICE_LINES[day].get(scene.choice)
        if extra is not None:
            lines.append(extra)
        title = f"{station_story.DAY_TITLES[day]} — ЗАВЕРШЁН"
        shot = {1: "beacon", 2: "archive", 3: "debris"}.get(day, "aftermath")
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
        if self.current_watch >= S.WATCH_COUNT:
            # Losing the final watch means the beacon goes dark: the third ending.
            self._merge_snapshot(snapshot)
            p = self.progress
            p["best_score"] = max(p["best_score"], self.stats.score)
            p["best_shards"] = max(p["best_shards"], self.stats.shards)
            p["best_combo"] = max(p["best_combo"], self.stats.best_combo)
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
        self._save()
        title = f"КОНЦОВКА — {info['title']}"
        self._go_cutscene(
            f"ending:{kind}", info["lines"], lambda: self._show_epilogue(kind),
            title=title, subtitle=info["subtitle"], music="ending",
            shot=info.get("shot", "space"),
        )

    def show_chapter_complete(self, chapter) -> None:
        """Milestone screen after the chapter's final boss is defeated."""
        self.go(lambda: scenes.ChapterCompleteScene(
            self, chapter, on_done=lambda: self.show_ending(),
        ))

    def _show_epilogue(self, kind: str) -> None:
        snapshot = self.stats.as_dict()
        echo = story.epilogue_echo(self.progress.get("day_choices", {}))
        self.go(lambda: scenes.EpilogueScene(self, kind, snapshot, echo))

    def show_credits(self) -> None:
        snapshot = self.stats.as_dict()
        self.go(lambda: scenes.CreditsScene(self, snapshot))

    def quit_to_menu(self) -> None:
        self.reset_run()
        self.last_watch_summary = None
        self.test_run = False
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
