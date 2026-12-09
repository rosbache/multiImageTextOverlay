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
    exit 0
}
Write-Host "Build complete: $PSScriptRoot\dist\ImageMetadataOverlay\ImageMetadataOverlay.exe"

# Package the folder build as a setup exe, if Inno Setup 6 is installed
$iscc = (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source
if (-not $iscc) {
    $iscc = @(
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
    ) | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $iscc) {
    Write-Host "Inno Setup 6 not found, so no installer was built. Install it with: winget install JRSoftware.InnoSetup"
    exit 0
}

# Single source of truth for the version: __version__ in the package
$version = (Select-String -Path src\image_metadata_overlay\__init__.py -Pattern '^__version__\s*=\s*"([^"]+)"').Matches[0].Groups[1].Value
if (-not $version) { throw "Could not read __version__ from src\image_metadata_overlay\__init__.py" }
& $iscc /Q "/DAppVersion=$version" installer.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup build failed." }
Write-Host "Installer complete: $PSScriptRoot\dist\ImageMetadataOverlay-Setup-$version.exe"
