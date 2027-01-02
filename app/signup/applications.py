"""Applications: a con asks to be listed (2026-12-22).

Anyone may fill in the form at /add-event. **Nothing is published by it**:
an application waits in the admin's Applications section until the admin
approves it, and only then becomes an event. A declined or forgotten one
never shows anywhere.

**Proof that it is really the con.** The application names the con's
official website. The con then shows it controls that site, either way:

* the file ``https://<domain>/.well-known/weatherfur.json`` listing this site
  and the event's proposed link (slug), the very file the Verified tick reads
  (app/hub/verify.py), so approving such an application verifies the event at
  once, and the daily check keeps the tick true; or
* a DNS TXT record ``_weatherfur.<domain>`` holding
  ``weatherfur-application=<token>``; approved, the event is vouched for
  (method ``admin``) instead, since the daily check reads only the file.

The website is optional (2026-12-28), and so is the proof: a small meet may
have neither, and is just as welcome. A group or profile on someone else's
site (``SOCIAL``) is a fine link, but nothing its owner could prove. The proof
is read again when the admin approves; what the applicant last saw counts for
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
no pictures from strangers (only from the holder of a link, below), no links
but the official website. A proof is read at most
``CHECKS_PER_HOUR`` times an hour per application, with the hub's guarded
fetcher (public addresses only, no redirects, size and time limits). No
weather is fetched for an application: only an approved event costs data.

**The applicant's link.** Sending the form answers with the application's id
and a random key; the status page keeps both in the address's fragment (never
sent to the server, so never in a log) and sends the key as a header. A lost
link is no lost request: the email address brings a new one (``lost_link``), a
working link makes a new one and stops the old (``renew``), and the admin can
send one to another address. How and why: app/signup/applinks.py.

**Changing it (2026-12-28).** Until the request is decided, its page also
changes what was sent (``edit``). Another website is another proof: the one
found goes, with its code. The proposed link follows a new name or year, but
not once the file on the con's website lists it. The admin sees what was
changed, and an approval names the version the admin read (``rev``): a request
changed since is refused, so nobody swaps the details under the admin's hand.

**After the approval (2026-12-28).** The same page then suggests changes to
the live event (``suggest``): they wait in the admin next to what the page
shows now, and only the admin puts them online (``accept_change``), so a lost
link cannot change a public page. Only the fields the con changed are written:
what the admin added or edited in between stays. The link lives as long as the
event and ``KEEP_DAYS`` more.

**Pictures and colours (2026-12-28).** With its link the con adds a logo, a
banner and colours, before the decision or after it. They wait like every
other change; app/signup/applook.py keeps them apart from what is public.

**The email with the link (2026-12-28).** The address is required: it is how
the con finds back and hears the answer. With app/signup/mail.py set up it gets the link to that page (app/signup/letters.py); so does a new
address given later. The key is only at hand while its owner sends it, so the
link can be written into an email then and never again. The address may be a
stranger's, so: the letter holds nothing the applicant wrote but a plain name;
``MAILS_PER_REQUEST`` letters for one request, ``MAILS_PER_ADDRESS`` a day to
one address, ``MAILS_PER_DAY`` in all, on top of the limits on the form. The
link is built from ``site.public_url``, never from what the browser says.
The approval sends a second letter, with the event's page and a link of its own
(another key, since the first is kept nowhere); so does declining, with the admin's
note. Then the address goes.

**Finding the venue (2026-12-28).** The form's search asks OpenStreetMap
through this server (app/cons/placeinfo.py), only when the person presses Find, so
their address goes nowhere: ``SEARCHES_PER_HOUR`` per address.

**Personal data.** The form says what happens to it and is not taken without
the con's tick; when it was set stays with the request (``agreed_at``). The contact email is shown only in the admin. It is written
to the database encrypted (app/signup/vault.py), as ``email_box``; ``_load`` and
``_store`` are the only ones who see that. It is deleted when the application
is decided, or after ``OPEN_DAYS`` if it never is, unless the con ticked that
it may be kept (``keep``): then it stays while its event is listed, for news
about that event or changed terms (the owner, 2026-12-28). The con changes or
removes it on its event's page (``contact``). That address gets letters, not
links: whom a lost link goes to (``owner``) stays as it was, so that whoever
got hold of a link cannot make themselves the owner. Decided applications are kept ``KEEP_DAYS`` for the record, then
dropped; an approved one stays while its event does, without its note. All of it lives in the admin database's ``meta`` table, under
``applications``.

**Discord.** A new application, and a proof found, are posted to
``DISCORD_WEBHOOK_APPLICATIONS`` (app/discord.py). Approving one with the
con's Discord server and Furcaster role sets up that con's own Discord login.
The con connects its server with a button (app/signup/discord_connect.py); where that is
not switched on, it types the two IDs.
"""

from __future__ import annotations

import json
import logging
import re
import secrets
import threading
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import assets, auth, config, content, discord, images, imprint, ratelimit
from app.cons import events, leftovers, look
from app.hub import verify
from app.signup import applinks, applook, discord_connect, letters, mail, vault
from app.config import settings

logger = logging.getLogger(__name__)

KEY = "applications"
MAX_OPEN = 50
MAX_KEPT = 300
OPEN_DAYS = 60
KEEP_DAYS = 30
PER_DAY = 3
CHECKS_PER_HOUR = 20
EDITS_PER_HOUR = 30
PICTURES_PER_HOUR = 30
SEARCHES_PER_HOUR = 30
#: "Lost your link?": from one visitor an hour, and letters to one address a day.
LOST_PER_HOUR = 6
LOST_PER_ADDRESS = 3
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
per_picture = ratelimit.SlidingWindowLimiter(limit=PICTURES_PER_HOUR, window=3600)
per_search = ratelimit.SlidingWindowLimiter(limit=SEARCHES_PER_HOUR, window=3600)
per_lost = ratelimit.SlidingWindowLimiter(limit=LOST_PER_HOUR, window=3600)
per_lost_address = ratelimit.SlidingWindowLimiter(limit=LOST_PER_ADDRESS, window=86400)
per_recipient = ratelimit.SlidingWindowLimiter(limit=MAILS_PER_ADDRESS, window=86400)
all_mails = ratelimit.SlidingWindowLimiter(limit=MAILS_PER_DAY, window=86400)

#: Sites where a con has a page but not the site: nothing to prove there.
SOCIAL = ("t.me", "telegram.me", "discord.gg", "discord.com", "bsky.app", "instagram.com", "facebook.com", "fb.me",
          "x.com", "twitter.com", "furaffinity.net", "meetup.com", "linktr.ee", "vk.com", "tiktok.com", "youtube.com",
          "reddit.com", "whatsapp.com", "google.com", "forms.gle", "barq.app")

_lock = threading.RLock()
_swept = {"at": 0.0}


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
    items = [a for a in data if isinstance(a, dict)] if isinstance(data, list) else []
    for item in items:
        # A plain one is newer: the version before the encryption wrote it after a rollback.
        if box := item.pop("email_box", ""):
            item["email"] = item.get("email") or vault.unseal(box)
    return items


def _plain_left() -> bool:
    """Whether an address from before they were encrypted is still there."""
    return bool(re.search(r'"email": "[^"]', content.get_meta(KEY) or ""))


def _store(items: List[Dict[str, Any]]) -> None:
    if len(items) > MAX_KEPT:
        # The oldest go first, but never one that still waits or whose link still works.
        spare = [i for i in items if i["status"] not in ("open", "approved")][: len(items) - MAX_KEPT]
        items = [i for i in items if not any(i is s for s in spare)]
    content.set_meta(KEY, json.dumps(
        # An empty "email" stays for the version before the encryption, after a rollback.
        [{**i, "email": "", "email_box": vault.seal(i.get("email") or "")} for i in items],
        ensure_ascii=False))
    applook.sweep(items)


def _event(item: Dict[str, Any]) -> Optional[events.Event]:
    """The event an application became, if it is still there."""
    if item["status"] != "approved" or not item.get("event"):
        return None
    return next((e for e in events.local_catalogue() if e.slug == item["event"]), None)


def let_go(slug: str) -> None:
    """The event is gone: an application that became it no longer leads to
    whatever gets this link next."""
    with _lock:
        items = all_items()
        mine = [i for i in items if i.get("event") == slug]
        for item in mine:
            # Nothing is left to change, so its email address goes too.
            item.update(event="", pending=None, owner="", email="", keep=False)
        if mine:
            _store(items)


def _comes_back(item: Dict[str, Any], now: float) -> bool:
    """Whether a decided application may still be opened to change something.
    An event that cannot be found just now counts as still there."""
    event = _event(item)
    return item["status"] == "approved" and (event is None or event.end.timestamp() > now)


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
            if (item.get("email") or item.get("keep")) and not (item.get("keep") and _comes_back(item, now)):
                item.update(email="", keep=False)
                changed = True
            if item.get("owner") and not _comes_back(item, now):
                item["owner"] = ""  # nothing left to open: no fingerprint either
                changed = True
            if now - (item.get("decided_at") or item["created"]) > KEEP_DAYS * 86400:
                event = _event(item)
                if event is None or now - event.end.timestamp() > KEEP_DAYS * 86400:
                    changed = True
                    continue
                if item.get("note"):
                    item["note"] = ""
                    changed = True
        keep.append(item)
    items[:] = keep
    return changed


def all_items(now: Optional[float] = None) -> List[Dict[str, Any]]:
    now = now or time.time()
    with _lock:
        items = _load()
        if _tidy(items, now) or _plain_left():
            _store(items)
        elif now - _swept["at"] > 3600:
            _swept["at"] = now
            applook.sweep(items, now)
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


def provable(domain: str) -> bool:
    """Whether the con could show that this website is its own."""
    return bool(domain) and not any(domain == d or domain.endswith(f".{d}") for d in SOCIAL)


def _website(value: Any) -> Tuple[str, str]:
    """(address, domain); both empty without a website, which is fine."""
    url = CONTROL.sub("", str(value or "")).strip()
    if not url:
        return "", ""
    if "://" not in url:
        url = f"https://{url}"  # as people say it: example.org
    if not url.lower().startswith("https://"):
        raise ApplicationError("The website must start with https://.")
    if len(url) > 300:
        raise ApplicationError("The website address is too long.")
    try:
        domain = verify.clean_domain(url)
    except verify.VerifyError as exc:
        raise ApplicationError(f"The website: {exc}") from exc
    own = verify.clean_domain(settings.site.public_url) if settings.site.public_url else ""
    if own and (domain == own or domain.endswith(f".{own}")):
        raise ApplicationError("The website is the con's own, not this site.")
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
    #: A role of a server just connected (app/signup/discord_connect.py), instead of the IDs.
    discord_pick: str = Field("", max_length=4000)
    note: str = Field("", max_length=3000)
    #: Keep the address while the event is listed. None, here and below: as it is.
    keep: Optional[bool] = None
    logo: Optional[str] = Field(None, max_length=300)
    cover: Optional[str] = Field(None, max_length=300)
    cover_focus: Optional[int] = None
    cover_credit: Optional[str] = Field(None, max_length=400)
    style: Optional[str] = Field(None, max_length=20)
    accent: Optional[str] = Field(None, max_length=20)
    ground: Optional[str] = Field(None, max_length=20)


class ApplicationIn(DetailsIn):
    ticket: str = Field("", max_length=400)
    #: The Cloudflare Turnstile token, when the site uses Turnstile.
    turnstile: str = Field("", max_length=2048)
    #: The tick under "Your data".
    agree: bool = False
    #: Hidden in the page: only a bot fills it in.
    fax: str = Field("", max_length=200)


#: The fields a con may change, and what the admin reads when it did.
DETAILS = {
    "name": "Name", "kind": "Kind", "start": "First day", "end": "Last day", "venue": "Venue", "city": "City",
    "latitude": "Pin", "longitude": "Pin", "website": "Website", "email": "Email",
    "discord_guild": "Discord server", "discord_role": "Furcaster role", "note": "Note",
    "logo": "Logo", "cover": "Banner", "cover_focus": "Banner", "cover_credit": "Photo credit",
    "style": "Colours", "accent": "Colours", "ground": "Colours", "keep": "Email",
}
#: Of these the admin reads only that they changed: the email is the con's to
#: take back, the pin has its map, pictures and colours are shown.
UNSAID = ("email", "keep", "latitude", "longitude", "logo", "cover", "cover_focus", *applook.COLOURS)


def _held(item: Dict[str, Any], key: str) -> Any:
    """What the application says; one from before a field existed says nothing."""
    if key == "keep":
        return bool(item.get("keep"))
    return applook.of(item)[key] if key in applook.EMPTY else item.get(key)


def _looks(body: DetailsIn, item: Dict[str, Any], shown: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    try:
        return applook.read(body, item["id"], {**shown, **(item.get("pending") or {})} if shown else item, shown)
    except applook.LookError as exc:
        raise ApplicationError(str(exc)) from exc


def _discord(body: DetailsIn, now: float, old: Dict[str, Any]) -> Dict[str, Any]:
    """The con's server and Furcaster role, with their names if it was
    connected rather than typed. ``old``: the application as it stands."""
    if body.discord_pick:
        pick = discord_connect.read_pick(body.discord_pick, now)
        if pick is None:
            raise ApplicationError("Please connect your Discord server once more.")
        return {"discord_guild": pick["guild"], "discord_role": pick["role"],
                "discord_names": {"server": pick["server"], "role": pick["role_name"]}}
    guild, role = body.discord_guild.strip(), body.discord_role.strip()
    if guild and (guild, role) == (old.get("discord_guild"), old.get("discord_role")):
        return {"discord_guild": guild, "discord_role": role, "discord_names": old.get("discord_names")}
    if (guild or role) and discord_connect.available():
        raise ApplicationError("Please connect your Discord server with the button.")
    for value, what in ((guild, "The Discord server ID"), (role, "The Furcaster role ID")):
        if value and not discord.SNOWFLAKE.match(value):
            raise ApplicationError(f"{what} is a long number: in Discord, right-click and Copy ID.")
    if bool(guild) != bool(role):
        raise ApplicationError("For the Discord login, give both: the server ID and the role ID.")
    return {"discord_guild": guild, "discord_role": role, "discord_names": None}


def details(body: DetailsIn, now: float, old: Optional[Dict[str, Any]] = None,
            live: bool = False) -> Dict[str, Any]:
    """The con's own fields, checked and cleaned. ``old``: the application as
    it stands; ``live``: for an event that is online, whose email address is
    gone. Raises ApplicationError."""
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
    email = "" if live else _text(body.email, "The email address", 200, required=True)
    if email and not EMAIL.match(email):
        raise ApplicationError("That email address does not look right.")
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
        **_discord(body, now, old or {}),
        "note": _text(body.note, "The note", 1000),
        "keep": bool(old and old.get("keep")) if body.keep is None else body.keep,
    }


def make(body: DetailsIn, items: List[Dict[str, Any]], now: float) -> Dict[str, Any]:
    fields = details(body, now)
    return {
        "id": f"a{secrets.token_hex(6)}",
        "created": now,
        "status": "open",
        **fields,
        **applook.EMPTY,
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
        "agreed_at": now,
        "lang": "de" if body.lang == "de" else "en",
    }


def _wanted_slug(item: Dict[str, Any]) -> str:
    return slugify(item["name"], int(item["start"][:4]))


def change(item: Dict[str, Any], body: DetailsIn, items: List[Dict[str, Any]], now: float) -> List[str]:
    """The applicant's new details into ``item``; the names of the fields that
    changed. Raises ApplicationError."""
    new = {**details(body, now, old=item), **_looks(body, item)}
    changed = [key for key in DETAILS if new[key] != _held(item, key)]
    if not changed:
        return []
    said = list(dict.fromkeys(DETAILS[key] for key in changed))
    # What it was before, for the admin: not the email, which is theirs to take back.
    before = {DETAILS[key]: str(item.get(key) or "") for key in changed if key not in UNSAID}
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


# ---------------------------------------------------------------- after the approval

#: What the con may suggest for its live event. Not who logs in to the desk
#: (Discord); its address is its own business (``contact``).
LIVE = ("name", "kind", "start", "end", "venue", "city", "latitude", "longitude", "website", *applook.FIELDS)
#: Moved further than this, the stations and warning areas picked for the old
#: place no longer belong to it.
MOVED_KM = 5.0


def _entry(slug: str) -> Optional[Dict[str, Any]]:
    return next((e for e in events.raw_entries() if isinstance(e, dict) and e.get("slug") == slug), None)


def live_details(slug: str) -> Optional[Dict[str, Any]]:
    """What the event's page shows now, in the form's own fields."""
    raw, event = _entry(slug), next((e for e in events.local_catalogue() if e.slug == slug), None)
    if raw is None or event is None:
        return None
    return {
        "name": event.name, "kind": event.kind,
        "start": event.start.astimezone(event.tz).date().isoformat(),
        # A last night past midnight is still the evening's day, as on the page.
        "end": event.local_dates()[-1].isoformat(),
        "venue": event.location_name, "city": event.city,
        "latitude": round(event.latitude, 5), "longitude": round(event.longitude, 5),
        "website": event.website,
        **applook.of_event(event),
    }


def editable(item: Dict[str, Any], now: Optional[float] = None) -> bool:
    """Whether the con may still say something new: until the decision, then
    until its event is over."""
    if item["status"] == "open":
        return True
    event = _event(item)
    return event is not None and event.end.timestamp() > (now or time.time())


def asked(pending: Dict[str, Any]) -> List[str]:
    """The fields a suggestion changes, against what the page showed then."""
    return [key for key in LIVE if key in pending and pending[key] != pending["base"].get(key, pending[key])]


def _domain_of(website: str) -> str:
    try:
        return verify.clean_domain(website)
    except verify.VerifyError:
        return ""


def _new_site(pending: Dict[str, Any]) -> bool:
    """Whether a suggestion leaves the website the Verified tick was for."""
    return pending["domain"] != _domain_of(pending["base"]["website"])


def suggest(item: Dict[str, Any], body: DetailsIn, now: float) -> List[str]:
    """The con's changes to its live event, to wait for the admin. The names
    of the changed fields; none takes back what was waiting."""
    live = live_details(item["event"])
    if live is None or not editable(item, now):
        raise ApplicationError("This event is over or no longer on the site.")
    new = {**details(body, now, live=True), **_looks(body, item, live)}
    old = item.get("pending") or {}
    pending = {key: new[key] for key in LIVE}
    pending.update(base=live, note=new["note"], at=now, id=item["id"], slug=item["event"], domain=new["domain"], proof=None, dns_token="")
    fields = asked(pending)
    if not fields and not old:
        raise ApplicationError("Nothing is different from what your page shows now.")
    if fields and _new_site(pending) and provable(new["domain"]):
        same = old.get("domain") == new["domain"] and old.get("dns_token")
        pending["dns_token"] = old["dns_token"] if same else secrets.token_urlsafe(18)
        pending["proof"] = old.get("proof") if same else None
    item.update(pending=pending if fields else None, last=None, rev=int(item.get("rev") or 0) + 1)
    return list(dict.fromkeys(DETAILS[key] for key in fields))


def _km(a: Dict[str, Any], b: Dict[str, Any]) -> float:
    from app.dwd import stations  # noqa: PLC0415

    return stations.distance_km(a["latitude"], a["longitude"], b["latitude"], b["longitude"])


def _with_day(old: Any, day: str) -> str:
    """Another day in an event's start or end, its time of day kept."""
    old = str(old or "")
    return day + old[10:] if re.match(r"^\d{4}-\d\d-\d\dT", old) else day


def _past_midnight(raw: Dict[str, Any]) -> bool:
    """Whether the event's last night ends on the morning after its last day."""
    if "T" not in str(raw.get("end") or ""):
        return False  # whole days
    try:
        event = events.parse_catalogue({"events": [{**raw, "name": raw.get("name") or "x"}]})[0]
    except IndexError:
        return False
    return event.end.astimezone(event.tz).date() > event.local_dates()[-1]


def changed_entry(raw: Dict[str, Any], pending: Dict[str, Any], place: Dict[str, Any]) -> Dict[str, Any]:
    """The event's entry with the suggestion in it, everything else as it is."""
    before, raw = raw, json.loads(json.dumps(raw))
    fields = asked(pending)
    location = raw.setdefault("location", {})
    for key in ("name", "kind", "website"):
        if key in fields:
            raw[key] = pending[key]
    if "name" in fields:
        raw.pop("short_name", None)  # it was short for the old name
    if "start" in fields:
        raw["start"] = _with_day(raw.get("start"), pending["start"])
    if "end" in fields or ("start" in fields and not raw.get("end")):
        # "Until 00:00" ends the day before: the con means the whole of its last day.
        midnight = str(raw.get("end") or "")[10:16] == "T00:00"
        day = pending["end"]
        if not midnight and _past_midnight(before):
            day = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
        raw["end"] = day if midnight else _with_day(raw.get("end"), day)
    if "venue" in fields:
        location["name"] = pending["venue"]
    if "city" in fields:
        location["city"] = pending["city"]
    if "latitude" in fields or "longitude" in fields:
        location.update(latitude=pending["latitude"], longitude=pending["longitude"])
        raw["timezone"] = place["timezone"]
        if place.get("country"):
            location["country"] = place["country"]
        if _km(pending, pending["base"]) > MOVED_KM:
            for key in ("dwd", "warnings", "observed"):
                raw.pop(key, None)
    applook.into(raw, applook.of(pending), fields)
    return raw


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


def _to_prove(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """What holds the website to be proven: the application itself, or after
    the approval a suggestion with another website."""
    if item["status"] == "approved":
        pending = item.get("pending")
        return pending if pending and pending.get("dns_token") else None
    return item if provable(item["domain"]) else None


def _run_check(app_id: str) -> Dict[str, Any]:
    with _lock:
        item = _to_prove(_get(all_items(), app_id))
        if item is None:
            raise HTTPException(status_code=409, detail="There is no website to prove.")
        item = dict(item)
    result = check_proof(item)
    with _lock:
        items = _load()
        whole = _get(items, app_id)
        stored = _to_prove(whole)
        if stored is None or any(stored[k] != item[k] for k in ("domain", "slug", "dns_token")):
            # Changed while the website was being read: that was another question.
            return whole
        was = (stored.get("proof") or {}).get("ok")
        stored["proof"] = result
        _store(items)
    if result["ok"] and not was:
        logger.info("Application %s: proof found (%s)", app_id, result["method"])
        discord.application_posted({**whole, **stored}, f"Proof found ({'the file' if result['method'] == 'well-known' else 'DNS'})")
    return whole


# ---------------------------------------------------------------- the email


def _mailbox(address: str) -> str:
    """One mailbox, however it is written: for counting only."""
    local, _, domain = address.lower().rpartition("@")
    return f"{local.split('+', 1)[0]}@{domain}"


def _mail_state(item: Dict[str, Any], letter: Dict[str, Any], what: str) -> bool:
    """Send a letter to the applicant and keep how it went. With ``_lock``
    held; the caller stores the items."""
    app_id = item["id"]

    def done(sent: bool) -> None:
        item["mail"] = "sent" if sent else "failed"  # the caller's copy, still to be stored
        with _lock:
            items = _load()
            for stored in items:
                if stored.get("id") == app_id:
                    stored["mail"] = item["mail"]
                    _store(items)

    item.update(mails=int(item.get("mails") or 0) + 1, mail="sending")
    if mail.send(item["email"], letter, f"{what} of application {app_id}", done):
        return True
    item["mail"] = "failed"
    return False


def _imprint() -> str:
    return f"{settings.site.public_url.rstrip('/')}/impressum" if imprint.published(settings.imprint) else ""


def _link(item: Dict[str, Any], key: str) -> str:
    return f"{settings.site.public_url.rstrip('/')}/add-event#{item['id']}.{key}"


def mail_declined(item: Dict[str, Any]) -> None:
    """The answer nobody likes to get, but better than none. Without a link of
    its own: there is nothing left to change."""
    if not mail.ready() or not item.get("email") or not all_mails.check("all")[0]:
        return
    base = settings.site.public_url.rstrip("/")
    letter = letters.declined(item, item["decided_note"], f"{base}/add-event", item.get("lang", "en"),
                              bool(mail.conf()["reply_to"]), _imprint())
    _mail_state(item, letter, "the answer")


def mail_changed(item: Dict[str, Any], note: str = "", taken: bool = True) -> None:
    """What became of the con's change, if it lets us write (``keep``)."""
    if not mail.ready() or not item.get("email") or not item.get("keep") or not all_mails.check("all")[0]:
        return
    letter = letters.changed(item, f"{settings.site.public_url.rstrip('/')}/e/{item['event']}", note, taken,
                             item.get("lang", "en"), bool(mail.conf()["reply_to"]), _imprint())
    mail.send(item["email"], letter, f"the answer to a change of application {item['id']}")


def mail_approved(item: Dict[str, Any]) -> None:
    """The event is online: its page, and the way to change it later. The
    first key is not kept, so this letter brings one of its own. The admin
    causes it, once, so only the day's limit counts."""
    if not mail.ready() or not item.get("email") or not all_mails.check("all")[0]:
        return
    key = applinks.issue(item)
    base = settings.site.public_url.rstrip("/")
    letter = letters.approved(item, f"{base}/e/{item['event']}", _link(item, key),
                              item.get("lang", "en"), bool(mail.conf()["reply_to"]), _imprint(), look.picture(applook.of(item)["cover"]))
    _mail_state(item, letter, "the approval")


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
    letter = letters.request_link(
        item, _link(item, key), lang, OPEN_DAYS, bool(mail.conf()["reply_to"]), _imprint())
    return _mail_state(item, letter, "the link")


# ---------------------------------------------------------------- the public side

router = APIRouter(include_in_schema=False)


def public_view(item: Dict[str, Any]) -> Dict[str, Any]:
    keys = ("id", "status", "name", "kind", "start", "end", "venue", "city", "website", "domain", "slug", "event")
    out = {k: item.get(k) for k in keys}
    out["created"] = item["created"]
    out["proof"] = item.get("proof")
    out["decided_note"] = item.get("decided_note", "") if item["status"] == "declined" else ""
    if item["status"] == "open":
        if _to_prove(item):
            out["how"] = instructions(item)
        out["mail"] = item.get("mail", "")
    out["editable"] = editable(item)
    # Whether a lost link can be had again by email.
    out["again"] = bool(out["editable"] and mail.ready() and applinks.owner(item))
    if item["status"] == "approved":
        out["last"] = item.get("last")
        # The page as it is now, which the admin may have changed since.
        out.update(live_details(item["event"]) or {})
        if pending := item.get("pending"):
            out["pending"] = {key: pending[key] for key in asked(pending)}
            out["proof"] = None
            if _to_prove(item):
                out.update(proof=pending.get("proof"), domain=pending["domain"], how=instructions(pending))
    return out


def _owner(item: Dict[str, Any], key: Optional[str]) -> None:
    waited = item.get("waiting")
    if not applinks.opens(item, key):
        raise HTTPException(status_code=404, detail="No such application")
    if item.get("waiting") != waited:
        # Its first use: kept, whatever the caller does with its own copy.
        with _lock:
            items = _load()
            if applinks.opens(_get(items, item["id"]), key):
                _store(items)


def _no_store(payload: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(payload, status_code=status, headers={"Cache-Control": "no-store"})


PAGE = assets.STATIC_DIR / "add-event.html"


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
                      "own": verify.own_base(), "kinds": list(events.KINDS), "turnstile": turnstile_keys()[0], "mail": mail.ready(),
                      "discord": discord_connect.available()})


@router.get("/api/applications/places")
def find_place(request: Request, q: str = "") -> JSONResponse:
    """Places for what the person typed, for the pin."""
    from app.cons import placeinfo  # noqa: PLC0415

    if not settings.admin.enabled:
        raise HTTPException(status_code=404, detail="Not found")
    if request.headers.get("x-fw-request") != "1":
        raise HTTPException(status_code=403, detail="Ask from this site's own page")
    q = " ".join(CONTROL.sub("", q).split())
    if not 3 <= len(q) <= 120:
        raise HTTPException(status_code=422, detail="Type the venue and the city.")
    allowed, _remaining, retry = per_search.check(ratelimit.client_key(request))
    if not allowed:
        raise HTTPException(status_code=429, detail="Searched often enough for now. Please put the pin on the map by hand.",
                            headers={"Retry-After": str(retry)})
    found = placeinfo.search(q)
    if found is None:
        raise HTTPException(status_code=503, detail="The search does not answer right now. Please put the pin on the map by hand.")
    return _no_store({"places": found})


@router.get("/api/applications/place")
def place_at(request: Request, latitude: float = Query(..., ge=-90, le=90), longitude: float = Query(..., ge=-180, le=180)) -> JSONResponse:
    """The city at typed coordinates, for the form's own field."""
    from app.cons import placeinfo  # noqa: PLC0415

    if not settings.admin.enabled:
        raise HTTPException(status_code=404, detail="Not found")
    if request.headers.get("x-fw-request") != "1":
        raise HTTPException(status_code=403, detail="Ask from this site's own page")
    if not per_search.check(ratelimit.client_key(request))[0]:
        return _no_store({"city": ""})
    return _no_store({"city": placeinfo.city_at(latitude, longitude)})


@router.get("/api/applications/colours")
def colours(style: str = Query("", max_length=20), accent: str = Query("", max_length=7), ground: str = Query("", max_length=7)) -> Response:
    """What a page would wear in these colours, as CSS. Nothing is saved."""
    if not settings.admin.enabled:
        raise HTTPException(status_code=404, detail="Not found")
    sheet = look.css(look.parse({"style": style, "accent": accent, "ground": ground}))
    return Response(sheet, media_type="text/css", headers={"Cache-Control": "public, max-age=3600"})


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
    if not body.agree:
        raise HTTPException(status_code=422, detail="Please agree to how we use your data: the tick above the button. No tick there? Load the page again.")
    allowed, _remaining, retry = per_address.check(ratelimit.client_key(request))
    if not allowed:
        raise HTTPException(status_code=429, detail=f"Enough for today from here. Try again in {retry // 3600 + 1} hours.",
                            headers={"Retry-After": str(retry)})
    with _lock:
        items = all_items(now)
        if sum(1 for i in items if i["status"] == "open") >= MAX_OPEN:
            raise HTTPException(status_code=503, detail="Too many applications are waiting. Please try again in a few days.")
        try:
            item = make(body, items, now)
        except ApplicationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        key = applinks.issue(item)
        items.append(item)
        _store(items)
        if mail_link(item, key, body.lang):
            _store(items)
    logger.info("New application %s: %s (%s)", item["id"], item["name"], item["domain"] or "no website")
    discord.application_posted(item, "New application")
    return _no_store({"id": item["id"], "key": key, "application": public_view(item)}, status=201)


class LostIn(BaseModel):
    email: str = Field("", max_length=300)
    lang: str = Field("en", max_length=5)


@router.post("/api/applications/link")
def lost_link(body: LostIn, request: Request, later: BackgroundTasks) -> JSONResponse:
    """New links to an address, for all that was sent with it. The answer is
    the same whether there is anything or not, and comes before anyone looks:
    nobody can find out here who organises what."""
    if not settings.admin.enabled:
        raise HTTPException(status_code=404, detail="Not found")
    if request.headers.get("x-fw-request") != "1":
        raise HTTPException(status_code=403, detail="Send it from this site's own page")
    if not mail.ready():
        raise HTTPException(status_code=503, detail="This site sends no email.")
    address = body.email.strip()
    if not EMAIL.match(address):
        raise HTTPException(status_code=422, detail="That email address does not look right.")
    allowed, _remaining, retry = per_lost.check(ratelimit.client_key(request))
    if not allowed:
        raise HTTPException(status_code=429, detail=f"Asked often enough for now. Try again in {retry // 60 + 1} minutes.",
                            headers={"Retry-After": str(retry)})
    later.add_task(send_links, address, body.lang)
    return _no_store({"ok": True}, status=202)


def send_links(address: str, lang: str) -> int:
    """A fresh link for each of this address's requests and events, in one
    letter. How many."""
    owner = applinks.mark(address)
    with _lock:
        items = all_items()
        mine = sorted((i for i in items if applinks.owner(i) == owner and editable(i)), key=lambda i: -i["created"])[:5]
        if not mine:
            logger.info("A lost link was asked for: nothing under that address")
            return 0
        if not per_lost_address.check(ratelimit.anonymised(owner))[0] or not all_mails.check("all")[0]:
            logger.info("A lost link was asked for: enough were sent today")
            return 0
        links = [(item, _link(item, applinks.issue(item, waiting=True))) for item in mine]
        _store(items)
    letter = letters.new_links(links, lang, bool(mail.conf()["reply_to"]), _imprint())
    mail.send(address, letter, f"new links for {', '.join(i['id'] for i in mine)}")
    return len(mine)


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
    if not editable(item):
        raise HTTPException(status_code=409, detail="This can no longer be changed.")
    sent = {**{key: _held(item, key) for key in DETAILS}, "discord_names": item.get("discord_names")}
    if item["status"] == "approved":
        pending, live = item.get("pending"), live_details(item["event"]) or {}
        asks = {key: pending[key] for key in LIVE if key in pending} if pending else {}
        sent = {**live, **asks, "note": pending["note"] if pending else "", "page": live,
                "email": item.get("email", ""), "keep": bool(item.get("keep"))}
    return _no_store({**sent, "live": item["status"] == "approved", "discord_connect": discord_connect.available(), "picks": _picks(app_id, sent)})


def _picks(app_id: str, looks: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Colours to choose from: out of the banner, else the logo."""
    webp = applook.picture(app_id, looks.get("cover") or looks.get("logo") or "")
    return look.suggest(webp) if webp else None


def _may_upload(app_id: str, key: Optional[str]) -> None:
    item = _get(all_items(), app_id)
    _owner(item, key)
    if not editable(item):
        raise HTTPException(status_code=409, detail="This can no longer be changed.")
    allowed, _remaining, retry = per_picture.check(app_id)
    if not allowed:
        raise HTTPException(status_code=429, detail=f"Enough pictures for now. Try again in {retry // 60 + 1} minutes.")


def _take_picture(app_id: str, kind: str, data: bytes) -> Dict[str, Any]:
    item = _get(all_items(), app_id)
    named = [applook.of(source)[key] for source in (item, item.get("pending") or {}) for key in ("logo", "cover")]
    try:
        return applook.keep(app_id, data, kind, named)
    except (images.ImageError, applook.LookError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/api/applications/{app_id}/image")
async def upload_picture(app_id: str, request: Request, kind: str = Query(..., pattern="^(logo|cover)$"),
                         x_application_key: Optional[str] = Header(None)) -> JSONResponse:
    """A logo or a banner, as the request's body. It waits with the rest."""
    if request.headers.get("x-fw-request") != "1":
        raise HTTPException(status_code=403, detail="Send it from this site's own page")
    await run_in_threadpool(_may_upload, app_id, x_application_key)
    data = bytearray()
    async for part in request.stream():
        data += part
        if len(data) > applook.MAX_BYTES:
            raise HTTPException(status_code=413, detail=f"A picture may have at most {applook.MAX_BYTES // (1024 * 1024)} MB.")
    return _no_store(await run_in_threadpool(_take_picture, app_id, kind, bytes(data)), status=201)


def _webp(data: Optional[bytes]) -> Response:
    if data is None:
        raise HTTPException(status_code=404, detail="No such picture")
    return Response(data, media_type="image/webp", headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/api/applications/{app_id}/image/{image_id}")
def my_picture(app_id: str, image_id: str, x_application_key: Optional[str] = Header(None)) -> Response:
    _owner(_get(all_items(), app_id), x_application_key)
    return _webp(applook.picture(app_id, f"/uploads/{image_id}.webp"))


class ContactIn(BaseModel):
    email: str = Field("", max_length=300)


@router.post("/api/applications/{app_id}/contact")
def contact(app_id: str, body: ContactIn, request: Request, x_application_key: Optional[str] = Header(None)) -> JSONResponse:
    """Where we may write about an event that is online; empty: nowhere, and
    the address is deleted. No link ever goes there (see the module's notes)."""
    if request.headers.get("x-fw-request") != "1":
        raise HTTPException(status_code=403, detail="Send it from this site's own page")
    address = body.email.strip()
    if address and not EMAIL.match(address):
        raise HTTPException(status_code=422, detail="That email address does not look right.")
    with _lock:
        items = all_items()
        item = _get(items, app_id)
        _owner(item, x_application_key)
        if item["status"] != "approved" or not editable(item):
            raise HTTPException(status_code=409, detail="This can no longer be changed.")
        if not per_edit.check(app_id)[0]:
            raise HTTPException(status_code=429, detail="Changed often enough for now. Try again in an hour.")
        item.update(email=address, keep=bool(address))
        _store(items)
    return _no_store({"email": address, "keep": bool(address)})


@router.post("/api/applications/{app_id}/edit")
def edit(app_id: str, body: DetailsIn, request: Request, x_application_key: Optional[str] = Header(None)) -> JSONResponse:
    if request.headers.get("x-fw-request") != "1":
        raise HTTPException(status_code=403, detail="Send it from this site's own page")
    with _lock:
        items = all_items()
        item = _get(items, app_id)
        _owner(item, x_application_key)
        if not editable(item):
            raise HTTPException(status_code=409, detail="This can no longer be changed.")
        allowed, _remaining, retry = per_edit.check(app_id)
        if not allowed:
            raise HTTPException(status_code=429, detail=f"Changed often enough for now. Try again in {retry // 60 + 1} minutes.")
        had, live = item["email"], item["status"] == "approved"
        try:
            changed = suggest(item, body, time.time()) if live else change(item, body, items, time.time())
        except ApplicationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if live:
            _store(items)
        elif changed:
            item["lang"] = "de" if body.lang == "de" else "en"
            if item["email"] != had:
                item.update(mail="", owner="")
            _store(items)
            if item["email"] and item["email"] != had:
                mail_link(item, x_application_key or "", body.lang)
                _store(items)
        item = dict(item)
    if changed:
        logger.info("Application %s changed: %s", app_id, ", ".join(changed))
        # An address of their own is nothing to tell the channel about.
        if live:
            discord.application_posted({**item, **item["pending"]}, "Change asked for")
        elif changed != ["Email"]:
            discord.application_posted(item, "Application changed")
    return _no_store(public_view(item))


@router.post("/api/applications/{app_id}/check")
def applicant_check(app_id: str, request: Request, x_application_key: Optional[str] = Header(None)) -> JSONResponse:
    item = _get(all_items(), app_id)
    _owner(item, x_application_key)
    if request.headers.get("x-fw-request") != "1":
        raise HTTPException(status_code=403, detail="Send it from this site's own page")
    if item["status"] != "open" and _to_prove(item) is None:
        raise HTTPException(status_code=409, detail="This application is decided already.")
    allowed, _remaining, retry = per_check.check(app_id)
    if not allowed:
        raise HTTPException(status_code=429, detail=f"Checked often enough for now. Try again in {retry // 60 + 1} minutes.")
    return _no_store(public_view(_run_check(app_id)))


@router.post("/api/applications/{app_id}/renew")
def renew(app_id: str, request: Request, x_application_key: Optional[str] = Header(None)) -> JSONResponse:
    """A new link for whoever has a working one; all others stop."""
    if request.headers.get("x-fw-request") != "1":
        raise HTTPException(status_code=403, detail="Send it from this site's own page")
    with _lock:
        items = all_items()
        item = _get(items, app_id)
        _owner(item, x_application_key)
        if not editable(item):
            raise HTTPException(status_code=409, detail="This can no longer be changed.")
        if not per_edit.check(app_id)[0]:
            raise HTTPException(status_code=429, detail="Changed often enough for now. Try again in an hour.")
        key = applinks.reset(item)
        _store(items)
    logger.info("Application %s: a new link, the old ones stopped", app_id)
    return _no_store({"key": key, "application": public_view(item)})


@router.post("/api/applications/{app_id}/withdraw")
def withdraw(app_id: str, request: Request, x_application_key: Optional[str] = Header(None)) -> JSONResponse:
    if request.headers.get("x-fw-request") != "1":
        raise HTTPException(status_code=403, detail="Send it from this site's own page")
    with _lock:
        items = all_items()
        item = _get(items, app_id)
        _owner(item, x_application_key)
        if item["status"] == "open":
            item.update(status="withdrawn", decided_at=time.time(), email="", keep=False)
            _store(items)
        elif item.get("pending"):
            # Approved: only the change that waits is taken back.
            item.update(pending=None, last=None, rev=int(item.get("rev") or 0) + 1)
            _store(items)
    return _no_store(public_view(item))


# ---------------------------------------------------------------- the admin's side

admin_router = APIRouter(prefix="/admin/api/applications", include_in_schema=False)
_admin = auth.require("admin")


def _seen(looks: Dict[str, Any]) -> Dict[str, Any]:
    return {**looks, "shades": applook.shades(looks)}


def admin_view(item: Dict[str, Any]) -> Dict[str, Any]:
    out = {k: v for k, v in item.items() if k not in (*applinks.FIELDS, "pending", *applook.FIELDS)}
    out["editable"] = editable(item)
    if item["status"] == "open" and applook.of(item) != applook.EMPTY:
        out["looks"] = _seen(applook.of(item))
    if pending := item.get("pending"):
        fields = asked(pending)
        now = live_details(item["event"]) or pending["base"]
        out["asks"] = [{"field": DETAILS[key], "old": str(now.get(key) or ""), "new": str(pending[key])}
                       for key in fields if key not in UNSAID]
        if any(key in UNSAID and key in applook.EMPTY for key in fields):
            out["looks_now"], out["looks"] = _seen(applook.of(now)), _seen(applook.of(pending))
        out["asked_at"], out["ask_note"] = pending["at"], pending["note"]
        if "latitude" in fields or "longitude" in fields:
            out["asks_pin"] = {"latitude": pending["latitude"], "longitude": pending["longitude"], "km": round(_km(pending, now), 1),
                               "far": _km(pending, pending["base"]) > MOVED_KM}
        if _new_site(pending):
            out["ask_proof"] = pending.get("proof") or {}
    out["provable"] = provable(item["domain"])
    return out


@admin_router.get("")
def admin_list(_role: str = Depends(_admin)) -> JSONResponse:
    def waits(i: Dict[str, Any]) -> bool:
        return i["status"] == "open" or bool(i.get("pending"))

    items = sorted(all_items(), key=lambda i: (not waits(i), -i["created"]))
    return _no_store({"applications": [admin_view(i) for i in items],
                      "open": sum(1 for i in items if waits(i)),
                      "hub": bool(settings.hub.enabled), "mail": mail.ready()})


@admin_router.post("/{app_id}/check")
def admin_check(app_id: str, _role: str = Depends(_admin)) -> JSONResponse:
    return _no_store(admin_view(_run_check(app_id)))


@admin_router.get("/{app_id}/image/{image_id}")
def admin_picture(app_id: str, image_id: str, _role: str = Depends(_admin)) -> Response:
    return _webp(applook.picture(app_id, f"/uploads/{image_id}.webp"))


class Decision(BaseModel):
    #: The version the admin has read: another one is not approved.
    rev: Optional[int] = Field(None, ge=0)
    slug: str = Field("", max_length=60)
    note: str = Field("", max_length=600)


def _verified_by(slug: str, domain: str, proof: Dict[str, Any]) -> str:
    """The Verified tick as the proof allows; what to tell the admin."""
    if not settings.hub.enabled or not proof["ok"]:
        return ""
    try:
        verify.set_domain(verify.OWN, slug, domain)
        if proof["method"] == "well-known":
            verify.mark_verified(verify.OWN, slug)
            return "verified (the file, checked daily)"
        verify.vouch(verify.OWN, slug)
        return "verified (DNS, vouched for)"
    except verify.VerifyError as exc:
        logger.warning("%s could not be verified: %s", slug, exc)
        return f"not verified: {exc}"


def _save_event(raw: Dict[str, Any], note: str = "saved") -> None:
    """Like the admin's own save. With the admin's ``_write_lock`` held."""
    from app import admin  # noqa: PLC0415

    admin._owned()  # noqa: SLF001
    content.put_event(raw, note)
    events.clear_cache()
    try:
        admin._export()  # noqa: SLF001
    except OSError as exc:
        logger.warning("Saved %s, but the events.json copy could not be written: %s", raw["slug"], exc)


STALE = "The con changed this application since you opened it. Load the page again and look once more."


def _suggestion(app_id: str, rev: Optional[int]) -> Dict[str, Any]:
    item = _get(all_items(), app_id)
    if not item.get("pending") or item["status"] != "approved":
        raise ApplicationError("There is no change to decide.")
    if rev is not None and rev != int(item.get("rev") or 0):
        raise ApplicationError(STALE)
    return item


def accept_change(app_id: str, rev: Optional[int] = None) -> Dict[str, Any]:
    """The con's suggestion onto its page. Raises ApplicationError."""
    from app import admin  # noqa: PLC0415
    from app.cons import placeinfo  # noqa: PLC0415

    with _lock:
        item = _suggestion(app_id, rev)
    pending, slug = item["pending"], item["event"]
    fields = asked(pending)
    moved_site = _new_site(pending)
    proof = check_proof(pending) if _to_prove(item) else {"ok": False}
    place: Dict[str, Any] = {}
    if "latitude" in fields or "longitude" in fields:
        place = placeinfo.lookup(pending["latitude"], pending["longitude"])
        if not place.get("timezone"):
            raise ApplicationError("No time zone could be found for the pin. Try again in a minute.")
    with admin._write_lock:  # noqa: SLF001
        # Read now: whatever the admin saved during the lookups stays.
        current = _entry(slug)
        if current is None:
            raise ApplicationError("The event is no longer on the site.")
        raw = changed_entry(current, pending, place)
        try:
            admin._checked(raw)  # noqa: SLF001
        except HTTPException as exc:
            raise ApplicationError(f"The event would not be valid: {exc.detail}") from exc
        applook.publish(app_id, applook.of(pending))
        _save_event(raw, "the con's change")
    if moved_site and settings.hub.enabled:
        if proof["ok"]:
            _verified_by(slug, pending["domain"], proof)
        elif record := verify.record(verify.OWN, slug):
            # The tick was for the old website.
            if record["verified"]:
                verify.revoke(verify.OWN, slug, "the con changed its website without proof for the new one")
            verify.set_domain(verify.OWN, slug, pending["domain"] if provable(pending["domain"]) else "")
    now = time.time()
    with _lock:
        items = _load()
        stored = _get(items, app_id)
        stored.update({key: pending[key] for key in LIVE if key in pending}, domain=pending["domain"])
        before = {DETAILS[key]: str(pending["base"][key]) for key in fields if key not in UNSAID}
        said = list(dict.fromkeys(DETAILS[key] for key in fields))
        stored["changes"] = (list(stored.get("changes") or []) + [{"at": now, "fields": said, "before": before}])[-10:]
        if stored.get("rev") == item.get("rev"):
            # Else a newer suggestion came in meanwhile: it waits on.
            stored.update(pending=None, last={"state": "accepted", "at": now, "note": ""})
        _store(items)
    mail_changed(stored)
    logger.info("Application %s: change to %s accepted (%s)", app_id, slug, ", ".join(said))
    return stored


def approve(app_id: str, slug: str = "", rev: Optional[int] = None) -> Dict[str, Any]:
    """The event from the application: saved, verified as its proof allows,
    its Discord set up. Raises ApplicationError."""
    from app import admin  # noqa: PLC0415  (admin imports a lot)
    from app.cons import placeinfo  # noqa: PLC0415  (admin imports a lot)

    with _lock:
        items = all_items()
        item = _get(items, app_id)
        if item["status"] != "open":
            raise ApplicationError("This application is decided already.")
        if rev is not None and rev != int(item.get("rev") or 0):
            raise ApplicationError(STALE)
        slug = (slug or item["slug"]).strip()
        if not events.SLUG.match(slug):
            raise ApplicationError("The link: small letters, digits and dashes.")
        if events.get(slug) is not None:
            raise ApplicationError(f"There is an event with the link {slug} already.")
        item["slug"] = slug
    # The proof as it stands now, for the file has to list this very link.
    proof = check_proof(item) if provable(item["domain"]) else None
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
    applook.into(raw, applook.of(item), applook.FIELDS)
    try:
        admin._checked(raw)  # noqa: SLF001
    except HTTPException as exc:
        raise ApplicationError(f"The event would not be valid: {exc.detail}") from exc
    leftovers.clear(slug)  # of an earlier event with this link
    with admin._write_lock:  # noqa: SLF001
        applook.publish(app_id, applook.of(item))
        _save_event(raw)
    verified = _verified_by(slug, item["domain"], proof) if proof else ""
    if item["discord_guild"] and item["discord_role"]:
        try:
            discord.set_event(slug, item["discord_guild"], item["discord_role"], None)
        except ValueError as exc:
            logger.warning("Approved %s, but its Discord could not be set: %s", slug, exc)
    with _lock:
        items = _load()
        stored = _get(items, app_id)
        # As approved: a change that came in during the lookups above is too late.
        stored.update({key: _held(item, key) for key in DETAILS}, discord_names=item.get("discord_names"))
        stored.update(status="approved", decided_at=time.time(), event=slug, slug=slug, proof=proof,
                      decided_note=verified)
        mail_approved(stored)
        stored.update(owner=applinks.owner(stored))
        if not stored["keep"]:
            stored["email"] = ""
        _store(items)
    logger.info("Application %s approved as %s%s", app_id, slug, f", {verified}" if verified else "")
    return stored


@admin_router.post("/{app_id}/approve")
def admin_approve(app_id: str, body: Decision, _role: str = Depends(_admin)) -> JSONResponse:
    try:
        return _no_store(admin_view(approve(app_id, body.slug, body.rev)))
    except ApplicationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@admin_router.post("/{app_id}/change/accept")
def admin_accept_change(app_id: str, body: Decision, _role: str = Depends(_admin)) -> JSONResponse:
    try:
        return _no_store(admin_view(accept_change(app_id, body.rev)))
    except ApplicationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@admin_router.post("/{app_id}/change/refuse")
def admin_refuse_change(app_id: str, body: Decision, _role: str = Depends(_admin)) -> JSONResponse:
    """The page stays as it is; the con reads the note."""
    with _lock:
        items = all_items()
        try:
            _suggestion(app_id, body.rev)
            note = _text(body.note, "The note", 600)
        except ApplicationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        item = _get(items, app_id)
        item.update(pending=None, last={"state": "refused", "at": time.time(), "note": note})
        _store(items)
    mail_changed(item, note, taken=False)
    logger.info("Application %s: change refused", app_id)
    return _no_store(admin_view(item))


@admin_router.post("/{app_id}/decline")
def admin_decline(app_id: str, body: Decision, _role: str = Depends(_admin)) -> JSONResponse:
    with _lock:
        items = all_items()
        item = _get(items, app_id)
        if item["status"] != "open":
            raise HTTPException(status_code=409, detail="This application is decided already.")
        try:
            note = _text(body.note, "The note", 600)
        except ApplicationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        item.update(status="declined", decided_at=time.time(), decided_note=note)
        mail_declined(item)
        item.update(email="", keep=False)
        _store(items)
    logger.info("Application %s declined", app_id)
    return _no_store(admin_view(item))


class NewOwner(BaseModel):
    email: str = Field("", max_length=300)


@admin_router.post("/{app_id}/link")
def admin_link(app_id: str, body: NewOwner, _role: str = Depends(_admin)) -> JSONResponse:
    """The con's contact changed, or its mailbox is gone: another address
    takes over. The old links and the old address open nothing any more."""
    address = body.email.strip()
    if not mail.ready():
        raise HTTPException(status_code=409, detail="Email is not set up on this site.")
    if not EMAIL.match(address):
        raise HTTPException(status_code=422, detail="That email address does not look right.")
    with _lock:
        items = all_items()
        item = _get(items, app_id)
        if not editable(item):
            raise HTTPException(status_code=409, detail="This can no longer be changed.")
        link = _link(item, applinks.reset(item))
        # Kept only with the tick, and that was the old contact's.
        item.update(owner=applinks.mark(address), email=address if item["status"] == "open" else "", keep=False)
        _store(items)
    letter = letters.new_links([(item, link)], item.get("lang", "en"), bool(mail.conf()["reply_to"]), _imprint())
    if not mail.send(address, letter, f"a new link of application {app_id}"):
        raise HTTPException(status_code=502, detail="The email could not be sent. Please try again.")
    logger.info("Application %s: a new link to another address, by the admin", app_id)
    return _no_store(admin_view(item))


@admin_router.delete("/{app_id}")
def admin_forget(app_id: str, _role: str = Depends(_admin)) -> JSONResponse:
    with _lock:
        items = all_items()
        _get(items, app_id)
        _store([i for i in items if i.get("id") != app_id])
    return _no_store({"forgotten": app_id})
