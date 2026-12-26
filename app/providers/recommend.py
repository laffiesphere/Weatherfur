"""The best chain for a place, by region (2026-12-26).

What every event shows unless the admin chose models by hand. The regions and
their models are a table, app/providers/regions.toml, which also says why.
This module finds a place's region, leaves out what does not reach the place,
and adds:

* **a backup that gets no hour while the others answer**: MOSMIX where a
  station is near, because it comes from DWD itself and so stands in even when
  Open-Meteo, the way to every other model, does not answer. Else GFS;
* **ECMWF IFS to fill in** what a finer model lacks.
"""

from __future__ import annotations

import logging
import threading
import time
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Tuple

from app.dwd import stations
from app.providers import catalogue
from app.providers.sources import DEFAULT, Link, Sources, parse

logger = logging.getLogger(__name__)

TABLE = Path(__file__).with_name("regions.toml")
#: Worldwide and the longest: fills gaps, and leads where nothing finer does.
LONG = "ecmwf_ifs"


@dataclass(frozen=True)
class Region:
    id: str
    name: str
    countries: Tuple[str, ...]
    reach: Tuple[str, ...]
    chain: Sources


@lru_cache(maxsize=1)
def regions() -> Tuple[Region, ...]:
    """The table, checked against the catalogue: an unknown model raises."""
    out = []
    for region_id, raw in tomllib.loads(TABLE.read_text(encoding="utf-8")).items():
        for model_id in raw.get("reach", ()):
            catalogue.get(model_id)
        out.append(Region(
            id=region_id,
            name=raw["name"],
            countries=tuple(raw.get("countries", ())),
            reach=tuple(raw.get("reach", ())),
            chain=parse({"forecast": raw["forecast"], "probability": raw["probability"]}, f"regions.toml [{region_id}]"),
        ))
    return tuple(out)


def _reaches(model_id: str, latitude: float, longitude: float) -> bool:
    model = catalogue.models().get(model_id)
    if model is None or model.is_retired():
        return False
    if model.family == "dwd_mosmix":
        return stations.nearest(latitude, longitude)[0] is not None
    return model.covers(latitude, longitude)[0]


def _country_at(latitude: float, longitude: float) -> str:
    """For an event that names no country."""
    from app import geo  # noqa: PLC0415 - the borders are read only when needed

    try:
        return geo.country_at(latitude, longitude) or ""
    except Exception:  # noqa: BLE001 - then only regions for every country fit
        return ""


def region_of(latitude: float, longitude: float, country: str = "") -> Region:
    country = (country or _country_at(latitude, longitude)).upper()
    for region in regions():
        if region.countries and country not in region.countries:
            continue
        if region.reach and not any(_reaches(m, latitude, longitude) for m in region.reach):
            continue
        return region
    raise LookupError("regions.toml has no region for the whole world")


def chain_for(latitude: float, longitude: float, country: str = "") -> Sources:
    """The chain for a place, as far as its models reach it."""
    from app.worldwarn import policy  # noqa: PLC0415 - policy reads the site's settings

    country = country or _country_at(latitude, longitude)
    table = region_of(latitude, longitude, country).chain
    if not policy.allows(country, "stitch"):
        return table  # one model, unchanged: no backup, no fill
    forecast = [link for link in table.forecast if _reaches(link.model, latitude, longitude)]
    forecast.append(Link("mosmix" if _reaches("mosmix", latitude, longitude) else "gfs"))
    return Sources(
        forecast=tuple(forecast),
        # Only where a finer model leads: ECMWF does not fill in its own gaps.
        fill=(LONG,) if forecast[0].model != LONG else (),
        probability=tuple(link for link in table.probability if _reaches(link.model, latitude, longitude)),
    )


#: place -> (when, its chain): asked for every page, changed by a new station
#: list or a retired model at most.
_known: Dict[Tuple[float, float, str], Tuple[float, Sources]] = {}
_lock = threading.Lock()
KEEP_S = 600.0


def automatic(latitude: float, longitude: float, country: str = "") -> Sources:
    """``chain_for``, remembered for ten minutes. Never raises: a broken table
    must not take the forecast down."""
    key = (round(latitude, 3), round(longitude, 3), (country or "").upper())
    now = time.monotonic()
    with _lock:
        hit = _known.get(key)
    if hit and now - hit[0] < KEEP_S:
        return hit[1]
    try:
        chain = chain_for(latitude, longitude, country)
    except Exception as exc:  # noqa: BLE001
        logger.error("no automatic chain for %s: %s -- using MOSMIX alone", key, exc)
        return DEFAULT
    with _lock:
        if len(_known) > 2048:
            _known.clear()
        _known[key] = (now, chain)
    return chain


def clear_cache() -> None:
    with _lock:
        _known.clear()


def for_place(latitude: float, longitude: float, country: str = "") -> Dict[str, Any]:
    """The chain as a ``sources`` block."""
    return chain_for(latitude, longitude, country).to_dict()


def reaching(latitude: float, longitude: float) -> List[str]:
    """Every model that reaches a place: the admin's bars leave the others
    out, as the forecast does."""
    return [model_id for model_id in catalogue.models() if _reaches(model_id, latitude, longitude)]


def table() -> List[Dict[str, Any]]:
    """The regions for the admin page."""
    return [{"id": r.id, "name": r.name, "forecast": [link.to_dict() for link in r.chain.forecast]} for r in regions()]
