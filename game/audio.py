"""Procedurally synthesised chiptune SFX and ambience.

No audio assets: everything is generated at startup with the standard library.
If the mixer cannot be initialised (CI, headless, no device) the game silently
continues without sound.
"""
from __future__ import annotations

import math
import random
from array import array

import pygame

SR = 22050


def _clamp16(v: float) -> int:
    if v > 32767:
        return 32767
    if v < -32768:
        return -32768
    return int(v)


def _tone(freq: float, dur: float, kind: str = "square", vol: float = 0.3,
          slide: float = 1.0, decay: float = 2.0, duty: float = 0.5) -> array:
    n = max(1, int(SR * dur))
    out = array("h")
    phase = 0.0
    rng = random.Random(int(freq * 13 + dur * 977))
    for i in range(n):
        t = i / n
        f = freq * (slide ** t)
        phase += f / SR
        ph = phase % 1.0
        if kind == "square":
            s = 1.0 if ph < duty else -1.0
        elif kind == "saw":
            s = 2.0 * ph - 1.0
        elif kind == "sine":
            s = math.sin(math.tau * ph)
        elif kind == "tri":
            s = 4.0 * abs(ph - 0.5) - 1.0
        else:  # noise
            s = rng.uniform(-1, 1)
        env = (1.0 - t) ** decay
        out.append(_clamp16(s * env * vol * 32767))
    return out


def _mix(*tracks: array) -> array:
    length = max(len(t) for t in tracks)
    out = array("h", bytes(2 * length))
    for i in range(length):
        acc = 0
        for tr in tracks:
            if i < len(tr):
                acc += tr[i]
        out[i] = _clamp16(acc)
    return out


def _seq(notes: list[tuple[float, float]], kind="square", vol=0.22, duty=0.5) -> array:
    parts = []
    for freq, dur in notes:
        parts.append(_tone(freq, dur, kind, vol, decay=1.6, duty=duty))
    return _mix(*parts)


def _sound(data: array) -> pygame.mixer.Sound:
    return pygame.mixer.Sound(buffer=data.tobytes())


class Audio:
    def __init__(self) -> None:
        self.enabled = False
        self.muted = False
        self.sounds: dict[str, pygame.mixer.Sound] = {}
        self.tracks: dict[str, pygame.mixer.Sound] = {}
        self.current_track: str | None = None
        try:
            pygame.mixer.pre_init(SR, -16, 1, 512)
            pygame.mixer.init()
            pygame.mixer.set_num_channels(24)
            # Channel 0 is the music bed; SFX must never steal it.
            pygame.mixer.set_reserved(1)
            self.enabled = pygame.mixer.get_init() is not None
        except pygame.error:
            self.enabled = False
        if self.enabled:
            self._build_sfx()
            self._build_tracks()

    # ------------------------------------------------------------------
    def _build_sfx(self) -> None:
        s = self.sounds
        s["shoot"] = _sound(_tone(920, 0.055, "square", 0.18, slide=0.55, decay=1.2, duty=0.3))
        s["enemy_shoot"] = _sound(_tone(330, 0.09, "square", 0.13, slide=0.6, decay=1.5, duty=0.5))
        s["hit"] = _sound(_tone(180, 0.05, "noise", 0.16, decay=2.0))
        s["explode"] = _sound(
            _mix(
                _tone(90, 0.32, "noise", 0.22, decay=2.2),
                _tone(150, 0.25, "square", 0.12, slide=0.4, decay=2.0),
            )
        )
        s["explode_big"] = _sound(
            _mix(
                _tone(60, 0.55, "noise", 0.3, decay=1.8),
                _tone(110, 0.5, "square", 0.16, slide=0.35, decay=1.6),
                _tone(220, 0.2, "saw", 0.08, slide=0.8, decay=2.0),
            )
        )
        s["pickup"] = _sound(
            _mix(
                _tone(660, 0.07, "square", 0.16),
                array("h", bytes(2 * int(SR * 0.05))) + _tone(990, 0.1, "square", 0.16),
            )
        )
        s["shard"] = _sound(
            _mix(
                _tone(880, 0.12, "tri", 0.2, decay=1.4),
                _tone(1320, 0.16, "tri", 0.16, decay=1.6),
                _tone(1760, 0.2, "sine", 0.1, decay=1.8),
            )
        )
        s["dash"] = _sound(_tone(420, 0.16, "noise", 0.15, slide=2.4, decay=1.6))
        s["hurt"] = _sound(
            _mix(
                _tone(140, 0.28, "square", 0.2, slide=0.45, decay=1.4),
                _tone(70, 0.32, "saw", 0.12, slide=0.7, decay=1.4),
            )
        )
        s["warning"] = _sound(
            _mix(
                _tone(440, 0.1, "square", 0.14, duty=0.25),
                array("h", bytes(2 * int(SR * 0.14))) + _tone(330, 0.14, "square", 0.14, duty=0.25),
            )
        )
        s["boss_phase"] = _sound(
            _mix(
                _tone(70, 0.7, "saw", 0.18, slide=0.5, decay=1.2),
                _tone(140, 0.6, "square", 0.1, slide=0.6, decay=1.4),
            )
        )
        s["boss_laser"] = _sound(_tone(1200, 0.35, "saw", 0.1, slide=0.3, decay=1.6))
        s["ui"] = _sound(_tone(1000, 0.04, "square", 0.12, duty=0.5))
        s["ui_big"] = _sound(
            _mix(_tone(660, 0.07, "square", 0.14), array("h", bytes(2 * 700)) + _tone(990, 0.1, "square", 0.14))
        )
        s["type"] = _sound(_tone(1500, 0.012, "square", 0.04, decay=1.0))

    # ------------------------------------------------------------------
    def _track(self, bpm: float, chords: list[tuple[int, int, int]], mood: str) -> pygame.mixer.Sound:
        """Build a looping ambient/chiptune bed from a chord progression."""
        sr = SR
        beat = 60.0 / bpm
        chord_dur = beat * 2.0
        bars = len(chords)
        total = int(sr * chord_dur * bars)
        out = array("h")
        rng = random.Random(hash(mood) & 0xFFFF)
        arp_div = 4 if mood != "ending" else 2
        step = chord_dur / arp_div
        base_vol = 0.16 if mood == "boss" else 0.13
        for i in range(total):
            t = i / sr
            bar = int(t / chord_dur) % bars
            root, third, fifth = chords[bar]
            local = t % step
            # pad (soft detuned triangle)
            pad = 0.0
            for f in (root, third, fifth):
                pad += math.sin(math.tau * f * t) + 0.4 * math.sin(math.tau * f * 1.006 * t)
            pad *= 0.035 * (0.75 + 0.25 * math.sin(t * 0.7))
            # bass pulse
            bass_env = math.exp(-((t % beat) * 7.0))
            bass = math.sin(math.tau * (root / 2) * t) * bass_env * 0.075
            # arp pluck
            arp_notes = (root * 2, third * 2, fifth * 2, third * 2)
            idx = int((t % chord_dur) / step) % arp_div
            af = arp_notes[idx % 4]
            arp_env = math.exp(-local * (11.0 if mood != "ending" else 6.0))
            arp = math.sin(math.tau * af * t) * arp_env * (0.05 if mood != "boss" else 0.07)
            # airy noise swell on each bar
            bar_t = t % chord_dur
            swell = math.exp(-bar_t * 5.0) * 0.012
            noise = rng.uniform(-1, 1) * swell
            s = (pad + bass + arp + noise) * base_vol * 6.0
            out.append(_clamp16(s * 32767))
        return _sound(out)

    def _build_tracks(self) -> None:
        A2, C3, E3 = 110.0, 130.81, 164.81
        F2, A3, C4 = 87.31, 220.0, 261.63
        D2, F3, A3b = 73.42, 174.61, 220.0
        G2, B2, D3 = 98.0, 123.47, 146.83
        E2, G2b, B2b = 82.41, 98.0, 123.47
        self.tracks["menu"] = self._track(66, [(A2, C3, E3), (F2, A3, C4), (D2, F3, A3b), (G2, B2, D3)], "calm")
        self.tracks["space"] = self._track(78, [(A2, C3, E3), (F2, A3, C4), (D2, F3, A3b), (E2, G2b, B2b)], "space")
        self.tracks["boss"] = self._track(104, [(D2, F3, A3b), (D2, F3, A3b), (E2, G2b, B2b), (A2, C3, E3)], "boss")
        self.tracks["ending"] = self._track(52, [(F2, A3, C4), (C3, E3, G2), (A2, C3, E3), (G2, B2, D3)], "ending")

    # ------------------------------------------------------------------
    def play(self, name: str, volume: float = 0.55) -> None:
        if not self.enabled:
            return
        snd = self.sounds.get(name)
        if snd is not None:
            snd.set_volume(0.0 if self.muted else volume)
            snd.play()

    def music(self, name: str) -> None:
        if not self.enabled:
            return
        ch = pygame.mixer.Channel(0)
        if self.current_track == name and ch.get_busy():
            return
        track = self.tracks.get(name)
        if track is None:
            return
        self.current_track = name
        # use a dedicated channel so SFX never cut the bed
        ch.play(track, loops=-1, fade_ms=500)
        ch.set_volume(0.0 if self.muted else 0.35)

    def stop_music(self) -> None:
        if not self.enabled:
            return
        pygame.mixer.Channel(0).fadeout(400)
        self.current_track = None

    def toggle_mute(self) -> bool:
        self.muted = not self.muted
        if self.enabled:
            pygame.mixer.Channel(0).set_volume(0.0 if self.muted else 0.35)
        return self.muted
