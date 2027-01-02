"""Verified events: the hub vouches that a con runs its own page (2026-12-21).

Anyone can run Weatherfur in Docker and call an event "Eurofurence". The hub
(weatherfur.org) therefore checks, for an event it lists, that the con's
official website points at the Weatherfur instance the event comes from,
and shows a small tick beside the event's name when it does.
docs/areas/hub.md, "Hub and federation: Verification", gives the reasons.

**The proof.** The hub's admin enters, per event, the con's official domain
(``eurofurence.org``). The con puts either

* a file ``https://<domain>/.well-known/weatherfur.json`` listing the
  instance's address and the event's slug (preferred: a machine can read
  it, nothing else on the site can be mistaken for it), or
* a link ``<a href="<instance>">`` (or to ``<instance>/e/<slug>``) on its
  official page, by default ``https://<domain>/`` (the fallback).

Both are read with the hub's guarded fetcher (app/hub/federation.py: public
addresses only, HTTPS, no redirects, size and time limits, no compressed
answers) and treated as hostile.

**The admin decides.** A check passing only says what the con's site says;
the tick needs the admin's "Verify". "Revoke" takes it away at any time. The
hub's own events can be verified by the admin directly (method ``admin``),
and so can any listed event with "Verify by hand" (``vouch``): no proof is
read, the daily check skips it, it stays until revoked.

**Kept true.** A verified event's proof is read again every day (the hub's
reader, federation.Reader). One failed day does not take the tick away: after
``GRACE_FAILURES`` failed days in a row it goes, and the admin's log says why.

**Who sees what.** Everything about managing it (the list, the buttons, the
check results, the log) is under /admin/api/verify, which answers only from
the home network or through Cloudflare Access on the admin's own address, and
then asks for the admin login. ``admin.lan_only`` off does not open it
(``_guard``). The public sees the tick and a read-only record:
``/api/v1/verify/<slug>`` and the page ``/verify/<slug>``.

**An instance that is not the hub** never says by itself that it is
verified. It asks the hub's public record, with the same guarded fetcher, and
shows the tick only when the hub says the event is verified *for this very
instance's address* (``site.public_url``). The tick links to the hub's record,
so a tick copied onto a rogue copy is exposed by one click.

Kept in the admin database (app/content.py): ``hub_verify``.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from app import access, assets, auth, content
from app.cons import events
from app.hub import hublink
from app.config import settings

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS hub_verify (
    instance TEXT NOT NULL, slug TEXT NOT NULL,
    domain TEXT NOT NULL DEFAULT '', page TEXT NOT NULL DEFAULT '',
    verified INTEGER NOT NULL DEFAULT 0, method TEXT NOT NULL DEFAULT '',
    base_url TEXT NOT NULL DEFAULT '',
    first_verified REAL, last_checked REAL, last_ok REAL,
    failures INTEGER NOT NULL DEFAULT 0,
    last_result TEXT NOT NULL DEFAULT '{}', log TEXT NOT NULL DEFAULT '[]',
    PRIMARY KEY (instance, slug)
);
"""

#: Columns that came after the table: (table, column, declaration), as in
#: app/hub/federation.py. None yet.
ADDED_COLUMNS: Tuple[Tuple[str, str, str], ...] = ()

#: The instance id of the hub's own events, and how the admin's URLs say it
#: (an instance id never starts with "_": federation._instance_id).
OWN = ""
OWN_KEY = "_own"

METHODS = ("well-known", "link", "admin")
WELL_KNOWN = "/.well-known/weatherfur.json"
MAX_WELL_KNOWN = 32 * 1024
MAX_PAGE = 512 * 1024
#: Entries read from a well-known file, and slugs per entry.
MAX_ENTRIES = 20
MAX_SLUGS = 200
#: Links looked at on a page.
MAX_LINKS = 5000
#: Failed daily checks in a row before a verified event loses its tick.
GRACE_FAILURES = 3
#: How often a verified event's proof is read again: daily (a little under
#: a day, so the reader's five-minute rounds do not push it a day on).
RECHECK_S = 86400 - 900
LOG_KEEP = 30

#: An instance asking the hub: a good answer is kept 6 hours, a failed read
#: retried after one; the last good one is kept through failures for 3 days.
HUB_TTL_S = 6 * 3600
HUB_RETRY_S = 3600
HUB_KEEP_S = 3 * 86400
MAX_HUB_ANSWER = 16 * 1024

DOMAIN = re.compile(r"^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]$")
SLUG = events.SLUG


class VerifyError(ValueError):
    """A check or an admin request that cannot be done: the message says why."""


# ---------------------------------------------------------------- the fetcher


def fetch_url(url: str, max_bytes: int, accept: str) -> Tuple[int, bytes, Dict[str, str]]:
    """The hub's guarded fetcher (federation.fetch). A function of its own so
    the tests can put a fake in its place without loosening the real one."""
    from app.hub import federation  # noqa: PLC0415 - federation imports events, as this does

    return federation.fetch(url, max_bytes, accept)


def _fetch_errors() -> Tuple[type, ...]:
    from app.hub import federation  # noqa: PLC0415

    return (federation.FetchError,)


# ---------------------------------------------------------------- cleaning input


def clean_domain(text: Any) -> str:
    """A host name as the admin types it, tidied: ``https://www.Con.org/x``
    becomes ``www.con.org``. Letters, digits, dots and dashes only."""
    if not isinstance(text, str):
        raise VerifyError("The domain must be text.")
    text = text.strip().lower()
    if "://" in text:
        parts = urlsplit(text)
        if parts.username or parts.password:
            raise VerifyError("No user name or password in the domain.")
        text = parts.hostname or ""
    text = text.split("/", 1)[0].rstrip(".")
    if not DOMAIN.match(text):
        raise VerifyError("That is not a domain like eurofurence.org.")
    return text


def _on_domain(host: str, domain: str) -> bool:
    host = (host or "").lower().rstrip(".")
    return host == domain or host.endswith("." + domain)


def clean_page(text: Any, domain: str) -> str:
    """The official page to look for the link on: https, on the domain (or
    one of its subdomains), no port, user or #fragment. Empty means the
    domain's front page."""
    if text in (None, ""):
        return ""
    if not isinstance(text, str) or len(text) > 300:
        raise VerifyError("The page address is too long.")
    text = text.strip()
    if any(ch.isspace() or ch in '<>"\'`\\' for ch in text):
        raise VerifyError("The page address has characters it should not.")
    parts = urlsplit(text)
    if parts.scheme != "https":
        raise VerifyError("The page address must start with https://")
    if parts.username or parts.password or parts.port:
        raise VerifyError("No user name, password or port in the page address.")
    if not _on_domain(parts.hostname or "", domain):
        raise VerifyError(f"The page must be on {domain}.")
    return f"https://{(parts.hostname or '').lower()}{parts.path or '/'}" + (f"?{parts.query}" if parts.query else "")


def normal_url(url: Any) -> str:
    """An address as two of them are compared: scheme, host (lower case),
    port when not the usual one, path without a trailing slash; no query,
    no fragment, no user. Empty when it is not one."""
    if not isinstance(url, str) or len(url) > 300:
        return ""
    try:
        parts = urlsplit(url.strip())
        port = parts.port
    except ValueError:
        return ""
    if parts.scheme not in ("https", "http") or not parts.hostname or parts.username or parts.password:
        return ""
    host = parts.hostname.lower().rstrip(".")
    netloc = f"[{host}]" if ":" in host else host
    if port and port != {"https": 443, "http": 80}[parts.scheme]:
        netloc += f":{port}"
    return f"{parts.scheme}://{netloc}{parts.path.rstrip('/')}"


# ---------------------------------------------------------------- the proof


def parse_well_known(body: bytes) -> List[Dict[str, Any]]:
    """The entries of a weatherfur.json, each ``{"url", "events"}``, the url
    normalised. Whatever does not fit is left out; a file with nothing usable
    is a VerifyError. The shape::

        {"weatherfur": 1,
         "instances": [{"url": "https://weather.example-con.org",
                        "events": ["example-con-2027"]}]}
    """
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise VerifyError(f"the file is not JSON ({exc.__class__.__name__})") from exc
    if not isinstance(data, dict):
        raise VerifyError("the file is not a JSON object")
    raw = data.get("instances")
    if not isinstance(raw, list):
        raise VerifyError('the file has no "instances" list')
    entries: List[Dict[str, Any]] = []
    for item in raw[:MAX_ENTRIES]:
        if not isinstance(item, dict):
            continue
        url = normal_url(item.get("url"))
        if not url.startswith("https://"):
            continue
        slugs = item.get("events")
        if not isinstance(slugs, list):
            continue
        clean = [s for s in slugs[:MAX_SLUGS] if isinstance(s, str) and SLUG.match(s)]
        if clean:
            entries.append({"url": url, "events": clean})
    if not entries:
        raise VerifyError("the file lists no instance with https:// and events")
    return entries


def well_known_lists(entries: List[Dict[str, Any]], base: str, slug: str) -> bool:
    want = normal_url(base)
    return bool(want) and any(e["url"] == want and slug in e["events"] for e in entries)


class _Links(HTMLParser):
    """Every <a href> of a page, as written, up to MAX_LINKS."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        if tag != "a" or len(self.links) >= MAX_LINKS:
            return
        for key, value in attrs:
            if key == "href" and value and len(value) <= 400:
                self.links.append(value.strip())


def links_in(html: str) -> List[str]:
    parser = _Links()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # noqa: BLE001 - a hostile page must not take the check down
        pass
    return parser.links


def page_links_to(links: List[str], page_url: str, base: str, slug: str) -> bool:
    """Does one of the links lead to the instance (its front page, or the
    event's page there)?"""
    want = normal_url(base)
    if not want:
        return False
    event_page = f"{want}/e/{slug}"
    for href in links:
        if href.lower().startswith(("javascript:", "data:", "mailto:")):
            continue
        got = normal_url(urljoin(page_url, href))
        if got in (want, event_page) or got.startswith(event_page + "/"):
            return True
    return False


def _content_type(headers: Dict[str, str]) -> str:
    return headers.get("content-type", "").split(";", 1)[0].strip().lower()


def check(domain: str, page: str, base: str, slug: str,
          fetch: Optional[Callable[..., Tuple[int, bytes, Dict[str, str]]]] = None) -> Dict[str, Any]:
    """Read the con's proof now: the well-known file first, the page link
    second. ``{"ok", "method", "detail", "at"}``; never raises for what the
    con's site does."""
    get = fetch or fetch_url
    errors = _fetch_errors() + (VerifyError,)
    tried: List[str] = []
    file_url = f"https://{domain}{WELL_KNOWN}"
    try:
        _status, body, headers = get(file_url, MAX_WELL_KNOWN, "application/json")
        kind = _content_type(headers)
        if kind not in ("application/json", "text/plain", ""):
            raise VerifyError(f"served as {kind}, not application/json")
        if well_known_lists(parse_well_known(body), base, slug):
            return _result(True, "well-known", f"{file_url} lists {base} for {slug}")
        tried.append(f"{file_url} does not list {base} with {slug}")
    except errors as exc:
        tried.append(f"{file_url}: {_hint(exc)}")
    page_url = page or f"https://{domain}/"
    try:
        _status, body, headers = get(page_url, MAX_PAGE, "text/html")
        kind = _content_type(headers)
        if kind not in ("text/html", "application/xhtml+xml"):
            raise VerifyError(f"served as {kind or 'nothing'}, not a web page")
        if page_links_to(links_in(body.decode("utf-8", errors="replace")), page_url, base, slug):
            return _result(True, "link", f"{page_url} links to {base}")
        tried.append(f"{page_url} has no link to {base}")
    except errors as exc:
        tried.append(f"{page_url}: {_hint(exc)}")
    return _result(False, "", "; ".join(tried)[:600])


def _hint(exc: Exception) -> str:
    text = str(exc)
    if "redirect" in text:
        text += " (enter the address it redirects to, often with www.)"
    return text[:300]


def _result(ok: bool, method: str, detail: str) -> Dict[str, Any]:
    return {"ok": ok, "method": method, "detail": detail, "at": time.time()}


# ---------------------------------------------------------------- the database

_ready: Dict[str, Any] = {"db": None}
COLUMNS = ("instance", "slug", "domain", "page", "verified", "method", "base_url", "first_verified",
           "last_checked", "last_ok", "failures", "last_result", "log")


def _db():
    with content._lock:  # noqa: SLF001 - one database, one lock
        db = content._db()  # noqa: SLF001
        if _ready["db"] is not db:
            db.executescript(SCHEMA)
            for table, column, declaration in ADDED_COLUMNS:
                have = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
                if column not in have:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}")  # noqa: S608 - fixed names
            db.commit()
            _ready["db"] = db
        return db


def _from_row(row) -> Dict[str, Any]:
    rec = dict(zip(COLUMNS, row))
    rec["verified"] = bool(rec["verified"])
    rec["last_result"] = json.loads(rec["last_result"] or "{}")
    rec["log"] = json.loads(rec["log"] or "[]")
    return rec


def records() -> List[Dict[str, Any]]:
    with content._lock:  # noqa: SLF001
        rows = _db().execute(f"SELECT {', '.join(COLUMNS)} FROM hub_verify ORDER BY instance, slug").fetchall()  # noqa: S608
    return [_from_row(r) for r in rows]


def record(instance: str, slug: str) -> Optional[Dict[str, Any]]:
    with content._lock:  # noqa: SLF001
        row = _db().execute(
            f"SELECT {', '.join(COLUMNS)} FROM hub_verify WHERE instance = ? AND slug = ?",  # noqa: S608
            (instance, slug),
        ).fetchone()
    return _from_row(row) if row else None


def _blank(instance: str, slug: str) -> Dict[str, Any]:
    return {
        "instance": instance, "slug": slug, "domain": "", "page": "", "verified": False, "method": "",
        "base_url": "", "first_verified": None, "last_checked": None, "last_ok": None, "failures": 0,
        "last_result": {}, "log": [],
    }


def _save(rec: Dict[str, Any]) -> None:
    values = [rec[c] for c in COLUMNS]
    values[COLUMNS.index("verified")] = 1 if rec["verified"] else 0
    values[COLUMNS.index("last_result")] = json.dumps(rec["last_result"])
    values[COLUMNS.index("log")] = json.dumps(rec["log"][:LOG_KEEP])
    with content._lock:  # noqa: SLF001
        db = _db()
        db.execute(
            f"INSERT OR REPLACE INTO hub_verify ({', '.join(COLUMNS)}) VALUES ({', '.join('?' * len(COLUMNS))})",  # noqa: S608
            values,
        )
        db.commit()


def _log(rec: Dict[str, Any], what: str, detail: str = "") -> None:
    rec["log"] = [{"at": time.time(), "what": what, "detail": detail[:400]}] + rec["log"][: LOG_KEEP - 1]
    logger.info("Verify %s/%s: %s %s", rec["instance"] or "own", rec["slug"], what, detail[:200])


# ---------------------------------------------------------------- what can be verified


def own_base() -> str:
    """This hub's own address, for its own events."""
    return normal_url(settings.site.public_url) or hublink.HUB_URL


def hub_name() -> str:
    """The hub as the tick names it: "weatherfur.org"."""
    return urlsplit(own_base()).hostname or "weatherfur.org"


def _instance_base(instance: str) -> str:
    """The address the hub's admin entered for an instance; '' if it is not
    on the list any more."""
    if instance == OWN:
        return own_base()
    from app.hub import federation  # noqa: PLC0415

    found = federation.get_instance(instance)
    return found["base_url"] if found else ""


def _target(instance: str, slug: str) -> Dict[str, Any]:
    """An event the admin can verify: one of the hub's own, or one an
    instance offers (whatever its status: it may be verified before it is
    shown)."""
    if not SLUG.match(slug or ""):
        raise VerifyError("No such event.")
    if instance == OWN:
        found = next((e for e in events.local_catalogue() if e.slug == slug), None)
        if found is None:
            raise VerifyError("No such event of this hub's own.")
        return {"name": found.name, "website": found.website, "base": own_base(), "status": "own"}
    from app.hub import federation  # noqa: PLC0415

    inst = federation.get_instance(instance)
    row = next((r for r in federation.event_rows(instance) if r["slug"] == slug), None) if inst else None
    if inst is None or row is None:
        raise VerifyError("No such event from that instance.")
    # The website the admin approved, never one waiting: a website change is
    # gated (federation.GATED), so it is only a suggestion either way.
    website = row["approved"].get("website", "") if row["status"] == "approved" else row["entry"].get("website", "")
    return {"name": row["entry"].get("name", slug), "website": website, "base": inst["base_url"], "status": row["status"]}


def targets() -> List[Dict[str, Any]]:
    """Everything the admin's Verify tab lists: the hub's own events, then
    every instance's, each with its record; then records whose event is gone."""
    from app.hub import federation  # noqa: PLC0415

    by_key = {(r["instance"], r["slug"]): r for r in records()}
    out: List[Dict[str, Any]] = []
    for found in events.local_catalogue():
        out.append(_admin_row(OWN, found.slug, found.name, found.website, own_base(), "own", "", by_key.pop((OWN, found.slug), None)))
    for inst in federation.instances():
        for row in federation.event_rows(inst["id"]):
            website = row["approved"].get("website", "") if row["status"] == "approved" else row["entry"].get("website", "")
            out.append(_admin_row(
                inst["id"], row["slug"], row["entry"].get("name", row["slug"]), website, inst["base_url"],
                row["status"], inst["state"].get("name", "") or inst["id"], by_key.pop((inst["id"], row["slug"]), None),
            ))
    for (instance, slug), rec in by_key.items():
        out.append(_admin_row(instance, slug, slug, "", _instance_base(instance), "gone", instance or "own", rec))
    return out


def _admin_row(instance: str, slug: str, name: str, website: str, base: str, status: str,
               instance_name: str, rec: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    rec = rec or _blank(instance, slug)
    suggestion = ""
    if website:
        try:
            suggestion = clean_domain(website)
        except VerifyError:
            suggestion = ""
    if suggestion.startswith("www."):
        suggestion = suggestion[4:]
    stale_base = bool(rec["verified"] and instance != OWN and rec["base_url"] and rec["base_url"] != base)
    return {
        "key": instance or OWN_KEY, "instance": instance, "instance_name": instance_name, "slug": slug,
        "name": name, "status": status, "base_url": base, "website": website, "suggested_domain": suggestion,
        "domain": rec["domain"], "page": rec["page"], "verified": rec["verified"], "method": rec["method"],
        "first_verified": rec["first_verified"], "last_checked": rec["last_checked"], "last_ok": rec["last_ok"],
        "failures": rec["failures"], "grace": GRACE_FAILURES, "last_result": rec["last_result"], "log": rec["log"],
        "proof_file": f"https://{rec['domain']}{WELL_KNOWN}" if rec["domain"] else "",
        "example": {"weatherfur": 1, "instances": [{"url": base, "events": [slug]}]},
        "note": "The instance's address changed since it was verified: verify again." if stale_base else "",
    }


# ---------------------------------------------------------------- the admin's actions


def set_domain(instance: str, slug: str, domain: str, page: str = "") -> Dict[str, Any]:
    _target(instance, slug)
    domain = clean_domain(domain) if domain else ""
    page = clean_page(page, domain) if domain else ""
    rec = record(instance, slug) or _blank(instance, slug)
    if rec["domain"] != domain and rec["verified"] and rec["method"] != "admin":
        rec["verified"] = False
        _log(rec, "Revoked", f"the official domain changed from {rec['domain']} to {domain or 'none'}")
    if (rec["domain"], rec["page"]) != (domain, page):
        _log(rec, "Domain set", f"{domain or 'none'}" + (f", page {page}" if page else ""))
    rec["domain"], rec["page"] = domain, page
    rec["failures"] = 0 if not rec["verified"] else rec["failures"]
    _save(rec)
    return rec


def run_check(instance: str, slug: str, daily: bool = False,
              fetch: Optional[Callable[..., Tuple[int, bytes, Dict[str, str]]]] = None) -> Dict[str, Any]:
    """Read the proof now and keep the result. On a verified event a pass
    resets the count of failures; a failed daily check adds one, and the
    GRACE_FAILURES-th takes the tick away. The admin's "Check now" never
    counts a failure (clicking it three times is not three days)."""
    rec = record(instance, slug) or _blank(instance, slug)
    if not rec["domain"]:
        raise VerifyError("Enter the con's official domain first.")
    base = _instance_base(instance)
    now = time.time()
    if not base:
        result = _result(False, "", "the instance is no longer on the hub's list")
    else:
        result = check(rec["domain"], rec["page"], base, slug, fetch=fetch)
    rec["last_result"], rec["last_checked"] = result, now
    counted = rec["verified"] and rec["method"] != "admin"
    if result["ok"]:
        if counted and rec["failures"]:
            _log(rec, "Check passed again", result["detail"])
        elif counted and rec["method"] != result["method"]:
            _log(rec, f"Proof now by {result['method']}", result["detail"])
        elif not daily:
            _log(rec, "Check passed", result["detail"])
        if counted:
            # A con may move from the link to the file: either proves it.
            rec["method"], rec["base_url"] = result["method"], base
        rec["failures"], rec["last_ok"] = 0, now
    elif counted and daily:
        rec["failures"] = int(rec["failures"] or 0) + 1
        if rec["failures"] >= GRACE_FAILURES:
            rec["verified"] = False
            _log(rec, "Tick dropped", f"{rec['failures']} daily checks failed in a row: {result['detail']}")
        else:
            _log(rec, f"Daily check failed ({rec['failures']} of {GRACE_FAILURES}, the tick stays)", result["detail"])
    elif counted:
        _log(rec, "Check failed (by hand: not counted, the tick stays)", result["detail"])
    elif not daily:
        _log(rec, "Check failed", result["detail"])
    _save(rec)
    return rec


def mark_verified(instance: str, slug: str,
                  fetch: Optional[Callable[..., Tuple[int, bytes, Dict[str, str]]]] = None) -> Dict[str, Any]:
    """The admin's "Verify". An instance's event needs its proof to pass now.
    The hub's own event can be verified directly, without a domain (method
    ``admin``); with a domain its proof is read like any other."""
    target = _target(instance, slug)
    rec = record(instance, slug) or _blank(instance, slug)
    if instance != OWN and not rec["domain"]:
        raise VerifyError("Enter the con's official domain first.")
    now = time.time()
    if rec["domain"]:
        rec = run_check(instance, slug, fetch=fetch)
        result = rec["last_result"]
        if not result.get("ok") and instance != OWN:
            raise VerifyError(f"The check did not pass: {result.get('detail', '')}")
        method = result["method"] if result.get("ok") else "admin"
    else:
        method = "admin"
    rec["verified"], rec["method"], rec["base_url"], rec["failures"] = True, method, target["base"], 0
    rec["first_verified"] = rec["first_verified"] or now
    rec["last_ok"] = now
    if method == "admin":
        rec["last_checked"] = now
    _log(rec, "Verified", f"by the admin, method {method}" + (f", domain {rec['domain']}" if rec["domain"] else ""))
    _save(rec)
    return rec


def vouch(instance: str, slug: str) -> Dict[str, Any]:
    """The hub owner's "Verify by hand" (2026-12-22): the tick for any event,
    with no proof read. For a con the owner knows runs the page but whose site
    cannot carry the file or a link. Method ``admin``: the daily re-check
    leaves it alone, so it stays until the owner revokes it."""
    target = _target(instance, slug)
    rec = record(instance, slug) or _blank(instance, slug)
    now = time.time()
    rec["verified"], rec["method"], rec["base_url"], rec["failures"] = True, "admin", target["base"], 0
    rec["first_verified"] = rec["first_verified"] or now
    rec["last_ok"] = rec["last_checked"] = now
    _log(rec, "Verified by hand", "by the hub owner, no proof read" + (f", domain {rec['domain']}" if rec["domain"] else ""))
    _save(rec)
    return rec


def revoke(instance: str, slug: str, why: str = "by the admin") -> Dict[str, Any]:
    rec = record(instance, slug)
    if rec is None:
        raise VerifyError("Nothing to revoke.")
    was = rec["verified"]
    rec["verified"], rec["failures"] = False, 0
    rec["first_verified"] = None
    _log(rec, "Revoked" if was else "Revoked (was not verified)", why)
    _save(rec)
    return rec


def forget(instance: str, slug: str) -> bool:
    with content._lock:  # noqa: SLF001
        db = _db()
        gone = db.execute("DELETE FROM hub_verify WHERE instance = ? AND slug = ?", (instance, slug)).rowcount
        db.commit()
    return bool(gone)


def recheck_due(now: Optional[float] = None,
                fetch: Optional[Callable[..., Tuple[int, bytes, Dict[str, str]]]] = None) -> List[Dict[str, Any]]:
    """Every verified event whose proof was last read a day ago or more: read
    it again (called from the hub's reader, federation.Reader)."""
    if not settings.hub.enabled:
        return []
    now = now or time.time()
    done = []
    for rec in records():
        if not rec["verified"] or rec["method"] not in ("well-known", "link") or not rec["domain"]:
            continue
        if now - float(rec["last_checked"] or 0) < RECHECK_S:
            continue
        try:
            done.append(run_check(rec["instance"], rec["slug"], daily=True, fetch=fetch))
        except Exception:  # noqa: BLE001 - one bad record must not stop the others
            logger.exception("Verify: checking %s/%s failed", rec["instance"] or "own", rec["slug"])
    return done


# ---------------------------------------------------------------- the public record


def _day(seconds: Optional[float]) -> Optional[str]:
    if not seconds:
        return None
    return datetime.fromtimestamp(float(seconds), timezone.utc).date().isoformat()


def _hub_record(slug: str) -> Dict[str, Any]:
    """The hub's record of an event it lists, as anyone may read it."""
    out: Dict[str, Any] = {
        "slug": slug, "verified": False, "listed": False, "checked_by": hub_name(),
        "verify_url": f"/verify/{slug}",
    }
    found = events.get(slug)
    if found is None:
        return out
    instance = found.remote or OWN
    base = _instance_base(instance)
    out.update(listed=True, name=found.name, instance_url=base, event_url=f"{base}/e/{slug}" if base else "")
    rec = record(instance, slug)
    if not rec or not rec["verified"] or not base:
        return out
    if instance != OWN and rec["base_url"] != base:
        return out
    out.update(
        verified=True,
        domain=rec["domain"],
        method=rec["method"],
        first_verified=_day(rec["first_verified"]),
        last_checked=_day(rec["last_ok"] or rec["last_checked"]),
    )
    return out


# On an instance that is not the hub: what the hub says, cached.
_cache: Dict[str, Dict[str, Any]] = {}
_cache_lock = threading.Lock()
_busy: set = set()


def _hub_base() -> str:
    return hublink.HUB_URL.rstrip("/")


def read_hub_answer(body: bytes, slug: str, own: str) -> Optional[Dict[str, Any]]:
    """The hub's record for ``slug``, kept only if it says verified *for this
    instance's own address*. Everything is checked; None otherwise."""
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    if not isinstance(data, dict) or data.get("verified") is not True or data.get("slug") != slug:
        return None
    if not own or normal_url(data.get("instance_url")) != own:
        return None
    try:
        domain = clean_domain(data.get("domain") or "") if data.get("domain") else ""
    except VerifyError:
        return None
    method = data.get("method") if data.get("method") in METHODS else ""
    if not method:
        return None

    def day(value: Any) -> Optional[str]:
        if not isinstance(value, str) or len(value) != 10:
            return None
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError:
            return None

    return {
        "verified": True, "domain": domain, "method": method,
        "first_verified": day(data.get("first_verified")), "last_checked": day(data.get("last_checked")),
        "instance_url": own, "event_url": f"{own}/e/{slug}",
    }


def _ask_hub(slug: str) -> None:
    own = normal_url(settings.site.public_url)
    url = f"{_hub_base()}/api/v1/verify/{slug}"
    now = time.time()
    try:
        _status, body, headers = fetch_url(url, MAX_HUB_ANSWER, "application/json")
        if _content_type(headers) != "application/json":
            raise VerifyError("the hub did not answer JSON")
        found = read_hub_answer(body, slug, own)
        entry = {"at": now, "good_at": now, "record": found}
    except _fetch_errors() + (VerifyError,) as exc:
        logger.info("Verify: asking the hub about %s failed: %s", slug, exc)
        with _cache_lock:
            before = _cache.get(slug) or {}
        kept = before.get("record") if now - float(before.get("good_at") or 0) < HUB_KEEP_S else None
        entry = {"at": now - HUB_TTL_S + HUB_RETRY_S, "good_at": before.get("good_at") or 0, "record": kept}
    except Exception:  # noqa: BLE001 - a thread of its own: log, never raise
        logger.exception("Verify: asking the hub about %s failed", slug)
        entry = {"at": now - HUB_TTL_S + HUB_RETRY_S, "good_at": 0, "record": None}
    with _cache_lock:
        _cache[slug] = entry
        _busy.discard(slug)


def hub_view(slug: str, wait: bool = False) -> Optional[Dict[str, Any]]:
    """On an instance: the hub's word on one of its own events, from the
    cache; an old or missing answer is asked for in the background (``wait``
    asks at once: the tests)."""
    if not any(e.slug == slug for e in events.local_catalogue()):
        return None
    with _cache_lock:
        entry = _cache.get(slug)
        due = entry is None or time.time() - entry["at"] >= HUB_TTL_S
        start = due and slug not in _busy
        if start:
            _busy.add(slug)
    if start:
        if wait:
            _ask_hub(slug)
        else:
            threading.Thread(target=_ask_hub, args=(slug,), name=f"verify-{slug}", daemon=True).start()
    with _cache_lock:
        entry = _cache.get(slug)
    return entry["record"] if entry else None


def public_record(slug: str) -> Dict[str, Any]:
    """What /api/v1/verify/<slug> says. On the hub: its own record. On any
    other instance: what the hub says about this instance, or not verified."""
    if settings.hub.enabled:
        return _hub_record(slug)
    hub = _hub_base()
    out: Dict[str, Any] = {
        "slug": slug, "verified": False, "checked_by": urlsplit(hub).hostname or hub,
        "verify_url": f"{hub}/verify/{slug}", "source": "hub",
    }
    found = hub_view(slug)
    if found:
        out.update(found)
    return out


def verified_map() -> Dict[str, Dict[str, Any]]:
    """Every verified event this site lists, for the ticks (static/verify.js)."""
    out = {}
    slugs = [e.slug for e in (events.catalogue() if settings.hub.enabled else events.local_catalogue())]
    for slug in slugs:
        rec = public_record(slug)
        if rec.get("verified"):
            out[slug] = rec
    return out


# ---------------------------------------------------------------- the routes

STATIC_PAGE = "verify.html"
PUBLIC_CACHE = "public, max-age=600"

router = APIRouter(include_in_schema=False)
SlugPath = PathParam(..., pattern="^[a-z0-9][a-z0-9-]{0,79}$")


@router.get("/api/v1/verify/{slug}")
def api_verify(slug: str = SlugPath) -> JSONResponse:
    """Is this event verified by the hub? Read-only, the same for everyone."""
    return JSONResponse(public_record(slug), headers={"Cache-Control": PUBLIC_CACHE})


@router.get("/api/v1/verified")
def api_verified() -> JSONResponse:
    if settings.hub.enabled:
        checked_by, page = hub_name(), "/verify/"
    else:
        checked_by, page = urlsplit(_hub_base()).hostname or "", f"{_hub_base()}/verify/"
    return JSONResponse(
        {"checked_by": checked_by, "verify_page": page, "events": verified_map()},
        headers={"Cache-Control": "public, max-age=300"},
    )


@router.get("/verify/{slug}")
def verify_page(slug: str = SlugPath) -> Response:
    """The public record as a page. Only the hub keeps records: any other
    instance sends the visitor to the hub's page, never shows its own."""
    if not settings.hub.enabled:
        return RedirectResponse(f"{_hub_base()}/verify/{slug}", status_code=302)
    return assets.page(assets.STATIC_DIR / STATIC_PAGE, headers={"Cache-Control": "public, max-age=300"})


# The admin's side: never through the tunnel, whatever admin.lan_only says.


def _guard(request: Request) -> str:
    """On a hub, logged in as the admin, and either straight from the home
    network (auth.from_home) or, since 2026-12-28, through Cloudflare Access
    on the admin's own address (app/access.py). Not auth.admin_reachable:
    admin.lan_only off opens the rest of /admin anywhere, but not this."""
    if not settings.admin.enabled or not settings.hub.enabled:
        raise HTTPException(status_code=404, detail="Not found")
    if not auth.from_home(request) and not access.admin_through_access(request):
        raise HTTPException(status_code=404, detail="Not found")
    return auth.require("admin")(request)


admin_router = APIRouter(prefix="/admin/api/verify", include_in_schema=False)


def _no_store(payload: Any) -> JSONResponse:
    return JSONResponse(payload, headers={"Cache-Control": "no-store"})


def _key(key: str) -> str:
    return OWN if key == OWN_KEY else key


def _payload() -> Dict[str, Any]:
    return {
        "events": targets(), "grace": GRACE_FAILURES, "hub": hub_name(), "own_base": own_base(),
        "well_known": WELL_KNOWN,
    }


def _call(fn: Callable[..., Any], *args: Any) -> JSONResponse:
    try:
        fn(*args)
    except VerifyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    events.clear_cache()
    return _no_store(_payload())


class DomainIn(BaseModel):
    domain: str = Field("", max_length=300)
    page: str = Field("", max_length=300)


@admin_router.get("")
def admin_list(_role: str = Depends(_guard)) -> JSONResponse:
    return _no_store(_payload())


@admin_router.put("/{key}/{slug}")
def admin_domain(key: str, slug: str, body: DomainIn, _role: str = Depends(_guard)) -> JSONResponse:
    return _call(set_domain, _key(key), slug, body.domain, body.page)


@admin_router.post("/{key}/{slug}/{action}")
def admin_action(key: str, slug: str, action: str, _role: str = Depends(_guard)) -> JSONResponse:
    actions: Dict[str, Callable[..., Any]] = {
        "check": run_check, "verify": mark_verified, "vouch": vouch, "revoke": revoke, "forget": forget,
    }
    if action not in actions:
        raise HTTPException(status_code=404, detail="Not found")
    return _call(actions[action], _key(key), slug)
