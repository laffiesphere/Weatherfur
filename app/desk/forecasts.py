"""Forecasts in a person's own words (2026-12-26).

Meteorologists among the furcasters write a few sentences about an event's
weather, alone or together, and its page shows them with their names and
pictures beside the models' numbers. A signed opinion, so it is never mixed into the scores and
never sent out as a notification: that is what advisories are for
(``app/desk/furcasters.py``).

A forecast is about one day of the event or all of it (``day`` empty), and
leaves the page by itself when that is over: old words about the weather are
worse than none. The entry stays in the database until someone deletes it.

A draft shows at the desk only, for the others to work on. Everyone at the
desk opens the same text: a save says which version it began from
(``base``), and is refused when someone else saved in between, so nobody
overwrites another's words unseen.

Where the weather law keeps forecasts to the national service, or lets this
site only pass one on (Japan, mainland China, Taiwan), nobody can write one
and none is shown (``app/worldwarn/policy.py``, "words").

Written at the furcaster desk, with its login. ``_may_write`` is the one
place that decides who may.
"""

from __future__ import annotations

import logging
import secrets
import threading
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import auth, content
from app.cons import events
from app.desk import furcasters, permissions
from app.worldwarn import policy

logger = logging.getLogger(__name__)

_lock = threading.Lock()

#: The desk still lists one this long after its day, to look back at.
LISTED = timedelta(days=7)


class ForecastIn(BaseModel):
    event: str = Field(min_length=1, max_length=80)
    #: One day of the event (YYYY-MM-DD, on its own clock), or "" for all of it.
    day: str = Field(default="", max_length=10)
    title: str = Field(min_length=1, max_length=90)
    text: str = Field(min_length=1, max_length=1500)
    #: Everyone who signs it.
    authors: List[str] = Field(min_length=1, max_length=furcasters.MOST_NAMES)
    #: Not on the event's page yet.
    draft: bool = False
    #: A change: the ``updated`` of the version it began from.
    base: str = Field(default="", max_length=40)


# ---------------------------------------------------------------- what an event allows


def days_of(event: Any) -> List[str]:
    """Every day the event's page covers, arrival and departure too."""
    return [day["date"].isoformat() for day in event.days()]


def allowed_at(event: Any) -> bool:
    """Whether the weather law there lets this site show words of its own."""
    return policy.allows(event.country or "", "words")


def _over_at(event: Any, day: str) -> datetime:
    """When a forecast has nothing left to say: the end of the event, or the
    midnight after its day."""
    end = event.end
    if day:
        end = datetime.combine(date.fromisoformat(day) + timedelta(days=1), time(), tzinfo=event.tz)
        # A last night that runs past midnight still belongs to its day.
        if day == event.local_dates()[-1].isoformat():
            end = max(end, event.end)
    return end.astimezone(timezone.utc)


# ---------------------------------------------------------------- reading


def _signed(item: Dict[str, Any]) -> List[str]:
    """Who signed it; the first version knew one ``author``."""
    return item.get("authors") or [item.get("author", "")]


def _shown(item: Dict[str, Any], over: datetime, faces: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    return {
        "id": item["id"], "event": item["event"], "day": item.get("day", ""),
        "title": item.get("title", ""), "text": item.get("text", ""),
        "authors": furcasters.faces_of(_signed(item), faces),
        "updated": item.get("updated") or item.get("created"), "end": over.isoformat(),
    }


def public(slug: str, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """What the event's page shows: those still to come true, the nearest day
    first, the ones about the whole event before them."""
    now = now or datetime.now(timezone.utc)
    event = events.get(slug)
    if event is None or not allowed_at(event):
        return []
    try:
        rows = content.forecast_rows(event.slug)
        faces = furcasters.faces() if rows else {}
        found = [_shown(item, _over_at(event, item.get("day", "")), faces) for item in rows if not item.get("draft")]
    except (content.ContentError, ValueError) as exc:
        logger.error("Forecasts for %s: %s", slug, exc)
        return []
    return sorted((f for f in found if datetime.fromisoformat(f["end"]) > now), key=lambda f: (f["day"], f["updated"]))


def desk_view(allowed: Optional[List[str]], now: Optional[datetime] = None) -> Dict[str, Any]:
    """For the desk: every forecast not long over, and for each event its
    days and whether one may be written for it at all."""
    now = now or datetime.now(timezone.utc)
    faces = furcasters.faces()
    written, about = [], {}
    for entry in furcasters.postable_events(now):
        event = events.get(entry["slug"])
        if event is None or (allowed is not None and event.slug not in allowed):
            continue
        about[event.slug] = {
            "days": [d for d in days_of(event) if _over_at(event, d) > now],
            "allowed": allowed_at(event),
            "note": "" if allowed_at(event) else policy.mode_of(event.country)["note"],
        }
    for item in content.forecast_rows():
        event = events.get(item["event"])
        if event is None or (allowed is not None and event.slug not in allowed):
            continue
        over = _over_at(event, item.get("day", ""))
        if over + LISTED > now:
            written.append(dict(_shown(item, over, faces), over=over <= now, draft=bool(item.get("draft"))))
    return {"forecasts": sorted(written, key=lambda f: f["updated"], reverse=True), "events": about}


# ---------------------------------------------------------------- writing


def _checked(body: ForecastIn, now: datetime) -> Dict[str, Any]:
    event = events.get(body.event)
    if event is None:
        raise HTTPException(status_code=422, detail="No such event")
    if not allowed_at(event):
        raise HTTPException(status_code=422, detail=policy.mode_of(event.country)["note"])
    if body.day and body.day not in days_of(event):
        raise HTTPException(status_code=422, detail="That is not one of the event's days")
    if _over_at(event, body.day) <= now:
        raise HTTPException(status_code=422, detail="That day is already over")
    item = {"event": event.slug, "day": body.day, "title": " ".join(body.title.split()),
            "text": body.text.strip(), "authors": furcasters.clean_names(body.authors), "draft": body.draft}
    if not (item["title"] and item["text"] and item["authors"]):
        raise HTTPException(status_code=422, detail="It needs a headline, the forecast and a name")
    return item


def create(body: ForecastIn, by: str = "") -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    item = dict(_checked(body, now), id=f"fc{secrets.token_hex(5)}",
                created=now.isoformat(), updated=now.isoformat(), by=by)
    content.put_forecast(item)
    logger.info("Forecast %s for %s by %s", item["id"], item["event"], ", ".join(item["authors"]))
    return item


def _find(forecast_id: str) -> Dict[str, Any]:
    for item in content.forecast_rows():
        if item["id"] == forecast_id:
            return item
    raise HTTPException(status_code=404, detail="No such forecast")


def update(forecast_id: str, body: ForecastIn, by: str = "") -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    fresh = _checked(body, now)
    with _lock:
        item = _find(forecast_id)
        if body.base != item["updated"]:
            raise HTTPException(status_code=409, detail="Someone else changed it in the meantime.")
        item = dict(item, **fresh, updated=now.isoformat(), by=by)
        item.pop("author", None)
        content.put_forecast(item)
    return item


# ---------------------------------------------------------------- the desk's API

router = APIRouter(prefix="/furcaster/api/forecasts", include_in_schema=False)
_furcaster = auth.require("furcaster")


def _may_write(request: Request, *slugs: str) -> None:
    """Who may write, change or delete a forecast for these events: whose
    role may write forecasts (app/desk/permissions.py), for the events it covers."""
    permissions.require(request, "forecasts")
    allowed = furcasters.allowed_events(request, "forecasts")
    if allowed is not None and any(slug not in allowed for slug in slugs):
        raise HTTPException(status_code=403, detail="Your Discord role is for another con.")


def _login_name(request: Request) -> str:
    """The Discord name behind a write, kept with it and never shown."""
    info = auth.session_info(request.cookies.get(auth.COOKIES["furcaster"])) or {}
    return str(info.get("name", ""))


def _signers(request: Request, body: ForecastIn, item: Optional[Dict[str, Any]] = None) -> List[str]:
    """Who signs it after this save. A Discord login adds or takes off only
    itself, and signs whatever it writes; the others sign from their own
    login. With a password the names are picked (``furcasters.signature``)."""
    before = furcasters.clean_names(_signed(item)) if item else []
    picked = furcasters.clean_names(body.authors)
    me = furcasters.login_name(request)
    if not me:
        return [name if name in before else furcasters.signature(request, name) for name in picked]
    wrote = item is None or (item.get("title"), item.get("text"), item.get("day", "")) != (
        " ".join(body.title.split()), body.text.strip(), body.day)
    signs = wrote or me in picked
    found = [name for name in before if name != me or signs]
    if signs and me not in found:
        found.append(me)
    if len(found) > furcasters.MOST_NAMES:
        raise HTTPException(status_code=422, detail=f"At most {furcasters.MOST_NAMES} people sign one forecast")
    return found


def _answer(payload: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(payload, status_code=status, headers={"Cache-Control": "no-store"})


@router.get("")
def list_forecasts(request: Request, _role: str = Depends(_furcaster)) -> Response:
    return _answer(desk_view(furcasters.allowed_events(request, "forecasts")))


@router.post("")
def post_forecast(body: ForecastIn, request: Request, _role: str = Depends(_furcaster)) -> Response:
    _may_write(request, body.event)
    body.authors = _signers(request, body)
    return _answer(create(body, _login_name(request)), status=201)


@router.put("/{forecast_id}")
def put_forecast(forecast_id: str, body: ForecastIn, request: Request, _role: str = Depends(_furcaster)) -> Response:
    item = _find(forecast_id)
    _may_write(request, body.event, item["event"])
    body.authors = _signers(request, body, item)
    return _answer(update(forecast_id, body, _login_name(request)))


@router.delete("/{forecast_id}")
def delete_forecast(forecast_id: str, request: Request, _role: str = Depends(_furcaster)) -> Response:
    _may_write(request, _find(forecast_id)["event"])
    content.delete_forecast(forecast_id)
    return _answer({"deleted": forecast_id})
