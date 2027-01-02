"""Public, versioned API.

Author: laffiesphere. Human-readable notes for consumers live at ``/api-docs``;
this module is the contract those notes describe.

Third parties (the EF app, bots, info screens) should build against ``/api/v1``
and nothing else. It is the whole published surface: the aggregate the frontend
reads and the map images it draws are deliberately absent from the schema,
because their shape and their cost are the site's own business. Everything here
is reshaped into the models in ``schemas.py`` and is safe to depend on.

Endpoints are deliberately narrow: ``/api/v1/fsi`` is a few hundred bytes,
where the internal aggregate is ~60 kB.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from app.weather import fsi as fsi_engine
from app import content, schemas
from app.cons import events, profiles
from app.weather import point, service, warnfeed
from app.desk import furcasters

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["Public API v1"])

#: Browser and CDN caching. DWD observations are hourly and the forecast is
#: four times a day, so a couple of minutes costs a consumer nothing.
CACHE_SECONDS = 120

#: What v1 tells its users (2027-01-02, docs/specs/2027-01-02-api-limits-and-tokens.md):
#: move to /api/v2. ``Deprecation`` is RFC 9745's date: the day v2 came, as "@" and
#: unix time. There is no end date yet; the maintainer sets one later.
DEPRECATION = "@1798848000"
DEPRECATION_LINK = '</api-docs#v2>; rel="deprecation"'
NOTICE = (
    "This is version 1 of the WeatherFur API: please move your script to /api/v2, "
    "which needs lat and lon or an event (see /api-docs#v2)."
)


def deprecated(response: Response) -> None:
    """Dependency of the weather addresses of v1: the headers of the notice. Not
    on the furcaster warnings, the manifest, the readings or the hub's addresses,
    which stay in v1."""
    response.headers["Deprecation"] = DEPRECATION
    response.headers["Link"] = DEPRECATION_LINK


def _noticed(result):
    """``result`` with the notice set. Set, not defaulted: the routes send only
    the fields that were set (LEAN), and the others send their defaults."""
    result.notice = NOTICE
    return result


#: For the weather addresses of v1.
OLD = {"dependencies": [Depends(deprecated)]}

LanguageQuery = Query("en", pattern="^(en|de)$", description="Language for generated text")

#: From the km/h the payload speaks in. The frontend keeps its own copy of these
#: two numbers in i18n.js: it already holds every hour of the forecast, so making
#: it ask the server again each time a reader taps "mph" would be a round trip to
#: multiply a number it was already looking at.
WIND_FACTORS = {"mph": 0.621371, "kn": 0.539957}

SuitQuery = Query(
    None,
    max_length=60,
    description="Score for a suit profile: a preset (none, partial, fullpartial, "
    "fullsuit) or the parts worn, comma-separated, from head, body, handpaws, "
    "feetpaws, tail. Default: fullsuit, the index as it has always been.",
    examples=["partial", "head,tail"],
)


def _profile(text: Optional[str]) -> profiles.SuitProfile:
    try:
        return profiles.parse(text)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


WindUnitQuery = Query(
    "kmh",
    pattern="^(kmh|mph|kn)$",
    description=(
        "Adds a converted pair of wind fields beside the km/h ones: mph gives "
        "wind_speed_mph/wind_gust_mph, kn gives wind_speed_kn/wind_gust_kn. "
        "The km/h fields are always there whatever you ask for."
    ),
)


def _wind(raw: Dict[str, Any], unit: str) -> Dict[str, float]:
    """The converted wind fields for `unit`, or nothing at all for plain km/h.

    Nothing at all is the point: the fields are left *unset* rather than set to
    None, and the routes below serialise with ``exclude_unset``, so a caller who
    never asked for knots never carries an empty knots field. Every other field
    on these models is passed explicitly, so nothing else is affected.
    """
    factor = WIND_FACTORS.get(unit)
    if factor is None:
        return {}
    return {
        f"wind_{kind}_{unit}": round(value * factor, 1)
        for kind, value in (
            ("speed", raw.get("wind_speed_kmh")),
            ("gust", raw.get("wind_gust_kmh")),
        )
        if value is not None
    }


EventQuery = Query(
    None,
    max_length=48,
    pattern="^[a-z0-9][a-z0-9-]*$",
    description="An event's slug, as in its page address `/e/{slug}`. Answers for its "
    "place, forecast models and warning areas instead of the venue's. Leave it out "
    "for the venue.",
    examples=["ef31"],
)


def _event(slug: Optional[str]):
    """The event a request names, or None for the venue. 404 for a slug that
    is not in the catalogue."""
    if not slug:
        return None
    found = events.get(slug)
    if found is None:
        raise HTTPException(status_code=404, detail="No such event")
    return found


def _event_place(found):
    try:
        return found.place()
    except LookupError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def _summary(lang: str, suit: Optional[str] = None, event: Optional[str] = None) -> Dict[str, Any]:
    """Fetch the internal payload, or fail loudly if every source is down."""
    found = _event(event)
    place = _event_place(found) if found is not None else None
    payload = service.build_summary(lang, place, profile=_profile(suit))
    if found is not None:
        payload["event"] = {"name": found.short_name or found.name, "short_name": found.short_name}
    if payload["current"] is None and not payload["daily"]:
        raise HTTPException(status_code=503, detail="No DWD data available right now")
    return payload


def event_window(found) -> tuple:
    """An event's start and end as the point forecast reads them: local
    date-times, the end exclusive. A sample in preview stands in the coming
    days (events.Event.stand_in)."""
    found = found.stand_in() or found
    tz = found.tz
    return found.start.astimezone(tz).isoformat(), found.end.astimezone(tz).isoformat()


def _meta(payload: Dict[str, Any]) -> schemas.Meta:
    location = payload["location"]
    return schemas.Meta(
        # None for coordinates (v2): nobody's event.
        event=(payload.get("event") or {}).get("name"),
        location=location["name"],
        latitude=location["latitude"],
        longitude=location["longitude"],
        timezone=location["timezone"],
        station_id=location["station_id"],
        generated_at=payload["generated_at"],
        language=payload["language"],
        attribution=payload["attribution"],
        degraded=payload["degraded"],
        suit=(payload.get("profile") or {}).get("token", profiles.DEFAULT_PRESET),
    )


def _band_key(score: float) -> str:
    for minimum, key, _color in fsi_engine.BANDS:
        if score >= minimum:
            return key
    return fsi_engine.BANDS[-1][1]


def _weather(raw: Optional[Dict[str, Any]]) -> schemas.Weather:
    raw = raw or {}
    return schemas.Weather(code=raw.get("code"), text=raw.get("text"), icon=raw.get("icon"))


def _fsi(payload: Dict[str, Any]) -> Optional[schemas.FsiNow]:
    raw = payload.get("fsi")
    if not raw:
        return None

    return schemas.FsiNow(
        score=raw["score"],
        band=raw["label"],
        band_key=_band_key(raw["score"]),
        color=raw["color"],
        advice=raw["advice"],
        easter_egg=raw.get("easter_egg"),
        wetbulb_c=raw.get("wetbulb"),
        effective_wetbulb_c=raw.get("effective_wetbulb"),
        dewpoint_c=raw.get("dewpoint"),
        observed_at=(payload.get("current") or {}).get("time_local"),
        subscores=[
            schemas.SubScore(
                key=key,
                label=value["label"],
                score=value["score"],
                weight=value["weight"],
                reason=value["reason"],
            )
            for key, value in raw["subscores"].items()
        ],
        meta=_meta(payload),
    )


def _current(payload: Dict[str, Any], wind_unit: str = "kmh") -> Optional[schemas.CurrentConditions]:
    raw = payload.get("current")
    if not raw:
        return None

    return schemas.CurrentConditions(
        observed_at=raw["time_local"],
        temperature_c=raw.get("temperature"),
        dewpoint_c=raw.get("dewpoint"),
        humidity_percent=raw.get("humidity"),
        wind_speed_kmh=raw.get("wind_speed_kmh"),
        wind_gust_kmh=raw.get("wind_gust_kmh"),
        **_wind(raw, wind_unit),
        wind_direction_deg=raw.get("wind_direction"),
        wind_direction=raw.get("wind_direction_name"),
        beaufort=raw.get("beaufort"),
        pressure_hpa=raw.get("pressure"),
        cloud_cover_percent=raw.get("cloud_cover"),
        precipitation_mm=raw.get("precipitation"),
        visibility_m=raw.get("visibility"),
        weather=_weather(raw.get("weather")),
        meta=_meta(payload),
    )


def _forecast(payload: Dict[str, Any], hours: int, wind_unit: str = "kmh") -> schemas.Forecast:
    # The scored series carries the hours of today that have already gone by so
    # the site can grey them out behind a "now" marker. ``hours`` means hours
    # from now, so those are skipped rather than spent against the horizon.
    now = service.hour_now()
    upcoming = [
        entry for entry in payload["fsi_series"] if datetime.fromisoformat(entry["time"]) >= now
    ]

    entries: List[schemas.ForecastHour] = [
        schemas.ForecastHour(
            time=entry.get("time_local") or entry["time"],
            score=entry["score"],
            band=entry["label"],
            color=entry["color"],
            temperature_c=entry.get("temperature"),
            humidity_percent=entry.get("humidity"),
            wind_speed_kmh=entry.get("wind_speed_kmh"),
            wind_gust_kmh=entry.get("wind_gust_kmh"),
            **_wind(entry, wind_unit),
            precipitation_mm=entry.get("precipitation"),
            precipitation_probability=entry.get("precipitation_prob"),
            thunder_probability=entry.get("thunder_prob"),
            weather=_weather(entry.get("weather")),
        )
        for entry in upcoming[:hours]
    ]

    return schemas.Forecast(
        hours=entries, issued_at=payload.get("forecast_issued"), meta=_meta(payload)
    )


def _daily(payload: Dict[str, Any], wind_unit: str = "kmh") -> schemas.Daily:
    days = [
        schemas.DailyEntry(
            date=day["date"],
            weekday=day["weekday"],
            partial=day["partial"],
            hour_count=day["hour_count"],
            temperature_max_c=day.get("temp_max"),
            temperature_min_c=day.get("temp_min"),
            precipitation_mm=day.get("precipitation"),
            precipitation_probability=day.get("precipitation_prob"),
            thunder_probability=day.get("thunder_prob"),
            wind_speed_kmh=day.get("wind_speed_kmh"),
            wind_gust_kmh=day.get("wind_gust_kmh"),
            **_wind(day, wind_unit),
            wind_direction_deg=day.get("wind_direction"),
            wind_direction=day.get("wind_direction_name"),
            humidity_percent=day.get("humidity"),
            sunshine_hours=day.get("sunshine_hours"),
            weather=_weather(day.get("weather")),
            fsi_max=day.get("fsi_max"),
            fsi_min=day.get("fsi_min"),
            fsi_avg=day.get("fsi_avg"),
            best_hour=day.get("fsi_best_hour"),
            worst_hour=day.get("fsi_worst_hour"),
            best_window=_window(day.get("fsi_best_window")),
            worst_window=_window(day.get("fsi_worst_window")),
            good_windows=_windows(day.get("fsi_good_windows")),
            avoid_windows=_windows(day.get("fsi_avoid_windows")),
        )
        for day in payload["daily"]
    ]
    return schemas.Daily(days=days, meta=_meta(payload))


def _warnings(payload: Dict[str, Any]) -> schemas.Warnings:
    items = [
        schemas.WarningItem(
            event=warning["event"],
            label=warning["event_en"],
            kind=warning["kind"],
            severity=warning["severity"],
            advance=warning.get("advance", False),
            level=warning["level"],
            hazard=warning.get("hazard", warning["kind"] != "fog"),
            color=warning["color"],
            region=warning["region"],
            start=warning.get("start"),
            end=warning.get("end"),
            headline=warning["headline"],
            description=warning["description"],
            instruction=warning["instruction"],
            issuer=warning.get("issuer") or "Deutscher Wetterdienst",
            sent=warning.get("sent"),
            web=warning.get("web") or None,
            language=warning.get("language") or "de",
        )
        for warning in payload["warnings"]
    ]
    issuer = payload.get("warnings_issuer") or {}
    return schemas.Warnings(
        warnings=items, count=len(items), meta=_meta(payload),
        checked=payload.get("warnings_scope") is not None,
        source=issuer.get("name"), source_url=issuer.get("url"), via=issuer.get("via"),
    )


def _scale(payload: Dict[str, Any]) -> schemas.Scale:
    return schemas.Scale(
        bands=[schemas.Band(**band) for band in payload["bands"]],
        suitable_from=service.SUITABLE,
        meta=_meta(payload),
    )


def _window(raw: Optional[Dict[str, Any]]) -> Optional[schemas.Window]:
    if not raw:
        return None
    return schemas.Window(
        start=raw["start"], end=raw["end"], hours=raw["hours"], score=raw["peak_score"]
    )


def _windows(raw: Optional[List[Dict[str, Any]]]) -> List[schemas.Window]:
    return [_window(item) for item in raw or []]


def _cache(response: Response) -> None:
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"


RESPONSES = {503: {"model": schemas.Problem}, 429: {"model": schemas.RateLimited}}

#: Every field on every model below is passed explicitly by the builders above,
#: so "unset" means exactly one thing: a converted wind field for a unit this
#: caller did not ask for. Dropping those is why a plain request is byte for
#: byte what it always was. Anything added to a model later must be passed the
#: same way, or it will quietly stop appearing.
LEAN = {"response_model_exclude_unset": True}


@router.get(
    "/fsi",
    **OLD,
    response_model=schemas.FsiNow,
    responses=RESPONSES,
    summary="Current Fursuiting Index",
    description="The headline score with its band, advice and sub-scores. "
    "A few hundred bytes: made for bots, widgets and status pages.",
)
def get_fsi(
    response: Response,
    lang: str = LanguageQuery,
    suit: Optional[str] = SuitQuery,
    event: Optional[str] = EventQuery,
) -> schemas.FsiNow:
    payload = _summary(lang, suit, event)
    result = _fsi(payload)
    if result is None:
        raise HTTPException(status_code=503, detail="No index available right now")
    _cache(response)
    return _noticed(result)


@router.get(
    "/current",
    **OLD,
    response_model=schemas.CurrentConditions,
    responses=RESPONSES,
    summary="Current observed conditions",
    description="The latest hourly surface observation from the DWD station.",
    **LEAN,
)
def get_current(
    response: Response,
    lang: str = LanguageQuery,
    wind_unit: str = WindUnitQuery,
    event: Optional[str] = EventQuery,
) -> schemas.CurrentConditions:
    payload = _summary(lang, None, event)
    result = _current(payload, wind_unit)
    if result is None:
        raise HTTPException(status_code=503, detail="No observation available right now")
    _cache(response)
    return _noticed(result)


@router.get(
    "/forecast",
    **OLD,
    response_model=schemas.Forecast,
    responses=RESPONSES,
    summary="Hourly forecast with the index per hour",
    **LEAN,
)
def get_forecast(
    response: Response,
    hours: int = Query(24, ge=1, le=120, description="How many hours from now"),
    lang: str = LanguageQuery,
    wind_unit: str = WindUnitQuery,
    suit: Optional[str] = SuitQuery,
    event: Optional[str] = EventQuery,
) -> schemas.Forecast:
    payload = _summary(lang, suit, event)
    _cache(response)
    return _noticed(_forecast(payload, hours, wind_unit))


@router.get(
    "/daily",
    **OLD,
    response_model=schemas.Daily,
    responses=RESPONSES,
    summary="Per-day summary with the best and worst hour",
    **LEAN,
)
def get_daily(
    response: Response,
    lang: str = LanguageQuery,
    wind_unit: str = WindUnitQuery,
    suit: Optional[str] = SuitQuery,
    event: Optional[str] = EventQuery,
) -> schemas.Daily:
    payload = _summary(lang, suit, event)
    _cache(response)
    return _noticed(_daily(payload, wind_unit))


@router.get(
    "/warnings",
    **OLD,
    response_model=schemas.Warnings,
    responses=RESPONSES,
    summary="Active official warnings",
    description="From DWD in Germany and the national service elsewhere, worded as they "
    "issued them; only `label` is ours. An empty list means \"no warnings\" only when "
    "`checked` is true. Pass on `issuer`, `sent` and, where there is one, `via` with its "
    "note: the services ask for it. Warnings sit beside the score and do not "
    "change it. Combine them yourself if you need to.",
)
def get_warnings(
    response: Response, lang: str = LanguageQuery, event: Optional[str] = EventQuery
) -> schemas.Warnings:
    payload = _summary(lang, None, event)
    _cache(response)
    return _noticed(_warnings(payload))


# ---------------------------------------------------------------- furcaster warnings (2026-12-04)

#: Shorter than the rest: "suits inside now" should not wait two minutes.
NOTICE_CACHE = "public, max-age=60"

NoticeEventQuery = Query(
    ...,
    max_length=48,
    pattern="^[a-z0-9][a-z0-9-]*$",
    description="The event's slug, as in its page address `/e/{slug}`.",
    examples=["ef31"],
)


def _notices(request: Request, slug: str) -> Dict[str, Any]:
    from app.config import settings  # noqa: PLC0415

    found = _event(slug)
    if found.remote:
        # Its furcasters post on its own instance; "none" here would be wrong.
        raise HTTPException(status_code=404, detail=f"This event's warnings are on its own site: {found.remote_url}")
    try:
        warnings = furcasters.notices(found.slug)
    except content.ContentError as exc:
        logger.error("%s", exc)
        raise HTTPException(status_code=503, detail="The warnings cannot be read right now") from exc
    base = (settings.site.public_url or str(request.base_url)).rstrip("/")
    return {
        "event": {
            "slug": found.slug,
            "name": found.name,
            "page": f"{base}/e/{found.slug}",
            "city": found.city,
            "country": found.country,
            "latitude": found.latitude,
            "longitude": found.longitude,
            "timezone": found.timezone,
        },
        "warnings": warnings,
        "count": len(warnings),
    }


@router.get(
    "/furcaster-warnings",
    response_model=schemas.FurcasterWarnings,
    responses={**RESPONSES, 404: {"model": schemas.Problem}},
    summary="An event's furcaster warnings, for notifications",
    description="**Experimental: the fields may still change.**\n\n"
    "Warnings the event's furcasters (its weather volunteers) chose to send out as "
    "notifications. They are not official; those are in `/api/v1/warnings`.\n\n"
    "Poll once a minute at most. Notify on a new `id`, and again when its `updated` "
    "moves or a pre-warning becomes `active`. One that is gone from the list is over or withdrawn: take its notification down.",
)
def get_furcaster_warnings(request: Request, response: Response, event: str = NoticeEventQuery) -> Dict[str, Any]:
    payload = _notices(request, event)
    response.headers["Cache-Control"] = NOTICE_CACHE
    return payload


@router.get(
    "/furcaster-warnings.rss",
    response_class=Response,
    responses={
        200: {"content": {"application/rss+xml": {}}, "description": "An RSS 2.0 feed"},
        **RESPONSES,
        404: {"model": schemas.Problem},
    },
    summary="The same as an RSS feed",
    description="**Experimental.** For feed readers and anything else that follows RSS. "
    "A changed warning is a new item, so readers show it again.",
)
def get_furcaster_warnings_rss(request: Request, event: str = NoticeEventQuery) -> Response:
    return Response(
        warnfeed.rss(_notices(request, event)),
        media_type="application/rss+xml",
        headers={"Cache-Control": NOTICE_CACHE},
    )


@router.get(
    "/scale",
    **OLD,
    response_model=schemas.Scale,
    responses=RESPONSES,
    summary="The index scale and its colours",
    description="Colour your own charts to match. Defined once on the server, so "
    "no client holds a copy that drifts.",
)
def get_scale(response: Response, lang: str = LanguageQuery) -> schemas.Scale:
    payload = _summary(lang)
    _cache(response)
    return _noticed(_scale(payload))


@router.get(
    "/overview",
    **OLD,
    response_model=schemas.Overview,
    responses=RESPONSES,
    summary="Everything at once, in the v1 shapes",
    description="One call for a full dashboard. Larger than the focused endpoints, "
    "so prefer those if you only need one part.",
    **LEAN,
)
def get_overview(
    response: Response,
    hours: int = Query(24, ge=1, le=120),
    lang: str = LanguageQuery,
    wind_unit: str = WindUnitQuery,
    suit: Optional[str] = SuitQuery,
    event: Optional[str] = EventQuery,
) -> schemas.Overview:
    payload = _summary(lang, suit, event)
    _cache(response)
    return _noticed(_overview(payload, hours, wind_unit))


def _overview(payload: Dict[str, Any], hours: int, wind_unit: str) -> schemas.Overview:
    return schemas.Overview(
        fsi=_fsi(payload),
        current=_current(payload, wind_unit),
        forecast=_forecast(payload, hours, wind_unit),
        daily=_daily(payload, wind_unit),
        warnings=_warnings(payload),
        best_window=_window(payload.get("best_window")),
        worst_window=_window(payload.get("worst_window")),
        good_windows=_windows(payload.get("good_windows")),
        avoid_windows=_windows(payload.get("avoid_windows")),
        scale=_scale(payload),
        meta=_meta(payload),
    )


@router.get(
    "/point",
    **OLD,
    response_model=schemas.PointForecast,
    response_model_by_alias=True,
    responses={**RESPONSES, 404: {"model": schemas.Problem}, 422: {"model": schemas.Problem}},
    summary="Index and weather for a place and a stretch of time",
    description="The forecast behind the widget (`/widget`).\n\n"
    "**Where:** `lat`/`lon` is forecast anywhere in the world by this instance's chain "
    "of models (`models` lists them), in the place's own time zone; the nearest DWD "
    "MOSMIX station within 60 km, if any, is named in `station`. Leave both out for the venue.\n\n"
    "**When:** without `start`/`end`, the next 24 hours. With them, your range plus "
    "`margin` hours either side (default 4); `hours[].in_range` marks your own hours "
    "and `summary` covers only those. A bare date is the whole day; a time without an "
    "offset is local time. The forecast reaches about ten days ahead. Further out, `status` "
    "is `pending` and `available_from` says roughly when that changes.",
)
def get_point(
    response: Response,
    lat: Optional[float] = Query(None, ge=-90, le=90, description="Decimal degrees"),
    lon: Optional[float] = Query(None, ge=-180, le=180, description="Decimal degrees"),
    start: Optional[str] = Query(None, max_length=40, examples=["2027-08-20T14:00"]),
    end: Optional[str] = Query(None, max_length=40, examples=["2027-08-20T18:00"]),
    margin: int = Query(
        point.DEFAULT_MARGIN_HOURS,
        ge=0,
        le=point.MAX_MARGIN_HOURS,
        description="Hours added before start and after end",
    ),
    lang: str = LanguageQuery,
    suit: Optional[str] = SuitQuery,
    event: Optional[str] = EventQuery,
) -> Dict[str, Any]:
    payload = point_answer(response, lat, lon, start, end, margin, lang, suit, event)
    payload["notice"] = NOTICE
    return payload


def point_answer(
    response: Response,
    lat: Optional[float],
    lon: Optional[float],
    start: Optional[str],
    end: Optional[str],
    margin: int,
    lang: str,
    suit: Optional[str],
    event: Optional[str],
) -> Dict[str, Any]:
    """What ``/point`` answers, for v1 and v2 alike."""
    profile = _profile(suit)
    found = _event(event)
    place = None
    if found is not None:
        place = _event_place(found)
        if start is None and end is None:
            # The event's own hours, unless a range is asked for.
            start, end = event_window(found)
    try:
        payload = point.forecast(
            latitude=lat, longitude=lon, start=start, end=end, margin=margin, lang=lang,
            profile=profile, place=place,
        )
    except point.PointError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
    response.headers["Cache-Control"] = "public, max-age=300"
    return payload


# ---------------------------------------------------------------- the hub's manifest (2026-11-24)


@router.get(
    "/manifest",
    summary="This instance, for the Weatherfur hub",
    description=(
        "What the Weatherfur hub reads to list this instance: its name, venue, "
        "picture, address and upcoming events. Every instance is listed unless "
        "its admin opted out; then `listed` is false and nothing else is given. "
        "The hub's operator still decides whom to list. If the admin also shares "
        "feedback (off by default), an event with at least 5 answers carries "
        "`feedback`: `count`, `average` (1 to 5, one decimal), `distribution` "
        "(how many gave \"1\" to \"5\") and `updated` (the day of the newest "
        "answer). Totals only: never what anyone wrote, nor when."
    ),
)
def manifest(request: Request) -> Dict[str, Any]:
    from datetime import timezone  # noqa: PLC0415

    from app import feedback  # noqa: PLC0415
    from app.cons import instance  # noqa: PLC0415
    from app.hub import hublink  # noqa: PLC0415
    from app.config import settings  # noqa: PLC0415

    listed = instance.hub_listed()
    hublink.record_read(
        request.headers.get("user-agent", ""),
        request.headers.get("cf-connecting-ip") or (request.client.host if request.client else ""),
        listed,
    )
    if not listed:
        return {"listed": False}
    base = (settings.site.public_url or str(request.base_url)).rstrip("/")
    place = instance.venue() or {}
    now = datetime.now(timezone.utc)
    # Feedback totals only if the admin said so (off by default, 2026-12-13).
    totals = feedback.hub_totals() if instance.hub_shares_feedback() else {}
    upcoming = []
    # Only this instance's own events: a hub lists what it read from others,
    # and passing those on would let two hubs feed each other's lists.
    for event in events.listed(now):
        if event.sample or event.remote:
            continue
        upcoming.append(_manifest_event(event, base, totals.get(event.slug)))
    return {
        "listed": True,
        "manifest_version": MANIFEST_VERSION,
        "software": settings.user_agent.split(" ", 1)[0],
        "name": settings.site.name,
        "url": base,
        "venue": {
            "name": place.get("name"),
            "latitude": place.get("latitude"),
            "longitude": place.get("longitude"),
            "image": f"{base}{place['image']}" if place.get("image") else None,
        } if place else None,
        "events": upcoming,
        "generated": now.isoformat(timespec="seconds"),
    }


#: Raised when a field changes meaning; a new field alone needs no new number
#: (an event's ``feedback`` came within version 1, 2026-12-13).
MANIFEST_VERSION = 1


def _manifest_event(event: "events.Event", base: str, totals: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """One event as the hub reads it (app/hub/federation.py checks every field
    again on its side). Times are local, with their offset; an event of whole
    days says so and gives its first and last day. ``totals``, the event's
    feedback (app/feedback.py hub_totals), only when shared: no ``feedback``
    key tells the hub there is none to show."""
    tz = event.tz
    dates = event.local_dates()
    logo = event.partner.logo
    entry = {
        "slug": event.slug,
        "name": event.name,
        "short_name": event.short_name,
        "kind": event.kind,
        "tier": event.tier,
        "timezone": event.timezone,
        "all_day": event.all_day,
        "start": event.start.astimezone(tz).isoformat(),
        "end": event.end.astimezone(tz).isoformat(),
        "dates": [dates[0].isoformat(), dates[-1].isoformat()],
        "tbc": event.tbc,
        "attendance": event.attendance,
        "travel_days": event.travel_days,
        "latitude": event.latitude,
        "longitude": event.longitude,
        "location": {"name": event.location_name, "city": event.city, "country": event.country},
        "website": event.website,
        "partner": {
            "name": event.partner.name,
            "tagline": event.partner.tagline,
            # Only a picture uploaded here: the hub copies it from this
            # instance and nowhere else.
            "logo": f"{base}{logo}" if logo.startswith("/uploads/") else None,
        },
        "url": f"{base}/e/{event.slug}",
    }
    if totals:
        entry["feedback"] = totals
    return entry
