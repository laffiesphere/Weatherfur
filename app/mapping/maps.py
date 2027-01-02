"""Model maps for every model the instance allows (2026-11-25).

Until now the maps were ICON-D2 only, from DWD's whole-domain GRIB files
(app/dwd/icon.py). Here any deterministic model in the catalogue that
Open-Meteo also publishes as spatial open data can be drawn, cut to the box
around the event (app/providers/spatial.py): GFS, ARPEGE, AROME, UKMO, ECMWF,
ICON. Ensembles and MOSMIX have no maps.

**Kinds.** A kind is what a map shows: clouds with the rain on them, rain,
temperature, wind with arrows, gusts, pressure with isobars, humidity,
thunderstorm energy (CAPE), snowfall. Each names the fields it needs, with
alternatives (wind is u and v, or speed and direction). A model offers the
kinds whose fields it has; the admin page shows which.

**Contours.** The colour maps carry lines at their own steps, labelled every
few (temperature every 4 °C, pressure every 4 hPa), anti-aliased from the
smooth field rather than traced as polygons: for each pixel the distance to
the nearest level is the field's distance in "levels" over its gradient.

**Who sees what.** The admin chooses which models have maps and, per kind,
whether it is off, for the furcasters' desk only, or public. Radar and pollen
(DWD, Germany) have a public switch of their own. Unset, the instance shows
what it always did: ICON-D2 clouds, temperature and wind, radar, pollen.
Kept in the admin database's ``meta`` table as JSON (``KEY``).
"""

from __future__ import annotations

import io
import json
import logging
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app import content
from app.config import settings
from app.dwd import icon
from app.dwd.client import TTLCache
from app.dwd import pollen as dwd_pollen
from app.providers import cams, catalogue, recommend, spatial
from app.providers.catalogue import CatalogueError, Model

logger = logging.getLogger(__name__)

KEY = "instance.maps"
#: How far ahead the maps go, in hours from now.
HOURS_AHEAD = 48
STATES = ("off", "desk", "public")

# ---------------------------------------------------------------- kinds

Stops = Sequence[Tuple[float, int, int, int]]

RAMPS: Dict[str, Stops] = {
    **icon.RAMPS,
    "gusts": (
        (0.00, 52, 96, 128),
        (0.30, 90, 190, 190),
        (0.55, 255, 214, 51),
        (0.80, 241, 90, 60),
        (1.00, 190, 40, 160),
    ),
    # Low pressure blue, normal pale, high warm: muted, the isobars carry it.
    "pressure": (
        (0.00, 70, 90, 170),
        (0.40, 150, 180, 220),
        (0.55, 236, 236, 236),
        (0.75, 240, 200, 140),
        (1.00, 210, 120, 80),
    ),
    "humidity": (
        (0.00, 170, 120, 70),
        (0.40, 225, 205, 140),
        (0.65, 120, 190, 150),
        (1.00, 40, 100, 190),
    ),
    "cape": (
        (0.00, 120, 200, 120),
        (0.35, 255, 214, 51),
        (0.65, 240, 110, 40),
        (1.00, 200, 30, 120),
    ),
    "snow": (
        (0.00, 200, 230, 255),
        (0.50, 120, 150, 240),
        (1.00, 150, 60, 200),
    ),
    # Dry air brown, comfortable green, muggy teal to violet (2026-11-28).
    "dewpoint": (
        (0.00, 150, 110, 70),
        (0.40, 205, 195, 140),
        (0.60, 100, 185, 120),
        (0.78, 40, 150, 170),
        (1.00, 140, 60, 180),
    ),
    "sun": (
        (0.00, 120, 110, 60),
        (0.40, 230, 200, 70),
        (0.75, 255, 160, 40),
        (1.00, 255, 245, 200),
    ),
    # Dense fog near white, thin haze grey-blue.
    "fog": (
        (0.00, 245, 245, 250),
        (0.50, 200, 205, 220),
        (1.00, 140, 150, 175),
    ),
    "freezing": (
        (0.00, 130, 80, 200),
        (0.40, 80, 150, 220),
        (0.70, 120, 200, 170),
        (1.00, 235, 190, 110),
    ),
    "jet": (
        (0.00, 110, 160, 230),
        (0.35, 80, 200, 170),
        (0.70, 250, 210, 60),
        (1.00, 230, 60, 110),
    ),
    # 500 hPa height: the familiar rainbow, troughs violet, ridges red.
    "height": (
        (0.00, 120, 60, 170),
        (0.25, 60, 110, 220),
        (0.50, 70, 180, 140),
        (0.70, 240, 210, 70),
        (0.85, 240, 130, 50),
        (1.00, 200, 50, 60),
    ),
}


@dataclass(frozen=True)
class Kind:
    key: str
    name: str
    unit: str
    #: Alternative sets of fields, the first a model has wins.
    needs: Tuple[Tuple[str, ...], ...]
    #: Edges of the colour steps (n + 1 values for n steps).
    bands: Tuple[float, ...] = ()
    ramp: str = ""
    #: 0-255. Raised for most kinds on 2026-12-13 (the owner: "too washed
    #: out"): a chart reads by clear colours, the coasts and lines are on top.
    opacity: int = 200
    #: Below the first edge: transparent (rain, snow) instead of the first colour.
    clear_below: bool = False
    #: Contour levels and which of them are labelled (every n-th, from the first).
    contours: Tuple[float, ...] = ()
    label_every: int = 2
    note: str = ""
    #: Shown to the public unless the admin says otherwise.
    default: str = "off"
    #: Above the last edge: transparent too (fog: good visibility is no colour).
    clear_above: bool = False
    #: The lines come from another field than the colours (the last field of
    #: the option): isobars over the 500 hPa height, say. Empty: the colours'.
    lines_from: str = ""
    #: The box this kind is drawn over, as a multiple of the event's box:
    #: weather charts want the whole weather system, not the town.
    wide: float = 1.0
    #: Where the picker lists it, as a weather chart service would
    #: (2026-11-28, round 2): surface, clouds and precipitation, upper air,
    #: convection.
    group: str = "surface"
    #: Fields read as well where the model has them, never required
    #: (2026-12-13, the overview: a model's own snowfall beats a rule of thumb).
    extra: Tuple[str, ...] = ()
    #: The steps the data come in, in the kind's unit (precipitation: 0.1 mm;
    #: snow 0.1 mm of water = 0.07 cm). The page's edges sit midway between
    #: two stored values (between_stored), so an edge never lies exactly on
    #: a plateau of stored values, where it would follow the grid cells in a
    #: staircase (2026-12-13).
    stored_step: float = 0.0


def _steps(start: float, stop: float, step: float) -> Tuple[float, ...]:
    count = int(round((stop - start) / step))
    return tuple(round(start + i * step, 3) for i in range(count + 1))


KINDS: Dict[str, Kind] = {
    # The forecaster's chart (2026-12-13): the weather at a glance, as on a
    # printed analysis. Its colours and lines are described in _paint and
    # field_data; "unit" is the pressure the lines and centres are in.
    "overview": Kind(
        "overview", "Overview", "hPa",
        (("temperature_2m", "cloud_cover", "precipitation", "pressure_msl", "geopotential_height_500hPa"),),
        extra=("snowfall_water_equivalent", "rain"),
        contours=_steps(920.0, 1064.0, 4.0), lines_from="pressure_msl", wide=2.0, default="public",
        note="Colours: temperature at 2 m in 2 °C steps. Grey-white: cloud from 1/8. Blue to red: rain, pink to "
             "purple: snow, from 0.1 mm an hour. White lines: pressure at sea level every 4 hPa, H high and L low "
             "with the central pressure. Dark lines: height of the 500 hPa level every 4 gpdm, about 5.5 km up.",
        group="overview",
    ),
    "clouds": Kind(
        "clouds", "Total cloud amount", "%", (("cloud_cover", "precipitation"),),
        note="Cloud cover in eighths, the rain falling out of it on top.", default="public",
        group="precip",
    ),
    "rain": Kind(
        "rain", "Precipitation", "mm/h", (("precipitation",),),
        bands=(0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0), ramp="rain", opacity=230, clear_below=True,
        contours=(0.5, 2.0, 5.0, 10.0), label_every=1, stored_step=0.1,
        note="Rain and snow as water, per hour (3-hourly steps averaged).",
        group="precip",
    ),
    "temperature": Kind(
        "temperature", "2 m temperature", "°C", (("temperature_2m",),),
        bands=_steps(-6.0, 36.0, 2.0), ramp="temperature", opacity=235,
        contours=_steps(-40.0, 48.0, 2.0), label_every=2, default="public",
        note="At 2 m. Lines every 2 °C, labelled every 4 °C.",
        group="surface",
    ),
    "wind": Kind(
        "wind", "10 m wind", "km/h",
        (("wind_u_component_10m", "wind_v_component_10m"), ("wind_speed_10m", "wind_direction_10m")),
        bands=_steps(0.0, 60.0, 5.0), ramp="wind", opacity=215,
        contours=_steps(10.0, 150.0, 10.0), label_every=2, default="public",
        note="Mean wind at 10 m, arrows downwind.",
        group="surface",
    ),
    "gusts": Kind(
        "gusts", "10 m gusts", "km/h", (("wind_gusts_10m",),),
        bands=_steps(0.0, 120.0, 10.0), ramp="gusts", opacity=225,
        contours=_steps(20.0, 200.0, 10.0), label_every=2,
        note="Strongest gust of the hour at 10 m.",
        group="surface",
    ),
    "pressure": Kind(
        "pressure", "MSL pressure", "hPa", (("pressure_msl",),),
        bands=_steps(964.0, 1048.0, 4.0), ramp="pressure", opacity=170,
        contours=_steps(900.0, 1080.0, 2.0), label_every=2,
        note="At sea level. Isobars every 2 hPa, labelled every 4.",
        group="surface",
    ),
    "humidity": Kind(
        "humidity", "2 m relative humidity", "%", (("relative_humidity_2m",),),
        bands=_steps(0.0, 100.0, 10.0), ramp="humidity", opacity=220,
        contours=_steps(10.0, 90.0, 10.0), label_every=2,
        note="Relative humidity at 2 m.",
        group="surface",
    ),
    "cape": Kind(
        "cape", "CAPE", "J/kg", (("cape",),),
        bands=(100.0, 250.0, 500.0, 1000.0, 1500.0, 2000.0, 3000.0, 4000.0), ramp="cape", opacity=225,
        clear_below=True, contours=(250.0, 500.0, 1000.0, 2000.0, 3000.0), label_every=1,
        note="CAPE: the energy a rising storm cloud could draw on. Not a forecast that storms happen.",
        group="convection",
    ),
    "snow": Kind(
        "snow", "Snowfall", "cm/h", (("snowfall_water_equivalent",),),
        bands=(0.1, 0.3, 0.5, 1.0, 2.0, 3.0, 5.0), ramp="snow", opacity=230, clear_below=True,
        contours=(0.5, 1.0, 2.0, 5.0), label_every=1, stored_step=0.07,
        note="Fresh snow, at 7 mm of snow to 1 mm of water.",
        group="precip",
    ),
    # ---- added 2026-11-28, all off until the admin switches them on
    "feels": Kind(
        "feels", "Apparent temperature", "°C",
        (("temperature_2m", "relative_humidity_2m", "wind_u_component_10m", "wind_v_component_10m"),
         ("temperature_2m", "relative_humidity_2m", "wind_speed_10m", "wind_direction_10m")),
        bands=_steps(-14.0, 38.0, 2.0), ramp="temperature", opacity=235,
        contours=_steps(-40.0, 48.0, 2.0), label_every=2,
        note="Apparent temperature at 2 m: the air with its humidity and wind, without the sun.",
        group="surface",
    ),
    "dewpoint": Kind(
        "dewpoint", "2 m dew point", "°C", (("temperature_2m", "relative_humidity_2m"),),
        bands=_steps(-8.0, 24.0, 2.0), ramp="dewpoint", opacity=230,
        contours=_steps(-20.0, 28.0, 4.0), label_every=1,
        note="Dew point at 2 m. From 16 °C the air feels muggy, from 20 °C oppressive: sweat stops drying inside a suit.",
        group="surface",
    ),
    "sun": Kind(
        "sun", "Global radiation", "W/m²", (("shortwave_radiation",), ("direct_radiation", "diffuse_radiation")),
        bands=(25.0, 100.0, 200.0, 300.0, 400.0, 500.0, 600.0, 700.0, 800.0, 900.0), ramp="sun", opacity=220,
        clear_below=True,
        note="Sunlight reaching the ground, the mean of the hour before. Strong sun heats a dark suit fast.",
        group="surface",
    ),
    "fog": Kind(
        "fog", "Visibility", "km", (("visibility",),),
        bands=(0.0, 0.2, 0.5, 1.0, 2.0, 5.0), ramp="fog", opacity=225, clear_above=True,
        note="Visibility below 5 km. Under 1 km is fog, under 200 m dense fog.",
        group="surface",
    ),
    "layers": Kind(
        "layers", "Low, mid, high cloud", "%", (("cloud_cover_low", "cloud_cover_mid", "cloud_cover_high"),),
        note="Low clouds green, middle violet, high red: where they overlap the lower one is on top.",
        group="precip",
    ),
    "freezing": Kind(
        "freezing", "Freezing level", "m", (("freezing_level_height",),),
        bands=_steps(0.0, 4000.0, 250.0), ramp="freezing", opacity=220,
        contours=_steps(0.0, 5000.0, 500.0), label_every=2,
        note="Height of the 0 °C level above sea level. Snow can reach about 300 m below it.",
        group="upper",
    ),
    "snowdepth": Kind(
        "snowdepth", "Snow depth", "cm", (("snow_depth",),),
        bands=(1.0, 2.0, 5.0, 10.0, 20.0, 30.0, 50.0, 100.0), ramp="snow", opacity=230, clear_below=True,
        contours=(5.0, 10.0, 20.0, 50.0), label_every=1,
        note="Snow depth as the model has it.",
        group="precip",
    ),
    "t850": Kind(
        "t850", "850 hPa temperature + MSLP", "°C", (("temperature_850hPa", "pressure_msl"),),
        bands=_steps(-24.0, 24.0, 2.0), ramp="temperature", opacity=230,
        contours=_steps(940.0, 1060.0, 4.0), label_every=1, lines_from="pressure_msl", wide=2.0,
        note="Colours: temperature at 850 hPa, about 1.5 km up, the air mass without the daily cycle. Lines: pressure at sea level every 4 hPa.",
        group="upper",
    ),
    "upper": Kind(
        "upper", "500 hPa geopotential + MSLP", "gpdm", (("geopotential_height_500hPa", "pressure_msl"),),
        bands=_steps(504.0, 592.0, 4.0), ramp="height", opacity=225,
        contours=_steps(940.0, 1060.0, 4.0), label_every=1, lines_from="pressure_msl", wide=2.0,
        note="Colours: height of the 500 hPa level, about 5.5 km up: troughs low and violet, ridges high and red. Lines: pressure at sea level every 4 hPa.",
        group="upper",
    ),
    "jet": Kind(
        "jet", "300 hPa wind (jet)", "km/h",
        (("wind_u_component_300hPa", "wind_v_component_300hPa"), ("wind_speed_300hPa", "wind_direction_300hPa")),
        bands=_steps(100.0, 350.0, 25.0), ramp="jet", opacity=225, clear_below=True,
        contours=_steps(100.0, 400.0, 50.0), label_every=1, wide=2.0,
        note="Wind at 300 hPa, about 9 km up, from 100 km/h; arrows downwind.",
        group="upper",
    ),
}

# Pollen (2026-11-29): six species from CAMS Europe, one map each, in the
# same four bands as DWD's pollen (app/dwd/pollen.py), so "high" means DWD's
# heavy exposure everywhere. Below a tenth of "moderate": no colour.
RAMPS["pollen"] = (
    (0.000, 124, 194, 67), (0.249, 124, 194, 67),
    (0.251, 255, 214, 51), (0.499, 255, 214, 51),
    (0.501, 255, 138, 61), (0.749, 255, 138, 61),
    (0.751, 241, 60, 163), (1.000, 241, 60, 163),
)
POLLEN_NAMES = {
    "alder": ("Alder pollen", "Alnus"),
    "birch": ("Birch pollen", "Betula"),
    "grasses": ("Grass pollen", "Poaceae"),
    "mugwort": ("Mugwort pollen", "Artemisia"),
    "olive": ("Olive pollen", "Olea"),
    "ragweed": ("Ragweed pollen", "Ambrosia"),
}
for _key, (_name, _latin) in POLLEN_NAMES.items():
    _edges = dwd_pollen.thresholds(_key)
    KINDS[_key] = Kind(
        _key, _name, "grains/m³", ((cams.SPECIES[_key],),),
        bands=(round(_edges[0] / 10, 2), *_edges, _edges[2] * 4), ramp="pollen", opacity=215, clear_below=True,
        note=f"{_latin}, grains per cubic metre from the CAMS European air quality forecast. "
             f"Bands as DWD's: moderate from {_edges[0]:g}, high from {_edges[1]:g}, very high from {_edges[2]:g}. Not for clinical use.",
        group="pollen",
    )

#: The order the kinds are offered in: the overview chart, then the
#: everyday ones.
GROUPS = ("overview", "surface", "precip", "upper", "convection", "pollen")
#: Group by group, as a weather chart service lists them (2026-11-28).
ORDER = (
    "overview",
    "temperature", "dewpoint", "feels", "humidity", "pressure", "wind", "gusts", "sun", "fog",
    "clouds", "layers", "rain", "snow", "snowdepth",
    "upper", "t850", "jet", "freezing",
    "cape",
    "alder", "birch", "grasses", "mugwort", "olive", "ragweed",
)


def _order(key: str) -> Tuple[int, int]:
    return (GROUPS.index(KINDS[key].group), ORDER.index(key) if key in ORDER else len(ORDER))


def widen(bbox: Sequence[float], factor: float) -> Tuple[float, float, float, float]:
    """The event's box grown about its middle (weather charts)."""
    if factor == 1.0:
        return tuple(bbox)  # type: ignore[return-value]
    south, west, north, east = bbox
    lat, lon = (south + north) / 2, (west + east) / 2
    half_lat, half_lon = (north - south) / 2 * factor, (east - west) / 2 * factor
    return on_globe((lat - half_lat, lon - half_lon, lat + half_lat, lon + half_lon))

#: What the maps showed before there was a choice.
#: One for each kind of region (app/providers/regions.toml); each event opens
#: with the best that has room around it, and only what is opened is read.
DEFAULT_MODELS = ("icon_d2", "icon_eu", "ecmwf_ifs")


# ---------------------------------------------------------------- the models


#: Map sources that are not weather models (2026-11-29): never in a forecast
#: chain, so not in the catalogue and not "allowed" under Area and models.
CAMS_MODEL = Model(
    id="cams_europe", name="CAMS Europe", family="cams", kind="air", origin="Copernicus",
    horizon_h=96, update_h=24, attribution=cams.ATTRIBUTION, licence=cams.LICENCE,
    url="https://atmosphere.copernicus.eu/", grid_km=11.0, bbox=cams.BBOX, maps=(cams.DATASET,),
    maps_note="Pollen from the CAMS European air quality ensemble: Europe only, once a day.",
)
EXTRA_MODELS: Dict[str, Model] = {CAMS_MODEL.id: CAMS_MODEL}


def get_model(model_id: str) -> Model:
    """A catalogue model, or one of the map-only sources. CatalogueError if neither."""
    return EXTRA_MODELS.get(model_id) or catalogue.get(model_id)


def map_models() -> List[Model]:
    """Every catalogue model that can have maps, and the map-only sources."""
    return [m for m in catalogue.models().values() if m.maps and not m.is_retired()] + list(EXTRA_MODELS.values())


def _variables(model: Model) -> Dict[str, str]:
    """Field -> the dataset it is read from (the first that has it)."""
    out: Dict[str, str] = {}
    for dataset in model.maps:
        try:
            names = spatial.latest(dataset)["variables"]
        except Exception as exc:  # noqa: BLE001 - one dataset down is not all maps
            logger.warning("maps: %s unavailable: %s", dataset, exc)
            continue
        for name in names:
            out.setdefault(name, dataset)
    return out


def kinds_of(model: Model, variables: Optional[Dict[str, str]] = None) -> Dict[str, Tuple[str, ...]]:
    """Kind -> the fields this model draws it from."""
    have = _variables(model) if variables is None else variables
    out = {}
    for key, kind in KINDS.items():
        for option in kind.needs:
            if all(v in have for v in option):
                out[key] = option
                break
    return out


def times_of(model: Model, now: Optional[datetime] = None) -> Dict[str, Any]:
    """The run and the forecast hours from now to ``HOURS_AHEAD``."""
    if not model.maps:
        raise spatial.SpatialError(f"{model.name} has no maps")
    latest = spatial.latest(model.maps[0])
    now = now or datetime.now(timezone.utc)
    hours = thin_hours(spatial.hours_from(latest["valid_times"], now, HOURS_AHEAD))
    return {"run": latest["run"], "times": hours}


def thin_hours(times: Sequence[datetime], hourly_for_h: int = 12) -> List[datetime]:
    """Every hour for the first twelve, then every third (2026-11-29): an
    hourly model gave 49 buttons in two rows. A model with 3-hourly steps
    keeps them all."""
    if not times:
        return []
    start = times[0]
    return [t for t in times if (t - start).total_seconds() <= hourly_for_h * 3600 or t.hour % 3 == 0]


# ---------------------------------------------------------------- settings


def defaults() -> Dict[str, Any]:
    return {
        "models": list(DEFAULT_MODELS),
        "kinds": {key: kind.default for key, kind in KINDS.items()},
        "radar": True,
        # DWD's two hours ahead on the radar (app/dwd/raincast.py, 2026-12-27).
        "radar_forecast": False,
        # Then ICON-RUC to six hours ahead (app/dwd/ruc.py): 12 MB an hour while watched.
        "radar_ruc": False,
        "pollen": bool(settings.pollen.enabled),
        "contours": True,
        "default_model": "",  # automatic: _opening_model
    }


_cache: Dict[str, Any] = {"at": 0.0, "value": None, "path": None}
_cache_lock = threading.Lock()


def raw() -> Optional[Dict[str, Any]]:
    try:
        text = content.get_meta(KEY)
    except content.ContentError as exc:
        logger.warning("map settings unreadable: %s", exc)
        return None
    if not text:
        return None
    try:
        value = json.loads(text)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def current() -> Dict[str, Any]:
    """The saved choice over the defaults; re-read every 30 s."""
    with _cache_lock:
        where = str(content.path())
        if _cache["value"] is None or _cache["path"] != where or time.monotonic() - _cache["at"] > 30:
            merged = defaults()
            saved = raw() or {}
            for key in ("models", "radar", "radar_forecast", "radar_ruc", "pollen", "contours", "default_model", "set_at", "set_by"):
                if key in saved:
                    merged[key] = saved[key]
            merged["kinds"].update({k: v for k, v in (saved.get("kinds") or {}).items() if k in KINDS})
            merged["saved"] = bool(saved)
            _cache.update(at=time.monotonic(), value=merged, path=where)
        return json.loads(json.dumps(_cache["value"]))


def _allowed_models() -> Optional[List[str]]:
    from app.cons import instance  # noqa: PLC0415 - instance imports nothing of ours

    value = instance.raw() or {}
    return list(value.get("allowed") or []) or None


class MapsError(ValueError):
    pass


def save(value: Dict[str, Any], *, by: str = "admin") -> Dict[str, Any]:
    if not isinstance(value, dict):
        raise MapsError("The map settings are an object.")
    with_maps = {m.id for m in map_models()}
    allowed = _allowed_models()
    models = [m for m in dict.fromkeys(value.get("models") or []) if isinstance(m, str)]
    unknown = [m for m in models if m not in with_maps]
    if unknown:
        raise MapsError(f"These models have no maps: {', '.join(unknown)}")
    if allowed is not None:
        # One allowed when it was chosen and not any more is hidden already
        # (visible): it goes quietly, or no change to the maps could be saved.
        before = current().get("models") or []
        models = [m for m in models if m in allowed or m in EXTRA_MODELS or m not in before]
        outside = [m for m in models if m not in allowed and m not in EXTRA_MODELS]
        if outside:
            raise MapsError(f"Allow these models first: {', '.join(outside)}")
    kinds = {}
    for key, state in (value.get("kinds") or {}).items():
        if key not in KINDS:
            raise MapsError(f"No such map: {key}")
        if state not in STATES:
            raise MapsError(f"A map is off, desk or public, not {state!r}.")
        kinds[key] = state
    if any(s != "off" for s in kinds.values()) and not models:
        raise MapsError("Choose at least one model for the maps, or switch every map off.")
    # "": the best for each event (_opening_model).
    default_model = value.get("default_model") or ""
    if default_model not in models:
        default_model = ""
    saved = {
        "models": models,
        "kinds": {**{k: "off" for k in KINDS}, **kinds},
        "radar": bool(value.get("radar", True)),
        "radar_forecast": bool(value.get("radar_forecast", False)),
        "radar_ruc": bool(value.get("radar_ruc", False)),
        "pollen": bool(value.get("pollen", True)) and bool(settings.pollen.enabled),
        "contours": bool(value.get("contours", True)),
        "default_model": default_model,
        "set_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "set_by": by,
    }
    content.set_meta(KEY, json.dumps(saved, ensure_ascii=False))
    with _cache_lock:
        _cache["value"] = None
    return current()


def reset(*, by: str = "admin") -> Dict[str, Any]:
    content.set_meta(KEY, "")
    with _cache_lock:
        _cache["value"] = None
    return current()


def visible(level: str) -> Dict[str, Any]:
    """Models and kinds one audience may see: "public" or "desk"."""
    value = current()
    states = ("public",) if level == "public" else ("public", "desk")
    allowed = _allowed_models()
    models = [m for m in value["models"] if allowed is None or m in allowed or m in EXTRA_MODELS or m in DEFAULT_MODELS and not value.get("saved")]
    return {
        "models": models,
        "kinds": [k for k in KINDS if value["kinds"].get(k) in states],
        "states": dict(value["kinds"]),
        "radar": bool(value["radar"]),
        "pollen": bool(value["pollen"]) and bool(settings.pollen.enabled),
        "contours": bool(value["contours"]),
        "default_model": value.get("default_model") if value.get("default_model") in models else "",
    }


# ---------------------------------------------------------------- legends


@lru_cache(maxsize=None)
def _ramp(name: str) -> np.ndarray:
    """A ramp of RAMPS expanded, once: the keys ask for it 250 times a page."""
    table = icon.ramp_lookup(RAMPS[name])
    table.setflags(write=False)
    return table


def _rgba(ramp: str, position: float, alpha: float) -> str:
    r, g, b = _ramp(ramp)[int(np.clip(position, 0.0, 1.0) * 255)]
    return f"rgba({r}, {g}, {b}, {alpha:.3f})"


def _hex_ramp(name: str) -> List[List]:
    return [[s[0], f"#{s[1]:02x}{s[2]:02x}{s[3]:02x}"] for s in RAMPS[name]]


def legend(key: str) -> Dict[str, Any]:
    """The key under the map, in the shape the page's legend already reads
    (/api/model's ``parameters``)."""
    if key == "clouds":
        # The four steps the map is drawn in (2026-12-13), named in eighths.
        # The swatches are one grey growing denser, which reads on a light
        # card (darker) and a dark one (lighter) alike -- the map's own white
        # by night and grey by day would vanish on one of the two.
        bands = [
            {"from": CLOUD_EDGES[k], "to": min(100.0, CLOUD_EDGES[k + 1]), "label": CLOUD_LABELS[k],
             "color": f"rgba(150, 160, 176, {CLOUD_BANDS['night'][k][3]:.2f})"}
            for k in range(len(CLOUD_LABELS))
        ]
        return {
            "unit": "%", "bands": bands, "overlay": stepped_scale("Rain", RAIN_EDGES, RAIN_BANDS),
            "contours": False, "note": KINDS[key].note, "group": KINDS[key].group,
        }
    if key == "overview":
        return _overview_legend()
    kind = KINDS[key]
    if key == "layers":
        return {
            "unit": kind.unit,
            "bands": [
                {"from": None, "to": None, "label": name.rsplit("_", 1)[-1], "color": f"rgba({rgb[0]}, {rgb[1]}, {rgb[2]}, {most:.2f})"}
                for name, rgb, most in reversed(LAYER_INKS)
            ],
            "categories": True,
            "contours": False,
            "note": kind.note,
            "group": kind.group,
        }
    count = len(kind.bands) - 1
    bands = []
    for index in range(count):
        band = {
            "from": kind.bands[index],
            "to": kind.bands[index + 1],
            "color": _rgba(kind.ramp, (index + 0.5) / count, kind.opacity / 255),
        }
        bands.append(band)
    if (kind.clear_below or key in ("cape", "rain", "snow")) and not kind.clear_above:
        bands[-1]["to"] = None  # the top step is open
    out = {
        "unit": kind.unit,
        "bands": bands,
        "contours": bool(kind.contours),
        "note": kind.note,
        "group": kind.group,
    }
    if kind.lines_from:
        out["lines_from"] = kind.lines_from
    if key in ("wind", "jet"):
        out["arrows"] = True
    return out


def _overview_legend() -> Dict[str, Any]:
    """The overview's key: the temperature steps, the rain steps under them
    (the page's one extra row), and rain and snow both for a page that shows
    several rows (``overlays``)."""
    kind = KINDS["overview"]
    edges = OVERVIEW_TEMP_EDGES
    # As the map shows them: on its white paper, so the key's swatches are
    # the same colours on a dark page too.
    paper = 255.0

    def on_paper(b: Band) -> str:
        r, g, bl = (round(c * b[3] + paper * (1.0 - b[3])) for c in b[:3])
        return f"rgb({r}, {g}, {bl})"

    bands = [
        {"from": edges[k], "to": edges[k + 1], "color": on_paper(b)}
        for k, b in enumerate(overview_temperature_bands())
    ]
    rain = stepped_scale("Rain", RAIN_EDGES, OVERVIEW_RAIN_BANDS)
    return {
        "unit": "°C",
        "bands": bands,
        "overlay": rain,
        "overlays": [rain, stepped_scale("Snow", SNOW_EDGES, SNOW_BANDS)],
        "contours": True,
        "note": kind.note,
        "group": kind.group,
    }


# ---------------------------------------------------------------- reading

#: Fields of one hour over one box, per dataset and run.
_fields = TTLCache(max_entries=192)
_prefetch = ThreadPoolExecutor(max_workers=2, thread_name_prefix="maps-prefetch")
_prefetching: set = set()
_prefetch_lock = threading.Lock()


def _box_key(bbox: Sequence[float]) -> str:
    return ",".join(f"{v:.3f}" for v in bbox)


def fields(model: Model, kind_key: str, valid: datetime, bbox: Sequence[float]) -> Dict[str, Any]:
    """The arrays a kind needs at one hour, with the run they are from and the
    hours between steps there (for per-hour rates)."""
    variables = _variables(model)
    option = kinds_of(model, variables).get(kind_key)
    if option is None:
        raise spatial.SpatialError(f"{model.name} has no {KINDS[kind_key].name.lower()} map")
    by_dataset: Dict[str, List[str]] = {}
    for name in option + tuple(n for n in KINDS[kind_key].extra if n in variables):
        by_dataset.setdefault(variables[name], []).append(name)
    arrays: Dict[str, np.ndarray] = {}
    runs = []
    step_h = 1.0
    for dataset, names in by_dataset.items():
        latest = spatial.latest(dataset)
        times = latest["valid_times"]
        if valid not in times:
            nearest = spatial.nearest_valid(times, valid)
            if nearest is None or abs((nearest - valid).total_seconds()) > 3 * 3600:
                raise spatial.SpatialError(f"{dataset} has no {valid:%d %H}:00")
            valid_here = nearest
        else:
            valid_here = valid
        index = times.index(valid_here)
        if index > 0:
            step_h = max(step_h, (valid_here - times[index - 1]).total_seconds() / 3600)
        run = latest["run"]
        key = f"{dataset}:{run:%Y%m%d%H}:{valid_here:%Y%m%d%H}:{'+'.join(names)}:{_box_key(bbox)}"
        got = _fields.get_or_fetch(
            key, 6 * 3600, lambda d=dataset, r=run, v=valid_here, n=names: spatial.read(d, r, v, n, bbox, model.laea)
        )
        arrays.update(got)
        runs.append(run)
    return {"arrays": arrays, "option": option, "run": min(runs), "step_h": step_h}


def prefetch(model: Model, kind_key: str, after: datetime, bbox: Sequence[float], count: int = 2) -> None:
    """Fetch the next hours' fields in the background, so playing the maps
    does not wait on each one."""
    try:
        times = times_of(model)["times"]
    except Exception:  # noqa: BLE001
        return
    upcoming = [t for t in times if t > after][:count]
    for valid in upcoming:
        key = (model.id, kind_key, valid, _box_key(bbox))
        with _prefetch_lock:
            if key in _prefetching or len(_prefetching) > 8:
                continue
            _prefetching.add(key)

        def run(k=key, v=valid) -> None:
            try:
                fields(model, kind_key, v, bbox)
            except Exception as exc:  # noqa: BLE001
                logger.debug("maps prefetch %s failed: %s", k, exc)
            finally:
                with _prefetch_lock:
                    _prefetching.discard(k)

        _prefetch.submit(run)


# ---------------------------------------------------------------- drawing


def _banded(values: np.ndarray, kind: Kind, width: int, height: int) -> Tuple[Image.Image, np.ndarray]:
    smooth = icon.resize_field(values, width, height)
    edges = np.asarray(kind.bands, dtype=float)
    count = len(edges) - 1
    index = np.clip(np.digitize(np.nan_to_num(smooth, nan=edges[0] - 1), edges) - 1, 0, count - 1)
    lut = icon.ramp_lookup(RAMPS[kind.ramp])
    rgb = lut[(((index + 0.5) / count) * 255).astype(np.uint8)]
    alpha = np.where(np.isfinite(smooth), kind.opacity, 0)
    if kind.clear_below:
        alpha = np.where(np.nan_to_num(smooth, nan=-1e9) >= edges[0], alpha, 0)
    if kind.clear_above:
        alpha = np.where(np.nan_to_num(smooth, nan=1e18) < edges[-1], alpha, 0)
    image = Image.fromarray(np.dstack([rgb, alpha[..., None]]).astype(np.uint8), mode="RGBA")
    return image, smooth


def _font(size: int) -> ImageFont.ImageFont:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow before 10.1
        return ImageFont.load_default()


def _label(value: float, unit_f: bool) -> str:
    if unit_f:
        value = value * 9 / 5 + 32
    if abs(value - round(value)) < 0.05:
        return str(int(round(value)))
    return f"{value:.1f}".rstrip("0").rstrip(".")


def _box(values: np.ndarray, radius: int, axis: int) -> np.ndarray:
    """Moving sum over 2 * radius + 1 cells along one axis, edges clamped."""
    pad = [(0, 0), (0, 0)]
    pad[axis] = (radius + 1, radius)
    padded = np.pad(values, pad, mode="edge")
    total = np.cumsum(padded, axis=axis)
    upper = np.take(total, range(2 * radius + 1, total.shape[axis]), axis=axis)
    lower = np.take(total, range(0, total.shape[axis] - 2 * radius - 1), axis=axis)
    return upper - lower


def blur(values: np.ndarray, sigma: float, sigma_x: Optional[float] = None) -> np.ndarray:
    """Gaussian-like blur (three box passes), NaN-aware: gaps stay gaps and do
    not darken their neighbours. ``sigma`` in cells down the rows, ``sigma_x``
    along them if different: on a latitude/longitude grid a cell is narrower
    than it is tall, by the cosine of the latitude."""
    sigma_x = sigma if sigma_x is None else sigma_x
    if max(sigma, sigma_x) < 0.8:
        return values
    # 3 boxes of 2r+1 ~ a Gaussian of sigma; an axis below 0.8 is left alone.
    radii = [max(1, int(round(s * 0.87))) if s >= 0.8 else 0 for s in (sigma, sigma_x)]
    finite = np.isfinite(values)
    data = np.where(finite, values, 0.0).astype(np.float64)
    weight = finite.astype(np.float64)
    for _ in range(3):
        for axis in (0, 1):
            if radii[axis]:
                data = _box(data, radii[axis], axis)
                weight = _box(weight, radii[axis], axis)
    out = data / np.maximum(weight, 1e-9)
    return np.where(finite, out, np.nan)


#: The contours follow the field smoothed over about this many km: a 2 km
#: model drawn at full detail is a tangle of tiny loops nobody can read, and
#: a field stored in steps (pressure to 0.1 hPa) leaves flat patches that sit
#: exactly on a level. The colours keep the full detail.
CONTOUR_SMOOTH_KM = 9.0


def draw_contours(
    image: Image.Image,
    smooth: np.ndarray,
    levels: Sequence[float],
    label_every: int = 2,
    unit_f: bool = False,
    emphasise: Optional[float] = None,
    km_per_px: float = 1.0,
) -> None:
    """Anti-aliased lines at ``levels`` on ``image``, labelled every
    ``label_every``-th. ``smooth`` is the field at the image's size."""
    if len(levels) < 2:
        return
    width, height = image.size
    finite = np.isfinite(smooth)
    if not finite.any():
        return
    levels_arr = np.asarray(levels, dtype=float)
    sigma = max(1.5, CONTOUR_SMOOTH_KM / max(km_per_px, 0.05))
    field = blur(np.where(finite, smooth, np.nan), sigma)
    # No lines along the edge of a model's domain: the smoothing has only one
    # side to go on there, and the line would trace the edge itself.
    clear = blur(finite.astype(np.float64), sigma) > 0.985
    finite = np.isfinite(field) & clear
    position = np.interp(field, levels_arr, np.arange(len(levels_arr), dtype=float))
    inside = finite & (field >= levels_arr[0] - 1e-9) & (field <= levels_arr[-1] + 1e-9)
    position = np.where(inside, position, np.nan)
    gy, gx = np.gradient(np.nan_to_num(position, nan=0.0))
    gradient = np.hypot(gx, gy)
    nearest = np.rint(np.nan_to_num(position, nan=-10.0))
    distance = np.abs(np.nan_to_num(position, nan=-10.0) - nearest) / np.maximum(gradient, 1e-6)
    index = nearest.astype(int)
    major = (index % max(1, label_every)) == 0
    half = np.where(major, 1.05, 0.6)
    if emphasise is not None:
        target = int(np.argmin(np.abs(levels_arr - emphasise)))
        half = np.where(index == target, 1.6, half)
    alpha = np.clip(half + 0.5 - distance, 0.0, 1.0)
    # Flat stretches (a gradient near nothing) and the edges of the domain
    # draw no lines: there the "distance" is noise.
    alpha = np.where(inside & (gradient > 2e-3) & (gradient < 0.9), alpha, 0.0)
    if not alpha.any():
        return
    ink = np.zeros((height, width, 4), dtype=np.uint8)
    ink[..., 0], ink[..., 1], ink[..., 2] = 24, 28, 38
    ink[..., 3] = (alpha * 205).astype(np.uint8)
    image.alpha_composite(Image.fromarray(ink, mode="RGBA"))

    # Labels: one per cell of a coarse grid, where a labelled line passes
    # close to the cell's middle, never two of the same value side by side.
    font = _font(12)
    draw = ImageDraw.Draw(image)
    cell = 150
    taken: List[Tuple[float, float, int]] = []
    on_line = (distance < 0.35) & major & (alpha > 0)
    for top in range(cell // 2, height, cell):
        for left in range(cell // 2, width, cell):
            y0, y1 = max(14, top - cell // 2), min(height - 14, top + cell // 2)
            x0, x1 = max(20, left - cell // 2), min(width - 20, left + cell // 2)
            if y1 <= y0 or x1 <= x0:
                continue
            ys, xs = np.nonzero(on_line[y0:y1, x0:x1])
            if ys.size == 0:
                continue
            pick = int(np.argmin((ys + y0 - top) ** 2 + (xs + x0 - left) ** 2))
            y, x = int(ys[pick] + y0), int(xs[pick] + x0)
            level = int(index[y, x])
            if not 0 <= level < len(levels_arr):
                continue
            if any((x - tx) ** 2 + (y - ty) ** 2 < (cell * 0.9) ** 2 and tl == level for tx, ty, tl in taken):
                continue
            taken.append((x, y, level))
            text = _label(float(levels_arr[level]), unit_f)
            draw.text((x, y), text, font=font, fill=(24, 28, 38, 255), anchor="mm",
                      stroke_width=3, stroke_fill=(255, 255, 255, 235))


def _km_per_px(bbox: Sequence[float], width: int) -> float:
    south, west, north, east = bbox
    return (east - west) * 111.2 * math.cos(math.radians((south + north) / 2)) / max(1, width)


def _wind(arrays: Dict[str, np.ndarray], option: Tuple[str, ...]) -> Tuple[np.ndarray, np.ndarray]:
    """u and v in m/s, whichever way the model gives the wind (any level)."""
    u_name = next((n for n in option if n.startswith("wind_u_component_")), None)
    if u_name:
        return arrays[u_name], arrays[u_name.replace("_u_", "_v_")]
    # Stored in m/s like the components (checked against the API 2026-11-25).
    s_name = next(n for n in option if n.startswith("wind_speed_"))
    speed, direction = arrays[s_name], np.radians(arrays[s_name.replace("_speed_", "_direction_")])
    return -speed * np.sin(direction), -speed * np.cos(direction)


def dew_point(t: np.ndarray, rh: np.ndarray) -> np.ndarray:
    """Magnus formula (Alduchov and Eskridge), °C from °C and %."""
    with np.errstate(divide="ignore", invalid="ignore"):
        gamma = np.log(np.clip(rh, 1.0, 100.0) / 100.0) + 17.625 * t / (243.04 + t)
        return 243.04 * gamma / (17.625 - gamma)


def apparent(t: np.ndarray, rh: np.ndarray, wind_ms: np.ndarray) -> np.ndarray:
    """Steadman's apparent temperature without radiation, as Open-Meteo has it."""
    vapour = np.clip(rh, 0.0, 100.0) / 100.0 * 6.105 * np.exp(17.27 * t / (237.7 + t))
    return t + 0.33 * vapour - 0.70 * wind_ms - 4.00


#: The cloud layers' colours and how opaque each is at its densest, drawn
#: high first so the lowest is on top; their two steps (per cent).
#: 2026-12-27: the owner's own colours (tools/map-tuner).
LAYER_INKS = (
    ("cloud_cover_high", (211, 65, 29), 0.74),
    ("cloud_cover_mid", (126, 76, 225), 0.88),
    ("cloud_cover_low", (91, 236, 93), 0.6),
)
LAYER_EDGES = (20.0, 60.0, 101.0)


def _layers(arrays: Dict[str, np.ndarray], width: int, height: int) -> Image.Image:
    """Low, middle and high cloud in three colours, the lowest on top."""
    out = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    for name, rgb, most in LAYER_INKS:
        cover = icon.resize_field(arrays[name], width, height)
        # Two steps per layer, some and much (2026-12-13), no cut at an eighth.
        _rgb, share = stepped(cover, LAYER_EDGES, ((*rgb, 0.6), (*rgb, 1.0)))
        alpha = (share * most * 255).astype(np.uint8)
        layer = np.zeros((height, width, 4), dtype=np.uint8)
        layer[..., 0], layer[..., 1], layer[..., 2], layer[..., 3] = rgb[0], rgb[1], rgb[2], alpha
        out.alpha_composite(Image.fromarray(layer, mode="RGBA"))
    return out


def derive(
    kind_key: str, arrays: Dict[str, np.ndarray], option: Tuple[str, ...], step_h: float
) -> Tuple[np.ndarray, Optional[np.ndarray], Optional[np.ndarray]]:
    """The number a banded kind is coloured by, in its legend's unit, and the
    wind's u and v (m/s) where the kind draws arrows."""
    u = v = None
    if kind_key in ("wind", "jet"):
        u, v = _wind(arrays, option)
        values = np.hypot(u, v) * 3.6
    elif kind_key == "feels":
        wu, wv = _wind(arrays, option)
        values = apparent(arrays["temperature_2m"], arrays["relative_humidity_2m"], np.hypot(wu, wv))
    elif kind_key == "dewpoint":
        values = dew_point(arrays["temperature_2m"], arrays["relative_humidity_2m"])
    elif kind_key == "sun":
        values = arrays["shortwave_radiation"] if "shortwave_radiation" in arrays else (
            arrays["direct_radiation"] + arrays["diffuse_radiation"])
    elif kind_key == "fog":
        values = arrays["visibility"] / 1000.0
    elif kind_key == "snowdepth":
        values = arrays["snow_depth"] * 100.0
    elif kind_key == "upper":
        values = arrays["geopotential_height_500hPa"] / 10.0
    elif kind_key == "gusts":
        values = arrays["wind_gusts_10m"] * 3.6  # m/s
    elif kind_key == "rain":
        values = arrays["precipitation"] / step_h
    elif kind_key == "snow":
        values = arrays["snowfall_water_equivalent"] / step_h * 0.7
    else:
        values = arrays[option[0]]
    return values, u, v


# ---------------------------------------------------------------- clouds and precipitation in steps (2026-12-13)
#
# Round 1 of the clean-up painted clouds and rain as smooth fades: soft, but
# washed out, and the owner wants charts with clear lines of definition (the
# look of the composite charts forecasters use). So every colour field is in
# steps again, each step a colour the key names, and only the EDGE between
# two steps is softened -- by one screen pixel, the way a line is
# anti-aliased (fieldlayer.js steppedPainter), never by a fade. The blocky
# 0/8 of the old cloud map came from rounding eighths up per cell: here the
# edges follow the field smoothly between the grid points.
#
# A band set is (edges, colours): colour k is from edges[k] to edges[k + 1];
# colours as (r, g, b, alpha 0..1). Below the first edge: clear.

Band = Tuple[int, int, int, float]

#: Cloud amount in four steps, as aviation reports it: FEW 1-2/8, SCT 3-4/8,
#: BKN 5-7/8, OVC 8/8. The edges sit at the half eighth (6.25 % is 0.5/8),
#: so a model's 3 % is clear and its 97 % overcast.
CLOUD_EDGES = (6.25, 31.25, 56.25, 93.75, 101.0)
CLOUD_LABELS = ("1–2/8", "3–4/8", "5–7/8", "8/8")
#: White cloud on the dark night map, grey on the light day map (white would
#: vanish there), denser and more opaque the more cloud.
CLOUD_BANDS: Dict[str, Tuple[Band, ...]] = {
    "night": ((172, 180, 194, 0.36), (204, 210, 219, 0.56), (228, 232, 238, 0.74), (246, 247, 250, 0.88)),
    "day": ((192, 198, 208, 0.5), (170, 177, 189, 0.62), (146, 154, 168, 0.72), (124, 132, 147, 0.8)),
}

#: Rain per hour, the colours of a radar picture: blues for light rain,
#: green, yellow, orange, red and magenta for the heavy end. These are the
#: key's numbers; they are painted from precip_edges(), midway between the
#: models' steps of 0.1 mm: wide areas are exactly 0.1 or 0.5, and an edge
#: exactly there ran along the grid cells in a staircase. Halfway (0.05,
#: 0.45 ...) it is a clean line, and everything the model gives as 0.1 mm
#: or more is still drawn as 0.1 or more.
RAIN_EDGES = (0.1, 0.5, 1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 1000.0)
#: The steps the models' precipitation comes in, mm.
PRECIP_STORED_MM = 0.1
PRECIP_TICKS = (0.1, 0.5, 1.0, 2.0, 4.0, 8.0, 16.0, 32.0)
RAIN_BANDS: Tuple[Band, ...] = (
    (160, 210, 255, 0.92), (90, 160, 250, 0.92), (35, 105, 235, 0.92), (40, 175, 80, 0.94),
    (250, 220, 40, 0.95), (250, 140, 30, 0.95), (225, 40, 40, 0.95), (200, 40, 200, 0.95),
)
#: Snow per hour as water (1 mm of water is about 1 cm of fresh snow): pale
#: pink to purple (only the overview has it). Rain has a magenta too, but only
#: from 32 mm an hour.
SNOW_EDGES = (0.1, 0.5, 1.0, 2.0, 4.0, 1000.0)
SNOW_BANDS: Tuple[Band, ...] = (
    (251, 229, 255, 0.95), (236, 182, 251, 0.95), (233, 138, 240, 0.95), (210, 88, 218, 0.95), (156, 41, 179, 0.95),
)


def stepped(values: np.ndarray, edges: Sequence[float], bands: Sequence[Band]) -> Tuple[np.ndarray, np.ndarray]:
    """RGB (0..255) and alpha (0..1) of a field in steps; clear below the
    first edge and where there is no value. (The PNG's way; the page's has
    the anti-aliased edges.)"""
    colours = np.array([b[:3] for b in bands], dtype=float)
    alphas = np.array([b[3] for b in bands], dtype=float)
    index = np.digitize(np.nan_to_num(values, nan=-1e18), np.asarray(edges, dtype=float)) - 1
    inside = (index >= 0) & np.isfinite(values)
    index = np.clip(index, 0, len(bands) - 1)
    return colours[index], np.where(inside, alphas[index], 0.0)


def _over(below: np.ndarray, rgb: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """``rgb`` at ``alpha`` (0 to 1) laid over ``below`` (h, w, 4 floats,
    colours 0 to 255, alpha 0 to 1): the painter's "over"."""
    under = below[..., 3]
    total = alpha + under * (1.0 - alpha)
    safe = np.maximum(total, 1e-6)[..., None]
    out = np.empty_like(below)
    out[..., :3] = (rgb * alpha[..., None] + below[..., :3] * (under * (1.0 - alpha))[..., None]) / safe
    out[..., 3] = total
    return out


def _to_image(layer: np.ndarray) -> Image.Image:
    rgba = np.dstack([np.clip(layer[..., :3], 0, 255), np.clip(layer[..., 3:] * 255, 0, 255)])
    return Image.fromarray(rgba.astype(np.uint8), mode="RGBA")


def _precip_rgba(rate: np.ndarray, snow: Optional[np.ndarray], rain: Sequence[Band] = RAIN_BANDS) -> Tuple[np.ndarray, np.ndarray]:
    """Rain bands, or snow bands where at least half of it is snow."""
    rgb, alpha = stepped(rate, precip_edges(RAIN_EDGES), rain)
    if snow is not None:
        snowy = (np.nan_to_num(snow) >= 0.5 * np.nan_to_num(rate)) & (np.nan_to_num(snow) > 0)
        s_rgb, s_alpha = stepped(rate, precip_edges(SNOW_EDGES), SNOW_BANDS)
        rgb, alpha = np.where(snowy[..., None], s_rgb, rgb), np.where(snowy, s_alpha, alpha)
    return rgb, alpha


def _clouds_png(cover: np.ndarray, rain: np.ndarray, width: int, height: int) -> Image.Image:
    """The cloud steps with the rain (mm/h) on top, as fieldlayer.js paints them."""
    canvas = np.zeros((height, width, 4))
    canvas = _over(canvas, *stepped(icon.resize_field(cover, width, height), CLOUD_EDGES, CLOUD_BANDS["night"]))
    rate = np.clip(np.nan_to_num(icon.resize_field(rain, width, height), nan=0.0), 0.0, None)
    return _to_image(_over(canvas, *_precip_rgba(rate, None)))


def band_paint(edges: Sequence[float], bands: Sequence[Band], clear_below: bool = True) -> Dict[str, Any]:
    """A band set as the page's painter reads it (the 'bands' kinds' shape)."""
    return {
        "edges": [float(e) for e in edges],
        "colors": [[int(b[0]), int(b[1]), int(b[2]), int(round(b[3] * 255))] for b in bands],
        "clear_below": clear_below,
        "clear_above": False,
    }


def stepped_scale(label: str, edges: Sequence[float], bands: Sequence[Band]) -> Dict[str, Any]:
    """Rain or snow steps as one row of the key under the map: equal blocks
    with hard stops (the page draws the row as a gradient), the edges as
    ticks (the first as the 0.1 mm it stands for)."""
    count = len(bands)
    ramp, ticks = [], []
    for k, band in enumerate(bands):
        colour = f"#{band[0]:02x}{band[1]:02x}{band[2]:02x}"
        ramp += [[round(k / count, 4), colour], [round((k + 1) / count, 4), colour]]
        ticks.append({"value": PRECIP_TICKS[k], "at": round(k / count, 4)})
    return {"label": label, "unit": "mm/h", "min": PRECIP_TICKS[0], "max": edges[-2], "ramp": ramp, "ticks": ticks}


# ---------------------------------------------------------------- the overview chart (2026-12-13)
#
# One chart of the whole weather, as a forecaster draws it, printed on white
# paper: the 2 m temperature in saturated 2 °C steps, the clouds as a
# grey-white veil over it, rain and snow on top, every layer a little
# see-through and every edge crisp; then the isobars in white, the 500 hPa
# height in dark brown (both solid), the highs and lows named. The page paints it
# (fieldlayer.js, paint type "overview"); the PNG below is the same picture
# for anything without the page.

#: An overview needs no 2 km detail and carries six fields: at most this
#: many points along its longer side (about 11 km apart over its 2,600 km).
OVERVIEW_CELLS = 240
#: Isobars and height lines follow their fields smoothed over this many km:
#: pressure "at sea level" under the mountains is a reduction, with small
#: wiggles that are not weather. Little of it since 2026-12-26 (it was 40):
#: the owner wants the detail.
OVERVIEW_PMSL_SMOOTH_KM, OVERVIEW_Z500_SMOOTH_KM = 10.0, 20.0
#: The 2 m temperature (the owner's pick over 850 hPa, A/B "ov-temp",
#: 2026-12-13) in 2 °C steps, saturated, without lines: the isobars and
#: heights are this chart's lines.
OVERVIEW_TEMP = (-24.0, 36.0)
OVERVIEW_TEMP_EDGES = _steps(OVERVIEW_TEMP[0], OVERVIEW_TEMP[1], 2.0)
#: Its colours by °C. The general temperature ramp runs green straight into
#: yellow and gives khaki between them; this one goes round the colour wheel
#: (violet, blue, cyan, green, yellow, orange, red), so two neighbouring
#: 2 °C steps always differ, and turns from blue to cyan-teal at 0 °C, the
#: line a reader looks for first in winter. Deeper and thinner since
#: 2026-12-26: the owner set the whole look by eye (tools/map-tuner).
OVERVIEW_TEMP_COLOURS: Tuple[Tuple[float, int, int, int], ...] = (
    (-24.0, 80, 30, 127),
    (-16.0, 104, 66, 183),
    (-10.0, 48, 77, 193),
    (-4.0, 40, 127, 206),
    (0.0, 71, 171, 206),
    (2.0, 53, 169, 160),
    (6.0, 66, 166, 85),
    (10.0, 138, 178, 53),
    (14.0, 206, 184, 43),
    (18.0, 214, 145, 31),
    (24.0, 212, 87, 27),
    (30.0, 188, 27, 27),
    (36.0, 135, 11, 54),
)
#: The white paper through it, a printed look; still saturated.
OVERVIEW_TEMP_ALPHA = 0.7
#: The chart is printed on white paper, by day and by night (the owner,
#: 2026-12-13): the layers are see-through over it and over each other, the
#: coasts and borders dark grey on top.
OVERVIEW_PAPER = "#ffffff"
#: The clouds over the temperature: white from 1/8, grey-white from 5/8 and
#: at 8/8, each edge clear. Grey-white, not grey: a darker veil over yellow
#: and green turns them to olive mud; a pale one only pales them, which reads
#: as cloud. Overcast is thinner than broken cloud, as the owner set it
#: (2026-12-26).
OVERVIEW_CLOUD_EDGES = (6.25, 56.25, 93.75, 101.0)
OVERVIEW_CLOUD_BANDS: Tuple[Band, ...] = ((255, 255, 255, 0.66), (226, 229, 234, 0.82), (214, 218, 225, 0.6))
#: Rain and snow over the clouds, a little see-through too.
OVERVIEW_RAIN_ALPHA, OVERVIEW_SNOW_ALPHA = 0.88, 0.85
#: The lightest rain stronger than on the other maps: here it lies on cloud
#: and has to stand out from the blues of the temperature.
OVERVIEW_RAIN_BANDS: Tuple[Band, ...] = ((122, 193, 255, 0.92), *RAIN_BANDS[1:])
#: Without the model's own snowfall, the phase from the 2 m temperature:
#: all snow at or below the first, all rain at or above the second, mixed
#: between. Over land rain and snow are about equally likely at 1 to 2 °C
#: (Dai 2008, Geophys. Res. Lett. 35, L12802); the middle here is 1.5 °C.
SNOW_ALL_C, RAIN_ALL_C = 0.5, 2.5

# How the highs and lows are found (pressure_centres):
#: the pressure is smoothed over this many km first, so a single noisy cell
#: (or a wiggle over the Alps) cannot be a centre;
CENTRE_SMOOTH_KM = 60.0
#: a centre is the highest (lowest) point within this distance;
CENTRE_RADIUS_KM = 400.0
#: and stands this far above (below) the mean pressure on a ring at that
#: distance -- half the isobar spacing: a real system, not a flat patch;
CENTRE_PROMINENCE_HPA = 2.0
#: not this close to the edge of the map or the model's domain, where the
#: lowest point may only be where the map stops;
CENTRE_EDGE_KM = 120.0
#: at most this many highs and this many lows, the most prominent.
CENTRE_MOST = 3


def _cell_km(bbox: Sequence[float], ny: int, nx: int) -> Tuple[float, float]:
    """km between grid points down (north-south) and across (west-east)."""
    south, west, north, east = bbox
    down = (north - south) / max(1, ny - 1) * 111.2
    across = (east - west) / max(1, nx - 1) * 111.2 * math.cos(math.radians((south + north) / 2))
    return max(down, 0.05), max(across, 0.05)


def regrid(values: np.ndarray, ny: int, nx: int) -> np.ndarray:
    """The field on ny by nx points over the same box (corner points stay on
    the corners), bilinear. Blurred first where it gets coarser, so a shower
    between two new points is spread over them, not lost or doubled."""
    old_y, old_x = values.shape
    if (old_y, old_x) == (ny, nx):
        return values
    step_y, step_x = (old_y - 1) / max(1, ny - 1), (old_x - 1) / max(1, nx - 1)
    if max(step_y, step_x) > 1.3:
        values = blur(values.astype(np.float64), step_y / 2, step_x / 2)
    rows, cols = np.linspace(0, old_y - 1, ny), np.linspace(0, old_x - 1, nx)
    r0 = np.clip(np.floor(rows).astype(int), 0, old_y - 2)
    c0 = np.clip(np.floor(cols).astype(int), 0, old_x - 2)
    fr, fc = (rows - r0)[:, None], (cols - c0)[None, :]
    top = values[r0][:, c0] * (1 - fc) + values[r0][:, c0 + 1] * fc
    bottom = values[r0 + 1][:, c0] * (1 - fc) + values[r0 + 1][:, c0 + 1] * fc
    return top * (1 - fr) + bottom * fr


def smooth_km(values: np.ndarray, bbox: Sequence[float], km: float) -> np.ndarray:
    """The field smoothed over ``km``, blank where the model's edge is near
    (as _line_field: one-sided smoothing would draw the edge itself)."""
    down, across = _cell_km(bbox, *values.shape)
    finite = np.isfinite(values)
    smooth = blur(values.astype(np.float64), km / down, km / across)
    return np.where(blur(finite.astype(np.float64), km / down, km / across) > 0.985, smooth, np.nan)


def snow_part(arrays: Dict[str, np.ndarray], precip: np.ndarray, step_h: float) -> Tuple[np.ndarray, str]:
    """How much of the precipitation (mm/h) falls as snow (mm/h of water),
    and by which rule:

    1. "model": the model's own snowfall (snowfall_water_equivalent);
    2. "model rain": the model's liquid part, the rest is snow (the Met
       Office models have rain but no snowfall);
    3. "2 m temperature": neither -- snow at or below SNOW_ALL_C, rain at or
       above RAIN_ALL_C, mixed between."""
    if "snowfall_water_equivalent" in arrays:
        snow, rule = arrays["snowfall_water_equivalent"] / step_h, "model"
    elif "rain" in arrays:
        snow, rule = precip - arrays["rain"] / step_h, "model rain"
    else:
        share = np.clip((RAIN_ALL_C - arrays["temperature_2m"]) / (RAIN_ALL_C - SNOW_ALL_C), 0.0, 1.0)
        snow, rule = precip * share, "2 m temperature"
    return np.clip(np.nan_to_num(snow, nan=0.0), 0.0, np.nan_to_num(precip, nan=0.0)), rule


def overview_layers(arrays: Dict[str, np.ndarray], step_h: float, bbox: Sequence[float]) -> Tuple[Dict[str, np.ndarray], str]:
    """The overview's layers on one grid, and the snow rule used. The fields
    may come from datasets on different grids (GFS: the surface at 0.13°,
    the 500 hPa at 0.25°): all go onto the finest, capped at OVERVIEW_CELLS."""
    finest = max((a.shape for a in arrays.values()), key=lambda shape: shape[0] * shape[1])
    shrink = min(1.0, (OVERVIEW_CELLS - 1) / max(1, max(finest) - 1))
    ny, nx = (max(8, int(round((n - 1) * shrink)) + 1) for n in finest)
    on = {name: regrid(np.asarray(a, dtype=np.float64), ny, nx) for name, a in arrays.items()}
    precip = np.clip(on["precipitation"] / step_h, 0.0, None)
    snow, rule = snow_part(on, precip, step_h)
    layers = {"t2m": on["temperature_2m"]}
    layers.update({
        "cloud": np.clip(on["cloud_cover"], 0.0, 100.0),
        "precip": precip,
        "snow": snow,
        "pmsl": smooth_km(on["pressure_msl"], bbox, OVERVIEW_PMSL_SMOOTH_KM),
        "z500": smooth_km(on["geopotential_height_500hPa"] / 10.0, bbox, OVERVIEW_Z500_SMOOTH_KM),
    })
    return layers, rule


def _sliding(values: np.ndarray, radius: int, axis: int, pick) -> np.ndarray:
    """``pick`` (np.fmax or np.fmin) of every cell and its ``radius``
    neighbours either side along one axis. NaN never wins."""
    out = values.copy()
    for k in range(1, min(radius, values.shape[axis] - 1) + 1):
        ahead = [slice(None), slice(None)]
        behind = [slice(None), slice(None)]
        ahead[axis], behind[axis] = slice(k, None), slice(None, -k)
        out[tuple(behind)] = pick(out[tuple(behind)], values[tuple(ahead)])
        out[tuple(ahead)] = pick(out[tuple(ahead)], values[tuple(behind)])
    return out


def pressure_centres(pmsl: np.ndarray, bbox: Sequence[float], most: int = CENTRE_MOST) -> List[Dict[str, Any]]:
    """The highs and lows of the sea-level pressure, as a chart names them.

    How (the constants above):
      1. Smooth the pressure over CENTRE_SMOOTH_KM, so noise cannot win.
      2. A high is a point that is the highest within CENTRE_RADIUS_KM (a
         sliding maximum over that window equals the point itself); a low
         the same with the minimum.
      3. Not near an edge: within CENTRE_EDGE_KM of the map's edge or of a
         gap the extreme may lie beyond, where nobody can see it.
      4. It must stand out: its pressure against the mean of 16 points on a
         ring CENTRE_RADIUS_KM around it, at least CENTRE_PROMINENCE_HPA.
         A broad flat area has many "highest points" and none stands out.
      5. The most prominent first, at most ``most`` of each, never two of a
         kind within CENTRE_RADIUS_KM of each other.
    The number under the letter is the central pressure of the unsmoothed
    field near the point, as the analyst writes it, rounded to whole hPa."""
    ny, nx = pmsl.shape
    south, west, north, east = bbox
    down, across = _cell_km(bbox, ny, nx)
    smooth = blur(pmsl.astype(np.float64), CENTRE_SMOOTH_KM / down, CENTRE_SMOOTH_KM / across)
    finite = np.isfinite(smooth)
    if not finite.any():
        return []
    reach_y, reach_x = max(1, round(CENTRE_RADIUS_KM / down)), max(1, round(CENTRE_RADIUS_KM / across))
    edge_y, edge_x = max(1, round(CENTRE_EDGE_KM / down)), max(1, round(CENTRE_EDGE_KM / across))
    inner = np.zeros((ny, nx), dtype=bool)
    inner[edge_y : ny - edge_y, edge_x : nx - edge_x] = True
    near_gap = _sliding(_sliding(finite.astype(np.float64), edge_y, 0, np.fmin), edge_x, 1, np.fmin) < 0.5
    inner &= finite & ~near_gap
    ring = [
        (int(round(math.sin(a) * reach_y)), int(round(math.cos(a) * reach_x)))
        for a in np.linspace(0.0, 2.0 * math.pi, 16, endpoint=False)
    ]
    # The raw centre is looked for within the smoothing's own reach.
    look_y, look_x = max(1, round(CENTRE_SMOOTH_KM / down)), max(1, round(CENTRE_SMOOTH_KM / across))
    found: List[Dict[str, Any]] = []
    for letter, pick, sign in (("H", np.fmax, 1.0), ("L", np.fmin, -1.0)):
        extreme = _sliding(_sliding(smooth, reach_y, 0, pick), reach_x, 1, pick)
        candidates = []
        for r, c in zip(*np.nonzero(inner & (smooth == extreme))):
            around = [smooth[r + dy, c + dx] for dy, dx in ring
                      if 0 <= r + dy < ny and 0 <= c + dx < nx and finite[r + dy, c + dx]]
            if len(around) < 8:  # most of the ring off the map: cannot tell
                continue
            prominence = sign * (smooth[r, c] - float(np.mean(around)))
            if prominence >= CENTRE_PROMINENCE_HPA:
                candidates.append((prominence, int(r), int(c)))
        kept: List[Tuple[float, int, int]] = []
        for prominence, r, c in sorted(candidates, reverse=True):
            if any(((r - r2) * down) ** 2 + ((c - c2) * across) ** 2 < CENTRE_RADIUS_KM ** 2 for _, r2, c2 in kept):
                continue
            kept.append((prominence, r, c))
            if len(kept) == most:
                break
        for prominence, r, c in kept:
            window = pmsl[max(0, r - look_y) : r + look_y + 1, max(0, c - look_x) : c + look_x + 1]
            central = np.nanmax(window) if letter == "H" else np.nanmin(window)
            found.append({
                "type": letter,
                "lat": round(north - r / max(1, ny - 1) * (north - south), 3),
                "lon": round(west + c / max(1, nx - 1) * (east - west), 3),
                "hpa": int(round(float(central))),
                "prominence": round(prominence, 1),
            })
    return found


def overview_temperature_bands() -> Tuple[Band, ...]:
    """The temperature ramp in OVERVIEW_TEMP_EDGES' steps, each its middle's colour."""
    at = [c[0] for c in OVERVIEW_TEMP_COLOURS]
    middles = [(a + b) / 2 for a, b in zip(OVERVIEW_TEMP_EDGES, OVERVIEW_TEMP_EDGES[1:])]
    channels = [np.interp(middles, at, [c[k] for c in OVERVIEW_TEMP_COLOURS]) for k in (1, 2, 3)]
    return tuple((int(round(r)), int(round(g)), int(round(b)), OVERVIEW_TEMP_ALPHA) for r, g, b in zip(*channels))


def _overview_paint() -> Dict[str, Any]:
    """How the page paints the overview, bottom to top: temperature, clouds,
    rain and snow, each a band set (fieldlayer.js steppedPainter)."""
    def see_through(bands: Sequence[Band], most: float) -> Tuple[Band, ...]:
        return tuple((*b[:3], min(b[3], most)) for b in bands)

    return {
        "type": "overview",
        "paper": OVERVIEW_PAPER,
        "temperature": {"layer": "t2m", **band_paint(OVERVIEW_TEMP_EDGES, overview_temperature_bands(), clear_below=False)},
        "clouds": {"layer": "cloud", **band_paint(OVERVIEW_CLOUD_EDGES, OVERVIEW_CLOUD_BANDS)},
        "precip": {
            "layer": "precip", "snow": "snow",
            "rain": band_paint(precip_edges(RAIN_EDGES), see_through(OVERVIEW_RAIN_BANDS, OVERVIEW_RAIN_ALPHA)),
            "snow_bands": band_paint(precip_edges(SNOW_EDGES), see_through(SNOW_BANDS, OVERVIEW_SNOW_ALPHA)),
        },
    }


#: The overview's two sets of lines (fieldlayer.js drawIsolines), both
#: solid: the isobars thin and white with a hairline dark rim (so they read
#: on pale colours too), every one labelled along the line; the 500 hPa
#: height lines dark brown and thicker, so the two never mix.
OVERVIEW_LINES = (
    {"layer": "pmsl", "levels": list(_steps(920.0, 1064.0, 4.0)), "label_every": 1, "label_cell": 260,
     "ink": "#ffffff", "halo": "rgba(20, 26, 36, 0.72)", "halo_width": 1.2, "width": 1.2, "dash": None,
     "text": "#ffffff", "text_halo": "rgba(16, 20, 28, 0.85)"},
    {"layer": "z500", "levels": list(_steps(468.0, 604.0, 4.0)), "label_every": 2, "label_cell": 360,
     "ink": "#3e322e", "halo": None, "width": 1.6, "dash": None,
     "text": "#3e322e", "text_halo": "rgba(255, 255, 255, 0.9)"},
)
#: Highs dark blue, lows red: the convention of the US Weather Prediction
#: Center's surface analyses and of most television charts. German charts
#: write T (Tief) for a low: the page does for a reader in German.
CENTRE_COLOURS = {"H": "#1d3f8f", "L": "#c62828"}
#: The letters' size on the page, px.
CENTRE_SIZE = 26


def _overview_png(layers: Dict[str, np.ndarray], centres: List[Dict[str, Any]], bbox: Sequence[float],
                  width: int, height: int, contours: bool) -> Image.Image:
    """The overview as a picture: what fieldlayer.js paints, in numpy, the
    isobars and centres on top (the height lines are the page's)."""
    def sized(name: str) -> np.ndarray:
        return icon.resize_field(layers[name], width, height)

    canvas = np.zeros((height, width, 4))
    canvas[...] = (255.0, 255.0, 255.0, 1.0)  # the white paper
    # Colder than the scale: its first colour, not nothing.
    t = np.maximum(sized("t2m"), OVERVIEW_TEMP_EDGES[0])
    canvas = _over(canvas, *stepped(t, OVERVIEW_TEMP_EDGES, overview_temperature_bands()))
    canvas = _over(canvas, *stepped(sized("cloud"), OVERVIEW_CLOUD_EDGES, OVERVIEW_CLOUD_BANDS))
    rate = np.clip(np.nan_to_num(sized("precip"), nan=0.0), 0.0, None)
    snow = sized("snow")
    rgb, alpha = _precip_rgba(rate, snow, OVERVIEW_RAIN_BANDS)
    snowy = (np.nan_to_num(snow) >= 0.5 * rate) & (np.nan_to_num(snow) > 0)
    canvas = _over(canvas, rgb, np.minimum(alpha, np.where(snowy, OVERVIEW_SNOW_ALPHA, OVERVIEW_RAIN_ALPHA)))
    image = _to_image(canvas)
    if contours:
        draw_contours(image, sized("pmsl"), KINDS["overview"].contours, 1, km_per_px=_km_per_px(bbox, width))
        draw = ImageDraw.Draw(image)
        south, west, north, east = bbox
        for centre in centres:
            x = (centre["lon"] - west) / (east - west) * width
            y = (north - centre["lat"]) / (north - south) * height
            ink = CENTRE_COLOURS[centre["type"]]
            draw.text((x, y), centre["type"], font=_font(24), fill=ink, anchor="mm", stroke_width=3, stroke_fill="white")
            draw.text((x, y + 19), str(centre["hpa"]), font=_font(12), fill=ink, anchor="mm", stroke_width=2, stroke_fill="white")
    return image


def render(
    model: Model,
    kind_key: str,
    valid: datetime,
    bbox: Sequence[float],
    width: int = 720,
    contours: bool = True,
    unit_f: bool = False,
) -> Dict[str, Any]:
    """``{"png", "run", "valid", "min", "max", "ms", "read_kb"}`` for one map."""
    started = time.monotonic()
    read_before = spatial.thread_bytes()
    kind = KINDS[kind_key]
    got = fields(model, kind_key, valid, bbox)
    arrays, option, step_h = got["arrays"], got["option"], got["step_h"]
    first = arrays[option[0]]
    height = max(1, round(width * first.shape[0] / first.shape[1]))
    scale = None

    if kind_key == "clouds":
        # The smooth veil with the rain on top (2026-12-13), as the page paints it.
        image = _clouds_png(arrays["cloud_cover"], arrays["precipitation"] / step_h, width, height)
        scale = arrays["cloud_cover"]
    elif kind_key == "overview":
        layers, _rule = overview_layers(arrays, step_h, bbox)
        image = _overview_png(layers, pressure_centres(layers["pmsl"], bbox), bbox, width, height, contours)
        scale = layers["pmsl"]
    elif kind_key == "layers":
        image = _layers(arrays, width, height)
        scale = np.fmax(np.fmax(arrays["cloud_cover_low"], arrays["cloud_cover_mid"]), arrays["cloud_cover_high"])
    else:
        values, u, v = derive(kind_key, arrays, option, step_h)
        image, smooth = _banded(values, kind, width, height)
        if contours and kind.contours:
            line_field = smooth
            if kind.lines_from:
                line_field = icon.resize_field(arrays[kind.lines_from], width, height)
            draw_contours(
                image, line_field, kind.contours, kind.label_every,
                unit_f=unit_f and kind_key in ("temperature", "feels", "dewpoint"),
                emphasise=0.0 if kind_key in ("temperature", "feels") else None,
                km_per_px=_km_per_px(bbox, width),
            )
        if u is not None:
            icon._draw_arrows(image, u, v)
        scale = values

    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    finite = np.isfinite(scale) if scale is not None else None
    return {
        "png": buffer.getvalue(),
        "run": got["run"],
        "valid": valid,
        "min": float(np.nanmin(scale)) if finite is not None and finite.any() else None,
        "max": float(np.nanmax(scale)) if finite is not None and finite.any() else None,
        "ms": round((time.monotonic() - started) * 1000),
        "read_kb": round((spatial.thread_bytes() - read_before) / 1024, 1),
    }


def parse_time(text: str) -> datetime:
    """``2026-11-25T0600`` (the maps' own short form) or ISO."""
    text = text.strip().replace("Z", "")
    for pattern in ("%Y-%m-%dT%H%M", "%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S", "%Y%m%d%H"):
        try:
            return datetime.strptime(text[:19], pattern).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    raise ValueError(f"not a time: {text}")


def time_key(when: datetime) -> str:
    return when.strftime("%Y-%m-%dT%H%M")


# ---------------------------------------------------------------- the page


def describe(
    level: str, bbox: Sequence[float], place: Optional[Tuple[float, float]] = None, country: str = "",
) -> Dict[str, Any]:
    """What the map card needs: the models with their hours and kinds, and a
    key per kind. ``place`` is what the map is about (the con), the middle of
    the box unless given: a model whose domain misses it is left out."""
    view = visible(level)
    lat, lon = place or ((bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2)
    models = []
    for model_id in view["models"]:
        try:
            model = get_model(model_id)
        except CatalogueError:
            continue
        if not model.covers(lat, lon)[0]:
            continue
        entry: Dict[str, Any] = {
            "id": model.id,
            "name": model.name,
            "short": short_name(model),
            "origin": model.origin,
            "grid_km": model.grid_km,
            # The maps come from Open-Meteo's files, also where the forecast
            # reads DWD's own (spatial.py): credit that way.
            "attribution": model.fallback_attribution or model.attribution,
            "note": model.maps_note,
        }
        try:
            kinds = kinds_of(model)
            stamp = times_of(model)
            entry["run"] = stamp["run"].isoformat()
            entry["times"] = [time_key(t) for t in stamp["times"]]
            entry["covers"] = _covers_box(model, bbox)
            # A weather chart from a model that reaches only part of its wider
            # box would be a hole with a picture in it: not offered.
            entry["kinds"] = [
                k for k in view["kinds"]
                if k in kinds and (KINDS[k].wide == 1.0 or _covers_box(model, widen(bbox, KINDS[k].wide)) == "full")
            ]
        except Exception as exc:  # noqa: BLE001 - one model down, the others still show
            # The reason stays in the log: this payload is public.
            logger.warning("Maps: %s unavailable: %s", model.id, exc)
            entry["error"] = "unavailable"
            entry["kinds"] = []
            entry["times"] = []
        models.append(entry)
    return {
        "bbox": {"min_lat": bbox[0], "min_lon": bbox[1], "max_lat": bbox[2], "max_lon": bbox[3]},
        "place": {"latitude": lat, "longitude": lon},
        "models": models,
        "catalogue": _catalogue_view(view, lat, lon),
        "all_kinds": [k for k in sorted(KINDS, key=_order) if KINDS[k].group != "pollen" or k in view["kinds"]],
        "kind_groups": {k: KINDS[k].group for k in KINDS},
        "default_model": _opening_model(view["default_model"], models, lat, lon, country),
        "kinds": {
            k: {**_with_box(k, bbox), **({"desk_only": True} if level == "desk" and view["states"].get(k) == "desk" else {})}
            for k in view["kinds"]
        },
        "order": sorted(view["kinds"], key=_order),
        "contours": view["contours"],
        "radar": view["radar"],
        # DWD's pollen covers Germany only: elsewhere there is no layer to offer.
        "pollen_on": bool(view["pollen"]) and dwd_pollen.covers_place(lat, lon),
    }


def describe_off(level: str, bbox: Sequence[float], place: Optional[Tuple[float, float]] = None) -> Dict[str, Any]:
    """``describe`` in the admin's low spec mode (app/switches.py): the same
    shape, no models and nothing fetched (``describe`` asks every model for
    its run). The radar keeps its own switch: its pictures come from DWD or
    NOAA to the browser."""
    view = visible(level)
    lat, lon = place or ((bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2)
    return {
        "bbox": {"min_lat": bbox[0], "min_lon": bbox[1], "max_lat": bbox[2], "max_lon": bbox[3]},
        "place": {"latitude": lat, "longitude": lon},
        "models": [],
        "catalogue": [],
        "all_kinds": [],
        "kind_groups": {},
        "default_model": "",
        "kinds": {},
        "order": [],
        "contours": view["contours"],
        "radar": view["radar"],
        "pollen_on": False,
        "low_spec": True,
    }


#: Short names for the picker (2026-12-04): what a chart reader calls them.
SHORT_NAMES = {
    "icon_d2": "ICON-D2", "icon_eu": "ICON-EU", "icon_global": "ICON", "ecmwf_ifs": "IFS", "ecmwf_aifs": "AIFS",
    "gfs": "GFS", "arpege_europe": "ARPEGE-EU", "arpege_world": "ARPEGE", "arome_france": "AROME",
    "arome_france_hd": "AROME-HD", "ukmo_global": "UKMO", "ukmo_ukv": "UKV", "cams_europe": "CAMS",
}


def short_name(model: Model) -> str:
    return SHORT_NAMES.get(model.id) or model.name


def _catalogue_view(view: Dict[str, Any], lat: float, lon: float) -> List[Dict[str, Any]]:
    """Every map model that reaches the place, offered here or not
    (2026-12-04): the picker greys out the ones the admin has not switched on.
    Air-quality models (pollen) only when offered: they have no weather maps."""
    out = []
    for model in map_models():
        offered = model.id in view["models"]
        if model.id in EXTRA_MODELS and not offered or not model.covers(lat, lon)[0]:
            continue
        out.append({
            "id": model.id,
            "short": short_name(model),
            "name": model.name,
            "origin": model.origin,
            "grid_km": model.grid_km,
            "offered": offered,
            "why": "" if offered else "not_offered",
        })
    return out


def _with_box(key: str, bbox: Sequence[float]) -> Dict[str, Any]:
    """A kind's key, plus its own box where it is drawn wider than the event's."""
    out = legend(key)
    wide = KINDS[key].wide
    if wide != 1.0:
        s, w, n, e = widen(bbox, wide)
        out["bbox"] = {"min_lat": s, "min_lon": w, "max_lat": n, "max_lon": e}
    return out


#: Ground a map needs on every side of the event, in degrees, to open well:
#: static/mapfence.js holds the view inside the model's data, so an event near
#: a model's edge sits at the side of its map.
ROOM_LAT, ROOM_LON = 0.5, 1.0


def _has_room(model: Model, lat: float, lon: float) -> bool:
    return all(
        model.covers(lat + north * ROOM_LAT, lon + east * ROOM_LON)[0]
        for north in (-1, 0, 1) for east in (-1, 0, 1)
    )


def _opening_model(wanted: str, offered: Sequence[Dict[str, Any]], lat: float, lon: float, country: str = "") -> str:
    """The model an event's maps open with: the one the admin chose, else the
    first of the region's chain (app/providers/regions.toml) on offer. One
    that ends right beside the event is passed over (ICON-D2 stops just east
    of Sopot, 2026-12-26); it stays in the picker."""
    usable = {e["id"]: get_model(e["id"]) for e in offered if e["kinds"] and e["id"] not in EXTRA_MODELS}
    roomy = [m for m in usable.values() if _has_room(m, lat, lon)]
    best = [wanted] + [link.model for link in recommend.automatic(lat, lon, country).forecast]
    for model_id in best:
        if any(m.id == model_id for m in roomy):
            return model_id
    if roomy:
        return min(roomy, key=lambda m: m.grid_km or 99).id
    return next(iter(usable), "")


def _covers_box(model: Model, bbox: Sequence[float]) -> str:
    south, west, north, east = bbox
    points = [(south + (north - south) * i / 4, west + (east - west) * j / 4) for i in range(5) for j in range(5)]
    inside = sum(1 for lat, lon in points if model.covers(lat, lon)[0])
    return "full" if inside == len(points) else "part" if inside else "none"


# ---------------------------------------------------------------- the cost

#: Measured 2026-11-25 (see docs/areas/sources.md): what one forecast hour of
#: one model costs to open (the file's index and directory) and per field per
#: 1,000 cells of the box, in kB.
OPEN_KB = 110.0
FIELD_KB_PER_1000_CELLS = 2.2
#: Where a kind reads more fields than its first option names: the
#: overview reads the snow (or rain) share besides its five.
FIELDS_PER_KIND = {"clouds": 2, "wind": 2, "overview": 6}


def field_weight(key: str) -> float:
    """What one map of a kind reads, in fields over the event's box: the
    fields it needs, times the area of its box (weather charts are wider)."""
    kind = KINDS[key]
    count = FIELDS_PER_KIND.get(key) or len(kind.needs[0])
    return round(count * kind.wide ** 2, 2)


def cost(model: Model, bbox: Sequence[float], kinds: Sequence[str]) -> Dict[str, Any]:
    """MB a day if every map of these kinds is looked at once per run."""
    south, west, north, east = bbox
    step = (model.grid_km or 10) / 111.2
    cells = max(64, ((north - south) / step + 1) * ((east - west) / step + 1))
    # Whole 32 by 32 chunks are read: a small box still costs a chunk.
    chunks = math.ceil((north - south) / step / 32 + 1) * math.ceil((east - west) / step / 32 + 1)
    cells = max(cells, chunks * 1024 * 0.6)
    fields_count = sum(field_weight(k) for k in kinds)
    per_hour_kb = (OPEN_KB if kinds else 0) + fields_count * FIELD_KB_PER_1000_CELLS * cells / 1000
    hours = HOURS_AHEAD + 1
    runs = 24 / max(1, model.update_h)
    return {
        "per_hour_kb": round(per_hour_kb, 1),
        "per_run_mb": round(per_hour_kb * hours / 1000, 1),
        "per_day_mb": round(per_hour_kb * hours * runs / 1000, 1),
        "cells": int(cells),
        # The parts, so the admin page can add up a choice not saved yet.
        "open_kb": OPEN_KB,
        "field_kb": round(FIELD_KB_PER_1000_CELLS * cells / 1000, 2),
        "hours": hours,
        "runs_per_day": round(runs, 2),
    }


# ---------------------------------------------------------------- serving

#: Half the box's height in degrees of latitude, and its width for every
#: unit of height. Was 1.6 and 2.3 (the ICON card's strip, about 355 by 815
#: km): on a big screen that was a thin band, cut off above and below
#: (the user, 2026-11-28). Now about 670 by 1,130 km, the shape of a wide
#: screen, so the map fills it.
SPAN_DEG = 3.0
ASPECT = 1.7
MAX_WIDTH = 900


def place_for(event_slug: Optional[str] = None) -> Tuple[float, float]:
    """An event of the catalogue, else the venue, else the site's place."""
    from app.cons import events, instance  # noqa: PLC0415

    lat, lon = settings.location.latitude, settings.location.longitude
    if event_slug:
        found = events.get(event_slug)
        if found is None:
            raise LookupError("No such event")
        lat, lon = found.latitude, found.longitude
    else:
        place = instance.venue()
        if place:
            lat, lon = place["latitude"], place["longitude"]
    return lat, lon


def country_of(event_slug: Optional[str]) -> str:
    from app.cons import events  # noqa: PLC0415

    found = events.get(event_slug) if event_slug else None
    return found.country if found else ""


def bbox_for(event_slug: Optional[str] = None) -> Tuple[float, float, float, float]:
    """The box around ``place_for``. Never free coordinates: every distinct
    box is a render of its own."""
    return box_around(*place_for(event_slug))


def box_around(lat: float, lon: float) -> Tuple[float, float, float, float]:
    """SPAN_DEG above and below, ASPECT times as wide on the map, for a
    place anywhere on earth (2026-11-28): the longitudes widened by the place's
    own latitude (radar.bbox_around assumes Hamburg's), and the box kept on
    the globe."""
    half_lon = SPAN_DEG * ASPECT / max(0.2, math.cos(math.radians(lat)))
    return on_globe((lat - SPAN_DEG, lon - half_lon, lat + SPAN_DEG, lon + half_lon))


def on_globe(bbox: Sequence[float]) -> Tuple[float, float, float, float]:
    """Moved, not cut, so it stays within 85 degrees of latitude (as far as a
    Web Mercator map goes) and does not cross the date line."""
    south, west, north, east = bbox
    if north - south >= 170:
        south, north = -85.0, 85.0
    elif south < -85:
        south, north = -85.0, north + (-85 - south)
    elif north > 85:
        south, north = south - (north - 85), 85.0
    if east - west >= 360:
        west, east = -180.0, 180.0
    elif west < -180:
        west, east = -180.0, east + (-180 - west)
    elif east > 180:
        west, east = west - (east - 180), 180.0
    return (round(south, 4), round(west, 4), round(north, 4), round(east, 4))


def image(
    model_id: str,
    kind_key: str,
    when_text: str,
    bbox: Sequence[float],
    *,
    width: int = 720,
    contours: bool = True,
    unit_f: bool = False,
    level: str = "public",
    prefetch_next: bool = True,
) -> Dict[str, Any]:
    """One map for an audience: "public", "desk" (the furcasters) or "admin"
    (any model with maps, to try them out). LookupError: not offered to them;
    ValueError: a bad time; SpatialError: no data."""
    if kind_key not in KINDS:
        raise LookupError("No such map")
    try:
        model = get_model(model_id)
    except CatalogueError:
        raise LookupError("No such model") from None
    if not model.maps:
        raise LookupError(f"{model.name} has no maps")
    if level != "admin":
        view = visible(level)
        if model_id not in view["models"] or kind_key not in view["kinds"]:
            raise LookupError("This map is not offered here")
    bbox = widen(bbox, KINDS[kind_key].wide)
    when = parse_time(when_text) if when_text else None
    if when is None:
        times = times_of(model)["times"]
        if not times:
            raise spatial.SpatialError(f"{model.name}: no forecast hours")
        when = times[0]
    result = render(model, kind_key, when, bbox, width=min(MAX_WIDTH, max(100, width)), contours=contours, unit_f=unit_f)
    if prefetch_next:
        prefetch(model, kind_key, when, bbox)
    return result


# ---------------------------------------------------------------- the field as data (2026-11-28)
#
# The PNG is the field drawn once at 720 pixels: zoom in and it goes soft,
# its lines go thick, its arrows stay where they were. Here the page gets the
# numbers instead and paints them itself for whatever is on screen (static/
# fieldlayer.js): sharp at any zoom, finer contours and more arrows the closer
# you look, and the value under the pointer. It is smaller too: a few
# thousand cells at two bytes, against a PNG of the whole picture.
#
# Body: b"FWF1", the header's length (uint32, little-endian), the header as
# JSON padded to four bytes, then each layer as _encode_layer has it (north
# row first, west to east), one after the other, their sizes in the header.

FIELD_MAGIC = b"FWF1"


def _rgba_list(ramp: str, position: float, alpha: int) -> List[int]:
    lut = icon.ramp_lookup(RAMPS[ramp])
    r, g, b = (int(c) for c in lut[int(position * 255)])
    return [r, g, b, int(alpha)]


def _paint(kind_key: str) -> Dict[str, Any]:
    """How the page colours a kind: the same steps and shades as the PNG."""
    kind = KINDS[kind_key]
    if kind_key == "clouds":
        # Four steps (FEW, SCT, BKN, OVC) with the rain's steps on top
        # (2026-12-13); grey by day, white by night (CLOUD_BANDS).
        return {
            "type": "clouds",
            "cloud": {"night": band_paint(CLOUD_EDGES, CLOUD_BANDS["night"]), "day": band_paint(CLOUD_EDGES, CLOUD_BANDS["day"])},
            # The value under the pointer still says eighths.
            "okta_step": float(icon.STEPS["clouds"]),
            "rain": band_paint(precip_edges(RAIN_EDGES), RAIN_BANDS),
        }
    if kind_key == "layers":
        names = {"cloud_cover_high": "high", "cloud_cover_mid": "mid", "cloud_cover_low": "low"}
        return {
            "type": "layers",
            # Each layer in two steps, some and much (2026-12-13).
            "layers": [
                {"layer": names[name], **band_paint(LAYER_EDGES, ((*rgb, 0.6 * most), (*rgb, most)))}
                for name, rgb, most in LAYER_INKS
            ],
        }
    if kind_key == "overview":
        return _overview_paint()
    count = len(kind.bands) - 1
    lut = icon.ramp_lookup(RAMPS[kind.ramp])
    return {
        "type": "bands",
        "edges": [between_stored(e, kind.stored_step) for e in kind.bands],
        "colors": [[*(int(c) for c in lut[int((i + 0.5) / count * 255)]), kind.opacity] for i in range(count)],
        "clear_below": kind.clear_below,
        "clear_above": kind.clear_above,
    }


def between_stored(edge: float, step: float) -> float:
    """The edge moved to midway between the stored values on either side of
    it: the last one under the key's number and the first one at or above it.
    Rain in 0.1 mm: "from 0.1" is painted from 0.05, between 0 and 0.1. Snow
    in 0.07 cm: "from 0.1" from 0.105, between 0.07 and 0.14. Values are on
    the same side as before; only no plateau of equal values sits on an edge.
    (Coarser steps of 3 hours store a third of these: the midpoints stay
    midpoints.)"""
    if not step:
        return float(edge)
    return round((math.ceil(edge / step - 1e-9) - 0.5) * step, 6)


def precip_edges(edges: Sequence[float]) -> Tuple[float, ...]:
    """Rain or snow edges as painted: midway between the models' 0.1 mm steps."""
    return tuple(between_stored(e, PRECIP_STORED_MM) for e in edges)


def _nice_step(span: float) -> float:
    """About a 500th of the span, as 1, 2 or 5 times a power of ten: a
    twentieth of a degree, a tenth of a hectopascal. Finer than any band or line,
    and coarse enough for the noise below it not to cost bytes."""
    raw = max(span / 500.0, 1e-4)
    power = 10 ** math.floor(math.log10(raw))
    for factor in (1, 2, 5, 10):
        if raw <= factor * power:
            return factor * power
    return 10 * power


def _encode_layer(values: np.ndarray, for_lines: bool = False) -> Tuple[bytes, Dict[str, Any]]:
    """One layer as compressible bytes: whole steps of _nice_step, each cell
    as its difference from the one to its west (the first column from the one
    to its north), the differences as 16-bit numbers split into a plane of low
    bytes and a plane of high bytes -- the high plane is nearly all 0 and 255,
    which gzip all but deletes. Gaps: a bit mask in front, west-to-east.

    A layer the lines are traced from (``for_lines``) is stored ten times
    finer and half a step off the round numbers (2026-12-13): stored in
    0.1 gpdm, the flat bottom of a low was a terrace exactly at 516, and the
    516 line ran around the terrace's edge in straight pieces."""
    finite = np.isfinite(values)
    ny, nx = values.shape
    if not finite.any():
        mask = np.packbits(np.zeros(values.size, dtype=bool), bitorder="little").tobytes()
        flat = np.zeros(values.size, dtype=np.uint8).tobytes()
        return mask + flat + flat, {"lo": 0.0, "step": 1.0, "mask": True}
    lo, hi = float(np.nanmin(values)), float(np.nanmax(values))
    step = _nice_step(hi - lo) / (10 if for_lines else 1)
    lo = math.floor(lo / step) * step - (step / 2 if for_lines else 0.0)
    q = np.rint((np.where(finite, values, np.nan) - lo) / step)
    # A gap repeats the value before it, so it costs nothing and the
    # differences around it stay small; the mask says it is a gap.
    if not finite.all():
        filled = q.copy()
        for row in range(ny):
            line = filled[row]
            ok = np.isfinite(line)
            if not ok.any():
                line[:] = 0
                continue
            index = np.where(ok, np.arange(nx), 0)
            np.maximum.accumulate(index, out=index)
            line[:] = line[index]
            first = int(np.argmax(ok))
            line[:first] = line[first]
        q = filled
    q = q.astype(np.int64)
    delta = np.empty_like(q)
    delta[:, 1:] = q[:, 1:] - q[:, :-1]
    delta[1:, 0] = q[1:, 0] - q[:-1, 0]
    delta[0, 0] = q[0, 0]
    wrapped = (delta % 65536).astype("<u2").ravel()
    planes = (wrapped & 0xFF).astype(np.uint8).tobytes() + (wrapped >> 8).astype(np.uint8).tobytes()
    meta: Dict[str, Any] = {"lo": round(lo, 6), "step": step}
    if not finite.all():
        meta["mask"] = True
        return np.packbits(~finite.ravel(), bitorder="little").tobytes() + planes, meta
    return planes, meta


def _line_field(values: np.ndarray, bbox: Sequence[float]) -> np.ndarray:
    """The field the contours follow: smoothed over CONTOUR_SMOOTH_KM, as
    draw_contours does, and blank along the domain's edge."""
    ny, nx = values.shape
    km_per_cell = max(0.05, _km_per_px(bbox, max(1, nx - 1)))
    sigma = CONTOUR_SMOOTH_KM / km_per_cell
    finite = np.isfinite(values)
    smooth = blur(values.astype(np.float64), sigma) if sigma >= 0.8 else values.astype(np.float64)
    if sigma >= 0.8:
        smooth = np.where(blur(finite.astype(np.float64), sigma) > 0.985, smooth, np.nan)
    return smooth


def field_data(model: Model, kind_key: str, valid: datetime, bbox: Sequence[float]) -> Dict[str, Any]:
    """``{"body", "run", "valid", "min", "max", "ms", "read_kb"}``: one hour
    of a kind as numbers (the format above)."""
    started = time.monotonic()
    read_before = spatial.thread_bytes()
    kind = KINDS[kind_key]
    got = fields(model, kind_key, valid, bbox)
    arrays, option, step_h = got["arrays"], got["option"], got["step_h"]
    layers: Dict[str, np.ndarray] = {}
    if kind_key == "clouds":
        layers["cloud"] = arrays["cloud_cover"]
        layers["rain"] = arrays["precipitation"] / step_h  # mm/h, as the PNG has it
        scale = arrays["cloud_cover"]
    elif kind_key == "layers":
        layers["low"] = arrays["cloud_cover_low"]
        layers["mid"] = arrays["cloud_cover_mid"]
        layers["high"] = arrays["cloud_cover_high"]
        scale = np.fmax(np.fmax(layers["low"], layers["mid"]), layers["high"])
    elif kind_key == "overview":
        layers, snow_rule = overview_layers(arrays, step_h, bbox)
        centres = pressure_centres(layers["pmsl"], bbox)
        scale = layers["pmsl"]
    else:
        values, u, v = derive(kind_key, arrays, option, step_h)
        if kind_key in ("upper", "t850", "pressure", "freezing"):
            # Upper-air fields are stored in coarse steps; a step edge
            # through the colours shows as a staircase at any zoom. A
            # cell and a half of smoothing, as printed charts have.
            values = np.where(np.isfinite(values), blur(values.astype(np.float64), 1.5), np.nan)
        if u is None:
            layers["value"] = values
        else:
            # The speed is the page's to work out (km/h from m/s): half the bytes.
            layers["u"], layers["v"] = u, v
        if kind.contours:
            layers["lines"] = _line_field(arrays[kind.lines_from] if kind.lines_from else values, bbox)
        scale = values
    first = next(iter(layers.values()))
    ny, nx = first.shape
    header: Dict[str, Any] = {
        "v": 2,
        "kind": kind_key,
        "model": model.id,
        "ny": ny,
        "nx": nx,
        # The grid's corner points sit exactly on the box's edges.
        "bbox": [float(b) for b in bbox],
        "run": got["run"].isoformat(),
        "valid": valid.isoformat(),
        "unit": kind.unit,
        "paint": _paint(kind_key),
        "layers": [],
    }
    if kind_key == "overview":
        # Several sets of lines, each with its own ink, and the named centres.
        header["isolines"] = [dict(line) for line in OVERVIEW_LINES]
        header["centres"] = centres
        header["centre_colours"] = CENTRE_COLOURS
        header["centre_size"] = CENTRE_SIZE
        header["snow_rule"] = snow_rule
    if kind.contours and "lines" in layers:
        header["contours"] = {
            "levels": list(kind.contours),
            "label_every": kind.label_every,
            "emphasise": 0.0 if kind_key in ("temperature", "feels") else None,
            # Lines in °C, which the page relabels for a reader in °F.
            "temperature": kind_key in ("temperature", "feels", "dewpoint"),
        }
    chunks: List[bytes] = []
    for name, array in layers.items():
        data, meta = _encode_layer(np.asarray(array, dtype=np.float64), for_lines=name in ("lines", "pmsl", "z500"))
        header["layers"].append({"name": name, **meta, "bytes": len(data)})
        chunks.append(data)
    text = json.dumps(header, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    body = FIELD_MAGIC + len(text).to_bytes(4, "little") + text + b"".join(chunks)
    finite = np.isfinite(scale)
    return {
        "body": body,
        "run": got["run"],
        "valid": valid,
        "min": float(np.nanmin(scale)) if finite.any() else None,
        "max": float(np.nanmax(scale)) if finite.any() else None,
        "ms": round((time.monotonic() - started) * 1000),
        "read_kb": round((spatial.thread_bytes() - read_before) / 1024, 1),
    }


def field(
    model_id: str,
    kind_key: str,
    when_text: str,
    bbox: Sequence[float],
    *,
    level: str = "public",
    prefetch_next: bool = True,
) -> Dict[str, Any]:
    """field_data for an audience, with the same checks as image()."""
    if kind_key not in KINDS:
        raise LookupError("No such map")
    try:
        model = get_model(model_id)
    except CatalogueError:
        raise LookupError("No such model") from None
    if not model.maps:
        raise LookupError(f"{model.name} has no maps")
    if level != "admin":
        view = visible(level)
        if model_id not in view["models"] or kind_key not in view["kinds"]:
            raise LookupError("This map is not offered here")
    bbox = widen(bbox, KINDS[kind_key].wide)
    when = parse_time(when_text) if when_text else None
    if when is None:
        times = times_of(model)["times"]
        if not times:
            raise spatial.SpatialError(f"{model.name}: no forecast hours")
        when = times[0]
    result = field_data(model, kind_key, when, bbox)
    if prefetch_next:
        prefetch(model, kind_key, when, bbox)
    return result


def field_response(result: Dict[str, Any], max_age: int, accept_encoding: str = "", private: bool = False):
    """The field, gzipped when the reader takes it (the app has no middleware
    for that, and these compress to about half)."""
    import gzip  # noqa: PLC0415

    from fastapi import Response  # noqa: PLC0415

    body = result["body"]
    headers = {
        "Cache-Control": f"{'private' if private else 'public'}, max-age={max_age}",
        "X-Model-Run": result["run"].isoformat(),
        "X-Valid": result["valid"].isoformat(),
        "X-Render-Ms": str(result["ms"]),
        "X-Read-Kb": str(result["read_kb"]),
        "Vary": "Accept-Encoding",
    }
    if "gzip" in (accept_encoding or ""):
        body = gzip.compress(body, compresslevel=6)
        headers["Content-Encoding"] = "gzip"
    return Response(content=body, media_type="application/octet-stream", headers=headers)


def admin_view(bbox: Sequence[float]) -> Dict[str, Any]:
    """Everything the admin's map card shows: per model with maps, which
    kinds it has, its run and hours, whether it reaches the box, the cost."""
    value = current()
    allowed = _allowed_models()
    on_kinds = [k for k, state in value["kinds"].items() if state != "off"]

    def one(model: Model) -> Dict[str, Any]:
        row: Dict[str, Any] = {
            "id": model.id,
            "name": model.name,
            "origin": model.origin,
            "grid_km": model.grid_km,
            "datasets": list(model.maps),
            "note": model.maps_note,
            "allowed": allowed is None or model.id in allowed or model.id in EXTRA_MODELS,
            "air": model.id in EXTRA_MODELS,
            "in_maps": model.id in value["models"],
            "covers": _covers_box(model, bbox),
            "cost": cost(model, bbox, on_kinds),
            "cost_all": cost(model, bbox, list(KINDS)),
        }
        try:
            row["kinds"] = list(kinds_of(model))
            stamp = times_of(model)
            row["run"] = stamp["run"].isoformat()
            row["times"] = [time_key(t) for t in stamp["times"]]
        except Exception as exc:  # noqa: BLE001
            row["kinds"], row["times"], row["error"] = [], [], str(exc)[:200]
        return row

    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(one, map_models()))
    return {
        "settings": value,
        "defaults": defaults(),
        "kinds": [
            {"key": k.key, "name": k.name, "unit": k.unit, "note": k.note, "contours": bool(k.contours),
             "legend": legend(k.key), "group": k.group, "wide": k.wide}
            for k in sorted(KINDS.values(), key=lambda k: _order(k.key))
        ],
        "models": rows,
        "bbox": list(bbox),
        "hours_ahead": HOURS_AHEAD,
        "fields_per_kind": {k: field_weight(k) for k in KINDS},
        "pollen_available": bool(settings.pollen.enabled),
        "usage": spatial.usage(),
    }


def response(result: Dict[str, Any], max_age: int, private: bool = False):
    """The PNG with what it is and what it cost in its headers."""
    from fastapi import Response  # noqa: PLC0415

    return Response(
        content=result["png"],
        media_type="image/png",
        headers={
            "Cache-Control": f"{'private' if private else 'public'}, max-age={max_age}",
            "X-Model-Run": result["run"].isoformat(),
            "X-Valid": result["valid"].isoformat(),
            "X-Render-Ms": str(result["ms"]),
            "X-Read-Kb": str(result["read_kb"]),
            "X-Value-Min": "" if result["min"] is None else f"{result['min']:.1f}",
            "X-Value-Max": "" if result["max"] is None else f"{result['max']:.1f}",
            "Access-Control-Expose-Headers": "X-Model-Run, X-Valid, X-Render-Ms, X-Read-Kb, X-Value-Min, X-Value-Max",
        },
    )
