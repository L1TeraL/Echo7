"""Chapter structure for the campaign.

The first chapter groups the twelve original watches.  The structure is a
plain data table so later chapters can be appended without touching the flow
code in :mod:`game.app`: every helper here answers "which chapter owns this
watch?" and "is this watch the chapter finale?".
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Chapter:
    id: int
    title: str
    subtitle: str
    watches: tuple[int, ...]

    @property
    def first_watch(self) -> int:
        return self.watches[0]

    @property
    def final_watch(self) -> int:
        return self.watches[-1]

    def contains(self, watch: int) -> bool:
        return watch in self.watches


CHAPTER_1 = Chapter(
    id=1,
    title="Глава 1 завершена",
    subtitle="ПЕРВЫЙ СВЕТ ЭХО-7",
    watches=tuple(range(1, 13)),
)

CHAPTERS: tuple[Chapter, ...] = (CHAPTER_1,)


def chapter_for_watch(watch: int) -> Chapter | None:
    for chapter in CHAPTERS:
        if chapter.contains(int(watch)):
            return chapter
    return None


def chapter_final_watch(chapter_id: int) -> int | None:
    for chapter in CHAPTERS:
        if chapter.id == chapter_id:
            return chapter.final_watch
    return None


def is_chapter_final_watch(watch: int) -> bool:
    chapter = chapter_for_watch(watch)
    return chapter is not None and chapter.final_watch == int(watch)
