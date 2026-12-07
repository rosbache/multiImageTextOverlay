"""Resource path resolution for bundled assets.

Assets (templates, fonts, SOSI data) are real files on disk in every supported
deployment mode, so plain __file__-relative resolution is used:

- Dev / pip install: assets live next to this module inside the package.
- PyInstaller (frozen): assets are collected into
  ``_MEIPASS/image_metadata_overlay/assets`` by launcher.spec.
"""

import sys
from pathlib import Path

_PACKAGE_NAME = "image_metadata_overlay"
_ASSETS_DIR_NAME = "assets"


def assets_dir() -> Path:
    """Absolute path to the bundled assets directory."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / _PACKAGE_NAME / _ASSETS_DIR_NAME
    return Path(__file__).resolve().parent / _ASSETS_DIR_NAME


def resource_path(*parts: str) -> Path:
    """Resolve a path inside the assets directory (may not exist)."""
    return assets_dir().joinpath(*parts)


def resolve_font(font_path: str) -> str:
    """Resolve a font path to a real file.

    Relative paths (e.g. the web UI's ``fonts/arial.ttf`` contract) are looked
    up inside the assets directory. Absolute paths are returned unchanged.
    If nothing matches, the input is returned as-is so the caller's fallback
    logic (system fonts) can take over.
    """
    p = Path(font_path)
    if p.is_absolute():
        return str(p)
    candidate = assets_dir() / font_path
    if candidate.is_file():
        return str(candidate)
    return font_path


def user_pictures_dir() -> Path:
    """The current user's Pictures folder.

    On Windows this asks the shell for the Pictures known folder, so a folder
    redirected to OneDrive is found too. Falls back to ``~/Pictures``, then the
    home directory.
    """
    if sys.platform == "win32":
        try:
            import ctypes
            import uuid
            from ctypes import wintypes

            class _GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                            ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

            raw = uuid.UUID("33E28130-4E1E-4676-835A-98395C3BC3BB").bytes_le  # FOLDERID_Pictures
            guid = _GUID.from_buffer_copy(raw)
            buf = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(
                    ctypes.byref(guid), 0, None, ctypes.byref(buf)) == 0:
                try:
                    p = Path(buf.value)
                finally:
                    ctypes.windll.ole32.CoTaskMemFree(buf)
                if p.is_dir():
                    return p
        except Exception:
            pass
    p = Path.home() / "Pictures"
    return p if p.is_dir() else Path.home()
