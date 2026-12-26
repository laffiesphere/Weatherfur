"""CAP 1.2 alerts, read as hostile input (2026-12-22).

The Common Alerting Protocol is what most national weather services publish
their warnings in. This reads one CAP document into plain dicts, picks the
best language, and says whether a point lies in one of its areas. Nothing
here fetches: app/worldwarn/feeds.py does.

Refused outright: a DOCTYPE (no entities, no external anything), more than
``MAX_BYTES``, anything that is not a CAP ``alert``.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from xml.etree import ElementTree as ET

MAX_BYTES = 512 * 1024
NS = {"cap": "urn:oasis:names:tc:emergency:cap:1.2"}
CAP_NAMESPACES = ("urn:oasis:names:tc:emergency:cap:1.2", "urn:oasis:names:tc:emergency:cap:1.1")

SEVERITIES = {"minor": 1, "moderate": 2, "severe": 3, "extreme": 4}
#: The colours DWD's warnings already use, by severity (app/dwd/warnings.py).
COLOURS = {"minor": "#ffeb3b", "moderate": "#fb8c00", "severe": "#e53935", "extreme": "#8e24aa"}

#: Event words -> the site's warning kinds (app/dwd/warnings.py TYPES). First
#: match wins, so the specific comes before the general. English, Spanish,
#: Portuguese, French, Indonesian and Chinese, as the feeds write them.
KIND_WORDS: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("thunderstorm", ("thunder", "tormenta", "trovoada", "tempestade", "orage", "petir", "雷", "hail", "granizo", "granizo", "tornado")),
    ("heat", ("heat", "calor", "canícula", "temperatura alta", "temperaturas altas", "altas temperaturas", "chaleur", "panas", "高温")),
    ("snow", ("snow", "winter", "nieve", "nevada", "neve", "neige", "blizzard", "雪", "なだれ")),
    ("ice_rain", ("freezing rain", "lluvia engelante", "verglas")),
    ("ice", ("ice", "hielo", "helada", "gelo", "glace", "icy", "道路结冰", "着氷")),
    ("frost", ("frost", "geada", "gel", "霜冻", "cold", "frío", "frio", "low temperature", "baja temperatura", "寒潮", "低温", "低溫", "寒流", "霜")),
    ("fog", ("fog", "niebla", "neblina", "nevoeiro", "brouillard", "kabut", "雾", "霧")),
    ("coast", ("coastal", "storm surge", "surf", "swell", "marejada", "oleaje", "ressaca", "gelombang", "tide", "风暴潮", "海浪", "波浪", "高潮")),
    ("wind", ("wind", "viento", "vento", "vent", "gale", "storm", "cyclone", "hurricane", "huracán", "furacão", "typhoon", "台风", "大风", "強風", "暴風", "颱風", "angin", "zonda", "pampero", "ventania", "vendaval")),
    ("rain", ("rain", "lluvia", "chuva", "pluie", "hujan", "flood", "inundación", "inundação", "enchente", "crue", "banjir", "暴雨", "大雨", "豪雨", "洪水", "precipitation", "precipitación", "lluvias", "chuvas", "acumulado")),
    ("uv", ("uv", "ultraviolet", "ultravioleta")),
)


#: Official, but for farmers, not for anyone at a con: listed, never "danger".
INFO_ONLY = re.compile(r"\bgraziers?\b|\bsheep\b", re.IGNORECASE)


def info_only(*texts: str) -> bool:
    return bool(INFO_ONLY.search(" ".join(texts)))


class CapError(ValueError):
    """Not a CAP document this reader accepts."""


def _text(node: Optional[ET.Element], path: str) -> str:
    if node is None:
        return ""
    found = node.find(path, NS)
    return " ".join((found.text or "").split()) if found is not None and found.text else ""


def _block(node: Optional[ET.Element], path: str) -> str:
    """Like _text but keeps the line breaks of a description."""
    if node is None:
        return ""
    found = node.find(path, NS)
    if found is None or not found.text:
        return ""
    lines = [" ".join(line.split()) for line in found.text.strip().splitlines()]
    return "\n".join(line for line in lines if line)[:4000]


def parse_time(value: str) -> Optional[datetime]:
    value = (value or "").strip()
    if not value:
        return None
    try:
        when = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def _normalise_namespace(body: bytes) -> bytes:
    """CAP 1.1 is close enough to read with the 1.2 paths."""
    return body.replace(CAP_NAMESPACES[1].encode(), CAP_NAMESPACES[0].encode())


def parse(body: bytes) -> Dict[str, Any]:
    """One CAP document as a dict, or CapError."""
    if len(body) > MAX_BYTES:
        raise CapError("too large")
    head = body[:2048].lower()
    if b"<!doctype" in head or b"<!entity" in body.lower():
        raise CapError("a DOCTYPE or entity: refused")
    try:
        root = ET.fromstring(_normalise_namespace(body))
    except ET.ParseError as exc:
        raise CapError(f"not XML: {exc}") from None
    if root.tag != f"{{{NS['cap']}}}alert":
        raise CapError("not a CAP alert")
    alert: Dict[str, Any] = {
        "identifier": _text(root, "cap:identifier"),
        "sender": _text(root, "cap:sender"),
        "sent": parse_time(_text(root, "cap:sent")),
        "status": _text(root, "cap:status").lower(),
        "msg_type": _text(root, "cap:msgType").lower(),
        "scope": _text(root, "cap:scope").lower(),
        "references": references(_text(root, "cap:references")),
        "infos": [],
    }
    for info in root.findall("cap:info", NS)[:8]:
        areas = []
        for area in info.findall("cap:area", NS)[:200]:
            areas.append({
                "desc": _text(area, "cap:areaDesc"),
                "polygons": [p for p in (polygon(e.text or "") for e in area.findall("cap:polygon", NS)[:50]) if p],
                "circles": [c for c in (circle(e.text or "") for e in area.findall("cap:circle", NS)[:50]) if c],
                "geocodes": [
                    (_text(g, "cap:valueName"), _text(g, "cap:value"))
                    for g in area.findall("cap:geocode", NS)[:200]
                ],
            })
        parameters = {
            _text(p, "cap:valueName"): _text(p, "cap:value") for p in info.findall("cap:parameter", NS)[:50]
        }
        alert["infos"].append({
            "language": (_text(info, "cap:language") or "en-US").lower(),
            "category": _text(info, "cap:category").lower(),
            "event": _text(info, "cap:event")[:200],
            "response": [(e.text or "").strip().lower() for e in info.findall("cap:responseType", NS)[:10]],
            "urgency": _text(info, "cap:urgency").lower(),
            "severity": _text(info, "cap:severity").lower(),
            "certainty": _text(info, "cap:certainty").lower(),
            "effective": parse_time(_text(info, "cap:effective")),
            "onset": parse_time(_text(info, "cap:onset")),
            "expires": parse_time(_text(info, "cap:expires")),
            "sender_name": _text(info, "cap:senderName")[:200],
            "headline": _text(info, "cap:headline")[:300],
            "description": _block(info, "cap:description"),
            "instruction": _block(info, "cap:instruction"),
            "web": _text(info, "cap:web")[:500],
            "parameters": parameters,
            "areas": areas,
        })
    if not alert["infos"]:
        raise CapError("no info block")
    return alert


def references(text: str) -> List[str]:
    """CAP references: space-separated "sender,identifier,sent" triples. The
    identifiers are what supersedes what."""
    out = []
    for triple in text.split():
        parts = triple.split(",")
        if len(parts) >= 2 and parts[1]:
            out.append(parts[1])
    return out


def polygon(text: str) -> Optional[List[Tuple[float, float]]]:
    """A CAP polygon: "lat,lon lat,lon ..." (at least four pairs, closed)."""
    points = []
    for pair in text.split()[:5000]:
        try:
            lat, lon = (float(v) for v in pair.split(",")[:2])
        except ValueError:
            return None
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return None
        points.append((lat, lon))
    return points if len(points) >= 3 else None


def circle(text: str) -> Optional[Tuple[float, float, float]]:
    """A CAP circle: "lat,lon radius_km"."""
    try:
        centre, radius = text.split()
        lat, lon = (float(v) for v in centre.split(","))
        return lat, lon, float(radius)
    except ValueError:
        return None


def in_polygon(lat: float, lon: float, points: Sequence[Tuple[float, float]]) -> bool:
    """Ray casting on latitude/longitude: good enough for warning areas, which
    are drawn on the same flat picture of the map."""
    inside = False
    j = len(points) - 1
    for i in range(len(points)):
        yi, xi = points[i]
        yj, xj = points[j]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def _km(a_lat: float, a_lon: float, b_lat: float, b_lon: float) -> float:
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = p2 - p1, math.radians(b_lon - a_lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0 * 2 * math.asin(min(1.0, math.sqrt(h)))


def area_holds(area: Dict[str, Any], lat: float, lon: float, codes: Iterable[str] = ()) -> bool:
    """Whether one CAP area covers the point, or names one of ``codes``."""
    if any(in_polygon(lat, lon, p) for p in area["polygons"]):
        return True
    if any(_km(lat, lon, c[0], c[1]) <= c[2] for c in area["circles"]):
        return True
    wanted = {str(c).strip().upper() for c in codes if str(c).strip()}
    # A code may be wanted with its type ("NUTS3:FR101"), where two lists use
    # the same letters for different places (app/worldwarn/meteoalarm.py).
    return bool(wanted) and any(
        value.upper() in wanted or f"{name}:{value}".upper() in wanted for name, value in area["geocodes"])


def placeable(info: Dict[str, Any]) -> bool:
    """Whether the info has any shape to test a point against."""
    return any(a["polygons"] or a["circles"] for a in info["areas"])


def usable_area(info: Dict[str, Any], area: Dict[str, Any]) -> Dict[str, Any]:
    """The area without the half its issuer says not to use, where it gives
    both a shape and codes (MeteoAlarm CAP Profile v2.0, 2.2.22)."""
    choice = info["parameters"].get("use_polygon_over_geocode", "").strip().lower()
    if choice == "true" and area["polygons"]:
        return {**area, "geocodes": []}
    if choice == "false" and area["geocodes"]:
        return {**area, "polygons": [], "circles": []}
    return area


def ended(info: Dict[str, Any]) -> bool:
    """Whether the block says its danger is over: an "all clear"."""
    return "allclear" in info["response"] or info["urgency"] == "past"


def infos_for(alert: Dict[str, Any], lang: str) -> List[Dict[str, Any]]:
    """Every info block in the language of ``best_info``: one alert may warn
    of several levels, times or areas, each in a block of its own."""
    if not alert["infos"]:
        return []
    language = best_info(alert, lang)["language"]
    return [info for info in alert["infos"] if info["language"] == language]


def best_info(alert: Dict[str, Any], lang: str) -> Dict[str, Any]:
    """The info block in the reader's language, else English, else the first."""
    infos = alert["infos"]
    for want in (lang, "en"):
        for info in infos:
            if info["language"].split("-")[0] == want:
                return info
    return infos[0]


def _pattern(words: Tuple[str, ...]) -> "re.Pattern[str]":
    # Whole words for the Latin scripts ("ice" is not in "notice"); Chinese
    # has no spaces, so its words match anywhere.
    parts = [re.escape(w.strip()) if not w.isascii() else rf"\b{re.escape(w.strip())}" for w in words]
    return re.compile("|".join(parts))


_KIND_PATTERNS = tuple((kind, _pattern(words)) for kind, words in KIND_WORDS)


def kind_of(*texts: str) -> str:
    joined = " ".join(texts).lower()
    for kind, pattern in _KIND_PATTERNS:
        if pattern.search(joined):
            return kind
    return "other"


def severity_of(info: Dict[str, Any]) -> str:
    """CAP severity; "unknown" counts as minor. SAWS puts its impact level in
    a parameter ("Warning Level 6"): read where it says more."""
    severity = info["severity"] if info["severity"] in SEVERITIES else "minor"
    level_text = " ".join(f"{k} {v}" for k, v in info["parameters"].items()).lower()
    found = re.search(r"warning level\s*(\d+)", level_text)
    if found:
        n = int(found.group(1))
        by_level = "extreme" if n >= 9 else "severe" if n >= 7 else "moderate" if n >= 4 else "minor"
        if SEVERITIES[by_level] > SEVERITIES[severity]:
            severity = by_level
    return severity
