@echo off
cd /d "%~dp0"

where uv >nul 2>nul
if errorlevel 1 (
    echo uv not found. Install it with: winget install astral-sh.uv
    pause
    exit /b 1
)

echo Starting Image Metadata Overlay web UI...
echo Open http://localhost:8000 in your browser
echo Press Ctrl+C or the Quit button in the page to stop the server
echo.

REM uv run installs/updates the environment from uv.lock before starting
uv run uvicorn image_metadata_overlay.web.app:app --host 127.0.0.1 --port 8000

pause
