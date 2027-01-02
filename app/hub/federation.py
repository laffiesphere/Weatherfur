"""The hub's side of federation (phase 3, 2026-11-24).

A hub is an ordinary instance with ``hub.enabled`` on. Besides its own events
it lists those of other instances, read from each one's
``/api/v1/manifest`` (app/api_v1.py). docs/areas/hub.md, "Hub and
federation", gives the reasons; in short:

* **Pull only.** The hub reads; nothing is ever sent to it. There is no
  endpoint another instance could write to, so there is no token to steal.
* **A curated list.** Which instances are read is the hub admin's list in
  the admin database. An instance cannot add itself, and it has to agree on
  its side too (its manifest says ``listed``). Taking that back takes its
  events off the hub at the next read, with nothing kept.
* **Everything read is hostile until checked.** The fetcher connects only to
  public addresses (the hub runs on a home network), to the very address it
  checked, over HTTPS, without following redirects, within a size and a time
  limit, and refuses compressed answers. The manifest is then checked field
  by field; a bad event is dropped, a bad manifest keeps the last good one.
* **The hub decides what points away from it.** An event's page on the hub,
  ``/e/<slug>``, leads to ``<the address the admin entered>/e/<slug>``, never
  to an address a manifest gives. Logos are copied from the instance once,
  re-encoded here (app/images.py) and served by the hub.
* **New things wait for the admin.** A new event, and a changed logo or
  website on an approved one, wait until the admin accepts them. Dates,
  place and words update by themselves.
* **Feedback is totals only** (2026-12-13). An instance whose admin shares
  feedback gives, per event, how many answered and how happy they were, from
  five answers on. The hub keeps the last good totals with the event, for its
  admin's Feedback tab, and forgets them when the instance stops sending them.

Kept in the admin database (app/content.py): ``hub_instances`` and
``hub_events``.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import math
import re
import socket
import threading
import time
import unicodedata
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import certifi
import urllib3

from app import content, feedback, images
from app.cons import events
from app.config import settings

logger = logging.getLogger(__name__)

#: The manifest versions this hub understands. A newer one is still read:
#: fields are only ever added within a version, and unknown ones are left out.
MANIFEST_VERSION = 1
MAX_EVENTS = 50
MAX_INSTANCES = 100
#: A logo from another instance is a WebP of at most this many pixels.
MAX_LOGO_PIXELS = 16_000_000
#: A bound on an event's feedback count, far above what an instance keeps
#: (content.KEEP_FEEDBACK): it refuses absurd numbers, it guesses no size.
MAX_FEEDBACK_COUNT = 1_000_000
#: The feedback scale, as the keys of a distribution.
SCORES = tuple(str(n) for n in range(content.HAPPY_MIN, content.HAPPY_MAX + 1))

SLUG = events.SLUG
TIMEZONE = re.compile(r"^[A-Za-z][A-Za-z0-9_+\-]*(?:/[A-Za-z0-9_+\-]+){0,2}$")
UPLOAD_PATH = re.compile(r"^/uploads/[0-9a-f]{8,64}\.webp$")
REVISION_KEY = "hub.revision"

SCHEMA = """
CREATE TABLE IF NOT EXISTS hub_instances (
    id TEXT PRIMARY KEY, base_url TEXT NOT NULL UNIQUE, added REAL NOT NULL,
    state TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS hub_events (
    instance TEXT NOT NULL, slug TEXT NOT NULL, status TEXT NOT NULL,
    entry TEXT NOT NULL, approved TEXT NOT NULL DEFAULT '{}',
    declined TEXT NOT NULL DEFAULT '{}', first_seen REAL NOT NULL,
    updated REAL NOT NULL, feedback TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (instance, slug)
);
"""

#: Columns that came after their table: (table, column, declaration). A hub
#: database from before one gets it when it is opened, its rows kept.
ADDED_COLUMNS = (
    ("hub_events", "feedback", "TEXT NOT NULL DEFAULT ''"),  # feedback totals, 2026-12-13
)

#: The fields of an event that point away from the hub: a change to one of
#: them waits for the admin, the event keeping the approved one meanwhile.
GATED = ("logo_src", "website")
STATUSES = ("pending", "approved", "rejected")


class FetchError(Exception):
    """Reading from an instance failed, or was refused: the message says why.
    ``public`` says it to somebody who is not the admin."""

    def __init__(self, message: str, public: str = "") -> None:
        super().__init__(message)
        self.public = public or message


class ManifestError(ValueError):
    """The manifest is not one the hub can use."""


class HubError(ValueError):
    """An admin request the hub cannot carry out (a bad address, say)."""


# ---------------------------------------------------------------- the guard


def _refused(ip: ipaddress._BaseAddress) -> Optional[str]:
    """Why this address may not be connected to, or None."""
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if ip.is_unspecified or ip.is_multicast:
        return "not an address of one machine"
    if settings.hub.allow_private:
        return None
    if ip.is_loopback:
        return "this machine itself"
    if ip.is_link_local:
        return "a link-local address"
    if ip.is_private or not ip.is_global:
        return "not a public address"
    return None


def vet_host(host: str, port: int) -> str:
    """The address to connect to for ``host``: every address it resolves to
    must be allowed (one private among public ones is enough to refuse), and
    the connection then goes to the one checked, so the name cannot point
    somewhere else between the check and the request."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as exc:
        raise FetchError(f"{host} does not resolve: {exc}", f"{host} could not be reached") from exc
    addresses: List[str] = []
    for info in infos:
        text = str(info[4][0]).split("%", 1)[0]
        if text not in addresses:
            addresses.append(text)
    if not addresses:
        raise FetchError(f"{host} does not resolve", f"{host} could not be reached")
    for text in addresses:
        why = _refused(ipaddress.ip_address(text))
        if why:
            raise FetchError(f"{host} resolves to {text}, {why}: refused", f"{host} could not be reached")
    return addresses[0]


def check_base_url(url: str) -> str:
    """An instance's address as the admin types it, tidied: scheme, host,
    port and an optional path, nothing else."""
    url = (url or "").strip()
    if len(url) > 200:
        raise HubError("That address is too long.")
    parts = urlsplit(url)
    schemes = ("https", "http") if settings.hub.allow_http else ("https",)
    if parts.scheme not in schemes:
        raise HubError("The address must start with https://" + ("" if settings.hub.allow_http else " (plain http is refused)."))
    if not parts.hostname or parts.username or parts.password:
        raise HubError("The address needs a host, and no user name or password in it.")
    if parts.query or parts.fragment:
        raise HubError("Give the instance's address without ?… or #….")
    try:
        port = parts.port
    except ValueError as exc:
        raise HubError("The port in that address is not a number.") from exc
    host = parts.hostname.lower()
    netloc = f"[{host}]" if ":" in host else host
    if port and port != {"https": 443, "http": 80}[parts.scheme]:
        netloc += f":{port}"
    path = parts.path.rstrip("/")
    if path and not re.match(r"^(/[A-Za-z0-9._~\-]+)+$", path):
        raise HubError("The path in that address has characters it should not.")
    return f"{parts.scheme}://{netloc}{path}"


def fetch(url: str, max_bytes: int, accept: str, etag: str = "") -> Tuple[int, bytes, Dict[str, str]]:
    """GET ``url`` within the guard: (status, body, headers). 304 comes back
    with an empty body. Anything else than 200 or 304 is a FetchError."""
    parts = urlsplit(url)
    schemes = ("https", "http") if settings.hub.allow_http else ("https",)
    if parts.scheme not in schemes or not parts.hostname:
        raise FetchError(f"Refused: {parts.scheme or 'no'} scheme")
    host = parts.hostname
    port = parts.port or (443 if parts.scheme == "https" else 80)
    address = vet_host(host, port)
    limit = max(2.0, float(settings.hub.timeout_seconds))
    timeout = urllib3.Timeout(connect=min(5.0, limit), read=min(10.0, limit))
    common = dict(port=port, timeout=timeout, retries=False, maxsize=1, block=False)
    if parts.scheme == "https":
        pool: urllib3.HTTPConnectionPool = urllib3.HTTPSConnectionPool(
            address, server_hostname=host, assert_hostname=host,
            cert_reqs="CERT_REQUIRED", ca_certs=certifi.where(), **common,
        )
    else:
        pool = urllib3.HTTPConnectionPool(address, **common)
    host_header = f"[{host}]" if ":" in host else host
    if parts.port:
        host_header += f":{parts.port}"
    headers = {
        "Host": host_header,
        "User-Agent": f"{settings.user_agent.split(' ', 1)[0]} hub",
        "Accept": accept,
        "Accept-Encoding": "identity",
    }
    if etag:
        headers["If-None-Match"] = etag
    target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    started = time.monotonic()
    try:
        response = pool.urlopen(
            "GET", target, headers=headers, redirect=False, retries=False,
            preload_content=False, decode_content=False, assert_same_host=False,
        )
    except urllib3.exceptions.HTTPError as exc:
        pool.close()
        raise FetchError(f"Could not read {host}: {exc.__class__.__name__}: {exc}", f"{host} could not be reached") from exc
    try:
        found = {key.lower(): value for key, value in response.headers.items()}
        if 300 <= response.status < 400 and response.status != 304:
            raise FetchError(f"{host} answered with a redirect ({response.status}); redirects are not followed")
        if response.status == 304:
            return 304, b"", found
        if response.status != 200:
            raise FetchError(f"{host} answered HTTP {response.status}")
        if found.get("content-encoding", "identity").lower() not in ("", "identity"):
            raise FetchError(f"{host} sent a compressed answer ({found['content-encoding']}), which is refused")
        declared = found.get("content-length", "")
        if declared.isdigit() and int(declared) > max_bytes:
            raise FetchError(f"{host} offers {int(declared)} bytes, more than the {max_bytes} allowed")
        body = bytearray()
        try:
            # read1: whatever one read from the socket gives. stream() would
            # wait for a full chunk, and a server sending a byte at a time
            # could hold the hub far past the limit before it is looked at.
            while True:
                chunk = response.read1(8192, decode_content=False)
                if not chunk:
                    break
                body += chunk
                if len(body) > max_bytes:
                    raise FetchError(f"{host} sent more than the {max_bytes} bytes allowed")
                if time.monotonic() - started > limit:
                    raise FetchError(f"{host} took longer than {limit:g} s")
        except urllib3.exceptions.HTTPError as exc:
            raise FetchError(f"Reading from {host} failed: {exc.__class__.__name__}") from exc
        return 200, bytes(body), found
    finally:
        response.release_conn()
        response.close()
        pool.close()


# ---------------------------------------------------------------- the manifest

_CONTROL = {"Cc", "Cf", "Co", "Cs", "Zl", "Zp"}


def clean_text(value: Any, limit: int) -> str:
    """Plain words: a string only, without control or formatting characters
    (no right-to-left tricks), without < and >, spaces collapsed, cut."""
    if not isinstance(value, str):
        return ""
    value = unicodedata.normalize("NFC", value[: limit * 4])
    value = "".join(" " if unicodedata.category(ch) in _CONTROL else ch for ch in value)
    value = value.replace("<", "").replace(">", "")
    return " ".join(value.split())[:limit].strip()


def _number(value: Any, low: float, high: float) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if math.isfinite(value) and low <= value <= high else None


def _integer(value: Any, low: int, high: int, default: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return default
    return max(low, min(high, value))


def _website(value: Any) -> str:
    """An https link and nothing else: no credentials, a real host."""
    if not isinstance(value, str) or len(value) > 300:
        return ""
    parts = urlsplit(value.strip())
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        return ""
    if any(ch.isspace() or ch in '<>"\'`' for ch in value.strip()):
        return ""
    return value.strip()


def _logo_source(value: Any, base: str) -> str:
    """A logo only from the instance itself, and only one it had uploaded."""
    if not isinstance(value, str) or len(value) > 300:
        return ""
    want, got = urlsplit(base), urlsplit(value)
    if (got.scheme, got.netloc.lower()) != (want.scheme, want.netloc.lower()) or got.query or got.fragment:
        return ""
    prefix = want.path.rstrip("/")
    path = got.path
    if prefix:
        if not path.startswith(prefix + "/"):
            return ""
        path = path[len(prefix):]
    return value if UPLOAD_PATH.match(path) else ""


def _moment(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or len(value) > 40:
        return None
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


def _day(value: Any) -> Optional[date]:
    if not isinstance(value, str) or len(value) != 10:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def clean_event(raw: Any, base: str, now: Optional[datetime] = None) -> Dict[str, Any]:
    """One event of a manifest, as an events.json entry the catalogue reads
    (events._parse_event), plus ``logo_src``. ManifestError says what is
    wrong with it."""
    now = now or datetime.now(timezone.utc)
    if not isinstance(raw, dict):
        raise ManifestError("an event is not an object")
    slug = raw.get("slug")
    if not isinstance(slug, str) or not SLUG.match(slug):
        raise ManifestError(f"bad slug {str(slug)[:60]!r}")
    name = clean_text(raw.get("name"), 80)
    if not name:
        raise ManifestError(f"{slug}: no name")
    zone = raw.get("timezone")
    if not isinstance(zone, str) or not TIMEZONE.match(zone):
        raise ManifestError(f"{slug}: bad timezone")
    try:
        tz = ZoneInfo(zone)
    except Exception as exc:  # noqa: BLE001 - ZoneInfoNotFoundError, ValueError ...
        raise ManifestError(f"{slug}: unknown timezone {zone!r}") from exc
    kind = raw.get("kind") if raw.get("kind") in events.KINDS else "other"
    tier = raw.get("tier") if raw.get("tier") in events.TIERS else ("convention" if kind == "convention" else "event")

    if raw.get("all_day") is True:
        dates = raw.get("dates") if isinstance(raw.get("dates"), list) else []
        first = _day(dates[0]) if len(dates) == 2 else None
        last = _day(dates[1]) if len(dates) == 2 else None
        if not first or not last or last < first:
            raise ManifestError(f"{slug}: bad dates")
        start_at = datetime.combine(first, datetime.min.time(), tzinfo=tz)
        end_at = datetime.combine(last + timedelta(days=1), datetime.min.time(), tzinfo=tz)
        start, end = first.isoformat(), last.isoformat()
    else:
        start_at, end_at = _moment(raw.get("start")), _moment(raw.get("end"))
        if not start_at or not end_at:
            raise ManifestError(f"{slug}: start and end must be ISO date-times with an offset")
        start, end = start_at.isoformat(), end_at.isoformat()
    if end_at <= start_at:
        raise ManifestError(f"{slug}: ends before it starts")
    if end_at - start_at > timedelta(days=21):
        raise ManifestError(f"{slug}: longer than three weeks")
    if start_at > now + timedelta(days=3 * 366) or end_at < now - timedelta(days=366):
        raise ManifestError(f"{slug}: dates too far from today")

    latitude = _number(raw.get("latitude"), -90, 90)
    longitude = _number(raw.get("longitude"), -180, 180)
    if latitude is None or longitude is None:
        raise ManifestError(f"{slug}: bad latitude or longitude")
    location = raw.get("location") if isinstance(raw.get("location"), dict) else {}
    partner = raw.get("partner") if isinstance(raw.get("partner"), dict) else {}
    return {
        "slug": slug,
        "name": name,
        "short_name": clean_text(raw.get("short_name"), 24) or name[:24],
        "kind": kind,
        "tier": tier,
        "timezone": zone,
        "start": start,
        "end": end,
        "tbc": raw.get("tbc") is True,
        "attendance": _integer(raw.get("attendance"), 0, 200_000),
        "travel_days": _integer(raw.get("travel_days"), 0, 3, 1 if tier == "convention" else 0),
        "location": {
            "name": clean_text(location.get("name"), 80),
            "city": clean_text(location.get("city"), 60),
            "country": clean_text(location.get("country"), 56),
            "latitude": round(latitude, 5),
            "longitude": round(longitude, 5),
        },
        "website": _website(raw.get("website")),
        "partner": {
            "name": clean_text(partner.get("name"), 60),
            "tagline": clean_text(partner.get("tagline"), 140),
            "spotlight": tier == "convention",
        },
        "logo_src": _logo_source(partner.get("logo"), base),
    }


def _count(value: Any, low: int, high: int) -> Optional[int]:
    """A whole number within bounds, or None (true is not a 1, 2.0 not a 2)."""
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        return None
    return value


def clean_feedback(raw: Any, today: Optional[date] = None) -> Optional[Dict[str, Any]]:
    """An event's feedback totals as the hub keeps them, or None when the
    instance sends none. A block that is not exactly right is a
    ManifestError: the block is left out, the event stays.

    Every number is checked against the others, so an instance cannot make
    the hub show an average its answers do not give, nor a count under the
    floor (small counts can point at people)."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ManifestError("feedback is not an object")
    count = _count(raw.get("count"), feedback.SHARE_FLOOR, MAX_FEEDBACK_COUNT)
    if count is None:
        raise ManifestError(f"feedback count must be a whole number from {feedback.SHARE_FLOOR}")
    spread = raw.get("distribution")
    if not isinstance(spread, dict) or set(spread) != set(SCORES):
        raise ManifestError(f"feedback distribution must give {SCORES[0]} to {SCORES[-1]}, nothing else")
    counts = {score: _count(spread[score], 0, count) for score in SCORES}
    if any(n is None for n in counts.values()):
        raise ManifestError("feedback distribution must be whole numbers")
    if sum(counts.values()) != count:
        raise ManifestError("feedback distribution does not add up to its count")
    exact = sum(int(score) * n for score, n in counts.items()) / count
    average = _number(raw.get("average"), content.HAPPY_MIN, content.HAPPY_MAX)
    # The instance rounds to one decimal: it may be 0.05 off, never more.
    if average is None or abs(average - exact) > 0.05 + 1e-6:
        raise ManifestError("feedback average does not match its distribution")
    today = today or datetime.now(timezone.utc).date()
    updated = _day(raw.get("updated"))
    if updated is None or not today - timedelta(days=3 * 366) <= updated <= today + timedelta(days=1):
        raise ManifestError("feedback updated must be a recent day, YYYY-MM-DD")
    # Built from the checked numbers only: whatever else the block carried
    # is not kept, and the average is the hub's own.
    return {"count": count, "average": round(exact, 1), "distribution": counts, "updated": updated.isoformat()}


def parse_manifest(body: bytes, base: str) -> Dict[str, Any]:
    """The manifest as the hub keeps it: ``listed``, ``name``, ``events``
    (clean entries), ``problems`` (events left out, and why), ``feedback``
    (per slug, the totals that passed) and ``feedback_refused`` (slugs whose
    totals did not: the hub keeps their last good ones)."""
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise ManifestError(f"not JSON: {exc.__class__.__name__}") from exc
    if not isinstance(data, dict):
        raise ManifestError("not a JSON object")
    if data.get("listed") is not True:
        return {"listed": False, "name": "", "events": [], "problems": [], "feedback": {}, "feedback_refused": []}
    name = clean_text(data.get("name"), 80)
    if not name:
        raise ManifestError("no name")
    version = data.get("manifest_version", 1)
    problems: List[str] = []
    if not isinstance(version, int) or version < 1:
        raise ManifestError("bad manifest_version")
    if version > MANIFEST_VERSION:
        problems.append(f"manifest_version {version} is newer than this hub's {MANIFEST_VERSION}: read as {MANIFEST_VERSION}")
    raw_events = data.get("events")
    if not isinstance(raw_events, list):
        raise ManifestError("events is not a list")
    if len(raw_events) > MAX_EVENTS:
        problems.append(f"{len(raw_events)} events: only the first {MAX_EVENTS} read")
    cleaned: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    totals: Dict[str, Dict[str, Any]] = {}
    refused: List[str] = []
    for raw in raw_events[:MAX_EVENTS]:
        try:
            entry = clean_event(raw, base)
        except ManifestError as exc:
            problems.append(str(exc))
            continue
        if entry["slug"] in seen:
            problems.append(f"{entry['slug']}: twice, the second left out")
            continue
        seen.add(entry["slug"])
        cleaned.append(entry)
        try:
            block = clean_feedback(raw.get("feedback"))
        except ManifestError as exc:
            problems.append(f"{entry['slug']}: feedback left out: {exc}")
            refused.append(entry["slug"])
            continue
        if block:
            totals[entry["slug"]] = block
    return {
        "listed": True, "name": name, "events": cleaned, "problems": problems[:40],
        "feedback": totals, "feedback_refused": refused,
    }


# ---------------------------------------------------------------- the database

_lock = threading.RLock()
_ready: Dict[str, Any] = {"db": None}


def _db():
    with content._lock:  # noqa: SLF001 - one database, one lock
        db = content._db()  # noqa: SLF001
        if _ready["db"] is not db:
            db.executescript(SCHEMA)
            _add_missing_columns(db)
            _ready["db"] = db
        return db


def _add_missing_columns(db) -> None:
    """Bring a hub database from before ADDED_COLUMNS up to date. Adding a
    column keeps every row, so the hub forgets no instance or approval."""
    for table, column, declaration in ADDED_COLUMNS:
        have = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
        if column not in have:
            db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}")  # noqa: S608 - fixed names
    db.commit()


def _bump() -> None:
    content.set_meta(REVISION_KEY, str(int(content.get_meta(REVISION_KEY, "0") or 0) + 1))


def revision() -> int:
    _db()
    return int(content.get_meta(REVISION_KEY, "0") or 0)


def _instance_id(base: str) -> str:
    parts = urlsplit(base)
    text = (parts.netloc + parts.path).lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:48] or "instance"


def instances() -> List[Dict[str, Any]]:
    with content._lock:  # noqa: SLF001
        rows = _db().execute("SELECT id, base_url, added, state FROM hub_instances ORDER BY added").fetchall()
    return [{"id": r[0], "base_url": r[1], "added": r[2], "state": json.loads(r[3] or "{}")} for r in rows]


def get_instance(instance_id: str) -> Optional[Dict[str, Any]]:
    return next((i for i in instances() if i["id"] == instance_id), None)


def _save_state(instance_id: str, state: Dict[str, Any]) -> None:
    with content._lock:  # noqa: SLF001
        db = _db()
        db.execute("UPDATE hub_instances SET state = ? WHERE id = ?", (json.dumps(state), instance_id))
        db.commit()


def add_instance(base_url: str) -> Dict[str, Any]:
    base = check_base_url(base_url)
    with content._lock:  # noqa: SLF001
        if len(instances()) >= MAX_INSTANCES:
            raise HubError(f"At most {MAX_INSTANCES} instances.")
        if any(i["base_url"] == base for i in instances()):
            raise HubError("That instance is on the list already.")
        instance_id = _instance_id(base)
        taken = {i["id"] for i in instances()}
        n = 2
        while instance_id in taken:
            instance_id = f"{_instance_id(base)[:44]}-{n}"
            n += 1
        db = _db()
        db.execute(
            "INSERT INTO hub_instances (id, base_url, added, state) VALUES (?, ?, ?, '{}')",
            (instance_id, base, time.time()),
        )
        db.commit()
    logger.info("Hub: %s added as %s", base, instance_id)
    return get_instance(instance_id) or {}


def remove_instance(instance_id: str) -> bool:
    with content._lock:  # noqa: SLF001
        db = _db()
        gone = db.execute("DELETE FROM hub_instances WHERE id = ?", (instance_id,)).rowcount
        db.execute("DELETE FROM hub_events WHERE instance = ?", (instance_id,))
        db.commit()
    if gone:
        _bump()
    return bool(gone)


def event_rows(instance_id: Optional[str] = None) -> List[Dict[str, Any]]:
    query = "SELECT instance, slug, status, entry, approved, declined, first_seen, updated, feedback FROM hub_events"
    args: Tuple[Any, ...] = ()
    if instance_id:
        query += " WHERE instance = ?"
        args = (instance_id,)
    with content._lock:  # noqa: SLF001
        rows = _db().execute(query + " ORDER BY first_seen, slug", args).fetchall()
    return [
        {
            "instance": r[0], "slug": r[1], "status": r[2], "entry": json.loads(r[3]),
            "approved": json.loads(r[4] or "{}"), "declined": json.loads(r[5] or "{}"),
            "first_seen": r[6], "updated": r[7], "feedback": json.loads(r[8]) if r[8] else None,
        }
        for r in rows
    ]


def _waiting(row: Dict[str, Any]) -> Dict[str, str]:
    """The gated values of an approved event that changed and wait."""
    if row["status"] != "approved":
        return {}
    out = {}
    for key in GATED:
        now = row["entry"].get(key, "")
        if now != row["approved"].get(key, "") and now != row["declined"].get(key):
            out[key] = now
    return out


def _feedback_kept(slug: str, manifest: Dict[str, Any], row: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """An event's feedback after this read: the new totals; the last good
    ones if the new were refused; none if the instance sent none (it stopped
    sharing, or the event fell under the floor)."""
    if slug in manifest.get("feedback", {}):
        return manifest["feedback"][slug]
    if slug in manifest.get("feedback_refused", []) and row is not None:
        return row["feedback"]
    return None


def _apply(instance_id: str, manifest: Dict[str, Any]) -> Dict[str, int]:
    """Bring an instance's events in line with what it published."""
    counts = {"new": 0, "updated": 0, "gone": 0}
    current = {row["slug"]: row for row in event_rows(instance_id)}
    wanted = {entry["slug"]: entry for entry in manifest["events"]}
    now = time.time()
    with content._lock:  # noqa: SLF001
        db = _db()
        for slug, row in current.items():
            if slug not in wanted:
                db.execute("DELETE FROM hub_events WHERE instance = ? AND slug = ?", (instance_id, slug))
                counts["gone"] += 1
        for slug, entry in wanted.items():
            row = current.get(slug)
            totals = _feedback_kept(slug, manifest, row)
            stored = json.dumps(totals) if totals else ""
            if row is None:
                db.execute(
                    "INSERT INTO hub_events (instance, slug, status, entry, first_seen, updated, feedback) VALUES (?, ?, 'pending', ?, ?, ?, ?)",
                    (instance_id, slug, json.dumps(entry), now, now, stored),
                )
                counts["new"] += 1
                continue
            if row["entry"] != entry:
                db.execute(
                    "UPDATE hub_events SET entry = ?, updated = ? WHERE instance = ? AND slug = ?",
                    (json.dumps(entry), now, instance_id, slug),
                )
                counts["updated"] += 1
            # Feedback is not a change to the event: it is not counted, and
            # nothing on the overview depends on it.
            if row["feedback"] != totals:
                db.execute(
                    "UPDATE hub_events SET feedback = ? WHERE instance = ? AND slug = ?",
                    (stored, instance_id, slug),
                )
        db.commit()
    if any(counts.values()):
        _bump()
    return counts


def _withdraw(instance_id: str) -> int:
    """The instance no longer agrees to be listed: forget its events."""
    with content._lock:  # noqa: SLF001
        db = _db()
        gone = db.execute("DELETE FROM hub_events WHERE instance = ?", (instance_id,)).rowcount
        db.commit()
    if gone:
        _bump()
    return gone


# ---------------------------------------------------------------- reading


def _due(state: Dict[str, Any], now: float) -> bool:
    """Every refresh_minutes; after failures less often, up to a day."""
    last = state.get("last_try") or 0
    every = max(5, settings.hub.refresh_minutes) * 60
    failures = int(state.get("failures") or 0)
    if failures:
        every = min(86400, every * (2 ** min(failures, 6)))
    return now - last >= every


def refresh_instance(instance_id: str) -> Dict[str, Any]:
    """Read one instance's manifest now, and say what happened."""
    found = get_instance(instance_id)
    if found is None:
        raise HubError("No such instance.")
    base, state = found["base_url"], found["state"]
    now = time.time()
    state["last_try"] = now
    result: Dict[str, Any] = {"id": instance_id}
    try:
        status, body, headers = fetch(
            f"{base}/api/v1/manifest",
            settings.hub.max_manifest_kb * 1024,
            "application/json",
            etag=state.get("etag", "") if state.get("listed") else "",
        )
        if status == 304:
            result["outcome"] = "unchanged"
        else:
            kind = headers.get("content-type", "").split(";", 1)[0].strip().lower()
            if kind != "application/json":
                raise ManifestError(f"answered {kind or 'no content type'}, not application/json")
            manifest = parse_manifest(body, base)
            state["etag"] = clean_text(headers.get("etag", ""), 120)
            state["problems"] = manifest["problems"]
            if not manifest["listed"]:
                state["listed"] = False
                result["outcome"] = "not listed"
                result["removed"] = _withdraw(instance_id)
            else:
                state["listed"] = True
                state["name"] = manifest["name"]
                result["outcome"] = "read"
                result.update(_apply(instance_id, manifest))
        state["last_ok"] = now
        state["failures"] = 0
        state["last_error"] = ""
    except (FetchError, ManifestError) as exc:
        state["failures"] = int(state.get("failures") or 0) + 1
        state["last_error"] = str(exc)[:300]
        result["outcome"] = "failed"
        result["error"] = state["last_error"]
        logger.warning("Hub: reading %s failed: %s", base, exc)
    _save_state(instance_id, state)
    _bump()
    return result


def refresh_due(force: bool = False) -> List[Dict[str, Any]]:
    now = time.time()
    return [
        refresh_instance(found["id"]) for found in instances() if force or _due(found["state"], now)
    ]


# ---------------------------------------------------------------- approving


def _row(instance_id: str, slug: str) -> Dict[str, Any]:
    row = next((r for r in event_rows(instance_id) if r["slug"] == slug), None)
    if row is None:
        raise HubError("No such event from that instance.")
    return row


def _copy_logo(source: str) -> str:
    """The instance's logo, read once and kept here as the hub's own."""
    if not source:
        return ""
    try:
        status, body, headers = fetch(source, settings.hub.max_image_kb * 1024, "image/webp")
    except FetchError as exc:
        raise HubError(f"The logo could not be read: {exc}") from exc
    if headers.get("content-type", "").split(";", 1)[0].strip().lower() != "image/webp":
        raise HubError("The logo is not served as image/webp.")
    try:
        stored = images.store(body, "logo", f"hub:{source[:120]}", max_pixels=MAX_LOGO_PIXELS, formats=["WEBP"])
    except images.ImageError as exc:
        raise HubError(f"The logo was refused: {exc}") from exc
    return str(stored["url"])


def _logo(source: str) -> Dict[str, str]:
    """The copied logo, or none and why: a logo that cannot be used does not
    hold the event back, it is shown with the placeholder instead."""
    try:
        return {"logo": _copy_logo(source), "logo_error": ""}
    except HubError as exc:
        logger.warning("Hub: %s", exc)
        return {"logo": "", "logo_error": str(exc)[:200]}


def _set(instance_id: str, slug: str, **fields: Any) -> None:
    sets = ", ".join(f"{key} = ?" for key in fields)
    values = [json.dumps(v) if isinstance(v, dict) else v for v in fields.values()]
    with content._lock:  # noqa: SLF001
        db = _db()
        db.execute(f"UPDATE hub_events SET {sets} WHERE instance = ? AND slug = ?", (*values, instance_id, slug))  # noqa: S608 - fixed names
        db.commit()
    _bump()


def approve(instance_id: str, slug: str) -> Dict[str, Any]:
    """Show the event, with its logo and website as they are now."""
    row = _row(instance_id, slug)
    entry = row["entry"]
    approved = {"logo_src": entry.get("logo_src", ""), "website": entry.get("website", ""), **_logo(entry.get("logo_src", ""))}
    _set(instance_id, slug, status="approved", approved=approved, declined={})
    return _row(instance_id, slug)


def reject(instance_id: str, slug: str) -> Dict[str, Any]:
    """Never show it (until the admin approves it after all)."""
    _row(instance_id, slug)
    _set(instance_id, slug, status="rejected")
    return _row(instance_id, slug)


def accept_changes(instance_id: str, slug: str) -> Dict[str, Any]:
    row = _row(instance_id, slug)
    if row["status"] != "approved":
        raise HubError("Approve the event first.")
    waiting = _waiting(row)
    approved = dict(row["approved"])
    if "logo_src" in waiting:
        approved["logo_src"] = waiting["logo_src"]
        approved.update(_logo(waiting["logo_src"]))
    if "website" in waiting:
        approved["website"] = waiting["website"]
    _set(instance_id, slug, approved=approved, declined={})
    return _row(instance_id, slug)


def decline_changes(instance_id: str, slug: str) -> Dict[str, Any]:
    """Keep the approved logo and website; this hub stops asking about the
    values declined (a later, different change asks again)."""
    row = _row(instance_id, slug)
    _set(instance_id, slug, declined={**row["declined"], **_waiting(row)})
    return _row(instance_id, slug)


# ---------------------------------------------------------------- the catalogue

_built: Dict[str, Any] = {"key": None, "events": []}


def _stale(state: Dict[str, Any], now: float) -> Tuple[bool, bool]:
    """(read long ago, too long ago to show)."""
    last = state.get("last_ok") or 0
    age = now - last
    return age > 3 * max(5, settings.hub.refresh_minutes) * 60, age > settings.hub.stale_days * 86400


def remote_events(own_slugs: Iterable[str]) -> List[events.Event]:
    """The approved events of every instance that still agrees, as the hub's
    catalogue lists them: an own slug, or one an earlier instance has,
    leaves the later one out (the admin page says so)."""
    try:
        key = (revision(), int(time.time() // 3600), frozenset(own_slugs))
    except content.ContentError as exc:
        logger.error("Hub: %s", exc)
        return []
    with _lock:
        if _built["key"] == key:
            return list(_built["events"])
    built: List[events.Event] = []
    taken = set(own_slugs)
    now = time.time()
    by_id = {found["id"]: found for found in instances()}
    for row in event_rows():
        found = by_id.get(row["instance"])
        if found is None or row["status"] != "approved" or not found["state"].get("listed"):
            continue
        stale, gone = _stale(found["state"], now)
        if gone or row["slug"] in taken:
            continue
        entry = dict(row["entry"])
        entry.pop("logo_src", None)
        entry["website"] = row["approved"].get("website", "")
        entry["partner"] = {**entry.get("partner", {}), "logo": row["approved"].get("logo", "")}
        try:
            event = events._parse_event(entry)  # noqa: SLF001 - the same checks as an own event
        except (events.CatalogueError, ValueError, TypeError) as exc:
            logger.error("Hub: %s from %s skipped: %s", row["slug"], row["instance"], exc)
            continue
        checked = datetime.fromtimestamp(found["state"].get("last_ok") or 0, timezone.utc)
        built.append(
            replace(
                event,
                remote=found["id"],
                remote_name=found["state"].get("name", "") or found["id"],
                remote_url=f"{found['base_url']}/e/{row['slug']}",
                remote_checked=checked.isoformat(timespec="minutes"),
                remote_stale=stale,
            )
        )
        taken.add(row["slug"])
    with _lock:
        _built["key"], _built["events"] = key, built
    return list(built)


def overview_for_admin(own_slugs: Iterable[str]) -> Dict[str, Any]:
    """Everything the admin's Hub tab shows."""
    own = set(own_slugs)
    listed = {(e.remote, e.slug) for e in remote_events(own)}
    rows = event_rows()
    out = []
    for found in instances():
        state = found["state"]
        stale, gone = _stale(state, time.time())
        mine = []
        for row in (r for r in rows if r["instance"] == found["id"]):
            entry = row["entry"]
            note = ""
            if row["status"] == "approved" and (found["id"], row["slug"]) not in listed:
                note = "This address is taken here, by an own event or another instance's" if not gone else "Not shown: the instance has not been read for too long"
            mine.append({
                "slug": row["slug"],
                "name": entry.get("name"),
                "start": entry.get("start"),
                "end": entry.get("end"),
                "city": (entry.get("location") or {}).get("city"),
                "status": row["status"],
                "website": entry.get("website"),
                "logo_src": entry.get("logo_src"),
                "approved": row["approved"],
                "waiting": _waiting(row),
                "note": note,
                "page": f"{found['base_url']}/e/{row['slug']}",
            })
        out.append({
            "id": found["id"],
            "base_url": found["base_url"],
            "name": state.get("name", ""),
            "listed": state.get("listed"),
            "last_ok": state.get("last_ok"),
            "last_try": state.get("last_try"),
            "last_error": state.get("last_error", ""),
            "failures": state.get("failures", 0),
            "problems": state.get("problems", []),
            "stale": stale,
            "events": mine,
        })
    return {
        "enabled": settings.hub.enabled,
        "refresh_minutes": settings.hub.refresh_minutes,
        "testing": {"allow_private": settings.hub.allow_private, "allow_http": settings.hub.allow_http},
        "instances": out,
    }


def feedback_for_admin() -> List[Dict[str, Any]]:
    """The feedback totals the instances share, one row per event, for the
    admin's Feedback tab beside the own events'; the newest first."""
    by_id = {found["id"]: found for found in instances()}
    out = []
    for row in event_rows():
        found = by_id.get(row["instance"])
        totals = row["feedback"]
        if found is None or not totals:
            continue
        out.append({
            "instance": found["id"],
            "instance_name": found["state"].get("name", "") or found["id"],
            "base_url": found["base_url"],
            "slug": row["slug"],
            "name": row["entry"].get("name"),
            "status": row["status"],
            "count": totals["count"],
            "average": totals["average"],
            "distribution": dict(totals["distribution"]),
            "updated": totals["updated"],
        })
    return sorted(out, key=lambda r: (r["updated"], r["count"]), reverse=True)


# ---------------------------------------------------------------- in the background


class Reader:
    """Reads the instances that are due, every few minutes. Only on a hub."""

    POLL_S = 300

    def __init__(self) -> None:
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self.last_cycle: Optional[str] = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> bool:
        import os  # noqa: PLC0415

        if self.running or not settings.hub.enabled or os.environ.get("EFW_HUB_READER") == "0":
            return self.running
        if settings.hub.allow_private or settings.hub.allow_http:
            logger.warning(
                "Hub: hub.allow_private / hub.allow_http are on. The hub may be pointed at the "
                "home network: for testing only."
            )
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="hub-reader", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        self._stop.wait(20)  # let the site come up first
        while not self._stop.is_set():
            try:
                refresh_due()
            except Exception:  # noqa: BLE001 - the thread must outlive one bad cycle
                logger.exception("Hub: reading the instances failed")
            try:
                # Verified events: each one's proof read again once a day (app/hub/verify.py).
                from app.hub import verify  # noqa: PLC0415

                verify.recheck_due()
            except Exception:  # noqa: BLE001
                logger.exception("Hub: re-checking the verified events failed")
            self.last_cycle = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self._stop.wait(self.POLL_S)


reader = Reader()
