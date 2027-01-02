"""The pages themselves: each address of the site that answers with HTML, the
old addresses that lead to them, the admin's files and the uploaded pictures."""

from __future__ import annotations

from datetime import datetime
from html import escape

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

from app import assets, auth, content, imprint
from app.cons import events, look
from app.desk import furcards
from app.assets import STATIC_DIR
from app.config import settings
from app.routes.common import REVALIDATE, warned

router = APIRouter()


@router.get("/climate", include_in_schema=False)
def climate_page() -> Response:
    """The climate view: why it matters for a suit, and every event's place
    then, now and soon (static/climate.js)."""
    return assets.page(STATIC_DIR / "climate.html", headers={"Cache-Control": REVALIDATE})


@router.get("/guide", include_in_schema=False)
def guide() -> Response:
    """The weather guide: every number on the site, in plain words."""
    return assets.page(STATIC_DIR / "guide.html", headers={"Cache-Control": REVALIDATE})


@router.get("/attributions", include_in_schema=False)
def attributions_page() -> Response:
    """Everyone whose data, maps or code the site shows (app/attributions.py)."""
    return assets.page(STATIC_DIR / "attributions.html", headers={"Cache-Control": REVALIDATE})


@router.get("/", include_in_schema=False)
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
    """A page of static/ as the event's own: its colours (app/cons/look.py), and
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
    if warned.get(event.slug):
        page = page.replace('class="skeleton"', 'class="skeleton is-warned"', 1)
    today = datetime.now(event.tz).date()
    ahead = sum(day["date"] >= today for day in event.days())
    return page.replace('data-days="4"', f'data-days="{min(max(ahead, 1), 4)}"', 1)


# An event's pages, each its own address so a link or a QR code can open
# straight onto one. They are one document: the script shows the page the path
# names, and switching between them needs no reload. Only the page on show
# starts its maps, so the forecast never pays for the model imagery.
@router.get("/e/{slug}", include_in_schema=False)
@router.get("/e/{slug}/radar", include_in_schema=False)
@router.get("/e/{slug}/maps", include_in_schema=False)
@router.get("/e/{slug}/crystal", include_in_schema=False)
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
@router.get("/radar", include_in_schema=False)
@router.get("/maps", include_in_schema=False)
@router.get("/forecast", include_in_schema=False)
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


@router.get("/e/{slug}/display", include_in_schema=False)
def event_display(slug: str, request: Request) -> Response:
    """The info kiosk for one event: the board reads the slug off the path."""
    found = events.get(slug)
    if found is None:
        return RedirectResponse("/display", status_code=307)
    if found.remote:
        return _to_remote(found, request)
    return _event_html("display.html", found)


@router.get("/display", include_in_schema=False)
def display() -> Response:
    """Full-screen board for the ConOps desk / info screens."""
    return assets.page(STATIC_DIR / "display.html", headers={"Cache-Control": REVALIDATE})


ADMIN_UI = assets.ADMIN_DIR
#: The admin's own files: the request only picks one of these fixed paths.
ADMIN_ASSETS = {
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
    "admin-api-access.js": (ADMIN_UI / "admin-api-access.js", "text/javascript"),
}


@router.get("/admin", include_in_schema=False)
def admin_page(request: Request) -> Response:
    """The admin: only from the home network (app/auth.py). Its files are
    not in static/, so none of it is served through the public site."""
    if not auth.admin_reachable(request):
        raise HTTPException(status_code=404, detail="Not Found")
    return assets.page(ADMIN_UI / "admin.html", headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})


@router.get("/admin/{asset}", include_in_schema=False)
def admin_asset(asset: str, request: Request) -> Response:
    known = ADMIN_ASSETS.get(asset)
    if known is None or not auth.admin_reachable(request):
        raise HTTPException(status_code=404, detail="Not Found")
    path, media_type = known
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": REVALIDATE})


@router.get("/uploads/{name}", include_in_schema=False)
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


@router.get("/furcasters", include_in_schema=False)
def furcasters_page() -> Response:
    """Who the furcasters are: their cards, in their own words, their links
    (static/furcasters.js)."""
    return assets.page(STATIC_DIR / "furcasters.html", headers={"Cache-Control": REVALIDATE})


@router.get("/furcaster", include_in_schema=False)
def furcaster_page() -> Response:
    """Where furcasters post warnings, with the instance's furcaster password."""
    if not settings.admin.enabled:
        raise HTTPException(status_code=404, detail="Not Found")
    return assets.page(STATIC_DIR / "furcaster.html", headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})


@router.get("/furcaster/cards", include_in_schema=False)
def furcaster_cards_page() -> Response:
    """Where furcasters edit their cards (app/desk/furcards.py)."""
    if not settings.admin.enabled:
        raise HTTPException(status_code=404, detail="Not Found")
    return assets.page(STATIC_DIR / "furcaster-cards.html", headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})


@router.get("/furcasters/furcasters.json", include_in_schema=False)
def furcaster_cards_file() -> Response:
    """The cards as the pages read them: from the database, not the file of
    the same name in static/, which only fills it the first time."""
    return JSONResponse({"furcasters": furcards.public()}, headers={"Cache-Control": REVALIDATE})


PRIVACY_URL = "https://help.eurofurence.org/legal/privacy"


@router.get("/privacy", include_in_schema=False)
@router.get("/datenschutz", include_in_schema=False)
def privacy() -> RedirectResponse:
    """Both old paths still resolve: they are in links, bookmarks and QR codes.

    307 rather than 301: a permanent redirect is cached by browsers effectively
    forever, and the destination is not ours to be that certain about.
    """
    return RedirectResponse(PRIVACY_URL, status_code=307)


@router.get("/impressum", include_in_schema=False)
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


@router.get("/imprint", include_in_schema=False)
def imprint_in_english() -> RedirectResponse:
    return RedirectResponse("/impressum", status_code=307)


@router.get("/fanart", include_in_schema=False)
@router.get("/fanart/edit", include_in_schema=False)
def fanart_gone() -> RedirectResponse:
    """The fan art page was taken off the site (2026-12-20, legacy/mascot-page)
    and lives nowhere else now. Its links and edit links went out to artists,
    so they land on the front page rather than on a 404. /mascot, the page's
    later name, stays a 404 on purpose (2026-12-21)."""
    return RedirectResponse("/", status_code=302, headers={"Cache-Control": "no-store"})


@router.get("/api-docs", include_in_schema=False)
def api_docs() -> Response:
    """The API pages, three tabs: this overview, /widget and /docs.

    None of them under /api/, so the rate limit never turns the explanation of
    the rate limit into a 429. With the WeatherFur API switched off in the
    admin it is a 404, like /docs (_api_switch, app/switches.py).
    """
    return assets.page(STATIC_DIR / "api-docs.html", headers={"Cache-Control": REVALIDATE})


@router.get("/widget", include_in_schema=False)
def widget_builder() -> Response:
    """The widget builder and its parameters (it was /api-docs#embed)."""
    return assets.page(STATIC_DIR / "widget.html", headers={"Cache-Control": REVALIDATE})


@router.get("/docs", include_in_schema=False)
def api_reference() -> Response:
    """The generated reference, inside the site's own page: Swagger UI from
    static/vendor reading /openapi.json. Replaces FastAPI's stock /docs."""
    return assets.page(STATIC_DIR / "reference.html", headers={"Cache-Control": REVALIDATE})
