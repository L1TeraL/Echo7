"""Fourteen chapter 2 watch definitions (global indices 13..26)."""
from __future__ import annotations

from dataclasses import dataclass, field

from .. import progression
from ..arena import ARENA_BOUNDS
from .. import settings as S

# Convenience aliases for readable wave tables.
P = "parasite"
H = "heavy"
SUP = "support"
HU = "hunter"


@dataclass(frozen=True)
class Ch2LevelConfig:
    index: int                     # global watch index 13..26
    local: int                     # chapter-local watch 1..14
    name: str
    tagline: str
    duration: float                    # exact survival time for anomaly_survival
    objective: str = "standard"    # standard | defense | escort | anomaly_survival
    tier: float = 1.0
    player_hull: float = 82.0
    # (time, ((enemy_kind, count), ...))
    waves: tuple = ()
    max_enemies: int = 6
    boss: str | None = None        # fortress | distorter | leviathan_first | leviathan_final
    boss_at: float = 0.0
    anomalies: tuple = ()
    arena_objects: tuple = ()
    target_hp: float = 150.0
    escort_duration: float = 44.0
    intervention: str | None = None   # signals | silhouette | raids | presence | constant
    chapter: int = 2

    @property
    def title(self) -> str:
        return f"ГЛАВА 2 · ВАХТА {self.local}/14"

    @property
    def is_boss(self) -> bool:
        return self.boss is not None

    @property
    def allows_arena_objects(self) -> bool:
        # The first meeting and the final leader fight are clean open fields.
        return self.local not in (7, 14)

    @property
    def special_mod(self) -> str | None:
        return progression.ALIEN_MODS_BY_WATCH.get(self.index)


def _w(time: float, *entries) -> tuple:
    return (float(time), tuple((kind, int(count)) for kind, count in entries))


LEVELS: tuple[Ch2LevelConfig, ...] = (
    # --- Act I: Приближение (1-4) -------------------------------------
    Ch2LevelConfig(
        index=13, local=1, name="НЕИЗВЕСТНЫЕ СИГНАЛЫ",
        tagline="ЧТО-ТО ИДЁТ НА МАЯК",
        duration=34.0, tier=1.0, player_hull=82.0, max_enemies=5,
        waves=(
            _w(1.4, (P, 2)),
            _w(9.0, (P, 3), (HU, 1)),
            _w(19.0, (HU, 2), (P, 2)),
            _w(27.0, (P, 2), (HU, 2), (SUP, 1)),
        ),
        intervention="signals",
    ),
    Ch2LevelConfig(
        index=14, local=2, name="ПЕРВОЕ ЗАРАЖЕНИЕ",
        tagline="РОЙ СТАНОВИТСЯ ОРГАНИЗОВАННЕЕ",
        duration=40.0, tier=1.25, player_hull=84.0, max_enemies=6,
        waves=(
            _w(1.2, (P, 2), (H, 1)),
            _w(10.0, (P, 2), (SUP, 1), (HU, 1)),
            _w(20.0, (H, 2), (SUP, 1), (P, 2)),
            _w(30.0, (H, 1), (SUP, 1), (HU, 2), (P, 1)),
        ),
        arena_objects=(
            {"kind": "growth", "at": (620, 280), "hp": 34},
            {"kind": "growth", "at": (1320, 760), "hp": 34},
        ),
        intervention="signals",
    ),
    Ch2LevelConfig(
        index=15, local=3, name="ПАНЦИРНАЯ КРЕПОСТЬ",
        tagline="БРОНЯ, КОТОРУЮ НУЖНО ВСКРЫТЬ",
        duration=3.0, tier=1.35, player_hull=86.0, max_enemies=4,
        waves=(_w(0.7, (P, 2)),),
        boss="fortress", boss_at=2.2,
        # Destructible covers: helpful, but the boss breaks them quickly.
        arena_objects=(
            {"kind": "cover", "at": (660, 880), "w": 74, "h": 54, "hp": 55},
            {"kind": "cover", "at": (1280, 880), "w": 74, "h": 54, "hp": 55},
            {"kind": "cover", "at": (960, 760), "w": 84, "h": 46, "hp": 45},
        ),
    ),
    Ch2LevelConfig(
        index=16, local=4, name="ПОСЛЕДСТВИЯ",
        tagline="КОЛОНИЯ ПОД ОГНЁМ",
        duration=46.0, objective="defense", tier=1.45,
        player_hull=88.0, max_enemies=6, target_hp=170.0,
        waves=(
            _w(1.2, (P, 3)),
            _w(9.0, (HU, 2), (P, 2)),
            _w(19.0, (H, 2), (SUP, 1)),
            _w(29.0, (P, 3), (HU, 2)),
            _w(38.0, (H, 2), (HU, 2), (SUP, 1)),
        ),
        arena_objects=(
            {"kind": "growth", "at": (460, 760), "hp": 40},
            {"kind": "growth", "at": (1460, 760), "hp": 40},
        ),
        intervention="silhouette",
    ),
    # --- Act II: Пробуждение (5-9) ------------------------------------
    Ch2LevelConfig(
        index=17, local=5, name="ОРГАНИЧЕСКАЯ УГРОЗА",
        tagline="ПРИТЯЖЕНИЕ К ЧУЖОЙ ВОЛЕ",
        duration=44.0, tier=1.65, player_hull=90.0, max_enemies=6,
        waves=(
            _w(1.2, (P, 3), (H, 1)),
            _w(10.0, (P, 2), (SUP, 1), (HU, 2)),
            _w(20.0, (H, 2), (SUP, 2), (HU, 1)),
            _w(31.0, (P, 3), (H, 1), (SUP, 1), (HU, 2)),
        ),
        anomalies=(
            {"kind": "gravity", "at": (760, 420), "radius": 250, "strength": 160},
            {"kind": "gravity", "at": (1180, 620), "radius": 250, "strength": 160},
        ),
        arena_objects=(
            {"kind": "growth", "at": (360, 320), "hp": 42},
            {"kind": "growth", "at": (1560, 780), "hp": 42},
        ),
        intervention="silhouette",
    ),
    Ch2LevelConfig(
        index=18, local=6, name="АНОМАЛИЯ",
        tagline="ПРОСТРАНСТВО ПЕРЕСТАЛО БЫТЬ ПРЯМЫМ",
        duration=46.0, objective="anomaly_survival", tier=1.8,
        player_hull=92.0, max_enemies=6,
        waves=(
            _w(1.2, (P, 2), (HU, 2)),
            _w(11.0, (SUP, 1), (H, 1), (P, 2)),
            _w(21.0, (HU, 2), (SUP, 1), (H, 1)),
            _w(32.0, (P, 3), (HU, 2), (H, 1)),
        ),
        anomalies=(
            {"kind": "gravity", "at": (960, 540), "radius": 320, "strength": 190},
            {"kind": "funnel", "at": (520, 760), "radius": 200, "strength": 200},
            {"kind": "distortion", "at": (1320, 360), "radius": 240, "strength": 2.6},
            {"kind": "delay", "at": (960, 820), "radius": 140},
            {"kind": "rift", "at": (430, 300), "exit": (1500, 760), "radius": 34},
        ),
        intervention="raids",
    ),
    Ch2LevelConfig(
        index=19, local=7, name="ПЕРВОЕ СТОЛКНОВЕНИЕ",
        tagline="ОН СМОТРИТ НА МАЯК",
        duration=3.0, tier=1.9, player_hull=94.0, max_enemies=4,
        waves=(_w(0.8, (P, 2)),),
        boss="leviathan_first", boss_at=2.0,
        # arena_objects intentionally empty: clean open arena.
        arena_objects=(),
    ),
    Ch2LevelConfig(
        index=20, local=8, name="ЭХО ПРИСУТСТВИЯ",
        tagline="СОПРОВОЖДЕНИЕ ПОД ПРИЦЕЛОМ",
        duration=46.0, objective="escort", tier=2.0,
        player_hull=94.0, max_enemies=6, target_hp=170.0, escort_duration=44.0,
        waves=(
            _w(1.2, (P, 2), (HU, 2)),
            _w(10.0, (HU, 2), (SUP, 1)),
            _w(20.0, (H, 1), (SUP, 1), (P, 2)),
            _w(30.0, (HU, 2), (H, 1), (P, 2)),
            _w(39.0, (SUP, 1), (HU, 2), (H, 1)),
        ),
        anomalies=(
            {"kind": "delay", "at": (1100, 500), "radius": 150},
            {"kind": "rift", "at": (520, 820), "exit": (1440, 260), "radius": 34},
        ),
        arena_objects=(
            {"kind": "growth", "at": (900, 280), "hp": 46},
        ),
        intervention="raids",
    ),
    Ch2LevelConfig(
        index=21, local=9, name="ИСКАЖАТЕЛЬ ПРОСТРАНСТВА",
        tagline="РАЗУМ, РАЗОРВАННЫЙ НА ЧАСТИ",
        duration=3.0, tier=2.15, player_hull=96.0, max_enemies=4,
        waves=(_w(0.9, (HU, 2)),),
        boss="distorter", boss_at=2.2,
        arena_objects=(),
    ),
    # --- Act III: Сокровище (10-14) -----------------------------------
    Ch2LevelConfig(
        index=22, local=10, name="ЧУЖИЕ ВОСПОМИНАНИЯ",
        tagline="ТЫ ПОМНИШЬ НЕ СВОЁ",
        duration=46.0, tier=2.35, player_hull=96.0, max_enemies=6,
        waves=(
            _w(1.2, (P, 3), (HU, 2)),
            _w(10.0, (H, 1), (SUP, 2), (HU, 2)),
            _w(20.0, (P, 2), (H, 2), (SUP, 1)),
            _w(30.0, (HU, 3), (SUP, 1), (H, 1)),
            _w(39.0, (P, 3), (HU, 2), (H, 1), (SUP, 1)),
        ),
        anomalies=(
            {"kind": "gravity", "at": (960, 540), "radius": 270, "strength": 170},
            {"kind": "delay", "at": (620, 360), "radius": 130},
            {"kind": "distortion", "at": (1320, 720), "radius": 200, "strength": 2.2},
        ),
        arena_objects=(
            {"kind": "growth", "at": (360, 820), "hp": 48},
            {"kind": "growth", "at": (1560, 260), "hp": 48},
        ),
        intervention="presence",
    ),
    Ch2LevelConfig(
        index=23, local=11, name="ОБОРОНА МАЯКА",
        tagline="СВЕТ НАДО УДЕРЖАТЬ",
        duration=48.0, objective="defense", tier=2.45,
        player_hull=98.0, max_enemies=6, target_hp=190.0,
        waves=(
            _w(1.2, (P, 3), (HU, 2)),
            _w(9.0, (HU, 2), (H, 1)),
            _w(18.0, (P, 3), (SUP, 1), (HU, 2)),
            _w(27.0, (H, 2), (HU, 2), (SUP, 1)),
            _w(36.0, (P, 3), (HU, 2), (H, 2)),
        ),
        anomalies=(
            {"kind": "funnel", "at": (600, 420), "radius": 220, "strength": 210},
            {"kind": "distortion", "at": (1320, 620), "radius": 220, "strength": 2.4},
        ),
        arena_objects=(
            {"kind": "hazard_structure", "at": (480, 720), "hp": 55},
            {"kind": "hazard_structure", "at": (1440, 360), "hp": 55},
        ),
        intervention="presence",
    ),
    Ch2LevelConfig(
        index=24, local=12, name="ПЕРЕД ЗАПРЕТНОЙ СЕКЦИЕЙ",
        tagline="ЗАКРЫТАЯ СЕКЦИЯ ОТВЕЧАЕТ",
        duration=44.0, tier=2.55, player_hull=100.0, max_enemies=6,
        waves=(
            _w(1.2, (P, 3), (SUP, 1)),
            _w(10.0, (HU, 3), (H, 1)),
            _w(20.0, (H, 1), (SUP, 2), (P, 2)),
            _w(30.0, (HU, 3), (H, 1), (SUP, 1)),
        ),
        anomalies=(
            {"kind": "rift", "at": (520, 300), "exit": (1420, 780), "radius": 34},
            {"kind": "delay", "at": (960, 540), "radius": 150},
        ),
        arena_objects=(
            {"kind": "growth", "at": (760, 300), "hp": 50},
            {"kind": "growth", "at": (1160, 780), "hp": 50},
        ),
        intervention="presence",
    ),
    Ch2LevelConfig(
        index=25, local=13, name="ПЕРЕД БУРЕЙ",
        tagline="НЕБО ЗАПОЛНЕНО СИГНАЛАМИ",
        duration=46.0, tier=2.75, player_hull=102.0, max_enemies=8,
        waves=(
            _w(1.0, (P, 4), (HU, 2)),
            _w(8.0, (HU, 3), (SUP, 1), (H, 1)),
            _w(16.0, (P, 4), (H, 2), (SUP, 1)),
            _w(24.0, (HU, 3), (P, 3), (SUP, 2)),
            _w(32.0, (H, 2), (HU, 3), (P, 3), (SUP, 1)),
            _w(39.0, (P, 4), (HU, 3), (H, 2), (SUP, 2)),
        ),
        anomalies=(
            {"kind": "gravity", "at": (960, 540), "radius": 300, "strength": 160},
            {"kind": "distortion", "at": (640, 720), "radius": 210, "strength": 2.3},
            {"kind": "distortion", "at": (1280, 340), "radius": 210, "strength": 2.3},
        ),
        arena_objects=(
            {"kind": "growth", "at": (400, 260), "hp": 52},
            {"kind": "growth", "at": (1520, 820), "hp": 52},
        ),
        intervention="constant",
    ),
    Ch2LevelConfig(
        index=26, local=14, name="СОКРОВИЩЕ",
        tagline="ТО, ЧТО НЕЛЬЗЯ НАЗВАТЬ",
        duration=3.0, tier=3.0, player_hull=108.0, max_enemies=6,
        waves=(_w(0.8, (P, 2)),),
        boss="leviathan_final", boss_at=1.8,
        # Clean open arena: no covers, columns, growths, barriers or hazards.
        arena_objects=(),
        anomalies=(),
        intervention="constant",
    ),
)

LEVEL_BY_INDEX: dict[int, Ch2LevelConfig] = {lv.index: lv for lv in LEVELS}
LEVEL_BY_LOCAL: dict[int, Ch2LevelConfig] = {lv.local: lv for lv in LEVELS}


def level_for_watch(index: int) -> Ch2LevelConfig:
    return LEVEL_BY_INDEX[int(index)]


def level_for_local(local: int) -> Ch2LevelConfig:
    return LEVEL_BY_LOCAL[int(local)]


__all__ = [
    "Ch2LevelConfig", "LEVELS", "LEVEL_BY_INDEX", "LEVEL_BY_LOCAL",
    "level_for_watch", "level_for_local",
]
