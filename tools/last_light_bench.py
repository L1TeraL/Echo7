"""Seeded full-loop ECHO-7 benchmark (dummy SDL, temporary profile by default).

Run from any directory:
    python tools/last_light_bench.py --frames 180 --warmup 40 --size 1920x1080
    python tools/last_light_bench.py --project-root /path/to/old/checkout --json

Each scenario seeds an active encounter, then drives real update/draw/present
with scripted input. No clock pacing or screenshots are included. Results
describe CPU/software-renderer load on this machine, not real GPU/vsync,
Retina, actual audio playback or a human playtest. --real-window opens a
window only when explicitly selected; do not use it for an unattended run.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import random
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def percentile(samples: list[float], q: float) -> float:
    values = sorted(samples)
    rank = (len(values) - 1) * q
    a = int(rank)
    b = min(a + 1, len(values) - 1)
    return values[a] + (values[b] - values[a]) * (rank - a)


def summarize(samples: list[float]) -> dict[str, float]:
    return {"p50": percentile(samples, .50), "p95": percentile(samples, .95),
            "p99": percentile(samples, .99), "max": max(samples)}


def dimensions(value: str) -> tuple[int, int]:
    try:
        w, h = map(int, value.lower().split("x"))
        if w < 640 or h < 360 or w > 7680 or h > 4320:
            raise ValueError
        return w, h
    except ValueError as exc:
        raise argparse.ArgumentTypeError("size must be WIDTHxHEIGHT, 640x360 through 7680x4320") from exc


def run(args, temp: str) -> dict:
    # Override, not setdefault: even an existing ECHO7_DATA_DIR must never
    # refer this benchmark to a real campaign.
    os.environ["ECHO7_DATA_DIR"] = temp
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    if args.real_window:
        if os.environ.get("SDL_VIDEODRIVER") == "dummy":
            del os.environ["SDL_VIDEODRIVER"]
    else:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
    sys.path.insert(0, str(args.project_root.resolve()))
    import pygame
    from game import app as app_mod, settings as S, scenes, station
    from game import arena as A
    from game.entities import Bullet
    from game.waves import LEVEL_BY_INDEX
    from game.chapter2.battle import Chapter2BattleScene
    from game.chapter2.levels import level_for_watch

    random.seed(args.seed)
    launch_t0 = time.perf_counter()
    app = app_mod.App(scale=1, headless=not args.real_window,
                      save_path=str(Path(temp) / "save.json"), pixel_perfect=True)
    # Choose the exact same physical window buffer on both code revisions.
    app.window = pygame.display.set_mode(args.size, pygame.RESIZABLE)
    app._sync_view_rect()
    actual_size = app.window.get_size()
    app.test_run = True  # additional isolation on top of the disposable data dir
    # Keep the real dummy mixer and routing active, with no audible output.
    # Procedural tracks are warmed during scene setup; timed frames include
    # normal audio updates and any first-use SFX or ambience transitions.
    launch_ms = (time.perf_counter() - launch_t0) * 1000.0

    def ch1():
        scene = scenes.PlayScene(app, LEVEL_BY_INDEX[8])
        scene.state = "play"
        scene.play_t = 20.0
        scene.spawner.time = 20.0
        scene.player.pos.update(296, 284)
        for x, y, kind in ((64, 62, "medium"), (146, 28, "small"),
                           (236, 72, "large"), (430, 38, "medium"), (552, 74, "small")):
            scene.spawn_meteor(x, kind, speed=40, drift=0)
            scene.meteors[-1].pos.y = y
        for kind, x, y in (("seeker", 112, 122), ("herald", 408, 76), ("ram", 548, 42)):
            scene.spawn_enemy(kind, x, y)
        scene.fx.explosion(360, 132, S.AMBER, 1.2, 0.35)
        for i in range(8):
            scene.bullets.append(Bullet(40 + i * 75, 120 + i * 5,
                                        0, 100, friendly=False, radius=2))
        return scene

    def shepherd():
        scene = scenes.PlayScene(app, LEVEL_BY_INDEX[12])
        scene.debug_enter_arena("shepherd")
        scene.state = "play"
        scene.arena.grace = 0.0
        scene.player.pos.update(640, 570)
        boss = scene.boss
        boss.pos.update(*A.ARENA_ANCHOR)
        boss.entering = False
        boss.phase = 2
        boss.hp = max(1, round(boss.max_hp * .55))
        boss.attack_t = 1.0
        boss.invuln_t = 0.0
        scene.spawn_arena_rock(520, 300, -60, 90, "small")
        scene.spawn_arena_rock(760, 330, 70, 80, "small")
        scene.spawn_ray(boss.pos.x, boss.pos.y, math.pi / 2,
                        length=900, width=16, warn=.7, active=.3,
                        damage=14, color=S.MAGENTA, tracking=False)
        scene.camera.snap(center=(boss.pos + scene.player.pos) * .5,
                          zoom=A.ARENA_ZOOM_BASE, bounds=A.ARENA_BOUNDS)
        return scene

    def anomaly():
        scene = Chapter2BattleScene(app, level_for_watch(18))
        scene.player.pos.update(1000, 820)
        scene.play_t = 8.0
        for kind, x, y in (("parasite", 680, 620), ("hunter", 1180, 660),
                           ("support", 1100, 460), ("heavy", 900, 380),
                           ("parasite", 1320, 740), ("hunter", 850, 570)):
            scene.spawn_enemy(kind, x, y)
        scene.spawn_mine(1070, 720)
        scene.spawn_mine(870, 730)
        for i in range(12):
            scene.enemy_bullet(680 + i * 37, 550 + (i % 3) * 30, 30, 95)
        return scene

    def leviathan():
        scene = Chapter2BattleScene(app, level_for_watch(26))
        scene.debug_spawn_boss()
        scene.player.pos.update(960, 820)
        boss = scene.boss
        scene.camera.snap(center=(boss.pos + scene.player.pos) * .5,
                          zoom=A.ARENA_ZOOM_BASE, bounds=A.ARENA_BOUNDS)
        # Keep the authentic boss state machine active rather than setting a
        # fake death frame or overriding its attacks.
        for i in range(8):
            scene.enemy_bullet(700 + i * 60, 380, 0, 120)
        return scene

    def station_day(day, watch):
        scene = station.DayShiftScene(app, day, watch, briefing=False)
        # Move the stress scene to a room containing a configured encounter.
        candidates = sorted(scene.plan.enemies, key=str) if isinstance(scene.plan.enemies, dict) else []
        if candidates:
            room = max(candidates, key=lambda name: len(scene.plan.enemies[name]))
            if room in scene.inner:
                scene.player.pos.update(*scene.inner[room].center)
                scene._enter_room(room)
                scene._update_camera(1 / S.FPS)
        scene.atmo.flash = .9
        return scene

    scenarios = (("ch1_watch8", ch1), ("ch1_shepherd", shepherd),
                 ("ch2_anomaly18", anomaly), ("ch2_leviathan26", leviathan),
                 ("station_day3", lambda: station_day(3, 12)),
                 ("station_day6", lambda: station_day(6, 25)))
    results = []
    step = getattr(app, "_advance_simulation", app.update)
    dt = 1.0 / S.FPS
    # Reproducible scripted movement/fire; no aim or timing depend on the
    # dummy mouse. Input timing is simulation frames, not wall-clock seconds.
    def input_for(i):
        keys = {pygame.K_SPACE}
        keys.add(pygame.K_d if (i // 25) % 2 == 0 else pygame.K_a)
        if i % 45 < 8:
            keys.add(pygame.K_w)
        if i % 90 == 12:
            keys.add(pygame.K_LSHIFT)
        return keys

    def counts(scene):
        out = {}
        for name in ("enemies", "meteors", "bullets", "boss_hazards",
                     "hazards", "mines", "day_hazards", "large_creatures", "bolts"):
            items = getattr(scene, name, ())
            out[name] = sum(bool(getattr(obj, "alive", not getattr(obj, "dead", False))) for obj in items)
        fx = getattr(scene, "fx", None)
        out["particles"] = len(getattr(fx, "particles", ()))
        out["boss"] = int(getattr(scene, "boss", None) is not None)
        return out

    try:
        for index, (name, make) in enumerate(scenarios):
            if args.scenarios and name not in args.scenarios:
                continue
            random.seed(args.seed + index * 1009)
            app.held.clear()
            app.fade = 0
            app.fade_dir = 0
            app._pending = None
            if hasattr(app, "_simulation_accumulator"):
                app._simulation_accumulator = 0.0
            setup0 = time.perf_counter()
            scene = make()
            app.go(lambda: scene, fade=False)
            setup_ms = (time.perf_counter() - setup0) * 1000.0
            total, upd, draw, present = [], [], [], []
            peaks = {}
            active_frames = 0
            first_frame_ms = None
            end_state = None
            for i in range(args.warmup + args.frames):
                t0 = time.perf_counter()
                # Real events must not change the benchmark's input script;
                # a close event in the opt-in visible window can stop the run.
                if args.real_window:
                    if any(event.type == pygame.QUIT for event in pygame.event.get()):
                        raise KeyboardInterrupt
                else:
                    pygame.event.pump()
                    pygame.event.clear()
                app.held.clear()
                app.held.update(input_for(i))
                step(dt)
                t1 = time.perf_counter()
                app.draw()
                t2 = time.perf_counter()
                app.present()
                t3 = time.perf_counter()
                elapsed = (t3 - t0) * 1000.0
                if first_frame_ms is None:
                    first_frame_ms = elapsed
                if i < args.warmup:
                    continue
                total.append(elapsed)
                upd.append((t1 - t0) * 1000.0)
                draw.append((t2 - t1) * 1000.0)
                present.append((t3 - t2) * 1000.0)
                end_state = getattr(app.scene, "state", None)
                if app.scene is scene and end_state == "play":
                    active_frames += 1
                for key, value in counts(scene).items():
                    peaks[key] = max(peaks.get(key, 0), value)

            # Snapshot digest is a compact check that real world state advanced.
            player = scene.player
            fingerprint = {
                "state": end_state, "elapsed": round(float(getattr(scene, "play_t", getattr(scene, "elapsed", 0))), 5),
                "player": [round(float(player.pos.x), 3), round(float(player.pos.y), 3)],
                "score": getattr(scene, "score", 0), "hull": round(float(player.hull), 3),
                "entities": counts(scene),
            }
            result = {
                "scene": name, "setup_ms": setup_ms, "first_frame_ms": first_frame_ms,
                "total_ms": summarize(total), "update_input_p50_ms": statistics.median(upd),
                "draw_p50_ms": statistics.median(draw), "present_p50_ms": statistics.median(present),
                "counts_peak": {k: v for k, v in peaks.items() if v},
                "active_frames": active_frames, "measured_frames": len(total),
                "over_budget_16_67": sum(ms > 1000 / S.FPS for ms in total),
                "end_state": end_state,
                "replay_digest": hashlib.sha256(json.dumps(fingerprint, sort_keys=True).encode()).hexdigest()[:12],
            }
            results.append(result)
    finally:
        pygame.quit()

    return {
        "project_root": str(args.project_root.resolve()),
        "python": platform.python_version(), "pygame": pygame.version.ver,
        "machine": platform.machine(), "platform": platform.platform(),
        "video": "window" if args.real_window else "dummy", "audio": "dummy",
        "requested_window": args.size, "actual_window": actual_size,
        "simulation_fps": S.FPS, "seed": args.seed, "warmup_frames": args.warmup,
        "launch_ms": launch_ms, "results": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=180)
    parser.add_argument("--warmup", type=int, default=40)
    parser.add_argument("--size", type=dimensions, default=(1920, 1080))
    parser.add_argument("--seed", type=int, default=7107)
    parser.add_argument("--project-root", type=Path, default=ROOT)
    parser.add_argument("--scenarios", nargs="+", choices=[
        "ch1_watch8", "ch1_shepherd", "ch2_anomaly18",
        "ch2_leviathan26", "station_day3", "station_day6"])
    parser.add_argument("--real-window", action="store_true",
                        help="Explicit opt-in: open a visible SDL window.")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.frames < 1 or args.warmup < 0:
        parser.error("frames must be positive and warmup nonnegative")
    if not (args.project_root / "game" / "app.py").is_file():
        parser.error("project root does not contain game/app.py")
    with tempfile.TemporaryDirectory(prefix="echo7-last-light-bench-") as temp:
        result = run(args, temp)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return
    print(f"{result['platform']} / Python {result['python']} / pygame {result['pygame']}")
    print(f"SDL {result['video']} {result['actual_window']}, seed {result['seed']}, "
          f"{args.warmup} warmup + {args.frames} measured frames; launch {result['launch_ms']:.1f} ms")
    print(f"{'scene':<22} {'p50':>7} {'p95':>7} {'p99':>7} {'max':>8} {'>16.67':>7} {'active':>8} {'setup':>8}")
    for row in result["results"]:
        m = row["total_ms"]
        print(f"{row['scene']:<22} {m['p50']:7.2f} {m['p95']:7.2f} {m['p99']:7.2f} "
              f"{m['max']:8.2f} {row['over_budget_16_67']:7d} "
              f"{row['active_frames']:3d}/{row['measured_frames']:<4d} {row['setup_ms']:8.1f}")
        print(f"  input/update {row['update_input_p50_ms']:.2f} / draw {row['draw_p50_ms']:.2f} / "
              f"present {row['present_p50_ms']:.2f} ms; peak {row['counts_peak']}; "
              f"digest {row['replay_digest']}")
    print("Software-only timing, excluding clock pacing. Active frames should equal measured frames.")


if __name__ == "__main__":
    main()
