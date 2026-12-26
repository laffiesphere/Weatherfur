"""Whom to ask about the weather of an event (2026-12-26).

A furcaster puts themselves down as a contact for a con, on site or from
afar, and takes themselves off again. No times to keep: it holds until the
con is over. The event's page names them, and pressing the names shows their
cards with the contact each prefers (``static/askcard.js``; the preference is
on the card, ``app/furcards.py``). About people, not the weather, so it shows
in every country.

Everyone answers for themselves: with a Discord login only one's own name
goes on or off. The shared password does not say who is there, so it takes
the name picked at the desk. A role that may edit everyone's card may also
take others off. The permission is ``contacts`` (``app/permissions.py``).
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import auth, content, events, furcards, furcasters, permissions

logger = logging.getLogger(__name__)

#: More than this for one event is a mistake or a joke.
MOST = 30


def _listed(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """With their faces, those on site first."""
    faces = furcasters.faces() if rows else {}
    found = [dict(furcasters.faces_of([row["who"]], faces)[0], onsite=bool(row["onsite"])) for row in rows]
    return sorted(found, key=lambda c: not c["onsite"])


def public(slug: str, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Whom an event's page names; nobody once it is over."""
    event = events.get(slug)
    if event is None or event.end <= (now or datetime.now(timezone.utc)):
        return []
    try:
        return _listed(content.contact_rows(event.slug))
    except content.ContentError as exc:
        logger.error("Contacts for %s: %s", slug, exc)
        return []


# ---------------------------------------------------------------- the desk's API

router = APIRouter(prefix="/furcaster/api/contacts", include_in_schema=False)
_furcaster = auth.require("furcaster")


class ContactIn(BaseModel):
    event: str = Field(min_length=1, max_length=80)
    onsite: bool
    #: Who is at the desk; only the shared password needs it.
    name: str = Field(default="", max_length=40)


def _me(request: Request) -> str:
    """The name of a Discord login, as on their card; "" for the password."""
    info = permissions.session(request)
    if not info.get("id"):
        return ""
    own = next((card["name"] for card in furcards.cards() if card.get("owner") == info["id"]), "")
    return own or " ".join(info.get("name", "").split()) or "Furcaster"


def _may(request: Request, slug: str) -> None:
    permissions.require(request, "contacts")
    allowed = furcasters.allowed_events(request, "contacts")
    if allowed is not None and slug not in allowed:
        raise HTTPException(status_code=403, detail="Your Discord role is for another con.")


def _answer(request: Request, slug: str) -> JSONResponse:
    me = _me(request)
    return JSONResponse(
        {
            "contacts": _listed(content.contact_rows(slug)),
            "me": me,
            # Whether this login may take others off.
            "may_remove": not me or "cards_all" in permissions.of(request),
        },
        headers={"Cache-Control": "no-store"},
    )


@router.get("")
def list_contacts(request: Request, event: str = Query(..., max_length=80), _role: str = Depends(_furcaster)) -> Response:
    _may(request, event)
    return _answer(request, event)


@router.put("")
def put_contact(body: ContactIn, request: Request, _role: str = Depends(_furcaster)) -> Response:
    _may(request, body.event)
    event = events.get(body.event)
    if event is None or event.end <= datetime.now(timezone.utc):
        raise HTTPException(status_code=422, detail="There is no such event, or it is over")
    who = _me(request) or " ".join(body.name.split())
    if not who:
        raise HTTPException(status_code=422, detail="Say who you are: pick your name at the top or type it.")
    rows = content.contact_rows(event.slug)
    if len(rows) >= MOST and all(row["who"] != who for row in rows):
        raise HTTPException(status_code=409, detail="There are too many contacts for this event")
    content.put_contact(event.slug, who, body.onsite)
    logger.info("%s is a contact for %s, %s", who, event.slug, "on site" if body.onsite else "from afar")
    return _answer(request, event.slug)


@router.delete("")
def delete_contact(
    request: Request,
    event: str = Query(..., max_length=80),
    name: str = Query(..., max_length=40),
    _role: str = Depends(_furcaster),
) -> Response:
    _may(request, event)
    if _me(request) not in ("", name) and "cards_all" not in permissions.of(request):
        raise HTTPException(status_code=403, detail="Only they can take themselves off.")
    content.delete_contact(event, name)
    return _answer(request, event)
