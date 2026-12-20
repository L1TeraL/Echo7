from __future__ import annotations

import pygame

from game import settings as S
from game.entities import BeamHazard, Bullet, Herald, Meteor, Pickup, Player, make_enemy
from game.fx import Fx


class Ctx:
    def __init__(self) -> None:
        self.fx = Fx()
        self.bullets: list[Bullet] = []
        self.player = Player()
        self.killed_meteors: list[Meteor] = []
        self.player_hits = 0
        self.sounds: list[str] = []
        self.difficulty = 4.0

    def sfx(self, name: str, volume: float = 0.55) -> None:
        self.sounds.append(name)

    def enemy_bullet(self, x, y, vx, vy, damage=8) -> None:
        self.bullets.append(Bullet(x, y, vx, vy, friendly=False, damage=damage, radius=2))

    def kill_meteor(self, meteor: Meteor) -> None:
        self.killed_meteors.append(meteor)

    def on_player_hit(self) -> None:
        self.player_hits += 1


def test_player_hit_shield_and_invulnerability() -> None:
    player = Player()
    assert player.hit(20) is True
    assert player.hull == S.PLAYER_HULL - 20
    assert player.hit(20) is False  # still invulnerable
    player.invuln = 0.0
    player.shield = 1
    assert player.hit(20) is False
    assert player.hull == S.PLAYER_HULL - 20
    assert player.shield == 0


def test_player_dies_when_hull_reaches_zero() -> None:
    player = Player()
    player.hull = 5
    assert player.hit(10) is True
    assert player.hull == 0
    assert player.alive is False


def test_player_is_clamped_to_the_playfield() -> None:
    ctx = Ctx()
    player = ctx.player
    keys = {"left": False, "right": True, "up": False, "down": True,
            "fire": False, "focus": False, "dash": False}
    player.pos.update(S.WIDTH + 200, S.HEIGHT + 200)
    player.update(0.016, keys, ctx)
    assert player.pos.x <= S.PLAYER_MAX_X
    assert player.pos.y <= S.PLAYER_MAX_Y
    player.pos.update(-100, -100)
    player.update(0.016, keys, ctx)
    assert player.pos.x >= S.PLAYER_MIN_X
    assert player.pos.y >= S.PLAYER_MIN_Y


def test_player_fire_creates_bullets() -> None:
    ctx = Ctx()
    keys = {"left": False, "right": False, "up": False, "down": False,
            "fire": True, "focus": False, "dash": False}
    ctx.player.update(0.016, keys, ctx)
    assert len(ctx.bullets) == 1
    assert ctx.bullets[0].friendly
    assert ctx.bullets[0].vel.y < 0


def test_meteor_can_be_destroyed_and_scored() -> None:
    ctx = Ctx()
    meteor = Meteor(100, "small")
    meteor.damage(1, ctx)
    assert not meteor.alive
    assert ctx.killed_meteors == [meteor]


def test_bullets_expire_offscreen() -> None:
    bullet = Bullet(100, 10, 0, -500)
    for _ in range(10):
        bullet.update(0.1)
    assert not bullet.alive


def test_pickup_magnet_moves_toward_player() -> None:
    ctx = Ctx()
    ctx.player.pos.update(100, 180)
    pickup = Pickup(150, 180, "repair")
    before = (pickup.pos - ctx.player.pos).length()
    pickle_update = getattr(pickup, "update")
    pickle_update(0.1, ctx)
    after = (pickup.pos - ctx.player.pos).length()
    assert after < before


def test_herald_retreats_instead_of_filling_the_screen() -> None:
    ctx = Ctx()
    herald = Herald(120, y=60, hover_y=60)
    for _ in range(int(15.0 / 0.05)):
        herald.update(0.05, ctx)
    assert herald.leaving
    assert not herald.alive


def test_late_heralds_are_less_tanky() -> None:
    assert make_enemy("herald", 100, difficulty=3).max_hp == 4
    assert make_enemy("herald", 100, difficulty=4).max_hp == 3
    assert make_enemy("herald", 100, difficulty=6).max_hp == 3


def test_powerup_durations_are_generous_enough_for_late_watches() -> None:
    player = Player()
    player.add_powerup("triple")
    assert player.triple_t == S.TRIPLE_TIME
    player.add_powerup("rapid")
    assert player.rapid_t == S.RAPID_TIME


def test_beam_hazard_damages_player_once() -> None:
    ctx = Ctx()
    ctx.player.pos.update(120, 170)
    ctx.player.invuln = 0.0
    beam = BeamHazard(120, warn=0.0, active=1.0)
    beam.update(0.02, ctx)
    assert ctx.player.hull < S.PLAYER_HULL
    hull_after = ctx.player.hull
    ctx.player.invuln = 0.0
    beam.update(0.02, ctx)
    assert ctx.player.hull == hull_after
