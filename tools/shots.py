"""Headless screenshot generator for visual review.

Usage: .venv/bin/python echo7/tools/shots.py [outdir]
"""
from __future__ import annotations

import math
import os
import sys
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
# Screenshots must be reproducible and must never touch the player's save.
os.environ.setdefault("ECHO7_DATA_DIR", tempfile.mkdtemp(prefix="echo7-shots-"))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from game import app as app_mod  # noqa: E402
from game import art, scenes, settings as S, story  # noqa: E402
from game import font, level_select, station, workshop  # noqa: E402
from game.entities import Bullet, Harvester, Herald, Meteor, Pickup, Ram, Seeker, Shepherd  # noqa: E402
from game.waves import LEVEL_BY_INDEX  # noqa: E402


def prepare_app() -> app_mod.App:
    app = app_mod.App(scale=1, headless=True)
    app.audio.muted = True
    return app


def save(app, out, name, scale=3):
    path = os.path.join(out, name)
    # Transient RGB-split pulses are a live-play effect; screenshots are taken
    # in a steady frame so HUD text and sprites stay clean.
    fx = getattr(app.scene, "fx", None)
    if fx is not None:
        fx.chroma = 0.0
    app.scene.draw(app.canvas)
    app._postprocess()
    big = pygame.transform.scale(app.canvas, (S.WIDTH * scale, S.HEIGHT * scale))
    pygame.image.save(big, path)
    print("saved", path)


def shot_title(app, out):
    app.scene = scenes.TitleScene(app)
    app.scene.on_enter()
    app.scene.t = 3.2
    app.scene.selected = 0
    app.scene.update(0.016)
    save(app, out, "title.png")


def shot_help(app, out):
    app.scene = scenes.TitleScene(app)
    app.scene.on_enter()
    app.scene.help_open = True
    app.scene.t = 1.0
    save(app, out, "help.png")


def shot_title_settings(app, out):
    scene = scenes.TitleScene(app)
    app.scene = scene
    scene.on_enter()
    scene.settings_open = True
    scene.settings_index = 1
    scene.t = 1.0
    save(app, out, "settings.png")


def shot_dialogue(app, out):
    scene = scenes.DialogueScene(app, story.PROLOGUE, lambda: None, title="ПРОЛОГ", subtitle="ЭХО-7")
    scene.on_enter()
    scene.index = 1
    scene.revealed = 999
    scene.t = 2.0
    app.scene = scene
    save(app, out, "dialogue.png")


def shot_cutscene(app, out):
    scene = scenes.CutsceneScene(
        app, story.PROLOGUE, lambda: None,
        title="ПРОЛОГ", subtitle="ЭХО-7", shot="launch",
    )
    scene.on_enter()
    scene.index = 6
    scene.revealed = 999
    scene.t = 3.2
    for _ in range(20):
        scene.update(1 / 60)
    scene.revealed = 999
    app.scene = scene
    save(app, out, "cutscene.png")


def shot_cutscene_stage(app, out, name, shot, title, subtitle, line_index=1):
    scene = scenes.CutsceneScene(
        app, story.PROLOGUE, lambda: None,
        title=title, subtitle=subtitle, shot=shot,
    )
    scene.on_enter()
    # Let the entrance flash and sparks settle so the shot is captured in its
    # steady state, matching a real cutscene a moment after it opens.
    for _ in range(20):
        scene.update(1 / 60)
    scene.index = line_index
    scene.revealed = 999
    scene.t = 3.0
    scene.fx.flash = 0.0
    app.scene = scene
    save(app, out, name)


def shot_boss_intro(app, out):
    scene = scenes.PlayScene(app, LEVEL_BY_INDEX[12])
    populate_play(scene, watch=12, boss="shepherd", frame_time=20.0)
    scene.state = "boss_intro"
    scene.state_t = 0.4
    scene.boss_intro_lines = story.BOSS_INTROS["shepherd"]
    scene.boss_intro_index = 1
    scene.boss_intro_reveal = 999
    scene.boss.pos.update(S.WIDTH / 2, 123)
    app.scene = scene
    save(app, out, "boss_intro.png")


def _aim_scene(scene, target) -> pygame.Vector2:
    """Mock the cursor in canvas space and point the ship at it for shots."""
    tx, ty = float(target[0]), float(target[1])
    scene.app.mouse_canvas = lambda clamp=False, _p=(tx, ty): _p if clamp else _p
    aim = scene.aim_vector()
    player = scene.player
    player.aim = aim.copy()
    limit = math.radians(S.PLAYER_AIM_TILT_DEG)
    player.nose_tilt = max(-limit, min(limit, math.asin(max(-1.0, min(1.0, aim.x)))))
    return aim


def populate_play(scene, watch=2, boss=None, frame_time=8.0, aim_target=None):
    scene.state = "play"
    scene.state_t = 3.0
    scene.t = frame_time
    scene.player.pos.update(296, 284)
    scene.player.shield = 1
    scene.player.hull = 76
    scene.colony_hull = 71
    scene.score = 18420
    scene.shards = 3
    scene.combo = 17
    scene.combo_t = 1.9
    scene.best_combo = 3
    scene.radio_line = ("ВЕСТНИКИ НА ПОДХОДЕ. ОНИ СМОТРЯТ НА ТЕБЯ.", "sova")
    scene.radio_t = 3.0
    scene.spawner.time = 20.0
    for x, y, size in [
        (64, 62, "medium"), (146, 28, "small"), (236, 72, "large"),
        (430, 38, "medium"), (552, 74, "small"),
    ]:
        m = Meteor(x, size, speed=40, drift=0)
        m.pos.y = y
        scene.meteors.append(m)
    seeker = Seeker(112, y=122)
    seeker.pos.y = 122
    herald = Herald(408, y=76)
    herald.pos.y = 76
    ram = Ram(548, y=34)
    ram.pos.y = 42
    ram.state = "aim"
    ram.windup = 1.0
    ram.target.update(296, 284)
    scene.enemies = [seeker, herald, ram]
    aim = _aim_scene(scene, aim_target) if aim_target is not None else pygame.Vector2(0, -1)
    if aim_target is None:
        scene.app.mouse_canvas = lambda clamp=False: None
        scene.player.aim = aim.copy()
        scene.player.nose_tilt = 0.0
    # A cone of friendly bolts along the aim (or classic vertical fire).
    for dist, spread in ((44, 0.0), (66, 0.11), (66, -0.11), (88, 0.0)):
        d = aim.rotate(math.degrees(spread))
        pos = scene.player.pos + aim * dist
        scene.bullets.append(Bullet(pos.x, pos.y, d.x * S.BULLET_SPEED, d.y * S.BULLET_SPEED))
    scene.bullets.append(Bullet(118, 196, 60, 120, friendly=False, radius=2))
    scene.bullets.append(Bullet(520, 146, -40, 130, friendly=False, radius=2))
    p1 = Pickup(124, 236, "repair")
    p2 = Pickup(278, 196, "shield")
    p3 = Pickup(504, 228, "shard")
    scene.pickups = [p1, p2, p3]
    if boss == "harvester":
        b = Harvester()
        b.entering = False
        b.pos.update(S.WIDTH / 2, 74)
        b.hp = 64
        scene.boss = b
        scene.spawner.boss_spawned = True
        scene.boss_warn = 0.0
        scene.radio_line = ("ОН ЗЛИТСЯ. ЯДРО ОТКРЫТО.", "sova")
    elif boss == "shepherd":
        b = Shepherd()
        b.entering = False
        b.pos.update(S.WIDTH / 2 + 12, 84)
        b.phase = 2
        b.hp = int(b.max_hp * 0.55)
        scene.boss = b
        scene.spawner.boss_spawned = True
        scene.boss_warn = 0.0
        from game.entities import BeamHazard

        scene.hazards = [BeamHazard(160, warn=0, active=2.0), BeamHazard(488, warn=0.5, active=2.0)]
        scene.radio_line = ("ОН ОТКРЫВАЕТСЯ. БЕРЕГИСЬ ЛУЧЕЙ.", "sova")
    scene.fx.explosion(360, 132, S.AMBER, 1.2, 0.35)
    scene.fx.spark(300, 164, S.CYAN, 8, 60, 0.4, 1)
    scene.fx.floater(424, 150, "+135", S.AMBER, 0.9, 1)
    # Screenshots capture a calm steady frame: no transient chromatic pulse
    # and the HUD score odometer already settled on the real value.
    scene.fx.chroma = 0.0
    scene.score_shown = float(scene.score)
    scene.fx.shake.add(0.28)
    scene.t = frame_time


def shot_play(app, out):
    scene = scenes.PlayScene(app, LEVEL_BY_INDEX[8])
    populate_play(scene, watch=8, aim_target=(556, 148))
    app.scene = scene
    save(app, out, "gameplay.png")


def shot_boss(app, out):
    scene = scenes.PlayScene(app, LEVEL_BY_INDEX[9])
    populate_play(scene, watch=9, boss="harvester", frame_time=12.0, aim_target=(452, 132))
    app.scene = scene
    save(app, out, "boss_harvester.png")


def shot_final(app, out):
    scene = scenes.PlayScene(app, LEVEL_BY_INDEX[12])
    populate_play(scene, watch=12, boss="shepherd", frame_time=20.0, aim_target=(468, 144))
    app.scene = scene
    save(app, out, "boss_shepherd.png")


def shot_station_briefing(app, out):
    scene = station.DayShiftScene(app, 1, 5, briefing=True)
    app.scene = scene
    scene.briefing_index = 1
    scene.briefing_reveal = 999
    scene.t = 2.0
    save(app, out, "station_briefing.png")


def shot_station(app, out):
    scene = station.DayShiftScene(app, 1, 5, briefing=False)
    app.scene = scene
    kit = next(t for t in scene.tasks if t.kind == "kit")
    kit.done = True
    kit.progress = kit.need
    scene.has_kit = True
    panels = [t for t in scene.tasks if t.kind == "panel"]
    panels[0].done = True
    panels[0].progress = panels[0].need
    panels[1].progress = 0.9
    scene.player.pos.update(267, 193)
    for _ in range(40):
        scene.update(1 / 60)
    scene.radio_line = ("ПАНЕЛИ ПОД ПЕПЛОМ. НАЖМИ E ДЛЯ БЛИЖНЕГО РЕМОНТА.", "sova")
    scene.radio_t = 5.0
    scene.t = 2.4
    save(app, out, "station.png")


def shot_station_weld(app, out):
    scene = station.DayShiftScene(app, 2, 9, briefing=False)
    app.scene = scene
    kit = next(t for t in scene.tasks if t.kind == "kit")
    kit.done = True
    scene.has_kit = True
    crack = next(t for t in scene.tasks if t.kind == "crack")
    scene.player.pos.update(crack.x, crack.y)
    scene.interact()
    focus = scene.focus
    focus.intro = 1.0
    focus.t = 1.0
    focus.heat = 61.0
    focus.holding = True
    focus.welding = True
    for index in range(5):
        focus.values[index] = 1.0
    focus.values[5] = 0.65
    ax, ay = focus.points[6]
    focus.cursor.update(ax, ay - 2)
    for _ in range(10):
        scene.fx.update(1 / 60)
    scene.t = 2.0
    save(app, out, "station_weld.png")


def shot_station_panel(app, out):
    scene = station.DayShiftScene(app, 1, 5, briefing=False)
    app.scene = scene
    panel = next(t for t in scene.tasks if t.kind == "panel")
    scene.player.pos.update(panel.x, panel.y)
    scene.interact()
    focus = scene.focus
    focus.intro = 1.0
    focus.t = 1.0
    focus.holding = True
    focus.cleaning = True
    for blob in focus.blobs[:6]:
        blob["clean"] = 1.0
    focus.blobs[6]["clean"] = 0.55
    focus.blobs[7]["clean"] = 0.25
    focus.cursor.update(focus.blobs[7]["x"], focus.blobs[7]["y"])
    for _ in range(10):
        scene.fx.update(1 / 60)
    scene.t = 2.0
    save(app, out, "station_panel.png")


def shot_station_valve(app, out):
    scene = station.DayShiftScene(app, 3, 12, briefing=False)
    app.scene = scene
    airlock = next(t for t in scene.tasks if t.kind == "airlock")
    scene.player.pos.update(airlock.x, airlock.y)
    scene.interact()
    focus = scene.focus
    focus.intro = 1.0
    focus.t = 1.0
    focus.holding = True
    focus.pressure = 67.0
    focus.locks = 2
    focus.lock_t = 0.62
    for _ in range(10):
        scene.fx.update(1 / 60)
    scene.t = 2.0
    save(app, out, "station_valve.png")


def shot_station_day2(app, out):
    scene = station.DayShiftScene(app, 2, 9, briefing=False)
    app.scene = scene
    kit = next(t for t in scene.tasks if t.kind == "kit")
    kit.done = True
    scene.has_kit = True
    sockets = [t for t in scene.tasks if t.kind == "socket"]
    sockets[0].done = sockets[0].filled = True
    sockets[1].done = sockets[1].filled = True
    scene.player.pos.update(800, 150)
    scene.visited.update({"a", "b", "c", "d"})
    scene.current_room = "c"
    for _ in range(30):
        scene.update(1 / 60)
    scene.radio_line = ("АРХИВ ПОМНИТ БОЛЬШЕ, ЧЕМ МЫ УСПЕЛИ ЗАПИСАТЬ.", "sova")
    scene.radio_t = 5.0
    scene.t = 3.0
    save(app, out, "station_day2.png")


def shot_station_day3(app, out):
    scene = station.DayShiftScene(app, 3, 12, briefing=False)
    app.scene = scene
    kit = next(t for t in scene.tasks if t.kind == "kit")
    kit.done = True
    scene.has_kit = True
    breaches = [t for t in scene.tasks if t.kind == "breach"]
    breaches[0].done = breaches[0].progress = breaches[0].need
    scene.player.pos.update(250, 233)
    scene.current_room = "a"
    scene.visited.update({"a"})
    for _ in range(40):
        scene.update(1 / 60)
    scene.radio_line = ("КОРПУС ДЕРЖИТСЯ НА ЧЕСТНОМ СЛОВЕ. ЗАВАРИ ОСТАЛЬНЫЕ.", "sova")
    scene.radio_t = 5.0
    scene.t = 4.0
    save(app, out, "station_day3.png")


def shot_station_storm(app, out):
    scene = station.DayShiftScene(app, 3, 12, briefing=False)
    app.scene = scene
    scene.player.pos.update(800, 500)
    scene.current_room = "d"
    scene.visited.update({"d"})
    for _ in range(30):
        scene.update(1 / 60)
    scene.atmo.t = 2.0
    scene.atmo.pulse = 1.0
    scene.atmo.flash = 0.9
    scene.atmo.bolt = scene.atmo._make_bolt()
    scene.radio_line = ("МОЛНИЯ В КОРПУС. ДЕРЖИСЬ ПОДАЛЬШЕ ОТ ОКОН.", "sova")
    scene.radio_t = 5.0
    save(app, out, "station_storm.png")


def shot_station_choice(app, out):
    scene = station.DayShiftScene(app, 2, 9, briefing=False)
    app.scene = scene
    for task in scene.tasks[:-1]:
        task.done = True
        task.progress = task.need
    scene.state = "choice"
    scene.choice_index = 1
    scene.player.pos.update(800, 500)
    scene.visited.update({"a", "d"})
    scene.current_room = "d"
    scene.t = 2.0
    save(app, out, "station_choice.png")


def shot_station_log(app, out):
    scene = station.DayShiftScene(app, 2, 9, briefing=False)
    app.scene = scene
    log = scene.logs[0]
    scene.player.pos.update(log.x, log.y)
    scene.visited.update({log.room})
    scene.current_room = log.room
    scene.read_log(log)
    scene.t = 2.0
    save(app, out, "station_log.png")


def shot_ending_echo(app, out):
    stats = {"score": 61240, "kills": 388, "shards": S.TRUE_ENDING_SHARDS, "best_combo": 7, "watch": S.WATCH_COUNT}
    echo = story.epilogue_echo({"1": "sensors", "2": "personal", "3": "archive"})
    scene = scenes.EpilogueScene(app, "true", stats, echo)
    scene.on_enter()
    scene.t = 2.0
    app.scene = scene
    save(app, out, "ending_echo.png")


def shot_level_select(app, out):
    scene = level_select.LevelSelectScene(app)
    scene.selected = 12  # first station day
    app.scene = scene
    save(app, out, "level_select.png")


def shot_pause(app, out):
    scene = scenes.PlayScene(app, LEVEL_BY_INDEX[10])
    populate_play(scene, watch=10)
    scene.paused = True
    app.scene = scene
    save(app, out, "pause.png")


def shot_gameover(app, out):
    stats = {"watch": 10, "score": 24810, "kills": 132, "shards": 7, "best_combo": 5}
    scene = scenes.GameOverScene(app, "colony", stats)
    scene.on_enter()
    scene.t = 1.4
    app.scene = scene
    save(app, out, "gameover.png")


def shot_ending(app, out):
    stats = {"score": 61240, "kills": 388, "shards": S.TRUE_ENDING_SHARDS, "best_combo": 7, "watch": S.WATCH_COUNT}
    scene = scenes.EpilogueScene(app, "true", stats)
    scene.on_enter()
    scene.t = 2.0
    app.scene = scene
    save(app, out, "ending.png")


def shot_credits(app, out):
    stats = {"score": 61240, "kills": 388, "shards": S.TRUE_ENDING_SHARDS, "best_combo": 7, "watch": S.WATCH_COUNT}
    scene = scenes.CreditsScene(app, stats)
    scene.on_enter()
    scene.finished = True
    scene.t = 1.4
    app.scene = scene
    save(app, out, "credits.png")


def _seed_workshop_profile(app) -> None:
    """Representative mid-campaign profile for the workshop screenshots."""
    app.progress["unlocked"] = 12
    app.progress["sparks"] = 345
    app.progress["owned_weapons"] = ["impulse", "fan"]
    app.progress["active_weapon"] = "fan"
    app.progress["ship_upgrades"] = {"armor": 2, "engine": 1, "shield": 1, "weapon": 0}
    app.progress["station_upgrades"] = {"oxygen": 1, "manipulator": 1, "circuit": 0}


def shot_workshop_tab(app, out, tab: int, name: str) -> None:
    _seed_workshop_profile(app)
    scene = workshop.WorkshopScene(app)
    app.scene = scene
    scene.on_enter()
    scene.t = 1.6
    scene.panel.t = 0.4
    scene.panel.tab = tab
    scene.panel.row_index = 0
    scene.panel.update(0.05)
    save(app, out, name)


def shot_workshop_weapons(app, out) -> None:
    shot_workshop_tab(app, out, 0, "workshop_weapons.png")


def shot_workshop_ship(app, out) -> None:
    shot_workshop_tab(app, out, 1, "workshop_ship.png")


def shot_workshop_station(app, out) -> None:
    shot_workshop_tab(app, out, 2, "workshop_station.png")


def shot_workshop_station_overlay(app, out) -> None:
    _seed_workshop_profile(app)
    scene = station.DayShiftScene(app, 1, 5, briefing=True)
    app.scene = scene
    scene.briefing_index = 1
    scene.briefing_reveal = 999
    scene.t = 2.0
    scene.open_workshop()
    panel = scene.workshop
    panel.tab = 2
    panel.row_index = 0
    panel.activate()  # buy the second oxygen level for live feedback
    panel.update(0.12)
    save(app, out, "workshop_station_overlay.png")


def shot_new_game_confirm(app, out) -> None:
    _seed_workshop_profile(app)
    scene = scenes.TitleScene(app)
    app.scene = scene
    scene.on_enter()
    scene.t = 2.2
    scene.selected = scene.options.index("НОВАЯ ИГРА")
    scene.activate()
    save(app, out, "new_game_confirm.png")


def main() -> None:
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "screenshots")
    os.makedirs(out, exist_ok=True)
    app = prepare_app()
    shot_title(app, out)
    shot_help(app, out)
    shot_title_settings(app, out)
    shot_dialogue(app, out)
    shot_cutscene(app, out)
    shot_cutscene_stage(app, out, "cutscene_archive.png", "archive", "АРХИВ ПАМЯТИ", "ЭХО-7", 2)
    shot_cutscene_stage(app, out, "cutscene_beacon.png", "beacon", "ПОСЛЕДНИЙ СВЕТ", "ЭХО-7", 3)
    shot_play(app, out)
    shot_boss(app, out)
    shot_final(app, out)
    shot_boss_intro(app, out)
    shot_station_briefing(app, out)
    shot_station(app, out)
    shot_station_weld(app, out)
    shot_station_panel(app, out)
    shot_station_valve(app, out)
    shot_station_day2(app, out)
    shot_station_day3(app, out)
    shot_station_storm(app, out)
    shot_station_choice(app, out)
    shot_station_log(app, out)
    shot_level_select(app, out)
    shot_pause(app, out)
    shot_gameover(app, out)
    shot_ending(app, out)
    shot_ending_echo(app, out)
    shot_credits(app, out)
    shot_workshop_weapons(app, out)
    shot_workshop_ship(app, out)
    shot_workshop_station(app, out)
    shot_workshop_station_overlay(app, out)
    shot_new_game_confirm(app, out)
    pygame.quit()


if __name__ == "__main__":
    main()
