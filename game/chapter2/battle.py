"""Free 2D battle scene for every chapter 2 watch.

The whole fight happens in one plane: the ship moves freely in X/Y, aims and
shoots at 360 degrees, and uses the existing dash/focus controls.  There are
no meteors in this scene at all.  The scene implements the same lifecycle and
``snapshot()`` contract as :class:`game.scenes.PlayScene`, so completion flows
through the existing ``App.finish_watch`` pipeline.
"""
from __future__ import annotations

import math
import random

import pygame

from .. import arena as A
from .. import arena_art as AA
from .. import art
from .. import campaign
from .. import font
from .. import progression
from .. import settings as S
from ..entities import Bullet, Pickup, Player
from ..fx import Fx, Ring, explosion_burst
from ..scenes import Scene, bar, chamfer_panel, segmented_bar
from . import art as A2
from . import story as story2
from .anomalies import AnomalyField
from .arena_objects import (
    DefenseTarget, DestructibleCover, EscortObject, HazardousStructure,
    ModPickup, OrganicGrowth,
)
from .bosses import (
    ArmoredFortress, Ch2Boss, FortressShard, LeviathanLeader, SpaceDistorter,
)
from .enemies import MAX_ORGANIC_MINES, OrganicMine, make_ch2_enemy
from .interventions import InterventionDirector, effective_stage
from .levels import Ch2LevelConfig
from .weapons import (
    BeamState, draw_beam, draw_gravity_pulls, spawn_gravity_pull,
    update_beam, update_gravity_pulls,
)

MAX_CH2_BULLETS = 70
MAX_BOSS_HAZARDS = 28
CLEAR_HOLD = 1.35
DYING_HOLD = 1.1
# Reserve a fixed radio strip including a wrapped second line; opening radio
# never changes the movement bounds mid-fight.
CH2_HUD_BOTTOM = 54.0
CH2_COMBO_STEP = S.COMBO_STEP


class Chapter2BattleScene(Scene):
    def __init__(self, app, level: Ch2LevelConfig):
        super().__init__(app)
        self.level = level
        self.rng = random.Random(8000 + level.index)
        self.spawn_rng = random.Random(9000 + level.index)
        self.punch = 16
        self.bloom = 62
        self.fx = Fx()
        self.state = "play"
        self.state_t = 0.0
        self.play_t = 0.0
        self.paused = False
        self.finish_reason = ""
        self.clear_t = 0.0
        self.debug_no_spawn = False
        self.score = 0
        self.score_shown = 0.0
        self.shards = 0
        self.sparks = 0
        self.kills = 0
        self.combo = 0
        self.combo_t = 0.0
        self.best_combo = 1
        self._dash_was_cooling = False
        self._sparks_banked = False
        self._clear_bonus_awarded = False
        self._boss_rewards_awarded = False
        self._mod_granted = False
        self._special_spawned = False

        # --- arena / camera -------------------------------------------
        self.arena_time = 0.0
        self.arena_bg_seed = 400 + level.index * 19
        self.arena = A.ArenaState()
        self.arena.active = True
        self.arena.phase = "play"
        self.arena.grace = 0.0
        self.arena.boss_kind = level.boss or ""
        self.arena.seed = self.arena_bg_seed
        self.arena_camera = self.arena.camera
        self.camera = self.arena_camera
        # Reserve the maximum panel height for this watch once so a radio,
        # phase change, or collected modification never moves the ship.
        if level.objective in ("defense", "escort"):
            self.camera.hud_safe_top = 76.0 if level.special_mod else 65.0
        elif level.objective == "anomaly_survival":
            self.camera.hud_safe_top = 70.0 if level.special_mod else 64.0
        elif level.boss:
            self.camera.hud_safe_top = 66.0
        else:
            self.camera.hud_safe_top = 60.0 if level.special_mod else 56.0
        self.camera.hud_safe_bottom = CH2_HUD_BOTTOM
        spawn = pygame.Vector2(A.ARENA_BOUNDS.centerx, A.ARENA_BOUNDS.bottom - 130)
        self.camera.snap(center=spawn, zoom=A.ARENA_ZOOM_BASE, bounds=A.ARENA_BOUNDS)

        # --- player ---------------------------------------------------
        stats = progression.ship_stats(app.progress)
        mods = progression.player_mod_kwargs(app.progress)
        self.player = Player(
            x=spawn.x, y=spawn.y,
            weapon=progression.active_weapon(app.progress),
            fire_rate_mult=stats["fire_rate_mult"],
            bullet_speed_mult=stats["bullet_speed_mult"],
            dash_cooldown_mult=stats["dash_cd_mult"],
            shield_cap=max(1, stats["shield_cap"]),
            start_shield=stats["start_shield"],
            arena=True,
            **mods,
        )
        self.player.max_hull = max(1.0, float(level.player_hull) + float(stats["armor_bonus"]))
        self.player.hull = self.player.max_hull
        self.player.aim = pygame.Vector2(0.0, -1.0)
        self.player.last_aim = self.player.aim.copy()

        # --- runtime container lists (all local to this scene) --------
        self.bullets: list[Bullet] = []
        self.enemies: list = []
        self.mines: list[OrganicMine] = []
        self.growths: list[OrganicGrowth] = []
        self.covers: list[DestructibleCover] = []
        self.hazard_structures: list[HazardousStructure] = []
        self.boss_hazards: list = []
        self.boss = None
        self.last_boss = None
        self.boss_kind = None
        self.boss_spawned = False
        self.boss_warn = 0.0
        self.boss_cleared = False
        self.pickups: list[Pickup] = []
        self.mod_pickups: list[ModPickup] = []
        self.gravity_pulls: list = []
        self.beam_state = BeamState()
        self.anomaly_field = AnomalyField(A.ARENA_BOUNDS)
        self.anomaly_field.add_config(level.anomalies)

        # --- objective objects (never built for watch 14) -------------
        self.defense_target: DefenseTarget | None = None
        self.escort: EscortObject | None = None
        if level.objective == "defense":
            hp = float(level.target_hp) + max(0.0, level.tier - 1.0) * 20.0
            self.defense_target = DefenseTarget(
                A.ARENA_BOUNDS.centerx, A.ARENA_BOUNDS.centery - 20, hp=hp, radius=36.0,
            )
        elif level.objective == "escort":
            hp = float(level.target_hp) + max(0.0, level.tier - 1.0) * 18.0
            self.escort = EscortObject(
                (A.ARENA_BOUNDS.left + 150, A.ARENA_BOUNDS.bottom - 160),
                (A.ARENA_BOUNDS.right - 150, A.ARENA_BOUNDS.top + 160),
                hp=hp, radius=26.0, duration=level.escort_duration,
            )
        if level.allows_arena_objects:
            self._build_arena_objects(level.arena_objects)

        # --- director -------------------------------------------------
        queue = []
        for t, comp in level.waves:
            for kind, count in comp:
                for _ in range(int(count)):
                    queue.append((float(t), kind))
        queue.sort(key=lambda item: item[0])
        self._spawn_queue = queue
        self._queue_idx = 0
        self._radio_lines = list(story2.RADIO.get(level.local, ()))
        self._radio_idx = 0
        self._next_radio_t = 3.0 if self._radio_lines else 1e9
        _flags = app.progress.get("story_flags") if isinstance(app.progress, dict) else {}
        _stage = effective_stage(level.intervention, level.local, _flags)
        self.intervention = InterventionDirector(_stage, random.Random(12000 + level.index), level)

        # --- radio / audio --------------------------------------------
        self.radio_line: tuple[str, str] | None = None
        self.radio_t = 0.0
        self.radio_queue: list[tuple[str, str]] = []
        self._music_key: str | None = None
        self._last_ambience: str | None = None
        self._cursor_hidden = False

        # --- drawing buffers ------------------------------------------
        self.view = pygame.Surface((S.WIDTH, S.HEIGHT), 0, 32)
        self.world_layer = pygame.Surface((A.ARENA_W, A.ARENA_H), pygame.SRCALPHA)
        self._scaled = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
        self.top_shade = pygame.Surface((S.WIDTH, 44), pygame.SRCALPHA)
        for y in range(44):
            self.top_shade.fill((0, 0, 0, int(120 * (1 - y / 44))), (0, y, S.WIDTH, 1))
        self.bottom_shade = pygame.Surface((S.WIDTH, 26), pygame.SRCALPHA)
        for y in range(26):
            self.bottom_shade.fill((0, 0, 0, int(110 * (y / 26))), (0, y, S.WIDTH, 1))

    # ------------------------------------------------------------------
    # Setup helpers
    # ------------------------------------------------------------------
    def _build_arena_objects(self, entries) -> None:
        b = A.ARENA_BOUNDS
        for entry in entries or ():
            kind = entry.get("kind")
            x, y = entry.get("at", (b.centerx, b.centery))
            x = max(b.left + 40, min(b.right - 40, float(x)))
            y = max(b.top + 40, min(b.bottom - 40, float(y)))
            if kind == "growth":
                self.growths.append(OrganicGrowth(
                    x, y, hp=float(entry.get("hp", 36.0)),
                    radius=float(entry.get("radius", 22.0)),
                    hostile=True, spawns_mines=bool(entry.get("spawns_mines", False)),
                ))
            elif kind == "cover":
                self.covers.append(DestructibleCover(
                    x, y, w=float(entry.get("w", 70.0)),
                    h=float(entry.get("h", 52.0)), hp=float(entry.get("hp", 55.0)),
                ))
            elif kind == "hazard_structure":
                self.hazard_structures.append(HazardousStructure(
                    x, y, radius=float(entry.get("radius", 42.0)),
                    hp=float(entry.get("hp", 55.0)),
                    pulse_interval=float(entry.get("pulse_interval", 2.2)),
                ))

    # ------------------------------------------------------------------
    # Context API used by enemies / bosses / shared helpers
    # ------------------------------------------------------------------
    @property
    def difficulty(self) -> float:
        return float(self.level.tier)

    @property
    def arena_bounds(self) -> pygame.Rect:
        return A.ARENA_BOUNDS

    @property
    def arena_active(self) -> bool:
        return True

    def sfx(self, name: str, volume: float = 0.55) -> None:
        if name == "shoot":
            weapon = getattr(self.player, "weapon", "impulse")
            name = {
                "impulse": "shoot_impulse", "fan": "shoot_fan",
                "lancet": "shoot_lancet", "plasma": "shoot_plasma",
                "beam": "shoot_beam",
            }.get(weapon, "shoot_impulse")
        try:
            self.app.audio.play(name, volume)
        except Exception:
            pass

    def _radio_started(self, text: str, who: str) -> None:
        cue = getattr(self.app.audio, "radio_cue", None)
        if callable(cue):
            cue(text, who, hold=self.radio_t)

    def radio(self, text: str, who: str = "sova", duration: float | None = None) -> None:
        if self.radio_line is not None:
            if self.radio_line == (text, who):
                return
            if len(self.radio_queue) < 4 and (text, who) not in self.radio_queue:
                self.radio_queue.append((text, who))
            return
        self.radio_line = (text, who)
        self.radio_t = duration or max(2.2, len(text) * 0.055)
        self._radio_started(text, who)

    def enemy_bullet(self, x, y, vx, vy, damage=8) -> None:
        hostile = sum(1 for b in self.bullets if not b.friendly)
        if hostile >= MAX_CH2_BULLETS:
            return
        self.bullets.append(Bullet(x, y, vx, vy, friendly=False, damage=damage, radius=2))

    def spawn_mine(self, x, y, owner=None) -> OrganicMine | None:
        live = sum(1 for m in self.mines if m.alive)
        if live >= MAX_ORGANIC_MINES:
            return None
        mine = OrganicMine(x, y, ttl=6.2 + min(1.5, self.level.tier * 0.2))
        self.mines.append(mine)
        self.fx.rings.append(Ring(x, y, 16, 0.3, S.AMBER, 1))
        return mine

    def spawn_boss_add(self, kind: str, x: float, y: float):
        if kind != "kin":
            kind = "kin"
        live_total = sum(1 for e in self.enemies if getattr(e, "alive", True))
        if live_total >= max(1, int(self.level.max_enemies)):
            return None
        enemy = make_ch2_enemy(kind, x, y, self.level.tier, self.rng)
        self.enemies.append(enemy)
        self.fx.rings.append(Ring(x, y, 22, 0.35, S.MAGENTA, 1))
        return enemy

    def live_boss_adds(self) -> int:
        return sum(1 for e in self.enemies if getattr(e, "alive", True) and getattr(e, "kind", "") == "kin")

    def add_boss_hazard(self, hazard) -> None:
        if len(self.boss_hazards) < MAX_BOSS_HAZARDS:
            self.boss_hazards.append(hazard)

    def objective_target(self):
        if self.escort is not None and self.escort.alive and not self.escort.arrived:
            return self.escort
        if self.defense_target is not None and self.defense_target.alive:
            return self.defense_target
        return None

    def player_took_hit(self, amount) -> None:
        self._player_took_hit(amount)

    def _player_took_hit(self, amount) -> None:
        player = self.player
        if not player.alive or self.state != "play":
            return
        if player.hit(amount):
            self.combo = 0
            self.combo_t = 0.0
            self.fx.shake.add(0.42)
            self.sfx("hurt", 0.55)
            fx = self.fx
            fx.flash = max(fx.flash, 0.20)
            fx.flash_color = S.RED
        elif getattr(player, "last_hit_kind", "") == "shield":
            self.sfx("hit_shield", 0.5)

    def handle_boss_phase(self, kind: str, phase: int, boss) -> None:
        self.bullets = [b for b in self.bullets if b.friendly]
        self.sfx("boss_phase", 0.55)
        self.fx.flash = max(self.fx.flash, 0.4)
        self.fx.shake.add(0.45)
        self.fx.rings.append(Ring(boss.pos.x, boss.pos.y, 100, 0.6, S.MAGENTA, 2))
        line = story2.phase_line(kind, phase)
        if line:
            self.radio(line, "sova", 3.0)

    # ------------------------------------------------------------------
    # Scoring / kills
    # ------------------------------------------------------------------
    @property
    def multiplier(self) -> int:
        if self.combo_t <= 0:
            return 1
        return min(S.COMBO_MAX, 1 + self.combo // CH2_COMBO_STEP)

    def add_kill(self, base_score: int, x: float, y: float, color=S.AMBER) -> None:
        self.kills += 1
        self.combo += 1
        self.combo_t = S.COMBO_WINDOW
        self.best_combo = max(self.best_combo, self.multiplier)
        self.score += int(base_score) * self.multiplier
        if self.multiplier > 1 or base_score >= 60:
            self.fx.floater(x, y - 6, f"+{int(base_score) * self.multiplier}", color, 0.7, 1)

    def add_sparks(self, amount: int, x=None, y=None, show: bool = False) -> None:
        amount = max(0, int(amount or 0))
        if amount <= 0:
            return
        self.sparks += amount
        if show and x is not None and y is not None:
            self.fx.floater(x, y - 8, f"+{amount} ИСКР", S.CYAN, 0.8, 1)

    def _maybe_grant_special_mod(self, x: float, y: float) -> None:
        if self._mod_granted:
            return
        mod_id = self.level.special_mod
        if not mod_id:
            return
        if mod_id in progression.alien_mods_owned(self.app.progress):
            self._mod_granted = True
            return
        if progression.grant_alien_mod(self.app.progress, mod_id):
            self._mod_granted = True
            self.mod_pickups.append(ModPickup(x, y, mod_id, ttl=24.0))
            spec = progression.ALIEN_MODS[mod_id]
            self.fx.floater(self.player.pos.x, self.player.pos.y - 18,
                            f"НАЙДЕНО: {spec.name}", S.CYAN, 1.6, 1, -12)
            self.radio(f"ОСОБАЯ МОДИФИКАЦИЯ: {spec.name}. ОНА УЖЕ В ТВОЁМ КАРКАСЕ.", "sova", 3.2)
            try:
                self.app._save()
            except Exception:
                pass

    def kill_enemy(self, e) -> None:
        # Enemy._die marks ``alive`` false before invoking the callback, so
        # only the one-shot marker guards the reward path.
        if getattr(e, "_ch2_dead", False):
            return
        e._ch2_dead = True
        e.alive = False
        pos = pygame.Vector2(e.pos)
        self.fx.explosion(pos.x, pos.y, S.MAGENTA, 1.0, 0.3)
        self.fx.smoke(pos.x, pos.y, 2, S.STEEL_DARK, 16, 0.7)
        self.fx.debris(pos.x, pos.y, S.MAGENTA, 6, 95)
        self.fx.splat(pos.x, pos.y, S.MAGENTA, count=5, speed=62.0, life=0.6)
        self.sfx("explode", 0.46)
        self.add_kill(int(getattr(e, "score", 20)), pos.x, pos.y, S.MAGENTA)
        self.add_sparks(int(getattr(e, "sparks", 2)))
        if getattr(e, "special", False) and getattr(e, "drop_mod", None):
            if progression.grant_alien_mod(self.app.progress, e.drop_mod):
                self.mod_pickups.append(ModPickup(pos.x, pos.y, e.drop_mod))
                try:
                    self.app._save()
                except Exception:
                    pass
        # Small chance of a familiar combat pickup keeps pacing lively.
        roll = self.rng.random()
        if roll < 0.06:
            self.drop_pickup(pos.x, pos.y, "repair")
        elif roll < 0.10:
            self.drop_pickup(pos.x, pos.y, "shield")

    def kill_growth(self, g) -> None:
        if getattr(g, "_ch2_dead", False):
            return
        g._ch2_dead = True
        self.add_kill(45, g.pos.x, g.pos.y, S.AMBER)
        self.add_sparks(4)
        self.sfx("explode", 0.4)

    def drop_pickup(self, x: float, y: float, kind: str) -> None:
        self.pickups.append(Pickup(x, y, kind))

    def drop_shard(self, x: float, y: float) -> None:
        self.pickups.append(Pickup(x, y, "shard"))

    def _award_clear_bonus(self) -> None:
        if self._clear_bonus_awarded:
            return
        self._clear_bonus_awarded = True
        self.add_sparks(12 + 2 * self.level.local)

    def _enter_cleared(self) -> None:
        if self.state in ("cleared", "done"):
            return
        self.state = "cleared"
        self.clear_t = 0.0
        self.state_t = 0.0
        self._award_clear_bonus()
        self.sfx("watch_clear", 0.55)
        self.bullets = [b for b in self.bullets if b.friendly]
        for mine in self.mines:
            mine.alive = False
        for hazard in self.boss_hazards:
            hazard.alive = False
        # Special drop is guaranteed on the watch that carries it.
        if self.level.special_mod and not self._mod_granted:
            self._maybe_grant_special_mod(self.player.pos.x, self.player.pos.y - 24)

    def boss_defeated(self, b) -> None:
        if self._boss_rewards_awarded:
            return
        self._boss_rewards_awarded = True
        self.boss_cleared = True
        self.last_boss = b
        self.score += int(getattr(b, "score", 1000)) + int(getattr(b, "bonus", 300))
        self.shards += int(getattr(b, "shards", 3))
        self.add_sparks(int(getattr(b, "sparks", 40)), b.pos.x, b.pos.y, show=True)
        self.fx.explosion(b.pos.x, b.pos.y, S.MAGENTA, 2.2, 0.8)
        self.fx.explosion(b.pos.x - 30, b.pos.y + 12, S.AMBER, 1.2, 0.3)
        self.fx.debris(b.pos.x, b.pos.y, S.MAGENTA, 20, 160)
        self.fx.rings.append(Ring(b.pos.x, b.pos.y, 130, 0.85, S.MAGENTA, 3))
        self.fx.rings.append(Ring(b.pos.x, b.pos.y, 84, 0.6, S.WHITE, 2))
        self.fx.flash = 0.75
        self.sfx("explode_big", 0.6)
        self.sfx("reward", 0.45)
        self.bullets = [bl for bl in self.bullets if bl.friendly]
        self.enemies.clear()
        self.mines.clear()
        self.boss_hazards.clear()
        self.boss_warn = 0.0
        # Keep the defeated boss for the retreat/victory beat only; it stops
        # attacking and is no longer part of collision targets.
        b.alive = bool(getattr(b, "is_leviathan", False))
        self.boss = None
        self._maybe_grant_special_mod(b.pos.x, b.pos.y)
        self._enter_cleared()

    # ------------------------------------------------------------------
    # Spawning
    # ------------------------------------------------------------------
    def spawn_enemy(self, kind: str, x: float | None = None, y: float | None = None, **kwargs):
        b = A.ARENA_BOUNDS
        if x is None:
            x = self.spawn_rng.uniform(b.left + 60, b.right - 60)
        if y is None:
            y = self.spawn_rng.uniform(b.top + 60, b.bottom - 60)
        enemy = make_ch2_enemy(kind, x, y, self.level.tier, self.rng, **kwargs)
        self.enemies.append(enemy)
        self.fx.rings.append(Ring(x, y, 20, 0.32, S.MAGENTA, 1))
        return enemy

    def _spawn_from_edge(self, kind: str):
        b = A.ARENA_BOUNDS
        side = self.spawn_rng.randrange(4)
        if side == 0:
            x, y = b.left + 60, self.spawn_rng.uniform(b.top + 80, b.bottom - 80)
        elif side == 1:
            x, y = b.right - 60, self.spawn_rng.uniform(b.top + 80, b.bottom - 80)
        elif side == 2:
            x, y = self.spawn_rng.uniform(b.left + 80, b.right - 80), b.top + 60
        else:
            x, y = self.spawn_rng.uniform(b.left + 80, b.right - 80), b.bottom - 60
        kwargs = {}
        # The first heavy in a watch that carries an alien mod is flagged as
        # the special carrier; killing it drops the modification pickup.
        if (kind == "heavy" and self.level.special_mod and not self._special_spawned
                and self.level.special_mod not in progression.alien_mods_owned(self.app.progress)):
            self._special_spawned = True
            kwargs = {"special": True, "drop_mod": self.level.special_mod}
        return self.spawn_enemy(kind, x, y, **kwargs)

    def spawn_boss(self, kind: str | None = None):
        kind = kind or self.level.boss
        if kind is None:
            return None
        if kind == "fortress":
            boss = ArmoredFortress(self.level.tier, self.rng)
        elif kind == "distorter":
            boss = SpaceDistorter(self.level.tier, self.rng)
        elif kind == "leviathan_first":
            boss = LeviathanLeader(mode="first", tier=self.level.tier, rng=self.rng)
            boss.activate_combat()
        elif kind == "leviathan_final":
            boss = LeviathanLeader(mode="final", tier=self.level.tier, rng=self.rng)
            boss.activate_combat()
        else:
            boss = ArmoredFortress(self.level.tier, self.rng)
            kind = "fortress"
        self.boss = boss
        self.last_boss = boss
        self.boss_kind = kind
        self.boss_spawned = True
        self.boss_warn = 1.8
        self._spawn_queue = self._spawn_queue[: self._queue_idx]  # stop normal waves
        if hasattr(boss, "bind_field"):
            boss.bind_field(self)
        self.bullets = [b for b in self.bullets if b.friendly]
        # Entering a boss fight clears the ordinary pre-boss wave; the boss
        # and its own escort (kin) are the only threats in the arena.
        self.enemies.clear()
        self.sfx("alarm_boss", 0.6)
        self.fx.flash = max(self.fx.flash, 0.5)
        self.fx.flash_color = S.MAGENTA
        self.fx.rings.append(Ring(boss.pos.x, boss.pos.y, 100, 0.65, S.MAGENTA, 2))
        # A short radio warning taken from the boss intro.
        intro = story2.boss_intro_lines(kind)
        if intro:
            self.radio(intro[-1].text, "sova", 3.2)
        self._sync_music()
        return boss

    def debug_spawn_boss(self, kind: str | None = None):
        """Test helper: spawn a boss immediately without waiting for timer."""
        return self.spawn_boss(kind)

    # ------------------------------------------------------------------
    # Input / aim / audio
    # ------------------------------------------------------------------
    def wants_cursor_hidden(self) -> bool:
        return self.state == "play" and not self.paused

    def _sync_cursor(self) -> None:
        self.app.set_cursor_visible(not self.wants_cursor_hidden())

    def cursor_screen(self):
        if self.state != "play" or self.paused:
            return None
        # CI / headless runs have a dummy cursor parked at (0, 0); treat it as
        # unavailable so keyboard/fallback auto-aim stays predictable.
        if getattr(self.app, "headless", False):
            return None
        pos = self.app.mouse_canvas(clamp=True)
        if pos is None:
            return None
        return pygame.Vector2(pos[0], pos[1])

    def aim_vector(self) -> pygame.Vector2:
        target = None
        cpos = self.cursor_screen()
        if cpos is not None:
            target = self.camera.screen_to_world(cpos)
        if target is not None:
            delta = target - self.player.pos
            if delta.length() >= 7.0:
                return delta.normalize()
        # Keyboard/headless fallback: nearest live target, else last aim.
        best = None
        best_d = float("inf")
        candidates = []
        for e in self.enemies:
            if getattr(e, "alive", True):
                candidates.append(e)
        if self.boss is not None and getattr(self.boss, "alive", True):
            candidates.append(self.boss)
            if hasattr(self.boss, "hittable_parts"):
                try:
                    candidates.extend(p for p in self.boss.hittable_parts() if getattr(p, "alive", True))
                except Exception:
                    pass
        candidates.extend(g for g in self.growths if g.alive)
        candidates.extend(h for h in self.hazard_structures if h.alive)
        obj = self.objective_target()
        for cand in candidates:
            pos = getattr(cand, "pos", None)
            if pos is None:
                continue
            d = (pygame.Vector2(pos) - self.player.pos).length_squared()
            if d < best_d and d > 1e-6:
                best_d = d
                best = cand
        if best is not None:
            delta = pygame.Vector2(best.pos) - self.player.pos
            if delta.length_squared() > 1e-6:
                return delta.normalize()
        if obj is not None:
            delta = obj.pos - self.player.pos
            if delta.length_squared() > 1e-6:
                return delta.normalize()
        last = getattr(self.player, "last_aim", None)
        if last is not None and last.length_squared() > 1e-6:
            return last.normalize()
        return pygame.Vector2(0.0, -1.0)

    def _mouse_fire(self) -> bool:
        if self.state != "play" or self.paused:
            return False
        try:
            return bool(pygame.mouse.get_pressed()[0])
        except (pygame.error, AttributeError, TypeError):
            return False

    def build_keys(self) -> dict:
        held = self.app.held
        return {
            "left": bool(held & {pygame.K_LEFT, pygame.K_a}),
            "right": bool(held & {pygame.K_RIGHT, pygame.K_d}),
            "up": bool(held & {pygame.K_UP, pygame.K_w}),
            "down": bool(held & {pygame.K_DOWN, pygame.K_s}),
            "fire": bool(held & {pygame.K_SPACE, pygame.K_z}) or self._mouse_fire(),
            "focus": bool(held & {pygame.K_LCTRL, pygame.K_RCTRL, pygame.K_x}),
            "dash": bool(held & {pygame.K_LSHIFT, pygame.K_RSHIFT}),
        }

    def _switch_weapon(self, weapon_id: str) -> bool:
        owned = progression.owned_weapons(self.app.progress)
        spec = progression.WEAPONS.get(weapon_id)
        if spec is None or weapon_id not in owned or self.player.weapon == weapon_id:
            return False
        self.player.weapon = weapon_id
        self.player.fire_t = max(self.player.fire_t, 0.10)
        if weapon_id != "beam":
            self.beam_state.active = False
        self.sfx("ui")
        return True

    def handle_event(self, event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        hotkeys = (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5,
                   pygame.K_KP1, pygame.K_KP2, pygame.K_KP3, pygame.K_KP4, pygame.K_KP5)
        if (self.state == "play" and not self.paused and self.player.alive
                and event.key in hotkeys):
            slot = hotkeys.index(event.key) % 5
            if slot < len(progression.WEAPON_ORDER):
                self._switch_weapon(progression.WEAPON_ORDER[slot])
            self._sync_cursor()
            return
        if event.key in (pygame.K_ESCAPE, pygame.K_p):
            if self.state == "play":
                self.paused = not self.paused
                set_paused = getattr(self.app.audio, "set_paused", None)
                if callable(set_paused):
                    set_paused(self.paused)
                self.sfx("pause_in" if self.paused else "pause_out", 0.5)
                self._sync_cursor()
            return
        if self.paused and event.key == pygame.K_q:
            self.app.quit_to_menu()
            return
        self._sync_cursor()

    def _watch_density(self) -> str:
        frac = self.play_t / max(1.0, self.level.duration)
        if frac < 0.3:
            return "watch_calm"
        if frac > 0.75:
            return "watch_late"
        return "watch_rhythm"

    def _desired_music(self) -> str | None:
        if self.state in ("dying", "cleared", "done"):
            return None
        if self.boss is not None or (self.last_boss is not None and self.state == "play" and self.boss_spawned):
            kind = self.boss_kind or ""
            if kind == "distorter":
                return "boss_harvester"
            if kind == "fortress":
                return "boss_herder"
            if kind == "leviathan_final":
                phase = getattr(self.boss, "phase", 1) if self.boss is not None else 1
                return "boss_shepherd_rage" if phase >= 3 else "boss_shepherd"
            return "boss_shepherd"
        return self._watch_density()

    def _sync_music(self) -> None:
        desired = self._desired_music()
        if not desired:
            return
        if self._music_key != desired:
            self._music_key = desired
            try:
                self.app.audio.music(desired)
            except Exception:
                pass

    def _sync_ambience(self) -> None:
        want = "arena"
        if self._last_ambience != want:
            self._last_ambience = want
            try:
                self.app.audio.ambience(want)
            except Exception:
                pass

    def on_enter(self) -> None:
        self._last_ambience = None
        self._music_key = None
        self._sync_ambience()
        self._sync_music()
        self._sync_cursor()

    def on_exit(self) -> None:
        self.app.set_cursor_visible(True)
        clear = getattr(self.app.audio, "clear_radio", None)
        if callable(clear):
            clear()
        stop = getattr(self.app.audio, "stop_voice", None)
        if callable(stop):
            stop()

    # ------------------------------------------------------------------
    # Update
    # ------------------------------------------------------------------
    def update(self, dt: float) -> None:
        super().update(dt)
        self._sync_cursor()
        self.stars_time = getattr(self, "stars_time", 0.0) + dt
        if self.paused:
            self.beam_state.active = False
            return
        if self.state != "play":
            self.beam_state.active = False
        self.state_t += dt
        self.arena_time += dt
        self.fx.update(dt)
        self.boss_warn = max(0.0, self.boss_warn - dt)
        self.score_shown += (self.score - self.score_shown) * min(1.0, dt * 9.0)
        if abs(self.score - self.score_shown) < 0.6:
            self.score_shown = float(self.score)
        self._sync_ambience()
        self._sync_music()

        if self.state == "dying":
            self.player.invuln = 99
            if self.state_t >= DYING_HOLD:
                self.state = "done"
                self.app.game_over(self.finish_reason or "hull", self.snapshot())
            return
        if self.state == "cleared":
            self.clear_t += dt
            self._update_cleared(dt)
            if self.clear_t >= CLEAR_HOLD:
                self.state = "done"
                self.app.finish_watch(self)
            return
        if self.state == "done":
            return
        if self.state == "play":
            self._update_play(dt)

    def _update_cleared(self, dt: float) -> None:
        # The wounded leader retreats in simulation time, never in draw().
        if self.last_boss is not None and getattr(self.last_boss, "retreated", False):
            self.last_boss.update(dt, self)
        # Let the player/pickups/fx finish their victory beats.
        for pickup in self.pickups:
            pickup.update(dt, self)
        self.pickups = [p for p in self.pickups if p.alive]
        for mp in self.mod_pickups:
            mp.update(dt, self)
        self.mod_pickups = [m for m in self.mod_pickups if m.alive]
        self.anomaly_field.update(dt)
        update_gravity_pulls(self, dt, A.ARENA_BOUNDS)
        self.gravity_pulls[:] = [p for p in self.gravity_pulls if p.t < p.duration]
        self._update_radio(dt)

    def _update_play(self, dt: float) -> None:
        self.play_t += dt
        keys = self.build_keys()
        self.player.update(dt, keys, self, self.aim_vector())
        cooling = self.player.dash_cd > 0.0
        if self._dash_was_cooling and not cooling and self.player.alive:
            self.sfx("dash_ready", 0.34)
        self._dash_was_cooling = cooling
        self.anomaly_field.player_pull(self.player, dt)
        self.anomaly_field.update(dt)
        update_beam(self, dt, keys)
        update_gravity_pulls(self, dt, A.ARENA_BOUNDS)
        self.gravity_pulls[:] = [p for p in self.gravity_pulls if p.t < p.duration]

        self._update_camera(dt)

        if not self.player.alive:
            self.finish_reason = "hull"
            self.state = "dying"
            self.state_t = 0.0
            self.fx.explosion(self.player.pos.x, self.player.pos.y, S.CYAN, 2.0, 0.8)
            self.sfx("explode_big", 0.6)
            return

        # Objective objects and local hazards.
        if self.defense_target is not None:
            self.defense_target.update(dt, self)
        if self.escort is not None:
            self.escort.update(dt, self)
        for growth in self.growths:
            growth.update(dt, self)
        self.growths[:] = [g for g in self.growths if g.alive]
        for cover in self.covers:
            cover.update(dt, self)
        self.covers[:] = [c for c in self.covers if c.alive]
        for hs in self.hazard_structures:
            hs.update(dt, self)
        self.hazard_structures[:] = [h for h in self.hazard_structures if h.alive]

        self._update_spawns(dt)
        self.intervention.update(dt, self)

        for enemy in list(self.enemies):
            if getattr(enemy, "alive", True):
                enemy.update(dt, self)
        self.enemies = [e for e in self.enemies if getattr(e, "alive", True)]

        if self.boss is not None:
            boss = self.boss
            boss.update(dt, self)

        for mine in self.mines:
            if mine.alive:
                mine.update(dt, self)
        self.mines = [m for m in self.mines if m.alive]
        for hazard in self.boss_hazards:
            if hazard.alive:
                hazard.update(dt, self)
        self.boss_hazards = [h for h in self.boss_hazards if h.alive]

        self._update_bullets(dt)
        for pickup in self.pickups:
            pickup.update(dt, self)
        self.pickups = [p for p in self.pickups if p.alive]
        for mp in self.mod_pickups:
            mp.update(dt, self)
        self.mod_pickups = [m for m in self.mod_pickups if m.alive]

        self._collide()
        self._cleanup()
        self._update_radio(dt)

        self._update_combo(dt)

        if self.state != "play":
            return
        self._check_objective()

    def _waiting_for_wave(self) -> bool:
        """True only in safe, scheduled gaps between enemy waves."""
        if self.level.boss or self._queue_idx >= len(self._spawn_queue):
            return False
        if self._spawn_queue[self._queue_idx][0] <= self.play_t:
            return False
        if self.boss is not None or any(getattr(e, "alive", True) for e in self.enemies):
            return False
        # A dangerous gap is still a combat situation: the player's combo
        # clock and hit-reset rules remain active while dodging projectiles.
        return not (any(b.alive and not b.friendly for b in self.bullets)
                    or any(m.alive for m in self.mines)
                    or any(getattr(h, "alive", True) for h in self.boss_hazards)
                    or self.intervention.attacks)

    def _update_combo(self, dt: float) -> None:
        if self.combo_t <= 0 or self._waiting_for_wave():
            return
        self.combo_t = max(0.0, self.combo_t - dt)
        if self.combo_t <= 0:
            self.combo = 0

    @property
    def survival_remaining(self) -> float:
        return max(0.0, self.level.duration - self.play_t)

    @property
    def targets_remaining(self) -> int:
        return (len(self._spawn_queue) - self._queue_idx
                + sum(bool(getattr(e, "alive", True)) for e in self.enemies))

    def _keep_ship_hud_safe(self) -> None:
        # Anomalies and camera zoom may move the ship after Player.update's
        # movement clamp. Apply the same world-space safety constraints again
        # after camera motion. Then correct only unsafe camera lag.
        cam = self.camera
        bounds = cam.player_bounds()
        p = self.player.pos
        p.x = max(bounds.left, min(bounds.right, p.x))
        p.y = max(bounds.top, min(bounds.bottom, p.y))
        cam.center = cam._keep_player_in_view(cam.center, p, cam.zoom)
        cam._clamp_center()

    def _update_camera(self, dt: float) -> None:
        """Frame the player and the active boss inside the HUD-safe area.

        Ordinary watches use the shared player-following arena camera.  During
        a boss duel the camera smoothly zooms and centres so both combatants
        (including the boss body radius) stay clear of the top/bottom HUD;
        if the two are too far apart it falls back to keeping the ship safe
        and lets the off-screen pointer guide the player.
        """
        cam = self.camera
        boss = self.boss
        if boss is None or not getattr(boss, "alive", True):
            boss_pos = self.last_boss.pos if self.last_boss is not None else pygame.Vector2(A.ARENA_BOUNDS.center)
            cam.update(dt, self.player.pos, self.player.vel, boss_pos,
                       bounds=A.ARENA_BOUNDS, mode="fight")
            self._keep_ship_hud_safe()
            return
        p = self.player.pos
        b = boss.pos
        p_r = A.PLAYER_SHIP_HALF
        b_r = max(p_r, float(getattr(boss, "radius", 30.0)))
        play_w = S.WIDTH - 2.0 * (cam.hud_safe_side + 4.0)
        play_h = S.HEIGHT - (cam.hud_safe_top + cam.hud_safe_bottom + 10.0)
        sep_x = abs(b.x - p.x) + p_r + b_r
        sep_y = abs(b.y - p.y) + p_r + b_r
        target_zoom = min(S.ARENA_ZOOM_BASE, play_w / max(1.0, sep_x),
                          play_h / max(1.0, sep_y))
        target_zoom = max(0.42, target_zoom)
        a_zoom = 1.0 - math.exp(-S.ARENA_ZOOM_K * dt)
        dz = (target_zoom - cam.zoom) * a_zoom
        limit = 0.55 * dt
        dz = max(-limit, min(limit, dz))
        next_zoom = max(0.42, min(S.ARENA_ZOOM_MAX, cam.zoom + dz))
        # Hold zoom-out at a wall, rather than nudging the ship away from it
        # merely because the camera changed. Anomaly pulls are clamped below.
        if next_zoom < cam.zoom and not cam.player_bounds(next_zoom).inflate(2, 2).collidepoint(p):
            next_zoom = cam.zoom
        cam.zoom = next_zoom

        z = cam.zoom
        side_room = S.WIDTH / (2.0 * z) - cam.hud_safe_side / z
        top_room = S.HEIGHT / (2.0 * z) - cam.hud_safe_top / z
        bot_room = S.HEIGHT / (2.0 * z) - cam.hud_safe_bottom / z

        def interval(e_pos, e_r, low_room, high_room):
            # centre range that keeps this entity's radius inside both edges
            lo = e_pos - low_room + e_r
            hi = e_pos + high_room - e_r
            return lo, hi

        px_lo, px_hi = interval(p.x, p_r, side_room, side_room)
        bx_lo, bx_hi = interval(b.x, b_r, side_room, side_room)
        x_lo, x_hi = max(px_lo, bx_lo), min(px_hi, bx_hi)
        py_lo, py_hi = interval(p.y, p_r, bot_room, top_room)
        by_lo, by_hi = interval(b.y, b_r, bot_room, top_room)
        y_lo, y_hi = max(py_lo, by_lo), min(py_hi, by_hi)
        if x_lo <= x_hi:
            target_x = (p.x + b.x) * 0.5 + self.player.vel.x * 0.08
            target_x = max(x_lo, min(x_hi, target_x))
        else:
            target_x = max(px_lo, min(px_hi, p.x))
        if y_lo <= y_hi:
            target_y = (p.y + b.y) * 0.5 + self.player.vel.y * 0.06
            target_y = max(y_lo, min(y_hi, target_y))
        else:
            target_y = max(py_lo, min(py_hi, p.y))
        target = cam._clamp_point(pygame.Vector2(target_x, target_y), z, A.ARENA_BOUNDS)
        a_center = 1.0 - math.exp(-S.ARENA_CENTER_K * dt)
        cam.center += (target - cam.center) * a_center
        cam._clamp_center()
        self._keep_ship_hud_safe()

    def _update_spawns(self, dt: float) -> None:
        if self.debug_no_spawn:
            return
        if self.level.objective == "anomaly_survival" and self.survival_remaining <= 0.0:
            return
        # Boss watch: spawn the boss at its configured time.
        if self.level.boss:
            if not self.boss_spawned and self.play_t >= self.level.boss_at:
                self.spawn_boss(self.level.boss)
                return
            if self.boss_spawned:
                return
        live = sum(1 for e in self.enemies if getattr(e, "alive", True))
        cap = max(1, int(self.level.max_enemies))
        # Spawn queued wave entries in time order while respecting the cap.
        while self._queue_idx < len(self._spawn_queue) and live < cap:
            t, kind = self._spawn_queue[self._queue_idx]
            if self.play_t < t:
                break
            self._queue_idx += 1
            self._spawn_from_edge(kind)
            live += 1

    def _update_bullets(self, dt: float) -> None:
        for b in list(self.bullets):
            if not b.alive:
                continue
            self.anomaly_field.step_bullet(b, dt, A.ARENA_BOUNDS)
            if not b.alive and b.kind == "plasma" and b.expired:
                self._explode_plasma(b.pos.x, b.pos.y, b.splash_radius, b.damage)
        self.bullets = [b for b in self.bullets if b.alive]

    def _explode_plasma(self, x: float, y: float, radius: float | None = None,
                        damage: int | None = None) -> None:
        radius = float(64.8 if radius is None else radius)
        damage = float(2 if damage is None else damage)
        center = pygame.Vector2(x, y)
        r2 = radius * radius
        enemies = [e for e in self.enemies if getattr(e, "alive", True)]
        growths = [g for g in self.growths if getattr(g, "alive", True)]
        hit_enemies = [e for e in enemies if (e.pos - center).length_squared() <= (radius + e.radius) ** 2]
        hit_growths = [g for g in growths if (g.pos - center).length_squared() <= (radius + g.radius) ** 2]
        boss = self.boss
        hit_boss = (
            boss is not None and getattr(boss, "alive", True)
            and getattr(boss, "targetable", True)
            and (boss.pos - center).length_squared() <= (radius + boss.radius) ** 2
        )
        for e in hit_enemies:
            if getattr(e, "alive", True):
                e.damage(damage, self, hit_pos=center, damage_type="plasma")
        for g in hit_growths:
            if getattr(g, "alive", True):
                g.damage(damage, self, hit_pos=center, damage_type="plasma")
        if hit_boss and self.boss is boss and getattr(boss, "alive", True):
            boss.damage(damage, self, hit_pos=center, damage_type="plasma")
        # Gravity plasma modification: pulls nearby enemies to the burst.
        if getattr(self.player, "gravity_plasma", False) or progression.gravity_plasma_enabled(self.app.progress):
            spawn_gravity_pull(self, x, y, radius=max(radius * 1.35, progression.GRAVITY_PLASMA["radius"]))
        self.fx.rings.append(Ring(x, y, max(8, int(round(radius))), 0.34, S.CYAN, 2))
        self.fx.rings.append(Ring(x, y, max(5, int(round(radius * 0.55))), 0.22, S.WHITE, 1))
        self.fx.spark(x, y, S.WHITE, 6, 150, 0.22, 1)
        self.fx.spark(x, y, S.CYAN, 10, 110, 0.36, 2)
        self.fx.electric_arc(x - 22, y - 12, x + 20, y + 12, S.CYAN, life=0.12, width=2)
        self.fx.electric_arc(x + 18, y - 16, x - 16, y + 16, S.WHITE, life=0.10, width=1)
        self.fx.flash = max(self.fx.flash, 0.07)
        self.sfx("plasma_explode", 0.5)

    def _collide(self) -> None:
        # Friendly projectiles against biomech targets, arena objects and boss.
        for b in list(self.bullets):
            if not b.friendly or not b.alive:
                continue
            targets = []
            for e in self.enemies:
                if getattr(e, "alive", True):
                    targets.append(("enemy", e))
            for g in self.growths:
                if getattr(g, "alive", True):
                    targets.append(("growth", g))
            for h in self.hazard_structures:
                if getattr(h, "alive", True):
                    targets.append(("hazard", h))
            boss = self.boss
            if boss is not None and getattr(boss, "alive", True):
                if hasattr(boss, "hittable_parts"):
                    try:
                        for part in boss.hittable_parts():
                            if getattr(part, "alive", True):
                                targets.append(("part", part))
                    except Exception:
                        pass
                if getattr(boss, "targetable", True):
                    targets.append(("boss", boss))
            if b.kind == "plasma":
                hit = False
                for _kind, target in targets:
                    if (pygame.Vector2(target.pos) - b.pos).length_squared() <= (target.radius + b.radius) ** 2:
                        b.alive = False
                        hit = True
                        self._explode_plasma(b.pos.x, b.pos.y, b.splash_radius, b.damage)
                        break
                if hit:
                    continue
                # Plasma can also be intercepted by covers it hits? No: the
                # player's own shots pass; only hostile fire is stopped.
                continue
            for kind, target in targets:
                if not b.alive:
                    break
                if id(target) in b.hit_ids or not getattr(target, "alive", True):
                    continue
                if kind == "boss" and self.boss is not target:
                    continue
                if (pygame.Vector2(target.pos) - b.pos).length_squared() > (target.radius + b.radius) ** 2:
                    continue
                b.hit_ids.add(id(target))
                hit_pos = b.pos.copy()
                if kind == "boss":
                    target.damage(b.damage, self, hit_pos=hit_pos)
                    self.fx.impact(hit_pos.x, hit_pos.y, S.MAGENTA, 0.75, 0.08)
                elif kind == "part":
                    target.damage(b.damage, self, hit_pos=hit_pos)
                    self.fx.impact(hit_pos.x, hit_pos.y, S.AMBER, 0.65, 0.06)
                elif kind == "enemy":
                    target.damage(b.damage, self, hit_pos=hit_pos)
                    self.fx.impact(hit_pos.x, hit_pos.y, S.MAGENTA, 0.6, 0.06)
                    self.sfx("hit_enemy", 0.22)
                else:
                    target.damage(b.damage, self, hit_pos=hit_pos)
                    self.fx.impact(hit_pos.x, hit_pos.y, S.AMBER, 0.6, 0.06)
                b.pierce -= 1
                if b.pierce < 0:
                    b.alive = False

        # Hostile projectiles: player, defended object, escort.
        for b in list(self.bullets):
            if b.friendly or not b.alive:
                continue
            hit = False
            if (self.player.pos - b.pos).length_squared() <= (6 + b.radius) ** 2:
                self._player_took_hit(b.damage)
                self.fx.impact(b.pos.x, b.pos.y, S.MAGENTA, 1.0, 0.16)
                hit = True
            else:
                for obj in (self.defense_target, self.escort):
                    if obj is not None and getattr(obj, "alive", True) and not getattr(obj, "arrived", False):
                        if (obj.pos - b.pos).length_squared() <= (obj.radius + b.radius) ** 2:
                            obj.damage(b.damage, self, hit_pos=b.pos)
                            self.fx.impact(b.pos.x, b.pos.y, S.CYAN, 0.8, 0.08)
                            hit = True
                            break
                # Destructible covers intercept hostile bullets, taking damage.
                if not hit:
                    for cover in self.covers:
                        if cover.alive and cover.contains(b.pos, extra=b.radius):
                            cover.damage(max(1.0, b.damage * 0.6), self, hit_pos=b.pos)
                            hit = True
                            break
            if hit:
                b.alive = False

        # Player contact with mines.
        for mine in self.mines:
            if not mine.alive:
                continue
            if (self.player.pos - mine.pos).length_squared() <= (mine.radius + 7) ** 2:
                self._player_took_hit(mine.damage)
                mine.alive = False
                self.fx.explosion(mine.pos.x, mine.pos.y, S.AMBER, 0.8, 0.28)
                self.sfx("explode", 0.4)

        # Player contact with enemies (they burst on contact and deal damage).
        for e in list(self.enemies):
            if not getattr(e, "alive", True):
                continue
            if (self.player.pos - e.pos).length_squared() <= (e.radius + 7) ** 2:
                self._player_took_hit(getattr(e, "contact_damage", 10))
                if hasattr(e, "_die_no_reward"):
                    e._die_no_reward(self)
                else:
                    e.alive = False
                    self.fx.explosion(e.pos.x, e.pos.y, S.MAGENTA, 0.9, 0.3)

        # Enemies attacking the defended object or escort on contact.
        target = self.objective_target()
        if target is not None:
            for e in list(self.enemies):
                if not getattr(e, "alive", True):
                    continue
                if not getattr(e, "targets_objective", False):
                    continue
                if (target.pos - e.pos).length_squared() <= (target.radius + e.radius) ** 2:
                    target.damage(getattr(e, "contact_damage", 10) * 0.6, self, hit_pos=e.pos)
                    if hasattr(e, "_die_no_reward"):
                        e._die_no_reward(self)
                    else:
                        e.alive = False

        # Player contact with growths / hazard structures.
        for g in self.growths:
            if g.alive and (self.player.pos - g.pos).length_squared() <= (g.radius + 5) ** 2:
                self._player_took_hit(10)
        for h in self.hazard_structures:
            if h.alive and (self.player.pos - h.pos).length_squared() <= (h.radius * 0.5 + 5) ** 2:
                self._player_took_hit(12)

        # Boss contact (the Leviathan handles its own head/body contact).
        boss = self.boss
        if boss is not None and getattr(boss, "alive", True) and not getattr(boss, "is_leviathan", False):
            if (self.player.pos - boss.pos).length_squared() <= (boss.radius + 7) ** 2:
                self._player_took_hit(getattr(boss, "contact_damage", 20))

        # Pickups.
        for p in self.pickups:
            if not p.alive:
                continue
            if (self.player.pos - p.pos).length_squared() <= (p.radius + 9) ** 2:
                p.alive = False
                if p.kind == "shard":
                    self.shards += 1
                    self.score += 150
                    self.fx.shard_burst(p.pos.x, p.pos.y)
                    self.sfx("shard", 0.6)
                else:
                    self.player.add_powerup(p.kind)
                    label = {"repair": "РЕМОНТ", "rapid": "СКОРОСТРЕЛ", "triple": "ТРОЙНОЙ", "shield": "ЩИТ"}.get(p.kind, p.kind)
                    self.fx.floater(p.pos.x, p.pos.y - 6, label, S.GREEN, 0.9, 1)
                    self.sfx({"repair": "pickup_repair", "rapid": "pickup_rapid", "triple": "pickup_triple", "shield": "pickup_shield"}.get(p.kind, "pickup"), 0.55)
        for mp in self.mod_pickups:
            if not mp.alive:
                continue
            if (self.player.pos - mp.pos).length_squared() <= (mp.radius + 12) ** 2:
                # Normally already granted on drop; this handles direct pickups.
                progression.grant_alien_mod(self.app.progress, mp.mod_id)
                mp.alive = False
                self.sfx("pickup_shield", 0.5)

    def _cleanup(self) -> None:
        self.bullets = [b for b in self.bullets if b.alive]
        self.enemies = [e for e in self.enemies if getattr(e, "alive", True)]
        self.mines = [m for m in self.mines if m.alive]
        self.growths = [g for g in self.growths if g.alive]
        self.covers = [c for c in self.covers if c.alive]
        self.hazard_structures = [h for h in self.hazard_structures if h.alive]
        self.boss_hazards = [h for h in self.boss_hazards if getattr(h, "alive", True)]
        self.pickups = [p for p in self.pickups if p.alive]
        self.mod_pickups = [m for m in self.mod_pickups if m.alive]

    def _check_objective(self) -> None:
        if not self.player.alive:
            self.finish_reason = "hull"
            self.state = "dying"
            self.state_t = 0.0
            return
        # Failure conditions for timed/protected tasks.
        if self.defense_target is not None and not self.defense_target.alive:
            self._fail_objective("object")
            return
        if self.escort is not None:
            if not self.escort.alive:
                self._fail_objective("escort")
                return
            if self.escort.arrived:
                self._enter_cleared()
            # While the convoy is still en route the watch never ends early,
            # even if the current wave has been cleared.
            return
        if self.level.boss:
            # victory is handled by boss_defeated -> _enter_cleared
            return
        if self.level.objective == "anomaly_survival":
            # This is a timed survival trial, not another extermination wave.
            # A surviving player wins at the deadline even with enemies alive.
            if self.survival_remaining <= 1e-6:
                self._enter_cleared()
            return
        if self._queue_idx >= len(self._spawn_queue):
            if not self.enemies and not self.boss:
                self._enter_cleared()

    def _fail_objective(self, reason: str) -> None:
        if self.state != "play":
            return
        self.finish_reason = reason
        self.state = "dying"
        self.state_t = 0.0
        self.fx.explosion(self.player.pos.x, self.player.pos.y, S.RED, 1.2, 0.5)
        self.sfx("day_fail", 0.5)

    def _update_radio(self, dt: float) -> None:
        if self.radio_t > 0:
            self.radio_t -= dt
            if self.radio_t <= 0:
                self.radio_line = None
                if self.radio_queue:
                    text, who = self.radio_queue.pop(0)
                    self.radio_line = (text, who)
                    self.radio_t = max(2.2, len(text) * 0.055)
                    self._radio_started(text, who)
                else:
                    clear = getattr(self.app.audio, "clear_radio", None)
                    if callable(clear):
                        clear()
        if self.state == "play" and self._radio_idx < len(self._radio_lines):
            if self.play_t >= self._next_radio_t:
                self.radio(self._radio_lines[self._radio_idx], "sova")
                self._radio_idx += 1
                self._next_radio_t = self.play_t + max(6.0, self.level.duration / max(1, len(self._radio_lines)))

    # ------------------------------------------------------------------
    # Snapshot
    # ------------------------------------------------------------------
    def snapshot(self) -> dict:
        return {
            "watch": self.level.index,
            "score": int(self.score),
            "kills": int(self.kills),
            "shards": int(self.shards),
            "best_combo": int(self.best_combo),
            "boss_cleared": bool(self.boss_cleared),
            "sparks": int(self.sparks),
            "chapter": 2,
        }

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def _populate_world(self) -> None:
        layer = self.world_layer
        layer.fill((0, 0, 0, 0))
        self.anomaly_field.draw(layer, self.t)
        if self.escort is not None:
            self.escort.draw(layer)
        if self.defense_target is not None:
            self.defense_target.draw(layer)
        for cover in self.covers:
            cover.draw(layer)
        for growth in self.growths:
            growth.draw(layer)
        for hs in self.hazard_structures:
            hs.draw(layer)
        for pickup in self.pickups:
            pickup.draw(layer)
        for mp in self.mod_pickups:
            mp.draw(layer)
        for mine in self.mines:
            if mine.alive:
                mine.draw(layer)
        self.intervention.draw_world(layer, self)
        for enemy in self.enemies:
            enemy.draw(layer)
        if self.boss is not None:
            self.boss.draw(layer)
        elif self.last_boss is not None and self.state == "cleared" and getattr(self.last_boss, "is_leviathan", False):
            # Wounded leader withdrawing; the simulation advances in update().
            self.last_boss.draw(layer)
        for hazard in self.boss_hazards:
            hazard.draw(layer)
        draw_gravity_pulls(self, layer)
        for b in self.bullets:
            b.draw(layer)
        self.player.draw(layer)
        draw_beam(self, layer)
        self.fx.draw(layer)

    def _view_rect_shaken(self) -> pygame.Rect:
        rect = self.camera.view_rect()
        sx, sy = self.fx.shake.offset
        if sx or sy:
            moved = rect.move(int(round(sx)), int(round(sy)))
            moved.left = max(0, min(A.ARENA_W - rect.width, moved.left))
            moved.top = max(0, min(A.ARENA_H - rect.height, moved.top))
            rect = moved
        return rect

    def _render_view(self) -> None:
        AA.draw_arena_background(self.view, self.camera, self.arena_time, self.arena_bg_seed)
        self._populate_world()
        crop = self.world_layer.subsurface(self._view_rect_shaken())
        self._scaled.fill((0, 0, 0, 0))
        pygame.transform.scale(crop, (S.WIDTH, S.HEIGHT), self._scaled)
        self.view.blit(self._scaled, (0, 0))

    # -- frame-aware presentation (world post-process, clean HUD overlay) --
    def draw_frame(self, frame: pygame.Surface, origin: tuple[int, int]) -> None:
        fw, fh = frame.get_size()
        ox, oy = origin
        AA.draw_arena_background_ext(frame, self.camera, self.arena_time,
                                     self.arena_bg_seed, fw, fh, ox, oy)
        self._populate_world()
        crop = self.world_layer.subsurface(self._view_rect_shaken())
        self._scaled.fill((0, 0, 0, 0))
        pygame.transform.scale(crop, (S.WIDTH, S.HEIGHT), self._scaled)
        frame.blit(self._scaled, (ox, oy))
        self.fx.draw_flash(frame)

    def _pointer_rect(self) -> pygame.Rect:
        """Keep indicators clear of the HUD, radio and control strips."""
        top = int(self.camera.hud_safe_top) + 10
        bottom = S.HEIGHT - int(self.camera.hud_safe_bottom) - 10
        return pygame.Rect(15, top, S.WIDTH - 30, max(1, bottom - top))

    def _offscreen_target(self):
        """One cue at a time: mission target, then nearest unseen enemy."""
        visible = self._pointer_rect()
        protected = self.objective_target()
        boss = self.boss
        for target, label, color in ((boss, "БОСС", S.HUD_MAGENTA),
                                     (protected, "ЦЕЛЬ", S.CYAN)):
            if target is not None and getattr(target, "alive", True):
                point = self.camera.world_to_screen(target.pos)
                if not visible.collidepoint(point):
                    return point, label, color
        unseen = [e for e in self.enemies if getattr(e, "alive", True)
                  and not visible.collidepoint(self.camera.world_to_screen(e.pos))]
        if unseen:
            enemy = min(unseen, key=lambda e: (e.pos - self.player.pos).length_squared())
            return self.camera.world_to_screen(enemy.pos), "ВРАГ", S.AMBER
        return None

    def _draw_target_pointer(self, surf: pygame.Surface) -> None:
        if self.state != "play" or self.paused:
            return
        target = self._offscreen_target()
        if target is None:
            return
        point, label, color = target
        rect = self._pointer_rect()
        center = pygame.Vector2(rect.center)
        direction = point - center
        if direction.length_squared() <= 1e-6:
            return
        unit = direction.normalize()
        scale = min((rect.width * 0.5 - 1) / max(1e-6, abs(direction.x)),
                    (rect.height * 0.5 - 1) / max(1e-6, abs(direction.y)))
        tip = center + direction * scale
        base = tip - unit * 10
        side = pygame.Vector2(-unit.y, unit.x) * 5
        pygame.draw.polygon(surf, S.INK, (tip, base + side, base - side))
        pygame.draw.polygon(surf, color, (tip, base + side, base - side), 1)
        # Put the text on the inner side of the pointer, not on the HUD.
        label_pos = base - unit * 13
        tw = font.text_width(label, 1)
        xx = int(max(rect.left, min(rect.right - tw, label_pos.x - tw * 0.5)))
        yy = int(max(rect.top, min(rect.bottom - font.GLYPH_H, label_pos.y - 3)))
        font.draw(surf, label, xx, yy, color, 1, shadow=S.INK)

    def _draw_hud(self, surf: pygame.Surface) -> None:
        # Three non-overlapping top plates. The central title is shown once.
        left = pygame.Rect(3, 3, 150, 47)
        center = pygame.Rect(158, 3, S.WIDTH - 278, 28)
        right = pygame.Rect(S.WIDTH - 114, 3, 111, 47)
        cx = center.centerx
        hull_ratio = self.player.hull / max(1.0, self.player.max_hull)
        crit = hull_ratio <= 0.30
        border = S.RED_DIM if crit and int(self.t * 6) % 2 == 0 else S.CYAN_DARK
        chamfer_panel(surf, left, S.VOID, 208, border, 3, S.CYAN_DIM)
        font.draw(surf, "КОРПУС", 8, 5, S.HUD_MUTED, 1)
        col = S.GREEN if hull_ratio > 0.55 else (S.AMBER if hull_ratio > 0.28 else S.RED)
        segmented_bar(surf, 8, 13, 70, 4, hull_ratio, col, 10, S.CYAN_DARK)
        shield_cap = max(1, int(getattr(self.player, "shield_cap", 2)))
        for i in range(shield_cap):
            px = 86 + i * 7
            if px > 128:
                break
            c = S.CYAN if i < self.player.shield else S.CYAN_DARK
            pygame.draw.polygon(surf, c, [(px, 11), (px + 4, 13), (px + 2, 17), (px, 15)])
        dash_total = max(0.01, S.PLAYER_DASH_COOLDOWN * self.player.dash_cooldown_mult)
        ready = max(0.0, min(1.0, 1.0 - self.player.dash_cd / dash_total))
        dash_color = S.CYAN if self.player.dash_cd <= 0 else S.AMBER
        dash_label = "РЫВОК ГОТОВ" if self.player.dash_cd <= 0 else f"РЫВОК {self.player.dash_cd:.1f}С"
        font.draw(surf, dash_label, 8, 23, dash_color, 1, shadow=S.INK)
        bar(surf, 86, 24, 58, 4, ready, dash_color, S.CYAN_DARK)
        if self.player.rapid_t > 0:
            font.draw(surf, f"СКОР {int(self.player.rapid_t) + 1}", 8, 36, S.AMBER, 1)
        if self.player.triple_t > 0:
            font.draw(surf, f"ТРОЙН {int(self.player.triple_t) + 1}", 75, 36, S.CYAN, 1)

        chamfer_panel(surf, right, S.VOID, 210, S.CYAN_DARK, 3, S.AMBER_DIM)
        font.draw(surf, "СЧЁТ", right.right - 5, 6, S.HUD_MUTED, 1, "right")
        score = f"{int(round(self.score_shown)):06d}"
        scale = 2 if font.text_width(score, 2) <= right.width - 12 else 1
        font.draw(surf, score, right.right - 5, 14, S.AMBER_HOT, scale, "right", shadow=S.INK)
        combo_text = f"СЕРИЯ {self.combo % CH2_COMBO_STEP}/{CH2_COMBO_STEP} X{self.multiplier}"
        font.draw(surf, combo_text, right.right - 5, 32, S.AMBER if self.combo else S.HUD_MUTED, 1, "right")
        font.draw(surf, f"◆ {self.shards}  ИСКРЫ {self.sparks}", right.right - 5, 41,
                  S.HUD_MUTED, 1, "right", shadow=S.INK)

        chamfer_panel(surf, center, S.VOID, 196, S.CYAN_DARK, 3, S.AMBER_DIM)
        title_txt = f"ВАХТА {self.level.local}/14 · {self.level.name}"
        font.draw(surf, title_txt, cx, 7, S.AMBER, 1, "center", shadow=S.INK)
        if self.level.boss:
            if self.boss_cleared:
                txt = "ПРЕДВОДИТЕЛЬ РАНЕН" if self.boss_kind == "leviathan_final" else "БОСС ПОВЕРЖЕН"
                col = S.HUD_GREEN
            elif self.boss is not None:
                boss = self.boss
                txt = f"БОСС · ФАЗА {getattr(boss, 'phase', 1)}/{getattr(boss, 'phases', 1)}"
                if getattr(boss, "is_leviathan", False):
                    txt += " · УЯЗВИМ!" if boss.vulnerable else " · ЗАЩИЩЁН"
                col = S.HUD_MAGENTA
            else:
                txt = f"ТРЕВОГА: {max(0.0, self.level.boss_at - self.play_t):.1f}"
                col = S.HUD_RED if int(self.t * 6) % 2 == 0 else S.AMBER
        elif self.level.objective == "anomaly_survival":
            txt = f"ВЫЖИТЬ · ОСТАЛОСЬ {math.ceil(self.survival_remaining)} С"
            col = S.WHITE
        elif self.level.objective == "defense":
            txt = ("ЗАЩИТИТЬ МАЯК" if self.level.local == 11 else "ЗАЩИТИТЬ ОБЪЕКТ")
            txt += f" · ЦЕЛЕЙ {self.targets_remaining}"
            col = S.WHITE
        elif self.level.objective == "escort":
            txt = "ПРОВЕСТИ КОЛОННУ К ВЫХОДУ"
            col = S.WHITE
        else:
            txt = f"УНИЧТОЖИТЬ СТАЮ · ЦЕЛЕЙ {self.targets_remaining}"
            col = S.WHITE
        font.draw(surf, txt, cx, 19, col, 1, "center", shadow=S.INK)

        # Intervention sits in the reserved, separate middle row. Avoid the
        # repeated narrative label once the boss is already in the arena.
        if self.boss is None and not self.boss_cleared:
            self.intervention.draw_overlay(surf, self)
        b = self.boss
        yy = 45
        if b is not None and getattr(b, "alive", True):
            bw = 190
            bx = cx - bw // 2
            panel = pygame.Rect(bx - 6, yy - 3, bw + 12, 19)
            chamfer_panel(surf, panel, S.VOID, 196, S.RED_DIM, 3, S.MAGENTA_DIM)
            bar(surf, bx, yy, bw, 5, b.hp / max(1.0, b.max_hp), S.MAGENTA, S.RED_DIM)
            phases = max(1, int(getattr(b, "phases", 1)))
            cur = max(1, min(phases, int(getattr(b, "phase", 1))))
            for i in range(phases):
                px = cx + (i - (phases - 1) * 0.5) * 10
                py = yy + 11
                colp = S.AMBER_HOT if i + 1 == cur else (S.MAGENTA_DIM if i + 1 < cur else S.STEEL_DARK)
                pygame.draw.polygon(surf, colp, [(px, py - 3), (px + 3, py), (px, py + 3), (px - 3, py)])
            yy += 20
        elif self.level.objective == "anomaly_survival":
            panel = pygame.Rect(cx - 108, yy - 2, 216, 11)
            chamfer_panel(surf, panel, S.VOID, 196, S.CYAN_DARK, 2, S.CYAN_DIM)
            bar(surf, panel.x + 5, yy + 1, 206, 4,
                1.0 - self.survival_remaining / max(0.01, self.level.duration), S.CYAN, S.CYAN_DARK)
            yy += 13
        elif self.defense_target is not None or self.escort is not None:
            target = self.defense_target if self.defense_target is not None else self.escort
            label = "МАЯК" if self.level.local == 11 else ("ОБЪЕКТ" if self.defense_target else "КОЛОННА")
            panel = pygame.Rect(cx - 120, yy - 2, 240, 16)
            chamfer_panel(surf, panel, S.VOID, 196, S.CYAN_DARK, 2, S.CYAN_DIM)
            font.draw(surf, label, panel.x + 6, yy + 1, S.CYAN, 1)
            bar(surf, panel.x + 58, yy + 2, 106, 5, target.hp_ratio,
                S.CYAN if target.hp_ratio > 0.3 else S.RED, S.CYAN_DARK)
            value = f"{int(target.hp)}/{int(target.max_hp)}" if self.escort is None else f"{int(target.progress * 100)}%"
            font.draw(surf, value, panel.right - 6, yy + 1, S.WHITE, 1, "right")
            yy += 17
        if not self.level.boss and self.level.special_mod:
            spec = progression.ALIEN_MODS.get(self.level.special_mod)
            if spec and self.level.special_mod not in progression.alien_mods_owned(self.app.progress):
                font.draw(surf, f"ОСОБАЯ ЦЕЛЬ: {spec.name}", cx, yy, S.CYAN, 1,
                          "center", shadow=S.INK)

        # Bottom plates: enough width for the beam label/cooldown; the control
        # hint starts well to its right, outside the two-line radio strip.
        w_name = progression.weapon_name(self.player.weapon)
        plate = pygame.Rect(3, S.HEIGHT - 22, 267, 17)
        chamfer_panel(surf, plate, S.VOID, 204, S.CYAN_DARK, 2, S.CYAN_DIM)
        weapon_text = f"ОРУЖИЕ: {w_name}"
        font.draw(surf, weapon_text, 8, S.HEIGHT - 18, S.CYAN, 1, shadow=S.INK)
        if self.player.weapon == "beam":
            bs = self.beam_state
            bx = max(166, 8 + font.text_width(weapon_text, 1) + 9)
            if bs.recharging:
                font.draw(surf, f"КД {bs.recharge_t:.1f} С", bx, S.HEIGHT - 18, S.AMBER, 1, shadow=S.INK)
            else:
                bar(surf, bx, S.HEIGHT - 16, max(1, plate.right - bx - 6), 4, bs.charge_ratio,
                    S.RED if bs.charge_ratio < 0.25 else S.CYAN, S.CYAN_DARK)
        hint = "1–5 ОРУЖИЕ  SHIFT РЫВОК  CTRL ТОЧНО  ESC ПАУЗА"
        font.draw(surf, hint, S.WIDTH - 6, S.HEIGHT - 18, S.STEEL_MID, 1, "right", shadow=S.INK)

        if self.radio_line is not None:
            text, who = self.radio_line
            col = {"sova": S.CYAN, "pilot": S.AMBER, "shepherd": S.HUD_MAGENTA,
                   "static": S.HUD_MUTED}.get(who, S.WHITE)
            name = {"sova": "СОВА-9", "pilot": "СОЙКА", "shepherd": "ПРЕДВОДИТЕЛЬ",
                    "static": "СИГНАЛ"}.get(who, who)
            yy = S.HEIGHT - 47
            shade = pygame.Surface((S.WIDTH, 23), pygame.SRCALPHA)
            shade.fill((*S.VOID, 196))
            surf.blit(shade, (0, yy - 3))
            pygame.draw.line(surf, col, (0, yy - 3), (S.WIDTH, yy - 3))
            font.draw(surf, name, 10, yy, col, 1, shadow=S.INK)
            nx = 10 + font.text_width(name + " ", 1) + 4
            max_w = S.WIDTH - nx - 10
            lines = font.wrap(text, max_w, 1)
            # Story lines fit two rows. If a custom line is longer, show an
            # explicit continuation ellipsis rather than drawing over controls.
            if len(lines) > 2:
                lines[1] = lines[1][:-3] + "..."
            for i, line in enumerate(lines[:2]):
                font.draw(surf, line, nx, yy + i * 10, S.WHITE, 1, shadow=S.INK)

    def _draw_overlays(self, surf: pygame.Surface) -> None:
        if self.boss_warn > 0 and self.state == "play" and self.boss is not None:
            if int(self.t * 7) % 2 == 0:
                pygame.draw.rect(surf, S.RED_DIM, (0, 0, S.WIDTH, 2))
                pygame.draw.rect(surf, S.RED_DIM, (0, S.HEIGHT - 2, S.WIDTH, 2))
            font.draw(surf, "ТРЕВОГА", S.WIDTH // 2, 96, S.HUD_RED, 2, "center", shadow=S.INK)
            font.draw(surf, self.boss.name, S.WIDTH // 2, 118, S.AMBER, 1, "center", shadow=S.INK)
        if self.state == "cleared":
            wash = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            wash.fill((*S.VOID, 120))
            surf.blit(wash, (0, 0))
            font.draw(surf, "ВАХТА ПРОЙДЕНА", S.WIDTH // 2, 150, S.AMBER, 2, "center", shadow=S.INK)
            font.draw(surf, self.level.name, S.WIDTH // 2, 174, S.WHITE, 1, "center", shadow=S.INK)
        if self.state == "dying":
            wash = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            wash.fill((*S.VOID, int(min(150, 100 * self.state_t))))
            surf.blit(wash, (0, 0))
            font.draw(surf, "СИГНАЛ ПОТЕРЯН", S.WIDTH // 2, 160, S.HUD_RED, 2, "center", shadow=S.INK)
        if self.paused:
            wash = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
            wash.fill((*S.VOID, 196))
            surf.blit(wash, (0, 0))
            font.draw(surf, "ПАУЗА", S.WIDTH // 2, 132, S.AMBER, 3, "center", shadow=S.INK)
            font.draw(surf, "ESC — ПРОДОЛЖИТЬ", S.WIDTH // 2, 170, S.CYAN, 1, "center")
            font.draw(surf, "Q — В МЕНЮ", S.WIDTH // 2, 186, S.HUD_MUTED, 1, "center")

    def _draw_ui_layer(self, surf: pygame.Surface) -> None:
        surf.blit(self.top_shade, (0, 0))
        surf.blit(self.bottom_shade, (0, S.HEIGHT - 26))
        self._draw_hud(surf)
        # Crosshair / enemy indicators.
        if self.wants_cursor_hidden():
            cpos = self.cursor_screen()
            if cpos is not None:
                art.draw_crosshair(surf, cpos.x, cpos.y, self.t, S.CYAN)
        self._draw_target_pointer(surf)
        self._draw_overlays(surf)

    def draw_overlay(self, surf: pygame.Surface) -> None:
        self._draw_ui_layer(surf)

    def draw(self, surf: pygame.Surface) -> None:
        self._render_view()
        surf.blit(self.view, (0, 0))
        self._draw_ui_layer(surf)
        self.fx.draw_flash(surf)


__all__ = ["Chapter2BattleScene", "MAX_CH2_BULLETS"]
