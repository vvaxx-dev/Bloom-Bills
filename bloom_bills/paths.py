"""Platform-appropriate save directory resolution."""

import os
import sys
from pathlib import Path

APP_FOLDER = "BloomAndBills"


def save_dir():
    """Return (and ensure) the user data directory, honoring BLOOM_SAVE_DIR.

    Note on durability: save.py fsyncs each save file before its atomic
    rename. Fully durable writes would also fsync the containing directory
    after the rename, which is portable nowhere good (Windows offers no
    directory fd at all), so the file-level fsync is the line drawn here.
    """
    override = os.environ.get("BLOOM_SAVE_DIR")
    if override:
        folder = Path(override)
    elif sys.platform == "darwin":
        folder = Path.home() / "Library" / "Application Support" / APP_FOLDER
    elif sys.platform.startswith("win"):
        folder = Path(os.environ.get("APPDATA", str(Path.home()))) / APP_FOLDER
    else:
        folder = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))) / APP_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    return folder
