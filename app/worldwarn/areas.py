"""Warning area codes for a place, from its coordinates (2026-12-22).

Where the official warnings name their areas by code instead of drawing
them (app/worldwarn/policy.py, ``shapes=False``, and Japan), an event needs
the codes of the areas it lies in. Each country's own services answer that:

- **Japan** (JMA municipality, ``1310100``): GSI, the national survey's
  reverse geocoder, gives the municipality's 5-digit code; JMA's is that
  plus ``00``; a designated city's wards are warned as the city, or as all
  its parts where JMA splits it (``japan_codes``). Always checked against
  the municipalities JMA's own reports list (app/worldwarn/jma.py).
- **Taiwan** (``Taiwan_Geocode_103``, the township, ``6300200``): NLSC, the
  land survey's township and village lookup. Its village code
  ``63000020001`` is county ``63000``, township ``020``; the geocode is the
  county and the township's first two digits, for the six special
  municipalities (``xx000``) their first three digits, the two, and ``00``.
- **Australia** (BoM AMOC, ``VIC_PW007``): BoM's list of its forecast
  locations (spatial data IDM00013, one table of 1,475 places, each with the
  codes of the districts it lies in). The nearest place to the venue gives
  them. BoM's terms allow no passing on, so the table is fetched by each
  site into its own data directory, never shipped.
- **Mainland China** (CPEAS, 12 digits, ``310101000000``): OpenStreetMap's
  county boundary carries the national division code (``ref:admin:CN``);
  the county's, its city's and its province's codes are kept, since CMA
  warns at all three levels.

``find`` asks the service now (the admin does, on a pin drop). ``known``
answers from what was found before, and starts a lookup in the background
for a place nobody asked about yet, so events entered without codes get
theirs by themselves.
"""

from __future__ import annotations

import json
import logging
import math
import struct
import threading
import time
import urllib.request
from typing import Any, Dict, List, Optional, Tuple
from xml.etree import ElementTree as ET

from app.dwd.client import get_session
from app.worldwarn import meteoalarm, policy

logger = logging.getLogger(__name__)

#: Countries whose warnings are found by code only, and whose codes the admin
#: writes into the event. MeteoAlarm's change now and then, so they are
#: looked up again instead (``FINDERS`` holds them all).
NEEDS = ("JP", "TW", "AU", "CN")

GSI_URL = "https://mreversegeocoder.gsi.go.jp/reverse-geocoder/LonLatToAddress?lat={lat:.5f}&lon={lon:.5f}"
NLSC_URL = "https://api.nlsc.gov.tw/other/TownVillagePointQuery/{lon:.5f}/{lat:.5f}"
BOM_URL = "ftp://ftp.bom.gov.au/anon/home/adfd/spatial/IDM00013.dbf"
BOM_KEEP_S = 30 * 86400
#: A BoM forecast location farther than this from the venue is not its place.
BOM_MAX_KM = 60.0
TIMEOUT = 15
#: A failed lookup is tried again after this long; a found one is kept
#: this long before it is checked again.
RETRY_S = 6 * 3600
KEEP_S = 90 * 86400
KEEP_METEOALARM_S = 2 * 86400
SPECIAL_MUNICIPALITIES = ("63000", "64000", "65000", "66000", "67000", "68000")

_lock = threading.Lock()
_running: set = set()
_memory: Dict[str, Dict[str, Any]] = {}
_bom: Dict[str, Any] = {"rows": None, "at": 0.0}


# ------------------------------------------------------------ per country


def japan_codes(muni: str, reports: Dict[str, Dict[str, Any]]) -> List[str]:
    """A municipality's 5-digit code -> JMA's codes for it, as JMA's own
    reports list them (app/worldwarn/jma.py).

    Most are the code plus ``00``. The wards of a designated city (Osaka's
    Kita-ku 27127) are warned as their city (Osaka, 2710000): the city is the
    nearest listed code at or below the ward's in the same prefecture, in
    the 1xx range the designated cities and their wards share. JMA splits a
    few big cities (Yokohama north and south, 1410011 and 1410012) in a way
    a ward's code cannot tell apart: then all the parts, so a warning for
    the venue is never missed."""
    from app.worldwarn import jma  # noqa: PLC0415

    exact = muni + "00"
    if jma.area(exact, reports):
        return [exact]
    listed = {code for report in reports.values() for code in report["areas"] if len(code) == 7}
    if muni[2] == "1":
        cities = sorted({c[:5] for c in listed if c[:2] == muni[:2] and c[2] == "1" and c[:5] <= muni})
        if cities:
            return sorted(c for c in listed if c[:5] == cities[-1])[:6]
    return []


def _japan(lat: float, lon: float) -> Dict[str, Any]:
    response = get_session().get(GSI_URL.format(lat=lat, lon=lon), timeout=TIMEOUT)
    response.raise_for_status()
    found = (response.json() or {}).get("results") or {}
    muni = str(found.get("muniCd") or "")
    if len(muni) != 5 or not muni.isdigit():
        return {"codes": [], "label": ""}
    from app.worldwarn import jma  # noqa: PLC0415

    held = jma.state()  # JMA's municipalities, read if they were not yet
    if held is None or not held["reports"]:
        raise RuntimeError("JMA's list of municipalities is not read yet")
    codes = japan_codes(muni, held["reports"])
    label = " / ".join(jma.area(c, held["reports"])["name"] for c in codes)
    return {"codes": codes, "label": label}


def taiwan_geocode(village_code: str) -> str:
    """NLSC's 11-digit village code -> CWA's 7-digit township geocode."""
    if len(village_code) != 11 or not village_code.isdigit():
        return ""
    county, town = village_code[:5], village_code[5:8]
    if county in SPECIAL_MUNICIPALITIES:
        return county[:3] + town[:2] + "00"
    return county + town[:2]


def _taiwan(lat: float, lon: float) -> Dict[str, Any]:
    response = get_session().get(NLSC_URL.format(lat=lat, lon=lon), timeout=TIMEOUT)
    response.raise_for_status()
    body = response.content
    if b"<!DOCTYPE" in body[:2048] or b"<!ENTITY" in body:
        raise ValueError("NLSC answered with a DTD")
    root = ET.fromstring(body)
    values = {child.tag.rsplit("}", 1)[-1]: (child.text or "").strip() for child in root}
    code = taiwan_geocode(values.get("villageCode", ""))
    label = (values.get("ctyName", "") + values.get("townName", "")).strip()
    return {"codes": [code] if code else [], "label": label}


def read_dbf(body: bytes) -> List[Dict[str, str]]:
    """The rows of a dBase III table, every field as text."""
    count, header, record = struct.unpack("<4xIHH", body[:12])
    fields = []
    for at in range(32, header - 1, 32):
        name = body[at:at + 11].split(b"\0")[0].decode("ascii", "replace")
        fields.append((name, body[at + 16]))
    rows = []
    for index in range(count):
        offset = header + index * record
        if body[offset:offset + 1] == b"*":  # deleted
            continue
        offset += 1
        row = {}
        for name, length in fields:
            row[name] = body[offset:offset + length].decode("latin-1").strip()
            offset += length
        rows.append(row)
    return rows


def _bom_rows() -> List[Dict[str, str]]:
    from app.config import data_dir  # noqa: PLC0415

    if _bom["rows"] is not None and time.time() - _bom["at"] < BOM_KEEP_S:
        return _bom["rows"]
    directory = data_dir()
    stored = directory / "bom_IDM00013.dbf" if directory else None
    body = b""
    if stored is not None and stored.exists() and time.time() - stored.stat().st_mtime < BOM_KEEP_S:
        body = stored.read_bytes()
    if not body:
        with urllib.request.urlopen(BOM_URL, timeout=60) as answer:  # noqa: S310 - fixed BoM address
            body = answer.read(8 << 20)
        if stored is not None:
            stored.write_bytes(body)
    _bom["rows"], _bom["at"] = read_dbf(body), time.time()
    return _bom["rows"]


def _km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 12742.0 * math.asin(min(1.0, math.sqrt(a)))


def australia_codes(rows: List[Dict[str, str]], lat: float, lon: float) -> Dict[str, Any]:
    best, nearest = BOM_MAX_KM, None
    for row in rows:
        if row.get("LAND_FLAG") != "1":
            continue
        try:
            distance = _km(lat, lon, float(row["LAT"]), float(row["LON"]))
        except (KeyError, ValueError):
            continue
        if distance < best:
            best, nearest = distance, row
    if nearest is None:
        return {"codes": [], "label": ""}
    codes: List[str] = []
    for key in ("AAC", "AAC_PW", "AAC_FW", "AAC_ME"):
        for code in (nearest.get(key) or "").split():
            if code and code not in codes:
                codes.append(code)
    return {"codes": codes, "label": f"{nearest.get('PT_NAME', '')} ({round(best)} km)"}


def _australia(lat: float, lon: float) -> Dict[str, Any]:
    return australia_codes(_bom_rows(), lat, lon)


def china_codes(county: str) -> List[str]:
    """A 6-digit division code -> the county's, city's and province's CPEAS codes."""
    if len(county) != 6 or not county.isdigit():
        return []
    out: List[str] = []
    for code in (county, county[:4] + "00", county[:2] + "0000"):
        if code + "000000" not in out:
            out.append(code + "000000")
    return out


def _china(lat: float, lon: float) -> Dict[str, Any]:
    from app.cons import placeinfo  # noqa: PLC0415

    found = placeinfo.nominatim_details(lat, lon, zoom=8)
    if found is None:
        raise RuntimeError("Nominatim did not answer")
    county = str((found.get("extratags") or {}).get("ref:admin:CN") or "")
    return {"codes": china_codes(county), "label": str(found.get("name") or "")}


FINDERS = {"JP": _japan, "TW": _taiwan, "AU": _australia, "CN": _china}
SOURCES = {"JP": "GSI", "TW": "NLSC", "AU": "BoM", "CN": "OpenStreetMap"}


def _meteoalarm(country: str):
    return lambda lat, lon: meteoalarm.codes_at(lat, lon, country)


for _code, _row in policy.COUNTRIES.items():
    if _row.kind == "meteoalarm" and not _row.shapes:
        FINDERS[_code], SOURCES[_code] = _meteoalarm(_code), "MeteoAlarm"


# ------------------------------------------------------------ asking and keeping


def find(lat: float, lon: float, country: str) -> Optional[Dict[str, Any]]:
    """The codes now: ``{"codes", "label", "source"}``; ``codes`` empty when
    the place has none; None when the service could not be asked."""
    finder = FINDERS.get((country or "").upper())
    if finder is None:
        return {"codes": [], "label": "", "source": ""}
    try:
        found = finder(float(lat), float(lon))
    except Exception as exc:  # noqa: BLE001 - asked again later
        logger.warning("Warning area codes for %s at %.3f,%.3f: %s", country, lat, lon, exc)
        return None
    found["codes"] = [c for c in found["codes"] if c][:20]
    found["source"] = SOURCES[country.upper()]
    return found


def _key(lat: float, lon: float, country: str) -> str:
    return f"{country.upper()}:{lat:.3f},{lon:.3f}"


def _file():
    from app.config import data_dir  # noqa: PLC0415

    directory = data_dir()
    return directory / "area_codes.json" if directory else None


def _stored() -> Dict[str, Dict[str, Any]]:
    path = _file()
    if path is None or not path.exists():
        return _memory
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _store(key: str, entry: Dict[str, Any]) -> None:
    with _lock:
        data = _stored()
        data[key] = entry
        path = _file()
        if path is None:
            _memory[key] = entry
            return
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        temporary.replace(path)


def _lookup(key: str, lat: float, lon: float, country: str) -> None:
    try:
        found = find(lat, lon, country)
        entry = {"at": time.time(), "ok": found is not None}
        if found is None:
            with _lock:
                old = _stored().get(key) or {}
            if old.get("ok"):  # still the place's codes: only asked again sooner
                entry = {**old, "at": time.time() - _keep_s(country) + RETRY_S}
        else:
            entry.update(codes=found["codes"], label=found["label"], source=found["source"])
        _store(key, entry)
    finally:
        with _lock:
            _running.discard(key)


def _keep_s(country: str) -> float:
    return KEEP_METEOALARM_S if SOURCES.get(country.upper()) == "MeteoAlarm" else KEEP_S


def known(lat: float, lon: float, country: str) -> Optional[Tuple[str, ...]]:
    """The codes found before for this place, or None while none are known;
    a lookup starts in the background when there is none or it is old."""
    country = (country or "").upper()
    if country not in FINDERS:
        return None
    key = _key(lat, lon, country)
    with _lock:
        entry = _stored().get(key)
    age = time.time() - entry["at"] if entry else None
    due = entry is None or age > (_keep_s(country) if entry.get("ok") else RETRY_S)
    if due:
        with _lock:
            start = key not in _running
            _running.add(key)
        if start:
            threading.Thread(target=_lookup, args=(key, lat, lon, country), daemon=True,
                             name=f"area-codes-{country}").start()
    if entry and entry.get("ok") and entry.get("codes"):
        return tuple(entry["codes"])
    return None


def status() -> Dict[str, Any]:
    with _lock:
        return {key: {k: v for k, v in entry.items()} for key, entry in _stored().items()}


def reset() -> None:
    """For the tests."""
    with _lock:
        _memory.clear()
        _running.clear()
        _bom.update(rows=None, at=0.0)
