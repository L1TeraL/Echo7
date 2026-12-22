"""Between-watch intermission screen (FR-6).

Shown after all end-of-watch cutscenes (boss epilogue + outro) for watches
1-11, before the next station shift or the next watch.  The screen summarises
the finished watch, lets the player pick any owned weapon (menu or hotkeys
1-4) and hosts the existing ``WorkshopPanel`` as a modal overlay without
duplicating any purchase logic.
"""
from __future__ import annotations

import pygame

from . import art
from . import cutscene_art
from . import font
from . import frame as F
from . import campaign
from . import progression
from . import settings as S
from . import station_story
from . import workshop as workshop_mod
from .fx import Starfield
from .scenes import Scene, chamfer_panel

MENU_ITEMS: tuple[str, ...] = (
    "ПРОДОЛЖИТЬ",
    "ВЫБОР ОРУЖИЯ",
    "МАСТЕРСКАЯ",
    "В ГЛАВНОЕ МЕНЮ",
)

NUMBER_KEYS = {
    pygame.K_1: 0,
    pygame.K_2: 1,
    pygame.K_3: 2,
    pygame.K_4: 3,
    pygame.K_5: 4,
    pygame.K_KP1: 0,
    pygame.K_KP2: 1,
    pygame.K_KP3: 2,
    pygame.K_KP4: 3,
    pygame.K_KP5: 4,
}

SUMMARY_RECT = pygame.Rect(56, 58, 302, 224)
MENU_RECT = pygame.Rect(374, 58, 210, 224)
WEAPON_RECT = pygame.Rect(76, 40, 488, 266)

MAIN_HINT = "↑↓ ВЫБОР   ENTER ОК   1–5 ОРУЖИЕ   B МАСТЕРСКАЯ   ESC МЕНЮ"
WEAPON_HINT = "↑↓ ВЫБОР   1–5 ОРУЖИЕ   ENTER ВЫБРАТЬ   B МАСТЕРСКАЯ   ESC НАЗАД"
MESSAGE_TIME = 1.8


class IntermissionScene(Scene):
    """The calm between two watches: summary, weapon choice and workshop."""

    def __init__(self, app, watch: int, on_continue=None):
        super().__init__(app)
        self.watch = max(1, int(watch))
        self.on_continue = on_continue
        raw = getattr(app, "last_watch_summary", None)
        if not isinstance(raw, dict):
            raw = {}
        self.summary = {
            "watch": self.watch,
            "score": int(raw.get("score", 0) or 0),
            "shards": int(raw.get("shards", 0) or 0),
            "sparks": max(0, int(raw.get("sparks", 0) or 0)),
        }
        self.selected = 0
        self.mode = "main"  # "main" | "weapons"
        self.weapon_index = self._active_index()
        self.workshop: workshop_mod.WorkshopPanel | None = None
        self.message = ""
        self.message_t = 0.0
        self.message_color = S.HUD_MUTED
        self.punch = 8
        # Quiet title-like night backdrop: the FR-4 deep field plus the hero
        # planet in its new wide rings, dimmed so the panels stay readable.
        self.backdrop = cutscene_art.build_cutscene_backdrop("deep_field", 777)
        self.planet = art.dim_sprite(art.build_hero_planet(58), 0.56)
        self.colony = art.dim_sprite(art.build_colony(), 0.58)
        self.stars = Starfield(seed=23, density=0.55)
        self.stars.comets = []

    # -- state helpers -------------------------------------------------
    @property
    def progress(self) -> dict:
        return self.app.progress

    @property
    def balance(self) -> int:
        return progression.sparks(self.progress)

    @property
    def active_weapon(self) -> str:
        return progression.active_weapon(self.progress)

    @property
    def active_weapon_name(self) -> str:
        return progression.weapon_name(self.active_weapon)

    @property
    def workshop_open(self) -> bool:
        return self.workshop is not None

    @property
    def weapons_open(self) -> bool:
        return self.mode == "weapons"

    @property
    def pending_day(self) -> int | None:
        day = campaign.day_after_watch(self.watch)
        done = set(self.progress.get("days_done", []))
        if day is not None and day not in done:
            return day
        return None

    def next_step_text(self) -> str:
        if self.pending_day is not None:
            return "ДАЛЬШЕ: СМЕНА НА СТАНЦИИ"
        nxt = campaign.next_watch(self.watch)
        if nxt is None:
            return "ДАЛЬШЕ: КОНЦОВКА"
        chapter = campaign.chapter_for_watch(nxt)
        if chapter is not None and chapter.id == 2:
            return f"ДАЛЬШЕ: ВАХТА {campaign.local_watch_index(nxt)} (ГЛАВА 2)"
        return f"ДАЛЬШЕ: ВАХТА {nxt}"

    def _active_index(self) -> int:
        active = progression.active_weapon(self.progress)
        try:
            return progression.WEAPON_ORDER.index(active)
        except ValueError:
            return 0

    def _play(self, name: str, volume: float = 0.6) -> None:
        try:
            self.app.audio.play(name, volume)
        except Exception:
            pass

    def _persist(self) -> None:
        try:
            self.app._save()
        except OSError:
            pass

    def _say(self, text: str, good: bool) -> None:
        self.message = text
        self.message_t = MESSAGE_TIME
        if good:
            self.message_color = S.HUD_GREEN
        else:
            self.message_color = S.HUD_RED

    # -- lifecycle -----------------------------------------------------
    def on_enter(self) -> None:
        try:
            self.app.audio.music("intermission")
            self.app.audio.ambience("colony")
        except Exception:
            pass

    def update(self, dt: float) -> None:
        super().update(dt)
        self.stars.update(dt, 0.28)
        if self.message_t > 0.0:
            self.message_t = max(0.0, self.message_t - dt)
            if self.message_t <= 0.0:
                self.message = ""
        if self.workshop is not None:
            self.workshop.update(dt)

    # -- actions -------------------------------------------------------
    def continue_to_next(self) -> None:
        """Leave the intermission and start the pending day/next watch."""
        self._play("ui_confirm")
        if self.on_continue is not None:
            self.on_continue()
        else:
            self.app._continue_between_watches(self.watch)

    def open_weapons(self) -> None:
        self.mode = "weapons"
        self.weapon_index = self._active_index()
        self.message = ""
        self.message_t = 0.0
        self._play("ui_confirm")

    def close_weapons(self) -> None:
        self.mode = "main"
        self._play("ui_back")

    def open_workshop(self) -> None:
        if self.workshop is not None:
            return
        self.workshop = workshop_mod.WorkshopPanel(self.app)
        self._play("ui_confirm")

    def close_workshop(self) -> None:
        self.workshop = None
        stop = getattr(self.app.audio, "stop_preview", None)
        if callable(stop):
            stop()

    def quick_select(self, slot: int) -> bool:
        """Main-screen hotkey 1-4: select an owned weapon immediately."""
        if not 0 <= slot < len(progression.WEAPON_ORDER):
            return False
        weapon_id = progression.WEAPON_ORDER[slot]
        spec = progression.WEAPONS[weapon_id]
        self.weapon_index = slot
        if weapon_id not in progression.owned_weapons(self.progress):
            self._say("НЕ КУПЛЕНО", good=False)
            self._play("ui_denied")
            return False
        if progression.select_weapon(self.progress, weapon_id):
            self._persist()
            self._play("weapon_switch", 0.62)
            self._say("ВЫБРАНО", good=True)
            return True
        return False

    def activate_weapon(self) -> bool:
        """Sub-screen Enter/Space: activate highlighted weapon if owned."""
        weapon_id = progression.WEAPON_ORDER[self.weapon_index]
        spec = progression.WEAPONS[weapon_id]
        if weapon_id not in progression.owned_weapons(self.progress):
            self._say("НЕ КУПЛЕНО", good=False)
            self._play("ui_denied")
            return False
        if progression.select_weapon(self.progress, weapon_id):
            self._persist()
            self._play("weapon_switch", 0.62)
            self._say("ВЫБРАНО", good=True)
            return True
        return False

    def activate_main(self) -> None:
        item = MENU_ITEMS[self.selected]
        if item == "ПРОДОЛЖИТЬ":
            self.continue_to_next()
        elif item == "ВЫБОР ОРУЖИЯ":
            self.open_weapons()
        elif item == "МАСТЕРСКАЯ":
            self.open_workshop()
        elif item == "В ГЛАВНОЕ МЕНЮ":
            self._play("ui_back")
            self.app.quit_to_menu()

    # -- input ---------------------------------------------------------
    def handle_event(self, event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        # The workshop overlay owns all input while it is open.
        if self.workshop is not None:
            result = self.workshop.handle_event(event)
            if result == "close":
                self.close_workshop()
            return
        key = event.key
        if self.mode == "weapons":
            self._handle_weapons_key(key)
        else:
            self._handle_main_key(key)

    def _handle_main_key(self, key: int) -> None:
        if key in (pygame.K_UP, pygame.K_w):
            self.selected = (self.selected - 1) % len(MENU_ITEMS)
            self._play("ui")
        elif key in (pygame.K_DOWN, pygame.K_s):
            self.selected = (self.selected + 1) % len(MENU_ITEMS)
            self._play("ui")
        elif key in NUMBER_KEYS:
            self.quick_select(NUMBER_KEYS[key])
        elif key == pygame.K_b:
            self.open_workshop()
        elif key in (pygame.K_ESCAPE, pygame.K_q):
            self._play("ui_back")
            self.app.quit_to_menu()
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self.activate_main()

    def _handle_weapons_key(self, key: int) -> None:
        if key in (pygame.K_UP, pygame.K_w):
            self.weapon_index = (self.weapon_index - 1) % len(progression.WEAPON_ORDER)
            self._play("ui")
        elif key in (pygame.K_DOWN, pygame.K_s):
            self.weapon_index = (self.weapon_index + 1) % len(progression.WEAPON_ORDER)
            self._play("ui")
        elif key in NUMBER_KEYS:
            # In the sub-screen numbers jump to that row; Enter activates.
            self.weapon_index = NUMBER_KEYS[key]
            self._play("ui")
        elif key == pygame.K_b:
            self.open_workshop()
        elif key == pygame.K_ESCAPE:
            self.close_weapons()
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self.activate_weapon()

    # -- drawing -------------------------------------------------------
    def _inter_ext(self, ctx):
        fw, fh, ox, oy = ctx
        key = (fw, fh, ox, oy)
        cache = getattr(self, "_ext_cache", None)
        if cache is None:
            cache = self._ext_cache = {}
        if cache.get("key") != key:
            extra_h = max(0, fh - (oy + S.HEIGHT))
            cache.clear()
            cache["key"] = key
            cache["colony"] = art.dim_sprite(
                art.build_colony(width=fw, cx=fw // 2, extra_h=extra_h), 0.58)
            top = pygame.Surface((S.WIDTH, 46), pygame.SRCALPHA)
            for y in range(46):
                top.fill((*S.VOID, int(140 * (1 - y / 46))), (0, y, S.WIDTH, 1))
            cache["top"] = top
            bottom = pygame.Surface((S.WIDTH, 40), pygame.SRCALPHA)
            for y in range(40):
                bottom.fill((*S.VOID, int(165 * (y / 40))), (0, y, S.WIDTH, 1))
            cache["bottom"] = bottom
        return cache

    def draw_frame(self, frame: pygame.Surface, origin: tuple[int, int]) -> None:
        fw, fh = frame.get_size()
        ox, oy = origin
        ext = self._inter_ext((fw, fh, ox, oy))
        F.cover_fill(frame, self.backdrop, cache=ext, key=("backdrop", fw, fh))
        shade = pygame.Surface((fw, fh), pygame.SRCALPHA)
        shade.fill((*S.VOID, 62))
        frame.blit(shade, (0, 0))
        self.stars.draw(frame, self.t, frame=(fw, fh))
        art.blit_planet(frame, self.planet, ox + 540, oy + 96)
        base_h = art.build_colony().get_height()
        frame.blit(ext["colony"], (0, oy + S.HEIGHT - base_h))
        dim = pygame.Surface((fw, fh), pygame.SRCALPHA)
        dim.fill((*S.VOID, 70))
        frame.blit(dim, (0, 0))
        # Keep the title and the bottom control hint clear of the colony line.
        F.vshade_top(frame, ext["top"], oy, 46)
        F.vshade_bottom(frame, ext["bottom"], oy, 40)
        if self.mode == "weapons":
            wash = pygame.Surface((fw, fh), pygame.SRCALPHA)
            wash.fill((*S.VOID, 140))
            frame.blit(wash, (0, 0))
        if self.workshop is not None:
            wash = pygame.Surface((fw, fh), pygame.SRCALPHA)
            wash.fill((*S.VOID, 188))
            frame.blit(wash, (0, 0))

    def draw_overlay(self, surf: pygame.Surface) -> None:
        if self.mode == "weapons":
            self._draw_weapons(surf, shade=False)
        else:
            self._draw_main(surf)
        if self.workshop is not None:
            self.workshop.draw(surf, shade=False)

    def draw(self, surf: pygame.Surface) -> None:
        self._draw_background(surf)
        if self.mode == "weapons":
            self._draw_weapons(surf)
        else:
            self._draw_main(surf)
        if self.workshop is not None:
            self.workshop.draw(surf)

    def _draw_background(self, surf: pygame.Surface) -> None:
        surf.blit(self.backdrop, (0, 0))
        shade = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
        shade.fill((*S.VOID, 62))
        surf.blit(shade, (0, 0))
        self.stars.draw(surf, self.t)
        art.blit_planet(surf, self.planet, 540, 96)
        surf.blit(self.colony, (0, S.HEIGHT - self.colony.get_height()))
        dim = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
        dim.fill((*S.VOID, 70))
        surf.blit(dim, (0, 0))
        # Keep the title and the bottom control hint clear of the colony line.
        top = pygame.Surface((S.WIDTH, 46), pygame.SRCALPHA)
        for y in range(46):
            top.fill((*S.VOID, int(140 * (1 - y / 46))), (0, y, S.WIDTH, 1))
        surf.blit(top, (0, 0))
        bottom = pygame.Surface((S.WIDTH, 40), pygame.SRCALPHA)
        for y in range(40):
            bottom.fill((*S.VOID, int(165 * (y / 40))), (0, y, S.WIDTH, 1))
        surf.blit(bottom, (0, S.HEIGHT - 40))

    def _draw_header(self, surf: pygame.Surface) -> None:
        font.draw(surf, "МЕЖДУ ВАХТАМИ", S.WIDTH // 2, 12, S.AMBER, 3,
                  "center", shadow=S.INK)
        font.draw(surf, f"ВАХТА {self.watch} ПРОЙДЕНА", S.WIDTH // 2, 39,
                  S.WHITE, 1, "center", shadow=S.INK)

    def _draw_message(self, surf: pygame.Surface, x: int, y: int) -> None:
        if not self.message or self.message_t <= 0.0:
            return
        col = self.message_color
        if self.message_t < 0.25 and int(self.message_t * 20) % 2 == 0:
            col = S.HUD_MUTED
        font.draw(surf, self.message, x, y, col, 1, "center", shadow=S.INK)

    def _draw_main(self, surf: pygame.Surface) -> None:
        self._draw_header(surf)

        # Summary panel.
        sr = SUMMARY_RECT
        chamfer_panel(surf, sr, S.DEEP, 232, S.CYAN_DIM, 4, S.AMBER)
        font.draw(surf, "СВОДКА ВАХТИ", sr.x + 14, sr.y + 10, S.AMBER, 1,
                  shadow=S.INK)
        font.draw(surf, f"ВАХТА {self.watch}", sr.right - 14, sr.y + 10,
                  S.CYAN, 1, "right", shadow=S.INK)
        pygame.draw.line(surf, S.CYAN_DARK, (sr.x + 14, sr.y + 26),
                         (sr.right - 14, sr.y + 26), 1)
        x = sr.x + 14
        y = sr.y + 40
        font.draw(surf, f"СЧЁТ {self.summary['score']}", x, y, S.WHITE, 1,
                  shadow=S.INK)
        y += 20
        font.draw(surf, f"ОСКОЛКИ {self.summary['shards']}   +{self.summary['sparks']} ИСКР",
                  x, y, S.STEEL, 1, shadow=S.INK)
        y += 20
        font.draw(surf, f"ИСКРЫ: {self.balance}", x, y, S.AMBER, 1,
                  shadow=S.INK)
        y += 20
        font.draw(surf, f"ОРУЖИЕ: {self.active_weapon_name}", x, y, S.CYAN, 1,
                  shadow=S.INK)
        y += 20
        pygame.draw.line(surf, S.CYAN_DARK, (sr.x + 14, y),
                         (sr.right - 14, y), 1)
        y += 14
        font.draw(surf, "СЛЕДУЮЩИЙ ШАГ", x, y, S.HUD_MUTED, 1)
        y += 18
        font.draw(surf, self.next_step_text(), x, y, S.WHITE, 1,
                  shadow=S.INK)

        # Menu panel.
        mr = MENU_RECT
        chamfer_panel(surf, mr, S.DEEP, 232, S.CYAN_DIM, 4, S.CYAN_DARK)
        font.draw(surf, "ДЕЙСТВИЯ", mr.x + 12, mr.y + 10, S.AMBER, 1,
                  shadow=S.INK)
        pygame.draw.line(surf, S.CYAN_DARK, (mr.x + 12, mr.y + 26),
                         (mr.right - 12, mr.y + 26), 1)
        row_x = mr.x + 10
        row_w = mr.w - 20
        row_h = 22
        step = 29
        top = mr.y + 40
        for i, label in enumerate(MENU_ITEMS):
            row = pygame.Rect(row_x, top + i * step, row_w, row_h)
            sel = i == self.selected
            fill = S.CYAN_DARK if sel else S.VOID
            border = S.CYAN if sel else S.STEEL_DARK
            pygame.draw.rect(surf, fill, row)
            pygame.draw.rect(surf, border, row, 1)
            if sel:
                pygame.draw.rect(surf, S.AMBER, (row.x, row.y + 3, 2, row.h - 6))
                font.draw(surf, "▸", row.x + 8, row.y + 8, S.AMBER, 1)
            font.draw(surf, label, row.x + 22 if sel else row.centerx,
                      row.y + 8, S.WHITE if sel else S.HUD_MUTED, 1,
                      "left" if sel else "center", shadow=S.INK)

        # Keep both lines above the colony skyline so no silhouette crosses
        # the control hint.
        self._draw_message(surf, S.WIDTH // 2, 288)
        font.draw(surf, MAIN_HINT, S.WIDTH // 2, 302, S.CYAN_DIM, 1,
                  "center", shadow=S.INK)

    def _draw_weapons(self, surf: pygame.Surface, shade: bool = True) -> None:
        if shade:
            wash = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            wash.fill((*S.VOID, 140))
            surf.blit(wash, (0, 0))
        r = WEAPON_RECT
        chamfer_panel(surf, r, S.DEEP, 240, S.CYAN_DIM, 4, S.AMBER)
        font.draw(surf, "ВЫБОР ОРУЖИЯ", r.x + 18, r.y + 10, S.AMBER, 2,
                  shadow=S.INK)
        font.draw(surf, f"ИСКРЫ: {self.balance}", r.right - 18, r.y + 14,
                  S.WHITE, 1, "right", shadow=S.INK)
        pygame.draw.line(surf, S.CYAN_DARK, (r.x + 16, r.y + 30),
                         (r.right - 16, r.y + 30), 1)

        owned = progression.owned_weapons(self.progress)
        active = self.active_weapon
        rows_x = r.x + 14
        rows_w = r.w - 28
        top = r.y + 38
        row_h = 25
        step = 28
        for i, weapon_id in enumerate(progression.WEAPON_ORDER):
            spec = progression.WEAPONS[weapon_id]
            row = pygame.Rect(rows_x, top + i * step, rows_w, row_h)
            sel = i == self.weapon_index
            fill = S.CYAN_DARK if sel else S.VOID
            border = S.CYAN if sel else S.STEEL_DARK
            pygame.draw.rect(surf, fill, row)
            pygame.draw.rect(surf, border, row, 1)
            if sel:
                pygame.draw.rect(surf, S.AMBER, (row.x, row.y + 3, 2, row.h - 6))
                font.draw(surf, "▸", row.x + 6, row.y + 8, S.AMBER, 1)
            font.draw(surf, str(i + 1), row.x + 18, row.y + 4,
                      S.AMBER if weapon_id == active else S.CYAN, 1,
                      shadow=S.INK)
            font.draw(surf, spec.name, row.x + 34, row.y + 4,
                      S.AMBER if sel else S.STEEL, 1, shadow=S.INK)
            if weapon_id == active:
                status, col = "АКТИВНО", S.HUD_GREEN
            elif weapon_id in owned:
                status, col = "КУПЛЕНО", S.CYAN
            else:
                status, col = "НЕ КУПЛЕНО", S.HUD_MUTED
            font.draw(surf, status, row.right - 10, row.y + 4, col, 1,
                      "right", shadow=S.INK)
            font.draw(surf, spec.role, row.x + 34, row.y + 14, S.HUD_MUTED, 1)
            if weapon_id not in owned:
                font.draw(surf, f"{spec.price} ИСКР", row.right - 10,
                          row.y + 14, S.AMBER, 1, "right")

        selected_id = progression.WEAPON_ORDER[self.weapon_index]
        spec = progression.WEAPONS[selected_id]
        info_y = r.y + 186
        font.draw(surf, f"РОЛЬ: {spec.role}", r.x + 18, info_y, S.WHITE, 1,
                  shadow=S.INK)
        if selected_id not in owned:
            font.draw(surf, "ДОСТУПНО В МАСТЕРСКОЙ", r.right - 18, info_y,
                      S.HUD_MUTED, 1, "right")
        self._draw_message(surf, r.centerx, r.y + 204)
        font.draw(surf, WEAPON_HINT, r.centerx, r.bottom - 20, S.CYAN_DIM, 1,
                  "center", shadow=S.INK)
