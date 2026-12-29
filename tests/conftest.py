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
    muted = False
    paused = False
    current_track = None
    current_ambience = None

    def __init__(self, *args, **kwargs) -> None:
        # Mutable state so title/settings tests can flip mute without audio.
        self.muted = False
        self.paused = False
        self.current_track = None
        self.current_ambience = None
        self.music_volume = 0.62
        self.ambience_volume = 0.50
        self.sfx_volume = 0.85
        self.voice_volume = 0.95
        self.ambience_intensity = "soft"
        self.calls: list[tuple] = []

    def play(self, name: str, volume: float = 0.55) -> None:
        self.calls.append(("play", name, volume))

    def music(self, name: str, fade_ms: int = 350) -> None:
        self.calls.append(("music", name))
        self.current_track = name

    def ambience(self, name: str, fade_ms: int = 450) -> None:
        self.calls.append(("ambience", name))
        self.current_ambience = name

    def stop_ambience(self, fade_ms: int = 350) -> None:
        self.current_ambience = None

    def stop_music(self, fade_ms: int = 400) -> None:
        self.current_track = None

    def toggle_mute(self) -> bool:
        self.muted = not self.muted
        return self.muted

    def set_audio_levels(self, *, music=None, ambience=None, sfx=None, voice=None) -> None:
        from game.audio import Audio
        for key, value in (("music", music), ("ambience", ambience), ("sfx", sfx), ("voice", voice)):
            attr = key + "_volume"
            setattr(self, attr, Audio._level(value, getattr(self, attr)))

    def set_ambience_intensity(self, mode: str) -> None:
        if mode in ("soft", "normal", "minimal"):
            self.ambience_intensity = mode

    def set_paused(self, paused: bool) -> None:
        self.paused = bool(paused)

    def set_duck(self, source: str, active: bool) -> None:
        pass

    def scene_change(self) -> None:
        self.paused = False

    def update(self, dt: float) -> None:
        pass

    def clear_radio(self) -> None:
        pass

    def radio_cue(self, text: str, who: str = "sova", hold: float = 2.2) -> None:
        pass

    def cue_dialogue_line(self, text: str, portrait: str) -> bool:
        return False

    def cue_archive_line(self, text: str) -> bool:
        return False

    def stop_voice(self) -> None:
        pass

    def voice_active(self) -> bool:
        return False

    def play_comm(self, name: str, volume: float = 0.5) -> None:
        pass

    def preview_play(self, name: str, volume: float = 0.2) -> None:
        pass

    def stop_preview(self) -> None:
        pass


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
