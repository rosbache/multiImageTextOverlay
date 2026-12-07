"""Lookup context for CLI precomputation (satisfies precompute.LookupContext).

The CLI has no HTTP session, so this is a lightweight stand-in for the web
``AppState`` holding only what the precompute services need.
"""

from typing import Optional

from image_metadata_overlay.services import address_store


class CliContext:
    def __init__(self) -> None:
        # Pre-filled from the address cache file so known places need no lookup
        self.address_cache: dict = address_store.all_entries()
        self.location_overrides: dict = {}
        self.geocode_progress: dict = {"running": False, "done": 0, "total": 0}
        self.active_line: Optional[dict] = None
        self.active_polygon_layer: Optional[dict] = None
