"""One message to everybody on the site: the broadcast (2026-12-21).

"Maintenance on Tuesday night, expect reduced availability." "Critical
security update, please update as soon as possible." One message at a time
(a second one replaces the first), written in the admin's Broadcast section,
kept in the admin database's ``meta`` table (``KEY``, JSON, like
app/switches.py).

**Two audiences**, either or both:

* ``visitors``: a thin banner under the top bar of every public page and on
  the info kiosk, read from ``/api/broadcast`` (static/broadcast.js).
* ``operators``: only a hub can address these. ``/api/v1/broadcast/operators``
  carries the message; an instance that is not the hub reads it, with the
  hardened fetcher (app/hub/federation.py), cached 6 hours (a failed read tried
  again after one hour, the last good one kept 3 days, as app/hub/verify.py), and
  shows it **only** at the top of its own admin, never to its visitors.

**Time.** ``show_from`` (empty: at once) and ``end`` (empty: until cleared)
say when the message is up. ``start`` and ``end`` together are a planned
window the visitor is told about in their own time zone ("Planned
maintenance on Tue 22 Dec from 02:00 to 04:00"). The admin types times in the
site's time zone (``location.timezone``); they are kept as UTC.

**Trust.** The text is plain text, always inserted as text, length-limited
here and again by whoever reads it. What an instance reads from the hub is
checked field by field (``clean_remote``): level from a fixed list, https
links only, control characters out, lengths cut.

**Who may manage it.** /admin/api/broadcast: on a hub only straight from the
home network (auth.from_home: a private address, no proxy header), whatever
``admin.lan_only`` says, because the hub's internal view never goes public;
on any other instance like the rest of the admin (auth.admin_reachable).
Always logged in as the admin, writes from the page's own origin.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional, Tuple
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import auth, content, discord
from app.hub import hublink
from app.config import settings

logger = logging.getLogger(__name__)

KEY = "site.broadcast"
LEVELS = ("info", "maintenance", "critical")
MAX_TITLE = 120
MAX_TEXT = 600
MAX_VERSION = 40
MAX_LINK = 300
MAX_REMOTE_ANSWER = 16 * 1024
#: Seconds the stored message is trusted when read (the page endpoint is hit
#: by every page view); a save or a clear drops it at once.
RELOAD_S = 10.0

#: An instance asking the hub, as app/hub/verify.py does.
HUB_TTL_S = 6 * 3600
HUB_RETRY_S = 3600
HUB_KEEP_S = 3 * 86400
OPERATORS_PATH = "/api/v1/broadcast/operators"

CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]")


class BroadcastError(ValueError):
    """A message that cannot be kept: the text says why, for the admin."""


# ---------------------------------------------------------------- cleaning input


def _text(value: Any, name: str, limit: int, required: bool = False) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise BroadcastError(f"{name} must be text.")
    value = CONTROL.sub(" ", value.replace("\r\n", "\n").replace("\r", "\n"))
    value = re.sub(r"\s*\n\s*", " ", value)
    value = re.sub(r"[ \t]{2,}", " ", value).strip()
    if len(value) > limit:
        raise BroadcastError(f"{name} is too long: {len(value)} of {limit} characters.")
    if required and not value:
        raise BroadcastError(f"{name} is needed.")
    return value


def clean_link(value: Any) -> str:
    """An https address without user, space or markup characters; '' for none."""
    if value in (None, ""):
        return ""
    if not isinstance(value, str) or len(value) > MAX_LINK:
        raise BroadcastError("The link is too long.")
    value = value.strip()
    if any(ch.isspace() or ch in '<>"\'`\\' or ord(ch) < 32 for ch in value):
        raise BroadcastError("The link has characters it should not.")
    try:
        parts = urlsplit(value)
        parts.port  # noqa: B018 - raises for a broken port
    except ValueError as exc:
        raise BroadcastError("That is not a web address.") from exc
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise BroadcastError("The link must be an https:// address.")
    return value


def site_zone() -> ZoneInfo:
    try:
        return ZoneInfo(settings.location.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def parse_time(value: Any, name: str) -> Optional[datetime]:
    """A time as UTC. Without an offset it is the site's own time zone (what
    the admin's date field sends: ``2026-12-22T02:00``); empty is None."""
    if value in (None, ""):
        return None
    if not isinstance(value, str) or len(value) > 40:
        raise BroadcastError(f"{name} is not a time.")
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        moment = datetime.fromisoformat(text)
    except ValueError as exc:
        raise BroadcastError(f"{name} is not a time like 2026-12-22 02:00.") from exc
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=site_zone())
    return moment.astimezone(timezone.utc)


def _iso(moment: Optional[datetime]) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if moment else ""


def _from_iso(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value:
        return None
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment.astimezone(timezone.utc) if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _local(value: str) -> str:
    moment = _from_iso(value)
    return moment.astimezone(site_zone()).strftime("%Y-%m-%dT%H:%M") if moment else ""


# ---------------------------------------------------------------- the message


def make(data: Dict[str, Any], now: Optional[datetime] = None) -> Dict[str, Any]:
    """A message from what the admin sent: checked, tidied, given its id.
    Raises BroadcastError with a sentence for the admin."""
    now = now or datetime.now(timezone.utc)
    level = data.get("level")
    if level not in LEVELS:
        raise BroadcastError("Pick a level: info, maintenance or critical.")
    visitors = bool(data.get("visitors"))
    operators = bool(data.get("operators"))
    if not visitors and not operators:
        raise BroadcastError("Pick who sees it: visitors, instance operators or both.")
    if operators and not settings.hub.enabled:
        raise BroadcastError("Only the hub can address instance operators.")
    show_from = parse_time(data.get("show_from"), "The start of showing")
    start = parse_time(data.get("start"), "The start of the window")
    end = parse_time(data.get("end"), "The end")
    if start and end and end <= start:
        raise BroadcastError("The end must be after the start.")
    if show_from and end and end <= show_from:
        raise BroadcastError("The end must be after the time it is shown from.")
    message = {
        "level": level,
        "title": _text(data.get("title"), "The title", MAX_TITLE, required=True),
        "text": _text(data.get("text"), "The text", MAX_TEXT),
        "title_de": _text(data.get("title_de"), "The German title", MAX_TITLE),
        "text_de": _text(data.get("text_de"), "The German text", MAX_TEXT),
        "show_from": _iso(show_from),
        "start": _iso(start),
        "end": _iso(end),
        "visitors": visitors,
        "operators": operators,
        "version": _text(data.get("version"), "The version", MAX_VERSION),
        "link": clean_link(data.get("link")),
    }
    stamp = _iso(now)
    message["updated"] = stamp
    message["id"] = hashlib.sha256(json.dumps(message, sort_keys=True).encode()).hexdigest()[:12]
    return message


def phase(message: Dict[str, Any], now: Optional[datetime] = None) -> str:
    """``waiting`` (not yet shown), ``planned`` (shown, the window has not
    begun), ``active`` or ``ended``."""
    now = now or datetime.now(timezone.utc)
    show_from, start, end = (_from_iso(message.get(k)) for k in ("show_from", "start", "end"))
    if end and now >= end:
        return "ended"
    if show_from and now < show_from:
        return "waiting"
    if start and now < start:
        return "planned"
    return "active"


def _public(message: Dict[str, Any], now: datetime, with_version: bool) -> Dict[str, Any]:
    out = {k: message.get(k, "") for k in ("id", "level", "title", "text", "title_de", "text_de", "start", "end", "link")}
    out["phase"] = phase(message, now)
    if with_version:
        out["version"] = message.get("version", "")
    return out


# ---------------------------------------------------------------- keeping it

_lock = threading.Lock()
_cache: Dict[str, Any] = {"at": 0.0, "path": None, "value": None}


def _read() -> Optional[Dict[str, Any]]:
    try:
        text = content.get_meta(KEY)
    except Exception as exc:  # noqa: BLE001 - a banner must never take a page down
        logger.warning("broadcast unreadable: %s", exc)
        return None
    if not text:
        return None
    try:
        value = json.loads(text)
    except ValueError:
        logger.error("the broadcast is not JSON; ignored")
        return None
    return value if isinstance(value, dict) and value.get("level") in LEVELS else None


def get(force: bool = False) -> Optional[Dict[str, Any]]:
    with _lock:
        try:
            where = str(content.path())
        except Exception:  # noqa: BLE001
            where = ""
        if not force and _cache["path"] == where and time.monotonic() - _cache["at"] < RELOAD_S:
            return dict(_cache["value"]) if _cache["value"] else None
        value = _read()
        _cache.update(at=time.monotonic(), path=where, value=value)
        return dict(value) if value else None


def reset_cache() -> None:
    with _lock:
        _cache.update(at=0.0, path=None, value=None)


def save(data: Dict[str, Any], by: str = "admin", now: Optional[datetime] = None) -> Dict[str, Any]:
    message = make(data, now)
    with _lock:
        before = _read()
        content.set_meta(KEY, json.dumps(message, ensure_ascii=False))
        _cache.update(at=0.0, path=None, value=None)
    logger.info("Broadcast set by %s: %s %s (id %s)", by, message["level"], message["title"][:60], message["id"])
    discord.broadcast_changed(message, before)
    return message


def clear(by: str = "admin") -> bool:
    with _lock:
        before = _read()
        had = bool(before)
        content.set_meta(KEY, "")
        _cache.update(at=0.0, path=None, value=None)
    if had:
        logger.info("Broadcast cleared by %s", by)
        discord.broadcast_changed(None, before)
    return had


def visitor_message(now: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
    """What a page shows: the message if it is for visitors and up now."""
    now = now or datetime.now(timezone.utc)
    message = get()
    if not message or not message.get("visitors"):
        return None
    if phase(message, now) not in ("planned", "active"):
        return None
    return _public(message, now, with_version=False)


def operator_message(now: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
    """What the hub says to the operators of other instances."""
    now = now or datetime.now(timezone.utc)
    message = get()
    if not message or not message.get("operators"):
        return None
    if phase(message, now) not in ("planned", "active"):
        return None
    return _public(message, now, with_version=True)


# ---------------------------------------------------------------- an instance reads the hub


def fetch_url(url: str, max_bytes: int, accept: str) -> Tuple[int, bytes, Dict[str, str]]:
    """The guarded fetcher (federation.fetch); a function of its own so the
    tests can put a fake in its place."""
    from app.hub import federation  # noqa: PLC0415

    return federation.fetch(url, max_bytes, accept)


def clean_remote(body: bytes, now: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
    """The hub's operator message from its answer, each field checked again
    here (the hub is trusted to be the hub, not to be bug-free). None for no
    message, an old one, or anything that does not fit."""
    now = now or datetime.now(timezone.utc)
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    raw = data.get("message") if isinstance(data, dict) else None
    if not isinstance(raw, dict) or raw.get("level") not in LEVELS:
        return None
    try:
        start, end = _iso(_from_iso(raw.get("start"))), _iso(_from_iso(raw.get("end")))
        out = {
            "level": raw["level"],
            "title": _text(raw.get("title"), "title", MAX_TITLE, required=True),
            "text": _text(raw.get("text"), "text", MAX_TEXT),
            "title_de": _text(raw.get("title_de"), "title_de", MAX_TITLE),
            "text_de": _text(raw.get("text_de"), "text_de", MAX_TEXT),
            "version": _text(raw.get("version"), "version", MAX_VERSION),
            "link": clean_link(raw.get("link")),
            "start": start,
            "end": end,
        }
    except BroadcastError:
        return None
    out["id"] = hashlib.sha256(json.dumps(out, sort_keys=True).encode()).hexdigest()[:12]
    out["phase"] = phase(out, now)
    return out if out["phase"] in ("planned", "active") else None


_remote: Dict[str, Any] = {"at": 0.0, "good_at": 0.0, "record": None, "busy": False}
_remote_lock = threading.Lock()


def _hub_base() -> str:
    return hublink.HUB_URL.rstrip("/")


def _ask_hub() -> None:
    now = time.time()
    try:
        _status, body, headers = fetch_url(f"{_hub_base()}{OPERATORS_PATH}", MAX_REMOTE_ANSWER, "application/json")
        if headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
            raise BroadcastError("the hub did not answer JSON")
        entry = {"at": now, "good_at": now, "record": _store_remote(body)}
    except Exception as exc:  # noqa: BLE001 - a thread of its own: log, never raise
        logger.info("Broadcast: asking the hub failed: %s", exc)
        with _remote_lock:
            before = dict(_remote)
        kept = before["record"] if now - float(before["good_at"] or 0) < HUB_KEEP_S else None
        entry = {"at": now - HUB_TTL_S + HUB_RETRY_S, "good_at": before["good_at"] or 0, "record": kept}
    with _remote_lock:
        _remote.update(entry, busy=False)


def _store_remote(body: bytes) -> Optional[Dict[str, Any]]:
    """Keep the cleaned message as it is (its phase is worked out again when
    it is shown, the hub's clock is not ours)."""
    found = clean_remote(body)
    if found:
        found.pop("phase", None)
    return found


def hub_notice(wait: bool = False, now: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
    """On an instance that is not the hub: the hub's message to operators,
    from the cache. An old or missing answer is asked for in the background
    (``wait`` asks at once: the tests). Never on the hub itself."""
    if settings.hub.enabled:
        return None
    with _remote_lock:
        due = _remote["at"] == 0.0 or time.time() - _remote["at"] >= HUB_TTL_S
        start = due and not _remote["busy"]
        if start:
            _remote["busy"] = True
    if start:
        if wait:
            _ask_hub()
        else:
            threading.Thread(target=_ask_hub, name="broadcast-hub", daemon=True).start()
    with _remote_lock:
        record = dict(_remote["record"]) if _remote["record"] else None
    if not record:
        return None
    now = now or datetime.now(timezone.utc)
    record["phase"] = phase(record, now)
    return record if record["phase"] in ("planned", "active") else None


def reset_remote() -> None:
    with _remote_lock:
        _remote.update(at=0.0, good_at=0.0, record=None, busy=False)


# ---------------------------------------------------------------- the routes

router = APIRouter(include_in_schema=False)


@router.get("/api/broadcast")
def api_broadcast() -> JSONResponse:
    """What the banner shows, for every page and the kiosk."""
    return JSONResponse({"message": visitor_message()}, headers={"Cache-Control": "public, max-age=60"})


@router.get(OPERATORS_PATH)
def api_operators() -> JSONResponse:
    """The hub's message to the operators of the instances. Only a hub has
    one; read by those instances, shown only in their own admin."""
    if not settings.hub.enabled:
        raise HTTPException(status_code=404, detail="Not found")
    return JSONResponse({"message": operator_message()}, headers={"Cache-Control": "public, max-age=300"})


def _guard(request: Request) -> str:
    """The admin's side. On a hub: straight from the home network and no
    further (whatever ``admin.lan_only`` says). Elsewhere as the rest of the
    admin. Then logged in as the admin; writes need the page's own origin."""
    if not settings.admin.enabled:
        raise HTTPException(status_code=404, detail="Not found")
    if settings.hub.enabled and not auth.from_home(request):
        raise HTTPException(status_code=404, detail="Not found")
    return auth.require("admin")(request)


admin_router = APIRouter(prefix="/admin/api/broadcast", include_in_schema=False)


def _no_store(payload: Any) -> JSONResponse:
    return JSONResponse(payload, headers={"Cache-Control": "no-store"})


def _view() -> Dict[str, Any]:
    message = get(force=True)
    shown = None
    if message:
        shown = dict(message)
        for name in ("show_from", "start", "end"):
            shown[f"{name}_local"] = _local(message.get(name, ""))
        shown["phase"] = phase(message)
    return {
        "message": shown,
        "hub": bool(settings.hub.enabled),
        "timezone": settings.location.timezone,
        "limits": {"title": MAX_TITLE, "text": MAX_TEXT, "version": MAX_VERSION, "link": MAX_LINK},
        "levels": list(LEVELS),
        "now": _iso(datetime.now(timezone.utc)),
    }


class BroadcastIn(BaseModel):
    level: str = Field("info", max_length=20)
    title: str = Field("", max_length=2000)
    text: str = Field("", max_length=5000)
    title_de: str = Field("", max_length=2000)
    text_de: str = Field("", max_length=5000)
    show_from: str = Field("", max_length=40)
    start: str = Field("", max_length=40)
    end: str = Field("", max_length=40)
    visitors: bool = True
    operators: bool = False
    version: str = Field("", max_length=400)
    link: str = Field("", max_length=1000)


@admin_router.get("")
def admin_get(_role: str = Depends(_guard)) -> JSONResponse:
    return _no_store(_view())


@admin_router.put("")
def admin_put(body: BroadcastIn, _role: str = Depends(_guard)) -> JSONResponse:
    try:
        save(body.model_dump())
    except BroadcastError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _no_store(_view())


@admin_router.delete("")
def admin_clear(_role: str = Depends(_guard)) -> JSONResponse:
    clear()
    return _no_store(_view())


@admin_router.get("/notice")
def admin_notice(_role: str = Depends(_guard)) -> JSONResponse:
    """For the top of this admin: the hub's message to operators (an
    instance that is not the hub), else none."""
    return _no_store({"notice": hub_notice()})
