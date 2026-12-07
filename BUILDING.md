# Building and Deploying

This project is packaged as a Windows desktop application with PyInstaller.
The executable starts the local FastAPI server and opens the web interface in
the user's default browser.

## Prerequisites

- Windows
- Python installed
- A project virtual environment at `.venv`
- A TrueType font at `fonts\\arial.ttf`

Create the environment once, from the repository root:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
```

## Build

Run the build script from PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

The script installs the required dependencies, clears previous `build` and
`dist` folders, and builds using `launcher.spec`.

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
