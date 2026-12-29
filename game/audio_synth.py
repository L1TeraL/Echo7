"""Pure-Python procedural synthesis for ECHO-7's soundscape.

Everything here is deterministic, standard-library only and returns raw
16-bit mono PCM arrays at :data:`SR`.  ``game.audio.Audio`` turns the arrays
into ``pygame.mixer.Sound`` objects (or prefers a local replaceable file when
one is present under ``assets/audio``).

The musical material of the whole first chapter is built from one theme:
the chord progression Am - F - C - G and the three-note beacon motif
A4 - C5 - E5.  Watches, bosses, endings and the memory-shard cue all quote
it, while density and instrumentation change per situation.
"""
from __future__ import annotations

import math
import random
from array import array

SR = 22050
TAU = math.tau

# The three-note beacon signal (A4, C5, E5): title, shard pickup and endings.
BEACON_MOTIF = (440.0, 523.25, 659.25)

# Shared harmonic material: Am, F, C, G (root, third, fifth in Hz).
THEME_CHORDS = (
    (110.00, 130.81, 164.81),   # Am
    (87.31, 110.00, 130.81),    # F
    (130.81, 164.81, 196.00),   # C
    (98.00, 123.47, 146.83),    # G
)
DUTY_CHORDS = (
    (110.00, 130.81, 164.81),   # Am
    (87.31, 110.00, 130.81),    # F
    (73.42, 87.31, 110.00),     # Dm
    (82.41, 110.00, 123.47),    # Esus4 - deliberately never resolves
)


# ---------------------------------------------------------------------------
# Small DSP primitives
# ---------------------------------------------------------------------------

def clamp16(v: float) -> int:
    if v > 32767.0:
        return 32767
    if v < -32768.0:
        return -32768
    return int(v)


def tone(freq: float, dur: float, kind: str = "square", vol: float = 0.3,
         slide: float = 1.0, decay: float = 2.0, duty: float = 0.5,
         attack: float = 0.0, release: float = 0.0,
         vibrato: float = 0.0, vib_rate: float = 6.0,
         detune: float = 0.0, seed: int | None = None) -> array:
    """One enveloped oscillator note.

    ``slide`` is the total frequency ratio over the note (1.0 = steady).
    ``decay`` is a power envelope ``(1-t)**decay``; 0 keeps a flat envelope.
    The hot loop is specialised by waveform/flags because the whole score is
    synthesised from these notes at runtime.
    """
    dur = max(0.002, float(dur))
    n = max(1, int(SR * dur))
    out = array("h", bytes(2 * n))
    phase = 0.0
    rng = random.Random(int(freq * 13 + dur * 977) & 0x7FFFFFFF if seed is None else seed)
    att_n = min(n, int(attack * SR)) if attack > 0 else 0
    rel_n = min(n, int(release * SR)) if release > 0 else 0
    base_freq = freq * (1.0 + detune)
    inv_n = 1.0 / n
    inv_sr = 1.0 / SR
    scale = vol * 32767.0
    code = {"square": 0, "saw": 1, "sine": 2, "tri": 3, "noise": 4}.get(kind, 5)
    use_slide = slide != 1.0
    use_vib = vibrato != 0.0
    use_decay = decay != 0.0
    sin = math.sin
    tau = TAU
    uniform = rng.uniform
    if code == 4:
        for i in range(n):
            t = i * inv_n
            s = uniform(-1.0, 1.0)
            env = (1.0 - t) ** decay if use_decay else 1.0
            if att_n and i < att_n:
                env *= i / att_n
            if rel_n and i > n - rel_n:
                env *= (n - i) / rel_n
            v = s * env * scale
            out[i] = 32767 if v > 32767.0 else (-32768 if v < -32768.0 else int(v))
        return out
    if code == 3:
        for i in range(n):
            t = i * inv_n
            f = base_freq * (slide ** t) if use_slide else base_freq
            if use_vib:
                f *= 1.0 + vibrato * sin(tau * vib_rate * i * inv_sr)
            phase += f * inv_sr
            ph = phase - int(phase)
            s = 4.0 * abs(ph - 0.5) - 1.0
            env = (1.0 - t) ** decay if use_decay else 1.0
            if att_n and i < att_n:
                env *= i / att_n
            if rel_n and i > n - rel_n:
                env *= (n - i) / rel_n
            v = s * env * scale
            out[i] = 32767 if v > 32767.0 else (-32768 if v < -32768.0 else int(v))
        return out
    if code == 2:
        for i in range(n):
            t = i * inv_n
            f = base_freq * (slide ** t) if use_slide else base_freq
            if use_vib:
                f *= 1.0 + vibrato * sin(tau * vib_rate * i * inv_sr)
            phase += f * inv_sr
            ph = phase - int(phase)
            s = sin(tau * ph)
            env = (1.0 - t) ** decay if use_decay else 1.0
            if att_n and i < att_n:
                env *= i / att_n
            if rel_n and i > n - rel_n:
                env *= (n - i) / rel_n
            v = s * env * scale
            out[i] = 32767 if v > 32767.0 else (-32768 if v < -32768.0 else int(v))
        return out
    for i in range(n):
        t = i * inv_n
        f = base_freq * (slide ** t) if use_slide else base_freq
        if use_vib:
            f *= 1.0 + vibrato * sin(tau * vib_rate * i * inv_sr)
        phase += f * inv_sr
        ph = phase - int(phase)
        if code == 0:
            s = 1.0 if ph < duty else -1.0
        elif code == 1:
            s = 2.0 * ph - 1.0
        else:
            s = 0.0
        env = (1.0 - t) ** decay if use_decay else 1.0
        if att_n and i < att_n:
            env *= i / att_n
        if rel_n and i > n - rel_n:
            env *= (n - i) / rel_n
        v = s * env * scale
        out[i] = 32767 if v > 32767.0 else (-32768 if v < -32768.0 else int(v))
    return out


def noise_burst(dur: float, vol: float = 0.2, decay: float = 2.0,
                lowpass: float = 0.0, attack: float = 0.0,
                seed: int | None = None) -> array:
    """White noise with an optional one-pole low-pass (0..1 coefficient)."""
    dur = max(0.002, float(dur))
    n = max(1, int(SR * dur))
    out = array("h", bytes(2 * n))
    rng = random.Random(1337 if seed is None else seed)
    prev = 0.0
    k = max(0.0, min(1.0, lowpass))
    att_n = min(n, int(attack * SR)) if attack > 0 else 0
    for i in range(n):
        t = i / n
        r = rng.uniform(-1.0, 1.0)
        if k > 0.0:
            prev += (r - prev) * k
            s = prev * (1.0 + k * 2.0)
        else:
            s = r
        env = (1.0 - t) ** decay if decay else 1.0
        if att_n and i < att_n:
            env *= i / att_n
        out[i] = clamp16(s * env * vol * 32767.0)
    return out


def silence(dur: float) -> array:
    return array("h", bytes(2 * max(1, int(SR * dur))))


def gain(track: array, factor: float) -> array:
    return array("h", (clamp16(v * factor) for v in track))


def mix(*tracks: array) -> array:
    if not tracks:
        return array("h")
    length = max(len(t) for t in tracks)
    out = array("h", bytes(2 * length))
    if len(tracks) == 2:
        a, b = tracks
        la, lb = len(a), len(b)
        common = min(la, lb)
        for i in range(common):
            v = a[i] + b[i]
            out[i] = 32767 if v > 32767 else (-32768 if v < -32768 else v)
        for i in range(common, la):
            out[i] = a[i]
        for i in range(common, lb):
            out[i] = b[i]
        return out
    for i in range(length):
        acc = 0
        for tr in tracks:
            if i < len(tr):
                acc += tr[i]
        out[i] = 32767 if acc > 32767 else (-32768 if acc < -32768 else acc)
    return out


def seq(*parts: array) -> array:
    out = array("h")
    for p in parts:
        out.extend(p)
    return out


def delay(track: array, seconds: float) -> array:
    return silence(seconds) + track


def overlay(base: array, extra: array, offset_s: float) -> array:
    """Mix ``extra`` into ``base`` starting at ``offset_s`` seconds."""
    start = int(max(0.0, offset_s) * SR)
    end = start + len(extra)
    if end > len(base):
        base.extend(array("h", bytes(2 * (end - len(base)))))
    for i, v in enumerate(extra):
        base[start + i] = clamp16(base[start + i] + v)
    return base


def soft_clip(track: array, ceiling: float = 0.82) -> array:
    limit = int(32767 * ceiling)
    peak = max((abs(v) for v in track), default=0)
    if peak <= limit or peak == 0:
        return track
    k = limit / peak
    return array("h", (clamp16(v * k) for v in track))


def bell(freq: float, dur: float, vol: float = 1.0, decay: float = 2.4) -> array:
    """Soft glassy bell used for the beacon motif and melody notes."""
    return mix(
        tone(freq, dur, "sine", 0.34 * vol, decay=decay, attack=0.006),
        tone(freq * 2.0, dur * 0.7, "tri", 0.10 * vol, decay=decay + 0.8),
        tone(freq * 3.01, dur * 0.35, "sine", 0.035 * vol, decay=decay + 1.6),
    )


def pluck(freq: float, dur: float = 0.16, kind: str = "tri",
          vol: float = 0.45, decay: float = 3.0) -> array:
    return tone(freq, dur, kind, vol, decay=decay, duty=0.25)


def bass_note(freq: float, dur: float, kind: str = "sine",
              vol: float = 0.55, decay: float = 1.2) -> array:
    return tone(freq, dur, kind, vol, decay=decay)


def kick(vol: float = 0.6, low: float = 110.0, dur: float = 0.14) -> array:
    return tone(low, dur, "sine", vol, slide=0.32, decay=2.6)


def hat(vol: float = 0.25, dur: float = 0.035, seed: int = 7) -> array:
    return noise_burst(dur, vol, 4.5, seed=seed)


def pad_note(freq: float, dur: float, kind: str = "sine",
             vol: float = 0.5) -> array:
    a = tone(freq, dur, kind, vol, decay=0.0, attack=dur * 0.28,
             release=dur * 0.38)
    b = tone(freq, dur, kind, vol * 0.45, decay=0.0, attack=dur * 0.34,
             release=dur * 0.42, detune=0.006)
    return mix(a, b)


# ---------------------------------------------------------------------------
# Music loops
# ---------------------------------------------------------------------------

MUSIC_CONFIGS: dict[str, dict] = {
    "title": dict(
        bpm=64, chords=THEME_CHORDS, seed=11, pad=0.10, bass="long",
        bass_gain=0.12, arp_per_beat=0, bell=[
            (0.0, 440.0, 0.55), (0.55, 523.25, 0.55), (1.1, 659.25, 1.25),
        ], bell_gain=0.62, air=0.03,
    ),
    "intermission": dict(
        bpm=68, chords=THEME_CHORDS, seed=12, pad=0.085, bass="long",
        bass_gain=0.11, arp_per_beat=1, arp_gain=0.065, arp_kind="tri",
        bell=[(4.0, 440.0, 0.5), (4.5, 523.25, 0.5), (5.0, 659.25, 1.0)],
        bell_gain=0.5, air=0.025,
    ),
    "station": dict(
        bpm=66, chords=THEME_CHORDS, seed=13, pad=0.085, bass="long",
        bass_gain=0.10, arp_per_beat=1, arp_gain=0.04, arp_kind="tri",
        bell=[(2.0, 659.25, 0.8), (5.0, 523.25, 0.6), (5.5, 440.0, 1.0)],
        bell_gain=0.38, air=0.02,
    ),
    "cutscene": dict(
        bpm=62, chords=THEME_CHORDS, seed=14, pad=0.10, bass="long",
        bass_gain=0.10, arp_per_beat=0, bell=[
            (0.0, 659.25, 0.7), (1.0, 523.25, 0.6), (2.0, 440.0, 1.0),
            (4.0, 783.99, 0.6), (5.0, 659.25, 0.6), (6.0, 523.25, 1.1),
        ], bell_gain=0.45, air=0.025,
    ),
    # --- watch densities: one theme, three densities -------------------
    "watch_calm": dict(
        bpm=70, chords=THEME_CHORDS, seed=21, pad=0.065, bass="long",
        bass_gain=0.085, arp_per_beat=0, bell=[
            (3.0, 440.0, 0.5), (3.5, 523.25, 0.5), (4.0, 659.25, 1.0),
        ], bell_gain=0.34, air=0.018,
    ),
    "watch_rhythm": dict(
        bpm=84, chords=THEME_CHORDS, seed=22, pad=0.07, bass="beat",
        bass_gain=0.10, bass_kind="tri", arp_per_beat=2, arp_gain=0.055,
        arp_kind="tri", kick="soft", kick_gain=0.08, hat="off",
        hat_gain=0.028, bell=[
            (0.0, 440.0, 0.45), (0.5, 523.25, 0.45), (1.0, 659.25, 0.8),
        ], bell_gain=0.36, air=0.02,
    ),
    "watch_late": dict(
        bpm=74, chords=THEME_CHORDS, seed=23, pad=0.05, pad_kind="tri",
        bass="long", bass_gain=0.06, arp_per_beat=0, drone=0.045,
        bell=[(2.0, 659.25, 0.8), (5.5, 523.25, 0.7), (6.0, 440.0, 1.0)],
        bell_gain=0.30, air=0.015,
    ),
    # --- bosses -------------------------------------------------------
    "boss_intro": dict(
        bpm=78, chords=THEME_CHORDS, seed=31, pad=0.06, pad_kind="saw",
        bass="long", bass_gain=0.10, arp_per_beat=0, drone=0.06,
        kick="heart", kick_gain=0.10, bell=[(3.0, 440.0, 0.5), (4.0, 659.25, 0.8)],
        bell_gain=0.30, air=0.02,
    ),
    "boss_herder": dict(
        bpm=112, chords=THEME_CHORDS, seed=32, pad=0.055, pad_kind="saw",
        bass="drive", bass_gain=0.11, bass_kind="tri", arp_per_beat=2,
        arp_gain=0.05, arp_kind="square", kick="four", kick_gain=0.10,
        hat="eighth", hat_gain=0.028,
        bell=[(0.0, 440.0, 0.35), (0.5, 523.25, 0.35), (1.0, 659.25, 0.6)],
        bell_gain=0.40, air=0.018,
    ),
    "boss_harvester": dict(
        bpm=102, chords=THEME_CHORDS, seed=33, pad=0.06, pad_kind="saw",
        bass="drive", bass_gain=0.125, bass_kind="saw", arp_per_beat=2,
        arp_gain=0.045, arp_kind="tri", kick="four", kick_gain=0.11,
        hat="off", hat_gain=0.035, bell=[(4.0, 440.0, 0.4), (4.5, 523.25, 0.4),
                                         (5.0, 659.25, 0.7)],
        bell_gain=0.36, air=0.02,
    ),
    "boss_shepherd": dict(
        bpm=116, chords=THEME_CHORDS, seed=34, pad=0.065, pad_kind="saw",
        bass="drive", bass_gain=0.12, bass_kind="tri", arp_per_beat=4,
        arp_gain=0.042, arp_kind="square", kick="four", kick_gain=0.11,
        hat="eighth", hat_gain=0.03,
        bell=[(0.0, 659.25, 0.4), (0.5, 523.25, 0.4), (1.0, 440.0, 0.8)],
        bell_gain=0.42, air=0.02,
    ),
    "boss_shepherd_rage": dict(
        bpm=126, chords=THEME_CHORDS, seed=35, pad=0.07, pad_kind="saw",
        bass="drive", bass_gain=0.13, bass_kind="saw", arp_per_beat=4,
        arp_gain=0.048, arp_kind="square", arp_octave=True,
        kick="four", kick_gain=0.125, hat="sixteenth", hat_gain=0.028,
        bell=[(0.0, 440.0, 0.35), (0.35, 523.25, 0.35), (0.7, 659.25, 0.35),
              (1.05, 880.0, 0.6)],
        bell_gain=0.42, air=0.022,
    ),
    # --- endings: three versions of the beacon signal ------------------
    "ending_true": dict(
        bpm=64, chords=THEME_CHORDS, seed=41, pad=0.09, bass="long",
        bass_gain=0.11, arp_per_beat=1, arp_gain=0.055, arp_kind="tri",
        bell=[(0.0, 440.0, 0.55), (0.55, 523.25, 0.55), (1.1, 659.25, 0.9),
              (2.4, 523.25, 0.5), (2.9, 659.25, 0.5), (3.4, 783.99, 0.5),
              (3.9, 1046.5, 1.2)],
        bell_gain=0.62, bell_harmony=True, air=0.028,
    ),
    "ending_duty": dict(
        bpm=58, chords=DUTY_CHORDS, seed=42, pad=0.095, pad_kind="tri",
        bass="long", bass_gain=0.10, arp_per_beat=0,
        bell=[(0.0, 440.0, 0.6), (0.6, 523.25, 0.6), (1.2, 659.25, 0.9),
              (3.2, 587.33, 0.9), (4.4, 493.88, 1.4)],
        bell_gain=0.58, air=0.02,
    ),
    "ending_silence": dict(
        bpm=52, chords=(
            (110.0, 130.81, 164.81), (110.0, 130.81, 164.81),
            (103.83, 123.47, 155.56), (103.83, 123.47, 155.56),
        ), seed=43, pad=0.045, pad_kind="tri", bass="long", bass_gain=0.06,
        arp_per_beat=0, drone=0.055,
        bell=[(1.5, 440.0, 0.7), (2.5, 523.25, 0.9)],
        bell_gain=0.36, air=0.02, cut_drop=True,
    ),
    "chapter_complete": dict(
        bpm=74, chords=THEME_CHORDS, seed=44, pad=0.09, bass="long",
        bass_gain=0.11, arp_per_beat=2, arp_gain=0.05, arp_kind="tri",
        kick="soft", kick_gain=0.06,
        bell=[(0.0, 440.0, 0.4), (0.4, 523.25, 0.4), (0.8, 659.25, 0.6),
              (1.8, 659.25, 0.4), (2.2, 783.99, 0.4), (2.6, 1046.5, 1.0)],
        bell_gain=0.6, bell_harmony=True, air=0.025,
    ),
    "credits": dict(
        bpm=72, chords=THEME_CHORDS, seed=45, pad=0.09, bass="long",
        bass_gain=0.11, arp_per_beat=2, arp_gain=0.05, arp_kind="tri",
        bell=[(0.0, 440.0, 0.45), (0.45, 523.25, 0.45), (0.9, 659.25, 0.9),
              (2.5, 783.99, 0.55), (3.05, 659.25, 0.55), (3.6, 523.25, 0.55),
              (4.15, 659.25, 0.5), (5.0, 523.25, 0.6), (6.0, 440.0, 1.1)],
        bell_gain=0.50, air=0.025,
    ),
    "gameover": dict(
        bpm=52, chords=(
            (110.0, 130.81, 164.81), (103.83, 123.47, 155.56),
            (98.0, 123.47, 146.83), (82.41, 110.0, 123.47),
        ), seed=46, pad=0.06, pad_kind="tri", bass="long", bass_gain=0.08,
        arp_per_beat=0, drone=0.05,
        bell=[(1.0, 440.0, 0.8), (2.5, 523.25, 0.9), (4.5, 659.25, 1.1)],
        bell_gain=0.32, air=0.022,
    ),
}

# Public aliases keep older cue names working.
MUSIC_ALIASES = {
    "menu": "title",
    "space": "cutscene",
    "boss": "boss_shepherd",
    "ending": "ending_true",
}


def _acc_add(acc: list[float], samples: array, start: int, gain_factor: float = 1.0) -> None:
    n = len(acc)
    m = len(samples)
    if not n or not m:
        return
    start %= n
    g = gain_factor
    first = min(m, n - start)
    for j in range(first):
        acc[start + j] += samples[j] * g
    pos = first
    while pos < m:
        chunk = min(m - pos, n)
        for j in range(chunk):
            acc[j] += samples[pos + j] * g
        pos += chunk


def _acc_finish(acc: list[float], ceiling: float = 0.78,
                rms_target: float | None = None) -> array:
    """Scale a loop predictably.

    With ``rms_target`` the loop is levelled to a target RMS loudness, then
    capped at ``ceiling`` peak so transients (kicks) never clip.  Without it
    the loop is simply normalised to a peak of ``ceiling``.
    """
    peak = max((abs(v) for v in acc), default=0.0)
    if peak <= 0.0:
        return array("h", bytes(2 * len(acc)))
    if rms_target is not None:
        rms = math.sqrt(sum(v * v for v in acc) / len(acc))
        k = (32767.0 * rms_target / rms) if rms > 0.0 else 1.0
        k = min(k, 32767.0 * ceiling / peak)
    else:
        k = 32767.0 * ceiling / peak
    out = array("h", bytes(2 * len(acc)))
    for i, v in enumerate(acc):
        out[i] = clamp16(v * k)
    return out


def build_music(name: str) -> array:
    """Synthesise one seamless looping musical bed."""
    canonical = MUSIC_ALIASES.get(name, name)
    cfg = MUSIC_CONFIGS.get(canonical)
    if cfg is None:
        cfg = MUSIC_CONFIGS["cutscene"]
    bpm = float(cfg["bpm"])
    beat = 60.0 / bpm
    chords = cfg["chords"]
    beats_total = float(cfg.get("beats", 8.0))
    dur = beat * beats_total
    n = max(1, int(SR * dur))
    acc = [0.0] * n
    rng = random.Random(cfg.get("seed", 1))
    chord_count = len(chords)
    beats_per_chord = beats_total / chord_count
    chord_dur = beat * beats_per_chord

    # --- pad chords ----------------------------------------------------
    pad_gain = float(cfg.get("pad", 0.0))
    pad_kind = cfg.get("pad_kind", "sine")
    if pad_gain > 0:
        for ci, chord in enumerate(chords):
            start = int(ci * chord_dur * SR)
            for fi, freq in enumerate(chord):
                note = pad_note(freq, chord_dur, pad_kind, 0.5)
                _acc_add(acc, note, start, pad_gain * (1.0 if fi == 0 else 0.72))

    # --- drone ---------------------------------------------------------
    drone_gain = float(cfg.get("drone", 0.0))
    if drone_gain > 0:
        root = chords[0][0] * 0.5
        drone = mix(
            tone(root, dur, "sine", 0.5, decay=0.0, attack=min(0.6, dur * 0.1),
                 release=min(0.8, dur * 0.12)),
            tone(root * 1.503, dur, "tri", 0.22, decay=0.0, attack=0.5,
                 release=0.8, vibrato=0.004, vib_rate=0.7),
        )
        _acc_add(acc, drone, 0, drone_gain)

    # --- bass ----------------------------------------------------------
    bass_mode = cfg.get("bass", "none")
    bass_gain = float(cfg.get("bass_gain", 0.0))
    bass_kind = cfg.get("bass_kind", "sine")
    if bass_mode != "none" and bass_gain > 0:
        for ci, chord in enumerate(chords):
            root = chord[0] * 0.5
            c_start = ci * beats_per_chord
            if bass_mode == "long":
                note = bass_note(root, chord_dur * 0.95, bass_kind, 0.55, decay=1.0)
                _acc_add(acc, note, int(c_start * beat * SR), bass_gain)
            elif bass_mode == "beat":
                steps = int(round(beats_per_chord))
                for s in range(steps):
                    f = root if s % 2 == 0 else root * 1.5
                    note = bass_note(f, beat * 0.86, bass_kind, 0.55, decay=1.6)
                    _acc_add(acc, note, int((c_start + s) * beat * SR), bass_gain)
            elif bass_mode == "drive":
                steps = int(round(beats_per_chord * 2))
                for s in range(steps):
                    f = root if s % 2 == 0 else root * 2.0
                    note = bass_note(f, beat * 0.44, bass_kind, 0.55, decay=2.0)
                    _acc_add(acc, note, int((c_start + s * 0.5) * beat * SR), bass_gain)

    # --- arpeggio ------------------------------------------------------
    arp_pb = int(cfg.get("arp_per_beat", 0))
    arp_gain = float(cfg.get("arp_gain", 0.0))
    arp_kind = cfg.get("arp_kind", "tri")
    if arp_pb > 0 and arp_gain > 0:
        for ci, chord in enumerate(chords):
            root, third, fifth = chord
            pool = [root * 2, third * 2, fifth * 2, third * 2,
                    root * 4, fifth * 2, third * 2, fifth * 2]
            if cfg.get("arp_octave"):
                pool = [f * 2 for f in pool[:4]] + pool[:4]
            steps = int(round(beats_per_chord * arp_pb))
            step_beats = beats_per_chord / max(1, steps)
            for s in range(steps):
                f = pool[(s + ci * 2) % len(pool)]
                note = pluck(f, 0.16 if arp_pb >= 2 else 0.24, arp_kind, 0.42, 3.2)
                _acc_add(acc, note, int((ci * beats_per_chord + s * step_beats) * beat * SR),
                         arp_gain * (1.0 if s % 2 == 0 else 0.72))

    # --- percussion ----------------------------------------------------
    kick_mode = cfg.get("kick", "none")
    kick_gain = float(cfg.get("kick_gain", 0.0))
    if kick_mode != "none" and kick_gain > 0:
        if kick_mode == "four":
            hits = [b for b in range(int(beats_total))]
        elif kick_mode == "soft":
            hits = [0, 2, 4, 6]
        elif kick_mode == "heart":
            hits = []
            for base in range(0, int(beats_total), 4):
                hits.extend([base, base + 0.36])
        else:
            hits = []
        for b in hits:
            _acc_add(acc, kick(0.6), int(b * beat * SR), kick_gain)
    hat_mode = cfg.get("hat", "none")
    hat_gain = float(cfg.get("hat_gain", 0.0))
    if hat_mode != "none" and hat_gain > 0:
        if hat_mode == "off":
            positions = [b + 0.5 for b in range(int(beats_total))]
        elif hat_mode == "eighth":
            positions = [b * 0.5 for b in range(int(beats_total * 2))]
        else:
            positions = [b * 0.25 for b in range(int(beats_total * 4))]
        for i, b in enumerate(positions):
            h = hat(0.25, 0.03 if i % 2 else 0.045, seed=100 + i)
            _acc_add(acc, h, int(b * beat * SR), hat_gain * (0.75 if i % 2 else 1.0))

    # --- bell motif / melody -------------------------------------------
    bell_gain = float(cfg.get("bell_gain", 0.0))
    harmony = bool(cfg.get("bell_harmony", False))
    for beat_pos, freq, dur_beats in cfg.get("bell", ()):
        start = int(beat_pos * beat * SR)
        d = max(0.18, dur_beats * beat)
        _acc_add(acc, bell(freq, d, 1.0), start, bell_gain)
        if harmony:
            _acc_add(acc, bell(freq * 0.5, d * 1.1, 0.7), start, bell_gain * 0.36)
            _acc_add(acc, bell(freq * 1.5 if freq < 700 else freq * 0.75, d * 0.9, 0.6),
                     start, bell_gain * 0.28)

    # --- airy noise swell per chord ------------------------------------
    air = float(cfg.get("air", 0.0))
    if air > 0:
        for ci in range(chord_count):
            swell = noise_burst(chord_dur * 0.9, 0.18, 2.6, lowpass=0.12,
                                attack=chord_dur * 0.35, seed=500 + ci)
            _acc_add(acc, swell, int(ci * chord_dur * SR), air)

    # --- ending "silence": let the loop collapse into a short dropout --
    if cfg.get("cut_drop"):
        drop_start = int(n * 0.66)
        drop_len = int(n * 0.10)
        for i in range(drop_start, min(n, drop_start + drop_len)):
            # hard gate + faint static instead of the third motif note
            fade = 1.0 - (i - drop_start) / max(1, drop_len)
            acc[i] = acc[i] * 0.0 + (rng.uniform(-1, 1) * 900.0 * fade * fade)

    # Loudness targets per role: sparse beds stay quieter, mixed waves and
    # boss themes carry more energy, silence remains deliberately hollow.
    loudness = {
        "watch_calm": 0.052,
        "watch_rhythm": 0.068,
        "watch_late": 0.055,
        "boss_intro": 0.062,
        "boss_herder": 0.078,
        "boss_harvester": 0.080,
        "boss_shepherd": 0.082,
        "boss_shepherd_rage": 0.088,
        "ending_silence": 0.046,
        "gameover": 0.056,
        "title": 0.062,
        "cutscene": 0.060,
        "station": 0.060,
    }
    return _acc_finish(acc, ceiling=0.68, rms_target=loudness.get(canonical, 0.068))


# ---------------------------------------------------------------------------
# Ambience loops
# ---------------------------------------------------------------------------

def _amb_base(dur: float) -> tuple[list[float], int]:
    n = int(SR * dur)
    return [0.0] * n, n


def _amb_colony() -> array:
    """Quiet colony night: low reactor hum, air, distant beacon and relays."""
    dur = 8.0
    acc, n = _amb_base(dur)
    hum = mix(
        tone(55.0, dur, "sine", 0.5, decay=0.0, attack=0.8, release=0.9, vibrato=0.01, vib_rate=0.12),
        tone(82.4, dur, "sine", 0.22, decay=0.0, attack=0.8, release=0.9, vibrato=0.008, vib_rate=0.09),
        tone(110.0, dur, "tri", 0.10, decay=0.0, attack=0.8, release=0.9),
    )
    _acc_add(acc, hum, 0, 0.16)
    air = noise_burst(dur, 0.12, 0.0, lowpass=0.035, seed=61)
    # slow amplitude breathing on the air layer via a second lowpassed layer
    _acc_add(acc, air, 0, 0.18)
    # distant three-note beacon signal
    for t, f, d in ((1.2, 440.0, 0.55), (1.78, 523.25, 0.55), (2.36, 659.25, 1.25)):
        _acc_add(acc, bell(f, d, 0.8, decay=2.8), int(t * SR), 0.085)
    # soft relay ticks
    for t in (4.1, 4.28, 6.55):
        click = mix(tone(1450.0, 0.012, "square", 0.35, decay=2.0, duty=0.2),
                    noise_burst(0.02, 0.2, 3.0, lowpass=0.6, seed=int(t * 100)))
        _acc_add(acc, click, int(t * SR), 0.06)
    return _acc_finish(acc, 0.20)


def _amb_cockpit() -> array:
    """Night-watch cabin bed: a quiet, even low hum with a seamless loop.

    Only low sine partials whose frequency and slow amplitude breathing are
    exact integer multiples of the loop length are used.  That removes the
    former radio-like hiss, telemetry blips and high tones, needs no attacks
    or fades (so nothing sharp can enter) and makes the loop boundary
    mathematically continuous: the last sample flows into the first one.
    """
    n = int(8.0 * SR)  # 8.0 s loop; every cycle count is exact per loop
    acc = [0.0] * n
    # 384/576/768 cycles per 8 s = 48 / 72 / 96 Hz: a soft low cabin hum.
    c_low, c_fifth, c_oct = 384, 576, 768
    inv_n = 1.0 / n
    sin = math.sin
    tau = TAU
    for i in range(n):
        p = tau * i * inv_n
        # Very gentle breathing, 1 and 2 whole cycles per loop (no onsets).
        breath = 1.0 + 0.10 * sin(p) + 0.035 * sin(2.0 * p + 1.3)
        hum = (
            0.50 * sin(c_low * p)
            + 0.12 * sin(c_fifth * p + 0.7)
            + 0.20 * sin(c_oct * p + 0.3)
        )
        acc[i] = hum * breath
    # Quiet and even: ~half the previous cockpit loudness, peak well below 0.1.
    return _acc_finish(acc, ceiling=0.10, rms_target=0.038)


def _amb_arena() -> array:
    """Orbital arena: deep space drone, solar wind, no colony or alarm layers."""
    dur = 8.0
    acc, n = _amb_base(dur)
    drone = mix(
        tone(41.0, dur, "sine", 0.5, decay=0.0, attack=1.0, release=1.0),
        tone(43.6, dur, "sine", 0.42, decay=0.0, attack=1.0, release=1.0),
        tone(82.0, dur, "tri", 0.14, decay=0.0, attack=0.8, release=0.8, vibrato=0.006, vib_rate=0.15),
    )
    _acc_add(acc, drone, 0, 0.18)
    wind = noise_burst(dur, 0.2, 0.0, lowpass=0.02, attack=1.2, seed=64)
    _acc_add(acc, wind, 0, 0.22)
    high = noise_burst(dur, 0.06, 0.0, lowpass=0.3, seed=65)
    _acc_add(acc, high, 0, 0.06)
    for t, f in ((2.2, 880.0), (5.6, 1318.5)):
        _acc_add(acc, tone(f, 0.5, "sine", 0.12, decay=2.5, attack=0.15), int(t * SR), 0.035)
    return _acc_finish(acc, 0.20)


def _amb_arena_soft() -> array:
    """Low orbital drone without broadband hiss or bright telemetry pings.

    A different timbre from the cockpit (40/60/80 Hz), with gentle periodic
    beating/breathing. Whole cycles over the 8 s loop make both the carrier
    and its envelope continuous at the seam.
    """
    n = 8 * SR
    acc = [0.0] * n
    inv_n = 1.0 / n
    sin = math.sin
    for i in range(n):
        p = TAU * i * inv_n
        breath = 1.0 + 0.075 * sin(p + 0.5) + 0.035 * sin(3.0 * p)
        acc[i] = breath * (
            0.50 * sin(320 * p)
            + 0.22 * sin(480 * p + 0.6)
            + 0.14 * sin(640 * p + 0.25)
        )
    # Match the already-comfortable cockpit loudness, not the much louder
    # standard arena. No random noise, sharp envelopes or high-frequency pings.
    return _acc_finish(acc, ceiling=0.09, rms_target=0.035)


def _amb_station_day1() -> array:
    """Training deck: ventilation fans and relay clicks."""
    dur = 6.0
    acc, n = _amb_base(dur)
    vent = noise_burst(dur, 0.3, 0.0, lowpass=0.055, attack=0.7, seed=71)
    _acc_add(acc, vent, 0, 0.16)
    hum = mix(
        tone(60.0, dur, "sine", 0.4, decay=0.0, attack=0.5, release=0.6),
        tone(120.0, dur, "tri", 0.16, decay=0.0, attack=0.5, release=0.6, vibrato=0.004, vib_rate=0.3),
    )
    _acc_add(acc, hum, 0, 0.11)
    # fan blade flutter
    flutter = tone(240.0, dur, "sine", 0.12, decay=0.0, attack=0.4, release=0.5, vibrato=0.02, vib_rate=7.5)
    _acc_add(acc, flutter, 0, 0.06)
    # relays: paired mechanical clicks in a steady loop
    for t in (0.55, 0.67, 1.85, 3.1, 3.22, 4.6, 5.25):
        click = mix(tone(1650.0, 0.01, "square", 0.35, decay=2.0, duty=0.2),
                    tone(620.0, 0.02, "tri", 0.25, decay=2.5),
                    noise_burst(0.015, 0.2, 3.0, lowpass=0.7, seed=int(t * 97)))
        _acc_add(acc, click, int(t * SR), 0.075)
    return _acc_finish(acc, 0.20)


def _amb_station_day2() -> array:
    """Archive: electrical mains buzz, crackle and terminal chatter."""
    dur = 6.0
    acc, n = _amb_base(dur)
    buzz = mix(
        tone(50.0, dur, "saw", 0.30, decay=0.0, attack=0.5, release=0.6),
        tone(100.0, dur, "square", 0.12, decay=0.0, attack=0.5, release=0.6, duty=0.25, vibrato=0.01, vib_rate=11.0),
        tone(75.0, dur, "tri", 0.2, decay=0.0, attack=0.5, release=0.6),
    )
    _acc_add(acc, buzz, 0, 0.085)
    mains = noise_burst(dur, 0.12, 0.0, lowpass=0.22, seed=72)
    _acc_add(acc, mains, 0, 0.10)
    rng = random.Random(7202)
    # electrical crackles
    for _ in range(14):
        t = rng.uniform(0.1, dur - 0.2)
        crackle = noise_burst(rng.uniform(0.012, 0.03), 0.35, 3.0, lowpass=0.5, seed=rng.randrange(9999))
        _acc_add(acc, crackle, int(t * SR), 0.075)
    # archive terminal blips
    for t, f, d in ((0.35, 1318.5, 0.07), (0.47, 1760.0, 0.09), (1.65, 987.8, 0.08),
                    (2.85, 1318.5, 0.06), (2.96, 1174.7, 0.09), (4.15, 1568.0, 0.08),
                    (5.2, 987.8, 0.07)):
        _acc_add(acc, tone(f, d, "sine", 0.3, decay=2.2), int(t * SR), 0.05)
    return _acc_finish(acc, 0.20)


def _amb_station_day3() -> array:
    """Breached deck: leaking air, stressed hull and far storm rumble."""
    dur = 7.0
    acc, n = _amb_base(dur)
    acc, n = _amb_base(dur)
    leak = noise_burst(dur, 0.28, 0.0, lowpass=0.0, seed=73)
    # high-pass the noise by subtracting a low-passed copy for a hiss
    smooth = 0.0
    high = array("h", bytes(2 * len(leak)))
    for i, v in enumerate(leak):
        smooth += (v - smooth) * 0.12
        high[i] = clamp16(v - smooth)
    _acc_add(acc, high, 0, 0.12)
    # pressure whistle with slow drift
    whistle = tone(2350.0, dur, "sine", 0.07, decay=0.0, slide=0.82,
                   attack=0.6, release=0.7, vibrato=0.025, vib_rate=1.6)
    _acc_add(acc, whistle, 0, 0.10)
    # hull groans at two moments
    for t, f0, d in ((1.4, 82.0, 0.9), (4.6, 68.0, 1.1)):
        groan = mix(
            tone(f0, d, "tri", 0.5, slide=0.72, decay=0.0, attack=0.15, release=0.35, vibrato=0.02, vib_rate=3.0),
            tone(f0 * 1.5, d * 0.8, "saw", 0.16, slide=0.75, decay=0.0, attack=0.2, release=0.4),
        )
        _acc_add(acc, groan, int(t * SR), 0.10)
    # distant thunder rumble
    for t, d, g in ((0.3, 1.6, 0.11), (3.3, 1.4, 0.08), (5.9, 1.0, 0.07)):
        rumble = noise_burst(d, 0.35, 1.6, lowpass=0.025, attack=0.25, seed=int(t * 31))
        _acc_add(acc, rumble, int(t * SR), g)
    # low deck hum
    _acc_add(acc, tone(45.0, dur, "sine", 0.35, decay=0.0, attack=0.7, release=0.7, vibrato=0.01, vib_rate=0.2), 0, 0.08)
    return _acc_finish(acc, 0.20)


AMBIENCE_BUILDERS = {
    "colony": _amb_colony,
    "cockpit": _amb_cockpit,
    "arena": _amb_arena,
    "station_day1": _amb_station_day1,
    "station_day2": _amb_station_day2,
    "station_day3": _amb_station_day3,
}


def build_ambience(name: str, *, intensity: str = "normal") -> array | None:
    # Intensity is a playback preference, not another scene/cue catalogue
    # entry. The existing public names and manifest therefore stay unchanged.
    if name == "arena" and intensity in ("soft", "minimal"):
        return _amb_arena_soft()
    builder = AMBIENCE_BUILDERS.get(name)
    return builder() if builder is not None else None


# ---------------------------------------------------------------------------
# SFX builders
# ---------------------------------------------------------------------------

def _beep_notes(notes, kind="tri", vol=0.3, decay=2.2, gap=0.0) -> array:
    parts = []
    for freq, dur in notes:
        parts.append(tone(freq, dur, kind, vol, decay=decay))
        if gap:
            parts.append(silence(gap))
    return seq(*parts)


def _shoot_impulse() -> array:
    return mix(
        tone(920.0, 0.055, "square", 0.18, slide=0.55, decay=1.2, duty=0.3),
        noise_burst(0.03, 0.10, 2.5, seed=1),
    )


def _shoot_fan() -> array:
    parts = []
    for i, f in enumerate((880.0, 1040.0, 1240.0)):
        parts.append(tone(f, 0.055, "square", 0.15, slide=0.6, decay=1.4, duty=0.3))
        if i < 2:
            parts.append(silence(0.014))
    return mix(seq(*parts), noise_burst(0.04, 0.06, 2.5, seed=2))


def _shoot_lancet() -> array:
    return mix(
        tone(1500.0, 0.11, "saw", 0.15, slide=0.45, decay=1.6),
        tone(2300.0, 0.08, "tri", 0.09, slide=1.5, decay=2.2),
        noise_burst(0.04, 0.07, 3.0, seed=3),
    )


def _shoot_plasma() -> array:
    return mix(
        tone(170.0, 0.22, "sine", 0.28, slide=0.36, decay=1.4),
        tone(95.0, 0.2, "saw", 0.11, slide=0.6, decay=1.8),
        noise_burst(0.12, 0.10, 1.8, lowpass=0.1, seed=4),
    )


def _shoot_rifle() -> array:
    return mix(
        tone(780.0, 0.06, "square", 0.17, slide=0.62, decay=1.3, duty=0.35),
        noise_burst(0.035, 0.10, 2.5, seed=5),
    )


def _plasma_explode() -> array:
    return mix(
        noise_burst(0.34, 0.30, 2.2, lowpass=0.18, seed=6),
        tone(120.0, 0.3, "sine", 0.26, slide=0.32, decay=1.8),
        tone(880.0, 0.16, "tri", 0.08, slide=0.4, decay=2.4),
    )


def _explode_meteor() -> array:
    return mix(
        noise_burst(0.24, 0.24, 2.4, lowpass=0.25, seed=7),
        tone(125.0, 0.2, "sine", 0.16, slide=0.5, decay=2.0),
    )


def _shatter_plasma() -> array:
    acc = array("h")
    for i, (t, d) in enumerate(((0.0, 0.05), (0.04, 0.04), (0.09, 0.05),
                                (0.15, 0.04), (0.21, 0.06))):
        overlay(acc, noise_burst(d, 0.22 - i * 0.025, 2.0, lowpass=0.35, seed=20 + i), t)
    overlay(acc, tone(1700.0, 0.3, "tri", 0.12, slide=0.35, decay=2.2), 0.02)
    overlay(acc, noise_burst(0.3, 0.12, 1.5, lowpass=0.7, seed=29), 0.08)
    overlay(acc, tone(90.0, 0.22, "sine", 0.18, slide=0.5, decay=2.0), 0.0)
    return acc


def _hit_meteor() -> array:
    return mix(noise_burst(0.05, 0.16, 2.6, seed=30), tone(320.0, 0.04, "tri", 0.10, decay=3.0))


def _hit_enemy() -> array:
    return mix(noise_burst(0.05, 0.16, 2.4, seed=31), tone(440.0, 0.05, "square", 0.09, decay=2.6, duty=0.3))


def _hit_boss() -> array:
    return mix(tone(220.0, 0.07, "square", 0.14, slide=0.7, decay=2.2), noise_burst(0.05, 0.14, 2.2, seed=32))


def _hit_boss_open() -> array:
    return mix(
        tone(660.0, 0.08, "tri", 0.18, decay=2.2),
        tone(990.0, 0.12, "tri", 0.14, decay=2.4),
        noise_burst(0.07, 0.10, 2.0, lowpass=0.5, seed=33),
    )


def _shield_ricochet() -> array:
    return mix(
        tone(1850.0, 0.16, "tri", 0.20, decay=3.2),
        tone(2650.0, 0.12, "sine", 0.11, slide=1.28, decay=4.0),
        noise_burst(0.03, 0.10, 3.0, lowpass=0.6, seed=34),
    )


def _hit_shield() -> array:
    return mix(
        tone(1100.0, 0.2, "sine", 0.20, slide=1.7, decay=2.2),
        tone(1700.0, 0.14, "tri", 0.09, slide=1.35, decay=2.6),
    )


def _hurt() -> array:
    return mix(
        tone(140.0, 0.28, "square", 0.2, slide=0.45, decay=1.4),
        tone(70.0, 0.32, "saw", 0.12, slide=0.7, decay=1.4),
        noise_burst(0.12, 0.12, 2.2, lowpass=0.2, seed=35),
    )


def _dash() -> array:
    return mix(
        tone(420.0, 0.16, "noise", 0.15, slide=2.4, decay=1.6),
        noise_burst(0.14, 0.12, 2.0, lowpass=0.4, seed=36),
    )


def _dash_ready() -> array:
    return _beep_notes([(660.0, 0.07), (990.0, 0.11)], "tri", 0.15, 2.4, gap=0.02)


def _pickup_repair() -> array:
    return _beep_notes([(523.25, 0.08), (659.25, 0.08), (783.99, 0.16)], "tri", 0.18, 2.0)


def _pickup_rapid() -> array:
    return _beep_notes([(880.0, 0.05), (1100.0, 0.05), (1320.0, 0.07)], "square", 0.11, 2.6, gap=0.012)


def _pickup_triple() -> array:
    acc = array("h")
    for i in range(3):
        overlay(acc, tone(1320.0, 0.07, "tri", 0.16, decay=2.6), i * 0.028)
    return acc


def _pickup_shield() -> array:
    return mix(
        tone(660.0, 0.22, "sine", 0.15, decay=2.2),
        tone(880.0, 0.22, "sine", 0.13, decay=2.2),
        tone(1320.0, 0.2, "tri", 0.09, decay=2.6),
    )


def _reward() -> array:
    return mix(
        bell(523.25, 0.22, 0.8),
        delay(bell(783.99, 0.28, 0.8), 0.09),
    )


def _shard() -> array:
    a, c, e = BEACON_MOTIF
    acc = array("h")
    overlay(acc, bell(a, 0.16, 0.9, decay=2.0), 0.0)
    overlay(acc, bell(c, 0.16, 0.9, decay=2.0), 0.085)
    overlay(acc, bell(e, 0.34, 1.0, decay=2.2), 0.17)
    overlay(acc, bell(e * 2.0, 0.24, 0.35, decay=3.0), 0.20)
    overlay(acc, tone(1318.5, 0.26, "sine", 0.06, decay=3.0), 0.23)
    overlay(acc, noise_burst(0.25, 0.04, 2.0, lowpass=0.9, seed=37), 0.18)
    return acc


def _watch_clear() -> array:
    acc = array("h")
    for i, f in enumerate((523.25, 659.25, 783.99, 1046.5)):
        overlay(acc, bell(f, 0.22 if i < 3 else 0.38, 0.9), i * 0.075)
    overlay(acc, pad_note(523.25, 0.5, "tri", 0.3), 0.22, )
    return acc


def _ui() -> array:
    return tone(1000.0, 0.04, "square", 0.12, duty=0.5)


def _ui_big() -> array:
    return _ui_confirm()


def _ui_confirm() -> array:
    return _beep_notes([(740.0, 0.06), (988.0, 0.1)], "tri", 0.17, 2.2, gap=0.015)


def _ui_back() -> array:
    return _beep_notes([(660.0, 0.055), (440.0, 0.09)], "tri", 0.15, 2.4, gap=0.012)


def _ui_denied() -> array:
    return _beep_notes([(185.0, 0.075), (165.0, 0.1)], "square", 0.14, 1.4, gap=0.03)


def _ui_toggle() -> array:
    return _beep_notes([(1250.0, 0.025), (900.0, 0.04)], "square", 0.10, 2.6, gap=0.01)


def _weapon_switch() -> array:
    return mix(
        noise_burst(0.03, 0.10, 3.0, lowpass=0.7, seed=96),
        tone(1200.0, 0.02, "square", 0.10, decay=2.4, duty=0.25),
        delay(_beep_notes([(660.0, 0.06), (880.0, 0.09)], "tri", 0.16, 2.2, gap=0.012), 0.035),
    )


def _purchase_ok() -> array:
    acc = array("h")
    for i, f in enumerate((587.33, 740.0, 880.0, 1174.7)):
        overlay(acc, bell(f, 0.22 if i < 3 else 0.4, 0.9), i * 0.065)
    overlay(acc, noise_burst(0.18, 0.035, 2.0, lowpass=0.85, seed=97), 0.16)
    return acc


def _pause_in() -> array:
    return mix(
        _beep_notes([(520.0, 0.08), (310.0, 0.14)], "tri", 0.18, 2.0, gap=0.02),
        noise_burst(0.12, 0.08, 2.0, lowpass=0.12, seed=38),
    )


def _pause_out() -> array:
    return _beep_notes([(310.0, 0.07), (520.0, 0.12)], "tri", 0.17, 2.0, gap=0.02)


def _alarm_boss() -> array:
    acc = array("h")
    for i in range(3):
        overlay(acc, tone(660.0 if i % 2 == 0 else 495.0, 0.2, "square", 0.16,
                          decay=0.8, duty=0.25), i * 0.22)
    overlay(acc, noise_burst(0.5, 0.05, 1.5, lowpass=0.3, seed=39), 0.0)
    return acc


def _alarm_hull() -> array:
    return _beep_notes([(740.0, 0.07), (740.0, 0.1)], "square", 0.12, 1.6, gap=0.06)


def _alarm_colony() -> array:
    return _beep_notes([(330.0, 0.24), (247.0, 0.34)], "square", 0.15, 1.2, gap=0.03)


def _warning() -> array:
    return _beep_notes([(440.0, 0.1), (330.0, 0.14)], "square", 0.14, 1.2, gap=0.03)


def _boss_phase() -> array:
    return mix(
        tone(70.0, 0.7, "saw", 0.18, slide=0.5, decay=1.2),
        tone(140.0, 0.6, "square", 0.10, slide=0.6, decay=1.4),
        noise_burst(0.35, 0.16, 2.0, lowpass=0.15, seed=40),
        delay(bell(659.25, 0.4, 0.8, decay=2.2), 0.12),
    )


def _boss_guard() -> array:
    acc = array("h")
    for i, f in enumerate((523.25, 783.99, 1046.5, 1318.5)):
        overlay(acc, tone(f, 0.42, "tri", 0.16, decay=0.0, attack=0.05, release=0.2,
                          vibrato=0.01, vib_rate=9.0), i * 0.035)
    return acc


def _core_open() -> array:
    return mix(
        tone(392.0, 0.34, "tri", 0.20, slide=2.0, decay=1.2, attack=0.04),
        tone(261.63, 0.3, "sine", 0.14, slide=1.5, decay=1.6),
        bell(783.99, 0.3, 0.7, decay=2.2),
        noise_burst(0.2, 0.07, 1.8, lowpass=0.5, seed=41),
    )


def _herder_lunge_warn() -> array:
    acc = array("h")
    overlay(acc, tone(520.0, 0.1, "square", 0.14, slide=1.35, decay=1.0, duty=0.25), 0.0)
    overlay(acc, tone(700.0, 0.13, "square", 0.15, slide=1.3, decay=1.0, duty=0.25), 0.1)
    return acc


def _herder_dash_warn() -> array:
    return mix(
        tone(160.0, 0.42, "saw", 0.16, slide=1.8, decay=0.8),
        tone(80.0, 0.42, "square", 0.10, slide=1.5, decay=1.2, duty=0.3),
    )


def _harvester_sweep_charge() -> array:
    # Long rising tone (0.95 s): clearly telegraphs the arena-wide pass.
    return mix(
        tone(220.0, 0.95, "sine", 0.20, slide=4.0, decay=0.0, attack=0.08, release=0.06,
             vibrato=0.015, vib_rate=12.0),
        tone(110.0, 0.95, "tri", 0.14, slide=4.0, decay=0.0, attack=0.1, release=0.06),
        noise_burst(0.9, 0.06, 0.0, lowpass=0.2, attack=0.5, seed=42),
    )


def _harvester_sweep_pass() -> array:
    return mix(
        noise_burst(0.38, 0.24, 1.6, lowpass=0.35, attack=0.03, seed=43),
        tone(620.0, 0.36, "saw", 0.12, slide=0.4, decay=1.2),
    )


def _shepherd_ray_charge() -> array:
    return mix(
        tone(180.0, 0.86, "saw", 0.18, slide=6.7, decay=0.0, attack=0.06, release=0.05,
             vibrato=0.02, vib_rate=18.0),
        tone(360.0, 0.86, "sine", 0.13, slide=6.7, decay=0.0, attack=0.08, release=0.05),
        noise_burst(0.8, 0.05, 0.0, lowpass=0.6, attack=0.55, seed=44),
    )


def _ray_fire() -> array:
    return mix(
        tone(900.0, 0.28, "saw", 0.2, decay=1.0, vibrato=0.02, vib_rate=30.0),
        tone(1800.0, 0.28, "square", 0.1, decay=1.2, duty=0.3, vibrato=0.02, vib_rate=30.0),
        noise_burst(0.26, 0.14, 1.4, lowpass=0.7, seed=45),
    )


def _shepherd_tp_compress() -> array:
    return mix(
        tone(700.0, 0.28, "tri", 0.18, slide=1.9, decay=0.6, attack=0.03),
        noise_burst(0.26, 0.12, 1.2, lowpass=0.4, attack=0.2, seed=46),
    )


def _shepherd_tp_vanish() -> array:
    return mix(
        tone(1500.0, 0.15, "saw", 0.18, slide=0.15, decay=1.4),
        noise_burst(0.1, 0.12, 2.4, lowpass=0.5, seed=47),
    )


def _shepherd_tp_return() -> array:
    return mix(
        noise_burst(0.16, 0.18, 2.4, lowpass=0.6, seed=48),
        tone(523.25, 0.24, "tri", 0.18, decay=1.8),
        tone(659.25, 0.26, "sine", 0.14, decay=2.0),
    )


def _warp_enter() -> array:
    dur = 2.2
    return mix(
        tone(48.0, dur, "sine", 0.22, slide=2.4, decay=0.0, attack=0.8, release=0.3, vibrato=0.02, vib_rate=5.0),
        tone(110.0, dur, "saw", 0.10, slide=4.0, decay=1.0, attack=0.9, release=0.25),
        noise_burst(dur, 0.20, 1.0, lowpass=0.12, attack=1.4, seed=49),
        noise_burst(dur * 0.7, 0.08, 1.5, lowpass=0.7, attack=1.2, seed=50),
    )


def _warp_pulse() -> array:
    return mix(tone(95.0, 0.3, "sine", 0.25, slide=0.6, decay=2.0),
               noise_burst(0.22, 0.1, 2.0, lowpass=0.2, seed=51))


def _warp_impact() -> array:
    return mix(
        noise_burst(0.5, 0.30, 1.8, lowpass=0.2, seed=52),
        tone(70.0, 0.45, "sine", 0.28, slide=0.45, decay=1.8),
        tone(140.0, 0.3, "saw", 0.10, slide=0.5, decay=1.8),
    )


def _boss_materialize() -> array:
    return mix(
        tone(110.0, 0.55, "saw", 0.16, slide=2.0, decay=1.0, attack=0.2),
        tone(220.0, 0.5, "tri", 0.12, slide=1.5, decay=1.2, attack=0.2),
        bell(880.0, 0.42, 0.8, decay=2.0),
        noise_burst(0.4, 0.10, 1.6, lowpass=0.6, attack=0.2, seed=53),
    )


def _warp_end() -> array:
    return mix(
        bell(440.0, 0.3, 0.8, decay=2.2),
        bell(659.25, 0.4, 0.7, decay=2.4),
    )


def _boss_laser() -> array:
    return tone(1200.0, 0.35, "saw", 0.1, slide=0.3, decay=1.6)


def _step_metal() -> array:
    return mix(
        noise_burst(0.07, 0.14, 3.0, lowpass=0.35, seed=54),
        tone(135.0, 0.07, "tri", 0.14, slide=0.75, decay=2.6),
    )


def _step_metal_carry() -> array:
    return mix(
        noise_burst(0.08, 0.15, 2.8, lowpass=0.3, seed=55),
        tone(105.0, 0.09, "tri", 0.18, slide=0.72, decay=2.4),
        tone(920.0, 0.04, "square", 0.05, decay=3.0, duty=0.3),
    )


def _door_slide() -> array:
    acc = array("h")
    overlay(acc, noise_burst(0.22, 0.12, 1.2, lowpass=0.4, attack=0.05, seed=56), 0.0)
    overlay(acc, tone(180.0, 0.1, "tri", 0.14, slide=0.7, decay=2.0), 0.0)
    overlay(acc, tone(150.0, 0.1, "tri", 0.13, slide=0.7, decay=2.0), 0.22)
    return acc


def _charge_pickup() -> array:
    return mix(
        tone(220.0, 0.18, "tri", 0.16, slide=1.5, decay=1.6),
        tone(660.0, 0.1, "square", 0.08, decay=2.4, duty=0.3),
        noise_burst(0.05, 0.08, 2.5, lowpass=0.5, seed=57),
    )


def _charge_install() -> array:
    acc = array("h")
    overlay(acc, mix(tone(120.0, 0.1, "tri", 0.22, slide=0.6, decay=2.2),
                     noise_burst(0.06, 0.12, 2.4, lowpass=0.4, seed=58)), 0.0)
    for i, f in enumerate((329.63, 440.0, 659.25)):
        overlay(acc, tone(f, 0.2, "tri", 0.13, decay=2.0), 0.06 + i * 0.055)
    return acc


def _kit_pickup() -> array:
    return mix(
        noise_burst(0.05, 0.12, 2.6, lowpass=0.5, seed=59),
        _beep_notes([(440.0, 0.06), (587.33, 0.1)], "tri", 0.14, 2.4, gap=0.015),
    )


def _enemy_alert() -> array:
    return _beep_notes([(392.0, 0.07), (311.13, 0.1)], "square", 0.12, 1.6, gap=0.03)


def _spark_warn() -> array:
    return mix(
        tone(520.0, 0.26, "sine", 0.14, slide=1.9, decay=1.2, attack=0.04, vibrato=0.02, vib_rate=14.0),
        tone(1040.0, 0.2, "tri", 0.06, slide=1.6, decay=1.6, attack=0.05),
    )


def _dust_lunge() -> array:
    return mix(
        noise_burst(0.1, 0.14, 2.2, lowpass=0.25, seed=60),
        tone(260.0, 0.08, "saw", 0.10, slide=1.4, decay=1.8),
    )


def _o2_low() -> array:
    return _beep_notes([(600.0, 0.08), (520.0, 0.08), (440.0, 0.12)], "tri", 0.18, 1.8, gap=0.04)


def _breath_low() -> array:
    # A short strained inhale + exhale, never a constant loop.
    inhale = noise_burst(0.24, 0.16, 1.0, lowpass=0.22, attack=0.12, seed=66)
    exhale = noise_burst(0.3, 0.12, 1.4, lowpass=0.14, attack=0.06, seed=67)
    return mix(inhale, delay(exhale, 0.24))


def _terminal_open() -> array:
    return mix(
        tone(660.0, 0.06, "tri", 0.14, decay=2.2),
        delay(tone(990.0, 0.12, "tri", 0.14, decay=2.4), 0.06),
        noise_burst(0.025, 0.08, 2.5, lowpass=0.6, seed=68),
    )


def _terminal_close() -> array:
    return mix(
        tone(880.0, 0.05, "tri", 0.12, decay=2.4),
        delay(tone(587.33, 0.09, "tri", 0.12, decay=2.6), 0.05),
    )


def _brush() -> array:
    return mix(
        noise_burst(0.13, 0.15, 1.6, lowpass=0.45, attack=0.03, seed=69),
        noise_burst(0.1, 0.08, 2.2, lowpass=0.75, attack=0.02, seed=70),
    )


def _dust_return() -> array:
    return mix(
        noise_burst(0.42, 0.12, 1.6, lowpass=0.08, attack=0.2, seed=71),
        delay(noise_burst(0.26, 0.08, 1.8, lowpass=0.5, attack=0.1, seed=72), 0.12),
    )


def _torch_weld() -> array:
    return mix(
        noise_burst(0.14, 0.16, 1.4, lowpass=0.82, seed=73),
        tone(120.0, 0.12, "saw", 0.07, decay=1.0, vibrato=0.04, vib_rate=36.0),
        noise_burst(0.08, 0.08, 2.4, lowpass=0.35, seed=74),
    )


def _torch_hot_warn() -> array:
    return _beep_notes([(1000.0, 0.045), (1000.0, 0.07)], "square", 0.14, 1.6, gap=0.035)


def _torch_rupture() -> array:
    return mix(
        noise_burst(0.16, 0.24, 2.2, lowpass=0.7, seed=75),
        tone(190.0, 0.3, "saw", 0.16, slide=0.45, decay=1.6),
        delay(noise_burst(0.28, 0.10, 1.6, lowpass=0.8, seed=76), 0.05),
    )


def _valve_pressure() -> array:
    return mix(
        noise_burst(0.18, 0.10, 1.4, lowpass=0.55, attack=0.04, seed=77),
        tone(330.0, 0.07, "tri", 0.08, decay=2.6),
    )


def _valve_low() -> array:
    return mix(
        tone(260.0, 0.16, "tri", 0.16, slide=0.85, decay=1.4),
        noise_burst(0.14, 0.08, 1.4, lowpass=0.1, seed=78),
    )


def _valve_burst() -> array:
    return mix(
        noise_burst(0.46, 0.30, 1.6, lowpass=0.35, attack=0.01, seed=79),
        tone(95.0, 0.38, "sine", 0.24, slide=0.5, decay=1.6),
        tone(700.0, 0.2, "saw", 0.08, slide=0.3, decay=2.2),
    )


def _airlock_lock(index: int) -> array:
    freqs = ((880.0, 120.0), (1130.0, 150.0), (1420.0, 180.0))
    f, thud = freqs[max(0, min(2, index))]
    return mix(
        tone(f, 0.05, "square", 0.16, decay=2.4, duty=0.25),
        tone(f * 1.5, 0.08, "tri", 0.10, decay=3.0),
        tone(thud, 0.1, "tri", 0.2, slide=0.7, decay=2.4),
        noise_burst(0.035, 0.12, 2.8, lowpass=0.5, seed=80 + index),
    )


def _thunder_far() -> array:
    return mix(
        noise_burst(1.2, 0.28, 1.5, lowpass=0.03, attack=0.18, seed=81),
        tone(55.0, 1.0, "sine", 0.12, slide=0.7, decay=1.4, attack=0.15),
    )


def _thunder_near() -> array:
    return mix(
        noise_burst(0.14, 0.34, 2.2, lowpass=0.6, seed=82),
        delay(noise_burst(1.5, 0.36, 1.5, lowpass=0.025, attack=0.08, seed=83), 0.04),
        tone(62.0, 1.1, "sine", 0.18, slide=0.55, decay=1.3, attack=0.06),
    )


def _hull_groan() -> array:
    return mix(
        tone(78.0, 0.85, "tri", 0.22, slide=0.7, decay=0.0, attack=0.18, release=0.35,
             vibrato=0.025, vib_rate=3.2),
        tone(117.0, 0.7, "saw", 0.07, slide=0.75, decay=0.0, attack=0.22, release=0.3),
    )


def _day_clear() -> array:
    acc = array("h")
    for i, f in enumerate((523.25, 659.25, 783.99, 1046.5)):
        overlay(acc, bell(f, 0.24 if i < 3 else 0.42, 0.9), i * 0.08)
    overlay(acc, pad_note(523.25, 0.6, "tri", 0.3), 0.24)
    return acc


def _day_fail() -> array:
    return mix(
        _beep_notes([(330.0, 0.16), (247.0, 0.2), (165.0, 0.36)], "saw", 0.16, 1.2, gap=0.03),
        noise_burst(0.45, 0.16, 1.6, lowpass=0.12, seed=84),
    )


def _comm_sova() -> array:
    return mix(
        tone(1500.0, 0.012, "square", 0.10, decay=2.0, duty=0.3),
        noise_burst(0.035, 0.05, 2.5, lowpass=0.7, seed=85),
        tone(880.0, 0.08, "tri", 0.10, slide=1.08, decay=1.8),
    )


def _comm_soyka() -> array:
    return mix(
        tone(1200.0, 0.012, "square", 0.08, decay=2.0, duty=0.25),
        tone(660.0, 0.07, "tri", 0.10, slide=1.04, decay=2.0),
    )


def _comm_shep() -> array:
    return mix(
        noise_burst(0.17, 0.20, 1.2, lowpass=0.55, seed=86),
        tone(220.0, 0.15, "saw", 0.14, slide=0.5, decay=1.0, vibrato=0.06, vib_rate=26.0),
        tone(1300.0, 0.02, "square", 0.08, decay=2.0, duty=0.2),
    )


def _comm_harvester() -> array:
    return mix(
        tone(160.0, 0.06, "square", 0.12, decay=2.0, duty=0.3),
        noise_burst(0.1, 0.10, 1.8, lowpass=0.45, seed=87),
        tone(960.0, 0.06, "tri", 0.08, slide=0.8, decay=2.4),
    )


def _comm_static() -> array:
    acc = array("h")
    for i, d in enumerate((0.05, 0.03, 0.08, 0.04)):
        overlay(acc, noise_burst(d, 0.16, 1.6, lowpass=0.6, seed=90 + i), i * 0.045)
    return acc


def _comm_archive() -> array:
    return mix(
        tone(1318.5, 0.07, "sine", 0.12, decay=2.4),
        delay(tone(987.8, 0.12, "sine", 0.12, decay=2.4), 0.07),
        noise_burst(0.025, 0.06, 2.5, lowpass=0.7, seed=88),
    )


def _beacon_true() -> array:
    a, c, e = BEACON_MOTIF
    acc = array("h")
    overlay(acc, bell(a, 0.3, 0.9, decay=2.0), 0.0)
    overlay(acc, bell(c, 0.3, 0.9, decay=2.0), 0.26)
    overlay(acc, bell(e, 0.5, 1.0, decay=2.0), 0.52)
    # the theme assembles into a resolved A-minor -> F-major lift
    overlay(acc, pad_note(a, 1.4, "tri", 0.34), 0.95)
    overlay(acc, pad_note(c, 1.4, "tri", 0.30), 0.95)
    overlay(acc, pad_note(e, 1.4, "tri", 0.30), 0.95)
    overlay(acc, bell(a * 2.0, 1.1, 0.7, decay=2.2), 1.05)
    overlay(acc, pad_note(174.61, 1.3, "tri", 0.30), 1.75)
    overlay(acc, pad_note(220.0, 1.3, "tri", 0.28), 1.75)
    overlay(acc, pad_note(261.63, 1.3, "tri", 0.28), 1.75)
    overlay(acc, bell(523.25, 1.0, 0.65, decay=2.4), 1.9)
    return acc


def _beacon_duty() -> array:
    a, c, e = BEACON_MOTIF
    acc = array("h")
    overlay(acc, bell(a, 0.34, 0.9, decay=2.0), 0.0)
    overlay(acc, bell(c, 0.34, 0.9, decay=2.0), 0.3)
    overlay(acc, bell(e, 0.5, 0.9, decay=2.0), 0.6)
    # no home chord: a suspended D hangs over a bare low E, never resolving
    overlay(acc, bell(587.33, 0.9, 0.55, decay=2.4), 1.05)
    overlay(acc, tone(82.41, 1.2, "sine", 0.20, decay=0.0, attack=0.15, release=0.5,
                      vibrato=0.01, vib_rate=1.2), 1.0)
    overlay(acc, tone(123.47, 1.2, "tri", 0.12, decay=0.0, attack=0.2, release=0.5), 1.0)
    return acc


def _beacon_silence() -> array:
    a, c, _e = BEACON_MOTIF
    acc = array("h")
    overlay(acc, bell(a, 0.28, 0.9, decay=2.0), 0.0)
    overlay(acc, bell(c, 0.28, 0.9, decay=2.0), 0.27)
    # the third note never arrives: the line is cut and falls into static
    overlay(acc, tone(523.25, 0.05, "square", 0.1, slide=0.5, decay=1.0), 0.55)
    overlay(acc, noise_burst(0.5, 0.10, 1.4, lowpass=0.4, seed=89), 0.57)
    return acc


def _defeat() -> array:
    return mix(
        tone(110.0, 0.8, "saw", 0.18, slide=0.4, decay=1.2),
        noise_burst(0.5, 0.18, 1.8, lowpass=0.15, seed=95),
        _beep_notes([(440.0, 0.22), (349.23, 0.3)], "tri", 0.14, 1.6, gap=0.05),
    )


def _chapter_complete() -> array:
    a, c, e = BEACON_MOTIF
    acc = array("h")
    for i, f in enumerate((a, c, e)):
        overlay(acc, bell(f, 0.3, 0.9, decay=2.0), i * 0.2)
    for f in (a, c, e, a * 2.0):
        overlay(acc, pad_note(f, 1.2, "tri", 0.28), 0.6)
    overlay(acc, bell(e * 2.0, 0.9, 0.6, decay=2.4), 0.75)
    return acc


def _type() -> array:
    return tone(1500.0, 0.012, "square", 0.04, decay=1.0)


SFX_BUILDERS = {
    # classic names kept for compatibility
    "shoot": _shoot_impulse,
    "shoot_impulse": _shoot_impulse,
    "shoot_fan": _shoot_fan,
    "shoot_lancet": _shoot_lancet,
    "shoot_plasma": _shoot_plasma,
    "shoot_rifle": _shoot_rifle,
    "plasma_explode": _plasma_explode,
    "explode": lambda: mix(noise_burst(0.32, 0.22, 2.2, lowpass=0.3, seed=101),
                           tone(150.0, 0.25, "square", 0.12, slide=0.4, decay=2.0)),
    "explode_big": lambda: mix(noise_burst(0.55, 0.30, 1.8, lowpass=0.22, seed=102),
                               tone(110.0, 0.5, "square", 0.16, slide=0.35, decay=1.6),
                               tone(220.0, 0.2, "saw", 0.08, slide=0.8, decay=2.0)),
    "explode_meteor": _explode_meteor,
    "shatter_plasma": _shatter_plasma,
    "enemy_shoot": lambda: tone(330.0, 0.09, "square", 0.13, slide=0.6, decay=1.5, duty=0.5),
    "hit": lambda: mix(noise_burst(0.05, 0.16, 2.0, seed=103)),
    "hit_meteor": _hit_meteor,
    "hit_enemy": _hit_enemy,
    "hit_boss": _hit_boss,
    "hit_boss_open": _hit_boss_open,
    "shield_ricochet": _shield_ricochet,
    "hit_shield": _hit_shield,
    "invuln_ping": lambda: tone(240.0, 0.05, "square", 0.10, decay=2.2, duty=0.3),
    "hurt": _hurt,
    "dash": _dash,
    "dash_ready": _dash_ready,
    "pickup": _pickup_repair,
    "pickup_repair": _pickup_repair,
    "pickup_rapid": _pickup_rapid,
    "pickup_triple": _pickup_triple,
    "pickup_shield": _pickup_shield,
    "reward": _reward,
    "shard": _shard,
    "watch_clear": _watch_clear,
    "ui": _ui,
    "ui_big": _ui_big,
    "ui_confirm": _ui_confirm,
    "ui_back": _ui_back,
    "ui_denied": _ui_denied,
    "ui_toggle": _ui_toggle,
    "weapon_switch": _weapon_switch,
    "purchase_ok": _purchase_ok,
    "pause_in": _pause_in,
    "pause_out": _pause_out,
    "warning": _warning,
    "alarm_boss": _alarm_boss,
    "alarm_hull": _alarm_hull,
    "alarm_colony": _alarm_colony,
    "boss_phase": _boss_phase,
    "boss_guard": _boss_guard,
    "core_open": _core_open,
    "herder_lunge_warn": _herder_lunge_warn,
    "herder_dash_warn": _herder_dash_warn,
    "harvester_sweep_charge": _harvester_sweep_charge,
    "harvester_sweep_pass": _harvester_sweep_pass,
    "shepherd_ray_charge": _shepherd_ray_charge,
    "ray_fire": _ray_fire,
    "shepherd_tp_compress": _shepherd_tp_compress,
    "shepherd_tp_vanish": _shepherd_tp_vanish,
    "shepherd_tp_return": _shepherd_tp_return,
    "warp_enter": _warp_enter,
    "warp_pulse": _warp_pulse,
    "warp_impact": _warp_impact,
    "boss_materialize": _boss_materialize,
    "warp_end": _warp_end,
    "boss_laser": _boss_laser,
    "step_metal": _step_metal,
    "step_metal_carry": _step_metal_carry,
    "door_slide": _door_slide,
    "charge_pickup": _charge_pickup,
    "charge_install": _charge_install,
    "kit_pickup": _kit_pickup,
    "enemy_alert": _enemy_alert,
    "spark_warn": _spark_warn,
    "dust_lunge": _dust_lunge,
    "o2_low": _o2_low,
    "breath_low": _breath_low,
    "terminal_open": _terminal_open,
    "terminal_close": _terminal_close,
    "brush": _brush,
    "dust_return": _dust_return,
    "torch_weld": _torch_weld,
    "torch_hot_warn": _torch_hot_warn,
    "torch_rupture": _torch_rupture,
    "valve_pressure": _valve_pressure,
    "valve_low": _valve_low,
    "valve_burst": _valve_burst,
    "airlock_lock_1": lambda: _airlock_lock(0),
    "airlock_lock_2": lambda: _airlock_lock(1),
    "airlock_lock_3": lambda: _airlock_lock(2),
    "thunder_far": _thunder_far,
    "thunder_near": _thunder_near,
    "hull_groan": _hull_groan,
    "day_clear": _day_clear,
    "day_fail": _day_fail,
    "comm_sova": _comm_sova,
    "comm_soyka": _comm_soyka,
    "comm_shep": _comm_shep,
    "comm_harvester": _comm_harvester,
    "comm_static": _comm_static,
    "comm_archive": _comm_archive,
    "beacon_true": _beacon_true,
    "beacon_duty": _beacon_duty,
    "beacon_silence": _beacon_silence,
    "defeat": _defeat,
    "chapter_complete": _chapter_complete,
    "type": _type,
}


def build_sfx(name: str) -> array | None:
    builder = SFX_BUILDERS.get(name)
    if builder is None:
        return None
    return builder()


__all__ = [
    "SR", "BEACON_MOTIF", "THEME_CHORDS", "MUSIC_CONFIGS", "MUSIC_ALIASES",
    "SFX_BUILDERS", "build_music", "build_ambience", "build_sfx",
    "tone", "noise_burst", "mix", "seq", "silence", "overlay", "delay",
]
