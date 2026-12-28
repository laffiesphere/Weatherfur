"""Applications: a con asks to be listed (2026-12-22).

Anyone may fill in the form at /add-event. **Nothing is published by it**:
an application waits in the admin's Applications section until the admin
approves it, and only then becomes an event. A declined or forgotten one
never shows anywhere.

**Proof that it is really the con.** The application names the con's
official website. The con then shows it controls that site, either way:

* the file ``https://<domain>/.well-known/weatherfur.json`` listing this site
  and the event's proposed link (slug), the very file the Verified tick reads
  (app/verify.py), so approving such an application verifies the event at
  once, and the daily check keeps the tick true; or
* a DNS TXT record ``_weatherfur.<domain>`` holding
  ``weatherfur-application=<token>``; approved, the event is vouched for
  (method ``admin``) instead, since the daily check reads only the file.

Without proof an application still reaches the admin, marked as such: a
small meet has no website, and the admin may know the people. The proof is
read again when the admin approves; what the applicant last saw counts for
nothing.

**Against abuse.** Cloudflare Turnstile when the site has its keys
(``turnstile.env`` in the data directory, ``TURNSTILE_SITE_KEY`` and
``TURNSTILE_SECRET_KEY``; the environment wins; none: no Turnstile): every
application carries a token Cloudflare confirms (``siteverify``, action
``add-event``) before anything else is looked at. Then a hidden field only a
bot fills in; a signed ticket from
when the form was opened (sent faster than ``FORM_MIN_S`` or a day later:
refused); ``PER_DAY`` applications per address a day; at most ``MAX_OPEN``
waiting at once; plain text only, cut to length, control characters out;
no pictures, no links but the official website. A proof is read at most
``CHECKS_PER_HOUR`` times an hour per application, with the hub's guarded
fetcher (public addresses only, no redirects, size and time limits). No
weather is fetched for an application: only an approved event costs data.

**The applicant's key.** Sending the form answers with the application's id
and a random key; the status page keeps both in the address's fragment (never
sent to the server, so never in a log) and sends the key as a header. The
server keeps only the key's SHA-256.

**Changing it (2026-12-28).** Until the request is decided, its page also
changes what was sent (``edit``). Another website is another proof: the one
found goes, with its code. The proposed link follows a new name or year, but
not once the file on the con's website lists it. The admin sees what was
changed, and an approval names the version the admin read (``rev``): a request
changed since is refused, so nobody swaps the details under the admin's hand.

**The email with the link (2026-12-28).** With app/mail.py set up, whoever
leaves an address gets the link to that page (app/letters.py); so does a new
address given later. The key is only at hand while its owner sends it, so the
link can be written into an email then and never again. The address may be a
stranger's, so: the letter holds nothing the applicant wrote but a plain name;
``MAILS_PER_REQUEST`` letters for one request, ``MAILS_PER_ADDRESS`` a day to
one address, ``MAILS_PER_DAY`` in all, on top of the limits on the form. The
link is built from ``site.public_url``, never from what the browser says.

**Personal data.** The contact email (optional) is shown only in the admin
and deleted when the application is decided, or after ``OPEN_DAYS`` if it
never is. Decided applications are kept ``KEEP_DAYS`` for the record, then
dropped. All of it lives in the admin database's ``meta`` table, under
``applications``.

**Discord.** A new application, and a proof found, are posted to
``DISCORD_WEBHOOK_APPLICATIONS`` (app/discord.py). Approving one with the
con's Discord server and Furcaster role sets up that con's own Discord login.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import secrets
import threading
import time
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import assets, auth, config, content, discord, events, imprint, letters, mail, ratelimit, verify
from app.config import settings

logger = logging.getLogger(__name__)

KEY = "applications"
MAX_OPEN = 50
MAX_KEPT = 300
OPEN_DAYS = 60
KEEP_DAYS = 30
PER_DAY = 3
CHECKS_PER_HOUR = 20
EDITS_PER_HOUR = 10
MAILS_PER_REQUEST = 3
MAILS_PER_ADDRESS = 2
MAILS_PER_DAY = 100
FORM_MIN_S = 4
FORM_MAX_S = 86400
LONGEST_DAYS = 14
FURTHEST_DAYS = 3 * 366

SITEVERIFY = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
TURNSTILE_ACTION = "add-event"

DNS_PREFIX = "_weatherfur."
DNS_WORD = "weatherfur-application="
DOH = "https://cloudflare-dns.com/dns-query"

STATES = ("open", "approved", "declined", "withdrawn", "expired")
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]")
EMAIL = re.compile(r"^[^@\s<>\"']{1,64}@[a-z0-9.-]{1,253}\.[a-z]{2,24}$", re.I)

per_address = ratelimit.SlidingWindowLimiter(limit=PER_DAY, window=86400)
per_check = ratelimit.SlidingWindowLimiter(limit=CHECKS_PER_HOUR, window=3600)
per_edit = ratelimit.SlidingWindowLimiter(limit=EDITS_PER_HOUR, window=3600)
per_recipient = ratelimit.SlidingWindowLimiter(limit=MAILS_PER_ADDRESS, window=86400)
all_mails = ratelimit.SlidingWindowLimiter(limit=MAILS_PER_DAY, window=86400)

_lock = threading.RLock()


class ApplicationError(ValueError):
    """Something the applicant or the admin has to change: the text says what."""


# ---------------------------------------------------------------- Turnstile

_turnstile_file: Dict[str, Any] = {"path": None, "mtime": None, "values": {}}


def turnstile_keys() -> Tuple[str, str]:
    """(site key, secret key), read again when the file changes; ("", "")
    without them."""
    import os  # noqa: PLC0415

    values: Dict[str, str] = {}
    named = os.environ.get("EFW_TURNSTILE_ENV")
    directory = config.data_dir()
    where = Path(named) if named else (directory / "turnstile.env" if directory else None)
    if where is not None:
        try:
            mtime = where.stat().st_mtime
        except OSError:
            mtime = None
        if mtime is not None and (_turnstile_file["path"], _turnstile_file["mtime"]) != (str(where), mtime):
            read: Dict[str, str] = {}
            try:
                for line in where.read_text(encoding="utf-8").splitlines():
                    if "=" in line and not line.lstrip().startswith("#"):
                        name, value = line.split("=", 1)
                        read[name.strip()] = value.strip().strip('"').strip("'")
            except (OSError, UnicodeError) as exc:
                logger.warning("Could not read %s: %s", where, exc)
            _turnstile_file.update(path=str(where), mtime=mtime, values=read)
        if mtime is not None:
            values = dict(_turnstile_file["values"])
    site = os.environ.get("TURNSTILE_SITE_KEY") or values.get("TURNSTILE_SITE_KEY", "")
    secret = os.environ.get("TURNSTILE_SECRET_KEY") or values.get("TURNSTILE_SECRET_KEY", "")
    return (site, secret) if site and secret else ("", "")


def turnstile_ok(token: str, request: Request) -> bool:
    """Cloudflare says this token was earned on this form, once, just now."""
    _site, secret = turnstile_keys()
    if not secret:
        return True
    if not token or len(token) > 2048:
        return False
    data = {"secret": secret, "response": token, "idempotency_key": secrets.token_hex(16)}
    address = request.headers.get("cf-connecting-ip")
    if address:
        data["remoteip"] = address
    try:
        answer = requests.post(SITEVERIFY, data=data, timeout=10).json()
    except (requests.RequestException, ValueError) as exc:
        logger.warning("Turnstile could not be asked: %s", exc.__class__.__name__)
        return False
    if not answer.get("success"):
        logger.info("Turnstile refused an application: %s", ", ".join(answer.get("error-codes") or []) or "no reason")
        return False
    action = answer.get("action")
    return not action or action == TURNSTILE_ACTION or secret.startswith(("1x", "2x", "3x"))


# ---------------------------------------------------------------- keeping them


def _load() -> List[Dict[str, Any]]:
    try:
        raw = content.get_meta(KEY)
        data = json.loads(raw) if raw else []
    except Exception as exc:  # noqa: BLE001
        logger.warning("applications unreadable: %s", exc)
        return []
    return [a for a in data if isinstance(a, dict)] if isinstance(data, list) else []


def _store(items: List[Dict[str, Any]]) -> None:
    content.set_meta(KEY, json.dumps(items[-MAX_KEPT:], ensure_ascii=False))


def _tidy(items: List[Dict[str, Any]], now: float) -> bool:
    """Expire what waited too long, forget what was decided long ago, and
    never keep an email past a decision. True if anything changed."""
    changed = False
    keep = []
    for item in items:
        if item["status"] == "open" and now - item["created"] > OPEN_DAYS * 86400:
            item.update(status="expired", decided_at=now, email="")
            changed = True
        if item["status"] != "open":
            if item.get("email"):
                item["email"] = ""
                changed = True
            if now - (item.get("decided_at") or item["created"]) > KEEP_DAYS * 86400:
                changed = True
                continue
        keep.append(item)
    items[:] = keep
    return changed


def all_items(now: Optional[float] = None) -> List[Dict[str, Any]]:
    now = now or time.time()
    with _lock:
        items = _load()
        if _tidy(items, now):
            _store(items)
        return items


def _get(items: List[Dict[str, Any]], app_id: str) -> Dict[str, Any]:
    for item in items:
        if item.get("id") == app_id:
            return item
    raise HTTPException(status_code=404, detail="No such application")


# ---------------------------------------------------------------- cleaning input


def _text(value: Any, what: str, limit: int, required: bool = False) -> str:
    text = CONTROL.sub("", str(value or ""))
    text = " ".join(text.split()) if "\n" not in text else "\n".join(" ".join(l.split()) for l in text.splitlines()).strip()
    if required and not text:
        raise ApplicationError(f"{what} is missing.")
    if len(text) > limit:
        raise ApplicationError(f"{what}: at most {limit} characters.")
    return text


def _day(value: Any, what: str) -> date:
    try:
        return date.fromisoformat(str(value or "")[:10])
    except ValueError as exc:
        raise ApplicationError(f"{what}: pick a date.") from exc


def slugify(name: str, year: int) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii").lower()
    plain = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:40].strip("-") or "event"
    if str(year) not in plain:
        plain = f"{plain}-{year}"
    return plain[:48].strip("-")


def free_slug(wanted: str, items: List[Dict[str, Any]]) -> str:
    taken = {e.slug for e in events.local_catalogue()}
    taken |= {i.get("slug") for i in items if i.get("status") == "open"}
    slug, n = wanted, 2
    while slug in taken or not events.SLUG.match(slug):
        slug = f"{wanted[:44].rstrip('-')}-{n}"
        n += 1
    return slug


def _website(value: Any) -> Tuple[str, str]:
    url = str(value or "").strip()
    if not url.lower().startswith("https://"):
        raise ApplicationError("The official website must start with https://.")
    if len(url) > 300:
        raise ApplicationError("The website address is too long.")
    try:
        domain = verify.clean_domain(url)
    except verify.VerifyError as exc:
        raise ApplicationError(f"The website: {exc}") from exc
    own = verify.clean_domain(settings.site.public_url) if settings.site.public_url else ""
    if own and (domain == own or domain.endswith(f".{own}")):
        raise ApplicationError("The official website is the con's own, not this site.")
    return url, domain


class DetailsIn(BaseModel):
    """What the con says about itself: sent once, changed as often as it likes."""

    #: The language of the page, for the email.
    lang: str = Field("en", max_length=5)
    name: str = Field("", max_length=400)
    kind: str = Field("convention", max_length=20)
    start: str = Field("", max_length=20)
    end: str = Field("", max_length=20)
    venue: str = Field("", max_length=400)
    city: str = Field("", max_length=200)
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    website: str = Field("", max_length=400)
    email: str = Field("", max_length=300)
    discord_guild: str = Field("", max_length=30)
    discord_role: str = Field("", max_length=30)
    note: str = Field("", max_length=3000)


class ApplicationIn(DetailsIn):
    ticket: str = Field("", max_length=400)
    #: The Cloudflare Turnstile token, when the site uses Turnstile.
    turnstile: str = Field("", max_length=2048)
    #: Hidden in the page: only a bot fills it in.
    fax: str = Field("", max_length=200)


#: The fields a con may change, and what the admin reads when it did.
DETAILS = {
    "name": "Name", "kind": "Kind", "start": "First day", "end": "Last day", "venue": "Venue", "city": "City",
    "latitude": "Pin", "longitude": "Pin", "website": "Website", "email": "Email",
    "discord_guild": "Discord server", "discord_role": "Furcaster role", "note": "Note",
}


def details(body: DetailsIn, now: float) -> Dict[str, Any]:
    """The con's own fields, checked and cleaned. Raises ApplicationError."""
    name = _text(body.name, "The con's name", 80, required=True)
    if len(name) < 3:
        raise ApplicationError("The con's name: at least 3 characters.")
    kind = body.kind if body.kind in events.KINDS else "other"
    start, end = _day(body.start, "The first day"), _day(body.end, "The last day")
    today = datetime.fromtimestamp(now, timezone.utc).date()
    if end < start:
        raise ApplicationError("The last day is before the first.")
    if (end - start).days >= LONGEST_DAYS:
        raise ApplicationError(f"At most {LONGEST_DAYS} days.")
    if end < today:
        raise ApplicationError("That event is over already.")
    if (start - today).days > FURTHEST_DAYS:
        raise ApplicationError("That is more than three years away.")
    if body.latitude is None or body.longitude is None:
        raise ApplicationError("Put the pin on the venue on the map.")
    website, domain = _website(body.website)
    email = _text(body.email, "The email", 200)
    if email and not EMAIL.match(email):
        raise ApplicationError("That email address does not look right.")
    guild, role = body.discord_guild.strip(), body.discord_role.strip()
    for value, what in ((guild, "The Discord server ID"), (role, "The Furcaster role ID")):
        if value and not discord.SNOWFLAKE.match(value):
            raise ApplicationError(f"{what} is a long number: in Discord, right-click and Copy ID.")
    if bool(guild) != bool(role):
        raise ApplicationError("For the Discord login, give both: the server ID and the role ID.")
    return {
        "name": name,
        "kind": kind,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "venue": _text(body.venue, "The venue", 120),
        "city": _text(body.city, "The city", 80),
        "latitude": round(float(body.latitude), 5),
        "longitude": round(float(body.longitude), 5),
        "website": website,
        "domain": domain,
        "email": email,
        "discord_guild": guild,
        "discord_role": role,
        "note": _text(body.note, "The note", 1000),
    }


def make(body: DetailsIn, items: List[Dict[str, Any]], now: float) -> Dict[str, Any]:
    fields = details(body, now)
    return {
        "id": f"a{secrets.token_hex(6)}",
        "created": now,
        "status": "open",
        **fields,
        "slug": free_slug(_wanted_slug(fields), items),
        "dns_token": secrets.token_urlsafe(18),
        "proof": None,
        "decided_at": None,
        "decided_note": "",
        "event": "",
        # Counted up by every change; what was changed, newest last.
        "rev": 0,
        "changes": [],
        "mails": 0,
        "mail": "",
    }


def _wanted_slug(item: Dict[str, Any]) -> str:
    return slugify(item["name"], int(item["start"][:4]))


def change(item: Dict[str, Any], body: DetailsIn, items: List[Dict[str, Any]], now: float) -> List[str]:
    """The applicant's new details into ``item``; the names of the fields that
    changed. Raises ApplicationError."""
    new = details(body, now)
    changed = [key for key in DETAILS if new[key] != item.get(key)]
    if not changed:
        return []
    said = list(dict.fromkeys(DETAILS[key] for key in changed))
    # What it was before, for the admin: not the email, which is theirs to take back.
    before = {DETAILS[key]: str(item.get(key) or "") for key in changed if key not in ("email", "latitude", "longitude")}
    by_file = (item.get("proof") or {}).get("ok") and item["proof"].get("method") == "well-known"
    old_slug, old_domain = _wanted_slug(item), item["domain"]
    item.update(new)
    if item["domain"] != old_domain:
        # Another website: what was shown for the old one says nothing about it.
        item.update(proof=None, dns_token=secrets.token_urlsafe(18))
        by_file = False
    if _wanted_slug(item) != old_slug and not by_file:
        item["slug"] = free_slug(_wanted_slug(item), [i for i in items if i is not item])
    item["rev"] = int(item.get("rev") or 0) + 1
    item["changes"] = (list(item.get("changes") or []) + [{"at": now, "fields": said, "before": before}])[-10:]
    return said


# ---------------------------------------------------------------- the proof


def instructions(item: Dict[str, Any]) -> Dict[str, Any]:
    base = verify.own_base()
    return {
        "file_url": f"https://{item['domain']}{verify.WELL_KNOWN}",
        "file": json.dumps({"weatherfur": 1, "instances": [{"url": base, "events": [item["slug"]]}]}, indent=2),
        "dns_name": f"{DNS_PREFIX}{item['domain']}",
        "dns_value": f"{DNS_WORD}{item['dns_token']}",
    }


def dns_txt(name: str) -> List[str]:
    """TXT records of ``name``, asked over DNS-over-HTTPS."""
    answer = requests.get(DOH, params={"name": name, "type": "TXT"},
                          headers={"accept": "application/dns-json"}, timeout=8)
    answer.raise_for_status()
    out = []
    for record in answer.json().get("Answer") or []:
        if record.get("type") == 16:
            out.append("".join(re.findall(r'"([^"]*)"', str(record.get("data", "")))) or str(record.get("data", "")))
    return out


def check_proof(item: Dict[str, Any]) -> Dict[str, Any]:
    """``{"ok", "method", "detail", "at"}``: the file first, then DNS. Never
    raises for what the con's site or DNS does."""
    tried = []
    file_url = f"https://{item['domain']}{verify.WELL_KNOWN}"
    base = verify.own_base()
    try:
        _status, body, _headers = verify.fetch_url(file_url, verify.MAX_WELL_KNOWN, "application/json")
        if verify.well_known_lists(verify.parse_well_known(body), base, item["slug"]):
            return {"ok": True, "method": "well-known", "detail": f"{file_url} lists {base} with {item['slug']}", "at": time.time()}
        tried.append(f"{file_url} does not list {base} with {item['slug']}")
    except verify._fetch_errors() + (verify.VerifyError,) as exc:  # noqa: SLF001
        # The applicant reads this: the whole reason is for the log.
        logger.info("Application %s: %s: %s", item.get("id", ""), file_url, exc)
        why = getattr(exc, "public", "") or str(exc)
        tried.append(f"{file_url}: {why[:200]}")
    name = f"{DNS_PREFIX}{item['domain']}"
    want = f"{DNS_WORD}{item['dns_token']}"
    try:
        if any(want in record for record in dns_txt(name)):
            return {"ok": True, "method": "dns", "detail": f"{name} holds the code", "at": time.time()}
        tried.append(f"{name} has no TXT record with the code")
    except (requests.RequestException, ValueError) as exc:
        tried.append(f"{name}: DNS could not be asked ({exc.__class__.__name__})")
    return {"ok": False, "method": "", "detail": "; ".join(tried)[:600], "at": time.time()}


def _run_check(app_id: str) -> Dict[str, Any]:
    with _lock:
        item = dict(_get(all_items(), app_id))
    result = check_proof(item)
    with _lock:
        items = _load()
        stored = _get(items, app_id)
        if any(stored[k] != item[k] for k in ("domain", "slug", "dns_token")):
            # Changed while the website was being read: that was another question.
            return stored
        was = (stored.get("proof") or {}).get("ok")
        stored["proof"] = result
        _store(items)
    if result["ok"] and not was:
        logger.info("Application %s: proof found (%s)", app_id, result["method"])
        discord.application_posted(stored, f"Proof found ({'the file' if result['method'] == 'well-known' else 'DNS'})")
    return stored


# ---------------------------------------------------------------- the email


def _mailbox(address: str) -> str:
    """One mailbox, however it is written: for counting only."""
    local, _, domain = address.lower().rpartition("@")
    return f"{local.split('+', 1)[0]}@{domain}"


def mail_link(item: Dict[str, Any], key: str, lang: str) -> bool:
    """Send the applicant the way back to their request, if that may be. Call
    it with ``_lock`` held and store the items afterwards: it counts."""
    if not mail.ready() or not item.get("email"):
        return False
    if int(item.get("mails") or 0) >= MAILS_PER_REQUEST:
        return False
    # The recipient first: one mailbox asked for again must not use up the day.
    if not per_recipient.check(ratelimit.anonymised(_mailbox(item["email"])))[0] or not all_mails.check("all")[0]:
        logger.info("Application %s: no email, enough were sent today", item["id"])
        return False
    base = settings.site.public_url.rstrip("/")
    letter = letters.request_link(
        item, f"{base}/add-event#{item['id']}.{key}", lang, OPEN_DAYS, bool(mail.conf()["reply_to"]),
        f"{base}/impressum" if imprint.published(settings.imprint) else "")
    app_id = item["id"]

    def done(sent: bool) -> None:
        item["mail"] = "sent" if sent else "failed"  # the caller's copy, still to be stored
        with _lock:
            items = _load()
            for stored in items:
                if stored.get("id") == app_id and stored["status"] == "open":
                    stored["mail"] = item["mail"]
                    _store(items)

    item.update(mails=int(item.get("mails") or 0) + 1, mail="sending")
    if mail.send(item["email"], letter, f"the link of application {app_id}", done):
        return True
    item["mail"] = "failed"
    return False


# ---------------------------------------------------------------- the public side

router = APIRouter(include_in_schema=False)


def public_view(item: Dict[str, Any]) -> Dict[str, Any]:
    keys = ("id", "status", "name", "kind", "start", "end", "venue", "city", "website", "domain", "slug", "event")
    out = {k: item.get(k) for k in keys}
    out["created"] = item["created"]
    out["proof"] = item.get("proof")
    out["decided_note"] = item.get("decided_note", "") if item["status"] == "declined" else ""
    if item["status"] == "open":
        out["how"] = instructions(item)
        out["mail"] = item.get("mail", "")
    return out


def _owner(item: Dict[str, Any], key: Optional[str]) -> None:
    if not key or not secrets.compare_digest(hashlib.sha256(key.encode()).hexdigest(), item.get("key_hash", "")):
        raise HTTPException(status_code=404, detail="No such application")


def _no_store(payload: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(payload, status_code=status, headers={"Cache-Control": "no-store"})


PAGE = Path(__file__).resolve().parent.parent / "static" / "add-event.html"


@router.get("/add-event")
def page() -> Response:
    if not settings.admin.enabled:
        raise HTTPException(status_code=404, detail="Not found")
    return assets.page(PAGE, headers={"Cache-Control": "no-cache"})


@router.get("/api/applications/ticket")
def ticket() -> JSONResponse:
    """A signed time stamp: the form must be sent some seconds later, and
    within a day."""
    if not settings.admin.enabled:
        raise HTTPException(status_code=404, detail="Not found")
    return _no_store({"ticket": auth.sign({"t": int(time.time()), "k": "application"}),
                      "own": verify.own_base(), "kinds": list(events.KINDS), "turnstile": turnstile_keys()[0], "mail": mail.ready()})


@router.post("/api/applications")
def apply(body: ApplicationIn, request: Request) -> JSONResponse:
    if not settings.admin.enabled:
        raise HTTPException(status_code=404, detail="Not found")
    if request.headers.get("x-fw-request") != "1":
        raise HTTPException(status_code=403, detail="Send it from this site's own page")
    now = time.time()
    stamp = auth.unsign(body.ticket) or {}
    age = now - float(stamp.get("t", 0))
    if body.fax or stamp.get("k") != "application" or age < FORM_MIN_S or age > FORM_MAX_S:
        logger.info("Application refused: ticket or trap (age %.0f s)", age)
        raise HTTPException(status_code=400, detail="Please load the page again and send the form once more.")
    if not turnstile_ok(body.turnstile, request):
        raise HTTPException(status_code=400, detail="The check that you are a person did not pass. Please try it again.")
    allowed, _remaining, retry = per_address.check(ratelimit.client_key(request))
    if not allowed:
        raise HTTPException(status_code=429, detail=f"Enough for today from here. Try again in {retry // 3600 + 1} hours.",
                            headers={"Retry-After": str(retry)})
    key = secrets.token_urlsafe(24)
    with _lock:
        items = all_items(now)
        if sum(1 for i in items if i["status"] == "open") >= MAX_OPEN:
            raise HTTPException(status_code=503, detail="Too many applications are waiting. Please try again in a few days.")
        try:
            item = make(body, items, now)
        except ApplicationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        item["key_hash"] = hashlib.sha256(key.encode()).hexdigest()
        items.append(item)
        _store(items)
        if mail_link(item, key, body.lang):
            _store(items)
    logger.info("New application %s: %s (%s)", item["id"], item["name"], item["domain"])
    discord.application_posted(item, "New application")
    return _no_store({"id": item["id"], "key": key, "application": public_view(item)}, status=201)


@router.get("/api/applications/{app_id}")
def status(app_id: str, x_application_key: Optional[str] = Header(None)) -> JSONResponse:
    item = _get(all_items(), app_id)
    _owner(item, x_application_key)
    return _no_store(public_view(item))


@router.get("/api/applications/{app_id}/details")
def my_details(app_id: str, x_application_key: Optional[str] = Header(None)) -> JSONResponse:
    """What the applicant sent, for the form to change it."""
    item = _get(all_items(), app_id)
    _owner(item, x_application_key)
    if item["status"] != "open":
        raise HTTPException(status_code=409, detail="This application is decided already.")
    return _no_store({**{key: item.get(key) for key in DETAILS}, "can_mail": mail.ready()})


@router.post("/api/applications/{app_id}/edit")
def edit(app_id: str, body: DetailsIn, request: Request, x_application_key: Optional[str] = Header(None)) -> JSONResponse:
    if request.headers.get("x-fw-request") != "1":
        raise HTTPException(status_code=403, detail="Send it from this site's own page")
    with _lock:
        items = all_items()
        item = _get(items, app_id)
        _owner(item, x_application_key)
        if item["status"] != "open":
            raise HTTPException(status_code=409, detail="This application is decided already.")
        allowed, _remaining, retry = per_edit.check(app_id)
        if not allowed:
            raise HTTPException(status_code=429, detail=f"Changed often enough for now. Try again in {retry // 60 + 1} minutes.")
        had = item["email"]
        try:
            changed = change(item, body, items, time.time())
        except ApplicationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if changed:
            if item["email"] != had:
                item["mail"] = ""
            _store(items)
            if item["email"] and item["email"] != had:
                mail_link(item, x_application_key or "", body.lang)
                _store(items)
        item = dict(item)
    if changed:
        logger.info("Application %s changed: %s", app_id, ", ".join(changed))
        # An address of their own is nothing to tell the channel about.
        if changed != ["Email"]:
            discord.application_posted(item, "Application changed")
    return _no_store(public_view(item))


@router.post("/api/applications/{app_id}/check")
def applicant_check(app_id: str, request: Request, x_application_key: Optional[str] = Header(None)) -> JSONResponse:
    item = _get(all_items(), app_id)
    _owner(item, x_application_key)
    if request.headers.get("x-fw-request") != "1":
        raise HTTPException(status_code=403, detail="Send it from this site's own page")
    if item["status"] != "open":
        raise HTTPException(status_code=409, detail="This application is decided already.")
    allowed, _remaining, retry = per_check.check(app_id)
    if not allowed:
        raise HTTPException(status_code=429, detail=f"Checked often enough for now. Try again in {retry // 60 + 1} minutes.")
    return _no_store(public_view(_run_check(app_id)))


@router.post("/api/applications/{app_id}/withdraw")
def withdraw(app_id: str, request: Request, x_application_key: Optional[str] = Header(None)) -> JSONResponse:
    if request.headers.get("x-fw-request") != "1":
        raise HTTPException(status_code=403, detail="Send it from this site's own page")
    with _lock:
        items = all_items()
        item = _get(items, app_id)
        _owner(item, x_application_key)
        if item["status"] == "open":
            item.update(status="withdrawn", decided_at=time.time(), email="")
            _store(items)
    return _no_store(public_view(item))


# ---------------------------------------------------------------- the admin's side

admin_router = APIRouter(prefix="/admin/api/applications", include_in_schema=False)
_admin = auth.require("admin")


def admin_view(item: Dict[str, Any]) -> Dict[str, Any]:
    out = {k: v for k, v in item.items() if k not in ("key_hash",)}
    if item["status"] == "open":
        out["how"] = instructions(item)
    return out


@admin_router.get("")
def admin_list(_role: str = Depends(_admin)) -> JSONResponse:
    items = sorted(all_items(), key=lambda i: (i["status"] != "open", -i["created"]))
    return _no_store({"applications": [admin_view(i) for i in items],
                      "open": sum(1 for i in items if i["status"] == "open"),
                      "hub": bool(settings.hub.enabled)})


@admin_router.post("/{app_id}/check")
def admin_check(app_id: str, _role: str = Depends(_admin)) -> JSONResponse:
    return _no_store(admin_view(_run_check(app_id)))


class Decision(BaseModel):
    #: The version the admin has read: another one is not approved.
    rev: Optional[int] = Field(None, ge=0)
    slug: str = Field("", max_length=60)
    note: str = Field("", max_length=600)


def approve(app_id: str, slug: str = "", rev: Optional[int] = None) -> Dict[str, Any]:
    """The event from the application: saved, verified as its proof allows,
    its Discord set up. Raises ApplicationError."""
    from app import admin, placeinfo  # noqa: PLC0415  (admin imports a lot)

    with _lock:
        items = all_items()
        item = _get(items, app_id)
        if item["status"] != "open":
            raise ApplicationError("This application is decided already.")
        if rev is not None and rev != int(item.get("rev") or 0):
            raise ApplicationError("The con changed this application since you opened it. Load the page again and look once more.")
        slug = (slug or item["slug"]).strip()
        if not events.SLUG.match(slug):
            raise ApplicationError("The link: small letters, digits and dashes.")
        if events.get(slug) is not None:
            raise ApplicationError(f"There is an event with the link {slug} already.")
        item["slug"] = slug
    # The proof as it stands now, for the file has to list this very link.
    proof = check_proof(item)
    place = placeinfo.lookup(item["latitude"], item["longitude"])
    zone = place.get("timezone") or ""
    if not zone:
        raise ApplicationError("No time zone could be found for the pin. Try again in a minute.")
    raw = {
        "slug": slug,
        "name": item["name"],
        "kind": item["kind"],
        "start": item["start"],
        "end": item["end"],
        "timezone": zone,
        "location": {
            "name": item["venue"],
            "city": item["city"] or place.get("city", ""),
            "country": place.get("country", ""),
            "latitude": item["latitude"],
            "longitude": item["longitude"],
        },
        "website": item["website"],
    }
    try:
        admin._checked(raw)  # noqa: SLF001
    except HTTPException as exc:
        raise ApplicationError(f"The event would not be valid: {exc.detail}") from exc
    with admin._write_lock:  # noqa: SLF001
        admin._owned()  # noqa: SLF001
        content.put_event(raw)
        events.clear_cache()
        try:
            admin._export()  # noqa: SLF001
        except OSError as exc:
            logger.warning("Saved %s, but the events.json copy could not be written: %s", slug, exc)
    verified = ""
    if settings.hub.enabled and proof["ok"]:
        try:
            verify.set_domain(verify.OWN, slug, item["domain"])
            if proof["method"] == "well-known":
                verify.mark_verified(verify.OWN, slug)
                verified = "verified (the file, checked daily)"
            else:
                verify.vouch(verify.OWN, slug)
                verified = "verified (DNS, vouched for)"
        except verify.VerifyError as exc:
            logger.warning("Approved %s, but it could not be verified: %s", slug, exc)
            verified = f"not verified: {exc}"
    if item["discord_guild"] and item["discord_role"]:
        try:
            discord.set_event(slug, item["discord_guild"], item["discord_role"], None)
        except ValueError as exc:
            logger.warning("Approved %s, but its Discord could not be set: %s", slug, exc)
    with _lock:
        items = _load()
        stored = _get(items, app_id)
        # As approved: a change that came in during the lookups above is too late.
        stored.update({key: item.get(key) for key in DETAILS})
        stored.update(status="approved", decided_at=time.time(), email="", event=slug, slug=slug, proof=proof,
                      decided_note=verified)
        _store(items)
    logger.info("Application %s approved as %s%s", app_id, slug, f", {verified}" if verified else "")
    return stored


@admin_router.post("/{app_id}/approve")
def admin_approve(app_id: str, body: Decision, _role: str = Depends(_admin)) -> JSONResponse:
    try:
        return _no_store(admin_view(approve(app_id, body.slug, body.rev)))
    except ApplicationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@admin_router.post("/{app_id}/decline")
def admin_decline(app_id: str, body: Decision, _role: str = Depends(_admin)) -> JSONResponse:
    with _lock:
        items = all_items()
        item = _get(items, app_id)
        if item["status"] != "open":
            raise HTTPException(status_code=409, detail="This application is decided already.")
        item.update(status="declined", decided_at=time.time(), email="",
                    decided_note=_text(body.note, "The note", 600))
        _store(items)
    logger.info("Application %s declined", app_id)
    return _no_store(admin_view(item))


@admin_router.delete("/{app_id}")
def admin_forget(app_id: str, _role: str = Depends(_admin)) -> JSONResponse:
    with _lock:
        items = all_items()
        _get(items, app_id)
        _store([i for i in items if i.get("id") != app_id])
    return _no_store({"forgotten": app_id})
