"""Staged chapter 2 finale: every mandatory beat is visible on 640x360."""
from __future__ import annotations

import math
import random

import pygame

from .. import art
from .. import font
from .. import settings as S
from ..fx import Starfield
from ..scenes import Scene, draw_dialogue_box, letterbox, panel
from .story import FINAL_LINES, LEVIATHAN


class FinaleScene(Scene):
    """Post-battle finale of chapter 2, leading into chapter 3."""

    def __init__(self, app, lines=None, on_done=None):
        super().__init__(app)
        self.lines = list(FINAL_LINES if lines is None else lines)
        self.on_done = on_done
        self.index = 0
        self.revealed = 0.0
        self.line_t = 0.0
        self.done = False
        self.sky = art.build_sky(S.NEBULA_A, seed=707, watch=False)
        self.stars = Starfield(seed=707, density=1.25)
        self.stars.comets = []
        self.beam = art.build_beam()
        self.colony = art.build_colony()
        self._cued = -1
        self.beats_seen: list[str] = []

    # -- lifecycle -----------------------------------------------------
    @property
    def line(self):
        return self.lines[min(self.index, len(self.lines) - 1)]

    @property
    def stage(self) -> str:
        return self.line.shot or "chapter3"

    def on_enter(self) -> None:
        self.app.audio.music("ending_true")
        self.app.audio.ambience("colony")
        self.app.audio.set_duck("scene", True)
        self._cue_current()

    def on_exit(self) -> None:
        self.app.audio.set_duck("scene", False)
        stop = getattr(self.app.audio, "stop_voice", None)
        if callable(stop):
            stop()

    def _cue_current(self) -> None:
        if self.index == self._cued:
            return
        self._cued = self.index
        beat = self.stage
        if beat not in self.beats_seen:
            self.beats_seen.append(beat)
        cue = getattr(self.app.audio, "cue_dialogue_line", None)
        if callable(cue):
            cue(self.line.text, self.line.portrait)

    def handle_event(self, event) -> None:
        if event.type != pygame.KEYDOWN or self.done:
            return
        if event.key == pygame.K_ESCAPE:
            self.finish()
            return
        if event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_z, pygame.K_e):
            if self.revealed < len(self.line.text):
                self.revealed = float(len(self.line.text))
                self.app.audio.play("ui")
            else:
                self.advance()

    def advance(self) -> None:
        if self.done:
            return
        if self.index + 1 >= len(self.lines):
            self.finish()
            return
        self.index += 1
        self.revealed = 0.0
        self.line_t = 0.0
        self.app.audio.play("ui")
        self._cue_current()

    def finish(self) -> None:
        if self.done:
            return
        self.done = True
        cb = self.on_done
        self.on_done = None
        if cb is not None:
            cb()

    def update(self, dt: float) -> None:
        super().update(dt)
        self.line_t += dt
        self.revealed = min(len(self.line.text), self.revealed + dt * 42.0)
        self.stars.update(dt, 0.30)
        if not self.done and self.revealed >= len(self.line.text) and self.line_t > 8.5:
            self.advance()

    # -- drawing -------------------------------------------------------
    def _draw_leviathan(self, surf, x, y, scale=1.0, wounded=True, retreat=0.0, color=None):
        """A readable serpentine silhouette built from overlapping circles."""
        base_col = color or S.NEBULA_A
        pts = []
        for i in range(14):
            px = x - i * 22 * scale + math.sin(self.t * 1.3 + i * 0.55) * 15 * scale
            py = y - i * 5 * scale + math.cos(self.t * 0.9 + i * 0.5) * 13 * scale - retreat * i * 4
            pts.append((px, py))
        for i, (px, py) in enumerate(reversed(pts)):
            r = int((28 - i * 1.3) * scale)
            if r <= 2:
                continue
            pygame.draw.circle(surf, S.DEEP, (int(px), int(py)), r + 2)
            pygame.draw.circle(surf, base_col, (int(px), int(py)), r)
            pygame.draw.circle(surf, S.HUD_MAGENTA, (int(px), int(py)), r, 1)
        hx, hy = int(x), int(y)
        art.blit_glow(surf, hx, hy, int(58 * scale), S.HUD_MAGENTA, 46)
        pygame.draw.circle(surf, S.MAGENTA_DIM, (hx, hy), int(30 * scale))
        pygame.draw.circle(surf, S.AMBER_HOT, (hx - 9, hy - 4), 2)
        pygame.draw.circle(surf, S.AMBER_HOT, (hx + 9, hy - 4), 2)
        # Crown spikes.
        for a in (-0.8, -0.3, 0.3, 0.8):
            p0 = (hx + math.sin(a) * 18 * scale, hy - 18 * scale)
            p1 = (hx + math.sin(a) * 30 * scale, hy - 48 * scale)
            pygame.draw.line(surf, S.AMBER_DIM, p0, p1, 2)
        if wounded:
            pulse = 0.5 + 0.5 * math.sin(self.t * 7.0)
            art.blit_glow(surf, hx + int(18 * scale), hy + int(12 * scale),
                          int(26 * scale), S.RED, int(70 + 45 * pulse))
            pygame.draw.circle(surf, S.RED, (hx + int(18 * scale), hy + int(12 * scale)),
                               max(3, int(7 * scale)))
            pygame.draw.line(surf, S.WHITE, (hx + int(4 * scale), hy + int(6 * scale)),
                             (hx + int(30 * scale), hy + int(16 * scale)), 2)

    def _draw_radar(self, surf, overload=True):
        cx, cy = 150, 120
        pygame.draw.circle(surf, S.INK, (cx, cy), 76)
        pygame.draw.circle(surf, S.CYAN_DIM, (cx, cy), 76, 1)
        for rr in (24, 48, 72):
            pygame.draw.circle(surf, S.CYAN_DARK, (cx, cy), rr, 1)
        pygame.draw.line(surf, S.CYAN_DARK, (cx - 74, cy), (cx + 74, cy), 1)
        pygame.draw.line(surf, S.CYAN_DARK, (cx, cy - 74), (cx, cy + 74), 1)
        a = self.t * 3.2
        ex, ey = cx + math.cos(a) * 74, cy + math.sin(a) * 74
        pygame.draw.line(surf, S.CYAN, (cx, cy), (int(ex), int(ey)), 2)
        rng = random.Random(2026)
        blips = 160 if overload else 30
        for i in range(blips):
            ang = rng.uniform(0, math.tau)
            rad = rng.uniform(6, 72)
            bx = int(cx + math.cos(ang) * rad)
            by = int(cy + math.sin(ang) * rad)
            col = S.RED if i % 3 == 0 else (S.AMBER if i % 3 == 1 else S.MAGENTA)
            if (i + int(self.t * 12)) % 5 == 0:
                surf.fill(S.WHITE, (bx, by, 2, 2))
            else:
                surf.fill(col, (bx, by, 2, 2))
        if overload:
            for i in range(4):
                r = 78 + i * 5 + int(3 * math.sin(self.t * 9 + i))
                pygame.draw.circle(surf, S.RED if i % 2 == 0 else S.AMBER, (cx, cy), r, 1)
            font.draw(surf, "РАДАР: ПЕРЕГРУЗКА", cx, cy + 88, S.HUD_RED, 1, "center", shadow=S.INK)
            font.draw(surf, "СИГНАЛОВ: > 9999", cx, cy + 100, S.AMBER, 1, "center", shadow=S.INK)

    def _draw_stage(self, surf, stage: str) -> None:
        # Space backdrop + distant colony/beacon at the bottom.
        surf.blit(self.sky, (0, 0))
        self.stars.draw(surf, self.t)
        # Huge silhouettes stay behind the beacon for the relevant beats.
        if stage in ("silhouettes", "radar", "chapter3", "treasure", "voice"):
            for i, (sx, sy, sc) in enumerate(((520, 128, 2.4), (438, 72, 1.7),
                                               (590, 206, 1.9), (360, 168, 1.4))):
                alpha = 90 if stage in ("silhouettes", "radar") else 54
                self._draw_leviathan(surf, sx, sy, scale=sc, wounded=False,
                                     retreat=self.t * 0.6 + i * 0.3, color=S.NEBULA_A)
                veil = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
                veil.fill((*S.VOID, 255 - alpha))
                surf.blit(veil, (0, 0))
        # Beacon glow / colony silhouette.
        pulse = 0.6 + 0.4 * math.sin(self.t * 2.4)
        beacon_boost = stage in ("beacon_activity", "voice", "treasure")
        beam = self.beam
        beam.set_alpha(int((150 if beacon_boost else 70) * pulse))
        surf.blit(beam, (S.WIDTH // 2 - beam.get_width() // 2, 0))
        art.blit_glow(surf, S.WIDTH // 2, S.GROUND_Y - 14,
                      int(58 + (32 if beacon_boost else 0) * pulse), S.AMBER,
                      int(90 + 70 * pulse))
        surf.blit(self.colony, (0, S.HEIGHT - self.colony.get_height()))

        if stage in ("wounded", "alive", "retreat", "beacon_gaze"):
            retreat = 0.15 * self.index
            self._draw_leviathan(surf, 470, 112, scale=1.35, wounded=True, retreat=retreat)
            if stage == "beacon_gaze":
                # A line of sight from the leader to the beacon.
                pygame.draw.line(surf, S.AMBER_DIM, (438, 122), (S.WIDTH // 2, 214), 1)
            if stage == "alive":
                font.draw(surf, "ОН ЖИВ", S.WIDTH // 2, 32, S.HUD_MAGENTA, 2, "center", shadow=S.INK)
        elif stage == "beacon_activity":
            cx, cy = S.WIDTH // 2, 210
            for k in range(5):
                rr = 14 + ((self.t * 46 + k * 22) % 110)
                alpha = max(0.0, 1.0 - rr / 124.0)
                col = S.AMBER if k % 2 == 0 else S.CYAN
                pygame.draw.circle(surf, col, (cx, cy), int(rr), 2 if alpha > 0.5 else 1)
            art.blit_glow(surf, cx, cy, 72 + int(12 * pulse), S.AMBER_HOT, 90)
            font.draw(surf, "ВНУТРИ МАЯКА: НЕИЗВЕСТНАЯ АКТИВНОСТЬ", S.WIDTH // 2, 44,
                      S.AMBER, 1, "center", shadow=S.INK)
        elif stage == "sova_breach":
            # SOVA-9 console: open, protective protocol violation, not villainy.
            r = pygame.Rect(52, 42, 250, 120)
            panel(surf, r, 176, S.CYAN_DIM, S.DEEP)
            font.draw(surf, "СОВА-9", r.x + 10, r.y + 8, S.CYAN, 1)
            font.draw(surf, "ПРОТОКОЛ 7-Б", r.x + 10, r.y + 24, S.HUD_MUTED, 1)
            font.draw(surf, "СТАТУС: ОТКЛЮЧЁН", r.x + 10, r.y + 38, S.AMBER, 1)
            font.draw(surf, "ИНИЦИАТОР: СОВА-9", r.x + 10, r.y + 52, S.WHITE, 1)
            font.draw(surf, "ЦЕЛЬ: ЗАЩИТА СОЙКИ", r.x + 10, r.y + 66, S.HUD_GREEN, 1)
            for k in range(14):
                h = 3 + int(9 * abs(math.sin(self.t * 4 + k * 0.9)))
                surf.fill(S.CYAN if k % 2 else S.AMBER, (r.x + 12 + k * 16, r.y + 102 - h, 8, h))
            # A tiny SOVA eye icon in the corner.
            art.blit_glow(surf, S.WIDTH - 110, 88, 46, S.CYAN, 44)
            pygame.draw.circle(surf, S.DEEP, (S.WIDTH - 110, 88), 28)
            pygame.draw.circle(surf, S.CYAN, (S.WIDTH - 110, 88), 28, 2)
            pygame.draw.circle(surf, S.AMBER_HOT, (S.WIDTH - 110, 88), 8)
        elif stage == "voice":
            cx, cy = S.WIDTH // 2, 200
            for k in range(6):
                rr = 20 + ((self.t * 55 + k * 22) % 150)
                pygame.draw.circle(surf, S.MAGENTA if k % 2 == 0 else S.CYAN,
                                   (cx, cy), int(rr), 1)
            font.draw(surf, "ГОЛОС БЕЗ ИСТОЧНИКА", S.WIDTH // 2, 42, S.HUD_MAGENTA, 1,
                      "center", shadow=S.INK)
        elif stage == "silhouettes":
            font.draw(surf, "ОНИ ВЕЗДЕ", S.WIDTH // 2, 36, S.HUD_MAGENTA, 2, "center", shadow=S.INK)
        elif stage == "radar":
            self._draw_radar(surf, overload=True)
        elif stage == "treasure":
            self._draw_leviathan(surf, 480, 118, scale=1.45, wounded=True, retreat=0.0)
            art.blit_glow(surf, S.WIDTH // 2, 206, 86 + int(10 * pulse), S.AMBER_HOT, 92)
            font.draw(surf, "СОКРОВИЩЕ", S.WIDTH // 2, 36, S.AMBER_HOT, 2, "center", shadow=S.INK)
            font.draw(surf, "ПРИРОДА НЕ РАСКРЫТА", S.WIDTH // 2, 58, S.STEEL, 1, "center")
        elif stage == "chapter3":
            font.draw(surf, "КОЛОНИЯ ГОТОВИТСЯ", S.WIDTH // 2, 38, S.AMBER, 2, "center", shadow=S.INK)
            font.draw(surf, "ПРОДОЛЖЕНИЕ СЛЕДУЕТ", S.WIDTH // 2, 64, S.WHITE, 1, "center", shadow=S.INK)
        # Cinematic top/bottom bars, but leave the dialogue box readable.
        top = pygame.Surface((S.WIDTH, 24), pygame.SRCALPHA)
        top.fill((*S.VOID, 170))
        surf.blit(top, (0, 0))

    def draw(self, surf: pygame.Surface) -> None:
        self._draw_stage(surf, self.stage)
        # Reuse the game's compact dialogue box (portraits, typewriter, hint).
        line = self.line
        from ..scenes import dialogue_bottom_height
        bottom_h = dialogue_bottom_height(line)
        shade = pygame.Surface((S.WIDTH, bottom_h), pygame.SRCALPHA)
        shade.fill((*S.VOID, 196))
        surf.blit(shade, (0, S.HEIGHT - bottom_h))
        pygame.draw.line(surf, S.CYAN_DARK, (0, S.HEIGHT - bottom_h), (S.WIDTH, S.HEIGHT - bottom_h), 1)
        draw_dialogue_box(
            surf, line, self.revealed, self.t,
            index=self.index, total=len(self.lines), bottom_h=bottom_h,
            hint="ПРОБЕЛ — ДАЛЬШЕ   ESC — ПРОПУСТИТЬ",
        )
