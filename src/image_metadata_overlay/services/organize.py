"""Group images into subfolders by polygon area or chainage interval.

Planning (which folder each image belongs in) is separate from executing the
plan (moving or copying the files), so the web UI can show the groups before
anything on disk changes.

Folder names:

* polygon mode: the polygon field value of the area the image lies in;
* chainage mode: the chainage interval, e.g. ``kp 0+100 - 0+200``. Intervals
  are half-open: an image at exactly 0+100 goes into ``0+100 - 0+200``.

Images without coordinates, outside every polygon, or before/after the line go
into :data:`UNSORTED_FOLDER`.
"""

from __future__ import annotations

import logging
import math
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

UNSORTED_FOLDER = "_Unsorted"

_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL",
                   *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


@dataclass
class Plan:
    """Target folder per image, and the folders in display order."""

    assignments: dict[str, str] = field(default_factory=dict)   # filename -> folder
    folder_order: list[str] = field(default_factory=list)

    def folders(self) -> list[dict]:
        counts: dict[str, int] = {}
        for folder in self.assignments.values():
            counts[folder] = counts.get(folder, 0) + 1
        return [{"name": f, "count": counts[f]} for f in self.folder_order if f in counts]


def safe_folder_name(name: Optional[str]) -> str:
    """Make *name* usable as a Windows folder name (or "" if nothing is left)."""
    s = _INVALID_CHARS.sub("_", str(name or "")).strip().rstrip(". ")
    if s.split(".")[0].upper() in _RESERVED_NAMES:
        s = "_" + s
    return s[:120]


def format_station(chainage_m: float) -> str:
    """``km+MMM`` in whole metres, e.g. 1234 -> ``1+234``, -50 -> ``-0+050``."""
    sign = "-" if chainage_m < 0 else ""
    m_total = int(round(abs(chainage_m)))
    return f"{sign}{m_total // 1000}+{m_total % 1000:03d}"


def chainage_bin_start(chainage_m: float, interval_m: float) -> float:
    """Start of the half-open interval [start, start + interval) holding *chainage_m*."""
    # A tiny tolerance keeps 199.99999999 (float noise for 200) out of the lower bin
    return math.floor(chainage_m / interval_m + 1e-9) * interval_m


def chainage_folder_name(bin_start: float, interval_m: float, prefix: str = "kp") -> str:
    label = f"{format_station(bin_start)} - {format_station(bin_start + interval_m)}"
    prefix = (prefix or "").strip()
    return safe_folder_name(f"{prefix} {label}" if prefix else label)


def plan_by_polygon(locations: dict[str, tuple], polygon_layer: dict) -> Plan:
    """Assign each image to the folder named after the polygon it lies in."""
    from image_metadata_overlay.geo.polygons import lookup_polygon_value

    plan = Plan()
    for name, (lat, lon) in locations.items():
        value = lookup_polygon_value(polygon_layer, lat, lon)
        folder = safe_folder_name(value) if value else ""
        plan.assignments[name] = folder or UNSORTED_FOLDER
    plan.folder_order = sorted({f for f in plan.assignments.values() if f != UNSORTED_FOLDER},
                               key=_natural_key) + [UNSORTED_FOLDER]
    return plan


def plan_by_chainage(locations: dict[str, tuple], line, interval_m: float,
                     start_m: float = 0.0, prefix: str = "kp") -> Plan:
    """Assign each image to the folder of its chainage interval along *line*.

    *start_m* is added to the chainage first (the same "Chainage start offset"
    as on the overlay), so intervals line up with the chainage people see.
    """
    from image_metadata_overlay.geo.chainage import calculate_chainage

    if not interval_m or interval_m <= 0:
        raise ValueError("The chainage interval must be greater than 0.")
    plan = Plan()
    bins: dict[str, float] = {}
    for name, (lat, lon) in locations.items():
        folder = UNSORTED_FOLDER
        if lat is not None and lon is not None:
            r = calculate_chainage(line, lat, lon, precision=0)
            if r.valid:
                b = chainage_bin_start(r.chainage_m + start_m, interval_m)
                folder = chainage_folder_name(b, interval_m, prefix)
                bins[folder] = b
        plan.assignments[name] = folder
    plan.folder_order = sorted(bins, key=bins.get) + [UNSORTED_FOLDER]
    return plan


def execute_plan(plan: Plan, source_folder: Path, dest_root: Path,
                 operation: str = "move") -> list[dict]:
    """Move or copy each image into ``dest_root/<folder>``.

    A file that already exists at the target is never overwritten: the new one
    gets a ``_1``, ``_2``… suffix. An image that is already in its target folder
    stays as it is. Names in *plan* may include subfolders of *source_folder*;
    only the file name is kept. Returns one result dict per image.
    """
    if operation not in ("move", "copy"):
        raise ValueError(f"Unknown operation: {operation!r}")
    results = []
    for name, folder in plan.assignments.items():
        src = source_folder / name
        try:
            target_dir = dest_root / folder
            target_dir.mkdir(parents=True, exist_ok=True)
            target = target_dir / src.name
            if not (target.exists() and target.samefile(src)):
                target = _unique_path(target)
                _transfer(src, target, operation)
            results.append({"file": name, "folder": folder, "output_file": target.name,
                            "success": True, "message": ""})
        except Exception as e:
            logger.warning(f"Could not {operation} {name} to {folder}: {e}")
            results.append({"file": name, "folder": folder, "output_file": None,
                            "success": False, "message": str(e)})
    return results


def _transfer(src: Path, target: Path, operation: str) -> None:
    if operation == "move":
        shutil.move(str(src), str(target))
    else:
        shutil.copy2(str(src), str(target))


def _unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    i = 1
    while True:
        candidate = path.with_name(f"{path.stem}_{i}{path.suffix}")
        if not candidate.exists():
            return candidate
        i += 1


def _natural_key(s: str):
    """Sort "Area 2" before "Area 10"."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]
