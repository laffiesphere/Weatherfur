"""How much data a model costs an instance: an estimate, per route.

Two routes reach every model:

* **Open-Meteo** -- one small answer per model, place and run (2.7-6.6 kB
  gzipped, measured 2026-11-24 for every model in the catalogue), plus a
  metadata check every ten minutes. Counted against the free tier's 10,000
  calls a day.
* **Native** -- the producer's own files. What that costs depends on whether
  the producer can cut out an area (``crop = "server"``) or publishes whole
  fields only (``crop = "after download"``: we keep a few kB, but download the
  whole domain). Only DWD ICON has a native fetcher so far (app/worker.py);
  the others are listed so an operator can see what it would mean before
  anyone builds it.

Numbers marked ``measured`` were downloaded on this machine; the others are
worked out from file sizes the producers publish and say so.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.providers import catalogue
from app.providers.catalogue import Model

KB = 1024
MB = 1024 * 1024

#: Gzipped Open-Meteo answers, measured 2026-11-24 (Berlin, Paris, London).
#: The ensembles re-measured 2026-12-21, since their answers carry every
#: member's weather code beside its rain (the thunderstorm chance): 11 days,
#: Berlin and Paris, 2.4-3.9 KB ICON-D2-EPS, 4.9-6.9 ICON-EU-EPS, 8.0 AIFS
#: ENS, 8.7-9.4 ECMWF ENS. Rain alone was 2.6-5.9 KB.
OPENMETEO_ANSWER_KB = {"nwp": 4.5, "ensemble": 6.5}
#: The run check: /data/<meta>/static/meta.json, every 10 minutes per model.
OPENMETEO_META_KB = 1.2
OPENMETEO_META_PER_DAY = 144
OPENMETEO_FREE_CALLS_PER_DAY = 10_000

#: Variables a point forecast reads from a native route.
NATIVE_VARIABLES = 10

#: What each model's native route is. ``per_run_mb`` is for the hourly reach
#: of one run over the whole domain; ``cell_bytes``/``step_overhead`` say how a
#: server-side crop scales with the area; ``grid_deg`` is the grid spacing.
NATIVE: Dict[str, Dict[str, Any]] = {
    "mosmix": {
        "route": "DWD MOSMIX-L file, all stations",
        "crop": "after download",
        "per_run_mb": 0.225,  # 19 kB per fetch, about 0.9 MB a day
        "measured": True,
        "built": True,
    },
    "icon_d2": {"route": "opendata.dwd.de v1, icosahedral GRIB2", "crop": "after download", "per_run_mb": 350, "measured": True, "built": True},
    "icon_eu": {"route": "opendata.dwd.de v1, icosahedral GRIB2", "crop": "after download", "per_run_mb": 760, "measured": True, "built": True},
    "icon_d2_eps": {"route": "opendata.dwd.de v1, 20 members", "crop": "after download", "per_run_mb": 620, "measured": True, "built": True},
    "icon_eu_eps": {"route": "opendata.dwd.de v1, 40 members", "crop": "after download", "per_run_mb": 850, "measured": True, "built": True},
    "icon_global": {
        "route": "opendata.dwd.de v1, 2.9 million cells per field",
        "crop": "after download",
        "per_run_mb": 3000,
        "note": "worked out from the ICON-EU sizes and the cell count",
    },
    "ecmwf_ifs": {
        "route": "data.ecmwf.int open data, byte ranges per variable",
        "crop": "after download",
        "per_run_mb": 600,
        "note": "one global 0.25° field per variable and step (~0.6 MB), fetched by its index line",
    },
    "ecmwf_aifs": {"route": "data.ecmwf.int open data", "crop": "after download", "per_run_mb": 360, "note": "6-hourly global fields"},
    "ecmwf_ens": {"route": "data.ecmwf.int open data, 51 members", "crop": "after download", "per_run_mb": 2600, "note": "precipitation only, 51 global fields per step"},
    "ecmwf_aifs_ens": {"route": "data.ecmwf.int open data, 51 members", "crop": "after download", "per_run_mb": 1500, "note": "precipitation only, 6-hourly"},
    "gfs": {
        "route": "NOAA NOMADS grib filter: area and variables cut on their server",
        "crop": "server",
        "grid_deg": 0.25,
        "fields": 8,
        "cell_bytes": 2.0,
        "step_overhead": 150,
        "steps": 121 + 88,  # hourly to 120 h, 3-hourly to 384 h
        "measured": True,
        "per_request": "step",
        "note": "3.9 kB per step for 8 fields over 3°x3° (measured 2026-11-24). "
        "NOMADS blocks clients above about 120 requests a minute: one request per step.",
    },
    "gefs": {
        "route": "NOAA NOMADS grib filter, 31 members",
        "crop": "server",
        "grid_deg": 0.25,
        "fields": 31,
        "cell_bytes": 2.0,
        "step_overhead": 150,
        "steps": 81,
        "note": "one request per member and step: 2,500 a run, slow at their rate limit",
    },
    "arpege_europe": {
        "route": "Météo-France API (free account): area and variable per request",
        "crop": "server",
        "grid_deg": 0.1,
        "fields": NATIVE_VARIABLES,
        "cell_bytes": 2.0,
        "step_overhead": 300,
        "steps": 103,
        "alt": "Packages on meteo.data.gouv.fr are whole domain: several GB a run",
        "note": "about 1,000 requests a run, 10 to 20 minutes at their limit",
    },
    "arpege_world": {
        "route": "Météo-France API (free account)",
        "crop": "server",
        "grid_deg": 0.25,
        "fields": NATIVE_VARIABLES,
        "cell_bytes": 2.0,
        "step_overhead": 300,
        "steps": 103,
    },
    "arome_france": {
        "route": "Météo-France API (free account): area and variable per request",
        "crop": "server",
        "grid_deg": 0.025,
        "fields": NATIVE_VARIABLES,
        "cell_bytes": 2.0,
        "step_overhead": 300,
        "steps": 52,
        "alt": "Packages on meteo.data.gouv.fr: whole domain, 330-780 MB per 6-hour file, about 5 GB a run",
        "note": "about 500 requests a run",
    },
    "arome_france_hd": {
        "route": "Météo-France API (free account)",
        "crop": "server",
        "grid_deg": 0.01,
        "fields": 4,
        "cell_bytes": 2.0,
        "step_overhead": 300,
        "steps": 52,
        "alt": "Packages: whole domain at 1.3 km, far larger than AROME 0.025°",
    },
    "ukmo_global": {
        "route": "Met Office open data on AWS: NetCDF, one whole-globe file per variable and step",
        "crop": "after download",
        "per_run_mb": 3400,
        "note": "2,560 x 1,920 cells per field, about 3.7 MB each; 10 variables, 93 steps",
    },
    "ukmo_ukv": {
        "route": "Met Office open data on AWS: NetCDF, one whole-domain file per variable and step",
        "crop": "after download",
        "per_run_mb": 410,
        "measured": True,
        "note": "0.46-1.0 MB per field (bucket listing); runs every hour, fetch every 3 h at most",
    },
    "mogreps_g": {
        "route": "Met Office open data on AWS, 18 members, 30-day archive",
        "crop": "after download",
        "per_run_mb": 6000,
        "note": "precipitation only, but every member is a whole-globe file",
    },
    "mogreps_uk": {
        "route": "Met Office open data on AWS, 3 members per run",
        "crop": "after download",
        "per_run_mb": 250,
        "note": "a lagged ensemble: a usable probability needs the last 6 to 12 runs together",
    },
}


def boxes(area: Any) -> List[Tuple[float, float, float, float]]:
    """One box [south, west, north, east] or a list of them (2026-11-30: an
    instance may have several areas), always as a list of boxes."""
    if area and isinstance(area[0], (list, tuple)):
        return [tuple(float(v) for v in box) for box in area]  # type: ignore[misc]
    return [tuple(float(v) for v in area)]  # type: ignore[list-item]


def area_cells(area: Any, grid_deg: float) -> int:
    total = 0
    for south, west, north, east in boxes(area):
        total += int((math.floor((north - south) / grid_deg) + 1) * (math.floor((east - west) / grid_deg) + 1))
    return total


def _box_km2(box: Sequence[float]) -> float:
    south, west, north, east = box
    r = 6371.0
    return abs(math.radians(east - west) * r * r * (math.sin(math.radians(north)) - math.sin(math.radians(south))))


def area_km2(area: Any) -> float:
    """Summed over the boxes (overlaps counted twice: an estimate)."""
    return sum(_box_km2(box) for box in boxes(area))


def _runs_per_day(model: Model, every_h: Optional[int] = None) -> float:
    return 24.0 / max(model.update_h, every_h or model.update_h)


#: Low spec mode (app/switches.py) checks for a new run every 3 hours, so a
#: model is fetched at most 8 times a day per place.
LOW_SPEC_EVERY_H = 3


def openmeteo_cost(model: Model, places: int, low_spec: bool = False) -> Dict[str, Any]:
    if model.family == "dwd_mosmix":
        return {"calls_per_day": 0, "mb_per_day": 0.9, "note": "MOSMIX always comes from DWD"}
    runs = _runs_per_day(model, LOW_SPEC_EVERY_H if low_spec else None)
    calls = runs * places
    kb = calls * OPENMETEO_ANSWER_KB["ensemble" if model.kind == "ensemble" else "nwp"]
    kb += (24 / LOW_SPEC_EVERY_H if low_spec else OPENMETEO_META_PER_DAY) * OPENMETEO_META_KB
    return {"calls_per_day": int(round(calls)), "mb_per_day": round(kb / KB, 2)}


def native_cost(model: Model, area: Sequence[float], every_h: Optional[int] = None) -> Dict[str, Any]:
    spec = NATIVE.get(model.id)
    if not spec:
        return {"available": False}
    if every_h is None and model.is_native:
        # The worker's own schedule (providers.dwd_icon in config.json).
        from app.config import settings  # noqa: PLC0415

        options = settings.providers.get("dwd_icon") or {}
        every_h = (options.get("every_h_by_model") or {}).get(model.id) or options.get("every_h") or 6
    runs = _runs_per_day(model, every_h or (3 if model.update_h < 3 else None))
    out = {
        "available": True,
        "route": spec["route"],
        "crop": spec["crop"],
        "measured": bool(spec.get("measured")),
        "built": bool(spec.get("built")),
        "runs_per_day": round(runs, 1),
        "note": spec.get("note", ""),
        "alt": spec.get("alt", ""),
    }
    if spec["crop"] == "server":
        cells = area_cells(area, spec["grid_deg"])
        per_step = spec["fields"] * (spec["step_overhead"] + cells * spec["cell_bytes"])
        per_run = per_step * spec["steps"] / MB
        per_step_requests = 1 if spec.get("per_request") == "step" else spec["fields"]
        out.update(cells=cells, requests_per_run=per_step_requests * spec["steps"])
    else:
        per_run = spec["per_run_mb"]
    out["mb_per_run"] = round(per_run, 1)
    out["mb_per_day"] = round(per_run * runs, 1)
    return out


def estimate(area: Sequence[float], model_ids: Sequence[str], places: int, low_spec: bool = False) -> Dict[str, Any]:
    """Per model and in total, both routes, for ``places`` points to forecast.
    ``low_spec``: as the admin's low spec mode fetches (fewer runs a day)."""
    places = max(1, places)
    rows: List[Dict[str, Any]] = []
    om_calls = 0
    om_mb = 0.0
    native_mb = 0.0
    for model_id in model_ids:
        model = catalogue.get(model_id)
        om = openmeteo_cost(model, places, low_spec)
        nat = native_cost(model, area)
        om_calls += om["calls_per_day"]
        om_mb += om["mb_per_day"]
        if nat.get("available"):
            native_mb += nat["mb_per_day"]
        rows.append({"model": model_id, "name": model.name, "openmeteo": om, "native": nat})
    return {
        "places": places,
        "low_spec": bool(low_spec),
        "models": rows,
        "openmeteo": {
            "calls_per_day": om_calls,
            "share_of_free": round(100.0 * om_calls / OPENMETEO_FREE_CALLS_PER_DAY, 1),
            "mb_per_day": round(om_mb, 1),
            "mb_per_month": round(om_mb * 30, 0),
        },
        "native": {"mb_per_day": round(native_mb, 0), "gb_per_month": round(native_mb * 30 / 1024, 1)},
    }


def coverage(model: Model, area: Any) -> Tuple[str, str]:
    """"full", "partial" or "none": how much of the area (or of all the
    areas together, 2026-11-30) the model's domain, less its edge zone, covers."""
    parts = boxes(area)
    if len(parts) == 1:
        cover, why, _share = _box_coverage(model, parts[0])
        return cover, why
    found = [_box_coverage(model, box) for box in parts]
    if all(f[0] == "full" for f in found):
        return "full", found[0][1]
    if all(f[0] == "none" for f in found):
        return "none", f"outside the {model.name} domain"
    sizes = [_box_km2(box) for box in parts]
    share = sum(size * f[2] for size, f in zip(sizes, found)) / max(sum(sizes), 1.0)
    reached = sum(1 for f in found if f[0] != "none")
    return "partial", f"reaches {reached} of the {len(parts)} areas, about {round(share * 100)} % of them"


def _box_coverage(model: Model, area: Sequence[float]) -> Tuple[str, str, float]:
    """One box: the coverage word, why, and the share covered (0..1)."""
    if model.bbox is None:
        return ("full", "global", 1.0) if model.family != "dwd_mosmix" else ("full", "stations in Germany and around", 1.0)
    if model.laea is not None or model.lcc is not None or model.rotated is not None:
        # A projected rectangle: count a 13 x 13 sample of the area.
        a_s, a_w, a_n, a_e = area
        steps = 12
        inside = sum(
            1
            for i in range(steps + 1)
            for j in range(steps + 1)
            if model.covers(a_s + (a_n - a_s) * i / steps, a_w + (a_e - a_w) * j / steps)[0]
        )
        share = inside / (steps + 1) ** 2
        if share >= 0.999:
            return "full", "", 1.0
        if share <= 0.0:
            return "none", f"outside the {model.name} domain", 0.0
        return "partial", f"covers about {round(share * 100)} % of the area", share
    south, west, north, east = model.bbox
    m = model.edge_deg
    s, w, n, e = south + m, west + m, north - m, east - m
    a_s, a_w, a_n, a_e = area
    inter_s, inter_w, inter_n, inter_e = max(s, a_s), max(w, a_w), min(n, a_n), min(e, a_e)
    if inter_s >= inter_n or inter_w >= inter_e:
        return "none", f"outside the {model.name} domain", 0.0
    if inter_s <= a_s and inter_w <= a_w and inter_n >= a_n and inter_e >= a_e:
        return "full", "", 1.0
    share = _box_km2((inter_s, inter_w, inter_n, inter_e)) / max(_box_km2(area), 1.0)
    return "partial", f"covers about {round(share * 100)} % of the area", share


def domain_share(model: Model, area: Any) -> Optional[float]:
    """The area (all areas together) as a share of the model's whole domain
    (None: global)."""
    if model.bbox is None:
        return None
    if model.laea is not None:  # equal-area: the rectangle's own size
        _lat0, _lon0, x0, x1, y0, y1 = model.laea
        return area_km2(area) / ((x1 - x0) * (y1 - y0))
    return area_km2(area) / max(area_km2(model.bbox), 1.0)
