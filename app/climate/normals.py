"""Monthly normals of a con's place, for the climate diagram on /climate.

The owner (clean round, 2026-12-13): "show a climate diagram", the
Walter-Lieth picture taught in German schools: twelve months, the mean
temperature as a red line, the rain as blue bars, 10 degrees on the same
height as 20 mm. Everything else in this package covers only the con's own
weeks; this needs the whole year, so it has its own small store.

* **What**: ERA5 through Open-Meteo's archive, daily mean temperature and
  rain, 1991-2020 (the WMO's current standard normal period). Per month the
  mean temperature and the mean monthly total of rain; the year's mean and
  total beside them; the height Open-Meteo gives for the point.
* **2050**: optional and cheap. The country's monthly warming for 2040-2059
  on the middle road (SSP2-4.5, CMIP6 ensemble median, from the CCKP store
  the scenarios already use) added to each month. CCKP's reference is
  1995-2014, close enough to the middle of 1991-2020 for a faint line; the
  page says it is approximate.
* **When fetched**: on the first ask for a place, in a background thread,
  three calls of ten years each, kept for good in
  ``<data>/climate/normals/``. The page gets ``preparing`` until then and
  asks again. Unlike the rest of the package this is not done by the
  Refresher: it is one-off per place and kept self-contained so it could be
  added without touching the refresher; moving ``ensure`` into
  ``data.cycle`` would be the tidy next step.
"""

from __future__ import annotations

import gzip
import json
import logging
import threading
import time as clock
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.climate import data
from app.longrange import sources

logger = logging.getLogger(__name__)

#: The WMO standard normal period.
NORMAL_YEARS = (1991, 2020)
#: The faint line: when and on which road.
FUTURE = {"scenario": "ssp245", "period": "2040-2059", "percentile": "median"}

_busy: set = set()
_lock = threading.Lock()


def _key(latitude: float, longitude: float) -> str:
    return f"{latitude:.2f}_{longitude:.2f}"


def path(latitude: float, longitude: float) -> Path:
    return data.directory() / "normals" / f"{_key(latitude, longitude)}.json.gz"


def _read(file: Path) -> Optional[Dict[str, Any]]:
    try:
        with gzip.open(file, "rt", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        logger.warning("Normals file %s unreadable: %s", file, exc)
        return None


def _write(file: Path, body: Dict[str, Any]) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    tmp = file.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as handle:
        json.dump(body, handle, separators=(",", ":"))
    tmp.replace(file)


def _daily(latitude: float, longitude: float, start: date, end: date, tz: str) -> Dict[str, Any]:
    """One archive call: ERA5's daily mean temperature and rain."""
    return sources._get(  # noqa: SLF001 - the package's one way to Open-Meteo
        sources._url("archive_url", sources.ARCHIVE_URL),  # noqa: SLF001
        {
            "latitude": latitude,
            "longitude": longitude,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "daily": "temperature_2m_mean,precipitation_sum",
            "models": "era5",
            "timezone": tz,
        },
    )


def _months(days: List[str], temps: List[Any], rains: List[Any]) -> List[Dict[str, Any]]:
    """Twelve months: the mean of every day's mean temperature, and the
    mean over the years of each month's rain total."""
    t_sum = [0.0] * 12
    t_n = [0] * 12
    rain_by_year: Dict[tuple, float] = {}
    for day, t, rain in zip(days, temps, rains):
        month = int(day[5:7]) - 1
        if t is not None:
            t_sum[month] += t
            t_n[month] += 1
        if rain is not None:
            key = (day[:4], month)
            rain_by_year[key] = rain_by_year.get(key, 0.0) + rain
    out = []
    for month in range(12):
        totals = [v for (_, m), v in rain_by_year.items() if m == month]
        out.append({
            "t": round(t_sum[month] / t_n[month], 1) if t_n[month] else None,
            "p": round(sum(totals) / len(totals), 1) if totals else None,
        })
    return out


def _fetch(latitude: float, longitude: float, tz: str) -> None:
    file = path(latitude, longitude)
    days: List[str] = []
    temps: List[Any] = []
    rains: List[Any] = []
    elevation = None
    try:
        # Ten years per call: each answer stays small, a failure costs little.
        for first in range(NORMAL_YEARS[0], NORMAL_YEARS[1] + 1, 10):
            last = min(first + 9, NORMAL_YEARS[1])
            payload = _daily(latitude, longitude, date(first, 1, 1), date(last, 12, 31), tz)
            daily = payload.get("daily") or {}
            days += daily.get("time") or []
            temps += daily.get("temperature_2m_mean") or []
            rains += daily.get("precipitation_sum") or []
            if elevation is None:
                elevation = payload.get("elevation")
            clock.sleep(0.6)
        if not days:
            raise sources.SourceError("ERA5: no days in the answer")
        _write(file, {
            "latitude": latitude,
            "longitude": longitude,
            "elevation": elevation,
            "years": list(NORMAL_YEARS),
            "months": _months(days, temps, rains),
            "source": "ERA5 (Copernicus Climate Change Service) via Open-Meteo",
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        })
        logger.info("climate normals %s: %d days", _key(latitude, longitude), len(days))
    except Exception:  # noqa: BLE001 - an extra; the page says it could not
        logger.exception("Climate normals for %s failed", _key(latitude, longitude))
    finally:
        with _lock:
            _busy.discard(file)


def ensure(event: Any) -> bool:
    """Start fetching the place's normals if they are not stored yet.
    True while a fetch is running (or was just started)."""
    file = path(event.latitude, event.longitude)
    if file.exists():
        return False
    from app.longrange import state  # noqa: PLC0415

    if state._low_spec():
        return False  # the admin's low spec mode (app/switches.py): nothing new
    with _lock:
        if file in _busy:
            return True
        _busy.add(file)
    threading.Thread(target=_fetch, args=(event.latitude, event.longitude, event.timezone), name="climate-normals", daemon=True).start()
    return True


def _future(country_iso: Optional[str]) -> Optional[Dict[str, Any]]:
    """The country's monthly warming by FUTURE, or None without CCKP data."""
    from app.climate import cckp  # noqa: PLC0415

    body = cckp.load()
    if body is None or not country_iso:
        return None
    key = f"tas/{FUTURE['scenario']}/{FUTURE['period']}/{FUTURE['percentile']}"
    series = body["products"].get(key, {}).get(country_iso)
    if not series or len(series) < 12:
        return None
    return {**FUTURE, "reference": "1995-2014", "warming": [round(v, 2) for v in series[:12]]}


def for_event(event: Any) -> Dict[str, Any]:
    """The diagram's numbers for an event's place, or ``preparing``."""
    from app.climate import projection  # noqa: PLC0415 - for the country code

    body = _read(path(event.latitude, event.longitude))
    if body is None:
        preparing = ensure(event)
        from app.longrange import state  # noqa: PLC0415

        if not preparing and state._low_spec():
            return {"available": False, "preparing": False, "low_spec": True}
        return {"available": False, "preparing": preparing}
    months = body["months"]
    temps = [m["t"] for m in months if m["t"] is not None]
    rains = [m["p"] for m in months if m["p"] is not None]
    out = {
        "available": True,
        "slug": event.slug,
        "name": event.name,
        "place": event.city or event.location_name,
        "country": event.country,
        "elevation": body.get("elevation"),
        "years": body["years"],
        "months": months,
        "t_year": round(sum(temps) / len(temps), 1) if len(temps) == 12 else None,
        "p_year": round(sum(rains)) if len(rains) == 12 else None,
        "event_months": sorted({d["date"].month for d in event.days() if d["role"] == "day"}),
        "source": body.get("source"),
    }
    try:
        out["future"] = _future(projection.iso3(event.country))
    except Exception:  # noqa: BLE001 - the faint line is optional
        out["future"] = None
    return out
