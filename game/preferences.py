"""Persistent user settings, stored separately from campaign progress.

Resolve a preferences path with :func:`path_for_save` using the actual
campaign save path (or the current default). The application should load and
apply preferences after constructing Audio and initializing its local
graphics defaults, before entering the title scene. Capture/save on explicit
settings changes; no per-frame persistence or mutation of campaign progress.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import tempfile


PREFERENCES_VERSION = 1
GRAPHICS_KEYS = ("bloom", "chroma", "grain")
BOOLEAN_KEYS = (*GRAPHICS_KEYS, "scanlines", "reduced_fx", "muted")
AUDIO_KEYS = ("music", "ambience", "sfx", "voice")
AMBIENCE_INTENSITIES = ("soft", "normal", "minimal")
DEFAULTS = {
    "version": PREFERENCES_VERSION,
    "bloom": True,
    "chroma": True,
    "grain": True,
    "scanlines": False,
    "reduced_fx": False,
    "music": 0.62,
    "ambience": 0.50,
    "sfx": 0.85,
    "voice": 0.95,
    "ambience_intensity": "soft",
    "muted": False,
}


def path_for_save(save_path: str | os.PathLike | None = None) -> Path:
    """Derive a sibling preferences file from the actual campaign path.

    A custom save path (including a test's temporary path) gets its own
    preferences file; the campaign file itself is never used for settings.
    """
    if save_path is None:
        # Resolve at call time so tests and portable builds can override it.
        from . import save as campaign_save
        save_path = campaign_save.DEFAULT_PATH
    path = Path(save_path).expanduser()
    return path.with_name(path.stem + ".preferences.json")


def sanitize(raw: object) -> dict:
    """Return a fresh validated snapshot, ignoring unknown or invalid fields."""
    result = DEFAULTS.copy()
    if not isinstance(raw, dict):
        return result
    for key in BOOLEAN_KEYS:
        value = raw.get(key)
        if type(value) is bool:
            result[key] = value
    for key in AUDIO_KEYS:
        value = raw.get(key)
        if type(value) not in (int, float):
            continue
        try:
            number = float(value)
        except (OverflowError, ValueError):
            continue
        if math.isfinite(number):
            result[key] = min(1.0, max(0.0, number))
    mode = raw.get("ambience_intensity")
    if mode in AMBIENCE_INTENSITIES:
        result["ambience_intensity"] = mode
    return result


def load(path: str | os.PathLike) -> dict:
    """Read settings; a missing, unreadable or corrupt file means defaults."""
    try:
        with open(path, encoding="utf-8") as fh:
            return sanitize(json.load(fh))
    except (OSError, ValueError, TypeError):
        return DEFAULTS.copy()


def save(data: object, path: str | os.PathLike) -> bool:
    """Write a validated snapshot atomically, retaining the old file on failure."""
    target = Path(path)
    tmp = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".preferences-", suffix=".tmp", dir=target.parent)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(sanitize(data), fh, ensure_ascii=False, indent=2, allow_nan=False)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, target)
        return True
    except (OSError, ValueError, TypeError):
        return False
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def apply(app, data: object) -> dict:
    """Apply preferences to runtime graphics/audio without writing to disk.

    Safe when optional runtime fields are not yet initialized; call once
    Audio and graphics have been constructed for the live audio settings
    to take effect. Returns the normalized snapshot.
    """
    prefs = sanitize(data)
    if not isinstance(getattr(app, "quality", None), dict):
        app.quality = {}
    app.quality.update({key: prefs[key] for key in GRAPHICS_KEYS})
    app.scanlines_on = prefs["scanlines"]
    app.reduced_fx = prefs["reduced_fx"]
    audio = getattr(app, "audio", None)
    if audio is not None:
        levels = getattr(audio, "set_audio_levels", None)
        if callable(levels):
            levels(**{key: prefs[key] for key in AUDIO_KEYS})
        intensity = getattr(audio, "set_ambience_intensity", None)
        if callable(intensity):
            intensity(prefs["ambience_intensity"])
        # Use the normal engine method to retain mixer mute semantics.
        toggle_mute = getattr(audio, "toggle_mute", None)
        if callable(toggle_mute) and bool(getattr(audio, "muted", False)) != prefs["muted"]:
            toggle_mute()
    return prefs


def capture(app) -> dict:
    """Capture a validated settings snapshot from the current application."""
    quality = getattr(app, "quality", None)
    if not isinstance(quality, dict):
        quality = {}
    audio = getattr(app, "audio", None)
    data = {key: quality.get(key, DEFAULTS[key]) for key in GRAPHICS_KEYS}
    data.update(
        scanlines=getattr(app, "scanlines_on", DEFAULTS["scanlines"]),
        reduced_fx=getattr(app, "reduced_fx", DEFAULTS["reduced_fx"]),
        ambience_intensity=getattr(audio, "ambience_intensity", DEFAULTS["ambience_intensity"]),
        muted=getattr(audio, "muted", DEFAULTS["muted"]),
    )
    for key in AUDIO_KEYS:
        data[key] = getattr(audio, key + "_volume", DEFAULTS[key])
    return sanitize(data)
