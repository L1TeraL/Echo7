"""Key voiced phrases for chapter one and their local replaceable files.

Only a small set of lines is ever voiced.  Every entry names the exact text
from ``story.py`` / ``station_story.py`` (texts are never rewritten), the
character, scene, launch moment, intended delivery and the local file name
that will replace the procedural comm signal once a recording is dropped
into ``assets/audio/voice/``.

No recording ships with the game.  Without the file the line still shows its
text and plays a short procedural comm signal, which is the working fallback.
"""
from __future__ import annotations

from dataclasses import dataclass


VOICE_DIR = "voice"
VOICE_EXTENSIONS = (".ogg", ".wav", ".mp3", ".flac")

SOVA = "СОВА-9"
SOYKA = "СОЙКА"
SHEPHERD = "ПАСТЫРЬ"
ARCHIVE = "АРХИВ ЭКИПАЖА"


@dataclass(frozen=True)
class VoiceLine:
    id: str
    character: str
    text: str
    scene: str
    trigger: str
    intonation: str

    @property
    def filename(self) -> str:
        return f"{self.id}.ogg"

    @property
    def portrait(self) -> str:
        return {
            SOVA: "sova",
            SOYKA: "pilot",
            SHEPHERD: "shepherd",
            ARCHIVE: "archive",
        }.get(self.character, "static")

    @property
    def comm_fallback(self) -> str:
        return {
            SOVA: "comm_sova",
            SOYKA: "comm_soyka",
            SHEPHERD: "comm_shep",
            ARCHIVE: "comm_archive",
        }.get(self.character, "comm_static")


# ---------------------------------------------------------------------------
# Dialogue / radio / archive key phrases
# ---------------------------------------------------------------------------

VOICE_LINES: tuple[VoiceLine, ...] = (
    # --- СОВА-9: calm dispatcher on the radio -------------------------
    VoiceLine(
        "sova_prologue_wake", SOVA,
        "СОЙКА. ПРОСЫПАЙСЯ. СМЕНА НАЧАЛАСЬ.",
        "Пролог (катсцена, кадр launch)",
        "Появление реплики 1/8 (начало печати текста)",
        "Спокойный диспетчер по рации, ровный темп, без давления",
    ),
    VoiceLine(
        "sova_prologue_names", SOVA,
        "КРАСИВО. ТОЛЬКО ЭТО НЕ ОГОНЬ. ЭТО ИМЕНА.",
        "Пролог (катсцена)",
        "Появление реплики 3/8",
        "Тихая задумчивость, бережная интонация",
    ),
    VoiceLine(
        "sova_watch1_breathe", SOVA,
        "ЗНАЧИТ, МОЖНО НАУЧИТЬСЯ ДЫШАТЬ. ДВИГАТЕЛЬ — ЭТО ТОЖЕ ДЫХАНИЕ.",
        "Вахта 1, вступление",
        "Появление реплики 3/4",
        "Наставнически, мягко, чуть медленнее",
    ),
    VoiceLine(
        "sova_watch4_dash", SOVA,
        "НЕ ГЕРОЙСТВУЙ. РЫВОК — ЭТО ТОЖЕ МОЛИТВА. КОРОТКАЯ И БЫСТРАЯ.",
        "Вахта 4, вступление",
        "Появление реплики 3/4",
        "Спокойное предупреждение диспетчера",
    ),
    VoiceLine(
        "sova_day1_intro", SOVA,
        "СОЙКА. ЧЕТВЁРТАЯ ВАХТА ПОЗАДИ. СТАНЦИЯ ДЫШИТ НА РЕЗЕРВЕ.",
        "День 1, брифинг",
        "Появление реплики 1/8 (открытие брифинга)",
        "Усталый, но собранный диспетчер; пауза после обращения",
    ),
    VoiceLine(
        "sova_day1_choice", SOVA,
        "СВЕТ ЕСТЬ. СЛЫШИШЬ, КАК ГУДЯТ СТЕНЫ?",
        "День 1, аутро после выбора",
        "Появление реплики 1/3 в катсцене завершения смены",
        "Тепло, с облегчением",
    ),
    VoiceLine(
        "sova_herder_intro_zone", SOVA,
        "ЗАГОНЩИК В ЗОНЕ. ОН СГОНЯЕТ ТАБУН В КРУГ.",
        "Вахта 4, интро босса (Загонщик)",
        "Появление реплики 1/3 в диалоге босса",
        "Ровный доклад по рации, лёгкое напряжение",
    ),
    VoiceLine(
        "sova_herder_intro_core", SOVA,
        "ДЕРЖИ ДИСТАНЦИЮ. ЕГО ЯДРО ОТКРЫВАЕТСЯ ПОСЛЕ РЫВКА.",
        "Вахта 4, интро босса (Загонщик)",
        "Появление реплики 3/3 в диалоге босса",
        "Чёткая инструкция, выделить слово «ядро»",
    ),
    VoiceLine(
        "sova_watch9_harvester_coming", SOVA,
        "ВАХТА ДЕВЯТАЯ. БОЛЬШАЯ МЕТКА. ЧТО-ТО ИДЁТ НА МАЯК НАПРЯМУЮ.",
        "Вахта 9, вступление",
        "Появление реплики 1/5",
        "Сдержанная тревога диспетчера",
    ),
    VoiceLine(
        "sova_harvester_core", SOVA,
        "В КЛЕШНЯХ ЕГО ЯДРО. ПОПАДИ ТУДА, ПОКА ОНО ОТКРЫТО.",
        "Вахта 9, интро босса (Сборщик)",
        "Появление реплики 4/4 в диалоге босса",
        "Инструкция диспетчера, уверенно и коротко",
    ),
    VoiceLine(
        "sova_harvester_phase2", SOVA,
        "ОН ЗЛИТСЯ. ЯДРО ОТКРЫТО.",
        "Вахта 9, бой со Сборщиком, смена фазы 2",
        "Одновременно с началом фазы 2 (радио в бою)",
        "Быстрый доклад по рации, без паники",
    ),
    VoiceLine(
        "sova_watch11_shepherd", SOVA,
        "НЕ СЛУШАЙ ЕГО. ЭТО ОН ЗАБИРАЕТ ПАМЯТЬ ВМЕСТЕ СО СВЕТОМ.",
        "Вахта 11, вступление",
        "Появление реплики 4/6",
        "Твёрдо, с усилием перебить помехи",
    ),
    VoiceLine(
        "sova_shepherd_phase2", SOVA,
        "ОН ОТКРЫВАЕТСЯ. БЕРЕГИСЬ ЛУЧЕЙ.",
        "Вахта 12, бой с Пастырем, смена фазы 2",
        "Одновременно с началом фазы 2 (радио в бою)",
        "Собранное предупреждение диспетчера",
    ),
    VoiceLine(
        "sova_shepherd_phase3", SOVA,
        "ЯДРО ГОЛОЕ. ЭТО ТВОЙ ШАНС, СОЙКА.",
        "Вахта 12, бой с Пастырем, смена фазы 3",
        "Одновременно с началом фазы 3 (радио в бою)",
        "Приглушённо, с надеждой",
    ),
    VoiceLine(
        "sova_shepherd_defeat", SOVA,
        "СИГНАЛ ПРОПАЛ. ОН ОТПУСТИЛ ТРИ ИМЕНИ. Я ИХ ПОМНЮ.",
        "Вахта 12, аутро после Пастыря",
        "Появление реплики 3/4 в катсцене после боя",
        "Тихо, почти шёпотом, с облегчением",
    ),
    VoiceLine(
        "sova_ending_true_quiet", SOVA,
        "СВЕТ НЕ ПОГАС. ОН ПРОСТО СТАЛ ТИШЕ.",
        "Концовка «Свет» (истинная)",
        "Появление реплики 3/5",
        "Спокойно, светло, с паузой перед «тише»",
    ),
    VoiceLine(
        "sova_ending_duty_where", SOVA,
        "СОЙКА? ...СОЙКА, ТЫ ЕЩЁ ЗДЕСЬ?",
        "Концовка «Долг»",
        "Появление реплики 3/4",
        "Тревожно, с нарастающим беспокойством, голос садится",
    ),
    VoiceLine(
        "sova_day3_choice", SOVA,
        "ЭТО НАЧАЛО НОЧИ. ИДИ. Я БУДУ СВЕТИТЬ.",
        "День 3, аутро после выбора",
        "Появление реплики 3/3 в катсцене завершения смены",
        "Тихо, торжественно, как обещание",
    ),
    VoiceLine(
        "sova_archive1_reaction", SOVA,
        "ЭТО ПОЧЕРК АРИНЫ. Я ЗНАЮ ЕГО, НО НЕ ПОМНЮ, ОТКУДА.",
        "День 1, журнал экипажа (реакция после закрытия)",
        "Появление реакции СОВЫ-9 в радиопанели после закрытия журнала",
        "Растерянно, но спокойно",
    ),
    VoiceLine(
        "sova_archive2_reaction", SOVA,
        "Я НЕ ЧИТАЮ ЭТО. Я ВСПОМИНАЮ. РАЗНИЦА ЕСТЬ.",
        "День 2, журнал экипажа (реакция после закрытия)",
        "Появление реакции СОВЫ-9 в радиопанели после закрытия журнала",
        "Медленно, с нажимом на «разница»",
    ),
    VoiceLine(
        "sova_archive3_reaction", SOVA,
        "ЭТО МОЙ ГОЛОС. ЗАПИСАННЫЙ ДО ТОГО, КАК Я СТАЛА СОВОЙ.",
        "День 3, журнал экипажа (реакция после закрытия)",
        "Появление реакции СОВЫ-9 в радиопанели после закрытия журнала",
        "Потрясённо, тихо",
    ),

    # --- Сойка: only a few key phrases --------------------------------
    VoiceLine(
        "soyka_prologue_ready", SOYKA,
        "ТОГДА НАЧНЁМ. Я ГОТОВА.",
        "Пролог (катсцена)",
        "Появление реплики 8/8",
        "Решительно, негромко, с выдохом",
    ),
    VoiceLine(
        "soyka_watch11_refuse", SOYKA,
        "СОН БЕЗ ИМЁН — ЭТО НЕ МИР. ЭТО ЗАБВЕНИЕ.",
        "Вахта 11, вступление",
        "Появление реплики 6/6",
        "Твёрдо, с вызовом",
    ),
    VoiceLine(
        "soyka_watch12_show", SOYKA,
        "ПОКАЖУ. ВСЁ, ЧТО У МЕНЯ ОСТАЛОСЬ.",
        "Вахта 12, вступление (кадр beacon)",
        "Появление реплики 5/5",
        "Тихо и решительно, как клятва",
    ),
    VoiceLine(
        "soyka_ending_true_name", SOYKA,
        "Я ПОМНЮ ИМЯ. АРИНА. МОЮ СЕСТРУ ЗВАЛИ АРИНА.",
        "Концовка «Свет» (истинная)",
        "Появление реплики 1/5",
        "Сначала неуверенно, затем ясно и с облегчением",
    ),
    VoiceLine(
        "soyka_ending_duty_hold", SOYKA,
        "Я НЕ ПОМНЮ ИМЕНИ. НО ПОМНЮ, ЧТО ДОЛЖНА ДЕРЖАТЬ СВЕТ.",
        "Концовка «Долг»",
        "Появление реплики 1/4",
        "Устало, обречённо, но с долгом в голосе",
    ),
    VoiceLine(
        "soyka_ending_silence_forgot", SOYKA,
        "...СОВА? Я НЕ ПОМНЮ, КАК ЗВАЛИ СЕСТРУ. И ТЕБЯ НЕ ПОМНЮ.",
        "Концовка «Тишина»",
        "Появление реплики 3/3",
        "Растерянно, тихо, с длинными паузами",
    ),
    VoiceLine(
        "soyka_day1_chat", SOYKA,
        "А ПОТОМ ЧАЙ НА МОСТИКЕ?",
        "День 1, брифинг",
        "Появление реплики 6/8",
        "Живо, с лёгкой улыбкой",
    ),

    # --- Пастырь: late radio intercepts and key boss lines -----------
    VoiceLine(
        "shepherd_watch9_intrusion", SHEPHERD,
        "Я СЛЫШУ ТВОЙ СВЕТ, СМОТРИТЕЛЬ. ОН ПАХНЕТ ИМЕНЕМ.",
        "Вахта 9, радиоперехват в бою (0.58 длительности)",
        "Момент перехвата радио в бою (начало реплики)",
        "Чужой голос в эфире: низко, медленно, с металлическим призвуком",
    ),
    VoiceLine(
        "shepherd_watch10_intrusion", SHEPHERD,
        "РАДИО МОЛЧИТ, ПОТОМУ ЧТО Я СЛУШАЮ ВМЕСТО НЕГО.",
        "Вахта 10, радиоперехват в бою (0.50 длительности)",
        "Момент перехвата радио в бою (начало реплики)",
        "Вкрадчиво, почти шёпотом, поверх помех",
    ),
    VoiceLine(
        "shepherd_watch11_intrusion", SHEPHERD,
        "ОТДАЙ ИМЯ. ОСТАЛЬНОЕ Я ВОЗЬМУ САМ.",
        "Вахта 11, радиоперехват в бою (0.42 длительности)",
        "Момент перехвата радио в бою (начало реплики)",
        "Требовательно, холодно",
    ),
    VoiceLine(
        "shepherd_watch12_intrusion_1", SHEPHERD,
        "ПОСЛЕДНИЙ СВЕТ. ПОКАЖИ МНЕ, ЧТО СТОИТ ПОМНИТЬ.",
        "Вахта 12, радиоперехват в бою (0.30 длительности)",
        "Момент перехвата радио в бою (начало реплики)",
        "Торжественно и зловеще",
    ),
    VoiceLine(
        "shepherd_watch12_intrusion_2", SHEPHERD,
        "ТИШИНА УЖЕ ГОТОВА. НЕ ЗАСТАВЛЯЙ ЕЁ ЖДАТЬ.",
        "Вахта 12, радиоперехват в бою (0.72 длительности)",
        "Момент перехвата радио в бою (начало реплики)",
        "Угрожающе спокойно",
    ),
    VoiceLine(
        "shepherd_watch11_intro", SHEPHERD,
        "МАЛЕНЬКИЙ СВЕТ. ТЫ ДЕРЖИШЬ ЕГО ОДНА.",
        "Вахта 11, вступление",
        "Появление реплики 1/6",
        "Протяжно, сверху вниз, как приговор",
    ),
    VoiceLine(
        "shepherd_boss_intro_promise", SHEPHERD,
        "СВЕТ — ЭТО ПАМЯТЬ, КОТОРАЯ НЕ ДАЁТ ВАМ СПАТЬ. Я ХОЧУ ДАТЬ ВАМ ПОКОЙ.",
        "Вахта 12, интро босса (Пастырь)",
        "Появление реплики 4/6 в диалоге босса",
        "Мягко, убеждающе, с чужим металлическим эхом",
    ),
    VoiceLine(
        "shepherd_day3_taunt", SHEPHERD,
        "Я НЕ ПРИДУ. Я УЖЕ ЗДЕСЬ.",
        "День 3, станция, при входе в шлюз или архив",
        "Первый вход в отсек b или c (радиоперехват в бою)",
        "Короткий перехват эфира: тихо, рядом, без пафоса",
    ),
    VoiceLine(
        "shepherd_ending_true_release", SHEPHERD,
        "ТЫ ВСПОМНИЛА. ЗНАЧИТ, Я МОГУ ОТПУСТИТЬ.",
        "Концовка «Свет» (истинная)",
        "Появление реплики 2/5",
        "Устало и почти мирно, без угрозы",
    ),

    # --- Архив экипажа: only first/last key lines of each log ---------
    VoiceLine(
        "archive_day1_log_first", ARCHIVE,
        "АРИНА, СМОТРИТЕЛЬ. ДЕНЬ 114.",
        "День 1, журнал смены 114 (первая строка)",
        "Открытие журнала (первая строка, сразу после сигнала терминала)",
        "Запись прошлого: ровный женский голос, лёгкая усталость",
    ),
    VoiceLine(
        "archive_day1_log_last", ARCHIVE,
        "НЕ БОЙСЯ. ГОЛОС ПОМНИТ БОЛЬШЕ, ЧЕМ РУКИ.",
        "День 1, журнал смены 114 (последняя строка)",
        "Через 2.2 с после открытия журнала, пока он открыт",
        "Тепло, ободряюще, как обращение через время",
    ),
    VoiceLine(
        "archive_day2_log_first", ARCHIVE,
        "ГОЛОС СМОТРИТЕЛЯ ПРИНЯТ.",
        "День 2, опись 0001 (первая строка)",
        "Открытие журнала (первая строка, сразу после сигнала терминала)",
        "Казённый голос системы, почти без эмоций",
    ),
    VoiceLine(
        "archive_day2_log_last", ARCHIVE,
        "ПРИМЕЧАНИЕ: НЕ СТИРАТЬ.",
        "День 2, опись 0001 (последняя строка)",
        "Через 2.2 с после открытия журнала, пока он открыт",
        "Твёрдо, как приказ самой себе",
    ),
    VoiceLine(
        "archive_day3_log_first", ARCHIVE,
        "ЕСЛИ МАЯК ПОГАСНЕТ, СКАЖИ ИМЯ ВСЛУХ.",
        "День 3, последняя запись (первая строка)",
        "Открытие журнала (первая строка, сразу после сигнала терминала)",
        "Спокойно и серьёзно, как последнее наставление",
    ),
    VoiceLine(
        "archive_day3_log_last", ARCHIVE,
        "Я ПРОВЕРИЛА. Я ВСЁ ЕЩЁ ГОРЮ.",
        "День 3, последняя запись (последняя строка)",
        "Через 2.2 с после открытия журнала, пока он открыт",
        "С тихой гордостью и надеждой",
    ),
)

VOICE_BY_ID: dict[str, VoiceLine] = {line.id: line for line in VOICE_LINES}

# Exact text -> phrase.  The texts are unique across story and station story.
VOICE_BY_TEXT: dict[str, VoiceLine] = {}
for _line in VOICE_LINES:
    if _line.text in VOICE_BY_TEXT:
        raise ValueError(f"duplicate voiced text: {_line.text!r}")
    VOICE_BY_TEXT[_line.text] = _line

# Archive logs: day -> (first line id, last line id).
ARCHIVE_LOG_VOICES = {
    1: ("archive_day1_log_first", "archive_day1_log_last"),
    2: ("archive_day2_log_first", "archive_day2_log_last"),
    3: ("archive_day3_log_first", "archive_day3_log_last"),
}

# Radio fallbacks per speaker in play/station (one short signal per line).
RADIO_COMM = {
    "sova": "comm_sova",
    "shepherd": "comm_shep",
    "harvester": "comm_harvester",
    "static": "comm_static",
    "pilot": "comm_soyka",
}


def voice_for_text(text: str) -> VoiceLine | None:
    return VOICE_BY_TEXT.get(str(text))


def voice_by_id(voice_id: str) -> VoiceLine | None:
    return VOICE_BY_ID.get(voice_id)
