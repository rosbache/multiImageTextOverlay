"""About and Help: app version/build info and the README as a user guide."""

import html
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

from image_metadata_overlay import appinfo

router = APIRouter()

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}
_cache: dict = {}   # {"mtime": float, "html": str}

_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>User guide — Image Metadata Overlay</title>
<style>
  body {{ font-family: 'Segoe UI', system-ui, sans-serif; background: #1a1a2e; color: #eaeaea;
         margin: 0; line-height: 1.55; }}
  main {{ max-width: 920px; margin: 0 auto; padding: 24px 28px 60px; }}
  .meta {{ color: #8892a4; font-size: .85rem; border-bottom: 1px solid #2a3a5c;
           padding-bottom: 10px; margin-bottom: 8px; }}
  h1, h2, h3 {{ line-height: 1.25; }}
  h2 {{ border-bottom: 1px solid #2a3a5c; padding-bottom: 4px; margin-top: 2em; }}
  a {{ color: #7fb8e0; }}
  code {{ background: #0d2137; padding: 1px 5px; border-radius: 4px; font-size: .9em; }}
  pre {{ background: #0d2137; padding: 12px 14px; border-radius: 6px; overflow-x: auto; }}
  pre code {{ padding: 0; background: none; }}
  table {{ border-collapse: collapse; margin: 1em 0; }}
  th, td {{ border: 1px solid #2a3a5c; padding: 6px 10px; text-align: left; vertical-align: top; }}
  th {{ background: #16213e; }}
  img {{ max-width: 100%; border-radius: 4px; }}
  img.screenshot {{ border: 1px solid #2a3a5c; display: block; margin: 8px 0 16px; }}
  blockquote {{ border-left: 3px solid #e94560; margin: 1em 0; padding: .2em 1em; color: #c8cfdb; }}
</style>
</head>
<body><main>
<div class="meta">{meta}</div>
{body}
</main></body>
</html>
"""


def _meta_line() -> str:
    info = appinfo.app_info()
    built = f"built {info['build_date']}" if info["build_date"] else "development version"
    return html.escape(f"Version {info['version']} · {built} · Created by {info['author']}")


@router.get("/api/app-info")
async def app_info():
    """Version, build date and author for the header."""
    return appinfo.app_info()


@router.get("/help", response_class=HTMLResponse)
async def help_page():
    """The README rendered as an HTML user guide."""
    root = appinfo.docs_root()
    if root is None:
        raise HTTPException(status_code=404, detail="The user guide is not included in this installation.")
    readme = root / "README.md"
    mtime = readme.stat().st_mtime
    if _cache.get("mtime") != mtime:
        import markdown
        body = markdown.markdown(
            readme.read_text(encoding="utf-8-sig"),
            extensions=["tables", "fenced_code", "toc", "sane_lists"],
        )
        # README pictures are relative to the repo root; screenshots get a frame
        body = body.replace('src="docs/images/', 'src="/help/docs/images/')
        body = body.replace('<img alt="Screenshot', '<img class="screenshot" alt="Screenshot')
        _cache.update(mtime=mtime, html=body)
    return HTMLResponse(_PAGE.format(meta=_meta_line(), body=_cache["html"]))


@router.get("/help/docs/images/{name}")
async def help_image(name: str):
    """Pictures referenced by the README (docs/images only)."""
    root = appinfo.docs_root()
    if root is None:
        raise HTTPException(status_code=404)
    images = (root / "docs" / "images").resolve()
    path = (images / name).resolve()
    if path.parent != images or path.suffix.lower() not in _IMAGE_SUFFIXES or not path.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(str(path))
