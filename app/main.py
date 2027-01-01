"""Weatherfur -- FastAPI application entry point.

Author: laffiesphere (https://github.com/laffiesphere/Weatherfur)

Weather for furry conventions and events, in suit or out: an overview of the
partner conventions and events at ``/``, a forecast page for each at
``/e/<slug>``, scored for the visitor's suit profile. A volunteer project, not
run for profit. Weather data comes from Deutscher Wetterdienst OpenData and is
used under GeoNutzV; see /api-docs for the public API and the attribution it
requires.
"""

from __future__ import annotations

import logging
import os
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qs, urlencode

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi import Path as PathParam
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.exception_handlers import http_exception_handler
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import admin, api_v1, assets, auth, config, contacts, content, events, federation, feedback, howdemo, look, maps, fsi, forecasts, furcards, furcasters, measurements, observing, point, presence, profiles, ratelimit, schemas, second, service, switches
from app.worker import worker
from app.longrange import state as longrange_state
from app import allergy, climate, worldwarn
from app.climate import data as climate_data
from app.config import settings
from app.dwd import icon, pollen, radar, raincast, ruc
from app import geomet, logbuffer, opera, operacast
from app.providers import openmeteo
from app import applications, broadcast, compress, discord, discord_connect, imprint, verify
from app.dwd.client import cache

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s"
)
# The last 2000 lines, DEBUG up, for the admin's System page (2026-12-13);
# stdout and docker logs keep showing INFO up, as before.
logbuffer.install()
# ERROR and CRITICAL lines to the Discord log channel, if one is set up
# (app/discord.py, 2026-12-22).
discord.install()
logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
MEDIA_DIR = Path(__file__).resolve().parent.parent / "media"

@asynccontextmanager
async def lifespan(_app: FastAPI):
    """The native model worker (app/worker.py) and the long-range refresher
    (app/longrange/state.py) run beside the server. Before them: the events
    move into the admin's database the first time an instance with a data
    directory starts (app/content.py), and the kept sensor readings come back."""
    if settings.admin.enabled and config.data_dir() is not None:
        try:
            if events.adopt():
                logger.info("The events now live in %s", content.path())
        except Exception as exc:  # noqa: BLE001 - the site still serves events.json
            logger.error("Could not move the events into the database: %s", exc)
    loaded = measurements.load_kept()
    if loaded:
        logger.info("%d kept sensor readings back in memory", loaded)
    worker.start()
    # The front page worked out once, so its first visitor does not wait
    # (2026-11-30). Not in the tests, which switch the worker off too.
    if os.environ.get("EFW_WORKER") != "0":
        threading.Thread(target=events.warm, name="furweather-warm", daemon=True).start()
        openmeteo.ahead.start()
    longrange_state.refresher.start()
    climate_data.refresher.start()
    federation.reader.start()
    yield
    openmeteo.ahead.stop()
    worker.stop()
    longrange_state.refresher.stop()
    climate_data.refresher.stop()
    federation.reader.stop()


app = FastAPI(
    lifespan=lifespan,
    title=f"{settings.site.name} API",
    version="3.0.0",
    description=(
        "The Fursuiting Index for a full suit, part of one or none, with the "
        "forecast and warnings, built on DWD OpenData.\n\n"
        "**The published API is the JSON under `/api/v1`, and its shapes are "
        "stable.** Map images are not part of it: radar and warning layers come "
        "from the DWD GeoServer at `maps.dwd.de`.\n\n"
        "Open access, no key. Respect the `X-RateLimit-*` headers and cache "
        "responses: most of the data changes hourly.\n\n"
        "Weather data © Deutscher Wetterdienst (DWD), used under GeoNutzV. "
        "Credit DWD if you republish it. Notes and examples: `/api-docs`."
    ),
    contact={"name": "Project source", "url": "https://github.com/laffiesphere/Weatherfur"},
    license_info={"name": "MIT"},
    openapi_tags=[
        {"name": "Public API v1", "description": "Weather and the score. Build against these."},
        {"name": "Your own measurements", "description": "Readings from sensors at the venue. Sending one needs a token."},
        {"name": "Site status", "description": "Is the site up, and how busy is it."},
    ],
    # /docs is the site's own page (static/reference.html, below), drawing the
    # same /openapi.json with a pinned, self-served Swagger UI.
    docs_url=None,
    # One reference is enough: /docs. ReDoc was a second look at the same spec.
    redoc_url=None,
)

# Politeness ceiling for the open API; see app/ratelimit.py on worker scope.
# The site's own pages count against a second, much higher one (2026-12-21):
# a maps page alone asks 28 times, and a con's Wi-Fi is one address.
limiter = ratelimit.SlidingWindowLimiter(settings.api.rate_limit_per_minute)
site_limiter = ratelimit.SlidingWindowLimiter(settings.api.site_rate_limit_per_minute)
app.middleware("http")(ratelimit.build_middleware(limiter, site_limiter=site_limiter))

# How busy the machine is, so the page can say so. Registered after the limiter
# and therefore wrapping it: a visitor who runs into the 429 is still here, and
# a rush is exactly when we want to be counting.
visitors = presence.PresenceTracker(
    window_seconds=settings.capacity.active_window_seconds,
    busy_at=settings.capacity.busy_at,
    crowded_at=settings.capacity.crowded_at,
)
if settings.capacity.enabled:
    app.middleware("http")(presence.build_middleware(visitors))

if settings.api.public_api_enabled:
    app.include_router(api_v1.router)


async def _api_switch(request: Request, call_next):
    """The admin's WeatherFur API switch (app/switches.py, 2026-12-21): off, the
    weather data under /api/v1 and /openapi.json answer a 404 in JSON. The
    hub's manifest, the furcasters' warning feeds and the stations' readings
    stay (switches.API_EXEMPT). The API pages get the site's 404 page."""
    path = request.url.path
    if path in switches.API_PAGE_FILES and switches.api_blocked(path):
        return assets.page(STATIC_DIR / "404.html", status_code=404, headers={"Cache-Control": "no-store"})
    if (path.startswith("/api/v1") or path == "/openapi.json") and switches.api_blocked(path):
        return JSONResponse(
            {"detail": "The WeatherFur API is switched off on this site.", "api": "off"},
            status_code=404,
            headers={"Cache-Control": "no-store"},
        )
    return await call_next(request)


app.middleware("http")(_api_switch)

# Readings from your own sensors. Separate from the switch above: switching the
# public API off should not stop the venue thermometer from reporting.
if settings.measurements.enabled:
    app.include_router(measurements.router)

# Like or dislike a forecast; the admin reads it.
app.include_router(feedback.router)

# Verified events (app/verify.py, 2026-12-21): the public tick's record, and
# on a hub its admin side: from home or through Cloudflare Access only.
app.include_router(verify.router)
if settings.admin.enabled:
    app.include_router(verify.admin_router)

# The broadcast message (app/broadcast.py, 2026-12-21): the banner's public
# endpoint, the hub's message to operators, and the admin's side.
app.include_router(broadcast.router)
if settings.admin.enabled:
    app.include_router(broadcast.admin_router)

# The admin (home network only) and the furcasters' warnings (anywhere, with
# their password). See app/auth.py.
if settings.admin.enabled:
    app.include_router(admin.router)
    app.include_router(furcasters.router)
    # The second factor for their advisories (app/second.py).
    app.include_router(second.router)
    app.include_router(second.admin_router)
    app.include_router(furcards.router)
    app.include_router(forecasts.router)
    app.include_router(contacts.router)
    # Log in with Discord (app/discord.py): the same two roles.
    app.include_router(discord.router)
    app.include_router(discord_connect.router)
    app.include_router(discord.admin_router)
    # A con asks to be listed (app/applications.py): the form, and the admin's queue.
    app.include_router(applications.router)
    app.include_router(applications.admin_router)

# Convenient if someone embeds the widgets elsewhere (e.g. the EF app or info screens).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    # GET only: a sensor posting readings is not a browser, and needs no CORS.
    allow_methods=["GET"],
    allow_headers=["*"],
    # Without this a cross-origin consumer cannot read any of it -- including
    # the rate limit headers the docs ask them to respect.
    expose_headers=[
        "X-RateLimit-Limit",
        "X-RateLimit-Remaining",
        "Retry-After",
        "X-Site-Load",
        "X-Site-Visitors",
        "X-Model-Run",
        "X-Valid-Time",
        "X-Value-Min",
        "X-Value-Max",
    ],
)
# Last, so it is the outermost and packs whatever the others send.
app.add_middleware(compress.Compress)


def _suit(text: Optional[str]) -> profiles.SuitProfile:
    try:
        return profiles.parse(text)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


SuitParam = Query(None, max_length=60, description="Suit profile, see /api/v1 docs")
AllergyParam = Query(None, max_length=80, description="Pollen allergies, e.g. birch,grasses (app/allergy.py)")


def _allergies(text: Optional[str]) -> Tuple[str, ...]:
    try:
        return allergy.parse(text)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
SlugParam = Query(None, max_length=48, pattern="^[a-z0-9][a-z0-9-]*$")


#: Whether an event's page had a warning bar when it was last asked for. Its
#: next reader's loading boxes leave room for one (_first_paint).
_warned: Dict[str, bool] = {}


@app.get("/api/summary", include_in_schema=False)
def get_summary(
    lang: str = Query("en", pattern="^(en|de)$", description="Language for generated text"),
    event: Optional[str] = SlugParam,
    suit: Optional[str] = SuitParam,
    allergy: Optional[str] = AllergyParam,
) -> JSONResponse:
    """This project's own aggregate. Deliberately absent from the schema.

    Its shape follows whatever the page needs and changes without notice, so
    publishing it only invites someone to build on it and be broken later.
    /api/v1 is the contract; this is plumbing that happens to be reachable.

    With ``event`` it is that event's page (app/events.py); without, the venue
    in config.json, which the ConOps board and the API read.

    ``allergy`` (``birch,grasses``) puts the reader's pollen into the scores,
    the way ``suit`` puts in their outfit (app/allergy.py).
    """
    profile = _suit(suit)
    allergies = _allergies(allergy)
    if event:
        found = events.get(event)
        if found is None:
            raise HTTPException(status_code=404, detail="No such event")
        payload = events.page_summary_shared(found, lang, profile, allergies)
        # The furcasters' warnings and forecasts are added fresh, never cached
        # with the rest.
        payload = {**payload, "furcaster_warnings": furcasters.public(found.slug),
                   "furcaster_forecasts": forecasts.public(found.slug),
                   "furcaster_contacts": contacts.public(found.slug)}
        _warned[found.slug] = bool(payload.get("warnings") or payload["furcaster_warnings"]
                                   or (payload.get("warnings_issuer") and not payload.get("warnings_scope")))
        # A page with nothing to forecast yet is an answer, not an outage.
        if payload["event"]["status"] in ("locked", "past", "unavailable"):
            return JSONResponse(payload, headers={"Cache-Control": "public, max-age=300"})
    else:
        payload = service.build_summary(lang, profile=profile, allergies=allergies)
    if payload["current"] is None and not payload["daily"]:
        raise HTTPException(status_code=503, detail="No DWD data available right now")
    # Let a CDN or reverse proxy hold this briefly; DWD data is not second-fresh.
    return JSONResponse(payload, headers={"Cache-Control": "public, max-age=120"})


@app.get("/api/worker", include_in_schema=False)
def get_worker() -> JSONResponse:
    """What the native model worker is doing: the last cycle's plan, the runs
    in the store, today's download against the budget. For the operator (and
    the admin to come); nothing in it is secret, the events are public."""
    return JSONResponse(worker.status(), headers={"Cache-Control": "no-store"})


@app.get("/api/longrange", include_in_schema=False)
def get_longrange() -> JSONResponse:
    """What the long-range refresher is doing: its last cycle and how old each
    stored piece is. For the operator, like /api/worker."""
    return JSONResponse(longrange_state.refresher.status(), headers={"Cache-Control": "no-store"})


@app.get("/api/climate/world", include_in_schema=False)
def get_climate_world() -> JSONResponse:
    """The climate page's world map: dangerous humid heat days and warming
    per country and scenario (CCKP, app/climate/cckp.py)."""
    from app.climate import cckp  # noqa: PLC0415

    payload = cckp.world() if settings.climate.enabled else None
    return JSONResponse({"available": payload is not None, **(payload or {})}, headers={"Cache-Control": "public, max-age=3600"})


@app.get("/api/climate/normals", include_in_schema=False)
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


@app.get("/api/climate", include_in_schema=False)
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
                result = projection.scenarios(found, _suit(suit), lang)
            except Exception:  # noqa: BLE001 - an extra, never an outage
                logger.exception("Climate scenarios for %s failed", found.slug)
                result = None
            payload = {"available": result is not None, **(result or {})}
            return JSONResponse(payload, headers={"Cache-Control": "public, max-age=900"})
        payload = climate.status(found, _suit(suit), lang)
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


@app.get("/api/scale", include_in_schema=False)
def get_scale_plain(
    lang: str = Query("en", pattern="^(en|de)$"),
    suit: Optional[str] = SuitParam,
) -> JSONResponse:
    """The bands with their advice, for the weather guide. No DWD data behind
    it, so it answers instantly and never 503s; /api/v1/scale is the public one."""
    return JSONResponse(
        {"bands": fsi.band_scale(lang, _suit(suit))},
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.get("/api/howdemo", include_in_schema=False)
def get_how_demo(lang: str = Query("en", pattern="^(en|de)$")) -> JSONResponse:
    """The example day for the front page's "How it works" (app/howdemo.py):
    made-up weather, real scoring. No DWD data behind it, so it answers at
    once while /api/events may still be scoring every event."""
    return JSONResponse(howdemo.payload(lang), headers={"Cache-Control": "public, max-age=3600"})


@app.get("/climate", include_in_schema=False)
def climate_page() -> Response:
    """The climate view: why it matters for a suit, and every event's place
    then, now and soon (static/climate.js)."""
    return assets.page(STATIC_DIR / "climate.html", headers={"Cache-Control": REVALIDATE})


@app.get("/guide", include_in_schema=False)
def guide() -> Response:
    """The weather guide: every number on the site, in plain words."""
    return assets.page(STATIC_DIR / "guide.html", headers={"Cache-Control": REVALIDATE})


@app.get("/attributions", include_in_schema=False)
def attributions_page() -> Response:
    """Everyone whose data, maps or code the site shows (app/attributions.py)."""
    return assets.page(STATIC_DIR / "attributions.html", headers={"Cache-Control": REVALIDATE})


@app.get("/api/attributions", include_in_schema=False)
def get_attributions() -> JSONResponse:
    """The list behind /attributions: the catalogue's models and this
    instance's own map tiles, so a self-hosted site credits what it uses."""
    from app import attributions  # noqa: PLC0415

    payload = attributions.build(service._site_settings()["basemap"])  # noqa: SLF001
    return JSONResponse(payload, headers={"Cache-Control": "public, max-age=3600"})


@app.get("/api/events", include_in_schema=False)
def get_events(
    lang: str = Query("en", pattern="^(en|de)$"),
    suit: Optional[str] = SuitParam,
) -> JSONResponse:
    """The overview: every partner convention and event still to come, with the
    index for each of its days once its forecast is open. Page plumbing like
    /api/summary; its shape follows the overview."""
    payload = events.overview(lang, _suit(suit))
    # The overview is cached for minutes; a furcaster's warning shows at once.
    featured = payload.get("featured")
    if featured and featured.get("slug"):
        payload = {**payload, "featured": {**featured, "furcaster_warnings": furcasters.public(featured["slug"])}}
    if payload.get("rotation"):
        payload = {**payload, "rotation": [
            {**block, "furcaster_warnings": furcasters.public(block["slug"])} for block in payload["rotation"]
        ]}
    return JSONResponse(payload, headers={"Cache-Control": "public, max-age=120"})


@app.get("/api/featured", include_in_schema=False)
def get_featured_order(
    lang: str = Query("en", pattern="^(en|de)$"),
    suit: Optional[str] = SuitParam,
) -> JSONResponse:
    """The front page's featured card, fast (2026-11-30): its events in
    order, nothing scored yet. The page then asks for each one
    (/api/featured/{slug}) and shows the first to answer."""
    return JSONResponse(events.featured_order(lang, _suit(suit)), headers={"Cache-Control": "public, max-age=120"})


@app.get("/api/featured/{slug}", include_in_schema=False)
def get_featured_slide(
    slug: str = PathParam(..., pattern="^[a-z0-9-]{1,80}$"),
    lang: str = Query("en", pattern="^(en|de)$"),
    suit: Optional[str] = SuitParam,
) -> JSONResponse:
    """One event of the featured card: its list entry and its slide."""
    payload = events.featured_slide(slug, lang, _suit(suit))
    if payload is None:
        raise HTTPException(status_code=404, detail="No such event")
    block = payload.get("block")
    if block:
        payload = {**payload, "block": {**block, "furcaster_warnings": furcasters.public(slug)}}
    return JSONResponse(payload, headers={"Cache-Control": "public, max-age=120"})


@app.get("/api/nav", include_in_schema=False)
def get_nav(request: Request) -> JSONResponse:
    """What the shared top bar (static/nav.js) lists: every event still to
    come, for the Events menu, and whether this visitor is on the home
    network, where the bar also offers the admin and the furcaster desk."""
    now = datetime.now(timezone.utc)
    items = []
    for event in events.listed(now):
        items.append({
            "slug": event.slug,
            "name": event.name,
            "short_name": event.short_name,
            "tier": event.tier,
            "start": event.start.isoformat(),
            "end": event.end.isoformat(),
            "live": event.start <= now < event.end,
            "sample": bool(getattr(event, "sample", False)),
            "href": f"/e/{event.slug}",
        })
    return JSONResponse(
        {"events": items, "staff": auth.admin_reachable(request), "tip_url": settings.site.tip_url,
         "discord_url": settings.site.discord_url,
         # The admin's switches (app/switches.py): without the API its links go.
         "api": switches.public_api(), "low_spec": switches.low_spec(),
         # Without an operator's details the links to /impressum go too.
         "imprint": imprint.published(settings.imprint)},
        headers={"Cache-Control": "private, max-age=60"},
    )


# ----------------------------------------------------------------- not found

#: Addresses that are data, not pages: a 404 there stays JSON, for the
#: scripts and the API's users that read it.
NOT_PAGES = ("/api/", "/admin/api", "/furcaster/api", "/uploads/", "/media/", "/vendor/")


def _wants_page(request: Request) -> bool:
    """A browser asking for a page, not a script asking for data."""
    return request.method in ("GET", "HEAD") and _is_page(request)


def _is_page(request: Request) -> bool:
    path = request.url.path
    if path == "/api" or path.startswith(NOT_PAGES):
        return False
    return "text/html" in request.headers.get("accept", "")


def _page_again(request: Request) -> RedirectResponse:
    """The same address, asked for with GET.

    Cloudflare's bot check submits a form to the page it guards. Safari sends
    that form again on a reload or a restored tab, and the visitor would be left
    with a bare "Method Not Allowed" (2026-12-04)."""
    # One leading slash: "//elsewhere.example" would lead off the site.
    path = "/" + request.url.path.lstrip("/\\")
    query = urlencode([(k, v) for k, v in request.query_params.multi_items() if not k.startswith("__cf_chl")])
    return RedirectResponse(
        f"{path}?{query}" if query else path, status_code=303, headers={"Cache-Control": "no-store"}
    )


@app.exception_handler(StarletteHTTPException)
async def not_found_page(request: Request, exc: StarletteHTTPException) -> Response:
    """Every 404 a browser asks for gets the site's own page (static/404.html,
    2026-11-24): a FSI of 4.04, "Poor", and the events still to come. The
    API, its scripts and missing assets keep FastAPI's JSON."""
    if exc.status_code == 404 and _wants_page(request):
        return assets.page(STATIC_DIR / "404.html", status_code=404, headers={"Cache-Control": "no-store"})
    if exc.status_code == 405 and request.method == "POST" and _is_page(request):
        return _page_again(request)
    return await http_exception_handler(request, exc)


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


@app.get("/api/model", include_in_schema=False)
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


@app.get("/api/model.png", include_in_schema=False)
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
# the box (app/maps.py). /api/model and /api/model.png stay for anything that
# still asks for the ICON-D2 card's own fields.


def _maps_on() -> None:
    """The public maps cost downloads; low spec mode (app/switches.py) has
    none. The furcaster desk's maps (app/furcasters.py) are not asked."""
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


@app.get("/api/maps", include_in_schema=False)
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


@app.get("/api/map.png", include_in_schema=False)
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


@app.get("/api/map.field", include_in_schema=False)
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


@app.get("/api/stations", include_in_schema=False)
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


@app.get("/api/radar/opera", include_in_schema=False)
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


@app.get("/api/radar/nowcast", include_in_schema=False)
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


@app.get("/tiles/opera/{stamp}/{z}/{x}/{y}.png", include_in_schema=False)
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


@app.get("/tiles/opera/{stamp}/{move}/{minutes}/{z}/{x}/{y}.png", include_in_schema=False)
def get_opera_ahead_tile(stamp: str, move: str, minutes: int, z: int, x: int, y: int) -> Response:
    """The same scan moved on by some minutes (app/operacast.py). Only a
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


@app.get("/api/pollen.png", include_in_schema=False)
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


@app.get(
    "/api/load",
    response_model=schemas.SiteLoad,
    summary="How busy the site is right now",
    description="A load signal, not an audience count: visitors are counted per address "
    "over a few minutes, so a shared network counts once and a crawler counts as a "
    "person. Nothing about a visitor is stored.",
    tags=["Site status"],
)
def site_load() -> JSONResponse:
    # `enabled` matters: with counting switched off nothing calls touch(), so
    # the zeros below would otherwise read as a very quiet afternoon.
    payload = {**visitors.snapshot(), "enabled": settings.capacity.enabled}
    # Never cached: a stale "all quiet" is worse than no answer at all.
    return JSONResponse(payload, headers={"Cache-Control": "no-store"})


@app.get("/api/health", response_model=schemas.Health, summary="Liveness and cache age", tags=["Site status"])
def health() -> dict:
    return {
        "status": "ok",
        "event": settings.event.name,
        "station": settings.dwd.station_id,
        "location": settings.location.name,
        "cache_age_seconds": {
            "observations": _age(f"poi:{settings.dwd.station_id}"),
            "forecast": _age(f"mosmix:{settings.dwd.station_id}:{settings.forecast_hours}"),
            # One feed for every place and language, kept apart for each.
            "warnings": _whole(cache.youngest("warnings:")),
        },
    }


def _age(key: str):
    return _whole(cache.age(key))


def _whole(age):
    return None if age is None else int(age)


# Page markup and its scripts are versioned together. If a browser keeps a
# stale app.js while fetching fresh HTML it will look up elements that no
# longer exist and the page dies on load, so make both revalidate every time.
# ETags keep that to a cheap 304; these files are a few kilobytes.
REVALIDATE = "no-cache, must-revalidate"


#: Folders of drawings. An event page shows some 150 weather icons, a dozen
#: different ones, and with no-cache the browser asked for each of them again
#: (2026-12-26). Four hours is what Cloudflare already tells browsers.
PICTURES = {"icons", "brand", "partners", "mascot", "suit"}


class RevalidatingStatic(StaticFiles):
    """StaticFiles that pins app assets to revalidate but lets vendor code cache.

    ``vendor/`` holds version-pinned third-party files (Leaflet) that never
    change under a given name, so they are safe to cache for a long time.
    So is any file asked for under its current version (app/assets.py): the
    pages' next release asks under another address.
    """

    def file_response(self, *args, **kwargs):  # type: ignore[override]
        path = str(kwargs.get("full_path") or (args[0] if args else ""))
        if path.endswith(".html"):
            return assets.page(Path(path), kwargs.get("status_code", 200), {"Cache-Control": REVALIDATE})
        response = super().file_response(*args, **kwargs)
        scope = kwargs.get("scope") or (args[2] if len(args) > 2 else {})
        asked = parse_qs(scope.get("query_string", b"").decode("latin-1")).get("v")
        if asked and asked[0] == assets.file_version(Path(path)):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        elif "vendor" in path.replace("\\", "/"):
            response.headers["Cache-Control"] = "public, max-age=604800"
        elif Path(path).parent != STATIC_DIR and Path(path).relative_to(STATIC_DIR).parts[0] in PICTURES:
            response.headers["Cache-Control"] = "public, max-age=14400"
        else:
            response.headers["Cache-Control"] = REVALIDATE
        return response


@app.get("/", include_in_schema=False)
def overview(request: Request) -> Response:
    """The front door: partner conventions and events, and the suit picker.
    On the admin's own address (app/access.py), the admin."""
    if settings.admin.access_host and request.headers.get("host", "").split(":")[0].lower() == settings.admin.access_host.lower():
        return RedirectResponse("/admin", status_code=302)
    return assets.page(STATIC_DIR / "overview.html", headers={"Cache-Control": REVALIDATE})


#: The top bar's wordmark as static/index.html has it.
WORDMARK = '<span class="brand-name">Weather<b>fur</b></span>'
#: The name in the logo (static/logo.css): the drawn FUR. The first one in
#: a page is the top bar's (or the kiosk's); the footer's keeps Weatherfur.
LOGO_WORD = '<span class="logo-word is-drawn"></span>'


def _event_html(name: str, event: events.Event, kind: str = "home") -> Response:
    """A page of static/ as the event's own: its colours (app/look.py), and
    its name in the top bar, "WeatherMFF" over a small "weatherfur", and in
    the logo where the drawn FUR was."""
    page = (STATIC_DIR / name).read_text(encoding="utf-8")
    if event.wordmark:
        own = f'<span class="brand-name">Weather<b>{escape(event.wordmark)}</b><small>weatherfur</small></span>'
        page = page.replace(WORDMARK, own, 1)
        letters = max(3, len(event.wordmark))
        word = f'<span class="logo-word is-text" style="--n: {letters}">{escape(event.wordmark)}</span>'
        page = page.replace(LOGO_WORD, word, 1)
    if name == "index.html":
        page = _first_paint(page, event, kind)
    return Response(assets.stamp(look.dress(page, event.look)), media_type="text/html", headers={"Cache-Control": REVALIDATE})


def _first_paint(page: str, event: events.Event, kind: str) -> str:
    """What the event page shows before its data arrives, so that little moves
    when it does: the event's name and logo, and which loading boxes fit."""
    page = page.replace('id="title">Weatherfur<', f'id="title">{escape(event.name)}<', 1)
    if event.partner.logo and not event.partner.logo.endswith("/placeholder.svg"):
        page = page.replace('aria-hidden="true" hidden><img class="ov-logo"', 'aria-hidden="true"><img class="ov-logo"', 1)
        page = page.replace('src="/partners/placeholder.svg"', f'src="{escape(event.partner.logo)}"', 1)
    look = " has-look" if event.phase() in ("open", "live") else ""
    page = page.replace('class="event-page has-look" data-page="home"', f'class="event-page{look}" data-page="{kind}"', 1)
    if _warned.get(event.slug):
        page = page.replace('class="skeleton"', 'class="skeleton is-warned"', 1)
    today = datetime.now(event.tz).date()
    ahead = sum(day["date"] >= today for day in event.days())
    return page.replace('data-days="4"', f'data-days="{min(max(ahead, 1), 4)}"', 1)


# An event's pages, each its own address so a link or a QR code can open
# straight onto one. They are one document: the script shows the page the path
# names, and switching between them needs no reload. Only the page on show
# starts its maps, so the forecast never pays for the model imagery.
@app.get("/e/{slug}", include_in_schema=False)
@app.get("/e/{slug}/radar", include_in_schema=False)
@app.get("/e/{slug}/maps", include_in_schema=False)
@app.get("/e/{slug}/crystal", include_in_schema=False)
def event_page(slug: str, request: Request) -> Response:
    found = events.get(slug)
    if found is None:
        # Gone from the catalogue, or a typo: the 404 page says so by name and
        # lists the events there are (it was a silent jump to the overview).
        raise HTTPException(status_code=404, detail="No such event")
    if found.remote:
        # Listed from another instance: its page lives there. The address is
        # the one the hub's admin entered, never one the manifest gave.
        return _to_remote(found, request)
    tail = request.url.path.rstrip("/").rsplit("/", 1)[-1]
    return _event_html("index.html", found, tail if tail in ("radar", "maps", "crystal") else "home")


# The old single-venue addresses are in links, bookmarks and printed QR codes.
# They lead to the home event's page of the same kind, or to the overview.
@app.get("/radar", include_in_schema=False)
@app.get("/maps", include_in_schema=False)
@app.get("/forecast", include_in_schema=False)
def old_page(request: Request) -> RedirectResponse:
    home = settings.site.home_event
    if home and events.get(home):
        tail = request.url.path if request.url.path in ("/radar", "/maps") else ""
        return RedirectResponse(f"/e/{home}{tail}", status_code=307)
    return RedirectResponse("/", status_code=307)


def _to_remote(found: events.Event, request: Request) -> RedirectResponse:
    """The same page on the event's own instance: /e/<slug>, /radar, ..."""
    tail = request.url.path.split(f"/e/{found.slug}", 1)[-1]
    if tail not in ("", "/radar", "/maps", "/crystal", "/display"):
        tail = ""
    return RedirectResponse(found.remote_url + tail, status_code=302, headers={"Cache-Control": "no-store"})


@app.get("/e/{slug}/display", include_in_schema=False)
def event_display(slug: str, request: Request) -> Response:
    """The info kiosk for one event: the board reads the slug off the path."""
    found = events.get(slug)
    if found is None:
        return RedirectResponse("/display", status_code=307)
    if found.remote:
        return _to_remote(found, request)
    return _event_html("display.html", found)


@app.get("/display", include_in_schema=False)
def display() -> Response:
    """Full-screen board for the ConOps desk / info screens."""
    return assets.page(STATIC_DIR / "display.html", headers={"Cache-Control": REVALIDATE})


ADMIN_UI = Path(__file__).resolve().parent / "admin_ui"
#: The admin's own files: the request only picks one of these fixed paths.
ADMIN_ASSETS = {
    "admin.js": (ADMIN_UI / "admin.js", "text/javascript"),  # unused since 2026-12-13
    "admin.css": (ADMIN_UI / "admin.css", "text/css"),
    # One script per part of the admin (clean round 2026-12-13).
    "admin-core.js": (ADMIN_UI / "admin-core.js", "text/javascript"),
    "admin-events.js": (ADMIN_UI / "admin-events.js", "text/javascript"),
    "admin-kiosk.js": (ADMIN_UI / "admin-kiosk.js", "text/javascript"),
    "admin-models.js": (ADMIN_UI / "admin-models.js", "text/javascript"),
    "admin-maps.js": (ADMIN_UI / "admin-maps.js", "text/javascript"),
    "admin-stations.js": (ADMIN_UI / "admin-stations.js", "text/javascript"),
    "admin-people.js": (ADMIN_UI / "admin-people.js", "text/javascript"),
    "admin-system.js": (ADMIN_UI / "admin-system.js", "text/javascript"),
    "admin-discord.js": (ADMIN_UI / "admin-discord.js", "text/javascript"),
    "admin-applications.js": (ADMIN_UI / "admin-applications.js", "text/javascript"),
    "admin-verify.js": (ADMIN_UI / "admin-verify.js", "text/javascript"),
    "admin-broadcast.js": (ADMIN_UI / "admin-broadcast.js", "text/javascript"),
}


@app.get("/admin", include_in_schema=False)
def admin_page(request: Request) -> Response:
    """The admin: only from the home network (app/auth.py). Its files are
    not in static/, so none of it is served through the public site."""
    if not auth.admin_reachable(request):
        raise HTTPException(status_code=404, detail="Not Found")
    return assets.page(ADMIN_UI / "admin.html", headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})


@app.get("/admin/{asset}", include_in_schema=False)
def admin_asset(asset: str, request: Request) -> Response:
    known = ADMIN_ASSETS.get(asset)
    if known is None or not auth.admin_reachable(request):
        raise HTTPException(status_code=404, detail="Not Found")
    path, media_type = known
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": REVALIDATE})


@app.get("/uploads/{name}", include_in_schema=False)
def upload(name: str) -> Response:
    """A logo or cover photo from the admin (app/images.py). The name is the
    picture's own hash, so it can be cached for good."""
    image_id, _, ext = name.partition(".")
    if ext != "webp" or not image_id.isalnum() or len(image_id) > 64:
        raise HTTPException(status_code=404, detail="Not Found")
    try:
        found = content.get_image(image_id.lower())
    except content.ContentError:
        found = None
    if found is None:
        raise HTTPException(status_code=404, detail="Not Found")
    return Response(
        found[0],
        media_type="image/webp",
        headers={"Cache-Control": "public, max-age=31536000, immutable", "X-Content-Type-Options": "nosniff"},
    )


@app.get("/furcasters", include_in_schema=False)
def furcasters_page() -> Response:
    """Who the furcasters are: their cards, in their own words, their links
    (static/furcasters.js)."""
    return assets.page(STATIC_DIR / "furcasters.html", headers={"Cache-Control": REVALIDATE})


@app.get("/furcaster", include_in_schema=False)
def furcaster_page() -> Response:
    """Where furcasters post warnings, with the instance's furcaster password."""
    if not settings.admin.enabled:
        raise HTTPException(status_code=404, detail="Not Found")
    return assets.page(STATIC_DIR / "furcaster.html", headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})


@app.get("/furcaster/cards", include_in_schema=False)
def furcaster_cards_page() -> Response:
    """Where furcasters edit their cards (app/furcards.py)."""
    if not settings.admin.enabled:
        raise HTTPException(status_code=404, detail="Not Found")
    return assets.page(STATIC_DIR / "furcaster-cards.html", headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})


@app.get("/furcasters/furcasters.json", include_in_schema=False)
def furcaster_cards_file() -> Response:
    """The cards as the pages read them: from the database, not the file of
    the same name in static/, which only fills it the first time."""
    return JSONResponse({"furcasters": furcards.public()}, headers={"Cache-Control": REVALIDATE})


@app.get("/embed", include_in_schema=False)
def embed() -> Response:
    """The widget other sites put in an <iframe>. Documented on /widget.

    Framing is explicitly allowed from anywhere: that is the whole point of the
    page, and it holds nothing but public weather.
    """
    return assets.page(
        STATIC_DIR / "embed.html",
        headers={"Cache-Control": REVALIDATE, "Content-Security-Policy": "frame-ancestors *"},
    )


@app.get("/api/embed", include_in_schema=False)
def embed_data(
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
    and its own hours unless start/end ask for others."""
    own_hours = start is None and end is None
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


PRIVACY_URL = "https://help.eurofurence.org/legal/privacy"


@app.get("/privacy", include_in_schema=False)
@app.get("/datenschutz", include_in_schema=False)
def privacy() -> RedirectResponse:
    """Both old paths still resolve: they are in links, bookmarks and QR codes.

    307 rather than 301: a permanent redirect is cached by browsers effectively
    forever, and the destination is not ours to be that certain about.
    """
    return RedirectResponse(PRIVACY_URL, status_code=307)


@app.get("/impressum", include_in_schema=False)
def imprint_page() -> Response:
    """Who runs this instance (app/imprint.py). Built here rather than by a
    script, so it is readable whatever the browser does. Kept out of search
    engines: it has to be found from the site, not by the operator's name.
    Not there at all until the details are entered."""
    if not imprint.published(settings.imprint):
        raise HTTPException(status_code=404, detail="No operator's details entered")
    return Response(
        imprint.page(settings.imprint),
        media_type="text/html",
        headers={"Cache-Control": REVALIDATE, "X-Robots-Tag": "noindex"},
    )


@app.get("/imprint", include_in_schema=False)
def imprint_in_english() -> RedirectResponse:
    return RedirectResponse("/impressum", status_code=307)


@app.get("/fanart", include_in_schema=False)
@app.get("/fanart/edit", include_in_schema=False)
def fanart_gone() -> RedirectResponse:
    """The fan art page was taken off the site (2026-12-20, legacy/mascot-page)
    and lives nowhere else now. Its links and edit links went out to artists,
    so they land on the front page rather than on a 404. /mascot, the page's
    later name, stays a 404 on purpose (2026-12-21)."""
    return RedirectResponse("/", status_code=302, headers={"Cache-Control": "no-store"})


@app.get("/api-docs", include_in_schema=False)
def api_docs() -> Response:
    """The API pages, three tabs: this overview, /widget and /docs.

    None of them under /api/, so the rate limit never turns the explanation of
    the rate limit into a 429. With the WeatherFur API switched off in the
    admin it is a 404, like /docs (_api_switch, app/switches.py).
    """
    return assets.page(STATIC_DIR / "api-docs.html", headers={"Cache-Control": REVALIDATE})


@app.get("/widget", include_in_schema=False)
def widget_builder() -> Response:
    """The widget builder and its parameters (it was /api-docs#embed)."""
    return assets.page(STATIC_DIR / "widget.html", headers={"Cache-Control": REVALIDATE})


@app.get("/docs", include_in_schema=False)
def api_reference() -> Response:
    """The generated reference, inside the site's own page: Swagger UI from
    static/vendor reading /openapi.json. Replaces FastAPI's stock /docs."""
    return assets.page(STATIC_DIR / "reference.html", headers={"Cache-Control": REVALIDATE})


# Media is content, not code: it can be cached hard and mounts before the
# catch-all so /media/... never falls through to the static handler.
if MEDIA_DIR.is_dir():
    app.mount("/media", StaticFiles(directory=MEDIA_DIR), name="media")

app.mount("/", RevalidatingStatic(directory=STATIC_DIR), name="static")
