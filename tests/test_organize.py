"""Tests for grouping images into folders by polygon area or chainage interval."""

from pathlib import Path

import pytest
from shapely.geometry import box

from image_metadata_overlay.geo.chainage import LineGeometry, _transformer_to_wgs84
from image_metadata_overlay.services import organize

E0, N0 = 500000.0, 6600000.0   # start of a straight 1 km test line (EPSG:25832)


@pytest.fixture
def line():
    return LineGeometry(
        coords_utm=[(E0, N0), (E0 + 1000.0, N0)],
        cumulative_dist=[0.0, 1000.0],
        total_length=1000.0,
        epsg=25832,
        object_id=1,
        object_type="KURVE",
    )


def _at(chainage_m: float, offset_m: float = 5.0) -> tuple:
    """(lat, lon) of a point *chainage_m* along the test line, a little to the side."""
    lon, lat = _transformer_to_wgs84(25832).transform(E0 + chainage_m, N0 + offset_m)
    return lat, lon


@pytest.fixture
def polygon_layer():
    return {"features": [
        {"value": "Area 10", "geometry": box(10.0, 59.0, 10.1, 59.1)},
        {"value": "Area 2", "geometry": box(10.1, 59.0, 10.2, 59.1)},
        {"value": 'Bad:name/"x"?', "geometry": box(10.2, 59.0, 10.3, 59.1)},
    ]}


# ── names ──

@pytest.mark.parametrize("value,expected", [
    ("0+000", "0+000"),
    ('a<b>c:d"e/f\\g|h?i*j', "a_b_c_d_e_f_g_h_i_j"),
    ("  trailing dot. ", "trailing dot"),
    ("CON", "_CON"),
    ("", ""),
    (None, ""),
])
def test_safe_folder_name(value, expected):
    assert organize.safe_folder_name(value) == expected


@pytest.mark.parametrize("m,expected", [
    (0, "0+000"), (100, "0+100"), (1234.4, "1+234"), (12000, "12+000"), (-50, "-0+050"),
])
def test_format_station(m, expected):
    assert organize.format_station(m) == expected


@pytest.mark.parametrize("c,start", [
    (0, 0), (99.9, 0), (100, 100), (100.0000000001, 100), (199.99999999999, 200), (-1, -100),
])
def test_chainage_bin_start(c, start):
    assert organize.chainage_bin_start(c, 100) == start


def test_chainage_folder_name():
    assert organize.chainage_folder_name(100, 100, "kp") == "kp 0+100 - 0+200"
    assert organize.chainage_folder_name(1000, 250, "") == "1+000 - 1+250"


# ── planning ──

def test_plan_by_chainage(line):
    locations = {
        "a.jpg": _at(10),
        "b.jpg": _at(99),
        "c.jpg": _at(150),
        "d.jpg": _at(950),
        "before.jpg": _at(-20),
        "nogps.jpg": (None, None),
    }
    plan = organize.plan_by_chainage(locations, line, interval_m=100, prefix="kp")
    assert plan.assignments == {
        "a.jpg": "kp 0+000 - 0+100",
        "b.jpg": "kp 0+000 - 0+100",
        "c.jpg": "kp 0+100 - 0+200",
        "d.jpg": "kp 0+900 - 1+000",
        "before.jpg": organize.UNSORTED_FOLDER,
        "nogps.jpg": organize.UNSORTED_FOLDER,
    }
    # Folders in chainage order, unsorted last
    assert [f["name"] for f in plan.folders()] == [
        "kp 0+000 - 0+100", "kp 0+100 - 0+200", "kp 0+900 - 1+000", organize.UNSORTED_FOLDER,
    ]
    assert plan.folders()[0]["count"] == 2


def test_plan_by_chainage_applies_start_offset(line):
    plan = organize.plan_by_chainage({"a.jpg": _at(10)}, line, interval_m=500,
                                     start_m=1500, prefix="kp")
    assert plan.assignments["a.jpg"] == "kp 1+500 - 2+000"


def test_plan_by_chainage_rejects_zero_interval(line):
    with pytest.raises(ValueError):
        organize.plan_by_chainage({}, line, interval_m=0)


def test_plan_by_polygon(polygon_layer):
    locations = {
        "a.jpg": (59.05, 10.05),
        "b.jpg": (59.05, 10.15),
        "c.jpg": (59.05, 10.25),
        "outside.jpg": (60.0, 11.0),
        "nogps.jpg": (None, None),
    }
    plan = organize.plan_by_polygon(locations, polygon_layer)
    assert plan.assignments == {
        "a.jpg": "Area 10",
        "b.jpg": "Area 2",
        "c.jpg": "Bad_name__x__",
        "outside.jpg": organize.UNSORTED_FOLDER,
        "nogps.jpg": organize.UNSORTED_FOLDER,
    }
    # Natural sort: Area 2 before Area 10
    assert [f["name"] for f in plan.folders()] == [
        "Area 2", "Area 10", "Bad_name__x__", organize.UNSORTED_FOLDER,
    ]


# ── executing ──

def _make_files(folder: Path, names):
    for n in names:
        (folder / n).write_bytes(n.encode())


def test_execute_move_in_place(tmp_path):
    _make_files(tmp_path, ["a.jpg", "b.jpg"])
    plan = organize.Plan({"a.jpg": "X", "b.jpg": "Y"}, ["X", "Y"])
    results = organize.execute_plan(plan, tmp_path, tmp_path, "move")
    assert all(r["success"] for r in results)
    assert (tmp_path / "X" / "a.jpg").read_bytes() == b"a.jpg"
    assert (tmp_path / "Y" / "b.jpg").exists()
    assert not (tmp_path / "a.jpg").exists()


def test_execute_copy_never_overwrites(tmp_path):
    src = tmp_path / "src"
    dest = tmp_path / "dest"
    src.mkdir()
    (dest / "X").mkdir(parents=True)
    _make_files(src, ["a.jpg"])
    (dest / "X" / "a.jpg").write_bytes(b"old")
    plan = organize.Plan({"a.jpg": "X"}, ["X"])
    results = organize.execute_plan(plan, src, dest, "copy")
    assert results[0]["success"] and results[0]["output_file"] == "a_1.jpg"
    assert (dest / "X" / "a.jpg").read_bytes() == b"old"
    assert (dest / "X" / "a_1.jpg").read_bytes() == b"a.jpg"
    assert (src / "a.jpg").exists()


def test_execute_reports_missing_file(tmp_path):
    plan = organize.Plan({"gone.jpg": "X"}, ["X"])
    results = organize.execute_plan(plan, tmp_path, tmp_path, "move")
    assert not results[0]["success"]


# ── web endpoints ──

def test_organize_endpoints(tmp_path, line):
    from types import SimpleNamespace

    from fastapi import HTTPException

    from image_metadata_overlay.web.models import OrganizeRequest
    from image_metadata_overlay.web.routes import organize as routes
    from image_metadata_overlay.web.state import AppState

    _make_files(tmp_path, ["a.jpg", "b.jpg", "c.jpg"])
    st = AppState()
    st.active_line = {"line": line}
    # Staged map locations stand in for EXIF GPS
    for name, ch in (("a.jpg", 10), ("b.jpg", 120), ("c.jpg", 130)):
        lat, lon = _at(ch)
        st.location_overrides[name] = {"lat": lat, "lon": lon, "edited": True}
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(app_state=st)))
    req = OrganizeRequest(source_folder=str(tmp_path), mode="chainage", interval_m=100)

    d = routes.organize_preview(req, request)
    assert d["folders"] == [
        {"name": "kp 0+000 - 0+100", "count": 1},
        {"name": "kp 0+100 - 0+200", "count": 2},
    ]
    assert (tmp_path / "a.jpg").exists()   # preview changes nothing

    d = routes.organize_images(req, request)
    assert d["done"] == 3 and not d["failed"]
    assert (tmp_path / "kp 0+100 - 0+200" / "c.jpg").exists()

    # Polygon mode without a layer gives a clear error
    _make_files(tmp_path, ["d.jpg"])
    with pytest.raises(HTTPException) as exc:
        routes.organize_preview(req.model_copy(update={"mode": "polygon"}), request)
    assert exc.value.status_code == 400


@pytest.mark.parametrize("dest", ["", "sorted", "absolute"])
def test_destination_is_relative_to_image_folder(tmp_path, monkeypatch, line, dest):
    from types import SimpleNamespace

    from image_metadata_overlay.web.models import OrganizeRequest
    from image_metadata_overlay.web.routes import organize as routes
    from image_metadata_overlay.web.state import AppState

    images, cwd = tmp_path / "images", tmp_path / "cwd"
    images.mkdir()
    cwd.mkdir()
    monkeypatch.chdir(cwd)   # where the server happens to be started from
    _make_files(images, ["a.jpg"])
    expected = {"": images, "sorted": images / "sorted", "absolute": tmp_path / "abs"}[dest]
    st = AppState()
    st.active_line = {"line": line}
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(app_state=st)))
    req = OrganizeRequest(source_folder=str(images), mode="chainage",
                          dest_folder=str(expected) if dest == "absolute" else dest)

    d = routes.organize_images(req, request)
    assert Path(d["dest_root"]) == expected
    assert (expected / organize.UNSORTED_FOLDER / "a.jpg").exists()
    assert not list(cwd.iterdir())
