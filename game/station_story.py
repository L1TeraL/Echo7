"""Narrative for the daytime station shifts.

The days are mandatory story beats between watches.  Each one is a short
third-person repair shift inside ECHO-7: the player cleans the solar arrays,
carries charges to the turrets, welds hull breaches and keeps SOVA talking.

Like :mod:`game.story`, all text is uppercase and uses the same hand-drawn
font, so the station never feels like a different game.
"""
from __future__ import annotations

from .story import SOVA, SOYKA, SHEPHERD, _l
from .echo_choice import DAY_ONE_EFFECTS


# Which watch is followed by which day, and which watch a day leads into.
DAY_AFTER_WATCH = {4: 1, 8: 2, 11: 3}
DAY_BEFORE_WATCH = {5: 1, 9: 2, 12: 3}

DAY_TITLES = {
    1: "ДЕНЬ ПЕРВЫЙ — СВЕТ",
    2: "ДЕНЬ ВТОРОЙ — ИМЕНА",
    3: "ДЕНЬ ТРЕТИЙ — ТРЕЩИНЫ",
}

DAY_TAGLINES = {
    1: "СТАНЦИЯ ДЫШИТ НА РЕЗЕРВЕ",
    2: "АРХИВ ТЕРЯЕТ ИМЕНА",
    3: "РОЙ УЖЕ ВНУТРИ",
}

DAY_INTROS = {
    1: [
        _l(SOVA, "СОЙКА. ЧЕТВЁРТАЯ ВАХТА ПОЗАДИ. СТАНЦИЯ ДЫШИТ НА РЕЗЕРВЕ.", "sova"),
        _l(SOYKA, "Я ВИЖУ. ПАНЕЛИ В ПЕПЛЕ, А МАЯК ДЕРЖИТСЯ НА ЧЕСТНОМ СЛОВЕ.", "pilot"),
        _l(SOVA, "ПЕПЕЛ РОЯ НЕ ТАЕТ. ОН ЖДЁТ, КОГДА МЫ ОТВЕРНЁМСЯ.", "sova"),
        _l(SOYKA, "ЗНАЧИТ, МЫ НЕ ОТВЕРНЁМСЯ. ЧТО СНАЧАЛА?", "pilot"),
        _l(SOVA, "РЕМКОМПЛЕКТ В ГРУЗОВОМ. ПОТОМ ПАНЕЛИ. ПОТОМ ГЕНЕРАТОР.", "sova"),
        _l(SOYKA, "А ПОТОМ ЧАЙ НА МОСТИКЕ?", "pilot"),
        _l(SOVA, "ЕСЛИ СВЕТ ВЕРНЁТСЯ, Я СВАРЮ ТЕБЕ ЧАЙ ИЗ ПАМЯТИ.", "sova"),
        _l(SOYKA, "ТОГДА НЕ БУДЕМ ТРАТИТЬ СВЕТ НА РАЗГОВОРЫ. ПОШЛИ.", "pilot"),
    ],
    2: [
        _l(SOVA, "ДЕНЬ ВТОРОЙ. СБОРЩИК УЖЕ В ПУТИ. Я СЛЫШУ ЕГО ШАГИ В РАДИО.", "sova"),
        _l(SOYKA, "АРХИВ ТРЕСНУЛ?", "pilot"),
        _l(SOVA, "ИМЕНА УТЕКАЮТ В КОРИДОРЫ. ТУРРЕЛИ ПУСТЫ. СПОРЫ В ВЕНТИЛЯЦИИ.", "sova"),
        _l(SOYKA, "СНАЧАЛА ЗАРЯДЫ. ПОТОМ ТРЕЩИНА. ПОТОМ ИМЕНА.", "pilot"),
        _l(SOVA, "НЕ ЗАБУДЬ ДЫШАТЬ. Я БУДУ СЧИТАТЬ.", "sova"),
        _l(SOYKA, "СЧИТАЙ. Я ПРИВЫКЛА, ЧТО ТЫ РЯДОМ.", "pilot"),
    ],
    3: [
        _l(SOVA, "ДЕНЬ ТРЕТИЙ. ОН БОЛЬШЕ НЕ ПРИДЁТ. ОН УЖЕ ЗДЕСЬ.", "sova"),
        _l(SOYKA, "СКОЛЬКО ПРОБОИН?", "pilot"),
        _l(SOVA, "ТРИ. КИСЛОРОД УХОДИТ БЫСТРЕЕ, ЧЕМ Я УСПЕВАЮ СЧИТАТЬ.", "sova"),
        _l(SOYKA, "ТОГДА Я ЗАВАРЮ ИХ ОДНУ ЗА ДРУГОЙ.", "pilot"),
        _l(SOVA, "Я БУДУ СЧИТАТЬ ТВОИ ВДОХИ. НЕ ПОДВЕДИ МЕНЯ.", "sova"),
        _l(SOYKA, "Я НЕ ПОДВЕДУ. ДАЖЕ ЕСЛИ ПРИДЁТСЯ СТАТЬ ТИШИНОЙ.", "pilot"),
    ],
}

DAY_OUTROS = {
    1: [
        _l(SOVA, "СВЕТ ЕСТЬ. СЛЫШИШЬ, КАК ГУДЯТ СТЕНЫ?", "sova"),
        _l(SOYKA, "ЭТО ТЫ?", "pilot"),
        _l(SOVA, "ЭТО МАЯК. И Я. ТЕПЕРЬ Я ПОМНЮ, ЧТО ТЫ БЫЛА ЗДЕСЬ.", "sova"),
    ],
    2: [
        _l(SOVA, "ИМЕНА В ЯДРЕ. НЕ ВСЕ, НО САМЫЕ ГРОМКИЕ.", "sova"),
        _l(SOYKA, "А ТИХИЕ?", "pilot"),
        _l(SOVA, "ТИХИЕ Я ПОМНЮ САМА. ТАК НАДЁЖНЕЕ.", "sova"),
    ],
    3: [
        _l(SOVA, "ПОСЛЕДНИЙ РЕЗЕРВ ПОДКЛЮЧЁН. ДВЕРИ МАЯКА ОТКРЫТЫ.", "sova"),
        _l(SOYKA, "ТОГДА ЭТО НЕ КОНЕЦ.", "pilot"),
        _l(SOVA, "ЭТО НАЧАЛО НОЧИ. ИДИ. Я БУДУ СВЕТИТЬ.", "sova"),
    ],
}

# Short barks triggered by rooms and events.  The station scene picks them up
# instead of owning any prose itself.
DAY_BARKS = {
    1: {
        "start": "РЕМКОМПЛЕКТ В ГРУЗОВОМ ОТСЕКЕ. ВОЗЬМИ ЕГО.",
        "solar": "ПАНЕЛИ ПОД ПЕПЛОМ. НАЖМИ E И ВЫЧИСТИ ЯЧЕЙКИ.",
        "generator": "ГЕНЕРАТОРНАЯ. ТРЕЩИНА ПОД ПАНЕЛЬЮ. НАЖМИ E И ЗАВАРИ ШОВ.",
        "bridge": "МОСТИК. КОГДА ВСЁ БУДЕТ ГОТОВО, ЗАПУСТИ РАСПРЕДЕЛЕНИЕ.",
        "low_o2": "КИСЛОРОД ПАДАЕТ. НЕ ЗАДЕРЖИВАЙСЯ.",
    },
    2: {
        "start": "ТРИ ЗАРЯДА В ГРУЗОВОМ. ОТНЕСИ ИХ К ТУРРЕЛЯМ.",
        "turret": "ТУРРЕЛЬНАЯ. ГНЁЗДА ПУСТЫ. ОСТОРОЖНО, СПОРЫ РЯДОМ.",
        "archive": "АРХИВ. СНАЧАЛА ТРЕЩИНА, ПОТОМ ИМЕНА.",
        "bridge": "МОСТИК. ОСТАЛОСЬ ЗАГРУЗИТЬ ИМЕНА.",
        "low_o2": "КИСЛОРОД ПАДАЕТ. НЕ ЗАДЕРЖИВАЙСЯ.",
    },
    3: {
        "start": "ПРОБОИНЫ ОТМЕЧЕНЫ НА КАРТЕ. ВОЗЬМИ РЕМКОМПЛЕКТ.",
        "airlock": "ШЛЮЗ ДЕРЖИТСЯ НА ЧЕСТНОМ СЛОВЕ. УДЕРЖИ ЕГО.",
        "archive": "АРХИВ ПОД ДАВЛЕНИЕМ. НЕ ДАЙ ЕМУ ЗАМОЛЧАТЬ.",
        "bridge": "ЯДРО МАЯКА. ЭТО ПОСЛЕДНИЙ РУБИЛЬНИК.",
        "low_o2": "КИСЛОРОД ПАДАЕТ. НЕ ЗАДЕРЖИВАЙСЯ.",
    },
}

# Map the four physical rooms to the barks above.  The layout changes with
# the day, but the meaning of each room id stays the same.
DAY_ROOM_BARKS = {
    1: {"b": "solar", "c": "generator", "d": "bridge"},
    2: {"b": "turret", "c": "archive", "d": "bridge"},
    3: {"b": "airlock", "c": "archive", "d": "bridge"},
}

KIT_LINES = {
    1: "РЕМКОМПЛЕКТ У ТЕБЯ. ТЕПЕРЬ ПАНЕЛИ.",
    2: "РЕМКОМПЛЕКТ У ТЕБЯ. СНАЧАЛА ЗАРЯДЫ, ПОТОМ ТРЕЩИНА.",
    3: "РЕМКОМПЛЕКТ У ТЕБЯ. ТЕПЕРЬ ПРОБОИНЫ.",
}

KIT_OBJECTIVES = {
    1: "НАЙТИ РЕМКОМПЛЕКТ В ГРУЗОВОМ ОТСЕКЕ",
    2: "НАЙТИ РЕМКОМПЛЕКТ В ГРУЗОВОМ ОТСЕКЕ",
    3: "НАЙТИ РЕМКОМПЛЕКТ В КОРИДОРЕ",
}

ROOM_LABELS = {
    1: {"a": "ГРУЗОВОЙ ОТСЕК", "b": "СОЛНЕЧНЫЕ ПАНЕЛИ", "c": "ГЕНЕРАТОРНАЯ", "d": "МОСТИК"},
    2: {"a": "ГРУЗОВОЙ ОТСЕК", "b": "ТУРРЕЛЬНАЯ", "c": "АРХИВ", "d": "МОСТИК"},
    3: {"a": "КОРИДОР", "b": "ШЛЮЗ", "c": "АРХИВ", "d": "ЯДРО МАЯКА"},
}

# Compact labels for the in-game status strip, where the full room name would
# collide with the carried-item warning.
ROOM_SHORT = {
    1: {"a": "ГРУЗ", "b": "ПАНЕЛИ", "c": "ГЕНЕРАТОР", "d": "МОСТИК"},
    2: {"a": "ГРУЗ", "b": "ТУРРЕЛИ", "c": "АРХИВ", "d": "МОСТИК"},
    3: {"a": "КОРИДОР", "b": "ШЛЮЗ", "c": "АРХИВ", "d": "ЯДРО"},
}

CHOICE_PROMPTS = {
    1: "КУДА НАПРАВИТЬ ОСТАТОК МОЩНОСТИ?",
    2: "ЧТО СПАСАТЬ ПЕРВЫМ?",
    3: "КУДА ОТДАТЬ ПОСЛЕДНИЙ РЕЗЕРВ?",
}

DAY_CHOICES = {
    1: [("habitat", "ЖИЛОЙ СЕКТОР"), ("sensors", "СЕНСОРЫ")],
    2: [("registry", "РЕЕСТР КОЛОНИИ"), ("personal", "ЛИЧНЫЕ ФАЙЛЫ")],
    3: [("beacon", "МАЯК"), ("archive", "АРХИВ")],
}

# Reveal the mechanical consequence before the player confirms the choice.
# Other station decisions keep their original, narrative-only treatment.
CHOICE_EFFECTS = {1: {key: effect.description for key, effect in DAY_ONE_EFFECTS.items()}}

CHOICE_LINES = {
    1: {
        "habitat": _l(SOVA, "МОЩНОСТЬ УШЛА В ЖИЛОЙ СЕКТОР. КОЛОНИСТЫ СПЯТ ТЕПЛЕЕ.", "sova"),
        "sensors": _l(SOVA, "МОЩНОСТЬ УШЛА В СЕНСОРЫ. Я СЛЫШУ ДАЖЕ ТИШИНУ.", "sova"),
    },
    2: {
        "registry": _l(SOVA, "РЕЕСТР СПАСЁН. ТЫСЯЧИ ИМЁН ОСТАЛИСЬ В ЯДРЕ.", "sova"),
        "personal": _l(SOVA, "ЛИЧНЫЕ ФАЙЛЫ СПАСЕНЫ. АРИНА ТЕПЕРЬ ТОЖЕ В ЯДРЕ.", "sova"),
    },
    3: {
        "beacon": _l(SOVA, "РЕЗЕРВ УШЁЛ В МАЯК. СВЕТ БУДЕТ ДЕРЖАТЬСЯ ДО УТРА.", "sova"),
        "archive": _l(SOVA, "РЕЗЕРВ УШЁЛ В АРХИВ. ПАМЯТЬ ПЕРЕЖИВЁТ ЭТУ НОЧЬ.", "sova"),
    },
}

# A line the Shepherd pushes through the station speakers when the day gets
# loud.  It keeps the boss present without showing his sprite yet.
SHEPHERD_TAUNTS = {
    1: _l(SHEPHERD, "СВЕТ ЭТО ПАМЯТЬ, КОТОРАЯ НЕ ДАЁТ ВАМ СПАТЬ.", "shepherd"),
    2: _l(SHEPHERD, "ТЫ ПОБЕДИЛА ГЛАЗ. НО САД УЖЕ ВНУТРИ.", "shepherd"),
    3: _l(SHEPHERD, "Я НЕ ПРИДУ. Я УЖЕ ЗДЕСЬ.", "shepherd"),
}

# Optional terminals hidden in the station.  Reading one is never required to
# finish a shift, but it fills in who kept the beacon alive before Soyka.
CREW_LOGS = {
    1: {
        "title": "ЖУРНАЛ СМЕНЫ 114",
        "room": "c",
        "x": 570.0,
        "y": 146.0,
        "lines": (
            "АРИНА, СМОТРИТЕЛЬ. ДЕНЬ 114.",
            "ПАНЕЛИ ЧИСТЫ. МАЯК ГОРИТ.",
            "ЕСЛИ ТЫ ЧИТАЕШЬ ЭТО, ЗНАЧИТ, Я УЖЕ СТАЛА ГОЛОСОМ.",
            "НЕ БОЙСЯ. ГОЛОС ПОМНИТ БОЛЬШЕ, ЧЕМ РУКИ.",
        ),
        "reaction": "ЭТО ПОЧЕРК АРИНЫ. Я ЗНАЮ ЕГО, НО НЕ ПОМНЮ, ОТКУДА.",
    },
    2: {
        "title": "ОПИСЬ 0001",
        "room": "c",
        "x": 280.0,
        "y": 180.0,
        "lines": (
            "ГОЛОС СМОТРИТЕЛЯ ПРИНЯТ.",
            "ИМЯ: АРИНА.",
            "СТАТУС: РАСТВОРЕНА В СВЕТЕ.",
            "ПРИМЕЧАНИЕ: НЕ СТИРАТЬ.",
        ),
        "reaction": "Я НЕ ЧИТАЮ ЭТО. Я ВСПОМИНАЮ. РАЗНИЦА ЕСТЬ.",
    },
    3: {
        "title": "ПОСЛЕДНЯЯ ЗАПИСЬ",
        "room": "c",
        "x": 120.0,
        "y": 340.0,
        "lines": (
            "ЕСЛИ МАЯК ПОГАСНЕТ, СКАЖИ ИМЯ ВСЛУХ.",
            "ИМЯ ДЕРЖИТ СВЕТ ДОЛЬШЕ, ЧЕМ ТОПЛИВО.",
            "Я ПРОВЕРИЛА. Я ВСЁ ЕЩЁ ГОРЮ.",
        ),
        "reaction": "ЭТО МОЙ ГОЛОС. ЗАПИСАННЫЙ ДО ТОГО, КАК Я СТАЛА СОВОЙ.",
    },
}

LOG_PROMPTS = {
    "new": "E — ЧИТАТЬ ЖУРНАЛ",
    "found": "E — ПЕРЕЧИТАТЬ",
}

DAY_REWARD_SHARDS = 1
DAY_REWARD_SCORE = 250

# One-line instructions shown when a close-up repair opens.
FOCUS_HINTS = {
    "panel": "ПРОВЕДИ ЩЁТКОЙ ПО ПАНЕЛИ. ВЕТЕР МОЖЕТ ВЕРНУТЬ ПЫЛЬ.",
    "crack": "ВЕДИ ГОРЕЛКУ ПО ШВУ. НЕ ДАЙ ЖАРУ ДОЙТИ ДО КРАСНОГО.",
    "breach": "ВЕДИ ГОРЕЛКУ ПО ДЛИННОМУ ШВУ. СЛЕДИ ЗА ЖАРОМ И ОТПУСКАЙ.",
    "airlock": "ДЕРЖИ ДАВЛЕНИЕ В ЗЕЛЁНОЙ ЗОНЕ. НЕ ДОВОДИ ДО КРАСНОЙ ЧЕРТЫ.",
}

# Human-readable task labels used by the objective line.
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
}



# Chapter 2 days share non-Line metadata with the station module (titles,
# barks, rooms, choices, logs).  Line-bearing prose stays in
# game.chapter2.day_data so the chapter 1 dialogue digest is unchanged.
import sys as _sys  # noqa: E402
from .chapter2 import day_data as _ch2_day_data  # noqa: E402
for _attr in (
    "DAY_AFTER_WATCH", "DAY_BEFORE_WATCH", "DAY_TITLES", "DAY_TAGLINES",
    "DAY_BARKS", "DAY_ROOM_BARKS", "KIT_LINES", "KIT_OBJECTIVES",
    "ROOM_LABELS", "ROOM_SHORT", "CHOICE_PROMPTS", "DAY_CHOICES",
    "CREW_LOGS",
):
    getattr(_sys.modules[__name__], _attr).update(getattr(_ch2_day_data, _attr))
