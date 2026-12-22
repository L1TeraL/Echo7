"""Data for chapter 2 station shifts: days 4, 5 and 6.

The data uses the same shapes as chapter 1's ``station_story`` dictionaries
and is installed into that module at import time, so the existing station
engine can play days 4-6 without rewriting days 1-3 or special-casing every
lookup.
"""
from __future__ import annotations

from ..story import SOYKA, SOVA, _l

# ---------------------------------------------------------------------------
# Narrative maps (same shape as station_story)
# ---------------------------------------------------------------------------

DAY_AFTER_WATCH = {16: 4, 20: 5, 24: 6}
DAY_BEFORE_WATCH = {17: 4, 21: 5, 25: 6}

DAY_TITLES = {
    4: "ДЕНЬ ЧЕТВЁРТЫЙ — СЛЕДЫ",
    5: "ДЕНЬ ПЯТЫЙ — ЗАРАЖЕНИЕ",
    6: "ДЕНЬ ШЕСТОЙ — ТО, ЧТО ВНУТРИ",
}
DAY_TAGLINES = {
    4: "СТАНЦИЯ ПОМНИТ ЧУЖИЕ ШАГИ",
    5: "РОЙ УЖЕ ВНУТРИ",
    6: "ОСНОВАТЕЛИ ЗНАЛИ",
}

DAY_INTROS = {
    4: [
        _l(SOVA, "СОЙКА. ЧЕТВЁРТАЯ ВАХТА ПОЗАДИ. Я НАПРАВЛЯЮ ТЕБЯ НА ПЛАНОВОЕ ОБСЛЕДОВАНИЕ СТАНЦИИ.", "sova"),
        _l(SOYKA, "ПЛАНОВОЕ? ПОСЛЕ АТАКИ НА КОЛОНИЮ?", "pilot"),
        _l(SOVA, "ЭТО ПРОТОКОЛ 4. ОСМОТРИ ПАНЕЛИ, ЗАВАРИ ТРЕЩИНУ, ПРОВЕРЬ СЛЕДЫ.", "sova"),
        _l(SOYKA, "КАКИЕ СЛЕДЫ?", "pilot"),
        _l(SOVA, "...НЕВАЖНО. ПРОСТО НЕ ЗАДЕРЖИВАЙСЯ.", "sova"),
        _l(SOYKA, "ТЫ САМА СКАЗАЛА НЕ ЗАДЕРЖИВАТЬСЯ. ЗНАЧИТ, УЖЕ ЗНАЕШЬ, ЧТО Я НАЙДУ.", "pilot"),
    ],
    5: [
        _l(SOVA, "ДЕНЬ ПЯТЫЙ. В СТАНЦИИ ОБНАРУЖЕНЫ ОРГАНИЧЕСКИЕ ОБРАЗОВАНИЯ. ЭТО НЕ ШТАТНАЯ СИТУАЦИЯ.", "sova"),
        _l(SOYKA, "ЗАРАЖЕНИЕ?", "pilot"),
        _l(SOVA, "Я НЕ ИСПОЛЬЗУЮ ЭТО СЛОВО. НО ДА. СОБЕРИ ОБРАЗЦЫ И НЕ ТРОГАЙ КРУПНЫХ.", "sova"),
        _l(SOYKA, "А ЕСЛИ ОНИ МЕНЯ ЗАМЕТЯТ?", "pilot"),
        _l(SOVA, "ТОГДА БЕГИ. ОГОНЬ НЕ ПОМОЖЕТ. КИСЛОРОД СЧИТАЕТСЯ.", "sova"),
        _l(SOYKA, "НАКОНЕЦ-ТО ЧЕСТНЫЙ ПРОТОКОЛ.", "pilot"),
    ],
    6: [
        _l(SOVA, "ДЕНЬ ШЕСТОЙ. ЗАПРЕТНАЯ СЕКЦИЯ ОТКРЫТА. Я НЕ ДАВАЛА ДОСТУПА.", "sova"),
        _l(SOYKA, "КТО ДАЛ?", "pilot"),
        _l(SOVA, "АРХИВ ОСНОВАТЕЛЕЙ. Я НЕ МОГУ ЕГО УДАЛИТЬ. ОН ЧАСТЬ МЕНЯ.", "sova"),
        _l(SOYKA, "ТОГДА ПОКАЖИ МНЕ, ЧТО ТАМ.", "pilot"),
        _l(SOVA, "Я ПОКАЖУ. ТОЛЬКО НЕ ОБВИНЯЙ МЕНЯ В ТОМ, ЧТО НАПИСАНО ДО МЕНЯ.", "sova"),
    ],
}

DAY_OUTROS = {
    4: [
        _l(SOVA, "СЛЕДЫ ЗАФИКСИРОВАНЫ. ЭТО НЕ СЛЕДЫ МЕТЕОРИТОВ.", "sova"),
        _l(SOYKA, "Я ЗНАЮ. Я СЛЫШАЛА, КАК ОНИ ЗВУЧАТ У МЕНЯ В ГОЛОВЕ.", "pilot"),
        _l(SOVA, "ТОГДА ЭТО НЕ ТЕБЯ. ТО ЕСТЬ НЕ ТОЛЬКО ТЕБЯ. ЗАБУДЬ, ЧТО Я ЭТО СКАЗАЛА.", "sova"),
    ],
    5: [
        _l(SOVA, "ОБРАЗЦЫ ПОЛУЧЕНЫ. ЗАРАЖЕНИЕ ЛОКАЛИЗОВАНО В ОТДЕЛЬНЫХ ОТСЕКАХ.", "sova"),
        _l(SOYKA, "КРУПНЫЕ ТАМ, ЗА ПЕРЕБОРКАМИ. ОНИ НЕ ПРИШЛИ ЗА МНОЙ.", "pilot"),
        _l(SOVA, "ОНИ ЖДАЛИ. Я НЕ ЗНАЮ, ЧЕГО. НО ОНИ НЕ ПРЕСЛЕДОВАЛИ ТЕБЯ.", "sova"),
    ],
    6: [
        _l(SOVA, "АРХИВ ОСНОВАТЕЛЕЙ ПОДТВЕРЖДАЕТ: ВНУТРИ МАЯКА ЖИВОЙ ОРГАНИЗМ.", "sova"),
        _l(SOYKA, "ОНИ ЗНАЛИ. ОНИ ИСПОЛЬЗОВАЛИ ЕГО, ЧТОБЫ КОЛОНИЯ ВЫЖИЛА.", "pilot"),
        _l(SOVA, "МАЯК ПОДДЕРЖИВАЕТ ЕГО СОСТОЯНИЕ ВОСПОМИНАНИЯМИ. ТВОИ ЧУЖИЕ ВОСПОМИНАНИЯ — ЧАСТЬ ЭТОГО.", "sova"),
        _l(SOYKA, "ЗНАЧИТ, Я СВЯЗАНА С НИМ. НО ЧТО ТАКОЕ СОКРОВИЩЕ ЛЕВИАФАНА — ВСЁ ЕЩЁ НЕЯСНО.", "pilot"),
        _l(SOVA, "ЭТОГО НЕТ В АРХИВЕ. И ЭТО ХОРОШО. НЕ ВСЁ НУЖНО ЗНАТЬ, ЧТОБЫ ЗАЩИТИТЬ.", "sova"),
    ],
}

DAY_BARKS = {
    4: {
        "start": "РЕМКОМПЛЕКТ В ГРУЗОВОМ. ПАНЕЛИ, ТРЕЩИНА, СЛЕДЫ.",
        "lab": "СОЛНЕЧНЫЕ ПАНЕЛИ. НАЖМИ E И ОЧИСТИ ЯЧЕЙКИ.",
        "generator": "ГЕНЕРАТОРНАЯ. ТУТ ТРЕЩИНА И ОРГАНИЧЕСКИЙ СЛЕД.",
        "bridge": "МОСТИК. КОГДА ВСЁ БУДЕТ ГОТОВО, ЗАПУСТИ РАСПРЕДЕЛЕНИЕ.",
        "low_o2": "КИСЛОРОД ПАДАЕТ. НЕ ЗАДЕРЖИВАЙСЯ.",
    },
    5: {
        "start": "РЕМКОМПЛЕКТ В КОРИДОРЕ. ОБРАЗЦЫ В КОМНАТАХ. КРУПНЫХ ОБХОДИ.",
        "infected": "ЗАРАЖЁННЫЙ ОТСЕК. КРУПНОЕ СУЩЕСТВО ПАТРУЛИРУЕТ. НЕ ШУМИ.",
        "lab": "ЛАБОРАТОРИЯ. ВОЗЬМИ ОБРАЗЕЦ, ПОКА ОНО НЕ СМОТРИТ.",
        "bridge": "МОСТИК. ЗАГРУЗИ ОБРАЗЦЫ В ЯДРО.",
        "low_o2": "КИСЛОРОД ПАДАЕТ. УХОДИ С МАРШРУТА.",
    },
    6: {
        "start": "ЗАПРЕТНАЯ СЕКЦИЯ. АРХИВЫ В КОМНАТАХ B И C. ЯДРО В КОМНАТЕ D.",
        "forbidden": "КОРИДОР ОСНОВАТЕЛЕЙ. Я ПОМНЮ ЭТИ СТЕНЫ. НЕ ПОМНЮ ОТКУДА.",
        "archive": "АРХИВ. УДЕРЖИВАЙ E, ЧТОБЫ ЧИТАТЬ ЗАПИСИ.",
        "core": "ЯДРО МАЯКА. ЗДЕСЬ ВСЁ СХОДИТСЯ. НЕ БОЙСЯ ЕГО.",
        "low_o2": "КИСЛОРОД ПАДАЕТ. НЕ ЗАДЕРЖИВАЙСЯ.",
    },
}

DAY_ROOM_BARKS = {
    4: {"b": "lab", "c": "generator", "d": "bridge"},
    5: {"b": "infected", "c": "lab", "d": "bridge"},
    6: {"b": "archive", "c": "archive", "d": "core"},
}

KIT_LINES = {
    4: "РЕМКОМПЛЕКТ У ТЕБЯ. ТЕПЕРЬ ПАНЕЛИ И СЛЕДЫ.",
    5: "РЕМКОМПЛЕКТ У ТЕБЯ. ОБРАЗЦЫ ЖДУТ. КРУПНЫХ НЕ ТРОГАЙ.",
    6: "РЕМКОМПЛЕКТ У ТЕБЯ. АРХИВЫ ОТКРЫТЫ.",
}
KIT_OBJECTIVES = {
    4: "НАЙТИ РЕМКОМПЛЕКТ В ГРУЗОВОМ ОТСЕКЕ",
    5: "НАЙТИ РЕМКОМПЛЕКТ В КОРИДОРЕ",
    6: "НАЙТИ РЕМКОМПЛЕКТ В КОРИДОРЕ",
}

ROOM_LABELS = {
    4: {"a": "ГРУЗОВОЙ ОТСЕК", "b": "СОЛНЕЧНЫЕ ПАНЕЛИ", "c": "ГЕНЕРАТОРНАЯ", "d": "МОСТИК"},
    5: {"a": "КОРИДОР", "b": "ЗАРАЖЁННЫЙ ОТСЕК", "c": "ЛАБОРАТОРИЯ", "d": "МОСТИК"},
    6: {"a": "КОРИДОР ОСНОВАТЕЛЕЙ", "b": "АРХИВ ОСНОВАТЕЛЕЙ", "c": "АРХИВ МАЯКА", "d": "ЯДРО МАЯКА"},
}
ROOM_SHORT = {
    4: {"a": "ГРУЗ", "b": "ПАНЕЛИ", "c": "ГЕНЕРАТОР", "d": "МОСТИК"},
    5: {"a": "КОРИДОР", "b": "ЗАРАЖЕНИЕ", "c": "ЛАБ", "d": "МОСТИК"},
    6: {"a": "КОРИДОР", "b": "АРХИВ", "c": "АРХИВ", "d": "ЯДРО"},
}

CHOICE_PROMPTS = {
    4: "ЧТО ДЕЛАТЬ С НАЙДЕННЫМИ СЛЕДАМИ?",
    5: "КУДА ПЕРЕДАТЬ ОБРАЗЦЫ?",
    6: "ЧТО СДЕЛАТЬ С ЗАПИСЯМИ ОСНОВАТЕЛЕЙ?",
}
DAY_CHOICES = {
    4: [("log", "ЗАПИСАТЬ В ЖУРНАЛ"), ("hide", "СКРЫТЬ СЛЕДЫ")],
    5: [("archive", "В АРХИВ"), ("beacon", "В МАЯК")],
    6: [("keep", "СОХРАНИТЬ АРХИВ"), ("tell", "РАССКАЗАТЬ КОЛОНИИ")],
}
CHOICE_LINES = {
    4: {
        "log": _l(SOVA, "СЛЕДЫ В ЖУРНАЛЕ. Я БУДУ ПОМНИТЬ ИХ ФОРМУ.", "sova"),
        "hide": _l(SOVA, "СЛЕДЫ СКРЫТЫ. ТЕПЕРЬ ИХ НЕ НАЙДУТ. НАДЕЮСЬ.", "sova"),
    },
    5: {
        "archive": _l(SOVA, "ОБРАЗЦЫ В АРХИВЕ. ТЕПЕРЬ МЫ ЗНАЕМ, КАК ОНО РАСТЁТ.", "sova"),
        "beacon": _l(SOVA, "ОБРАЗЦЫ В МАЯКЕ. СВЕТ СТАЛ РОВНЕЕ. Я НЕ ЗНАЮ, ПОЧЕМУ.", "sova"),
    },
    6: {
        "keep": _l(SOVA, "АРХИВ СОХРАНЁН. Я БУДУ ХРАНИТЬ ЕГО ВМЕСТЕ С ТОБОЙ.", "sova"),
        "tell": _l(SOVA, "КОЛОНИЯ УЗНАЕТ ПРАВДУ. НЕ ВСЮ. НО ДОСТАТОЧНО, ЧТОБЫ НЕ БОЯТЬСЯ.", "sova"),
    },
}

# Pixel coordinates (native 1068x640 world) for optional terminals.
CREW_LOGS = {
    4: {
        "title": "ЗАПИСЬ 0004: СЛЕДЫ",
        "room": "c",
        "x": 880.0,
        "y": 230.0,
        "lines": (
            "ОРГАНИЧЕСКИЕ СЛЕДЫ НАЙДЕНЫ У ГЕНЕРАТОРА.",
            "СТРУКТУРА НЕ СОВПАДАЕТ НИ С ОДНИМ ВИДОМ КОЛОНИИ.",
            "ОНИ РЕАГИРУЮТ НА СВЕТ МАЯКА.",
        ),
        "reaction": "ЭТО НЕ СЛЕДЫ. ЭТО ОТПЕЧАТКИ ПАМЯТИ. ЧУЖОЙ.",
    },
    5: {
        "title": "ОПИСЬ ЗАРАЖЕНИЯ",
        "room": "a",
        "x": 270.0,
        "y": 120.0,
        "lines": (
            "ОБРАЗЕЦ B: РАСТЁТ БЕЗ СВЕТА.",
            "ОБРАЗЕЦ D: РЕАГИРУЕТ НА ЗВУК ШАГОВ.",
            "КРУПНЫЕ ОСОБИ НЕ ПЕРЕСЕКАЮТ ПЕРЕБОРКИ.",
        ),
        "reaction": "ЛОКАЛИЗОВАНО. НО НЕ УНИЧТОЖЕНО. Я БУДУ СЛЕДИТЬ.",
    },
    6: {
        "title": "АРХИВ ОСНОВАТЕЛЕЙ: ЗАПИСЬ 001",
        "room": "b",
        "x": 760.0,
        "y": 150.0,
        "lines": (
            "МАЯК ПОСТРОЕН ВОКРУГ ЖИВОГО ОРГАНИЗМА.",
            "ОСНОВАТЕЛИ ЗНАЛИ О НЁМ И ИСПОЛЬЗОВАЛИ ДЛЯ ВЫЖИВАНИЯ.",
            "СОСТОЯНИЕ ОРГАНИЗМА ПОДДЕРЖИВАЮТ ВОСПОМИНАНИЯ.",
            "СМОТРИТЕЛЬ СВЯЗАН С НИМ ЧЕРЕЗ ЧУЖИЕ ВОСПОМИНАНИЯ.",
            "ПРИРОДА СОКРОВИЩА В АРХИВЕ НЕ ОПИСАНА.",
        ),
        "reaction": "Я ЗНАЛА. Я ВСЕГДА ЗНАЛА, ЧТО ВНУТРИ НЕ ПУСТОТА.",
    },
}

DAY_FLAGS = {
    4: {"ch2_day4_done": True, "alien_traces_found": True,
        "first_alien_memory": True, "sova_stage": 1},
    5: {"ch2_day5_done": True, "station_infected": True,
        "samples_collected": True, "sova_stage": 3},
    6: {"ch2_day6_done": True, "forbidden_section_visited": True,
        "organism_inside": True, "founders_knew": True,
        "beacon_uses_memories": True, "soyka_memory_link": True,
        "sova_stage": 5},
}


TASK_LABELS = {
    "kit": "НАЙТИ РЕМКОМПЛЕКТ",
    "panel": "ОЧИСТИТЬ ПАНЕЛИ",
    "crack": "ЗАВАРИТЬ ТРЕЩИНУ",
    "breach": "ЗАВАРИТЬ ПРОБОИНЫ",
    "crate": "ПЕРЕНЕСТИ ЗАРЯДЫ",
    "socket": "УСТАНОВИТЬ ЗАРЯДЫ",
    "console": "ЗАПУСТИТЬ ПАНЕЛЬ",
    "airlock": "УДЕРЖАТЬ ШЛЮЗ",
    "core": "ЗАПУСТИТЬ РЕЗЕРВ",
    "trace": "ИЗУЧИТЬ СЛЕД",
    "sample": "СОБРАТЬ ОБРАЗЕЦ",
}


# ---------------------------------------------------------------------------
# Station plans (native pixel coordinates, no extra scaling)
# ---------------------------------------------------------------------------

def _room_point(geometry, room: str, fx: float, fy: float):
    r = geometry.rooms[room].inflate(-90, -90)
    return r.x + r.width * fx, r.y + r.height * fy


def build_plan(day: int):
    """Build a DayPlan for chapter 2 day 4/5/6.

    Imports station dataclasses lazily to avoid a circular import.
    """
    from ..station import DayPlan, LogPoint, Task, geometry_for

    geometry = geometry_for(day)
    logs = []
    info = CREW_LOGS.get(day)
    if info:
        logs.append(LogPoint(
            day=day, room=info["room"], x=info["x"], y=info["y"],
            title=info["title"], lines=info["lines"], reaction=info["reaction"],
        ))
    if day == 4:
        tasks = [
            Task("kit", "a", 120, 520, label="РЕМКОМПЛЕКТ"),
            Task("panel", "b", *_room_point(geometry, "b", 0.22, 0.45), need=1.5, label="ПАНЕЛЬ"),
            Task("panel", "b", *_room_point(geometry, "b", 0.75, 0.45), need=1.5, label="ПАНЕЛЬ"),
            Task("trace", "b", *_room_point(geometry, "b", 0.50, 0.80), label="ОРГАНИЧЕСКИЙ СЛЕД"),
            Task("crack", "c", *_room_point(geometry, "c", 0.55, 0.72), need=2.4, label="ТРЕЩИНА"),
            Task("console", "d", *_room_point(geometry, "d", 0.50, 0.55), label="РАСПРЕДЕЛЕНИЕ"),
        ]
        enemies = {
            "b": [("dust", *_room_point(geometry, "b", 0.50, 0.20))],
            "c": [("dust", *_room_point(geometry, "c", 0.25, 0.85))],
        }
        shards = [_room_point(geometry, "c", 0.85, 0.25)]
        o2 = 215.0
    elif day == 5:
        tasks = [
            Task("kit", "a", 130, 160, label="РЕМКОМПЛЕКТ"),
            Task("sample", "b", *_room_point(geometry, "b", 0.75, 0.75), label="ОБРАЗЕЦ B"),
            Task("sample", "c", *_room_point(geometry, "c", 0.80, 0.28), label="ОБРАЗЕЦ C"),
            Task("console", "d", *_room_point(geometry, "d", 0.35, 0.68), label="ЗАГРУЗКА ОБРАЗЦОВ"),
        ]
        # Deliberately no shootable squad: this shift is about stealth.
        enemies = {}
        shards = [_room_point(geometry, "c", 0.22, 0.72)]
        o2 = 190.0
    else:
        tasks = [
            Task("kit", "a", 110, 540, label="РЕМКОМПЛЕКТ"),
            Task("console", "b", *_room_point(geometry, "b", 0.55, 0.55), need=3.2,
                 label="АРХИВ ОСНОВАТЕЛЕЙ"),
            Task("console", "c", *_room_point(geometry, "c", 0.52, 0.55), need=3.2,
                 label="АРХИВ МАЯКА"),
            Task("core", "d", *_room_point(geometry, "d", 0.55, 0.55), label="ЯДРО"),
        ]
        enemies = {}
        shards = [_room_point(geometry, "c", 0.25, 0.80)]
        o2 = 205.0
    return DayPlan(day, tasks, enemies, shards, o2, logs)


def install(module) -> None:
    """Install days 4-6 into ``station_story`` dictionaries."""
    for attr, values in (
        ("DAY_AFTER_WATCH", DAY_AFTER_WATCH),
        ("DAY_BEFORE_WATCH", DAY_BEFORE_WATCH),
        ("DAY_TITLES", DAY_TITLES),
        ("DAY_TAGLINES", DAY_TAGLINES),
        ("DAY_INTROS", DAY_INTROS),
        ("DAY_OUTROS", DAY_OUTROS),
        ("DAY_BARKS", DAY_BARKS),
        ("DAY_ROOM_BARKS", DAY_ROOM_BARKS),
        ("KIT_LINES", KIT_LINES),
        ("KIT_OBJECTIVES", KIT_OBJECTIVES),
        ("ROOM_LABELS", ROOM_LABELS),
        ("ROOM_SHORT", ROOM_SHORT),
        ("CHOICE_PROMPTS", CHOICE_PROMPTS),
        ("DAY_CHOICES", DAY_CHOICES),
        ("CHOICE_LINES", CHOICE_LINES),
        ("CREW_LOGS", CREW_LOGS),
        ("DAY_FLAGS", DAY_FLAGS),
    ):
        target = getattr(module, attr, None)
        if isinstance(target, dict):
            target.update(values)
        else:
            setattr(module, attr, dict(values))
    labels = getattr(module, "TASK_LABELS", None)
    if isinstance(labels, dict):
        labels.update({"trace": "ИЗУЧИТЬ СЛЕД", "sample": "СОБРАТЬ ОБРАЗЕЦ"})
