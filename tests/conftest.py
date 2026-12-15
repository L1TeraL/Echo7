"""Shared pytest setup for the ECHO-7 game.

The tests run without a window or an audio device. They also use a throwaway
save file so a test run never touches the player's progress.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pygame  # noqa: E402
import pytest  # noqa: E402

from game import app as app_mod  # noqa: E402
from game import save as save_mod  # noqa: E402


class SilentAudio:
    """Stand-in for Audio: keeps the tests fast and device-independent."""

    enabled = False
    muted = True
    current_track = None

    def play(self, name: str, volume: float = 0.55) -> None:
        pass

    def music(self, name: str) -> None:
        pass

    def stop_music(self) -> None:
        pass

    def toggle_mute(self) -> bool:
        return self.muted


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(app_mod, "Audio", SilentAudio)
    monkeypatch.setattr(save_mod, "DEFAULT_PATH", str(tmp_path / "save.json"))
    application = app_mod.App(scale=1, headless=True)
    yield application
    pygame.quit()


def advance(app, seconds: float = 1.0, dt: float = 1 / 60) -> None:
    for _ in range(max(1, int(seconds / dt))):
        app.update(dt)
