"""Persistent profile and mid-run save management using atomic temp-file writes."""

import json
import math
import os
import tempfile

from . import data
from .paths import save_dir
from .serialization import clean_nonfinite, safe_int

SETTINGS_DEFAULT = {
    "confirmations": True, "floaters": True, "auto_harvest": False,
    "scale": 6, "borderless": True, "fullscreen": False,
}
PROFILE_DEFAULT = {
    "v": 1, "heirlooms": 0, "perks": {}, "best_round": 0, "runs": 0, "wins": 0,
    "settings": SETTINGS_DEFAULT.copy(), "harvested": {}, "tutorial_done": [],
    "discovered_crossbreeds": [], "completed_runs": [], "story_seen": [],
    "daily": {},
}


def _atomic_write(path, payload):
    """Write JSON to a sibling .tmp file and replace atomically to prevent partial saves.

    The data is flushed and fsynced before the rename, not just buffered: the
    rename is only atomic if the bytes it publishes are already on disk, and
    an OS crash (or power cut) right after the swap would otherwise leave a
    zero-length or truncated save that reads as corrupt. On directory-level
    durability, see the note in `paths.save_dir`.
    """
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=path.name + ".", suffix=".tmp", delete=False) as fh:
            tmp = fh.name
            json.dump(payload, fh, allow_nan=False)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)


class SaveManager:
    """Reads and writes persistent profile progress and active-run snapshots."""

    def __init__(self):
        self.folder = save_dir()
        self.profile_path = self.folder / "profile.json"
        self.run_path = self.folder / "run.json"

    def _read_json(self, path):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return clean_nonfinite(data) if isinstance(data, dict) else None
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None

    def backup_corrupt(self, path):
        """Preserve every corrupt file, never overwrite an earlier backup."""
        backup = path.with_name(path.name + ".bak")
        index = 1
        while backup.exists():
            backup = path.with_name(path.name + ".bak." + str(index))
            index += 1
        path.replace(backup)
        return backup

    def load_profile(self):
        """Load profile.json, filling missing keys and clamping settings to valid bounds.

        A corrupt profile.json is moved to profile.json.bak instead of being
        silently replaced with defaults: the defaults only live in memory
        until the next save, so the player's heirlooms and crossbreed index
        are not wiped out from under them.
        """
        profile = None
        if self.profile_path.exists():
            profile = self._read_json(self.profile_path)
            if profile is None:
                self.backup_corrupt(self.profile_path)
        if profile is None:
            profile = {k: v.copy() if isinstance(v, (dict, list)) else v for k, v in PROFILE_DEFAULT.items()}
        for key, value in PROFILE_DEFAULT.items():
            profile.setdefault(key, value.copy() if isinstance(value, (dict, list)) else value)

        for key in ("v", "heirlooms", "best_round", "runs", "wins"):
            profile[key] = max(0, safe_int(profile.get(key), PROFILE_DEFAULT[key]))

        raw_perks = profile.get("perks")
        clean_perks = {}
        if isinstance(raw_perks, dict):
            for key, value in raw_perks.items():
                if key in data.PERKS:
                    level = safe_int(value, None)
                    if level is not None:
                        clean_perks[key] = max(0, min(data.PERKS[key]["max"], level))
        profile["perks"] = clean_perks

        raw_settings = profile.get("settings")
        merged_settings = dict(SETTINGS_DEFAULT)
        if isinstance(raw_settings, dict):
            for key in ("confirmations", "floaters", "auto_harvest", "borderless", "fullscreen"):
                value = raw_settings.get(key, SETTINGS_DEFAULT[key])
                if isinstance(value, bool):
                    merged_settings[key] = value
                elif isinstance(value, int) and value in (0, 1):
                    merged_settings[key] = bool(value)
            merged_settings["scale"] = max(2, min(8, safe_int(raw_settings.get("scale", 6), 6)))
        profile["settings"] = merged_settings

        raw_harvested = profile.get("harvested")
        profile["harvested"] = (
            {str(k): max(0, int(v)) for k, v in raw_harvested.items()
             if isinstance(v, (int, float)) and not isinstance(v, bool)
             and (not isinstance(v, float) or math.isfinite(v))}
            if isinstance(raw_harvested, dict) else {}
        )
        raw_crossbreeds = profile.get("discovered_crossbreeds")
        profile["discovered_crossbreeds"] = (
            sorted({str(x) for x in raw_crossbreeds if isinstance(x, str)})
            if isinstance(raw_crossbreeds, list) else []
        )
        completed = profile.get("completed_runs")
        profile["completed_runs"] = list(dict.fromkeys(
            x for x in completed if isinstance(x, str) and x
        )) if isinstance(completed, list) else []
        raw_tutorial = profile.get("tutorial_done")
        profile["tutorial_done"] = list(dict.fromkeys(
            str(x) for x in raw_tutorial if isinstance(x, str)
        )) if isinstance(raw_tutorial, list) else []
        raw_story = profile.get("story_seen")
        profile["story_seen"] = list(dict.fromkeys(
            str(x) for x in raw_story if isinstance(x, str)
        )) if isinstance(raw_story, list) else []

        # Daily Garden records live locally in profile.json (and an active run
        # sits in plain-text run.json while parked between rounds), so validate
        # every field defensively as a personal local ledger rather than an
        # online anti-cheat leaderboard.
        raw_daily = profile.get("daily")
        clean_daily = {}
        if isinstance(raw_daily, dict):
            from datetime import date
            for date_key, entry in raw_daily.items():
                if not (isinstance(date_key, str) and len(date_key) == 10 and date_key.isascii()
                        and date_key[4] == "-" and date_key[7] == "-"
                        and (date_key[:4] + date_key[5:7] + date_key[8:10]).isdigit()):
                    continue
                try:
                    date(int(date_key[:4]), int(date_key[5:7]), int(date_key[8:10]))
                except ValueError:
                    continue
                if not isinstance(entry, dict):
                    continue
                clean_daily[date_key] = {
                    "best_round": max(0, safe_int(entry.get("best_round", 0), 0)),
                    "best_earned": max(0, safe_int(entry.get("best_earned", 0), 0)),
                    "won": bool(entry.get("won", False)),
                    "attempts": max(0, safe_int(entry.get("attempts", 0), 0)),
                    "seed": max(0, safe_int(entry.get("seed", 0), 0)),
                }
        profile["daily"] = clean_daily
        return profile

    def save_profile(self, profile):
        _atomic_write(self.profile_path, profile)

    def load_run(self):
        """Load the active run snapshot; a corrupt run.json is moved to run.json.bak."""
        if not self.run_path.exists():
            return None
        data = self._read_json(self.run_path)
        if data is None:
            self.backup_corrupt(self.run_path)
        return data

    def save_run(self, run):
        _atomic_write(self.run_path, run)

    def clear_run(self):
        try:
            self.run_path.unlink()
        except FileNotFoundError:
            pass
