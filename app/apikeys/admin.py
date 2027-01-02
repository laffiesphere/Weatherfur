"""The admin's "API access" page (2027-01-02): the API's tokens.

Under ``/admin/api/api-access``, for the admin only (the same guard as the
other admin routers: home network or Cloudflare Access, a login, and the
site's own header on every write). A new token is in the answer once and
nowhere else: the server keeps only its hash.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import auth, content
from app.apikeys import keyrequests, tokens, usage
from app.config import settings

admin_router = APIRouter(prefix="/admin/api/api-access", include_in_schema=False)
_admin = auth.require("admin")

#: A new token is in some answers: never kept by a cache.
NO_STORE = {"Cache-Control": "no-store"}


class NewToken(BaseModel):
    name: str = Field("", max_length=80)
    purpose: str = Field("", max_length=400)
    email: str = Field("", max_length=200)
    limit: Optional[int] = Field(None, ge=1, le=10_000_000)


class Decision(BaseModel):
    note: str = Field("", max_length=300)


class NewLimit(BaseModel):
    limit: Optional[int] = Field(None, ge=1, le=10_000_000)


def _row(row: Dict[str, Any], totals: Dict[str, Dict[str, int]]) -> Dict[str, Any]:
    seen = totals.get(row["id"], {})
    own = row.get("day_limit")
    return {
        "id": row["id"],
        "name": row["name"],
        "purpose": row["purpose"],
        "contact": tokens.owner_contact(row),
        "status": row["status"],
        "limit": int(own) if own else tokens.default_limit(),
        "own_limit": bool(own),
        "today": seen.get("today", 0),
        "month": seen.get("month", 0),
        "created": row["created"],
    }


def _listing() -> Dict[str, Any]:
    totals = usage.totals()
    return {
        "tokens": [_row(r, totals) for r in tokens.rows()],
        "default_limit": tokens.default_limit(),
        "day_limit": int(settings.api.daily_limit),
        "requests": keyrequests.waiting(),
    }


def _answer(data: Dict[str, Any], **extra: Any) -> JSONResponse:
    return JSONResponse({**data, **extra}, headers=NO_STORE)


def _known(token_id: str) -> Dict[str, Any]:
    row = content.get_token(token_id)
    if row is None:
        raise HTTPException(status_code=404, detail="No such token")
    return row


@admin_router.get("")
def listing(_role: str = Depends(_admin)) -> JSONResponse:
    return _answer(_listing())


@admin_router.post("/tokens")
def make(body: NewToken, _role: str = Depends(_admin)) -> JSONResponse:
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Give the token a name")
    token_id, token = tokens.create(name, body.purpose, body.email, body.limit, note="by hand")
    return _answer(_listing(), token=token, token_id=token_id)


@admin_router.post("/tokens/{token_id}/limit")
def change_limit(token_id: str, body: NewLimit, _role: str = Depends(_admin)) -> JSONResponse:
    _known(token_id)
    tokens.set_limit(token_id, body.limit)
    return _answer(_listing())


@admin_router.post("/tokens/{token_id}/stop")
def stop(token_id: str, _role: str = Depends(_admin)) -> JSONResponse:
    _known(token_id)
    tokens.set_status(token_id, tokens.STOPPED)
    return _answer(_listing())


@admin_router.post("/tokens/{token_id}/start")
def start(token_id: str, _role: str = Depends(_admin)) -> JSONResponse:
    _known(token_id)
    tokens.set_status(token_id, tokens.ACTIVE)
    return _answer(_listing())


@admin_router.post("/tokens/{token_id}/delete")
def delete(token_id: str, _role: str = Depends(_admin)) -> JSONResponse:
    """Only a stopped one, so that a working program is never cut off by one click."""
    if _known(token_id)["status"] != tokens.STOPPED:
        raise HTTPException(status_code=409, detail="Stop the token first")
    tokens.delete(token_id)
    return _answer(_listing())


@admin_router.post("/tokens/{token_id}/replace")
def replace(token_id: str, _role: str = Depends(_admin)) -> JSONResponse:
    _known(token_id)
    token = tokens.replace(token_id)
    return _answer(_listing(), token=token, token_id=token_id)


def _open_request(request_id: str, *, approved_ok: bool = False) -> Dict[str, Any]:
    row = content.get_api_request(request_id)
    if row is None or (row["status"] != "open" and not (approved_ok and row["status"] == "approved")):
        raise HTTPException(status_code=404, detail="No such request waiting")
    return row


@admin_router.post("/requests/{request_id}/approve")
def approve(request_id: str, _role: str = Depends(_admin)) -> JSONResponse:
    """With email set up the developer gets a link. Otherwise (or when no
    letter may go) the link is in the answer, to pass on. Asked again for an
    approved request, it makes a new link: the old one stops."""
    link = keyrequests.approve(_open_request(request_id, approved_ok=True))
    return _answer(_listing(), link=link, request_id=request_id)


@admin_router.post("/requests/{request_id}/decline")
def decline(request_id: str, body: Decision, _role: str = Depends(_admin)) -> JSONResponse:
    keyrequests.decline(_open_request(request_id), body.note)
    return _answer(_listing())
