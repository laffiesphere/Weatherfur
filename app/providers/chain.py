"""One forecast for a place out of several models: the chain.

``forecast(place, hours)`` answers in the shape the site has always used for
MOSMIX (``points``, ``issued``, ``station_name``, ``coordinates``,
``extremes``) plus ``sources``: which model each stretch of hours came from,
which run, what was filled in from where, what was skipped and why. The page
shows it and the API passes it on, so a stitched forecast never pretends to be
one model.

The rules, in order, for every hour from local midnight to the horizon:

1. **Choose.** The first model in ``forecast`` that covers the place, has the
   hour, and whose ``until_h`` has not run out. The order is the admin's word:
   a later model never takes an hour an earlier one has. Hours a model has
   only because Open-Meteo interpolated between its 3- or 6-hourly steps
   (``interpolated``, from the catalogue's ``steps``) are marked as such.
   (Until 2026-12-26 a later model with a real hour there went first, so a
   chain jumped ICON-EU, ECMWF, GFS and back to ECMWF within days 4 to 6.)
2. **Fill.** Variables the chosen model lacks come from the ``fill`` models,
   in order. A fill never replaces a value.
3. **Probability.** If the hour has no rain probability of its own (or
   ``replace_own_probability``), the first ``probability`` ensemble that covers
   it supplies the share of members with at least ``rain_threshold_mm``.

Models are fetched lazily: a later model in the chain costs nothing as long as
an earlier one answers every hour.
"""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.weather import outages
from app.config import settings
from app.dwd import mosmix
from app.providers import catalogue, dwd_icon, dwd_mosmix, health, openmeteo, recommend
from app.providers.catalogue import VARIABLES, CatalogueError, Model
from app.providers.sources import DEFAULT, Link, Sources, parse

logger = logging.getLogger(__name__)

HOUR = timedelta(hours=1)

#: Variables a fill may supply. The probability has its own rule (3.), and the
#: humidity follows from temperature and dew point.
FILLABLE = tuple(v for v in VARIABLES if v not in ("precipitation_prob", "humidity"))

_default: Dict[str, Any] = {"raw": object(), "sources": DEFAULT}

#: What a MOSMIX station may leave blank, and who stands in for it when no
#: fill or probability is set (2026-11-29). DWD's stations outside Europe --
#: Chicago 72530 for MFF -- publish only the core elements: every hour has "-"
#: for gusts, rain, its probability and sunshine. Read as zero, MFF's days
#: had "11-0 km/h" wind and a dry, perfect rain score whatever was coming.
#: ECMWF IFS is global and one small point request; its ensemble gives the
#: probability. A fill never replaces a value MOSMIX does have.
STATION_GAPS = ("wind_gust", "precipitation", "precipitation_prob")
GAP_FILL: Tuple[str, ...] = ("ecmwf_ifs",)
GAP_PROBABILITY: Tuple[Link, ...] = (Link("ecmwf_ens"),)


def station_gaps(points: List[Any]) -> List[str]:
    """The STATION_GAPS variables blank in every one of ``points``."""
    if not points:
        return []
    return [v for v in STATION_GAPS if all(getattr(p, v, None) is None for p in points)]


def default_sources(latitude: Optional[float] = None, longitude: Optional[float] = None, country: str = "") -> Sources:
    """The chain of a place without one of its own: what the admin set by hand
    (app/cons/instance.py), else config.json's ``sources``, else the best one for
    its region (app/providers/recommend.py, since 2026-12-26; MOSMIX alone
    before). "Automatic", chosen in the admin, beats config.json. Without a
    place, the site's own. A broken block is logged and ignored: a typo in the
    chain must not take the forecast down."""
    chosen, automatic = None, False
    try:
        from app.cons import instance  # noqa: PLC0415 - instance imports the catalogue

        chosen, automatic = instance.sources(), instance.automatic()
    except Exception as exc:  # noqa: BLE001
        logger.warning("instance chain unreadable: %s", exc)
    if chosen is not None:
        return chosen
    raw = settings.sources or None
    if automatic or raw is None:
        if latitude is None or longitude is None:
            latitude, longitude = settings.location.latitude, settings.location.longitude
        return recommend.automatic(latitude, longitude, country)
    if _default["raw"] is not raw:
        try:
            _default["sources"] = parse(raw, "config.json sources")
        except CatalogueError as exc:
            logger.error("%s -- using MOSMIX alone", exc)
            _default["sources"] = DEFAULT
        _default["raw"] = raw
    return _default["sources"]


def _hour_now() -> datetime:
    return datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)


def _local(moment: Optional[datetime], tz) -> Optional[str]:
    return moment.astimezone(tz).isoformat() if moment else None


class _Fetcher:
    """Fetches each model at most once per forecast, and remembers why not."""

    def __init__(self, place: Any, hours: int, sources: Sources) -> None:
        self.place = place
        self.hours = hours
        self.sources = sources
        self.results: Dict[str, Optional[Dict[str, Any]]] = {}
        self.skipped: List[Dict[str, str]] = []
        self.problems: List[str] = []
        #: Whether every failure so far is a short one (app/weather/outages.py).
        self.hiccups = True

    def _covers(self, model: Model) -> Tuple[bool, str]:
        if model.is_retired():
            successor = f"; use {model.successor} instead" if model.successor else ""
            return False, f"retired since {model.retired.isoformat()}{successor}"
        if model.family == "dwd_mosmix":
            return dwd_mosmix.covers(self.place)
        return model.covers(self.place.latitude, self.place.longitude)

    def get(self, model_id: str) -> Optional[Dict[str, Any]]:
        if model_id in self.results:
            return self.results[model_id]
        model = catalogue.get(model_id)
        result: Optional[Dict[str, Any]] = None
        ok, reason = self._covers(model)
        if not ok:
            self.skipped.append({"model": model.id, "name": model.name, "reason": reason})
        else:
            try:
                result = self._fetch(model)
                health.record(model.id, True)
            except Exception as exc:  # noqa: BLE001 - the next model takes over
                logger.log(outages.level(exc), "%s for %s unavailable: %s", model.name, self.place.name, exc)
                self.hiccups = self.hiccups and outages.hiccup(exc)
                self.problems.append(f"{model.name} unavailable")
                health.record(model.id, False, str(exc), getattr(self.place, "name", ""))
        self.results[model_id] = result
        return result

    def _fetch(self, model: Model) -> Dict[str, Any]:
        place, hours = self.place, self.hours
        threshold = self.sources.rain_threshold_mm
        if model.family == "dwd_mosmix":
            raw = dwd_mosmix.fetch(place, hours)
            return {
                **raw,
                "run_confirmed": raw.get("issued") is not None,
                "via": "dwd",
                "by_hour": {p.time: p for p in raw["points"]},
            }
        if model.family == "dwd_icon":
            raw = dwd_icon.fetch(model, place, hours)
            return {**raw, "by_hour": {p.time: p for p in raw["points"]}}
        if model.family == "dwd_icon_ensemble":
            return dwd_icon.fetch_probability(model, place, hours, threshold)
        if model.family == "openmeteo":
            raw = openmeteo.fetch(model, place.latitude, place.longitude, hours)
            return {**raw, "via": "openmeteo", "by_hour": {p.time: p for p in raw["points"]}}
        if model.family == "openmeteo_ensemble":
            raw = openmeteo.fetch_probability(model, place.latitude, place.longitude, hours, threshold)
            return {**raw, "via": "openmeteo"}
        raise CatalogueError(f"no adapter for family {model.family}")


def _real(result: Optional[Dict[str, Any]], at: datetime) -> bool:
    """Whether ``at`` is the model's own output, not an interpolated hour."""
    return at not in ((result or {}).get("interpolated") or ())


def _segments(chosen: List[Tuple[datetime, str, bool]], fetcher: _Fetcher, tz, extra=None) -> List[Dict[str, Any]]:
    """Contiguous stretches of hours that came from the same model, and are
    either all its own output or all interpolated."""
    out: List[Dict[str, Any]] = []
    for at, model_id, interpolated in chosen:
        if (
            out
            and out[-1]["model"] == model_id
            and out[-1]["interpolated"] == interpolated
            and out[-1]["_last"] + HOUR == at
        ):
            out[-1]["_last"] = at
            out[-1]["hours"] += 1
            continue
        model = catalogue.get(model_id)
        result = fetcher.results.get(model_id) or {}
        out.append(
            {
                "model": model_id,
                "name": model.name,
                "kind": model.kind,
                "_first": at,
                "_last": at,
                "hours": 1,
                "run": result.get("issued").isoformat() if result.get("issued") else None,
                "run_confirmed": bool(result.get("run_confirmed")),
                # dwd: DWD's own data (MOSMIX, native ICON); openmeteo: through
                # Open-Meteo, with the reason when it stands in for native data.
                "via": result.get("via"),
                "fallback_reason": result.get("fallback_reason"),
                # Hours between the model's 3- or 6-hourly steps, filled in by
                # Open-Meteo: used only where nothing in the chain has better.
                "interpolated": interpolated,
                # Whom to credit for this stretch: the info kiosk lists only
                # the models behind the hours it shows.
                "credit": _credits([model_id], fetcher)[0],
                **(extra(model) if extra else {}),
            }
        )
    for segment in out:
        segment["from"] = _local(segment.pop("_first"), tz)
        segment["to"] = _local(segment.pop("_last") + HOUR, tz)
    return out


def _credits(model_ids: List[str], fetcher: Optional["_Fetcher"] = None) -> List[Dict[str, str]]:
    """Whom to credit, as each model was actually fetched: a native ICON model
    answered through its Open-Meteo fallback is credited as such."""
    out, seen = [], set()
    for model_id in model_ids:
        model = catalogue.get(model_id)
        result = (fetcher.results.get(model_id) if fetcher else None) or {}
        text = result.get("attribution") or model.attribution
        if text in seen:
            continue
        seen.add(text)
        via_openmeteo = result.get("via") == "openmeteo" and model.fallback
        out.append({
            "text": text,
            "url": "https://open-meteo.com" if via_openmeteo else model.url,
            "licence": "CC BY 4.0" if via_openmeteo else model.licence,
        })
    return out


def _relay(place: Any, hours: int, sources: Sources) -> Dict[str, Any]:
    """One model's forecast passed on unchanged: the first in the chain that
    answers, all its hours as it gave them, nothing filled in from another
    and no other model's rain chance (Japan: relaying a provider's forecast
    needs no licence, stitching one of our own would)."""
    tz = place.tz
    now = _hour_now()
    floor = mosmix.day_floor(now, place.timezone).astimezone(timezone.utc)
    end = now + timedelta(hours=hours)
    fetcher = _Fetcher(place, hours, sources)
    for link in sources.forecast:
        result = fetcher.get(link.model)
        if not result:
            continue
        hours_given = sorted(
            (at, p) for at, p in result["by_hour"].items() if floor <= at <= end and p.temperature is not None
        )
        if not hours_given:
            continue
        chosen = [(at, link.model, not _real(result, at)) for at, _ in hours_given]
        return {
            "points": [p for _, p in hours_given],
            "issued": result.get("issued"),
            "station_name": result.get("station_name"),
            "coordinates": result.get("coordinates"),
            "extremes": result.get("extremes") or {} if link.model == "mosmix" else {},
            "sources": {
                "chain": sources.to_dict(),
                "mosmix_only": False,
                "relay": True,
                "segments": _segments(chosen, fetcher, tz),
                "probability": [],
                "own_probability": [link.model],
                "fills": [],
                "skipped": fetcher.skipped,
                "problems": fetcher.problems,
                "warnings": sources.warnings(),
                "credits": _credits([link.model], fetcher),
            },
        }
    reasons = fetcher.problems + [f"{s['name']}: {s['reason']}" for s in fetcher.skipped]
    raise RuntimeError("no model in the chain covers this place: " + "; ".join(reasons))


def _mosmix_only(place: Any, hours: int, sources: Sources) -> Dict[str, Any]:
    """The forecast exactly as it was before chains: the MOSMIX answer itself,
    plus a record that says so."""
    raw = dwd_mosmix.fetch(place, hours)
    tz = place.tz
    points = raw.get("points") or []
    segment = []
    if points:
        segment = [
            {
                "model": "mosmix",
                "name": catalogue.get("mosmix").name,
                "kind": "mos",
                "from": _local(points[0].time, tz),
                "to": _local(points[-1].time + HOUR, tz),
                "hours": len(points),
                "run": raw["issued"].isoformat() if raw.get("issued") else None,
                "run_confirmed": raw.get("issued") is not None,
                "via": "dwd",
                "fallback_reason": None,
                "interpolated": False,
                "credit": _credits(["mosmix"])[0],
            }
        ]
    return {
        **raw,
        "sources": {
            "chain": sources.to_dict(),
            "mosmix_only": True,
            "segments": segment,
            "probability": [],
            "own_probability": ["mosmix"],
            "fills": [],
            "skipped": [],
            "problems": [],
            "warnings": [],
            "credits": _credits(["mosmix"]),
        },
    }


def restricted(place: Any) -> Dict[str, Any]:
    """The answer for a place whose country lets no one but its own service
    forecast (app/worldwarn/policy.py): no hours at all, and why."""
    from app.worldwarn import policy  # noqa: PLC0415

    return {"points": [], "issued": None, "station_name": None, "coordinates": None, "extremes": {},
            "sources": None, "restricted": policy.mode_of(getattr(place, "country", ""))}


def forecast(place: Any, hours: int, sources: Optional[Sources] = None) -> Dict[str, Any]:
    """The stitched forecast for ``place`` out to ``hours`` from now.

    The place's country has the last word (app/worldwarn/policy.py, the
    owner's rule of 2026-12-22): where only the national service may
    forecast, nothing; where one provider may be passed on unchanged, one
    model alone, never stitched or filled (``_relay``)."""
    from app.worldwarn import policy  # noqa: PLC0415

    country = getattr(place, "country", "") or ""
    if not policy.allows(country, "forecast"):
        return restricted(place)
    sources = sources or getattr(place, "sources", None) or default_sources(place.latitude, place.longitude, country)
    if not policy.allows(country, "stitch"):
        return _relay(place, hours, sources)
    if sources.mosmix_only:
        answer = _mosmix_only(place, hours, sources)
        if not station_gaps(answer.get("points") or []):
            return answer
        # A station with blanks goes through the chain, where they are filled.

    tz = place.tz
    now = _hour_now()
    floor = mosmix.day_floor(now, place.timezone).astimezone(timezone.utc)
    end = now + timedelta(hours=hours)
    fetcher = _Fetcher(place, hours, sources)

    # 1. choose
    chosen: List[Tuple[datetime, str, Any]] = []
    interpolated_hours = set()
    at = floor
    while at <= end:
        for link in sources.forecast:
            if link.until_h is not None and at > now + timedelta(hours=link.until_h):
                continue
            result = fetcher.get(link.model)
            point = result["by_hour"].get(at) if result else None
            if point is None or point.temperature is None:
                continue
            chosen.append((at, link.model, point))
            if not _real(result, at):
                interpolated_hours.add(at)
            break
        at += HOUR

    if not chosen:
        reasons = fetcher.problems + [f"{s['name']}: {s['reason']}" for s in fetcher.skipped]
        nothing = RuntimeError("no model in the chain covers this place: " + "; ".join(reasons))
        nothing.hiccup = bool(fetcher.problems) and fetcher.hiccups  # type: ignore[attr-defined]
        raise nothing

    # 2. fill, 3. probability. A MOSMIX station with blanks and nothing set
    # to fill them gets the stand-ins (STATION_GAPS).
    mosmix_points = [p for _, m, p in chosen if m == "mosmix"]
    gaps = station_gaps(mosmix_points)
    fill_ids = sources.fill or (GAP_FILL if gaps else ())
    probability_links = sources.probability or (
        GAP_PROBABILITY if "precipitation_prob" in gaps else ()
    )
    fills: Counter = Counter()
    probability_from: List[Tuple[datetime, str, bool]] = []
    own_probability = set()
    points = []
    for at, model_id, point in chosen:
        updates: Dict[str, Any] = {}
        missing = [v for v in FILLABLE if getattr(point, v) is None]
        for fill_id in fill_ids if missing else ():
            if fill_id == model_id:
                continue
            result = fetcher.get(fill_id)
            donor = result["by_hour"].get(at) if result else None
            if donor is None:
                continue
            for variable in missing:
                if variable not in updates and getattr(donor, variable) is not None:
                    updates[variable] = getattr(donor, variable)
                    fills[(variable, fill_id)] += 1

        if point.precipitation_prob is not None and not sources.replace_own_probability:
            own_probability.add(model_id)
        else:
            for link in probability_links:
                if link.until_h is not None and at > now + timedelta(hours=link.until_h):
                    continue
                result = fetcher.get(link.model)
                value = result["probability"].get(at) if result else None
                if value is None:
                    continue
                updates["precipitation_prob"] = value
                # The chance of a thunderstorm comes with the rain, from the
                # same members (openmeteo.parse_thunder).
                thunder = (result.get("thunder") or {}).get(at)
                if thunder is not None:
                    updates["thunder_prob"] = thunder
                probability_from.append((at, link.model, not _real(result, at)))
                break

        # Cached points are shared between requests: never change them in place.
        points.append(replace(point, **updates) if updates else point)

    stand_ins = [m for m in list(fill_ids) + [l.model for l in probability_links] if m not in sources.models()]
    used = [m for m in sources.models() + stand_ins if fetcher.results.get(m)]
    mosmix_result = fetcher.results.get("mosmix")
    mosmix_days = {at.date().isoformat() for at, m, _ in chosen if m == "mosmix"}
    other_days = {at.date().isoformat() for at, m, _ in chosen if m != "mosmix"}
    # MOSMIX's TX/TN are the station's; they describe a day only if the day is
    # MOSMIX's throughout.
    extremes = {
        day: values
        for day, values in ((mosmix_result or {}).get("extremes") or {}).items()
        if day in mosmix_days and day not in other_days
    }

    segments = _segments([(at, m, at in interpolated_hours) for at, m, _ in chosen], fetcher, tz)
    # "The run" of a stitched forecast is the run of the model the hour we are
    # in comes from -- what the page's "now" is read off.
    current = next((m for at, m, _ in chosen if at == now), chosen[0][1])
    issued = (fetcher.results.get(current) or {}).get("issued")

    return {
        "points": points,
        "issued": issued,
        "station_name": (mosmix_result or {}).get("station_name"),
        "coordinates": (mosmix_result or {}).get("coordinates"),
        "extremes": extremes,
        "sources": {
            "chain": sources.to_dict(),
            "mosmix_only": False,
            "segments": segments,
            "probability": _segments(
                probability_from, fetcher, tz, extra=lambda m: {"members": m.members}
            ),
            "own_probability": sorted(own_probability),
            "fills": [
                {"variable": variable, "model": model_id, "name": catalogue.get(model_id).name, "hours": count,
                 "credit": _credits([model_id], fetcher)[0]}
                for (variable, model_id), count in sorted(fills.items())
            ],
            "skipped": fetcher.skipped,
            "problems": fetcher.problems,
            "warnings": sources.warnings(),
            "credits": _credits(used, fetcher),
        },
    }
