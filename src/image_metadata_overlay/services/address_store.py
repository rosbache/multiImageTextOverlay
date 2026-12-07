"""Persistent address cache shared across app sessions.

Reverse-geocoded addresses are saved to a JSON file in the user's local app
data folder, so a restarted app (web or CLI) does not look up the same
coordinates again:

- Windows: ``%LOCALAPPDATA%\\ImageMetadataOverlay\\address_cache.json``
- elsewhere: ``~/.cache/ImageMetadataOverlay/address_cache.json``

The environment variable ``IMO_ADDRESS_CACHE`` overrides the file path.

Keys are coordinates rounded to 6 decimals (about 0.1 m), the same rounding
the in-memory caches use. Only successful lookups are stored, so a failed or
empty lookup is retried in a later session.
"""

import json
import logging
import math
import os
import sys
import tempfile
import threading
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

APP_DIR_NAME = "ImageMetadataOverlay"
FILE_NAME = "address_cache.json"
_FORMAT_VERSION = 1

_lock = threading.Lock()
_entries: Optional[dict[tuple[float, float], str]] = None


def cache_path() -> Path:
    """Location of the address cache file."""
    override = os.environ.get("IMO_ADDRESS_CACHE")
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / APP_DIR_NAME / FILE_NAME
    return Path.home() / ".cache" / APP_DIR_NAME / FILE_NAME


def make_key(lat: float, lon: float) -> tuple[float, float]:
    return (round(lat, 6), round(lon, 6))


def _load_locked() -> dict[tuple[float, float], str]:
    global _entries
    if _entries is not None:
        return _entries
    _entries = {}
    path = cache_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        for k, v in (data.get("entries") or {}).items():
            lat_s, lon_s = k.split(",")
            if isinstance(v, str) and v:
                _entries[make_key(float(lat_s), float(lon_s))] = v
        logger.info(f"Loaded {len(_entries)} cached addresses from {path}")
    except FileNotFoundError:
        pass
    except Exception as e:
        # A damaged file must never stop the app: start empty, overwrite on next save
        logger.warning(f"Ignoring unreadable address cache {path}: {e}")
    return _entries


def _save_locked() -> None:
    path = cache_path()
    payload = {
        "version": _FORMAT_VERSION,
        "entries": {f"{lat:.6f},{lon:.6f}": addr for (lat, lon), addr in _entries.items()},
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Write to a temp file and swap it in, so a crash never leaves half a file
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".address_cache_", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=0)
        os.replace(tmp, path)
    except Exception as e:
        logger.warning(f"Could not save address cache {path}: {e}")
        try:
            os.unlink(tmp)
        except Exception:
            pass


def all_entries() -> dict[tuple[float, float], str]:
    """A copy of every cached address (loads the file on first use)."""
    with _lock:
        return dict(_load_locked())


def get(lat: float, lon: float) -> Optional[str]:
    """The cached address for these coordinates, or None."""
    with _lock:
        return _load_locked().get(make_key(lat, lon))


def find_near(lat: float, lon: float, radius_m: float = 0.0) -> Optional[str]:
    """The cached address nearest to (lat, lon) within *radius_m* metres, or None.

    A radius of 0 only matches the exact (rounded) coordinates.
    """
    key = make_key(lat, lon)
    with _lock:
        entries = _load_locked()
        exact = entries.get(key)
        if exact or radius_m <= 0:
            return exact
        # Cheap pre-filter on latitude, then an equirectangular distance
        # (accurate to well under 1 % at these distances).
        dlat_max = radius_m / 111_320.0
        cos_lat = math.cos(math.radians(lat))
        best, best_d2 = None, radius_m * radius_m
        for (elat, elon), addr in entries.items():
            if abs(elat - lat) > dlat_max:
                continue
            dy = (elat - lat) * 111_320.0
            dx = (elon - lon) * 111_320.0 * cos_lat
            d2 = dx * dx + dy * dy
            if d2 <= best_d2:
                best, best_d2 = addr, d2
        return best


def put(lat: float, lon: float, address: Optional[str]) -> None:
    """Remember a successful lookup and save the file. Empty results are not stored."""
    if not address:
        return
    key = make_key(lat, lon)
    with _lock:
        entries = _load_locked()
        if entries.get(key) == address:
            return
        entries[key] = address
        _save_locked()


def _reset_for_tests() -> None:
    global _entries
    with _lock:
        _entries = None
