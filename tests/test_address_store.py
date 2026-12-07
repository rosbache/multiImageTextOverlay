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


def test_app_state_is_prefilled(cache_file):
    address_store.put(60.5, 10.5, "Prefilled")
    address_store._reset_for_tests()
    from image_metadata_overlay.web.state import AppState
    assert AppState().address_cache[(60.5, 10.5)] == "Prefilled"
