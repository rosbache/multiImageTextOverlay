"""Tests for the persistent address cache file."""

import json

import pytest

from image_metadata_overlay.core import exif
from image_metadata_overlay.services import address_store


@pytest.fixture
def cache_file(tmp_path, monkeypatch):
    path = tmp_path / "sub" / "address_cache.json"
    monkeypatch.setenv("IMO_ADDRESS_CACHE", str(path))
    address_store._reset_for_tests()
    exif._geocode_cache.clear()
    yield path
    address_store._reset_for_tests()
    exif._geocode_cache.clear()


def test_put_then_reload_from_file(cache_file):
    address_store.put(60.1836471, 10.2361142, "Hofsfossveien 84, Hønefoss")
    assert cache_file.is_file()

    address_store._reset_for_tests()  # simulate a new session
    assert address_store.get(60.183647, 10.236114) == "Hofsfossveien 84, Hønefoss"
    assert address_store.all_entries() == {(60.183647, 10.236114): "Hofsfossveien 84, Hønefoss"}


def test_empty_results_are_not_stored(cache_file):
    address_store.put(60.0, 10.0, None)
    address_store.put(60.0, 10.0, "")
    assert not cache_file.exists()
    assert address_store.get(60.0, 10.0) is None


def test_damaged_file_is_ignored(cache_file):
    cache_file.parent.mkdir(parents=True)
    cache_file.write_text("{not json", encoding="utf-8")
    assert address_store.all_entries() == {}
    address_store.put(1.0, 2.0, "Somewhere")  # overwrites the damaged file
    data = json.loads(cache_file.read_text(encoding="utf-8"))
    assert data["entries"] == {"1.000000,2.000000": "Somewhere"}


def test_reverse_geocode_uses_file_before_network(cache_file, monkeypatch):
    address_store.put(59.9, 10.75, "Karl Johans gate 1, Oslo")
    address_store._reset_for_tests()

    def no_network():
        raise AssertionError("network lookup should not happen")

    monkeypatch.setattr(exif, "_get_geocoder", no_network)
    assert exif.reverse_geocode(59.9, 10.75) == "Karl Johans gate 1, Oslo"


def test_reverse_geocode_saves_new_lookup(cache_file, monkeypatch):
    class _Loc:
        raw = {"address": {"road": "Storgata", "house_number": "5", "town": "Hønefoss"}}

    class _Geocoder:
        def reverse(self, latlon, timeout):
            return _Loc()

    monkeypatch.setattr(exif, "_get_geocoder", lambda: _Geocoder())
    monkeypatch.setattr(exif, "_last_geocode_time", 0.0)
    assert exif.reverse_geocode(60.17, 10.25) == "Storgata 5, Hønefoss"

    address_store._reset_for_tests()
    assert address_store.get(60.17, 10.25) == "Storgata 5, Hønefoss"


def test_find_near_uses_radius(cache_file):
    address_store.put(60.0, 10.0, "Base")
    # ~5.6 m north: inside 10 m, outside 3 m
    assert address_store.find_near(60.00005, 10.0, 10) == "Base"
    assert address_store.find_near(60.00005, 10.0, 3) is None
    # ~15 m: outside 10 m
    assert address_store.find_near(60.000135, 10.0, 10) is None
    # radius 0 = exact match only
    assert address_store.find_near(60.00005, 10.0, 0) is None
    assert address_store.find_near(60.0, 10.0, 0) == "Base"


def test_find_near_picks_nearest(cache_file):
    address_store.put(60.0, 10.0, "Far")
    address_store.put(60.00006, 10.0, "Near")
    assert address_store.find_near(60.00007, 10.0, 20) == "Near"


def test_reverse_geocode_reuses_address_within_radius(cache_file, monkeypatch):
    address_store.put(60.0, 10.0, "Base")
    monkeypatch.setattr(exif, "_get_geocoder", lambda: (_ for _ in ()).throw(AssertionError("no network")))
    assert exif.reverse_geocode(60.00005, 10.0, reuse_radius_m=10) == "Base"
    # A reused address is not saved under the new point (no drifting chains)
    assert address_store.find_near(60.00005, 10.0, 0) is None


def _ctx(radius):
    from image_metadata_overlay.web.state import AppState
    st = AppState()
    st.address_radius_m = radius
    return st


def test_cached_address_never_goes_online(cache_file, monkeypatch):
    from image_metadata_overlay.services import precompute
    address_store.put(60.0, 10.0, "Base")
    monkeypatch.setattr(exif, "_get_geocoder", lambda: (_ for _ in ()).throw(AssertionError("no network")))
    assert precompute.cached_address(_ctx(10), 60.00005, 10.0) == "Base"
    assert precompute.cached_address(_ctx(10), 61.0, 10.0) is None


def test_geocode_images_skips_known_and_counts_lookups(cache_file, monkeypatch, tmp_path):
    import asyncio
    from image_metadata_overlay.services import precompute

    coords = {"a.jpg": (60.0, 10.0), "b.jpg": (60.00005, 10.0), "c.jpg": (61.0, 11.0)}
    monkeypatch.setattr(precompute, "_coords_for", lambda f, ctx, root=None: coords[f.name])
    calls = []

    def fake_reverse(lat, lon, timeout=5, reuse_radius_m=0.0):
        calls.append((lat, lon))
        address_store.put(lat, lon, f"Addr {lat}")
        return f"Addr {lat}"

    monkeypatch.setattr(exif, "reverse_geocode", fake_reverse)
    address_store.put(60.0, 10.0, "Known")
    ctx = _ctx(10)
    files = [tmp_path / n for n in coords]
    gen = precompute.start_geocode_run(ctx, len(files))
    asyncio.run(precompute.geocode_images(files, 5, ctx, gen))

    assert calls == [(61.0, 11.0)]  # a: saved, b: within 10 m of a, c: new
    gp = ctx.geocode_progress
    assert (gp["running"], gp["done"], gp["looked_up"]) == (False, 3, 1)


def test_geocode_images_stops_when_cancelled(cache_file, monkeypatch, tmp_path):
    import asyncio
    from image_metadata_overlay.services import precompute

    ctx = _ctx(0)
    monkeypatch.setattr(precompute, "_coords_for", lambda f, c, root=None: (60.0 + len(f.name) / 100, 10.0))

    def fake_reverse(lat, lon, timeout=5, reuse_radius_m=0.0):
        precompute.cancel_geocode(ctx)  # user presses Stop during the first lookup
        return "X"

    monkeypatch.setattr(exif, "reverse_geocode", fake_reverse)
    files = [tmp_path / n for n in ("a.jpg", "bb.jpg", "ccc.jpg")]
    gen = precompute.start_geocode_run(ctx, len(files))
    asyncio.run(precompute.geocode_images(files, 5, ctx, gen))
    assert ctx.geocode_progress["running"] is False
    assert ctx.geocode_progress["looked_up"] == 1
