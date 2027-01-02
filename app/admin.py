"""The admin's API (phase 2, started 2026-11-21): ``/admin/api``.

One admin per instance (decision 6). The page is ``static/admin.html``; this
is what it reads and writes:

* **Events** -- entry by entry, in the admin's database (``app/content.py``;
  events.json is read in at the first start or save, and written out again
  after every save, the file before it kept in ``backups/``). Each save is
  checked the way the catalogue reads it (``events._parse_event``).
* **Pictures** -- logos and cover photos, made into WebP (``app/images.py``).
* **Models** -- the catalogue, each model with whether it covers a point, for
  choosing an event's forecast chain (its ``sources``).
* **Stations** -- the closest DWD, NOAA and own stations to a place, for
  "Right now" (``app/weather/observing.py``), and the instance's own stations.
* **Health** -- Open-Meteo's free tier against what this instance sends, the
  native worker, the long-range refresher, the database, the logins.
* **Furcasters** -- their shared password, and their warnings.
* **Feedback** -- how happy people were with the forecasts (``app/feedback.py``).

Only from the home network unless ``admin.lan_only`` is off (``app/auth.py``).
Until an admin password exists, the first visit from the home network sets
one; through anything else it has to be ``python -m app.cli password admin``.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import auth, config, content, discord, images, logbuffer, switches
from app.cons import events, instance, leftovers, look
from app.weather import measurements, observing, service
from app.mapping import maps
from app.hub import hublink
from app.desk import furcasters
from app.config import settings
from app.dwd import stations
from app.worker import worker as native_worker
from app.providers import catalogue, chain, openmeteo, recommend
from app.providers import sources as provider_sources
from app.providers.catalogue import CatalogueError as ModelError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/api", include_in_schema=False)
_admin = auth.require("admin")
_write_lock = threading.Lock()

#: How many earlier versions of events.json are kept.
BACKUPS = 30


def _no_store(payload: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(payload, status_code=status, headers={"Cache-Control": "no-store"})


def _reachable(request: Request) -> None:
    if not auth.admin_reachable(request):
        raise HTTPException(status_code=404, detail="Not found")


def _own_page(request: Request) -> None:
    if request.headers.get("x-fw-request") != "1":
        raise HTTPException(status_code=403, detail="Send this from the admin page")


# ---------------------------------------------------------------- logging in


class Password(BaseModel):
    password: str = Field(min_length=1, max_length=200)


@router.get("/session")
def session(request: Request) -> Response:
    _reachable(request)
    info = auth.session_info(request.cookies.get(auth.COOKIES["admin"])) or {}
    role = info.get("role")
    return _no_store(
        {
            "role": role if role == "admin" else None,
            "name": info.get("name", "") if role == "admin" else "",
            "via": info.get("via", "") if role == "admin" else "",
            "discord": discord.login_available("admin"),
            "password_set": auth.has_password("admin"),
            # The first password can only be set from the home network.
            "can_setup": not auth.has_password("admin") and auth.from_home(request),
            "min_length": auth.MIN_LENGTH,
            "site": site_info(),
        }
    )


def site_info() -> Dict[str, Any]:
    return events.site_info()


@router.post("/setup")
def setup(body: Password, request: Request) -> Response:
    """The very first admin password, from the home network only."""
    _reachable(request)
    _own_page(request)
    if auth.has_password("admin"):
        raise HTTPException(status_code=409, detail="There is an admin password already. Log in.")
    if not auth.from_home(request):
        raise HTTPException(status_code=403, detail="Set the first password from the home network, or with the CLI")
    try:
        auth.set_password("admin", body.password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    response = _no_store({"role": "admin"})
    auth.set_session(response, request, "admin")
    return response


@router.post("/login")
def login(body: Password, request: Request) -> Response:
    _reachable(request)
    _own_page(request)
    if not auth.has_password("admin"):
        raise HTTPException(status_code=503, detail="No admin password yet")
    if not auth.try_login(request, "admin", body.password):
        raise HTTPException(status_code=401, detail="Wrong password")
    through = getattr(request.state, "access_email", "")
    logger.info("Admin login with the password%s", f", through Cloudflare Access as {through}" if through else "")
    response = _no_store({"role": "admin"})
    auth.set_session(response, request, "admin")
    return response


@router.post("/desk")
def desk(request: Request, _role: str = Depends(_admin)) -> Response:
    """The furcaster desk without a second login (2026-12-26). The desk asks
    here when it has no login of its own; the admin's cookie comes along
    because this is under /admin."""
    response = _no_store({"role": "furcaster"})
    if not auth.set_desk_from_admin(response, request):
        raise HTTPException(status_code=401, detail="Log in first")
    return response


@router.post("/logout")
def logout(request: Request) -> Response:
    """Out of the admin, and of the desk it opens."""
    _reachable(request)
    response = _no_store({"role": None})
    auth.end_session(response, "admin")
    auth.end_session(response, "furcaster")
    return response


class NewPassword(BaseModel):
    role: str
    password: str = Field(default="", max_length=200)


@router.post("/password")
def change_password(body: NewPassword, _role: str = Depends(_admin)) -> Response:
    """A new password for the admin or the furcasters. An empty one for the
    furcasters closes their page until a new one is set."""
    if body.role not in auth.ROLES:
        raise HTTPException(status_code=422, detail="role: admin or furcaster")
    if not body.password and body.role == "furcaster":
        auth.clear_password("furcaster")
        return _no_store(auth.status())
    try:
        auth.set_password(body.role, body.password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _no_store(auth.status())


# ---------------------------------------------------------------- events


def _events_file() -> Path:
    """Where the readable copy goes: events.json in the data directory (the
    file in use outside a container)."""
    directory = config.data_dir()
    if directory is None:
        return events._path()  # noqa: SLF001 - outside a container: the file in use
    return directory / Path(settings.events.file).name


def _export() -> Path:
    """The events as events.json, after a save. The file before it goes to
    backups/. A copy for people and for git, not what the site reads."""
    target = _events_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        backups = target.parent / "backups"
        backups.mkdir(exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        (backups / f"events-{stamp}.json").write_bytes(target.read_bytes())
        for old in sorted(backups.glob("events-*.json"))[:-BACKUPS]:
            old.unlink(missing_ok=True)
    handle, temp = tempfile.mkstemp(dir=target.parent, prefix=".events-", suffix=".json")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(content.events_document(), out, indent=2, ensure_ascii=False)
            out.write("\n")
        os.replace(temp, target)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise
    content.set_meta("events.exported_mtime", str(target.stat().st_mtime))
    return target


def _owned() -> None:
    """The events into the database before the first change."""
    try:
        events.adopt()
    except (content.ContentError, events.CatalogueError) as exc:
        raise HTTPException(status_code=500, detail=f"Could not move the events into the database: {exc}") from exc


def _checked(raw: Dict[str, Any]) -> events.Event:
    """The entry as the catalogue would read it, or a 422 saying why not."""
    try:
        parsed = events._parse_event(raw)  # noqa: SLF001 - one reader for file and admin
    except (events.CatalogueError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if parsed.sources_error:
        raise HTTPException(status_code=422, detail=f"sources: {parsed.sources_error}")
    return parsed


def _summary(raw: Dict[str, Any], now: datetime) -> Dict[str, Any]:
    try:
        parsed = events._parse_event(raw)  # noqa: SLF001
    except (events.CatalogueError, ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    station, km = (None, None)
    if not parsed.station_id:
        station, km = stations.nearest(parsed.latitude, parsed.longitude)
    tz = parsed.tz
    return {
        "ok": True,
        "error": parsed.sources_error or "",
        "phase": parsed.phase(now),
        "start": parsed.start.isoformat(),
        "end": parsed.end.isoformat(),
        # Local dates as the event's own calendar has them: the list says
        # "18 to 22 Aug", not the UTC instants.
        "first_day": parsed.start.astimezone(tz).date().isoformat(),
        "last_day": (parsed.end - timedelta(seconds=1)).astimezone(tz).date().isoformat(),
        "start_local": parsed.start.astimezone(tz).isoformat(),
        "end_local": parsed.end.astimezone(tz).isoformat(),
        "all_day": parsed.all_day,
        "days": len(parsed.local_dates()),
        "opens_at": parsed.opens_at().isoformat(),
        "station": (
            {"id": parsed.station_id, "name": parsed.station_name, "chosen": True}
            if parsed.station_id
            else ({"id": station.id, "name": station.name, "km": km, "chosen": False} if station else None)
        ),
        "observed": list(parsed.observed) or None,
        "own_sources": parsed.sources is not None,
        "logo": parsed.partner.logo,
        "cover": parsed.cover_image,
        "page": f"/e/{parsed.slug}",
    }


def _storage() -> Dict[str, Any]:
    copy = _events_file()
    owned = content.events_owned()
    exported = float(content.get_meta("events.exported_mtime", "0") or 0) if owned else 0.0
    try:
        mtime = copy.stat().st_mtime
    except OSError:
        mtime = None
    return {
        "in_database": owned,
        "database": str(content.path()),
        "copy": str(copy),
        "bundled": str(config.ROOT / Path(settings.events.file).name),
        "reading": "database" if owned else str(events._path()),  # noqa: SLF001
        "imported_from": content.get_meta("events.source") if owned else None,
        "imported_at": float(content.get_meta("events.imported_at", "0") or 0) or None if owned else None,
        # The copy was changed by hand after the last save: offer to take it.
        "copy_changed": bool(owned and mtime and exported and mtime > exported + 1),
        "writable": os.access(content.path().parent, os.W_OK),
    }


@router.get("/events")
def list_events(_role: str = Depends(_admin)) -> Response:
    raw = events.raw_entries()
    now = datetime.now(timezone.utc)
    return _no_store(
        {
            "storage": _storage(),
            "events": raw,
            "checked": {str(e.get("slug")): _summary(e, now) for e in raw if isinstance(e, dict)},
            "access_days": settings.events.access_days,
            # The same map tiles the event pages use, for picking a place.
            "basemap": service._site_settings()["basemap"],  # noqa: SLF001
            "site": site_info(),
        }
    )


@router.put("/events/{slug}")
def save_event(slug: str, raw: Dict[str, Any], _role: str = Depends(_admin)) -> Response:
    """Add an event, or replace the one with this link (slug). The slug in the
    body must match: it is the event's address, so it is not renamed here."""
    if raw.get("slug") != slug:
        raise HTTPException(status_code=422, detail="The link in the address and in the entry differ")
    _checked(raw)
    if all(e.get("slug") != slug for e in events.raw_entries()):
        leftovers.clear(slug)  # of an earlier event with this link
    with _write_lock:
        _owned()
        content.put_event(raw)
        events.clear_cache()
        try:
            target = _export()
        except OSError as exc:
            logger.warning("Saved %s, but the events.json copy could not be written: %s", slug, exc)
            target = None
    logger.info("Admin saved event %s", slug)
    return _no_store(
        {"saved": slug, "file": str(target) if target else None, "checked": _summary(raw, datetime.now(timezone.utc))}
    )


@router.delete("/events/{slug}")
def delete_event(slug: str, _role: str = Depends(_admin)) -> Response:
    with _write_lock:
        _owned()
        if not content.delete_event(slug):
            raise HTTPException(status_code=404, detail="No such event")
        events.clear_cache()
        try:
            _export()
        except OSError as exc:
            logger.warning("Deleted %s, but the events.json copy could not be written: %s", slug, exc)
    leftovers.clear(slug)
    logger.info("Admin deleted event %s", slug)
    return _no_store({"deleted": slug})


@router.get("/events/{slug}/history")
def event_history(slug: str, _role: str = Depends(_admin)) -> Response:
    """Earlier versions of an entry, newest first."""
    if not content.events_owned():
        return _no_store({"versions": []})
    return _no_store({"versions": content.event_history(slug)})


class ImportFrom(BaseModel):
    source: str = Field(pattern="^(copy|bundled)$")


@router.post("/events/import")
def import_events(body: ImportFrom, _role: str = Depends(_admin)) -> Response:
    """Take events.json over again: the copy in the data directory (changed by
    hand) or the one the code ships. Every entry it replaces is kept in the
    history."""
    storage = _storage()
    path = Path(storage["copy"] if body.source == "copy" else storage["bundled"])
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"Could not read {path}: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("events"), list):
        raise HTTPException(status_code=422, detail=f"{path.name} has no events list")
    broken = []
    for entry in data["events"]:
        try:
            events._parse_event(entry)  # noqa: SLF001
        except (events.CatalogueError, ValueError, TypeError, AttributeError) as exc:
            broken.append(str(exc))
    with _write_lock:
        count = content.import_events(data, str(path), note=f"import from {path.name}")
        events.clear_cache()
        try:
            _export()
        except OSError:
            pass
    return _no_store({"imported": count, "from": str(path), "skipped": broken})


# ---------------------------------------------------------------- pictures


@router.post("/images")
async def upload_image(
    request: Request,
    kind: str = Query(..., pattern="^(logo|cover)$"),
    name: str = Query("", max_length=120),
    _role: str = Depends(_admin),
) -> Response:
    """A logo or a cover photo, as the request body (the file itself, not a
    form). Comes back as WebP, with its address."""
    length = int(request.headers.get("content-length") or 0)
    if length > images.MAX_BYTES:
        raise HTTPException(status_code=413, detail=f"At most {images.MAX_BYTES // (1024 * 1024)} MB")
    data = await request.body()
    try:
        stored = images.store(data, kind, name)
    except images.ImageError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except content.ContentError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    logger.info("Admin uploaded a %s: %s (%d bytes as WebP)", kind, stored["id"], stored["bytes"])
    return _no_store(stored, status=201)


@router.get("/images")
def list_images(_role: str = Depends(_admin)) -> Response:
    return _no_store({"images": [{k: v for k, v in i.items()} for i in content.images()]})


# ---------------------------------------------------------------- colours


@router.get("/look/suggest")
def suggest_look(image: str = Query(..., max_length=200), _role: str = Depends(_admin)) -> Response:
    """Colours from an uploaded cover photo."""
    data = look.picture(image)
    if data is None:
        raise HTTPException(status_code=404, detail="Upload the cover photo here to take colours from it")
    return _no_store(look.suggest(data))


@router.get("/look/css")
def preview_look(
    style: str = Query("", max_length=20),
    accent: str = Query("", max_length=7),
    ground: str = Query("", max_length=7),
    _role: str = Depends(_admin),
) -> Response:
    """What the pages would wear, for the editor's preview. Nothing is saved."""
    return _no_store({"css": look.css(look.parse({"style": style, "accent": accent, "ground": ground}))})


# ---------------------------------------------------------------- models


@router.get("/models")
def list_models(
    lat: Optional[float] = Query(None, ge=-90, le=90),
    lon: Optional[float] = Query(None, ge=-180, le=180),
    _role: str = Depends(_admin),
) -> Response:
    """Every model in the catalogue, and, given a point, whether it covers it."""
    station, km = (None, None)
    if lat is not None and lon is not None:
        station, km = stations.nearest(lat, lon)
    out: List[Dict[str, Any]] = []
    chosen = (instance.raw() or {}).get("allowed") or []
    for model in catalogue.models().values():
        entry = model.to_dict()
        # Once the instance is set up, an event chooses among its models.
        entry["allowed"] = not chosen or model.id in chosen
        entry.update(
            family=model.family,
            update_h=model.update_h,
            probability=model.probability,
            ensemble=model.kind == "ensemble",
            missing=list(model.variables_missing),
            retired=model.is_retired(),
            successor=model.successor,
            bbox=list(model.bbox) if model.bbox else None,
        )
        if lat is not None and lon is not None:
            if model.family == "dwd_mosmix":
                ok = station is not None
                why = "" if ok else "no MOSMIX station within 60 km"
                if station is not None:
                    entry["station"] = {"id": station.id, "name": station.name, "km": km}
            else:
                ok, why = model.covers(lat, lon)
            if model.is_retired():
                ok, why = False, f"retired{f', use {model.successor}' if model.successor else ''}"
            entry["covers"], entry["why"] = ok, why
        out.append(entry)
    default = chain.default_sources(lat, lon)
    return _no_store({"models": out, "default": default.to_dict(), "default_is_mosmix": default.mosmix_only})


class ChainCheck(BaseModel):
    sources: Optional[Dict[str, Any]] = None


@router.post("/sources/check")
def check_sources(body: ChainCheck, _role: str = Depends(_admin)) -> Response:
    """Whether a chain parses, and what it warns about, before it is saved."""
    try:
        parsed = provider_sources.parse(body.sources, "sources")
    except ModelError as exc:
        return _no_store({"ok": False, "error": str(exc)})
    return _no_store({"ok": True, "warnings": parsed.warnings(), "models": parsed.models()})


# ---------------------------------------------------------------- the instance's area and models


#: Where the Weatherfur hub lives, which lists the instances that agree to it.
HUB_URL = hublink.HUB_URL


class InstanceIn(BaseModel):
    #: One box; ``areas`` (2026-11-30) wins when both are given.
    area: Optional[List[float]] = Field(default=None, min_length=4, max_length=4)
    areas: Optional[List[List[float]]] = Field(default=None, min_length=1, max_length=instance.MAX_AREAS)
    allowed: List[str] = Field(default_factory=list, max_length=60)
    sources: Dict[str, Any] = Field(default_factory=dict)
    furcasters_may_switch: bool = False
    note: str = Field(default="", max_length=200)
    venue: Optional[Dict[str, Any]] = None
    #: None keeps what is saved; the hub is opt-out (listed unless False).
    hub_listed: Optional[bool] = None
    #: auto, dwd, cams or off (2026-11-29). None keeps what is saved.
    pollen: Optional[str] = Field(default=None, max_length=8)
    #: Feedback totals for the hub (2026-12-13): off unless True. None keeps it.
    share_feedback: Optional[bool] = None
    #: Only for the review's estimate (2026-12-21): the costs as low spec mode
    #: would fetch. Saved through PUT /switches, never here; None = as saved.
    low_spec: Optional[bool] = None

    def boxes(self) -> List[List[float]]:
        if self.areas:
            return self.areas
        if self.area:
            return [self.area]
        raise instance.InstanceError("Give at least one area.")


def _instance_payload() -> Dict[str, Any]:
    current = instance.raw()
    area = [list(box) for box in instance.areas_of(current)] or [list(instance.suggested_area())]
    allowed = (current or {}).get("allowed") or []
    chain_raw = (current or {}).get("sources") or {}
    out = instance.review(area, allowed, chain_raw or None, (current or {}).get("venue"))
    out.update(
        set_up=instance.is_set_up(),
        # Never set up: automatic, unless config.json names a chain.
        automatic=instance.automatic() or not chain_raw and not settings.sources,
        current=current,
        suggested_area=list(instance.suggested_area()),
        suggested_areas=[list(box) for box in instance.suggested_areas()],
        history=[{k: v for k, v in h.items() if k != "before"} | {"can_undo": bool(h.get("before"))}
                 for h in instance.history()],
        config_sources=bool(settings.sources),
        public_url=settings.site.public_url,
        hub_url=HUB_URL,
        discord_url=settings.site.discord_url,
        native_enabled=_native_enabled(),
        switches=switches.describe(),
        recommended=_recommended((current or {}).get("venue")),
    )
    return out


def _recommended(venue: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """The best chain per region (app/providers/recommend.py): the table, each
    event's own with the models that reach it, and as ``default`` the main
    event's (the venue's, else the biggest), where choosing by hand starts."""
    slug = (venue or {}).get("event")
    listed = sorted(events.local_catalogue(), key=lambda e: (e.slug != slug, e.sample, -(e.attendance or 0)))
    main = (listed[0].latitude, listed[0].longitude, listed[0].country) if listed else (
        settings.location.latitude, settings.location.longitude, "")
    return {
        "default": recommend.for_place(*main),
        "regions": recommend.table(),
        "events": {
            e.slug: {"sources": recommend.for_place(e.latitude, e.longitude, e.country),
                     "region": recommend.region_of(e.latitude, e.longitude, e.country).name,
                     "reaches": recommend.reaching(e.latitude, e.longitude)}
            for e in listed
        },
    }


def _native_enabled() -> bool:
    """Whether this server fetches DWD's own ICON files (config.json)."""
    try:
        from app.providers import dwd_icon  # noqa: PLC0415

        return bool(dwd_icon.options()["enabled"])
    except Exception:  # noqa: BLE001
        return False


@router.get("/instance")
def get_instance(_role: str = Depends(_admin)) -> Response:
    return _no_store(_instance_payload())


@router.post("/instance/review")
def review_instance(body: InstanceIn, _role: str = Depends(_admin)) -> Response:
    # A choice that cannot be saved is still a review (2026-11-30): 200 with
    # its problems, which the page shows. The 422 it was came out as "The
    # server answered 422" while the admin dragged a box too large.
    try:
        return _no_store(instance.review(body.boxes(), body.allowed, body.sources or None, body.venue, body.low_spec))
    except instance.InstanceError as exc:
        return _no_store({"problems": [str(exc)], "invalid": True})


@router.put("/instance")
def save_instance(body: InstanceIn, _role: str = Depends(_admin)) -> Response:
    try:
        instance.save(body.boxes(), body.allowed, body.sources, furcasters_may_switch=body.furcasters_may_switch,
                      venue=body.venue, hub_listed=body.hub_listed, pollen=body.pollen,
                      share_feedback=body.share_feedback, by="admin", note=body.note)
    except (instance.InstanceError, ModelError) as exc:
        raise HTTPException(422, str(exc)) from None
    return _no_store(_instance_payload())


@router.post("/instance/undo/{index}")
def undo_instance(index: int, _role: str = Depends(_admin)) -> Response:
    try:
        instance.undo(index, by="admin")
    except (instance.InstanceError, ModelError) as exc:
        raise HTTPException(422, str(exc)) from None
    return _no_store(_instance_payload())


class SwitchesIn(BaseModel):
    #: Each on its own: one left out (None) stays as it is (app/switches.py).
    public_api: Optional[bool] = None
    low_spec: Optional[bool] = None


@router.get("/switches")
def get_switches(_role: str = Depends(_admin)) -> Response:
    """The WeatherFur API and low spec mode (2026-12-21)."""
    return _no_store(switches.describe())


@router.put("/switches")
def put_switches(body: SwitchesIn, _role: str = Depends(_admin)) -> Response:
    try:
        switches.save(public_api=body.public_api, low_spec=body.low_spec, by="admin")
    except content.ContentError as exc:
        raise HTTPException(503, str(exc)) from None
    if body.low_spec is not None:
        # The event pages' payloads carry the radar list and the outlook:
        # worked out again, so the change shows within a page load.
        instance._clear_forecasts()  # noqa: SLF001 - the same "show it now" as a chain change
    return _no_store(switches.describe())


class HubLinkIn(BaseModel):
    #: Each switch on its own: one left out (None) stays as it is.
    listed: Optional[bool] = None
    #: Feedback totals in the manifest (2026-12-13), off by default.
    share_feedback: Optional[bool] = None


@router.get("/hublink")
def get_hublink(check: bool = Query(False), _role: str = Depends(_admin)) -> Response:
    """The line to the Weatherfur hub, for Health (2026-11-28)."""
    return _no_store(hublink.status(force=check))


@router.put("/hublink")
def put_hublink(body: HubLinkIn, _role: str = Depends(_admin)) -> Response:
    if body.listed is not None:
        instance.set_hub_listed(body.listed, by="admin")
    if body.share_feedback is not None:
        instance.set_share_feedback(body.share_feedback, by="admin")
    return _no_store(hublink.status())


class TestIn(BaseModel):
    models: List[str] = Field(default_factory=list, max_length=30)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


@router.post("/instance/test")
def instance_test(body: TestIn, _role: str = Depends(_admin)) -> Response:
    """Test the connection to each model at a point, now (2026-11-29)."""
    return _no_store(instance.test_models(body.models, body.latitude, body.longitude))


@router.get("/instance/health")
def instance_health(_role: str = Depends(_admin)) -> Response:
    return _no_store(instance.health())


# ---------------------------------------------------------------- the maps (2026-11-25)


class MapsIn(BaseModel):
    models: List[str] = Field(default_factory=list, max_length=30)
    kinds: Dict[str, str] = Field(default_factory=dict)
    radar: bool = True
    radar_forecast: bool = False
    radar_ruc: bool = False
    pollen: bool = True
    contours: bool = True
    default_model: str = ""


def _maps_box(event: Optional[str]) -> tuple:
    try:
        return maps.bbox_for(event)
    except LookupError:
        raise HTTPException(404, "No such event") from None


@router.get("/maps")
def get_maps(event: Optional[str] = Query(None, max_length=80), _role: str = Depends(_admin)) -> Response:
    return _no_store(maps.admin_view(_maps_box(event)))


@router.put("/maps")
def save_maps(body: MapsIn, _role: str = Depends(_admin)) -> Response:
    try:
        maps.save(body.model_dump(), by="admin")
    except maps.MapsError as exc:
        raise HTTPException(422, str(exc)) from None
    return _no_store(maps.admin_view(_maps_box(None)))


@router.delete("/maps")
def reset_maps(_role: str = Depends(_admin)) -> Response:
    """Back to what the instance always showed."""
    maps.reset(by="admin")
    return _no_store(maps.admin_view(_maps_box(None)))


@router.get("/maps/test.png")
def test_map(
    model: str = Query(..., pattern="^[a-z0-9_]{1,40}$"),
    kind: str = Query(..., pattern="^[a-z][a-z0-9]{0,19}$"),
    time: str = Query("", max_length=20),
    width: int = Query(480, ge=100, le=900),
    lines: int = Query(1, ge=0, le=1),
    event: Optional[str] = Query(None, max_length=80),
    _role: str = Depends(_admin),
) -> Response:
    """Build one map of any model with maps, offered or not, to try it out.
    The headers say what it read and how long it took."""
    try:
        result = maps.image(model, kind, time, _maps_box(event), width=width, contours=bool(lines),
                            level="admin", prefetch_next=False)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"{type(exc).__name__}: {exc}"[:300]) from exc
    return maps.response(result, 600, private=True)


# ---------------------------------------------------------------- stations


@router.get("/stations/near")
def stations_near(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    country: str = Query("", max_length=2),
    _role: str = Depends(_admin),
) -> Response:
    """The closest stations of each kind: for "Right now" (DWD, NOAA, own)
    and for the MOSMIX forecast. ``country`` makes "Automatic" pick as the
    event will: DWD in Germany, NOAA elsewhere."""
    near = observing.nearby(lat, lon)
    mosmix = []
    for station in stations._load():  # noqa: SLF001
        km = stations.distance_km(lat, lon, station.latitude, station.longitude)
        if km <= stations.MAX_DISTANCE_KM:
            mosmix.append({"id": station.id, "name": station.name.title(), "km": round(km, 1),
                           "lat": station.latitude, "lon": station.longitude, "elev": station.elevation})
    mosmix.sort(key=lambda s: s["km"])
    probe = type("Probe", (), {"latitude": lat, "longitude": lon, "observed": (), "name": "",
                               "country": country.upper(), "warncells": (),
                               "station_id": mosmix[0]["id"] if mosmix else "", "station_name": ""})()
    return _no_store({**near, "mosmix": mosmix[:6], "automatic": observing.resolve(probe)})


@router.get("/place")
def place_info(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    _role: str = Depends(_admin),
) -> Response:
    """City, country, DWD warning area and whether the place is in Germany,
    for the editor to fill in (app/cons/placeinfo.py)."""
    from app.cons import placeinfo  # noqa: PLC0415

    return _no_store(placeinfo.lookup(lat, lon))


def _own_station_view(entry: Dict[str, Any]) -> Dict[str, Any]:
    reading = measurements.latest_of(entry.get("sensor_id") or "") if entry.get("sensor_id") else None
    latest_any = None
    for item in measurements.store.latest():
        if item.get("sensor_id") == entry.get("sensor_id"):
            latest_any = measurements.present(item)
    return {**entry, "fresh": reading is not None, "latest": latest_any}


@router.get("/stations")
def list_stations(_role: str = Depends(_admin)) -> Response:
    try:
        own = [_own_station_view(s) for s in content.station_rows()]
    except content.ContentError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    used = {}
    for raw in events.raw_entries():
        observed = raw.get("observed") or {}
        if isinstance(observed, dict) and observed.get("source") == "own":
            used.setdefault(str(observed.get("id")), []).append(raw.get("name") or raw.get("slug"))
    return _no_store(
        {
            "stations": own,
            "used_by": used,
            "instance_token": bool(settings.measurements.token),
            "inventory": observing.inventory_status(),
            "max_km": settings.observing.max_km,
        }
    )


class OwnStation(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9\-]{0,39}$")
    name: str = Field(min_length=1, max_length=80)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    elevation: Optional[float] = Field(default=None, ge=-500, le=9000)
    sensor_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,39}$")
    note: str = Field(default="", max_length=300)


@router.put("/stations/{station_id}")
def save_station(station_id: str, body: OwnStation, _role: str = Depends(_admin)) -> Response:
    if body.id != station_id:
        raise HTTPException(status_code=422, detail="The id in the address and in the entry differ")
    for other in content.station_rows():
        if other["id"] != station_id and other.get("sensor_id") == body.sensor_id:
            raise HTTPException(status_code=422, detail=f"Sensor {body.sensor_id} belongs to {other['name']} already")
    content.put_station(body.model_dump())
    events.clear_cache()
    return _no_store(_own_station_view(content.get_station(station_id) or body.model_dump()))


@router.delete("/stations/{station_id}")
def delete_station(station_id: str, _role: str = Depends(_admin)) -> Response:
    if not content.delete_station(station_id):
        raise HTTPException(status_code=404, detail="No such station")
    return _no_store({"deleted": station_id})


@router.post("/stations/{station_id}/key")
def new_station_key(station_id: str, _role: str = Depends(_admin)) -> Response:
    """A new key for the station's device. Shown once: only its hash is kept,
    and the old key stops working."""
    if content.get_station(station_id) is None:
        raise HTTPException(status_code=404, detail="No such station")
    import secrets  # noqa: PLC0415

    key = f"fws_{secrets.token_urlsafe(32)}"
    content.set_station_key(station_id, measurements.key_hash(key))
    logger.info("New key for own station %s", station_id)
    return _no_store({"key": key})


@router.post("/stations/inventory")
def refresh_inventory(_role: str = Depends(_admin)) -> Response:
    """Fetch NOAA's station inventory now, rather than when it is a week old."""
    observing.noaa_inventory(refresh=True)
    return _no_store(observing.inventory_status())


# ---------------------------------------------------------------- health


@router.get("/health")
def health(_role: str = Depends(_admin)) -> Response:
    try:
        usage = openmeteo.usage()
    except Exception as exc:  # noqa: BLE001 - a health page must still answer
        usage = {"error": str(exc)}
    try:
        native = native_worker.status()
    except Exception as exc:  # noqa: BLE001
        native = {"error": str(exc)}
    try:
        from app.longrange import state as longrange_state  # noqa: PLC0415

        long_range = longrange_state.refresher.status()
    except Exception as exc:  # noqa: BLE001
        long_range = {"error": str(exc)}
    directory = config.data_dir()
    return _no_store(
        {
            "now": datetime.now(timezone.utc).isoformat(),
            "openmeteo": usage,
            "worker": native,
            "longrange": long_range,
            "logins": auth.status(),
            "data_dir": str(directory) if directory else None,
            "data_dir_writable": bool(directory and os.access(directory, os.W_OK)),
            "events": len(events.catalogue()),
            "database": content.status(),
            "stations": observing.inventory_status(),
        }
    )


# ---------------------------------------------------------------- furcasters


@router.get("/furcasters")
def furcaster_overview(_role: str = Depends(_admin)) -> Response:
    return _no_store(
        {
            "password": auth.status()["furcaster"],
            "names": furcasters.names(),
            "warnings": furcasters.all_warnings(),
        }
    )


@router.post("/furcasters/warnings/{warning_id}/end")
def end_furcaster_warning(warning_id: str, _role: str = Depends(_admin)) -> Response:
    return _no_store(furcasters.end_now(warning_id))


@router.delete("/furcasters/warnings/{warning_id}")
def delete_furcaster_warning(warning_id: str, _role: str = Depends(_admin)) -> Response:
    furcasters.delete(warning_id)
    return _no_store({"deleted": warning_id})


# ---------------------------------------------------------------- feedback


# ---------------------------------------------------------------- logs


@router.get("/logs")
def get_logs(
    level: str = Query("DEBUG", max_length=10),
    q: str = Query("", max_length=200),
    logger: str = Query("", max_length=120),
    after: int = Query(0, ge=0),
    limit: int = Query(500, ge=1, le=2000),
    _role: str = Depends(_admin),
) -> Response:
    """The server's newest log lines for System (app/logbuffer.py, 2026-12-13):
    at ``level`` or above, newest first; ``after`` = only lines newer than that
    id, for following live. Secrets are hidden before a line is kept."""
    return _no_store(logbuffer.handler.read(level=level, q=q, logger=logger, after=after, limit=limit))


@router.get("/feedback")
def feedback_overview(_role: str = Depends(_admin)) -> Response:
    # "summary": the slider's count, average and spread per event (2026-12-13);
    # "events" is the older happy / not happy count the tab showed before.
    # "hub": on a hub, the totals the instances it reads share, to set beside
    # the own; "share_feedback": whether this instance's totals go to the hub.
    return _no_store({
        "summary": content.feedback_summary(),
        "events": content.feedback_counts(),
        "texts": content.feedback_texts(),
        "share_feedback": instance.hub_shares_feedback(),
        "hub_enabled": settings.hub.enabled,
        "hub": _hub_feedback(),
    })


def _hub_feedback() -> List[Dict[str, Any]]:
    """The instances' feedback totals, on a hub only (app/hub/federation.py)."""
    if not settings.hub.enabled:
        return []
    from app.hub import federation  # noqa: PLC0415

    return federation.feedback_for_admin()


@router.delete("/feedback/{vote_id}")
def delete_feedback(vote_id: str, _role: str = Depends(_admin)) -> Response:
    content.delete_feedback(vote_id)
    return _no_store({"deleted": vote_id})


# ---------------------------------------------------------------- the hub (phase 3, 2026-11-24)
#
# Only on a hub (hub.enabled): the instances it reads, and the events they
# offer, waiting for the admin's yes. See app/hub/federation.py.


def _hub_on() -> None:
    if not settings.hub.enabled:
        raise HTTPException(status_code=404, detail="This instance is not a hub (hub.enabled)")


def _hub_payload() -> Dict[str, Any]:
    from app.hub import federation  # noqa: PLC0415

    return federation.overview_for_admin(e.slug for e in events.local_catalogue())


def _hub_call(fn, *args) -> Response:
    from app.hub import federation  # noqa: PLC0415

    _hub_on()
    try:
        result = fn(*args)
    except federation.HubError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    events.clear_cache()
    return _no_store({"result": result, "hub": _hub_payload()})


class HubInstanceIn(BaseModel):
    base_url: str = Field(min_length=8, max_length=200)


@router.get("/hub")
def hub_overview(_role: str = Depends(_admin)) -> Response:
    _hub_on()
    return _no_store(_hub_payload())


@router.post("/hub/instances")
def hub_add(body: HubInstanceIn, _role: str = Depends(_admin)) -> Response:
    from app.hub import federation  # noqa: PLC0415

    def add_and_read() -> Dict[str, Any]:
        added = federation.add_instance(body.base_url)
        return federation.refresh_instance(added["id"])

    return _hub_call(add_and_read)


@router.delete("/hub/instances/{instance_id}")
def hub_remove(instance_id: str, _role: str = Depends(_admin)) -> Response:
    from app.hub import federation  # noqa: PLC0415

    return _hub_call(federation.remove_instance, instance_id)


@router.post("/hub/instances/{instance_id}/refresh")
def hub_refresh(instance_id: str, _role: str = Depends(_admin)) -> Response:
    from app.hub import federation  # noqa: PLC0415

    return _hub_call(federation.refresh_instance, instance_id)


@router.post("/hub/events/{instance_id}/{slug}/{action}")
def hub_event_action(instance_id: str, slug: str, action: str, _role: str = Depends(_admin)) -> Response:
    from app.hub import federation  # noqa: PLC0415

    actions = {
        "approve": federation.approve,
        "reject": federation.reject,
        "accept-changes": federation.accept_changes,
        "decline-changes": federation.decline_changes,
    }
    if action not in actions:
        raise HTTPException(status_code=404, detail="Not found")
    return _hub_call(actions[action], instance_id, slug)
