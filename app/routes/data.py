"""The JSON the site's own pages read: /api/summary, /api/events, /api/nav and
the like. Plumbing, not the published API (that is app/api_v1.py)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse

from app import auth, imprint, switches
from app.cons import events, howdemo
from app.weather import fsi, service
from app.desk import contacts, forecasts, furcasters
from app.config import settings
from app.longrange import state as longrange_state
from app.routes.common import AllergyParam, SlugParam, SuitParam, allergy_list, suit_profile, warned
from app.worker import worker

router = APIRouter()


@router.get("/api/summary", include_in_schema=False)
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

    With ``event`` it is that event's page (app/cons/events.py); without, the venue
    in config.json, which the ConOps board and the API read.

    ``allergy`` (``birch,grasses``) puts the reader's pollen into the scores,
    the way ``suit`` puts in their outfit (app/weather/allergy.py).
    """
    profile = suit_profile(suit)
    allergies = allergy_list(allergy)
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
        warned[found.slug] = bool(payload.get("warnings") or payload["furcaster_warnings"]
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


@router.get("/api/worker", include_in_schema=False)
def get_worker() -> JSONResponse:
    """What the native model worker is doing: the last cycle's plan, the runs
    in the store, today's download against the budget. For the operator (and
    the admin to come); nothing in it is secret, the events are public."""
    return JSONResponse(worker.status(), headers={"Cache-Control": "no-store"})


@router.get("/api/longrange", include_in_schema=False)
def get_longrange() -> JSONResponse:
    """What the long-range refresher is doing: its last cycle and how old each
    stored piece is. For the operator, like /api/worker."""
    return JSONResponse(longrange_state.refresher.status(), headers={"Cache-Control": "no-store"})


@router.get("/api/scale", include_in_schema=False)
def get_scale_plain(
    lang: str = Query("en", pattern="^(en|de)$"),
    suit: Optional[str] = SuitParam,
) -> JSONResponse:
    """The bands with their advice, for the weather guide. No DWD data behind
    it, so it answers instantly and never 503s; /api/v1/scale is the public one."""
    return JSONResponse(
        {"bands": fsi.band_scale(lang, suit_profile(suit))},
        headers={"Cache-Control": "public, max-age=3600"},
    )


@router.get("/api/howdemo", include_in_schema=False)
def get_how_demo(lang: str = Query("en", pattern="^(en|de)$")) -> JSONResponse:
    """The example day for the front page's "How it works" (app/cons/howdemo.py):
    made-up weather, real scoring. No DWD data behind it, so it answers at
    once while /api/events may still be scoring every event."""
    return JSONResponse(howdemo.payload(lang), headers={"Cache-Control": "public, max-age=3600"})


@router.get("/api/attributions", include_in_schema=False)
def get_attributions() -> JSONResponse:
    """The list behind /attributions: the catalogue's models and this
    instance's own map tiles, so a self-hosted site credits what it uses."""
    from app import attributions  # noqa: PLC0415

    payload = attributions.build(service._site_settings()["basemap"])  # noqa: SLF001
    return JSONResponse(payload, headers={"Cache-Control": "public, max-age=3600"})


@router.get("/api/events", include_in_schema=False)
def get_events(
    lang: str = Query("en", pattern="^(en|de)$"),
    suit: Optional[str] = SuitParam,
) -> JSONResponse:
    """The overview: every partner convention and event still to come, with the
    index for each of its days once its forecast is open. Page plumbing like
    /api/summary; its shape follows the overview."""
    payload = events.overview(lang, suit_profile(suit))
    # The overview is cached for minutes; a furcaster's warning shows at once.
    featured = payload.get("featured")
    if featured and featured.get("slug"):
        payload = {**payload, "featured": {**featured, "furcaster_warnings": furcasters.public(featured["slug"])}}
    if payload.get("rotation"):
        payload = {**payload, "rotation": [
            {**block, "furcaster_warnings": furcasters.public(block["slug"])} for block in payload["rotation"]
        ]}
    return JSONResponse(payload, headers={"Cache-Control": "public, max-age=120"})


@router.get("/api/featured", include_in_schema=False)
def get_featured_order(
    lang: str = Query("en", pattern="^(en|de)$"),
    suit: Optional[str] = SuitParam,
) -> JSONResponse:
    """The front page's featured card, fast (2026-11-30): its events in
    order, nothing scored yet. The page then asks for each one
    (/api/featured/{slug}) and shows the first to answer."""
    return JSONResponse(events.featured_order(lang, suit_profile(suit)), headers={"Cache-Control": "public, max-age=120"})


@router.get("/api/featured/{slug}", include_in_schema=False)
def get_featured_slide(
    slug: str = PathParam(..., pattern="^[a-z0-9-]{1,80}$"),
    lang: str = Query("en", pattern="^(en|de)$"),
    suit: Optional[str] = SuitParam,
) -> JSONResponse:
    """One event of the featured card: its list entry and its slide."""
    payload = events.featured_slide(slug, lang, suit_profile(suit))
    if payload is None:
        raise HTTPException(status_code=404, detail="No such event")
    block = payload.get("block")
    if block:
        payload = {**payload, "block": {**block, "furcaster_warnings": furcasters.public(slug)}}
    return JSONResponse(payload, headers={"Cache-Control": "public, max-age=120"})


@router.get("/api/nav", include_in_schema=False)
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
