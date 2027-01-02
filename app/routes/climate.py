"""The JSON of the climate page (app/climate)."""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse

from app import climate
from app.climate import data as climate_data
from app.config import settings
from app.routes.common import SlugParam, SuitParam, suit_profile

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/api/climate/world", include_in_schema=False)
def get_climate_world() -> JSONResponse:
    """The climate page's world map: dangerous humid heat days and warming
    per country and scenario (CCKP, app/climate/cckp.py)."""
    from app.climate import cckp  # noqa: PLC0415

    payload = cckp.world() if settings.climate.enabled else None
    return JSONResponse({"available": payload is not None, **(payload or {})}, headers={"Cache-Control": "public, max-age=3600"})


@router.get("/api/climate/normals", include_in_schema=False)
def get_climate_normals(event: str = SlugParam) -> JSONResponse:
    """The climate diagram on /climate: an event's place, month by month,
    1991-2020 (app/climate/normals.py). The first ask starts a one-off fetch
    and answers ``preparing``; the page asks again."""
    from app.climate import normals  # noqa: PLC0415

    if not settings.climate.enabled:
        return JSONResponse({"available": False}, headers={"Cache-Control": "no-store"})
    found = next((e for e in climate.places() if e.slug == (event or "").lower()), None)
    if found is None:
        raise HTTPException(status_code=404, detail="No such event in the climate view")
    payload = normals.for_event(found)
    cache = "public, max-age=3600" if payload.get("available") else "no-store"
    return JSONResponse(payload, headers={"Cache-Control": cache})


@router.get("/api/climate", include_in_schema=False)
def get_climate(
    lang: str = Query("en", pattern="^(en|de)$"),
    suit: Optional[str] = SuitParam,
    event: Optional[str] = SlugParam,
    scenarios: bool = Query(False, description="with event: the SSPs to 2100 instead"),
) -> JSONResponse:
    """The climate view (app/climate): every event's place, then, now and
    soon, scored with the visitor's suit. Without ``event`` only the list of
    places (cheap); with it that event's periods, with ``scenarios`` its
    four SSPs to 2100 (asked for when the page opens them). Page plumbing
    like /api/summary."""
    if event:
        found = next((e for e in climate.places() if e.slug == event.lower()), None)
        if found is None:
            raise HTTPException(status_code=404, detail="No such event in the climate view")
        if scenarios:
            from app.climate import projection  # noqa: PLC0415

            try:
                result = projection.scenarios(found, suit_profile(suit), lang)
            except Exception:  # noqa: BLE001 - an extra, never an outage
                logger.exception("Climate scenarios for %s failed", found.slug)
                result = None
            payload = {"available": result is not None, **(result or {})}
            return JSONResponse(payload, headers={"Cache-Control": "public, max-age=900"})
        payload = climate.status(found, suit_profile(suit), lang)
        return JSONResponse(payload, headers={"Cache-Control": "public, max-age=900"})
    places = [
        {
            "slug": e.slug,
            "name": e.name,
            "short_name": e.short_name,
            "tier": e.tier,
            "city": e.city or e.location_name,
            "country": e.country,
            "start": e.start.astimezone(e.tz).isoformat(),
            "end": e.end.astimezone(e.tz).isoformat(),
            "sample": bool(e.sample),
            "href": f"/e/{e.slug}",
        }
        for e in climate.places()
    ]
    return JSONResponse(
        {
            "enabled": settings.climate.enabled,
            "places": places,
            "periods": {
                "then": list(settings.climate.then_years),
                "now": [climate_data.clim.base_years()[0], climate_data.clim.base_years()[-1]],
                "soon": list(settings.climate.future_years),
            },
            "worker": climate_data.refresher.status(),
        },
        headers={"Cache-Control": "public, max-age=300"},
    )
