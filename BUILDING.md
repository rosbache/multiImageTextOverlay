# Building and Deploying

This project is packaged as a Windows desktop application with PyInstaller,
and shipped to users as an Inno Setup installer. The executable starts the local FastAPI server and opens the web interface in
the user's default browser.

## Prerequisites

- Windows
- [uv](https://docs.astral.sh/uv/): `winget install astral-sh.uv`
- [Inno Setup 6](https://jrsoftware.org/isinfo.php), to build the installer:
  `winget install JRSoftware.InnoSetup --scope user`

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
and commit the updated lock file. If Inno Setup 6 is installed, the script
then compiles `installer.iss` into the installer; otherwise it says so and
stops after the app folder.

The build produces:

```text
dist\ImageMetadataOverlay-Setup-<version>.exe    installer for users
dist\ImageMetadataOverlay\                       the app folder it installs
```

`<version>` comes from `__version__` in `src/image_metadata_overlay/__init__.py`. The app folder looks like:

```text
dist\ImageMetadataOverlay\
    ImageMetadataOverlay.exe
    _internal\
```

Start the application locally with:

```powershell
.\dist\ImageMetadataOverlay\ImageMetadataOverlay.exe
```

## Deploy

Give users `ImageMetadataOverlay-Setup-<version>.exe`. It needs no admin
rights: it installs for the current user to
`%LOCALAPPDATA%\Programs\Image Metadata Overlay`, adds a Start menu entry
(and a desktop shortcut if ticked), and registers an uninstaller under
**Settings > Apps**. Running a newer installer upgrades in place and closes the
app first if it is running. The address cache in
`%LOCALAPPDATA%\ImageMetadataOverlay` is kept across upgrades and uninstalls.

Without the installer, ship the whole `dist\ImageMetadataOverlay` folder
(e.g. as a zip extracted to a local folder, not a network share). The exe
alone fails with "Failed to load Python DLL", because the Python runtime, DLLs,
templates, fonts, PROJ files and SOSI lookup data sit in `_internal` next to
it.

To release a new version, raise `__version__` in `src/image_metadata_overlay/__init__.py` before building. It is the only place the version is set: `pyproject.toml`, the installer name and the app header all read it from there.
Never change `AppId` in `installer.iss`: setup uses it to find the earlier
install to upgrade.

The browser opens within a couple of seconds; the first start after unpacking
can take a little longer while antivirus scans the files. The app has no
window: users stop it with the **Quit** button at the top right of the web
page.

## Verification

After each build:

1. Run the installer and start the app from the Start menu.
2. Confirm that the browser opens at `http://127.0.0.1:8000`.
3. Load a JPG and generate a preview.
4. If chainage is used, load a SOSI file and confirm that it can list and select a line.
5. If polygon overlays are used, load a GeoPackage and confirm that a layer can be selected.
6. Run the installer again while the app is open, and confirm that it closes the app and finishes.

## Optional Single-File Build

Set `ONEFILE = True` in `launcher.spec` and rerun `build.ps1` to build
`dist\ImageMetadataOverlay.exe`, one file that can be shipped on its own (no
installer is built then). It
starts much slower (about 15 seconds, measured against about 1.5 seconds for
the folder build) because at every start it unpacks about 180 MB to a
temporary `_MEI…` folder in `%TEMP%`. Quitting with the **Quit** button
removes that folder; ending the exe from Task Manager usually leaves it
behind.
