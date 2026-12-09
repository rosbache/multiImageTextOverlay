"""Tests for the version/build info and the README user guide."""

import asyncio
import json

import pytest
from fastapi import HTTPException

from image_metadata_overlay import __version__, appinfo
from image_metadata_overlay.web.routes import user_guide


def test_app_info_reports_version_and_author():
    info = appinfo.app_info()
    assert info["version"] == __version__
    assert info["author"] == "Eirik Rosbach"


def test_build_date_read_from_build_info(tmp_path, monkeypatch):
    pkg = tmp_path / "image_metadata_overlay"
    pkg.mkdir()
    (pkg / appinfo.BUILD_INFO_NAME).write_text(json.dumps({"build_date": "2026-12-09"}))
    monkeypatch.setattr(appinfo.sys, "frozen", True, raising=False)
    monkeypatch.setattr(appinfo.sys, "_MEIPASS", str(tmp_path), raising=False)
    appinfo.build_date.cache_clear()
    try:
        assert appinfo.build_date() == "2026-12-09"
    finally:
        appinfo.build_date.cache_clear()


def test_help_page_renders_readme_with_local_images():
    if appinfo.docs_root() is None:
        pytest.skip("README not present")
    page = asyncio.run(user_guide.help_page()).body.decode("utf-8")
    assert "<h1" in page and "Image Metadata Overlay" in page
    assert 'src="/help/docs/images/overview.png"' in page
    assert f"Version {__version__}" in page


def test_help_image_rejects_paths_outside_docs_images():
    if appinfo.docs_root() is None:
        pytest.skip("README not present")
    with pytest.raises(HTTPException):
        asyncio.run(user_guide.help_image("../../README.md"))
    with pytest.raises(HTTPException):
        asyncio.run(user_guide.help_image("missing.png"))
