"""Batch-processing endpoints: /api/process, SSE progress, geocode progress, session cleanup."""

import asyncio
import json
import logging
import shutil
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import StreamingResponse

from image_metadata_overlay.config import OverlayConfig
from image_metadata_overlay.services import precompute
from image_metadata_overlay.services.batch import process_single_image
from image_metadata_overlay.web.models import GeocodeRequest, ProcessRequest

logger = logging.getLogger(__name__)

router = APIRouter()


def _state(request: Request):
    return request.app.state.app_state


def _run_batch_job(job_id: str, jpg_files: list[Path], source_folder: Path, output_dir: Path,
                   cfg: OverlayConfig, collision_mode: str, max_workers: int,
                   address_map: dict, chainage_map: dict, state,
                   edited_map: dict = None, polygon_map: dict = None):
    """
    Execute batch processing in a background thread.
    Calls process_single_image workers via ProcessPoolExecutor.
    """
    state.jobs[job_id]["status"] = "running"
    state.jobs[job_id]["total"] = len(jpg_files)
    results = []
    try:
        results = _run_batch(jpg_files, source_folder, output_dir, cfg, collision_mode,
                             max_workers, address_map, chainage_map, state.jobs[job_id],
                             edited_map, polygon_map)
    except Exception as e:
        # Never leave the job stuck in "running": the SSE stream would never end
        logger.exception(f"Batch job {job_id} failed")
        results = [
            {"file": precompute.image_id(f, source_folder), "success": False,
             "message": f"batch failed: {e}", "output_file": None}
            for f in jpg_files
        ]
    finally:
        state.jobs[job_id]["results"] = results
        state.jobs[job_id]["status"] = "done"

        # Publish results into the export context so /api/export-html can build a report
        if (state.last_export_context is not None
                and state.last_export_context.get("job_id") == job_id):
            state.last_export_context["results"] = results
            state.last_export_context["status"] = "done"


def _run_batch(jpg_files, source_folder, output_dir, cfg, collision_mode, max_workers,
               address_map, chainage_map, job, edited_map, polygon_map) -> list:
    """Run the worker pool, updating *job* progress as each image finishes.

    Images from subfolders go into the same subfolders of *output_dir*, so equal
    file names in different folders cannot overwrite each other.
    """
    _edited_map = edited_map or {}
    _polygon_map = polygon_map or {}
    tasks = {}   # image id -> (subfolder, worker arguments)
    for jpg in jpg_files:
        name = precompute.image_id(jpg, source_folder)
        sub = jpg.parent.relative_to(source_folder)
        (output_dir / sub).mkdir(parents=True, exist_ok=True)
        tasks[name] = (sub, (
            jpg, output_dir / sub, collision_mode, cfg,
            address_map.get(name), chainage_map.get(name),
            _edited_map.get(name, False),
            _polygon_map.get(name),
        ))

    results = []
    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        future_map = {executor.submit(process_single_image, arg): (name, sub)
                      for name, (sub, arg) in tasks.items()}
        for future, (name, sub) in future_map.items():
            try:
                success, _fname, msg, out_name = future.result()
            except Exception as e:
                success, msg, out_name = False, str(e), None
            if out_name:
                out_name = (sub / out_name).as_posix()
            results.append({"file": name, "success": success, "message": msg,
                            "output_file": out_name})
            job["processed"] += 1
            job["current_file"] = name
    return results


@router.post("/api/process")
def start_processing(req: ProcessRequest, background_tasks: BackgroundTasks,
                           request: Request):
    """Start batch image processing. Returns job_id for SSE progress tracking."""
    state = _state(request)
    import uuid

    source_folder = Path(req.source_folder)
    if not source_folder.exists():
        raise HTTPException(status_code=400, detail="Source folder does not exist")

    jpg_files = precompute.select_images(source_folder, req.filenames, state)
    if not jpg_files:
        raise HTTPException(status_code=400, detail=(
            "None of the specified files were found" if req.filenames
            else "No JPG images found in source folder"))
    ids = [precompute.image_id(f, source_folder) for f in jpg_files]

    output_dir = precompute.output_folder(source_folder, req.output_dir)
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise HTTPException(status_code=400, detail=f"Cannot create output dir: {e}")

    from image_metadata_overlay.web.processing_helpers import settings_to_config
    cfg = settings_to_config(req.settings)
    state.address_radius_m = req.settings.address_radius_m

    # Snapshot which files had location edits before overrides are cleared
    edited_map: dict[str, bool] = {i: i in state.location_overrides for i in ids}

    # Write staged location overrides to source EXIF before processing
    if state.location_overrides:
        from image_metadata_overlay.core.exif import write_gps_to_exif

        override_results = []
        for name, jpg_file in zip(ids, jpg_files):
            if name in state.location_overrides:
                override = state.location_overrides[name]
                success = write_gps_to_exif(str(jpg_file), override['lat'], override['lon'])
                override_results.append({
                    "file": name,
                    "success": success,
                    "lat": override['lat'],
                    "lon": override['lon']
                })

                # Refresh address cache with new coordinates
                if success and req.settings.show_address:
                    try:
                        precompute.resolve_address(state, override['lat'], override['lon'],
                                                   req.settings.geocoder_timeout)
                    except Exception as e:
                        logger.warning(f"Geocoding failed for override {name}: {e}")

        if override_results:
            logger.info(f"Applied {len(override_results)} location overrides to source EXIF")
            for result in override_results:
                if result['success'] and result['file'] in state.location_overrides:
                    del state.location_overrides[result['file']]

    # Build address map: use cache where available, geocode synchronously for misses
    address_map = precompute.build_address_map(
        jpg_files, req.settings.show_address, req.settings.geocoder_timeout, state,
        source_folder,
    )

    job_id = uuid.uuid4().hex
    state.jobs[job_id] = {
        "status": "queued",
        "processed": 0,
        "total": len(jpg_files),
        "current_file": "",
        "results": [],
    }

    chainage_map = precompute.build_chainage_map(jpg_files, cfg, state, source_folder)
    polygon_map = precompute.build_polygon_value_map(jpg_files, state, source_folder)

    # Snapshot all state needed for the HTML report export. The export is decoupled
    # from live state, so clearing the line/layer afterwards does not affect it.
    state.last_export_context = {
        "job_id": job_id,
        "created": datetime.now().isoformat(timespec="seconds"),
        "source_folder": str(source_folder),
        "output_dir": str(output_dir),
        "settings": cfg.to_dict(),
        "filenames": ids,
        "address_map": dict(address_map),
        "chainage_map": dict(chainage_map),
        "polygon_map": dict(polygon_map),
        "edited_map": dict(edited_map),
        "line": precompute.snapshot_line(state),
        "polygon_layer": precompute.snapshot_polygon(state),
        "status": "running",
        "results": [],
    }

    background_tasks.add_task(
        _run_batch_job,
        job_id, jpg_files, source_folder, output_dir,
        cfg, req.settings.file_collision_mode,
        req.settings.max_workers, address_map, chainage_map, state, edited_map,
        polygon_map,
    )

    return {"job_id": job_id, "total": len(jpg_files)}


@router.get("/api/progress/{job_id}")
async def job_progress(job_id: str, request: Request):
    """SSE endpoint streaming job progress events."""
    state = _state(request)
    if job_id not in state.jobs:
        raise HTTPException(status_code=404, detail="Job not found")

    async def event_stream():
        while True:
            job = state.jobs.get(job_id)
            if job is None:
                break
            payload = {
                "status": job.get("status"),
                "processed": job.get("processed", 0),
                "total": job.get("total", 0),
                "current_file": job.get("current_file", ""),
            }
            if job.get("status") == "done":
                # Single final event carrying the results, then close
                payload["results"] = job.get("results", [])
                yield f"data: {json.dumps(payload)}\n\n"
                break

            yield f"data: {json.dumps(payload)}\n\n"
            await asyncio.sleep(0.4)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/api/geocode")
async def start_geocode(req: GeocodeRequest, background_tasks: BackgroundTasks,
                        request: Request):
    """Start looking up addresses in the background for images that have none.

    Saved addresses within *radius_m* metres are reused without a request.
    Starting a new run cancels one that is still going.
    """
    state = _state(request)
    folder = Path(req.source_folder)
    if not folder.is_dir():
        raise HTTPException(status_code=400, detail=f"Directory not found: {req.source_folder}")
    jpg_files = precompute.select_images(folder, req.filenames, state)

    state.address_radius_m = req.radius_m
    generation = precompute.start_geocode_run(state, len(jpg_files))
    if jpg_files:
        background_tasks.add_task(
            precompute.geocode_images, jpg_files, req.timeout, state, generation, folder
        )
    return {"total": len(jpg_files)}


@router.post("/api/geocode-cancel")
async def cancel_geocode(request: Request):
    """Stop the running background address lookup."""
    precompute.cancel_geocode(_state(request))
    return {"status": "cancelled"}


@router.get("/api/geocode-progress")
async def get_geocode_progress(request: Request):
    """Return current background geocoding progress."""
    gp = _state(request).geocode_progress
    return {
        "running": gp["running"],
        "done": gp["done"],
        "total": gp["total"],
        "looked_up": gp.get("looked_up", 0),
    }


@router.delete("/api/session")
async def cleanup_session():
    """Remove all uploaded temp files and session subdirectories."""
    from image_metadata_overlay.web.routes.images import TEMP_UPLOAD_DIR

    removed = 0
    if not TEMP_UPLOAD_DIR.exists():
        return {"removed": 0}
    for item in TEMP_UPLOAD_DIR.iterdir():
        try:
            if item.is_dir():
                removed += sum(1 for f in item.rglob("*") if f.is_file())
                shutil.rmtree(item)
            else:
                item.unlink(missing_ok=True)
                removed += 1
        except OSError as e:
            logger.warning(f"Could not remove {item}: {e}")
    return {"removed": removed}
