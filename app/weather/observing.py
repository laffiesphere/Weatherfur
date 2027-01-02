"""Where "Right now" is measured, worldwide (2026-11-21).

An event's page shows the weather now from a station near it. Three kinds:

* **dwd** -- DWD's POI reports: hourly readings from ~970 stations, nearly
  all in Germany. Which stations publish is read from the directory listing
  on opendata.dwd.de (cached for six hours), so a station without reports is
  never asked for one: before, every page of an event abroad asked DWD for a
  file that is not there.
* **noaa** -- METARs, the half-hourly airport reports, through NOAA's
  Aviation Weather Center (aviationweather.gov). Its inventory of ~7,700
  METAR stations, each with its ICAO id and, where it has one, its WMO id, is
  kept in the data directory and fetched again after a week. A station's
  reports are asked for at most every ten minutes.
* **own** -- the instance's own stations (the admin's Stations tab): each is
  one sensor of the measurements API (``app/weather/measurements.py``).

An event chooses one in the admin (``observed`` in its entry), or leaves it
to ``resolve``: its DWD station if that publishes reports, else the nearest
METAR station within ``observing.max_km``, else none, and "now" is the
forecast's hour, as before.
"""

from __future__ import annotations

import gzip
import json
import logging
import math
import os
import re
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import requests

from app import config, content
from app.weather import outages
from app.config import settings
from app.dwd import observations
from app.dwd import stations as mosmix_stations
from app.dwd.client import cache, fetch_bytes
from app.models import WeatherPoint

logger = logging.getLogger(__name__)

NOAA_INVENTORY_URL = "https://aviationweather.gov/data/cache/stations.cache.json.gz"
NOAA_METAR_URL = "https://aviationweather.gov/api/data/metar?ids={ids}&format=json&hours={hours}"
NOAA_BBOX_URL = "https://aviationweather.gov/api/data/metar?bbox={box}&format=json&hours=2"
POI_INDEX_URL = "https://opendata.dwd.de/weather/weather_reports/poi/"

#: The NOAA inventory is fetched again after a week; a failed fetch keeps
#: the old copy and tries again in an hour.
INVENTORY_TTL = 7 * 24 * 3600
INVENTORY_RETRY = 3600
#: Which DWD stations publish reports: their files' times are in the listing.
POI_INDEX_TTL = 6 * 3600
#: A POI file not touched for this long is a station that stopped reporting.
POI_STALE = timedelta(days=2)
#: METARs come every 30 or 60 minutes.
METAR_TTL = 600

SOURCES = ("dwd", "noaa", "own")
SOURCE_NAMES = {"dwd": "DWD", "noaa": "NOAA", "own": "Own station"}

KNOT = 0.514444
STATUTE_MILE = 1609.344

_lock = threading.Lock()
_inventory: Dict[str, Any] = {"stations": None, "fetched_at": 0.0, "tried_at": 0.0}


def _km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    return mosmix_stations.distance_km(lat1, lon1, lat2, lon2)


# ---------------------------------------------------------------- NOAA inventory


def _inventory_file() -> Path:
    directory = config.data_dir() or (config.ROOT / "data")
    return directory / "noaa-stations.json"


def parse_inventory(raw: bytes) -> List[Dict[str, Any]]:
    """aviationweather.gov's station cache (gzipped JSON) -> the METAR
    stations: icao, wmo, name, lat, lon, elev, country."""
    try:
        text = gzip.decompress(raw)
    except OSError:
        text = raw
    out = []
    for item in json.loads(text):
        if not isinstance(item, dict) or "METAR" not in (item.get("siteType") or []):
            continue
        icao = str(item.get("icaoId") or item.get("id") or "").strip().upper()
        try:
            lat, lon = float(item["lat"]), float(item["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        if not re.fullmatch(r"[A-Z0-9]{3,5}", icao):
            continue
        out.append(
            {
                "id": icao,
                "wmo": str(item.get("wmoId") or "") or None,
                "name": str(item.get("site") or icao).strip(),
                "lat": round(lat, 4),
                "lon": round(lon, 4),
                "elev": item.get("elev"),
                "country": str(item.get("country") or "") or None,
            }
        )
    return out


def _noaa(url: str) -> bytes:
    """METARs from aviationweather.gov, which now and then does not answer for
    a minute: reported only when it lasts (app/weather/outages.py)."""
    try:
        raw = fetch_bytes(url, timeout=20)
    except requests.RequestException as exc:
        outages.failed("aviationweather.gov", exc)
        raise
    outages.worked("aviationweather.gov")
    return raw


def _write_atomic(target: Path, payload: Dict[str, Any]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=target.parent, prefix=".noaa-", suffix=".json")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(payload, out, separators=(",", ":"))
        os.replace(temp, target)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def noaa_inventory(refresh: bool = False) -> List[Dict[str, Any]]:
    """The METAR stations, from memory, the data directory, or NOAA."""
    if not settings.observing.noaa:
        return []
    now = time.time()
    with _lock:
        if _inventory["stations"] is None:
            try:
                saved = json.loads(_inventory_file().read_text(encoding="utf-8"))
                _inventory["stations"] = saved["stations"]
                _inventory["fetched_at"] = float(saved["fetched_at"])
            except (OSError, ValueError, KeyError, TypeError):
                _inventory["stations"] = []
        stale = refresh or now - _inventory["fetched_at"] > INVENTORY_TTL
        if stale and now - _inventory["tried_at"] > (0 if refresh else INVENTORY_RETRY):
            _inventory["tried_at"] = now
            try:
                fresh = parse_inventory(fetch_bytes(NOAA_INVENTORY_URL, timeout=30))
                if len(fresh) < 1000:
                    raise ValueError(f"only {len(fresh)} stations in the download")
                _inventory["stations"], _inventory["fetched_at"] = fresh, now
                try:
                    _write_atomic(_inventory_file(), {"fetched_at": now, "stations": fresh})
                except OSError as exc:
                    logger.warning("Could not keep the NOAA inventory: %s", exc)
                logger.info("NOAA station inventory: %d METAR stations", len(fresh))
            except Exception as exc:  # noqa: BLE001 - the old copy still answers
                logger.warning("NOAA station inventory unavailable: %s", exc)
        return list(_inventory["stations"] or [])


def inventory_status() -> Dict[str, Any]:
    with _lock:
        stations = _inventory["stations"]
        fetched = _inventory["fetched_at"]
    return {
        "noaa_enabled": settings.observing.noaa,
        "noaa_stations": len(stations) if stations is not None else None,
        "noaa_fetched_at": fetched or None,
        "noaa_file": str(_inventory_file()),
        "poi_stations": len(poi_index() or ()),
    }


def noaa_station(icao: str) -> Optional[Dict[str, Any]]:
    icao = (icao or "").strip().upper()
    return next((s for s in noaa_inventory() if s["id"] == icao), None)


# ---------------------------------------------------------------- DWD POI index


def parse_poi_index(html: str, now: Optional[datetime] = None) -> List[str]:
    """Station ids with a report file touched in the last two days."""
    now = now or datetime.now(timezone.utc)
    out = []
    pattern = re.compile(r'href="([A-Za-z0-9_]+)-BEOB\.csv">[^<]*</a>\s+(\d{2}-[A-Za-z]{3}-\d{4} \d{2}:\d{2}(?::\d{2})?)')
    for station, stamp in pattern.findall(html):
        try:
            fmt = "%d-%b-%Y %H:%M:%S" if stamp.count(":") == 2 else "%d-%b-%Y %H:%M"
            when = datetime.strptime(stamp, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if now - when <= POI_STALE:
            out.append(station)
    return out


def poi_index() -> Optional[frozenset]:
    """The DWD stations publishing reports, or None when the listing cannot
    be read (then every station is tried, as before)."""

    def fetch() -> Optional[frozenset]:
        try:
            ids = parse_poi_index(fetch_bytes(POI_INDEX_URL, timeout=20).decode("utf-8", "replace"))
        except Exception as exc:  # noqa: BLE001
            logger.warning("DWD POI index unavailable: %s", exc)
            return None
        return frozenset(ids) if len(ids) > 100 else None

    try:
        return cache.get_or_fetch("poi:index", POI_INDEX_TTL, fetch)
    except Exception:  # noqa: BLE001
        return None


def dwd_reports(station_id: str) -> Optional[bool]:
    """Whether a DWD station publishes reports; None: not known."""
    if _is_silent(station_id):
        return False
    index = poi_index()
    return None if index is None else station_id in index


# ---------------------------------------------------------------- nearby


def _own_stations() -> List[Dict[str, Any]]:
    try:
        return content.station_rows()
    except content.ContentError:
        return []


def nearby(lat: float, lon: float, limit: int = 6, max_km: float = 80.0) -> Dict[str, List[Dict[str, Any]]]:
    """The closest stations of each kind, for choosing in the admin."""

    def closest(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        ranked = sorted(items, key=lambda s: s["km"])
        return [s for s in ranked if s["km"] <= max_km][:limit]

    index = poi_index()
    dwd = []
    for station in mosmix_stations._load():  # noqa: SLF001 - one catalogue for both
        if index is not None and station.id not in index:
            continue
        km = _km(lat, lon, station.latitude, station.longitude)
        if km <= max_km:
            dwd.append(
                {"source": "dwd", "id": station.id, "name": station.name.title(), "lat": station.latitude,
                 "lon": station.longitude, "elev": station.elevation, "km": round(km, 1)}
            )
    noaa = []
    for station in noaa_inventory():
        # A cheap box first: the inventory is thousands of stations.
        if abs(station["lat"] - lat) > 2.5:
            continue
        km = _km(lat, lon, station["lat"], station["lon"])
        if km <= max_km:
            noaa.append({"source": "noaa", **station, "km": round(km, 1)})
    own = []
    for station in _own_stations():
        try:
            km = _km(lat, lon, float(station["latitude"]), float(station["longitude"]))
        except (KeyError, TypeError, ValueError):
            continue
        own.append(
            {"source": "own", "id": station["id"], "name": station.get("name") or station["id"],
             "lat": station["latitude"], "lon": station["longitude"], "elev": station.get("elevation"),
             "sensor_id": station.get("sensor_id"), "km": round(km, 1)}
        )
    return {
        "dwd": closest(dwd),
        "noaa": closest(noaa),
        # Your own stations are few: all of them, nearest first.
        "own": sorted(own, key=lambda s: s["km"]),
        "dwd_known": index is not None,
    }


# ---------------------------------------------------------------- resolving


def _describe(source: str, ident: str, lat: float, lon: float) -> Dict[str, Any]:
    """A chosen station with its name and distance, as far as it is known."""
    out: Dict[str, Any] = {"source": source, "id": ident, "name": ident, "km": None, "label": SOURCE_NAMES[source]}
    if source == "dwd":
        station = mosmix_stations.by_id(ident)
        if station is not None:
            out.update(name=station.name.title(), km=round(_km(lat, lon, station.latitude, station.longitude), 1))
    elif source == "noaa":
        station = noaa_station(ident)
        if station is not None:
            out.update(name=station["name"], km=round(_km(lat, lon, station["lat"], station["lon"]), 1), wmo=station["wmo"])
    elif source == "own":
        try:
            station = content.get_station(ident)
        except content.ContentError:
            station = None
        if station is not None:
            out.update(name=station.get("name") or ident, sensor_id=station.get("sensor_id"))
            try:
                out["km"] = round(_km(lat, lon, float(station["latitude"]), float(station["longitude"])), 1)
            except (KeyError, TypeError, ValueError):
                pass
    return out


def home_country(place: Any) -> str:
    """The place's two-letter country, "" when not known. DWD warning areas
    are German, so having them says Germany too."""
    country = str(getattr(place, "country", "") or "").strip().upper()
    if country:
        return country
    return "DE" if tuple(getattr(place, "warncells", ()) or ()) else ""


def resolve(place: Any) -> Optional[Dict[str, Any]]:
    """Which station "now" comes from for a place, or None."""
    return _resolve(place)[0]


def _resolve(place: Any) -> Tuple[Optional[Dict[str, Any]], Optional[WeatherPoint]]:
    """The station, and its newest reading when finding it already gave one
    (the automatic METAR choice asks NOAA who reported, and that answer
    carries the reports)."""
    chosen = tuple(getattr(place, "observed", ()) or ())
    if len(chosen) == 2 and chosen[0] in SOURCES:
        out = _describe(chosen[0], chosen[1], place.latitude, place.longitude)
        out["chosen"] = True
        return out, None
    if place.station_id and dwd_reports(place.station_id) is not False:
        out = _describe("dwd", place.station_id, place.latitude, place.longitude)
        if place.station_name:
            out["name"] = place.station_name
        out["chosen"] = False
        return out, None
    # The forecast station sends no reports: the nearest station that does,
    # DWD's or an airport's, within observing.max_km.
    dwd = _nearest_dwd_reporting(place.latitude, place.longitude)
    if not settings.observing.noaa:
        return dwd, None
    # Not every station in NOAA's inventory sends METARs (Paris's met office
    # is listed and never reports): the nearest that did in the last hours.
    try:
        reporting = reporting_near(place.latitude, place.longitude, settings.observing.max_km)
    except Exception as exc:  # noqa: BLE001 - the inventory still knows the nearest
        logger.warning("METARs near %s unavailable: %s", getattr(place, "name", ""), exc)
        reporting = None
    # Each country's own service first (2026-11-29): in Germany DWD's station
    # whenever one reports, elsewhere the airport. Country unknown: nearest.
    country = home_country(place)
    if country == "DE" and dwd is not None:
        return dwd, None
    if reporting:
        station, point = reporting[0]
        if country not in ("", "DE"):
            return {**station, "label": SOURCE_NAMES["noaa"], "chosen": False}, point
        if dwd is not None and dwd["km"] <= station["km"]:
            return dwd, None
        return {**station, "label": SOURCE_NAMES["noaa"], "chosen": False}, point
    if dwd is not None or reporting is not None:
        return dwd, None
    best, best_km = None, float("inf")
    for station in noaa_inventory():
        if abs(station["lat"] - place.latitude) > 1.0:
            continue
        km = _km(place.latitude, place.longitude, station["lat"], station["lon"])
        if km < best_km:
            best, best_km = station, km
    if best is not None and best_km <= settings.observing.max_km:
        return {"source": "noaa", "id": best["id"], "name": best["name"], "km": round(best_km, 1),
                "wmo": best["wmo"], "label": SOURCE_NAMES["noaa"], "chosen": False}, None
    return None, None


def _nearest_dwd_reporting(lat: float, lon: float) -> Optional[Dict[str, Any]]:
    """The nearest DWD station publishing reports, within observing.max_km.
    None when the list of reporting stations is not known."""
    index = poi_index()
    if not index:
        return None
    best, best_km = None, float("inf")
    for station in mosmix_stations._load():  # noqa: SLF001
        if station.id not in index or abs(station.latitude - lat) > 1.0 or _is_silent(station.id):
            continue
        km = _km(lat, lon, station.latitude, station.longitude)
        if km < best_km:
            best, best_km = station, km
    if best is None or best_km > settings.observing.max_km:
        return None
    return {"source": "dwd", "id": best.id, "name": best.name.title(), "km": round(best_km, 1),
            "label": SOURCE_NAMES["dwd"], "chosen": False}


def reporting_near(lat: float, lon: float, max_km: float) -> List[Tuple[Dict[str, Any], WeatherPoint]]:
    """The METAR stations within max_km that reported in the last two hours,
    nearest first, each with its newest reading. One request for the box
    around the place, kept ten minutes."""
    dlat = max_km / 111.0
    dlon = max_km / max(1.0, 111.0 * math.cos(math.radians(lat)))
    box = ",".join(
        f"{v:.2f}" for v in (max(-90.0, lat - dlat), max(-180.0, lon - dlon), min(90.0, lat + dlat), min(180.0, lon + dlon))
    )

    def fetch() -> List[Tuple[Dict[str, Any], WeatherPoint]]:
        raw = _noaa(NOAA_BBOX_URL.format(box=box))
        items = json.loads(raw) if raw.strip() else []
        newest: Dict[str, Tuple[Dict[str, Any], WeatherPoint]] = {}
        reports: Dict[str, List[WeatherPoint]] = {}
        for item in items if isinstance(items, list) else []:
            point = metar_point(item) if isinstance(item, dict) else None
            icao = str(item.get("icaoId") or "").upper() if isinstance(item, dict) else ""
            if point is None or not icao:
                continue
            try:
                slat, slon = float(item["lat"]), float(item["lon"])
            except (KeyError, TypeError, ValueError):
                continue
            reports.setdefault(icao, []).append(point)
            if icao in newest and newest[icao][1].time >= point.time:
                continue
            known = noaa_station(icao) or {}
            station = {
                "source": "noaa",
                "id": icao,
                "name": known.get("name") or str(item.get("name") or icao).split(",")[0],
                "wmo": known.get("wmo"),
                "lat": slat,
                "lon": slon,
                "elev": item.get("elev"),
                "km": round(_km(lat, lon, slat, slon), 1),
            }
            newest[icao] = (station, point)
        found = [(station, with_hour_rain(reports[icao])) for icao, (station, _point) in newest.items()]
        return sorted((v for v in found if v[0]["km"] <= max_km), key=lambda v: v[0]["km"])

    return cache.get_or_fetch(f"metar:box:{box}", METAR_TTL, fetch)


# ---------------------------------------------------------------- METAR


#: METAR cloud amounts as a share of the sky.
CLOUD_SHARE = {"SKC": 0, "CLR": 0, "NSC": 0, "NCD": 0, "CAVOK": 0, "FEW": 19, "SCT": 44, "BKN": 75, "OVC": 100, "OVX": 100, "VV": 100}


def _humidity(temp: Optional[float], dew: Optional[float]) -> Optional[float]:
    if temp is None or dew is None:
        return None
    a, b = 17.625, 243.04
    value = 100 * math.exp(a * dew / (b + dew)) / math.exp(a * temp / (b + temp))
    return round(max(0.0, min(100.0, value)), 0)


def weather_code(wx: str, cloud: Optional[float]) -> Optional[int]:
    """A METAR's weather group, as the WMO code the site draws (the same
    table MOSMIX and the POI reports use)."""
    groups = (wx or "").upper().split()
    here = [g for g in groups if not g.startswith("VC")]
    text = " ".join(here)

    def strength(token: str, light: int, moderate: int, heavy: int) -> int:
        for group in here:
            if token in group:
                return light if group.startswith("-") else heavy if group.startswith("+") else moderate
        return moderate

    if "TS" in text:
        if "GR" in text or "GS" in text:
            return 99 if "+" in text else 96
        return 95
    if "FZRA" in text:
        return strength("FZRA", 66, 66, 67)
    if "FZDZ" in text:
        return strength("FZDZ", 56, 56, 57)
    if "GR" in text or "GS" in text:
        return 96 if "TS" in text else 90 if "+" in text else 89
    if "SHSN" in text:
        return strength("SHSN", 85, 85, 86)
    if "SHRA" in text:
        return strength("SHRA", 80, 81, 82)
    if ("RA" in text and "SN" in text) or "RASN" in text or "SNRA" in text:
        return 68 if "-" in text else 69
    if "SN" in text:
        return strength("SN", 71, 73, 75)
    if "SG" in text:
        return 77
    if "PL" in text:
        return 79
    if "RA" in text:
        return strength("RA", 61, 63, 65)
    if "DZ" in text:
        return strength("DZ", 51, 53, 55)
    if "FZFG" in text:
        return 48
    if "FG" in text:
        return 45
    if "VCTS" in groups:
        return 17
    if cloud is None:
        return None
    return 0 if cloud < 10 else 1 if cloud < 30 else 2 if cloud < 70 else 3


def _visibility(value: Any) -> Optional[float]:
    if value is None:
        return None
    text = str(value).strip().rstrip("+")
    try:
        miles = float(text)
    except ValueError:
        return None
    # "6+" and "10+" both mean "nothing in the way": 10 km, as 9999 does.
    return 10000.0 if str(value).endswith("+") else round(miles * STATUTE_MILE, -1)


def metar_rain(item: Dict[str, Any]) -> Optional[float]:
    """Millimetres since the last full hourly report, or None when the station
    does not measure them. American stations with a rain gauge (AO2) send the
    amount in inches and leave it out when nothing fell; European airports
    send no amounts at all."""
    raw = str(item.get("rawOb") or "")
    amount = item.get("precip")
    if amount is not None:
        try:
            inches = float(amount)
            # A trace (sent as 0.005) is less than the gauge can measure: it
            # must not read, or score, as rain.
            return round(inches * 25.4, 1) if inches >= 0.01 else 0.0
        except (TypeError, ValueError):
            return None
    return 0.0 if re.search(r"\bAO2A?\b", raw) and "PNO" not in raw else None


def with_hour_rain(points: Sequence[WeatherPoint]) -> WeatherPoint:
    """The newest of a station's reports with the last hour's rain. A special
    report between the hours only counts from the last full one, so right
    after it a downpour would read as nothing."""
    newest = max(points, key=lambda p: p.time)
    since = newest.time - timedelta(minutes=60)
    amounts = [p.precipitation for p in points if p.time > since and p.precipitation is not None]
    return replace(newest, precipitation=max(amounts) if amounts else None)


def metar_point(item: Dict[str, Any]) -> Optional[WeatherPoint]:
    """One METAR (aviationweather.gov JSON) as a WeatherPoint."""
    try:
        at = datetime.fromtimestamp(int(item["obsTime"]), tz=timezone.utc)
    except (KeyError, TypeError, ValueError):
        return None

    def number(key: str) -> Optional[float]:
        value = item.get(key)
        try:
            return float(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    temp, dew = number("temp"), number("dewp")
    cover = None
    for layer in item.get("clouds") or []:
        share = CLOUD_SHARE.get(str(layer.get("cover") or "").upper())
        if share is not None:
            cover = share if cover is None else max(cover, share)
    if cover is None and str(item.get("cover") or "").upper() in CLOUD_SHARE:
        cover = CLOUD_SHARE[str(item["cover"]).upper()]
    direction = number("wdir")  # "VRB" reads as None
    speed, gust = number("wspd"), number("wgst")
    pressure = number("slp") or number("altim")
    return WeatherPoint(
        time=at,
        temperature=temp,
        dewpoint=dew,
        humidity=_humidity(temp, dew),
        wind_speed=round(speed * KNOT, 1) if speed is not None else None,
        wind_gust=round(gust * KNOT, 1) if gust is not None else None,
        wind_direction=direction,
        pressure=pressure,
        cloud_cover=float(cover) if cover is not None else None,
        visibility=_visibility(item.get("visib")),
        precipitation=metar_rain(item),
        weather_code=weather_code(str(item.get("wxString") or ""), cover),
        source="metar",
    )


def metar_points(icao: str, hours: int = 3) -> List[WeatherPoint]:
    """A station's recent METARs, oldest first."""
    icao = (icao or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{3,5}", icao):
        raise LookupError(f"not an ICAO id: {icao!r}")
    if not settings.observing.noaa:
        raise LookupError("METARs are switched off (observing.noaa)")

    def fetch() -> List[WeatherPoint]:
        raw = _noaa(NOAA_METAR_URL.format(ids=icao, hours=hours))
        items = json.loads(raw or b"[]") if raw.strip() else []
        points = [p for p in (metar_point(i) for i in items if isinstance(i, dict)) if p is not None]
        if not points:
            raise LookupError(f"no METAR from {icao}")
        points.sort(key=lambda p: p.time)
        return points[:-1] + [with_hour_rain(points)]

    return cache.get_or_fetch(f"metar:{icao}:{hours}", METAR_TTL, fetch)


# ---------------------------------------------------------------- own stations


def own_point(station_id: str) -> WeatherPoint:
    """The newest fresh reading of one of the instance's own stations."""
    from app.weather import measurements  # noqa: PLC0415 - measurements imports the API schemas

    station = content.get_station(station_id)
    if station is None or not station.get("sensor_id"):
        raise LookupError(f"no own station {station_id!r}")
    reading = measurements.latest_of(station["sensor_id"])
    if reading is None:
        raise LookupError(f"no fresh reading from {station['sensor_id']}")
    wind = reading.get("wind_speed_kmh")
    return WeatherPoint(
        time=reading["time"],
        temperature=reading.get("temperature_c"),
        humidity=reading.get("humidity_percent"),
        pressure=reading.get("pressure_hpa"),
        wind_speed=round(wind / 3.6, 1) if wind is not None else None,
        source="own",
    )


# ---------------------------------------------------------------- now


#: (source, id) whose reports could not be had, and when: not asked again
#: for an hour.
_failed: Dict[Tuple[str, str], float] = {}
RETRY_AFTER = 3600
#: DWD stations whose report was there but empty, and when: passed over for
#: an hour when the site chooses a station by itself.
_silent: Dict[str, float] = {}
#: How many empty stations in a row one page asks before it gives up.
MOST_SILENT = 3


def _is_silent(station_id: str) -> bool:
    return time.time() - _silent.get(station_id, 0.0) < RETRY_AFTER


def current(place: Any) -> Tuple[WeatherPoint, Dict[str, Any]]:
    """The newest reading for a place and the station it is from. LookupError
    when there is none.

    A DWD or airport station picked for an event that sends nothing gives way
    to the one the site would choose by itself (2026-12-23: Essendon, picked
    for a con in Melbourne, is in NOAA's list and never reports, while the
    airports around it do). It is asked again every hour, so it takes over
    once it reports. An own station does not: a door sensor that is off is
    not replaced by an airport."""
    chosen = tuple(getattr(place, "observed", ()) or ())
    try:
        return _current(place)
    except Exception as exc:
        if len(chosen) != 2 or chosen[0] not in ("dwd", "noaa"):
            raise
        try:
            point, station = _current(replace(place, observed=()))
        except Exception:  # noqa: BLE001 - what the picked station said counts
            raise exc from None
        if (station["source"], station["id"]) == chosen:
            raise
        logger.info("%s: %s %s sends no reports, %s %s stands in", place.name, *chosen, station["source"], station["id"])
        return point, station


def _current(place: Any, tries: int = MOST_SILENT) -> Tuple[WeatherPoint, Dict[str, Any]]:
    station, found = _resolve(place)
    if station is None:
        raise LookupError(f"no observing station near {place.name}")
    if found is not None:
        return found, station
    key = (station["source"], station["id"])
    failed = _failed.get(key)
    if failed is not None and time.time() - failed < RETRY_AFTER and station["source"] != "own":
        raise LookupError(f"no reports from {station['label']} {station['id']} lately")
    try:
        if station["source"] == "dwd":
            point = observations.fetch_current(station["id"])
        elif station["source"] == "noaa":
            point = metar_points(station["id"])[-1]
        else:
            point = own_point(station["id"])
    except Exception as exc:
        if station["source"] != "own":
            _failed[key] = time.time()
        # A plain LookupError: DWD answered, and the report is empty.
        if station["source"] == "dwd" and type(exc) is LookupError:
            _silent[station["id"]] = time.time()
            if not station["chosen"] and tries > 1:
                logger.info("%s: the report of DWD %s is empty, looking further", place.name, station["id"])
                return _current(place, tries - 1)
        raise
    _failed.pop(key, None)
    return point, station


# ---------------------------------------------------------------- the small map


AROUND_KM = 90
AROUND_TTL = 600
#: DWD publishes one file per station (7 kB): only the nearest are read.
AROUND_DWD = 8
AROUND_MOST = 14
#: Two readings closer than this are the same spot on a small map.
AROUND_APART_KM = 5


def _reading(value: Optional[float], digits: int) -> Optional[float]:
    """A number for the station map, or None when there is none."""
    if value is None or math.isnan(value):
        return None
    return round(value, digits) if digits else float(round(value))


def around(lat: float, lon: float) -> List[Dict[str, Any]]:
    """What the stations near a place measure now, nearest first, for the event
    page's small map. Asked for at most every ten minutes per place, and only
    while somebody looks."""

    def dwd_point(station: Dict[str, Any]) -> Optional[Tuple[Dict[str, Any], WeatherPoint]]:
        try:
            return station, observations.fetch_current(station["id"])
        except Exception as exc:  # noqa: BLE001 - one station fewer
            logger.debug("No report from %s: %s", station["id"], exc)
            return None

    def fetch() -> List[Dict[str, Any]]:
        found: List[Tuple[Dict[str, Any], WeatherPoint]] = []
        near = nearby(lat, lon, limit=AROUND_DWD, max_km=AROUND_KM)["dwd"]
        if near:
            with ThreadPoolExecutor(max_workers=AROUND_DWD) as pool:
                found += [pair for pair in pool.map(dwd_point, near) if pair]
        if settings.observing.noaa:
            try:
                found += reporting_near(lat, lon, AROUND_KM)
            except Exception as exc:  # noqa: BLE001
                logger.warning("METARs for the station map unavailable: %s", exc)
        oldest = datetime.now(timezone.utc) - timedelta(hours=2)
        out: List[Dict[str, Any]] = []
        for station, point in sorted(found, key=lambda pair: pair[0]["km"]):
            if point.temperature is None or math.isnan(point.temperature) or point.time < oldest:
                continue
            if any(_km(station["lat"], station["lon"], s["lat"], s["lon"]) < AROUND_APART_KM for s in out):
                continue
            out.append({
                "name": station["name"], "source": station["source"], "km": station["km"],
                "lat": round(station["lat"], 4), "lon": round(station["lon"], 4),
                "temperature": round(point.temperature, 1), "time": point.time.isoformat(),
                # What the small map writes beside it (2026-12-07): the dew
                # point, the wind and where it comes from, the last hour's
                # rain. None where the station does not say (a METAR outside
                # the US has no rain gauge reading, a variable wind no
                # direction).
                "dewpoint": _reading(point.dewpoint, 1),
                "wind_speed_kmh": _reading(None if point.wind_speed is None else point.wind_speed * 3.6, 0),
                "wind_direction": _reading(point.wind_direction, 0),
                "rain_1h": _reading(point.precipitation, 1),
            })
        return out[:AROUND_MOST]

    return cache.get_or_fetch(f"around:{lat:.2f},{lon:.2f}", AROUND_TTL, fetch)
