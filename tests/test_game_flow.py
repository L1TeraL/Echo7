from __future__ import annotations

import pygame

from conftest import SilentAudio, advance
from game import app as app_mod
from game import save as save_mod
from game import scenes, settings as S, story
from game.entities import Shepherd
from game.scenes import PlayScene
from game.waves import LEVEL_BY_INDEX


def _finish_current_dialogue(app) -> None:
    assert isinstance(app.scene, scenes.DialogueScene)
    app.scene.finish()


def test_new_game_flows_from_dialogue_to_gameplay(app) -> None:
    assert isinstance(app.scene, scenes.TitleScene)
    app.new_game()
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.DialogueScene)
    assert app.scene.lines == story.PROLOGUE
    _finish_current_dialogue(app)
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.DialogueScene)
    assert app.scene.lines == story.INTROS[1]
    _finish_current_dialogue(app)
    advance(app, 0.5)
    assert isinstance(app.scene, PlayScene)
    assert app.scene.level.index == 1


def test_clearing_a_watch_unlocks_the_next_one(app) -> None:
    app.start_watch(1, intro=False)
    advance(app, 0.5)
    scene = app.scene
    assert isinstance(scene, PlayScene)
    scene.state = "play"
    scene.spawner.stopped = True
    scene.meteors.clear()
    scene.enemies.clear()
    scene.update(1 / 60)
    assert scene.state == "cleared"
    advance(app, 2.4)
    assert app.progress["unlocked"] >= 2
    assert app.stats.watch == 1
    assert app.stats.score == scene.score
    assert isinstance(app.scene, scenes.DialogueScene)


def test_clearing_watch_six_opens_the_original_arc(app) -> None:
    app.start_watch(6, intro=False)
    advance(app, 0.5)
    scene = app.scene
    assert isinstance(scene, PlayScene)
    scene.state = "play"
    scene.spawner.stopped = True
    scene.meteors.clear()
    scene.enemies.clear()
    scene.update(1 / 60)
    advance(app, 2.4)
    assert isinstance(app.scene, scenes.DialogueScene)
    assert app.scene.lines == story.OUTROS[6]
    _finish_current_dialogue(app)
    advance(app, 0.5)
    from game import intermission
    assert isinstance(app.scene, intermission.IntermissionScene)
    assert app.scene.watch == 6
    app.scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.DialogueScene)
    assert app.scene.lines == story.INTROS[7]
    assert "ВАХТА 7" in app.scene.title


def test_all_twelve_watches_have_narrative(app) -> None:
    for index in range(1, S.WATCH_COUNT + 1):
        assert story.WATCH_NAMES[index]
        assert story.WATCH_TAGLINES[index]
        assert story.INTROS[index]
    for index in range(1, S.WATCH_COUNT):
        assert story.OUTROS[index]
    assert S.WATCH_COUNT not in story.OUTROS


def test_boss_releases_three_memory_shards(app) -> None:
    scene = PlayScene(app, LEVEL_BY_INDEX[9])
    app.scene = scene
    scene.state = "play"
    scene.spawner.time = LEVEL_BY_INDEX[9].boss_at - 0.05
    scene.update(1 / 60)
    scene.update(0.1)
    assert scene.boss is not None
    assert scene.state == "boss_intro"
    boss = scene.boss
    # Boss is invulnerable while the intro and arena transition play.
    boss.damage(999, scene)
    assert boss.alive and scene.shards == 0
    scene.finish_boss_intro()
    assert scene.state == "arena_enter"
    assert scene.arena.active
    boss.damage(999, scene)
    assert boss.alive and scene.shards == 0
    for _ in range(180):
        scene.update(1 / 60)
        if scene.state == "play":
            break
    assert scene.state == "play"
    assert scene.arena.active
    boss.damage(999, scene)
    assert scene.shards == 3
    assert scene.state == "boss_dying"
    for _ in range(240):
        scene.update(1 / 60)
        if scene.state == "done":
            break
    assert scene.state in ("cleared", "done")


def test_failing_the_final_watch_gives_the_silence_ending(app) -> None:
    app.current_watch = S.WATCH_COUNT
    app.game_over("colony", {"watch": S.WATCH_COUNT, "score": 900, "kills": 7, "shards": 2, "best_combo": 2})
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.DialogueScene)
    assert "ТИШИНА" in app.scene.title
    _finish_current_dialogue(app)
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.EpilogueScene)
    assert app.scene.kind == "silence"
    assert "silence" in app.progress["endings"]


def test_true_ending_needs_collected_shards(app) -> None:
    app.stats.shards = S.TRUE_ENDING_SHARDS
    app.stats.score = 4242
    app.show_ending()
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.DialogueScene)
    assert "СВЕТ" in app.scene.title
    _finish_current_dialogue(app)
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.EpilogueScene)
    assert app.scene.kind == "true"
    assert "true" in app.progress["endings"]

    app.stats.shards = S.TRUE_ENDING_SHARDS - 1
    app.show_ending()
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.DialogueScene)
    assert "ДОЛГ" in app.scene.title


def test_game_over_before_the_final_watch_shows_the_retry_screen(app) -> None:
    app.current_watch = 4
    app.game_over("hull", {"watch": 4, "score": 500, "kills": 3, "shards": 1, "best_combo": 2})
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.GameOverScene)
    assert app.scene.reason == "hull"
    assert app.progress["best_score"] >= 500


def test_credits_scene_scrolls_and_finishes(app) -> None:
    app.stats.score = 777
    app.show_credits()
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.CreditsScene)
    app.scene.draw(app.canvas)
    for _ in range(120):
        if app.scene.finished:
            break
        app.scene.update(1.0)
    assert app.scene.finished
    app.scene.draw(app.canvas)
    app.scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.TitleScene)


def test_title_scene_renders_without_errors(app) -> None:
    app.scene.t = 1.5
    app.draw()
    app.present()
    assert app.canvas.get_size() == (S.WIDTH, S.HEIGHT)


class _FakeEnemy:
    def __init__(self) -> None:
        self.pos = pygame.Vector2(100, 100)
        self.score = 10

    def drop(self, ctx) -> None:
        pass


def test_late_watch_guarantees_a_triple_drop(app) -> None:
    scene = PlayScene(app, LEVEL_BY_INDEX[10])
    scene.state = "play"
    for _ in range(S.TRIPLE_PITY_KILLS):
        scene.kill_enemy(_FakeEnemy())
    triples = [p for p in scene.pickups if p.kind == "triple"]
    assert len(triples) == 1
    scene.kill_enemy(_FakeEnemy())
    assert sum(1 for p in scene.pickups if p.kind == "triple") == 1

    # If the guaranteed drop was missed (fell off screen), the next kill
    # offers another one instead of silently losing the pity reward.
    scene.pickups.clear()
    scene.kill_enemy(_FakeEnemy())
    assert sum(1 for p in scene.pickups if p.kind == "triple") == 1


def test_enemy_bullets_are_capped_on_a_crowded_watch(app) -> None:
    scene = PlayScene(app, LEVEL_BY_INDEX[12])
    for _ in range(S.MAX_ENEMY_BULLETS * 3):
        scene.enemy_bullet(100, 100, 0, 40)
    hostile = sum(1 for b in scene.bullets if not b.friendly)
    assert hostile == S.MAX_ENEMY_BULLETS


def test_every_playable_watch_constructs(app) -> None:
    for index in range(1, S.WATCH_COUNT + 1):
        scene = PlayScene(app, LEVEL_BY_INDEX[index])
        scene.draw(app.canvas)
        assert scene.level.index == index
        assert scene.player.max_hull == LEVEL_BY_INDEX[index].player_hull
        assert scene.player.hull == scene.player.max_hull


def test_every_watch_renders_in_active_play(app) -> None:
    for index in range(1, S.WATCH_COUNT + 1):
        scene = PlayScene(app, LEVEL_BY_INDEX[index])
        app.scene = scene
        scene.state = "play"
        scene.state_t = 2.0
        scene.update(1 / 60)
        scene.draw(app.canvas)
        app.present()
        assert app.canvas.get_size() == (S.WIDTH, S.HEIGHT)
        assert app.window.get_size() == (S.WIDTH, S.HEIGHT)


def test_title_help_screen_renders(app) -> None:
    scene = app.scene
    assert isinstance(scene, scenes.TitleScene)
    scene.help_open = True
    scene.draw(app.canvas)
    app.present()
    assert app.canvas.get_size() == (S.WIDTH, S.HEIGHT)


def test_final_boss_is_tougher_with_arena_hitbox(app) -> None:
    assert 400 <= Shepherd.max_hp <= 420
    # Arena-scale Shepherd: 36 px hitbox for the ~0.82 visual scale.
    assert 34 <= Shepherd.radius <= 38


def test_boss_spawn_opens_a_cutscene_before_the_fight(app) -> None:
    scene = PlayScene(app, LEVEL_BY_INDEX[12])
    app.scene = scene
    scene.state = "play"
    scene.spawner.time = LEVEL_BY_INDEX[12].boss_at - 0.01
    scene.update(1 / 60)
    assert scene.state == "boss_intro"
    assert scene.boss is not None
    assert scene.boss_intro_lines == story.BOSS_INTROS["shepherd"]
    # Space skips typing, then advances to the arena transition first.
    for _ in range(20):
        scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
        scene.update(0.05)
        if scene.state == "arena_enter":
            break
    assert scene.state == "arena_enter"
    assert scene.arena.active
    for _ in range(180):
        scene.update(1 / 60)
        if scene.state == "play":
            break
    assert scene.state == "play"
    assert scene.arena.active
    assert scene.boss_warn > 0
    assert scene.arena.grace > 0


def test_boss_defeat_plays_a_cutscene_before_the_watch_outro(app) -> None:
    scene = PlayScene(app, LEVEL_BY_INDEX[9])
    app.current_watch = 9
    scene.state = "play"
    scene.spawner.boss_spawned = True
    scene.boss = None
    scene.boss_cleared = True
    app.finish_watch(scene)
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.CutsceneScene)
    assert app.scene.lines == story.BOSS_OUTROS["harvester"]
    _finish_current_dialogue(app)
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.CutsceneScene)
    assert app.scene.lines == story.OUTROS[9]


def test_cutscenes_use_distinct_backdrops(app) -> None:
    for index in range(1, S.WATCH_COUNT + 1):
        scene = scenes.CutsceneScene(
            app, story.INTROS[index], lambda: None,
            title=f"ВАХТА {index}", shot=story.INTRO_SHOTS[index],
        )
        scene.revealed = 999
        scene.draw(app.canvas)
        assert scene.stage == story.INTRO_SHOTS[index]
    for kind in ("true", "duty", "silence"):
        info = story.ENDING_INFO[kind]
        scene = scenes.CutsceneScene(app, info["lines"], lambda: None, shot=info["shot"])
        scene.revealed = 999
        scene.draw(app.canvas)
        assert scene.stage == info["shot"]


# ---------------------------------------------------------------------------
# Campaign progression edge cases
# ---------------------------------------------------------------------------


def test_new_game_resets_the_campaign_to_watch_one(app) -> None:
    app.progress.update({
        "unlocked": 12,
        "days_done": [1, 2, 3],
        "day_choices": {"1": "sensors", "2": "registry", "3": "beacon"},
    })
    app.new_game()
    assert app.progress["unlocked"] == 1
    assert app.progress["days_done"] == []
    assert app.progress["day_choices"] == {}
    assert app.current_watch == 1


def test_new_game_keeps_best_scores_and_endings(app) -> None:
    app.progress.update({"unlocked": 12, "best_score": 30595, "endings": ["true"]})
    app.new_game()
    assert app.progress["best_score"] == 30595
    assert app.progress["endings"] == ["true"]


def test_continue_from_watch_three_stays_at_watch_three(app) -> None:
    app.progress["unlocked"] = 3
    app.progress["days_done"] = []
    app.continue_game()
    advance(app, 0.5)
    assert app.current_watch == 3
    assert isinstance(app.scene, scenes.DialogueScene)
    assert app.scene.lines == story.INTROS[3]


def test_menu_hides_continue_on_a_fresh_save(app) -> None:
    app.progress["unlocked"] = 1
    scene = scenes.TitleScene(app)
    assert "ПРОДОЛЖИТЬ ВАХТУ" not in scene.options
    app.progress["unlocked"] = 2
    scene.rebuild_options()
    assert scene.options[0] == "ПРОДОЛЖИТЬ ВАХТУ"


def test_app_can_use_a_throwaway_save_path(tmp_path, monkeypatch) -> None:
    """Headless runs must not overwrite the player's real save file."""
    monkeypatch.setattr(app_mod, "Audio", SilentAudio)
    path = tmp_path / "headless.json"
    other = app_mod.App(scale=1, headless=True, save_path=str(path))
    other.start_watch(1, intro=False)
    assert path.exists()
    assert save_mod.load(str(path))["unlocked"] == 1
    pygame.quit()


def test_campaign_steps_never_skip_a_watch(app, monkeypatch) -> None:
    calls: list[tuple] = []
    monkeypatch.setattr(app, "start_watch", lambda index, intro=True: calls.append(("watch", index)))
    monkeypatch.setattr(
        app, "start_day",
        lambda day, next_watch, briefing=True: calls.append(("day", day, next_watch)),
    )
    for watch in range(1, S.WATCH_COUNT):
        app.progress["days_done"] = []
        calls.clear()
        app._continue_between_watches(watch)
        assert calls, watch
        kind = calls[0][0]
        target = calls[0][1] if kind == "watch" else calls[0][2]
        assert target == watch + 1, (watch, calls)
    calls.clear()
    app._after_watch(S.WATCH_COUNT - 1)
    assert calls == []  # watch 12 goes to an ending, not watch 13
    app.show_ending = lambda kind=None: calls.append(("ending", kind))
    calls.clear()
    app._after_watch(S.WATCH_COUNT)
    assert calls == [("ending", None)]


def test_intermission_appears_after_outro_and_test_run_skips_it(app, monkeypatch) -> None:
    from game import intermission

    app.start_watch(1, intro=False)
    advance(app, 0.5)
    app._after_outro(1)
    advance(app, 0.5)
    assert isinstance(app.scene, intermission.IntermissionScene)
    assert app.scene.watch == 1

    # F2 test runs skip the screen and use the old direct transition.
    calls: list[tuple] = []
    monkeypatch.setattr(app, "start_watch", lambda index, intro=True: calls.append(("watch", index)))
    app.test_run = True
    app._after_outro(1)
    assert calls == [("watch", 2)]


# ---------------------------------------------------------------------------
# Sparks, workshop save and "new game" confirmation (FR-1/FR-2)
# ---------------------------------------------------------------------------

def test_spark_rewards_for_meteors_enemies_elites_fragments_and_bosses(app) -> None:
    from types import SimpleNamespace

    from game.entities import Harvester, Meteor, make_enemy

    scene = PlayScene(app, LEVEL_BY_INDEX[1])
    app.scene = scene
    scene.state = "play"
    scene.spawner.stopped = True

    for size, reward in (("small", 1), ("medium", 2), ("large", 4)):
        scene.meteors.clear()
        before = scene.sparks
        scene.kill_meteor(Meteor(120, size))
        assert scene.sparks == before + reward
    scene.meteors.clear()

    for kind, reward in (("seeker", 2), ("herald", 4), ("ram", 3)):
        before = scene.sparks
        scene.kill_enemy(make_enemy(kind, 120, 1.0))
        assert scene.sparks == before + reward

    before = scene.sparks
    elite = make_enemy("seeker", 120, 1.0)
    elite.elite = "armored"
    scene.kill_enemy(elite)
    assert scene.sparks == before + 5

    before = scene.sparks
    fragment = SimpleNamespace(
        pos=pygame.Vector2(120, 120), kind="fragment", elite=None, score=10,
        drop=lambda ctx: None,
    )
    scene.kill_enemy(fragment)
    assert scene.sparks == before + 1

    before = scene.sparks
    harvester = Harvester()
    scene.boss = harvester
    scene.boss_defeated(harvester)
    assert scene.sparks == before + 60
    scene.boss_defeated(harvester)
    assert scene.sparks == before + 60

    scene2 = PlayScene(app, LEVEL_BY_INDEX[1])
    app.scene = scene2
    scene2.state = "play"
    before = scene2.sparks
    shepherd = Shepherd()
    scene2.boss = shepherd
    scene2.boss_defeated(shepherd)
    assert scene2.sparks == before + 100


def test_clearing_watch_awards_bonus_once_and_banks_exactly_once(app) -> None:
    app.start_watch(1, intro=False)
    advance(app, 0.5)
    scene = app.scene
    assert isinstance(scene, PlayScene)
    scene.state = "play"
    scene.spawner.stopped = True
    scene.meteors.clear()
    scene.enemies.clear()
    scene.update(1 / 60)
    assert scene.state == "cleared"
    assert scene.sparks == 12
    assert scene.snapshot()["sparks"] == 12
    scene.update(1 / 60)
    assert scene.sparks == 12  # the clear bonus is not paid twice

    assert app.progress["sparks"] == 0
    app.finish_watch(scene)
    assert app.progress["sparks"] == 12
    app.finish_watch(scene)
    assert app.progress["sparks"] == 12
    assert save_mod.load(app.save_path)["sparks"] == 12


def test_losing_or_quitting_does_not_bank_provisional_sparks(app) -> None:
    scene = PlayScene(app, LEVEL_BY_INDEX[1])
    app.scene = scene
    app.current_watch = 1
    scene.state = "play"
    scene.sparks = 27
    snapshot = scene.snapshot()
    assert snapshot["sparks"] == 27
    app.game_over("hull", snapshot)
    assert app.progress["sparks"] == 0
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.GameOverScene)
    app.scene.draw(app.canvas)
    app.quit_to_menu()
    assert app.progress["sparks"] == 0


def test_f2_test_runs_do_not_bank_sparks(app) -> None:
    from game import level_select

    app.progress["sparks"] = 40
    app.go(lambda: level_select.LevelSelectScene(app), fade=False)
    selector = app.scene
    assert isinstance(selector, level_select.LevelSelectScene)
    selector.selected = 0  # watch 1
    selector.jump()
    assert app.test_run is True
    assert isinstance(app.scene, PlayScene)
    scene = app.scene
    scene.state = "play"
    scene.sparks = 15
    app.finish_watch(scene)
    assert app.progress["sparks"] == 40

    # Transitions remain isolated until practice explicitly ends.
    app.start_watch(1, intro=False)
    assert app.test_run is True
    app.quit_to_menu()
    assert app.test_run is False
    assert app.progress["sparks"] == 40


def test_new_game_confirmation_cancel_and_reset(app) -> None:
    app.progress.update({
        "sparks": 75,
        "owned_weapons": ["impulse", "fan"],
        "active_weapon": "fan",
        "ship_upgrades": {"armor": 1, "engine": 0, "shield": 0, "weapon": 0},
        "best_score": 5555,
        "endings": ["duty"],
        "unlocked": 6,
    })
    app.save_path  # fixture uses a temporary path
    title = scenes.TitleScene(app)
    app.scene = title
    title.selected = title.options.index("НОВАЯ ИГРА")

    title.activate()
    assert title.confirm_new_game is True
    title.draw(app.canvas)

    # Default is cancel: Enter keeps all workshop progress and the campaign.
    title.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert title.confirm_new_game is False
    assert app.progress["sparks"] == 75
    assert app.progress["owned_weapons"] == ["impulse", "fan"]
    assert app.progress["unlocked"] == 6

    # Right/Enter chooses reset.
    title.activate()
    title.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT))
    title.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert title.confirm_new_game is False
    assert app.progress["sparks"] == 0
    assert app.progress["owned_weapons"] == ["impulse"]
    assert app.progress["active_weapon"] == "impulse"
    assert app.progress["ship_upgrades"] == {
        "armor": 0, "engine": 0, "shield": 0, "weapon": 0,
    }
    assert app.progress["station_upgrades"] == {"oxygen": 0, "manipulator": 0, "circuit": 0}
    assert app.progress["unlocked"] == 1
    assert app.progress["best_score"] == 5555
    assert app.progress["endings"] == ["duty"]
    assert save_mod.load(app.save_path)["sparks"] == 0


def test_new_game_without_workshop_progress_skips_confirmation(app) -> None:
    title = scenes.TitleScene(app)
    app.scene = title
    title.selected = title.options.index("НОВАЯ ИГРА")
    title.activate()
    assert title.confirm_new_game is False
    advance(app, 0.5)
    assert isinstance(app.scene, scenes.DialogueScene)


def test_title_and_play_hud_draw_sparks_without_errors(app) -> None:
    app.progress["sparks"] = 123
    title = scenes.TitleScene(app)
    app.scene = title
    title.draw(app.canvas)
    title.confirm_new_game = True
    title.draw(app.canvas)

    app.start_watch(1, intro=False)
    advance(app, 0.5)
    scene = app.scene
    scene.sparks = 7
    scene.draw(app.canvas)
    scene.state = "cleared"
    scene.draw(app.canvas)
