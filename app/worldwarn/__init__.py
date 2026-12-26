"""Official warnings outside Germany (2026-12-22).

``for_place(place, lang)`` gives the warnings in force or coming for a place
whose country has an entry in app/worldwarn/policy.py: the United States by
point from the National Weather Service, most others from their national
service's CAP feed (or WMO's copy of it). Germany keeps DWD by warning cell
(app/dwd/warnings.py); a place with warning cells never comes here.

Every warning is passed on as its issuer wrote it, with the issuer's name,
the time it was issued and a link to the original: what WMO and every
service in docs/research/models/DECISIONS.md ask of anyone who passes one on.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.config import settings
from app.dwd.client import TTLCache, get_session
from app.i18n import t
from app.models import Warning
from app.worldwarn import areas, cap, feeds, jma, meteoalarm, policy

logger = logging.getLogger(__name__)

NWS_URL = "https://api.weather.gov/alerts/active?point={lat:.4f},{lon:.4f}"
_nws_cache = TTLCache(max_entries=64)


def enabled() -> bool:
    return bool(getattr(settings, "world_warnings", None) is None or settings.world_warnings.enabled)


def _label(lang: str, kind: str, severity: str) -> str:
    return t(lang, "warning.label", kind=t(lang, f"kind.{kind}"), severity=t(lang, f"severity.{severity}"))


def _warning(info: Dict[str, Any], alert: Dict[str, Any], area: str, country: policy.Country, lang: str,
             source: str) -> Warning:
    severity = cap.severity_of(info)
    kind = cap.kind_of(info["event"], info["headline"])
    english = info["language"].startswith("en")
    return Warning(
        event=info["event"] or info["headline"] or _label(lang, kind, severity),
        # The issuer's own words where they are English; else a plain label
        # beside them, never a translation of them.
        event_en=info["event"] if english and info["event"] else _label(lang, kind, severity),
        headline=info["headline"],
        description=info["description"],
        instruction=info["instruction"],
        severity=severity,
        level=cap.SEVERITIES[severity],
        kind=kind,
        region=area[:200],
        start=info["onset"] or info["effective"] or alert["sent"],
        end=info["expires"],
        color=cap.COLOURS[severity],
        hazard=kind != "fog" and not cap.info_only(info["event"], info["headline"]),
        issuer=info["sender_name"] or country.issuer,
        sent=alert["sent"],
        web=_safe_web(info["web"]) or alert.get("url", "") or country.home,
        source=source,
        language=info["language"][:10],
    )


def _meteoalarm_warning(info: Dict[str, Any], alert: Dict[str, Any], area: str, country: policy.Country,
                        lang: str) -> Warning:
    """As MeteoAlarm's Style Guide v1.0 asks: colour and hazard in the title,
    everything else word for word, the service's name and the time of issue."""
    warning = _warning(info, alert, area, country, lang, "meteoalarm")
    level, hazard_type = meteoalarm.level(info), meteoalarm.awareness_type(info)
    warning.severity = meteoalarm.LEVEL_SEVERITY[level]
    warning.level = cap.SEVERITIES[warning.severity]
    warning.color = meteoalarm.LEVEL_COLOURS[level]
    if country.extra.get("issuer_from") == "row":
        warning.issuer = country.issuer
    if hazard_type in meteoalarm.TYPE_KINDS:
        warning.kind = meteoalarm.TYPE_KINDS[hazard_type]
        warning.event_en = t(lang, "awareness.title", level=t(lang, f"awareness.level.{level}"),
                             type=t(lang, f"awareness.type.{hazard_type}"))
    # Fog does not matter on foot, but only yellow fog is waved through as
    # harmless: the page then says "no danger", which orange or red is not.
    warning.hazard = not (warning.kind == "fog" and level <= 2)
    return warning


def _safe_web(url: str) -> str:
    url = (url or "").strip()
    return url if url.startswith(("https://", "http://")) and len(url) < 500 else ""


def _codes(place: Any, country: str) -> Tuple[str, ...]:
    """The event's own warning area codes, else the ones found for its
    place from its coordinates (app/worldwarn/areas.py)."""
    own = tuple(getattr(place, "warn_codes", ()) or ())
    if own or country not in areas.FINDERS:
        return own
    return areas.known(place.latitude, place.longitude, country) or ()


def _from_cap(place: Any, country: policy.Country, lang: str, now: datetime) -> Tuple[List[Warning], Optional[str]]:
    codes = _codes(place, country.code)
    if not country.shapes and not codes and country.kind != "meteoalarm":
        # Area codes only (BoM, CMA), and none set for this event: nothing
        # can be placed, and silence must not read as "no warnings".
        return [], None
    entry = feeds.alerts_for(country)
    if entry is None:
        return [], None
    read_at = entry.get("stale_since") or entry.get("at")
    if read_at and time.time() - read_at > country.stale_max_s:
        # Warnings from a list that could not be read for this long may be
        # over or changed: never pass them on (China's rule says so in as
        # many words, CMA Order 16 Art. 10). The page links to the issuer.
        return [], None
    if not any(f.get("ok") for f in entry["feeds"]) and not entry["alerts"]:
        raise feeds.FeedError("the warnings feed is unreadable")
    if country.kind == "meteoalarm":
        return _from_meteoalarm(place, country, entry, codes, lang, now)
    found: List[Warning] = []
    seen = set()
    for alert, info in ((a, i) for a in entry["alerts"] for i in cap.infos_for(a, lang)):
        if cap.ended(info):
            continue
        if info["expires"] is not None and info["expires"] <= now:
            continue
        if info["expires"] is None and (alert["sent"] or now) < now - timedelta(hours=24):
            continue
        if info["category"] and info["category"] not in ("met", "env", "fire", "geo"):
            continue
        area = next((a for a in info["areas"] if cap.area_holds(a, place.latitude, place.longitude, codes)), None)
        if area is None:
            continue
        key = (info["event"], info["headline"], info["onset"] or info["effective"], info["expires"])
        if key in seen:
            continue  # SAWS lists many warnings twice
        seen.add(key)
        found.append(_warning(info, alert, area["desc"], country, lang, "cap"))
    unreadable, left, recent = (sum(f.get(k, 0) for f in entry["feeds"]) for k in ("unreadable", "left", "recent"))
    if not found and (left or unreadable * 2 > recent):
        # The list answers, but most of the warnings it names do not (SAWS and
        # Mexico's SMN, seen 2026-12-26), or some wait for the next read: that
        # is not "no warnings".
        return [], None
    return found, place.name


def _from_meteoalarm(place: Any, country: policy.Country, entry: Dict[str, Any], codes: Tuple[str, ...], lang: str,
                     now: datetime) -> Tuple[List[Warning], Optional[str]]:
    """The place's warnings from its country's list. "None" is only said when
    it is certain: not while the country's list is wholly empty (a service
    that stopped sending looks the same as a calm week), nor while a warning
    is in force that this site cannot place."""
    found: List[Warning] = []
    seen = set()
    certain = bool(entry.get("feeds") and any(f.get("items") for f in entry["feeds"]))
    listed = meteoalarm.known_codes(country.code)
    on_land = tuple(c for c in codes if not meteoalarm.is_sea(c))
    for alert, info in ((a, i) for a in entry["alerts"] for i in cap.infos_for(a, lang)):
        if not meteoalarm.is_warning(info) or (info["expires"] is not None and info["expires"] <= now):
            continue
        placed = bool(info["areas"])
        for_shore = meteoalarm.awareness_type(info) in meteoalarm.SHORE_TYPES
        wanted = codes if for_shore else on_land
        for area in (cap.usable_area(info, a) for a in info["areas"]):
            if cap.area_holds(area, place.latitude, place.longitude, wanted):
                break
            if not area["polygons"] and not area["circles"]:
                named = {f"{name}:{value}".upper() for name, value in area["geocodes"]}
                if named and not for_shore and all(map(meteoalarm.is_sea, named)):
                    continue  # for ships, wherever the venue is
                placed = placed and bool(codes) and bool(named) and (not listed or bool(named & listed))
        else:
            certain = certain and placed
            continue
        key = (info["event"], info["headline"], meteoalarm.level(info), info["onset"] or info["effective"], info["expires"])
        if key not in seen:
            seen.add(key)
            found.append(_meteoalarm_warning(info, alert, area["desc"], country, lang))
    return found, (place.name if found or certain else None)


def _nws(place: Any, lang: str, now: datetime) -> Tuple[List[Warning], Optional[str]]:
    url = NWS_URL.format(lat=place.latitude, lon=place.longitude)

    def fetch() -> Dict[str, Any]:
        response = get_session().get(url, timeout=15, headers={"Accept": "application/geo+json"})
        response.raise_for_status()
        return response.json()

    payload = _nws_cache.get_or_fetch(url, 300, fetch)
    country = policy.COUNTRIES["US"]
    found = []
    for feature in (payload.get("features") or [])[:100]:
        p = feature.get("properties") or {}
        if (p.get("status") or "").lower() != "actual" or (p.get("messageType") or "").lower() == "cancel":
            continue
        info = {
            "language": "en-us", "category": (p.get("category") or "").lower(), "event": (p.get("event") or "")[:200],
            "severity": (p.get("severity") or "").lower(), "onset": cap.parse_time(p.get("onset") or ""),
            "effective": cap.parse_time(p.get("effective") or ""),
            "expires": cap.parse_time(p.get("ends") or "") or cap.parse_time(p.get("expires") or ""),
            "sender_name": p.get("senderName") or "", "headline": (p.get("headline") or "")[:300],
            "description": (p.get("description") or "")[:4000], "instruction": (p.get("instruction") or "")[:4000],
            "web": "", "parameters": {},
        }
        if info["expires"] is not None and info["expires"] <= now:
            continue
        alert = {"sent": cap.parse_time(p.get("sent") or ""), "url": "https://www.weather.gov/"}
        found.append(_warning(info, alert, p.get("areaDesc") or "", country, lang, "nws"))
    return found, place.name


def for_place(place: Any, lang: str = "en", now: Optional[datetime] = None) -> Tuple[List[Warning], Optional[str]]:
    """(warnings, scope): scope is the place's name when its warnings were
    looked at, None when this site has none for it (the page says so)."""
    if not enabled():
        return [], None
    country = policy.country(getattr(place, "country", ""))
    if country is None or country.kind == "none":
        return [], None
    now = now or datetime.now(timezone.utc)
    if country.kind == "nws":
        found, scope = _nws(place, lang, now)
    elif country.kind == "jma":
        found, scope = _jma(place, country, now)
    else:
        found, scope = _from_cap(place, country, lang, now)
    found.sort(key=lambda w: (-w.level, w.start or now))
    return found, scope


#: Advisories of JMA's that do not concern anyone at a con in a suit: listed,
#: never "danger".
JMA_QUIET = ("乾燥", "霜", "濃霧", "着氷", "着雪", "融雪", "なだれ", "低温")
JMA_SEVERITY = {1: "minor", 2: "moderate", 3: "severe", 4: "extreme"}


def _jma(place: Any, country: policy.Country, now: datetime) -> Tuple[List[Warning], Optional[str]]:
    """JMA's warnings and advisories in force in the event's municipality,
    by its JMA code (app/worldwarn/jma.py), passed on as JMA names them."""
    codes = _codes(place, "JP")
    if not codes:
        return [], None
    held = jma.state()
    if held is None:
        return [], None
    found: List[Warning] = []
    looked = False
    for code in codes:
        entry = jma.area(code, held["reports"])
        if entry is None:
            continue
        looked = True
        for name in entry["kinds"]:
            english, level = jma.english(name)
            severity = JMA_SEVERITY[level]
            kind = cap.kind_of(name)
            found.append(Warning(
                event=name, event_en=english, headline=f"{entry['name']}: {name}", description="",
                instruction="", severity=severity, level=cap.SEVERITIES[severity], kind=kind,
                region=entry["name"][:200], start=entry["sent"], end=None, color=cap.COLOURS[severity],
                hazard=not (level == 1 and name.startswith(JMA_QUIET)),
                issuer=f"{country.issuer} (気象庁)", sent=entry["sent"],
                web=f"https://www.jma.go.jp/bosai/warning/#area_type=class20s&area_code={code}",
                source="jma", language="ja",
            ))
    return found, (place.name if looked else None)


def status() -> Dict[str, Any]:
    return {"enabled": enabled(), "countries": feeds.status(), "jma": jma.status()}
