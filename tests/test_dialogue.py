"""FR-4 regression tests: compact scale-1 dialogue panels and intact texts."""
from __future__ import annotations

import hashlib

import pygame

from game import font
from game import scenes
from game import settings as S
from game import station_story
from game import story


HINT = "ПРОБЕЛ — ДАЛЬШЕ   ESC — ПРОПУСТИТЬ"
# SHA-256 of the sorted unique (who, text, portrait, shot) tuples collected
# from every public Line in story.py and station_story.py.  This guards the
# original writing against accidental shortening while the display changes.
STORY_TEXT_DIGEST = "9dbaaf28cbb13ac635fc54691e26cbe79288e1aa045d6f07498ba850bf13347b"


def _collect_lines() -> list[story.Line]:
    found: list[story.Line] = []

    def walk(value) -> None:
        if isinstance(value, story.Line):
            found.append(value)
        elif isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                walk(item)

    for module in (story, station_story):
        for name in dir(module):
            if name.startswith("_"):
                continue
            value = getattr(module, name)
            if callable(value) and not isinstance(value, type):
                continue
            walk(value)
    return found


ALL_LINES = _collect_lines()
UNIQUE_LINES = sorted(
    {(line.who, line.text, line.portrait, line.shot) for line in ALL_LINES}
)


def test_dialogue_layout_constants_match_spec() -> None:
    assert scenes.DIALOGUE_TEXT_SCALE == 1
    assert scenes.DIALOGUE_LINE_STEP == 9
    assert scenes.DIALOGUE_AREA_X == 52
    assert scenes.dialogue_area_width() == S.WIDTH - 52 - 12 == 576


def test_story_texts_are_intact() -> None:
    assert len(ALL_LINES) >= 210
    assert len(UNIQUE_LINES) == 203  # + herder intro/fallback lines
    blob = "\n".join(repr(item) for item in UNIQUE_LINES).encode()
    assert hashlib.sha256(blob).hexdigest() == STORY_TEXT_DIGEST
    # Every line has real content and uses only supported glyphs.
    for _who, text, _portrait, _shot in UNIQUE_LINES:
        assert text and text == text.strip()
        assert all(ch in font.GLYPHS or ch == " " for ch in text), text


def _layout_rects(line: story.Line):
    assert scenes.DIALOGUE_TEXT_SCALE == 1
    area_x = scenes.DIALOGUE_AREA_X
    area_w = scenes.dialogue_area_width()
    wrapped = font.wrap(line.text, area_w, scenes.DIALOGUE_TEXT_SCALE)
    assert wrapped, line.text
    assert " ".join(wrapped) == line.text
    for wline in wrapped:
        assert font.text_width(wline, scenes.DIALOGUE_TEXT_SCALE) <= area_w

    bottom_h = scenes.dialogue_bottom_height(line)
    assert bottom_h == max(scenes.DIALOGUE_MIN_H, 32 + 9 * (len(wrapped) - 1))
    panel_top = S.HEIGHT - bottom_h
    panel = pygame.Rect(0, panel_top, S.WIDTH, bottom_h)
    area_y = panel_top + 3

    portrait = pygame.Rect(8, panel_top + 10, 34, 34)
    name_w = font.text_width(line.who, 1)
    name = pygame.Rect(area_x, area_y, name_w, font.GLYPH_H)
    arrow_w = font.text_width("▼", 1)
    arrow = pygame.Rect(S.WIDTH - 8 - arrow_w, area_y, arrow_w, font.GLYPH_H)
    hint_w = font.text_width(HINT, 1)
    hint = pygame.Rect(area_x, S.HEIGHT - 9, hint_w, font.GLYPH_H)
    counter_text = "12/12"
    counter_w = font.text_width(counter_text, 1)
    counter = pygame.Rect(S.WIDTH - 10 - counter_w, S.HEIGHT - 9, counter_w, font.GLYPH_H)

    text_rects = []
    y = panel_top + scenes.DIALOGUE_TEXT_TOP
    for wline in wrapped:
        text_rects.append(
            pygame.Rect(area_x, y, font.text_width(wline, 1), font.GLYPH_H)
        )
        y += scenes.DIALOGUE_LINE_STEP

    elements = {
        "portrait": portrait,
        "name": name,
        "arrow": arrow,
        "hint": hint,
        "counter": counter,
    }
    for i, rect in enumerate(text_rects):
        elements[f"text{i}"] = rect
    return panel, elements, bottom_h, len(wrapped)


def test_every_story_line_fits_without_overlaps() -> None:
    for who, text, portrait, shot in UNIQUE_LINES:
        line = story.Line(who=who, text=text, portrait=portrait, shot=shot)
        panel, elements, bottom_h, _count = _layout_rects(line)
        assert 46 <= bottom_h <= 60, (text, bottom_h)
        for name, rect in elements.items():
            assert panel.contains(rect), (text, name, rect, panel)
        names = list(elements)
        for i, first in enumerate(names):
            for second in names[i + 1:]:
                assert not elements[first].colliderect(elements[second]), (
                    text,
                    first,
                    second,
                    elements[first],
                    elements[second],
                )


def test_adaptive_dialogue_height_tracks_wrapped_line_count() -> None:
    area_w = scenes.dialogue_area_width()
    assert scenes.dialogue_bottom_height("КОРОТКО") == 46

    text = "СЛОВО"
    while len(font.wrap(text, area_w, scenes.DIALOGUE_TEXT_SCALE)) < 3:
        text += " СЛОВО"
    wrapped = font.wrap(text, area_w, scenes.DIALOGUE_TEXT_SCALE)
    assert len(wrapped) == 3
    assert scenes.dialogue_bottom_height(text) == 32 + 9 * 2 == 50
    line = story.Line(who="СОВА-9", text=text, portrait="sova")
    panel, elements, height, _count = _layout_rects(line)
    assert 46 <= height <= 60
    for rect in elements.values():
        assert panel.contains(rect)
    for i, first in enumerate(elements):
        for second in list(elements)[i + 1:]:
            assert not elements[first].colliderect(elements[second])

    while len(font.wrap(text, area_w, scenes.DIALOGUE_TEXT_SCALE)) < 4:
        text += " СЛОВО"
    assert scenes.dialogue_bottom_height(text) == 32 + 9 * 3 == 59
    line = story.Line(who="СОВА-9", text=text, portrait="sova")
    panel, elements, height, _count = _layout_rects(line)
    assert 46 <= height <= 60
    for rect in elements.values():
        assert panel.contains(rect)


def test_draw_dialogue_box_renders_every_story_line(app) -> None:
    for who, text, portrait, shot in UNIQUE_LINES:
        line = story.Line(who=who, text=text, portrait=portrait, shot=shot)
        app.canvas.fill(S.VOID)
        before = pygame.image.tobytes(app.canvas, "RGB")
        scenes.draw_dialogue_box(
            app.canvas,
            line,
            len(text),
            1.0,
            index=0,
            total=1,
        )
        assert pygame.image.tobytes(app.canvas, "RGB") != before, text
