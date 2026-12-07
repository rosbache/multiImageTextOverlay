"""Application control: quitting the app from the web UI.

The desktop build has no window, so the UI's Quit button is the normal way to
stop it. The single-file exe unpacks itself to a temp folder, which its
starter process removes once the app process ends. Ending the exe from Task
Manager usually kills the starter too, which leaves the folder behind.
"""

import asyncio
import logging
import os
import signal
import threading

from fastapi import APIRouter, HTTPException, Request

from image_metadata_overlay.services import precompute

logger = logging.getLogger(__name__)

router = APIRouter()


# If a clean stop has not finished by then (e.g. a processing thread is still
# busy), end the process anyway. In the single-file exe the temp folder is
# removed by the starter process once this one ends, however it ends.
_FORCE_EXIT_AFTER_S = 10.0


def _request_exit(app) -> None:
    server = getattr(app.state, "uvicorn_server", None)
    if server is not None:
        # Desktop launcher: ask uvicorn to finish and return from server.run()
        server.should_exit = True
        watchdog = threading.Timer(_FORCE_EXIT_AFTER_S, os._exit, args=(0,))
        watchdog.daemon = True
        watchdog.start()
    else:
        # Started with the uvicorn CLI (start_web.bat): same as pressing Ctrl+C
        signal.raise_signal(signal.SIGINT)


@router.post("/api/shutdown")
async def shutdown(request: Request, force: bool = False):
    """Stop the app. Refuses (409) while images are being processed unless *force*."""
    state = request.app.state.app_state
    busy = any(job.get("status") in ("queued", "running") for job in state.jobs.values())
    if busy and not force:
        raise HTTPException(status_code=409, detail="Images are still being processed.")

    precompute.cancel_geocode(state)
    logger.info("Shutdown requested from the web UI")
    # Reply first, then stop the server
    asyncio.get_running_loop().call_later(0.3, _request_exit, request.app)
    return {"status": "shutting down"}
