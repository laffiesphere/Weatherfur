"""The maps of an event's page: model fields, radar, stations, pollen."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse

from app import switches, worldwarn
from app.cons import events
from app.weather import observing
from app.mapping import geomet, maps, opera, operacast
from app.config import settings
from app.dwd import icon, pollen, radar, raincast, ruc
from app.routes.common import SlugParam

logger = logging.getLogger(__name__)
router = APIRouter()


# ----------------------------------------------------------------- imagery
#
# The endpoints below draw pictures, and pictures are not an API. Every
# one of them costs an upstream fetch and a render, and answers in kilobytes
# where the JSON answers in bytes -- which makes a published image endpoint an
# amplifier: a few cheap requests turn into a lot of expensive work on one
# machine on a home uplink. So none of them is in the schema or the docs. They
# exist for this site's own map card, at the one size that card asks for.
#
# The radar proxy that used to sit here is gone: the map talks to the DWD
# GeoServer directly, so it had no caller left, and DWD's WMS is public and far
# better placed to serve it than we are.

#: The model card's map is far wider than it is tall, so the field is cut to a
#: matching shape -- otherwise it fits the height and leaves empty side margins.
MODEL_ASPECT = 2.3

#: Widest render anyone may ask for. The card requests 720, and every pixel
#: above that is work nobody asked for: area, and so cost, grows with the
#: square. A ceiling near what is actually used takes the amplification out.
MAX_IMAGE_WIDTH = 900


def _model_bbox(span: float, event: Optional[str] = None) -> tuple:
    """Around the venue, or around an event's place.

    Only events in the catalogue can move it, never free coordinates: every
    distinct box is a render of its own, and the catalogue is a short list.
    """
    latitude, longitude = settings.location.latitude, settings.location.longitude
    if event:
        found = events.get(event)
        if found is None:
            raise HTTPException(status_code=404, detail="No such event")
        latitude, longitude = found.latitude, found.longitude
    return radar.bbox_around(latitude, longitude, span, aspect=MODEL_ASPECT)


@router.get("/api/model", include_in_schema=False)
def get_model_info(
    span: float = Query(1.6, ge=0.2, le=4.0), event: Optional[str] = SlugParam
) -> JSONResponse:
    """Which ICON fields exist and which run they are from. Feeds the map card."""
    _maps_on()
    bbox = _model_bbox(span, event)
    payload = icon.describe_parameters(bbox)

    # Pollen rides alongside the ICON fields rather than among them: it is a
    # different model on a different grid in daily steps, and folding it into
    # `parameters` would have every consumer assume those hold for it too.
    if settings.pollen.enabled and pollen.covers(bbox):
        try:
            payload["pollen"] = pollen.describe(bbox)
        except Exception as exc:  # noqa: BLE001 - one absent layer, not a dead card
            logger.error("Pollen metadata unavailable: %s", exc)

    return JSONResponse(payload, headers={"Cache-Control": "public, max-age=600"})


@router.get("/api/model.png", include_in_schema=False)
def get_model_image(
    param: str = Query("clouds", pattern="^(clouds|temperature|wind)$"),
    step: int = Query(0, ge=0, le=icon.MAX_STEP, description="Forecast hour from the model run"),
    span: float = Query(1.6, ge=0.2, le=4.0),
    width: int = Query(720, ge=100, le=MAX_IMAGE_WIDTH),
    event: Optional[str] = SlugParam,
) -> Response:
    """One ICON-D2 field as a map overlay, for this site's model card."""
    _maps_on()
    bbox = _model_bbox(span, event)
    try:
        result = icon.render(param, step, bbox, width)
    except Exception as exc:  # noqa: BLE001
        logger.error("ICON render failed for %s +%dh: %s", param, step, exc)
        raise HTTPException(status_code=502, detail="ICON model data unavailable") from exc

    return Response(
        content=result["png"],
        media_type="image/png",
        headers={
            "Cache-Control": "public, max-age=1800",
            "X-Model-Run": result["run"].isoformat(),
            "X-Value-Min": "" if result["min"] is None else f"{result['min']:.1f}",
            "X-Value-Max": "" if result["max"] is None else f"{result['max']:.1f}",
        },
    )


# ---------------------------------------------------------------- the maps (2026-11-25)
# Any model the instance offers, from Open-Meteo's spatial open data cut to
# the box (app/mapping/maps.py). /api/model and /api/model.png stay for anything that
# still asks for the ICON-D2 card's own fields.


def _maps_on() -> None:
    """The public maps cost downloads; low spec mode (app/switches.py) has
    none. The furcaster desk's maps (app/desk/furcasters.py) are not asked."""
    if switches.low_spec():
        raise HTTPException(status_code=404, detail="The maps are off in low spec mode")


def _map_box(event: Optional[str]) -> tuple:
    try:
        return maps.bbox_for(event)
    except LookupError:
        raise HTTPException(status_code=404, detail="No such event") from None


def _event_law(event: Optional[str]) -> Dict[str, Any]:
    """What the event's country lets the maps show: ``maps`` and, where a
    rule applies, the ``policy`` (app/worldwarn/policy.py)."""
    if not event:
        return {}
    found = events.get(event)
    country = (getattr(found, "country", "") or "").upper() if found else ""
    rule = worldwarn.policy.mode_of(country)
    if rule["mode"] == "full":
        return {}
    return {"maps": worldwarn.policy.allows(country, "maps"), "policy": rule}


@router.get("/api/maps", include_in_schema=False)
def get_maps(event: Optional[str] = SlugParam) -> JSONResponse:
    """What the map card offers: models, their hours, the kinds and their keys."""
    bbox = _map_box(event)
    if switches.low_spec():
        # The admin's low spec mode: no public maps, and the page greys the
        # tab with a word on why (maps.describe_off, app/switches.py).
        return JSONResponse(maps.describe_off("public", bbox, maps.place_for(event)), headers={"Cache-Control": "no-store"})
    law = _event_law(event)
    if not law.get("maps", True):
        # The country lets no one but its own service forecast (app/worldwarn/
        # policy.py): no model maps for its events, and the page says why.
        payload = maps.describe_off("public", bbox, maps.place_for(event))
        payload.update({"low_spec": False, "restricted": law["policy"]})
        return JSONResponse(payload, headers={"Cache-Control": "public, max-age=300"})
    payload = maps.describe("public", bbox, maps.place_for(event), maps.country_of(event))
    if law.get("policy"):
        # Japan: maps only as raw model output, said so on the map.
        payload["raw_output"] = True
    pollen_box = _model_bbox(1.6, event)
    if payload["pollen_on"] and pollen.covers_place(*maps.place_for(event)):
        try:
            payload["pollen"] = pollen.describe(pollen_box)
        except Exception as exc:  # noqa: BLE001 - one absent layer, not a dead card
            logger.error("Pollen metadata unavailable: %s", exc)
    return JSONResponse(payload, headers={"Cache-Control": "public, max-age=300"})


@router.get("/api/map.png", include_in_schema=False)
def get_map_image(
    model: str = Query(..., pattern="^[a-z0-9_]{1,40}$"),
    kind: str = Query(..., pattern="^[a-z][a-z0-9]{0,19}$"),
    time: str = Query("", pattern=r"^[0-9T:\-]{0,20}$"),
    width: int = Query(720, ge=100, le=MAX_IMAGE_WIDTH),
    lines: int = Query(1, ge=0, le=1),
    unit: str = Query("C", pattern="^[CF]$"),
    event: Optional[str] = SlugParam,
) -> Response:
    """One public map: a model, a kind, a forecast hour."""
    _maps_on()
    try:
        result = maps.image(model, kind, time, _map_box(event), width=width, contours=bool(lines),
                            unit_f=unit == "F", level="public")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except Exception as exc:  # noqa: BLE001
        logger.error("map %s/%s %s failed: %s", model, kind, time, exc)
        raise HTTPException(status_code=502, detail="Model data unavailable") from exc
    # A time names one run's hour; the address changes with the next run.
    return maps.response(result, 1800)


@router.get("/api/map.field", include_in_schema=False)
def get_map_field(
    request: Request,
    model: str = Query(..., pattern="^[a-z0-9_]{1,40}$"),
    kind: str = Query(..., pattern="^[a-z][a-z0-9]{0,19}$"),
    time: str = Query("", pattern=r"^[0-9T:\-]{0,20}$"),
    event: Optional[str] = SlugParam,
) -> Response:
    """One public map as numbers, for the page to paint (2026-11-28)."""
    _maps_on()
    try:
        result = maps.field(model, kind, time, _map_box(event), level="public")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except Exception as exc:  # noqa: BLE001
        logger.error("map field %s/%s %s failed: %s", model, kind, time, exc)
        raise HTTPException(status_code=502, detail="Model data unavailable") from exc
    return maps.field_response(result, 1800, request.headers.get("accept-encoding", ""))


@router.get("/api/stations", include_in_schema=False)
def get_stations(event: str = Query(..., max_length=48, pattern="^[a-z0-9][a-z0-9-]*$")) -> JSONResponse:
    """What the stations around an event measure, for its page's small map.
    Events only, never free coordinates: each place is asked for upstream."""
    found = events.get(event)
    if found is None:
        raise HTTPException(status_code=404, detail="No such event")
    try:
        stations = observing.around(found.latitude, found.longitude)
    except Exception as exc:  # noqa: BLE001 - the map stays away, the page does not
        logger.warning("Stations around %s unavailable: %s", event, exc)
        stations = []
    return JSONResponse({"stations": stations}, headers={"Cache-Control": "public, max-age=300"})


@router.get("/api/radar/opera", include_in_schema=False)
def get_opera_info() -> JSONResponse:
    """The newest OPERA scan (Europe's radar): its time and its tile address.

    Looked up at MeteoGate at most every two minutes, and only when a radar
    map asks, so an instance nobody watches makes no calls at all."""
    if not settings.radar.opera:
        raise HTTPException(status_code=404, detail="OPERA radar is off")
    if switches.low_spec():
        raise HTTPException(status_code=404, detail="OPERA radar is off in low spec mode")
    try:
        body = opera.info()
    except Exception as exc:  # noqa: BLE001
        logger.warning("OPERA radar unavailable: %s", exc)
        raise HTTPException(status_code=503, detail="European radar unavailable") from exc
    return JSONResponse(body, headers={"Cache-Control": "public, max-age=60"})


@router.get("/api/radar/nowcast", include_in_schema=False)
def get_radar_nowcast(
    event: Optional[str] = SlugParam,
    source: str = Query("dwd", pattern="^(dwd|opera|mrms)$"),
) -> JSONResponse:
    """Rain at the event for the next hour or two, from the forecast of the
    radar on the map. Only for an event, never a free point: each new place is
    a request to somebody's service. Never waits for that: `pending` says that
    the numbers are on their way."""
    try:
        lat, lon = maps.place_for(event)
    except LookupError:
        raise HTTPException(status_code=404, detail="No such event") from None
    found = next((s for s in radar.sources_for(lat, lon) if s["id"] == source), None) or {}
    if not (found.get("forecast_minutes") or found.get("frames")):
        raise HTTPException(status_code=404, detail="No radar forecast here")
    if source == "opera":
        body = operacast.at_point(lat, lon)
    elif source == "mrms":
        body = geomet.at_point(lat, lon)
    else:
        body = raincast.at_point(lat, lon)
        if found.get("later"):
            body["later"] = ruc.at_point(lat, lon)
    return JSONResponse(body, headers={"Cache-Control": "no-store"})


@router.get("/tiles/opera/{stamp}/{z}/{x}/{y}.png", include_in_schema=False)
def get_opera_tile(stamp: str, z: int, x: int, y: int) -> Response:
    """One map tile of an OPERA scan. Outside /api/ on purpose: one pan of the
    map asks for dozens, which the API's per-minute ceiling is not sized for.
    Only scans this server has looked up itself are drawn (an unknown stamp is a 404, never a fetch), so the set of
    addresses is small and each is the same picture for good."""
    if not settings.radar.opera:
        raise HTTPException(status_code=404, detail="OPERA radar is off")
    if switches.low_spec():
        raise HTTPException(status_code=404, detail="OPERA radar is off in low spec mode")
    scan = opera.known(stamp)
    if scan is None or not opera.in_domain(z, x, y):
        raise HTTPException(status_code=404, detail="No such tile")
    return _opera_tile(scan, z, x, y)


@router.get("/tiles/opera/{stamp}/{move}/{minutes}/{z}/{x}/{y}.png", include_in_schema=False)
def get_opera_ahead_tile(stamp: str, move: str, minutes: int, z: int, x: int, y: int) -> Response:
    """The same scan moved on by some minutes (app/mapping/operacast.py). Only a
    movement this server worked out itself, and only the buttons' minutes."""
    if switches.low_spec():
        raise HTTPException(status_code=404, detail="OPERA radar is off in low spec mode")
    scan, ahead = opera.known(stamp), operacast.ahead(stamp, move, minutes)
    if scan is None or ahead is None or not opera.in_domain(z, x, y):
        raise HTTPException(status_code=404, detail="No such tile")
    return _opera_tile(scan, z, x, y, ahead)


def _opera_tile(scan: "opera.Scan", z: int, x: int, y: int, ahead: tuple = (0.0, 0.0)) -> Response:
    try:
        png = opera.tile_png(scan, z, x, y, ahead)
    except Exception as exc:  # noqa: BLE001
        logger.warning("OPERA tile %s/%s/%s/%s failed: %s", scan.stamp, z, x, y, exc)
        raise HTTPException(status_code=502, detail="Radar data unavailable") from exc
    return Response(
        png,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=86400, immutable"},
    )


@router.get("/api/pollen.png", include_in_schema=False)
def get_pollen_image(
    species: str = Query("grasses", pattern="^(hazel|alder|birch|grasses|ragweed)$"),
    step: int = Query(0, ge=0, le=pollen.MAX_STEP, description="Forecast day from the run"),
    span: float = Query(1.6, ge=0.2, le=4.0),
    width: int = Query(720, ge=100, le=MAX_IMAGE_WIDTH),
    event: Optional[str] = SlugParam,
) -> Response:
    """One ICON-ART pollen field as a map overlay.

    A species outside its own season answers 404: DWD publishes nothing for it,
    which is an answer rather than a fault.
    """
    if not settings.pollen.enabled:
        raise HTTPException(status_code=404, detail="Pollen layer is switched off")
    _maps_on()
    try:
        result = pollen.render(species, step, _model_bbox(span, event), width)
    except LookupError as exc:
        # Out of season. Not an error anyone can fix, and not a 502: the
        # frontend turns this into "DWD publishes birch from 30 Jan".
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.error("Pollen render failed for %s +%dd: %s", species, step, exc)
        raise HTTPException(status_code=502, detail="Pollen forecast unavailable") from exc

    return Response(
        content=result["png"],
        media_type="image/png",
        headers={
            "Cache-Control": "public, max-age=3600",
            "X-Model-Run": result["run"].isoformat(),
            "X-Valid-Time": result["valid"].isoformat(),
            "X-Value-Min": "" if result["min"] is None else f"{result['min']:.1f}",
            "X-Value-Max": "" if result["max"] is None else f"{result['max']:.1f}",
        },
    )
