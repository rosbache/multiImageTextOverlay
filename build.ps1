$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Virtual environment not found at .venv. Create it and install dependencies before building."
}

& $python -m pip install -e .
& $python -m pip install "PyInstaller>=6.20,<7"

Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue
& $python -m PyInstaller --noconfirm --clean launcher.spec

$onefile = Join-Path $PSScriptRoot "dist\ImageMetadataOverlay.exe"
if (Test-Path $onefile) {
    Write-Host "Build complete: $onefile"
} else {
    Write-Host "Build complete: $PSScriptRoot\dist\ImageMetadataOverlay\ImageMetadataOverlay.exe"
}