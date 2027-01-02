"""The instance's own choice of area and models (2026-11-24).

A convention that runs Weatherfur chooses, when it sets up its instance:

* **its areas**: the regions its events are in, one box or several
  (2026-11-30: a convention in Germany and a meet in the US need two boxes,
  not one across the Atlantic). They keep every estimate and every native
  download to those regions. Each box is capped (``MAX_SPAN_DEG``, up to
  ``MAX_AREAS`` of them); taking more than ``MAX_DOMAIN_SHARE`` of a regional
  model's domain is a warning since 2026-11-30, no longer a refusal;
* **the models it allows**: from the catalogue (app/providers/models.toml),
  with each one's coverage of the area and an estimate of what it costs
  (app/providers/usage.py);
* **the chain**: which allowed model leads, which follow, which fill gaps and
  which ensembles give the rain probability. "Automatic" (2026-12-26, saved
  as no ``sources``) gives every event the best chain for its region
  (app/providers/recommend.py); a chain set by hand is the default for every
  event without one of its own.

The furcasters may later switch the chain between allowed models from their
desk, if the admin lets them. Every change is kept in a short history with
who made it, so the admin can see it and put it back.

Kept in the admin database's ``meta`` table (app/content.py) as JSON.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence

from app import content
from app.cons import events
from app.providers import catalogue, recommend, usage
from app.providers import sources as provider_sources
from app.providers.catalogue import CatalogueError
from app.providers.sources import Sources

logger = logging.getLogger(__name__)

KEY = "instance.models"
HISTORY_KEY = "instance.models.history"
HISTORY_KEEP = 40

#: Largest span of the area, in degrees of latitude and of longitude.
MAX_SPAN_DEG = (14.0, 20.0)
#: Areas above this share of a limited-area model's domain get a warning.
MAX_DOMAIN_SHARE = 0.5
#: How many boxes an instance may have.
MAX_AREAS = 8
#: A suggested area when nothing is set: around the events, else Germany.
DEFAULT_AREA = (47.0, 5.5, 55.2, 15.5)

_lock = threading.Lock()
_cache: Dict[str, Any] = {"at": 0.0, "raw": None, "sources": None}
RELOAD_S = 30.0


class InstanceError(ValueError):
    """The chosen area, models or chain cannot be saved as they are."""


# ---------------------------------------------------------------- reading


def raw() -> Optional[Dict[str, Any]]:
    try:
        text = content.get_meta(KEY)
    except content.ContentError as exc:
        logger.warning("instance settings unreadable: %s", exc)
        return None
    if not text:
        return None
    try:
        value = json.loads(text)
    except ValueError:
        logger.error("instance settings are not JSON; ignored")
        return None
    return value if isinstance(value, dict) else None


def _reload(force: bool = False) -> None:
    with _lock:
        where = str(content.path())
        if not force and _cache.get("path") == where and time.monotonic() - _cache["at"] < RELOAD_S:
            return
        value = raw()
        parsed: Optional[Sources] = None
        if value and value.get("sources"):
            try:
                parsed = provider_sources.parse(value["sources"], "instance sources")
            except CatalogueError as exc:
                logger.error("%s -- falling back to config.json", exc)
        _cache.update(at=time.monotonic(), raw=value, sources=parsed, path=where)


def sources() -> Optional[Sources]:
    """The chain set by hand, or None (then app/providers/chain.py default_sources)."""
    _reload()
    return _cache["sources"]


def automatic() -> bool:
    """Whether the admin chose the best chain per region. Never set up at all
    is False: then config.json may still name a chain."""
    _reload()
    value = _cache["raw"] or {}
    return "sources" in value and not value["sources"]


def is_set_up() -> bool:
    _reload()
    value = _cache["raw"]
    return bool(value and areas_of(value) and value.get("allowed"))


# ---------------------------------------------------------------- the area


def _area(value: Any) -> tuple:
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise InstanceError("The area is [south, west, north, east] in degrees.")
    try:
        south, west, north, east = (round(float(v), 3) for v in value)
    except (TypeError, ValueError):
        raise InstanceError("The area's corners must be numbers.") from None
    if not (-90 <= south < north <= 90 and -180 <= west < east <= 180):
        raise InstanceError("The area's south must be below its north and its west left of its east.")
    if north - south > MAX_SPAN_DEG[0] or east - west > MAX_SPAN_DEG[1]:
        raise InstanceError(
            f"The area is too large: at most {MAX_SPAN_DEG[0]:g}° north to south and "
            f"{MAX_SPAN_DEG[1]:g}° west to east. Choose the region your events are in."
        )
    return south, west, north, east


def _areas(value: Any) -> List[tuple]:
    """One box [south, west, north, east] or a list of boxes, checked."""
    if isinstance(value, (list, tuple)) and value and isinstance(value[0], (list, tuple)):
        if len(value) > MAX_AREAS:
            raise InstanceError(f"At most {MAX_AREAS} areas.")
        out = []
        for number, box in enumerate(value, 1):
            try:
                out.append(_area(box))
            except InstanceError as exc:
                if len(value) == 1:
                    raise
                raise InstanceError(f"Area {number}: {exc}") from None
        return out
    return [_area(value)]


def areas_of(value: Optional[Dict[str, Any]]) -> List[tuple]:
    """The saved boxes of an instance setting (``area`` alone before
    2026-11-30, ``areas`` since; ``area`` is still written as the first)."""
    value = value or {}
    found = value.get("areas") or ([value["area"]] if value.get("area") else [])
    return [tuple(box) for box in found]


def areas() -> List[tuple]:
    _reload()
    return areas_of(_cache["raw"])


def in_areas(boxes: Sequence[Sequence[float]], lat: float, lon: float) -> bool:
    return any(s <= lat <= n and w <= lon <= e for s, w, n, e in boxes)


def _venue(value: Any) -> Optional[Dict[str, Any]]:
    """The convention's own place: a name, a point and maybe a picture."""
    if not value:
        return None
    if not isinstance(value, dict):
        raise InstanceError("The venue is a name, a latitude and a longitude.")
    name = str(value.get("name") or "").strip()[:80]
    try:
        lat, lon = float(value.get("latitude")), float(value.get("longitude"))
    except (TypeError, ValueError):
        raise InstanceError("The venue needs a latitude and a longitude.") from None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise InstanceError("The venue's latitude or longitude is out of range.")
    if not name:
        raise InstanceError("Give the venue a name.")
    image = str(value.get("image") or "")
    if image and not (image.startswith("/uploads/") and image.endswith(".webp")):
        raise InstanceError("The venue's picture must be one uploaded here.")
    out = {"name": name, "latitude": round(lat, 5), "longitude": round(lon, 5), "image": image}
    # Since 2026-11-28 the admin picks the venue from its events: the slug
    # says which one, so the tab can show it chosen again.
    slug = str(value.get("event") or "").strip()[:48]
    if slug:
        out["event"] = slug
    return out


#: Where the pollen on the event pages comes from (2026-11-29): "auto" is DWD's
#: ICON-ART in Germany and CAMS Europe elsewhere in Europe; outside Europe no
#: open pollen forecast reaches.
POLLEN_SOURCES = ("auto", "dwd", "cams", "off")


def _pollen_choice(value: Any) -> str:
    value = str(value or "auto")
    if value not in POLLEN_SOURCES:
        raise InstanceError(f"Pollen comes from auto, dwd, cams or off, not {value!r}.")
    return value


def pollen_source() -> str:
    try:
        return _pollen_choice((raw() or {}).get("pollen"))
    except InstanceError:
        return "auto"


def venue() -> Optional[Dict[str, Any]]:
    _reload()
    return ((_cache["raw"] or {}).get("venue")) or None


def hub_listed() -> bool:
    """Shown in the Weatherfur hub unless the admin opted out (2026-11-25:
    opt-out and recommended, where it was opt-in)."""
    _reload()
    hub = (_cache["raw"] or {}).get("hub") or {}
    return bool(hub.get("listed", True))


#: The keys of the feedback switch inside ``hub``; every write of ``hub``
#: carries them over, so changing one switch never flips the other.
FEEDBACK_KEYS = ("share_feedback", "share_feedback_since", "share_feedback_by")


def hub_shares_feedback() -> bool:
    """Whether the manifest carries each event's feedback totals (2026-12-13).

    Off unless the admin turns it on, unlike the listing itself: the answers
    are the visitors', so passing on even their totals is a choice the
    instance makes, never a default it inherits."""
    _reload()
    hub = (_cache["raw"] or {}).get("hub") or {}
    return hub.get("share_feedback") is True


def area_around(lat: float, lon: float) -> tuple:
    """A modest box around one place: about 450 km by 400 km."""
    return tuple(round(v, 2) for v in (max(-89.0, lat - 2.0), max(-179.0, lon - 3.0), min(89.0, lat + 2.0), min(179.0, lon + 3.0)))


def suggested_area() -> tuple:
    """Around the venue, else around this instance's events with a margin,
    else DEFAULT_AREA."""
    place = venue()
    if place:
        return area_around(place["latitude"], place["longitude"])
    places = [(e.latitude, e.longitude) for e in events.local_catalogue() if not e.sample]
    if not places:
        places = [(e.latitude, e.longitude) for e in events.local_catalogue()]
    if not places:
        return DEFAULT_AREA
    lats = [p[0] for p in places]
    lons = [p[1] for p in places]
    pad = 1.5
    south, north = max(-89.0, min(lats) - pad), min(89.0, max(lats) + pad)
    west, east = max(-179.0, min(lons) - pad * 1.5), min(179.0, max(lons) + pad * 1.5)
    # Keep within the cap: centre a capped box on the events.
    if north - south > MAX_SPAN_DEG[0]:
        mid = (north + south) / 2
        south, north = mid - MAX_SPAN_DEG[0] / 2, mid + MAX_SPAN_DEG[0] / 2
    if east - west > MAX_SPAN_DEG[1]:
        mid = (east + west) / 2
        west, east = mid - MAX_SPAN_DEG[1] / 2, mid + MAX_SPAN_DEG[1] / 2
    return tuple(round(v, 2) for v in (south, west, north, east))


def suggested_areas() -> List[tuple]:
    """One box per group of events (2026-11-30): events that fit together in
    one capped box share it, the others get their own. Around the venue alone,
    else DEFAULT_AREA, when there are no events."""
    found = [e for e in events.local_catalogue() if not e.sample] or list(events.local_catalogue())
    if not found:
        return [suggested_area()]
    pad_lat, pad_lon = 1.5, 2.25
    groups: List[List[tuple]] = []
    for lat, lon in sorted({(e.latitude, e.longitude) for e in found}):
        for group in groups:
            lats = [p[0] for p in group] + [lat]
            lons = [p[1] for p in group] + [lon]
            if (max(lats) - min(lats) + 2 * pad_lat <= MAX_SPAN_DEG[0]
                    and max(lons) - min(lons) + 2 * pad_lon <= MAX_SPAN_DEG[1]):
                group.append((lat, lon))
                break
        else:
            groups.append([(lat, lon)])
    out = []
    for group in groups[:MAX_AREAS]:
        lats = [p[0] for p in group]
        lons = [p[1] for p in group]
        box = (max(-89.0, min(lats) - pad_lat), max(-179.0, min(lons) - pad_lon),
               min(89.0, max(lats) + pad_lat), min(179.0, max(lons) + pad_lon))
        out.append(tuple(round(v, 2) for v in box))
    return out


def places_in(area: Any, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Events not over yet, and whether each lies in one of the areas."""
    now = now or datetime.now(timezone.utc)
    boxes = _areas(area)
    out = []
    for event in events.local_catalogue():
        if event.end < now - timedelta(hours=6):
            continue
        inside = in_areas(boxes, event.latitude, event.longitude)
        out.append(
            {
                "slug": event.slug,
                "name": event.name,
                "latitude": event.latitude,
                "longitude": event.longitude,
                "country": event.country,
                "inside": inside,
                "sample": event.sample,
                "own_chain": bool(event.sources),
            }
        )
    return out


# ---------------------------------------------------------------- the review


def review(
    area: Any,
    allowed: Sequence[str],
    sources_raw: Optional[Dict[str, Any]],
    venue_raw: Optional[Dict[str, Any]] = None,
    low_spec: Optional[bool] = None,
) -> Dict[str, Any]:
    """Everything the setup page shows for a choice, saved or not: each
    model's coverage and cost, the chain's warnings, the totals. ``area`` is
    one box or a list of boxes. ``low_spec`` counts the costs as low spec
    mode fetches (app/switches.py); None takes the saved switch."""
    if low_spec is None:
        from app import switches  # noqa: PLC0415

        low_spec = switches.low_spec()
    boxes = _areas(area)
    area = boxes if len(boxes) > 1 else boxes[0]
    places = places_in(boxes)
    try:
        place = _venue(venue_raw) if venue_raw else None
    except InstanceError:
        place = None
    if place:
        places.insert(0, {
            "slug": "",
            "name": place["name"],
            "latitude": place["latitude"],
            "longitude": place["longitude"],
            "inside": in_areas(boxes, place["latitude"], place["longitude"]),
            "sample": False,
            "own_chain": False,
            "venue": True,
        })
    count = sum(1 for p in places if p["inside"] and not p["sample"]) or 1
    rows = []
    for model in catalogue.models().values():
        cover, why = usage.coverage(model, area)
        share = usage.domain_share(model, area)
        if model.is_retired():
            cover, why = "none", "retired"
        rows.append(
            {
                **model.to_dict(),
                "family": model.family,
                "update_h": model.update_h,
                "ensemble": model.kind == "ensemble",
                "missing": list(model.variables_missing),
                "bbox": list(model.bbox) if model.bbox else None,
                "outline": catalogue.outline(model),
                "coverage": cover,
                "why": why,
                "domain_share": round(share, 4) if share is not None else None,
                "too_much_of_domain": share is not None and share > MAX_DOMAIN_SHARE,
                "allowed": model.id in allowed,
                "openmeteo": usage.openmeteo_cost(model, count, low_spec),
                "native": usage.native_cost(model, area),
            }
        )
    problems: List[str] = []
    warnings: List[str] = []
    parsed = None
    if sources_raw:
        try:
            parsed = provider_sources.parse(sources_raw, "chain")
        except CatalogueError as exc:
            problems.append(str(exc))
    if parsed is not None:
        warnings.extend(parsed.warnings())
        outside = [m for m in parsed.models() if m not in allowed]
        if outside:
            problems.append(f"The chain uses models that are not allowed: {', '.join(outside)}")
        by_id = {r["id"]: r for r in rows}
        for model_id in parsed.models():
            row = by_id.get(model_id)
            if row and row["coverage"] == "none":
                warnings.append(f"{row['name']} does not reach the area: {row['why']}")
    # No longer a refusal (2026-11-30): forecasts are asked per place, so a
    # big area costs nothing more on Open-Meteo. The model tile still says so
    # (too_much_of_domain).
    # The automatic chains bring their own models (_with_automatic).
    if not allowed and sources_raw:
        problems.append("Allow at least one model.")
    if place and not places[0]["inside"]:
        problems.append(f"{place['name']} lies outside the area{'s' if len(boxes) > 1 else ''}: move an area over it.")
    if place:
        by_id = {r["id"]: r for r in rows}
        for model_id in allowed:
            row = by_id.get(model_id)
            model = catalogue.models().get(model_id)
            if row and model and model.family != "dwd_mosmix" and not model.covers(place["latitude"], place["longitude"])[0]:
                warnings.append(f"{row['name']} does not reach {place['name']}.")
    chosen = parsed.models() if parsed else automatic_models(places) or list(allowed)
    return {
        "area": list(boxes[0]),
        "areas": [list(box) for box in boxes],
        "area_km2": round(usage.area_km2(boxes)),
        "max_areas": MAX_AREAS,
        "max_span_deg": list(MAX_SPAN_DEG),
        "max_domain_share": MAX_DOMAIN_SHARE,
        "places": places,
        "models": rows,
        "estimate": usage.estimate(area, chosen, count, low_spec),
        "estimate_allowed": usage.estimate(area, list(allowed), count, low_spec),
        "low_spec": bool(low_spec),
        "problems": problems,
        "warnings": warnings,
    }


# ---------------------------------------------------------------- writing


def _history_append(entry: Dict[str, Any]) -> None:
    try:
        old = json.loads(content.get_meta(HISTORY_KEY) or "[]")
    except ValueError:
        old = []
    old.insert(0, entry)
    content.set_meta(HISTORY_KEY, json.dumps(old[:HISTORY_KEEP], ensure_ascii=False))


def history() -> List[Dict[str, Any]]:
    try:
        value = json.loads(content.get_meta(HISTORY_KEY) or "[]")
    except (ValueError, content.ContentError):
        return []
    return value if isinstance(value, list) else []


def automatic_models(places: Sequence[Dict[str, Any]]) -> List[str]:
    """Every model the automatic chains of these places use."""
    out: List[str] = []
    for place in places:
        chain = recommend.automatic(place["latitude"], place["longitude"], place.get("country") or "")
        out += [m for m in chain.models() if m not in out]
    return out


def save(
    area: Any,
    allowed: Sequence[str],
    sources_raw: Dict[str, Any],
    *,
    furcasters_may_switch: bool,
    venue: Any = ...,
    hub_listed: Optional[bool] = None,
    pollen: Optional[str] = None,
    share_feedback: Optional[bool] = None,
    by: str = "admin",
    note: str = "",
) -> Dict[str, Any]:
    """``venue``, ``hub_listed``, ``pollen`` and ``share_feedback`` left out
    keep what is saved. No ``sources_raw``: the best chain per region."""
    previous = raw()
    allowed = [m for m in dict.fromkeys(allowed) if m in catalogue.models()]
    place = (previous or {}).get("venue") if venue is ... else _venue(venue)
    listed = bool(((previous or {}).get("hub") or {}).get("listed", True)) if hub_listed is None else bool(hub_listed)
    result = review(area, allowed, sources_raw, place)
    if result["problems"]:
        raise InstanceError(" ".join(result["problems"]))
    if not sources_raw:
        # What the events use now may also be picked for maps and by furcasters.
        allowed += [m for m in automatic_models(result["places"]) if m not in allowed]
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    old_hub = (previous or {}).get("hub") or {}
    value = {
        "area": result["area"],
        "areas": result["areas"],
        "allowed": allowed,
        "sources": provider_sources.parse(sources_raw, "chain").to_dict() if sources_raw else None,
        "furcasters_may_switch": bool(furcasters_may_switch),
        "venue": place,
        "hub": {
            "listed": listed,
            "since": old_hub.get("since") if old_hub.get("listed") == listed else now,
            **_feedback_switch(old_hub, share_feedback, by, now),
        },
        "pollen": _pollen_choice(pollen if pollen is not None else (previous or {}).get("pollen")),
        "set_at": now,
        "set_by": by,
    }
    content.set_meta(KEY, json.dumps(value, ensure_ascii=False))
    _history_append(
        {
            "at": value["set_at"],
            "by": by,
            "note": note[:200],
            "chain": _chain_words(value["sources"]) if value["sources"] else "automatic, by region",
            "before": previous,
        }
    )
    _reload(force=True)
    _clear_forecasts()
    return value


def set_hub_listed(listed: bool, *, by: str = "admin") -> Dict[str, Any]:
    """Only the hub choice (2026-11-28, the toggle under Health): the area,
    models and venue stay as they are, set up or not."""
    previous = raw() or {}
    old = previous.get("hub") or {}
    if old and bool(old.get("listed", True)) == bool(listed):
        return previous
    value = dict(previous)
    value["hub"] = {
        "listed": bool(listed), "since": datetime.now(timezone.utc).isoformat(timespec="seconds"), "by": by,
        **{key: old[key] for key in FEEDBACK_KEYS if key in old},
    }
    content.set_meta(KEY, json.dumps(value, ensure_ascii=False))
    _reload(force=True)
    return value


def _feedback_switch(old_hub: Dict[str, Any], share: Optional[bool], by: str, now: str) -> Dict[str, Any]:
    """The feedback switch as ``hub`` keeps it: None keeps what is saved
    (off if nothing is); a change records when and by whom."""
    was = old_hub.get("share_feedback") is True
    if share is None or bool(share) == was:
        return {key: old_hub[key] for key in FEEDBACK_KEYS if key in old_hub} or {"share_feedback": False}
    return {"share_feedback": bool(share), "share_feedback_since": now, "share_feedback_by": by}


def set_share_feedback(share: bool, *, by: str = "admin") -> Dict[str, Any]:
    """Only the feedback switch (2026-12-13): the listing, area, models and
    venue stay as they are, set up or not."""
    previous = raw() or {}
    old = previous.get("hub") or {}
    if "share_feedback" in old and (old["share_feedback"] is True) == bool(share):
        return previous
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    value = dict(previous)
    value["hub"] = {**old, **_feedback_switch(old, bool(share), by, now)}
    content.set_meta(KEY, json.dumps(value, ensure_ascii=False))
    _reload(force=True)
    return value


def switch_chain(sources_raw: Dict[str, Any], *, by: str, note: str = "") -> Dict[str, Any]:
    """A furcaster's change: only the chain, only between allowed models."""
    current = raw()
    if not current or not areas_of(current):
        raise InstanceError("The admin has not set up the models yet.")
    if not current.get("furcasters_may_switch"):
        raise InstanceError("The admin has not allowed furcasters to switch models.")
    return save(
        [list(box) for box in areas_of(current)],
        current.get("allowed") or [],
        sources_raw,
        furcasters_may_switch=True,
        by=by,
        note=note,
    )


def undo(index: int, *, by: str) -> Dict[str, Any]:
    """Put back the setting a history entry replaced."""
    entries = history()
    if not 0 <= index < len(entries) or not entries[index].get("before"):
        raise InstanceError("There is no earlier setting to put back.")
    before = entries[index]["before"]
    # share_feedback is left out: whether visitors' totals leave this
    # instance is consent, changed by its own switch, never by an undo.
    return save(
        [list(box) for box in areas_of(before)],
        before.get("allowed") or [],
        before.get("sources") or {},
        furcasters_may_switch=bool(before.get("furcasters_may_switch")),
        venue=before.get("venue"),
        hub_listed=bool((before.get("hub") or {}).get("listed", True)),
        pollen=before.get("pollen") or "auto",
        by=by,
        note=f"put back the setting from {before.get('set_at', 'before')}",
    )


def _chain_words(sources_raw: Dict[str, Any]) -> str:
    def name(link: Any) -> str:
        model_id = link if isinstance(link, str) else link.get("model")
        try:
            return catalogue.get(model_id).name
        except CatalogueError:
            return str(model_id)

    lead = " then ".join(name(l) for l in sources_raw.get("forecast") or [])
    prob = ", ".join(name(l) for l in sources_raw.get("probability") or [])
    return lead + (f"; rain probability from {prob}" if prob else "")


def _clear_forecasts() -> None:
    """A new chain shows at once, not after the caches run out."""
    try:
        from app.weather import service  # noqa: PLC0415

        clear = getattr(service, "clear_cache", None)
        if clear:
            clear()
        events.clear_cache()
    except Exception as exc:  # noqa: BLE001 - a cache is not worth failing a save
        logger.warning("could not clear caches after a model change: %s", exc)


# ---------------------------------------------------------------- health


def health() -> Dict[str, Any]:
    """Per model in use: its run against its schedule, and recent failures."""
    from app.providers import openmeteo  # noqa: PLC0415

    current = raw() or {}
    in_use = list(current.get("allowed") or [])
    chain = sources()
    chain_models = chain.models() if chain else automatic_models(places_in(areas_of(current))) if automatic() else []
    for model_id in chain_models:
        if model_id not in in_use:
            in_use.append(model_id)
    rows = []
    for model_id in in_use:
        try:
            model = catalogue.get(model_id)
        except CatalogueError:
            continue
        row = openmeteo.model_health(model)
        row.update(id=model.id, name=model.name, in_chain=model_id in chain_models)
        rows.append(row)
    order = {"failing": 0, "stale": 1, "late": 2, "unknown": 3, "ok": 4, "idle": 5}
    worst = min((r["status"] for r in rows if r["in_chain"]), key=lambda s: order.get(s, 9), default="unknown")
    try:
        calls = openmeteo.usage()
    except Exception as exc:  # noqa: BLE001
        calls = {"error": str(exc)}
    return {"status": worst, "models": rows, "calls": calls}


def test_models(model_ids: Sequence[str], latitude: float, longitude: float) -> Dict[str, Any]:
    """Ask each model for a day's forecast at the point, now (2026-11-29).

    For the admin's "Test the connection": whether it answers, which run it
    serves and how long it took. One call per model unless cached already."""
    import time
    from concurrent.futures import ThreadPoolExecutor

    from app.dwd import stations
    from app.cons.places import Place
    from app.providers import health as provider_health
    from app.providers import openmeteo
    from app.providers.chain import _Fetcher
    from app.providers.sources import DEFAULT

    station, _km = stations.nearest(latitude, longitude)
    place = Place(name="Admin test", latitude=latitude, longitude=longitude, timezone="UTC",
                  station_id=station.id if station else "", station_name=station.name if station else "")

    def one(model_id: str) -> Optional[Dict[str, Any]]:
        try:
            model = catalogue.get(model_id)
        except CatalogueError:
            return None
        fetcher = _Fetcher(place, 24, DEFAULT)
        started = time.monotonic()
        result = fetcher.get(model.id)
        took_ms = round((time.monotonic() - started) * 1000)
        row = openmeteo.model_health(model)
        why = ""
        if fetcher.skipped:
            why = fetcher.skipped[0]["reason"]
        elif result is None:
            why = provider_health.seen(model.id).get("last_error") or "no answer"
        hours = len((result or {}).get("by_hour") or (result or {}).get("points") or [])
        return {
            "id": model.id, "name": model.name, "ok": result is not None, "why": why,
            "took_ms": took_ms, "hours": hours,
            "run": row.get("run"), "run_age_h": row.get("run_age_h"), "delay_h": row.get("delay_h"),
            "status": row.get("status"), "status_why": row.get("why", ""),
        }

    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = [r for r in pool.map(one, list(dict.fromkeys(model_ids))[:30]) if r]
    return {"models": rows, "all_ok": all(r["ok"] for r in rows)}
