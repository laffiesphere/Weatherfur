"""A developer asks for an API token (2027-01-02, spec api-limits-and-tokens).

The form at ``/api-key`` is the public side. Nothing is given by it: a request
waits in the admin's "API access" until an admin decides (``admin.py``).

Protection is the form of ``/add-event``, and its helpers are used as they
are (``app/signup/applications.py``): Cloudflare Turnstile when the site has its
keys, a hidden field only a bot fills in, a signed ticket from the time the form
was opened (sent too fast, or a day late: refused), a few requests a day per
address, and a cap on open ones. Plain text only.

The email address is sealed (``app/signup/vault.py``) and never logged. It is
needed to write to the developer and, once the token is made, it moves to the
token so that an admin can contact its owner. The fingerprint of the address
(``applinks.mark``) lets only one request per mailbox wait at a time, and says
nothing about the address itself.

Open requests older than ``OPEN_DAYS`` go. So do decided ones, ``CLAIM_DAYS``
after the decision.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import threading
import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import assets, auth, content, ratelimit, switches
from app.config import settings
from app.apikeys import tokens
from app.signup import applications, applinks, letters, mail, vault

logger = logging.getLogger(__name__)

TICKET_KIND = "apikey"
PER_DAY = 3
MAX_OPEN = 50
OPEN_DAYS = 60
#: How long an approved request waits for its token to be fetched.
CLAIM_DAYS = 30

per_address = ratelimit.SlidingWindowLimiter(limit=PER_DAY, window=86400)
#: Looks at a claim link from one address: a key is 24 random bytes, so this
#: only keeps a flood away.
per_claim = ratelimit.SlidingWindowLimiter(limit=30, window=3600)
_claim_lock = threading.Lock()

router = APIRouter(include_in_schema=False)
PAGE = assets.STATIC_DIR / "api-key.html"


class RequestIn(BaseModel):
    name: str = Field("", max_length=200)
    purpose: str = Field("", max_length=1000)
    email: str = Field("", max_length=300)
    website: str = Field("", max_length=400)
    lang: str = Field("en", max_length=5)
    ticket: str = Field("", max_length=400)
    turnstile: str = Field("", max_length=2048)
    #: The tick under "Your data".
    agree: bool = False
    #: Hidden in the page: only a bot fills it in.
    fax: str = Field("", max_length=200)


def open_for_requests() -> bool:
    """With the API off there is nothing to ask for. The admin may be off too."""
    return settings.admin.enabled and switches.public_api()


def _guard() -> None:
    if not open_for_requests():
        raise HTTPException(status_code=404, detail="Not found")


def _own_page(request: Request) -> None:
    if request.headers.get("x-fw-request") != "1":
        raise HTTPException(status_code=403, detail="Send it from this site's own page")


def _no_store(payload: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(payload, status_code=status, headers={"Cache-Control": "no-store"})


def tidy(now: float) -> None:
    content.drop_api_requests(now - OPEN_DAYS * 86400, now - CLAIM_DAYS * 86400)


def waiting() -> List[Dict[str, Any]]:
    """The requests for the admin, the address readable: the open ones, and
    the approved ones whose token nobody fetched yet."""
    tidy(time.time())
    return [
        {k: row[k] for k in ("id", "created", "name", "purpose", "website", "lang", "status")}
        | {"email": vault.unseal(row["email"])}
        for row in content.api_requests()
    ]


@router.get("/api-key")
def page() -> Any:
    _guard()
    return assets.page(PAGE, headers={"Cache-Control": "no-cache"})


@router.get("/api/api-key/ticket")
def ticket() -> JSONResponse:
    """A signed time stamp, as for /add-event."""
    _guard()
    return _no_store({
        "ticket": auth.sign({"t": int(time.time()), "k": TICKET_KIND}),
        "turnstile": applications.turnstile_keys()[0],
        "mail": mail.ready(),
    })


@router.post("/api/api-key/request")
def ask(body: RequestIn, request: Request) -> JSONResponse:
    _guard()
    _own_page(request)
    now = time.time()
    stamp = auth.unsign(body.ticket) or {}
    age = now - float(stamp.get("t", 0))
    if body.fax or stamp.get("k") != TICKET_KIND or age < applications.FORM_MIN_S or age > applications.FORM_MAX_S:
        logger.info("API key request refused: ticket or trap (age %.0f s)", age)
        raise HTTPException(status_code=400, detail="Please load the page again and send the form once more.")
    if not applications.turnstile_ok(body.turnstile, request):
        raise HTTPException(status_code=400, detail="The check that you are a person did not pass. Please try it again.")
    if not body.agree:
        raise HTTPException(status_code=422, detail="Please agree to how we use your data: the tick above the button.")
    allowed, _left, retry = per_address.check(ratelimit.client_key(request))
    if not allowed:
        raise HTTPException(status_code=429, detail=f"Enough for today from here. Try again in {retry // 3600 + 1} hours.",
                            headers={"Retry-After": str(retry)})
    try:
        # One line: the name goes into letters and the admin's list.
        name = " ".join(applications._text(body.name, "The name", 80, required=True).split())  # noqa: SLF001
        purpose = applications._text(body.purpose, "What it is for", 400, required=True)  # noqa: SLF001
        address = applications._text(body.email, "The email address", 200, required=True)  # noqa: SLF001
        if not applications.EMAIL.match(address):
            raise applications.ApplicationError("That email address does not look right.")
        website, _domain = applications._website(body.website)  # noqa: SLF001
    except applications.ApplicationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    owner = applinks.mark(address)
    tidy(now)
    open_now = content.api_requests("open")
    if len(open_now) >= MAX_OPEN:
        raise HTTPException(status_code=503, detail="Too many requests are waiting. Please try again in a few days.")
    if any(row["owner"] == owner for row in open_now):
        # The same answer as a new one: nobody learns which addresses asked.
        return _no_store({"ok": True}, status=201)
    request_id = secrets.token_hex(5)
    content.put_api_request({
        "id": request_id, "created": now, "name": name, "purpose": purpose, "website": website,
        "email": vault.seal(address), "owner": owner, "lang": body.lang if body.lang in ("en", "de") else "en",
    })
    logger.info("New API key request %s", request_id)
    return _no_store({"ok": True}, status=201)


# ---------------------------------------------------------------- the decision


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def claim_link(request_id: str, key: str) -> str:
    """The key stays after ``#``: the server never sees it in an address."""
    return f"{settings.site.public_url.rstrip('/')}/api-key#{request_id}.{key}"


def _imprint() -> str:
    return applications._imprint()  # noqa: SLF001


def _may_mail(address: str) -> bool:
    """Whether a letter may go to this address now: mail is set up, and the
    day's limits of the applications' letters hold."""
    if not mail.ready():
        return False
    mailbox = ratelimit.anonymised(applications._mailbox(address))  # noqa: SLF001
    return applications.per_recipient.check(mailbox)[0] and applications.all_mails.check("all")[0]


def approve(row: Dict[str, Any]) -> Optional[str]:
    """Approve, or send a new link for one approved already (the old link stops).
    Returns the link when no email went out, for the admin to pass on."""
    key = secrets.token_urlsafe(24)
    content.update_api_request(row["id"], status="approved", decided=time.time(), claim=_hash(key))
    link = claim_link(row["id"], key)
    address = vault.unseal(row["email"])
    if address and _may_mail(address):
        letter = letters.api_approved(row["name"], link, CLAIM_DAYS, row["lang"], bool(mail.conf()["reply_to"]), _imprint())
        if mail.send(address, letter, f"the approval of API key request {row['id']}"):
            return None
    return link


def decline(row: Dict[str, Any], note: str) -> None:
    """Say no, briefly, and forget the request with its address."""
    address = vault.unseal(row["email"])
    if address and _may_mail(address):
        about = f"{settings.site.public_url.rstrip('/')}/api-docs"
        letter = letters.api_declined(row["name"], note, about, row["lang"], bool(mail.conf()["reply_to"]), _imprint())
        mail.send(address, letter, f"the answer to API key request {row['id']}")
    content.delete_api_request(row["id"])


class ClaimIn(BaseModel):
    id: str = Field("", max_length=40)
    key: str = Field("", max_length=100)


def _claimable(body: ClaimIn, request: Request) -> Dict[str, Any]:
    _guard()
    _own_page(request)
    allowed, _left, retry = per_claim.check(ratelimit.client_key(request))
    if not allowed:
        raise HTTPException(status_code=429, detail="Tried often enough for now. Please wait a while.", headers={"Retry-After": str(retry)})
    tidy(time.time())
    row = content.get_api_request(body.id)
    ok = bool(row and row["status"] == "approved" and row["claim"] and hmac.compare_digest(row["claim"], _hash(body.key)))
    if not ok or row is None:
        # One answer for a wrong key, a used link and one that ran out.
        raise HTTPException(status_code=404, detail="This link does not work any more. Ask for a token again.")
    return row


@router.post("/api/api-key/peek")
def peek(body: ClaimIn, request: Request) -> JSONResponse:
    """Whom the link is for, without using it up: the page asks this when it opens."""
    return _no_store({"name": _claimable(body, request)["name"]})


@router.post("/api/api-key/claim")
def claim(body: ClaimIn, request: Request) -> JSONResponse:
    """The token, once. Made here and now, when the person presses the
    button, so that an email scanner opening the link uses nothing up."""
    with _claim_lock:
        row = _claimable(body, request)
        address = vault.unseal(row["email"])
        token_id, token = tokens.create(row["name"], row["purpose"], address, note=f"request {row['id']}")
        content.delete_api_request(row["id"])
    logger.info("API token %s handed over", token_id)
    return _no_store({"token": token, "limit": tokens.default_limit()})
