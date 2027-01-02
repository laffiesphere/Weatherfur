"""A second factor for the furcasters' advisories (2026-12-28).

An advisory shows at once on every page of a con and goes out to apps, feeds
and Discord. A Discord login alone should not be enough for that: whoever
steals the account could call off a storm. So posting, changing, ending or
deleting one (and the test notification) can also need the six digits from an
authenticator app on the furcaster's own phone (TOTP, RFC 6238). Reading the
desk, forecasts and cards need none.

*Optional for now:* the desk asks every furcaster to set it up. Whoever has is
asked for the code from then on; whoever has not posts as before. The admin
can make it a must for everyone (``is_required``).

*Setting it up* takes a setup code from the admin: good once, for
``INVITE_H`` hours, for that one Discord account only. A stolen Discord login
can therefore not set up a phone of its own. The admin hands the code over in
person or by phone, never through Discord.

*Using it:* one code unlocks this browser for ``UNLOCK_S``, with a signed
cookie of its own beside the desk's. In a storm nobody types digits for every
change, and a furcaster can unlock before it arrives.

*A lost phone:* a new setup code from the admin stops the old phone, and
everything it unlocked, at once.

The shared password says nobody's name: it has no second factor, and cannot
post advisories once one is a must. A desk
opened from the admin (``auth.desk_from_admin``) needs none: the admin has its
own checks in front of it (home network or Cloudflare Access), and could make
itself a setup code anyway. The Admin role through a plain Discord login at
the desk does need one.

What the phone and this site share is worked out from the instance's secret
(auth.json) and a random salt per person (the ``second_factors`` table): a copy of
the database alone gives no codes.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import secrets
import time
from typing import Any, Dict, Optional
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import auth, content, discord, ratelimit
from app.desk import permissions

logger = logging.getLogger(__name__)

META = "second.required"
COOKIE = "fw_second"
#: What a refused write says it needs, for the page (static/desk-second.js).
HEADER = "X-FW-Second"
UNLOCK_S = 30 * 60
INVITE_H = 48

#: What every authenticator app expects without asking.
STEP_S, DIGITS = 30, 6
#: A phone's clock may be this many steps off, either way.
DRIFT = 1
#: No letter or digit that looks like another one.
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8

#: Tries per person: few from one address, more from all of them together, so
#: that a stranger guessing elsewhere does not easily lock the furcaster out.
here_limiter = ratelimit.SlidingWindowLimiter(limit=8, window=600)
person_limiter = ratelimit.SlidingWindowLimiter(limit=60, window=3600)


# ---------------------------------------------------------------- the codes


def _keyed(purpose: str, *parts: str) -> bytes:
    text = "\n".join((purpose, *parts))
    return hmac.new(auth.instance_secret(), text.encode("utf-8"), hashlib.sha256).digest()


def shared_key(who: str, salt: str) -> bytes:
    """What the phone and this site both know: 160 bits."""
    return _keyed("second factor", who, salt)[:20]


def digits(key: bytes, step: int) -> str:
    """The code of one half minute (RFC 4226 and 6238, SHA-1)."""
    mac = hmac.new(key, step.to_bytes(8, "big"), hashlib.sha1).digest()
    at = mac[-1] & 0x0F
    number = int.from_bytes(mac[at:at + 4], "big") & 0x7FFFFFFF
    return str(number % 10**DIGITS).zfill(DIGITS)


def matching_step(key: bytes, code: str, now: Optional[float] = None) -> Optional[int]:
    """Which half minute around now a code belongs to, or None."""
    current = int((now or time.time()) // STEP_S)
    found = None
    for step in range(current - DRIFT, current + DRIFT + 1):
        if hmac.compare_digest(digits(key, step).encode(), code.encode("utf-8")):
            found = step
    return found


def _plain(code: str) -> str:
    """As typed: spaces, dashes and small letters do not matter."""
    return "".join(c for c in code.upper() if c.isalnum())


def _invite_hash(who: str, code: str) -> str:
    return _keyed("setup code", who, _plain(code)).hex()


# ---------------------------------------------------------------- who needs one


def is_required() -> bool:
    """Whether nobody posts without one. Off until the admin says so."""
    return content.get_meta(META) == "1"


def _ready(row: Optional[Dict[str, Any]]) -> bool:
    return bool(row and row["since"])


def _invited(row: Optional[Dict[str, Any]]) -> bool:
    return bool(row and row["invite"] and (row["invite_until"] or 0) > time.time())


def seen(who: str, name: str) -> None:
    """A Discord login at the desk: the admin can now give them a setup code."""
    if not who:
        return
    try:
        content.note_second_factor(who, name)
    except content.ContentError as exc:
        logger.error("Could not note %s for the second factor: %s", name, exc)


def _unlocked_until(request: Request, who: str, row: Dict[str, Any]) -> int:
    """When this browser's unlocking ends, 0 if it is locked. The salt ties it
    to the phone it was made with."""
    data = auth.unsign(request.cookies.get(COOKIE)) or {}
    if data.get("k") != "second" or data.get("d") != who or data.get("s") != row["salt"]:
        return 0
    until = int(data.get("e", 0))
    return until if until > time.time() else 0


def state(request: Request) -> str:
    """What this login still needs to change advisories: "" nothing, "code" a
    code, "setup" to set up first, "discord" a login that says who it is."""
    info = permissions.session(request)
    if not info or info.get("from_admin"):
        return ""
    who = info.get("id", "")
    if not who:
        return "discord" if is_required() else ""
    row = content.second_factor(who)
    if row is None or not _ready(row):
        return "setup" if is_required() else ""
    return "" if _unlocked_until(request, who, row) else "code"


def view(request: Request) -> Dict[str, Any]:
    """For the desk (``/furcaster/api/session``). ``suggest``: they have not
    set one up, so the desk asks them to, a must or not."""
    info = permissions.session(request)
    who = "" if info.get("from_admin") else info.get("id", "")
    return {
        "needs": state(request),
        "suggest": bool(who) and not _ready(content.second_factor(who)),
        "minutes": UNLOCK_S // 60,
    }


WORDS = {
    "code": "This needs the code from your authenticator app.",
    "setup": "Set up your second factor first. The setup code comes from your admin.",
    "discord": "Advisories need a login that says who you are. Log out, then log in with Discord.",
}


def require(request: Request) -> None:
    """In front of every change to an advisory."""
    needs = state(request)
    if needs:
        raise HTTPException(status_code=403, detail=WORDS[needs], headers={HEADER: needs})


# ---------------------------------------------------------------- the desk's side

router = APIRouter(prefix="/furcaster/api/second", include_in_schema=False)
_furcaster = auth.require("furcaster")


def _no_store(payload: Any) -> JSONResponse:
    return JSONResponse(payload, headers={"Cache-Control": "no-store"})


class Setup(BaseModel):
    invite: str = Field(min_length=1, max_length=40)


class Code(BaseModel):
    code: str = Field(min_length=1, max_length=20)


class Confirm(Setup, Code):
    pass


def _person(request: Request) -> Dict[str, Any]:
    """The Discord login behind this request. Counts as a try."""
    info = permissions.session(request)
    who = info.get("id", "")
    if not who:
        raise HTTPException(status_code=403, detail=WORDS["discord"], headers={HEADER: "discord"})
    for limiter, key in ((here_limiter, f"{who}:{ratelimit.client_key(request)}"), (person_limiter, who)):
        allowed, _remaining, retry = limiter.check(key)
        if not allowed:
            logger.warning("Second factor: too many tries for %s", info["name"])
            raise HTTPException(status_code=429, detail=f"Too many tries. Wait {retry // 60 + 1} minutes.",
                                headers={"Retry-After": str(retry)})
    return info


def _invited_row(info: Dict[str, Any], invite: str) -> Dict[str, Any]:
    row = content.second_factor(info["id"])
    if row is None or not _invited(row) or not hmac.compare_digest(row["invite"], _invite_hash(info["id"], invite)):
        logger.warning("Second factor: wrong or old setup code from %s", info["name"])
        raise HTTPException(status_code=422, detail="That setup code is wrong, used or too old. Ask your admin for a new one.")
    return row


def _use(info: Dict[str, Any], row: Dict[str, Any], typed: str, first: bool) -> None:
    """Take a code, once: the same one again, or an older one, is refused."""
    step = matching_step(shared_key(info["id"], row["salt"]), _plain(typed))
    if step is None:
        logger.warning("Second factor: wrong code from %s", info["name"])
        raise HTTPException(status_code=422, detail="That code is not right. Type the one showing now.")
    if not content.use_second_factor(info["id"], row["salt"], step, first=first):
        raise HTTPException(status_code=422, detail="That code was used already. Wait for the next one.")


def _unlock(request: Request, info: Dict[str, Any], row: Dict[str, Any]) -> Response:
    until = int(time.time()) + UNLOCK_S
    response = _no_store({"needs": "", "suggest": False, "minutes": UNLOCK_S // 60})
    response.set_cookie(
        COOKIE,
        auth.sign({"k": "second", "d": info["id"], "s": row["salt"], "e": until}),
        max_age=UNLOCK_S,
        path=auth.COOKIE_PATHS["furcaster"],
        httponly=True,
        samesite="strict",
        secure=auth._secure(request),  # noqa: SLF001
    )
    return response


def lock(response: Response) -> None:
    """Logging out locks this browser again."""
    response.delete_cookie(COOKIE, path=auth.COOKIE_PATHS["furcaster"], httponly=True, samesite="strict")


@router.post("/setup")
def setup(body: Setup, request: Request, _role: str = Depends(_furcaster)) -> Response:
    """The setup code is right: what the authenticator app has to know. The
    code stays good until ``/confirm``, so a page closed halfway can start again."""
    info = _person(request)
    row = _invited_row(info, body.invite)
    key = base64.b32encode(shared_key(info["id"], row["salt"])).decode("ascii")
    issuer = discord.instance_name()
    label = quote(f"{issuer}:{info['name']}")
    return _no_store({"key": key, "uri": f"otpauth://totp/{label}?{urlencode({'secret': key, 'issuer': issuer}, quote_via=quote)}"})


@router.post("/confirm")
def confirm(body: Confirm, request: Request, _role: str = Depends(_furcaster)) -> Response:
    """The first code from the app: the phone works, the setup code is used up."""
    info = _person(request)
    row = _invited_row(info, body.invite)
    _use(info, row, body.code, first=True)
    logger.info("Second factor set up by %s", info["name"])
    return _unlock(request, info, row)


@router.post("/unlock")
def unlock(body: Code, request: Request, _role: str = Depends(_furcaster)) -> Response:
    info = _person(request)
    row = content.second_factor(info["id"])
    if row is None or not _ready(row):
        raise HTTPException(status_code=403, detail=WORDS["setup"], headers={HEADER: "setup"})
    _use(info, row, body.code, first=False)
    logger.info("Advisories unlocked by %s", info["name"])
    return _unlock(request, info, row)


# ---------------------------------------------------------------- the admin's side

admin_router = APIRouter(prefix="/admin/api/furcasters/second", include_in_schema=False)
_admin = auth.require("admin")


class Switch(BaseModel):
    required: bool


def admin_view() -> Dict[str, Any]:
    people = []
    for row in content.second_factors():
        waiting = _invited(row)
        people.append({
            "id": row["who"], "name": row["name"], "seen": row["seen"],
            "state": "ready" if _ready(row) else "waiting" if waiting else "none",
            "since": row["since"], "until": row["invite_until"] if waiting else None,
        })
    return {"required": is_required(), "people": people, "discord": discord.login_available("furcaster"),
            "hours": INVITE_H, "minutes": UNLOCK_S // 60}


@admin_router.get("")
def admin_get(_role: str = Depends(_admin)) -> Response:
    return _no_store(admin_view())


@admin_router.put("")
def admin_switch(body: Switch, _role: str = Depends(_admin)) -> Response:
    if body.required and not discord.login_available("furcaster"):
        raise HTTPException(status_code=409, detail="Set up the Discord login first: without it no furcaster could post advisories.")
    content.set_meta(META, "1" if body.required else "0")
    logger.info("Second factor for advisories: %s", "a must" if body.required else "optional")
    return _no_store(admin_view())


@admin_router.post("/{who}/invite")
def admin_invite(who: str, _role: str = Depends(_admin)) -> Response:
    """A new setup code, shown this once. A phone set up before stops working."""
    code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
    if not content.invite_second_factor(who, secrets.token_hex(16), _invite_hash(who, code), time.time() + INVITE_H * 3600):
        raise HTTPException(status_code=404, detail="Nobody with that Discord account has logged in to the desk")
    logger.info("New second factor setup code for Discord account %s", who)
    return _no_store({"code": f"{code[:4]}-{code[4:]}", **admin_view()})
