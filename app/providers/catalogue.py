"""The model catalogue: ``models.toml`` read into ``Model`` records.

Everything a chain needs to know about a model before it fetches anything --
where it is valid, how far it reaches, what it is called upstream, whom to
credit -- comes from the TOML file beside this module, so keeping up with an
upstream change is an edit to data, not to code.
"""

from __future__ import annotations

import logging
import math
import tomllib
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

CATALOGUE_FILE = Path(__file__).resolve().parent / "models.toml"

FAMILIES = ("dwd_mosmix", "dwd_icon", "dwd_icon_ensemble", "openmeteo", "openmeteo_ensemble")
#: Families whose data the worker fetches into the store.
NATIVE_FAMILIES = ("dwd_icon", "dwd_icon_ensemble")
ENSEMBLE_FAMILIES = ("dwd_icon_ensemble", "openmeteo_ensemble")
KINDS = ("mos", "nwp", "ensemble")

#: The canonical variables, by their name on ``WeatherPoint``. A model's
#: ``variables_missing`` and a chain's fills speak in these names.
VARIABLES = (
    "temperature",
    "dewpoint",
    "humidity",
    "wind_speed",
    "wind_gust",
    "wind_direction",
    "pressure",
    "cloud_cover",
    "precipitation",
    "precipitation_prob",
    "solar_radiation",
    "sunshine_minutes",
    "visibility",
    "weather_code",
)


class CatalogueError(ValueError):
    """models.toml says something that cannot be right."""


@dataclass(frozen=True)
class Model:
    id: str
    name: str
    family: str
    kind: str
    origin: str
    horizon_h: int
    update_h: int
    attribution: str
    licence: str
    url: str = ""
    upstream: str = ""
    meta: str = ""
    grid_km: Optional[float] = None
    #: (south, west, north, east), or None for global / station-based.
    bbox: Optional[Tuple[float, float, float, float]] = None
    edge_deg: float = 0.0
    steps: Tuple[Tuple[int, int, int], ...] = ()
    probability: bool = False
    members: int = 0
    variables_missing: Tuple[str, ...] = ()
    thunder: str = ""
    retired: Optional[date] = None
    successor: str = ""
    #: A domain that is a rectangle on a Lambert azimuthal equal-area
    #: projection (the Met Office UKV): (lat0, lon0, x_min, x_max, y_min,
    #: y_max), the extents in km. ``bbox`` is then only its enclosing box.
    laea: Optional[Tuple[float, float, float, float, float, float]] = None
    #: A rectangle on a Lambert conformal conic projection (NOAA's HRRR, RRFS,
    #: NBM): (lat1, lat2, lon0, sw_lat, sw_lon, ne_lat, ne_lon), the corners
    #: being the grid's first and last points (Open-Meteo's meta.json BBOX for
    #: these grids). ``bbox`` is then only its enclosing box. 2026-12-22.
    lcc: Optional[Tuple[float, float, float, float, float, float, float]] = None
    #: A rectangle on a rotated latitude/longitude grid (ECCC's GEM, RRFS North
    #: America): (pole_lat, pole_lon, sw_lat, sw_lon, ne_lat, ne_lon), the
    #: rotated grid's north pole and its corner points. From PROJ's ob_tran
    #: in meta.json: pole_lat = o_lat_p, pole_lon = lon_0 - 180. 2026-12-22.
    rotated: Optional[Tuple[float, float, float, float, float, float]] = None
    #: dwd_icon*: the folder under opendata.dwd.de/weather/nwp/v1/m.
    native: str = ""
    #: The family answering while native data is missing, or "".
    fallback: str = ""
    fallback_attribution: str = ""
    #: Open-Meteo's spatial datasets the maps are read from (app/mapping/maps.py),
    #: first one first: a later one only fills fields the first lacks (GFS
    #: 0.13° has no pressure, GFS 0.25° has). Empty: the model has no maps.
    maps: Tuple[str, ...] = ()
    #: Said beside the maps when they are not the model's own grid.
    maps_note: str = ""

    @property
    def is_native(self) -> bool:
        return self.family in NATIVE_FAMILIES

    @property
    def hourly_until_h(self) -> int:
        """Where the model's own output stops being hourly."""
        return min([lo for lo, _hi, _step in self.steps], default=self.horizon_h)

    # ------------------------------------------------------------ where

    def covers(self, latitude: float, longitude: float) -> Tuple[bool, str]:
        """Whether a point lies inside the domain, clear of its edge.

        MOSMIX is not decided here: whether a station is close enough is the
        station catalogue's question (``app.dwd.stations``)."""
        if self.bbox is None:
            return True, ""
        frame = projected_frame(self)
        if frame is not None:
            to_xy, (x0, x1, y0, y1), unit = frame
            x, y = to_xy(latitude, longitude)
            if not (x0 <= x <= x1 and y0 <= y <= y1):
                return False, f"outside the {self.name} domain"
            margin = self.edge_deg * (111.2 if unit == "km" else 1.0)
            if not (x0 + margin <= x <= x1 - margin and y0 + margin <= y <= y1 - margin):
                return False, f"within {round(margin) if unit == 'km' else margin:g} {unit} of the {self.name} domain edge"
            return True, ""
        if self.laea is not None:
            x, y = laea_xy(self.laea[0], self.laea[1], latitude, longitude)
            _lat0, _lon0, x0, x1, y0, y1 = self.laea
            if not (x0 <= x <= x1 and y0 <= y <= y1):
                return False, f"outside the {self.name} domain"
            margin_km = self.edge_deg * 111.2
            if not (x0 + margin_km <= x <= x1 - margin_km and y0 + margin_km <= y <= y1 - margin_km):
                return False, f"within {round(margin_km)} km of the {self.name} domain edge"
            return True, ""
        south, west, north, east = self.bbox
        margin = self.edge_deg
        if not (south <= latitude <= north and west <= longitude <= east):
            return False, f"outside the {self.name} domain"
        if not (
            south + margin <= latitude <= north - margin
            and west + margin <= longitude <= east - margin
        ):
            return False, f"within {margin:g}° of the {self.name} domain edge"
        return True, ""

    def is_retired(self, today: Optional[date] = None) -> bool:
        if self.retired is None:
            return False
        today = today or datetime.now(timezone.utc).date()
        return today >= self.retired

    def native_step(self, lead_h: float) -> int:
        """The model's own output step at this lead time, in hours."""
        for lo, hi, step in self.steps:
            if lo <= lead_h <= hi:
                return step
        return 1

    def to_dict(self) -> Dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "kind": self.kind,
            "origin": self.origin,
            "grid_km": self.grid_km,
            "horizon_h": self.horizon_h,
            "members": self.members or None,
            "attribution": self.attribution,
            "licence": self.licence,
            "url": self.url,
        }


def laea_xy(lat0: float, lon0: float, latitude: float, longitude: float) -> Tuple[float, float]:
    """Lambert azimuthal equal-area on the Met Office's sphere, in km."""
    radius = 6371.229
    phi0, lam0 = math.radians(lat0), math.radians(lon0)
    phi, lam = math.radians(latitude), math.radians(longitude)
    denominator = 1 + math.sin(phi0) * math.sin(phi) + math.cos(phi0) * math.cos(phi) * math.cos(lam - lam0)
    if denominator <= 1e-9:
        return float("inf"), float("inf")  # the antipode
    k = math.sqrt(2 / denominator)
    x = radius * k * math.cos(phi) * math.sin(lam - lam0)
    y = radius * k * (math.cos(phi0) * math.sin(phi) - math.sin(phi0) * math.cos(phi) * math.cos(lam - lam0))
    return x, y


def laea_latlon(lat0: float, lon0: float, x: float, y: float) -> Tuple[float, float]:
    """The inverse of ``laea_xy`` (km in, degrees out)."""
    radius = 6371.229
    phi0, lam0 = math.radians(lat0), math.radians(lon0)
    rho = math.hypot(x, y)
    if rho == 0:
        return lat0, lon0
    c = 2 * math.asin(min(1.0, rho / (2 * radius)))
    phi = math.asin(math.cos(c) * math.sin(phi0) + y * math.sin(c) * math.cos(phi0) / rho)
    lam = lam0 + math.atan2(x * math.sin(c), rho * math.cos(phi0) * math.cos(c) - y * math.sin(phi0) * math.sin(c))
    return math.degrees(phi), math.degrees(lam)


# ---------------------------------------------------------------- conformal and rotated grids

RADIUS_KM = 6371.229


def _lcc_constants(lat1: float, lat2: float) -> Tuple[float, float]:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    if abs(lat1 - lat2) < 1e-9:
        n = math.sin(phi1)
    else:
        n = math.log(math.cos(phi1) / math.cos(phi2)) / math.log(
            math.tan(math.pi / 4 + phi2 / 2) / math.tan(math.pi / 4 + phi1 / 2)
        )
    f = math.cos(phi1) * math.tan(math.pi / 4 + phi1 / 2) ** n / n
    return n, f


def lcc_xy(lat1: float, lat2: float, lon0: float, latitude: float, longitude: float) -> Tuple[float, float]:
    """Lambert conformal conic on a sphere, in km (origin at the pole's apex)."""
    n, f = _lcc_constants(lat1, lat2)
    phi = max(-89.999, min(89.999, latitude))
    rho = RADIUS_KM * f / math.tan(math.pi / 4 + math.radians(phi) / 2) ** n
    dlon = (longitude - lon0 + 180.0) % 360.0 - 180.0
    theta = n * math.radians(dlon)
    return rho * math.sin(theta), -rho * math.cos(theta)


def lcc_latlon(lat1: float, lat2: float, lon0: float, x: float, y: float) -> Tuple[float, float]:
    """The inverse of ``lcc_xy``."""
    n, f = _lcc_constants(lat1, lat2)
    rho = math.copysign(math.hypot(x, y), n)
    theta = math.atan2(x * math.copysign(1, n), -y * math.copysign(1, n))
    phi = 2 * math.atan((RADIUS_KM * f / rho) ** (1 / n)) - math.pi / 2
    return math.degrees(phi), lon0 + math.degrees(theta / n)


def rotate(pole_lat: float, pole_lon: float, latitude: float, longitude: float) -> Tuple[float, float]:
    """Geographic to rotated latitude/longitude, the rotated north pole at
    (pole_lat, pole_lon). Degrees in and out; rotated longitude -180..180."""
    sp, cp = math.sin(math.radians(pole_lat)), math.cos(math.radians(pole_lat))
    phi, lam = math.radians(latitude), math.radians(longitude - pole_lon)
    x, y, z = math.cos(phi) * math.cos(lam), math.cos(phi) * math.sin(lam), math.sin(phi)
    x2, z2 = x * sp - z * cp, x * cp + z * sp
    return math.degrees(math.asin(max(-1.0, min(1.0, z2)))), math.degrees(math.atan2(y, x2))


def unrotate(pole_lat: float, pole_lon: float, rlat: float, rlon: float) -> Tuple[float, float]:
    """The inverse of ``rotate``."""
    sp, cp = math.sin(math.radians(pole_lat)), math.cos(math.radians(pole_lat))
    phi, lam = math.radians(rlat), math.radians(rlon)
    x2, y, z2 = math.cos(phi) * math.cos(lam), math.cos(phi) * math.sin(lam), math.sin(phi)
    x, z = x2 * sp + z2 * cp, -x2 * cp + z2 * sp
    lon = (math.degrees(math.atan2(y, x)) + pole_lon + 180.0) % 360.0 - 180.0
    return math.degrees(math.asin(max(-1.0, min(1.0, z)))), lon


def projected_frame(model: "Model"):
    """For a Lambert conformal or rotated domain: (to_xy, (x0, x1, y0, y1),
    unit), the rectangle the corners span in the grid's own coordinates;
    None for any other domain. A rotated grid's longitudes are counted from
    the middle of its two corners, so a domain across the rotated date line
    stays one rectangle."""
    if model.lcc is not None:
        lat1, lat2, lon0, s_lat, s_lon, n_lat, n_lon = model.lcc
        to_xy = lambda la, lo: lcc_xy(lat1, lat2, lon0, la, lo)  # noqa: E731
        (xa, ya), (xb, yb) = to_xy(s_lat, s_lon), to_xy(n_lat, n_lon)
        return to_xy, (min(xa, xb), max(xa, xb), min(ya, yb), max(ya, yb)), "km"
    if model.rotated is not None:
        p_lat, p_lon, s_lat, s_lon, n_lat, n_lon = model.rotated
        (ra, oa), (rb, ob) = rotate(p_lat, p_lon, s_lat, s_lon), rotate(p_lat, p_lon, n_lat, n_lon)
        mid = oa + ((ob - oa + 180.0) % 360.0 - 180.0) / 2

        def to_xy(la: float, lo: float) -> Tuple[float, float]:
            r_lat, r_lon = rotate(p_lat, p_lon, la, lo)
            return (r_lon - mid + 180.0) % 360.0 - 180.0, r_lat

        xa, xb = (oa - mid + 180.0) % 360.0 - 180.0, (ob - mid + 180.0) % 360.0 - 180.0
        return to_xy, (min(xa, xb), max(xa, xb), min(ra, rb), max(ra, rb)), "°"
    return None


def _from_frame(model: "Model", x: float, y: float) -> Tuple[float, float]:
    if model.lcc is not None:
        lat1, lat2, lon0 = model.lcc[:3]
        return lcc_latlon(lat1, lat2, lon0, x, y)
    p_lat, p_lon, s_lat, s_lon, n_lat, n_lon = model.rotated
    oa, ob = rotate(p_lat, p_lon, s_lat, s_lon)[1], rotate(p_lat, p_lon, n_lat, n_lon)[1]
    mid = oa + ((ob - oa + 180.0) % 360.0 - 180.0) / 2
    return unrotate(p_lat, p_lon, y, x + mid)


def outline(model: "Model", per_side: int = 24) -> Optional[List[Tuple[float, float]]]:
    """The domain's edge as (lat, lon) points, for a map; None if global."""
    frame = projected_frame(model)
    if frame is not None:
        _to_xy, (x0, x1, y0, y1), _unit = frame
        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
        points = []
        for (ax, ay), (bx, by) in zip(corners, corners[1:]):
            for i in range(per_side):
                t = i / per_side
                lat, lon = _from_frame(model, ax + (bx - ax) * t, ay + (by - ay) * t)
                points.append((round(lat, 3), round(lon, 3)))
        return points
    if model.laea is not None:
        lat0, lon0, x0, x1, y0, y1 = model.laea
        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
        points = []
        for (ax, ay), (bx, by) in zip(corners, corners[1:]):
            for i in range(per_side):
                t = i / per_side
                lat, lon = laea_latlon(lat0, lon0, ax + (bx - ax) * t, ay + (by - ay) * t)
                points.append((round(lat, 3), round(lon, 3)))
        return points
    if model.bbox is not None:
        s, w, n, e = model.bbox
        return [(s, w), (s, e), (n, e), (n, w)]
    return None


def _model(model_id: str, raw: Dict[str, object]) -> Model:
    def need(key: str):
        if key not in raw:
            raise CatalogueError(f"models.toml [{model_id}]: {key} is required")
        return raw[key]

    family = str(need("family"))
    if family not in FAMILIES:
        raise CatalogueError(f"models.toml [{model_id}]: family must be one of {', '.join(FAMILIES)}")
    kind = str(need("kind"))
    if kind not in KINDS:
        raise CatalogueError(f"models.toml [{model_id}]: kind must be one of {', '.join(KINDS)}")
    if family.startswith("openmeteo") and not raw.get("upstream"):
        raise CatalogueError(f"models.toml [{model_id}]: an Open-Meteo model needs `upstream`")
    if (kind == "ensemble") != (family in ENSEMBLE_FAMILIES):
        raise CatalogueError(f"models.toml [{model_id}]: kind ensemble goes with an ensemble family")
    if family in NATIVE_FAMILIES and not raw.get("native"):
        raise CatalogueError(f"models.toml [{model_id}]: a native DWD model needs `native`")
    fallback = str(raw.get("fallback") or "")
    if fallback:
        if fallback not in ("openmeteo", "openmeteo_ensemble"):
            raise CatalogueError(f"models.toml [{model_id}]: fallback must be openmeteo or openmeteo_ensemble")
        if (fallback == "openmeteo_ensemble") != (kind == "ensemble"):
            raise CatalogueError(f"models.toml [{model_id}]: the fallback must match the kind")
        if not raw.get("upstream"):
            raise CatalogueError(f"models.toml [{model_id}]: a fallback needs `upstream`")

    bbox = raw.get("bbox")
    if bbox is not None:
        if len(bbox) != 4 or not (bbox[0] < bbox[2] and bbox[1] < bbox[3]):
            raise CatalogueError(f"models.toml [{model_id}]: bbox is [south, west, north, east]")
        bbox = tuple(float(v) for v in bbox)

    laea = raw.get("laea")
    if laea is not None:
        if len(laea) != 6 or bbox is None:
            raise CatalogueError(f"models.toml [{model_id}]: laea is [lat0, lon0, x_min, x_max, y_min, y_max] in km, with a bbox")
        laea = tuple(float(v) for v in laea)

    lcc = raw.get("lcc")
    if lcc is not None:
        if len(lcc) != 7 or bbox is None:
            raise CatalogueError(f"models.toml [{model_id}]: lcc is [lat1, lat2, lon0, sw_lat, sw_lon, ne_lat, ne_lon], with a bbox")
        lcc = tuple(float(v) for v in lcc)

    rotated = raw.get("rotated")
    if rotated is not None:
        if len(rotated) != 6 or bbox is None:
            raise CatalogueError(f"models.toml [{model_id}]: rotated is [pole_lat, pole_lon, sw_lat, sw_lon, ne_lat, ne_lon], with a bbox")
        rotated = tuple(float(v) for v in rotated)

    missing = tuple(str(v) for v in raw.get("variables_missing") or ())
    unknown = [v for v in missing if v not in VARIABLES]
    if unknown:
        raise CatalogueError(f"models.toml [{model_id}]: unknown variables {unknown}")

    retired = raw.get("retired")
    if isinstance(retired, str):
        retired = date.fromisoformat(retired)

    return Model(
        id=model_id,
        name=str(need("name")),
        family=family,
        kind=kind,
        origin=str(raw.get("origin") or ""),
        horizon_h=int(need("horizon_h")),
        update_h=int(raw.get("update_h") or 6),
        attribution=str(need("attribution")),
        licence=str(raw.get("licence") or ""),
        url=str(raw.get("url") or ""),
        upstream=str(raw.get("upstream") or ""),
        meta=str(raw.get("meta") or ""),
        grid_km=float(raw["grid_km"]) if raw.get("grid_km") is not None else None,
        bbox=bbox,
        laea=laea,
        lcc=lcc,
        rotated=rotated,
        edge_deg=float(raw.get("edge_deg") or 0.0),
        steps=tuple(tuple(int(x) for x in s) for s in raw.get("steps") or ()),
        probability=bool(raw.get("probability", False)),
        members=int(raw.get("members") or 0),
        variables_missing=missing,
        thunder=str(raw.get("thunder") or ""),
        retired=retired,
        successor=str(raw.get("successor") or ""),
        native=str(raw.get("native") or ""),
        fallback=fallback,
        fallback_attribution=str(raw.get("fallback_attribution") or raw.get("attribution")),
        maps=_maps(model_id, raw, kind, family),
        maps_note=str(raw.get("maps_note") or ""),
    )


def _maps(model_id: str, raw: Dict[str, object], kind: str, family: str) -> Tuple[str, ...]:
    """``maps`` as given, else the model's own ``meta`` dataset for a
    deterministic model (ensembles and MOSMIX have no maps)."""
    given = raw.get("maps")
    if given is not None:
        if not isinstance(given, list) or not all(isinstance(v, str) and v for v in given):
            raise CatalogueError(f"models.toml [{model_id}]: maps is a list of dataset names")
        return tuple(given)
    if kind == "ensemble" or family == "dwd_mosmix" or not raw.get("meta"):
        return ()
    return (str(raw["meta"]),)


def parse(data: Dict[str, Dict[str, object]]) -> Dict[str, Model]:
    return {model_id: _model(model_id, raw) for model_id, raw in data.items()}


@lru_cache(maxsize=1)
def models() -> Dict[str, Model]:
    """Every model in the catalogue. Read once: it ships with the code."""
    with CATALOGUE_FILE.open("rb") as handle:
        return parse(tomllib.load(handle))


def get(model_id: str) -> Model:
    try:
        return models()[model_id]
    except KeyError:
        raise CatalogueError(f"unknown model {model_id!r}") from None


def ensembles() -> List[Model]:
    return [m for m in models().values() if m.kind == "ensemble"]


def deterministic() -> List[Model]:
    return [m for m in models().values() if m.kind != "ensemble"]
