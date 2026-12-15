# -*- mode: python ; coding: utf-8 -*-
#
# PyInstaller spec for Image Metadata Overlay
#
# Build command (run from repo root with venv active):
#   pyinstaller launcher.spec
#
# Output: dist\ImageMetadataOverlay\ImageMetadataOverlay.exe  (onedir, default)
#         dist\ImageMetadataOverlay.exe                        (onefile, slower start)
#
# Switch between the two by toggling the ONEFILE flag below. UPX is off: it
# makes every DLL decompress at load time and draws antivirus attention.
# -----------------------------------------------------------------------

ONEFILE = False          # Folder build: starts fast (True = single .exe, unpacks ~180 MB to %TEMP% on every start)
USE_UPX = False
APP_NAME = "ImageMetadataOverlay"

import datetime
import json
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_all, collect_submodules

block_cipher = None

# ---------------------------------------------------------------------------
# Collect data files that live outside site-packages
# ---------------------------------------------------------------------------
added_datas = [
    # Package assets (templates, fonts, SOSI KOORDSYS data) — must land under
    # image_metadata_overlay/assets to match paths.assets_dir() when frozen.
    ("src/image_metadata_overlay/assets", "image_metadata_overlay/assets"),
]

# Build date shown in the UI header (read by image_metadata_overlay.appinfo)
_build_info = Path("build") / "build_info.json"
_build_info.parent.mkdir(parents=True, exist_ok=True)
_build_info.write_text(
    json.dumps({"build_date": datetime.date.today().isoformat()}), encoding="utf-8"
)
added_datas.append((str(_build_info), "image_metadata_overlay"))

# User guide: README and its screenshots, served at /help
added_datas.append(("README.md", "."))
if Path("docs/images").is_dir():
    added_datas.append(("docs/images", "docs/images"))

# pyproj ships PROJ data files that must travel with the binary
added_datas += collect_data_files("pyproj")
# certifi CA bundle (needed by geopy HTTPS requests)
added_datas += collect_data_files("certifi")
added_binaries = []

# ---------------------------------------------------------------------------
# Hidden imports that PyInstaller misses via static analysis
# ---------------------------------------------------------------------------
hidden_imports = [
    # uvicorn internals
    "uvicorn.lifespan.on",
    "uvicorn.lifespan.off",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.logging",
    # FastAPI / starlette
    "fastapi",
    "starlette.routing",
    "starlette.middleware",
    "starlette.responses",
    "starlette.staticfiles",
    # pydantic v2 core
    "pydantic.v1",
    "pydantic_core",
    # geopy geocoders
    "geopy.geocoders",
    "geopy.geocoders.nominatim",
    # multipart upload support
    "python_multipart",
    "multipart",
    # pyproj
    "pyproj",
    "pyproj.transformer",
    # our own package (app referenced by string in uvicorn.run)
    "image_metadata_overlay",
    "image_metadata_overlay.web.app",
    "image_metadata_overlay.web.state",
    "image_metadata_overlay.web.models",
    "image_metadata_overlay.web.processing_helpers",
    "image_metadata_overlay.web.routes.settings",
    "image_metadata_overlay.web.routes.images",
    "image_metadata_overlay.web.routes.processing",
    "image_metadata_overlay.web.routes.geo",
    "image_metadata_overlay.web.routes.export",
    "image_metadata_overlay.web.routes.app_control",
    "image_metadata_overlay.config",
    "image_metadata_overlay.paths",
    "image_metadata_overlay.core.overlay",
    "image_metadata_overlay.core.exif",
    "image_metadata_overlay.cli.main",
    "image_metadata_overlay.services.batch",
    "image_metadata_overlay.services.precompute",
    "image_metadata_overlay.services.export",
    "image_metadata_overlay.geo.chainage",
    "image_metadata_overlay.geo.sosi",
    "image_metadata_overlay.geo.polygons",
    "image_metadata_overlay.geo.landxml",
    "image_metadata_overlay.appinfo",
    "image_metadata_overlay.web.routes.user_guide",
    "image_metadata_overlay.web.routes.organize",
    "image_metadata_overlay.services.organize",
]
# markdown loads its extensions (tables, toc, ...) by name at runtime
hidden_imports += collect_submodules("markdown")

# GeoPackage support imports native extensions lazily. Collect the complete
# package contents so GDAL, GEOS, and all compiled helpers are available.
for package in ("pyogrio", "geopandas", "shapely"):
    package_datas, package_binaries, package_hidden_imports = collect_all(package)
    added_datas += package_datas
    added_binaries += package_binaries
    hidden_imports += package_hidden_imports

# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------
a = Analysis(
    ["src/image_metadata_overlay/launcher.py"],
    pathex=["src", "."],
    binaries=added_binaries,
    datas=added_datas,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # exclude large packages that are not needed at runtime
        "tkinter",
        "matplotlib",
        "scipy",
        "IPython",
        "notebook",
        "pytest",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# ---------------------------------------------------------------------------
# EXE / COLLECT
# ---------------------------------------------------------------------------
if ONEFILE:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.zipfiles,
        a.datas,
        [],
        name=APP_NAME,
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=USE_UPX,
        upx_exclude=[],
        runtime_tmpdir=None,
        console=False,       # No black console window for end-users
        icon=None,           # Replace with "icon.ico" if you have one
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name=APP_NAME,
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=USE_UPX,
        upx_exclude=[],
        console=False,
        icon=None,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.zipfiles,
        a.datas,
        strip=False,
        upx=USE_UPX,
        upx_exclude=[],
        name=APP_NAME,
    )
