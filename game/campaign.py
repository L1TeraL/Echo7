"""Campaign structure and chapter schedule.

Chapters are plain data tables so the flow code in :mod:`game.app` never has
to hard-code which watch belongs to which chapter or when a station shift
happens.  Chapter 1 keeps the twelve original watches (1..12); chapter 2
«Сокровище» appends fourteen watches (13..26) and three station shifts
(day ids 4..6, placed after global watches 16, 20 and 24).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Chapter:
    id: int
    title: str
    subtitle: str
    watches: tuple[int, ...]
    # (watch_after, day_id) pairs.  The day leads into the next watch.
    days: tuple[tuple[int, int], ...] = ()
    completion_footer: str = "ПЕРВАЯ ГЛАВА ПРОЙДЕНА. СВЕТ ДЕРЖИТСЯ."
    completion_next: str = "ДАЛЬШЕ: КОНЦОВКА И ТИТРЫ"

    @property
    def first_watch(self) -> int:
        return self.watches[0]

    @property
    def final_watch(self) -> int:
        return self.watches[-1]

    def contains(self, watch: int) -> bool:
        return watch in self.watches

    def day_after(self, watch: int) -> int | None:
        for after, day in self.days:
            if after == int(watch):
                return day
        return None

    def day_before(self, watch: int) -> int | None:
        for after, day in self.days:
            if after + 1 == int(watch):
                return day
        return None

    def local_watch(self, watch: int) -> int | None:
        try:
            return self.watches.index(int(watch)) + 1
        except ValueError:
            return None


CHAPTER_1 = Chapter(
    id=1,
    title="Глава 1 завершена",
    subtitle="ПЕРВЫЙ СВЕТ ЭХО-7",
    watches=tuple(range(1, 13)),
    days=((4, 1), (8, 2), (11, 3)),
)

CHAPTER_2 = Chapter(
    id=2,
    title="Глава 2 завершена",
    subtitle="СОКРОВИЩЕ",
    watches=tuple(range(13, 27)),
    days=((16, 4), (20, 5), (24, 6)),
    completion_footer="ГЛАВА 2 ПРОЙДЕНА. ТАЙНА ОСТАЁТСЯ ТАЙНОЙ.",
    completion_next="ДАЛЬШЕ: ГЛАВА 3",
)

CHAPTERS: tuple[Chapter, ...] = (CHAPTER_1, CHAPTER_2)

TOTAL_WATCHES = sum(len(chapter.watches) for chapter in CHAPTERS)


def total_watches() -> int:
    return TOTAL_WATCHES


def all_watches() -> tuple[int, ...]:
    return tuple(w for chapter in CHAPTERS for w in chapter.watches)


def chapter_for_watch(watch: int) -> Chapter | None:
    try:
        watch = int(watch)
    except (TypeError, ValueError):
        return None
    for chapter in CHAPTERS:
        if chapter.contains(watch):
            return chapter
    return None


def chapter_by_id(chapter_id: int) -> Chapter | None:
    for chapter in CHAPTERS:
        if chapter.id == chapter_id:
            return chapter
    return None


def chapter_for_day(day: int) -> Chapter | None:
    try:
        day = int(day)
    except (TypeError, ValueError):
        return None
    for chapter in CHAPTERS:
        if any(d == day for _after, d in chapter.days):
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


def is_campaign_final_watch(watch: int) -> bool:
    chapter = chapter_for_watch(watch)
    return chapter is not None and watch == CHAPTERS[-1].final_watch


def local_watch_index(watch: int) -> int:
    chapter = chapter_for_watch(watch)
    if chapter is None:
        return max(1, int(watch))
    local = chapter.local_watch(watch)
    return local if local is not None else 1


def watch_from_chapter(chapter_id: int, local_index: int) -> int | None:
    chapter = chapter_by_id(chapter_id)
    if chapter is None:
        return None
    local = int(local_index)
    if 1 <= local <= len(chapter.watches):
        return chapter.watches[local - 1]
    return None


def day_after_watch(watch: int) -> int | None:
    chapter = chapter_for_watch(watch)
    return chapter.day_after(watch) if chapter is not None else None


def day_before_watch(watch: int) -> int | None:
    chapter = chapter_for_watch(watch)
    return chapter.day_before(watch) if chapter is not None else None


def days_for_chapter(chapter_id: int) -> tuple[int, ...]:
    chapter = chapter_by_id(chapter_id)
    if chapter is None:
        return ()
    return tuple(day for _after, day in chapter.days)


def next_watch(watch: int) -> int | None:
    watch = int(watch)
    if watch < 1 or watch >= TOTAL_WATCHES:
        return None
    return watch + 1


def day_next_watch(day: int) -> int | None:
    for chapter in CHAPTERS:
        for after, d in chapter.days:
            if d == int(day):
                nxt = after + 1
                return nxt if 1 <= nxt <= TOTAL_WATCHES else None
    return None


def day_for_chapter_watch(chapter_id: int, local_watch: int) -> int | None:
    watch = watch_from_chapter(chapter_id, local_watch)
    if watch is None:
        return None
    return day_after_watch(watch)
