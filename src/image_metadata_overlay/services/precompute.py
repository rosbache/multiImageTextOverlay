"""Per-image metadata precomputation shared by CLI and web.

These helpers resolve, for a batch of images, the values that must be computed
*before* handing work to the worker pool: addresses (geocoded, cached),
chainage from a reference line, and polygon field values from a layer.

The ``lookup`` object supplies the shared caches/state (address cache, staged
location overrides, active line/layer). In the web app this is the ``AppState``;
the CLI constructs an equivalent lightweight context.
"""

import asyncio
import logging
import os
from pathlib import Path
from typing import Optional, Protocol

from image_metadata_overlay.config import OverlayConfig
from image_metadata_overlay.geo.polygons import lookup_polygon_value
from image_metadata_overlay.services import address_store

logger = logging.getLogger(__name__)


class LookupContext(Protocol):
    """State provider for precomputation (satisfied by web ``AppState``)."""
    address_cache: dict
    address_radius_m: float
    location_overrides: dict
    geocode_progress: dict
    active_line: Optional[dict]
    active_polygon_layer: Optional[dict]


def get_jpg_files(folder: str) -> list[Path]:
    return [
        f for f in Path(folder).iterdir()
        if f.is_file() and f.suffix.lower() in (".jpg", ".jpeg")
    ]


def image_id(f: Path, root: Optional[Path] = None) -> str:
    """Key for an image: its path below *root* with forward slashes.

    For an image directly in *root* (or without a *root*) this is the file name.
    Images in subfolders get e.g. ``day1/IMG_1.jpg``, so equal file names in
    different folders stay apart.
    """
    return f.name if root is None else f.relative_to(root).as_posix()


def _is_below(rel: str) -> bool:
    """True if the relative path *rel* cannot point outside its root."""
    p = Path(rel)
    return not p.anchor and ".." not in p.parts


def _folder_key(folder) -> str:
    return os.path.normcase(os.path.abspath(folder))


def set_scan_folders(ctx, folder: Path, subfolders: Optional[list[str]]) -> None:
    """Remember which folders below *folder* to read images from.

    *subfolders* are paths relative to *folder* ("" is the folder itself);
    None means only the folder itself.
    """
    if subfolders is None:
        ctx.scan_folders.pop(_folder_key(folder), None)
    else:
        ctx.scan_folders[_folder_key(folder)] = [s for s in subfolders if _is_below(s)]


def list_images(folder: Path, ctx) -> list[Path]:
    """JPG images of a loaded folder, including its chosen subfolders, in display order."""
    subfolders = ctx.scan_folders.get(_folder_key(folder), [""])
    images: list[Path] = []
    for sub in dict.fromkeys(subfolders):
        try:
            images += sorted(get_jpg_files(str(folder / sub)))
        except OSError as e:   # removed or not readable since it was listed
            logger.warning(f"Could not read folder {folder / sub}: {e}")
    return images


def select_images(folder: Path, ids: list[str], ctx) -> list[Path]:
    """The images with these ids (see :func:`image_id`), or all images if *ids* is empty."""
    if not ids:
        return list_images(folder, ctx)
    files = [folder / i for i in dict.fromkeys(ids) if _is_below(i)]
    return [f for f in files if f.suffix.lower() in (".jpg", ".jpeg") and f.is_file()]


def list_subfolders(folder: Path, output_dir: Path) -> list[dict]:
    """Folders with images at or below *folder*, and the folders leading to them.

    Each is ``{"path", "count", "is_output"}``: the path relative to *folder*
    ("" is the folder itself), the number of images directly in it, and whether
    it is in *output_dir*, where processed copies are written. Hidden folders
    are skipped.
    """
    counts: dict[str, int] = {"": 0}
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = [d for d in dirnames if not d.startswith((".", "$"))]
        n = sum(name.lower().endswith((".jpg", ".jpeg")) for name in filenames)
        if n:
            rel = Path(dirpath).relative_to(folder)
            counts[rel.as_posix() if rel.parts else ""] = n
            for parent in rel.parents:
                counts.setdefault(parent.as_posix() if parent.parts else "", 0)

    out_key, root_key = _folder_key(output_dir), _folder_key(folder)

    def is_output(rel: str) -> bool:
        key = _folder_key(folder / rel)
        return out_key != root_key and (key == out_key or key.startswith(out_key + os.sep))

    return [{"path": rel, "count": counts[rel], "is_output": is_output(rel)}
            for rel in sorted(counts, key=lambda r: r.lower().split("/"))]


def output_folder(source: Path, output_dir: str) -> Path:
    """Folder for processed images, from the web UI's Output field.

    Blank means ``processed``. A relative folder is inside the image folder, not
    the server's working directory (joining keeps an absolute path as it is).
    """
    return source / (output_dir.strip() or "processed")


def build_image_summary(jpg_files: list[Path]) -> dict:
    """Return simple metadata for a scanned image set."""
    total_size_bytes = sum(f.stat().st_size for f in jpg_files if f.is_file())
    return {
        "count": len(jpg_files),
        "total_size_bytes": total_size_bytes,
        "total_size_mb": round(total_size_bytes / (1024 * 1024), 2),
    }


def _coords_for(f: Path, ctx: LookupContext, root: Optional[Path] = None) -> tuple:
    """(lat, lon) for *f*, preferring a staged location override."""
    fn = image_id(f, root)
    if fn in ctx.location_overrides:
        ov = ctx.location_overrides[fn]
        return ov["lat"], ov["lon"]
    from image_metadata_overlay.core.exif import extract_exif_data
    try:
        meta = extract_exif_data(str(f), filename=fn)
        return meta.get("_lat_decimal"), meta.get("_lon_decimal")
    except Exception:
        return None, None


def build_location_map(jpg_files: list[Path], ctx: LookupContext,
                       root: Optional[Path] = None) -> dict:
    """(lat, lon) per image id, staged location overrides first; (None, None) if unknown."""
    return {image_id(f, root): _coords_for(f, ctx, root) for f in jpg_files}


def cached_address(ctx: LookupContext, lat: Optional[float],
                   lon: Optional[float]) -> Optional[str]:
    """Address already known for (lat, lon), without any online lookup.

    Checks the session cache, then the address cache file for a saved address
    within ``ctx.address_radius_m`` metres.
    """
    if lat is None or lon is None:
        return None
    key = (round(lat, 6), round(lon, 6))
    addr = ctx.address_cache.get(key)
    if addr:
        return addr
    addr = address_store.find_near(lat, lon, getattr(ctx, "address_radius_m", 0.0))
    if addr:
        ctx.address_cache[key] = addr
    return addr


def lookup_address(image_path: Path, ctx: LookupContext,
                   root: Optional[Path] = None) -> Optional[str]:
    """Known address for an image (overrides first), without any online lookup."""
    lat, lon = _coords_for(image_path, ctx, root)
    return cached_address(ctx, lat, lon)


def resolve_address(ctx: LookupContext, lat: float, lon: float,
                    timeout: int) -> Optional[str]:
    """Known address for (lat, lon), or look it up online and remember it."""
    addr = cached_address(ctx, lat, lon)
    if addr:
        return addr
    from image_metadata_overlay.core.exif import reverse_geocode
    addr = reverse_geocode(lat, lon, timeout=timeout,
                           reuse_radius_m=getattr(ctx, "address_radius_m", 0.0))
    ctx.address_cache[(round(lat, 6), round(lon, 6))] = addr
    return addr


def start_geocode_run(ctx: LookupContext, total: int) -> int:
    """Reset progress for a new lookup run; cancels any run in progress."""
    gp = ctx.geocode_progress
    gp["generation"] = gp.get("generation", 0) + 1
    gp.update(running=total > 0, done=0, total=total, looked_up=0)
    return gp["generation"]


def cancel_geocode(ctx: LookupContext) -> None:
    """Stop a running background lookup after its current request."""
    gp = ctx.geocode_progress
    gp["generation"] = gp.get("generation", 0) + 1
    gp["running"] = False


async def geocode_images(jpg_files: list[Path], timeout: int, ctx: LookupContext,
                         generation: int, root: Optional[Path] = None):
    """Look up addresses for images that have none yet (runs in thread pool).

    Saved addresses within ``ctx.address_radius_m`` are reused without a
    request. Stops early when another run starts or the folder changes
    (``geocode_progress["generation"]`` no longer matches).
    """
    gp = ctx.geocode_progress

    def geocode_one(f: Path) -> None:
        try:
            lat, lon = _coords_for(f, ctx, root)
            if lat is None or lon is None or cached_address(ctx, lat, lon):
                return
            resolve_address(ctx, lat, lon, timeout)
            gp["looked_up"] += 1
        except Exception as e:
            logger.warning(f"Geocode failed for {f.name}: {e}")
        finally:
            if gp.get("generation") == generation:
                gp["done"] += 1

    loop = asyncio.get_running_loop()
    for f in jpg_files:
        if gp.get("generation") != generation:
            return  # cancelled or superseded
        await loop.run_in_executor(None, geocode_one, f)

    if gp.get("generation") == generation:
        gp["running"] = False


def build_address_map(jpg_files: list[Path], show_address: bool,
                      geocoder_timeout: int, ctx: LookupContext,
                      root: Optional[Path] = None) -> dict:
    """Resolve an address per image: known addresses first, online lookup for misses."""
    address_map: dict[str, Optional[str]] = {}
    for f in jpg_files:
        addr = None
        if show_address:
            try:
                lat, lon = _coords_for(f, ctx, root)
                if lat is not None and lon is not None:
                    addr = resolve_address(ctx, lat, lon, geocoder_timeout)
            except Exception as e:
                logger.warning(f"On-demand geocode failed for {f.name}: {e}")
        address_map[image_id(f, root)] = addr
    return address_map


def build_chainage_map(jpg_files: list[Path], cfg: OverlayConfig,
                       ctx: LookupContext, root: Optional[Path] = None) -> dict:
    """Chainage per image when a reference line is loaded and chainage is enabled."""
    chainage_map: dict[str, Optional[str]] = {image_id(f, root): None for f in jpg_files}
    if ctx.active_line is None or not cfg.show_chainage:
        return chainage_map
    try:
        from image_metadata_overlay.core.exif import extract_exif_data
        from image_metadata_overlay.geo import chainage as cc
        locs = []
        for f in jpg_files:
            lat, lon = _coords_for(f, ctx, root)
            locs.append({"filename": image_id(f, root), "lat": lat, "lon": lon})
        results = cc.batch_calculate_chainages(
            ctx.active_line["line"], locs,
            precision=cfg.chainage_precision,
            prefix=cfg.chainage_prefix,
            show_offset=cfg.show_chainage_offset,
            start_m=cfg.chainage_start_m,
        )
        chainage_map = {name: d["formatted"] for name, d in results.items()}
    except Exception as e:
        logger.warning(f"Chainage batch calculation failed: {e}")
    return chainage_map


def build_polygon_value_map(jpg_files: list[Path], ctx: LookupContext,
                            root: Optional[Path] = None) -> dict:
    """For each image compute the polygon field value that contains it (or None)."""
    result: dict[str, Optional[str]] = {}
    if ctx.active_polygon_layer is None:
        return {image_id(f, root): None for f in jpg_files}
    for f in jpg_files:
        lat, lon = _coords_for(f, ctx, root)
        result[image_id(f, root)] = lookup_polygon_value(ctx.active_polygon_layer, lat, lon)
    return result


def snapshot_line(ctx: LookupContext) -> Optional[dict]:
    """Snapshot the active reference line for the export context (or None)."""
    if ctx.active_line is None:
        return None
    return {
        "geojson_line": ctx.active_line["geojson_line"],
        "markers_geojson": ctx.active_line["markers_geojson"],
        "total_length_m": round(ctx.active_line["line"].total_length, 1),
        "epsg": ctx.active_line["line"].epsg,
    }


def snapshot_polygon(ctx: LookupContext) -> Optional[dict]:
    """Snapshot the active polygon layer for the export context (or None)."""
    if ctx.active_polygon_layer is None:
        return None
    return {
        "geojson": ctx.active_polygon_layer["geojson"],
        "layer": ctx.active_polygon_layer["layer"],
        "field": ctx.active_polygon_layer["field"],
    }
