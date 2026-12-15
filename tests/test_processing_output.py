"""Tests for where the web UI writes processed images."""

from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import BackgroundTasks

from image_metadata_overlay.web.models import OverlaySettings, ProcessRequest
from image_metadata_overlay.web.routes import processing
from image_metadata_overlay.web.state import AppState


@pytest.mark.parametrize("output", ["", "  ", "report", "absolute"])
def test_output_folder_is_relative_to_image_folder(tmp_path, monkeypatch, output):
    images, cwd = tmp_path / "images", tmp_path / "cwd"
    images.mkdir()
    cwd.mkdir()
    monkeypatch.chdir(cwd)   # where the server happens to be started from
    (images / "a.jpg").write_bytes(b"x")
    expected = {"report": images / "report",
                "absolute": tmp_path / "abs"}.get(output, images / "processed")
    st = AppState()
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(app_state=st)))
    tasks = BackgroundTasks()   # collected, not run
    processing.start_processing(
        ProcessRequest(source_folder=str(images),
                       output_dir=str(expected) if output == "absolute" else output,
                       settings=OverlaySettings(show_address=False)),
        tasks, request)

    assert expected.is_dir()
    assert Path(st.last_export_context["output_dir"]) == expected
    assert tasks.tasks[0].args[3] == expected   # the folder the batch job writes to
    assert not list(cwd.iterdir())
