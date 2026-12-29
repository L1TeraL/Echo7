"""Sound engine for «ЭХО-7: Последний свет» — chapter one soundscape.

Design
------
* **Procedural fallback first.**  Every cue, loop and comm signal has a
  deterministic procedural version built by :mod:`game.audio_synth`, so the
  game is fully playable without a single audio asset.
* **Local replaceable files.**  Music, ambience, voice lines (and even
  individual effects) can be overridden without touching game code by dropping
  a file named after its cue key into ``assets/audio/<folder>/`` (or the
  directory named by ``ECHO7_AUDIO_DIR``).  Supported extensions: ``.ogg``,
  ``.wav``, ``.mp3``, ``.flac``.  Missing or broken files silently fall back
  to the procedural version.
* **Separate buses.**  Music (channel 0), ambience (channel 1), voice
  (channel 2), warnings (channel 3) and preview (channel 4) are reserved;
  gameplay effects use the remaining channels, so a hit can never cut a
  warning, voice line or the music bed.
* **Mix priority.**  Warnings to the player → key spoken line → impacts and
  rewards → music and background.  Spoken lines duck music and ambience,
  warnings replace each other on their own channel, and frequent cues are
  throttled and limited in polyphony so they never stack into crackle.
* **No device, no crash.**  If the mixer cannot be initialised (CI, headless
  or a machine without an audio device) every method becomes a silent no-op.

No network access, paid services or external assets are required.
"""
from __future__ import annotations

import math
import os
import sys
import time
from array import array

import pygame

from . import audio_synth as synth
from .audio_synth import SR
from .voice_lines import (
    RADIO_COMM,
    VOICE_DIR,
    VOICE_LINES,
    voice_for_text,
)

AUDIO_EXTENSIONS = (".ogg", ".wav", ".mp3", ".flac")
AUDIO_FOLDERS = ("music", "ambience", "voice", "sfx")

# Reserved mixer channels: nothing in the game may steal them.
CH_MUSIC = 0
CH_AMBIENCE = 1
CH_VOICE = 2
CH_WARNING = 3
CH_PREVIEW = 4
RESERVED_CHANNELS = 5
TOTAL_CHANNELS = 32

# Affects the continuous night-watch bed only; comms, speech, weapons,
# warnings, music and daytime/environmental sound design retain their mix.
AMBIENCE_INTENSITIES = ("soft", "normal", "minimal")
NIGHT_AMBIENCES = frozenset(("cockpit", "arena"))
MINIMAL_AMBIENCE_GAIN = 0.18

# Logical cue aliases.  Legacy names ("shoot", "pickup", ...) are real cues
# in their own right and stay unaliased so old call sites keep working.
SFX_ALIASES: dict[str, str] = {
    # Chapter 2 beam cues reuse the existing synthesized hardware palette.
    "shoot_beam": "shoot_lancet",
    "beam_overheat": "torch_hot_warn",
    "anomaly_hum": "warp_pulse",
}

# Mix priority categories.  "warn" and "voice" are the top two tiers; "ui" and
# "sfx" are impact/reward/general cues; music and ambience live on their own
# buses.
WARN_SFX = {
    "warning", "alarm_boss", "alarm_hull", "alarm_colony", "o2_low",
    "spark_warn", "dust_lunge", "torch_hot_warn", "valve_low",
    "herder_lunge_warn", "herder_dash_warn", "harvester_sweep_charge",
    "shepherd_ray_charge",
}
UI_SFX = {
    "ui", "ui_big", "ui_confirm", "ui_back", "ui_denied", "ui_toggle",
    "pause_in", "pause_out", "type",
}
VOICE_SFX = {
    "comm_sova", "comm_soyka", "comm_shep", "comm_harvester", "comm_static",
    "comm_archive",
}

# Minimum seconds between retriggers of the same cue (anti-crackle).
THROTTLE = {
    "shoot_impulse": 0.035,
    "shoot_fan": 0.035,
    "shoot_lancet": 0.035,
    "shoot_plasma": 0.035,
    "shoot_rifle": 0.035,
    "hit_meteor": 0.035,
    "hit_enemy": 0.035,
    "hit_boss": 0.03,
    "hit_boss_open": 0.03,
    "shield_ricochet": 0.05,
    "invuln_ping": 0.08,
    "hit_shield": 0.06,
    "hurt": 0.08,
    "dash": 0.05,
    "enemy_shoot": 0.045,
    "explode": 0.035,
    "explode_meteor": 0.035,
    "explode_big": 0.05,
    "shatter_plasma": 0.05,
    "plasma_explode": 0.04,
    "step_metal": 0.08,
    "step_metal_carry": 0.08,
    "brush": 0.06,
    "torch_weld": 0.055,
    "valve_pressure": 0.06,
    "type": 0.035,
    "comm_sova": 0.06,
    "comm_soyka": 0.06,
    "comm_shep": 0.06,
    "ui": 0.03,
    "ui_denied": 0.12,
    "ui_confirm": 0.05,
    "ui_back": 0.05,
    "alarm_hull": 0.3,
    "alarm_colony": 0.3,
    "torch_hot_warn": 0.25,
    "valve_low": 0.3,
    "spark_warn": 0.2,
    "pickup_repair": 0.05,
    "pickup_rapid": 0.05,
    "pickup_triple": 0.05,
    "pickup_shield": 0.05,
    "shard": 0.05,
    "reward": 0.08,
    "weapon_switch": 0.06,
    "purchase_ok": 0.06,
}

# Maximum simultaneous voices of one cue.
MAX_STACK = {
    "shoot_impulse": 3,
    "shoot_fan": 2,
    "shoot_lancet": 2,
    "shoot_plasma": 2,
    "shoot_rifle": 3,
    "hit_meteor": 2,
    "hit_enemy": 2,
    "hit_boss": 2,
    "enemy_shoot": 2,
    "explode": 2,
    "explode_meteor": 2,
    "step_metal": 1,
    "step_metal_carry": 1,
    "type": 2,
    "comm_sova": 1,
    "comm_soyka": 1,
    "comm_shep": 1,
}
DEFAULT_MAX_STACK = 2


# ---------------------------------------------------------------------------
# Local audio directory discovery
# ---------------------------------------------------------------------------

def project_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def audio_search_dirs() -> list[str]:
    """Directories searched for local audio overrides, in priority order."""
    dirs: list[str] = []

    def add(path: str | None) -> None:
        if not path:
            return
        path = os.path.abspath(os.path.expanduser(path))
        if path not in dirs:
            dirs.append(path)

    add(os.environ.get("ECHO7_AUDIO_DIR"))
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        add(os.path.join(bundle, "assets", "audio"))
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        add(os.path.join(exe_dir, "assets", "audio"))
        if sys.platform == "darwin":
            # .../ECHO-7.app/Contents/MacOS/ECHO-7 -> Contents/Resources
            add(os.path.join(os.path.dirname(exe_dir), "Resources", "assets", "audio"))
    add(os.path.join(project_root(), "assets", "audio"))
    return dirs


def _safe_key(key: str) -> bool:
    return bool(key) and all(ch.isalnum() or ch in "_-" for ch in key)


def find_audio_file(folder: str, key: str) -> str | None:
    """Return the first local override file for ``folder/key`` if present."""
    if folder not in AUDIO_FOLDERS or not _safe_key(str(key)):
        return None
    for root in audio_search_dirs():
        base = os.path.join(root, folder, str(key))
        for ext in AUDIO_EXTENSIONS:
            path = base + ext
            if os.path.isfile(path):
                return path
    return None


def available_local_files() -> dict[str, dict[str, str]]:
    """Map folder -> key -> path for every local override currently found."""
    found: dict[str, dict[str, str]] = {f: {} for f in AUDIO_FOLDERS}
    for root in reversed(audio_search_dirs()):
        for folder in AUDIO_FOLDERS:
            directory = os.path.join(root, folder)
            if not os.path.isdir(directory):
                continue
            for entry in sorted(os.listdir(directory)):
                stem, ext = os.path.splitext(entry)
                if ext.lower() in AUDIO_EXTENSIONS and _safe_key(stem):
                    found[folder][stem] = os.path.join(directory, entry)
    return found


def canonical_music(name: str) -> str | None:
    if not isinstance(name, str) or not name:
        return None
    name = synth.MUSIC_ALIASES.get(name, name)
    return name if name in synth.MUSIC_CONFIGS else None


def canonical_sfx(name: str) -> str:
    return SFX_ALIASES.get(name, name)


# ---------------------------------------------------------------------------
# Audio engine
# ---------------------------------------------------------------------------

class Audio:
    def __init__(self) -> None:
        self.enabled = False
        self.muted = False
        self.paused = False
        # Separate user-facing bus levels (0..1).  Music, ambience and voice
        # each have their own bus; effects include warnings and UI.
        self.music_volume = 0.62
        self.ambience_volume = 0.50
        self.sfx_volume = 0.85
        self.voice_volume = 0.95
        self.ambience_intensity = "soft"
        self.current_track: str | None = None
        self.current_ambience: str | None = None
        self.current_ambience_variant: str | None = None
        self._voice_clip_volume = 0.9
        # channel -> original event volume, category and initial SFX duck
        self._playing_levels: dict[int, tuple[float, str, float]] = {}
        self.sounds: dict[str, pygame.mixer.Sound | None] = {}
        self.tracks: dict[str, pygame.mixer.Sound] = {}
        self.ambiences: dict[str, pygame.mixer.Sound] = {}
        self._voice_files: dict[str, pygame.mixer.Sound | None] = {}
        self._last_played: dict[str, float] = {}
        self._active: dict[str, list] = {}
        self._duck_sources: set[str] = set()
        self._radio_hold = 0.0
        self._voice_is_radio = False
        self._last_duck = -1.0
        self.music_starts = 0
        try:
            if pygame.mixer.get_init() is not None:
                pygame.mixer.quit()
            pygame.mixer.init(SR, -16, 1, 512)
            fmt = pygame.mixer.get_init()
            self.enabled = bool(fmt and fmt[0] == SR and fmt[2] == 1)
            if not self.enabled and fmt is not None:
                # Unexpected native format: stay silent rather than play
                # 22 kHz mono buffers at the wrong speed/pitch.
                pygame.mixer.quit()
        except pygame.error:
            self.enabled = False
        if self.enabled:
            try:
                pygame.mixer.set_num_channels(TOTAL_CHANNELS)
                pygame.mixer.set_reserved(RESERVED_CHANNELS)
                self._apply_volumes()
            except pygame.error:
                self.enabled = False

    # ------------------------------------------------------------------
    # Loading helpers (procedural fallback + local overrides)
    # ------------------------------------------------------------------
    def _load_local_sound(self, folder: str, key: str) -> pygame.mixer.Sound | None:
        path = find_audio_file(folder, key)
        if path is None:
            return None
        try:
            return pygame.mixer.Sound(path)
        except Exception:
            return None

    def _get_sfx(self, name: str) -> pygame.mixer.Sound | None:
        if name in self.sounds:
            return self.sounds[name]
        snd = self._load_local_sound("sfx", name)
        if snd is None:
            data = synth.build_sfx(name)
            if data is not None:
                try:
                    snd = pygame.mixer.Sound(buffer=data.tobytes())
                except pygame.error:
                    snd = None
        self.sounds[name] = snd
        return snd

    def _get_music(self, name: str) -> pygame.mixer.Sound | None:
        if name in self.tracks:
            return self.tracks[name]
        snd = self._load_local_sound("music", name)
        if snd is None:
            try:
                data = synth.build_music(name)
                snd = pygame.mixer.Sound(buffer=data.tobytes())
            except pygame.error:
                snd = None
        if snd is not None:
            self.tracks[name] = snd
        return snd

    def _ambience_key(self, name: str) -> str:
        # Keep the canonical scene name (arena) and its selected timbre
        # separate so switching to soft/minimal doesn't confuse scene routing.
        return "arena_soft" if name == "arena" and self.ambience_intensity != "normal" else name

    def _get_ambience(self, name: str) -> pygame.mixer.Sound | None:
        key = self._ambience_key(name)
        if key in self.ambiences:
            return self.ambiences[key]
        # An optional arena_soft override serves soft/minimal only; the
        # established arena override is used as-is in normal mode.
        snd = self._load_local_sound("ambience", key)
        if snd is None:
            data = synth.build_ambience(name, intensity=self.ambience_intensity)
            if data is not None:
                try:
                    snd = pygame.mixer.Sound(buffer=data.tobytes())
                except pygame.error:
                    snd = None
        if snd is not None:
            self.ambiences[key] = snd
        return snd

    def _get_voice_file(self, voice_id: str) -> pygame.mixer.Sound | None:
        if voice_id in self._voice_files:
            return self._voice_files[voice_id]
        # Voice overrides live in their own folder and never fall back to an
        # effects file with the same name.
        path = find_audio_file(VOICE_DIR, voice_id)
        snd = None
        if path is not None:
            try:
                snd = pygame.mixer.Sound(path)
            except Exception:
                snd = None
        self._voice_files[voice_id] = snd
        return snd

    # ------------------------------------------------------------------
    # Mix buses
    # ------------------------------------------------------------------
    def _voice_busy(self) -> bool:
        if not self.enabled:
            return False
        try:
            return bool(pygame.mixer.Channel(CH_VOICE).get_busy())
        except pygame.error:
            return False

    def duck_factor(self) -> float:
        """Current attenuation applied to music and ambience."""
        f = 1.0
        if self.paused:
            f *= 0.22
        if "scene" in self._duck_sources:
            f *= 0.60
        if self._radio_hold > 0.0:
            f *= 0.58
        if self._voice_busy():
            f *= 0.50
        return f

    def _apply_volumes(self) -> None:
        if not self.enabled:
            return
        f = self.duck_factor()
        self._last_duck = f
        try:
            mute = 0.0 if self.muted else 1.0
            pygame.mixer.Channel(CH_MUSIC).set_volume(self.music_volume * f * mute)
            night_gain = (
                MINIMAL_AMBIENCE_GAIN
                if self.ambience_intensity == "minimal" and self.current_ambience in NIGHT_AMBIENCES
                else 1.0
            )
            pygame.mixer.Channel(CH_AMBIENCE).set_volume(self.ambience_volume * night_gain * f * mute)
        except pygame.error:
            pass

    @staticmethod
    def _level(value: float | None, previous: float) -> float:
        if value is None:
            return previous
        try:
            v = float(value)
        except (TypeError, ValueError):
            return previous
        return max(0.0, min(1.0, v)) if math.isfinite(v) else previous

    def set_audio_levels(self, *, music: float | None = None, ambience: float | None = None,
                         sfx: float | None = None, voice: float | None = None) -> None:
        """Set independent bus gains (0..1), without restarting active loops.

        Omitted or invalid levels retain the current value. Preferences are
        retained even without an audio device; the UI owns their persistence.
        """
        self.music_volume = self._level(music, self.music_volume)
        self.ambience_volume = self._level(ambience, self.ambience_volume)
        self.sfx_volume = self._level(sfx, self.sfx_volume)
        self.voice_volume = self._level(voice, self.voice_volume)
        self._apply_volumes()
        if not self.enabled:
            return
        try:
            mute = 0.0 if self.muted else 1.0
            pygame.mixer.Channel(CH_VOICE).set_volume(self._voice_clip_volume * self.voice_volume * mute)
            # Update active shots, warnings and previews by their original
            # event gain. Their initial ducking remains unchanged.
            for index, (volume, category, duck) in list(self._playing_levels.items()):
                ch = pygame.mixer.Channel(index)
                if ch.get_busy():
                    ch.set_volume(self._effect_level(volume, category, duck) * mute)
                else:
                    self._playing_levels.pop(index, None)
        except pygame.error:
            pass

    def set_ambience_intensity(self, mode: str) -> None:
        """Select soft/normal/minimal continuous night sound, leaving cues alone."""
        if mode not in AMBIENCE_INTENSITIES or mode == self.ambience_intensity:
            return
        name = self.current_ambience
        previous_key = self._ambience_key(name) if name else None
        self.ambience_intensity = mode
        if name and previous_key != self._ambience_key(name):
            self.ambience(name, fade_ms=450)
        else:
            # Soft and minimal share the same quiet loop. Only the gain changes.
            self._apply_volumes()

    def _ducking_for_effects(self) -> bool:
        return (
            self._radio_hold > 0.0
            or self._voice_busy()
            or "scene" in self._duck_sources
        )

    def _free_channel(self):
        """Return a free channel index and object above the reserved buses.

        ``pygame.mixer.find_channel`` is not used here because pygame-ce may
        return reserved channels from it; scanning explicitly guarantees that
        an effect can never overwrite music, ambience, voice or warnings.
        """
        try:
            for index in range(RESERVED_CHANNELS, TOTAL_CHANNELS):
                ch = pygame.mixer.Channel(index)
                if not ch.get_busy():
                    return index, ch
        except pygame.error:
            return None
        return None

    # ------------------------------------------------------------------
    # Effects
    # ------------------------------------------------------------------
    def _effect_level(self, volume: float, category: str, duck: float = 1.0) -> float:
        gain = min(1.0, self.sfx_volume * 1.25) if category == "warn" else self.sfx_volume * duck
        return max(0.0, min(1.0, volume * gain))

    def play(self, name: str, volume: float = 0.55) -> None:
        """Play one procedural/local effect through its priority bus."""
        if not self.enabled or self.muted:
            return
        name = canonical_sfx(name)
        if name in WARN_SFX:
            category = "warn"
        elif name in UI_SFX:
            category = "ui"
        elif name in VOICE_SFX:
            category = "voice"
        else:
            category = "sfx"
        if self.paused and category not in ("warn", "ui"):
            return
        snd = self._get_sfx(name)
        if snd is None:
            return
        now = time.monotonic()
        throttle = THROTTLE.get(name, 0.0)
        if throttle > 0.0 and now - self._last_played.get(name, -999.0) < throttle:
            return
        active = [ch for ch in self._active.get(name, []) if ch.get_busy()]
        self._active[name] = active
        if len(active) >= MAX_STACK.get(name, DEFAULT_MAX_STACK):
            return
        duck = 1.0
        if category == "warn":
            index = CH_WARNING
            ch = pygame.mixer.Channel(index)
            ch.stop()
            # Player warnings sit above impacts/rewards in the mix and are
            # never reduced by voice ducking.
        else:
            channel = self._free_channel()
            if channel is None:
                return
            index, ch = channel
            if category == "sfx" and self._ducking_for_effects():
                duck = 0.72
        eff = self._effect_level(volume, category, duck)
        try:
            ch.play(snd)
            ch.set_volume(eff)
        except pygame.error:
            return
        self._playing_levels[index] = (volume, category, duck)
        self._last_played[name] = now
        active.append(ch)

    # ------------------------------------------------------------------
    # Music and ambience
    # ------------------------------------------------------------------
    def music(self, name: str, fade_ms: int = 350) -> None:
        if not self.enabled:
            return
        canonical = canonical_music(name)
        if canonical is None:
            return
        try:
            ch = pygame.mixer.Channel(CH_MUSIC)
        except pygame.error:
            return
        if self.current_track == canonical and ch.get_busy():
            # Same bed: never restart it (crucial after leaving pause).
            self._apply_volumes()
            return
        track = self._get_music(canonical)
        if track is None:
            return
        self.current_track = canonical
        self.music_starts += 1
        try:
            ch.play(track, loops=-1, fade_ms=max(0, int(fade_ms)))
            self._apply_volumes()
        except pygame.error:
            self.current_track = None
            self.music_starts -= 1

    def stop_music(self, fade_ms: int = 400) -> None:
        if not self.enabled:
            return
        try:
            pygame.mixer.Channel(CH_MUSIC).fadeout(max(0, int(fade_ms)))
        except pygame.error:
            pass
        self.current_track = None

    def ambience(self, name: str, fade_ms: int = 450) -> None:
        if not self.enabled:
            return
        if name not in synth.AMBIENCE_BUILDERS:
            return
        try:
            ch = pygame.mixer.Channel(CH_AMBIENCE)
        except pygame.error:
            return
        variant = self._ambience_key(name)
        if self.current_ambience == name and self.current_ambience_variant == variant and ch.get_busy():
            self._apply_volumes()
            return
        track = self._get_ambience(name)
        if track is None:
            return
        try:
            ch.play(track, loops=-1, fade_ms=max(0, int(fade_ms)))
            self.current_ambience = name
            self.current_ambience_variant = variant
            self._apply_volumes()
        except pygame.error:
            self.current_ambience = None
            self.current_ambience_variant = None

    def stop_ambience(self, fade_ms: int = 350) -> None:
        if not self.enabled:
            return
        try:
            pygame.mixer.Channel(CH_AMBIENCE).fadeout(max(0, int(fade_ms)))
        except pygame.error:
            pass
        self.current_ambience = None
        self.current_ambience_variant = None

    # ------------------------------------------------------------------
    # Pause, mute, ducking
    # ------------------------------------------------------------------
    def set_paused(self, paused: bool) -> None:
        """Muffle the world while keeping the music bed playing in place."""
        self.paused = bool(paused)
        self._apply_volumes()

    def toggle_mute(self) -> bool:
        self.muted = not self.muted
        if self.enabled:
            try:
                if self.muted:
                    for index in range(CH_VOICE, TOTAL_CHANNELS):
                        pygame.mixer.Channel(index).stop()
                    self._voice_is_radio = False
                    self._radio_hold = 0.0
                for index in range(CH_VOICE, TOTAL_CHANNELS):
                    if self.muted:
                        pygame.mixer.Channel(index).set_volume(0.0)
            except pygame.error:
                pass
            self._apply_volumes()
        return self.muted

    def set_duck(self, source: str, active: bool) -> None:
        if active:
            self._duck_sources.add(source)
        else:
            self._duck_sources.discard(source)
        self._apply_volumes()

    def scene_change(self) -> None:
        """Stop per-scene voice/preview/pause/duck state (music continues)."""
        self.stop_voice()
        self.stop_preview()
        self._duck_sources.clear()
        self.paused = False
        self._radio_hold = 0.0
        self._apply_volumes()

    def update(self, dt: float) -> None:
        if not self.enabled:
            return
        if self._radio_hold > 0.0:
            self._radio_hold = max(0.0, self._radio_hold - float(dt))
            if self._radio_hold <= 0.0 and self._voice_is_radio:
                self._voice_is_radio = False
        # Re-apply only when the factor actually changed; volume updates are
        # cheap and idempotent, so this is safe even at 60 fps.
        factor = self.duck_factor()
        if abs(factor - self._last_duck) > 1e-4:
            self._apply_volumes()

    # ------------------------------------------------------------------
    # Voice lines and comm signals
    # ------------------------------------------------------------------
    def _play_on_voice_channel(self, snd: pygame.mixer.Sound, volume: float) -> None:
        try:
            ch = pygame.mixer.Channel(CH_VOICE)
            ch.stop()
            ch.play(snd)
            self._voice_clip_volume = max(0.0, min(1.0, volume))
            ch.set_volume(self._voice_clip_volume * self.voice_volume)
        except pygame.error:
            pass
        self._apply_volumes()

    def play_comm(self, name: str, volume: float = 0.5) -> None:
        """Short procedural comm blip on the voice channel (fallback)."""
        if not self.enabled or self.muted:
            return
        name = canonical_sfx(name)
        snd = self._get_sfx(name)
        if snd is None:
            return
        self._play_on_voice_channel(snd, volume)

    def _play_voice_file(self, voice_id: str, volume: float = 0.9) -> bool:
        if not self.enabled or self.muted:
            return False
        snd = self._get_voice_file(voice_id)
        if snd is None:
            return False
        self._play_on_voice_channel(snd, volume)
        return True

    def voice_active(self) -> bool:
        """True while a voice/comm clip or a ducked radio line is active."""
        return self._radio_hold > 0.0 or self._voice_busy()

    def _stop_voice_channel(self) -> None:
        if self.enabled:
            try:
                pygame.mixer.Channel(CH_VOICE).stop()
            except pygame.error:
                pass

    def cue_dialogue_line(self, text: str, portrait: str) -> bool:
        """Trigger audio for one newly shown dialogue line.

        Returns ``True`` when a local voice recording started.  Without a
        recording a key phrase plays a short comm signal; non-key Soyka lines
        stay silent and rely on the text and the typewriter tick.
        """
        if not self.enabled or self.muted:
            return False
        # A new line always replaces the previous line's comm/voice clip.
        self._stop_voice_channel()
        vl = voice_for_text(text)
        if vl is not None:
            if self._play_voice_file(vl.id, 0.9):
                self._voice_is_radio = False
                return True
            self.play_comm(vl.comm_fallback, 0.55)
            return False
        if portrait == "pilot":
            # Only Soyka's selected key phrases are voiced.
            return False
        fallback = {
            "sova": "comm_sova",
            "shepherd": "comm_shep",
            "harvester": "comm_harvester",
            "static": "comm_static",
        }.get(portrait)
        if fallback is not None:
            self.play_comm(fallback, 0.40 if portrait == "sova" else 0.55)
        return False

    def cue_archive_line(self, text: str) -> bool:
        """Archive log line: local recording if present, else archive blip."""
        if not self.enabled or self.muted:
            return False
        self._stop_voice_channel()
        vl = voice_for_text(text)
        if vl is not None and self._play_voice_file(vl.id, 0.88):
            self._voice_is_radio = False
            return True
        self.play_comm("comm_archive", 0.5)
        return False

    def radio_cue(self, text: str, who: str = "sova", hold: float = 2.2) -> None:
        """Start a live radio line: voice file or comm blip, duck background."""
        if not self.enabled or self.muted:
            return
        vl = voice_for_text(text)
        played_file = False
        if vl is not None:
            played_file = self._play_voice_file(vl.id, 0.88)
        if played_file:
            self._voice_is_radio = True
        else:
            fallback = RADIO_COMM.get(who, "comm_sova")
            vol = 0.42 if who == "sova" else 0.6
            self.play_comm(fallback, vol)
            self._voice_is_radio = False
        self._radio_hold = max(self._radio_hold, max(0.4, float(hold)))
        self._apply_volumes()

    def clear_radio(self) -> None:
        self._radio_hold = 0.0
        if self._voice_is_radio and self.enabled:
            try:
                pygame.mixer.Channel(CH_VOICE).stop()
            except pygame.error:
                pass
        self._voice_is_radio = False
        self._apply_volumes()

    def stop_voice(self) -> None:
        if self.enabled:
            try:
                pygame.mixer.Channel(CH_VOICE).stop()
            except pygame.error:
                pass
        self._voice_is_radio = False
        self._radio_hold = 0.0
        self._apply_volumes()

    # ------------------------------------------------------------------
    # Workshop preview (quiet, dedicated channel, stopped on close)
    # ------------------------------------------------------------------
    def preview_play(self, name: str, volume: float = 0.2) -> None:
        if not self.enabled or self.muted or self.paused:
            return
        name = canonical_sfx(name)
        now = time.monotonic()
        if now - self._last_played.get("preview", -999.0) < 0.07:
            return
        snd = self._get_sfx(name)
        if snd is None:
            return
        try:
            ch = pygame.mixer.Channel(CH_PREVIEW)
            ch.stop()
            ch.play(snd)
            ch.set_volume(self._effect_level(volume, "ui"))
            self._playing_levels[CH_PREVIEW] = (volume, "ui", 1.0)
        except pygame.error:
            return
        self._last_played["preview"] = now

    def stop_preview(self) -> None:
        if not self.enabled:
            return
        try:
            pygame.mixer.Channel(CH_PREVIEW).stop()
        except pygame.error:
            pass

    # ------------------------------------------------------------------
    # Introspection (tests, docs, diagnostics)
    # ------------------------------------------------------------------
    def all_sfx_names(self) -> tuple[str, ...]:
        return tuple(sorted(synth.SFX_BUILDERS))

    def all_music_names(self) -> tuple[str, ...]:
        return tuple(sorted(synth.MUSIC_CONFIGS))

    def all_ambience_names(self) -> tuple[str, ...]:
        return tuple(sorted(synth.AMBIENCE_BUILDERS))

    def local_overrides(self) -> dict[str, dict[str, str]]:
        return available_local_files()

    def voice_line_ids(self) -> tuple[str, ...]:
        return tuple(line.id for line in VOICE_LINES)
