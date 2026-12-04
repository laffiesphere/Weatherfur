"""Like or dislike a forecast (2026-12-04): ``POST /api/feedback``.

The buttons under an event's forecast (``static/feedback.js``). A dislike can
say what was wrong; the admin reads it all on the Feedback tab.

A vote is kept under a random id the browser makes up, so changing one's mind
replaces it. No address is stored, nor anything else about who sent it.
"""

from __future__ import annotations

import sqlite3
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app import content, events, ratelimit

router = APIRouter(include_in_schema=False)

#: Votes one address may send in ten minutes: a con shares one Wi-Fi.
limiter = ratelimit.SlidingWindowLimiter(60, window=600)


class Vote(BaseModel):
    id: str = Field(pattern="^[0-9a-f]{32}$")
    event: str = Field(max_length=48)
    vote: Literal["up", "down"]
    text: str = Field(default="", max_length=1000)


@router.post("/api/feedback", status_code=204)
def send(body: Vote, request: Request) -> Response:
    event = events.get(body.event)
    if event is None:
        raise HTTPException(status_code=404, detail="No such event")
    allowed, _, retry_after = limiter.check(ratelimit.client_key(request))
    if not allowed:
        raise HTTPException(status_code=429, detail="Too many votes", headers={"Retry-After": str(retry_after)})
    text = body.text.strip() if body.vote == "down" else ""
    try:
        content.put_feedback(body.id, event.slug, body.vote, text)
    except (content.ContentError, sqlite3.Error) as exc:
        raise HTTPException(status_code=503, detail="Could not save this right now") from exc
    return Response(status_code=204)
