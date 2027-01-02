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
from pathlib import Path
from urllib.parse import parse_qs, urlencode

from fastapi import FastAPI, Request, Response
from fastapi.exception_handlers import http_exception_handler
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import (
    admin, api_v1, api_v2, assets, compress, config, content, discord, feedback, logbuffer, presence,
    ratelimit, schemas, switches,
)
from app.apikeys import admin as apikeys_admin, keyrequests
from app.cons import events
from app.weather import measurements
from app.hub import broadcast, federation, verify
from app.desk import contacts, forecasts, furcards, furcasters, second
from app.signup import applications, discord_connect
from app.assets import STATIC_DIR
from app.climate import data as climate_data
from app.config import settings
from app.dwd.client import cache
from app.longrange import state as longrange_state
from app.providers import openmeteo
from app.routes import climate, data, embed, maps, pages
from app.routes.common import REVALIDATE
from app.worker import worker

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
        "**The published API is the JSON under `/api/v2` (and the older `/api/v1`), "
        "and its shapes are stable.** Map images are not part of it: radar and warning layers come "
        "from the DWD GeoServer at `maps.dwd.de`.\n\n"
        "100 requests a day without a token, 1000 with one (`/api-key`). Respect the "
        "`X-RateLimit-*` headers and cache responses: most of the data changes hourly.\n\n"
        "Weather data © Deutscher Wetterdienst (DWD), used under GeoNutzV. "
        "Credit DWD if you republish it. Notes and examples: `/api-docs`."
    ),
    contact={"name": "Project source", "url": "https://github.com/laffiesphere/Weatherfur"},
    license_info={"name": "MIT"},
    openapi_tags=[
        {"name": "Public API v2", "description": "Weather and the score for any place: `lat` and `lon`, or an event. Build against these."},
        {"name": "Public API v1", "description": "The first version. Still works, and says so in a `notice`: move to v2."},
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
# Weather data also has a limit a day (app/ratelimit.py DailyLimiter).
daily_limiter = ratelimit.DailyLimiter(settings.api.daily_limit)
app.middleware("http")(ratelimit.build_middleware(limiter, site_limiter=site_limiter, daily=daily_limiter))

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
    app.include_router(api_v2.router)


async def _api_switch(request: Request, call_next):
    """The admin's WeatherFur API switch (app/switches.py, 2026-12-21): off, the
    weather data under /api/v1 and /openapi.json answer a 404 in JSON. The
    hub's manifest, the furcasters' warning feeds and the stations' readings
    stay (switches.API_EXEMPT). The API pages get the site's 404 page."""
    path = request.url.path
    if path in switches.API_PAGE_FILES and switches.api_blocked(path):
        return assets.page(STATIC_DIR / "404.html", status_code=404, headers={"Cache-Control": "no-store"})
    if (path.startswith(("/api/v1", "/api/v2")) or path == "/openapi.json") and switches.api_blocked(path):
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

# Verified events (app/hub/verify.py, 2026-12-21): the public tick's record, and
# on a hub its admin side: from home or through Cloudflare Access only.
app.include_router(verify.router)
if settings.admin.enabled:
    app.include_router(verify.admin_router)

# The broadcast message (app/hub/broadcast.py, 2026-12-21): the banner's public
# endpoint, the hub's message to operators, and the admin's side.
app.include_router(broadcast.router)
if settings.admin.enabled:
    app.include_router(broadcast.admin_router)

# The admin (home network only) and the furcasters' warnings (anywhere, with
# their password). See app/auth.py.
if settings.admin.enabled:
    app.include_router(admin.router)
    app.include_router(furcasters.router)
    # The second factor for their advisories (app/desk/second.py).
    app.include_router(second.router)
    app.include_router(second.admin_router)
    app.include_router(furcards.router)
    app.include_router(forecasts.router)
    app.include_router(contacts.router)
    # Log in with Discord (app/discord.py): the same two roles.
    app.include_router(discord.router)
    app.include_router(discord_connect.router)
    app.include_router(discord.admin_router)
    # A con asks to be listed (app/signup/applications.py): the form, and the admin's queue.
    app.include_router(applications.router)
    app.include_router(applications.admin_router)
    # The API's tokens (app/apikeys/admin.py).
    app.include_router(apikeys_admin.admin_router)
    # A developer asks for a token (app/apikeys/keyrequests.py).
    app.include_router(keyrequests.router)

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
        "X-RateLimit-Limit-Day",
        "X-RateLimit-Remaining-Day",
        "X-RateLimit-Reset-Day",
        "Retry-After",
        "X-Site-Load",
        "X-Site-Visitors",
        "X-Model-Run",
        "X-Valid-Time",
        "Deprecation",
        "Link",
        "X-Value-Min",
        "X-Value-Max",
    ],
)
# Last, so it is the outermost and packs whatever the others send.
app.add_middleware(compress.Compress)

# The site's own pages and the JSON they read (app/routes/).
app.include_router(data.router)
app.include_router(climate.router)
app.include_router(maps.router)
app.include_router(pages.router)
app.include_router(embed.router)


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


# Media is content, not code: it can be cached hard and mounts before the
# catch-all so /media/... never falls through to the static handler.
if MEDIA_DIR.is_dir():
    app.mount("/media", StaticFiles(directory=MEDIA_DIR), name="media")

app.mount("/", RevalidatingStatic(directory=STATIC_DIR), name="static")
