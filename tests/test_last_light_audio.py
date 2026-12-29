"""Night ambience accessibility and independent mixer controls."""
from __future__ import annotations

import math
from array import array

import pygame
import pytest

from game import audio as audio_mod
from game import audio_synth as synth


def _rms(data) -> float:
    return math.sqrt(sum(x * x for x in data) / len(data)) / 32767


def _magnitude(data, hz) -> float:
    n = len(data)
    k = round(hz * n / synth.SR)
    phase = math.tau * k / n
    real = sum(x * math.cos(phase * i) for i, x in enumerate(data))
    imag = sum(x * math.sin(phase * i) for i, x in enumerate(data))
    return math.hypot(real, imag) / n


def test_soft_arena_is_low_seamless_and_quieter() -> None:
    normal = synth.build_ambience("arena")
    soft = synth.build_ambience("arena", intensity="soft")
    assert len(soft) == len(normal) == 8 * synth.SR
    assert soft == synth.build_ambience("arena", intensity="minimal")
    assert soft != normal
    assert max(map(abs, soft)) <= 0.09 * 32767
    assert _rms(soft) <= 0.036
    assert _rms(soft) < 0.5 * _rms(normal)
    max_step = max(abs(a - b) for a, b in zip(soft, soft[1:]))
    assert max_step <= 0.004 * 32767
    assert abs(soft[0] - soft[-1]) <= max_step
    assert abs(soft[1] - 2 * soft[0] + soft[-1]) <= max_step
    low = _magnitude(soft, 40)
    assert low > 0
    assert _magnitude(soft, 60) / low > 0.3
    for hz in (300, 500, 880, 990, 1318.5, 2000, 4000):
        assert _magnitude(soft, hz) / low < 1e-3


def test_intensity_synthesis_only_changes_arena() -> None:
    for name in ("cockpit", "colony", "station_day1", "station_day2", "station_day3"):
        normal = synth.build_ambience(name)
        assert synth.build_ambience(name, intensity="soft") == normal
        assert synth.build_ambience(name, intensity="minimal") == normal


@pytest.fixture
def mixer(monkeypatch):
    monkeypatch.delenv("ECHO7_AUDIO_DIR", raising=False)
    audio = audio_mod.Audio()
    assert audio.enabled
    # Long, silent stand-ins for music/one-shots avoid wall-clock timing races
    # while testing channels and gains; the ambience uses its real PCM loop.
    long_sound = pygame.mixer.Sound(buffer=array("h", [0] * (4 * synth.SR)).tobytes())
    monkeypatch.setattr(audio, "_get_music", lambda *_: long_sound)
    monkeypatch.setattr(audio, "_get_sfx", lambda *_: long_sound)
    yield audio
    pygame.mixer.quit()


def _channel(index):
    return pygame.mixer.Channel(index)


def test_modes_only_affect_night_ambience_and_preserve_other_channels(mixer) -> None:
    a = mixer
    a.music("watch_calm", fade_ms=0)
    a.ambience("arena", fade_ms=0)
    assert a.ambience_intensity == "soft"
    assert a.current_ambience == "arena"
    assert a.current_ambience_variant == "arena_soft"
    amb = _channel(audio_mod.CH_AMBIENCE)
    soft_track = amb.get_sound()
    music = _channel(audio_mod.CH_MUSIC)
    music_track = music.get_sound()
    music_starts = a.music_starts
    a.radio_cue("ПРОВЕРКА КАНАЛА", hold=5)
    a.play("alarm_hull", 0.5)
    a.play("shoot_impulse", 0.5)
    voice = _channel(audio_mod.CH_VOICE)
    warning = _channel(audio_mod.CH_WARNING)
    effect = _channel(audio_mod.RESERVED_CHANNELS)
    retained = [(ch, ch.get_sound(), ch.get_volume()) for ch in (music, voice, warning, effect)]
    soft_gain = amb.get_volume()
    a.set_ambience_intensity("minimal")
    assert amb.get_sound() is soft_track
    assert amb.get_volume() < soft_gain * 0.25
    a.set_ambience_intensity("normal")
    assert a.current_ambience == "arena"
    assert a.current_ambience_variant == "arena"
    assert amb.get_sound() is not soft_track
    a.set_ambience_intensity("soft")
    assert amb.get_sound() is soft_track
    assert amb.get_volume() == pytest.approx(soft_gain, abs=1 / 128)
    assert a.music_starts == music_starts and music.get_sound() is music_track
    for ch, sound, gain in retained:
        assert ch.get_busy() and ch.get_sound() is sound
        assert ch.get_volume() == gain

    a.clear_radio()
    a.stop_voice()
    a.ambience("cockpit", fade_ms=0)
    cockpit = amb.get_sound()
    cabin_gain = amb.get_volume()
    a.set_ambience_intensity("minimal")
    assert amb.get_sound() is cockpit
    assert amb.get_volume() < cabin_gain * 0.25
    a.ambience("colony", fade_ms=0)
    colony = amb.get_sound()
    colony_gain = amb.get_volume()
    a.set_ambience_intensity("normal")
    assert amb.get_sound() is colony
    assert amb.get_volume() == pytest.approx(colony_gain, abs=1 / 128)


def test_live_master_settings_are_independent_clamped_and_muted(mixer) -> None:
    a = mixer
    a.music("watch_calm", fade_ms=0)
    a.ambience("arena", fade_ms=0)
    a.play("alarm_hull", 0.5)
    a.play("shoot_impulse", 0.5)
    a.preview_play("shoot_impulse", 0.2)
    a.play_comm("comm_sova", 0.8)
    music, amb, voice, warn, preview, shot = map(_channel, (0, 1, 2, 3, 4, 5))
    tracks = [c.get_sound() for c in (music, amb, voice, warn, preview, shot)]
    a.set_audio_levels(music=0.25, ambience=0.2, sfx=0.4, voice=0.6)
    factor = a.duck_factor()
    for channel, want in ((music, 0.25 * factor), (amb, 0.2 * factor),
                          (voice, 0.8 * 0.6), (warn, 0.25),
                          (preview, 0.08), (shot, 0.2)):
        assert channel.get_volume() == pytest.approx(want, abs=1 / 128)
    assert [c.get_sound() for c in (music, amb, voice, warn, preview, shot)] == tracks
    a.set_audio_levels(music=-1, ambience=2, sfx=float("nan"))
    assert (a.music_volume, a.ambience_volume, a.sfx_volume, a.voice_volume) == (0, 1, 0.4, 0.6)
    a.toggle_mute()
    a.set_audio_levels(music=0.5, ambience=0.5)
    assert music.get_volume() == amb.get_volume() == 0
    a.toggle_mute()
    assert music.get_volume() > 0 and amb.get_volume() > 0


def test_settings_are_retained_without_device(monkeypatch) -> None:
    def unavailable(*_args, **_kwargs):
        raise pygame.error("no audio")
    monkeypatch.setattr(pygame.mixer, "init", unavailable)
    a = audio_mod.Audio()
    assert not a.enabled
    a.set_audio_levels(music=0.3, ambience=0.1, sfx=0.6, voice=0.4)
    a.set_ambience_intensity("minimal")
    a.set_ambience_intensity("unsupported")
    assert (a.music_volume, a.ambience_volume, a.sfx_volume, a.voice_volume) == (0.3, 0.1, 0.6, 0.4)
    assert a.ambience_intensity == "minimal"
