"""All game scenes: title, dialogue, gameplay, game over, ending."""
from __future__ import annotations

import math
import random

import pygame

from . import arena as A
from . import arena_art as AA
from . import art
from . import campaign
from . import cutscene_art
from . import environment
from . import echo_choice
from . import font
from . import frame as F
from . import progression
from . import preferences as prefs
from . import settings as S
from . import story
from .entities import (
    BeamHazard,
    Bullet,
    Fragment,
    Harvester,
    Herder,
    Meteor,
    Pickup,
    Player,
    Ram,
    RayHazard,
    Seeker,
    Shepherd,
    make_enemy,
)
from .fx import Fx, Ring, Starfield, explosion_burst
from .waves import LEVEL_BY_INDEX, LevelConfig, Spawner
from .chapter2.weapons import (
    BeamState, draw_beam, draw_gravity_pulls, spawn_gravity_pull,
    update_beam, update_gravity_pulls,
)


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
    # Inner bevel: a cool top highlight and an ink bottom edge make the plate
    # read as a machined console panel rather than a flat translucent box.
    pygame.draw.line(surf, S.CYAN_DARK, (r.x + cut + 2, r.y + 1),
                     (r.right - cut - 2, r.y + 1), 1)
    pygame.draw.line(surf, S.INK, (r.x + cut + 2, r.bottom - 2),
                     (r.right - cut - 2, r.bottom - 2), 1)
    # Tiny corner fasteners on larger plates.
    if r.width >= 60 and r.height >= 22:
        for bx, by in ((r.x + 4, r.y + 4), (r.right - 5, r.y + 4),
                       (r.x + 4, r.bottom - 5), (r.right - 5, r.bottom - 5)):
            if r.collidepoint(bx, by):
                surf.fill(S.STEEL_DARK, (bx, by, 1, 1))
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
    # Dark inset track behind the cells for stronger contrast on bright scenes.
    pygame.draw.rect(surf, S.INK, (int(x) - 2, int(y) - 2, int(w) + 4, h + 4))
    for i in range(segments):
        sx = x + i * (seg_w + gap)
        pygame.draw.rect(surf, S.INK, (int(sx) - 1, int(y) - 1, int(seg_w) + 2, h + 2))
        pygame.draw.rect(surf, back, (int(sx), y, int(seg_w), h))
        fill = None
        if i < lit:
            fill = seg_w
        elif i < lit + 1:
            fill = seg_w * (lit - i)
        if fill and fill > 0:
            fw = max(1, int(fill))
            pygame.draw.rect(surf, color, (int(sx), y, fw, h))
            # Crisp top highlight pixel reads as a lit LED segment.
            hi = tuple(min(255, int(c + (255 - c) * 0.45)) for c in color)
            pygame.draw.line(surf, hi, (int(sx), y), (int(sx) + fw - 1, y), 1)


def letterbox(surf: pygame.Surface, top: int, bottom: int) -> None:
    pygame.draw.rect(surf, S.VOID, (0, 0, S.WIDTH, top))
    pygame.draw.rect(surf, S.VOID, (0, S.HEIGHT - bottom, S.WIDTH, bottom))
    pygame.draw.line(surf, S.CYAN_DARK, (0, top), (S.WIDTH, top))
    pygame.draw.line(surf, S.CYAN_DARK, (0, S.HEIGHT - bottom), (S.WIDTH, S.HEIGHT - bottom))


def letterbox_frame(frame: pygame.Surface, top: int, bottom: int,
                    origin: tuple[int, int]) -> None:
    """Full-width cinematic bars spanning from the extended frame's edges.

    The safe 640x360 crop then shows exactly ``top``/``bottom`` rows while
    the margins above and below are filled with the same bars (no seam).
    """
    fw, fh = frame.get_size()
    ox, oy = origin
    top_h = oy + int(top)
    bot_y = fh - (oy + int(bottom))
    if top_h > 0:
        pygame.draw.rect(frame, S.VOID, (0, 0, fw, top_h))
        pygame.draw.line(frame, S.CYAN_DARK, (0, top_h - 1), (fw, top_h - 1))
    if bot_y < fh:
        pygame.draw.rect(frame, S.VOID, (0, bot_y, fw, fh - bot_y))
        pygame.draw.line(frame, S.CYAN_DARK, (0, bot_y), (fw, bot_y))


def frame_shade(frame: pygame.Surface, color, alpha: int) -> None:
    """Full-frame translucent wash (keeps modal dims seamless in margins)."""
    if alpha <= 0:
        return
    overlay = pygame.Surface(frame.get_size(), pygame.SRCALPHA)
    overlay.fill((*color, int(alpha)))
    frame.blit(overlay, (0, 0))


def frame_hlines(frame: pygame.Surface, color, y_virtual: int, height: int,
                 origin: tuple[int, int]) -> None:
    ox, oy = origin
    fw = frame.get_width()
    pygame.draw.rect(frame, color, (0, oy + int(y_virtual), fw, int(height)))


def frame_cover_layer(frame: pygame.Surface, layer: pygame.Surface,
                      temp: pygame.Surface) -> None:
    """Cover-scale a 640x360 paint layer onto the extended frame seamlessly."""
    fw, fh = frame.get_size()
    sw, sh = layer.get_size()
    if (sw, sh) == (fw, fh):
        frame.blit(layer, (0, 0))
        return
    w, h, off_x, off_y = F.cover_scale((sw, sh), (fw, fh))
    if temp.get_size() != (w, h):
        temp = pygame.Surface((w, h), 0, 32)
    pygame.transform.scale(layer, (w, h), temp)
    frame.blit(temp, (-off_x, -off_y))


def speaker_color(portrait: str):
    return {
        "sova": S.CYAN,
        "pilot": S.AMBER,
        "shepherd": S.HUD_MAGENTA,
        "harvester": S.HUD_RED,
        "static": S.HUD_MUTED,
        "leviathan": S.HUD_MAGENTA,
        "fortress": S.HUD_RED,
        "distorter": S.CYAN,
    }.get(portrait, S.WHITE)


SPEAKER_NAMES = {
    "sova": "СОВА-9",
    "pilot": "СОЙКА",
    "shepherd": "ПАСТЫРЬ",
    "harvester": "СБОРЩИК",
    "static": "СИГНАЛ",
    "leviathan": "ПРЕДВОДИТЕЛЬ",
    "fortress": "ПАНЦИРНАЯ КРЕПОСТЬ",
    "distorter": "ИСКАЖАТЕЛЬ",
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


def draw_background(surf, sky, planet, colony, beam, t, planet_x=602, planet_y=124, beam_alpha=110,
                    relay=None, relay_x=0, relay_y=18, relay_accent=S.CYAN,
                    env=None, env_parallax=0.0):
    """Draw the shared night backdrop; ``planet_x/planet_y`` are the centre."""
    surf.blit(sky, (0, 0))
    if env is not None:
        surf.blit(art.build_watch_landmarks(env.index), (0, 0))
        env.draw_back(surf, t, env_parallax)
    if relay is not None:
        art.draw_orbital_station(surf, relay, int(relay_x), int(relay_y), t, relay_accent)
    art.blit_planet(surf, planet, planet_x, planet_y)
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

class SettingsPanel:
    """Shared pixel-grid settings modal for the title and any paused scene.

    Rows are navigable with keyboard or mouse; changes apply and persist
    immediately. No campaign progression is touched.
    """

    GRAPHICS = (
        ("bloom", "БЛУМ"),
        ("chroma", "ХРОМ. АБЕРРАЦИЯ"),
        ("grain", "ЗЕРНО ПЛЁНКИ"),
        ("scanlines", "СКАН-ЛИНИИ"),
        ("reduced_fx", "СНИЗИТЬ СПЕЦЭФФЕКТЫ"),
    )
    AUDIO = (
        ("sound", "ЗВУК"),
        ("music", "МУЗЫКА"),
        ("ambience", "АТМОСФЕРА"),
        ("sfx", "ЭФФЕКТЫ"),
        ("voice", "ГОЛОС / СВЯЗЬ"),
        ("ambience_intensity", "ФОН НОЧНЫХ ВАХТ"),
    )
    MODE_LABELS = {"soft": "МЯГКИЙ", "normal": "ОБЫЧНЫЙ", "minimal": "ПОЧТИ ТИШИНА"}
    DETAILS = {
        "bloom": "МЯГКОЕ СВЕЧЕНИЕ ЯРКИХ ДЕТАЛЕЙ",
        "chroma": "ЦВЕТНОЙ СДВИГ ПРИ СИЛЬНОМ УДАРЕ",
        "grain": "ТЕКСТУРА ПЛЁНКИ НА ФОНЕ",
        "scanlines": "ГОРИЗОНТАЛЬНЫЕ ЛИНИИ ЭКРАНА",
        "reduced_fx": "БЕЗ ТРЯСКИ, ОБЩИХ ВСПЫШЕК И ЦВЕТНОГО СДВИГА",
        "sound": "ВКЛЮЧИТЬ ИЛИ ОТКЛЮЧИТЬ ВЕСЬ ЗВУК",
        "music": "ГРОМКОСТЬ МУЗЫКАЛЬНОЙ ТЕМЫ",
        "ambience": "ГРОМКОСТЬ НЕПРЕРЫВНОЙ АТМОСФЕРЫ",
        "sfx": "ГРОМКОСТЬ ЭФФЕКТОВ И ПРЕДУПРЕЖДЕНИЙ",
        "voice": "ГРОМКОСТЬ РАДИО И РЕПЛИК",
        "ambience_intensity": "ТОЛЬКО ФОН КАБИНЫ И АРЕНЫ; СИГНАЛЫ НЕ МЕНЯЮТСЯ",
    }
    BOX = pygame.Rect(73, 37, 494, 286)
    PAUSE_BUTTON = pygame.Rect(230, 268, 180, 22)
    BACK = pygame.Rect(440, 290, 104, 20)

    def __init__(self, app):
        self.app = app
        self.tab = 0
        self.index = 0

    @property
    def items(self):
        return self.GRAPHICS if self.tab == 0 else self.AUDIO

    @staticmethod
    def tab_rect(index):
        return pygame.Rect(94 + index * 226, 65, 224, 22)

    @staticmethod
    def row_rect(index):
        return pygame.Rect(94, 103 + index * 25, 452, 21)

    @classmethod
    def slider_rect(cls, index):
        y = cls.row_rect(index).y + 8
        return pygame.Rect(337, y, 150, 5)

    def _value(self, key: str):
        data = prefs.capture(self.app)
        return not data["muted"] if key == "sound" else data[key]

    def _change_tab(self, tab: int) -> None:
        if self.tab != tab:
            self.tab = tab
            self.index = 0
            self.app.audio.play("ui")

    def adjust(self, key: str, step: int = 1, exact: float | None = None) -> None:
        data = prefs.capture(self.app)
        save_key = "muted" if key == "sound" else key
        old = data[save_key]
        if save_key in prefs.BOOLEAN_KEYS:
            data[save_key] = not old
        elif save_key in prefs.AUDIO_KEYS:
            value = exact if exact is not None else old + 0.1 * step
            data[save_key] = round(max(0.0, min(1.0, value)), 2)
        elif save_key == "ambience_intensity":
            modes = prefs.AMBIENCE_INTENSITIES
            data[save_key] = modes[(modes.index(old) + step) % len(modes)]
        if data[save_key] != old:
            prefs.apply(self.app, data)
            persist = getattr(self.app, "save_preferences", None)
            if callable(persist):
                persist()
            self.app.audio.play("ui_toggle")

    def handle_event(self, event) -> bool:
        """Consume modal input. Return True only when the modal must close."""
        if event.type == pygame.KEYDOWN:
            key = event.key
            if key in (pygame.K_ESCAPE, pygame.K_BACKSPACE, pygame.K_o):
                self.app.audio.play("ui_back")
                return True
            if key == pygame.K_TAB:
                self._change_tab(1 - self.tab)
            elif key in (pygame.K_UP, pygame.K_w, pygame.K_DOWN, pygame.K_s):
                step = -1 if key in (pygame.K_UP, pygame.K_w) else 1
                self.index = (self.index + step) % len(self.items)
                self.app.audio.play("ui")
            elif key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d,
                         pygame.K_e, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                step = -1 if key in (pygame.K_LEFT, pygame.K_a) else 1
                self.adjust(self.items[self.index][0], step)
            elif key == pygame.K_m:
                self.adjust("sound")
            return False
        if event.type not in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            return False
        pos = self.app.window_to_canvas(event.pos)
        click = event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
        if click and self.BACK.collidepoint(pos):
            self.app.audio.play("ui_back")
            return True
        if click:
            for i in range(2):
                if self.tab_rect(i).collidepoint(pos):
                    self._change_tab(i)
                    return False
        for i, (key, _label) in enumerate(self.items):
            if self.row_rect(i).collidepoint(pos):
                self.index = i
                if click:
                    if key in prefs.AUDIO_KEYS:
                        track = self.slider_rect(i)
                        if track.inflate(12, 14).collidepoint(pos):
                            value = (pos[0] - track.x) / track.width
                            self.adjust(key, exact=value)
                    else:
                        self.adjust(key)
                return False
        return False

    def draw(self, surf: pygame.Surface, shade: bool = True) -> None:
        if shade:
            wash = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            wash.fill((*S.VOID, 180))
            surf.blit(wash, (0, 0))
        box = self.BOX
        chamfer_panel(surf, box, S.DEEP, 248, S.CYAN_DIM, 4, S.AMBER)
        font.draw(surf, "НАСТРОЙКИ", box.centerx, 47, S.AMBER, 2, "center", shadow=S.INK)
        for i, label in enumerate(("ИЗОБРАЖЕНИЕ", "ЗВУК")):
            rect = self.tab_rect(i)
            selected = i == self.tab
            pygame.draw.rect(surf, S.CYAN_DARK if selected else S.VOID, rect)
            pygame.draw.rect(surf, S.CYAN if selected else S.STEEL_DARK, rect, 1)
            font.draw(surf, label, rect.centerx, rect.y + 8, S.WHITE if selected else S.HUD_MUTED,
                      1, "center")
        for i, (key, label) in enumerate(self.items):
            row = self.row_rect(i)
            y = row.y + 7
            selected = i == self.index
            if selected:
                pygame.draw.rect(surf, S.CYAN_DARK, row)
                font.draw(surf, "▸", row.x + 6, y, S.AMBER, 1)
            font.draw(surf, label, row.x + 20, y, S.WHITE if selected else S.HUD_MUTED, 1)
            value = self._value(key)
            if key in prefs.AUDIO_KEYS:
                track = self.slider_rect(i)
                pygame.draw.rect(surf, S.STEEL_DARK, track)
                filled = int(track.width * value)
                if filled:
                    pygame.draw.rect(surf, S.CYAN, (track.x, track.y, filled, track.height))
                pygame.draw.rect(surf, S.WHITE, (track.x + filled - 2, track.y - 2, 4, 9))
                font.draw(surf, f"{int(round(value * 100))}%", row.right - 10, y,
                          S.WHITE, 1, "right")
            elif key == "ambience_intensity":
                font.draw(surf, self.MODE_LABELS[value], row.right - 10, y, S.CYAN, 1, "right")
            else:
                font.draw(surf, "ВКЛ" if value else "ВЫКЛ", row.right - 10, y,
                          S.HUD_GREEN if value else S.HUD_MUTED, 1, "right")
        font.draw(surf, self.DETAILS[self.items[self.index][0]], box.centerx, 263,
                  S.HUD_MUTED, 1, "center")
        pygame.draw.line(surf, S.CYAN_DARK, (94, 280), (546, 280), 1)
        font.draw(surf, "TAB ВКЛАДКИ  ↑↓ ВЫБОР  ←→/ENTER ИЗМЕНИТЬ", 94, 296, S.STEEL, 1)
        chamfer_panel(surf, self.BACK, S.VOID, 240, S.CYAN_DIM, 2, S.AMBER_DIM)
        font.draw(surf, "ESC НАЗАД", self.BACK.centerx, self.BACK.y + 7, S.CYAN, 1, "center")

    @classmethod
    def draw_pause_button(cls, surf: pygame.Surface) -> None:
        rect = cls.PAUSE_BUTTON
        chamfer_panel(surf, rect, S.DEEP, 240, S.CYAN_DIM, 3, S.AMBER_DIM)
        font.draw(surf, "O — НАСТРОЙКИ", rect.centerx, rect.y + 8, S.CYAN, 1, "center")


class TitleScene(Scene):
    # Keep the story's bright shaft and large planet outside the title column.
    BEACON_X = 94
    PLANET_X = 600

    def __init__(self, app):
        super().__init__(app)
        self.sky = art.dim_sprite(art.build_sky(S.NEBULA_A, seed=5, watch=True), 0.92)
        self.planet = art.dim_sprite(art.build_hero_planet(58), 0.88)
        self.colony = art.build_colony(beacon_on=False)
        self.beacon = art.build_beacon_tower()
        self.stars = Starfield(seed=7, density=0.9)
        # Title is a still night scene: no comets that could read as shots.
        self.stars.comets = []
        self.meteors = [self._new_meteor(initial=True) for _ in range(3)]
        self.punch = 12
        self.help_open = False
        self.settings_open = False
        self.settings_ui = SettingsPanel(app)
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

    @property
    def settings_index(self) -> int:
        return self.settings_ui.index

    @settings_index.setter
    def settings_index(self, value: int) -> None:
        self.settings_ui.index = int(value) % len(self.settings_ui.items)

    @property
    def setting_items(self):
        return self.settings_ui.items

    def _setting_on(self, key: str) -> bool:
        return bool(self.settings_ui._value(key))

    def _toggle_setting(self, key: str) -> None:
        self.settings_ui.adjust(key)

    def _handle_mouse_menu(self, event) -> None:
        """Mouse and keyboard navigate the same title menu and confirmations."""
        pos = self.app.window_to_canvas(event.pos)
        click = event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
        if self.confirm_new_game:
            for i in range(2):
                bx = 320 - 132 - 8 if i == 0 else 320 + 8
                if pygame.Rect(bx, 184, 132, 20).collidepoint(pos):
                    self.confirm_choice = i
                    if click:
                        self.confirm_new_game = False
                        if i == 1:
                            self.app.audio.play("ui_confirm")
                            self.app.new_game()
                        else:
                            self.app.audio.play("ui_back")
                    break
            return
        if self.help_open:
            if click and pygame.Rect(220, S.HEIGHT - 56, 200, 30).collidepoint(pos):
                self.help_open = False
                self.app.audio.play("ui_back")
            return
        for i, _option in enumerate(self.options):
            row = pygame.Rect(S.WIDTH // 2 - 106, 169 + i * 19, 212, 15)
            if row.collidepoint(pos):
                self.selected = i
                if click:
                    self.activate()
                break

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
        self.app.audio.music("title")
        self.app.audio.ambience("colony")
        self.rebuild_options()

    def handle_event(self, event) -> None:
        if self.settings_open:
            if self.settings_ui.handle_event(event):
                self.settings_open = False
            return
        if event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            self._handle_mouse_menu(event)
            return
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
                    self.app.audio.play("ui_confirm")
                    self.app.new_game()
                else:
                    self.confirm_new_game = False
                    self.app.audio.play("ui_back")
            elif event.key in (pygame.K_ESCAPE, pygame.K_q):
                self.confirm_new_game = False
                self.app.audio.play("ui_back")
            return
        if self.help_open:
            if event.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_SPACE, pygame.K_h):
                self.help_open = False
                self.app.audio.play("ui_back")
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
        elif event.key == pygame.K_ESCAPE:
            # ESC never terminates the game: at the root menu there is no
            # section to close, so it simply does nothing.
            pass

    def activate(self) -> None:
        choice = self.options[self.selected]
        if choice == "ВЫХОД":
            self.app.audio.play("ui_back")
        else:
            self.app.audio.play("ui_confirm")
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
            self.settings_ui = SettingsPanel(self.app)
            self.settings_open = True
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

    def _title_ext(self, ctx):
        fw, fh, ox, oy = ctx
        key = (fw, fh, ox, oy)
        cache = getattr(self, "_ext_cache", None)
        if cache is None:
            cache = self._ext_cache = {}
        if cache.get("key") != key:
            extra_h = max(0, fh - (oy + S.HEIGHT))
            cache.clear()
            cache["key"] = key
            cache["sky"] = art.dim_sprite(
                art.build_sky_ext(S.NEBULA_A, seed=5, watch=True,
                                  fw=fw, fh=fh, ox=ox, oy=oy), 0.92)
            cache["colony"] = art.build_colony(width=fw, cx=fw // 2, extra_h=extra_h,
                                               beacon_on=False)
        return cache

    def _modal_open(self) -> bool:
        return self.help_open or self.settings_open or self.confirm_new_game

    def _draw_title_ui(self, surf: pygame.Surface, with_band: bool = True) -> None:
        art.draw_title_logo(surf, self.t, S.WIDTH / 2)
        font.draw(surf, "ПОСЛЕДНИЙ СВЕТ", S.WIDTH / 2, 110, S.WHITE, 2, "center", shadow=S.INK)
        font.draw(surf, "МАЯК ГОРИТ, ПОКА МЫ ПОМНИМ", S.WIDTH / 2, 136, S.HUD_MUTED, 1,
                  "center", shadow=S.INK)
        pygame.draw.line(surf, S.AMBER_DIM, (S.WIDTH // 2 - 38, 153), (S.WIDTH // 2 + 38, 153), 1)
        surf.fill(S.AMBER_HOT, (S.WIDTH // 2 - 3, 153, 7, 1))

        # menu
        top = 172
        chamfer_panel(surf, (S.WIDTH // 2 - 112, top - 8, 224, len(self.options) * 19 + 14),
                      S.VOID, 190, S.CYAN_DARK, 4, S.AMBER_DIM)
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
        if with_band:
            band = pygame.Surface((S.WIDTH, band_h), pygame.SRCALPHA)
            for i in range(band_h):
                a = int(22 + 178 * (i / (band_h - 1)) ** 1.7)
                pygame.draw.line(band, (*S.VOID, a), (0, i), (S.WIDTH, i))
            surf.blit(band, (0, S.HEIGHT - band_h))
        sparks = progression.sparks(self.app.progress)
        font.draw(surf, f"СЧЁТ {self.app.progress['best_score']:06d}   ОСКОЛКИ {self.app.progress['best_shards']}   ИСКРЫ {sparks}   КОНЦОВКИ {endings}/3",
                  10, S.HEIGHT - 23, S.STEEL, shadow=S.INK)
        font.draw(surf, f"ОТКРЫТО ВАХТ: {unlocked}/{campaign.total_watches()}", S.WIDTH - 10, S.HEIGHT - 23, S.STEEL, 1, "right", shadow=S.INK)
        if int(self.t * 2) % 2 == 0:
            font.draw(surf, "↑↓ ВЫБОР   ENTER ОК   H ПОМОЩЬ   M ЗВУК   F2 ТЕСТ", S.WIDTH / 2, S.HEIGHT - 12, S.CYAN_DIM, 1, "center")

    def draw_frame(self, frame: pygame.Surface, origin: tuple[int, int]) -> None:
        fw, fh = frame.get_size()
        ox, oy = origin
        ext = self._title_ext((fw, fh, ox, oy))
        frame.blit(ext["sky"], (0, 0))
        art.blit_glow(frame, ox + self.BEACON_X, oy + S.HEIGHT - 34, 200, S.AMBER, 14)
        self.stars.draw(frame, self.t, frame=(fw, fh))
        for m in self.meteors:
            trail = [[p[0] + ox, p[1] + oy, p[2]] for p in m["trail"]]
            art.draw_fast_meteor(frame, trail, m["ttl"], m["alive"])
        art.blit_planet(frame, self.planet, ox + self.PLANET_X, oy + 90)
        frame.blit(ext["colony"], (0, oy + S.HEIGHT - self.colony.get_height()))
        art.draw_docked_ship(frame, ox + 448, oy + 330, self.t)
        art.draw_beacon(frame, self.t, ox + self.BEACON_X, oy + S.HEIGHT - 4, self.beacon)
        art.draw_foreground_ext(frame, self.t, fw, fh, ox, oy, alpha_scale=0.95)
        # bottom stats band continuing smoothly to the frame's bottom edge
        band_h = 46
        band = ext.get("band")
        if band is None:
            band = pygame.Surface((S.WIDTH, band_h), pygame.SRCALPHA)
            for i in range(band_h):
                a = int(22 + 178 * (i / (band_h - 1)) ** 1.7)
                pygame.draw.line(band, (*S.VOID, a), (0, i), (S.WIDTH, i))
            ext["band"] = band
        F.vshade_bottom(frame, band, oy, band_h)
        if self._modal_open():
            alpha = 205 if self.help_open else (150 if self.settings_open else 175)
            frame_shade(frame, S.VOID, alpha)

    def draw_overlay(self, surf: pygame.Surface) -> None:
        if self._modal_open():
            if self.help_open:
                self.draw_help(surf, shade=False)
            elif self.settings_open:
                self.draw_settings(surf, shade=False)
            else:
                self.draw_new_game_confirm(surf, shade=False)
            return
        self._draw_title_ui(surf, with_band=False)

    def draw(self, surf: pygame.Surface) -> None:
        # Pitch-dark beacon scene, cutscene style: the sky is almost black,
        # the colony is a silhouette and the lighthouse is the only light.
        surf.blit(self.sky, (0, 0))
        art.blit_glow(surf, self.BEACON_X, S.HEIGHT - 34, 200, S.AMBER, 14)
        self.stars.draw(surf, self.t)
        for m in self.meteors:
            art.draw_fast_meteor(surf, m["trail"], m["ttl"], m["alive"])
        art.blit_planet(surf, self.planet, self.PLANET_X, 90)
        surf.blit(self.colony, (0, S.HEIGHT - self.colony.get_height()))
        art.draw_docked_ship(surf, 448, 330, self.t)
        art.draw_beacon(surf, self.t, self.BEACON_X, S.HEIGHT - 4, self.beacon)
        art.draw_foreground(surf, self.t, alpha_scale=0.95)

        self._draw_title_ui(surf, with_band=True)
        if self.help_open:
            self.draw_help(surf)
        if self.settings_open:
            self.draw_settings(surf)
        if self.confirm_new_game:
            self.draw_new_game_confirm(surf)

    def draw_new_game_confirm(self, surf: pygame.Surface, shade: bool = True) -> None:
        if shade:
            wash = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            wash.fill((*S.VOID, 175))
            surf.blit(wash, (0, 0))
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

    def draw_settings(self, surf: pygame.Surface, shade: bool = True) -> None:
        self.settings_ui.draw(surf, shade)

    def draw_help(self, surf: pygame.Surface, shade: bool = True) -> None:
        if shade:
            wash = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            wash.fill((*S.VOID, 205))
            surf.blit(wash, (0, 0))
        r = panel(surf, (40, 26, S.WIDTH - 80, S.HEIGHT - 52), 235, S.CYAN)
        font.draw(surf, "УПРАВЛЕНИЕ", S.WIDTH / 2, 42, S.AMBER, 2, "center")
        rows = [
            ("← → / A D", "ДВИЖЕНИЕ"),
            ("↑ ↓ / W S", "ВЫСОТА"),
            ("ПРОБЕЛ / Z / ЛКМ", "ОГОНЬ В СТОРОНУ ПРИЦЕЛА"),
            ("МЫШЬ", "ПРИЦЕЛ 360 ГРАДУСОВ"),
            ("SHIFT", "РЫВОК (НЕУЯЗВИМОСТЬ)"),
            ("CTRL / X", "ТОЧНЫЙ ХОД"),
            ("1–5 — СМЕНА ОРУЖИЯ", "В АКТИВНОМ БОЮ"),
            ("P", "ПАУЗА"),
            ("Q", "ВЫХОД В МЕНЮ ИЗ ПАУЗЫ"),
            ("M", "ЗВУК"),
            ("ESC", "НАЗАД / ПАУЗА / ПРОПУСК / В МЕНЮ"),
            ("F2", "ВЫБОР УРОВНЯ (ВРЕМЕННО)"),
        ]
        y = 82
        for keys, what in rows:
            font.draw(surf, keys, 64, y, S.CYAN)
            font.draw(surf, what, 228, y, S.STEEL)
            y += 18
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

    def _cue_current_line(self) -> None:
        """Attach sound to the line that is now on screen (once per line)."""
        if not self.lines:
            return
        line = self.line
        cue = getattr(self.app.audio, "cue_dialogue_line", None)
        if callable(cue):
            cue(line.text, line.portrait)

    def on_enter(self) -> None:
        if self.music:
            self.app.audio.music(self.music)
        self.app.audio.ambience("colony")
        self.app.audio.set_duck("scene", True)
        self._cue_current_line()

    def on_exit(self) -> None:
        self.app.audio.set_duck("scene", False)
        stop = getattr(self.app.audio, "stop_voice", None)
        if callable(stop):
            stop()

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
        self._cue_current_line()

    def finish(self) -> None:
        if self.done:
            return
        self.done = True
        stop = getattr(self.app.audio, "stop_voice", None)
        if callable(stop):
            stop()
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
                voice_busy = getattr(self.app.audio, "voice_active", None)
                if not (callable(voice_busy) and voice_busy()):
                    self.app.audio.play("type", 0.32)

    def _dialogue_ext(self, ctx):
        fw, fh, ox, oy = ctx
        key = (fw, fh, ox, oy)
        cache = getattr(self, "_ext_cache", None)
        if cache is None:
            cache = self._ext_cache = {}
        if cache.get("key") != key:
            extra_h = max(0, fh - (oy + S.HEIGHT))
            cache.clear()
            cache["key"] = key
            cache["sky"] = art.build_sky_ext(S.NEBULA_B, seed=21, fw=fw, fh=fh, ox=ox, oy=oy)
            cache["colony"] = art.build_colony(width=fw, cx=fw // 2, extra_h=extra_h)
            cache["beam"] = art.build_beam_ext(oy + S.HEIGHT)
        return cache

    def draw_frame(self, frame: pygame.Surface, origin: tuple[int, int]) -> None:
        fw, fh = frame.get_size()
        ox, oy = origin
        ext = self._dialogue_ext((fw, fh, ox, oy))
        frame.blit(ext["sky"], (0, 0))
        drift_x = math.sin(self.t * 0.16) * 5.0
        drift_y = math.cos(self.t * 0.11) * 2.0
        art.blit_planet(frame, self.planet, ox + int(538 + drift_x), oy + int(62 + drift_y))
        pulse = 0.84 + 0.16 * math.sin(self.t * 1.7)
        beam = ext["beam"]
        beam.set_alpha(int(max(0, min(255, 80 * pulse))))
        frame.blit(beam, (ox + S.WIDTH // 2 - beam.get_width() // 2, 0))
        art.blit_glow(frame, ox + S.WIDTH / 2, oy + S.GROUND_Y - 12, 48, S.AMBER, 74 + int(28 * pulse))
        art.blit_glow(frame, ox + S.WIDTH / 2, oy + S.GROUND_Y - 14, 18, S.AMBER_HOT, 130 + int(50 * pulse))
        frame.blit(ext["colony"], (0, oy + S.HEIGHT - self.colony.get_height()))
        art.draw_light_shafts(frame, self.t, S.AMBER, intensity=9, origin=(ox + 486, oy - 26))
        self.stars.draw(frame, self.t, frame=(fw, fh))
        frame_shade(frame, S.VOID, 44)
        art.draw_foreground_ext(frame, self.t, fw, fh, ox, oy, alpha_scale=0.9)
        bot_h = dialogue_bottom_height(self.line)
        letterbox_frame(frame, 26, bot_h, origin)

    def draw_overlay(self, surf: pygame.Surface) -> None:
        if self.title:
            font.draw(surf, self.title, 8, 8, S.AMBER, 1)
        if self.subtitle:
            font.draw(surf, self.subtitle, S.WIDTH - 8, 8, S.HUD_MUTED, 1, "right")
        draw_dialogue_box(
            surf, self.line, self.revealed, self.t,
            index=self.index, total=len(self.lines),
            bottom_h=dialogue_bottom_height(self.line),
        )

    def draw(self, surf: pygame.Surface) -> None:
        drift_x = math.sin(self.t * 0.16) * 5.0
        drift_y = math.cos(self.t * 0.11) * 2.0
        draw_background(surf, self.sky, self.planet, self.colony, self.beam, self.t,
                        int(538 + drift_x), int(62 + drift_y), 80)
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

    def __init__(self, app, lines, on_done, title="", subtitle="", music="space",
                 shot="space", backdrop=None, backdrop_seed=None):
        # Skip DialogueScene.__init__: its old shared sky/planet backdrop is
        # not used by cutscenes and should not be generated at all (FR-4).
        Scene.__init__(self, app)
        self.lines = list(lines)
        self.on_done = on_done
        self.title = title
        self.subtitle = subtitle
        self.music = music
        self.index = 0
        self.revealed = 0.0
        self.done = False
        self.colony = art.build_colony()
        self.beam = art.build_beam()
        self.stars = Starfield(seed=19, density=0.8)
        self._typed_since_blip = 0
        self.shot = shot
        self.backdrop_family = backdrop or cutscene_art.family_for_shot(shot)
        if self.backdrop_family not in cutscene_art.FAMILIES:
            self.backdrop_family = cutscene_art.FALLBACK_FAMILY
        self.backdrop_seed = (
            cutscene_art.DEFAULT_BACKDROP_SEED if backdrop_seed is None else int(backdrop_seed)
        )
        self.backdrop_surface = cutscene_art.build_cutscene_backdrop(
            self.backdrop_family, self.backdrop_seed,
        )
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
        canon = str(self.music or "")
        if canon == "ending":
            canon = "ending_true"
        if canon.startswith("ending_"):
            kind = canon.split("_", 1)[1]
            if kind == "silence":
                self.app.audio.stop_ambience()
            else:
                self.app.audio.ambience("colony")
            self.app.audio.music(canon)
            self.app.audio.set_duck("scene", True)
            self.app.audio.play(f"beacon_{kind}", 0.55)
            self._cue_current_line()
        else:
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
        self._cue_current_line()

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
        """Optional atmosphere wash; the FR-4 backdrop is already blitted."""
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
            """Local gradient scrims at the caption and dialogue edges.

            The FR-4 backdrop already carries its own composition and depth;
            a full-screen wash would flatten it.  Only the edge bands are
            gently darkened to seat the title and dialogue plate.
            """
            strength = min(alpha, 180) / 180.0
            top_h = 74
            top_scrim = pygame.Surface((S.WIDTH, top_h), pygame.SRCALPHA)
            for yy in range(top_h):
                t = 1.0 - yy / top_h
                pygame.draw.line(
                    top_scrim, (4, 6, 14, int(64 * strength * t * t)),
                    (0, yy), (S.WIDTH, yy),
                )
            surf.blit(top_scrim, (0, 0))
            bot_h = 132
            bot_scrim = pygame.Surface((S.WIDTH, bot_h), pygame.SRCALPHA)
            for yy in range(bot_h):
                t = yy / bot_h
                pygame.draw.line(
                    bot_scrim, (4, 6, 14, int(104 * strength * t * t)),
                    (0, yy), (S.WIDTH, yy),
                )
            surf.blit(bot_scrim, (0, S.HEIGHT - bot_h))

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
            wash.fill((*S.VOID, 34))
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
            wash.fill((*S.VOID, 40))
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
    def _paint_layer(self, layer: pygame.Surface) -> None:
        """Paint the full staged 640x360 picture (no UI) into ``layer``."""
        layer.blit(self.backdrop_surface, (0, 0))
        self._draw_stage(layer, self.stage)
        art.draw_foreground(layer, self.t, alpha_scale=0.84)
        self.fx.draw(layer)

    def _cut_ext(self, ctx):
        fw, fh, ox, oy = ctx
        key = (fw, fh)
        cache = getattr(self, "_ext_cache", None)
        if cache is None:
            cache = self._ext_cache = {}
        if cache.get("key") != key:
            cache.clear()
            cache["key"] = key
            cache["layer"] = pygame.Surface((S.WIDTH, S.HEIGHT), 0, 32)
            w, h, _, _ = F.cover_scale((S.WIDTH, S.HEIGHT), (fw, fh))
            cache["scaled"] = pygame.Surface((w, h), 0, 32)
            scan = art.build_scanlines(fw, fh, 3)
            scan.set_alpha(26)
            cache["scanlines"] = scan
        return cache

    def draw_frame(self, frame: pygame.Surface, origin: tuple[int, int]) -> None:
        fw, fh = frame.get_size()
        ox, oy = origin
        ext = self._cut_ext((fw, fh, ox, oy))
        layer = ext["layer"]
        layer.fill(S.VOID)
        self._paint_layer(layer)
        # Cover-scale the staged picture so backdrop, washes, stage and
        # foreground remain one coherent image across the whole frame.
        w, h, off_x, off_y = F.cover_scale((S.WIDTH, S.HEIGHT), (fw, fh))
        scaled = ext["scaled"]
        if scaled.get_size() != (w, h):
            scaled = pygame.Surface((w, h), 0, 32)
            ext["scaled"] = scaled
        pygame.transform.scale(layer, (w, h), scaled)
        frame.blit(scaled, (-off_x, -off_y))
        frame.blit(ext["scanlines"], (0, 0))
        if self.fx.flash > 0 and not self.fx.reduced_fx:
            alpha = int(90 * self.fx.flash)
            if alpha > 0:
                frame_shade(frame, self.fx.flash_color, alpha)
        if self.flash_t > 0 and not self.fx.reduced_fx:
            alpha = int(70 * (self.flash_t / 0.16))
            if alpha > 0:
                frame_shade(frame, S.WHITE, alpha)
        bot_h = dialogue_bottom_height(self.line)
        letterbox_frame(frame, 26, bot_h, origin)

    def draw_overlay(self, surf: pygame.Surface) -> None:
        top_h = 26
        bot_h = dialogue_bottom_height(self.line)
        if self.title:
            font.draw(surf, self.title, 8, 8, S.AMBER, 1)
        if self.subtitle:
            font.draw(surf, self.subtitle, S.WIDTH - 8, 8, S.HUD_MUTED, 1, "right")
        font.draw(surf, "ЭХО-7 · ЗАПИСЬ СМОТРИТЕЛЯ", S.WIDTH // 2, 17, S.STEEL_DARK, 1, "center")
        if self.line.portrait == "static" and int(self.t * 18) % 3 == 0:
            glitch = pygame.Surface((S.WIDTH, 3), pygame.SRCALPHA)
            glitch.fill((*S.CYAN, 50))
            stop_y = max(top_h + 1, S.HEIGHT - bot_h - 1)
            surf.blit(glitch, (0, random.randrange(top_h, stop_y)))
        draw_dialogue_box(
            surf, self.line, self.revealed, self.t,
            index=self.index, total=len(self.lines), bottom_h=bot_h,
        )

    def draw(self, surf: pygame.Surface) -> None:
        surf.blit(self.backdrop_surface, (0, 0))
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
        if self.flash_t > 0 and not self.fx.reduced_fx:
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
        # Per-watch distant planets, clusters, nebula veils and drifting
        # asteroids (cached; keeps the twelve watches visually distinct).
        self.env = environment.get_environment(level.index)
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
            **progression.player_mod_kwargs(app.progress),
        )
        self.beam_state = BeamState()
        self.gravity_pulls: list = []
        # Armor adds directly to this watch's base hull; LEVELS stays untouched.
        self.player.max_hull = level.player_hull + ship["armor_bonus"]
        self.player.hull = self.player.max_hull
        self.spawner = Spawner(level)
        self.bullets: list[Bullet] = []
        self.meteors: list[Meteor] = []
        self.enemies: list = []
        self.pickups: list[Pickup] = []
        self.hazards: list = []
        self.boss = None
        self.boss_kind: str | None = None
        self.boss_warn = 0.0
        self.boss_cleared = False
        self._boss_phase = 1
        # Orbital arena runtime (never serialised).
        self.arena = A.ArenaState()
        self.arena_camera = self.arena.camera
        self.camera = self.arena.camera
        self.arena_time = 0.0
        self.arena_bg_seed = 100 + level.index * 17
        self.arena_layer = pygame.Surface((A.ARENA_W, A.ARENA_H), pygame.SRCALPHA)
        self.arena_view = pygame.Surface((S.WIDTH, S.HEIGHT))
        self.arena_scaled = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
        self._arena_fx_step = 0
        self._arena_material_alpha = 1.0
        self.arena_top_shade = pygame.Surface((S.WIDTH, 34), pygame.SRCALPHA)
        for y in range(34):
            pygame.draw.line(self.arena_top_shade, (0, 0, 0, int(58 * (1 - y / 34))),
                             (0, y), (S.WIDTH, y))
        self.arena_bottom_shade = pygame.Surface((S.WIDTH, 22), pygame.SRCALPHA)
        for y in range(22):
            pygame.draw.line(self.arena_bottom_shade, (0, 0, 0, int(46 * (y / 22))),
                             (0, y), (S.WIDTH, y))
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
        self.echo_effect = echo_choice.watch_effect(app.progress, level.index)
        self.colony_max = level.colony_hull + self.echo_effect.colony_bonus
        self.colony_hull = self.colony_max
        self.score = 0
        self.shards = 0
        self.sparks = 0
        self._watch_bonus_awarded = False
        self._boss_sparks_awarded = False
        self._boss_rewards_awarded = False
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
        # Runtime-only audio state (never serialised): critical alarms, dash
        # readiness edge detection and boss-intro line cues.
        self._hull_crit = False
        self._hull_alarm_t = 0.0
        self._colony_crit = False
        self._colony_alarm_t = 0.0
        self._dash_was_cooling = False
        self._boss_intro_cued = -1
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

    @property
    def arena_active(self) -> bool:
        return bool(getattr(self.arena, "active", False))

    @property
    def arena_bounds(self) -> pygame.Rect:
        return A.ARENA_BOUNDS

    @property
    def arena_anchor(self) -> pygame.Vector2:
        return pygame.Vector2(A.ARENA_ANCHOR)

    _WEAPON_SHOOT = {
        "impulse": "shoot_impulse",
        "fan": "shoot_fan",
        "lancet": "shoot_lancet",
        "plasma": "shoot_plasma",
        "beam": "shoot_beam",
    }

    def sfx(self, name: str, volume: float = 0.55) -> None:
        if name == "shoot":
            weapon = getattr(getattr(self, "player", None), "weapon", "impulse")
            name = self._WEAPON_SHOOT.get(weapon, "shoot_impulse")
        self.app.audio.play(name, volume)

    def _radio_started(self, text: str, who: str) -> None:
        cue = getattr(self.app.audio, "radio_cue", None)
        if callable(cue):
            cue(text, who, hold=self.radio_t)

    def radio(self, text: str, who: str = "sova", duration: float | None = None) -> None:
        if self.radio_line is not None:
            self.radio_queue.append((text, who))
            return
        self.radio_line = (text, who)
        self.radio_t = duration or max(2.2, len(text) * 0.055)
        self._radio_started(text, who)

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
        if kind == "harvester":
            boss = Harvester()
        elif kind == "shepherd":
            boss = Shepherd()
        elif kind == "herder":
            boss = Herder()
        else:
            boss = Harvester()
            kind = "harvester"
        self.boss = boss
        self.boss_kind = kind
        self.boss.entering = True
        self.boss_warn = 0.0
        self._boss_phase = 1
        self.arena = A.ArenaState()
        self.arena_camera = self.arena.camera
        self.camera = self.arena.camera
        self.arena_time = 0.0
        self.sfx("alarm_boss", 0.62)
        self.app.audio.music("boss_intro")
        self._music_key = "boss_intro"
        self.boss_intro_lines = list(story.BOSS_INTROS.get(kind, story.BOSS_LINES.get(kind, ())))
        self.boss_intro_index = 0
        self.boss_intro_reveal = 0.0
        self.boss_intro_hold = 0.0
        self._boss_intro_cued = -1
        self.state = "boss_intro"
        self.state_t = 0.0
        self.fx.flash = max(self.fx.flash, 0.7)
        self.fx.flash_color = S.MAGENTA if kind == "shepherd" else S.RED

    def spawn_hazard(self, x: float, warn: float = 1.0, active: float = 1.2) -> None:
        self.hazards.append(BeamHazard(x, warn, active))

    # -- arena context API -------------------------------------------------
    def spawn_arena_add(self, kind: str, x: float, y: float):
        live = [e for e in self.enemies if getattr(e, "alive", True)]
        if len(live) >= A.MAX_ARENA_ADDS:
            return None
        if kind == "ram":
            enemy = Ram(x, y, arena=True)
        else:
            enemy = Seeker(x, y, arena=True)
        enemy.elite = None
        enemy._elite_score_applied = False
        _clamp = A.ARENA_BOUNDS
        enemy.pos.x = max(_clamp.left + 12, min(_clamp.right - 12, enemy.pos.x))
        enemy.pos.y = max(_clamp.top + 12, min(_clamp.bottom - 12, enemy.pos.y))
        self.enemies.append(enemy)
        self.fx.rings.append(Ring(enemy.pos.x, enemy.pos.y, 16, 0.32, S.MAGENTA, 1))
        self.fx.spark(enemy.pos.x, enemy.pos.y, S.MAGENTA, 3, 34, 0.22, 1)
        return enemy

    def spawn_arena_rock(self, x: float, y: float, vx: float, vy: float,
                         size: str = "small"):
        live = sum(
            1 for m in self.meteors
            if getattr(m, "alive", True) and getattr(m, "arena", False)
        )
        if live >= A.MAX_ARENA_ROCKS:
            return None
        rock = Meteor(x, size, speed=0.0, drift=0.0, arena=True)
        rock.pos.update(x, y)
        rock.vel.update(vx, vy)
        self.meteors.append(rock)
        return rock

    def spawn_ray(self, x: float, y: float, angle: float, length: float = 900.0,
                  width: float = 19.2, warn: float = 0.9, active: float = 0.3,
                  damage: int = 14, color=S.MAGENTA, tracking: bool = False):
        live = sum(1 for hz in self.hazards if isinstance(hz, RayHazard) and hz.alive)
        if live >= A.MAX_ARENA_RAYS:
            return None
        ray = RayHazard(
            x, y, angle, length=length, width=width, warn=warn,
            active=active, damage=damage, color=color, tracking=tracking,
        )
        self.hazards.append(ray)
        return ray

    def clear_hostile_bullets_and_rays(self) -> None:
        self.bullets = [b for b in self.bullets if b.friendly]
        self.hazards.clear()

    def handle_boss_phase(self, kind: str, phase: int, boss) -> None:
        self._boss_phase = phase
        self.clear_hostile_bullets_and_rays()
        entry = story.PHASE_LINES.get(kind, {}).get(phase)
        if entry:
            self.radio(entry, "sova", 3.0)
        self.sfx("boss_phase")
        # The Shepherd's third phase exposes its core: mark vulnerability with
        # its own cue, distinct from the phase hit and from guard shimmer.
        if kind == "shepherd" and phase >= 3:
            self.sfx("core_open", 0.5)
        self.fx.flash = max(self.fx.flash, 0.45)
        self.fx.shake.add(0.5)
        self.fx.rings.append(Ring(boss.pos.x, boss.pos.y, 96, 0.65, S.MAGENTA, 2))
        self.fx.rings.append(Ring(boss.pos.x, boss.pos.y, 52, 0.45, S.AMBER, 1))
        self.fx.explosion(boss.pos.x, boss.pos.y, S.MAGENTA, 1.5, 0.35)
        drop_kind = S.BOSS_PHASE_DROPS.get(kind, {}).get(phase)
        if drop_kind:
            ang = random.uniform(0.0, math.tau)
            dist = random.uniform(0.0, 24.0)
            px = boss.pos.x + math.cos(ang) * dist
            py = boss.pos.y + math.sin(ang) * dist
            if self.arena_active:
                b = A.ARENA_BOUNDS
                px = max(b.left + 18, min(b.right - 18, px))
                py = max(b.top + 18, min(b.bottom - 18, py))
            self.drop_pickup(px, py, drop_kind)

    # -- boss cutscene / arena transition ---------------------------------
    def _boss_intro_line(self) -> story.Line | None:
        if not self.boss_intro_lines:
            return None
        return self.boss_intro_lines[min(self.boss_intro_index, len(self.boss_intro_lines) - 1)]

    def update_boss_intro(self, dt: float) -> None:
        line = self._boss_intro_line()
        if line is None:
            self.finish_boss_intro()
            return
        if self._boss_intro_cued != self.boss_intro_index:
            self._boss_intro_cued = self.boss_intro_index
            cue = getattr(self.app.audio, "cue_dialogue_line", None)
            if callable(cue):
                cue(line.text, line.portrait)
                self._boss_intro_cued = self.boss_intro_index
        # Boss stays off the vertical playfield while the dialogue plays.
        if self.boss is not None:
            self.boss.t += dt
            self.boss.flash = max(0.0, self.boss.flash - dt)
        before = int(self.boss_intro_reveal)
        self.boss_intro_reveal = min(len(line.text), self.boss_intro_reveal + dt * 40.0)
        if int(self.boss_intro_reveal) // 3 != before // 3:
            voice_busy = getattr(self.app.audio, "voice_active", None)
            if not (callable(voice_busy) and voice_busy()):
                self.sfx("type", 0.32)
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

    def _clear_vertical_for_arena(self) -> None:
        """Dissolve vertical leftovers without damage, rewards or penalties."""
        self.bullets.clear()
        self.meteors.clear()
        self.enemies.clear()
        self.hazards.clear()
        self.pickups.clear()
        self.spawner.stopped = True
        self.boss_warn = 0.0

    def finish_boss_intro(self) -> None:
        self.boss_intro_lines = []
        self.boss_intro_index = 0
        self.boss_intro_reveal = 0.0
        self.boss_intro_hold = 0.0
        stop = getattr(self.app.audio, "stop_voice", None)
        if callable(stop):
            stop()
        if self.boss is None:
            self.state = "play"
            self.state_t = 0.0
            return
        self.boss.entering = True
        self.boss.pos.update(*A.ARENA_ANCHOR)
        self.boss.pos.x = float(A.ARENA_ANCHOR[0])
        self.boss.pos.y = float(A.ARENA_ANCHOR[1])
        kind = self.boss.kind
        self.boss_kind = kind
        self._clear_vertical_for_arena()
        self.arena.start_transition(kind, seed=self.arena_bg_seed,
                                    player_pos=self.player.pos)
        self.arena_camera = self.arena.camera
        self.camera = self.arena.camera
        self._arena_fx_step = 0
        self._arena_material_alpha = 0.0
        self.player.arena = True
        self.player.pos.update(A.PLAYER_SPAWN[0], A.PLAYER_SPAWN[1] + 90.0)
        self.player.vel.update(0.0, 0.0)
        self.player.invuln = max(self.player.invuln, 0.4)
        aim = self.boss.pos - self.player.pos
        if aim.length_squared() > 1e-6:
            self.player.aim = aim.normalize()
            self.player.last_aim = self.player.aim.copy()
        self.player.ship_angle = math.degrees(
            math.atan2(self.player.aim.x, -self.player.aim.y)
        ) % 360.0
        self.state = "arena_enter"
        self.state_t = 0.0
        self.boss_warn = 0.0
        self.fx.flash = max(self.fx.flash, 0.35)
        self.fx.shake.add(0.18)
        # Alarm (boss_intro) -> warp opening -> materialisation: every cue is
        # tied to its existing transition beat; the colony ambience gives way
        # to the orbital arena bed and colony alarms stay silent from here.
        self.sfx("warp_enter", 0.62)
        self.app.audio.ambience("arena")
        self._sync_music()
        self._sync_cursor()

    def update_arena_enter(self, dt: float) -> None:
        arena = self.arena
        p = arena.progress
        # Player flies in from below the spawn point during the transition.
        start_x = A.PLAYER_SPAWN[0]
        start_y = A.PLAYER_SPAWN[1] + 90.0
        u = max(0.0, min(1.0, (p - 0.10) / 0.68))
        ease = 1.0 - (1.0 - u) ** 3
        self.player.pos.x = start_x + math.sin(u * math.pi) * 10.0
        self.player.pos.y = start_y + (A.PLAYER_SPAWN[1] - start_y) * ease
        self.player.vel.update(0.0, -(1.0 - u) * 150.0)
        self.player.t += dt
        self.player.arena = True
        if self.boss is not None:
            self.boss.t += dt
            self.boss.flash = max(0.0, self.boss.flash - dt)
            self.boss.pos.update(*A.ARENA_ANCHOR)
            aim = self.boss.pos - self.player.pos
        else:
            aim = pygame.Vector2(0.0, -1.0)
        if aim.length_squared() > 1e-6:
            self.player.aim = aim.normalize()
            self.player.last_aim = self.player.aim.copy()
        target_angle = math.degrees(math.atan2(self.player.aim.x, -self.player.aim.y))
        delta = (target_angle - self.player.ship_angle + 180.0) % 360.0 - 180.0
        self.player.ship_angle = (self.player.ship_angle + delta * min(1.0, dt * 7.0)) % 360.0
        if p < 0.82:
            ang = math.radians(self.player.ship_angle)
            bx, by = -math.sin(ang), math.cos(ang)
            self.fx.trail(self.player.pos.x + bx * 12,
                          self.player.pos.y + by * 12,
                          S.CYAN_DIM, 1, 3, 0.18)
        self._arena_material_alpha = max(0.0, min(1.0, (p - 0.08) / 0.42))
        if self._arena_fx_step == 0 and p >= 0.16:
            self._arena_fx_step = 1
            ax, ay = A.ARENA_ANCHOR
            self.fx.rings.append(Ring(ax, ay, 110, 0.75, S.MAGENTA, 2))
            self.fx.rings.append(Ring(ax, ay, 58, 0.55, S.AMBER, 2))
            self.fx.flash = max(self.fx.flash, 0.22)
            self.sfx("warp_pulse", 0.55)
        elif self._arena_fx_step == 1 and p >= 0.48:
            self._arena_fx_step = 2
            ax, ay = A.ARENA_ANCHOR
            self.fx.rings.append(Ring(ax, ay, 190, 0.8, S.MAGENTA, 1))
            self.fx.impact(ax, ay, S.MAGENTA, 1.0, 0.25)
            self.fx.shake.add(0.16)
            self.sfx("warp_impact", 0.6)
        elif self._arena_fx_step == 2 and p >= 0.80:
            self._arena_fx_step = 3
            ax, ay = A.ARENA_ANCHOR
            self.fx.rings.append(Ring(ax, ay, 300, 0.7, S.CYAN, 1))
            self.sfx("boss_materialize", 0.6)
        boss_pos = self.boss.pos if self.boss is not None else pygame.Vector2(A.ARENA_ANCHOR)
        arena.camera.update(dt, self.player.pos, self.player.vel, boss_pos,
                            bounds=A.ARENA_BOUNDS, mode="transition")
        if arena.update(dt):
            self._finish_arena_enter()

    def _finish_arena_enter(self, snap_camera: bool = False) -> None:
        arena = self.arena
        arena.phase = "play"
        arena.grace = A.ARENA_GRACE
        arena.transition_t = arena.transition_duration
        self.player.pos.update(*A.PLAYER_SPAWN)
        self.player.vel.update(0.0, 0.0)
        self.player.arena = True
        self.player.invuln = max(self.player.invuln, 0.4)
        if self.boss is not None:
            self.boss.entering = False
            self.boss.pos.update(*A.ARENA_ANCHOR)
            self.boss.pos.x = float(A.ARENA_ANCHOR[0])
            self.boss.pos.y = float(A.ARENA_ANCHOR[1])
            self.boss.attack_t = 0.0
            self.boss.telegraph_t = 0.0
            self.boss.telegraph_kind = None
        self.boss_warn = A.ARENA_GRACE
        self.state = "play"
        self.state_t = 0.0
        self._arena_material_alpha = 1.0
        if snap_camera:
            boss_pos = self.boss.pos if self.boss is not None else pygame.Vector2(A.ARENA_ANCHOR)
            center = arena.camera.desired_center(
                self.player.pos, pygame.Vector2(), boss_pos,
                bounds=A.ARENA_BOUNDS, mode="fight", zoom=A.ARENA_ZOOM_BASE,
            )
            arena.camera.snap(center=center, zoom=A.ARENA_ZOOM_BASE,
                              bounds=A.ARENA_BOUNDS)
        self.fx.flash = max(self.fx.flash, 0.18)
        self.sfx("warp_end", 0.45)
        self._sync_music()
        self._sync_cursor()

    def debug_enter_arena(self, kind: str | None = None, skip_transition: bool = True):
        """Test/screenshot helper: enter the arena without the long timeline."""
        if kind is None:
            kind = self.boss.kind if self.boss is not None else (self.level.boss or "harvester")
        if self.boss is None or self.boss.kind != kind:
            self.spawn_boss(kind)
        if not self.arena.active:
            self.finish_boss_intro()
        if skip_transition:
            self.arena.transition_t = self.arena.transition_duration
            self._finish_arena_enter(snap_camera=True)
        return self.boss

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
        limit = A.MAX_ARENA_ENEMY_BULLETS if self.arena_active else S.MAX_ENEMY_BULLETS
        if hostile >= limit:
            return
        if self.arena_active:
            if (self.player.pos - pygame.Vector2(x, y)).length() < 28.0:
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
        self.sfx("hurt", 0.55)

    def _player_took_hit(self, amount: int) -> None:
        """Resolve one incoming hit, distinguishing shield absorb and hull."""
        player = self.player
        if player.hit(amount):
            self.on_player_hit()
        elif getattr(player, "last_hit_kind", "") == "shield":
            self.sfx("hit_shield", 0.5)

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

    def kill_meteor(self, m: Meteor, *, shattered: bool = False) -> None:
        if shattered:
            self.fx.shatter_meteor(m.pos.x, m.pos.y, m.radius, m.size)
            # Full Plasma shatter: crackling, shrill, dust-like - never the
            # same cue as a regular meteor breakup.
            self.sfx("shatter_plasma", 0.55)
            if m.size == "large":
                self.sfx("explode_big", 0.16)
        else:
            explosion_burst(self.fx, m.pos.x, m.pos.y, m.size)
            self.sfx("explode_meteor", 0.5 if m.size == "large" else 0.42)
            if m.size == "large":
                self.sfx("explode_big", 0.16)
        self.add_kill(m.score, m.pos.x, m.pos.y, S.AMBER)
        self.add_sparks({"small": 1, "medium": 2, "large": 4}.get(m.size, 0))
        if shattered:
            # Plasma fully breaks dividers: no child meteors, no split roll.
            return
        if self.arena_active or getattr(m, "arena", False):
            # Arena rocks never divide and never fall toward the colony.
            return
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
        if self._boss_rewards_awarded:
            return
        self._boss_rewards_awarded = True
        self._boss_sparks_awarded = True
        self.boss_cleared = True
        boss_kind = getattr(b, "kind", "harvester")
        reward = S.BOSS_REWARDS.get(boss_kind, {
            "score": int(getattr(b, "score", 0)), "sparks": 0,
            "shards": 3, "bonus": 300,
        })
        self.score += int(reward["score"]) + int(reward["bonus"])
        self.shards += int(reward["shards"])
        self.add_sparks(int(reward["sparks"]), b.pos.x, b.pos.y, show=True)
        self.fx.explosion(b.pos.x, b.pos.y, S.MAGENTA, 2.4, 0.9)
        self.fx.explosion(b.pos.x - 34, b.pos.y + 14, S.AMBER, 1.3, 0.3)
        self.fx.explosion(b.pos.x + 38, b.pos.y - 10, S.CYAN, 1.2, 0.3)
        self.fx.debris(b.pos.x, b.pos.y, S.MAGENTA, 22, 170)
        self.fx.debris(b.pos.x, b.pos.y, S.AMBER, 12, 130)
        self.fx.rings.append(Ring(b.pos.x, b.pos.y, 130, 0.9, S.MAGENTA, 3))
        self.fx.rings.append(Ring(b.pos.x, b.pos.y, 88, 0.65, S.WHITE, 2))
        self.fx.impact(b.pos.x, b.pos.y, S.MAGENTA, 1.4, 0.25)
        self.fx.flash = 0.8
        self.sfx("explode_big", 0.6)
        self.sfx("reward", 0.45)
        self.boss = None
        self.boss_warn = 0.0
        self.hazards.clear()
        self.bullets.clear()
        self.enemies.clear()
        if self.arena.active:
            self.meteors.clear()
        shard_count = int(reward["shards"])
        self.fx.shard_burst(b.pos.x, b.pos.y)
        if shard_count == 1:
            label = "+1 ОСКОЛОК ПАМЯТИ"
        else:
            label = f"+{shard_count} ОСКОЛКА ПАМЯТИ"
        self.fx.floater(b.pos.x, b.pos.y - 8, label, S.MAGENTA, 1.8, 1, -10)
        self.arena.last_boss_pos = pygame.Vector2(b.pos)
        if self.arena.active:
            self.arena.mark_dying()
        self.finale_t = 1.9
        self.state = "boss_dying"
        self.state_t = 0.0
        if boss_kind == "herder":
            self.radio("ЗАГОНЩИК ПАЛ. ТАБУН ОТПУСТИЛ ОДНО ИМЯ.", "sova", 3.2)
        else:
            self.radio("СИГНАЛ ПРОПАЛ. ОН ОТПУСТИЛ ТРИ ИМЕНИ. Я ИХ ПОМНЮ.", "sova", 3.4)

    def meteor_impact(self, x: float) -> None:
        if self.arena_active:
            return
        self.colony_hull -= S.COLONY_DAMAGE_METEOR
        self.fx.explosion(x, S.GROUND_Y - 4, S.RED, 1.0, 0.45)
        self.fx.smoke(x, S.GROUND_Y - 6, 4, S.STEEL_DARK, 20, 1.2)
        self.sfx("explode_big", 0.4)
        if self.colony_hull <= 0:
            self.colony_hull = 0
            self.finish_reason = "colony"
            self.state = "dying"
            self.state_t = 0.0

    # -- audio direction ----------------------------------------------
    def _watch_density(self) -> str:
        """Map real watch pacing onto the three densities of the shared theme.

        * early (<30% of the pre-boss window): sparse, leaves room for
          meteors, weapons and move calls;
        * mixed middle waves (several enemy kinds and squad slots): rhythm;
        * late (>78%): thin, leaving space for radio and critical alarms;
        * single-enemy tutorial watches stay sparse in the middle as well.
        """
        level = self.level
        window = float(level.boss_at if level.boss else level.duration)
        frac = self.play_t / max(1e-6, window)
        if frac < 0.30:
            return "calm"
        if frac > 0.78:
            return "late"
        mixed = len(level.enemy_weights) >= 2 and level.max_enemies >= 3
        return "rhythm" if mixed else "calm"

    def _desired_music(self) -> str | None:
        if self.state in ("boss_dying", "dying", "cleared", "done"):
            return None
        if self.boss is not None:
            kind = getattr(self.boss, "kind", None) or self.boss_kind or "harvester"
            if kind not in ("herder", "harvester", "shepherd"):
                kind = "harvester"
            if self.state == "boss_intro":
                return "boss_intro"
            if kind == "shepherd" and getattr(self.boss, "phase", 1) >= 3:
                return "boss_shepherd_rage"
            return f"boss_{kind}"
        return "watch_" + self._watch_density()

    def _sync_music(self) -> None:
        desired = self._desired_music()
        if not desired:
            return
        # Only call into the mixer bus when the density/theme actually changes.
        if getattr(self, "_music_key", None) != desired:
            self._music_key = desired
            self.app.audio.music(desired)

    def _sync_ambience(self) -> None:
        want = "arena" if self.arena_active or self.state in ("arena_enter",) else "cockpit"
        if getattr(self, "_last_ambience", None) != want:
            self._last_ambience = want
            self.app.audio.ambience(want)

    def _sync_dash_ready(self) -> None:
        cooling = self.player.dash_cd > 0.0
        if self._dash_was_cooling and not cooling and self.player.alive:
            self.sfx("dash_ready", 0.34)
        self._dash_was_cooling = cooling

    def _update_alarms(self, dt: float) -> None:
        """Periodic critical-state warnings; silent in the orbital arena."""
        hull_crit = bool(
            self.player.alive
            and self.player.hull <= self.player.max_hull * 0.30
        )
        if hull_crit:
            if not self._hull_crit:
                self.sfx("alarm_hull", 0.5)
                self._hull_alarm_t = 1.8
            else:
                self._hull_alarm_t -= dt
                if self._hull_alarm_t <= 0.0:
                    self.sfx("alarm_hull", 0.45)
                    self._hull_alarm_t = 1.8
        self._hull_crit = hull_crit

        colony_crit = bool(
            not self.arena_active
            and self.colony_hull > 0
            and self.colony_hull <= self.colony_max * 0.25
        )
        if colony_crit:
            if not self._colony_crit:
                self.sfx("alarm_colony", 0.5)
                self._colony_alarm_t = 2.3
            else:
                self._colony_alarm_t -= dt
                if self._colony_alarm_t <= 0.0:
                    self.sfx("alarm_colony", 0.45)
                    self._colony_alarm_t = 2.3
        self._colony_crit = colony_crit

    # -- lifecycle -----------------------------------------------------
    def on_enter(self) -> None:
        self._last_ambience = None
        self._music_key = None
        self._sync_ambience()
        self._sync_music()
        self._sync_cursor()

    def on_exit(self) -> None:
        self.app.set_cursor_visible(True)
        clear = getattr(self.app.audio, "clear_radio", None)
        if callable(clear):
            clear()

    def wants_cursor_hidden(self) -> bool:
        """The OS cursor is hidden only during active, unpaused combat."""
        return self.state == "play" and not self.paused

    def _sync_cursor(self) -> None:
        self.app.set_cursor_visible(not self.wants_cursor_hidden())

    def cursor_screen(self) -> pygame.Vector2 | None:
        """Clamped cursor position in screen/canvas space during play."""
        if self.state != "play" or self.paused:
            return None
        pos = self.app.mouse_canvas(clamp=True)
        if pos is None:
            return None
        return pygame.Vector2(pos[0], pos[1])

    def aim_target(self) -> pygame.Vector2 | None:
        """Aim point during active combat: canvas (vertical) or world (arena)."""
        pos = self.cursor_screen()
        if pos is None:
            return None
        if self.arena_active:
            return self.arena.camera.screen_to_world(pos)
        return pos

    def _fallback_aim(self) -> pygame.Vector2:
        if self.arena_active:
            if self.boss is not None and getattr(self.boss, "alive", True):
                delta = self.boss.pos - self.player.pos
                if delta.length_squared() > 1e-6:
                    return delta.normalize()
            last = getattr(self.player, "last_aim", pygame.Vector2(0, -1))
            if last is not None and last.length_squared() > 1e-6:
                return last.normalize()
        return pygame.Vector2(0, -1)

    def aim_vector(self) -> pygame.Vector2:
        """Unit vector from the ship to the aim point; vertical fallback up."""
        target = self.aim_target()
        if target is None:
            return self._fallback_aim()
        delta = target - self.player.pos
        if delta.length() < 7.0:
            return self._fallback_aim()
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
        hotkeys = (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5,
                   pygame.K_KP1, pygame.K_KP2, pygame.K_KP3, pygame.K_KP4, pygame.K_KP5)
        if (
            self.state == "play"
            and not self.paused
            and self.player.alive
            and event.key in hotkeys
        ):
            slot = hotkeys.index(event.key) % 5
            if slot >= len(progression.WEAPON_ORDER):
                return
            weapon_id = progression.WEAPON_ORDER[slot]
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
                # Pause muffles the world and keeps the music bed running in
                # place; resuming restores levels without restarting it.
                set_paused = getattr(self.app.audio, "set_paused", None)
                if callable(set_paused):
                    set_paused(self.paused)
                self.sfx("pause_in" if self.paused else "pause_out", 0.5)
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
        if self.arena.active:
            self.arena.mark_cleared()
        if not self._watch_bonus_awarded:
            self._watch_bonus_awarded = True
            self.add_sparks(10 + 2 * self.level.index)
        self.sfx("watch_clear", 0.55)

    def update(self, dt: float) -> None:
        super().update(dt)
        self._sync_cursor()
        self.stars.update(dt, 0.55)
        if self.paused:
            self.beam_state.active = False
            return
        if self.state != "play":
            self.beam_state.active = False
        self._sync_ambience()
        self._sync_music()
        self.arena_time += dt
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
                self.sfx("ui_confirm", 0.35)
            return
        if self.state == "boss_intro":
            self.update_boss_intro(dt)
            return
        if self.state == "arena_enter":
            self.update_arena_enter(dt)
            return
        if self.state in ("dying", "boss_dying"):
            self.update_finale(dt)
            return
        if self.state == "cleared":
            self.clear_t += dt
            self.update_bullets(dt)
            if self.clear_t > 1.7:
                self.state = "done"
                if self.arena.active:
                    self.arena.mark_done()
                self.app.finish_watch(self)
            return
        if self.state == "done":
            return

        # state == play
        if self.arena.active:
            self.arena.update(dt)
        self.update_radio_cues(dt)
        keys = self.build_keys()
        self.player.update(dt, keys, self, self.aim_vector())
        update_beam(self, dt, keys)
        update_gravity_pulls(self, dt)
        self._sync_dash_ready()
        self._update_alarms(dt)
        if not self.player.alive:
            self.finish_reason = "hull"
            self.state = "dying"
            self.state_t = 0.0
            if self.arena.active:
                self.arena.mark_dying()
            self.fx.explosion(self.player.pos.x, self.player.pos.y, S.CYAN, 2.0, 0.8)
            self.sfx("explode_big")
            return

        if not self.debug_no_spawn and not self.arena.active:
            self.spawner.update(dt, self, self.boss is not None)

        self.update_bullets(dt)
        self.update_meteors(dt)
        self.update_enemies(dt)
        self.update_boss(dt)
        self.update_pickups(dt)
        for hz in self.hazards:
            hz.update(dt, self)
        self.hazards = [h for h in self.hazards if h.alive]
        if self.arena.active:
            boss_pos = self.boss.pos if self.boss is not None else self.arena.last_boss_pos
            self.arena.camera.update(
                dt, self.player.pos, self.player.vel, boss_pos,
                bounds=A.ARENA_BOUNDS, mode="fight",
            )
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
                    self._radio_started(text, who)
                else:
                    clear = getattr(self.app.audio, "clear_radio", None)
                    if callable(clear):
                        clear()

        if self.state != "play":
            return

        # completion conditions
        if not self.level.boss:
            if self.spawner.stopped and not self.enemies and not self.meteors:
                self._enter_cleared()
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
            if self.arena.active:
                self.arena.mark_dying()
                # Camera freezes on the wreck during the death beat.
            if self.state_t > 1.1:
                self.state = "done"
                self.app.game_over(self.finish_reason, self.snapshot())
            return
        # boss death spectacle
        if self.arena.active:
            boss_pos = self.arena.last_boss_pos
            self.arena.camera.update(
                dt, self.player.pos, pygame.Vector2(), boss_pos,
                bounds=A.ARENA_BOUNDS, mode="dying",
            )
        if self.finale_t > 0:
            self.finale_t -= dt
            if random.random() < dt * 9:
                if self.arena.active:
                    bp = self.arena.last_boss_pos
                    b = A.ARENA_BOUNDS
                    x = max(b.left + 20, min(b.right - 20, bp.x + random.uniform(-90, 90)))
                    y = max(b.top + 20, min(b.bottom - 20, bp.y + random.uniform(-70, 70)))
                else:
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
        radius = float(64.8 if radius is None else radius)
        damage = int(2 if damage is None else damage)
        center = pygame.Vector2(x, y)
        r2 = radius * radius
        meteors = [m for m in self.meteors if m.alive]
        enemies = [e for e in self.enemies if e.alive]
        boss = (
            self.boss
            if self.boss is not None
            and getattr(self.boss, "alive", True)
            and getattr(self.boss, "targetable", True)
            else None
        )
        hit_meteors = [m for m in meteors if (m.pos - center).length_squared() <= r2]
        hit_enemies = [e for e in enemies if (e.pos - center).length_squared() <= r2]
        hit_boss = None
        if boss is not None:
            # Bosses use their larger hull radius just like ordinary hits.
            if (boss.pos - center).length_squared() <= (radius + boss.radius) ** 2:
                hit_boss = boss
        for m in hit_meteors:
            if m.alive:
                m.damage(damage, self, cause="plasma")
        for e in hit_enemies:
            if e.alive:
                if getattr(e, "elite", None):
                    e.damage(damage, self)
                else:
                    # Ordinary hostile units are vaporised regardless of HP;
                    # elites keep the weapon's standard plasma damage.
                    kill_dmg = max(int(getattr(e, "hp", damage)), int(damage))
                    e.damage(kill_dmg, self)
        if hit_boss is not None and hit_boss.alive and self.boss is hit_boss:
            hit_boss.damage(damage, self, hit_pos=(x, y))
        app = getattr(self, "app", None)
        if app is not None and progression.gravity_plasma_enabled(app.progress):
            spawn_gravity_pull(self, x, y, radius=max(float(radius) * 1.35, 96.0))
        # Cyan-white visual: expanding shock rings, hot sparks and a core flash.
        self.fx.rings.append(Ring(x, y, max(8, int(round(radius))), 0.34, S.CYAN, 2))
        self.fx.rings.append(Ring(x, y, max(5, int(round(radius * 0.55))), 0.22, S.WHITE, 1))
        self.fx.spark(x, y, S.WHITE, 6, 150, 0.22, 1)
        self.fx.spark(x, y, S.CYAN, 10, 110, 0.36, 2)
        self.fx.impact(x, y, S.CYAN, 0.9, 0.10)
        self.fx.flash = max(self.fx.flash, 0.07)
        self.sfx("plasma_explode", 0.5)

    def update_bullets(self, dt: float) -> None:
        bounds = A.ARENA_BOUNDS if self.arena_active else None
        for b in self.bullets:
            # A plasma slug detonated on contact is already dead; never run
            # its life timer again (that would detonate it a second time).
            if not b.alive:
                continue
            b.update(dt, bounds)
            if not b.alive and b.kind == "plasma" and b.expired:
                self._explode_plasma(b.pos.x, b.pos.y, b.splash_radius, b.damage)
        self.bullets = [b for b in self.bullets if b.alive]

    def update_meteors(self, dt: float) -> None:
        for m in self.meteors:
            m.update(dt, self)
        self.meteors = [m for m in self.meteors if m.alive]

    def update_enemies(self, dt: float) -> None:
        if self.arena_active:
            b = A.ARENA_BOUNDS.inflate(36, 36)
            for e in self.enemies:
                if not e.alive:
                    continue
                e.update(dt, self)
                if e.alive and not b.collidepoint(e.pos):
                    e.alive = False
            self.enemies = [e for e in self.enemies if e.alive]
            return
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
        boss = self.boss
        boss.update(dt, self)
        if self.boss is boss:
            self._boss_phase = boss.phase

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
            if (
                self.boss is not None
                and getattr(self.boss, "alive", True)
                and getattr(self.boss, "targetable", True)
            ):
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
                if kind == "boss":
                    target.damage(b.damage, self, hit_pos=b.pos)
                else:
                    target.damage(b.damage, self)
                if kind == "meteor":
                    self.fx.impact(bx, by, S.AMBER, 0.55, 0.05)
                    self.sfx("hit_meteor", 0.24)
                elif kind == "enemy":
                    self.fx.impact(bx, by, S.MAGENTA, 0.6, 0.06)
                    self.sfx("hit_enemy", 0.25)
                else:
                    self.fx.impact(bx, by, S.MAGENTA, 0.75, 0.08)
                    # Boss hit / open-sector hit / shield ricochet / guard
                    # ping are emitted by the boss damage path itself.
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
                self._player_took_hit(b.damage)
                self.fx.impact(b.pos.x, b.pos.y, S.MAGENTA, 1.0, 0.16)
                b.alive = False

        # contact with meteors
        for m in self.meteors:
            if not m.alive:
                continue
            if (player.pos - m.pos).length_squared() <= (m.radius + 6) ** 2:
                self._player_took_hit(12)
                m.alive = False
                self.fx.explosion(m.pos.x, m.pos.y, S.AMBER, 0.8, 0.3)
                self.sfx("explode", 0.4)

        # contact with enemies
        for e in self.enemies:
            if not e.alive:
                continue
            if (player.pos - e.pos).length_squared() <= (e.radius + 7) ** 2:
                self._player_took_hit(e.contact_damage)
                e.alive = False
                self.fx.explosion(e.pos.x, e.pos.y, S.MAGENTA, 0.9, 0.35)
                self.sfx("explode", 0.5)

        # boss contact
        if self.boss is not None and getattr(self.boss, "visible", True):
            if (player.pos - self.boss.pos).length_squared() <= (self.boss.radius + 7) ** 2:
                self._player_took_hit(self.boss.contact_damage)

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
                    # Memory shard quotes the three-note beacon motif.
                    self.sfx("shard", 0.62)
                    self.radio("ОСКОЛОК ПАМЯТИ. ОН БЫЛ ЧЕЙ-ТО.", "sova", 2.2)
                else:
                    player.add_powerup(p.kind)
                    if p.kind == "triple":
                        self.triple_obtained = True
                    label = {
                        "repair": "РЕМОНТ",
                        "rapid": "СКОРОСТРЕЛ",
                        "triple": "ТРОЙНОЙ",
                        "shield": "ЩИТ",
                    }.get(p.kind, p.kind)
                    self.fx.floater(p.pos.x, p.pos.y - 6, label, S.GREEN, 0.9, 1)
                    pickup_cue = {
                        "repair": "pickup_repair",
                        "rapid": "pickup_rapid",
                        "triple": "pickup_triple",
                        "shield": "pickup_shield",
                    }.get(p.kind, "pickup")
                    self.sfx(pickup_cue, 0.55)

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
    def _draw_vertical_world(self) -> None:
        """Paint the safe 640x360 vertical gameplay view into ``self.world``."""
        world = self.world
        world.fill(S.VOID)
        parallax = (self.player.pos.x - S.WIDTH / 2)
        relay_x = 350 + (self.level.index * 23) % 48 - parallax * 0.018 + math.sin(self.t * 0.23) * 4
        draw_background(
            world, self.sky, self.planet, self.colony, self.beam, self.t,
            int(602 - parallax * 0.03), 124, 112,
            relay=self.relay, relay_x=relay_x, relay_y=self.relay_y,
            relay_accent=self.level.accent,
            env=self.env, env_parallax=parallax,
        )
        self.env.draw_mid(world, self.t, parallax)
        for lx, ly, phase, col in self.colony_lights:
            if math.sin(self.t * 1.8 + phase) > 0.35:
                world.fill(col, (int(lx), int(ly), 1, 1))
        self.stars.draw(world, self.t)
        for d in self.fg_dust:
            d[1] += d[2] * 0.016
            if d[1] > S.HEIGHT:
                d[1] = -2
            px, py = int(d[0] - parallax * 0.05) % S.WIDTH, int(d[1] + 43)
            if 0 <= py < S.HEIGHT - self.colony.get_height():
                world.fill(S.STEEL_DARK, (px, py, 1, 1))
        self._draw_vertical_objects(world)

    def _draw_vertical_objects(self, layer: pygame.Surface) -> None:
        draw_gravity_pulls(self, layer)
        for p in self.pickups:
            p.draw(layer)
        # The boss never appears in the vertical world during the intro or
        # during the crossfade into the orbital arena.
        if (
            self.boss is not None
            and not self.arena.active
            and self.state != "boss_intro"
            and getattr(self.boss, "visible", True)
        ):
            self.boss.draw(layer)
        for m in self.meteors:
            m.draw(layer)
        for e in self.enemies:
            e.draw(layer)
        for hz in self.hazards:
            hz.draw(layer)
        for b in self.bullets:
            b.draw(layer)
        draw_beam(self, layer)
        if not self.arena.active:
            self.player.draw(layer)
            self.fx.draw(layer)

    def _vertical_ext(self, ctx):
        fw, fh, ox, oy = ctx
        key = (fw, fh, ox, oy)
        cache = getattr(self, "_ext_cache", None)
        if cache is None:
            cache = self._ext_cache = {}
        if cache.get("vkey") != key:
            extra_h = max(0, fh - (oy + S.HEIGHT))
            cache["vkey"] = key
            cache["vsky"] = art.build_sky_ext(
                self.level.accent, seed=40 + self.level.index, watch=True,
                fw=fw, fh=fh, ox=ox, oy=oy)
            cache["vcolony"] = art.build_colony(width=fw, cx=fw // 2, extra_h=extra_h)
            cache["vbeam"] = art.build_beam_ext(oy + S.HEIGHT)
        return cache

    def _paint_vertical_frame(self, frame: pygame.Surface, ctx) -> None:
        fw, fh, ox, oy = ctx
        ext = self._vertical_ext(ctx)
        frame.blit(ext["vsky"], (0, 0))
        frame.blit(art.build_watch_landmarks(self.level.index, fw, fh, ox, oy), (0, 0))
        parallax = (self.player.pos.x - S.WIDTH / 2)
        self.env.draw_back_ext(frame, self.t, parallax, fw, fh, ox, oy)
        relay_x = 350 + (self.level.index * 23) % 48 - parallax * 0.018 + math.sin(self.t * 0.23) * 4
        art.draw_orbital_station(frame, self.relay, int(ox + relay_x),
                                 int(oy + self.relay_y), self.t, self.level.accent)
        art.blit_planet(frame, self.planet, ox + 602 - parallax * 0.03, oy + 124)
        pulse = 0.84 + 0.16 * math.sin(self.t * 1.7)
        beam = ext["vbeam"]
        beam.set_alpha(int(max(0, min(255, 112 * pulse))))
        frame.blit(beam, (ox + S.WIDTH // 2 - beam.get_width() // 2, 0))
        art.blit_glow(frame, ox + S.WIDTH / 2, oy + S.GROUND_Y - 12, 48, S.AMBER, 74 + int(28 * pulse))
        art.blit_glow(frame, ox + S.WIDTH / 2, oy + S.GROUND_Y - 14, 18, S.AMBER_HOT, 130 + int(50 * pulse))
        frame.blit(ext["vcolony"], (0, oy + S.HEIGHT - self.colony.get_height()))
        self.env.draw_mid_ext(frame, self.t, parallax, ox, oy)
        for lx, ly, phase, col in self.colony_lights:
            if math.sin(self.t * 1.8 + phase) > 0.35:
                px, py = int(ox + lx), int(oy + ly)
                if 0 <= px < fw and 0 <= py < fh:
                    frame.fill(col, (px, py, 1, 1))
        self.stars.draw(frame, self.t, frame=(fw, fh))
        for d in self.fg_dust:
            d[1] += d[2] * 0.016
            if d[1] > S.HEIGHT:
                d[1] = -2
            px, py = int(d[0] - parallax * 0.05) % S.WIDTH, int(d[1] + 43)
            if 0 <= py < S.HEIGHT - self.colony.get_height():
                frame.fill(S.STEEL_DARK, (ox + px, oy + py, 1, 1))
        layer = ext.get("vobj")
        if layer is None:
            layer = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            ext["vobj"] = layer
        layer.fill((0, 0, 0, 0))
        self._draw_vertical_objects(layer)
        frame.blit(layer, (ox, oy))

    def _populate_arena_layer(self) -> None:
        layer = self.arena_layer
        layer.fill((0, 0, 0, 0))
        # Materialisation portal while transitioning into the arena.
        if self.boss is not None and self.state == "arena_enter":
            p = self.arena.progress
            ax, ay = self.boss.pos.x, self.boss.pos.y
            art.blit_glow(layer, ax, ay, int(70 + 45 * p), S.MAGENTA,
                          int(95 * p))
            AA.draw_telegraph_ring(layer, (ax, ay), int(24 + 130 * p),
                                   S.MAGENTA, self.arena_time, 2)
            AA.draw_telegraph_ring(layer, (ax, ay), int(14 + 82 * p),
                                   S.AMBER, self.arena_time + 0.4, 1)
        draw_gravity_pulls(self, layer)
        for p in self.pickups:
            p.draw(layer)
        if self.boss is not None and getattr(self.boss, "visible", True):
            self.boss.draw(layer)
        for m in self.meteors:
            m.draw(layer)
        for e in self.enemies:
            e.draw(layer)
        for hz in self.hazards:
            hz.draw(layer)
        for b in self.bullets:
            b.draw(layer)
        draw_beam(self, layer)
        self.player.draw(layer)
        self.fx.draw(layer)

    def _draw_arena_world(self) -> None:
        view = self.arena_view
        view.fill(S.VOID)
        AA.draw_arena_background(view, self.arena.camera, self.arena_time,
                                 self.arena_bg_seed)
        self._populate_arena_layer()
        rect = self.arena.camera.view_rect()
        crop = self.arena_layer.subsurface(rect)
        self.arena_scaled.fill((0, 0, 0, 0))
        try:
            pygame.transform.scale(crop, (S.WIDTH, S.HEIGHT),
                                   self.arena_scaled)
        except TypeError:
            self.arena_scaled = pygame.transform.scale(crop, (S.WIDTH, S.HEIGHT))
        view.blit(self.arena_scaled, (0, 0))

    def _paint_arena_frame_view(self, target: pygame.Surface, ctx) -> None:
        """Render the arena (space backdrop + world crop) for the whole frame."""
        fw, fh, ox, oy = ctx
        AA.draw_arena_background_ext(target, self.arena.camera, self.arena_time,
                                     self.arena_bg_seed, fw, fh, ox, oy)
        self._populate_arena_layer()
        rect = self.arena.camera.view_rect()
        sx = S.WIDTH / max(1, rect.width)
        sy = S.HEIGHT / max(1, rect.height)
        frame_left = rect.left - ox / sx
        frame_top = rect.top - oy / sy
        frame_right = frame_left + fw / sx
        frame_bottom = frame_top + fh / sy
        ix0 = max(0, int(math.floor(frame_left)))
        iy0 = max(0, int(math.floor(frame_top)))
        ix1 = min(A.ARENA_W, int(math.ceil(frame_right)))
        iy1 = min(A.ARENA_H, int(math.ceil(frame_bottom)))
        if ix1 <= ix0 or iy1 <= iy0:
            return
        src = self.arena_layer.subsurface((ix0, iy0, ix1 - ix0, iy1 - iy0))
        dw = max(1, int(round((ix1 - ix0) * sx)))
        dh = max(1, int(round((iy1 - iy0) * sy)))
        dx = int(round((ix0 - frame_left) * sx))
        dy = int(round((iy0 - frame_top) * sy))
        scaled = pygame.transform.scale(src, (dw, dh))
        target.blit(scaled, (dx, dy))

    def _frame_buffers(self, ctx):
        fw, fh, ox, oy = ctx
        key = (fw, fh, ox, oy)
        cache = getattr(self, "_ext_cache", None)
        if cache is None:
            cache = self._ext_cache = {}
        if cache.get("fkey") != key:
            cache["fkey"] = key
            cache["scratch"] = pygame.Surface((fw, fh), 0, 32)
            cache["arena_tmp"] = pygame.Surface((fw, fh), pygame.SRCALPHA)
        return cache["scratch"], cache["arena_tmp"]

    def _paint_play_shades(self, frame: pygame.Surface, ctx, arena_active: bool) -> None:
        fw, fh, ox, oy = ctx
        if arena_active:
            F.vshade_top(frame, self.arena_top_shade, oy, 34)
            F.vshade_bottom(frame, self.arena_bottom_shade, oy, 22)
        else:
            F.vshade_top(frame, self.top_shade, oy, 46)
            F.vshade_bottom(frame, self.bottom_shade, oy, 34)

    def _paint_play_scrims(self, frame: pygame.Surface, ctx, arena_active: bool) -> None:
        """Full-frame overlays that must stay fixed while the world shakes."""
        fw, fh, ox, oy = ctx
        origin = (ox, oy)
        if self.state == "boss_intro":
            line = self._boss_intro_line()
            if line is not None:
                frame_shade(frame, S.VOID, 132)
                bot_h = dialogue_bottom_height(line.text)
                letterbox_frame(frame, 26, bot_h, origin)
                col = S.MAGENTA if line.portrait == "shepherd" else S.RED
                if int(self.t * 7) % 2 == 0:
                    pygame.draw.rect(frame, col, (0, oy, fw, 2))
                    pygame.draw.rect(frame, col, (0, oy + S.HEIGHT - 2, fw, 2))
        if self.boss_warn > 0 and not arena_active and int(self.boss_warn * 6) % 2 == 0:
            pygame.draw.rect(frame, S.RED_DIM, (0, oy, fw, 3))
            pygame.draw.rect(frame, S.RED_DIM, (0, oy + S.HEIGHT - 3, fw, 3))
        if arena_active and self.state == "arena_enter" and self.arena.progress < 0.42:
            if int(self.t * 9) % 2 == 0:
                col = S.MAGENTA if self.boss is not None and self.boss.kind == "shepherd" else S.RED
                pygame.draw.rect(frame, col, (0, oy, fw, 2))
                pygame.draw.rect(frame, col, (0, oy + S.HEIGHT - 2, fw, 2))
        if self.state == "title":
            frame_shade(frame, S.VOID, 120)
            frame_hlines(frame, S.VOID, 142, 80, origin)
            for y in (142, 222):
                pygame.draw.line(frame, S.AMBER_DIM, (0, oy + y), (fw, oy + y))
        if self.state == "cleared":
            frame_shade(frame, S.VOID, 150)
        if self.paused:
            frame_shade(frame, S.VOID, 216)
        if self.fx.flash > 0 and not self.fx.reduced_fx:
            alpha = int(90 * self.fx.flash)
            if alpha > 0:
                frame_shade(frame, self.fx.flash_color, alpha)
        if (
            self.player.alive
            and self.state == "play"
            and self.player.hull <= self.player.max_hull * 0.30
        ):
            a = int(34 + 24 * math.sin(self.t * 6))
            edge = pygame.Surface((fw, fh), pygame.SRCALPHA)
            for i, depth in enumerate((1, 3, 6, 10)):
                alpha = max(0, int(a * (1.0 - i * 0.24)))
                if alpha > 0:
                    pygame.draw.rect(edge, (*S.RED, alpha), (0, 0, fw, fh), depth)
            frame.blit(edge, (0, 0))

    def draw_frame(self, frame: pygame.Surface, origin: tuple[int, int]) -> None:
        fw, fh = frame.get_size()
        ox, oy = origin
        ctx = (fw, fh, ox, oy)
        scratch, arena_tmp = self._frame_buffers(ctx)
        arena_active = self.arena.active
        in_transition = arena_active and self.state == "arena_enter"
        scratch.fill(S.VOID)
        if arena_active:
            if in_transition:
                self._paint_vertical_frame(scratch, ctx)
                self._paint_arena_frame_view(arena_tmp, ctx)
                p = self.arena.progress
                fade = max(0.0, min(1.0, (p - 0.12) / 0.50))
                fade = fade * fade * (3.0 - 2.0 * fade)
                arena_tmp.set_alpha(int(255 * fade))
                scratch.blit(arena_tmp, (0, 0))
                arena_tmp.set_alpha(255)
            else:
                self._paint_arena_frame_view(scratch, ctx)
        else:
            self._paint_vertical_frame(scratch, ctx)
        # Whole-world screen shake (same offset the 640 view uses).
        shx, shy = self.fx.shake.offset
        frame.fill(S.VOID)
        frame.blit(scratch, (shx, shy))
        self._paint_play_shades(frame, ctx, arena_active)
        if in_transition:
            p = self.arena.progress
            warp_env = math.sin(math.pi * max(0.0, min(1.0, p)))
            AA.draw_warp_overlay(frame, p, self.arena_time,
                                 center=(fw * 0.5, fh * 0.5),
                                 strength=0.55 + 0.45 * warp_env,
                                 size=(fw, fh))
        self._paint_play_scrims(frame, ctx, arena_active)

    def draw_overlay(self, surf: pygame.Surface) -> None:
        arena_active = self.arena.active
        if arena_active:
            AA.draw_bounds_hint(surf, self.arena.camera, self.player.pos)
            if self.boss is not None and getattr(self.boss, "visible", True):
                AA.draw_offscreen_pointer(surf, self.arena.camera,
                                          self.boss.pos, S.MAGENTA,
                                          self.arena_time)
            AA.draw_offscreen_pointer(surf, self.arena.camera,
                                      self.player.pos, S.CYAN,
                                      self.arena_time)
        if self.wants_cursor_hidden():
            cpos = self.cursor_screen()
            if cpos is not None:
                art.draw_crosshair(surf, cpos.x, cpos.y, self.t, S.CYAN)
        if self.state == "boss_intro":
            self.draw_boss_intro(surf, shade=False, bars=False, rails=False)
            return
        self.draw_hud(surf)
        if self.boss_warn > 0 and not arena_active:
            self.draw_boss_warning(surf, rails=False)
        if arena_active and self.state == "arena_enter":
            self.draw_arena_enter_overlay(surf, rails=False)
        if self.state == "title":
            self.draw_title_card(surf, shade=False, band=False)
        if self.state == "cleared":
            self.draw_clear_card(surf, shade=False)
        if self.paused:
            self.draw_pause(surf, shade=False)

    def draw_arena_enter_overlay(self, surf: pygame.Surface, rails: bool = True) -> None:
        p = self.arena.progress
        if p < 0.42:
            col = S.MAGENTA if self.boss is not None and self.boss.kind == "shepherd" else S.RED
            if rails and int(self.t * 9) % 2 == 0:
                pygame.draw.rect(surf, col, (0, 0, S.WIDTH, 2))
                pygame.draw.rect(surf, col, (0, S.HEIGHT - 2, S.WIDTH, 2))
            font.draw(surf, "ТРЕВОГА", S.WIDTH // 2, 110, S.HUD_RED, 3,
                      "center", shadow=S.INK)
            if self.boss is not None:
                font.draw(surf, self.boss.name, S.WIDTH // 2, 142, S.AMBER, 2,
                          "center", shadow=S.INK)
            font.draw(surf, "ВЫХОД НА ОРБИТАЛЬНУЮ АРЕНУ", S.WIDTH // 2, 162,
                      S.STEEL, 1, "center", shadow=S.INK)

    def draw(self, surf: pygame.Surface) -> None:
        arena_active = self.arena.active
        if arena_active:
            in_transition = self.state == "arena_enter"
            self._draw_arena_world()
            if in_transition:
                self._draw_vertical_world()
                p = self.arena.progress
                fade = max(0.0, min(1.0, (p - 0.12) / 0.50))
                fade = fade * fade * (3.0 - 2.0 * fade)
                ox, oy = self.fx.shake.offset
                surf.fill(S.VOID)
                surf.blit(self.world, (ox, oy))
                self.arena_view.set_alpha(int(255 * fade))
                surf.blit(self.arena_view, (ox, oy))
                self.arena_view.set_alpha(255)
                warp_env = math.sin(math.pi * max(0.0, min(1.0, p)))
                AA.draw_warp_overlay(surf, p, self.arena_time,
                                     center=(S.WIDTH * 0.5, S.HEIGHT * 0.5),
                                     strength=0.55 + 0.45 * warp_env)
            else:
                ox, oy = self.fx.shake.offset
                surf.fill(S.VOID)
                surf.blit(self.arena_view, (ox, oy))
            surf.blit(self.arena_top_shade, (0, 0))
            surf.blit(self.arena_bottom_shade, (0, S.HEIGHT - 22))
            AA.draw_bounds_hint(surf, self.arena.camera, self.player.pos)
            if self.boss is not None and getattr(self.boss, "visible", True):
                AA.draw_offscreen_pointer(surf, self.arena.camera,
                                          self.boss.pos, S.MAGENTA,
                                          self.arena_time)
            AA.draw_offscreen_pointer(surf, self.arena.camera,
                                      self.player.pos, S.CYAN,
                                      self.arena_time)
        else:
            self._draw_vertical_world()
            ox, oy = self.fx.shake.offset
            surf.fill(S.VOID)
            surf.blit(self.world, (ox, oy))
            surf.blit(self.top_shade, (0, 0))
            surf.blit(self.bottom_shade, (0, S.HEIGHT - 34))

        if self.wants_cursor_hidden():
            cpos = self.cursor_screen()
            if cpos is not None:
                art.draw_crosshair(surf, cpos.x, cpos.y, self.t, S.CYAN)
        if self.state == "boss_intro":
            self.draw_boss_intro(surf)
            return
        self.draw_hud(surf)
        self.fx.draw_flash(surf)
        if self.boss_warn > 0 and not arena_active:
            self.draw_boss_warning(surf)
        if arena_active and self.state == "arena_enter":
            self.draw_arena_enter_overlay(surf)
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

        # colony (frozen and visually dimmed while inside the arena)
        arena_mode = self.arena_active
        font.draw(surf, "КОЛОНИЯ", 8, 21,
                  S.STEEL_MID if arena_mode else S.HUD_MUTED, 1)
        if self.echo_effect.colony_bonus and not arena_mode:
            font.draw(surf, self.echo_effect.hud_label, 116, 21, S.AMBER_HOT, 1,
                      "right", shadow=S.INK)
        cr = self.colony_hull / self.colony_max
        if arena_mode:
            ccol = S.STEEL_DARK
        else:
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

        if self.state == "play" and not arena_mode and not self.debug_no_spawn and self.echo_effect.sensor_lead:
            alerts = echo_choice.sensor_alerts(self.echo_effect, self.spawner, len(self.enemies))
            yy = 47 if self.boss is not None else 24
            font.draw(surf, "СЕНСОРЫ", cx, yy, S.CYAN, 1, "center", shadow=S.INK)
            # Short-lived advance warnings are drawn as text plus a progress LED;
            # color is supplementary, so they remain recognizable without color.
            for i, alert in enumerate(alerts):
                ax = cx + (2 * i - len(alerts) + 1) * 51
                warning = S.HUD_RED if alert.urgency >= 0.55 else S.AMBER_HOT
                chamfer_panel(surf, (ax - 46, yy + 10, 92, 15), S.VOID, 216,
                              S.CYAN_DARK, 2, warning)
                font.draw(surf, f"{alert.label} {alert.eta:.1f}С", ax, yy + 13, warning,
                          1, "center", shadow=S.INK)
                bar(surf, ax - 39, yy + 22, 78, 1, 1 - alert.eta / self.echo_effect.sensor_lead,
                    warning, S.CYAN_DARK)

        # boss bar on its own dark plate so the beacon beam never washes it out
        if self.boss is not None:
            bw = 128
            bx = cx - bw // 2
            chamfer_panel(surf, (bx - 5, 22, bw + 10, 21), S.VOID, 190, S.RED_DIM, 3, S.MAGENTA_DIM)
            name_col = S.HUD_MAGENTA
            if arena_mode and self.boss_warn > 0 and int(self.t * 7) % 2 == 0:
                name_col = S.WHITE
            font.draw(surf, self.boss.name, cx, 23, name_col, 1, "center", shadow=S.INK)
            bar(surf, bx, 32, bw, 4, self.boss.hp / self.boss.max_hp, S.MAGENTA, S.RED_DIM)
            # bright leading edge marks current health
            hx = bx + int(bw * max(0.0, min(1.0, self.boss.hp / self.boss.max_hp)))
            surf.fill(S.WHITE, (max(bx, min(bx + bw - 1, hx)), 32, 1, 4))
            # Phase pips: passed / current / upcoming use distinct colours.
            phase_count = 3 if getattr(self.boss, "kind", "") == "shepherd" else 2
            cur_phase = max(1, min(phase_count, int(getattr(self.boss, "phase", 1))))
            for i in range(phase_count):
                px = cx + (i - (phase_count - 1) * 0.5) * 10
                py = 39
                if i + 1 < cur_phase:
                    fill_col = S.MAGENTA_DIM
                elif i + 1 == cur_phase:
                    fill_col = S.AMBER_HOT
                else:
                    fill_col = S.STEEL_DARK
                pts = [(px, py - 3), (px + 3, py), (px, py + 3), (px - 3, py)]
                pygame.draw.polygon(surf, fill_col, pts)
                pygame.draw.polygon(surf, S.CYAN_DARK, pts, 1)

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
        name = progression.weapon_name(self.player.weapon)
        text = f"ОРУЖИЕ: {name}"
        width = max(118, min(236, font.text_width(text, 1) + 14))
        if getattr(self.player, "weapon", "") == "beam":
            width = max(width, 196)
        plate = pygame.Rect(3, 51, width, 13)
        chamfer_panel(surf, plate, S.VOID, 206, S.CYAN_DARK, 2, S.CYAN_DIM)
        font.draw(surf, text, 8, 54, S.CYAN, 1, shadow=S.INK)
        if getattr(self.player, "weapon", "") == "beam" and getattr(self, "beam_state", None) is not None:
            bs = self.beam_state
            bx = 126
            bw = 58
            if bs.recharging:
                font.draw(surf, f"ПЕРЕЗАРЯДКА {bs.recharge_t:.1f}", bx, 54, S.AMBER, 1, shadow=S.INK)
            else:
                bar(surf, bx, 58, bw, 3, bs.charge_ratio,
                    S.RED if bs.charge_ratio < 0.25 else S.CYAN, S.CYAN_DARK)

    def draw_boss_intro(self, surf: pygame.Surface, shade: bool = True,
                        bars: bool = True, rails: bool = True) -> None:
        line = self._boss_intro_line()
        if line is None:
            return
        if shade:
            wash = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            wash.fill((*S.VOID, 132))
            surf.blit(wash, (0, 0))
        top_h = 26
        bot_h = dialogue_bottom_height(line.text)
        if bars:
            letterbox(surf, top_h, bot_h)
        # red/magenta alert frame
        col = S.MAGENTA if line.portrait == "shepherd" else S.RED
        if rails and int(self.t * 7) % 2 == 0:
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

    def draw_boss_warning(self, surf: pygame.Surface, rails: bool = True) -> None:
        t = self.boss_warn
        if rails and int(t * 6) % 2 == 0:
            pygame.draw.rect(surf, S.RED_DIM, (0, 0, S.WIDTH, 3))
            pygame.draw.rect(surf, S.RED_DIM, (0, S.HEIGHT - 3, S.WIDTH, 3))
        font.draw(surf, "ТРЕВОГА", S.WIDTH / 2, 112, S.HUD_RED, 3, "center", shadow=S.INK)
        name = self.boss.name if self.boss is not None else ""
        font.draw(surf, name, S.WIDTH / 2, 146, S.AMBER, 2, "center", shadow=S.INK)
        font.draw(surf, "РОЙ НАРУШИЛ ГРАНИЦУ СВЕТА", S.WIDTH / 2, 168, S.STEEL, 1, "center")

    def draw_title_card(self, surf: pygame.Surface, shade: bool = True,
                        band: bool = True) -> None:
        if shade:
            wash = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            wash.fill((*S.VOID, 120))
            surf.blit(wash, (0, 0))
        if band:
            pygame.draw.rect(surf, S.VOID, (0, 142, S.WIDTH, 80))
            pygame.draw.line(surf, S.AMBER_DIM, (0, 142), (S.WIDTH, 142))
            pygame.draw.line(surf, S.AMBER_DIM, (0, 222), (S.WIDTH, 222))
        font.draw(surf, f"ВАХТА {self.level.index}", S.WIDTH / 2, 150, S.AMBER, 1, "center")
        font.draw(surf, story.WATCH_NAMES.get(self.level.index, ""), S.WIDTH / 2, 162, S.WHITE, 3, "center", shadow=S.INK)
        font.draw(surf, story.WATCH_TAGLINES.get(self.level.index, ""), S.WIDTH / 2, 190, S.HUD_MUTED, 1, "center")
        if int(self.t * 2) % 2 == 0:
            font.draw(surf, "ПРОБЕЛ — НАЧАТЬ", S.WIDTH / 2, 206, S.CYAN_DIM, 1, "center")

    def draw_clear_card(self, surf: pygame.Surface, shade: bool = True) -> None:
        if shade:
            wash = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            wash.fill((*S.VOID, 150))
            surf.blit(wash, (0, 0))
        font.draw(surf, "ВАХТА ПРОЙДЕНА", S.WIDTH / 2, 118, S.HUD_GREEN, 2, "center", shadow=S.INK)
        font.draw(surf, f"СЧЁТ {self.score:06d}", S.WIDTH / 2, 146, S.WHITE, 1, "center")
        font.draw(surf, f"ОСКОЛКИ {self.shards}   ЛУЧШЕЕ КОМБО x{self.best_combo}", S.WIDTH / 2, 164, S.STEEL, 1, "center")
        font.draw(surf, f"+{self.sparks} ИСКР", S.WIDTH / 2, 180, S.AMBER, 1, "center", shadow=S.INK)
        if self.level.index < S.WATCH_COUNT:
            font.draw(surf, f"ДАЛЬШЕ: ВАХТА {self.level.index + 1}", S.WIDTH / 2, 200, S.AMBER, 1, "center")

    def draw_pause(self, surf: pygame.Surface, shade: bool = True) -> None:
        if shade:
            wash = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            wash.fill((*S.VOID, 216))
            surf.blit(wash, (0, 0))
        panel(surf, (S.WIDTH // 2 - 200, 82, 400, 168), 235, S.AMBER_DIM)
        font.draw(surf, "ПАУЗА", S.WIDTH / 2, 94, S.AMBER, 3, "center", shadow=S.INK)
        rows = [
            "← → / A D  ДВИЖЕНИЕ     ↑ ↓ / W S  ВЫСОТА",
            "МЫШЬ  ПРИЦЕЛ 360 ГРАДУСОВ  ЛКМ / ПРОБЕЛ / Z  ОГОНЬ",
            "SHIFT  РЫВОК           CTRL / X  ТОЧНЫЙ ХОД",
            "1–5 — СМЕНА ОРУЖИЯ (КУПЛЕННОЕ)",
            "В АРЕНЕ КОЛОНИЯ ВНЕ ОПАСНОСТИ — БЕРЕГИ КОРПУС",
        ]
        y = 128
        for row in rows:
            font.draw(surf, row, S.WIDTH / 2, y,
                      S.STEEL if row != rows[-1] else S.HUD_MUTED, 1, "center")
            y += 14
        font.draw(surf, "ESC — ПРОДОЛЖИТЬ     Q — В МЕНЮ", S.WIDTH / 2, 224, S.CYAN, 1, "center")


# ---------------------------------------------------------------------------
# Chapter complete
# ---------------------------------------------------------------------------

class ChapterCompleteScene(Scene):
    """Milestone card shown after the final boss of a chapter is defeated.

    For chapter 1 this appears only after watch 12 and its boss epilogue; it
    never shows a chapter label at the start of the game.  The card is
    data-driven from :mod:`game.campaign`, so later chapters reuse it as-is.
    """

    AUTO_ADVANCE = 7.0

    def __init__(self, app, chapter, on_done):
        super().__init__(app)
        self.chapter = chapter
        self.on_done = on_done
        self.title_text = chapter.title          # "Глава 1 завершена"
        self.headline = chapter.title            # lowercase glyphs share the uppercase shapes
        self.subtitle = chapter.subtitle
        self.done = False
        self.sky = art.dim_sprite(art.build_sky(S.NEBULA_B, seed=311, watch=True), 0.72)
        self.stars = Starfield(seed=311, density=1.05)
        self.stars.comets = []
        self.planet = art.dim_sprite(art.build_hero_planet(48), 0.62)
        self.colony = art.build_colony()
        self.beam = art.build_beam()
        self.punch = 10
        self.bloom = 66

    def on_enter(self) -> None:
        try:
            self.app.audio.music("chapter_complete")
            self.app.audio.ambience("colony")
            self.app.audio.play("chapter_complete", 0.6)
        except Exception:
            pass

    def advance(self) -> None:
        if self.done:
            return
        self.done = True
        try:
            self.app.audio.play("ui_confirm")
        except Exception:
            pass
        cb = self.on_done
        self.on_done = None
        if cb is not None:
            cb()

    def handle_event(self, event) -> None:
        if event.type != pygame.KEYDOWN or self.done:
            return
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE,
                         pygame.K_ESCAPE, pygame.K_e):
            self.advance()

    def update(self, dt: float) -> None:
        super().update(dt)
        self.stars.update(dt, 0.28)
        if not self.done and self.t >= self.AUTO_ADVANCE:
            self.advance()

    def _chapter_ext(self, ctx):
        fw, fh, ox, oy = ctx
        key = (fw, fh, ox, oy)
        cache = getattr(self, "_ext_cache", None)
        if cache is None:
            cache = self._ext_cache = {}
        if cache.get("key") != key:
            extra_h = max(0, fh - (oy + S.HEIGHT))
            cache.clear()
            cache["key"] = key
            cache["sky"] = art.dim_sprite(
                art.build_sky_ext(S.NEBULA_B, seed=311, watch=True,
                                  fw=fw, fh=fh, ox=ox, oy=oy), 0.72)
            cache["colony"] = art.build_colony(width=fw, cx=fw // 2, extra_h=extra_h)
            cache["beam"] = art.build_beam_ext(oy + S.HEIGHT)
        return cache

    def draw_frame(self, frame: pygame.Surface, origin: tuple[int, int]) -> None:
        fw, fh = frame.get_size()
        ox, oy = origin
        ext = self._chapter_ext((fw, fh, ox, oy))
        frame.blit(ext["sky"], (0, 0))
        self.stars.draw(frame, self.t, frame=(fw, fh))
        pulse = 0.6 + 0.4 * math.sin(self.t * 1.8)
        cx, cy = ox + S.WIDTH // 2, oy + 130
        art.blit_glow(frame, cx, cy, int(190 + 18 * pulse), S.AMBER, int(46 + 18 * pulse))
        art.blit_glow(frame, cx, cy, int(96 + 10 * pulse), S.CYAN, 34)
        for i in range(3):
            phase = (self.t * 0.36 + i / 3.0) % 1.0
            radius = int(48 + phase * 150)
            col = S.AMBER if i % 2 == 0 else S.CYAN
            width = 2 if phase < 0.55 else 1
            pygame.draw.circle(frame, col, (cx, cy), radius, width)
        art.blit_planet(frame, self.planet, ox + 548, oy + 92)
        frame.blit(ext["colony"], (0, oy + S.HEIGHT - self.colony.get_height()))
        beam = ext["beam"]
        beam.set_alpha(int(58 + 20 * pulse))
        frame.blit(beam, (ox + S.WIDTH // 2 - beam.get_width() // 2, 0))
        frame_shade(frame, S.VOID, 74)

    def draw_overlay(self, surf: pygame.Surface) -> None:
        # Centre plaque.
        plaque = pygame.Rect(92, 72, S.WIDTH - 184, 154)
        chamfer_panel(surf, plaque, S.DEEP, 224, S.CYAN_DIM, 5, S.AMBER)
        font.draw(surf, "ГЛАВА ЗАВЕРШЕНА", S.WIDTH // 2, 88, S.CYAN, 1, "center", shadow=S.INK)
        font.draw(surf, self.headline, S.WIDTH // 2, 106, S.AMBER_HOT, 3, "center", shadow=S.INK)
        pygame.draw.line(surf, S.AMBER_DIM, (plaque.x + 40, 140), (plaque.right - 40, 140), 1)
        font.draw(surf, self.subtitle, S.WIDTH // 2, 150, S.WHITE, 1, "center", shadow=S.INK)
        font.draw(surf, getattr(self.chapter, "completion_footer", "ПЕРВАЯ ГЛАВА ПРОЙДЕНА. СВЕТ ДЕРЖИТСЯ."),
                  S.WIDTH // 2, 168, S.STEEL, 1, "center")
        font.draw(surf, getattr(self.chapter, "completion_next", "ДАЛЬШЕ: КОНЦОВКА И ТИТРЫ"),
                  S.WIDTH // 2, 184, S.HUD_MUTED, 1, "center")
        if int(self.t * 2) % 2 == 0:
            font.draw(surf, "ENTER — ПРОДОЛЖИТЬ", S.WIDTH // 2, 204, S.AMBER, 1, "center", shadow=S.INK)

    def draw(self, surf: pygame.Surface) -> None:
        surf.blit(self.sky, (0, 0))
        self.stars.draw(surf, self.t)
        # Slow rising light column behind the milestone card.
        pulse = 0.6 + 0.4 * math.sin(self.t * 1.8)
        art.blit_glow(surf, S.WIDTH / 2, 130, int(190 + 18 * pulse), S.AMBER, int(46 + 18 * pulse))
        art.blit_glow(surf, S.WIDTH / 2, 130, int(96 + 10 * pulse), S.CYAN, 34)
        # Animated expanding chapter rings.
        for i in range(3):
            phase = (self.t * 0.36 + i / 3.0) % 1.0
            radius = int(48 + phase * 150)
            col = S.AMBER if i % 2 == 0 else S.CYAN
            width = 2 if phase < 0.55 else 1
            pygame.draw.circle(surf, col, (S.WIDTH // 2, 130), radius, width)
        art.blit_planet(surf, self.planet, 548, 92)
        surf.blit(self.colony, (0, S.HEIGHT - self.colony.get_height()))
        # Beacon beam from the colony, static base.
        beam_alpha = int(58 + 20 * pulse)
        self.beam.set_alpha(beam_alpha)
        surf.blit(self.beam, (S.WIDTH // 2 - self.beam.get_width() // 2, 0))
        dark = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
        dark.fill((*S.VOID, 74))
        surf.blit(dark, (0, 0))
        # Centre plaque.
        plaque = pygame.Rect(92, 72, S.WIDTH - 184, 154)
        chamfer_panel(surf, plaque, S.DEEP, 224, S.CYAN_DIM, 5, S.AMBER)
        font.draw(surf, "ГЛАВА ЗАВЕРШЕНА", S.WIDTH // 2, 88, S.CYAN, 1, "center", shadow=S.INK)
        font.draw(surf, self.headline, S.WIDTH // 2, 106, S.AMBER_HOT, 3, "center", shadow=S.INK)
        pygame.draw.line(surf, S.AMBER_DIM, (plaque.x + 40, 140), (plaque.right - 40, 140), 1)
        font.draw(surf, self.subtitle, S.WIDTH // 2, 150, S.WHITE, 1, "center", shadow=S.INK)
        font.draw(surf, getattr(self.chapter, "completion_footer", "ПЕРВАЯ ГЛАВА ПРОЙДЕНА. СВЕТ ДЕРЖИТСЯ."),
                  S.WIDTH // 2, 168, S.STEEL, 1, "center")
        font.draw(surf, getattr(self.chapter, "completion_next", "ДАЛЬШЕ: КОНЦОВКА И ТИТРЫ"),
                  S.WIDTH // 2, 184, S.HUD_MUTED, 1, "center")
        if int(self.t * 2) % 2 == 0:
            font.draw(surf, "ENTER — ПРОДОЛЖИТЬ", S.WIDTH // 2, 204, S.AMBER, 1, "center", shadow=S.INK)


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
        # Defeat has its own low, broken theme and sting (not the ending
        # music and not a single hurt blip).
        self.app.audio.music("gameover")
        self.app.audio.ambience("colony")
        self.app.audio.play("defeat", 0.62)

    def handle_event(self, event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if event.key in (pygame.K_r, pygame.K_RETURN, pygame.K_SPACE):
            self.app.audio.play("ui_confirm")
            self.app.retry_watch()
        elif event.key in (pygame.K_ESCAPE, pygame.K_q):
            self.app.audio.play("ui_back")
            self.app.quit_to_menu()

    def update(self, dt: float) -> None:
        super().update(dt)
        self.stars.update(dt, 0.3)

    def _gameover_ext(self, ctx):
        fw, fh, ox, oy = ctx
        key = (fw, fh, ox, oy)
        cache = getattr(self, "_ext_cache", None)
        if cache is None:
            cache = self._ext_cache = {}
        if cache.get("key") != key:
            cache.clear()
            cache["key"] = key
            cache["sky"] = art.build_sky_ext(S.NEBULA_C, seed=77, fw=fw, fh=fh, ox=ox, oy=oy)
        return cache

    def draw_frame(self, frame: pygame.Surface, origin: tuple[int, int]) -> None:
        fw, fh = frame.get_size()
        ox, oy = origin
        ext = self._gameover_ext((fw, fh, ox, oy))
        frame.blit(ext["sky"], (0, 0))
        self.stars.draw(frame, self.t, frame=(fw, fh))
        pygame.draw.rect(frame, S.RED_DIM, (0, oy, fw, 2))
        pygame.draw.rect(frame, S.RED_DIM, (0, oy + S.HEIGHT - 2, fw, 2))

    def draw_overlay(self, surf: pygame.Surface) -> None:
        # glitch title
        ox = int(math.sin(self.t * 3.1) * 2)
        font.draw(surf, "СИГНАЛ ПОТЕРЯН", S.WIDTH / 2 + ox, 88, S.HUD_RED, 3, "center", shadow=S.INK)
        font.draw(surf, "СИГНАЛ ПОТЕРЯН", S.WIDTH / 2 - ox, 88, S.MAGENTA_DIM, 3, "center")
        reason = "КОРПУС РАЗРУШЕН" if self.reason == "hull" else "КОЛОНИЯ ПОТЕРЯНА"
        font.draw(surf, reason, S.WIDTH / 2, 120, S.STEEL, 1, "center")
        panel(surf, (120, 142, S.WIDTH - 240, 72), 150, S.RED_DIM)
        rows = [
            ("ВАХТА", f"{self.stats.get('watch', 1)}/{campaign.total_watches()}"),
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
            ("ВАХТА", f"{self.stats.get('watch', 1)}/{campaign.total_watches()}"),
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
        self.app.audio.music(f"ending_{self.kind}")
        if self.kind == "silence":
            self.app.audio.stop_ambience()
        else:
            self.app.audio.ambience("colony")
        # Epilogue replays the ending's own version of the beacon signal.
        self.app.audio.play(f"beacon_{self.kind}", 0.55)

    def handle_event(self, event) -> None:
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_ESCAPE):
            self.app.audio.play("ui_confirm")
            self.app.show_credits()

    def update(self, dt: float) -> None:
        super().update(dt)
        self.stars.update(dt, 0.25)

    def _epilogue_ext(self, ctx):
        fw, fh, ox, oy = ctx
        key = (fw, fh, ox, oy)
        cache = getattr(self, "_ext_cache", None)
        if cache is None:
            cache = self._ext_cache = {}
        if cache.get("key") != key:
            extra_h = max(0, fh - (oy + S.HEIGHT))
            cache.clear()
            cache["key"] = key
            cache["sky"] = art.build_sky_ext(
                S.NEBULA_C if self.kind != "true" else S.NEBULA_B, seed=90,
                fw=fw, fh=fh, ox=ox, oy=oy)
            cache["colony"] = art.build_colony(width=fw, cx=fw // 2, extra_h=extra_h)
            cache["beam"] = art.build_beam_ext(oy + S.HEIGHT)
        return cache

    def draw_frame(self, frame: pygame.Surface, origin: tuple[int, int]) -> None:
        fw, fh = frame.get_size()
        ox, oy = origin
        ext = self._epilogue_ext((fw, fh, ox, oy))
        frame.blit(ext["sky"], (0, 0))
        art.blit_planet(frame, self.planet, ox + 542, oy + 64)
        pulse = 0.84 + 0.16 * math.sin(self.t * 1.7)
        beam_alpha = 130 if self.kind == "true" else 60
        beam = ext["beam"]
        beam.set_alpha(int(max(0, min(255, beam_alpha * pulse))))
        frame.blit(beam, (ox + S.WIDTH // 2 - beam.get_width() // 2, 0))
        art.blit_glow(frame, ox + S.WIDTH / 2, oy + S.GROUND_Y - 12, 48, S.AMBER, 74 + int(28 * pulse))
        art.blit_glow(frame, ox + S.WIDTH / 2, oy + S.GROUND_Y - 14, 18, S.AMBER_HOT, 130 + int(50 * pulse))
        frame.blit(ext["colony"], (0, oy + S.HEIGHT - self.colony.get_height()))
        self.stars.draw(frame, self.t, frame=(fw, fh))
        letterbox_frame(frame, 24, 40, origin)

    def draw_overlay(self, surf: pygame.Surface) -> None:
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

    def draw(self, surf: pygame.Surface) -> None:
        draw_background(surf, self.sky, self.planet, self.colony, self.beam, self.t, 542, 64,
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
    """Final credits with a Star Wars style perspective crawl."""

    VANISH_Y_RATIO = 0.19          # vanishing point raised (a bit higher)
    NEAR_OFFSET_RATIO = 0.14       # near edge sits further below the screen
    DEPTH_SPAN_RATIO = 0.30        # world travel per unit of depth
    ZOOM = 1.95                    # near-plane magnification (bigger, wider)
    Z_FADE_START = 2.4
    Z_FADE_END = 3.4
    # 30% slower than the original 22 px/s crawl -> ~70% of the old speed.
    BASE_CRAWL_SPEED_RATIO = 22.0 / 360.0
    SPEED_SCALE = 0.70
    CRAWL_SPEED_RATIO = BASE_CRAWL_SPEED_RATIO * SPEED_SCALE
    # Rendered glyph scale for body / heading lines (larger than before).
    BODY_FONT_SCALE = 2
    HEAD_FONT_SCALE = 3

    def __init__(self, app, stats: dict):
        super().__init__(app)
        self.stats = stats
        self.stars = Starfield(seed=111, density=1.2)
        self.scroll = 0.0
        self.steps = [30 if scale > 1 else 20 for _, scale in story.CREDITS]
        self.total_h = sum(self.steps)
        self.offsets: list[float] = []
        acc = 0.0
        for step in self.steps:
            self.offsets.append(acc)
            acc += step
        self.finished = False
        self._line_surfaces: list[pygame.Surface] = []
        for text, scale in story.CREDITS:
            color = S.WHITE if scale > 1 else S.STEEL
            gscale = self.HEAD_FONT_SCALE if scale > 1 else self.BODY_FONT_SCALE
            fg = font.render(text, color, gscale)
            shadow = font.render(text, S.INK, gscale)
            off = gscale
            w = max(fg.get_width(), shadow.get_width() + off)
            h = max(fg.get_height(), shadow.get_height() + off)
            line = pygame.Surface((max(1, w), max(1, h)), pygame.SRCALPHA)
            line.blit(shadow, (off, off))
            line.blit(fg, (0, 0))
            self._line_surfaces.append(line)

    @property
    def vanish_y(self) -> float:
        return S.HEIGHT * self.VANISH_Y_RATIO

    @property
    def depth_span(self) -> float:
        return max(1.0, S.HEIGHT * self.DEPTH_SPAN_RATIO)

    @property
    def near_k(self) -> float:
        return max(1.0, (S.HEIGHT * (1.0 + self.NEAR_OFFSET_RATIO)) - self.vanish_y)

    @property
    def crawl_speed(self) -> float:
        return max(1.0, S.HEIGHT * self.CRAWL_SPEED_RATIO)

    @property
    def finish_scroll(self) -> float:
        last = self.offsets[-1] if self.offsets else 0.0
        return last + self.depth_span * (self.Z_FADE_END - 1.0) + 24.0

    def on_enter(self) -> None:
        self.app.audio.music("credits")
        self.app.audio.ambience("colony")

    def handle_event(self, event) -> None:
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_ESCAPE):
            self.app.audio.play("ui_confirm")
            if not self.finished:
                self.finished = True
            else:
                self.app.quit_to_menu()

    def update(self, dt: float) -> None:
        super().update(dt)
        self.stars.update(dt, 0.4)
        if not self.finished:
            self.scroll += dt * self.crawl_speed
            if self.scroll > self.finish_scroll:
                self.finished = True

    def _draw_crawl_line(self, surf: pygame.Surface, line: pygame.Surface,
                         offset: float) -> float | None:
        width, height = surf.get_size()
        depth_span = max(1.0, height * self.DEPTH_SPAN_RATIO)
        vanish_y = height * self.VANISH_Y_RATIO
        near_k = max(1.0, height * (1.0 + self.NEAR_OFFSET_RATIO) - vanish_y)
        depth = 1.0 + (self.scroll - offset) / depth_span
        if depth <= 0.05:
            return None
        if depth >= self.Z_FADE_END:
            return None
        if depth <= self.Z_FADE_START:
            alpha = 255.0
        else:
            t = (depth - self.Z_FADE_START) / max(1e-6, self.Z_FADE_END - self.Z_FADE_START)
            alpha = max(0.0, min(1.0, 1.0 - t)) * 255.0
        if alpha <= 0.0:
            return depth

        src_w, src_h = line.get_size()
        center_y = vanish_y + near_k / depth
        screen_h = src_h * self.ZOOM / depth
        top_y = center_y - screen_h * 0.5
        start_y = max(0, int(math.floor(top_y)))
        end_y = min(height, int(math.ceil(top_y + screen_h)))
        if start_y >= end_y:
            return depth

        cx = width * 0.5
        alpha_i = int(max(0, min(255, round(alpha))))
        for y in range(start_y, end_y):
            v = (y + 0.5 - top_y) / max(1e-6, screen_h)
            if v < 0.0 or v >= 1.0:
                continue
            src_y = min(src_h - 1, max(0, int(v * src_h)))
            scale = self.ZOOM * max(0.0, (y + 0.5 - vanish_y)) / near_k
            if scale <= 0.0:
                continue
            w = max(1, int(round(src_w * scale)))
            row = line.subsurface((0, src_y, src_w, 1))
            scaled = pygame.transform.scale(row, (w, 1))
            if alpha_i < 255:
                scaled.set_alpha(alpha_i)
            surf.blit(scaled, (int(round(cx)) - w // 2, y))
        return depth

    def draw_frame(self, frame: pygame.Surface, origin: tuple[int, int]) -> None:
        fw, fh = frame.get_size()
        frame.fill(S.VOID)
        self.stars.draw(frame, self.t, frame=(fw, fh))

    def draw_overlay(self, surf: pygame.Surface) -> None:
        if not self.finished:
            width, height = surf.get_size()
            last_depth = 0.0
            for line, offset in zip(self._line_surfaces, self.offsets):
                depth = self._draw_crawl_line(surf, line, offset)
                if depth is not None:
                    last_depth = max(last_depth, depth)
            if last_depth > (self.Z_FADE_START + self.Z_FADE_END) * 0.5:
                font.draw(surf, "ENTER — ПРОПУСТИТЬ", width / 2, height - 12, S.CYAN_DIM, 1, "center")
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

    def draw(self, surf: pygame.Surface) -> None:
        surf.fill(S.VOID)
        self.stars.draw(surf, self.t)
        if not self.finished:
            width, height = surf.get_size()
            last_depth = 0.0
            for line, offset in zip(self._line_surfaces, self.offsets):
                depth = self._draw_crawl_line(surf, line, offset)
                if depth is not None:
                    last_depth = max(last_depth, depth)
            if last_depth > (self.Z_FADE_START + self.Z_FADE_END) * 0.5:
                font.draw(surf, "ENTER — ПРОПУСТИТЬ", width / 2, height - 12, S.CYAN_DIM, 1, "center")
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
