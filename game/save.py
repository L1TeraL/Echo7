"""Tiny JSON progress store (unlocked watch, best score, endings seen)."""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile

from . import campaign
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

SAVE_VERSION = 6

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
    # Chapter 2: current chapter, completion flags, alien mods and story flags.
    "chapter": 1,
    "chapters_completed": [],
    "alien_mods": {"weapon": None, "hull": None},
    "alien_mods_owned": [],
    "story_flags": {},
    # Campaign-only checkpoint; best scores are historical, not the current run.
    "run_checkpoint": None,
}


def sanitize_checkpoint(raw: object) -> dict | None:
    """Validate an active-run checkpoint without guessing old run totals."""
    if not isinstance(raw, dict):
        return None
    stage = raw.get("stage")
    if stage not in ("watch", "final_pending", "ending_pending", "silence_pending", "complete"):
        return None
    watch = raw.get("watch")
    if type(watch) is not int or not 1 <= watch <= campaign.total_watches():
        return None
    if stage == "final_pending" and not campaign.is_chapter_final_watch(watch):
        return None
    if stage in ("ending_pending", "silence_pending") and watch != campaign.CHAPTER_1.final_watch:
        return None
    if stage == "complete" and not campaign.is_campaign_final_watch(watch):
        return None
    def clean_run_stats(stats):
        if not isinstance(stats, dict):
            return None
        clean_stats = {}
        for key in ("score", "shards", "kills", "best_combo"):
            value = stats.get(key)
            if type(value) is not int or value < 0:
                return None
            clean_stats[key] = value
        clean_stats["best_combo"] = max(1, clean_stats["best_combo"])
        clean_stats["watch"] = watch
        return clean_stats

    clean_stats = clean_run_stats(raw.get("stats"))
    if clean_stats is None:
        return None
    clean = {"stage": stage, "watch": watch, "stats": clean_stats,
             "boss_cleared": raw.get("boss_cleared") is True}
    if stage == "ending_pending":
        kind = raw.get("ending_kind")
        if kind not in ("true", "duty"):
            return None
        clean["ending_kind"] = kind
    if stage == "silence_pending":
        retry = clean_run_stats(raw.get("retry_stats"))
        if retry is None:
            return None
        clean["retry_stats"] = retry
    return clean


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
    # clamped into the whole campaign range and the menu keeps working.
    total_watches = campaign.total_watches()
    try:
        unlocked_raw = int(data["unlocked"])
    except (TypeError, ValueError):
        unlocked_raw = 1
    data["unlocked"] = max(1, min(total_watches, unlocked_raw))
    data["version"] = SAVE_VERSION
    if not isinstance(data["endings"], list):
        data["endings"] = []
    data["endings"] = [str(e) for e in data["endings"] if isinstance(e, str)]

    # Version 3 adds the station days.  Version 5 widens the ids to 1..6,
    # keeping chapter 1 days 1..3 untouched.
    valid_days = {1, 2, 3, 4, 5, 6}
    days = data.get("days_done", [])
    if not isinstance(days, list):
        days = []
    clean_days: list[int] = []
    for value in days:
        try:
            day = int(value)
        except (TypeError, ValueError):
            continue
        if day in valid_days:
            clean_days.append(day)
    data["days_done"] = sorted(set(clean_days))

    choices = data.get("day_choices", {})
    if not isinstance(choices, dict):
        choices = {}
    data["day_choices"] = {
        str(day): str(choice)
        for day, choice in choices.items()
        if str(day) in {str(d) for d in valid_days} and isinstance(choice, str)
    }

    # Chapters completed / current chapter sanitisation.
    raw_completed = data.get("chapters_completed")
    completed: list[int] = []
    if isinstance(raw_completed, (list, tuple)):
        for value in raw_completed:
            if isinstance(value, bool):
                continue
            try:
                cid = int(value)
            except (TypeError, ValueError):
                continue
            if cid in (1, 2) and cid not in completed:
                completed.append(cid)
    # Historical endings are not completion of a fresh active campaign.
    checkpoint = sanitize_checkpoint(data.get("run_checkpoint"))
    # A checkpoint cannot advance a profile past its unlocked watch.
    if checkpoint is not None and checkpoint["watch"] > data["unlocked"]:
        checkpoint = None
    # Older saves cannot distinguish that metadata; preserve their migration.
    if checkpoint is None and any(e in ("true", "duty") for e in data["endings"]) and 1 not in completed:
        completed.append(1)
    data["chapters_completed"] = sorted(completed)

    raw_chapter = data.get("chapter", 1)
    if isinstance(raw_chapter, bool):
        raw_chapter = 1
    try:
        chapter = int(raw_chapter)
    except (TypeError, ValueError):
        chapter = 1
    if chapter not in (1, 2):
        chapter = 1
    # Migration: an old save that has already completed chapter 1 can go on
    # to chapter 2 directly, without replaying the final watch.
    if (data["unlocked"] >= 12 and 1 in data["chapters_completed"]):
        chapter = max(chapter, 2)
        data["unlocked"] = max(data["unlocked"], 13)
    if chapter == 2 and data["unlocked"] < 13:
        # A save that explicitly lives in chapter 2 must be able to enter it.
        data["unlocked"] = 13
    data["chapter"] = chapter

    # Story flags: bounded primitive values under safe alphanumeric keys.
    raw_flags = data.get("story_flags")
    flags: dict[str, object] = {}
    if isinstance(raw_flags, dict):
        for key, value in raw_flags.items():
            if not isinstance(key, str) or not key or len(key) > 48:
                continue
            if not all(ch.isalnum() or ch == "_" for ch in key):
                continue
            if isinstance(value, bool):
                flags[key] = value
            elif isinstance(value, int) and not isinstance(value, bool):
                flags[key] = max(-1000000, min(1000000, value))
            elif isinstance(value, float) and value == value and abs(value) != float("inf"):
                flags[key] = value
            elif isinstance(value, str):
                flags[key] = value[:120]
    data["story_flags"] = flags

    # Version 4 adds the workshop profile; v5 adds alien modifications.
    # Missing/invalid fields fall back to defaults without touching progress.
    progression.sanitize_profile(data)
    data["run_checkpoint"] = checkpoint
    return data


def save(data: dict, path: str | None = None) -> bool:
    """Atomically persist progress; report failure to the application."""
    path = path or DEFAULT_PATH
    directory = os.path.dirname(path) or "."
    tmp = None
    try:
        os.makedirs(directory, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".save-", dir=directory)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        return True
    except (OSError, ValueError, TypeError):
        return False
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass
