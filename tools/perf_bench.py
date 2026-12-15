"""Headless render benchmark for the visual pipeline (no display needed).

Usage:
    python tools/perf_bench.py [--frames 120]

Measures the pure-Python/pygame cost of drawing each key scene and of the
post-processing pass (grade + threshold bloom + grain + chroma + vignette).
The budget from the visual audit is 60 FPS (<= 16.6 ms total) with the
post-process itself <= 2.5 ms per frame.
"""
from __future__ import annotations

import argparse
import os
import statistics
import sys
import tempfile
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("ECHO7_DATA_DIR", tempfile.mkdtemp(prefix="echo7-bench-"))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from game import app as app_mod  # noqa: E402
from game import scenes, station  # noqa: E402
from tools import shots  # noqa: E402


def bench_scene(app, name: str, frames: int) -> tuple[float, float]:
    draw_ms: list[float] = []
    post_ms: list[float] = []
    for _ in range(frames):
        t0 = time.perf_counter()
        app.scene.draw(app.canvas)
        t1 = time.perf_counter()
        app._postprocess()
        t2 = time.perf_counter()
        draw_ms.append((t1 - t0) * 1000.0)
        post_ms.append((t2 - t1) * 1000.0)
    return statistics.mean(draw_ms), statistics.mean(post_ms)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=90)
    args = parser.parse_args(argv)

    app = app_mod.App(scale=1, headless=True)
    app.audio.muted = True
    results: list[tuple[str, float, float]] = []

    # Gameplay (final watch with boss)
    scene = scenes.PlayScene(app, __import__("game.waves", fromlist=["LEVEL_BY_INDEX"]).LEVEL_BY_INDEX[8])
    shots.populate_play(scene, watch=8, aim_target=(556, 148))
    app.scene = scene
    results.append(("gameplay (draw+post)", *bench_scene(app, "gameplay", args.frames)))

    # Final boss
    scene = scenes.PlayScene(app, __import__("game.waves", fromlist=["LEVEL_BY_INDEX"]).LEVEL_BY_INDEX[12])
    shots.populate_play(scene, watch=12, boss="shepherd", frame_time=20.0, aim_target=(468, 144))
    app.scene = scene
    results.append(("boss shepherd (draw+post)", *bench_scene(app, "boss", args.frames)))

    # Native daytime station
    scene = station.DayShiftScene(app, 1, 5, briefing=False)
    app.scene = scene
    results.append(("station day 1 (draw+post)", *bench_scene(app, "station", args.frames)))

    # Native station day 3 storm (many lights + weather)
    scene = station.DayShiftScene(app, 3, 12, briefing=False)
    app.scene = scene
    scene.atmo.flash = 0.9
    results.append(("station day 3 (draw+post)", *bench_scene(app, "station3", args.frames)))

    # Title splash
    scene = scenes.TitleScene(app)
    scene.on_enter()
    app.scene = scene
    results.append(("title (draw+post)", *bench_scene(app, "title", args.frames)))

    print(f"{'scene':<28} {'draw ms':>9} {'post ms':>9} {'total ms':>9} {'fps':>7}")
    for name, draw, post in results:
        total = draw + post
        print(f"{name:<28} {draw:9.2f} {post:9.2f} {total:9.2f} {1000.0 / max(total, 0.001):7.0f}")
    worst_post = max(post for _, _, post in results)
    worst_total = max(d + p for _, d, p in results)
    print(f"\nworst post-process: {worst_post:.2f} ms (budget 2.50 ms)")
    print(f"worst total frame:  {worst_total:.2f} ms (budget 16.67 ms for 60 FPS)")
    pygame.quit()


if __name__ == "__main__":
    main()
