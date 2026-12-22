"""TEMPORARY test aid: plain selector for jumping straight to any watch/day.

This screen exists only so a tester does not have to replay the campaign to
inspect a specific watch or station shift.  It is intentionally unstyled, does
not touch the save file while jumping, and is isolated in this module so it can
be deleted together with the small F2 hook in ``app.py``.
"""
from __future__ import annotations

import pygame

from . import campaign
from . import font
from . import scenes
from . import settings as S
from . import station
from . import station_story
from . import story
from .waves import LEVEL_BY_INDEX


# day -> watch it leads into (from the campaign schedule).
DAY_NEXT_WATCH = {
    day: campaign.day_next_watch(day)
    for chapter in campaign.CHAPTERS for _after, day in chapter.days
}


def _watch_label(index: int) -> str:
    chapter = campaign.chapter_for_watch(index)
    if chapter is not None and chapter.id == 2:
        from .chapter2 import story as story2
        local = campaign.local_watch_index(index)
        return f"Г2 В{local} — {story2.WATCH_NAMES.get(local, '')}"
    return f"ВАХТА {index} — {story.WATCH_NAMES.get(index, '')}"


def build_entries() -> list[tuple[str, int, str]]:
    """Return ``(kind, index, label)`` for all campaign watches and days."""
    entries: list[tuple[str, int, str]] = []
    total = campaign.total_watches()
    for index in range(1, total + 1):
        entries.append(("watch", index, _watch_label(index)))
    for chapter in campaign.CHAPTERS:
        for _after, day in chapter.days:
            if day >= 4:
                from .chapter2 import day_data
                title = day_data.DAY_TITLES.get(day, f"ДЕНЬ {day}")
            else:
                title = station_story.DAY_TITLES.get(day, f"ДЕНЬ {day}")
            entries.append(("day", day, f"Д{day} — {title}"))
    return entries


class LevelSelectScene(scenes.Scene):
    """Plain list of every watch and day.  Enter jumps straight into play."""

    def __init__(self, app):
        super().__init__(app)
        self.entries = build_entries()
        self.selected = 0

    def on_enter(self) -> None:
        self.app.audio.music("intermission")
        self.app.audio.ambience("colony")

    def handle_event(self, event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if event.key in (pygame.K_UP, pygame.K_w):
            self.selected = (self.selected - 1) % len(self.entries)
            self.app.audio.play("ui")
        elif event.key in (pygame.K_DOWN, pygame.K_s):
            self.selected = (self.selected + 1) % len(self.entries)
            self.app.audio.play("ui")
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_e):
            self.jump()
        elif event.key in (pygame.K_ESCAPE, pygame.K_q):
            self.app.audio.play("ui_back")
            self.app.quit_to_menu()

    def jump(self) -> None:
        kind, index, _label = self.entries[self.selected]
        app = self.app
        app.audio.play("ui_confirm")
        app.reset_run()
        # Runs started from the test selector never bank sparks.
        app.test_run = True
        if kind == "watch":
            app.current_watch = index
            app.stats.watch = index
            chapter = campaign.chapter_for_watch(index)
            if chapter is not None and chapter.id == 2:
                from .chapter2.battle import Chapter2BattleScene
                from .chapter2.levels import level_for_watch
                level = level_for_watch(index)
                app.go(lambda: Chapter2BattleScene(app, level), fade=False)
            else:
                app.go(lambda: scenes.PlayScene(app, LEVEL_BY_INDEX[index]), fade=False)
            return
        next_watch = DAY_NEXT_WATCH[index]
        app.current_watch = next_watch
        app.stats.watch = next_watch
        app.go(
            lambda: station.DayShiftScene(app, index, next_watch, briefing=False),
            fade=False,
        )

    def draw_frame(self, frame: pygame.Surface, origin: tuple[int, int]) -> None:
        frame.fill(S.VOID)

    def draw_overlay(self, surf: pygame.Surface) -> None:
        self._draw_content(surf)

    def draw(self, surf: pygame.Surface) -> None:
        surf.fill(S.VOID)
        self._draw_content(surf)

    def _draw_content(self, surf: pygame.Surface) -> None:
        font.draw(surf, "ВЫБОР УРОВНЯ (ТЕСТ)", S.WIDTH // 2, 8, S.AMBER, 2, "center")
        font.draw(surf, "ВРЕМЕННЫЙ ЭКРАН — F2 / ESC", S.WIDTH // 2, 28, S.STEEL_MID, 1, "center")

        # Two compact columns: every campaign watch on the left, station
        # shifts on the right (32 entries no longer fit one column).
        total_watches = campaign.total_watches()
        for i, (kind, _index, label) in enumerate(self.entries):
            if kind == "watch":
                col, row = 0, i
                x = 16
                y = 44 + row * 11
                max_w = 300
                step = 11
            else:
                col, row = 1, i - total_watches
                x = 336
                y = 44 + row * 17
                max_w = 292
                step = 17
            if i == self.selected:
                pygame.draw.rect(surf, S.CYAN_DARK, (x - 4, y - 3, max_w, step))
            color = S.WHITE if i == self.selected else S.STEEL
            # Clip overlong titles to the column width.
            text = label
            while font.text_width(text, 1) > max_w - 8 and len(text) > 4:
                text = text[:-1]
            font.draw(surf, text, x, y, color, 1)

        font.draw(
            surf,
            "↑↓ ВЫБОР   ENTER — В ИГРУ   ESC — В МЕНЮ",
            S.WIDTH // 2, S.HEIGHT - 14, S.CYAN_DIM, 1, "center",
        )
