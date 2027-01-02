"""A con connects its own Discord server, without copying a single ID
(2026-12-28).

In the form at /add-event the con presses "Add to Discord". A window of
Discord's own opens, the con picks its server there, and back on the form it
picks its Furcaster role by name. What comes out is what app/signup/applications.py
has always kept: the server's ID and the role's ID.

**Switching it on.** ``DISCORD_CONNECT=on`` in ``discord.env`` (app/discord.py),
beside the ``DISCORD_CLIENT_ID`` and ``DISCORD_CLIENT_SECRET`` of the login.
In the Discord developer portal the same application needs, under Bot,
"Public Bot" on (else only its owner can add it) and "Requires OAuth2 Code
Grant" on (then nobody adds it past this page). The address to come back to is
the login's own, ``/auth/discord/callback``. Without the setting the form asks
for the two IDs, as before.

**No bot runs, and there is no bot token.** Discord names the roles of a server
only to an application that is in it, so the application is added, with no
permissions at all (``permissions=0``). When it is, Discord's answer to the
code (server to server) already holds the server with its roles. Nothing is
asked later, so the con may remove the bot again: the furcasters' login reads
their roles with their own token.

**Who may connect a server.** Discord lets only somebody with "Manage Server"
add an application, and the server is taken from that answer, never from the
``guild_id`` in the address, which anybody can write.

**To the right application.** Each role goes to the form as a signed ``pick``
(server, role, their names, an end). The form sends the chosen one back with
the application, which is saved under its own key. So the server itself keeps
nothing in between, and an ID typed by hand cannot pass as a connected one. The
state cookie ties the way back to the browser that pressed the button: a link
sent to somebody else leads to nothing.
"""

from __future__ import annotations

import json
import logging
import re
import secrets
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

import requests
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app import assets, auth, discord, ratelimit
from app.config import settings

logger = logging.getLogger(__name__)

#: In front of the state: the callback is shared with the login.
MARK = "server."
STATE_COOKIE = "fw_discord_server"
KIND_STATE = "discord-server"
KIND_PICK = "discord-pick"
#: Choosing a server and logging in to Discord first takes longer than a login.
STATE_S = 1800
#: As long as the form itself stays good.
PICK_S = 86400
NAME_MAX = 60
TAB = re.compile(r"^[a-z0-9]{8,40}$")

per_address = ratelimit.SlidingWindowLimiter(limit=20, window=3600)

router = APIRouter(prefix=discord.STATE_PATH, include_in_schema=False)


def available() -> bool:
    c = discord.conf()
    return bool(settings.admin.enabled and c["client_id"] and c["client_secret"]
                and c["connect"].lower() in ("1", "on", "true", "yes"))


@router.get("/server")
def start(request: Request, tab: str = "") -> RedirectResponse:
    """On to Discord. ``tab``: which open form the answer is for."""
    if not available():
        raise HTTPException(status_code=404, detail="Not found")
    if not TAB.match(tab):
        raise HTTPException(status_code=400, detail="Open this from the form")
    nonce = secrets.token_urlsafe(24)
    back = discord.callback_url(request)
    state = auth.sign({"k": KIND_STATE, "n": nonce, "u": back, "t": tab, "e": int(time.time()) + STATE_S})
    query = urlencode({
        "client_id": discord.conf()["client_id"],
        "response_type": "code",
        "redirect_uri": back,
        "scope": "bot",
        "permissions": "0",
        "integration_type": "0",  # into a server, not onto the person's account
        "state": MARK + nonce,
    })
    response = RedirectResponse(f"{discord.AUTHORIZE}?{query}", status_code=303, headers={"Cache-Control": "no-store"})
    response.set_cookie(STATE_COOKIE, state, max_age=STATE_S, path=discord.STATE_PATH, httponly=True,
                        samesite="lax", secure=auth._secure(request))  # noqa: SLF001
    return response


def _guild(code: str, redirect_uri: str) -> Optional[Dict[str, Any]]:
    """The server the application was just added to, as Discord names it."""
    c = discord.conf()
    answer = requests.post(
        f"{discord.API}/oauth2/token",
        data={"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri},
        auth=(c["client_id"], c["client_secret"]),
        timeout=discord.TIMEOUT_S,
    )
    if answer.status_code != 200:
        raise discord.LoginRefused(f"Discord refused the code ({answer.status_code}).")
    data = answer.json()
    if token := data.get("access_token"):
        discord._revoke(str(token))  # noqa: SLF001 - it is of no use here
    guild = data.get("guild")
    return guild if isinstance(guild, dict) else None


def _name(value: Any) -> str:
    return " ".join(str(value or "").split())[:NAME_MAX]


def roles_of(guild: Dict[str, Any]) -> List[Dict[str, str]]:
    """The roles people can be given, the highest first: not @everyone, and
    not those that belong to a bot or to boosting."""
    found = [r for r in guild.get("roles") or []
             if isinstance(r, dict) and discord.SNOWFLAKE.match(str(r.get("id", "")))
             and str(r["id"]) != str(guild.get("id")) and not r.get("managed")]
    found.sort(key=lambda r: -int(r.get("position") or 0))
    return [{"id": str(r["id"]), "name": _name(r.get("name")) or str(r["id"])} for r in found]


def picks(guild: Dict[str, Any], now: float) -> List[Dict[str, str]]:
    server = {"id": str(guild["id"]), "name": _name(guild.get("name")) or str(guild["id"])}
    return [{"name": role["name"], "pick": auth.sign({
        "k": KIND_PICK, "guild": server["id"], "server": server["name"],
        "role": role["id"], "role_name": role["name"], "until": int(now) + PICK_S})} for role in roles_of(guild)]


def read_pick(token: str, now: float) -> Optional[Dict[str, str]]:
    """``{guild, server, role, role_name}`` of a pick from this site, or None."""
    data = auth.unsign(token) or {}
    if data.get("k") != KIND_PICK or int(data.get("until", 0)) < now:
        return None
    return {key: str(data.get(key, "")) for key in ("guild", "server", "role", "role_name")}


def _answer(tab: str, **data: Any) -> HTMLResponse:
    """The small page the window ends on: static/add-discord.js hands
    ``data`` to the form and closes the window."""
    said = json.dumps({"tab": tab, **data}).replace("<", "\\u003c")
    body = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Discord – Weatherfur</title>
<link rel="stylesheet" href="/theme.css">
<link rel="stylesheet" href="/press.css">
<link rel="stylesheet" href="/style.css">
</head>
<body>
<main style="max-width:32rem;margin:15vh auto;padding:0 1.25rem">
<h1 id="discord-done-title">Discord</h1>
<p id="discord-done-text"></p>
</main>
<script type="application/json" id="discord-done">{said}</script>
<script src="/i18n.js"></script>
<script src="/add-discord.js"></script>
</body>
</html>"""
    response = HTMLResponse(assets.stamp(body), headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
    response.delete_cookie(STATE_COOKIE, path=discord.STATE_PATH)
    return response


def finish(request: Request, code: str, state: str, error: str) -> HTMLResponse:
    """Back from Discord (called by the login's callback for a ``MARK`` state).
    ``problem`` names a sentence in static/i18n.js, ``apply.discord.*``."""
    if not available():
        raise HTTPException(status_code=404, detail="Not found")
    kept = auth.unsign(request.cookies.get(STATE_COOKIE)) or {}
    good = (kept.get("k") == KIND_STATE and int(kept.get("e", 0)) >= time.time()
            and secrets.compare_digest((MARK + str(kept.get("n", ""))).encode(), state.encode()))
    if not good:
        return _answer("", problem="old")
    tab = str(kept.get("t", ""))
    if error or not code:
        return _answer(tab, problem="cancelled")
    if not per_address.check(ratelimit.client_key(request))[0]:
        return _answer(tab, problem="often")
    try:
        guild = _guild(code, str(kept.get("u", "")))
    except (requests.RequestException, LookupError, ValueError) as exc:
        logger.warning("Discord server could not be connected: %s", exc)
        return _answer(tab, problem="failed")
    if guild is None or not discord.SNOWFLAKE.match(str(guild.get("id", ""))):
        logger.warning("Discord named no server in its answer")
        return _answer(tab, problem="failed")
    found = picks(guild, time.time())
    if not found:
        return _answer(tab, problem="noroles")
    return _answer(tab, server=_name(guild.get("name")) or str(guild["id"]), roles=found)
