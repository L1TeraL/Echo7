"""TEMPORARY test aid: plain selector for jumping straight to any watch/day.

This screen exists only so a tester does not have to replay the campaign to
inspect a specific watch or station shift.  It is intentionally unstyled, does
not touch the save file while jumping, and is isolated in this module so it can
be deleted together with the small F2 hook in ``app.py``.
"""
from __future__ import annotations

import pygame

from . import font
from . import scenes
from . import settings as S
from . import station
from . import station_story
from . import story
from .waves import LEVEL_BY_INDEX


# day -> watch it leads into (inverse of station_story.DAY_BEFORE_WATCH).
DAY_NEXT_WATCH = {day: watch for watch, day in station_story.DAY_BEFORE_WATCH.items()}


def build_entries() -> list[tuple[str, int, str]]:
    """Return ``(kind, index, label)`` for all 12 watches and 3 station days."""
    entries: list[tuple[str, int, str]] = []
    for index in range(1, S.WATCH_COUNT + 1):
        name = story.WATCH_NAMES.get(index, "")
        entries.append(("watch", index, f"ВАХТА {index} — {name}"))
    for day in (1, 2, 3):
        entries.append(("day", day, station_story.DAY_TITLES[day]))
    return entries


class LevelSelectScene(scenes.Scene):
    """Plain list of every watch and day.  Enter jumps straight into play."""

    def __init__(self, app):
        super().__init__(app)
        self.entries = build_entries()
        self.selected = 0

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
            self.app.audio.play("ui")
            self.app.quit_to_menu()

    def jump(self) -> None:
        kind, index, _label = self.entries[self.selected]
        app = self.app
        app.audio.play("ui_big")
        app.reset_run()
        # Runs started from the test selector never bank sparks.
        app.test_run = True
        if kind == "watch":
            app.current_watch = index
            app.stats.watch = index
            app.go(lambda: scenes.PlayScene(app, LEVEL_BY_INDEX[index]), fade=False)
            return
        next_watch = DAY_NEXT_WATCH[index]
        app.current_watch = next_watch
        app.stats.watch = next_watch
        app.go(
            lambda: station.DayShiftScene(app, index, next_watch, briefing=False),
            fade=False,
        )

    def draw(self, surf: pygame.Surface) -> None:
        surf.fill(S.VOID)
        font.draw(surf, "ВЫБОР УРОВНЯ (ТЕСТ)", S.WIDTH // 2, 8, S.AMBER, 2, "center")
        font.draw(surf, "ВРЕМЕННЫЙ ЭКРАН — F2 / ESC", S.WIDTH // 2, 28, S.STEEL_MID, 1, "center")

        top = 48
        step = 18
        for i, (_kind, _index, label) in enumerate(self.entries):
            y = top + i * step
            if i == self.selected:
                pygame.draw.rect(surf, S.CYAN_DARK, (S.WIDTH // 2 - 190, y - 4, 380, 15))
            color = S.WHITE if i == self.selected else S.STEEL
            font.draw(surf, label, S.WIDTH // 2, y, color, 1, "center")

        font.draw(
            surf,
            "↑↓ ВЫБОР   ENTER — В ИГРУ   ESC — В МЕНЮ",
            S.WIDTH // 2, S.HEIGHT - 14, S.CYAN_DIM, 1, "center",
        )
