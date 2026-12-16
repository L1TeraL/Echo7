"""All game scenes: title, dialogue, gameplay, game over, ending."""
from __future__ import annotations

import math
import random

import pygame

from . import art
from . import font
from . import progression
from . import settings as S
from . import story
from .entities import (
    BeamHazard,
    Bullet,
    Fragment,
    Harvester,
    Meteor,
    Pickup,
    Player,
    Shepherd,
    make_enemy,
)
from .fx import Fx, Ring, Starfield, explosion_burst
from .waves import LEVEL_BY_INDEX, LevelConfig, Spawner


# --- Dialogue layout (FR-4) -----------------------------------------------
# Main repliс text uses scale 1; the panel height adapts to the wrapped line
# count and stays compact (46-60 px at 640x360) so the staged backdrop remains
# visible.  Story texts themselves are never shortened or rewritten.
DIALOGUE_TEXT_SCALE = 1
DIALOGUE_LINE_STEP = 9
DIALOGUE_AREA_X = 52
DIALOGUE_MIN_H = 46
DIALOGUE_TEXT_TOP = 13


def dialogue_area_width() -> int:
    return S.WIDTH - DIALOGUE_AREA_X - 12


def dialogue_bottom_height(line_or_text) -> int:
    """Height of the bottom dialogue plate for a Line or raw string."""
    text = line_or_text.text if hasattr(line_or_text, "text") else str(line_or_text)
    wrapped = font.wrap(text, dialogue_area_width(), DIALOGUE_TEXT_SCALE)
    return max(DIALOGUE_MIN_H, 32 + DIALOGUE_LINE_STEP * (len(wrapped) - 1))


# ---------------------------------------------------------------------------
# Shared drawing helpers
# ---------------------------------------------------------------------------

def panel(surf: pygame.Surface, rect, alpha=170, border=S.CYAN_DIM, fill=S.VOID) -> pygame.Rect:
    r = pygame.Rect(rect)
    box = pygame.Surface(r.size, pygame.SRCALPHA)
    box.fill((*fill, alpha))
    surf.blit(box, r.topleft)
    pygame.draw.rect(surf, border, r, 1)
    return r


def chamfer_panel(surf: pygame.Surface, rect, fill=S.VOID, alpha=214, border=S.CYAN_DARK,
                  cut=3, accent=None) -> pygame.Rect:
    """Dark HUD plate with clipped corners, a drop shadow and a lit top edge."""
    r = pygame.Rect(rect)
    cut = min(cut, r.width // 2, r.height // 2)
    pts = [
        (r.x + cut, r.y), (r.right - cut, r.y), (r.right, r.y + cut),
        (r.right, r.bottom - cut), (r.right - cut, r.bottom),
        (r.x + cut, r.bottom), (r.x, r.bottom - cut), (r.x, r.y + cut),
    ]
    # Soft drop shadow keeps the plate readable over bright colony lights.
    shadow = pygame.Surface((r.width + 4, r.height + 4), pygame.SRCALPHA)
    local_pts = [(px - r.x + 2, py - r.y + 2) for px, py in pts]
    pygame.draw.polygon(shadow, (0, 0, 0, 110), local_pts)
    surf.blit(shadow, (r.x - 2, r.y - 2))
    box = pygame.Surface(r.size, pygame.SRCALPHA)
    local = [(px - r.x, py - r.y) for px, py in pts]
    pygame.draw.polygon(box, (*fill, alpha), local)
    surf.blit(box, r.topleft)
    pygame.draw.lines(surf, border, True, pts, 2)
    # Inner top highlight: a single cool pixel line reads as a lit bevel.
    pygame.draw.line(surf, S.CYAN_DARK, (r.x + cut + 2, r.y + 1),
                     (r.right - cut - 2, r.y + 1), 1)
    if accent is not None:
        pygame.draw.line(surf, accent, (r.x + cut + 2, r.y), (r.right - cut - 2, r.y), 1)
        for cx, cy, dx, dy in (
            (r.x + 1, r.y + cut + 1, 1, 1),
            (r.right - 2, r.bottom - cut - 2, -1, -1),
        ):
            surf.fill(accent, (cx, cy, 1, 1))
            surf.fill(accent, (cx + dx, cy, 1, 1))
            surf.fill(accent, (cx, cy + dy, 1, 1))
    return r


def bar(surf: pygame.Surface, x, y, w, h, ratio, color, back=S.CYAN_DARK) -> None:
    ratio = max(0.0, min(1.0, ratio))
    pygame.draw.rect(surf, S.INK, (int(x) - 1, int(y) - 1, int(w) + 2, int(h) + 2))
    pygame.draw.rect(surf, back, (int(x), int(y), int(w), int(h)))
    filled = int(w * ratio)
    if filled > 0:
        pygame.draw.rect(surf, color, (int(x), int(y), filled, int(h)))
        pygame.draw.line(surf, S.WHITE, (int(x), int(y)), (int(x) + filled - 1, int(y)))


def segmented_bar(surf, x, y, w, h, ratio, color, segments=10, back=S.CYAN_DARK):
    ratio = max(0.0, min(1.0, ratio))
    gap = 1
    seg_w = max(1, (w - gap * (segments - 1)) / segments)
    lit = ratio * segments
    for i in range(segments):
        sx = x + i * (seg_w + gap)
        pygame.draw.rect(surf, S.INK, (int(sx) - 1, int(y) - 1, int(seg_w) + 2, h + 2))
        pygame.draw.rect(surf, back, (int(sx), y, int(seg_w), h))
        if i < lit:
            pygame.draw.rect(surf, color, (int(sx), y, int(seg_w), h))
        elif i < lit + 1:
            part = int(seg_w * (lit - i))
            if part > 0:
                pygame.draw.rect(surf, color, (int(sx), y, part, h))


def letterbox(surf: pygame.Surface, top: int, bottom: int) -> None:
    pygame.draw.rect(surf, S.VOID, (0, 0, S.WIDTH, top))
    pygame.draw.rect(surf, S.VOID, (0, S.HEIGHT - bottom, S.WIDTH, bottom))
    pygame.draw.line(surf, S.CYAN_DARK, (0, top), (S.WIDTH, top))
    pygame.draw.line(surf, S.CYAN_DARK, (0, S.HEIGHT - bottom), (S.WIDTH, S.HEIGHT - bottom))


def speaker_color(portrait: str):
    return {
        "sova": S.CYAN,
        "pilot": S.AMBER,
        "shepherd": S.HUD_MAGENTA,
        "harvester": S.HUD_RED,
        "static": S.HUD_MUTED,
    }.get(portrait, S.WHITE)


SPEAKER_NAMES = {
    "sova": "СОВА-9",
    "pilot": "СОЙКА",
    "shepherd": "ПАСТЫРЬ",
    "harvester": "СБОРЩИК",
    "static": "СИГНАЛ",
}


def draw_dialogue_box(
    surf: pygame.Surface,
    line: story.Line,
    revealed: float,
    t: float,
    *,
    index: int | None = None,
    total: int | None = None,
    bottom_h: int | None = None,
    hint: str = "ПРОБЕЛ — ДАЛЬШЕ   ESC — ПРОПУСТИТЬ",
) -> None:
    """Draw the shared compact speaker portrait, name and typewriter text.

    The main line is rendered at scale 1 with a 9 px line step, and the
    bottom plate adapts to the wrapped line count.  Callers compute the same
    height with :func:`dialogue_bottom_height` for their letterbox bars.
    """
    col = speaker_color(line.portrait)
    text_full = line.text
    shown = text_full[: int(revealed)]
    area_x = DIALOGUE_AREA_X
    area_w = dialogue_area_width()
    if bottom_h is None:
        bottom_h = dialogue_bottom_height(text_full)
    panel_top = S.HEIGHT - bottom_h
    area_y = panel_top + 3

    art.draw_portrait(surf, line.portrait, 8, panel_top + 10, t)
    pygame.draw.rect(surf, S.CYAN_DARK, (8, panel_top + 10, 34, 34), 1)
    # speaker name sits above the wrapped text; the arrow lives on the same
    # row at the far right, away from the body copy
    font.draw(surf, line.who, area_x, area_y, col, 1, shadow=S.INK)
    wrapped = font.wrap(text_full, area_w, DIALOGUE_TEXT_SCALE)
    revealed_remaining = len(shown)
    y = panel_top + DIALOGUE_TEXT_TOP
    for wline in wrapped:
        if revealed_remaining <= 0:
            break
        part = wline[:revealed_remaining]
        font.draw(surf, part, area_x, y, S.WHITE, DIALOGUE_TEXT_SCALE, shadow=S.INK)
        revealed_remaining -= len(wline)
        y += DIALOGUE_LINE_STEP
    if revealed >= len(text_full) and int(t * 3) % 2 == 0:
        font.draw(surf, "▼", S.WIDTH - 8, area_y, S.AMBER, 1, "right")
    if index is not None and total is not None:
        font.draw(surf, f"{index + 1}/{total}", S.WIDTH - 10, S.HEIGHT - 9, S.HUD_MUTED, 1, "right")
    font.draw(surf, hint, area_x, S.HEIGHT - 9, S.HUD_MUTED, 1)


def draw_background(surf, sky, planet, colony, beam, t, planet_x=480, planet_y=10, beam_alpha=110,
                    relay=None, relay_x=0, relay_y=18, relay_accent=S.CYAN):
    surf.blit(sky, (0, 0))
    if relay is not None:
        art.draw_orbital_station(surf, relay, int(relay_x), int(relay_y), t, relay_accent)
    surf.blit(planet, (planet_x, planet_y))
    # breathing beacon shaft: the light the whole story is built around
    pulse = 0.84 + 0.16 * math.sin(t * 1.7)
    beam.set_alpha(int(max(0, min(255, beam_alpha * pulse))))
    bx = S.WIDTH // 2 - beam.get_width() // 2
    surf.blit(beam, (bx, 0))
    art.blit_glow(surf, S.WIDTH / 2, S.GROUND_Y - 12, 48, S.AMBER, 74 + int(28 * pulse))
    art.blit_glow(surf, S.WIDTH / 2, S.GROUND_Y - 14, 18, S.AMBER_HOT, 130 + int(50 * pulse))
    surf.blit(colony, (0, S.HEIGHT - colony.get_height()))


class Scene:
    def __init__(self, app):
        self.app = app
        self.t = 0.0

    def on_enter(self) -> None:
        pass

    def on_exit(self) -> None:
        pass

    def handle_event(self, event: pygame.event.Event) -> None:
        pass

    def update(self, dt: float) -> None:
        self.t += dt

    def draw(self, surf: pygame.Surface) -> None:
        pass


# ---------------------------------------------------------------------------
# Title
# ---------------------------------------------------------------------------

class TitleScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.sky = art.dim_sprite(art.build_sky(S.NEBULA_A, seed=5, watch=True), 0.92)
        self.planet = art.dim_sprite(art.build_hero_planet(58), 0.88)
        self.colony = art.build_colony()
        self.beacon = art.build_beacon_tower()
        self.stars = Starfield(seed=7, density=0.9)
        # Title is a still night scene: no comets that could read as shots.
        self.stars.comets = []
        self.meteors = [self._new_meteor(initial=True) for _ in range(3)]
        self.punch = 12
        self.help_open = False
        self.settings_open = False
        self.settings_index = 0
        self.setting_items = (
            ("bloom", "БЛУМ"),
            ("chroma", "ХРОМ. АБЕРРАЦИЯ"),
            ("grain", "ЗЕРНО ПЛЁНКИ"),
            ("scanlines", "СКАН-ЛИНИИ"),
        )
        self.selected = 0
        self.blink = 0.0
        self.confirm_new_game = False
        self.confirm_choice = 0
        self.options: list[str] = []
        self.rebuild_options()

    def rebuild_options(self) -> None:
        unlocked = self.app.progress["unlocked"]
        opts = []
        if unlocked > 1:
            opts.append("ПРОДОЛЖИТЬ ВАХТУ")
        opts += ["НОВАЯ ИГРА", "МАСТЕРСКАЯ", "УПРАВЛЕНИЕ", "НАСТРОЙКИ", "ВЫХОД"]
        self.options = opts
        self.selected = min(self.selected, len(opts) - 1)

    def _setting_on(self, key: str) -> bool:
        if key == "scanlines":
            return bool(self.app.scanlines_on)
        return bool(self.app.quality.get(key, True))

    def _toggle_setting(self, key: str) -> None:
        if key == "scanlines":
            self.app.scanlines_on = not self.app.scanlines_on
        else:
            self.app.quality[key] = not bool(self.app.quality.get(key, True))
        self.app.audio.play("ui")

    def _new_meteor(self, initial: bool = False):
        """A small fast shooting star cutting a random diagonal."""
        speed = random.uniform(720, 1120)
        sign = random.choice((-1, 1))
        slope = random.choice((-0.55, -0.38, -0.22, 0.22, 0.38, 0.55))
        vx = speed * sign
        vy = speed * slope
        if initial:
            x = random.uniform(-30, S.WIDTH + 30)
            y = random.uniform(-10, S.HEIGHT * 0.72)
        elif vy > 0:
            x = -24 if sign > 0 else S.WIDTH + 24
            y = random.uniform(-24, S.HEIGHT * 0.30)
        else:
            x = -24 if sign > 0 else S.WIDTH + 24
            y = random.uniform(S.HEIGHT * 0.55, S.HEIGHT * 0.92)
        trail = [[x - vx * i * 0.016, y - vy * i * 0.016, i * 0.016] for i in range(7, 0, -1)]
        return {
            "x": x, "y": y, "vx": vx, "vy": vy,
            "trail": trail, "ttl": random.uniform(0.11, 0.16),
            "alive": True, "wait": 0.0,
        }

    def on_enter(self) -> None:
        self.app.audio.music("menu")
        self.rebuild_options()

    def handle_event(self, event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if self.confirm_new_game:
            if event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d,
                             pygame.K_UP, pygame.K_w, pygame.K_DOWN, pygame.K_s):
                self.confirm_choice = 1 - self.confirm_choice
                self.app.audio.play("ui")
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                if self.confirm_choice == 1:
                    self.confirm_new_game = False
                    self.app.audio.play("ui_big")
                    self.app.new_game()
                else:
                    self.confirm_new_game = False
                    self.app.audio.play("ui")
            elif event.key in (pygame.K_ESCAPE, pygame.K_q):
                self.confirm_new_game = False
                self.app.audio.play("ui")
            return
        if self.help_open:
            if event.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_SPACE, pygame.K_h):
                self.help_open = False
                self.app.audio.play("ui")
            return
        if self.settings_open:
            if event.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_SPACE, pygame.K_BACKSPACE):
                self.settings_open = False
                self.app.audio.play("ui")
            elif event.key in (pygame.K_UP, pygame.K_w):
                self.settings_index = (self.settings_index - 1) % len(self.setting_items)
                self.app.audio.play("ui")
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self.settings_index = (self.settings_index + 1) % len(self.setting_items)
                self.app.audio.play("ui")
            elif event.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_a, pygame.K_d, pygame.K_e):
                self._toggle_setting(self.setting_items[self.settings_index][0])
            return
        if event.key in (pygame.K_UP, pygame.K_w):
            self.selected = (self.selected - 1) % len(self.options)
            self.app.audio.play("ui")
        elif event.key in (pygame.K_DOWN, pygame.K_s):
            self.selected = (self.selected + 1) % len(self.options)
            self.app.audio.play("ui")
        elif event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
            self.activate()
        elif event.key == pygame.K_h:
            self.help_open = True
            self.app.audio.play("ui")
        elif event.key in (pygame.K_ESCAPE, pygame.K_q):
            self.app.running = False

    def activate(self) -> None:
        choice = self.options[self.selected]
        self.app.audio.play("ui_big")
        if choice == "ПРОДОЛЖИТЬ ВАХТУ":
            self.app.continue_game()
        elif choice == "НОВАЯ ИГРА":
            if progression.has_workshop_progress(self.app.progress):
                self.confirm_new_game = True
                self.confirm_choice = 0
            else:
                self.app.new_game()
        elif choice == "МАСТЕРСКАЯ":
            from . import workshop

            self.app.go(lambda: workshop.WorkshopScene(self.app), fade=False)
        elif choice == "УПРАВЛЕНИЕ":
            self.help_open = True
        elif choice == "НАСТРОЙКИ":
            self.settings_open = True
            self.settings_index = 0
        elif choice == "ВЫХОД":
            self.app.running = False

    def update(self, dt: float) -> None:
        super().update(dt)
        self.stars.update(dt, 0.7)
        for m in self.meteors:
            for p in m["trail"]:
                p[2] += dt
            if m["alive"]:
                m["x"] += m["vx"] * dt
                m["y"] += m["vy"] * dt
                m["trail"].append([m["x"], m["y"], 0.0])
                if not (-70 < m["x"] < S.WIDTH + 70 and -70 < m["y"] < S.HEIGHT + 70):
                    m["alive"] = False
                    m["wait"] = random.uniform(0.7, 2.4)
            else:
                m["wait"] -= dt
            m["trail"] = [p for p in m["trail"] if p[2] <= m["ttl"]]
            if not m["alive"] and not m["trail"] and m["wait"] <= 0:
                m.update(self._new_meteor())
        self.blink = (self.blink + dt) % 1.0

    def draw(self, surf: pygame.Surface) -> None:
        # Pitch-dark beacon scene, cutscene style: the sky is almost black,
        # the colony is a silhouette and the lighthouse is the only light.
        surf.blit(self.sky, (0, 0))
        art.blit_glow(surf, S.WIDTH / 2, S.HEIGHT - 34, 200, S.AMBER, 14)
        self.stars.draw(surf, self.t)
        for m in self.meteors:
            art.draw_fast_meteor(surf, m["trail"], m["ttl"], m["alive"])
        surf.blit(self.planet, (404, -20))
        surf.blit(self.colony, (0, S.HEIGHT - self.colony.get_height()))
        art.draw_docked_ship(surf, 448, 330, self.t)
        art.draw_beacon(surf, self.t, S.WIDTH / 2, S.HEIGHT - 4, self.beacon)
        art.draw_foreground(surf, self.t, alpha_scale=0.95)

        art.draw_title_logo(surf, self.t, S.WIDTH / 2)
        font.draw(surf, "ПОСЛЕДНИЙ СВЕТ", S.WIDTH / 2, 110, S.WHITE, 2, "center", shadow=S.INK)
        font.draw(surf, "МАЯК ГОРИТ, ПОКА МЫ ПОМНИМ", S.WIDTH / 2, 136, S.STEEL, 1,
                  "center", shadow=S.INK)

        # menu
        top = 172
        panel(surf, (S.WIDTH // 2 - 112, top - 8, 224, len(self.options) * 19 + 14), 120, S.CYAN_DARK)
        for i, opt in enumerate(self.options):
            sel = i == self.selected
            y = top + i * 19
            if sel:
                pulse = 0.65 + 0.35 * math.sin(self.t * 5)
                pygame.draw.rect(surf, S.CYAN_DARK, (S.WIDTH // 2 - 106, y - 3, 212, 15))
                pygame.draw.rect(surf, (*S.CYAN, int(160 * pulse)), (S.WIDTH // 2 - 106, y - 3, 212, 15), 1)
                font.draw(surf, "▸", S.WIDTH // 2 - 100, y, S.AMBER)
            font.draw(surf, opt, S.WIDTH // 2, y, S.WHITE if sel else S.HUD_MUTED, 1, "center", shadow=S.INK)

        unlocked = self.app.progress["unlocked"]
        endings = len(self.app.progress.get("endings", []))
        band_h = 46
        band = pygame.Surface((S.WIDTH, band_h), pygame.SRCALPHA)
        for i in range(band_h):
            a = int(22 + 178 * (i / (band_h - 1)) ** 1.7)
            pygame.draw.line(band, (*S.VOID, a), (0, i), (S.WIDTH, i))
        surf.blit(band, (0, S.HEIGHT - band_h))
        sparks = progression.sparks(self.app.progress)
        font.draw(surf, f"СЧЁТ {self.app.progress['best_score']:06d}   ОСКОЛКИ {self.app.progress['best_shards']}   ИСКРЫ {sparks}   КОНЦОВКИ {endings}/3",
                  10, S.HEIGHT - 23, S.STEEL, shadow=S.INK)
        font.draw(surf, f"ОТКРЫТО ВАХТ: {unlocked}/{S.WATCH_COUNT}", S.WIDTH - 10, S.HEIGHT - 23, S.STEEL, 1, "right", shadow=S.INK)
        if int(self.t * 2) % 2 == 0:
            font.draw(surf, "↑↓ ВЫБОР   ENTER ОК   H ПОМОЩЬ   M ЗВУК   F2 ТЕСТ", S.WIDTH / 2, S.HEIGHT - 12, S.CYAN_DIM, 1, "center")

        if self.help_open:
            self.draw_help(surf)
        if self.settings_open:
            self.draw_settings(surf)
        if self.confirm_new_game:
            self.draw_new_game_confirm(surf)

    def draw_new_game_confirm(self, surf: pygame.Surface) -> None:
        shade = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
        shade.fill((*S.VOID, 175))
        surf.blit(shade, (0, 0))
        box = pygame.Rect(120, 92, 400, 170)
        chamfer_panel(surf, box, S.DEEP, 238, S.CYAN_DIM, 4, S.AMBER)
        font.draw(surf, "НОВАЯ ИГРА", box.centerx, box.y + 14, S.AMBER, 1,
                  "center", shadow=S.INK)
        pygame.draw.line(surf, S.CYAN_DARK, (box.x + 18, box.y + 30),
                         (box.right - 18, box.y + 30), 1)
        font.draw(surf, "ИСКРЫ, ОРУЖИЕ И МОДУЛИ БУДУТ ПОТЕРЯНЫ.",
                  box.centerx, box.y + 44, S.WHITE, 1, "center", shadow=S.INK)
        font.draw(surf, "КАМПАНИЯ НАЧНЁТСЯ ЗАНОВО, РЕКОРДЫ СОХРАНЯТСЯ.",
                  box.centerx, box.y + 58, S.HUD_MUTED, 1, "center")
        options = ("ОТМЕНА", "СБРОСИТЬ")
        for i, label in enumerate(options):
            bw = 132
            bx = box.centerx - bw - 8 if i == 0 else box.centerx + 8
            by = box.y + 92
            sel = i == self.confirm_choice
            fill = S.CYAN_DARK if sel else S.VOID
            border = S.CYAN if sel else S.STEEL_DARK
            if i == 1 and sel:
                fill = S.RED_DIM
                border = S.RED
            pygame.draw.rect(surf, fill, (bx, by, bw, 20))
            pygame.draw.rect(surf, border, (bx, by, bw, 20), 1)
            font.draw(surf, label, bx + bw // 2, by + 6,
                      S.WHITE if sel else S.HUD_MUTED, 1, "center", shadow=S.INK)
        font.draw(surf, "←→ ВЫБОР   ENTER — ПОДТВЕРДИТЬ   ESC — ОТМЕНА",
                  box.centerx, box.bottom - 32, S.STEEL_MID, 1, "center")
        font.draw(surf, "ОТМЕНА НИЧЕГО НЕ МЕНЯЕТ",
                  box.centerx, box.bottom - 18, S.CYAN_DIM, 1, "center")

    def draw_settings(self, surf: pygame.Surface) -> None:
        shade = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
        shade.fill((*S.VOID, 150))
        surf.blit(shade, (0, 0))
        box = pygame.Rect(160, 96, 320, 158)
        chamfer_panel(surf, box, S.DEEP, 236, S.CYAN_DIM, 4, S.AMBER)
        font.draw(surf, "КАЧЕСТВО КАРТИНКИ", box.centerx, box.y + 12, S.AMBER, 1, "center", shadow=S.INK)
        pygame.draw.line(surf, S.CYAN_DARK, (box.x + 16, box.y + 27), (box.right - 16, box.y + 27), 1)
        for i, (key, label) in enumerate(self.setting_items):
            y = box.y + 40 + i * 20
            sel = i == self.settings_index
            if sel:
                pygame.draw.rect(surf, S.CYAN_DARK, (box.x + 16, y - 4, box.width - 32, 15))
                font.draw(surf, "▸", box.x + 22, y, S.AMBER, 1)
            font.draw(surf, label, box.x + 36, y, S.WHITE if sel else S.HUD_MUTED, 1,
                      shadow=S.INK if sel else None)
            on = self._setting_on(key)
            col = S.GREEN if on else S.STEEL_DARK
            font.draw(surf, "ВКЛ" if on else "ВЫКЛ", box.right - 26, y, col, 1, "right")
        font.draw(surf, "↑↓ — ВЫБОР   ←→/ENTER — ПЕРЕКЛ.   ESC — НАЗАД",
                  box.centerx, box.bottom - 18, S.STEEL_MID, 1, "center")

    def draw_help(self, surf: pygame.Surface) -> None:
        shade = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
        shade.fill((*S.VOID, 205))
        surf.blit(shade, (0, 0))
        r = panel(surf, (40, 26, S.WIDTH - 80, S.HEIGHT - 52), 235, S.CYAN)
        font.draw(surf, "УПРАВЛЕНИЕ", S.WIDTH / 2, 42, S.AMBER, 2, "center")
        rows = [
            ("← → / A D", "ДВИЖЕНИЕ"),
            ("↑ ↓ / W S", "ВЫСОТА"),
            ("ПРОБЕЛ / Z / ЛКМ", "ОГОНЬ В СТОРОНУ ПРИЦЕЛА"),
            ("МЫШЬ", "ПРИЦЕЛ 360 ГРАДУСОВ"),
            ("SHIFT", "РЫВОК (НЕУЯЗВИМОСТЬ)"),
            ("CTRL / X", "ТОЧНЫЙ ХОД"),
            ("1–4 — СМЕНА ОРУЖИЯ", "В АКТИВНОМ БОЮ"),
            ("ESC / P", "ПАУЗА"),
            ("Q", "ВЫХОД В МЕНЮ ИЗ ПАУЗЫ"),
            ("M / F11", "ЗВУК / ПОЛНЫЙ ЭКРАН"),
            ("F2", "ВЫБОР УРОВНЯ (ВРЕМЕННО)"),
        ]
        y = 78
        for keys, what in rows:
            font.draw(surf, keys, 64, y, S.CYAN)
            font.draw(surf, what, 228, y, S.STEEL)
            y += 18
        font.draw(surf, "ЦЕЛЬ: НЕ ДАЙ СЕМЕНАМ И ЖНЕЦАМ ДОСТИЧЬ КОЛОНИИ.", 64, y + 10, S.WHITE)
        font.draw(surf, "КОМБО РАСТЁТ БЕЗ УРОНА. ОСКОЛКИ ПАМЯТИ МЕНЯЮТ ФИНАЛ.", 64, y + 24, S.HUD_MUTED)
        font.draw(surf, "ENTER — НАЗАД", S.WIDTH / 2, S.HEIGHT - 44, S.AMBER, 1, "center")


# ---------------------------------------------------------------------------
# Dialogue
# ---------------------------------------------------------------------------

class DialogueScene(Scene):
    def __init__(self, app, lines, on_done, title="", subtitle="", music="space"):
        super().__init__(app)
        self.lines = list(lines)
        self.on_done = on_done
        self.title = title
        self.subtitle = subtitle
        self.music = music
        self.index = 0
        self.revealed = 0.0
        self.done = False
        self.sky = art.build_sky(S.NEBULA_B, seed=21)
        self.planet = art.planet_sprite(30)
        self.colony = art.build_colony()
        self.beam = art.build_beam()
        self.stars = Starfield(seed=19, density=0.8)
        self._typed_since_blip = 0

    def on_enter(self) -> None:
        if self.music:
            self.app.audio.music(self.music)

    @property
    def line(self) -> story.Line:
        return self.lines[min(self.index, len(self.lines) - 1)]

    def handle_event(self, event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if event.key in (pygame.K_ESCAPE,):
            self.finish()
            return
        if event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_z):
            total = len(self.line.text)
            if self.revealed < total:
                self.revealed = total
                self.app.audio.play("ui")
            else:
                self.advance()

    def advance(self) -> None:
        if self.index + 1 >= len(self.lines):
            self.finish()
            return
        self.index += 1
        self.revealed = 0
        self.app.audio.play("ui")

    def finish(self) -> None:
        if self.done:
            return
        self.done = True
        if self.on_done:
            self.on_done()

    def update(self, dt: float) -> None:
        super().update(dt)
        self.stars.update(dt, 0.35)
        total = len(self.line.text)
        if self.revealed < total:
            before = int(self.revealed)
            self.revealed = min(total, self.revealed + dt * 44.0)
            if int(self.revealed) != before and int(self.revealed) % 3 == 0:
                self.app.audio.play("type", 0.5)

    def draw(self, surf: pygame.Surface) -> None:
        drift_x = math.sin(self.t * 0.16) * 5.0
        drift_y = math.cos(self.t * 0.11) * 2.0
        draw_background(surf, self.sky, self.planet, self.colony, self.beam, self.t,
                        int(486 + drift_x), int(10 + drift_y), 80)
        art.draw_light_shafts(surf, self.t, S.AMBER, intensity=9, origin=(486, -26))
        self.stars.draw(surf, self.t)
        shade = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
        shade.fill((*S.VOID, 44))
        surf.blit(shade, (0, 0))
        art.draw_foreground(surf, self.t, alpha_scale=0.9)

        top_h = 26
        bot_h = dialogue_bottom_height(self.line)
        letterbox(surf, top_h, bot_h)
        if self.title:
            font.draw(surf, self.title, 8, 8, S.AMBER, 1)
        if self.subtitle:
            font.draw(surf, self.subtitle, S.WIDTH - 8, 8, S.HUD_MUTED, 1, "right")

        draw_dialogue_box(
            surf, self.line, self.revealed, self.t,
            index=self.index, total=len(self.lines), bottom_h=bot_h,
        )


# ---------------------------------------------------------------------------
# Staged cutscenes
# ---------------------------------------------------------------------------

class CutsceneScene(DialogueScene):
    """A dialogue scene with a directed backdrop.

    Every watch opens and closes on one of a handful of hand-built shots:
    the launch rail, the swarm, the archive, the beacon or a boss silhouette.
    A line can switch the shot by name, so a conversation can move from the
    colony to a close-up of the thing that is coming for it.
    """

    def __init__(self, app, lines, on_done, title="", subtitle="", music="space", shot="space"):
        super().__init__(app, lines, on_done, title=title, subtitle=subtitle, music=music)
        self.shot = shot
        self.fx = Fx()
        self.line_t = 0.0
        self.scanlines = art.build_scanlines(S.WIDTH, S.HEIGHT, 3)
        self.scanlines.set_alpha(26)
        self.flash_t = 0.0

    # -- flow ----------------------------------------------------------
    @property
    def stage(self) -> str:
        return self.line.shot or self.shot

    def on_enter(self) -> None:
        super().on_enter()
        self.fx.flash = 0.5
        self.fx.flash_color = S.WHITE

    def advance(self) -> None:
        if self.index + 1 >= len(self.lines):
            self.finish()
            return
        self.index += 1
        self.revealed = 0.0
        self.line_t = 0.0
        self.flash_t = 0.16
        self.fx.flash = max(self.fx.flash, 0.35)
        self.fx.flash_color = S.CYAN if self.line.portrait != "shepherd" else S.MAGENTA
        self.app.audio.play("ui")

    def update(self, dt: float) -> None:
        super().update(dt)
        self.line_t += dt
        self.flash_t = max(0.0, self.flash_t - dt)
        self.fx.update(dt)
        shot = self.stage

        if shot == "launch":
            sx, sy = self._ship_pos()
            if random.random() < dt * 28:
                self.fx.trail(sx, sy + 18, S.AMBER_DIM, 2, 5, 0.5)
        elif shot in ("warning", "harvester", "shepherd"):
            if random.random() < dt * 5:
                self.fx.spark(
                    random.uniform(83, S.WIDTH - 83), random.uniform(88, 328),
                    random.choice((S.RED, S.MAGENTA, S.AMBER)), 2, 40, 0.4, 1,
                )
        elif shot == "aftermath" or shot == "debris":
            if random.random() < dt * 8:
                self.fx.smoke(random.uniform(55, S.WIDTH - 55), random.uniform(112, 333), 1, S.STEEL_DARK, 20, 1.4)
        elif shot == "boss_defeat":
            if random.random() < dt * 9:
                self.fx.explosion(
                    random.uniform(277, S.WIDTH - 277), random.uniform(122, 328),
                    random.choice((S.MAGENTA, S.AMBER, S.WHITE)), 0.7, 0.15,
                )
        elif shot == "shards":
            if random.random() < dt * 10:
                self.fx.spark(random.uniform(138, S.WIDTH - 138), random.uniform(128, 333), S.MAGENTA, 2, 57, 0.5, 1)

    # -- staged art ----------------------------------------------------
    def _ship_pos(self) -> tuple[float, float]:
        x = S.WIDTH * 0.5 + math.sin(self.t * 0.7) * 72
        y = 350 - (self.t * 30.5) % 255
        return x, y

    def _base(self, surf, accent_alpha=0, beam_alpha=90, planet_x=500):
        drift_x = math.sin(self.t * 0.14) * 6.0
        drift_y = math.cos(self.t * 0.10) * 2.0
        draw_background(surf, self.sky, self.planet, self.colony, self.beam, self.t,
                        int(planet_x + drift_x), int(10 + drift_y), beam_alpha)
        art.draw_light_shafts(surf, self.t, S.AMBER, intensity=9, origin=(planet_x, -28))
        self.stars.draw(surf, self.t)
        if accent_alpha:
            wash = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            wash.fill((*S.NEBULA_A, accent_alpha))
            surf.blit(wash, (0, 0))

    def _draw_meteor(self, surf, x, y, size, variant):
        spr = art.meteor_sprite(size, variant, int(self.t * 5) % 16)
        art.blit_glow(surf, x, y, art.meteor_radius(size) + 4, S.AMBER, 24)
        surf.blit(spr, (int(x) - spr.get_width() // 2, int(y) - spr.get_height() // 2))

    def _draw_shepherd_stage(self, surf, x, y, phase=2, alpha=255):
        if alpha >= 255:
            art.draw_shepherd(surf, x, y, self.t, phase)
            return
        layer = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
        art.draw_shepherd(layer, x, y, self.t, phase)
        layer.set_alpha(alpha)
        surf.blit(layer, (0, 0))

    def _draw_stage(self, surf, shot):
        t = self.t
        cx = S.WIDTH // 2

        def backdrop(alpha: int, shaft_color=S.CYAN) -> None:
            """Nebula underlay plus a dark wash: colour without losing mood."""
            surf.blit(self.sky, (0, 0))
            shade = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            shade.fill((5, 7, 16, alpha))
            surf.blit(shade, (0, 0))
            art.draw_light_shafts(surf, t, shaft_color, intensity=max(5, 18 - alpha // 12),
                                  origin=(cx + 40, -28))

        if shot == "silence":
            backdrop(150)
            self.stars.draw(surf, t)
            surf.blit(self.colony, (0, S.HEIGHT - self.colony.get_height()))
            pygame.draw.rect(surf, S.RED_DIM, (0, 0, S.WIDTH, 3))
            pygame.draw.rect(surf, S.RED_DIM, (0, S.HEIGHT - 3, S.WIDTH, 3))
            return

        if shot == "beacon":
            backdrop(170, S.AMBER)
            self.stars.draw(surf, t)
            self.beam.set_alpha(210)
            surf.blit(self.beam, (cx - self.beam.get_width() // 2, 0))
            for i in range(4):
                r = 22 + ((t * 43 + i * 40) % 150)
                a = max(0, int(110 - r * 0.72))
                ring = art.glow(10, S.AMBER, a)
                surf.blit(ring, (cx - ring.get_width() // 2, 267 - ring.get_height() // 2))
            art.blit_glow(surf, S.WIDTH / 2, 312, 70, S.AMBER, 80)
            pygame.draw.line(surf, S.AMBER_HOT, (cx, 267), (cx, S.HEIGHT), 1)
            surf.blit(self.colony, (0, S.HEIGHT - self.colony.get_height()))
            return

        self._base(surf, beam_alpha=100)

        if shot == "launch":
            sx, sy = self._ship_pos()
            art.blit_glow(surf, sx, sy + 18, 30, S.AMBER, 42)
            ship_spr = art.ship(0)
            surf.blit(ship_spr, (int(sx) - ship_spr.get_width() // 2,
                                 int(sy) - ship_spr.get_height() // 2))
            art.draw_engine(surf, sx, sy + 15, t, 1.0)
            for i in range(3):
                px = S.WIDTH * 0.5 + (i - 1) * 13
                pygame.draw.line(surf, S.AMBER_DIM, (px, S.GROUND_Y - 4), (px, S.GROUND_Y - 14), 1)

        elif shot in ("swarm", "sweep"):
            for i in range(7):
                speed = (18 + i * 4) * S.WORLD_SCALE
                x = (i * 110 + t * 15 * (1 if i % 2 else -1)) % (S.WIDTH + 70) - 35
                y = (i * 72 + t * speed) % (S.HEIGHT + 100) - 50
                self._draw_meteor(surf, x, y, "small" if i % 3 else "medium", i % 4)
            for i in range(2):
                x = 195 + i * 583 + math.sin(t * 0.8 + i) * 66
                y = 155 + i * 83 + math.sin(t * 1.1 + i * 2) * 22
                art.draw_seeker(surf, x, y, t + i, 0.0)

        elif shot == "warning":
            wash = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            wash.fill((*S.RED, 18 + int(10 * math.sin(t * 8))))
            surf.blit(wash, (0, 0))
            y = int((t * 167) % 333 + 78)
            pygame.draw.line(surf, S.RED, (0, y), (S.WIDTH, y), 1)
            pygame.draw.line(surf, S.RED_DIM, (0, y + 2), (S.WIDTH, y + 2), 1)
            for i in range(4):
                x = cx + int((i - 1.5) * 250)
                pygame.draw.polygon(surf, S.RED_DIM if int(t * 6 + i) % 2 else S.RED,
                                    [(x, 90), (x + 6, 104), (x - 6, 104)], 1)
            art.draw_shepherd(surf, S.WIDTH / 2, 228, t, 1)

        elif shot == "harvester":
            wash = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            wash.fill((*S.NEBULA_C, 42))
            surf.blit(wash, (0, 0))
            art.draw_harvester(surf, S.WIDTH / 2, 238, t, 0.55)
            for i in range(5):
                x = cx + int((i - 2) * 212)
                pygame.draw.line(surf, S.RED_DIM, (x, 95), (x, 117 + int(17 * math.sin(t * 4 + i))), 1)

        elif shot == "shepherd":
            wash = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            wash.fill((*S.NEBULA_A, 55))
            surf.blit(wash, (0, 0))
            art.draw_shepherd(surf, S.WIDTH / 2, 245, t, 2)
            for i in range(6):
                ang = math.tau * i / 6 + t * 0.2
                x = S.WIDTH / 2 + math.cos(ang) * 162
                y = 245 + math.sin(ang) * 78
                pygame.draw.circle(surf, S.MAGENTA_DIM, (int(x), int(y)), 1)

        elif shot == "archive":
            backdrop(176)
            self.stars.draw(surf, t)
            for i, r in enumerate((50, 83, 122, 167)):
                pygame.draw.circle(surf, S.CYAN_DARK if i % 2 else S.NEBULA_B,
                                   (cx, 233), r + int(math.sin(t * 1.3 + i) * 4), 1)
            for i in range(7):
                ang = math.tau * i / 7 + t * 0.35
                x = S.WIDTH / 2 + math.cos(ang) * (117 + i * 12)
                y = 233 + math.sin(ang) * 72
                art.draw_shard(surf, x, y, t + i)
            y = int((t * 122) % 322 + 83)
            pygame.draw.line(surf, S.CYAN_DIM, (112, y), (S.WIDTH - 112, y), 1)

        elif shot in ("aftermath", "debris"):
            wash = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            wash.fill((*S.VOID, 80))
            surf.blit(wash, (0, 0))
            for i in range(12):
                x = (i * 89 + t * (8 + (i % 3) * 3)) % (S.WIDTH + 50) - 25
                y = (i * 80 + t * (30 + (i % 4) * 10)) % S.HEIGHT
                pygame.draw.rect(surf, S.STEEL_DARK if i % 2 else S.STEEL_MID, (int(x), int(y), 2, 2))
            if shot == "debris":
                for i in range(3):
                    x = S.WIDTH * 0.5 + (i - 1) * 317 + math.sin(t * 0.5 + i) * 33
                    self._draw_meteor(surf, x, 133 + i * 67, "small", i)

        elif shot == "boss_defeat":
            wash = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            wash.fill((*S.VOID, 95))
            surf.blit(wash, (0, 0))
            self._draw_shepherd_stage(surf, S.WIDTH / 2, 245, 3, alpha=100)
            for i in range(3):
                x = S.WIDTH * 0.5 + (i - 1) * 267 + math.sin(t * 0.9 + i) * 28
                y = 205 + math.sin(t * 1.3 + i * 2) * 38
                art.draw_shard(surf, x, y, t + i)

        elif shot == "shards":
            for i in range(6):
                ang = t * 0.6 + i * math.tau / 6
                x = S.WIDTH / 2 + math.cos(ang) * (100 + i * 13)
                y = 233 + math.sin(ang) * (55 + i * 5)
                art.draw_shard(surf, x, y, t + i)
            art.blit_glow(surf, S.WIDTH / 2, 233, 66, S.MAGENTA, 45)

        elif shot == "ending_true":
            art.blit_glow(surf, S.WIDTH / 2, 250, 90, S.AMBER, 60)
            for i in range(5):
                ang = t * 0.4 + i * math.tau / 5
                x = S.WIDTH / 2 + math.cos(ang) * 145
                y = 238 + math.sin(ang) * 67
                art.draw_shard(surf, x, y, t + i)

        elif shot == "ending_duty":
            wash = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            wash.fill((*S.DEEP, 70))
            surf.blit(wash, (0, 0))

    # -- frame ---------------------------------------------------------
    def draw(self, surf: pygame.Surface) -> None:
        self._draw_stage(surf, self.stage)
        # Foreground depth layer: everything staged sits behind this frame.
        art.draw_foreground(surf, self.t, alpha_scale=0.84)
        self.fx.draw(surf)
        self.fx.draw_flash(surf)

        top_h = 26
        bot_h = dialogue_bottom_height(self.line)
        letterbox(surf, top_h, bot_h)
        if self.title:
            font.draw(surf, self.title, 8, 8, S.AMBER, 1)
        if self.subtitle:
            font.draw(surf, self.subtitle, S.WIDTH - 8, 8, S.HUD_MUTED, 1, "right")
        # a tiny "film" caption keeps the staged shots readable as cutscenes
        font.draw(surf, "ЭХО-7 · ЗАПИСЬ СМОТРИТЕЛЯ", S.WIDTH // 2, 17, S.STEEL_DARK, 1, "center")

        surf.blit(self.scanlines, (0, 0))
        if self.line.portrait == "static" and int(self.t * 18) % 3 == 0:
            glitch = pygame.Surface((S.WIDTH, 3), pygame.SRCALPHA)
            glitch.fill((*S.CYAN, 50))
            stop_y = max(top_h + 1, S.HEIGHT - bot_h - 1)
            surf.blit(glitch, (0, random.randrange(top_h, stop_y)))

        draw_dialogue_box(
            surf, self.line, self.revealed, self.t,
            index=self.index, total=len(self.lines), bottom_h=bot_h,
        )
        if self.flash_t > 0:
            alpha = int(70 * (self.flash_t / 0.16))
            overlay = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            overlay.fill((*S.WHITE, alpha))
            surf.blit(overlay, (0, 0))


# ---------------------------------------------------------------------------
# Gameplay
# ---------------------------------------------------------------------------

class PlayScene(Scene):
    def __init__(self, app, level: LevelConfig):
        super().__init__(app)
        self.level = level
        # Night watches use a calm, dark backdrop so meteors, ships, bullets
        # and pickups stay the brightest and most readable objects on screen.
        self.sky = art.build_sky(level.accent, seed=40 + level.index, watch=True)
        self.planet = art.dim_sprite(art.planet_sprite(32), 0.78)
        self.colony = art.build_colony()
        self.beam = art.build_beam()
        self.relay = art.dim_sprite(art.build_orbital_station(level.accent), 0.60)
        self.relay_y = int((60 + (level.index * 5) % 12) * S.WORLD_SCALE)
        twinkle_rng = random.Random(420 + level.index)
        self.colony_lights = [
            (twinkle_rng.randrange(10, S.WIDTH - 10), S.HEIGHT - 26 + twinkle_rng.randrange(0, 9),
             twinkle_rng.uniform(0, math.tau), twinkle_rng.choice((S.AMBER, S.CYAN, S.WHITE)))
            for _ in range(16)
        ]
        dust_rng = random.Random(710 + level.index)
        self.fg_dust = [
            [dust_rng.uniform(0, S.WIDTH), dust_rng.uniform(0, S.HEIGHT),
             dust_rng.uniform(12, 34) * S.WORLD_SCALE, dust_rng.uniform(0.3, 0.8)]
            for _ in range(10)
        ]
        self.stars = Starfield(seed=60 + level.index, density=level.stars * 0.72)
        # Comets look like projectiles in the middle of a firefight; keep them
        # for menus and cutscenes, not for active watches.
        self.stars.comets = []
        # No out-of-focus haze or fake foreground geometry in the playfield:
        # both made moving objects harder to track in the night watches.
        self.far_haze = None
        # Gentle shadow crush: the watch sky is already calm, so a heavy
        # punch would crush it to flat black and lose the colour families.
        self.punch = 18 if level.index == 12 else 16
        self.bloom = 62
        self.score_shown = 0.0
        self.fx = Fx()
        ship = progression.ship_stats(app.progress)
        self.player = Player(
            weapon=progression.active_weapon(app.progress),
            fire_rate_mult=ship["fire_rate_mult"],
            bullet_speed_mult=ship["bullet_speed_mult"],
            dash_cooldown_mult=ship["dash_cd_mult"],
            shield_cap=ship["shield_cap"],
            start_shield=ship["start_shield"],
        )
        # Armor adds directly to this watch's base hull; LEVELS stays untouched.
        self.player.max_hull = level.player_hull + ship["armor_bonus"]
        self.player.hull = self.player.max_hull
        self.spawner = Spawner(level)
        self.bullets: list[Bullet] = []
        self.meteors: list[Meteor] = []
        self.enemies: list = []
        self.pickups: list[Pickup] = []
        self.hazards: list[BeamHazard] = []
        self.boss = None
        self.boss_warn = 0.0
        self.boss_cleared = False
        self._boss_phase = 1
        # Boss cutscene state.  The fight does not start until the last line
        # has been read (or skipped), so the Shepherd gets a proper entrance.
        self.boss_intro_lines: list[story.Line] = []
        self.boss_intro_index = 0
        self.boss_intro_reveal = 0.0
        self.boss_intro_hold = 0.0
        # Live radio keeps the story present between cutscenes.
        self.play_t = 0.0
        radio_lines = list(story.RADIO.get(level.index, ()))
        radio_cues = [
            (time, text, "sova")
            for time, text in zip((2.0, level.duration * 0.45, level.duration * 0.8), radio_lines)
        ]
        for frac, text in story.SHEPHERD_INTRUSIONS.get(level.index, ()):
            radio_cues.append((level.duration * frac, text, "shepherd"))
        radio_cues.sort(key=lambda cue: cue[0])
        self.radio_cues = radio_cues
        self.radio_cue_index = 0
        self.colony_max = level.colony_hull
        self.colony_hull = self.colony_max
        self.score = 0
        self.shards = 0
        self.sparks = 0
        self._watch_bonus_awarded = False
        self._boss_sparks_awarded = False
        self._sparks_banked = False
        self.kills = 0
        self.combo = 0
        self.combo_t = 0.0
        self.best_combo = 1
        self.state = "title"
        self.state_t = 0.0
        self.paused = False
        self.radio_line: tuple[str, str] | None = None
        self.radio_t = 0.0
        self.radio_queue: list[tuple[str, str]] = []
        self.finale_t = 0.0
        self.finish_reason = ""
        self.shots = 0
        self.hits_taken = 0
        self.triple_obtained = False
        self.started_at = pygame.time.get_ticks()
        self.clear_t = 0.0
        self.debug_no_spawn = False
        self.world = pygame.Surface((S.WIDTH, S.HEIGHT), 0, 32)
        self.top_shade = pygame.Surface((S.WIDTH, 46), pygame.SRCALPHA)
        for y in range(46):
            pygame.draw.line(self.top_shade, (0, 0, 0, int(140 * (1 - y / 46))), (0, y), (S.WIDTH, y))
        self.bottom_shade = pygame.Surface((S.WIDTH, 34), pygame.SRCALPHA)
        for y in range(34):
            pygame.draw.line(self.bottom_shade, (0, 0, 0, int(130 * (y / 34))), (0, y), (S.WIDTH, y))

    # -- context API used by entities ----------------------------------
    @property
    def difficulty(self) -> float:
        return self.level.tier

    def sfx(self, name: str, volume: float = 0.55) -> None:
        self.app.audio.play(name, volume)

    def radio(self, text: str, who: str = "sova", duration: float | None = None) -> None:
        if self.radio_line is not None:
            self.radio_queue.append((text, who))
            return
        self.radio_line = (text, who)
        self.radio_t = duration or max(2.2, len(text) * 0.055)

    def spawn_meteor(self, x, size="medium", speed=None, drift=None) -> None:
        if speed is None:
            speed = random.uniform(44, 64) * S.WORLD_SCALE * self.level.speed
        if drift is None:
            drift = random.uniform(-12, 12)
        self.meteors.append(Meteor(x, size, speed=speed, drift=drift))

    def spawn_enemy(self, kind: str, x: float, y: float | None = None,
                    elite: str | None = None) -> None:
        enemy = make_enemy(kind, x, self.level.tier, elite=elite)
        if y is not None:
            enemy.pos.y = y
        self.enemies.append(enemy)
        # incoming-warp telegraph so spawns never feel like unfair pop-ins
        sy = y if y is not None else 8.0
        ring_color = S.AMBER if getattr(enemy, "elite", None) else S.MAGENTA
        self.fx.rings.append(Ring(x, sy, 16, 0.35, ring_color, 1))
        self.fx.spark(x, sy, ring_color, 3, 34, 0.22, 1)

    def spawn_boss(self, kind: str) -> None:
        self.boss = Harvester() if kind == "harvester" else Shepherd()
        self.boss_warn = 0.0
        self._boss_phase = 1
        self.sfx("warning")
        self.app.audio.music("boss")
        self.boss_intro_lines = list(story.BOSS_INTROS.get(kind, story.BOSS_LINES.get(kind, ())))
        self.boss_intro_index = 0
        self.boss_intro_reveal = 0.0
        self.boss_intro_hold = 0.0
        self.state = "boss_intro"
        self.state_t = 0.0
        self.fx.flash = max(self.fx.flash, 0.7)
        self.fx.flash_color = S.MAGENTA if kind == "shepherd" else S.RED

    def spawn_hazard(self, x: float, warn: float = 1.0, active: float = 1.2) -> None:
        self.hazards.append(BeamHazard(x, warn, active))

    # -- boss cutscene -------------------------------------------------
    def _boss_intro_line(self) -> story.Line | None:
        if not self.boss_intro_lines:
            return None
        return self.boss_intro_lines[min(self.boss_intro_index, len(self.boss_intro_lines) - 1)]

    def update_boss_intro(self, dt: float) -> None:
        line = self._boss_intro_line()
        if line is None:
            self.finish_boss_intro()
            return
        # The boss keeps descending while it talks: the cutscene is also the
        # entrance animation, so the fight starts with it already on screen.
        if self.boss is not None:
            target = 100 if self.boss.kind == "harvester" else 123
            self.boss.pos.y += (target - self.boss.pos.y) * min(1.0, dt * 1.6)
            self.boss.t += dt
            self.boss.flash = max(0.0, self.boss.flash - dt)
        before = int(self.boss_intro_reveal)
        self.boss_intro_reveal = min(len(line.text), self.boss_intro_reveal + dt * 40.0)
        if int(self.boss_intro_reveal) // 3 != before // 3:
            self.sfx("type", 0.4)
        if self.boss_intro_reveal >= len(line.text):
            self.boss_intro_hold += dt
            if self.boss_intro_hold > 1.6 + min(2.2, len(line.text) * 0.02):
                self.advance_boss_intro()

    def advance_boss_intro(self) -> None:
        line = self._boss_intro_line()
        if line is not None and self.boss_intro_reveal < len(line.text):
            self.boss_intro_reveal = float(len(line.text))
            return
        if self.boss_intro_index + 1 >= len(self.boss_intro_lines):
            self.finish_boss_intro()
            return
        self.boss_intro_index += 1
        self.boss_intro_reveal = 0.0
        self.boss_intro_hold = 0.0
        self.fx.flash = max(self.fx.flash, 0.3)
        self.sfx("ui")

    def finish_boss_intro(self) -> None:
        self.boss_intro_lines = []
        self.boss_intro_index = 0
        self.boss_intro_reveal = 0.0
        self.boss_intro_hold = 0.0
        if self.boss is not None:
            self.boss.entering = False
            self.boss.pos.y = 100 if self.boss.kind == "harvester" else 123
        self.boss_warn = 2.4
        self.state = "play"
        self.state_t = 0.0
        self.fx.flash = max(self.fx.flash, 0.35)

    def update_radio_cues(self, dt: float) -> None:
        self.play_t += dt
        while self.radio_cue_index < len(self.radio_cues):
            cue_time, text, who = self.radio_cues[self.radio_cue_index]
            if self.play_t < cue_time:
                break
            self.radio_cue_index += 1
            self.radio(text, who)

    def enemy_bullet(self, x, y, vx, vy, damage=8) -> None:
        hostile = sum(1 for b in self.bullets if not b.friendly)
        if hostile >= S.MAX_ENEMY_BULLETS:
            return
        self.bullets.append(Bullet(x, y, vx, vy, friendly=False, damage=damage, radius=2))

    def drop_pickup(self, x, y, kind: str) -> None:
        self.pickups.append(Pickup(x, y, kind))

    def drop_shard(self, x, y) -> None:
        self.pickups.append(Pickup(x, y, "shard"))

    def on_player_hit(self) -> None:
        self.combo = 0
        self.combo_t = 0.0
        self.hits_taken += 1
        self.fx.shake.add(0.45)
        self.sfx("hurt")

    # -- scoring -------------------------------------------------------
    @property
    def multiplier(self) -> int:
        if self.combo_t <= 0:
            return 1
        return min(S.COMBO_MAX, 1 + self.combo // S.COMBO_STEP)

    def add_kill(self, base_score: int, x: float, y: float, color=S.AMBER) -> None:
        self.kills += 1
        self.combo += 1
        self.combo_t = S.COMBO_WINDOW
        self.best_combo = max(self.best_combo, self.multiplier)
        gained = base_score * self.multiplier
        self.score += gained
        if self.multiplier > 1 or base_score >= 60:
            self.fx.floater(x, y - 6, f"+{gained}", color, 0.7, 1)

    def add_sparks(self, amount: int, x: float | None = None,
                   y: float | None = None, show: bool = False) -> None:
        amount = max(0, int(amount or 0))
        if amount <= 0:
            return
        self.sparks += amount
        if show and x is not None and y is not None:
            self.fx.floater(x, y - 8, f"+{amount} ИСКР", S.CYAN, 0.8, 1)

    def kill_meteor(self, m: Meteor) -> None:
        explosion_burst(self.fx, m.pos.x, m.pos.y, m.size)
        self.sfx("explode", 0.45)
        self.add_kill(m.score, m.pos.x, m.pos.y, S.AMBER)
        self.add_sparks({"small": 1, "medium": 2, "large": 4}.get(m.size, 0))
        if m.size == "large":
            for dx in (-9, 9):
                child = Meteor(m.pos.x + dx, "medium", speed=random.uniform(56, 80) * S.WORLD_SCALE, drift=dx * 0.8 * S.WORLD_SCALE)
                child.pos.y = m.pos.y
                self.meteors.append(child)
        elif m.size == "medium" and random.random() < 0.35:
            child = Meteor(m.pos.x, "small", speed=random.uniform(70, 95) * S.WORLD_SCALE, drift=random.uniform(-16, 16) * S.WORLD_SCALE)
            child.pos.y = m.pos.y
            self.meteors.append(child)

    def _spawn_split_fragments(self, e) -> None:
        live = sum(
            1 for other in self.enemies
            if getattr(other, "kind", None) == "fragment"
            and getattr(other, "alive", True)
        )
        slots = max(0, S.MAX_FRAGMENTS - live)
        for dx, drift in ((-10.0, -45.0), (10.0, 45.0)):
            if slots <= 0:
                break
            fragment = Fragment(e.pos.x + dx, e.pos.y, drift=drift)
            self.enemies.append(fragment)
            self.fx.spark(fragment.pos.x, fragment.pos.y, S.CYAN, 3, 60, 0.18, 1)
            slots -= 1

    def kill_enemy(self, e) -> None:
        if hasattr(e, "alive"):
            e.alive = False
        if getattr(e, "elite", None) and not getattr(e, "_elite_score_applied", False):
            e.score = int(round(e.score * 1.5))
            e._elite_score_applied = True
        self.fx.explosion(e.pos.x, e.pos.y, S.MAGENTA, 1.0, 0.32)
        self.fx.smoke(e.pos.x, e.pos.y, 3, S.STEEL_DARK, 16, 0.8)
        self.fx.debris(e.pos.x, e.pos.y, S.MAGENTA, 7, 95)
        self.fx.impact(e.pos.x, e.pos.y, S.AMBER, 0.9, 0.14)
        self.sfx("explode", 0.5)
        self.add_kill(e.score, e.pos.x, e.pos.y, S.MAGENTA)
        reward = {
            "seeker": 2,
            "herald": 4,
            "ram": 3,
            "fragment": 1,
        }.get(getattr(e, "kind", ""), 0)
        if getattr(e, "elite", None):
            reward += 3
        self.add_sparks(reward)
        if (
            getattr(e, "elite", None) == "splitter"
            and getattr(e, "kind", None) in ("seeker", "herald")
        ):
            self._spawn_split_fragments(e)
        e.drop(self)
        if (
            getattr(e, "kind", None) != "fragment"
            and self.level.index >= 10
            and not self.triple_obtained
            and self.kills >= S.TRIPLE_PITY_KILLS
            and not any(p.kind == "triple" for p in self.pickups)
        ):
            self.drop_pickup(e.pos.x, e.pos.y, "triple")

    def boss_defeated(self, b) -> None:
        self.score += b.score
        self.boss_cleared = True
        self.fx.explosion(b.pos.x, b.pos.y, S.MAGENTA, 2.4, 0.9)
        self.fx.explosion(b.pos.x - 34, b.pos.y + 14, S.AMBER, 1.3, 0.3)
        self.fx.explosion(b.pos.x + 38, b.pos.y - 10, S.CYAN, 1.2, 0.3)
        self.fx.debris(b.pos.x, b.pos.y, S.MAGENTA, 22, 170)
        self.fx.debris(b.pos.x, b.pos.y, S.AMBER, 12, 130)
        self.fx.rings.append(Ring(b.pos.x, b.pos.y, 130, 0.9, S.MAGENTA, 3))
        self.fx.rings.append(Ring(b.pos.x, b.pos.y, 88, 0.65, S.WHITE, 2))
        self.fx.impact(b.pos.x, b.pos.y, S.MAGENTA, 1.4, 0.25)
        self.fx.flash = 0.8
        self.sfx("explode_big")
        if not self._boss_sparks_awarded:
            self._boss_sparks_awarded = True
            boss_kind = getattr(b, "kind", "")
            self.add_sparks(60 if boss_kind == "harvester" else 100,
                            b.pos.x, b.pos.y, show=True)
        self.boss = None
        self.boss_warn = 0.0
        self.hazards.clear()
        self.bullets.clear()
        self.enemies.clear()
        # A boss is a vault of stolen names: it releases three shards at once.
        self.shards += 3
        self.score += 300
        self.fx.shard_burst(b.pos.x, b.pos.y)
        self.fx.floater(b.pos.x, b.pos.y - 8, "+3 ОСКОЛКА ПАМЯТИ", S.MAGENTA, 1.8, 1, -10)
        self.finale_t = 1.9
        self.state = "boss_dying"
        self.state_t = 0.0
        self.radio("СИГНАЛ ПРОПАЛ. ОН ОТПУСТИЛ ТРИ ИМЕНИ. Я ИХ ПОМНЮ.", "sova", 3.4)

    def meteor_impact(self, x: float) -> None:
        self.colony_hull -= S.COLONY_DAMAGE_METEOR
        self.fx.explosion(x, S.GROUND_Y - 4, S.RED, 1.0, 0.45)
        self.fx.smoke(x, S.GROUND_Y - 6, 4, S.STEEL_DARK, 20, 1.2)
        self.sfx("explode_big", 0.4)
        if self.colony_hull <= 0:
            self.colony_hull = 0
            self.finish_reason = "colony"
            self.state = "dying"
            self.state_t = 0.0

    # -- lifecycle -----------------------------------------------------
    def on_enter(self) -> None:
        self.app.audio.music("boss" if self.level.boss and self.boss else "space")
        self._sync_cursor()

    def on_exit(self) -> None:
        self.app.set_cursor_visible(True)

    def wants_cursor_hidden(self) -> bool:
        """The OS cursor is hidden only during active, unpaused combat."""
        return self.state == "play" and not self.paused

    def _sync_cursor(self) -> None:
        self.app.set_cursor_visible(not self.wants_cursor_hidden())

    def aim_target(self) -> pygame.Vector2 | None:
        """Cursor position in canvas space during active combat, else None."""
        if self.state != "play" or self.paused:
            return None
        pos = self.app.mouse_canvas(clamp=True)
        if pos is None:
            return None
        return pygame.Vector2(pos[0], pos[1])

    def aim_vector(self) -> pygame.Vector2:
        """Unit vector from the ship to the cursor, fallback straight up."""
        target = self.aim_target()
        if target is None:
            return pygame.Vector2(0, -1)
        delta = target - self.player.pos
        if delta.length() < 7.0:
            return pygame.Vector2(0, -1)
        return delta.normalize()

    def _mouse_fire(self) -> bool:
        if self.state != "play" or self.paused:
            return False
        try:
            return bool(pygame.mouse.get_pressed()[0])
        except (pygame.error, AttributeError, TypeError):
            return False

    def _switch_weapon(self, weapon_id: str) -> bool:
        """Switch to an owned weapon during active combat, keeping timers."""
        owned = progression.owned_weapons(self.app.progress)
        spec = progression.WEAPONS.get(weapon_id)
        if spec is None or weapon_id not in owned:
            return False
        if self.player.weapon == weapon_id:
            return False
        self.player.weapon = weapon_id
        self.player.fire_t = max(self.player.fire_t, 0.10)
        # rapid_t / triple_t deliberately survive the switch; the saved
        # active_weapon only selects the starter weapon of future watches.
        self.sfx("ui")
        return True

    def handle_event(self, event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        hotkeys = (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4)
        if (
            self.state == "play"
            and not self.paused
            and self.player.alive
            and event.key in hotkeys
        ):
            weapon_id = progression.WEAPON_ORDER[hotkeys.index(event.key)]
            self._switch_weapon(weapon_id)
            self._sync_cursor()
            return
        if self.state == "boss_intro":
            if event.key in (pygame.K_ESCAPE,):
                self.finish_boss_intro()
            elif event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_z):
                self.advance_boss_intro()
            self._sync_cursor()
            return
        if event.key in (pygame.K_ESCAPE, pygame.K_p):
            if self.state in ("play", "title", "boss_warning"):
                self.paused = not self.paused
                self.sfx("ui_big")
                self._sync_cursor()
            return
        if self.state == "title" and event.key in (pygame.K_SPACE, pygame.K_RETURN):
            self.state = "play"
            self.state_t = 0.0
            self._sync_cursor()
            return
        if self.paused and event.key == pygame.K_q:
            self.app.quit_to_menu()
            return
        self._sync_cursor()

    def build_keys(self) -> dict:
        held = self.app.held
        return {
            "left": bool(held & {pygame.K_LEFT, pygame.K_a}),
            "right": bool(held & {pygame.K_RIGHT, pygame.K_d}),
            "up": bool(held & {pygame.K_UP, pygame.K_w}),
            "down": bool(held & {pygame.K_DOWN, pygame.K_s}),
            "fire": bool(held & {pygame.K_SPACE, pygame.K_z}) or self._mouse_fire(),
            "focus": bool(held & {pygame.K_LCTRL, pygame.K_RCTRL, pygame.K_x}),
            "dash": bool(held & {pygame.K_LSHIFT, pygame.K_RSHIFT}),
        }

    def _enter_cleared(self) -> None:
        if self.state == "cleared":
            return
        self.state = "cleared"
        self.clear_t = 0.0
        if not self._watch_bonus_awarded:
            self._watch_bonus_awarded = True
            self.add_sparks(10 + 2 * self.level.index)

    def update(self, dt: float) -> None:
        super().update(dt)
        self._sync_cursor()
        self.stars.update(dt, 0.55)
        if self.paused:
            return
        self.state_t += dt
        self.fx.update(dt)
        self.boss_warn = max(0.0, self.boss_warn - dt)
        # Score odometer eases toward the real value (HUD micro-animation).
        self.score_shown += (self.score - self.score_shown) * min(1.0, dt * 9.0)
        if abs(self.score - self.score_shown) < 0.6:
            self.score_shown = float(self.score)

        if self.state == "title":
            if self.state_t > 2.6:
                self.state = "play"
                self.state_t = 0.0
            return
        if self.state == "boss_intro":
            self.update_boss_intro(dt)
            return
        if self.state in ("dying", "boss_dying"):
            self.update_finale(dt)
            return
        if self.state == "cleared":
            self.clear_t += dt
            self.update_bullets(dt)
            if self.clear_t > 1.7:
                self.state = "done"
                self.app.finish_watch(self)
            return
        if self.state == "done":
            return

        # state == play
        self.update_radio_cues(dt)
        keys = self.build_keys()
        self.player.update(dt, keys, self, self.aim_vector())
        if not self.player.alive:
            self.finish_reason = "hull"
            self.state = "dying"
            self.state_t = 0.0
            self.fx.explosion(self.player.pos.x, self.player.pos.y, S.CYAN, 2.0, 0.8)
            self.sfx("explode_big")
            return

        if not self.debug_no_spawn:
            self.spawner.update(dt, self, self.boss is not None)

        self.update_bullets(dt)
        self.update_meteors(dt)
        self.update_enemies(dt)
        self.update_boss(dt)
        self.update_pickups(dt)
        for hz in self.hazards:
            hz.update(dt, self)
        self.hazards = [h for h in self.hazards if h.alive]
        self.collide()
        self.cleanup()

        if self.combo_t > 0:
            self.combo_t -= dt
            if self.combo_t <= 0:
                self.combo = 0
        if self.radio_t > 0:
            self.radio_t -= dt
            if self.radio_t <= 0:
                self.radio_line = None
                if self.radio_queue:
                    text, who = self.radio_queue.pop(0)
                    self.radio_line = (text, who)
                    self.radio_t = max(2.2, len(text) * 0.055)

        if self.state != "play":
            return

        # completion conditions
        if not self.level.boss:
            if self.spawner.stopped and not self.enemies and not self.meteors:
                self._enter_cleared()
                self.sfx("ui_big")
        else:
            if self.spawner.boss_spawned and self.boss is None and self.state == "play" and self.finale_t <= 0:
                # boss defeated path handled above; fallback
                pass
        if self.finish_reason == "colony":
            return

    def update_finale(self, dt: float) -> None:
        self.player.invuln = 99
        if self.state_t < 0.05:
            pass
        if self.state == "dying":
            if self.state_t > 1.1:
                self.state = "done"
                self.app.game_over(self.finish_reason, self.snapshot())
            return
        # boss death spectacle
        if self.finale_t > 0:
            self.finale_t -= dt
            if random.random() < dt * 9:
                x = random.uniform(40, S.WIDTH - 40)
                y = random.uniform(24, 120)
                self.fx.explosion(x, y, random.choice((S.AMBER, S.MAGENTA, S.WHITE)), 0.9, 0.25)
                self.sfx("explode", 0.35)
            if self.finale_t <= 0:
                self._enter_cleared()

    def _explode_plasma(self, x: float, y: float, radius: float | None = None,
                        damage: int | None = None) -> None:
        """Radial plasma blast: hits each live target at most once per burst.

        Lists are snapshotted before damage so children spawned by a shattered
        meteor are not also hit by the same explosion.
        """
        radius = float(36 if radius is None else radius)
        damage = int(2 if damage is None else damage)
        center = pygame.Vector2(x, y)
        r2 = radius * radius
        meteors = [m for m in self.meteors if m.alive]
        enemies = [e for e in self.enemies if e.alive]
        boss = self.boss if self.boss is not None and getattr(self.boss, "alive", True) else None
        hit_meteors = [m for m in meteors if (m.pos - center).length_squared() <= r2]
        hit_enemies = [e for e in enemies if (e.pos - center).length_squared() <= r2]
        hit_boss = None
        if boss is not None:
            # Bosses use their larger hull radius just like ordinary hits.
            if (boss.pos - center).length_squared() <= (radius + boss.radius) ** 2:
                hit_boss = boss
        for m in hit_meteors:
            if m.alive:
                m.damage(damage, self)
        for e in hit_enemies:
            if e.alive:
                e.damage(damage, self)
        if hit_boss is not None and hit_boss.alive and self.boss is hit_boss:
            hit_boss.damage(damage, self)
        # Cyan-white visual: expanding shock rings, hot sparks and a core flash.
        self.fx.rings.append(Ring(x, y, max(8, int(radius)), 0.34, S.CYAN, 2))
        self.fx.rings.append(Ring(x, y, max(5, int(radius * 0.55)), 0.22, S.WHITE, 1))
        self.fx.spark(x, y, S.WHITE, 6, 150, 0.22, 1)
        self.fx.spark(x, y, S.CYAN, 10, 110, 0.36, 2)
        self.fx.impact(x, y, S.CYAN, 0.9, 0.10)
        self.fx.flash = max(self.fx.flash, 0.07)
        self.sfx("explode", 0.45)

    def update_bullets(self, dt: float) -> None:
        for b in self.bullets:
            # A plasma slug detonated on contact is already dead; never run
            # its life timer again (that would detonate it a second time).
            if not b.alive:
                continue
            b.update(dt)
            if not b.alive and b.kind == "plasma" and b.expired:
                self._explode_plasma(b.pos.x, b.pos.y, b.splash_radius, b.damage)
        self.bullets = [b for b in self.bullets if b.alive]

    def update_meteors(self, dt: float) -> None:
        for m in self.meteors:
            m.update(dt, self)
        self.meteors = [m for m in self.meteors if m.alive]

    def update_enemies(self, dt: float) -> None:
        for e in self.enemies:
            if not e.alive:
                continue
            e.update(dt, self)
            if e.alive and e.pos.y > S.GROUND_Y - 2:
                e.alive = False
                self.colony_hull -= S.COLONY_DAMAGE_ENEMY
                self.fx.explosion(e.pos.x, S.GROUND_Y - 6, S.RED, 1.0, 0.4)
                self.sfx("explode_big", 0.35)
                if self.colony_hull <= 0:
                    self.colony_hull = 0
                    self.finish_reason = "colony"
                    self.state = "dying"
                    self.state_t = 0.0
        self.enemies = [e for e in self.enemies if e.alive]

    def update_boss(self, dt: float) -> None:
        if self.boss is None:
            return
        self.boss.update(dt, self)
        if self.boss is not None and self.boss.phase != self._boss_phase:
            self._boss_phase = self.boss.phase
            entry = story.PHASE_LINES.get(self.boss.kind, {}).get(self.boss.phase)
            if entry:
                self.radio(entry, "sova", 3.0)
            self.sfx("boss_phase")

    def update_pickups(self, dt: float) -> None:
        for p in self.pickups:
            p.update(dt, self)
        self.pickups = [p for p in self.pickups if p.alive]

    def collide(self) -> None:
        player = self.player
        px, py = player.pos

        # player bullets
        for b in list(self.bullets):
            if not b.friendly or not b.alive:
                continue
            bx, by = b.pos
            targets: list[tuple[str, object]] = []
            targets.extend(("meteor", m) for m in self.meteors if m.alive)
            targets.extend(("enemy", e) for e in self.enemies if e.alive)
            if self.boss is not None and getattr(self.boss, "alive", True):
                targets.append(("boss", self.boss))
            if b.kind == "plasma":
                # First contact detonates the blob; it never deals direct
                # damage.  Leaving the canvas is handled in Bullet.update.
                for kind, target in targets:
                    if (target.pos - b.pos).length_squared() <= (target.radius + b.radius) ** 2:
                        b.alive = False
                        self._explode_plasma(b.pos.x, b.pos.y, b.splash_radius, b.damage)
                        break
                continue
            for kind, target in targets:
                if not b.alive:
                    break
                if id(target) in b.hit_ids:
                    continue
                if not getattr(target, "alive", True):
                    continue
                if kind == "boss" and self.boss is not target:
                    continue
                if (target.pos - b.pos).length_squared() > (target.radius + b.radius) ** 2:
                    continue
                b.hit_ids.add(id(target))
                target.damage(b.damage, self)
                if kind == "meteor":
                    self.fx.impact(bx, by, S.AMBER, 0.55, 0.05)
                elif kind == "enemy":
                    self.fx.impact(bx, by, S.MAGENTA, 0.6, 0.06)
                else:
                    self.fx.impact(bx, by, S.MAGENTA, 0.75, 0.08)
                # pierce counts extra targets after the first: 0 dies on hit,
                # 2 survives two hits and dies on the third.
                b.pierce -= 1
                if b.pierce < 0:
                    b.alive = False

        # enemy bullets
        for b in self.bullets:
            if b.friendly or not b.alive:
                continue
            if (player.pos - b.pos).length_squared() <= (6 + b.radius) ** 2:
                if player.hit(b.damage):
                    self.on_player_hit()
                self.fx.impact(b.pos.x, b.pos.y, S.MAGENTA, 1.0, 0.16)
                b.alive = False

        # contact with meteors
        for m in self.meteors:
            if not m.alive:
                continue
            if (player.pos - m.pos).length_squared() <= (m.radius + 6) ** 2:
                if player.hit(12):
                    self.on_player_hit()
                m.alive = False
                self.fx.explosion(m.pos.x, m.pos.y, S.AMBER, 0.8, 0.3)
                self.sfx("explode", 0.4)

        # contact with enemies
        for e in self.enemies:
            if not e.alive:
                continue
            if (player.pos - e.pos).length_squared() <= (e.radius + 7) ** 2:
                if player.hit(e.contact_damage):
                    self.on_player_hit()
                e.alive = False
                self.fx.explosion(e.pos.x, e.pos.y, S.MAGENTA, 0.9, 0.35)
                self.sfx("explode", 0.5)

        # boss contact
        if self.boss is not None:
            if (player.pos - self.boss.pos).length_squared() <= (self.boss.radius + 7) ** 2:
                if player.hit(self.boss.contact_damage):
                    self.on_player_hit()

        # pickups
        for p in self.pickups:
            if not p.alive:
                continue
            if (player.pos - p.pos).length_squared() <= (p.radius + 7) ** 2:
                p.alive = False
                if p.kind == "shard":
                    self.shards += 1
                    self.score += 150
                    self.fx.shard_burst(p.pos.x, p.pos.y)
                    self.sfx("shard")
                    self.radio("ОСКОЛОК ПАМЯТИ. ОН БЫЛ ЧЕЙ-ТО.", "sova", 2.2)
                else:
                    player.add_powerup(p.kind)
                    if p.kind == "triple":
                        self.triple_obtained = True
                    label = {
                        "repair": "РЕМОНТ",
                        "rapid": "СКОРОСТРЕЛ",
                        "triple": "ТРИ ЛУЧА",
                        "shield": "ЩИТ",
                    }.get(p.kind, p.kind)
                    self.fx.floater(p.pos.x, p.pos.y - 6, label, S.GREEN, 0.9, 1)
                    self.sfx("pickup")

    def cleanup(self) -> None:
        self.bullets = [b for b in self.bullets if b.alive]
        self.meteors = [m for m in self.meteors if m.alive]
        self.enemies = [e for e in self.enemies if e.alive]
        self.pickups = [p for p in self.pickups if p.alive]

    def snapshot(self) -> dict:
        return {
            "watch": self.level.index,
            "score": self.score,
            "kills": self.kills,
            "shards": self.shards,
            "best_combo": self.best_combo,
            "colony": self.colony_hull,
            "boss_cleared": self.boss_cleared,
            "sparks": self.sparks,
        }

    # -- drawing -------------------------------------------------------
    def draw(self, surf: pygame.Surface) -> None:
        world = self.world
        world.fill(S.VOID)
        parallax = (self.player.pos.x - S.WIDTH / 2)
        relay_x = 350 + (self.level.index * 23) % 48 - parallax * 0.018 + math.sin(self.t * 0.23) * 4
        draw_background(
            world, self.sky, self.planet, self.colony, self.beam, self.t,
            int(548 - parallax * 0.03), 70, 112,
            relay=self.relay, relay_x=relay_x, relay_y=self.relay_y,
            relay_accent=self.level.accent,
        )
        # twinkling colony windows
        for lx, ly, phase, col in self.colony_lights:
            if math.sin(self.t * 1.8 + phase) > 0.35:
                world.fill(col, (int(lx), int(ly), 1, 1))
        # Free of background haze and shafts: the watch sky stays calm so
        # gameplay objects read instantly.  Only the sparse starfield remains.
        self.stars.draw(world, self.t)
        # slow foreground dust drifting past the camera
        for d in self.fg_dust:
            d[1] += d[2] * 0.016
            if d[1] > S.HEIGHT:
                d[1] = -2
            px, py = int(d[0] - parallax * 0.05) % S.WIDTH, int(d[1] + 43)
            if 0 <= py < S.HEIGHT - self.colony.get_height():
                world.fill(S.STEEL_DARK, (px, py, 1, 1))
        for p in self.pickups:
            p.draw(world)
        # The boss sits behind the falling meteors: a smaller sprite plus this
        # draw order means debris never disappears behind its petals.
        if self.boss is not None:
            self.boss.draw(world)
        for m in self.meteors:
            m.draw(world)
        for e in self.enemies:
            e.draw(world)
        for hz in self.hazards:
            hz.draw(world)
        for b in self.bullets:
            b.draw(world)
        self.player.draw(world)
        self.fx.draw(world)
        # No foreground silhouette during active play: it competed with
        # meteors and enemies near the lower corners.  Menus and cutscenes
        # still use it for framing.
        ox, oy = self.fx.shake.offset
        surf.fill(S.VOID)
        surf.blit(world, (ox, oy))
        surf.blit(self.top_shade, (0, 0))
        surf.blit(self.bottom_shade, (0, S.HEIGHT - 34))
        if self.wants_cursor_hidden():
            target = self.aim_target()
            if target is not None:
                art.draw_crosshair(surf, target.x, target.y, self.t, S.CYAN)
        if self.state == "boss_intro":
            self.draw_boss_intro(surf)
            return
        self.draw_hud(surf)
        self.fx.draw_flash(surf)
        if self.boss_warn > 0:
            self.draw_boss_warning(surf)
        if self.state == "title":
            self.draw_title_card(surf)
        if self.state == "cleared":
            self.draw_clear_card(surf)
        if self.paused:
            self.draw_pause(surf)
        if (
            self.player.alive
            and self.state == "play"
            and self.player.hull <= self.player.max_hull * 0.30
        ):
            a = int(34 + 24 * math.sin(self.t * 6))
            edge = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            for i, depth in enumerate((1, 3, 6, 10)):
                alpha = max(0, int(a * (1.0 - i * 0.24)))
                if alpha > 0:
                    pygame.draw.rect(edge, (*S.RED, alpha), (0, 0, S.WIDTH, S.HEIGHT), depth)
            surf.blit(edge, (0, 0))

    def draw_hud(self, surf: pygame.Surface) -> None:
        hull_ratio = self.player.hull / self.player.max_hull
        # left status plate
        hull_crit = hull_ratio <= 0.3
        border_l = S.RED_DIM if hull_crit and int(self.t * 6) % 2 == 0 else S.CYAN_DARK
        chamfer_panel(surf, (3, 3, 118, 45), S.VOID, 206, border_l, 3, S.CYAN_DIM)

        # hull
        font.draw(surf, "КОРПУС", 8, 5, S.HUD_MUTED, 1)
        col = S.GREEN if hull_ratio > 0.55 else (S.AMBER if hull_ratio > 0.28 else S.RED)
        segmented_bar(surf, 8, 13, 70, 4, hull_ratio, col, 10, S.CYAN_DARK)
        # shield pips (linked to the bought shield module capacity)
        shield_cap = max(1, int(getattr(self.player, "shield_cap", 2)))
        step = 8 if shield_cap <= 2 else 7
        for i in range(shield_cap):
            cx = 85 + i * step
            c = S.CYAN if i < self.player.shield else S.CYAN_DARK
            pts = [(cx, 11), (cx + 4, 13), (cx + 2, 17), (cx, 15)]
            pygame.draw.polygon(surf, c, pts)
            if i < self.player.shield:
                art.blit_glow(surf, cx + 2, 14, 7, S.CYAN, 28)

        # colony
        font.draw(surf, "КОЛОНИЯ", 8, 21, S.HUD_MUTED, 1)
        cr = self.colony_hull / self.colony_max
        ccol = S.GREEN if cr > 0.5 else (S.AMBER if cr > 0.25 else S.RED)
        segmented_bar(surf, 8, 29, 70, 4, cr, ccol, 10, S.CYAN_DARK)

        # powerups sit on the bottom row of the plate
        y = 36
        x = 8
        if self.player.rapid_t > 0:
            surf.blit(art.pickup_sprite("rapid"), (x, y))
            font.draw(surf, f"{int(self.player.rapid_t) + 1}", x + 14, y + 3, S.AMBER)
            x += 30
        if self.player.triple_t > 0:
            surf.blit(art.pickup_sprite("triple"), (x, y))
            font.draw(surf, f"{int(self.player.triple_t) + 1}", x + 14, y + 3, S.CYAN)
            x += 30

        # right score plate
        chamfer_panel(surf, (S.WIDTH - 107, 3, 104, 48), S.VOID, 210, S.CYAN_DARK, 3, S.AMBER_DIM)
        font.draw(surf, "СЧЁТ", S.WIDTH - 8, 6, S.HUD_MUTED, 1, "right")
        counting = abs(self.score - self.score_shown) > 1.0
        score_col = S.AMBER_HOT if counting else S.WHITE
        if counting:
            art.blit_glow(surf, S.WIDTH - 48, 24, 34, S.AMBER, 22)
        font.draw(surf, f"{int(round(self.score_shown)):06d}", S.WIDTH - 8, 14, score_col, 2, "right", shadow=S.INK)
        # combo
        if self.multiplier > 1:
            font.draw(surf, f"x{self.multiplier}", S.WIDTH - 8, 31, S.AMBER, 2, "right", shadow=S.INK)
            bw = int(44 * max(0.0, self.combo_t / S.COMBO_WINDOW))
            bar(surf, S.WIDTH - 52, 45, 44, 2, max(0.0, self.combo_t / S.COMBO_WINDOW), S.AMBER, S.CYAN_DARK)
            if bw > 0:
                art.blit_glow(surf, S.WIDTH - 52 + bw, 46, 6, S.AMBER, 34)
        else:
            font.draw(surf, "x1", S.WIDTH - 8, 33, S.STEEL_DARK, 1, "right")

        # watch + shards centre header
        wl = f"ВАХТА {self.level.index}/{S.WATCH_COUNT}"
        tw = font.text_width(wl, 1)
        cx = S.WIDTH // 2
        font.draw(surf, wl, cx, 5, S.AMBER, 1, "center", shadow=S.INK)
        pygame.draw.line(surf, S.CYAN_DARK, (cx - tw // 2 - 14, 8), (cx - tw // 2 - 4, 8), 1)
        pygame.draw.line(surf, S.CYAN_DARK, (cx + tw // 2 + 4, 8), (cx + tw // 2 + 14, 8), 1)
        surf.fill(S.AMBER, (cx - tw // 2 - 16, 8, 1, 1))
        surf.fill(S.AMBER, (cx + tw // 2 + 16, 8, 1, 1))
        shard_label = f"◆ {self.shards}"
        spark_label = f"ИСКРЫ {self.sparks}"
        gap = 14
        total_w = font.text_width(shard_label, 1) + gap + font.text_width(spark_label, 1)
        sx = cx - total_w // 2
        font.draw(surf, shard_label, sx, 14, S.HUD_MAGENTA, 1, shadow=S.INK)
        font.draw(surf, spark_label, sx + font.text_width(shard_label, 1) + gap, 14,
                  S.AMBER, 1, shadow=S.INK)

        # boss bar on its own dark plate so the beacon beam never washes it out
        if self.boss is not None:
            bw = 128
            bx = cx - bw // 2
            chamfer_panel(surf, (bx - 5, 22, bw + 10, 17), S.VOID, 190, S.RED_DIM, 3, S.MAGENTA_DIM)
            font.draw(surf, self.boss.name, cx, 23, S.HUD_MAGENTA, 1, "center", shadow=S.INK)
            bar(surf, bx, 32, bw, 4, self.boss.hp / self.boss.max_hp, S.MAGENTA, S.RED_DIM)
            # bright leading edge marks current health
            hx = bx + int(bw * max(0.0, min(1.0, self.boss.hp / self.boss.max_hp)))
            surf.fill(S.WHITE, (max(bx, min(bx + bw - 1, hx)), 32, 1, 4))

        # radio ticker with a live signal equaliser
        if self.radio_line is not None:
            text, who = self.radio_line
            col = speaker_color(who)
            name = SPEAKER_NAMES.get(who, who)
            yy = S.HEIGHT - 18
            shade = pygame.Surface((S.WIDTH, 17), pygame.SRCALPHA)
            shade.fill((*S.VOID, 204))
            surf.blit(shade, (0, yy - 4))
            pygame.draw.line(surf, col, (0, yy - 4), (S.WIDTH, yy - 4))
            pygame.draw.rect(surf, col, (5, yy - 2, 2, 9))
            font.draw(surf, name, 12, yy, col, 1, shadow=S.INK)
            nx = 12 + font.text_width(name + " ", 1) + 4
            font.draw(surf, text, nx, yy, S.WHITE, 1, shadow=S.INK)
            # equaliser bars at the far right edge
            for i in range(4):
                hgt = 2 + int((math.sin(self.t * 9 + i * 1.7) * 0.5 + 0.5) * 4)
                surf.fill(col, (S.WIDTH - 20 + i * 4, yy + 6 - hgt, 2, hgt))
        if self.state == "play":
            self.draw_weapon_plate(surf)

    def draw_weapon_plate(self, surf: pygame.Surface) -> None:
        plate = pygame.Rect(3, 51, 118, 13)
        chamfer_panel(surf, plate, S.VOID, 206, S.CYAN_DARK, 2, S.CYAN_DIM)
        name = progression.weapon_name(self.player.weapon)
        font.draw(surf, f"ОРУЖИЕ: {name}", 8, 54, S.CYAN, 1, shadow=S.INK)

    def draw_boss_intro(self, surf: pygame.Surface) -> None:
        line = self._boss_intro_line()
        if line is None:
            return
        shade = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
        shade.fill((*S.VOID, 132))
        surf.blit(shade, (0, 0))
        top_h = 26
        bot_h = dialogue_bottom_height(line.text)
        letterbox(surf, top_h, bot_h)
        # red/magenta alert frame
        col = S.MAGENTA if line.portrait == "shepherd" else S.RED
        if int(self.t * 7) % 2 == 0:
            pygame.draw.rect(surf, col, (0, 0, S.WIDTH, 2))
            pygame.draw.rect(surf, col, (0, S.HEIGHT - 2, S.WIDTH, 2))
        font.draw(surf, "ПРЕДУПРЕЖДЕНИЕ", 8, 8, col, 1)
        font.draw(surf, "БОСС", S.WIDTH - 8, 8, S.HUD_MUTED, 1, "right")
        name = self.boss.name if self.boss is not None else "РОЙ"
        font.draw(surf, name, S.WIDTH / 2, 48, S.WHITE, 2, "center", shadow=S.INK)
        font.draw(surf, "ОН УЖЕ ЗДЕСЬ", S.WIDTH / 2, 68, S.STEEL, 1, "center")
        draw_dialogue_box(
            surf, line, self.boss_intro_reveal, self.t,
            index=self.boss_intro_index, total=max(1, len(self.boss_intro_lines)),
            bottom_h=bot_h,
            hint="ПРОБЕЛ — ДАЛЬШЕ   ESC — ПРОПУСТИТЬ",
        )

    def draw_boss_warning(self, surf: pygame.Surface) -> None:
        t = self.boss_warn
        if int(t * 6) % 2 == 0:
            pygame.draw.rect(surf, S.RED_DIM, (0, 0, S.WIDTH, 3))
            pygame.draw.rect(surf, S.RED_DIM, (0, S.HEIGHT - 3, S.WIDTH, 3))
        font.draw(surf, "ТРЕВОГА", S.WIDTH / 2, 112, S.HUD_RED, 3, "center", shadow=S.INK)
        name = self.boss.name if self.boss is not None else ""
        font.draw(surf, name, S.WIDTH / 2, 146, S.AMBER, 2, "center", shadow=S.INK)
        font.draw(surf, "РОЙ НАРУШИЛ ГРАНИЦУ СВЕТА", S.WIDTH / 2, 168, S.STEEL, 1, "center")

    def draw_title_card(self, surf: pygame.Surface) -> None:
        shade = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
        shade.fill((*S.VOID, 120))
        surf.blit(shade, (0, 0))
        pygame.draw.rect(surf, S.VOID, (0, 142, S.WIDTH, 80))
        pygame.draw.line(surf, S.AMBER_DIM, (0, 142), (S.WIDTH, 142))
        pygame.draw.line(surf, S.AMBER_DIM, (0, 222), (S.WIDTH, 222))
        font.draw(surf, f"ВАХТА {self.level.index}", S.WIDTH / 2, 150, S.AMBER, 1, "center")
        font.draw(surf, story.WATCH_NAMES.get(self.level.index, ""), S.WIDTH / 2, 162, S.WHITE, 3, "center", shadow=S.INK)
        font.draw(surf, story.WATCH_TAGLINES.get(self.level.index, ""), S.WIDTH / 2, 190, S.HUD_MUTED, 1, "center")
        if int(self.t * 2) % 2 == 0:
            font.draw(surf, "ПРОБЕЛ — НАЧАТЬ", S.WIDTH / 2, 206, S.CYAN_DIM, 1, "center")

    def draw_clear_card(self, surf: pygame.Surface) -> None:
        shade = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
        shade.fill((*S.VOID, 150))
        surf.blit(shade, (0, 0))
        font.draw(surf, "ВАХТА ПРОЙДЕНА", S.WIDTH / 2, 118, S.HUD_GREEN, 2, "center", shadow=S.INK)
        font.draw(surf, f"СЧЁТ {self.score:06d}", S.WIDTH / 2, 146, S.WHITE, 1, "center")
        font.draw(surf, f"ОСКОЛКИ {self.shards}   ЛУЧШЕЕ КОМБО x{self.best_combo}", S.WIDTH / 2, 164, S.STEEL, 1, "center")
        font.draw(surf, f"+{self.sparks} ИСКР", S.WIDTH / 2, 180, S.AMBER, 1, "center", shadow=S.INK)
        if self.level.index < S.WATCH_COUNT:
            font.draw(surf, f"ДАЛЬШЕ: ВАХТА {self.level.index + 1}", S.WIDTH / 2, 200, S.AMBER, 1, "center")

    def draw_pause(self, surf: pygame.Surface) -> None:
        shade = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
        shade.fill((*S.VOID, 216))
        surf.blit(shade, (0, 0))
        panel(surf, (S.WIDTH // 2 - 200, 82, 400, 168), 235, S.AMBER_DIM)
        font.draw(surf, "ПАУЗА", S.WIDTH / 2, 94, S.AMBER, 3, "center", shadow=S.INK)
        rows = [
            "← → / A D  ДВИЖЕНИЕ     ↑ ↓ / W S  ВЫСОТА",
            "МЫШЬ  ПРИЦЕЛ 360 ГРАДУСОВ  ЛКМ / ПРОБЕЛ / Z  ОГОНЬ",
            "SHIFT  РЫВОК           CTRL / X  ТОЧНЫЙ ХОД",
            "1–4 — СМЕНА ОРУЖИЯ (КУПЛЕННОЕ)",
        ]
        y = 130
        for row in rows:
            font.draw(surf, row, S.WIDTH / 2, y, S.STEEL, 1, "center")
            y += 15
        font.draw(surf, "ESC — ПРОДОЛЖИТЬ     Q — В МЕНЮ", S.WIDTH / 2, 220, S.CYAN, 1, "center")


# ---------------------------------------------------------------------------
# Game over
# ---------------------------------------------------------------------------

class GameOverScene(Scene):
    def __init__(self, app, reason: str, stats: dict):
        super().__init__(app)
        self.reason = reason
        self.stats = stats
        self.sky = art.build_sky(S.NEBULA_C, seed=77)
        self.colony = art.build_colony()
        self.beam = art.build_beam()
        self.stars = Starfield(seed=13, density=0.9)
        self.t = 0.0

    def on_enter(self) -> None:
        self.app.audio.stop_music()
        self.app.audio.play("hurt")

    def handle_event(self, event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if event.key in (pygame.K_r, pygame.K_RETURN, pygame.K_SPACE):
            self.app.retry_watch()
        elif event.key in (pygame.K_ESCAPE, pygame.K_q):
            self.app.quit_to_menu()

    def update(self, dt: float) -> None:
        super().update(dt)
        self.stars.update(dt, 0.3)

    def draw(self, surf: pygame.Surface) -> None:
        surf.blit(self.sky, (0, 0))
        self.stars.draw(surf, self.t)
        pygame.draw.rect(surf, S.RED_DIM, (0, 0, S.WIDTH, 2))
        pygame.draw.rect(surf, S.RED_DIM, (0, S.HEIGHT - 2, S.WIDTH, 2))
        # glitch title
        ox = int(math.sin(self.t * 3.1) * 2)
        font.draw(surf, "СИГНАЛ ПОТЕРЯН", S.WIDTH / 2 + ox, 88, S.HUD_RED, 3, "center", shadow=S.INK)
        font.draw(surf, "СИГНАЛ ПОТЕРЯН", S.WIDTH / 2 - ox, 88, S.MAGENTA_DIM, 3, "center")
        reason = "КОРПУС РАЗРУШЕН" if self.reason == "hull" else "КОЛОНИЯ ПОТЕРЯНА"
        font.draw(surf, reason, S.WIDTH / 2, 120, S.STEEL, 1, "center")
        panel(surf, (120, 142, S.WIDTH - 240, 72), 150, S.RED_DIM)
        rows = [
            ("ВАХТА", f"{self.stats.get('watch', 1)}/{S.WATCH_COUNT}"),
            ("СЧЁТ", f"{self.stats.get('score', 0):06d}"),
            ("УНИЧТОЖЕНО", str(self.stats.get("kills", 0))),
            ("ОСКОЛКИ", str(self.stats.get("shards", 0))),
            ("ИСКРЫ", f"{self.stats.get('sparks', 0)} НЕ ЗАЧТЕНЫ"),
        ]
        y = 150
        for label, value in rows:
            font.draw(surf, label, 132, y, S.HUD_MUTED)
            font.draw(surf, value, S.WIDTH - 132, y, S.WHITE, 1, "right")
            y += 13
        if int(self.t * 2) % 2 == 0:
            font.draw(surf, "R — ПОВТОРИТЬ ВАХТУ", S.WIDTH / 2, 244, S.AMBER, 1, "center")
        font.draw(surf, "ESC / Q — В МЕНЮ", S.WIDTH / 2, 262, S.HUD_MUTED, 1, "center")


# ---------------------------------------------------------------------------
# Ending
# ---------------------------------------------------------------------------

class EpilogueScene(Scene):
    def __init__(self, app, kind: str, stats: dict, echo: tuple[str, str] | None = None):
        super().__init__(app)
        self.kind = kind
        self.stats = stats
        self.echo = echo
        self.info = story.ENDING_INFO[kind]
        self.sky = art.build_sky(S.NEBULA_C if kind != "true" else S.NEBULA_B, seed=90)
        self.planet = art.planet_sprite(34)
        self.colony = art.build_colony()
        self.beam = art.build_beam()
        self.stars = Starfield(seed=93, density=1.0)
        self.scroll = 0.0

    def on_enter(self) -> None:
        self.app.audio.music("ending")

    def handle_event(self, event) -> None:
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_ESCAPE):
            self.app.audio.play("ui_big")
            self.app.show_credits()

    def update(self, dt: float) -> None:
        super().update(dt)
        self.stars.update(dt, 0.25)

    def draw(self, surf: pygame.Surface) -> None:
        draw_background(surf, self.sky, self.planet, self.colony, self.beam, self.t, 486, 8,
                        130 if self.kind == "true" else 60)
        self.stars.draw(surf, self.t)
        letterbox(surf, 24, 40)
        font.draw(surf, self.info["title"], S.WIDTH / 2, 42, S.AMBER if self.kind == "true" else S.HUD_MAGENTA, 3, "center", shadow=S.INK)
        font.draw(surf, self.info["subtitle"], S.WIDTH / 2, 68, S.STEEL, 1, "center")
        font.draw_wrapped(surf, self.info["epilogue"], 60, 86, S.WHITE, S.WIDTH - 120, 1, 3, S.INK)
        if self.echo is not None:
            summary, tail = self.echo
            font.draw(surf, summary, S.WIDTH / 2, 132, S.AMBER, 1, "center", shadow=S.INK)
            font.draw(surf, tail, S.WIDTH / 2, 144, S.CYAN, 1, "center", shadow=S.INK)
            panel_y = 160
        else:
            panel_y = 136
        panel(surf, (120, panel_y, S.WIDTH - 240, 58), 130, S.CYAN_DARK)
        rows = [
            ("ИТОГОВЫЙ СЧЁТ", f"{self.stats.get('score', 0):06d}"),
            ("ОСКОЛКИ ПАМЯТИ", str(self.stats.get("shards", 0))),
            ("УНИЧТОЖЕНО ВРАГОВ", str(self.stats.get("kills", 0))),
        ]
        y = panel_y + 8
        for label, value in rows:
            font.draw(surf, label, 134, y, S.HUD_MUTED)
            font.draw(surf, value, S.WIDTH - 134, y, S.WHITE, 1, "right")
            y += 13
        font.draw(surf, "ENTER — ТИТРЫ", S.WIDTH / 2, 282, S.CYAN, 1, "center")
        if int(self.t * 2) % 2 == 0:
            font.draw(surf, "СПАСИБО ЗА ИГРУ", S.WIDTH / 2, 298, S.HUD_MUTED, 1, "center")


class CreditsScene(Scene):
    def __init__(self, app, stats: dict):
        super().__init__(app)
        self.stats = stats
        self.stars = Starfield(seed=111, density=1.2)
        self.scroll = 0.0
        self.total_h = sum(26 if scale > 1 else 18 for _, scale in story.CREDITS)
        self.finished = False

    def on_enter(self) -> None:
        self.app.audio.music("ending")

    def handle_event(self, event) -> None:
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_ESCAPE):
            self.app.audio.play("ui_big")
            if not self.finished:
                self.finished = True
            else:
                self.app.quit_to_menu()

    def update(self, dt: float) -> None:
        super().update(dt)
        self.stars.update(dt, 0.4)
        if not self.finished:
            self.scroll += dt * 26.0
            if self.scroll > self.total_h + S.HEIGHT + 24:
                self.finished = True

    def draw(self, surf: pygame.Surface) -> None:
        surf.fill(S.VOID)
        self.stars.draw(surf, self.t)
        if not self.finished:
            yy = S.HEIGHT + 16 - self.scroll
            for text, scale in story.CREDITS:
                font.draw(surf, text, S.WIDTH / 2, int(yy), S.WHITE if scale > 1 else S.STEEL, scale, "center", shadow=S.INK)
                yy += 26 if scale > 1 else 18
            if yy < 24:
                font.draw(surf, "ENTER — ПРОПУСТИТЬ", S.WIDTH / 2, S.HEIGHT - 12, S.CYAN_DIM, 1, "center")
            return
        art.blit_glow(surf, S.WIDTH / 2, 100, 60, S.AMBER, 26)
        font.draw(surf, "ЭХО-7", S.WIDTH / 2, 82, S.AMBER, 4, "center", shadow=S.INK)
        font.draw(surf, "МАЯК ГОРИТ, ПОКА МЫ ПОМНИМ", S.WIDTH / 2, 122, S.STEEL, 1, "center")
        panel(surf, (150, 148, S.WIDTH - 300, 62), 130, S.CYAN_DARK)
        rows = [
            ("СЧЁТ", f"{self.stats.get('score', 0):06d}"),
            ("ОСКОЛКИ", str(self.stats.get("shards", 0))),
            ("УНИЧТОЖЕНО", str(self.stats.get("kills", 0))),
        ]
        y = 158
        for label, value in rows:
            font.draw(surf, label, 162, y, S.HUD_MUTED)
            font.draw(surf, value, S.WIDTH - 162, y, S.WHITE, 1, "right")
            y += 13
        if int(self.t * 2) % 2 == 0:
            font.draw(surf, "ENTER — В МЕНЮ", S.WIDTH / 2, 288, S.CYAN, 1, "center")
        font.draw(surf, "СПАСИБО, ЧТО ДОСМОТРЕЛ ДО КОНЦА.", S.WIDTH / 2, 306, S.HUD_MUTED, 1, "center")
