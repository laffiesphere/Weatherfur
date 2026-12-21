# User-facing name: Mascot (2026-12-13). The code keeps "fanart": static/mascot.js is the event page's mascot.
"""Fanart (clean round 2026-12-13): the page ``/mascot`` and its API.

The owner puts the mascot's reference sheet(s) at the top of /mascot, and
artists share what they drew. There are no accounts: whoever shares a piece
gets an **edit token**, shown once, and needs it to change their name,
links, note or picture later, or to take the piece down. The page tells
them to keep it and, if it is lost, to ask on the project's Discord; the
team can then give the piece a new token (``.../pieces/<id>/token``).

Why a token and not an account: one piece, one secret, nothing to sign up
for, and nothing about the artist kept but what they chose to show. Only a
SHA-256 hash of the token is stored. A plain hash is enough here (a slow
one like scrypt is for passwords people pick): the token is 160 random
bits, so there is nothing to guess from a list of likely ones, and the
database alone cannot be used to edit a piece.

Every new piece, and every change to a shown one, waits for the team: only
approved pieces appear in the gallery. Text is plain text, cleaned here and
drawn with textContent on the page; links must be http(s) web addresses.

Addresses
  GET  /mascot, /mascot/edit         the page (static/fanart.html)
  GET  /api/mascot                   reference sheets + approved pieces
  POST /api/mascot                   share a piece; answers with the token
  POST /api/mascot/mine              the piece of a token
  POST /api/mascot/mine/save         change it (name, links, note, picture)
  POST /api/mascot/mine/withdraw     take it down for good
  /admin/api/fanart/...              the team: references and moderation
  GET  /admin/fanart.js              the team's panel for that (app/admin_ui)
The first names, /fanart and /api/fanart/..., still answer: the pages with a
permanent redirect (links and bookmarks), the API as it is (a tab opened
before the rename still sends there).

The token always travels in a POST body, never in an address: addresses end
up in logs, histories and Referer headers.

In the admin's database (app/content.py), made here when first needed:
  fanart_refs    the reference sheets: picture, caption, place in the row
  fanart_pieces  the shared art: status (pending / approved / hidden),
                 picture, artist, links (JSON), note, the token's hash, times
The pictures are WebP in the shared ``images`` table (app/images.py, kinds
"fanart" and "fanart-ref"), served at /uploads/<id>.webp.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import ipaddress
import json
import logging
import re
import secrets
import sqlite3
import time
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlsplit, urlunsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from app import auth, content, images, ratelimit
from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(include_in_schema=False)
_admin = auth.require("admin")

STATIC = Path(__file__).resolve().parent.parent / "static"
ADMIN_UI = Path(__file__).resolve().parent / "admin_ui"

# ---------------------------------------------------------------- limits

#: The largest artwork file taken. The browser sends it as base64 inside
#: JSON (no form parser needed), which makes the request a third bigger.
MAX_UPLOAD = 20 * 1024 * 1024
MAX_BODY = MAX_UPLOAD * 4 // 3 + 64 * 1024
#: A request that carries only a token, or only text.
SMALL_BODY = 16 * 1024
MAX_ARTIST = 60
MAX_NOTE = 300
MAX_LINKS = 5
MAX_LINK = 300
MAX_CAPTION = 200
#: Pieces waiting for the team at most: past that, new ones wait outside, so
#: a flood cannot fill the disk before anyone looks.
MAX_WAITING = 300
#: What is decoded at all: plain pictures. No SVG (a picture that is code),
#: and none of Pillow's rarer readers (TIFF, PSD, ICO, ...).
FORMATS = ("JPEG", "PNG", "WEBP", "GIF")
STATUSES = ("pending", "approved", "hidden")

#: Shares per address and hour. A con's Wi-Fi is one address for everyone,
#: and nobody shares a dozen pieces an hour.
submit_limiter = ratelimit.SlidingWindowLimiter(12, window=3600)
#: Requests with a token per address and ten minutes, right or wrong. An
#: artist opening, saving and swapping the picture needs a handful.
token_limiter = ratelimit.SlidingWindowLimiter(20, window=600)

# ---------------------------------------------------------------- tables

SCHEMA = """
CREATE TABLE IF NOT EXISTS fanart_refs (
    id TEXT PRIMARY KEY, image TEXT NOT NULL, caption TEXT NOT NULL DEFAULT '',
    position INTEGER NOT NULL, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS fanart_pieces (
    id TEXT PRIMARY KEY, status TEXT NOT NULL DEFAULT 'pending',
    image TEXT NOT NULL, artist TEXT NOT NULL, links TEXT NOT NULL DEFAULT '[]',
    note TEXT NOT NULL DEFAULT '', token_hash TEXT NOT NULL UNIQUE,
    consent_at REAL NOT NULL, created REAL NOT NULL, updated REAL NOT NULL,
    approved_at REAL
);
CREATE INDEX IF NOT EXISTS fanart_pieces_status ON fanart_pieces (status, approved_at);
"""

_ready: Dict[str, Any] = {"db": None}


def _db() -> sqlite3.Connection:
    """The admin's database, with this module's tables in it. Call with
    ``content._lock`` held: one database, one lock (as app/federation.py)."""
    db = content._db()  # noqa: SLF001
    if _ready["db"] is not db:
        db.executescript(SCHEMA)
        _ready["db"] = db
    return db


class FanartError(ValueError):
    """Something the artist can fix. ``code`` names the field, so the page
    can mark it and say it in the reader's language."""

    def __init__(self, code: str, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.code = code
        self.status = status


def _refuse(error: FanartError) -> HTTPException:
    return HTTPException(status_code=error.status, detail={"code": error.code, "message": str(error)})


# ---------------------------------------------------------------- tokens


def new_token() -> str:
    """160 random bits as 32 letters and digits, in groups of four.

    Base32 (A-Z, 2-7) has no 0, 1 or 8, so it reads back without mixing up
    O and 0 or I and 1 when someone types it from a note."""
    text = base64.b32encode(secrets.token_bytes(20)).decode("ascii")
    return "-".join(text[i : i + 4] for i in range(0, len(text), 4))


def token_hash(token: str) -> Optional[str]:
    """The stored form of a token, or None when it cannot be one.

    Dashes, spaces and case do not matter, and the digits people type for
    the letters they look like are read as those letters."""
    plain = token.upper().translate(str.maketrans("018", "OIB"))
    plain = re.sub(r"[^A-Z2-7]", "", plain)
    if len(plain) != 32:
        return None
    return hashlib.sha256(plain.encode("ascii")).hexdigest()


# ---------------------------------------------------------------- text


#: Characters that never belong in a name or a note: control characters,
#: zero-width spaces and the direction marks that can make a name read
#: backwards. The joiners inside emoji (U+200C, U+200D) stay.
_INVISIBLE = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b\u200e\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]")


def plain(text: str, *, lines: bool = False) -> str:
    """Text as plain text: invisible characters gone, spaces tidied. With
    ``lines`` it keeps its line breaks (at most one empty line in a row)."""
    text = unicodedata.normalize("NFC", text or "").replace("\r\n", "\n").replace("\r", "\n")
    text = _INVISIBLE.sub("", text)
    if not lines:
        return " ".join(text.split())
    text = "\n".join(" ".join(line.split()) for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def clean_artist(text: str) -> str:
    name = plain(text)
    if not name:
        raise FanartError("artist", "Add your artist name.")
    if len(name) > MAX_ARTIST:
        raise FanartError("artist", f"The name is at most {MAX_ARTIST} characters.")
    return name


def clean_note(text: str) -> str:
    note = plain(text, lines=True)
    if len(note) > MAX_NOTE:
        raise FanartError("note", f"The note is at most {MAX_NOTE} characters.")
    return note


# ---------------------------------------------------------------- links

_LABEL = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")
#: Characters a real profile address never needs unencoded; quotes and
#: angle brackets are what an attack on a page would.
_NOT_IN_LINKS = re.compile(r"[\s\x00-\x1f\x7f<>\"'`\\]")


def _is_address(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return False
    return True


def clean_link(text: str) -> str:
    """A social link as a safe web address, or FanartError.

    "bsky.app/profile/you" gets its https:// added. Only http and https
    pass: "javascript:", "data:" and "mailto:" do not, and neither does an
    address with a user name in front of the host ("https://x.com@evil.example"
    leads to evil.example). The host must be a real name with a dot, not a
    bare IP address; a non-Latin host is kept in its xn-- form, as browsers
    show a doubtful one, so a look-alike cannot pass for a known site."""
    link = (text or "").strip()
    if len(link) > MAX_LINK:
        raise FanartError("links", f"A link is at most {MAX_LINK} characters.")
    if _NOT_IN_LINKS.search(link):
        raise FanartError("links", "A link has no spaces or quotes in it.")
    if "://" not in link:
        link = f"https://{link}"
    try:
        parts = urlsplit(link)
        port = parts.port  # raises on "javascript:alert(1)" made into a host
        host = (parts.hostname or "").rstrip(".")
    except ValueError as exc:
        raise FanartError("links", "That is not a web address.") from exc
    if parts.scheme.lower() not in ("http", "https"):
        raise FanartError("links", "Links start with https:// or http://.")
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise FanartError("links", "That is not a web address.")
    if _is_address(host):
        raise FanartError("links", "Use the site's name, not a number address.")
    try:
        host = host.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise FanartError("links", "That is not a web address.") from exc
    labels = host.split(".")
    if len(labels) < 2 or not all(_LABEL.match(label) for label in labels) or labels[-1].isdigit():
        raise FanartError("links", "That is not a web address.")
    netloc = host if port is None else f"{host}:{port}"
    return urlunsplit((parts.scheme.lower(), netloc, parts.path, parts.query, parts.fragment))


def clean_links(items: List[str]) -> List[str]:
    """Up to MAX_LINKS links, empty ones dropped, each once."""
    out: List[str] = []
    for item in items:
        if not (item or "").strip():
            continue
        link = clean_link(item)
        if link not in out:
            out.append(link)
    if len(out) > MAX_LINKS:
        raise FanartError("links", f"At most {MAX_LINKS} links.")
    return out


def domain(link: str) -> str:
    """What the page shows for a link: its host, without the "www."."""
    host = urlsplit(link).hostname or ""
    return host[4:] if host.startswith("www.") else host


def _links_view(raw: str) -> List[Dict[str, str]]:
    try:
        links = json.loads(raw or "[]")
    except ValueError:
        links = []
    return [{"url": link, "domain": domain(link)} for link in links if isinstance(link, str)]


# ---------------------------------------------------------------- pictures


def picture_bytes(text: str) -> bytes:
    """The file in a submission: the browser sends it as a data URL
    ("data:image/png;base64,...") or as bare base64."""
    if text.startswith("data:"):
        head, _, text = text.partition(",")
        if ";base64" not in head:
            raise FanartError("image", "Send the picture as base64.")
        if "svg" in head.lower():
            raise FanartError("image-type", "SVG pictures are not taken: use PNG, JPEG, WebP or GIF.")
    try:
        data = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise FanartError("image", "The picture did not arrive whole. Try again.") from exc
    if not data:
        raise FanartError("image", "Add a picture of your art.")
    if len(data) > MAX_UPLOAD:
        raise FanartError("image-big", f"The picture is at most {MAX_UPLOAD // (1024 * 1024)} MB.", 413)
    return data


def store_picture(data: bytes, kind: str, name: str) -> Dict[str, Any]:
    """Re-encoded as WebP (EXIF and all, gone), kept, and where it is."""
    try:
        return images.store(data, kind, name[:120], formats=FORMATS)
    except images.ImageError as exc:
        message = str(exc)
        # images.too_small() words a picture below MIN_SIZE this way.
        code = "image-small" if "needs at least" in message else "image"
        raise FanartError(code, message) from exc


def _drop_picture(db: sqlite3.Connection, image_id: str) -> None:
    """Delete a fanart picture nothing uses any more. Only the kinds made
    here: the same file uploaded as an event's logo stays."""
    used = db.execute(
        "SELECT 1 FROM fanart_pieces WHERE image = ? UNION ALL SELECT 1 FROM fanart_refs WHERE image = ? LIMIT 1",
        (image_id, image_id),
    ).fetchone()
    if not used:
        db.execute("DELETE FROM images WHERE id = ? AND kind IN ('fanart', 'fanart-ref')", (image_id,))


# ---------------------------------------------------------------- the pieces

PIECE_COLUMNS = (
    "p.id, p.status, p.image, p.artist, p.links, p.note, p.created, p.updated, p.approved_at, "
    "COALESCE(i.width, 0), COALESCE(i.height, 0)"
)
PIECE_FROM = "FROM fanart_pieces p LEFT JOIN images i ON i.id = p.image"


def _piece(row: Tuple[Any, ...]) -> Dict[str, Any]:
    """A row as everyone may see it, plus the fields only the artist and the
    team get (``_public`` drops those)."""
    piece_id, status, image, artist, links, note, created, updated, approved_at, width, height = row
    return {
        "id": piece_id,
        "status": status,
        "url": f"/uploads/{image}.webp",
        "width": width,
        "height": height,
        "artist": artist,
        "links": _links_view(links),
        "note": note,
        "created": created,
        "updated": updated,
        "approved_at": approved_at,
    }


def _public(piece: Dict[str, Any]) -> Dict[str, Any]:
    keep = ("id", "url", "width", "height", "artist", "links", "note")
    return {key: piece[key] for key in keep}


def gallery(limit: int = 500) -> List[Dict[str, Any]]:
    """Approved pieces, the newest approval first."""
    with content._lock:  # noqa: SLF001
        rows = _db().execute(
            f"SELECT {PIECE_COLUMNS} {PIECE_FROM} WHERE p.status = 'approved' "  # noqa: S608 - fixed text
            "ORDER BY p.approved_at DESC, p.created DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [_public(_piece(row)) for row in rows]


def all_pieces(limit: int = 1000) -> List[Dict[str, Any]]:
    """Every piece, for the team, the newest first."""
    with content._lock:  # noqa: SLF001
        rows = _db().execute(
            f"SELECT {PIECE_COLUMNS} {PIECE_FROM} ORDER BY p.created DESC LIMIT ?", (limit,)  # noqa: S608
        ).fetchall()
    return [_piece(row) for row in rows]


def get_piece(piece_id: str) -> Optional[Dict[str, Any]]:
    with content._lock:  # noqa: SLF001
        row = _db().execute(f"SELECT {PIECE_COLUMNS} {PIECE_FROM} WHERE p.id = ?", (piece_id,)).fetchone()  # noqa: S608
    return _piece(row) if row else None


def piece_by_token(token: str) -> Optional[Dict[str, Any]]:
    hashed = token_hash(token)
    if hashed is None:
        return None
    with content._lock:  # noqa: SLF001
        row = _db().execute(
            f"SELECT {PIECE_COLUMNS} {PIECE_FROM} WHERE p.token_hash = ?", (hashed,)  # noqa: S608
        ).fetchone()
    return _piece(row) if row else None


def waiting() -> int:
    with content._lock:  # noqa: SLF001
        return _db().execute("SELECT COUNT(*) FROM fanart_pieces WHERE status = 'pending'").fetchone()[0]


def add_piece(image_id: str, artist: str, links: List[str], note: str) -> Tuple[Dict[str, Any], str]:
    """A new piece, waiting for the team, and its token (the only time the
    token exists outside the artist's hands)."""
    token = new_token()
    piece_id = secrets.token_hex(8)
    now = time.time()
    with content._lock:  # noqa: SLF001
        db = _db()
        with db:
            db.execute(
                "INSERT INTO fanart_pieces (id, status, image, artist, links, note, token_hash, consent_at, created, updated) "
                "VALUES (?, 'pending', ?, ?, ?, ?, ?, ?, ?, ?)",
                (piece_id, image_id, artist, json.dumps(links), note, token_hash(token), now, now, now),
            )
    return get_piece(piece_id), token  # type: ignore[return-value]


def change_piece(
    piece_id: str, artist: str, links: List[str], note: str, image_id: Optional[str] = None
) -> Dict[str, Any]:
    """The artist's own change. A piece already shown goes back to the team
    first: otherwise a token would be a way round the check."""
    with content._lock:  # noqa: SLF001
        db = _db()
        old = db.execute("SELECT image, status FROM fanart_pieces WHERE id = ?", (piece_id,)).fetchone()
        if not old:
            raise FanartError("token", "This piece is gone.", 404)
        status = "pending" if old[1] == "approved" else old[1]
        with db:
            db.execute(
                "UPDATE fanart_pieces SET artist = ?, links = ?, note = ?, image = ?, status = ?, updated = ? WHERE id = ?",
                (artist, json.dumps(links), note, image_id or old[0], status, time.time(), piece_id),
            )
            if image_id and image_id != old[0]:
                _drop_picture(db, old[0])
    return get_piece(piece_id)  # type: ignore[return-value]


def set_status(piece_id: str, status: str) -> Optional[Dict[str, Any]]:
    if status not in STATUSES:
        raise ValueError(status)
    with content._lock:  # noqa: SLF001
        db = _db()
        with db:
            if status == "approved":
                # Approved again after a change: it moves to the front.
                cursor = db.execute(
                    "UPDATE fanart_pieces SET status = ?, approved_at = ? WHERE id = ?", (status, time.time(), piece_id)
                )
            else:
                cursor = db.execute("UPDATE fanart_pieces SET status = ? WHERE id = ?", (status, piece_id))
    return get_piece(piece_id) if cursor.rowcount else None


def delete_piece(piece_id: str) -> bool:
    with content._lock:  # noqa: SLF001
        db = _db()
        row = db.execute("SELECT image FROM fanart_pieces WHERE id = ?", (piece_id,)).fetchone()
        if not row:
            return False
        with db:
            db.execute("DELETE FROM fanart_pieces WHERE id = ?", (piece_id,))
            _drop_picture(db, row[0])
    return True


def renew_token(piece_id: str) -> Optional[str]:
    """A new token for a piece whose artist lost theirs (they asked on
    Discord); the old one stops working."""
    token = new_token()
    with content._lock:  # noqa: SLF001
        db = _db()
        with db:
            cursor = db.execute("UPDATE fanart_pieces SET token_hash = ? WHERE id = ?", (token_hash(token), piece_id))
    return token if cursor.rowcount else None


# ---------------------------------------------------------------- the reference sheets


def references() -> List[Dict[str, Any]]:
    with content._lock:  # noqa: SLF001
        rows = _db().execute(
            "SELECT r.id, r.image, r.caption, COALESCE(i.width, 0), COALESCE(i.height, 0) "
            "FROM fanart_refs r LEFT JOIN images i ON i.id = r.image ORDER BY r.position, r.created"
        ).fetchall()
    return [
        {"id": ref_id, "url": f"/uploads/{image}.webp", "caption": caption, "width": width, "height": height}
        for ref_id, image, caption, width, height in rows
    ]


def add_reference(image_id: str, caption: str) -> Dict[str, Any]:
    ref_id = secrets.token_hex(6)
    with content._lock:  # noqa: SLF001
        db = _db()
        with db:
            last = db.execute("SELECT MAX(position) FROM fanart_refs").fetchone()[0]
            db.execute(
                "INSERT INTO fanart_refs VALUES (?, ?, ?, ?, ?)",
                (ref_id, image_id, caption, (last if last is not None else -1) + 1, time.time()),
            )
    return next(r for r in references() if r["id"] == ref_id)


def caption_reference(ref_id: str, caption: str) -> bool:
    with content._lock:  # noqa: SLF001
        db = _db()
        with db:
            cursor = db.execute("UPDATE fanart_refs SET caption = ? WHERE id = ?", (caption, ref_id))
    return cursor.rowcount > 0


def order_references(ids: List[str]) -> None:
    """The sheets in this order; any not named keep theirs, after these."""
    with content._lock:  # noqa: SLF001
        db = _db()
        current = [r[0] for r in db.execute("SELECT id FROM fanart_refs ORDER BY position, created").fetchall()]
        wanted = [i for i in ids if i in current] + [i for i in current if i not in ids]
        with db:
            for position, ref_id in enumerate(wanted):
                db.execute("UPDATE fanart_refs SET position = ? WHERE id = ?", (position, ref_id))


def delete_reference(ref_id: str) -> bool:
    with content._lock:  # noqa: SLF001
        db = _db()
        row = db.execute("SELECT image FROM fanart_refs WHERE id = ?", (ref_id,)).fetchone()
        if not row:
            return False
        with db:
            db.execute("DELETE FROM fanart_refs WHERE id = ?", (ref_id,))
            _drop_picture(db, row[0])
    return True


# ---------------------------------------------------------------- requests


def _no_store(payload: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(payload, status_code=status, headers={"Cache-Control": "no-store"})


def _own_page(request: Request) -> None:
    """Writes come from the site's own page: it sends this header, and a
    form on another site cannot (the same rule as app/auth.py's)."""
    if request.headers.get("x-fw-request") != "1":
        raise HTTPException(status_code=403, detail="Send this from the mascot page")


def _limit(limiter: ratelimit.SlidingWindowLimiter, request: Request) -> None:
    allowed, _, retry = limiter.check(ratelimit.client_key(request))
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail={"code": "rate", "message": f"Too many tries. Wait {retry // 60 + 1} minutes."},
            headers={"Retry-After": str(retry)},
        )


async def _read_json(request: Request, limit: int) -> Dict[str, Any]:
    """The body as JSON, refused as soon as it passes ``limit`` bytes: read
    in pieces, so an endless upload is cut off rather than kept in memory."""
    too_big = FanartError("image-big", f"The picture is at most {MAX_UPLOAD // (1024 * 1024)} MB.", 413)
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        raise _refuse(too_big)
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise _refuse(too_big)
    try:
        data = json.loads(bytes(body) or b"{}")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"code": "form", "message": "Not JSON"}) from exc
    if not isinstance(data, dict):
        raise HTTPException(status_code=422, detail={"code": "form", "message": "Not a JSON object"})
    return data


def _model(model: type, data: Dict[str, Any]) -> Any:
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        first = exc.errors()[0] if exc.errors() else {}
        field = str((first.get("loc") or ["form"])[0])
        raise HTTPException(
            status_code=422, detail={"code": field, "message": f"{field}: {first.get('msg', 'not valid')}"}
        ) from exc


class Details(BaseModel):
    """What an artist says about their piece. Lengths here are loose upper
    bounds for the shape; the real limits are checked on the cleaned text."""

    model_config = ConfigDict(extra="ignore")
    artist: str = Field(default="", max_length=400)
    links: List[str] = Field(default_factory=list, max_length=20)
    note: str = Field(default="", max_length=3000)


class Submission(Details):
    consent: bool = False
    image: str = Field(default="", max_length=MAX_BODY)


class TokenOnly(BaseModel):
    model_config = ConfigDict(extra="ignore")
    token: str = Field(min_length=1, max_length=200)


class Change(Details):
    token: str = Field(min_length=1, max_length=200)
    image: Optional[str] = Field(default=None, max_length=MAX_BODY)


def _cleaned(form: Details) -> Tuple[str, List[str], str]:
    return clean_artist(form.artist), clean_links(form.links), clean_note(form.note)


# ---------------------------------------------------------------- the page


@router.get("/mascot")
@router.get("/mascot/edit")
def page() -> FileResponse:
    """One page for both: static/fanart.js reads the address."""
    return FileResponse(STATIC / "fanart.html", headers={"Cache-Control": "no-cache, must-revalidate"})


@router.get("/fanart")
@router.get("/fanart/edit")
def old_page(request: Request) -> RedirectResponse:
    """The page's first address, before the owner named it Mascot: links and
    bookmarks to it keep working. 301, as the move is for good."""
    target = request.url.path.replace("/fanart", "/mascot", 1)
    query = request.url.query
    return RedirectResponse(f"{target}?{query}" if query else target, status_code=301)


@router.get("/api/mascot")
@router.get("/api/fanart")
def public_gallery() -> JSONResponse:
    """The reference sheets and the approved pieces, plus what the form
    needs to check a file before sending it."""
    try:
        payload = {"refs": references(), "pieces": gallery()}
    except (content.ContentError, sqlite3.Error) as exc:
        logger.error("Fanart unavailable: %s", exc)
        raise HTTPException(status_code=503, detail="The gallery is not available right now") from exc
    payload.update(
        {
            "discord_url": settings.site.discord_url,
            "limits": {
                "bytes": MAX_UPLOAD,
                "min_px": images.MIN_SIZE["fanart"][0],
                "links": MAX_LINKS,
                "artist": MAX_ARTIST,
                "note": MAX_NOTE,
            },
        }
    )
    return JSONResponse(payload, headers={"Cache-Control": "public, max-age=60"})


@router.post("/api/mascot", status_code=201)
@router.post("/api/fanart", status_code=201)
async def submit(request: Request) -> Response:
    """Share a piece. The answer carries its edit token, this once."""
    _own_page(request)
    _limit(submit_limiter, request)
    form: Submission = _model(Submission, await _read_json(request, MAX_BODY))
    try:
        artist, links, note = _cleaned(form)
        if not form.consent:
            raise FanartError("consent", "Tick the box to say you made this and we may show it.")
        if waiting() >= MAX_WAITING:
            raise FanartError("busy", "Lots of art is waiting for a check. Try again in a day or two.", 503)
        data = picture_bytes(form.image)
        stored = await run_in_threadpool(store_picture, data, "fanart", f"fanart: {artist}")
        piece, token = add_piece(stored["id"], artist, links, note)
    except FanartError as exc:
        raise _refuse(exc) from exc
    except (content.ContentError, sqlite3.Error) as exc:
        logger.error("Could not keep a fanart piece: %s", exc)
        raise HTTPException(status_code=503, detail="Could not save this right now") from exc
    logger.info("Fanart %s shared, waiting for a check", piece["id"])
    return _no_store({"token": token, "piece": piece}, status=201)


async def _owned(request: Request, limit: int, model: type) -> Tuple[Any, Dict[str, Any]]:
    """The request's form and the piece its token belongs to. Every try
    counts towards the token limit, right or wrong."""
    _own_page(request)
    _limit(token_limiter, request)
    form = _model(model, await _read_json(request, limit))
    piece = piece_by_token(form.token)
    if piece is None:
        raise HTTPException(
            status_code=403, detail={"code": "token", "message": "That token does not belong to any piece."}
        )
    return form, piece


@router.post("/api/mascot/mine")
@router.post("/api/fanart/mine")
async def open_mine(request: Request) -> Response:
    _form, piece = await _owned(request, SMALL_BODY, TokenOnly)
    return _no_store({"piece": piece})


@router.post("/api/mascot/mine/save")
@router.post("/api/fanart/mine/save")
async def save_mine(request: Request) -> Response:
    form, piece = await _owned(request, MAX_BODY, Change)
    try:
        artist, links, note = _cleaned(form)
        image_id = None
        if form.image:
            stored = await run_in_threadpool(store_picture, picture_bytes(form.image), "fanart", f"fanart: {artist}")
            image_id = stored["id"]
        changed = change_piece(piece["id"], artist, links, note, image_id)
    except FanartError as exc:
        raise _refuse(exc) from exc
    logger.info("Fanart %s changed by its artist (%s)", piece["id"], changed["status"])
    return _no_store({"piece": changed})


@router.post("/api/mascot/mine/withdraw")
@router.post("/api/fanart/mine/withdraw")
async def withdraw_mine(request: Request) -> Response:
    _form, piece = await _owned(request, SMALL_BODY, TokenOnly)
    delete_piece(piece["id"])
    logger.info("Fanart %s withdrawn by its artist", piece["id"])
    return _no_store({"withdrawn": True})


# ---------------------------------------------------------------- the team
#
# Under /admin/api, so the admin's cookie (path /admin) comes along and the
# home-network rule of app/auth.py applies, as for the rest of the admin.

PIECE_ID = r"^[0-9a-f]{16}$"
REF_ID = r"^[0-9a-f]{12}$"


@router.get("/admin/fanart.js")
def staff_script(request: Request) -> Response:
    """The team's panel (app/admin_ui/fanart.js), for the admin page to load."""
    if not auth.admin_reachable(request):
        raise HTTPException(status_code=404, detail="Not Found")
    return FileResponse(ADMIN_UI / "fanart.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})


@router.get("/admin/api/fanart")
def staff_overview(_role: str = Depends(_admin)) -> Response:
    pieces = all_pieces()
    counts = {status: sum(1 for p in pieces if p["status"] == status) for status in STATUSES}
    return _no_store({"refs": references(), "pieces": pieces, "counts": counts})


@router.post("/admin/api/fanart/refs", status_code=201)
async def staff_add_reference(
    request: Request, caption: str = Query("", max_length=MAX_CAPTION * 2), _role: str = Depends(_admin)
) -> Response:
    """A reference sheet, as the request body (the file itself, as the
    admin's other uploads), with an optional caption."""
    length = request.headers.get("content-length", "")
    if length.isdigit() and int(length) > images.MAX_BYTES:
        raise HTTPException(status_code=413, detail=f"At most {images.MAX_BYTES // (1024 * 1024)} MB")
    data = await request.body()
    try:
        stored = await run_in_threadpool(images.store, data, "fanart-ref", "fanart reference")
    except images.ImageError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    ref = add_reference(stored["id"], plain(caption)[:MAX_CAPTION])
    logger.info("Fanart reference %s added", ref["id"])
    return _no_store(ref, status=201)


class Caption(BaseModel):
    caption: str = Field(default="", max_length=MAX_CAPTION * 2)


@router.put("/admin/api/fanart/refs/{ref_id}")
def staff_caption(ref_id: str, body: Caption, _role: str = Depends(_admin)) -> Response:
    if not re.match(REF_ID, ref_id) or not caption_reference(ref_id, plain(body.caption)[:MAX_CAPTION]):
        raise HTTPException(status_code=404, detail="No such reference")
    return _no_store({"refs": references()})


class Order(BaseModel):
    order: List[str] = Field(max_length=200)


@router.put("/admin/api/fanart/refs")
def staff_order(body: Order, _role: str = Depends(_admin)) -> Response:
    order_references(body.order)
    return _no_store({"refs": references()})


@router.delete("/admin/api/fanart/refs/{ref_id}")
def staff_delete_reference(ref_id: str, _role: str = Depends(_admin)) -> Response:
    if not re.match(REF_ID, ref_id) or not delete_reference(ref_id):
        raise HTTPException(status_code=404, detail="No such reference")
    return _no_store({"refs": references()})


def _known(piece_id: str) -> None:
    if not re.match(PIECE_ID, piece_id) or get_piece(piece_id) is None:
        raise HTTPException(status_code=404, detail="No such piece")


@router.post("/admin/api/fanart/pieces/{piece_id}/approve")
def staff_approve(piece_id: str, _role: str = Depends(_admin)) -> Response:
    _known(piece_id)
    return _no_store({"piece": set_status(piece_id, "approved")})


@router.post("/admin/api/fanart/pieces/{piece_id}/hide")
def staff_hide(piece_id: str, _role: str = Depends(_admin)) -> Response:
    _known(piece_id)
    return _no_store({"piece": set_status(piece_id, "hidden")})


@router.post("/admin/api/fanart/pieces/{piece_id}/token")
def staff_new_token(piece_id: str, _role: str = Depends(_admin)) -> Response:
    """For an artist who lost their token and asked on Discord: a new one,
    shown here once, to pass on to them privately."""
    _known(piece_id)
    return _no_store({"token": renew_token(piece_id)})


@router.delete("/admin/api/fanart/pieces/{piece_id}")
def staff_delete(piece_id: str, _role: str = Depends(_admin)) -> Response:
    _known(piece_id)
    delete_piece(piece_id)
    return _no_store({"deleted": piece_id})
