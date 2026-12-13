"""Warnings from the furcasters, the con's weather volunteers (2026-11-21).

A furcaster on site sees what a model does not: the storm cell building over
the river, the square in full sun with no shade. They post it here, for one
event and a stretch of time, and it shows wherever that event's weather does:
its page, its info kiosk, the widget and the front page. Always as theirs,
with their name: never mistaken for an official DWD warning.

Each warning is a traffic light: green (good to know, or all clear),
yellow (take care) or red (act now), and what it is about, in words: no
emojis. Kept in the admin's database (``app/content.py``); the JSON file
the first version wrote is read in once. A warning that ended a week ago is
dropped. Logging in is ``app/auth.py`` (one shared password per instance,
role "furcaster").

A furcaster can also send a warning out as a notification (``notify``,
2026-12-04, an experiment): apps and feed readers then get it from
``/api/v1/furcaster-warnings`` and its RSS feed (``app/api_v1.py``).
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import auth, config, content, events

logger = logging.getLogger(__name__)

#: What a warning can be about, in groups, as the furcasters' page lists them.
KIND_GROUPS = [
    ("Storms", [
        ("thunderstorm", "Thunderstorm"),
        ("lightning", "Lightning nearby"),
        ("hail", "Hail"),
        ("tornado", "Tornado or funnel cloud"),
    ]),
    ("Rain and water", [
        ("rain", "Rain"),
        ("heavy_rain", "Heavy rain"),
        ("flooding", "Flooding, standing water"),
    ]),
    ("Wind", [
        ("wind", "Strong wind"),
        ("gusts", "Storm gusts"),
    ]),
    ("Heat and sun", [
        ("heat", "Heat"),
        ("muggy", "Muggy, humid air"),
        ("sun", "Strong sun, UV"),
    ]),
    ("Cold and winter", [
        ("cold", "Cold"),
        ("wind_chill", "Wind chill"),
        ("frost", "Frost"),
        ("snow", "Snow"),
        ("sleet", "Sleet, freezing rain"),
        ("ice", "Ice, slippery ground"),
    ]),
    ("Air and sight", [
        ("fog", "Fog"),
        ("smoke", "Smoke"),
        ("dust", "Dust, Saharan dust"),
        ("pollen", "Pollen"),
        ("air", "Poor air quality"),
    ]),
    ("Anything else", [
        ("other", "Something else"),
    ]),
]
KIND_LABELS: Dict[str, str] = {kind: label for _, kinds in KIND_GROUPS for kind, label in kinds}
KINDS = tuple(KIND_LABELS)

#: The traffic light: its colour, and what it asks of people.
LEVELS: Dict[str, Dict[str, str]] = {
    "green": {"color": "#2fa35a", "label": "Good to know", "hint": "Nothing to worry about, or all clear again"},
    "yellow": {"color": "#f2b705", "label": "Take care", "hint": "Be ready, plan around it"},
    "red": {"color": "#e5484d", "label": "Act now", "hint": "Get inside, change the plan"},
}
#: The first version's three levels, read as the lights they became.
LEGACY_LEVELS = {"info": "green", "caution": "yellow", "warning": "red"}

#: Kept this long after it ended, then dropped.
KEEP = timedelta(days=7)
#: A warning lasts at most this long.
LONGEST = timedelta(days=4)
#: One that has not begun yet is a pre-warning, and at most this far ahead:
#: beyond it, it is a forecast (the user, 2026-12-04).
FURTHEST = timedelta(hours=6)

_lock = threading.RLock()
_legacy: Optional[Path] = None


def level_of(value: Any) -> str:
    value = str(value or "").strip().lower()
    value = LEGACY_LEVELS.get(value, value)
    return value if value in LEVELS else "yellow"


# ---------------------------------------------------------------- storage


def legacy_path() -> Path:
    """The JSON file of the first version, read in once."""
    if _legacy is not None:
        return _legacy
    if named := os.environ.get("EFW_FURCASTER_WARNINGS"):
        return Path(named)
    directory = config.data_dir() or (config.ROOT / "data")
    return directory / "furcaster_warnings.json"


def use(location: Optional[Path]) -> None:
    """Point at another legacy file (tests)."""
    global _legacy
    with _lock:
        _legacy = Path(location) if location else None


def _adopt_legacy() -> None:
    """The first version's JSON file, into the database, once. The file is
    left where it is."""
    if content.get_meta("furcasters.imported"):
        return
    try:
        data = json.loads(legacy_path().read_text(encoding="utf-8"))
        items = data.get("warnings") if isinstance(data, dict) else None
    except FileNotFoundError:
        items = []
    except (OSError, ValueError) as exc:
        logger.error("Could not read %s: %s", legacy_path(), exc)
        return
    for item in items or []:
        if isinstance(item, dict) and item.get("id") and item.get("event") and item.get("start") and item.get("end"):
            item["level"] = level_of(item.get("level"))
            content.put_warning(item)
    content.set_meta("furcasters.imported", datetime.now(timezone.utc).isoformat())


def _when(text: str) -> datetime:
    moment = datetime.fromisoformat(text)
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _items(now: datetime) -> List[Dict[str, Any]]:
    """Every warning not yet dropped. Ones that ended a week ago go now."""
    with _lock:
        _adopt_legacy()
        content.drop_warnings_ended_before((now - KEEP).isoformat())
        items = content.warning_rows()
    for item in items:
        item["level"] = level_of(item.get("level"))
    return items


def _find(warning_id: str, now: datetime) -> Dict[str, Any]:
    for item in _items(now):
        if item["id"] == warning_id:
            return item
    raise HTTPException(status_code=404, detail="No such warning")


# ---------------------------------------------------------------- reading


def all_warnings(now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Every warning not yet dropped, the newest first: for the furcasters'
    and the admin's own lists."""
    now = now or datetime.now(timezone.utc)
    items = _items(now)
    for item in items:
        item["color"] = LEVELS[item["level"]]["color"]
        item["level_label"] = LEVELS[item["level"]]["label"]
        item["kind_label"] = KIND_LABELS.get(item.get("kind", "other"), "Something else")
    return sorted(items, key=lambda w: w.get("start", ""), reverse=True)


def public(slug: str, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """What the pages show for one event: the warnings still to end, soonest
    first, as the reader needs them."""
    try:
        return _standing(slug, now or datetime.now(timezone.utc))
    except content.ContentError as exc:
        logger.error("%s", exc)
        return []


def notices(slug: str, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Those of them sent out as notifications. Raises ContentError when they
    cannot be read: an app would take an empty list for "all over"."""
    return [w for w in _standing(slug, now or datetime.now(timezone.utc)) if w["notify"]]


def _standing(slug: str, now: datetime) -> List[Dict[str, Any]]:
    shown = []
    faces = {who["name"]: who for who in profiles()}
    for item in _items(now):
        if item.get("event") != slug:
            continue
        try:
            # One called off before it began ends at its own start (end_now).
            if _when(item["end"]) <= max(now, _when(item["start"])):
                continue
        except (KeyError, ValueError, TypeError):
            continue
        level = item["level"]
        kind = item.get("kind", "other")
        shown.append(
            {
                "id": item["id"],
                "kind": kind,
                "kind_label": KIND_LABELS.get(kind, "Something else"),
                "level": level,
                "level_label": LEVELS[level]["label"],
                "color": LEVELS[level]["color"],
                "title": item.get("title", ""),
                "text": item.get("text", ""),
                "start": item["start"],
                "end": item["end"],
                "author": item.get("author", ""),
                # Their picture and page, when they have them.
                "author_icon": faces.get(item.get("author"), {}).get("icon"),
                "author_page": faces.get(item.get("author"), {}).get("page"),
                "active": _when(item["start"]) <= now,
                "source": "furcaster",
                "notify": bool(item.get("notify")),
                "updated": item.get("updated") or item.get("created") or item["start"],
            }
        )
    return sorted(shown, key=lambda w: w["start"])


def profiles() -> List[Dict[str, Any]]:
    """The furcasters with a card (static/furcasters/furcasters.json): name,
    small picture and their place on the furcasters' page."""
    file = config.ROOT / "static" / "furcasters" / "furcasters.json"
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [
        {
            "name": str(f["name"]),
            "icon": f.get("icon") or f.get("image") or None,
            "page": f"/furcasters#{f['slug']}" if f.get("slug") else "/furcasters",
        }
        for f in data.get("furcasters") or []
        if isinstance(f, dict) and f.get("name")
    ]


def names() -> List[str]:
    """The furcasters with a card, to pick a name from."""
    return [who["name"] for who in profiles()]


# ---------------------------------------------------------------- writing


class WarningIn(BaseModel):
    event: str = Field(min_length=1, max_length=80)
    kind: str = "other"
    level: str = "yellow"
    title: str = Field(min_length=1, max_length=80)
    text: str = Field(default="", max_length=600)
    start: datetime
    end: datetime
    author: str = Field(min_length=1, max_length=40)
    #: Also sent to apps and feed readers. Left out: no for a new warning, as
    #: it was for a changed one.
    notify: Optional[bool] = None


def _checked(body: WarningIn, now: datetime) -> Dict[str, Any]:
    if events.get(body.event) is None:
        raise HTTPException(status_code=422, detail="No such event")
    if body.kind not in KINDS:
        raise HTTPException(status_code=422, detail=f"kind: one of {', '.join(KINDS)}")
    level = LEGACY_LEVELS.get(body.level, body.level)
    if level not in LEVELS:
        raise HTTPException(status_code=422, detail=f"level: one of {', '.join(LEVELS)}")
    start = body.start if body.start.tzinfo else body.start.replace(tzinfo=timezone.utc)
    end = body.end if body.end.tzinfo else body.end.replace(tzinfo=timezone.utc)
    if end <= start:
        raise HTTPException(status_code=422, detail="It has to end after it starts")
    if end - start > LONGEST:
        raise HTTPException(status_code=422, detail="Four days at most")
    if end <= now:
        raise HTTPException(status_code=422, detail="That time is already over")
    if start - now > FURTHEST:
        raise HTTPException(status_code=422, detail="A pre-warning is at most 6 hours ahead")
    return {
        "event": body.event,
        "kind": body.kind,
        "level": level,
        "title": " ".join(body.title.split()),
        "text": body.text.strip(),
        "start": start.astimezone(timezone.utc).isoformat(),
        "end": end.astimezone(timezone.utc).isoformat(),
        "author": " ".join(body.author.split()),
    }


def _stored(item: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in item.items() if k not in ("color", "level_label", "kind_label")}


def create(body: WarningIn) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    item = _checked(body, now)
    item.update(
        id=f"fw{secrets.token_hex(5)}", created=now.isoformat(), updated=now.isoformat(), notify=bool(body.notify)
    )
    with _lock:
        _items(now)
        content.put_warning(item)
    logger.info("Furcaster warning %s for %s by %s", item["id"], item["event"], item["author"])
    return item


def update(warning_id: str, body: WarningIn) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    fresh = _checked(body, now)
    with _lock:
        item = _find(warning_id, now)
        item.update(fresh, updated=now.isoformat())
        if body.notify is not None:
            item["notify"] = body.notify
        content.put_warning(_stored(item))
    return item


def end_now(warning_id: str) -> Dict[str, Any]:
    """Over before its time: it ends now and leaves the pages."""
    now = datetime.now(timezone.utc)
    with _lock:
        item = _find(warning_id, now)
        item["end"] = max(now, _when(item["start"])).isoformat()
        item["updated"] = now.isoformat()
        content.put_warning(_stored(item))
    return item


def delete(warning_id: str) -> None:
    with _lock:
        if not content.delete_warning(warning_id):
            raise HTTPException(status_code=404, detail="No such warning")


def postable_events(now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """The events a warning can be for: those not over yet, soonest first."""
    now = now or datetime.now(timezone.utc)
    out = []
    for event in events.local_catalogue():
        if event.end < now - timedelta(hours=6):
            continue
        out.append(
            {
                "slug": event.slug,
                "name": event.name,
                "start": event.start.isoformat(),
                "end": event.end.isoformat(),
                "timezone": event.timezone,
                "place": ", ".join(p for p in (event.location_name, event.city) if p),
                "city": event.city,
                # Whose official warnings stand beside the furcasters': DWD's
                # in Germany, the national service's elsewhere (2026-11-24).
                "country": event.country,
                "sample": event.sample,
                "page": f"/e/{event.slug}",
            }
        )
    return sorted(out, key=lambda e: e["start"])


# ---------------------------------------------------------------- the API


class Login(BaseModel):
    password: str = Field(min_length=1, max_length=200)


router = APIRouter(prefix="/furcaster/api", include_in_schema=False)
_furcaster = auth.require("furcaster")


def _no_store(payload: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(payload, status_code=status, headers={"Cache-Control": "no-store"})


@router.post("/login")
def login(body: Login, request: Request) -> Response:
    if not auth.has_password("furcaster"):
        raise HTTPException(status_code=503, detail="No furcaster password is set yet. The admin sets one.")
    if request.headers.get("x-fw-request") != "1":
        raise HTTPException(status_code=403, detail="Log in from this site's own page")
    if not auth.try_login(request, "furcaster", body.password):
        raise HTTPException(status_code=401, detail="Wrong password")
    response = _no_store({"role": "furcaster"})
    auth.set_session(response, request, "furcaster")
    return response


@router.post("/logout")
def logout() -> Response:
    response = _no_store({"role": None})
    auth.end_session(response, "furcaster")
    return response


@router.get("/session")
def session(request: Request) -> Response:
    role = auth.session_role(request.cookies.get(auth.COOKIES["furcaster"]))
    return _no_store(
        {
            "role": role if role == "furcaster" else None,
            "password_set": auth.has_password("furcaster"),
            "names": names(),
            "profiles": profiles(),
            "kinds": [{"group": group, "kinds": [{"id": k, "label": label} for k, label in kinds]}
                      for group, kinds in KIND_GROUPS],
            "levels": LEVELS,
            # Whether there is a public API to send notifications through.
            "can_notify": config.settings.api.public_api_enabled,
            "site": events.site_info(),
        }
    )


@router.get("/events")
def list_events(_role: str = Depends(_furcaster)) -> Response:
    return _no_store({"events": postable_events()})


@router.get("/warnings")
def list_warnings(_role: str = Depends(_furcaster)) -> Response:
    return _no_store({"warnings": all_warnings()})


@router.post("/warnings")
def post_warning(body: WarningIn, _role: str = Depends(_furcaster)) -> Response:
    return _no_store(create(body), status=201)


@router.put("/warnings/{warning_id}")
def put_warning(warning_id: str, body: WarningIn, _role: str = Depends(_furcaster)) -> Response:
    return _no_store(update(warning_id, body))


@router.post("/warnings/{warning_id}/end")
def end_warning(warning_id: str, _role: str = Depends(_furcaster)) -> Response:
    return _no_store(end_now(warning_id))


@router.delete("/warnings/{warning_id}")
def delete_warning(warning_id: str, _role: str = Depends(_furcaster)) -> Response:
    delete(warning_id)
    return _no_store({"deleted": warning_id})


# ---------------------------------------------------------------- models (2026-11-24)
#
# If the admin allows it, furcasters switch the instance's chain between the
# models the admin allowed: a forecaster on site knows when AROME has the
# convection right and ICON-D2 has not. Every switch is kept with the name
# and a note, and the admin can put any earlier one back.


class ModelSwitch(BaseModel):
    sources: Dict[str, Any]
    author: str = Field(min_length=1, max_length=40)
    note: str = Field(default="", max_length=200)


def _models_view() -> Dict[str, Any]:
    from app import instance  # noqa: PLC0415
    from app.providers import catalogue  # noqa: PLC0415

    current = instance.raw() or {}
    allowed = current.get("allowed") or []
    health = instance.health() if allowed else {"status": "unknown", "models": []}
    by_id = {row["id"]: row for row in health["models"]}
    area = [list(box) for box in instance.areas_of(current)]
    models = []
    for model_id in allowed:
        try:
            model = catalogue.get(model_id)
        except Exception:  # noqa: BLE001
            continue
        from app.providers import usage  # noqa: PLC0415

        cover, why = usage.coverage(model, area) if area else ("full", "")
        row = by_id.get(model_id) or {}
        models.append(
            {
                "id": model.id,
                "name": model.name,
                "origin": model.origin,
                "grid_km": model.grid_km,
                "horizon_h": model.horizon_h,
                "update_h": model.update_h,
                "ensemble": model.kind == "ensemble",
                "members": model.members or None,
                "missing": list(model.variables_missing),
                "coverage": cover,
                "why": why,
                "status": row.get("status", "unknown"),
                "status_why": row.get("why", ""),
                "run": row.get("run"),
                "delay_h": row.get("delay_h"),
            }
        )
    return {
        "set_up": bool(area and allowed),
        "may_switch": bool(current.get("furcasters_may_switch")),
        "sources": current.get("sources") or {},
        "models": models,
        "status": health["status"],
        "history": [{k: v for k, v in h.items() if k != "before"} for h in instance.history()[:8]],
    }


@router.get("/models")
def list_models(_role: str = Depends(_furcaster)) -> Response:
    return _no_store(_models_view())


@router.put("/models")
def switch_models(body: ModelSwitch, _role: str = Depends(_furcaster)) -> Response:
    from app import instance  # noqa: PLC0415

    try:
        instance.switch_chain(body.sources, by=f"furcaster {body.author.strip()}", note=body.note)
    except instance.InstanceError as exc:
        raise HTTPException(422, str(exc)) from None
    except Exception as exc:  # noqa: BLE001 - a CatalogueError from a hand-made body
        raise HTTPException(422, str(exc)) from None
    return _no_store(_models_view())


# ---------------------------------------------------------------- the maps (2026-11-25)
# The desk sees the maps the admin made public and those kept for the desk.


@router.get("/maps")
def desk_maps(event: Optional[str] = Query(None, max_length=80), _role: str = Depends(_furcaster)) -> Response:
    from app import maps  # noqa: PLC0415

    try:
        place = maps.place_for(event)
    except LookupError:
        raise HTTPException(404, "No such event") from None
    return JSONResponse(maps.describe("desk", maps.box_around(*place), place), headers={"Cache-Control": "no-store"})


@router.get("/map.png")
def desk_map(
    model: str = Query(..., pattern="^[a-z0-9_]{1,40}$"),
    kind: str = Query(..., pattern="^[a-z][a-z0-9]{0,19}$"),
    time: str = Query("", max_length=20),
    width: int = Query(720, ge=100, le=900),
    lines: int = Query(1, ge=0, le=1),
    event: Optional[str] = Query(None, max_length=80),
    _role: str = Depends(_furcaster),
) -> Response:
    from app import maps  # noqa: PLC0415

    try:
        result = maps.image(model, kind, time, maps.bbox_for(event), width=width, contours=bool(lines), level="desk")
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, "Model data unavailable") from exc
    return maps.response(result, 600, private=True)


@router.get("/map.field")
def desk_map_field(
    request: Request,
    model: str = Query(..., pattern="^[a-z0-9_]{1,40}$"),
    kind: str = Query(..., pattern="^[a-z][a-z0-9]{0,19}$"),
    time: str = Query("", max_length=20),
    event: Optional[str] = Query(None, max_length=80),
    _role: str = Depends(_furcaster),
) -> Response:
    """The desk's maps as numbers (2026-11-28, static/fieldlayer.js)."""
    from app import maps  # noqa: PLC0415

    try:
        result = maps.field(model, kind, time, maps.bbox_for(event), level="desk")
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, "Model data unavailable") from exc
    return maps.field_response(result, 600, request.headers.get("accept-encoding", ""), private=True)
