"""The pages' own scripts and styles, each under an address that changes
with its content: ``/furcards.js`` goes out as ``/furcards.js?v=<hash>``.

The files ask browsers to check back every time (``no-cache``), but a CDN in
front may say otherwise: with Cloudflare's default "Browser Cache TTL" they
reach the visitor as ``max-age=14400``, and after a release a returning
browser drew the new page with four hours old scripts (2026-12-26, the
furcaster cards). A new address is never in anyone's cache, whatever sits in
between. The HTML in static/ keeps the plain addresses; ``page()`` adds the
version as it sends one.
"""

import hashlib
import re
from pathlib import Path
from typing import Dict, Mapping, Optional, Tuple

from fastapi.responses import HTMLResponse

_APP = Path(__file__).resolve().parent
STATIC_DIR = _APP.parent / "static"
#: The admin's files are not in static/ (app/routes/pages.py, ADMIN_ASSETS).
ADMIN_DIR = _APP / "admin_ui"

#: A script or style of ours that carries no version yet.
_LINK = re.compile(r'\b(src|href)="(/(?!/)[^"?#\s]+\.(?:js|css))"')

#: file -> (its mtime and size, its version), so a file is read once.
_known: Dict[Path, Tuple[Tuple[int, int], str]] = {}


def file_version(path: Path) -> Optional[str]:
    try:
        stat = path.stat()
        seen = (stat.st_mtime_ns, stat.st_size)
        known = _known.get(path)
        if known is None or known[0] != seen:
            known = (seen, hashlib.sha256(path.read_bytes()).hexdigest()[:10])
            _known[path] = known
        return known[1]
    except OSError:
        return None


def _link(match: "re.Match[str]") -> str:
    attribute, address = match.groups()
    if ".." in address:
        return match.group(0)
    if address.startswith("/admin/"):
        path = ADMIN_DIR / address[len("/admin/"):]
    else:
        path = STATIC_DIR / address[1:]
    version = file_version(path)
    return f'{attribute}="{address}?v={version}"' if version else match.group(0)


def stamp(html: str) -> str:
    """The page with the current version on every script and style of ours."""
    return _LINK.sub(_link, html)


def page(path: Path, status_code: int = 200, headers: Optional[Mapping[str, str]] = None) -> HTMLResponse:
    return HTMLResponse(stamp(path.read_text(encoding="utf-8")), status_code=status_code, headers=dict(headers or {}))
