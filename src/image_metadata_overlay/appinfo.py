"""Version, build date and user-guide (README) location for the About/Help UI.

The build date is written by ``launcher.spec`` into ``build_info.json``, which
the PyInstaller build places next to this package. Running from source there
is no build, so the date is reported as ``None``.

The README and its pictures (``docs/images``) live at the repository root. The
exe build copies both into the bundle root (``_MEIPASS``).
"""

import json
import sys
from functools import lru_cache
from pathlib import Path
from typing import Optional

from image_metadata_overlay import __version__

AUTHOR = "Eirik Rosbach"
BUILD_INFO_NAME = "build_info.json"


def _frozen_root() -> Optional[Path]:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return None


@lru_cache(maxsize=1)
def build_date() -> Optional[str]:
    """Date the exe was built (``YYYY-MM-DD``), or None when run from source."""
    candidates = [Path(__file__).resolve().parent / BUILD_INFO_NAME]
    root = _frozen_root()
    if root is not None:
        candidates.insert(0, root / "image_metadata_overlay" / BUILD_INFO_NAME)
    for p in candidates:
        try:
            return json.loads(p.read_text(encoding="utf-8")).get("build_date")
        except (OSError, ValueError):
            continue
    return None


def app_info() -> dict:
    return {"version": __version__, "build_date": build_date(), "author": AUTHOR}


def docs_root() -> Optional[Path]:
    """Folder holding README.md (and docs/images), or None if not shipped."""
    root = _frozen_root()
    if root is None:
        # src/image_metadata_overlay/appinfo.py -> repository root
        root = Path(__file__).resolve().parents[2]
    return root if (root / "README.md").is_file() else None
