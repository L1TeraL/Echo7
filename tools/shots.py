"""Headless screenshot generator for visual review.

Usage: .venv/bin/python echo7/tools/shots.py [outdir]
"""
from __future__ import annotations

import math
import os
import random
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
from game import arena as A, art, cutscene_art, scenes, settings as S, story  # noqa: E402
from game import font, intermission, level_select, station, workshop  # noqa: E402
from game.entities import Bullet, Harvester, Herald, Meteor, Pickup, Ram, Seeker, Shepherd  # noqa: E402
from game.fx import Fx  # noqa: E402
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
    # Use the real presentation pipeline: world post-process first, then the
    # clean HUD overlay (same order as the running game).
    app._sync_view_rect()
    ctx = (*app.frame_size, *app.frame_origin)
    app._frame_ctx = None
    if not app._render_frame(ctx):
        app.scene.draw(app.canvas)
        app._draw_app_overlays(app.canvas)
        app._postprocess(app.canvas)
    app._canvas_ctx = ctx
    app._canvas_scene = app.scene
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
    family, seed = cutscene_art.scene_backdrop("prologue")
    scene = scenes.CutsceneScene(
        app, story.PROLOGUE, lambda: None,
        title="ПРОЛОГ", subtitle="ЭХО-7", shot="launch",
        backdrop=family, backdrop_seed=seed,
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


def shot_cutscene_family(app, out, name, key, shot, title, subtitle,
                         line_index=1) -> None:
    family, seed = cutscene_art.scene_backdrop(key)
    scene = scenes.CutsceneScene(
        app, story.PROLOGUE, lambda: None,
        title=title, subtitle=subtitle, shot=shot,
        backdrop=family, backdrop_seed=seed,
    )
    scene.on_enter()
    for _ in range(20):
        scene.update(1 / 60)
    scene.index = line_index
    scene.revealed = 999
    scene.t = 3.0
    scene.fx.flash = 0.0
    app.scene = scene
    save(app, out, name)


def shot_cutscene_families(app, out) -> None:
    """One screenshot for every FR-4 procedural backdrop family."""
    for name, key, shot, title, subtitle in (
        ("cutscene_deep_field.png", "prologue", "launch", "ПРОЛОГ", "ЭХО-7"),
        ("cutscene_spiral.png", "intro:2", "swarm", "ВАХТА 2 — РОЙ", "ЭХО-7"),
        ("cutscene_nebula_eye.png", "intro:10", "archive", "АРХИВ ПАМЯТИ", "ЭХО-7"),
        ("cutscene_ember_clouds.png", "intro:8", "harvester", "ЖАТВА", "ЭХО-7"),
        ("cutscene_accretion_disk.png", "intro:3", "warning", "ТРЕВОГА", "ЭХО-7"),
        ("cutscene_eclipse.png", "intro:11", "shepherd", "ПАСТЫРЬ", "ЭХО-7"),
    ):
        shot_cutscene_family(app, out, name, key, shot, title, subtitle)


def _plasma_scene(app, moment: float):
    scene = scenes.PlayScene(app, LEVEL_BY_INDEX[8])
    populate_play(scene, watch=8, aim_target=(320, 168))
    scene.meteors.clear()
    scene.enemies.clear()
    scene.bullets.clear()
    scene.fx = Fx()
    for x, y, size, drift in ((86, 62, "medium", -4), (548, 74, "small", 3)):
        m = Meteor(x, size, speed=0, drift=drift)
        m.pos.update(x, y)
        scene.meteors.append(m)
    target = Meteor(320, "large", speed=0, drift=0)
    target.pos.update(320, 168)
    scene.meteors.append(target)
    random.seed(17)
    scene._explode_plasma(320, 168, 36, 2)
    # In the live loop update_meteors strips dead rocks right after the blast.
    scene.meteors = [m for m in scene.meteors if m.alive]
    scene.fx.update(moment)
    scene.score_shown = float(scene.score)
    scene.fx.chroma = 0.0
    scene.t = 8.0
    return scene


def shot_plasma_shatter(app, out) -> None:
    """Three frames of a large meteor shattering under plasma."""
    for i, moment in enumerate((0.03, 0.15, 0.35), start=1):
        scene = _plasma_scene(app, moment)
        app.scene = scene
        save(app, out, f"plasma_shatter_{i}.png")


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


def _arena_screenshot_scene(app, kind: str, watch: int, *, phase: int,
                            hp_ratio: float, frame_time: float = 8.0):
    scene = scenes.PlayScene(app, LEVEL_BY_INDEX[watch])
    app.scene = scene
    scene.debug_enter_arena(kind)
    scene.boss_warn = 0.0
    scene.arena.grace = 0.0
    scene.state = "play"
    scene.state_t = 3.0
    scene.t = frame_time
    scene.arena_time = frame_time
    scene.player.pos.update(640, 570)
    scene.player.hull = 76
    scene.player.shield = 1
    scene.player.invuln = 0.0
    scene.player.ship_angle = 0.0
    scene.colony_hull = 71
    scene.score = 18420
    scene.shards = 3
    scene.combo = 17
    scene.combo_t = 1.9
    scene.best_combo = 3
    scene.score_shown = float(scene.score)
    boss = scene.boss
    boss.entering = False
    boss.pos.update(*A.ARENA_ANCHOR)
    boss.phase = phase
    boss.hp = max(1, int(round(boss.max_hp * hp_ratio)))
    boss.attack_t = 1.4
    boss.telegraph_t = 0.0
    boss.telegraph_kind = None
    boss.invuln_t = 0.0
    boss.phase_shift_t = 0.0
    boss.flash = 0.0
    aim = boss.pos - scene.player.pos
    if aim.length_squared() > 0:
        scene.player.aim = aim.normalize()
        scene.player.last_aim = scene.player.aim.copy()
    scene.player.ship_angle = math.degrees(
        math.atan2(scene.player.aim.x, -scene.player.aim.y)
    ) % 360.0
    center = (
        boss.pos * S.ARENA_CENTER_WEIGHT_BOSS
        + scene.player.pos * S.ARENA_CENTER_WEIGHT_PLAYER
    )
    scene.camera.snap(center=center, zoom=A.ARENA_ZOOM_BASE, bounds=A.ARENA_BOUNDS)
    scene.app.mouse_canvas = lambda clamp=False, _s=scene: tuple(
        _s.camera.world_to_screen(_s.boss.pos)
    ) if _s.boss is not None else (320.0, 180.0)
    scene.fx.chroma = 0.0
    scene.fx.flash = 0.0
    scene.fx.flash_color = S.WHITE
    scene.fx.shake.add(0.12)
    scene.radio_line = None
    scene.radio_t = 0.0
    return scene


def _arena_friendlies(scene) -> None:
    p = scene.player.pos
    aim = scene.player.aim
    for dist in (54, 78, 102):
        for side in (-0.10, 0.0, 0.10):
            d = aim.rotate(math.degrees(side))
            pos = p + aim * dist
            scene.bullets.append(Bullet(pos.x, pos.y, d.x * S.BULLET_SPEED,
                                        d.y * S.BULLET_SPEED))


def shot_arena_transition(app, out) -> None:
    scene = scenes.PlayScene(app, LEVEL_BY_INDEX[9])
    app.scene = scene
    scene.state = "play"
    scene.spawn_boss("harvester")
    scene.finish_boss_intro()
    for _ in range(66):
        scene.update(1 / 60)
    scene.fx.chroma = 0.0
    scene.arena_time = 1.1
    save(app, out, "arena_transition.png")


def shot_arena_harvester(app, out, name="arena_harvester.png") -> None:
    scene = _arena_screenshot_scene(
        app, "harvester", 9, phase=2, hp_ratio=0.42, frame_time=12.0,
    )
    boss = scene.boss
    boss.telegraph_kind = "ring"
    boss.telegraph_t = 0.33
    boss.attack_t = 1.2
    scene.spawn_arena_rock(520, 300, -60, 90, "small")
    scene.spawn_arena_rock(760, 330, 70, 80, "small")
    scene.bullets.append(Bullet(470, 420, 0, 120, friendly=False, radius=2))
    scene.bullets.append(Bullet(840, 380, 0, 120, friendly=False, radius=2))
    scene.drop_pickup(560, 500, "repair")
    _arena_friendlies(scene)
    scene.radio_line = (story.PHASE_LINES["harvester"][2], "sova")
    scene.radio_t = 3.2
    save(app, out, name)


def shot_arena_shepherd(app, out, name="arena_shepherd.png") -> None:
    scene = _arena_screenshot_scene(
        app, "shepherd", 12, phase=2, hp_ratio=0.55, frame_time=20.0,
    )
    boss = scene.boss
    boss.ray_glow_t = 0.8
    boss.telegraph_kind = "ring"
    boss.telegraph_t = 0.30
    boss.attack_t = 1.0
    scene.hazards.clear()
    scene.spawn_ray(boss.pos.x, boss.pos.y, math.atan2(570 - 360, 640 - 640)
                    + 0.35, length=900, width=16, warn=0.9, active=0.3,
                    damage=14, color=S.MAGENTA, tracking=False)
    scene.spawn_ray(640, 360, math.pi / 2 - 0.30, length=900, width=16,
                    warn=0.0, active=0.18, damage=14, color=S.MAGENTA)
    for i in range(4):
        a = math.pi * 0.3 + i * 0.55
        scene.bullets.append(Bullet(
            640 + math.cos(a) * 70, 360 + math.sin(a) * 70,
            math.cos(a) * 150, math.sin(a) * 150,
            friendly=False, radius=2,
        ))
    _arena_friendlies(scene)
    scene.radio_line = (story.PHASE_LINES["shepherd"][2], "sova")
    scene.radio_t = 3.2
    save(app, out, name)


def shot_arena_herder(app, out, name="arena_herder.png") -> None:
    scene = _arena_screenshot_scene(
        app, "herder", 4, phase=2, hp_ratio=0.45, frame_time=14.0,
    )
    boss = scene.boss
    direction = scene.player.pos - boss.pos
    if direction.length_squared() > 0:
        boss.dash_dir = direction.normalize()
    boss.dash_state = "warn"
    boss.dash_warn_t = 0.34
    boss.attack_t = 1.0
    scene.enemies.clear()
    scene.spawn_arena_add("seeker", 520, 420)
    scene.spawn_arena_add("ram", 770, 410)
    for i in range(3):
        a = math.pi / 2 + (i - 1) * 0.25
        scene.bullets.append(Bullet(
            640 + math.cos(a) * 50, 360 + math.sin(a) * 50,
            math.cos(a) * 180, math.sin(a) * 180,
            friendly=False, radius=2,
        ))
    _arena_friendlies(scene)
    scene.radio_line = (story.PHASE_LINES["herder"][2], "sova")
    scene.radio_t = 3.2
    save(app, out, name)


def shot_arena(app, out) -> None:
    shot_arena_transition(app, out)
    shot_arena_harvester(app, out)
    shot_arena_shepherd(app, out)
    shot_arena_herder(app, out)


def shot_boss(app, out):
    shot_arena_harvester(app, out, "boss_harvester.png")


def shot_final(app, out):
    shot_arena_shepherd(app, out, "boss_shepherd.png")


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


def _seed_intermission_profile(app) -> None:
    _seed_workshop_profile(app)
    app.progress["unlocked"] = 8
    app.last_watch_summary = {
        "watch": 7, "score": 48210, "shards": 4, "sparks": 137,
    }


def shot_intermission(app, out) -> None:
    _seed_intermission_profile(app)
    scene = intermission.IntermissionScene(app, 7)
    app.scene = scene
    scene.on_enter()
    scene.t = 1.6
    scene.stars.update(0.5, 0.28)
    save(app, out, "intermission.png")


def shot_intermission_weapons(app, out) -> None:
    _seed_intermission_profile(app)
    scene = intermission.IntermissionScene(app, 7)
    app.scene = scene
    scene.on_enter()
    scene.t = 1.6
    scene.open_weapons()
    save(app, out, "intermission_weapons.png")


def shot_intermission_workshop(app, out) -> None:
    _seed_intermission_profile(app)
    scene = intermission.IntermissionScene(app, 7)
    app.scene = scene
    scene.on_enter()
    scene.t = 1.6
    scene.open_workshop()
    if scene.workshop is not None:
        scene.workshop.t = 0.4
    save(app, out, "intermission_workshop.png")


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
    shot_cutscene_families(app, out)
    shot_play(app, out)
    shot_plasma_shatter(app, out)
    shot_arena(app, out)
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
    shot_intermission(app, out)
    shot_intermission_weapons(app, out)
    shot_intermission_workshop(app, out)
    shot_new_game_confirm(app, out)
    pygame.quit()


if __name__ == "__main__":
    main()
