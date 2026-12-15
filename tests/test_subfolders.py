"""Tests for loading images from the folders below the input folder."""

import os
import zipfile
from types import SimpleNamespace

import pytest
from PIL import Image

from image_metadata_overlay.config import OverlayConfig
from image_metadata_overlay.services import organize, precompute
from image_metadata_overlay.services.export import build_export_zip
from image_metadata_overlay.web.models import FolderRequest, OrganizeRequest
from image_metadata_overlay.web.routes import images, processing
from image_metadata_overlay.web.routes import organize as organize_routes
from image_metadata_overlay.web.state import AppState


def _jpg(path, color=(40, 90, 140)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (64, 48), color).save(path, "JPEG")


@pytest.fixture
def root(tmp_path):
    folder = tmp_path / "images"
    for rel in ("top.jpg", "a/same.jpg", "a/deep/same.jpg", "b/same.jpg", "processed/a/same.jpg",
                ".hidden/x.jpg"):
        _jpg(folder / rel)
    (folder / "empty").mkdir()
    (folder / "b" / "notes.txt").write_text("x")
    return folder


@pytest.fixture
def ctx():
    st = AppState()
    return SimpleNamespace(
        state=st, request=SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(app_state=st))))


def _load(ctx, root, subfolders=None):
    return images.load_folder(FolderRequest(path=str(root), subfolders=subfolders),
                              ctx.request)["images"]


def test_list_subfolders(root):
    got = {f["path"]: (f["count"], f["is_output"])
           for f in precompute.list_subfolders(root, root / "processed")}
    assert got == {"": (1, False), "a": (1, False), "a/deep": (1, False), "b": (1, False),
                   "processed": (0, True), "processed/a": (1, True)}


def test_list_subfolders_output_is_the_input_folder(root):
    assert not any(f["is_output"] for f in precompute.list_subfolders(root, root))


def test_load_folder_reads_only_the_chosen_folders(root, ctx):
    assert _load(ctx, root) == ["top.jpg"]
    assert _load(ctx, root, ["", "a", "b"]) == ["top.jpg", "a/same.jpg", "b/same.jpg"]
    assert _load(ctx, root, ["a/deep"]) == ["a/deep/same.jpg"]
    assert _load(ctx, root, []) == []
    # Loading without subfolders again forgets the earlier choice
    assert _load(ctx, root) == ["top.jpg"]


def test_paths_outside_the_folder_are_ignored(root, ctx):
    _jpg(root.parent / "secret" / "x.jpg")
    assert _load(ctx, root, ["../secret", str(root.parent / "secret")]) == []
    assert precompute.select_images(root, ["../secret/x.jpg", "a/same.jpg"], ctx.state) == [
        root / "a" / "same.jpg"]


def test_map_edit_applies_to_one_of_two_equal_names(root, ctx):
    _load(ctx, root, ["a", "b"])
    ctx.state.location_overrides["b/same.jpg"] = {"lat": 60.0, "lon": 10.0}
    files = precompute.list_images(root, ctx.state)
    assert precompute.build_location_map(files, ctx.state, root) == {
        "a/same.jpg": (None, None), "b/same.jpg": (60.0, 10.0)}


def test_processing_and_report_keep_equal_names_apart(root, ctx, tmp_path):
    _load(ctx, root, ["", "a", "b"])
    files = precompute.list_images(root, ctx.state)
    out = tmp_path / "out"
    job = {"processed": 0}
    results = processing._run_batch(files, root, out, OverlayConfig(show_address=False),
                                    "overwrite", 1, {}, {}, job, {}, {})
    names = ["top.jpg", "a/same.jpg", "b/same.jpg"]
    assert [(r["file"], r["output_file"], r["success"]) for r in results] == [
        (n, n, True) for n in names]
    assert all((out / n).is_file() for n in names)

    zip_path = build_export_zip({"output_dir": str(out), "results": results})
    try:
        with zipfile.ZipFile(zip_path) as zf:
            assert {f"images/{n}" for n in names} <= set(zf.namelist())
            assert 'src="images/a/same.jpg"' in zf.read("report.html").decode("utf-8")
    finally:
        zip_path.unlink()


def test_organize_gathers_subfolders_and_leaves_placed_images(tmp_path):
    for rel in ("X/a.jpg", "old/a.jpg", "old/b.jpg"):
        _jpg(tmp_path / rel)
    plan = organize.Plan({"X/a.jpg": "X", "old/a.jpg": "X", "old/b.jpg": "X"}, ["X"])
    results = organize.execute_plan(plan, tmp_path, tmp_path, "move")
    assert [r["output_file"] for r in results] == ["a.jpg", "a_1.jpg", "b.jpg"]
    assert sorted(os.listdir(tmp_path / "X")) == ["a.jpg", "a_1.jpg", "b.jpg"]
    assert os.listdir(tmp_path / "old") == []


def test_map_edits_follow_moved_images(root, ctx):
    from shapely.geometry import box

    ctx.state.active_polygon_layer = {"features": [
        {"value": "Area", "geometry": box(9, 59, 11, 61)}]}
    ctx.state.location_overrides["a/same.jpg"] = {"lat": 60.0, "lon": 10.0}
    ctx.state.location_overrides["b/same.jpg"] = {"lat": 60.5, "lon": 10.5}
    organize_routes.organize_images(
        OrganizeRequest(source_folder=str(root), mode="polygon",
                        filenames=["a/same.jpg", "b/same.jpg"]), ctx.request)
    assert ctx.state.location_overrides == {
        "Area/same.jpg": {"lat": 60.0, "lon": 10.0},
        "Area/same_1.jpg": {"lat": 60.5, "lon": 10.5}}


def test_preview_uses_the_image_in_the_subfolder(root, ctx):
    import io
    _jpg(root / "b" / "same.jpg", (250, 0, 0))
    cfg = OverlayConfig(add_text_overlay=False, show_address=False)
    ctx.state.location_overrides["b/same.jpg"] = {"lat": 60.0, "lon": 10.0}
    data = images._generate_preview_sync(root, "b/same.jpg", cfg, ctx.state)
    assert Image.open(io.BytesIO(data)).getpixel((32, 24))[0] > 200
