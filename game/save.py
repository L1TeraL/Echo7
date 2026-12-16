"""Tiny JSON progress store (unlocked watch, best score, endings seen)."""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile

from . import progression
from . import settings as S

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _data_dir() -> str:
    """Where progress lives.

    During development that is the project folder, so ``save.json`` stays next
    to the code.  A packaged build is read-only (an .app bundle cannot be
    written to, and a one-file build unpacks into a temp folder that vanishes),
    so there the save goes to the per-user data directory instead.  Set
    ``ECHO7_DATA_DIR`` to force a location (handy for portable builds).
    """
    override = os.environ.get("ECHO7_DATA_DIR")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    if getattr(sys, "frozen", False):
        if sys.platform.startswith("win"):
            base = os.environ.get("APPDATA") or os.path.expanduser("~")
            return os.path.join(base, "ECHO-7")
        if sys.platform == "darwin":
            return os.path.join(
                os.path.expanduser("~/Library/Application Support"), "ECHO-7"
            )
        base = os.environ.get("XDG_DATA_HOME") or os.path.join(
            os.path.expanduser("~"), ".local", "share"
        )
        return os.path.join(base, "echo-7")
    return _ROOT


DEFAULT_PATH = os.path.join(_data_dir(), S.SAVE_FILE)

SAVE_VERSION = 4

DEFAULTS = {
    "version": SAVE_VERSION,
    "unlocked": 1,
    "best_score": 0,
    "best_shards": 0,
    "best_combo": 0,
    "runs": 0,
    "endings": [],
    # Station days are mandatory story beats between watches.  The list keeps
    # completed days, the dict keeps the (cosmetic) choice made on each one.
    "days_done": [],
    "day_choices": {},
    # Workshop profile.  v4 adds sparks, purchased weapons and module levels.
    "sparks": 0,
    "owned_weapons": ["impulse"],
    "active_weapon": "impulse",
    "ship_upgrades": {
        "armor": 0,
        "engine": 0,
        "shield": 0,
        "weapon": 0,
    },
    "station_upgrades": {
        "oxygen": 0,
        "manipulator": 0,
        "circuit": 0,
    },
}


def load(path: str | None = None) -> dict:
    path = path or DEFAULT_PATH
    data = copy.deepcopy(DEFAULTS)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        if isinstance(raw, dict):
            for key, default in DEFAULTS.items():
                value = raw.get(key, default)
                # sparks is sanitised by progression: keep the raw value so
                # strings like "12" and booleans cannot slip through int().
                if key != "sparks" and isinstance(default, int) and not isinstance(value, bool):
                    try:
                        value = int(value)
                    except (TypeError, ValueError):
                        value = default
                data[key] = value
    except (OSError, ValueError):
        pass
    # Old six-watch saves have no version field.  Their unlock counter is
    # clamped into the new range and the menu keeps working; the extra
    # tutorial watches are available through "НОВАЯ ИГРА".
    data["unlocked"] = max(1, min(S.WATCH_COUNT, int(data["unlocked"])))
    data["version"] = SAVE_VERSION
    if not isinstance(data["endings"], list):
        data["endings"] = []
    data["endings"] = [str(e) for e in data["endings"] if isinstance(e, str)]

    # Version 3 adds the station days.  Old saves simply start with no days
    # completed; the flow marks the ones that are already behind the player.
    days = data.get("days_done", [])
    if not isinstance(days, list):
        days = []
    clean_days: list[int] = []
    for value in days:
        try:
            day = int(value)
        except (TypeError, ValueError):
            continue
        if 1 <= day <= 3:
            clean_days.append(day)
    data["days_done"] = sorted(set(clean_days))

    choices = data.get("day_choices", {})
    if not isinstance(choices, dict):
        choices = {}
    data["day_choices"] = {
        str(day): str(choice)
        for day, choice in choices.items()
        if str(day) in ("1", "2", "3") and isinstance(choice, str)
    }

    # Version 4 adds the workshop profile.  Missing/invalid fields fall back to
    # the default workshop without touching campaign progress.
    progression.sanitize_profile(data)
    return data


def save(data: dict, path: str | None = None) -> None:
    path = path or DEFAULT_PATH
    directory = os.path.dirname(path) or "."
    try:
        os.makedirs(directory, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".save-", dir=directory)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except OSError:
        pass
