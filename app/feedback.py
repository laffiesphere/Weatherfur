"""How happy someone was with a forecast: ``POST /api/feedback``.

The card on an event's pages (``static/feedback.js``): a slider from 1 (very
unhappy) to 5 (very happy), since 2026-12-13, and a few words if they like.
It replaced a like and a dislike (2026-12-04); those answers are kept and
count as 4 and 2 (``app/content.py``). The admin reads it all on the
Feedback tab, ``content.feedback_summary()`` per event.

An answer is kept under a random id the browser makes up, so changing one's
mind replaces it. No address is stored, nor anything else about who sent it.
"""

from __future__ import annotations

import sqlite3
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, StrictInt, model_validator

from app import content, events, ratelimit

router = APIRouter(include_in_schema=False)

#: Answers one address may send in ten minutes: a con shares one Wi-Fi.
limiter = ratelimit.SlidingWindowLimiter(60, window=600)

#: A page loaded before the slider, still open in a tab, sends its old
#: thumb; it is taken as what the old answers count as.
_OLD_THUMB = {"up": content.LIKE_AS_HAPPY, "down": content.DISLIKE_AS_HAPPY}


class Answer(BaseModel):
    id: str = Field(pattern="^[0-9a-f]{32}$")
    event: str = Field(max_length=48)
    # A whole number from the slider; "4" or true is a broken client, not a 4.
    happy: Optional[StrictInt] = Field(default=None, ge=content.HAPPY_MIN, le=content.HAPPY_MAX)
    vote: Optional[Literal["up", "down"]] = None  # the old buttons
    text: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def _one_answer(self) -> "Answer":
        if (self.happy is None) == (self.vote is None):
            raise ValueError("send happy, 1 to 5")
        return self


@router.post("/api/feedback", status_code=204)
def send(body: Answer, request: Request) -> Response:
    event = events.get(body.event)
    if event is None:
        raise HTTPException(status_code=404, detail="No such event")
    allowed, _, retry_after = limiter.check(ratelimit.client_key(request))
    if not allowed:
        raise HTTPException(status_code=429, detail="Too many answers", headers={"Retry-After": str(retry_after)})
    happy = body.happy if body.happy is not None else _OLD_THUMB[body.vote]
    try:
        content.put_feedback(body.id, event.slug, happy, body.text.strip())
    except (content.ContentError, sqlite3.Error) as exc:
        raise HTTPException(status_code=503, detail="Could not save this right now") from exc
    return Response(status_code=204)
