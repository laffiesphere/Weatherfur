"""Which furcaster looks after which event, and when (2026-12-26).

The furcasters send one or more of their own to an event for a stretch of
time, with a place to find them if they like ("Info desk"). The event's page
says who is there now, or who comes next, and pressing it shows their cards
(``static/askcard.js``). It is about people, not about the weather, so it
shows in every country.

Times are typed and kept on the event's own clock: whoever plans a con from
another time zone means the time there. Set at the furcaster desk by a role
with the permission ``duties`` (``app/permissions.py``).
"""

from __future__ import annotations

import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import auth, content, events, furcasters, permissions

logger = logging.getLogger(__name__)

#: The desk still lists one this long after it ended.
LISTED = timedelta(days=2)
#: Setting up and packing up: a little outside the event is fine.
AROUND = timedelta(days=2)


class DutyIn(BaseModel):
    event: str = Field(min_length=1, max_length=80)
    who: List[str] = Field(min_length=1, max_length=furcasters.MOST_NAMES)
    #: On the event's own clock, without a zone (YYYY-MM-DDTHH:MM).
    start: datetime
    end: datetime
    place: str = Field(default="", max_length=60)


def _times(item: Dict[str, Any], event: Any) -> Dict[str, datetime]:
    return {key: datetime.fromisoformat(item[key]).replace(tzinfo=event.tz) for key in ("start", "end")}


def _shown(item: Dict[str, Any], event: Any, now: datetime, faces: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    at = _times(item, event)
    return {
        "id": item["id"], "event": item["event"], "place": item.get("place", ""),
        "who": furcasters.faces_of(item["who"], faces),
        "start": at["start"].isoformat(), "end": at["end"].isoformat(),
        "active": at["start"] <= now < at["end"],
    }


def public(slug: str, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Who is there now and who still comes, soonest first."""
    now = now or datetime.now(timezone.utc)
    event = events.get(slug)
    if event is None:
        return []
    try:
        rows = content.duty_rows(event.slug)
        faces = furcasters.faces() if rows else {}
        found = [_shown(item, event, now, faces) for item in rows]
    except (content.ContentError, ValueError, KeyError) as exc:
        logger.error("Who is at %s: %s", slug, exc)
        return []
    return sorted((d for d in found if datetime.fromisoformat(d["end"]) > now),
                  key=lambda d: datetime.fromisoformat(d["start"]))


def desk_view(allowed: Optional[List[str]], now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    now = now or datetime.now(timezone.utc)
    faces, out = furcasters.faces(), []
    for item in content.duty_rows():
        event = events.get(item["event"])
        if event is None or (allowed is not None and event.slug not in allowed):
            continue
        shown = _shown(item, event, now, faces)
        end = datetime.fromisoformat(shown["end"])
        if end + LISTED > now:
            # As typed, for the form.
            out.append(dict(shown, over=end <= now, start_there=item["start"], end_there=item["end"]))
    return sorted(out, key=lambda d: d["start_there"])


def _checked(body: DutyIn, now: datetime) -> Dict[str, Any]:
    event = events.get(body.event)
    if event is None:
        raise HTTPException(status_code=422, detail="No such event")
    if body.start.tzinfo or body.end.tzinfo:
        raise HTTPException(status_code=422, detail="Times are the event's own, without a time zone")
    who = furcasters.clean_names(body.who)
    if not who:
        raise HTTPException(status_code=422, detail="Say who")
    start, end = body.start.replace(tzinfo=event.tz), body.end.replace(tzinfo=event.tz)
    if end <= start:
        raise HTTPException(status_code=422, detail="It has to end after it starts")
    if end <= now:
        raise HTTPException(status_code=422, detail="That time is already over")
    if start < event.start - AROUND or end > event.end + AROUND:
        raise HTTPException(status_code=422, detail="That is not during the event")
    return {"event": event.slug, "who": who, "place": " ".join(body.place.split()),
            "start": body.start.isoformat(timespec="minutes"), "end": body.end.isoformat(timespec="minutes")}


# ---------------------------------------------------------------- the desk's API

router = APIRouter(prefix="/furcaster/api/duties", include_in_schema=False)
_furcaster = auth.require("furcaster")


def _may(request: Request, *slugs: str) -> None:
    permissions.require(request, "duties")
    allowed = furcasters.allowed_events(request, "duties")
    if allowed is not None and any(slug not in allowed for slug in slugs):
        raise HTTPException(status_code=403, detail="Your Discord role is for another con.")


def _find(duty_id: str) -> Dict[str, Any]:
    for item in content.duty_rows():
        if item["id"] == duty_id:
            return item
    raise HTTPException(status_code=404, detail="No such entry")


def _answer(payload: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(payload, status_code=status, headers={"Cache-Control": "no-store"})


@router.get("")
def list_duties(request: Request, _role: str = Depends(_furcaster)) -> Response:
    return _answer({"duties": desk_view(furcasters.allowed_events(request, "duties"))})


@router.post("")
def post_duty(body: DutyIn, request: Request, _role: str = Depends(_furcaster)) -> Response:
    _may(request, body.event)
    item = dict(_checked(body, datetime.now(timezone.utc)), id=f"fd{secrets.token_hex(5)}")
    content.put_duty(item)
    logger.info("%s at %s from %s", ", ".join(item["who"]), item["event"], item["start"])
    return _answer(item, status=201)


@router.put("/{duty_id}")
def put_duty(duty_id: str, body: DutyIn, request: Request, _role: str = Depends(_furcaster)) -> Response:
    _may(request, body.event, _find(duty_id)["event"])
    item = dict(_checked(body, datetime.now(timezone.utc)), id=duty_id)
    content.put_duty(item)
    return _answer(item)


@router.delete("/{duty_id}")
def delete_duty(duty_id: str, request: Request, _role: str = Depends(_furcaster)) -> Response:
    _may(request, _find(duty_id)["event"])
    content.delete_duty(duty_id)
    return _answer({"deleted": duty_id})
