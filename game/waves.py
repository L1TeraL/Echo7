"""Watch configurations and the spawn director."""
from __future__ import annotations

import random
from dataclasses import dataclass

from . import settings as S
from .entities import ELITE_MODIFIERS


@dataclass(frozen=True)
class LevelConfig:
    index: int
    duration: float
    meteor_range: tuple[float, float]
    enemy_range: tuple[float, float]
    enemy_weights: dict[str, float]
    speed: float
    max_enemies: int
    # Entity scaling is independent from the watch number so the original six
    # watches keep the exact balance they had before six tutorial watches were
    # inserted in front of them.
    tier: float = 1.0
    # Fixed opening spawns make tutorial watches teach their mechanic reliably
    # (the seeded random director could otherwise skip rams for a whole watch).
    opening: tuple[str, ...] = ()
    colony_hull: int = S.COLONY_HULL
    player_hull: int = S.PLAYER_HULL
    boss: str | None = None
    boss_at: float = 0.0
    accent: tuple[int, int, int] = S.NEBULA_A
    stars: float = 1.0


LEVELS: list[LevelConfig] = [
    # --- Tutorial arc: watches 1-6 ------------------------------------
    # Watch 1 is a pure flight lesson: meteors only, small and slow.
    LevelConfig(
        index=1,
        duration=30.0,
        meteor_range=(2.4, 3.4),
        enemy_range=(99.0, 120.0),
        enemy_weights={},
        speed=0.82,
        max_enemies=0,
        tier=0.0,
        accent=S.NEBULA_A,
        stars=0.7,
    ),
    # Watch 2: the first seekers, one at a time.
    LevelConfig(
        index=2,
        duration=36.0,
        meteor_range=(1.9, 2.8),
        enemy_range=(7.5, 10.0),
        enemy_weights={"seeker": 1.0},
        speed=0.9,
        max_enemies=2,
        tier=0.15,
        opening=("seeker",),
        accent=S.NEBULA_B,
        stars=0.85,
    ),
    # Watch 3: heralds return fire.
    LevelConfig(
        index=3,
        duration=38.0,
        meteor_range=(1.7, 2.5),
        enemy_range=(6.0, 8.0),
        enemy_weights={"seeker": 2.0, "herald": 1.0},
        speed=0.95,
        max_enemies=3,
        tier=0.3,
        opening=("herald", "seeker"),
        accent=S.NEBULA_C,
        stars=0.95,
    ),
    # Watch 4: rams teach the dash.
    LevelConfig(
        index=4,
        duration=40.0,
        meteor_range=(1.5, 2.2),
        enemy_range=(5.2, 7.0),
        enemy_weights={"seeker": 2.0, "herald": 1.2, "ram": 0.6},
        speed=1.0,
        max_enemies=4,
        tier=0.45,
        opening=("seeker", "ram", "herald", "seeker"),
        boss="herder",
        boss_at=40.0,
        accent=S.NEBULA_B,
        stars=1.0,
    ),
    # Watch 5: mixed formations.
    LevelConfig(
        index=5,
        duration=42.0,
        meteor_range=(1.4, 2.0),
        enemy_range=(4.6, 6.2),
        enemy_weights={"seeker": 2.0, "herald": 1.6, "ram": 1.0},
        speed=1.04,
        max_enemies=4,
        tier=0.6,
        opening=("herald", "ram", "seeker"),
        accent=S.NEBULA_C,
        stars=1.08,
    ),
    # Watch 6: rehearsal for the real swarm, still without a boss.
    LevelConfig(
        index=6,
        duration=42.0,
        meteor_range=(1.3, 2.0),
        enemy_range=(4.4, 5.8),
        enemy_weights={"seeker": 2.0, "herald": 1.2, "ram": 0.8},
        speed=1.02,
        max_enemies=4,
        tier=0.8,
        opening=("seeker", "herald", "ram"),
        accent=S.NEBULA_A,
        stars=1.15,
    ),
    # --- Original arc: watches 7-12 (formerly 1-6) ---------------------
    # Parameters, bosses and pacing are preserved; only the index moved.
    LevelConfig(
        index=7,
        duration=46.0,
        meteor_range=(1.15, 1.9),
        enemy_range=(3.4, 4.8),
        enemy_weights={"seeker": 1.0},
        speed=1.0,
        max_enemies=5,
        tier=1.0,
        accent=S.NEBULA_A,
        stars=1.0,
    ),
    LevelConfig(
        index=8,
        duration=52.0,
        meteor_range=(0.95, 1.6),
        enemy_range=(2.6, 3.7),
        enemy_weights={"seeker": 3.0, "herald": 1.2},
        speed=1.06,
        max_enemies=6,
        tier=2.0,
        accent=S.NEBULA_B,
        stars=1.1,
    ),
    LevelConfig(
        index=9,
        duration=44.0,
        meteor_range=(0.9, 1.5),
        enemy_range=(2.5, 3.5),
        enemy_weights={"seeker": 2.0, "herald": 1.4, "ram": 0.5},
        speed=1.1,
        max_enemies=6,
        tier=3.0,
        boss="harvester",
        boss_at=30.0,
        accent=S.NEBULA_C,
        stars=1.15,
    ),
    # Watches 10-12 were a wall of meteors, heralds and rams at the same time.
    # They stay the hardest watches, but with fewer simultaneous enemies,
    # longer gaps between spawns and much rarer herald stacks.
    LevelConfig(
        index=10,
        duration=54.0,
        meteor_range=(1.2, 1.85),
        enemy_range=(3.0, 4.2),
        enemy_weights={"seeker": 2.2, "herald": 1.1, "ram": 0.8},
        speed=1.12,
        max_enemies=5,
        tier=4.0,
        colony_hull=104,
        player_hull=84,
        accent=S.NEBULA_B,
        stars=1.25,
    ),
    LevelConfig(
        index=11,
        duration=56.0,
        meteor_range=(1.15, 1.8),
        enemy_range=(3.0, 4.1),
        enemy_weights={"seeker": 2.3, "herald": 1.1, "ram": 1.0},
        speed=1.18,
        max_enemies=5,
        tier=5.0,
        colony_hull=116,
        player_hull=91,
        accent=S.NEBULA_C,
        stars=1.35,
    ),
    LevelConfig(
        index=12,
        duration=46.0,
        meteor_range=(1.15, 1.8),
        enemy_range=(3.1, 4.3),
        enemy_weights={"seeker": 2.2, "herald": 1.0, "ram": 1.1},
        speed=1.22,
        max_enemies=5,
        tier=6.0,
        colony_hull=128,
        player_hull=98,
        boss="shepherd",
        boss_at=32.0,
        accent=S.NEBULA_A,
        stars=1.5,
    ),
]

LEVEL_BY_INDEX = {lv.index: lv for lv in LEVELS}


class Spawner:
    """Turns watch configuration into a stream of meteors, enemies and beats."""

    def __init__(self, level: LevelConfig, rng: random.Random | None = None):
        self.level = level
        self.rng = rng or random.Random(1000 + level.index)
        self.meteor_t = 1.2
        self.enemy_t = 2.0
        self.beat_t = 14.0
        self.time = 0.0
        self.boss_spawned = False
        self.stopped = False
        self.opening_index = 0
        self.meteor_count = 0

    # ------------------------------------------------------------------
    def update(self, dt: float, ctx, boss_active: bool) -> None:
        if self.stopped:
            return
        self.time += dt
        if boss_active:
            return

        lv = self.level
        if lv.boss and not self.boss_spawned and self.time >= lv.boss_at:
            self.boss_spawned = True
            ctx.spawn_boss(lv.boss)
            return
        if not lv.boss and self.time >= lv.duration:
            self.stopped = True
            return
        if lv.boss and self.boss_spawned:
            return

        self.meteor_t -= dt
        if self.meteor_t <= 0:
            lo, hi = lv.meteor_range
            self.meteor_t = self.rng.uniform(lo, hi)
            self.spawn_meteor(ctx)

        if lv.enemy_weights:
            self.enemy_t -= dt
            if self.enemy_t <= 0:
                lo, hi = lv.enemy_range
                self.enemy_t = self.rng.uniform(lo, hi)
                if self.opening_index < len(lv.opening) or len(ctx.enemies) < lv.max_enemies:
                    self.spawn_enemy(ctx)

            self.beat_t -= dt
            if self.beat_t <= 0:
                self.beat_t = self.rng.uniform(16.0, 22.0)
                self.beat(ctx)

    # ------------------------------------------------------------------
    def meteor_size(self) -> str:
        roll = self.rng.random()
        if roll < 0.5:
            return "small"
        if roll < 0.86:
            return "medium"
        return "large"

    def spawn_meteor(self, ctx) -> None:
        x = self.rng.uniform(30, S.WIDTH - 30)
        size = self.meteor_size()
        speed = self.rng.uniform(44, 64) * S.WORLD_SCALE * self.level.speed
        drift = self.rng.uniform(-14, 14) * S.WORLD_SCALE
        if self.level.index == 1 and self.meteor_count < 2:
            # First flight lesson is reproducible and centred, before the
            # random stream introduces larger or drifting meteors. Keep RNG
            # consumption unchanged so later waves remain seeded as before.
            x = S.WIDTH * (0.50 if self.meteor_count == 0 else 0.30)
            size = "small"
            drift = 0.0
            speed = 44 * S.WORLD_SCALE * self.level.speed
        self.meteor_count += 1
        ctx.spawn_meteor(x, size, speed=speed, drift=drift)

    def elite_chance(self) -> float:
        """Elite spawn probability: 10% on watches 6-8, 15% on 9-12."""
        index = self.level.index
        if index < 6:
            return 0.0
        if index <= 8:
            return 0.10
        return 0.15

    def live_elites(self, ctx) -> int:
        return sum(
            1 for e in getattr(ctx, "enemies", ())
            if getattr(e, "elite", None) and getattr(e, "alive", True)
        )

    def roll_elite(self, ctx, kind: str) -> str | None:
        chance = self.elite_chance()
        if chance <= 0.0:
            return None
        modifiers = ELITE_MODIFIERS.get(kind)
        if not modifiers:
            return None
        # A full elite slot skips the roll entirely so the RNG stream is not
        # consumed by an attack that cannot become an elite.
        if self.live_elites(ctx) >= S.MAX_ELITES:
            return None
        if self.rng.random() >= chance:
            return None
        return self.rng.choice(modifiers)

    def spawn_enemy(self, ctx) -> None:
        opening = self.level.opening
        fixed = self.opening_index < len(opening)
        if fixed:
            kind = opening[self.opening_index]
            self.opening_index += 1
        else:
            kinds = list(self.level.enemy_weights.keys())
            weights = list(self.level.enemy_weights.values())
            kind = self.rng.choices(kinds, weights=weights, k=1)[0]
        x = self.rng.uniform(47, S.WIDTH - 47)
        if fixed and self.level.index in (2, 3) and self.opening_index == 1:
            # The first seeker/herald is explicitly visible near the middle
            # instead of potentially emerging at a far edge of the screen.
            x = S.WIDTH * 0.5
        elite = None if fixed else self.roll_elite(ctx, kind)
        if elite is None:
            ctx.spawn_enemy(kind, x)
            return
        try:
            ctx.spawn_enemy(kind, x, elite=elite)
        except TypeError:
            # Older lightweight test contexts may not accept the new kwarg.
            ctx.spawn_enemy(kind, x)

    def beat(self, ctx) -> None:
        """Occasional set-piece: a meteor shower or a small squadron."""
        roll = self.rng.random()
        # Early tutorials introduce one kind at a time. A standard beat is
        # not allowed to introduce a kind before its fixed encounter.
        if self.level.index <= 3 and self.opening_index < len(self.level.opening):
            return
        if roll < 0.4:
            for i in range(4):
                x = 100 + i * 147 + self.rng.uniform(-17, 17)
                ctx.spawn_meteor(x, "small", speed=self.rng.uniform(70, 95) * S.WORLD_SCALE, drift=self.rng.uniform(-8, 8) * S.WORLD_SCALE)
            ctx.radio("СЕЙСМИЧЕСКИЙ ЗАЛП. ДЕРЖИСЬ.", "sova")
            ctx.sfx("warning")
            return
        # Beats must respect the crowd cap too, otherwise a squadron can push
        # the screen past max_enemies and create an unreadable wall.
        slots = max(0, self.level.max_enemies - len(ctx.enemies))
        if slots <= 0:
            return
        if self.level.index <= 3:
            if not self.level.enemy_weights:
                return
            if self.level.index == 2:
                slots = min(slots, 1)
        if roll < 0.7 or (self.level.index <= 3 and "herald" not in self.level.enemy_weights):
            for i in range(min(3, slots)):
                ctx.spawn_enemy("seeker", 150 + i * 167)
            ctx.radio("ГРУППА ЖНЕЦОВ НА ПОДХОДЕ.", "sova")
        else:
            for _ in range(min(2, slots)):
                ctx.spawn_enemy("herald", self.rng.uniform(100, S.WIDTH - 100))
            ctx.radio("ВЕСТНИКИ НА ПОДХОДЕ. ОНИ СМОТРЯТ НА ТЕБЯ.", "sova")
