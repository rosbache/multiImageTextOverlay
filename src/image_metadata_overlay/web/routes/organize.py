"""Organize endpoints: group images into subfolders by polygon area or chainage interval."""

import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

from image_metadata_overlay.services import organize, precompute
from image_metadata_overlay.web.models import OrganizeRequest

logger = logging.getLogger(__name__)

router = APIRouter()


def _state(request: Request):
    return request.app.state.app_state


def _build_plan(req: OrganizeRequest, state) -> tuple[organize.Plan, Path, Path]:
    source = Path(req.source_folder)
    if not source.is_dir():
        raise HTTPException(status_code=400, detail=f"Directory not found: {req.source_folder}")
    # A relative destination is inside the image folder, not the server's working
    # directory (joining keeps an absolute destination as it is)
    dest_root = source / req.dest_folder.strip()

    jpg_files = precompute.select_images(source, req.filenames, state)
    if not jpg_files:
        raise HTTPException(status_code=400, detail="No JPG images to organize in this folder")

    locations = precompute.build_location_map(jpg_files, state, source)
    if req.mode == "polygon":
        if state.active_polygon_layer is None:
            raise HTTPException(status_code=400,
                                detail="Apply a polygon layer (GeoPackage) first")
        plan = organize.plan_by_polygon(locations, state.active_polygon_layer)
    else:
        if state.active_line is None:
            raise HTTPException(status_code=400, detail="Apply a reference line first")
        plan = organize.plan_by_chainage(locations, state.active_line["line"],
                                         req.interval_m, req.start_m, req.prefix)
    return plan, source, dest_root


def _follow_moved_images(state, results: list[dict], source: Path, dest_root: Path) -> None:
    """Keep staged map edits attached to images moved to other folders below *source*."""
    moved = [(r, state.location_overrides[r["file"]]) for r in results
             if r["success"] and r["file"] in state.location_overrides]
    for r, _override in moved:
        # A subfolder may now hold another image under the old name
        if "/" in r["file"]:
            del state.location_overrides[r["file"]]
    for r, override in moved:
        target = dest_root / r["folder"] / r["output_file"]
        if target.is_relative_to(source):
            state.location_overrides[precompute.image_id(target, source)] = override


def _summary(plan: organize.Plan, dest_root: Path) -> dict:
    folders = plan.folders()
    return {
        "dest_root": str(dest_root),
        "total": len(plan.assignments),
        "folders": folders,
        "unsorted": sum(f["count"] for f in folders if f["name"] == organize.UNSORTED_FOLDER),
    }


@router.post("/api/organize-preview")
def organize_preview(req: OrganizeRequest, request: Request):
    """Show which folder each image would go into, without touching any file."""
    plan, _source, dest_root = _build_plan(req, _state(request))
    return _summary(plan, dest_root)


@router.post("/api/organize")
def organize_images(req: OrganizeRequest, request: Request):
    """Move or copy images into subfolders by polygon area or chainage interval."""
    state = _state(request)
    plan, source, dest_root = _build_plan(req, state)
    try:
        dest_root.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise HTTPException(status_code=400, detail=f"Cannot create destination folder: {e}")
    results = organize.execute_plan(plan, source, dest_root, req.operation)
    failed = [r for r in results if not r["success"]]
    renamed = [r for r in results if r["success"] and r["output_file"] != Path(r["file"]).name]
    if req.operation == "move":
        _follow_moved_images(state, results, source, dest_root)
    logger.info(f"Organized {len(results) - len(failed)} image(s) ({req.operation}, "
                f"by {req.mode}) into {dest_root}; {len(failed)} failed")
    return {
        **_summary(plan, dest_root),
        "operation": req.operation,
        "done": len(results) - len(failed),
        "failed": failed,
        "renamed": renamed,
    }
