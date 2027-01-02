"""This instance's line to the Weatherfur hub (2026-11-28).

The hub is pull-only: it reads ``/api/v1/manifest`` about every half hour
(app/hub/federation.py on the hub's side). So an instance can tell its admin two
things, shown under Health:

- when a hub last read the manifest, from the hub's User-Agent
  ("Weatherfur/<version> hub"), kept in the admin database's ``meta`` table;
- whether the hub's address answers from here at all, probed only when the
  Health tab asks, and at most every five minutes.

Whether the hub's operator has added this instance is the hub's business and
is not visible from here.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import requests

from app import content
from app.cons import instance
from app.config import settings

logger = logging.getLogger(__name__)

#: Where the Weatherfur hub lives, which lists the instances that agree to it.
HUB_URL = "https://weatherfur.org"

READ_KEY = "hub.last_read"
#: A hub reads about every 30 minutes; after this long without a read the
#: line counts as quiet.
QUIET_AFTER_S = 3 * 3600
PROBE_EVERY_S = 300
PROBE_TIMEOUT_S = 6
#: One write per minute at most, however often a hub asks.
WRITE_EVERY_S = 60

_lock = threading.Lock()
_probe: Dict[str, Any] = {"at": 0.0, "result": None}
#: Not 0.0: time.monotonic() starts at 0 when the machine boots, so 0.0 read as
#: "just now" for its first minute.
_last_write = {"at": float("-inf")}


def is_hub(user_agent: str) -> bool:
    agent = (user_agent or "").strip()
    return agent.startswith(("Weatherfur/", "WeatherFur/", "FurWeather/")) and agent.endswith(" hub")


def record_read(user_agent: str, address: str, listed: bool) -> None:
    """A hub read the manifest: remember when, from where and what it got."""
    if not is_hub(user_agent):
        return
    now = time.monotonic()
    if now - _last_write["at"] < WRITE_EVERY_S:
        return
    _last_write["at"] = now
    value = {
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "address": (address or "")[:64],
        "agent": user_agent[:120],
        "listed": bool(listed),
    }
    try:
        content.set_meta(READ_KEY, json.dumps(value))
    except content.ContentError as exc:  # a read must still be answered
        logger.warning("hub read not recorded: %s", exc)


def last_read() -> Optional[Dict[str, Any]]:
    try:
        value = json.loads(content.get_meta(READ_KEY) or "null")
    except (ValueError, content.ContentError):
        return None
    return value if isinstance(value, dict) else None


def probe(force: bool = False) -> Dict[str, Any]:
    """Does the hub's address answer from here? Cached for five minutes."""
    with _lock:
        if not force and _probe["result"] and time.monotonic() - _probe["at"] < PROBE_EVERY_S:
            return _probe["result"]
        started = time.monotonic()
        result: Dict[str, Any] = {"checked": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        try:
            answer = requests.get(
                HUB_URL + "/",
                timeout=PROBE_TIMEOUT_S,
                headers={"User-Agent": settings.user_agent},
                allow_redirects=False,
                stream=True,
            )
            answer.close()
            result.update(ok=answer.status_code < 500, status=answer.status_code)
        except requests.RequestException as exc:
            result.update(ok=False, status=None, error=type(exc).__name__)
        result["ms"] = round((time.monotonic() - started) * 1000)
        _probe.update(at=time.monotonic(), result=result)
        return result


def status(force: bool = False) -> Dict[str, Any]:
    """Everything the Health tab shows about the hub, with one verdict:
    ``off`` (the admin opted out), ``ok``, ``waiting`` (no read yet),
    ``quiet`` (no read for hours) or ``problem`` (the hub does not answer)."""
    listed = instance.hub_listed()
    raw = instance.raw() or {}
    hub = raw.get("hub") or {}
    since = hub.get("since")
    read = last_read()
    reach = probe(force)
    age = None
    if read and read.get("at"):
        try:
            age = (datetime.now(timezone.utc) - datetime.fromisoformat(read["at"])).total_seconds()
        except ValueError:
            age = None
    if not listed:
        verdict = "off"
    elif not reach.get("ok"):
        verdict = "problem"
    elif age is None:
        verdict = "waiting"
    elif age > QUIET_AFTER_S:
        verdict = "quiet"
    else:
        verdict = "ok"
    base = (settings.site.public_url or "").rstrip("/")
    return {
        "hub_url": HUB_URL,
        "listed": listed,
        "since": since,
        # Feedback totals in the manifest (2026-12-13, off by default).
        "share_feedback": instance.hub_shares_feedback(),
        "share_feedback_since": hub.get("share_feedback_since"),
        "status": verdict,
        "reach": reach,
        "last_read": read,
        "last_read_age_s": round(age) if age is not None else None,
        "manifest_url": f"{base}/api/v1/manifest" if base else "/api/v1/manifest",
        "venue": bool(instance.venue()),
    }
