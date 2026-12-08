# Building and Deploying

This project is packaged as a Windows desktop application with PyInstaller.
The executable starts the local FastAPI server and opens the web interface in
the user's default browser.

## Prerequisites

- Windows
- [uv](https://docs.astral.sh/uv/): `winget install astral-sh.uv`

uv provides Python 3.14 (pinned in `.python-version`) and installs the exact
package versions from `uv.lock` into `.venv`, so nothing else needs to be set
up. To prepare the environment by hand, run `uv sync` in the repository root.

## Build

Run the build script from PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

The script runs `uv sync --locked` (app dependencies plus PyInstaller from the
dev group), clears previous `build` and `dist` folders, and builds using
`launcher.spec`. If it reports that `uv.lock` is out of date, run `uv lock`
and commit the updated lock file.

The release is a single file:

```text
dist\ImageMetadataOverlay.exe
```

Start the application locally with:

```powershell
.\dist\ImageMetadataOverlay.exe
```

## Deploy

`launcher.spec` is set to `ONEFILE = True`, so the whole app (Python runtime,
DLLs, templates, fonts, PROJ files and SOSI lookup data) is packed into
`ImageMetadataOverlay.exe`. Give the end user only that file; it can be placed
anywhere, for example on the Desktop. No Python installation is needed.

At each start the exe unpacks itself to a temporary `_MEI…` folder in
`%TEMP%` (about 180 MB), so it takes around 20 seconds before the browser
opens. The app has no window: users stop it with the **Quit** button at the top
right of the web page, which removes that folder. Ending the exe from Task
Manager instead usually leaves the folder behind.

## Verification

After each build:

1. Copy `dist\ImageMetadataOverlay.exe` alone to another folder (e.g. the Desktop) and start it.
2. Confirm that the browser opens at `http://127.0.0.1:8000`.
3. Load a JPG and generate a preview.
4. If chainage is used, load a SOSI file and confirm that it can list and select a line.
5. If polygon overlays are used, load a GeoPackage and confirm that a layer can be selected.

## Optional Folder Build

Set `ONEFILE = False` in `launcher.spec` and rerun `build.ps1` to build
`dist\ImageMetadataOverlay\` instead: a folder with the exe and an `_internal`
folder. It starts faster because nothing is unpacked at launch, but the whole
folder must be shipped together: the exe alone fails with
"Failed to load Python DLL".
