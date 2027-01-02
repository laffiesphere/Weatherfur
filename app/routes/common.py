"""What the site's own addresses share: the parameters they read, the cache
header of everything that is ours, and which event pages had a warning."""

from __future__ import annotations

from typing import Dict, Optional, Tuple

from fastapi import HTTPException, Query

from app.cons import profiles
from app.weather import allergy


def suit_profile(text: Optional[str]) -> profiles.SuitProfile:
    try:
        return profiles.parse(text)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


SuitParam = Query(None, max_length=60, description="Suit profile, see /api/v1 docs")
AllergyParam = Query(None, max_length=80, description="Pollen allergies, e.g. birch,grasses (app/weather/allergy.py)")


def allergy_list(text: Optional[str]) -> Tuple[str, ...]:
    try:
        return allergy.parse(text)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


SlugParam = Query(None, max_length=48, pattern="^[a-z0-9][a-z0-9-]*$")


#: Whether an event's page had a warning bar when it was last asked for. Its
#: next reader's loading boxes leave room for one (_first_paint).
warned: Dict[str, bool] = {}


# Page markup and its scripts are versioned together. If a browser keeps a
# stale app.js while fetching fresh HTML it will look up elements that no
# longer exist and the page dies on load, so make both revalidate every time.
# ETags keep that to a cheap 304; these files are a few kilobytes.
REVALIDATE = "no-cache, must-revalidate"
