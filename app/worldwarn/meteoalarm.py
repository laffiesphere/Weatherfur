"""Europe's warnings through MeteoAlarm (2026-12-26).

EUMETNET's MeteoAlarm collects the warnings of its member services in one
format and one colour scale. docs/research/models/europe-warnings.md compares
it with the services' own feeds. This module is everything that is
MeteoAlarm's own; a new country is one row in app/worldwarn/policy.py.

- ``alerts`` reads one country: a single JSON document with every warning in
  all its languages. If that fails, or is far too large (the Netherlands,
  where Rijkswaterstaat files 16,000 "green" reports), the Atom feed and its
  CAP files are read instead.
- ``level`` is the colour the issuer gave. Green means "nothing to be aware
  of" and is never shown as a warning.
- ``codes_at`` finds the warning regions a venue lies in, for the services
  that name regions by code (EMMA_ID, NUTS) instead of drawing them. Like
  BoM's table, MeteoAlarm's list of regions is fetched by each site into its
  own data directory and not shipped: its terms license the warnings for
  passing on, and do not mention the shapes.

The terms (meteoalarm.org, "Terms and Conditions", section 5) ask for: the
warning unchanged, the service's name, the time of issue, a link to
meteoalarm.org, the ``DISCLAIMER``, and never more than ten minutes' delay.
"""

from __future__ import annotations

import csv
import gzip
import html
import io
import json
import logging
import math
import re
import threading
import time
from typing import Any, Callable, Dict, Iterator, List, Optional, Set, Tuple

from app.worldwarn import cap

logger = logging.getLogger(__name__)

JSON_URL = "https://feeds.meteoalarm.org/api/v1/warnings/feeds-{slug}"
ATOM_URL = "https://feeds.meteoalarm.org/feeds/meteoalarm-legacy-atom-{slug}"
HOME = "https://meteoalarm.org/en/live/"
CREDIT = "EUMETNET – MeteoAlarm"
#: Word for word from the terms; the English version is the binding one.
DISCLAIMER = (
    "Time delays between this website and the www.meteoalarm.org website are possible. "
    "For the most up-to-date awareness information as published by the participating National "
    "Meteorological and Hydrological Services, please refer to www.meteoalarm.org."
)

#: Read again after this long, and never passed on older than ``STALE_S``:
#: the terms allow five minutes' delay on average and ten at most, and the
#: pages and the API keep an answer for some minutes themselves.
TTL_S = 120
STALE_S = 300
MAX_JSON_BYTES = 12 * 1024 * 1024

LEVEL_COLOURS = {2: "#ffda22", 3: "#ff9300", 4: "#ff0000"}  # MeteoAlarm Style Guide v1.0, 2.1
LEVEL_SEVERITY = {1: "minor", 2: "moderate", 3: "severe", 4: "extreme"}
#: awareness_type (CAP Profile v2.0, 2.2.17) -> the site's warning kinds.
TYPE_KINDS = {
    1: "wind", 2: "snow", 3: "thunderstorm", 4: "fog", 5: "heat", 6: "frost", 7: "coast", 8: "other",
    9: "other", 10: "rain", 12: "rain", 13: "rain", 14: "coast", 15: "other",
}


class MeteoAlarmError(RuntimeError):
    pass


# ------------------------------------------------------------ the warnings


def _list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else [] if value is None else [value]


def _line(value: Any, limit: int = 300) -> str:
    # Some services escape twice ("Στερεά &amp; Εύβοια"): shown as text, never as HTML.
    return " ".join(html.unescape(str(value or "")).split())[:limit]


def _block(value: Any) -> str:
    lines = [" ".join(line.split()) for line in html.unescape(str(value or "")).strip().splitlines()]
    return "\n".join(line for line in lines if line)[:4000]


def _alert(raw: Dict[str, Any]) -> Dict[str, Any]:
    """One alert of the JSON document in the shape ``cap.parse`` gives."""
    infos = []
    for info in _list(raw.get("info")):
        areas = []
        for area in _list(info.get("area")):
            shapes = [cap.polygon(str(p)) for p in _list(area.get("polygon"))]
            circles = [cap.circle(str(c)) for c in _list(area.get("circle"))]
            areas.append({
                "desc": _line(area.get("areaDesc"), 2000),
                "polygons": [p for p in shapes if p],
                "circles": [c for c in circles if c],
                "geocodes": [(_line(g.get("valueName")), _line(g.get("value"))) for g in _list(area.get("geocode"))],
            })
        infos.append({
            "language": (_line(info.get("language")) or "en-GB").lower(),
            "category": _line((_list(info.get("category")) or [""])[0]).lower(),
            "event": _line(info.get("event"), 200),
            "response": [_line(r).lower() for r in _list(info.get("responseType"))],
            "urgency": _line(info.get("urgency")).lower(),
            "severity": _line(info.get("severity")).lower(),
            "certainty": _line(info.get("certainty")).lower(),
            "effective": cap.parse_time(_line(info.get("effective"))),
            "onset": cap.parse_time(_line(info.get("onset"))),
            "expires": cap.parse_time(_line(info.get("expires"))),
            "sender_name": _line(info.get("senderName"), 200),
            "headline": _line(info.get("headline")),
            "description": _block(info.get("description")),
            "instruction": _block(info.get("instruction")),
            "web": _line(info.get("web"), 500),
            "parameters": {_line(p.get("valueName")): _line(p.get("value")) for p in _list(info.get("parameter"))},
            "areas": areas,
        })
    return {
        "identifier": _line(raw.get("identifier")),
        "sender": _line(raw.get("sender")),
        "sent": cap.parse_time(_line(raw.get("sent"))),
        "status": _line(raw.get("status")).lower(),
        "msg_type": _line(raw.get("msgType")).lower(),
        "scope": _line(raw.get("scope")).lower(),
        "references": cap.references(str(raw.get("references") or "")),
        "infos": infos,
        "url": "",
    }


def parse(body: bytes) -> List[Dict[str, Any]]:
    """Every alert of a country's JSON document. One alert that cannot be read
    fails the whole document: a list with a hole must not pass for complete."""
    try:
        found = json.loads(body)["warnings"]
        return [_alert(item["alert"]) for item in found]
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise MeteoAlarmError(f"not the document expected: {type(exc).__name__} {exc}") from None


def alerts(slug: str, fetch: Callable[[str, int], bytes], atom_only: bool = False) -> Dict[str, Any]:
    """The country's alerts now, and how they were read."""
    from app.worldwarn import feeds  # noqa: PLC0415

    if not atom_only:
        try:
            found = parse(fetch(JSON_URL.format(slug=slug), MAX_JSON_BYTES))
            return {"alerts": feeds.current(found), "items": len(found), "url": JSON_URL.format(slug=slug)}
        except Exception as exc:  # noqa: BLE001 - the documented feed is still there
            logger.warning("MeteoAlarm's JSON for %s unreadable, reading the Atom feed: %s", slug, exc)
    url = ATOM_URL.format(slug=slug)
    result = feeds.read_feed(url, fetch=fetch, window_h=None, max_new=2000)
    if result["unreadable"] or result["left"]:
        raise MeteoAlarmError(f"{result['unreadable'] + result['left']} of {result['recent']} warnings unread")
    return {"alerts": result["alerts"], "items": result["items"], "url": url}


def _number(info: Dict[str, Any], name: str) -> int:
    found = re.match(r"\s*(\d+)\s*;", info["parameters"].get(name, ""))
    return int(found.group(1)) if found else 0


def level(info: Dict[str, Any]) -> int:
    """1 green, 2 yellow, 3 orange, 4 red, as the issuer set it; from the CAP
    severity where the parameter is missing."""
    number = _number(info, "awareness_level")
    if number in LEVEL_SEVERITY:
        return number
    return {"extreme": 4, "severe": 3}.get(info["severity"], 2)


def awareness_type(info: Dict[str, Any]) -> int:
    return _number(info, "awareness_type")


def is_warning(info: Dict[str, Any]) -> bool:
    """Not green, and not the "all clear" that ends a warning early."""
    return level(info) > 1 and "allclear" not in info["response"]


# ------------------------------------------------------------ the regions

FILES_URL = "https://gitlab.com/api/v4/projects/meteoalarm-pm-group%2Fdocuments/repository/tree?per_page=100"
RAW_URL = "https://gitlab.com/meteoalarm-pm-group/documents/-/raw/master/{name}"
SHAPES_NAME = re.compile(r"^MeteoAlarm_Geocodes_\d{4}_\d{2}_\d{2}\.json$")
ALIASES_NAME = re.compile(r"^MeteoAlarm_Geocodes-Aliases_\d{4}_\d{2}_\d{2}\.csv$")
#: The codes alone, for a start without reading the shapes again.
CODES_FILE = "meteoalarm_codes.json"
MAX_SHAPES_BYTES = 80 * 1024 * 1024
#: A venue outside every land region (the outlines are coarse: Helsinki lies
#: 3 km out at sea) takes the nearest within this many km; and the shore
#: region this close, if any.
NEAR_LAND_KM = 10.0
NEAR_SEA_KM = 3.0

#: Regions numbered from 800 are stretches of sea and shore. Austria's are
#: ordinary districts (AT801 is Bludenz).
SEA = re.compile(r"^EMMA_ID:(?!AT)[A-Z]{2}8\d\d$")
#: Coastal event, flood, rain flood: what a shore region says to a town on it.
#: Its gale warnings are for ships.
SHORE_TYPES = (7, 12, 13)

_lock = threading.Lock()
#: GitLab refuses callers who ask for the list of files too often.
LIST_KEEP_S = 86400
_held: Dict[str, Any] = {"asked": 0.0, "name": "", "shapes": b"", "aliases": {}, "codes": {}}


def _features(text: str) -> Iterator[Dict[str, Any]]:
    """The regions one by one: the whole file at once would take several
    hundred MB of memory."""
    decoder = json.JSONDecoder()
    at = text.index("[", text.index('"features"')) + 1
    while True:
        while text[at] in " \r\n\t,":
            at += 1
        if text[at] == "]":
            return
        feature, at = decoder.raw_decode(text, at)
        yield feature


def _directory():
    from app.config import data_dir  # noqa: PLC0415

    return data_dir()


def _hold(name: str, packed: bytes, aliases_csv: str) -> None:
    aliases: Dict[str, List[str]] = {}
    for row in csv.DictReader(io.StringIO(aliases_csv)):
        aliases.setdefault(row["CODE"], []).append(f"{row['ALIAS_TYPE']}:{row['ALIAS_CODE']}".upper())
    codes: Dict[str, Set[str]] = {}
    for feature in _features(gzip.decompress(packed).decode("utf-8")):
        p = feature["properties"]
        codes.setdefault(p["country"], set()).update(_qualified(p, aliases))
    if not codes:
        raise MeteoAlarmError("the list of regions is empty")
    _held.update(name=name, shapes=packed, aliases=aliases, codes=codes)


def _qualified(properties: Dict[str, Any], aliases: Dict[str, List[str]]) -> List[str]:
    """A region's codes with their type: Germany's EMMA_ID DE112 and its NUTS3
    DE112 are two different places."""
    return [f"{properties['type']}:{properties['code']}".upper(), *aliases.get(properties["code"], [])]


def _regions(fetch: Callable[[str, int], bytes]) -> None:
    """Hold the newest list of regions, from the data directory when it is
    already there. Called with the lock held."""
    if _held["name"] and time.time() - _held["asked"] < LIST_KEEP_S:
        return
    _held["asked"] = time.time()
    directory = _directory()
    stored = sorted(directory.glob("MeteoAlarm_Geocodes_*.json.gz")) if directory else []
    try:
        names = [str(item.get("name", "")) for item in json.loads(fetch(FILES_URL, 1024 * 1024))]
        name = max(n for n in names if SHAPES_NAME.match(n))
        aliases_name = max(n for n in names if ALIASES_NAME.match(n))
    except Exception as exc:  # noqa: BLE001 - what is held or stored still serves
        if _held["name"]:
            return
        if not stored:
            raise
        logger.warning("MeteoAlarm's list of files unreadable, using %s: %s", stored[-1].name, exc)
        name, aliases_name = stored[-1].name[:-3], ""
    if _held["name"] == name:
        return
    shapes_file = directory / f"{name}.gz" if directory else None
    aliases_file = directory / f"{name[:-5]}.aliases.csv" if directory else None
    if shapes_file is not None and shapes_file.exists() and aliases_file.exists():
        _hold(name, shapes_file.read_bytes(), aliases_file.read_text(encoding="utf-8"))
        return
    if not aliases_name:
        raise MeteoAlarmError("the stored list of regions is incomplete")
    packed = gzip.compress(fetch(RAW_URL.format(name=name), MAX_SHAPES_BYTES), 6)
    aliases_csv = fetch(RAW_URL.format(name=aliases_name), 4 * 1024 * 1024).decode("utf-8-sig")
    _hold(name, packed, aliases_csv)
    if shapes_file is None:
        return
    try:
        aliases_file.write_text(aliases_csv, encoding="utf-8")
        temporary = shapes_file.with_suffix(".tmp")
        temporary.write_bytes(packed)
        temporary.replace(shapes_file)
        (directory / CODES_FILE).write_text(
            json.dumps({country: sorted(items) for country, items in _held["codes"].items()}), encoding="utf-8")
        for old in stored:
            if old != shapes_file:
                old.unlink(missing_ok=True)
                (directory / f"{old.name[:-8]}.aliases.csv").unlink(missing_ok=True)
    except OSError as exc:  # held in memory all the same
        logger.warning("MeteoAlarm's list of regions not stored: %s", exc)


def _polygons(geometry: Dict[str, Any]) -> List[List[List[Tuple[float, float]]]]:
    """GeoJSON (lon, lat) -> per polygon its rings as (lat, lon)."""
    found = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
    return [[[(p[1], p[0]) for p in ring] for ring in polygon] for polygon in found]


def _inside(polygons: List[List[List[Tuple[float, float]]]], lat: float, lon: float) -> bool:
    # Odd number of rings around the point: inside, and not in a hole.
    return any(sum(cap.in_polygon(lat, lon, ring) for ring in rings) % 2 for rings in polygons)


def _ring_km(ring: List[Tuple[float, float]], lat: float, lon: float) -> float:
    """How far the point is from the outline, on a map flat around the point;
    infinite for one plainly too far to matter."""
    kx, ky = 111.2 * math.cos(math.radians(lat)), 111.2
    ys, xs = [p[0] for p in ring], [p[1] for p in ring]
    reach_y, reach_x = NEAR_LAND_KM / ky, NEAR_LAND_KM / kx
    if min(ys) - reach_y > lat or max(ys) + reach_y < lat or min(xs) - reach_x > lon or max(xs) + reach_x < lon:
        return math.inf
    best = math.inf
    for (y1, x1), (y2, x2) in zip(ring, ring[1:]):
        ax, ay, dx, dy = (x1 - lon) * kx, (y1 - lat) * ky, (x2 - x1) * kx, (y2 - y1) * ky
        along = max(0.0, min(1.0, -(ax * dx + ay * dy) / ((dx * dx + dy * dy) or 1e-12)))
        best = min(best, math.hypot(ax + along * dx, ay + along * dy))
    return best


def codes_at(lat: float, lon: float, country: str,
             fetch: Optional[Callable[[str, int], bytes]] = None) -> Dict[str, Any]:
    """The regions the point lies in: ``{"codes", "label"}``, on land and, at
    the coast, the stretch of shore; the nearest one (``NEAR_LAND_KM``,
    ``NEAR_SEA_KM``) where the point is in none. No codes where MeteoAlarm lists none for
    the country: its warnings carry shapes."""
    from app.worldwarn import feeds  # noqa: PLC0415

    with _lock:
        _regions(fetch or feeds._get)  # noqa: SLF001
        packed, aliases = _held["shapes"], _held["aliases"]
    inside: Dict[bool, List[Dict[str, Any]]] = {True: [], False: []}
    nearest: Dict[bool, Tuple[float, Optional[Dict[str, Any]]]] = {
        True: (NEAR_SEA_KM, None), False: (NEAR_LAND_KM, None)}
    for feature in _features(gzip.decompress(packed).decode("utf-8")):
        p = feature["properties"]
        if p["country"] != country:
            continue
        sea = is_sea(f"{p['type']}:{p['code']}")
        polygons = _polygons(feature["geometry"])
        if _inside(polygons, lat, lon):
            inside[sea].append(p)
        elif not inside[sea]:
            distance = min((_ring_km(rings[0], lat, lon) for rings in polygons), default=math.inf)
            if distance < nearest[sea][0]:
                nearest[sea] = (distance, p)
    chosen = [p for sea in (False, True) for p in (inside[sea] or [nearest[sea][1]]) if p]
    codes: List[str] = []
    for p in chosen:
        codes += [c for c in _qualified(p, aliases) if c not in codes]
    return {"codes": codes, "label": " / ".join(str(p["name"]) for p in chosen)}


def is_sea(code: str) -> bool:
    return bool(SEA.match(code.upper()))


def known_codes(country: str) -> Set[str]:
    """Every region code of the country, or nothing while no list was read."""
    if not _held["codes"]:
        directory = _directory()
        try:
            stored = json.loads((directory / CODES_FILE).read_text(encoding="utf-8")) if directory else {}
            _held["codes"] = {code: set(items) for code, items in stored.items()}
        except (OSError, ValueError, AttributeError):
            pass
    return _held["codes"].get(country, set())


def reset() -> None:
    """For the tests."""
    with _lock:
        _held.update(asked=0.0, name="", shapes=b"", aliases={}, codes={})
