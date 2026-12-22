"""Japan's warnings and advisories, as JMA issues them (2026-12-22).

Only JMA may warn in Japan (Meteorological Service Act Art. 23); passing its
warnings on unchanged, credited, is allowed. JMA publishes them for exactly
that as its disaster prevention XML: an Atom list of reports
(www.data.jma.go.jp/developer/xml/feed/extra.xml, the last hours; extra_l.xml,
the last week), one report per prefecture office each time anything in it
changes. The ``VPWW54`` report ("気象警報・注意報（Ｈ２７）") lists, for every
municipality of the office, the warnings and advisories in force there.

So the newest VPWW54 of each office is the state of that office's
municipalities. An event names its municipality by JMA's 7-digit code
(1310100 is Chiyoda, Tokyo) in its warning area codes. A municipality whose
office has sent nothing in the last week is "not known": the page then
points to JMA rather than say "none".

Licence: JMA's terms of use (Public Data License 1.0), credit "Source: Japan
Meteorological Agency" (出典：気象庁). The names are JMA's own Japanese, with
JMA's own English terms beside them.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple
from xml.etree import ElementTree as ET

from app.worldwarn import feeds

logger = logging.getLogger(__name__)

FEED = "https://www.data.jma.go.jp/developer/xml/feed/extra.xml"
FEED_LONG = "https://www.data.jma.go.jp/developer/xml/feed/extra_l.xml"
REPORT = re.compile(r"_VPWW54_(\d{6})\.xml$")
TTL_S = 300
#: The long list once at start and then each six hours, for offices that
#: have been quiet for longer than the short list reaches back.
LONG_EVERY_S = 6 * 3600
MAX_REPORT_BYTES = 1 << 20
#: Statuses of a kind that is not in force.
OVER = ("解除", "発表警報・注意報はなし")

#: JMA's own English for the parts of a name (jma.go.jp/jma/en/Activities/
#: warnings.html): 大雨警報 is the Heavy Rain Warning.
ENGLISH_HAZARD = {
    "大雨": "Heavy Rain", "洪水": "Flood", "大雪": "Heavy Snow", "暴風雪": "Snowstorm", "暴風": "Storm",
    "波浪": "High Waves", "高潮": "Storm Surge", "風雪": "Gale and Snow", "強風": "Gale",
    "雷": "Thunderstorm", "融雪": "Snow Melting", "濃霧": "Dense Fog", "乾燥": "Dry Air",
    "なだれ": "Avalanche", "低温": "Low Temperature", "霜": "Frost", "着氷": "Ice Accretion",
    "着雪": "Snow Accretion", "土砂災害": "Landslide",
}
ENGLISH_CLASS = (("特別警報", "Emergency Warning", 4), ("危険警報", "Danger Warning", 3),
                 ("警報", "Warning", 2), ("注意報", "Advisory", 1))


def english(name: str) -> Tuple[str, int]:
    """JMA's English for a kind's name, and its level (1 advisory .. 4
    emergency warning)."""
    for suffix, word, level in ENGLISH_CLASS:
        if name.endswith(suffix):
            hazard = name[: -len(suffix)]
            return f"{ENGLISH_HAZARD.get(hazard, hazard)} {word}".strip(), level
    return name, 1


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_list(body: bytes) -> Dict[str, str]:
    """Office code -> link of its newest VPWW54 in an Atom list."""
    if b"<!DOCTYPE" in body[:2048] or b"<!ENTITY" in body:
        raise feeds.FeedError("the JMA list carries a DTD")
    newest: Dict[str, str] = {}
    for entry in ET.fromstring(body):
        if _local(entry.tag) != "entry":
            continue
        for link in entry:
            href = link.get("href", "") if _local(link.tag) == "link" else ""
            found = REPORT.search(href)
            # The file names start with the time: the later name is the newer.
            if found and href > newest.get(found.group(1), ""):
                newest[found.group(1)] = href
    return newest


def parse_report(body: bytes) -> Dict[str, Any]:
    """One VPWW54: when, who, and per municipality code its name and the
    kinds in force."""
    if b"<!DOCTYPE" in body[:2048] or b"<!ENTITY" in body:
        raise feeds.FeedError("the JMA report carries a DTD")
    root = ET.fromstring(body)
    out: Dict[str, Any] = {"sent": None, "office": "", "title": "", "areas": {}}
    for node in root.iter():
        tag = _local(node.tag)
        if tag == "ReportDateTime" and out["sent"] is None:
            try:
                out["sent"] = datetime.fromisoformat((node.text or "").strip())
            except ValueError:
                pass
        elif tag == "PublishingOffice" and not out["office"]:
            out["office"] = (node.text or "").strip()
        elif tag == "Title" and not out["title"] and _local(root.tag) == "Report":
            out["title"] = (node.text or "").strip()
    for warning in root.iter():
        if _local(warning.tag) != "Warning" or "市町村等）" not in warning.get("type", ""):
            continue
        for item in warning:
            code = name = ""
            kinds: List[str] = []
            for part in item:
                if _local(part.tag) == "Area":
                    for field in part:
                        if _local(field.tag) == "Code":
                            code = (field.text or "").strip()
                        elif _local(field.tag) == "Name":
                            name = (field.text or "").strip()
                elif _local(part.tag) == "Kind":
                    kind_name = status = ""
                    for field in part:
                        if _local(field.tag) == "Name":
                            kind_name = (field.text or "").strip()
                        elif _local(field.tag) == "Status":
                            status = (field.text or "").strip()
                    if kind_name and status not in OVER:
                        kinds.append(kind_name)
            if code:
                out["areas"][code] = {"name": name, "kinds": kinds}
    return out


class _Index:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.reports: Dict[str, Dict[str, Any]] = {}  # office -> parsed + link
        self.read_at = 0.0
        self.long_at = 0.0
        self.running: Optional[threading.Event] = None
        self.error = ""


_index = _Index()


def refresh(fetch: Callable[[str, int], bytes] = feeds._get, now: Optional[float] = None) -> None:
    """Read the list (the long one when due) and every office's report that
    changed since."""
    now = now or time.time()
    lists = [FEED]
    if now - _index.long_at > LONG_EVERY_S:
        lists.insert(0, FEED_LONG)
    newest: Dict[str, str] = {}
    for url in lists:
        for office, link in parse_list(fetch(url, feeds.MAX_FEED_BYTES)).items():
            if link > newest.get(office, ""):
                newest[office] = link
    for office, link in newest.items():
        known = _index.reports.get(office)
        if known is not None and known["link"] >= link:
            continue
        try:
            report = parse_report(fetch(link, MAX_REPORT_BYTES))
        except Exception as exc:  # noqa: BLE001 - the office stays as it was
            logger.warning("JMA report %s unreadable: %s", link, exc)
            continue
        with _index.lock:
            _index.reports[office] = {**report, "link": link}
    with _index.lock:
        _index.read_at = now
        if FEED_LONG in lists:
            _index.long_at = now
        _index.error = ""


def _run(done: threading.Event) -> None:
    try:
        refresh()
    except Exception as exc:  # noqa: BLE001 - the last good state stays
        logger.warning("JMA warnings unreadable: %s", exc)
        with _index.lock:
            _index.error = str(exc)[:200]
    finally:
        with _index.lock:
            _index.running = None
        done.set()


def state(wait: float = feeds.FIRST_WAIT_S) -> Optional[Dict[str, Any]]:
    """The office reports, refreshed in the background when older than
    TTL_S; None while nothing was ever read or the last good read is older
    than half an hour (outdated warnings are never passed on)."""
    with _index.lock:
        fresh = time.time() - _index.read_at < TTL_S
        done = _index.running
        if not fresh and done is None:
            done = _index.running = threading.Event()
            threading.Thread(target=_run, args=(done,), daemon=True, name="warnings-JP").start()
        first = _index.read_at == 0
    if first and done is not None:
        done.wait(wait)
    with _index.lock:
        if _index.read_at == 0 or time.time() - _index.read_at > 30 * 60:
            return None
        return {"reports": dict(_index.reports), "read_at": _index.read_at, "error": _index.error}


def area(code: str, reports: Dict[str, Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The municipality's entry and the report it is in, or None when no
    report the site holds covers it."""
    for report in reports.values():
        found = report["areas"].get(code)
        if found is not None:
            return {**found, "sent": report["sent"], "office": report["office"], "link": report["link"]}
    return None


def status() -> Dict[str, Any]:
    with _index.lock:
        return {"offices": len(_index.reports), "read_at": _index.read_at, "error": _index.error}


def reset() -> None:
    """For the tests."""
    with _index.lock:
        _index.reports.clear()
        _index.read_at = _index.long_at = 0.0
        _index.running = None
        _index.error = ""
