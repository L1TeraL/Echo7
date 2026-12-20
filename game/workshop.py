"""Workshop UI: the sparks catalogue panel and its title-menu scene.

``WorkshopPanel`` is shared by the title's ``WorkshopScene`` and the safe
station screens (briefing / choice / failure).  It only talks to the running
``App`` through ``app.progress``, ``app._save()`` and ``app.audio.play()`` so
it never depends on ``station.py``.
"""
from __future__ import annotations

import math

import pygame

from . import art
from . import font
from . import progression
from . import settings as S
from .fx import Starfield
from .preview import WorkshopPreview
from .scenes import Scene, chamfer_panel, panel


TAB_KEYS = ("weapons", "ship", "station")
TAB_LABELS = ("ОРУЖИЕ", "КОРАБЛЬ", "СТАНЦИЯ")
TRACK_FOR_TAB = {"ship": "ship", "station": "station"}

PANEL_RECT = pygame.Rect(14, 8, 612, 344)
LEFT_RECT = pygame.Rect(22, 62, 190, 236)
PREVIEW_RECT = pygame.Rect(218, 62, 188, 236)
RIGHT_RECT = pygame.Rect(412, 62, 206, 236)
ROW_TOP = 66
ROW_STEP = 51
ROW_HEIGHT = 46
MESSAGE_TIME = 1.8

TRIPLE_TEXT = {
    "impulse": "Три луча: центр и +-11 гр.",
    "fan": "Пять лучей: 3 параллельных и 2 внешних под +-11 гр.",
    "lancet": "Три пробивающих луча: центр и +-11 гр.",
    "plasma": "Три сгустка: центр и +-11 гр.",
}

FAIL_MESSAGES = {"НЕ ХВАТАЕТ ИСКР", "МАКС. УРОВЕНЬ"}


def _ui_text(text: str) -> str:
    """Make sure every glyph used by the 5x7 font exists."""
    return (
        str(text)
        .replace("−", "-")
        .replace("±", "+-")
        .replace("°", " гр.")
        .replace("×", "x")
    )


def _fmt_cd(value: float) -> str:
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return text or "0"


class WorkshopPanel:
    """Modal keyboard-driven catalogue with tabs, rows and instant purchases."""

    def __init__(self, app, on_purchase=None):
        self.app = app
        self.on_purchase = on_purchase
        self.t = 0.0
        self.tab = 0
        # Remember the highlighted row per tab; initially weapons point at the
        # saved active weapon.
        active = progression.active_weapon(app.progress)
        if active not in progression.WEAPON_ORDER:
            active = "impulse"
        self.rows = [
            progression.WEAPON_ORDER.index(active),
            0,
            0,
        ]
        self.message = ""
        self.message_t = 0.0
        self.message_color = S.AMBER
        self.preview = WorkshopPreview()

    # -- state helpers -------------------------------------------------
    @property
    def progress(self) -> dict:
        return self.app.progress

    @property
    def tab_key(self) -> str:
        return TAB_KEYS[self.tab]

    @property
    def track(self) -> str | None:
        return TRACK_FOR_TAB.get(self.tab_key)

    @property
    def row_index(self) -> int:
        return self.rows[self.tab]

    @row_index.setter
    def row_index(self, value: int) -> None:
        self.rows[self.tab] = int(value)

    def row_ids(self, tab: int | None = None) -> tuple[str, ...]:
        key = TAB_KEYS[self.tab if tab is None else tab]
        if key == "weapons":
            return progression.WEAPON_ORDER
        return progression.UPGRADE_ORDER[key]

    def current_id(self) -> str:
        rows = self.row_ids()
        return rows[self.row_index % len(rows)]

    def selected_id(self) -> str:
        """Public alias used by tooling/tests."""
        return self.current_id()

    @property
    def balance(self) -> int:
        return progression.sparks(self.progress)

    def update(self, dt: float) -> None:
        self.t += dt
        if self.message_t > 0.0:
            self.message_t = max(0.0, self.message_t - dt)
            if self.message_t <= 0.0:
                self.message = ""
        self.preview.set_item(self.tab_key, self.current_id(), self.progress)
        self.preview.update(dt, self.progress)

    def _say(self, text: str, good: bool | None = None) -> None:
        self.message = text
        self.message_t = MESSAGE_TIME
        if good is None:
            good = text not in FAIL_MESSAGES and text != "АКТИВНО"
        self.message_color = S.HUD_GREEN if good else (S.HUD_MUTED if text == "АКТИВНО" else S.HUD_RED)

    def _play(self, name: str, volume: float = 0.6) -> None:
        try:
            self.app.audio.play(name, volume)
        except Exception:
            pass

    def _persist(self) -> None:
        try:
            self.app._save()
        except OSError:
            # A failed disk write must never crash the game; the in-memory
            # purchase still applies for the current session.
            pass

    # -- input ---------------------------------------------------------
    def handle_event(self, event) -> str | None:
        """Handle one key event; returns ``"close"`` for Esc/B."""
        if event.type != pygame.KEYDOWN:
            return None
        key = event.key
        if key in (pygame.K_ESCAPE, pygame.K_b):
            self._play("ui")
            return "close"
        if key in (pygame.K_LEFT, pygame.K_a):
            self.tab = (self.tab - 1) % len(TAB_KEYS)
            self._play("ui")
        elif key in (pygame.K_RIGHT, pygame.K_d):
            self.tab = (self.tab + 1) % len(TAB_KEYS)
            self._play("ui")
        elif key in (pygame.K_UP, pygame.K_w):
            count = len(self.row_ids())
            self.row_index = (self.row_index - 1) % count
            self._play("ui")
        elif key in (pygame.K_DOWN, pygame.K_s):
            count = len(self.row_ids())
            self.row_index = (self.row_index + 1) % count
            self._play("ui")
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_e):
            self.activate()
        return None

    def activate(self) -> str:
        """Perform the contextual action on the highlighted row."""
        key = self.tab_key
        item_id = self.current_id()
        if key == "weapons":
            return self._activate_weapon(item_id)
        track = TRACK_FOR_TAB[key]
        return self._activate_upgrade(track, item_id)

    def _activate_weapon(self, weapon_id: str) -> str:
        spec = progression.WEAPONS.get(weapon_id)
        if spec is None:
            return "none"
        owned = progression.owned_weapons(self.progress)
        active = progression.active_weapon(self.progress)
        if weapon_id == active:
            self._say("АКТИВНО", good=None)
            return "active"
        if weapon_id in owned:
            if progression.select_weapon(self.progress, weapon_id):
                self._persist()
                self._play("ui", 0.7)
                self._say("ВЫБРАНО", good=True)
                if self.on_purchase:
                    self.on_purchase("weapon", weapon_id)
                return "selected"
            self._say("НЕ ХВАТАЕТ ИСКР", good=False)
            return "rejected"
        if not progression.weapon_unlocked(self.progress, weapon_id):
            self._say(f"ОТКРЫТО С ВАХТЫ {spec.unlock_watch}", good=False)
            return "locked"
        if self.balance < spec.price:
            self._say("НЕ ХВАТАЕТ ИСКР", good=False)
            return "rejected"
        if progression.buy_weapon(self.progress, weapon_id):
            self._persist()
            self._play("ui_big", 0.75)
            self._say("КУПЛЕНО", good=True)
            self.preview.set_item("", "", self.progress)
            if self.on_purchase:
                self.on_purchase("weapon", weapon_id)
            return "bought"
        self._say("НЕ ХВАТАЕТ ИСКР", good=False)
        return "rejected"

    def _activate_upgrade(self, track: str, upgrade_id: str) -> str:
        specs = progression.UPGRADES.get(track, {})
        spec = specs.get(upgrade_id)
        if spec is None:
            return "none"
        level = progression.upgrade_level(self.progress, track, upgrade_id)
        if level >= spec.max_level:
            self._say("МАКС. УРОВЕНЬ", good=False)
            return "maxed"
        cost = progression.upgrade_cost(track, upgrade_id, level)
        if cost is None:
            self._say("МАКС. УРОВЕНЬ", good=False)
            return "maxed"
        if self.balance < cost:
            self._say("НЕ ХВАТАЕТ ИСКР", good=False)
            return "rejected"
        if progression.buy_upgrade(self.progress, track, upgrade_id):
            self._persist()
            self._play("ui_big", 0.75)
            self._say("КУПЛЕНО", good=True)
            self.preview.set_item("", "", self.progress)
            if self.on_purchase:
                self.on_purchase(track, upgrade_id)
            return "bought"
        self._say("НЕ ХВАТАЕТ ИСКР", good=False)
        return "rejected"

    # -- drawing -------------------------------------------------------
    def _wrap_draw(self, surf, text: str, x: int, y: int, max_w: int,
                   bottom: int, color, step: int = 10, shadow=True) -> int:
        for line in font.wrap(_ui_text(text), max_w, 1):
            if y + font.GLYPH_H > bottom:
                break
            font.draw(surf, line, x, y, color, 1, shadow=S.INK if shadow else None)
            y += step
        return y

    def _draw_header(self, surf) -> None:
        r = PANEL_RECT
        font.draw(surf, "МАСТЕРСКАЯ", r.centerx, r.y + 7, S.AMBER, 2, "center", shadow=S.INK)
        font.draw(surf, f"ИСКРЫ: {self.balance}", r.right - 18, r.y + 12,
                  S.WHITE, 1, "right", shadow=S.INK)
        pygame.draw.line(surf, S.CYAN_DARK, (r.x + 14, r.y + 27), (r.right - 14, r.y + 27), 1)

    def _draw_tabs(self, surf) -> None:
        x0 = PANEL_RECT.x + 12
        width = PANEL_RECT.width - 24
        gap = 6
        tab_w = (width - gap * 2) // 3
        y = 39
        h = 17
        for i, label in enumerate(TAB_LABELS):
            bx = x0 + i * (tab_w + gap)
            rect = pygame.Rect(bx, y, tab_w, h)
            active = i == self.tab
            pygame.draw.rect(surf, S.CYAN_DARK if active else S.VOID, rect)
            pygame.draw.rect(surf, S.CYAN if active else S.STEEL_DARK, rect, 1)
            if active:
                pygame.draw.line(surf, S.AMBER, (rect.x + 5, rect.y), (rect.right - 6, rect.y), 1)
            font.draw(surf, label, rect.centerx, rect.y + 5,
                      S.WHITE if active else S.HUD_MUTED, 1, "center", shadow=S.INK)

    def _draw_weapon_row(self, surf, rect: pygame.Rect, weapon_id: str,
                         selected: bool, affordable: bool) -> None:
        spec = progression.WEAPONS[weapon_id]
        owned = progression.owned_weapons(self.progress)
        active = progression.active_weapon(self.progress)
        tx = rect.x + 9
        right = rect.right - 8
        name_col = S.AMBER if selected else S.STEEL
        font.draw(surf, spec.name, tx, rect.y + 5, name_col, 1, shadow=S.INK)
        if weapon_id == active:
            status, col = "АКТИВНО", S.HUD_GREEN
        elif weapon_id in owned:
            status, col = "КУПЛЕНО", S.CYAN
        elif not progression.weapon_unlocked(self.progress, weapon_id):
            status, col = f"С ВАХТЫ {spec.unlock_watch}", S.HUD_MUTED
        else:
            status, col = f"{spec.price} ИСКР", S.AMBER if affordable else S.HUD_MUTED
        font.draw(surf, status, right, rect.y + 5, col, 1, "right", shadow=S.INK)
        font.draw(surf, _ui_text(spec.role), tx, rect.y + 19, S.HUD_MUTED, 1)
        stats = f"УРОН {spec.damage}  КД {spec.cooldown:.2f}с  СКОР. {int(round(spec.speed))}"
        font.draw(surf, stats, tx, rect.y + 32, S.STEEL_MID, 1)

    def _draw_upgrade_row(self, surf, rect: pygame.Rect, track: str,
                          upgrade_id: str, selected: bool) -> None:
        spec = progression.UPGRADES[track][upgrade_id]
        level = progression.upgrade_level(self.progress, track, upgrade_id)
        tx = rect.x + 9
        right = rect.right - 8
        font.draw(surf, spec.name, tx, rect.y + 5,
                  S.AMBER if selected else S.STEEL, 1, shadow=S.INK)
        if level >= spec.max_level:
            cost_label, cost_col = "МАКС", S.HUD_MUTED
        else:
            cost = progression.upgrade_cost(track, upgrade_id, level)
            cost_label = f"{cost} ИСКР"
            cost_col = S.AMBER if self.balance >= (cost or 0) else S.HUD_MUTED
        font.draw(surf, cost_label, right, rect.y + 5, cost_col, 1, "right", shadow=S.INK)
        # Level pips plus the compact numeric level.
        py = rect.y + 19
        for i in range(spec.max_level):
            col = S.AMBER if i < level else S.STEEL_DARK
            pygame.draw.rect(surf, col, (tx + i * 11, py, 8, 5))
            if i >= level:
                pygame.draw.rect(surf, S.STEEL_DARK, (tx + i * 11, py, 8, 5), 1)
        lvl_x = tx + spec.max_level * 11 + 3
        font.draw(surf, f"УР. {level}/{spec.max_level}", lvl_x, py - 1, S.STEEL_MID, 1)
        font.draw(surf, _ui_text(spec.effect_at(level)), tx, rect.y + 32, S.HUD_MUTED, 1)

    def _draw_left(self, surf) -> None:
        left = LEFT_RECT
        panel(surf, left, 170, S.CYAN_DARK)
        rows = self.row_ids()
        count = max(1, len(rows))
        top = left.y + 4
        area_h = left.height - 8
        step = area_h / count
        row_h = min(46, max(30, int(step) - 3))
        for i, item_id in enumerate(rows):
            ry = top + int(round(i * step))
            rect = pygame.Rect(left.x + 5, ry, left.width - 10, row_h)
            selected = i == self.row_index
            pygame.draw.rect(surf, S.CYAN_DARK if selected else S.VOID, rect)
            pygame.draw.rect(surf, S.CYAN_DIM if selected else S.DEEP, rect, 1)
            if selected:
                pygame.draw.rect(surf, S.AMBER, (rect.x, rect.y + 3, 2, rect.height - 6))
            if self.tab_key == "weapons":
                spec = progression.WEAPONS[item_id]
                self._draw_weapon_row(surf, rect, item_id, selected,
                                      self.balance >= spec.price and
                                      progression.weapon_unlocked(self.progress, item_id))
            else:
                track = TRACK_FOR_TAB[self.tab_key]
                self._draw_upgrade_row(surf, rect, track, item_id, selected)

    def _draw_weapon_detail(self, surf, x: int, y: int, max_w: int, bottom: int,
                            weapon_id: str) -> None:
        spec = progression.WEAPONS[weapon_id]
        stats = progression.ship_stats(self.progress)
        rate = float(stats["fire_rate_mult"])
        speed_mult = float(stats["bullet_speed_mult"])
        cd = spec.cooldown / rate if rate > 0 else spec.cooldown
        rapid = spec.rapid_cd / rate if rate > 0 else spec.rapid_cd
        speed = spec.speed * speed_mult

        def para(text: str, color, gap: int = 0) -> None:
            nonlocal y
            y += gap
            y = self._wrap_draw(surf, text, x, y, max_w, bottom, color)

        para(f"РОЛЬ: {spec.role}", S.WHITE)
        dmg = f"УРОН: {spec.damage}"
        if spec.pellets > 1:
            dmg += f" x {spec.pellets} пули"
        para(dmg, S.WHITE)
        para(f"ТЕМП (КД): {_fmt_cd(cd)}с", S.WHITE)
        para(f"СКОРОСТРЕЛ: {_fmt_cd(rapid)}с", S.WHITE)
        para(f"СКОРОСТЬ: {int(round(speed))}", S.WHITE)
        if rate != 1.0:
            para(f"МОДУЛЬ ОРУДИЕ: ТЕМП x{rate:.2f}", S.CYAN)
        if spec.pierce > 0:
            para(f"ПРОБИТИЕ: {spec.pierce + 1} ЦЕЛИ", S.WHITE)
        if spec.splash_radius > 0:
            para(f"ВЗРЫВ: R{spec.splash_radius}, ЖИЗНЬ {_fmt_cd(spec.life)}с", S.WHITE)
        if not progression.weapon_unlocked(self.progress, weapon_id):
            para(f"ОТКРЫВАЕТСЯ С ВАХТЫ {spec.unlock_watch}", S.HUD_MUTED)
        para("ОСОБЕННОСТЬ:", S.AMBER, gap=2)
        para(spec.feature, S.STEEL)
        para("ВРЕМЕННЫЙ ТРОЙНОЙ ВЫСТРЕЛ:", S.AMBER, gap=2)
        para(TRIPLE_TEXT.get(weapon_id, ""), S.STEEL)

    def _draw_upgrade_detail(self, surf, x: int, y: int, max_w: int, bottom: int,
                             track: str, upgrade_id: str) -> None:
        spec = progression.UPGRADES[track][upgrade_id]
        level = progression.upgrade_level(self.progress, track, upgrade_id)
        max_level = spec.max_level
        current = spec.effect_at(level)

        def para(text: str, color, gap: int = 0) -> None:
            nonlocal y
            y += gap
            y = self._wrap_draw(surf, text, x, y, max_w, bottom, color)

        para(f"УРОВЕНЬ: {level}/{max_level}", S.WHITE)
        para(f"СЕЙЧАС: {current}", S.WHITE)
        if level >= max_level:
            para("МАКСИМАЛЬНЫЙ УРОВЕНЬ", S.AMBER, gap=2)
            para(f"ИТОГ: {spec.effect_at(max_level)}", S.HUD_GREEN)
        else:
            cost = progression.upgrade_cost(track, upgrade_id, level)
            para(f"СЛЕДУЮЩИЙ: {spec.effect_at(level + 1)}", S.HUD_GREEN, gap=2)
            para(f"ЦЕНА: {cost} ИСКР", S.AMBER)
        para("ОПИСАНИЕ:", S.AMBER, gap=4)
        para(spec.effect, S.STEEL)

    def _draw_right(self, surf) -> None:
        right = RIGHT_RECT
        panel(surf, right, 170, S.CYAN_DARK)
        x = right.x + 8
        max_w = right.width - 16
        bottom = right.bottom - 6
        item_id = self.current_id()
        if self.tab_key == "weapons":
            name = progression.WEAPONS[item_id].name
        else:
            name = progression.UPGRADES[TRACK_FOR_TAB[self.tab_key]][item_id].name
        font.draw(surf, name, x, right.y + 9, S.AMBER, 1, shadow=S.INK)
        pygame.draw.line(surf, S.CYAN_DARK, (x, right.y + 21), (x + max_w, right.y + 21), 1)
        y = right.y + 28
        if self.tab_key == "weapons":
            self._draw_weapon_detail(surf, x, y, max_w, bottom, item_id)
        else:
            self._draw_upgrade_detail(surf, x, y, max_w, bottom,
                                      TRACK_FOR_TAB[self.tab_key], item_id)

    def _draw_preview(self, surf) -> None:
        pr = PREVIEW_RECT
        panel(surf, pr, 170, S.CYAN_DARK)
        font.draw(surf, "ПРЕДПРОСМОТР", pr.centerx, pr.y + 8, S.CYAN, 1,
                  "center", shadow=S.INK)
        self.preview.set_item(self.tab_key, self.current_id(), self.progress)
        self.preview.draw(surf, pr, self.progress)

    def draw(self, surf) -> None:
        shade = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
        shade.fill((*S.VOID, 188))
        surf.blit(shade, (0, 0))
        chamfer_panel(surf, PANEL_RECT, S.DEEP, 242, S.CYAN_DIM, 4, S.AMBER)
        self._draw_header(surf)
        self._draw_tabs(surf)
        self._draw_left(surf)
        self._draw_preview(surf)
        self._draw_right(surf)
        footer_y = PANEL_RECT.bottom - 41
        pygame.draw.line(surf, S.CYAN_DARK, (PANEL_RECT.x + 14, footer_y),
                         (PANEL_RECT.right - 14, footer_y), 1)
        if self.message and self.message_t > 0.0:
            # Fade only the final blink, keeping the message readable for most
            # of its 1.8 s lifetime.
            col = self.message_color
            if self.message_t < 0.25 and int(self.message_t * 20) % 2 == 0:
                col = S.HUD_MUTED
            font.draw(surf, self.message, PANEL_RECT.centerx, footer_y + 6, col, 1,
                      "center", shadow=S.INK)
        hint = "←→ ВКЛАДКИ   ↑↓ ВЫБОР   ENTER ДЕЙСТВИЕ   ESC/B ЗАКРЫТЬ"
        font.draw(surf, hint, PANEL_RECT.centerx, footer_y + 22, S.HUD_MUTED, 1, "center")


# ---------------------------------------------------------------------------
# Title-menu scene
# ---------------------------------------------------------------------------

class WorkshopScene(Scene):
    """Dedicated title-menu screen hosting the shared workshop panel."""

    def __init__(self, app):
        super().__init__(app)
        self.panel = WorkshopPanel(app)
        self.punch = 8
        # A calm dimmed version of the title's night backdrop.
        self.sky = art.dim_sprite(art.build_sky(S.NEBULA_A, seed=5, watch=True), 0.78)
        self.planet = art.dim_sprite(art.build_hero_planet(58), 0.70)
        self.colony = art.build_colony()
        self.beacon = art.build_beacon_tower()
        self.stars = Starfield(seed=7, density=0.9)
        self.stars.comets = []

    def on_enter(self) -> None:
        self.app.audio.music("menu")

    def handle_event(self, event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if self.panel.handle_event(event) == "close":
            self.close()

    def close(self) -> None:
        from . import scenes as scenes_mod

        self.app.go(lambda: scenes_mod.TitleScene(self.app), fade=False)

    def update(self, dt: float) -> None:
        super().update(dt)
        self.panel.update(dt)
        self.stars.update(dt, 0.35)

    def draw(self, surf: pygame.Surface) -> None:
        surf.blit(self.sky, (0, 0))
        art.blit_glow(surf, S.WIDTH / 2, S.HEIGHT - 34, 200, S.AMBER, 9)
        self.stars.draw(surf, self.t)
        art.blit_planet(surf, self.planet, 522, 98)
        surf.blit(self.colony, (0, S.HEIGHT - self.colony.get_height()))
        art.draw_docked_ship(surf, 448, 330, self.t)
        art.draw_beacon(surf, self.t, S.WIDTH / 2, S.HEIGHT - 4, self.beacon)
        art.draw_foreground(surf, self.t, alpha_scale=0.95)
        self.panel.draw(surf)
