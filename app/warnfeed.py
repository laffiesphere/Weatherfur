"""An event's furcaster warnings as an RSS 2.0 feed (2026-12-04, an experiment).

Served at ``/api/v1/furcaster-warnings.rss`` (``app/api_v1.py``), under
``/api/`` so that the bot check on the pages never stops a feed reader.
"""

from __future__ import annotations

import html
import re
from datetime import datetime
from email.utils import format_datetime
from typing import Any, Dict
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

#: Minutes a reader may wait before it asks again.
TTL = 5

#: Characters XML 1.0 has no way to write; one would break the whole feed.
_ILLEGAL = re.compile(r"[^\t\n\r\x20-\uD7FF\uE000-\uFFFD\U00010000-\U0010FFFF]")


def _add(parent: ET.Element, tag: str, text: str, **attributes: str) -> None:
    ET.SubElement(parent, tag, attributes).text = _ILLEGAL.sub("", text)


def _span(start: datetime, end: datetime) -> str:
    last = "%H:%M" if start.date() == end.date() else "%a %d %b, %H:%M"
    return f"{start:%a %d %b, %H:%M} to {end.strftime(last)} ({end:%Z})"


def rss(payload: Dict[str, Any]) -> bytes:
    """The feed for what ``/api/v1/furcaster-warnings`` answers."""
    event = payload["event"]
    tz = ZoneInfo(event["timezone"])
    root = ET.Element("rss", version="2.0")
    channel = ET.SubElement(root, "channel")
    _add(channel, "title", f"{event['name']}: furcaster advisories")
    _add(channel, "link", event["page"])
    _add(
        channel,
        "description",
        f"Weather advice from the furcasters, the weather volunteers at {event['name']}. Not official warnings.",
    )
    _add(channel, "ttl", str(TTL))
    for warning in payload["warnings"]:
        updated = datetime.fromisoformat(warning["updated"])
        start, end = (datetime.fromisoformat(warning[k]).astimezone(tz) for k in ("start", "end"))
        # A test from the desk (2026-12-13) has its own title, which says so.
        test = warning.get("test")
        signed = "Only a test, nothing has happened." if test else "Advice, not an official warning."
        lines = [warning["text"], _span(start, end), f"{warning['author']}, furcaster. {signed}"]
        item = ET.SubElement(channel, "item")
        label = warning["level_label"] if warning["active"] else "Advance advisory"
        _add(item, "title", warning["title"] if test else f"{label}: {warning['title']}")
        _add(item, "link", event["page"])
        # Readers take the description for HTML, so people's words are escaped.
        _add(item, "description", "<br>".join(html.escape(line).replace("\n", "<br>") for line in lines if line))
        _add(item, "category", warning["kind_label"])
        # Readers show an id once: a change has to be a new one, and so has a
        # pre-warning that has begun.
        state = "now" if warning["active"] else "pre"
        _add(item, "guid", f"{warning['id']}-{updated:%Y%m%d%H%M%S%f}-{state}", isPermaLink="false")
        _add(item, "pubDate", format_datetime(max(updated, start.astimezone(updated.tzinfo)) if warning["active"] else updated))
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)
