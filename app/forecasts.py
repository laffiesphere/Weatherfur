"""Forecasts in a person's own words (2026-12-26).

A meteorologist among the furcasters writes a few sentences about an event's
weather, and its page shows them with their name and picture beside the
models' numbers. A signed opinion, so it is never mixed into the scores and
never sent out as a notification: that is what advisories are for
(``app/furcasters.py``).

A forecast is about one day of the event or all of it (``day`` empty), and
leaves the page by itself when that is over: old words about the weather are
worse than none. The entry stays in the database until someone deletes it.

Where the weather law keeps forecasts to the national service, or lets this
site only pass one on (Japan, mainland China, Taiwan), nobody can write one
and none is shown (``app/worldwarn/policy.py``, "words").

Written at the furcaster desk, with its login. ``_may_write`` is the one
place that decides who may.
"""

from __future__ import annotations

import logging
import secrets
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import auth, content, events, furcasters, permissions
from app.worldwarn import policy

logger = logging.getLogger(__name__)

#: The desk still lists one this long after its day, to look back at.
LISTED = timedelta(days=7)


class ForecastIn(BaseModel):
    event: str = Field(min_length=1, max_length=80)
    #: One day of the event (YYYY-MM-DD, on its own clock), or "" for all of it.
    day: str = Field(default="", max_length=10)
    title: str = Field(min_length=1, max_length=90)
    text: str = Field(min_length=1, max_length=1500)
    author: str = Field(min_length=1, max_length=40)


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


def _shown(item: Dict[str, Any], over: datetime, faces: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    face = faces.get(item.get("author", ""), {})
    return {
        "id": item["id"], "event": item["event"], "day": item.get("day", ""),
        "title": item.get("title", ""), "text": item.get("text", ""),
        "author": item.get("author", ""), "author_icon": face.get("icon"), "author_page": face.get("page"),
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
        faces = {who["name"]: who for who in furcasters.profiles()} if rows else {}
        found = [_shown(item, _over_at(event, item.get("day", "")), faces) for item in rows]
    except (content.ContentError, ValueError) as exc:
        logger.error("Forecasts for %s: %s", slug, exc)
        return []
    return sorted((f for f in found if datetime.fromisoformat(f["end"]) > now), key=lambda f: (f["day"], f["updated"]))


def desk_view(allowed: Optional[List[str]], now: Optional[datetime] = None) -> Dict[str, Any]:
    """For the desk: every forecast not long over, and for each event its
    days and whether one may be written for it at all."""
    now = now or datetime.now(timezone.utc)
    faces = {who["name"]: who for who in furcasters.profiles()}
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
            written.append(dict(_shown(item, over, faces), over=over <= now))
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
            "text": body.text.strip(), "author": " ".join(body.author.split())}
    if not (item["title"] and item["text"] and item["author"]):
        raise HTTPException(status_code=422, detail="It needs a headline, the forecast and a name")
    return item


def create(body: ForecastIn, by: str = "") -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    item = dict(_checked(body, now), id=f"fc{secrets.token_hex(5)}",
                created=now.isoformat(), updated=now.isoformat(), by=by)
    content.put_forecast(item)
    logger.info("Forecast %s for %s by %s", item["id"], item["event"], item["author"])
    return item


def _find(forecast_id: str) -> Dict[str, Any]:
    for item in content.forecast_rows():
        if item["id"] == forecast_id:
            return item
    raise HTTPException(status_code=404, detail="No such forecast")


def update(forecast_id: str, body: ForecastIn, by: str = "") -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    item = dict(_find(forecast_id), **_checked(body, now), updated=now.isoformat(), by=by)
    content.put_forecast(item)
    return item


# ---------------------------------------------------------------- the desk's API

router = APIRouter(prefix="/furcaster/api/forecasts", include_in_schema=False)
_furcaster = auth.require("furcaster")


def _may_write(request: Request, *slugs: str) -> None:
    """Who may write, change or delete a forecast for these events: whose
    role may write forecasts (app/permissions.py), for the events it covers."""
    permissions.require(request, "forecasts")
    allowed = furcasters.allowed_events(request, "forecasts")
    if allowed is not None and any(slug not in allowed for slug in slugs):
        raise HTTPException(status_code=403, detail="Your Discord role is for another con.")


def _login_name(request: Request) -> str:
    """The Discord name behind a write, kept with it and never shown: the
    signature is typed, this says who was logged in."""
    info = auth.session_info(request.cookies.get(auth.COOKIES["furcaster"])) or {}
    return str(info.get("name", ""))


def _answer(payload: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(payload, status_code=status, headers={"Cache-Control": "no-store"})


@router.get("")
def list_forecasts(request: Request, _role: str = Depends(_furcaster)) -> Response:
    return _answer(desk_view(furcasters.allowed_events(request, "forecasts")))


@router.post("")
def post_forecast(body: ForecastIn, request: Request, _role: str = Depends(_furcaster)) -> Response:
    _may_write(request, body.event)
    return _answer(create(body, _login_name(request)), status=201)


@router.put("/{forecast_id}")
def put_forecast(forecast_id: str, body: ForecastIn, request: Request, _role: str = Depends(_furcaster)) -> Response:
    _may_write(request, body.event, _find(forecast_id)["event"])
    return _answer(update(forecast_id, body, _login_name(request)))


@router.delete("/{forecast_id}")
def delete_forecast(forecast_id: str, request: Request, _role: str = Depends(_furcaster)) -> Response:
    _may_write(request, _find(forecast_id)["event"])
    content.delete_forecast(forecast_id)
    return _answer({"deleted": forecast_id})
