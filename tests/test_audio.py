"""Soundscape tests for chapter one (procedural engine + scene wiring).

These tests verify routing, synthesis coverage, local-override fallbacks and
that every required event is wired to a distinct cue.  They cannot judge the
actual listening mix - that is noted separately in docs/audio_report.md.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import wave
from array import array
from pathlib import Path

import pygame
import pytest

from conftest import SilentAudio, advance
from game import audio as audio_mod
from game import audio_synth as synth
from game import intermission, scenes, settings as S, station, station_fx, station_repair
from game import station_story, story, voice_lines
from game.entities import Bullet, Meteor, Pickup, RayHazard
from game.scenes import PlayScene
from game.waves import LEVEL_BY_INDEX, LEVELS

ROOT = Path(__file__).resolve().parents[1]


class Rec(SilentAudio):
    """Recording fake audio used to assert scene wiring without a mixer."""

    def __init__(self) -> None:
        super().__init__()
        self.muted = False
        self.enabled = True
        self.log: list[tuple] = []
        self.stop_preview_calls = 0
        self._radio_active = False
        self.voice_starts = 0

    def play(self, name: str, volume: float = 0.55) -> None:
        self.log.append(("play", name, volume))

    def music(self, name: str, fade_ms: int = 350) -> None:
        self.log.append(("music", name))
        self.current_track = name

    def ambience(self, name: str, fade_ms: int = 450) -> None:
        self.log.append(("ambience", name))
        self.current_ambience = name

    def stop_music(self, fade_ms: int = 400) -> None:
        self.log.append(("stop_music",))
        self.current_track = None

    def stop_ambience(self, fade_ms: int = 350) -> None:
        self.log.append(("stop_ambience",))
        self.current_ambience = None

    def set_paused(self, paused: bool) -> None:
        self.log.append(("set_paused", bool(paused)))
        self.paused = bool(paused)

    def set_duck(self, source: str, active: bool) -> None:
        self.log.append(("set_duck", source, bool(active)))

    def scene_change(self) -> None:
        self.log.append(("scene_change",))
        self.paused = False
        self._radio_active = False

    def radio_cue(self, text: str, who: str = "sova", hold: float = 2.2) -> None:
        self.log.append(("radio_cue", text, who, hold))
        self._radio_active = True

    def clear_radio(self) -> None:
        self.log.append(("clear_radio",))
        self._radio_active = False

    def cue_dialogue_line(self, text: str, portrait: str) -> bool:
        self.log.append(("cue_dialogue_line", text, portrait))
        return False

    def cue_archive_line(self, text: str) -> bool:
        self.log.append(("cue_archive_line", text))
        return False

    def stop_voice(self) -> None:
        self.log.append(("stop_voice",))
        self._radio_active = False

    def voice_active(self) -> bool:
        return self._radio_active

    def preview_play(self, name: str, volume: float = 0.2) -> None:
        self.log.append(("preview_play", name, volume))

    def stop_preview(self) -> None:
        self.log.append(("stop_preview",))
        self.stop_preview_calls += 1

    # -- helpers -------------------------------------------------------
    def clear(self) -> None:
        self.log.clear()

    def names(self, method: str | None = None) -> list[str]:
        if method is None:
            return [entry[0] for entry in self.log]
        return [entry[1] for entry in self.log if entry[0] == method]

    def entries(self, method: str) -> list[tuple]:
        return [entry for entry in self.log if entry[0] == method]


def _use_rec(app) -> Rec:
    rec = Rec()
    app.audio = rec
    return rec


def _advance(app, seconds=1.0, dt=1 / 60) -> None:
    for _ in range(max(1, int(seconds / dt))):
        app.update(dt)


def _play_scene(app, level=1, **progress) -> PlayScene:
    app.progress.update(progress)
    scene = PlayScene(app, LEVEL_BY_INDEX[level])
    app.scene = scene
    scene.state = "play"
    scene.spawner.stopped = True
    scene.boss_warn = 0.0
    scene.arena.grace = 0.0
    return scene


def _sha(data: array) -> str:
    return hashlib.sha1(data.tobytes()).hexdigest()


def _write_wav(path: Path, seconds: float = 0.12) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = int(synth.SR * seconds)
    data = array("h", (int(8000 * __import__("math").sin(0.3 * i)) for i in range(frames)))
    with wave.open(str(path), "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(synth.SR)
        fh.writeframes(data.tobytes())


# ---------------------------------------------------------------------------
# Procedural catalogue
# ---------------------------------------------------------------------------

REQUIRED_SFX = {
    # weapons / hits / effects
    "shoot_impulse", "shoot_fan", "shoot_lancet", "shoot_plasma", "shoot_rifle",
    "plasma_explode", "hit_shield", "shield_ricochet", "hit_boss", "hit_boss_open",
    "hit_meteor", "hit_enemy", "hurt", "dash", "dash_ready",
    "explode_meteor", "shatter_plasma",
    # rewards / pickups
    "pickup_repair", "pickup_rapid", "pickup_triple", "pickup_shield", "shard",
    "reward", "watch_clear", "day_clear",
    # UI
    "ui", "ui_confirm", "ui_back", "ui_denied", "ui_toggle", "pause_in", "pause_out",
    "weapon_switch", "purchase_ok",
    # alarms / warps / boss cues
    "alarm_boss", "alarm_hull", "alarm_colony", "warp_enter", "warp_pulse",
    "warp_impact", "boss_materialize", "warp_end", "boss_phase", "boss_guard",
    "invuln_ping", "core_open", "herder_lunge_warn", "herder_dash_warn",
    "harvester_sweep_charge", "harvester_sweep_pass", "shepherd_ray_charge",
    "ray_fire", "shepherd_tp_compress", "shepherd_tp_vanish",
    "shepherd_tp_return", "boss_laser",
    # station
    "step_metal", "step_metal_carry", "door_slide", "charge_pickup",
    "charge_install", "kit_pickup", "enemy_alert", "spark_warn", "dust_lunge",
    "o2_low", "breath_low", "terminal_open", "terminal_close", "brush",
    "dust_return", "torch_weld", "torch_hot_warn", "torch_rupture",
    "valve_pressure", "valve_low", "valve_burst", "airlock_lock_1",
    "airlock_lock_2", "airlock_lock_3", "thunder_far", "thunder_near",
    "hull_groan", "day_fail",
    # comms / endings
    "comm_sova", "comm_soyka", "comm_shep", "comm_harvester", "comm_static",
    "comm_archive", "beacon_true", "beacon_duty", "beacon_silence", "defeat",
    "chapter_complete",
}


def test_procedural_catalogue_covers_every_required_cue() -> None:
    builders = set(synth.SFX_BUILDERS)
    assert REQUIRED_SFX <= builders
    # Legacy names from the pre-audio version are still valid cues.
    assert {"shoot", "enemy_shoot", "hit", "explode", "explode_big", "pickup",
            "dash", "hurt", "warning", "boss_phase", "boss_laser", "ui",
            "ui_big", "type"} <= builders


def test_every_procedural_cue_and_bed_synthesises_valid_pcm() -> None:
    for name, builder in synth.SFX_BUILDERS.items():
        data = builder()
        assert isinstance(data, array) and len(data) > 0, name
        assert data.typecode == "h", name
        assert max(abs(v) for v in data) <= 32767, name
    for name in synth.MUSIC_CONFIGS:
        data = synth.build_music(name)
        assert len(data) > synth.SR, name
        assert max(abs(v) for v in data) <= 32767, name
        assert max(abs(v) for v in data) > 1000, name
    for name in synth.AMBIENCE_BUILDERS:
        data = synth.build_ambience(name)
        assert data is not None and len(data) > synth.SR, name
        assert max(abs(v) for v in data) <= 32767, name
        assert max(abs(v) for v in data) > 500, name


def test_cockpit_ambience_is_seamless_quiet_low_hum_without_hiss_or_high_tones() -> None:
    data = synth.build_ambience("cockpit")
    assert data is not None and len(data) >= 7 * synth.SR
    n = len(data)
    peak = max(abs(v) for v in data)
    rms = (sum(v * v for v in data) / n) ** 0.5
    # Quiet: at most ~0.10 peak and ~0.045 RMS of full scale.
    assert peak <= 0.10 * 32767
    assert rms <= 0.045 * 32767
    # No sharp onsets: every sample-to-sample step is tiny.
    steps = [abs(data[i + 1] - data[i]) for i in range(n - 1)]
    max_step = max(steps)
    assert max_step <= 0.004 * 32767
    # No audible loop seam: last->first step is no larger than an inner step.
    seam_step = abs(data[0] - data[-1])
    assert seam_step <= max_step * 1.02
    # Seam curvature (second difference across the boundary) is also smooth.
    seam_curvature = abs(data[1] - 2 * data[0] + data[-1])
    assert seam_curvature <= max_step
    # Only the low 48/72/96 Hz partials are present; former 990-1320 Hz
    # telemetry tones and high-frequency hiss are absent.
    def magnitude(hz: float) -> float:
        import math as _math
        k = int(round(hz * 8.0))  # bin aligned to the 8 s loop
        re = sum(data[i] * _math.cos(_math.tau * k * i / n) for i in range(n))
        im = sum(data[i] * _math.sin(_math.tau * k * i / n) for i in range(n))
        return (re * re + im * im) ** 0.5 / n
    low = magnitude(48.0)
    assert low > 0 and magnitude(72.0) / low > 0.1 and magnitude(96.0) / low > 0.2
    for high_hz in (300.0, 500.0, 990.0, 1000.0, 1175.0, 1320.0, 2000.0, 4000.0):
        assert magnitude(high_hz) / low < 1e-3, high_hz


def test_required_sounds_are_audibly_distinct_waveforms() -> None:
    groups = [
        ("shoot_impulse", "shoot_fan", "shoot_lancet", "shoot_plasma"),
        ("explode_meteor", "shatter_plasma"),
        ("hit_shield", "shield_ricochet", "hurt", "hit_boss", "hit_boss_open"),
        ("pickup_repair", "pickup_rapid", "pickup_triple", "pickup_shield",
         "reward", "shard"),
        ("alarm_hull", "alarm_colony", "alarm_boss", "warning"),
        ("boss_phase", "boss_guard", "core_open", "invuln_ping"),
        ("herder_lunge_warn", "herder_dash_warn", "harvester_sweep_charge",
         "shepherd_ray_charge", "ray_fire"),
        ("shepherd_tp_compress", "shepherd_tp_vanish", "shepherd_tp_return"),
        ("brush", "dust_return", "torch_weld", "torch_hot_warn",
         "torch_rupture", "valve_pressure", "valve_burst",
         "airlock_lock_1", "airlock_lock_2", "airlock_lock_3"),
        ("beacon_true", "beacon_duty", "beacon_silence"),
        ("comm_sova", "comm_soyka", "comm_shep", "comm_archive", "comm_static"),
        ("ui", "ui_confirm", "ui_back", "ui_denied", "weapon_switch", "purchase_ok"),
    ]
    for group in groups:
        hashes = {name: _sha(synth.build_sfx(name)) for name in group}
        assert len(set(hashes.values())) == len(group), hashes


def test_music_uses_one_theme_with_different_densities() -> None:
    # Every chapter bed except the station underscore is built on the same
    # Am-F-C-G progression (the ending/duty/gameover beds deliberately alter
    # harmony for their narrative function).
    for name in ("title", "intermission", "cutscene", "watch_calm",
                 "watch_rhythm", "watch_late", "boss_intro", "boss_herder",
                 "boss_harvester", "boss_shepherd", "boss_shepherd_rage",
                 "ending_true", "chapter_complete", "credits", "station"):
        assert synth.MUSIC_CONFIGS[name]["chords"] == synth.THEME_CHORDS, name
    calm = synth.MUSIC_CONFIGS["watch_calm"]
    rhythm = synth.MUSIC_CONFIGS["watch_rhythm"]
    late = synth.MUSIC_CONFIGS["watch_late"]
    # Calm: no percussion/arp; mixed waves add rhythm; late thins percussion
    # and arp again while adding a low drone.
    assert calm.get("kick", "none") == "none" and calm.get("arp_per_beat", 0) == 0
    assert rhythm.get("kick") == "soft" and rhythm.get("arp_per_beat", 0) >= 2
    assert rhythm.get("hat") != "none"
    assert late.get("kick", "none") == "none" and late.get("arp_per_beat", 0) == 0
    assert late.get("drone", 0.0) > 0.0
    assert len({_sha(synth.build_music(n)) for n in ("watch_calm", "watch_rhythm", "watch_late")}) == 3


def test_three_endings_have_three_beacon_signal_versions() -> None:
    a, c, e = synth.BEACON_MOTIF
    true_cfg = synth.MUSIC_CONFIGS["ending_true"]
    duty_cfg = synth.MUSIC_CONFIGS["ending_duty"]
    silence_cfg = synth.MUSIC_CONFIGS["ending_silence"]
    # True: beacon A-C-E assembles and resolves.
    true_notes = [f for _b, f, _d in true_cfg["bell"]]
    assert true_notes[:3] == [a, c, e]
    assert true_cfg["chords"] == synth.THEME_CHORDS
    assert true_cfg.get("bell_harmony") is True
    # Duty: different, unresolved progression; never returns to the home chord.
    assert duty_cfg["chords"] == synth.DUTY_CHORDS
    assert duty_cfg["chords"][-1] != synth.THEME_CHORDS[0]
    assert [f for _b, f, _d in duty_cfg["bell"]][:3] == [a, c, e]
    # Silence: only A-C are allowed to sound, then the line is cut.
    silence_notes = [f for _b, f, _d in silence_cfg["bell"]]
    assert silence_notes == [a, c] and e not in silence_notes
    assert silence_cfg.get("cut_drop") is True
    # Standalone beacon cues differ and the shard quotes the same motif.
    assert _sha(synth.build_sfx("beacon_true")) != _sha(synth.build_sfx("beacon_duty"))
    assert _sha(synth.build_sfx("beacon_duty")) != _sha(synth.build_sfx("beacon_silence"))
    shard = synth.build_sfx("shard")
    assert len(shard) > 0 and _sha(shard) not in {
        _sha(synth.build_sfx("beacon_true")),
        _sha(synth.build_sfx("beacon_duty")),
        _sha(synth.build_sfx("beacon_silence")),
    }


def test_all_twelve_watches_map_to_their_real_wave_density() -> None:
    assert len(LEVELS) == S.WATCH_COUNT == 12
    for lv in LEVELS:
        window = lv.boss_at if lv.boss else lv.duration
        assert window > 0
        mixed = len(lv.enemy_weights) >= 2 and lv.max_enemies >= 3

        class Dummy:
            pass

        dummy = Dummy()
        dummy.level = lv
        dummy.play_t = 0.0
        assert PlayScene._watch_density(dummy) == "calm"
        dummy.play_t = window * 0.5
        assert PlayScene._watch_density(dummy) == ("rhythm" if mixed else "calm")
        dummy.play_t = window * 0.85
        assert PlayScene._watch_density(dummy) == "late"
    mixed_watches = [lv.index for lv in LEVELS
                     if len(lv.enemy_weights) >= 2 and lv.max_enemies >= 3]
    assert mixed_watches == [3, 4, 5, 6, 8, 9, 10, 11, 12]


# ---------------------------------------------------------------------------
# Voice phrase list
# ---------------------------------------------------------------------------

def _all_story_texts() -> set[str]:
    texts: set[str] = set()

    def collect(obj):
        if isinstance(obj, story.Line):
            texts.add(obj.text)
        elif isinstance(obj, dict):
            for value in obj.values():
                collect(value)
        elif isinstance(obj, (list, tuple)):
            for value in obj:
                collect(value)
        elif isinstance(obj, str):
            texts.add(obj)

    for name in dir(story):
        if name.isupper():
            collect(getattr(story, name))
    for name in dir(station_story):
        if name.isupper():
            collect(getattr(station_story, name))
    return texts


def test_voice_list_quotes_exact_existing_lines_and_unique_files() -> None:
    texts = _all_story_texts()
    ids = [line.id for line in voice_lines.VOICE_LINES]
    assert len(ids) == len(set(ids))
    for line in voice_lines.VOICE_LINES:
        assert line.text in texts, line.id
        assert line.filename == f"{line.id}.ogg"
        assert line.scene and line.trigger and line.intonation
    # Soyka and archive get only a handful of key phrases.
    soyka = [l for l in voice_lines.VOICE_LINES if l.character == voice_lines.SOYKA]
    archive = [l for l in voice_lines.VOICE_LINES if l.character == voice_lines.ARCHIVE]
    assert 4 <= len(soyka) <= 10
    assert 6 <= len(archive) <= 8
    # Every late Shepherd radio intrusion (watches 9-12) is listed.
    intrusion_texts = {
        text
        for watch, entries in story.SHEPHERD_INTRUSIONS.items()
        if watch >= 9
        for _frac, text in entries
    }
    shepherd_texts = {l.text for l in voice_lines.VOICE_LINES
                      if l.character == voice_lines.SHEPHERD}
    assert intrusion_texts <= shepherd_texts
    # Archive key phrases are exactly the first and last line of each log.
    for day in (1, 2, 3):
        first_id, last_id = voice_lines.ARCHIVE_LOG_VOICES[day]
        lines = station_story.CREW_LOGS[day]["lines"]
        assert voice_lines.voice_by_id(first_id).text == lines[0]
        assert voice_lines.voice_by_id(last_id).text == lines[-1]
    # The Shepherd has a day-3 station taunt and all three endings have lines.
    assert voice_lines.voice_by_id("shepherd_day3_taunt").text == station_story.SHEPHERD_TAUNTS[3].text
    for kind, info in story.ENDING_INFO.items():
        ending_texts = {line.text for line in info["lines"]}
        voiced = {l.text for l in voice_lines.VOICE_LINES if "Концовка" in l.scene and
                  (("«Свет»" in l.scene and kind == "true") or
                   ("«Долг»" in l.scene and kind == "duty") or
                   ("«Тишина»" in l.scene and kind == "silence"))}
        assert voiced <= ending_texts and voiced, kind


def test_audio_manifest_matches_synthesis_and_voice_catalogues() -> None:
    manifest = json.loads((ROOT / "assets" / "audio" / "manifest.json").read_text(encoding="utf-8"))
    folders = manifest["folders"]
    assert set(folders["music"]["keys"]) == set(synth.MUSIC_CONFIGS)
    assert folders["music"]["aliases"] == synth.MUSIC_ALIASES
    assert set(folders["ambience"]["keys"]) == set(synth.AMBIENCE_BUILDERS)
    assert set(folders["sfx"]["keys"]) == set(synth.SFX_BUILDERS)
    assert set(folders["voice"]["keys"]) == {l.id for l in voice_lines.VOICE_LINES}
    # The repository ships no external recordings, only the manifest/README.
    for folder in audio_mod.AUDIO_FOLDERS:
        directory = ROOT / "assets" / "audio" / folder
        assert directory.is_dir()
        for entry in directory.iterdir():
            assert entry.suffix.lower() not in audio_mod.AUDIO_EXTENSIONS, entry


# ---------------------------------------------------------------------------
# Real Audio engine (dummy SDL audio driver)
# ---------------------------------------------------------------------------

def _new_audio(monkeypatch, audio_dir: Path | None = None):
    if audio_dir is not None:
        monkeypatch.setenv("ECHO7_AUDIO_DIR", str(audio_dir))
    else:
        monkeypatch.delenv("ECHO7_AUDIO_DIR", raising=False)
    audio = audio_mod.Audio()
    assert audio.enabled, "dummy SDL audio driver should allow the mixer"
    return audio


def test_real_audio_music_does_not_restart_on_same_track_pause_or_mute(monkeypatch) -> None:
    audio = _new_audio(monkeypatch)
    audio.music("title")
    audio.ambience("colony")
    ch_music = pygame.mixer.Channel(0)
    ch_amb = pygame.mixer.Channel(1)
    assert audio.current_track == "title" and ch_music.get_busy()
    assert audio.current_ambience == "colony" and ch_amb.get_busy()
    starts = audio.music_starts
    sound_before = ch_music.get_sound()

    audio.music("title")
    audio.music("menu")  # alias -> title
    assert audio.music_starts == starts
    assert ch_music.get_sound() is sound_before

    full_volume = ch_music.get_volume()
    audio.set_paused(True)
    assert ch_music.get_busy() and ch_music.get_sound() is sound_before
    paused_volume = ch_music.get_volume()
    assert 0.0 < paused_volume < full_volume * 0.5
    assert ch_amb.get_volume() < 0.5 * audio.ambience_volume
    assert audio.music_starts == starts

    # Non-UI gameplay effects are suppressed while paused; UI stays audible.
    audio.play("shoot_impulse")
    assert all(not pygame.mixer.Channel(i).get_busy() for i in range(5, 8))
    audio.play("pause_out", 0.5)

    audio.set_paused(False)
    audio.music("title")
    assert audio.music_starts == starts
    assert ch_music.get_busy() and ch_music.get_sound() is sound_before
    assert ch_music.get_volume() == pytest.approx(full_volume, abs=1e-3)

    # M toggles everything silently without restarting the bed.
    assert audio.toggle_mute() is True
    assert ch_music.get_busy() and ch_music.get_volume() == 0.0
    assert ch_amb.get_volume() == 0.0
    audio.play("alarm_boss")
    audio.music("title")
    assert audio.music_starts == starts
    assert audio.toggle_mute() is False
    assert ch_music.get_busy() and ch_music.get_volume() > 0.0
    assert audio.music_starts == starts


def test_real_audio_warning_channel_is_isolated_and_cues_are_throttled(monkeypatch) -> None:
    audio = _new_audio(monkeypatch)
    audio.play("alarm_boss", 0.6)
    assert pygame.mixer.Channel(3).get_busy()
    warn_sound = pygame.mixer.Channel(3).get_sound()
    # A regular effect must not steal the warning channel.
    audio.play("step_metal", 0.4)
    assert pygame.mixer.Channel(3).get_busy()
    assert pygame.mixer.Channel(3).get_sound() is warn_sound
    busy = [i for i in range(5, audio_mod.TOTAL_CHANNELS)
            if pygame.mixer.Channel(i).get_busy()]
    assert busy and 3 not in busy
    # Rapid retriggers of a frequent cue are throttled to one active voice.
    audio._last_played.pop("hit_meteor", None)
    audio.play("hit_meteor", 0.3)
    audio.play("hit_meteor", 0.3)
    audio.play("hit_meteor", 0.3)
    active = [ch for ch in audio._active.get("hit_meteor", []) if ch.get_busy()]
    assert len(active) == 1
    # Warnings still replace each other on their own reserved channel.
    audio.play("alarm_hull", 0.5)
    assert pygame.mixer.Channel(3).get_busy()


def test_real_audio_voice_and_radio_duck_background_and_fall_back_to_comm(monkeypatch) -> None:
    audio = _new_audio(monkeypatch)
    audio.music("watch_calm")
    audio.ambience("cockpit")
    base_music = audio.duck_factor()
    assert base_music == pytest.approx(1.0)
    audio.set_duck("scene", True)
    scene_duck = audio.duck_factor()
    assert 0.5 < scene_duck < base_music

    # Key Soyka phrase without a recording: short comm fallback on voice bus.
    key_text = voice_lines.voice_by_id("soyka_ending_true_name").text
    assert audio.cue_dialogue_line(key_text, "pilot") is False
    assert pygame.mixer.Channel(2).get_busy()
    # A non-key Soyka line stays silent (and replaces the previous clip).
    audio.stop_voice()
    assert audio.cue_dialogue_line("ЧЬИ?", "pilot") is False
    assert not pygame.mixer.Channel(2).get_busy()
    # A SOVA line always has the calm dispatcher comm blip.
    assert audio.cue_dialogue_line("КРАСИВО. ТОЛЬКО ЭТО НЕ ОГОНЬ. ЭТО ИМЕНА.", "sova") is False
    assert pygame.mixer.Channel(2).get_busy()

    # Live radio line ducks the bed for its whole duration, then releases.
    audio.stop_voice()
    audio.set_duck("scene", False)
    audio.radio_cue("ТОЛЬКО КАМНИ. ДЫШИ РОВНО.", "sova", hold=1.0)
    assert audio.voice_active()
    assert audio.duck_factor() < 0.75
    for _ in range(19):
        audio.update(1 / 20)
    assert audio.voice_active()
    for _ in range(3):
        audio.update(1 / 20)
    # The short comm blip finishes in real time; wait for the dummy mixer.
    time.sleep(0.12)
    audio.update(1 / 60)
    assert not audio.voice_active()
    assert audio.duck_factor() == pytest.approx(1.0)
    # Shepherd intrusion uses its own short static intercept.
    audio.radio_cue(story.SHEPHERD_INTRUSIONS[11][0][1], "shepherd", hold=1.0)
    assert pygame.mixer.Channel(2).get_busy()
    audio.clear_radio()
    assert audio._radio_hold == 0.0
    time.sleep(0.20)  # let the short static intercept finish in real time
    audio.update(1 / 60)
    assert not audio.voice_active()


def test_real_audio_preview_is_quiet_dedicated_and_stoppable(monkeypatch) -> None:
    audio = _new_audio(monkeypatch)
    audio.preview_play("shoot_impulse", 0.2)
    ch = pygame.mixer.Channel(4)
    assert ch.get_busy()
    assert ch.get_volume() <= 0.2 * audio.sfx_volume + 1e-3
    audio.stop_preview()
    assert not ch.get_busy()


def test_real_audio_loads_local_overrides_and_falls_back_on_broken_files(monkeypatch, tmp_path) -> None:
    audio_dir = tmp_path / "audio"
    voice_id = "soyka_ending_true_name"
    _write_wav(audio_dir / "voice" / f"{voice_id}.wav")
    _write_wav(audio_dir / "music" / "title.wav")
    _write_wav(audio_dir / "ambience" / "arena.wav")
    _write_wav(audio_dir / "sfx" / "shard.wav")
    # Broken override: must fall back to procedural, never crash.
    (audio_dir / "voice").mkdir(parents=True, exist_ok=True)
    (audio_dir / "voice" / "sova_prologue_wake.ogg").write_bytes(b"not an ogg file")

    audio = _new_audio(monkeypatch, audio_dir)
    assert audio_mod.find_audio_file("voice", voice_id).endswith(f"{voice_id}.wav")
    audio.music("title")
    audio.ambience("arena")
    assert audio.current_track == "title" and audio.current_ambience == "arena"
    # Local recording replaces the comm blip and reports success.
    assert audio.cue_dialogue_line("Я ПОМНЮ ИМЯ. АРИНА. МОЮ СЕСТРУ ЗВАЛИ АРИНА.", "pilot") is True
    assert pygame.mixer.Channel(2).get_busy()
    # Broken voice file falls back to the procedural comm blip.
    audio.stop_voice()
    assert audio.cue_dialogue_line("СОЙКА. ПРОСЫПАЙСЯ. СМЕНА НАЧАЛАСЬ.", "sova") is False
    assert pygame.mixer.Channel(2).get_busy()
    # Local sfx override plays through the normal cue path.
    audio.play("shard", 0.6)
    assert "shard" in audio.sounds and audio.sounds["shard"] is not None
    # Unreadable music override still falls back to procedural music.
    (audio_dir / "music" / "title.wav").write_bytes(b"broken")
    audio.mixer_reset = True
    audio2 = _new_audio(monkeypatch, audio_dir)
    audio2.music("title")
    assert audio2.current_track == "title" and pygame.mixer.Channel(0).get_busy()


def test_real_audio_survives_missing_audio_device(monkeypatch) -> None:
    def broken_init(*args, **kwargs):
        raise pygame.error("no audio device")

    monkeypatch.setattr(pygame.mixer, "init", broken_init)
    audio = audio_mod.Audio()
    assert audio.enabled is False
    # Every public method must be a safe no-op without a device.
    audio.music("title")
    audio.ambience("colony")
    audio.play("shoot_impulse")
    audio.play("alarm_boss")
    audio.set_paused(True)
    audio.set_paused(False)
    audio.set_duck("scene", True)
    assert audio.toggle_mute() is True
    assert audio.toggle_mute() is False
    audio.cue_dialogue_line("СОЙКА. ПРОСЫПАЙСЯ. СМЕНА НАЧАЛАСЬ.", "sova")
    audio.cue_archive_line("АРИНА, СМОТРИТЕЛЬ. ДЕНЬ 114.")
    audio.radio_cue("ТОЛЬКО КАМНИ. ДЫШИ РОВНО.", "sova", 1.0)
    audio.update(0.1)
    audio.clear_radio()
    audio.stop_voice()
    audio.preview_play("shoot_impulse")
    audio.stop_preview()
    audio.scene_change()
    audio.stop_ambience()
    audio.stop_music()
    assert audio.current_track is None


# ---------------------------------------------------------------------------
# Scenes: title/menu/settings, pause, watches, transitions
# ---------------------------------------------------------------------------

def test_title_menu_uses_colony_bed_beacon_theme_and_distinct_ui_sounds(app) -> None:
    app.audio = Rec()
    app.scene = scenes.TitleScene(app)
    app.scene.on_enter()
    assert "music" in app.audio.names() and app.audio.entries("music")[-1][1] == "title"
    assert app.audio.entries("ambience")[-1][1] == "colony"
    title = app.scene
    title.selected = 1
    title.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN))
    title.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP))
    assert app.audio.names("play")[-2:] == ["ui", "ui"]
    title.settings_open = True
    title.settings_index = 0
    title.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT))
    assert "ui_toggle" in app.audio.names("play")
    title.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert app.audio.names("play")[-1] == "ui_back"
    title.settings_open = False
    title.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert app.audio.names("play")[-1] == "ui_confirm"


def test_pause_muffles_world_and_resume_does_not_restart_music(app) -> None:
    rec = _use_rec(app)
    app.start_watch(1, intro=False)
    _advance(app, 0.5)
    scene = app.scene
    assert isinstance(scene, PlayScene)
    assert rec.current_track == "watch_calm"
    track = rec.current_track
    rec.clear()
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert scene.paused
    assert ("set_paused", True) in rec.log
    assert rec.entries("music") == []  # pause never restarts/re-selects a track
    scene.update(0.5)
    assert rec.entries("music") == []
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert not scene.paused
    assert ("set_paused", False) in rec.log
    scene.update(1 / 60)
    assert rec.current_track == track
    assert rec.entries("music") == []  # same density: no music bus call at all


def test_combat_cues_weapons_shield_hull_dash_criticals_and_pickups(app) -> None:
    rec = _use_rec(app)
    app.progress["owned_weapons"] = ["impulse", "fan", "lancet", "plasma"]
    scene = _play_scene(app, 1)
    scene.player.max_hull = 100
    scene.player.hull = 100
    scene.colony_max = 100
    scene.colony_hull = 100

    for weapon, expected in (
        ("impulse", "shoot_impulse"), ("fan", "shoot_fan"),
        ("lancet", "shoot_lancet"), ("plasma", "shoot_plasma"),
    ):
        rec.clear()
        scene.player.weapon = weapon
        scene.player.fire_t = 0.0
        scene.player.fire(scene)
        assert rec.names("play") == [expected]

    # Shield absorbs with a glassy cue; the next hit reaches the hull ("hurt").
    rec.clear()
    scene.player.shield = 1
    scene.player.invuln = 0.0
    scene.player.hull = 80
    scene.bullets = [Bullet(scene.player.pos.x, scene.player.pos.y, 0, 0, friendly=False, damage=8)]
    scene.collide()
    assert "hit_shield" in rec.names("play") and "hurt" not in rec.names("play")
    assert scene.player.hull == 80 and scene.player.shield == 0
    scene.player.invuln = 0.0
    scene.bullets = [Bullet(scene.player.pos.x, scene.player.pos.y, 0, 0, friendly=False, damage=8)]
    scene.collide()
    assert "hurt" in rec.names("play") and scene.player.hull == 72

    # Dash cooldown finishing plays the ready chirp once.
    rec.clear()
    scene.spawner.stopped = False  # keep the watch from auto-clearing
    scene.player.dash_cd = 0.02
    scene._dash_was_cooling = False
    scene.update(1 / 60)
    scene.update(0.05)
    assert rec.names("play").count("dash_ready") == 1
    scene.spawner.stopped = True

    # Critical hull and colony have distinct periodic alarms, not per-frame spam.
    rec.clear()
    scene.player.hull = 20
    scene.colony_hull = 20
    scene._hull_crit = False
    scene._colony_crit = False
    for _ in range(60):
        scene._update_alarms(1 / 60)
    hull_alarms = rec.names("play").count("alarm_hull")
    colony_alarms = rec.names("play").count("alarm_colony")
    assert hull_alarms == 1 and colony_alarms == 1
    for _ in range(140):
        scene._update_alarms(1 / 60)
    assert rec.names("play").count("alarm_colony") >= 2

    # In the orbital arena the colony is safe: its alarm never fires.
    rec.clear()
    scene.arena.active = True
    scene.state = "play"
    scene.colony_hull = 10
    scene.player.hull = scene.player.max_hull
    scene._colony_crit = False
    for _ in range(120):
        scene._update_alarms(1 / 60)
    assert "alarm_colony" not in rec.names("play")
    scene.arena.active = False

    # Normal meteor breakup and plasma full shatter are different cues.
    rec.clear()
    meteor = Meteor(200, "medium")
    scene.kill_meteor(meteor)
    shatter = Meteor(200, "medium")
    scene.kill_meteor(shatter, shattered=True)
    assert rec.names("play") == ["explode_meteor", "shatter_plasma"]

    # Rewards/powerups/shard are separate; combo links and counters stay silent.
    rec.clear()
    scene.add_kill(50, 10, 10)
    scene.add_sparks(3, 10, 10, show=True)
    assert rec.entries("play") == []
    scene.pickups = [
        Pickup(scene.player.pos.x, scene.player.pos.y, kind)
        for kind in ("repair", "rapid", "triple", "shield", "shard")
    ]
    scene.collide()
    pickups = [n for n in rec.names("play") if n.startswith("pickup_") or n == "shard"]
    assert pickups == ["pickup_repair", "pickup_rapid", "pickup_triple",
                       "pickup_shield", "shard"]


def test_watch_music_density_changes_with_real_waves_not_every_frame(app) -> None:
    rec = _use_rec(app)
    scene = _play_scene(app, 4)
    scene.on_enter()
    rec.clear()
    scene._music_key = None
    lv = LEVEL_BY_INDEX[4]
    window = lv.boss_at
    for frac in (0.05, 0.10, 0.50, 0.55, 0.80, 0.85, 0.90):
        scene.play_t = window * frac
        for _ in range(30):  # simulated frames inside the same density
            scene._sync_music()
    music_calls = rec.names("music")
    assert music_calls == ["watch_calm", "watch_rhythm", "watch_late"]


@pytest.mark.parametrize("level,expected_mid", [
    (1, "watch_calm"), (2, "watch_calm"), (3, "watch_rhythm"),
    (4, "watch_rhythm"), (5, "watch_rhythm"), (6, "watch_rhythm"),
    (7, "watch_calm"), (8, "watch_rhythm"), (9, "watch_rhythm"),
    (10, "watch_rhythm"), (11, "watch_rhythm"), (12, "watch_rhythm"),
])
def test_all_twelve_watches_choose_expected_middle_density(app, level, expected_mid) -> None:
    rec = _use_rec(app)
    scene = _play_scene(app, level)
    lv = LEVEL_BY_INDEX[level]
    window = lv.boss_at if lv.boss else lv.duration
    scene.play_t = window * 0.5
    scene._music_key = None
    scene._sync_music()
    assert rec.current_track == expected_mid


def test_radio_cues_duck_until_line_changes_and_queue_waits(app) -> None:
    rec = _use_rec(app)
    scene = _play_scene(app, 5)
    scene.radio_cues = []  # isolate the manual queue from scheduled live radio
    rec.clear()
    scene.radio("ПЕРВАЯ РЕПЛИКА.", "sova", 1.0)
    scene.radio("ВТОРАЯ РЕПЛИКА.", "sova", 1.0)
    cues = rec.entries("radio_cue")
    assert len(cues) == 1 and cues[0][1] == "ПЕРВАЯ РЕПЛИКА."
    assert cues[0][3] == pytest.approx(1.0)
    for _ in range(70):
        scene.update(1 / 60)
        scene.state = "play"
    cues = rec.entries("radio_cue")
    assert [c[1] for c in cues] == ["ПЕРВАЯ РЕПЛИКА.", "ВТОРАЯ РЕПЛИКА."]
    for _ in range(170):
        scene.update(1 / 60)
        scene.state = "play"
    assert ("clear_radio",) in rec.log


def test_boss_transition_audio_is_synchronised_with_existing_beats(app) -> None:
    rec = _use_rec(app)
    scene = _play_scene(app, 4)
    scene.state = "play"
    scene.spawner.stopped = False
    rec.clear()
    scene.spawn_boss("herder")
    assert rec.entries("play")[-1][1] == "alarm_boss"
    assert rec.entries("music")[-1][1] == "boss_intro"
    assert scene.state == "boss_intro"
    # First update cues the boss intro line without per-frame repeats.
    scene.update(1 / 60)
    first_cues = len(rec.entries("cue_dialogue_line"))
    scene.update(1 / 60)
    assert first_cues == 1 and len(rec.entries("cue_dialogue_line")) == 1
    rec.clear()
    scene.finish_boss_intro()
    assert scene.state == "arena_enter"
    assert rec.entries("ambience")[-1][1] == "arena"
    assert rec.entries("music")[-1][1] == "boss_herder"
    play_names = rec.names("play")
    assert play_names.count("warp_enter") == 1
    assert "alarm_colony" not in play_names
    for _ in range(180):
        if scene.state != "arena_enter":
            break
        scene.update(1 / 60)
    assert scene.state == "play"
    play_names = rec.names("play")
    assert play_names.index("warp_enter") < play_names.index("warp_pulse")
    assert play_names.index("warp_pulse") < play_names.index("warp_impact")
    assert play_names.index("warp_impact") < play_names.index("boss_materialize")
    assert play_names.index("boss_materialize") < play_names.index("warp_end")
    assert "alarm_colony" not in play_names


def test_herder_lunge_signal_and_core_open_are_distinct(app) -> None:
    rec = _use_rec(app)
    scene = _play_scene(app, 4)
    scene.debug_enter_arena("herder", skip_transition=True)
    boss = scene.boss
    scene.arena.grace = 0.0
    scene.boss_warn = 0.0
    rec.clear()
    boss._start_lunge_warn(scene)
    assert rec.entries("play")[-1][1] == "herder_lunge_warn"
    for _ in range(90):
        boss.update(1 / 60, scene)
        if boss.dash_state == "recover":
            break
    assert boss.weak_point_open
    names = rec.names("play")
    assert "herder_lunge_warn" in names and "core_open" in names
    rec.clear()
    boss.dash_state = "idle"
    boss.pattern = 2  # phase-1 cycle index of the long dash_charge
    boss.attack(scene)
    assert rec.names("play")[-1] == "herder_dash_warn"


def test_harvester_long_sweep_tone_pass_and_core_open(app) -> None:
    rec = _use_rec(app)
    scene = _play_scene(app, 9)
    scene.debug_enter_arena("harvester", skip_transition=True)
    boss = scene.boss
    scene.arena.grace = 0.0
    rec.clear()
    boss._start_sweep_warn(scene)
    assert rec.names("play")[-1] == "harvester_sweep_charge"
    charge = synth.build_sfx("harvester_sweep_charge")
    assert len(charge) / synth.SR >= 0.85  # sustained build-up, not a blip
    states = []
    for _ in range(300):
        boss._move(1 / 60, scene)
        states.append(boss.move_state)
        if boss.move_state == "sweep_recover":
            break
    names = rec.names("play")
    assert "harvester_sweep_pass" in names and "core_open" in names
    assert names.index("harvester_sweep_charge") < names.index("harvester_sweep_pass")
    assert "sweep" in states and "sweep_recover" in states


def test_shepherd_ray_teleport_shield_and_state_cues(app) -> None:
    rec = _use_rec(app)
    scene = _play_scene(app, 12)
    scene.debug_enter_arena("shepherd", skip_transition=True)
    boss = scene.boss
    scene.arena.grace = 0.0
    scene.boss_warn = 0.0

    # Ray: charge at cast, fire when the RayHazard crosses warn -> active.
    rec.clear()
    boss._execute_attack(scene, "ray_lance")
    assert "shepherd_ray_charge" in rec.names("play")
    rays = [hz for hz in scene.hazards if isinstance(hz, RayHazard)]
    assert rays
    ray = rays[0]
    ray.tracking = False
    ray.update(ray.warn + 0.01, scene)
    assert "ray_fire" in rec.names("play")

    # Teleport: compress -> vanish -> return.
    rec.clear()
    boss.teleport_state = "idle"
    boss._start_teleport(scene)
    assert rec.names("play")[-1] == "shepherd_tp_compress"
    boss.teleport_t = 0.001
    boss._update_teleport(1 / 60, scene)
    assert boss.teleport_state == "gone"
    assert rec.names("play")[-1] == "shepherd_tp_vanish"
    boss.teleport_t = 0.001
    boss._update_teleport(1 / 60, scene)
    assert boss.teleport_state == "idle"
    assert rec.names("play")[-1] == "shepherd_tp_return"

    # Shield: blocked arc ricochets without damage; open sector hits.
    import math
    boss.entering = False
    boss.phase = 2
    boss.teleport_state = "idle"
    boss.invuln_t = 0.0
    boss.guard_70_used = True
    boss.guard_35_used = True
    boss.hp = 200
    r = boss.shield_radius
    blocked_pos = (boss.pos.x - math.cos(boss.shield_angle) * r,
                   boss.pos.y - math.sin(boss.shield_angle) * r)
    open_pos = (boss.pos.x + math.cos(boss.shield_angle) * r,
                boss.pos.y + math.sin(boss.shield_angle) * r)
    rec.clear()
    hp = boss.hp
    boss.damage(1, scene, hit_pos=blocked_pos)
    assert boss.hp == hp
    assert "shield_ricochet" in rec.names("play")
    boss.damage(1, scene, hit_pos=open_pos)
    assert boss.hp == hp - 1
    assert "hit_boss_open" in rec.names("play") and "shield_ricochet" not in rec.names("play")[-1:]

    # Phase change, invulnerability guard and vulnerability are distinct cues.
    rec.clear()
    scene.handle_boss_phase("shepherd", 3, boss)
    boss.invuln_t = 0.5
    boss.damage(1, scene, hit_pos=open_pos)
    boss.hp = int(boss.max_hp * 0.69)
    boss.guard_70_used = False
    boss.invuln_t = 0.0
    boss._maybe_enter_guard(scene)
    names = rec.names("play")
    assert "boss_phase" in names and "core_open" in names
    assert "invuln_ping" in names and "boss_guard" in names
    assert len({"boss_phase", "boss_guard", "core_open", "invuln_ping"}) == 4


# ---------------------------------------------------------------------------
# Station days, repair and oxygen
# ---------------------------------------------------------------------------

def test_three_days_have_distinct_music_ambience_and_events(app) -> None:
    rec = _use_rec(app)
    for day, amb in ((1, "station_day1"), (2, "station_day2"), (3, "station_day3")):
        rec.clear()
        scene = station.DayShiftScene(app, day, day + 5, briefing=False)
        app.scene = scene
        scene.on_enter()
        assert rec.entries("music")[-1][1] == "station"
        assert rec.entries("ambience")[-1][1] == amb

    # Atmosphere::update lightning chooses different thunder for days 2 and 3.
    for day, expected in ((2, "thunder_far"), (3, "thunder_near")):
        rec.clear()
        scene = station.DayShiftScene(app, day, 5, briefing=False)
        app.scene = scene
        scene.state = "play"
        scene.atmo.next_bolt = 0.0
        scene.atmo.update(0.1, scene, 1.0, 0.0)
        assert expected in rec.names("play")


def test_station_steps_doors_charges_attack_signals_and_oxygen_breath(app) -> None:
    rec = _use_rec(app)
    scene = station.DayShiftScene(app, 1, 5, briefing=False)
    app.scene = scene
    scene.oxygen = scene.oxygen_max
    scene.enemies.clear()
    scene.player.pos.update(*scene.player_start)
    scene.player.vel.update(0, 0)
    before = scene.player.pos.x
    app.held.add(pygame.K_d)
    for _ in range(40):
        scene.update(1 / 60)
    app.held.clear()
    assert scene.player.pos.x > before
    assert "step_metal" in rec.names("play")
    rec.clear()
    scene.carrying = True
    scene.player.pos.update(*scene.player_start)
    scene.player.vel.update(0, 0)
    app.held.add(pygame.K_d)
    for _ in range(40):
        scene.update(1 / 60)
    app.held.clear()
    assert "step_metal_carry" in rec.names("play")

    # Doors and enemy alert on first entry into another room.
    scene.carrying = False
    rec.clear()
    scene.enemies.clear()
    scene._enter_room("b")
    assert "door_slide" in rec.names("play")
    assert "enemy_alert" in rec.names("play")

    # Attack telegraphs: spark charge-up and dust lunge.
    rec.clear()
    spark = station.StationEnemy("spark", scene.player.pos.x + 120, scene.player.pos.y, 1)
    spark.fire_t = 0.4
    spark.update(1 / 60, scene)
    assert "spark_warn" in rec.names("play")
    dust = station.StationEnemy("dust", scene.player.pos.x + 8, scene.player.pos.y, 1)
    dust.melee_t = 0.0
    dust.update(1 / 60, scene)
    assert "dust_lunge" in rec.names("play")

    # Low oxygen only: breathing is absent at full O2 and appears when low.
    rec.clear()
    scene._low_o2_active = False
    scene.oxygen = scene.oxygen_max
    for _ in range(120):
        scene._update_audio_state(1 / 60)
    assert "breath_low" not in rec.names("play")
    rec.clear()
    scene.oxygen = scene.oxygen_max * 0.25
    scene._low_o2_active = False
    for _ in range(90):
        scene._update_audio_state(1 / 60)
    assert rec.names("play").count("o2_low") == 1
    breaths = rec.names("play").count("breath_low")
    assert breaths == 1  # periodic, not a constant loop


def test_station_charge_carry_and_install_cues(app) -> None:
    rec = _use_rec(app)
    scene = station.DayShiftScene(app, 2, 9, briefing=False)
    app.scene = scene
    scene.state = "play"
    scene.enemies.clear()
    scene.radio_line = None
    scene.radio_queue.clear()
    crate = next(t for t in scene.tasks if t.kind == "crate")
    scene.player.pos.update(crate.x, crate.y)
    scene.current_room = crate.room
    scene.keys = scene.build_keys()
    rec.clear()
    scene.interact()
    assert crate.done and scene.carrying
    assert "charge_pickup" in rec.names("play")
    socket = next(t for t in scene.tasks if t.kind == "socket")
    scene.player.pos.update(socket.x, socket.y)
    scene.current_room = socket.room
    rec.clear()
    scene.interact()
    assert socket.done and socket.filled and not scene.carrying
    assert "charge_install" in rec.names("play")


def test_repair_minigames_have_distinct_tool_warning_and_failure_cues(app) -> None:
    rec = _use_rec(app)
    scene = station.DayShiftScene(app, 1, 5, briefing=False)
    app.scene = scene
    scene.state = "play"
    scene.enemies.clear()
    scene.oxygen = scene.oxygen_max
    scene.radio_line = None
    scene.radio_queue.clear()

    # Panel: brush strokes and wind returning dust.
    panel = next(t for t in scene.tasks if t.kind == "panel")
    focus = station_repair.FocusRepair(scene, panel)
    scene.focus = focus
    app.held.add(pygame.K_e)
    blob = focus.blobs[0]
    focus.cursor.update(blob["x"], blob["y"])
    focus.t = 1.0
    rec.clear()
    for _ in range(10):
        scene.keys = scene.build_keys()
        focus.update(1 / 60, scene)
    assert "brush" in rec.names("play")
    rec.clear()
    focus.wind_t = 0.0
    focus.blobs[0]["clean"] = 0.5
    focus.update(1 / 60, scene)
    assert "dust_return" in rec.names("play")
    app.held.discard(pygame.K_e)
    scene.focus = None

    # Welding: torch crackle, red-zone warning, rupture.
    crack = next(t for t in scene.tasks if t.kind == "crack")
    weld = station_repair.FocusRepair(scene, crack)
    scene.focus = weld
    app.held.add(pygame.K_e)
    weld.t = 1.0
    weld.cursor.update(*weld.points[0])
    for _ in range(3):
        weld.sfx_t = 0.0
        weld.heat = station_repair.HEAT_CAPACITY * 0.82
        weld.update(1 / 60, scene)
    names = rec.names("play")
    assert "torch_weld" in names and "torch_hot_warn" in names
    rec.clear()
    weld.heat = station_repair.HEAT_CAPACITY
    weld.update(1 / 60, scene)
    assert "torch_rupture" in rec.names("play")
    app.held.discard(pygame.K_e)
    scene.focus = None

    # Airlock: pressure hiss, low-pressure warning, three pitched lock clicks, rupture.
    # Use a lighter day-3 airlock task directly.
    task = station.Task("airlock", "b", 100.0, 100.0, need=5.0, label="ШЛЮЗ")
    valve = station_repair.FocusRepair(scene, task)
    rec.clear()
    scene.keys = {"interact": False, "fire": False}
    valve.pressure = 60.0
    valve.t = 1.0
    valve.sfx_t = 0.0
    valve.update(1 / 60, scene)
    assert "valve_pressure" in rec.names("play")
    rec.clear()
    valve.pressure = 25.0
    valve.valve_warn_t = 0.0
    valve.update(1 / 60, scene)
    assert "valve_low" in rec.names("play")
    # Rupture before the third lock finishes (after completion the valve is sealed).
    rec.clear()
    valve.locks = 2
    valve.done = False
    valve.pressure = station_repair.PRESSURE_RUPTURE + 1.0
    valve.update(1 / 60, scene)
    assert "valve_burst" in rec.names("play") and valve.pressure == pytest.approx(18.0)
    # Three separate lock clicks with their own pitches.
    valve.done = False
    rec.clear()
    for lock_no in (1, 2, 3):
        valve.locks = lock_no - 1
        valve.lock_t = station_repair.LOCK_TIME - 0.001
        valve.pressure = 60.0
        valve.sfx_t = 5.0  # suppress pressure hiss so the click is isolated
        valve.valve_warn_t = 5.0
        valve.update(1 / 60, scene)
        assert valve.locks == lock_no
    names = rec.names("play")
    assert names == ["airlock_lock_1", "airlock_lock_2", "airlock_lock_3"]
    # Day fail / clear cues
    rec.clear()
    scene.fail_day("КИСЛОРОД")
    assert "day_fail" in rec.names("play")


def test_archive_log_voices_only_first_and_last_lines(app) -> None:
    rec = _use_rec(app)
    scene = station.DayShiftScene(app, 1, 5, briefing=False)
    app.scene = scene
    scene.state = "play"
    scene.enemies.clear()
    scene.oxygen = scene.oxygen_max
    rec.clear()
    log = scene.logs[0]
    scene.read_log(log)
    assert "terminal_open" in rec.names("play")
    assert rec.entries("cue_archive_line")[-1][1] == log.lines[0]
    scene._update_log_audio(1.0)
    assert len(rec.entries("cue_archive_line")) == 1
    scene._update_log_audio(1.5)
    assert rec.entries("cue_archive_line")[-1][1] == log.lines[-1]
    assert len(rec.entries("cue_archive_line")) == 2
    rec.clear()
    scene.close_log()
    assert "terminal_close" in rec.names("play")


# ---------------------------------------------------------------------------
# Intermission, workshop, preview, endings, defeat, credits
# ---------------------------------------------------------------------------

def test_intermission_workshop_purchase_refusal_switch_and_preview_stop(app) -> None:
    rec = _use_rec(app)
    app.last_watch_summary = {"watch": 1, "score": 100, "shards": 0, "sparks": 5}
    app.progress["sparks"] = 50
    app.progress["unlocked"] = 8
    scene = intermission.IntermissionScene(app, 1)
    app.scene = scene
    scene.on_enter()
    assert rec.current_track == "intermission"
    assert rec.current_ambience == "colony"
    rec.clear()
    assert scene.quick_select(3) is False  # plasma unowned
    assert rec.names("play") == ["ui_denied"]
    rec.clear()
    scene.open_weapons()
    assert rec.names("play") == ["ui_confirm"]
    rec.clear()
    scene.weapon_index = 3  # plasma, not owned
    assert scene.activate_weapon() is False
    assert rec.names("play") == ["ui_denied"]
    rec.clear()
    scene.close_weapons()
    assert rec.names("play") == ["ui_back"]

    # Workshop: purchase, refusal, active selection, preview audio + stop.
    scene.open_workshop()
    panel = scene.workshop
    assert panel is not None
    panel.tab = 0
    panel.row_index = 1  # fan (80 sparks) - not enough with 50
    rec.clear()
    assert panel.activate() == "rejected"
    assert "ui_denied" in rec.names("play")
    app.progress["sparks"] = 200
    rec.clear()
    result = panel.activate()
    assert result == "bought"
    assert "purchase_ok" in rec.names("play")
    for _ in range(4):
        panel.update(0.5)
    previews = [e for e in rec.entries("preview_play")]
    assert previews and all(e[2] <= 0.2 for e in previews)  # quiet preview
    # Changing the previewed row stops the old preview sound.
    rec.clear()
    panel.row_index = 2
    panel.update(1 / 60)
    assert rec.stop_preview_calls >= 1
    # Closing the panel stops preview and plays the back cue.
    rec.clear()
    e = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)
    assert panel.handle_event(e) == "close"
    assert rec.stop_preview_calls >= 1
    assert "ui_back" in rec.names("play")


@pytest.mark.parametrize("kind", ["true", "duty", "silence"])
def test_three_endings_use_their_own_music_and_beacon_signal(app, kind) -> None:
    rec = _use_rec(app)
    app.show_ending(kind)
    _advance(app, 0.5)
    scene = app.scene
    assert isinstance(scene, scenes.CutsceneScene)
    assert rec.current_track == f"ending_{kind}"
    assert f"beacon_{kind}" in rec.names("play")
    # The first line is cued once and skipping the cutscene stops any voice.
    assert rec.entries("cue_dialogue_line")
    rec.clear()
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert ("stop_voice",) in rec.log
    _advance(app, 0.5)
    epilogue = app.scene
    assert isinstance(epilogue, scenes.EpilogueScene)
    assert rec.entries("music")[-1][1] == f"ending_{kind}"
    assert f"beacon_{kind}" in rec.names("play")
    assert epilogue.kind == kind
    rec.clear()
    epilogue.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    _advance(app, 0.5)
    assert isinstance(app.scene, scenes.CreditsScene)
    assert rec.current_track == "credits"
    assert rec.current_ambience == "colony"


def test_defeat_chapter_complete_and_final_watch_loss_flow(app) -> None:
    rec = _use_rec(app)
    app.start_watch(3, intro=False)
    _advance(app, 0.5)
    rec.clear()
    app.game_over("hull", {"watch": 3, "score": 10, "kills": 1, "shards": 0, "best_combo": 1})
    _advance(app, 0.5)
    assert isinstance(app.scene, scenes.GameOverScene)
    assert rec.current_track == "gameover"
    assert "defeat" in rec.names("play")
    rec.clear()
    app.scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    _advance(app, 0.5)
    assert isinstance(app.scene, scenes.TitleScene)
    assert rec.current_track == "title" and rec.current_ambience == "colony"
    assert ("scene_change",) in rec.log

    # Losing watch 12 goes straight into the silence ending.
    class Chapter:
        title = "Глава 1 завершена"
        subtitle = "ПЕРВАЯ ГЛАВА"

    app.current_watch = 12
    rec.clear()
    app.show_chapter_complete(Chapter())
    _advance(app, 0.5)
    assert isinstance(app.scene, scenes.ChapterCompleteScene)
    assert rec.current_track == "chapter_complete"
    assert rec.entries("play")[-1][1] == "chapter_complete"
    rec.clear()
    app.current_watch = 12
    app.game_over("colony", {"watch": 12, "score": 1, "kills": 0, "shards": 0, "best_combo": 1})
    _advance(app, 0.5)
    assert isinstance(app.scene, scenes.CutsceneScene)
    assert rec.current_track == "ending_silence"
    assert "beacon_silence" in rec.names("play")


def test_retry_and_return_to_menu_reset_pause_and_voice_state(app) -> None:
    rec = _use_rec(app)
    app.start_watch(2, intro=False)
    _advance(app, 0.5)
    scene = app.scene
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_p))
    assert scene.paused and rec.paused
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_q))
    _advance(app, 0.5)
    assert isinstance(app.scene, scenes.TitleScene)
    assert not rec.paused and rec.current_track == "title"
    # Retry from defeat restarts the watch without a stale pause flag.
    app.retry_watch()
    _advance(app, 0.5)
    assert isinstance(app.scene, PlayScene)
    assert not rec.paused and rec.current_track == "watch_calm"


def test_cutscene_skip_restores_duck_and_stops_voice(app) -> None:
    rec = _use_rec(app)
    app.new_game()
    _advance(app, 0.5)
    scene = app.scene
    assert isinstance(scene, scenes.CutsceneScene)
    assert ("set_duck", "scene", True) in rec.log
    assert rec.current_ambience == "colony"
    assert len(rec.entries("cue_dialogue_line")) == 1
    rec.clear()
    # First press completes the typewriter, second advances to the next line.
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert rec.entries("cue_dialogue_line") == []
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert len(rec.entries("cue_dialogue_line")) == 1  # next line, once per line
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert ("stop_voice",) in rec.log
    assert ("scene_change",) in rec.log
    _advance(app, 0.5)
    assert ("set_duck", "scene", False) in rec.log
    # Skipping the prologue leads to the watch 1 intro cutscene (not into play).
    assert isinstance(app.scene, scenes.CutsceneScene)
    assert rec.current_ambience == "colony"


def test_workshop_title_scene_uses_intermission_bed_and_scene_change_stops_preview(app) -> None:
    from game import workshop

    rec = _use_rec(app)
    scene = workshop.WorkshopScene(app)
    app.scene = scene
    scene.on_enter()
    assert rec.current_track == "intermission"
    assert rec.current_ambience == "colony"
    # App.go resets per-scene preview/duck/pause state without stopping music.
    scene.on_enter()
    app._audio_scene_change()
    assert ("scene_change",) in rec.log


def test_docs_cover_every_watch_day_ending_and_voice_file() -> None:
    cues = (ROOT / "docs" / "audio_cues.md").read_text(encoding="utf-8")
    for watch in range(1, 13):
        assert f"| {watch} |" in cues, f"watch {watch} missing in audio_cues.md"
    for day in (1, 2, 3):
        assert f"station_day{day}" in cues
    for cue in ("ending_true", "ending_duty", "ending_silence",
                "beacon_true", "beacon_duty", "beacon_silence",
                "warp_enter", "herder_lunge_warn", "harvester_sweep_charge",
                "shepherd_ray_charge", "airlock_lock_1", "breath_low"):
        assert cue in cues, cue
    voice_doc = (ROOT / "docs" / "voice_lines.md").read_text(encoding="utf-8")
    for line in voice_lines.VOICE_LINES:
        assert line.text in voice_doc and line.filename in voice_doc, line.id
    report = (ROOT / "docs" / "audio_report.md").read_text(encoding="utf-8")
    assert "Ручное прослушивание" in report and "НЕ ВЫПОЛНЕНО" in report
    assets_readme = (ROOT / "assets" / "audio" / "README.md").read_text(encoding="utf-8")
    assert "ECHO7_AUDIO_DIR" in assets_readme and "manifest.json" in assets_readme
