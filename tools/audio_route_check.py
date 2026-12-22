"""Automated route check for the chapter-one soundscape (real mixer, dummy SDL).

Walk the acceptance routes with a real :class:`game.audio.Audio` on the dummy
audio driver and assert that the right music/ambience/cues accompany every
transition:

* watch 4 -> Herder -> intermission -> Day 1 -> watch 5;
* watch 8 -> intermission -> Day 2 -> watch 9 intro;
* watch 11 -> intermission -> Day 3 -> watch 12 intro;
* watch 9 -> Harvester -> intermission (separate route);
* three endings, pause, cutscene skip, watch/day restart, return to menu, mute.

This verifies wiring and transitions only; it is not a substitute for
listening to the mix.  Run from the repository root:

    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
        .venv/bin/python echo7/tools/audio_route_check.py
"""
from __future__ import annotations

import os
import sys
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from game import app as app_mod  # noqa: E402
from game import intermission, scenes, station, story  # noqa: E402
from game.waves import LEVEL_BY_INDEX  # noqa: E402


def _advance(app, seconds: float = 0.5, dt: float = 1 / 60) -> None:
    for _ in range(max(1, int(seconds / dt))):
        app.update(dt)


def _spy(audio) -> list[tuple]:
    log: list[tuple] = []
    for method in ("play", "music", "ambience"):
        original = getattr(audio, method)

        def wrap(name, orig):
            def wrapped(*args, **kwargs):
                log.append((name, args[0] if args else None))
                return orig(*args, **kwargs)
            return wrapped

        setattr(audio, method, wrap(method, original))
    return log


def _names(log, kind):
    return [value for method, value in log if method == kind]


def _finish_cutscene(app, expected_title_part: str = "") -> None:
    assert isinstance(app.scene, scenes.CutsceneScene), type(app.scene).__name__
    if expected_title_part:
        assert expected_title_part in app.scene.title, (app.scene.title, expected_title_part)
    app.scene.finish()
    _advance(app, 0.5)


def _clear_plain_watch(app, expect_intermission: bool = True):
    scene = app.scene
    assert isinstance(scene, scenes.PlayScene), type(scene).__name__
    scene.state = "play"
    scene.spawner.stopped = True
    scene.meteors.clear()
    scene.enemies.clear()
    scene.update(1 / 60)
    assert scene.state == "cleared"
    _advance(app, 2.6)  # cleared beat -> finish_watch -> outro cutscene
    _finish_cutscene(app, "ЗАВЕРШЕНА")
    if expect_intermission:
        assert isinstance(app.scene, intermission.IntermissionScene), type(app.scene).__name__
    return app.scene


def _continue_intermission(app) -> None:
    assert isinstance(app.scene, intermission.IntermissionScene)
    app.scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    _advance(app, 0.5)


def _kill_boss(app, expected_titles):
    scene = app.scene
    boss = scene.boss
    scene.arena.grace = 0.0
    scene.boss_warn = 0.0
    boss.invuln_t = 0.0
    boss.damage(99999, scene)
    assert scene.state == "boss_dying"
    _advance(app, 2.4)  # boss_dying -> cleared
    _advance(app, 2.2)  # cleared -> finish_watch -> boss outro cutscene
    for part in expected_titles:
        _finish_cutscene(app, part)


def main() -> int:
    save_dir = tempfile.mkdtemp(prefix="echo7-audio-route-")
    app = app_mod.App(scale=1, headless=True, save_path=os.path.join(save_dir, "save.json"))
    audio = app.audio
    assert audio.enabled, "real Audio should initialise on the dummy SDL driver"
    log = _spy(audio)

    # 1. Watch 4 -> Herder -> Day 1 -> watch 5 -------------------------
    app.start_watch(4, intro=False)
    _advance(app, 0.5)
    scene = app.scene
    assert isinstance(scene, scenes.PlayScene)
    assert audio.current_track == "watch_calm" and audio.current_ambience == "cockpit"
    scene.state = "play"
    scene.spawner.stopped = True
    log.clear()
    scene.spawn_boss("herder")
    _advance(app, 0.2)
    assert "alarm_boss" in _names(log, "play")
    assert audio.current_track == "boss_intro"
    _advance(app, 0.2)
    scene.finish_boss_intro()
    _advance(app, 2.3)
    assert scene.state == "play", scene.state
    assert audio.current_track == "boss_herder" and audio.current_ambience == "arena"
    warp = [n for n in _names(log, "play") if n in (
        "warp_enter", "warp_pulse", "warp_impact", "boss_materialize", "warp_end")]
    assert warp == ["warp_enter", "warp_pulse", "warp_impact", "boss_materialize", "warp_end"], warp
    _kill_boss(app, ["ВАХТА 4 — ЗАВЕРШЕНА"])
    assert isinstance(app.scene, intermission.IntermissionScene)
    assert audio.current_track == "intermission"
    _continue_intermission(app)
    day1 = app.scene
    assert isinstance(day1, station.DayShiftScene) and day1.day == 1
    assert audio.current_track == "station" and audio.current_ambience == "station_day1"
    day1.start_play()
    _advance(app, 0.2)
    day1.finish_day("habitat")
    _advance(app, 0.5)
    _finish_cutscene(app, "ДЕНЬ ПЕРВЫЙ")
    assert isinstance(app.scene, scenes.CutsceneScene)
    assert app.scene.lines[:len(story.INTROS[5])] == story.INTROS[5]  # + day-choice echo
    _finish_cutscene(app)
    assert isinstance(app.scene, scenes.PlayScene) and app.scene.level.index == 5
    print("PASS route 4 -> Herder -> Day 1 -> watch 5")

    # 2. Watch 8 -> Day 2 -> watch 9 intro -----------------------------
    app.start_watch(8, intro=False)
    _advance(app, 0.5)
    _clear_plain_watch(app)
    _continue_intermission(app)
    day2 = app.scene
    assert isinstance(day2, station.DayShiftScene) and day2.day == 2
    assert audio.current_track == "station" and audio.current_ambience == "station_day2"
    day2.start_play()
    _advance(app, 0.2)
    day2.finish_day("registry")
    _advance(app, 0.5)
    _finish_cutscene(app, "ДЕНЬ ВТОРОЙ")
    assert isinstance(app.scene, scenes.CutsceneScene)
    assert app.scene.lines[:len(story.INTROS[9])] == story.INTROS[9]
    _finish_cutscene(app)
    assert isinstance(app.scene, scenes.PlayScene) and app.scene.level.index == 9
    print("PASS route 8 -> Day 2 -> watch 9 intro")

    # 3. Watch 11 -> Day 3 -> watch 12 intro ---------------------------
    app.start_watch(11, intro=False)
    _advance(app, 0.5)
    _clear_plain_watch(app)
    _continue_intermission(app)
    day3 = app.scene
    assert isinstance(day3, station.DayShiftScene) and day3.day == 3
    assert audio.current_ambience == "station_day3"
    day3.start_play()
    _advance(app, 0.2)
    day3.finish_day("beacon")
    _advance(app, 0.5)
    _finish_cutscene(app, "ДЕНЬ ТРЕТИЙ")
    assert isinstance(app.scene, scenes.CutsceneScene)
    assert app.scene.lines[:len(story.INTROS[12])] == story.INTROS[12]
    _finish_cutscene(app)
    assert isinstance(app.scene, scenes.PlayScene) and app.scene.level.index == 12
    assert audio.current_track == "watch_calm" and audio.current_ambience == "cockpit"
    print("PASS route 11 -> Day 3 -> watch 12 intro")

    # 4. Watch 9 -> Harvester (separate route) ------------------------
    app.start_watch(9, intro=False)
    _advance(app, 0.5)
    scene = app.scene
    scene.state = "play"
    scene.spawner.stopped = True
    log.clear()
    scene.spawn_boss("harvester")
    _advance(app, 0.15)
    scene.finish_boss_intro()
    _advance(app, 2.4)
    assert scene.state == "play"
    assert audio.current_track == "boss_harvester" and audio.current_ambience == "arena"
    boss = scene.boss
    scene.arena.grace = 0.0
    boss._start_sweep_warn(scene)
    for _ in range(300):
        boss._move(1 / 60, scene)
        if boss.move_state == "sweep_recover":
            break
    names = _names(log, "play")
    assert "harvester_sweep_charge" in names and "harvester_sweep_pass" in names
    assert "core_open" in names
    _kill_boss(app, ["ВАХТА 9 — ПОСЛЕ БОЯ", "ВАХТА 9 — ЗАВЕРШЕНА"])
    assert isinstance(app.scene, intermission.IntermissionScene)
    print("PASS route watch 9 -> Harvester")

    # 5. Three endings, epilogue, credits ------------------------------
    for kind in ("true", "duty", "silence"):
        log.clear()
        app.show_ending(kind)
        _advance(app, 0.5)
        cut = app.scene
        assert isinstance(cut, scenes.CutsceneScene)
        assert audio.current_track == f"ending_{kind}", audio.current_track
        assert ("play", f"beacon_{kind}") in log
        cut.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        _advance(app, 0.5)
        assert isinstance(app.scene, scenes.EpilogueScene) and app.scene.kind == kind
        assert audio.current_track == f"ending_{kind}"
        assert ("play", f"beacon_{kind}") in log  # epilogue replayed its beacon
        app.scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
        _advance(app, 0.5)
        assert isinstance(app.scene, scenes.CreditsScene)
        assert audio.current_track == "credits"
    print("PASS three endings (+ epilogue, credits)")

    # 6. Pause, skip, restart, menu, mute ------------------------------
    app.start_watch(1, intro=False)
    _advance(app, 0.5)
    scene = app.scene
    track = audio.current_track
    starts = audio.music_starts
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert scene.paused and audio.paused
    assert pygame.mixer.Channel(0).get_busy() and audio.music_starts == starts
    _advance(app, 0.4)
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert not scene.paused and not audio.paused
    _advance(app, 0.1)
    assert audio.current_track == track and audio.music_starts == starts
    app.retry_watch()
    _advance(app, 0.5)
    assert isinstance(app.scene, scenes.PlayScene) and not audio.paused
    app.start_day(2, 9, briefing=False)
    _advance(app, 0.5)
    day = app.scene
    day.fail_day("КИСЛОРОД")
    _advance(app, 0.2)
    assert day.state == "failed"
    app.retry_day(2, 9)
    _advance(app, 0.5)
    assert isinstance(app.scene, station.DayShiftScene) and app.scene.state == "play"
    app.new_game()
    _advance(app, 0.5)
    assert isinstance(app.scene, scenes.CutsceneScene)
    app.scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    _advance(app, 0.5)
    assert isinstance(app.scene, scenes.CutsceneScene)
    assert app.scene.lines == story.INTROS[1]
    app.quit_to_menu()
    _advance(app, 0.5)
    assert isinstance(app.scene, scenes.TitleScene)
    assert audio.current_track == "title" and audio.current_ambience == "colony"
    starts = audio.music_starts
    assert audio.toggle_mute() is True
    assert pygame.mixer.Channel(0).get_volume() == 0.0
    assert pygame.mixer.Channel(0).get_busy()
    assert audio.toggle_mute() is False
    assert pygame.mixer.Channel(0).get_volume() > 0.0 and audio.music_starts == starts
    print("PASS pause, cutscene skip, watch/day restart, menu, mute")

    pygame.quit()
    print("ALL AUDIO ROUTES OK (wiring/transitions only; listening check is separate)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
