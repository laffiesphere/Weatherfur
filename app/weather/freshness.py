"""Is every upstream still there? The daily freshness check (2026-12-22).

Upstreams rarely announce a change in a way a script hears; they go quiet.
NOAA's NAM kept answering HTTP 200 with nulls after it was retired, KMA's
models stalled for months, JMA's old warning JSON froze, a feed moved its
address. So this asks every upstream the cheapest question that would catch
that, and remembers what the change feeds said last time:

* **models**: per Open-Meteo model in the catalogue, one day at one point
  inside its domain (are there values from now on?) and its meta.json (how
  old is the run, does the data reach the future?);
* **warnings**: per country (app/worldwarn/policy.py) the feed answers, how
  old its newest item is, and whether WMO's register of feeds still names the
  same address;
* **notices**: the newest entries of the change feeds (Open-Meteo's releases,
  the WMO alerting-authority register), marked new when they were not there
  at the last run.

``python -m app.cli freshness`` prints it and exits 1 when something needs a
look; ``--json`` for a script (the host's machine-health check). The last
run's notices are kept in ``freshness.json`` in the data directory.
"""

from __future__ import annotations

import json
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from xml.etree import ElementTree as ET

from app import config
from app.dwd.client import get_session
from app.providers import catalogue
from app.worldwarn import feeds as warn_feeds
from app.worldwarn import meteoalarm, policy

logger = logging.getLogger(__name__)

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ENSEMBLE_URL = "https://ensemble-api.open-meteo.com/v1/ensemble"
META_URL = "https://api.open-meteo.com/data/{meta}/static/meta.json"
SWIC_SOURCES = "https://severeweather.wmo.int/json/sources.json"
NOTICE_FEEDS = {
    "Open-Meteo releases": "https://github.com/open-meteo/open-meteo/releases.atom",
    "WMO alerting authorities": "https://alertingauthority.wmo.int/rss.xml",
}
#: Countries whose feed WMO's register should name (policy key -> SWIC sourceId).
SWIC_IDS = {
    "CA": "ca-msc-xx", "MX": "mx-smn-es", "BR": "br-inmet-pt", "AR": "ar-smn-es", "CL": "cl-meteo-es",
    "ZA": "za-saws-en", "KE": "ke-kmd-en", "NZ": "nz-nms-en", "AU": "au-bom-en", "CN": "cn-cma-xx",
}
#: A feed whose newest item is older than this is called quiet, not broken:
#: no warnings is a normal state for a small country.
QUIET_DAYS = 30
PAUSE_S = 0.3


def _json(url: str, params: Optional[Dict[str, Any]] = None) -> Any:
    response = get_session().get(url, params=params, timeout=20)
    response.raise_for_status()
    return response.json()


def probe_point(model: catalogue.Model) -> Tuple[float, float]:
    """A point well inside the model's domain."""
    frame = catalogue.projected_frame(model)
    if frame is not None:
        _to_xy, (x0, x1, y0, y1), _unit = frame
        lat, lon = catalogue._from_frame(model, (x0 + x1) / 2, (y0 + y1) / 2)  # noqa: SLF001
        return round(lat, 3), round((lon + 180) % 360 - 180, 3)
    if model.laea is not None:
        return model.laea[0], model.laea[1]
    if model.bbox is not None:
        s, w, n, e = model.bbox
        return round((s + n) / 2, 3), round((w + e) / 2, 3)
    return 50.1, 8.7


def check_model(model: catalogue.Model, now: Optional[datetime] = None,
                get: Callable[..., Any] = _json) -> Dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    lat, lon = probe_point(model)
    out: Dict[str, Any] = {"id": model.id, "name": model.name, "upstream": model.upstream, "point": [lat, lon],
                           "problems": []}
    ensemble = model.family == "openmeteo_ensemble"
    params = {"latitude": lat, "longitude": lon, "models": model.upstream, "forecast_days": 2,
              "hourly": "precipitation" if ensemble else "temperature_2m", "timezone": "GMT"}
    try:
        data = get(ENSEMBLE_URL if ensemble else FORECAST_URL, params)
        hourly = data.get("hourly") or {}
        times = hourly.get("time") or []
        series = [v for k, v in hourly.items() if k != "time"]
        future = 0
        for i, raw in enumerate(times):
            at = datetime.fromisoformat(raw).replace(tzinfo=timezone.utc)
            if at >= now and any(i < len(s) and s[i] is not None for s in series):
                future += 1
        out["future_hours"] = future
        if not future:
            out["problems"].append("answers, but nothing from now on: stopped or retired?")
    except Exception as exc:  # noqa: BLE001
        out["problems"].append(f"no answer: {str(exc)[:120]}")
    if model.meta:
        try:
            meta = get(META_URL.format(meta=model.meta))
            init = meta.get("last_run_initialisation_time")
            end = meta.get("data_end_time")
            if init:
                age_h = (now.timestamp() - float(init)) / 3600
                out["run_age_h"] = round(age_h, 1)
                if age_h > 2 * model.update_h + 12:
                    out["problems"].append(f"meta.json: last run {round(age_h)} h ago (every {model.update_h} h)")
            if end and float(end) < now.timestamp():
                out["problems"].append("meta.json: data ends in the past (a stale metadata id?)")
        except Exception as exc:  # noqa: BLE001
            out["problems"].append(f"meta.json unreadable: {str(exc)[:120]}")
    return out


def check_warnings(get_bytes: Callable[[str, int], bytes] = warn_feeds._get,  # noqa: SLF001
                   register: Optional[Dict[str, Any]] = None, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    now = now or datetime.now(timezone.utc)
    named = {}
    for item in (register or {}).get("sources") or []:
        source = item.get("source") or {}
        named[source.get("sourceId")] = source
    out = []
    for code, country in sorted(policy.COUNTRIES.items()):
        if country.kind == "none":
            out.append({"country": code, "skipped": "no machine-readable warnings read for it yet", "problems": []})
            continue
        if country.kind == "jma":
            out.append(_check_jma(get_bytes, now))
            continue
        if country.kind == "meteoalarm":
            out.append(_check_meteoalarm(country, get_bytes))
            time.sleep(PAUSE_S)
            continue
        if country.kind == "nws":
            row = {"country": code, "feed": "https://api.weather.gov/alerts/active?area=KS", "problems": []}
            try:
                get_bytes(row["feed"], warn_feeds.MAX_FEED_BYTES)
            except Exception as exc:  # noqa: BLE001
                row["problems"].append(f"no answer: {str(exc)[:120]}")
            out.append(row)
            continue
        for feed in country.feeds:
            row: Dict[str, Any] = {"country": code, "feed": feed, "problems": []}
            try:
                # As the site itself reads it (feeds._patient).
                ask = warn_feeds._patient(int(country.extra.get("tries", 1) or 1)) if get_bytes is warn_feeds._get else get_bytes  # noqa: SLF001
                items = warn_feeds.parse_index(ask(feed, warn_feeds.MAX_FEED_BYTES))
                keep = country.extra.get("keep", "")
                if keep:
                    items = [(l, d) for l, d in items if re.search(keep, l)]
                pace = float(country.extra.get("pace_s", 0) or 0)
                dates = [d for _l, d in items if d is not None]
                row["items"] = len(items)
                if dates:
                    newest = max(dates)
                    row["newest_days"] = round((now - newest).total_seconds() / 86400, 1)
                    if now - newest > timedelta(days=QUIET_DAYS):
                        row["note"] = f"quiet: newest item {row['newest_days']} days old"
                # The list can be fine while the files it links are gone
                # (SAWS, 2026-12-22): read the newest few.
                newest_links = [l for l, _d in sorted(items, key=lambda i: i[1] or now, reverse=True)][:3]
                read = sum(1 for link in newest_links if (time.sleep(pace) if pace else None) or _readable(link, ask))
                row["newest_files_read"] = f"{read} of {len(newest_links)}"
                if newest_links and not read:
                    row["problems"].append(f"none of the {len(newest_links)} newest CAP files could be read")
            except Exception as exc:  # noqa: BLE001
                row["problems"].append(f"unreadable: {str(exc)[:120]}")
            swic = named.get(SWIC_IDS.get(code, ""))
            if register is not None and SWIC_IDS.get(code):
                if swic is None:
                    row["problems"].append("WMO's register no longer lists this service")
                else:
                    listed = [u.strip() for u in str(swic.get("capAlertFeed") or "").split(",") if u.strip()]
                    if feed not in listed:
                        row["problems"].append(f"WMO's register names another feed: {', '.join(listed)[:200]}")
                    if (swic.get("capAlertFeedStatus") or "operating") != "operating":
                        row["problems"].append(f"WMO's register says the feed is {swic.get('capAlertFeedStatus')}")
            out.append(row)
            time.sleep(PAUSE_S)
    return out


def _check_meteoalarm(country: policy.Country, get_bytes: Callable[[str, int], bytes]) -> Dict[str, Any]:
    """One European country: readable, by which of the two ways, and whether
    its warnings name regions this site knows."""
    row: Dict[str, Any] = {"country": country.code, "problems": []}
    try:
        atom_only = bool(country.extra.get("atom"))
        result = meteoalarm.alerts(country.feeds[0], get_bytes, atom_only=atom_only)
        row["feed"], row["items"] = result["url"], result["items"]
        if not atom_only and "atom" in result["url"]:
            row["problems"].append("MeteoAlarm's JSON is unreadable, the Atom feed still serves: moved or changed?")
        if not result["items"]:
            row["note"] = "empty: the page points to the service instead of saying \"no warnings\""
        known = meteoalarm.known_codes(country.code)
        unknown = {
            f"{name}:{value}" for alert in result["alerts"] for info in alert["infos"] for area in info["areas"]
            if known and not area["polygons"] for name, value in area["geocodes"][:1]
            if not {f"{n}:{v}".upper() for n, v in area["geocodes"]} & known
        }
        if unknown:
            row["problems"].append(f"regions not in MeteoAlarm's list: {', '.join(sorted(unknown))[:200]}")
    except Exception as exc:  # noqa: BLE001
        row["problems"].append(f"unreadable: {str(exc)[:120]}")
    return row


def _check_jma(get_bytes: Callable[[str, int], bytes], now: datetime) -> Dict[str, Any]:
    """JMA's XML list: answering, recent, its newest warnings report readable."""
    from app.worldwarn import jma  # noqa: PLC0415

    row: Dict[str, Any] = {"country": "JP", "feed": jma.FEED, "problems": []}
    try:
        body = get_bytes(jma.FEED, warn_feeds.MAX_FEED_BYTES)
        newest = jma.parse_list(body)
        row["offices"] = len(newest)
        dates = [d for _l, d in warn_feeds.parse_index(body) if d is not None]
        if dates:
            row["newest_days"] = round((now - max(dates)).total_seconds() / 86400, 1)
            if now - max(dates) > timedelta(hours=6):
                row["problems"].append(f"JMA's list has nothing newer than {row['newest_days']} days")
        if not newest:
            row["problems"].append("no warnings report (VPWW54) in JMA's list: the format may have changed")
        else:
            link = max(newest.values())
            report = jma.parse_report(get_bytes(link, jma.MAX_REPORT_BYTES))
            if not report["areas"]:
                row["problems"].append("JMA's newest warnings report lists no municipalities: the format may have changed")
    except Exception as exc:  # noqa: BLE001
        row["problems"].append(f"unreadable: {str(exc)[:120]}")
    return row


def _readable(link: str, get_bytes: Callable[[str, int], bytes]) -> bool:
    from app.worldwarn import cap  # noqa: PLC0415

    for candidate in ([("https://" + link[7:]), link] if link.startswith("http://") else [link]):
        try:
            cap.parse(get_bytes(candidate, cap.MAX_BYTES))
            return True
        except Exception:  # noqa: BLE001
            continue
    return False


def _entries(body: bytes) -> List[Dict[str, str]]:
    root = ET.fromstring(body)
    out = []
    for node in root.iter():
        name = node.tag.rsplit("}", 1)[-1]
        if name not in ("item", "entry"):
            continue
        entry = {"title": "", "link": "", "date": ""}
        for child in node:
            tag = child.tag.rsplit("}", 1)[-1]
            if tag == "title":
                entry["title"] = " ".join((child.text or "").split())[:200]
            elif tag == "link":
                entry["link"] = child.get("href") or (child.text or "").strip()
            elif tag in ("updated", "pubDate", "published") and not entry["date"]:
                entry["date"] = (child.text or "").strip()
        out.append(entry)
    return out[:10]


def check_notices(seen: Dict[str, List[str]], get_bytes: Callable[[str, int], bytes] = warn_feeds._get) -> List[Dict[str, Any]]:  # noqa: SLF001
    out = []
    for label, url in NOTICE_FEEDS.items():
        row: Dict[str, Any] = {"feed": label, "url": url, "problems": [], "new": []}
        try:
            entries = _entries(get_bytes(url, 2 * 1024 * 1024))
            known = set(seen.get(label) or [])
            row["latest"] = entries[:3]
            if known:
                row["new"] = [e for e in entries if (e["link"] or e["title"]) not in known]
            row["_keys"] = [e["link"] or e["title"] for e in entries]
        except Exception as exc:  # noqa: BLE001
            row["problems"].append(f"unreadable: {str(exc)[:120]}")
        out.append(row)
    return out


def state_file() -> Optional[Path]:
    base = config.data_dir()
    return base / "freshness.json" if base else None


def run(say: Callable[[str], None] = lambda _m: None) -> Dict[str, Any]:
    started = datetime.now(timezone.utc)
    path = state_file()
    try:
        state = json.loads(path.read_text(encoding="utf-8")) if path and path.exists() else {}
    except ValueError:
        state = {}
    models = []
    for model in catalogue.models().values():
        if not model.family.startswith("openmeteo") or model.is_retired():
            continue
        say(f"model {model.id}")
        models.append(check_model(model))
        time.sleep(PAUSE_S)
    try:
        register = _json(SWIC_SOURCES)
    except Exception as exc:  # noqa: BLE001
        logger.warning("WMO register unreadable: %s", exc)
        register = None
    say("warning feeds")
    warnings = check_warnings(register=register)
    say("change feeds")
    notices = check_notices(state.get("notices") or {})
    if path:
        state["notices"] = {row["feed"]: row.pop("_keys") for row in notices if "_keys" in row}
        state["at"] = started.isoformat()
        try:
            path.write_text(json.dumps(state, indent=1), encoding="utf-8")
        except OSError as exc:
            logger.warning("freshness.json not written: %s", exc)
    for row in notices:
        row.pop("_keys", None)
    problems = sum(len(r["problems"]) for r in models + warnings + notices)
    return {
        "at": started.isoformat(), "problems": problems,
        "new_notices": sum(len(r["new"]) for r in notices),
        "register_read": register is not None,
        "models": models, "warnings": warnings, "notices": notices,
    }


def text(report: Dict[str, Any]) -> str:
    lines = [f"Freshness check {report['at'][:16]}Z: {report['problems']} problem(s), "
             f"{report['new_notices']} new notice(s)."]
    for title, rows, name in (("Models", report["models"], "id"), ("Warning feeds", report["warnings"], "country"),
                              ("Change feeds", report["notices"], "feed")):
        lines.append(f"\n{title}")
        for row in rows:
            if row["problems"]:
                for problem in row["problems"]:
                    lines.append(f"  PROBLEM {row[name]}: {problem}")
            elif row.get("note"):
                lines.append(f"  note    {row[name]}: {row['note']}")
            elif row.get("skipped"):
                lines.append(f"  skip    {row[name]}: {row['skipped']}")
            for entry in row.get("new") or []:
                lines.append(f"  NEW     {row[name]}: {entry['title']} {entry['link']}")
        ok = sum(1 for r in rows if not r["problems"] and not r.get("skipped"))
        lines.append(f"  {ok} of {len(rows)} fine")
    if not report["register_read"]:
        lines.append("\nWMO's register of feeds was unreadable: feed addresses not compared.")
    return "\n".join(lines)
