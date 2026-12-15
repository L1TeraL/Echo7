from __future__ import annotations

import dataclasses

import pygame

from game import font, station_story, story


def test_lowercase_uses_uppercase_glyphs() -> None:
    assert font.GLYPHS["a"] == font.GLYPHS["A"]
    assert font.GLYPHS["я"] == font.GLYPHS["Я"]
    assert font.GLYPHS["ё"] == font.GLYPHS["Ё"]


def test_render_and_width() -> None:
    surface = pygame.Surface((200, 40), pygame.SRCALPHA)
    rect = font.draw(surface, "ЭХО-7", 4, 4, (255, 255, 255), 2)
    assert rect.width == font.text_width("ЭХО-7", 2)
    assert rect.height == font.GLYPH_H * 2
    assert font.text_width("", 2) == 0


def test_wrap_respects_width() -> None:
    text = "МАЯК ГОРИТ, ПОКА МЫ ПОМНИМ"
    lines = font.wrap(text, 90, 2)
    assert len(lines) > 1
    assert all(font.text_width(line, 2) <= 90 for line in lines)
    assert " ".join(lines).replace("  ", " ") == text


def test_every_story_character_has_a_glyph() -> None:
    texts: list[str] = []

    def walk(value) -> None:
        if isinstance(value, str):
            texts.append(value)
        elif dataclasses.is_dataclass(value):
            for field in dataclasses.fields(value):
                walk(getattr(value, field.name))
        elif isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                walk(item)

    for name in (
        "PROLOGUE", "INTROS", "OUTROS", "RADIO", "BOSS_LINES",
        "BOSS_INTROS", "BOSS_OUTROS", "PHASE_LINES",
        "ENDING_TRUE", "ENDING_DUTY", "ENDING_SILENCE",
        "MEMORY_FLASHES", "SHEPHERD_INTRUSIONS", "CHOICE_ECHOES",
        "CHOICE_LABELS", "EPILOGUE_TAILS",
    ):
        walk(getattr(story, name))
    for info in story.ENDING_INFO.values():
        walk(info)
    walk(story.WATCH_NAMES)
    walk(story.WATCH_TAGLINES)
    for name in (
        "DAY_TITLES", "DAY_TAGLINES", "DAY_INTROS", "DAY_OUTROS",
        "DAY_BARKS", "ROOM_LABELS", "CHOICE_PROMPTS", "DAY_CHOICES",
        "CHOICE_LINES", "SHEPHERD_TAUNTS", "TASK_LABELS", "KIT_LINES",
        "KIT_OBJECTIVES", "FOCUS_HINTS", "CREW_LOGS", "LOG_PROMPTS",
    ):
        walk(getattr(station_story, name))

    missing = {
        ch for text in texts for ch in text
        if ch not in font.GLYPHS and ch not in " \n"
    }
    assert not missing, f"no glyphs for {sorted(missing)!r}"
