"""Chapter 2 bosses: phases, armour, weak points, repeat runs and finale."""
from __future__ import annotations

import math

import pygame
import pytest

from game import settings as S
from game.arena import ARENA_BOUNDS
from game.chapter2 import battle, bosses, levels, story as story2, weapons
from game.chapter2.finale import FinaleScene


def _scene(app, index):
    app.progress["unlocked"] = 26
    sc = battle.Chapter2BattleScene(app, levels.LEVEL_BY_INDEX[index])
    sc.debug_no_spawn = True
    app.scene = sc
    return sc


def _invuln_off(boss):
    boss.invuln_t = 0.0
    if hasattr(boss, "entering"):
        boss.entering = False


# ---------------------------------------------------------------------------
# Armored Fortress
# ---------------------------------------------------------------------------

def test_fortress_multilayer_armor_and_phases(app) -> None:
    sc = _scene(app, 15)
    b = sc.debug_spawn_boss("fortress")
    assert isinstance(b, bosses.ArmoredFortress)
    assert b.phases == 3
    assert len(b.armor_layers) == 3
    assert b.phase == 1 and b.weak_open
    # Closed shell: damage chips the outer layer, not the core.
    b.weak_open = False
    b._closed_t = 999.0
    hp0 = b.hp
    layer0 = b.armor_layers[0]
    _invuln_off(b)
    b.damage(20, sc)
    assert b.hp == hp0
    assert b.armor_layers[0] == pytest.approx(layer0 - 20)
    # Breaking the layer opens a window and enters phase 2.
    _invuln_off(b)
    b.damage(b.armor_layers[0] + 1, sc)
    assert len(b.armor_layers) == 2
    assert b.armor_layers_destroyed == 1
    assert b.phase == 2
    assert b.weak_open
    # Phase 2: damage the open core into phase 3.
    b.weak_open = True
    b._open_t = 999.0
    _invuln_off(b)
    b.damage(b.hp - b.max_hp * 0.60, sc)
    assert b.phase == 2
    _invuln_off(b)
    b.damage(b.hp - b.max_hp * 0.30, sc)
    assert b.phase == 3
    # Phase 3 keeps weak points open and exposes the inner structure; only
    # one outer layer remains on the visual shell.
    b._update_weak_cycle(5.0)
    assert b.weak_open
    assert len(b.armor_layers) == 1
    assert b.armor_layers_destroyed == 2
    sc.draw(app.canvas)
    assert b.hp / b.max_hp < 0.33


def test_fortress_closed_armor_is_weaker_to_beam_and_plasma(app) -> None:
    sc = _scene(app, 15)
    b = sc.debug_spawn_boss("fortress")
    b.weak_open = False
    b._closed_t = 999.0
    _invuln_off(b)
    layer = b.armor_layers[0]
    b.damage(10, sc)
    normal = layer - b.armor_layers[0]
    layer = b.armor_layers[0]
    b.damage(10, sc, damage_type="beam")
    beam = layer - b.armor_layers[0]
    layer = b.armor_layers[0]
    b.damage(10, sc, damage_type="plasma")
    plasma = layer - b.armor_layers[0]
    assert beam > plasma > normal


def test_fortress_attacks_telegraph_limbs_fan_and_shards(app) -> None:
    sc = _scene(app, 15)
    b = sc.debug_spawn_boss("fortress")
    _invuln_off(b)
    b.attack_t = 999
    # Limb strike: telegraph -> slam zones -> damage if player stays inside.
    b._begin_telegraph("limb", sc)
    assert b.telegraph and b.telegraph["kind"] == "limb"
    assert b.telegraph["data"]["zones"]
    for _ in range(int(b.telegraph["duration"] * 60) + 3):
        b.update(1 / 60, sc)
    assert b.telegraph is None
    assert b.slams
    slam = b.slams[0]
    sc.player.pos.update(slam["x"], slam["y"])
    sc.player.hull = 100
    sc.player.invuln = 0.0
    for _ in range(int(0.9 * 60)):
        b.update(1 / 60, sc)
    assert sc.player.hull < 100
    # Fan: produces hostile projectiles after its telegraph.
    sc.bullets.clear()
    _invuln_off(b)
    b._begin_telegraph("fan", sc)
    for _ in range(int(b.telegraph["duration"] * 60) + 2):
        b.update(1 / 60, sc)
    assert any(not proj.friendly for proj in sc.bullets)
    # Shards: dangerous temporary objects that expire by TTL.
    sc.boss_hazards.clear()
    _invuln_off(b)
    b._begin_telegraph("shards", sc)
    for _ in range(int(b.telegraph["duration"] * 60) + 2):
        b.update(1 / 60, sc)
    assert sc.boss_hazards
    assert all(isinstance(h, bosses.FortressShard) for h in sc.boss_hazards)
    assert all(0.0 < h.ttl <= 6.5 for h in sc.boss_hazards)
    b.attack_t = 999
    for h in sc.boss_hazards:
        h.ttl = 0.05
    for _ in range(10):
        sc.update(1 / 60)
    assert sc.boss_hazards == []


def test_fortress_covers_destructible_and_rewards_once(app) -> None:
    sc = _scene(app, 15)
    assert len(sc.covers) == 3
    # Covers are destructible and eventually cleared.
    for cover in list(sc.covers):
        cover.damage(99999, sc)
    sc.update(1 / 60)
    assert sc.covers == []
    b = sc.debug_spawn_boss("fortress")
    _invuln_off(b)
    b.weak_open = True
    b._open_t = 999.0
    sparks_before = sc.sparks
    shards_before = sc.shards
    b.damage(b.hp + 10, sc)
    assert sc.boss_cleared
    assert sc.state == "cleared"
    assert sc.boss is None and sc.last_boss is b
    assert sc.shards == shards_before + b.shards
    assert sc.sparks >= sparks_before + b.sparks
    # Duplicate defeat cannot pay rewards twice.
    score = sc.score
    sc.boss_defeated(b)
    assert sc.score == score
    # Temporary effects and projectiles are cleared.
    assert all(proj.friendly for proj in sc.bullets)
    assert sc.boss_hazards == []
    sc.draw(app.canvas)


def test_fortress_repeat_run_is_clean(app) -> None:
    first = _scene(app, 15)
    b1 = first.debug_spawn_boss("fortress")
    _invuln_off(b1)
    b1.weak_open = True
    b1._open_t = 999
    b1.damage(b1.hp + 1, first)
    assert first.state == "cleared"
    second = _scene(app, 15)
    assert second.boss is None and second.boss_hazards == []
    assert second.score == 0 and second.kills == 0
    b2 = second.debug_spawn_boss("fortress")
    assert b2.phase == 1 and b2.hp == b2.max_hp
    assert len(second.covers) == 3


# ---------------------------------------------------------------------------
# Space Distorter
# ---------------------------------------------------------------------------

def test_distorter_fragments_guards_core_and_three_phases(app) -> None:
    sc = _scene(app, 21)
    b = sc.debug_spawn_boss("distorter")
    assert isinstance(b, bosses.SpaceDistorter)
    assert b.phases == 3
    assert len(b.fragments) == bosses.DISTORTER_PHASES[1]["guards"]
    assert not b.core_vulnerable and not b.targetable
    # Direct core damage is blocked while guards are alive.
    hp0 = b.hp
    _invuln_off(b)
    b.damage(50, sc)
    assert b.hp == hp0
    # Anomalies from the boss are bound to the scene field.
    field = sc.anomaly_field
    assert field.gravity and field.rifts and field.delays
    # Fragments move independently and attack from their positions.
    positions = [f.pos.copy() for f in b.fragments]
    for f in b.fragments:
        f.fire_t = 0.05
    for _ in range(30):
        b.update(1 / 60, sc)
    assert any((f.pos - p).length() > 1.0 for f, p in zip(b.fragments, positions))
    # Destroying one fragment leaves the rest alive; core stays locked.
    first = b.fragments[0]
    first.damage(9999, sc)
    assert not first.alive
    assert b.guards_alive == len(b.fragments) - 1
    assert not b.core_vulnerable
    for f in b.fragments:
        if f.alive:
            f.damage(9999, sc)
    assert b.core_vulnerable and b.targetable
    # Core takes damage through real player projectile collision.
    _invuln_off(b)
    hp1 = b.hp
    sc.bullets.append(__import__("game.entities", fromlist=["Bullet"]).Bullet(
        b.pos.x, b.pos.y, 0, 0, friendly=True, damage=20))
    sc._collide()
    assert b.hp == pytest.approx(hp1 - 20)
    # Phase 2: guards are rebuilt and the core locks again; new anomaly added.
    _invuln_off(b)
    b.damage(b.hp - b.max_hp * 0.55, sc)
    assert b.phase == 2
    assert len(b.fragments) == bosses.DISTORTER_PHASES[2]["guards"]
    assert all(f.alive for f in b.fragments)
    assert not b.core_vulnerable and not b.targetable
    assert field.distortions
    sc.draw(app.canvas)
    # Phase 3: rebuild again with more aggression + extra rift/funnel.
    for f in list(b.fragments):
        f.damage(9999, sc)
    _invuln_off(b)
    b.damage(b.hp - b.max_hp * 0.25, sc)
    assert b.phase == 3
    assert len(b.fragments) == bosses.DISTORTER_PHASES[3]["guards"]
    assert not b.core_vulnerable
    assert len(field.rifts) >= 2
    sc.draw(app.canvas)


def test_distorter_defeat_clears_everything_and_repeats(app) -> None:
    sc = _scene(app, 21)
    b = sc.debug_spawn_boss("distorter")
    for phase in (1, 2, 3):
        for f in list(b.fragments):
            if f.alive:
                f.damage(9999, sc)
        _invuln_off(b)
        if phase < 3:
            target = b.max_hp * (0.55 if phase == 1 else 0.25)
            b.damage(b.hp - target, sc)
        else:
            b.damage(b.hp + 1, sc)
    assert b.phase == 3
    assert sc.boss_cleared and sc.state == "cleared"
    assert not b.alive
    assert all(not f.alive for f in b.fragments)
    assert all(proj.friendly for proj in sc.bullets)
    sc.draw(app.canvas)
    # Restart is clean.
    sc2 = _scene(app, 21)
    b2 = sc2.debug_spawn_boss("distorter")
    assert b2.phase == 1 and len(b2.fragments) == 3
    assert len(sc2.anomaly_field.gravity) == 2  # no duplicate binding


# ---------------------------------------------------------------------------
# Leviathan Leader: first meeting and final battle
# ---------------------------------------------------------------------------

def test_leviathan_first_meeting_moves_telegraphs_and_ends_alive(app) -> None:
    sc = _scene(app, 19)
    b = sc.debug_spawn_boss("leviathan_first")
    assert isinstance(b, bosses.LeviathanLeader)
    assert b.mode == "first" and b.phases == 1
    assert len(b.body) == bosses.LEVIATHAN_MODES["first"]["segments"]
    assert b.max_hp < bosses.LEVIATHAN_MODES["final"]["max_hp"]
    assert not sc.growths and not sc.covers and not sc.hazard_structures
    # Non-vulnerable leader ignores damage.
    hp0 = b.hp
    _invuln_off(b)
    b.vulnerable = False
    b.damage(50, sc)
    assert b.hp == hp0
    # Run the fight for a while: attacks are telegraphed, the whole body
    # traverses the arena, the leader opens windows and brings a small swarm.
    kinds = set()
    states = set()
    saw_telegraph = False
    saw_vulnerable = False
    moved = False
    damaged_once = False
    last_pos = b.pos.copy()
    for _ in range(60 * 22):
        sc.player.invuln = 99
        b.update(1 / 60, sc)
        states.add(b.state)
        if b.state == "telegraph" and b.telegraph_line:
            saw_telegraph = True
            if b.attack_kind:
                kinds.add(b.attack_kind)
        if b.state == "attack" and b.attack_kind:
            kinds.add(b.attack_kind)
        if b.vulnerable:
            saw_vulnerable = True
            if not damaged_once:
                damaged_once = True
                _invuln_off(b)
                hp = b.hp
                b.damage(1, sc)
                assert b.hp < hp
        if (b.pos - last_pos).length() > 5.0:
            moved = True
            last_pos = b.pos.copy()
        if b.defeated:
            break
    assert saw_telegraph and saw_vulnerable and moved
    assert {"direct", "arc", "segments"} & kinds
    assert "spiral" not in kinds  # spiral is reserved for the final fight
    assert sc.live_boss_adds() >= 1
    assert sc.live_boss_adds() <= bosses.LEVIATHAN_MODES["first"]["minion_cap"]
    # Finishing the first meeting: he is not killed.
    _invuln_off(b)
    b.vulnerable = True
    b.targetable = True
    b.damage(b.hp + 10, sc)
    assert b.alive is True
    assert b.retreated is True and b.wounded is True
    assert sc.boss_cleared and sc.state == "cleared"
    assert sc.last_boss is b
    sc.draw(app.canvas)


def test_leviathan_final_has_three_phases_and_never_dies(app) -> None:
    sc = _scene(app, 26)
    b = sc.debug_spawn_boss("leviathan_final")
    assert b.mode == "final" and b.phases == 3
    assert b.max_hp > bosses.LEVIATHAN_MODES["first"]["max_hp"]
    assert len(b.body) == bosses.LEVIATHAN_MODES["final"]["segments"]
    assert sc.growths == [] and sc.covers == [] and sc.hazard_structures == []
    assert sc.anomaly_field.is_empty()
    assert "spiral" in bosses.LEVIATHAN_MODES["final"]["cycle"]
    base_speed = b.speed_mult
    base_window = b.window_mult
    # Phase 2.
    _invuln_off(b)
    b.vulnerable = True
    b.targetable = True
    b.damage(b.max_hp * 0.40, sc)
    assert b.phase == 2
    assert b.speed_mult > base_speed
    assert b.window_mult < base_window
    sc.draw(app.canvas)
    # Phase 3.
    _invuln_off(b)
    b.vulnerable = True
    b.targetable = True
    b.damage(b.hp - b.max_hp * 0.25, sc)
    assert b.phase == 3
    assert b.speed_mult > base_speed
    assert b.window_mult < base_window
    sc.draw(app.canvas)
    # On depletion he is wounded, stays alive and retreats.
    _invuln_off(b)
    b.vulnerable = True
    b.targetable = True
    b.damage(b.hp + 10, sc)
    assert b.hp == 0.0
    assert b.alive is True
    assert b.wounded is True
    assert b.retreated is True
    assert b.defeated is True
    assert sc.boss_cleared and sc.state == "cleared"
    assert sc.last_boss is b
    sc.draw(app.canvas)


def test_leviathan_final_cycles_include_spiral_and_series(app) -> None:
    sc = _scene(app, 26)
    b = sc.debug_spawn_boss("leviathan_final")
    sc.player.invuln = 99
    kinds = set()
    for _ in range(60 * 40):
        b.update(1 / 60, sc)
        if b.attack_kind:
            kinds.add(b.attack_kind)
        if b.defeated:
            break
    assert {"direct", "arc", "spiral", "segments", "series"} <= kinds


def test_leviathan_repeat_run_has_clean_state(app) -> None:
    first = _scene(app, 26)
    b1 = first.debug_spawn_boss("leviathan_final")
    _invuln_off(b1)
    b1.vulnerable = True
    b1.targetable = True
    b1.damage(b1.hp + 10, first)
    assert first.state == "cleared"
    second = _scene(app, 26)
    assert second.kills == 0 and second.score == 0 and second.enemies == []
    b2 = second.debug_spawn_boss("leviathan_final")
    assert b2.phase == 1 and b2.hp == b2.max_hp and not b2.wounded
    assert second.arena_bounds == ARENA_BOUNDS


# ---------------------------------------------------------------------------
# Finale narrative and scene
# ---------------------------------------------------------------------------

def test_finale_has_all_required_beats_and_protects_the_secret() -> None:
    beats = story2.FINAL_BEATS
    assert beats == ("wounded", "alive", "retreat", "beacon_gaze",
                     "beacon_activity", "sova_breach", "voice", "silhouettes",
                     "radar", "treasure", "chapter3")
    assert [line.shot for line in story2.FINAL_LINES] == list(beats)
    text = "\n".join(line.text for line in story2.FINAL_LINES)
    # 1-10: wound, alive, retreat, gaze, beacon activity, SOVA breach, voice,
    # silhouettes, radar overload, treasure naming.
    assert "РАНЕН" in text and "ЖИВ" in text
    assert "УХОЖУ" in text
    assert "СМОТРИТ НА МАЯК" in text
    assert "ВНУТРИ МАЯКА АКТИВНОСТЬ" in text
    assert "ПРОТОКОЛ 7-Б" in text and "НЕ СБОЙ" in text
    assert "БЕЗ ЗВУКА" in text
    assert "СИЛУЭТЫ" in text
    assert "РАДАР ПЕРЕГРУЖЕН" in text
    assert "СОКРОВИЩЕ" in text
    assert "ГЛАВА 3" not in text  # chapter 3 is the UI milestone, not lore
    # SOVA is never painted as an obvious villain; the Leader's claim is not
    # explained or defined by the script.
    assert "ЗЛОДЕЙ" not in text
    assert "ЯДРО МАЯКА" not in text and "ИСТОЧНИК СИЛЫ" not in text
    assert "ЭТО МОЁ СОКРОВИЩЕ" in text


def test_finale_scene_renders_every_beat_and_finishes_once(app) -> None:
    calls = []
    scene = FinaleScene(app, on_done=lambda: calls.append(1))
    app.scene = scene
    scene.on_enter()
    for i, line in enumerate(story2.FINAL_LINES):
        scene.index = i
        scene._cue_current()
        scene.revealed = float(len(line.text))
        scene.draw(app.canvas)
        assert scene.stage == line.shot
    scene.index = len(story2.FINAL_LINES) - 1
    scene.revealed = 0
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
    assert scene.revealed == len(scene.line.text)  # first press reveals
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
    assert calls == [1]
    assert scene.done
    scene.finish()
    assert calls == [1]
    assert set(scene.beats_seen) == set(story2.FINAL_BEATS)


def test_finale_escape_skips_and_scene_auto_advances(app) -> None:
    calls = []
    scene = FinaleScene(app, on_done=lambda: calls.append(1))
    app.scene = scene
    scene.on_enter()
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert calls == [1] and scene.done
    calls.clear()
    scene2 = FinaleScene(app, on_done=lambda: calls.append(2))
    scene2.revealed = len(scene2.line.text)
    scene2.line_t = 20.0
    scene2.update(0.01)
    assert scene2.index == 1
