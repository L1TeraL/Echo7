from __future__ import annotations

import random

from game import settings as S
from game.waves import LEVEL_BY_INDEX, Spawner


class DummyCtx:
    def __init__(self) -> None:
        self.enemies: list = []
        self.meteors: list = []
        self.enemy_spawns: list[str] = []
        self.radio_lines: list[str] = []
        self.bosses: list[str] = []

    def spawn_meteor(self, x, size="medium", speed=None, drift=None) -> None:
        self.meteors.append((x, size, speed, drift))

    def spawn_enemy(self, kind, x, y=None) -> None:
        self.enemy_spawns.append(kind)
        self.enemies.append(kind)

    def spawn_boss(self, kind: str) -> None:
        self.bosses.append(kind)

    def radio(self, text: str, who: str = "sova") -> None:
        self.radio_lines.append(text)

    def sfx(self, name: str, volume: float = 0.5) -> None:
        pass


def test_level_director_spawns_and_stops() -> None:
    level = LEVEL_BY_INDEX[7]
    spawner = Spawner(level)
    ctx = DummyCtx()
    for _ in range(int(level.duration / 0.05) + 10):
        spawner.update(0.05, ctx, boss_active=False)
    assert spawner.stopped
    assert ctx.meteors
    assert ctx.enemy_spawns
    assert "seeker" in ctx.enemy_spawns


def test_introductory_watch_only_sends_meteors() -> None:
    level = LEVEL_BY_INDEX[1]
    spawner = Spawner(level)
    ctx = DummyCtx()
    for _ in range(int(level.duration / 0.05) + 10):
        spawner.update(0.05, ctx, boss_active=False)
    assert spawner.stopped
    assert ctx.meteors
    assert ctx.enemy_spawns == []


def test_boss_spawns_at_configured_time() -> None:
    level = LEVEL_BY_INDEX[9]
    spawner = Spawner(level)
    ctx = DummyCtx()
    spawner.update(level.boss_at - 1.0, ctx, boss_active=False)
    assert not ctx.bosses
    spawner.update(1.1, ctx, boss_active=False)
    assert spawner.boss_spawned
    assert ctx.bosses == [level.boss]
    # No further waves while the boss is alive.
    before = len(ctx.meteors)
    spawner.update(10.0, ctx, boss_active=True)
    assert len(ctx.meteors) == before


def test_boss_spawn_waits_until_active_slot_is_free() -> None:
    level = LEVEL_BY_INDEX[12]
    spawner = Spawner(level)
    ctx = DummyCtx()
    spawner.update(level.boss_at + 0.1, ctx, boss_active=False)
    assert ctx.bosses == ["shepherd"]


def test_tutorial_watches_introduce_their_enemy_scripts() -> None:
    expected = {
        2: "seeker",
        3: "herald",
        4: "ram",
        5: "ram",
        6: "ram",
    }
    for index, kind in expected.items():
        level = LEVEL_BY_INDEX[index]
        assert kind in level.opening
        spawner = Spawner(level)
        ctx = DummyCtx()
        for _ in range(int(level.duration / 0.05) + 10):
            spawner.update(0.05, ctx, boss_active=False)
        assert kind in ctx.enemy_spawns


def test_twelve_watches_and_three_bosses() -> None:
    assert sorted(LEVEL_BY_INDEX) == list(range(1, 13))
    bosses = {index: lv.boss for index, lv in LEVEL_BY_INDEX.items() if lv.boss}
    assert bosses == {4: "herder", 9: "harvester", 12: "shepherd"}
    watch4 = LEVEL_BY_INDEX[4]
    assert watch4.duration == 40.0
    assert watch4.boss_at == 40.0
    # Tutorial watches are gentler than the arc that follows them.
    assert all(LEVEL_BY_INDEX[i].tier < LEVEL_BY_INDEX[7].tier for i in range(1, 7))
    assert [LEVEL_BY_INDEX[i].tier for i in range(7, 13)] == [1, 2, 3, 4, 5, 6]


def test_late_watches_have_a_readable_number_of_objects() -> None:
    for index in (10, 11, 12):
        level = LEVEL_BY_INDEX[index]
        assert level.max_enemies <= 5
        assert level.enemy_range[0] >= 3.0
        assert level.meteor_range[0] >= 0.9
        assert level.enemy_weights["herald"] <= 1.1
        assert level.colony_hull > S.COLONY_HULL
        assert level.player_hull > S.PLAYER_HULL
    assert LEVEL_BY_INDEX[10].colony_hull < LEVEL_BY_INDEX[11].colony_hull < LEVEL_BY_INDEX[12].colony_hull
    assert LEVEL_BY_INDEX[10].player_hull < LEVEL_BY_INDEX[11].player_hull < LEVEL_BY_INDEX[12].player_hull


def test_beats_never_exceed_the_enemy_cap() -> None:
    level = LEVEL_BY_INDEX[11]
    ctx = DummyCtx()
    ctx.enemies = ["seeker"] * level.max_enemies
    spawner = Spawner(level)
    for _ in range(20):
        spawner.beat(ctx)
    assert ctx.enemy_spawns == []

    ctx = DummyCtx()
    ctx.enemies = ["seeker"] * (level.max_enemies - 2)
    spawner = Spawner(level)
    for _ in range(20):
        spawner.beat(ctx)
    assert len(ctx.enemy_spawns) <= 2


def test_early_flight_and_enemy_encounters_are_fixed_across_seeds() -> None:
    class RecordingCtx(DummyCtx):
        def __init__(self):
            super().__init__()
            self.positions = []

        def spawn_enemy(self, kind, x, y=None):
            super().spawn_enemy(kind, x, y)
            self.positions.append(x)

    for seed in range(10):
        spawner = Spawner(LEVEL_BY_INDEX[1], random.Random(seed))
        ctx = RecordingCtx()
        for _ in range(100):
            spawner.update(0.05, ctx, False)
        assert ctx.meteors[0][:2] == (S.WIDTH * 0.5, "small")
        assert ctx.meteors[1][:2] == (S.WIDTH * 0.3, "small")
        assert ctx.meteors[0][3] == ctx.meteors[1][3] == 0
        for index, kind in ((2, "seeker"), (3, "herald")):
            spawner = Spawner(LEVEL_BY_INDEX[index], random.Random(seed))
            ctx = RecordingCtx()
            for _ in range(60):
                spawner.update(0.05, ctx, False)
            assert ctx.enemy_spawns[0] == kind
            assert ctx.positions[0] == S.WIDTH * 0.5


def test_early_beats_cannot_introduce_enemy_before_its_lesson() -> None:
    class HeraldRoll(random.Random):
        def random(self):
            return 0.99  # forces the herald branch of the old random beat

    for index in (2, 3):
        spawner = Spawner(LEVEL_BY_INDEX[index], HeraldRoll(1))
        ctx = DummyCtx()
        spawner.beat(ctx)
        assert ctx.enemy_spawns == []  # fixed opening must happen first
        spawner.opening_index = len(spawner.level.opening)
        spawner.beat(ctx)
        if index == 2:
            assert ctx.enemy_spawns == ["seeker"]
        else:
            assert ctx.enemy_spawns == ["herald", "herald"]
    assert [LEVEL_BY_INDEX[i].duration for i in (1, 2, 3)] == [30, 36, 38]
