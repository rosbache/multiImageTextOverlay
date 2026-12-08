$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw "uv not found. Install it with: winget install astral-sh.uv"
}

# Install exactly the versions in uv.lock (app + dev group with PyInstaller)
uv sync --locked
if ($LASTEXITCODE -ne 0) { throw "uv sync failed. If uv.lock is out of date, run 'uv lock' first." }

Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue
uv run --locked pyinstaller --noconfirm --clean launcher.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

$onefile = Join-Path $PSScriptRoot "dist\ImageMetadataOverlay.exe"
if (Test-Path $onefile) {
    Write-Host "Build complete: $onefile"
} else {
    Write-Host "Build complete: $PSScriptRoot\dist\ImageMetadataOverlay\ImageMetadataOverlay.exe"
}
