"""Public API, version 2: the weather for any place.

Version 1 answers for the venue unless an event is named. Version 2 asks every
weather address where, and answers 400 without: ``lat`` and ``lon``, or ``event``.
The shapes of the answers are those of v1 (``api_v1`` builds them); the differences:

* ``meta.event`` is null for coordinates;
* ``/current`` says in ``source`` whether it was measured or is the forecast
  for this hour (for coordinates it is always the forecast);
* ``/warnings`` is ``checked: false`` for coordinates: official warnings are
  not looked up for a place that nobody listed;
* no ``notice``: that field is v1's way to say that v2 exists.

Coordinates go through ``point.locate`` as for the widget: rounded, charged, and
stopped when the free day is used (docs/specs/2027-01-02-api-limits-and-tokens.md).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from app import api_v1, schemas
from app.api_v1 import EventQuery, LanguageQuery, SuitQuery, WindUnitQuery, _cache, point_answer
from app.config import settings
from app.cons import events
from app.dwd import mosmix
from app.models import OBSERVED_SOURCES
from app.providers import openmeteo
from app.weather import point, service

router = APIRouter(prefix="/api/v2", tags=["Public API v2"])

RESPONSES = {
    **api_v1.RESPONSES,
    400: {"model": schemas.Problem, "description": "No place: give lat and lon, or event"},
    404: {"model": schemas.Problem},
    422: {"model": schemas.Problem},
}

#: Only the fields that were set go out (api_v1.LEAN): v1's ``notice`` is never set here.
LEAN = api_v1.LEAN
EXAMPLE = "lat=53.55&lon=10.0"


@dataclass
class Location:
    """Where a request asks about: an event, or coordinates."""

    event: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None


def location(
    request: Request,
    lat: Optional[float] = Query(None, ge=-90, le=90, description="Decimal degrees. With `lon`; or give `event`.", examples=[53.55]),
    lon: Optional[float] = Query(None, ge=-180, le=180, description="Decimal degrees", examples=[10.0]),
    event: Optional[str] = EventQuery,
) -> Location:
    """The place of a request, or the error that says what is missing."""
    path = request.url.path
    if event and (lat is not None or lon is not None):
        raise HTTPException(status_code=422, detail="Give an event or coordinates, not both")
    if event:
        found = events.get(event)
        if found is not None and found.remote:
            # Another instance's event: its forecast is loaded there, not here.
            raise HTTPException(status_code=404, detail=f"This event is on its own site: {found.remote_url}")
        return Location(event=event)
    if lat is None and lon is None:
        raise HTTPException(
            status_code=400,
            detail=f"No place given. Add lat and lon, for example {path}?{EXAMPLE}, "
            f"or an event, for example {path}?event=<slug>. The events are listed at /api/v2/events.",
        )
    if lat is None or lon is None:
        raise HTTPException(
            status_code=400,
            detail=f"Give both lat and lon, for example {path}?{EXAMPLE}. Only {'lat' if lat is not None else 'lon'} was given.",
        )
    return Location(lat=lat, lon=lon)


Where = Depends(location)


def _summary(where: Location, lang: str, suit: Optional[str] = None) -> Dict[str, Any]:
    """The payload the builders of v1 read, for an event or for coordinates."""
    if where.event:
        return api_v1._summary(lang, suit, where.event)
    profile = api_v1._profile(suit)
    try:
        place, _station, _km = point.locate(where.lat, where.lon)
        # Over the horizon /point uses, so that one place is loaded once for all addresses.
        with openmeteo.adhoc_places():
            payload = service.build_summary(
                lang, place, profile=profile, hours=mosmix.FULL_HORIZON_HOURS, lean=True
            )
    except point.PointError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
    payload["event"] = None
    if payload["current"] is None and not payload["daily"]:
        raise HTTPException(status_code=502, detail="The forecast for this place is unavailable right now")
    return payload


def _with_source(current: Optional[schemas.CurrentConditions], payload: Dict[str, Any]):
    """Says in ``source`` whether "now" was measured or is the forecast for this hour."""
    if current is not None:
        observed = (payload.get("current") or {}).get("source") in OBSERVED_SOURCES
        current.source = "observed" if observed else "forecast"
    return current


@router.get(
    "/fsi",
    response_model=schemas.FsiNow,
    responses=RESPONSES,
    summary="Current Fursuiting Index for a place",
    description="The headline score with its band, advice and sub-scores. Give `lat` and `lon`, or an `event`.",
    **LEAN,
)
def get_fsi(
    response: Response,
    where: Location = Where,
    lang: str = LanguageQuery,
    suit: Optional[str] = SuitQuery,
) -> schemas.FsiNow:
    result = api_v1._fsi(_summary(where, lang, suit))
    if result is None:
        raise HTTPException(status_code=503, detail="No index available right now")
    _cache(response)
    return result


@router.get(
    "/current",
    response_model=schemas.CurrentConditions,
    responses=RESPONSES,
    summary="Conditions now",
    description="The station report for an event, the forecast for this hour for coordinates: `source` says which.",
    **LEAN,
)
def get_current(
    response: Response,
    where: Location = Where,
    lang: str = LanguageQuery,
    wind_unit: str = WindUnitQuery,
) -> schemas.CurrentConditions:
    payload = _summary(where, lang)
    result = _with_source(api_v1._current(payload, wind_unit), payload)
    if result is None:
        raise HTTPException(status_code=503, detail="No conditions available right now")
    _cache(response)
    return result


@router.get(
    "/forecast",
    response_model=schemas.Forecast,
    responses=RESPONSES,
    summary="Hourly forecast with the index per hour",
    **LEAN,
)
def get_forecast(
    response: Response,
    where: Location = Where,
    hours: int = Query(24, ge=1, le=120, description="How many hours from now"),
    lang: str = LanguageQuery,
    wind_unit: str = WindUnitQuery,
    suit: Optional[str] = SuitQuery,
) -> schemas.Forecast:
    payload = _summary(where, lang, suit)
    _cache(response)
    return api_v1._forecast(payload, hours, wind_unit)


@router.get(
    "/daily",
    response_model=schemas.Daily,
    responses=RESPONSES,
    summary="Per-day summary with the best and worst hour",
    **LEAN,
)
def get_daily(
    response: Response,
    where: Location = Where,
    lang: str = LanguageQuery,
    wind_unit: str = WindUnitQuery,
    suit: Optional[str] = SuitQuery,
) -> schemas.Daily:
    payload = _summary(where, lang, suit)
    _cache(response)
    return api_v1._daily(payload, wind_unit)


@router.get(
    "/warnings",
    response_model=schemas.Warnings,
    responses=RESPONSES,
    summary="Active official warnings",
    description="Official warnings, as the service issued them: pass on `issuer`, `sent` and `via`. "
    "Not looked up for coordinates: `checked` is false, and an empty list says nothing.",
    **LEAN,
)
def get_warnings(response: Response, where: Location = Where, lang: str = LanguageQuery) -> schemas.Warnings:
    payload = _summary(where, lang)
    _cache(response)
    return api_v1._warnings(payload)


@router.get(
    "/overview",
    response_model=schemas.Overview,
    responses=RESPONSES,
    summary="Everything at once, for a full dashboard",
    **LEAN,
)
def get_overview(
    response: Response,
    where: Location = Where,
    hours: int = Query(24, ge=1, le=120),
    lang: str = LanguageQuery,
    wind_unit: str = WindUnitQuery,
    suit: Optional[str] = SuitQuery,
) -> schemas.Overview:
    payload = _summary(where, lang, suit)
    _cache(response)
    result = api_v1._overview(payload, hours, wind_unit)
    _with_source(result.current, payload)
    return result


@router.get(
    "/point",
    response_model=schemas.PointForecast,
    response_model_by_alias=True,
    response_model_exclude={"notice"},
    responses=RESPONSES,
    summary="Index and weather for a place and a stretch of time",
    description="The forecast behind the widget (`/widget`), for `lat` and `lon` or an `event`. "
    "Without `start` and `end`, the next 24 hours. With them, your range plus `margin` hours "
    "either side (default 4); `hours[].in_range` marks your own hours and `summary` covers only those.",
)
def get_point(
    response: Response,
    where: Location = Where,
    start: Optional[str] = Query(None, max_length=40, examples=["2027-08-20T14:00"]),
    end: Optional[str] = Query(None, max_length=40, examples=["2027-08-20T18:00"]),
    margin: int = Query(
        point.DEFAULT_MARGIN_HOURS, ge=0, le=point.MAX_MARGIN_HOURS,
        description="Hours added before start and after end",
    ),
    lang: str = LanguageQuery,
    suit: Optional[str] = SuitQuery,
) -> Dict[str, Any]:
    return point_answer(response, where.lat, where.lon, start, end, margin, lang, suit, where.event)


@router.get(
    "/scale",
    response_model=schemas.Scale,
    responses=api_v1.RESPONSES,
    summary="The index scale and its colours",
    **LEAN,
)
def get_scale(response: Response, lang: str = LanguageQuery) -> schemas.Scale:
    _cache(response)
    return api_v1._scale(api_v1._summary(lang))


@router.get(
    "/events",
    response_model=schemas.ApiEvents,
    responses={503: {"model": schemas.Problem}},
    summary="The events of this instance",
    description="Those that have not ended, soonest first. Use a `slug` as `event` at the other addresses. "
    "Events of other instances are not listed here; ask their own site.",
)
def get_events(request: Request, response: Response) -> Dict[str, Any]:
    base = (settings.site.public_url or str(request.base_url)).rstrip("/")
    listed = []
    for event in events.listed(datetime.now(timezone.utc)):
        # Only this instance's own, as the hub's manifest does.
        if event.sample or event.remote:
            continue
        tz = event.tz
        dates = event.local_dates()
        listed.append(
            {
                "slug": event.slug,
                "name": event.name,
                "short_name": event.short_name,
                "start": event.start.astimezone(tz).isoformat(),
                "end": event.end.astimezone(tz).isoformat(),
                "dates": [dates[0].isoformat(), dates[-1].isoformat()],
                "timezone": event.timezone,
                "city": event.city,
                "country": event.country,
                "latitude": event.latitude,
                "longitude": event.longitude,
                "url": f"{base}/e/{event.slug}",
            }
        )
    response.headers["Cache-Control"] = "public, max-age=300"
    return {"events": listed, "count": len(listed)}
