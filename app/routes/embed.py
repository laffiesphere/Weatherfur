"""The widget other sites put in an <iframe>: its page and its data."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import JSONResponse

from app import api_v1, assets, widgetlimit
from app.cons import events, profiles
from app.weather import fsi, point, service
from app.desk import furcasters
from app.assets import STATIC_DIR
from app.config import settings
from app.routes.common import REVALIDATE, SlugParam

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/embed", include_in_schema=False)
def embed() -> Response:
    """The widget other sites put in an <iframe>. Documented on /widget.

    Framing is explicitly allowed from anywhere: that is the whole point of the
    page, and it holds nothing but public weather.
    """
    return assets.page(
        STATIC_DIR / "embed.html",
        headers={"Cache-Control": REVALIDATE, "Content-Security-Policy": "frame-ancestors *"},
    )


@router.get("/api/embed", include_in_schema=False)
def embed_data(
    request: Request,
    lat: Optional[float] = Query(None, ge=-90, le=90),
    lon: Optional[float] = Query(None, ge=-180, le=180),
    start: Optional[str] = Query(None, max_length=40),
    end: Optional[str] = Query(None, max_length=40),
    margin: int = Query(point.DEFAULT_MARGIN_HOURS, ge=0, le=point.MAX_MARGIN_HOURS),
    lang: str = Query("en", pattern="^(en|de)$"),
    event: Optional[str] = SlugParam,
) -> JSONResponse:
    """What the widget draws. Like /api/summary, the page's own plumbing: its
    shape follows the widget. /api/v1/point is the published version.

    ``event`` puts an event's forecast in the widget: its place and models,
    and its own hours unless start/end ask for others.

    Coordinates are a place nobody listed and cost the free weather service
    requests: a caller has ``widgetlimit.PLACES_PER_DAY`` different ones a day."""
    own_hours = start is None and end is None
    if lat is not None and lon is not None and not event:
        wait = widgetlimit.admit(request, lat, lon)
        if wait is not None:
            return JSONResponse(
                {
                    "detail": f"This widget may show {widgetlimit.PLACES_PER_DAY} different places a day for each reader. "
                    "Places that were shown already, and events, are not counted. Try again after 00:00 UTC.",
                    "limit": "places",
                    "retry_after_seconds": wait,
                },
                status_code=429,
                headers={"Retry-After": str(wait)},
            )
    found = None
    place = None
    if event:
        found = events.get(event)
        if found is None:
            return JSONResponse({"detail": "No such event"}, status_code=404)
        try:
            place = found.place()
        except LookupError as exc:
            # The reason goes to the log; the public gets a fixed sentence.
            logger.warning("Widget for %s has no place: %s", event, exc)
            return JSONResponse({"detail": "No forecast for this event's place"}, status_code=503)
        if start is None and end is None:
            start, end = api_v1.event_window(found)
    try:
        # A copy: the widget's own parts are added to it below, fresh each time.
        payload = dict(events.shared(
            ("widget", event, lat, lon, start, end, margin, lang), place,
            lambda: point.forecast(
                latitude=lat, longitude=lon, start=start, end=end, margin=margin, lang=lang,
                place=place,
            ),
        ))
    except point.PointError as exc:
        return JSONResponse({"detail": exc.detail}, status_code=exc.status)

    payload["mood"] = _embed_mood(payload)
    site = service._site_settings()
    payload["site"] = {"public_url": site["public_url"], "mascot": site["mascot"]}
    if found is not None:
        payload["event"] = {"name": found.short_name or found.name, "short_name": found.short_name, "slug": found.slug}
        payload["furcaster_warnings"] = furcasters.public(found.slug)
    else:
        payload["event"] = {"name": settings.event.name, "short_name": settings.event.short_name}
    payload["bands"] = fsi.band_scale(lang)
    payload["crystal"] = _embed_crystal(payload, found, lat, lon, lang, own_hours)
    # While a new place's crystal ball is fetched the widget asks again soon.
    preparing = bool((payload["crystal"] or {}).get("preparing"))
    return JSONResponse(payload, headers={"Cache-Control": f"public, max-age={20 if preparing else 300}"})


def _embed_crystal(
    payload: dict, found: Any, lat: Optional[float], lon: Optional[float], lang: str, own_hours: bool = True
) -> Optional[dict]:
    """The crystal ball for a widget whose range the forecast does not reach
    yet (2026-11-29): what the days are typically like at the place, and
    whether ECMWF leans warmer or colder, wetter or drier. Europe only, and
    only for a range (the next 24 hours always have a forecast)."""
    from app import longrange  # noqa: PLC0415
    from app.longrange import span as lr_span  # noqa: PLC0415

    window = payload.get("window") or {}
    if not window.get("ranged") or payload.get("status") != "pending":
        return None
    if found is not None:
        latitude, longitude = found.latitude, found.longitude
    elif lat is not None and lon is not None:
        latitude, longitude = lat, lon
    else:
        latitude, longitude = settings.location.latitude, settings.location.longitude
    if not lr_span.in_europe(latitude, longitude):
        return {"available": False, "outside": True}
    profile = profiles.default()
    try:
        if found is not None and own_hours:
            subject = found.stand_in() or found
            lr = longrange.status(subject, longrange.page_days(subject), profile, lang) or {}
        else:
            start = datetime.fromisoformat(window["start"])
            end = datetime.fromisoformat(window["end"])
            span = lr_span.Span(latitude, longitude, payload.get("timezone") or settings.location.timezone, start, end)
            lr = lr_span.outlook(span, profile, lang)
    except Exception:  # noqa: BLE001 - the widget stands without it
        logging.getLogger(__name__).exception("Widget crystal ball failed")
        return None
    return _widget_weeks(lr)


def _widget_weeks(lr: dict) -> dict:
    """The long-range answer cut to what the widget draws, a row per week."""
    out = {
        "available": bool(lr.get("available")),
        "preparing": bool(lr.get("preparing")),
        "tier": lr.get("tier"),
        "years": (lr.get("climate") or {}).get("years"),
        "credits": lr.get("credits") or [],
        "weeks": [],
    }
    for week in lr.get("weeks") or []:
        typical, tilted = week.get("climate") or {}, week.get("outlook") or {}
        anomaly, tendency = week.get("anomaly") or {}, week.get("tendency") or {}
        out["weeks"].append({
            "from": week.get("from"),
            "to": week.get("to"),
            "basis": week.get("basis"),
            "confidence": week.get("confidence"),
            "typical": {
                "high_c": typical.get("temp_max"), "low_c": typical.get("temp_min"),
                "score": typical.get("median"), "label": typical.get("label"), "color": typical.get("color"),
                "wet_day_share": typical.get("p_wet_day"),
            },
            "outlook": {
                "high_c": tilted.get("temp_max"), "low_c": tilted.get("temp_min"),
                "score": tilted.get("median"), "label": tilted.get("label"), "color": tilted.get("color"),
                "band_key": tilted.get("band_key"), "wet_day_share": tilted.get("p_wet_day"),
            },
            "temperature": tendency.get("temperature"),
            "rain": tendency.get("rain"),
            "anomaly_k": anomaly.get("temperature_k"),
            "p_warmer": anomaly.get("p_warmer"),
            "p_wetter": anomaly.get("p_wetter"),
        })
    return out


def _embed_mood(payload: dict) -> Optional[str]:
    """Which mascot picture: the band of the headline number, unless a warning
    that is a real hazard (not fog) is in force over what the widget is about."""
    window = payload["window"]
    if window["ranged"]:
        headline = payload.get("summary")
        start, end = window["start"], window["end"]
    else:
        headline = payload.get("now")
        now = service.hour_now()
        start, end = now.isoformat(), (now + point.HOUR).isoformat()
    if not headline:
        return None

    lo, hi = datetime.fromisoformat(start), datetime.fromisoformat(end)
    for warning in payload.get("warnings") or []:
        if not warning.get("hazard") or warning.get("advance") or not warning.get("start"):
            continue
        w_start = datetime.fromisoformat(warning["start"])
        w_end = datetime.fromisoformat(warning["end"]) if warning.get("end") else None
        if w_start < hi and (w_end is None or w_end > lo):
            return "danger"
    return headline.get("band_key")
