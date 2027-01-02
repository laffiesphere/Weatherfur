"""Discord: log in with Discord, and three webhooks (2026-12-22).

**Settings.** ``discord.env`` in the data directory (``EFW_DISCORD_ENV``
names another file), one ``NAME=value`` a line; a ``DISCORD_*`` variable in
the environment wins over the file. The file is read again when it changes.
Nothing set: no Discord button, no posts, the site works as before.

    DISCORD_CLIENT_ID, DISCORD_CLIENT_SECRET   the Discord application
    DISCORD_GUILD_ID                           the server whose roles count
    DISCORD_ROLE_FURCASTER, DISCORD_ROLE_ADMIN role ids
    DISCORD_WEBHOOK_WARNINGS                   furcaster warnings
    DISCORD_WEBHOOK_BROADCAST                  the site broadcast (visitors)
    DISCORD_WEBHOOK_LOGS                       errors and critical lines
    DISCORD_WEBHOOK_APPLICATIONS               new event applications
    DISCORD_LOG_LEVEL                          error (default) or critical
    DISCORD_CONNECT                            on: a con adds its own server from the
                                               form (app/signup/discord_connect.py)
    DISCORD_INSTANCE                           a name in every post's footer
                                               (default: the public address)

**Per event** (the admin's Discord section, kept in the admin database's
``meta`` as ``discord.events``): a con's own Discord server, its Furcaster
role and a warnings webhook in its own channel. A member with that role
logs in as a furcaster for that con only: the desk lists only the cons the
session allows, and the API refuses warnings for any other. The instance's
own server (``DISCORD_GUILD_ID``) and the password still give every con.
A con's warnings go to its own channel and to the instance's warnings
channel (the overview); a desk test only to the con's channel if it has one.
No bot is needed in a con's server: the member's own token reads their roles
in any server they are in.

**Logging in** is OAuth2 with the scopes ``identify`` and
``guilds.members.read``: Discord says who it is, and the member's roles in
the one server. No bot. The Furcaster role (or the Admin role) gives the
furcaster desk, the Admin role the admin. The admin stays where it was: only
from the home network (or the VPN) unless ``admin.lan_only`` is off, before
and after Discord. The session is the same signed cookie as a password
login, with the member's name in it, for at most ``auth.DISCORD_HOURS``. The
passwords keep working beside it. Discord's access token is revoked at once:
the site keeps nothing of the member's but the name in the cookie.

The way back from Discord is a cross-site navigation, which does not carry
SameSite=Strict cookies. So the login's own state cookie is Lax, and the
callback answers with a small page that moves on to the desk: that second
step is the site's own, and the session cookie goes with it.

**Webhooks.** Every post goes out from one thread, in order, so a slow
Discord never holds a request up. ``allowed_mentions`` is always empty: a
warning's text can never ping @everyone.

* Warnings: one message per warning, edited when it changes, ends or is
  withdrawn. Times are Discord timestamps, shown in each reader's own zone.
  The desk's test notification is posted too, marked as a test, so the test
  shows whether Discord gets it.
* Broadcast: a message for visitors is posted; a change edits it, a clear
  marks it cleared. Operator-only messages (a hub's) are not posted.
* Logs: ERROR and CRITICAL (``DISCORD_LOG_LEVEL=critical``: CRITICAL only).
  Collected for ``LOG_EVERY_S``, the same line bundled with a count; one
  line posted at most once an hour (``LOG_SAME_S``, its repeats counted into
  its next post); at most ``LOG_PER_HOUR`` posts an hour (the rest counted
  and said in the next post); secrets hidden as in the admin's log
  (app/logbuffer.redact).
"""

from __future__ import annotations

import html
import json
import re
import logging
import os
import queue
import secrets
import threading
import time
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlencode, urlsplit

import requests
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from app import assets, auth, config, content, logbuffer, ratelimit
from app.desk import permissions

logger = logging.getLogger(__name__)

API = "https://discord.com/api/v10"
AUTHORIZE = "https://discord.com/oauth2/authorize"
SCOPES = "identify guilds.members.read"
STATE_COOKIE = "fw_discord_state"
STATE_PATH = "/auth/discord"
STATE_S = 600
TIMEOUT_S = 10

KEYS = ("client_id", "client_secret", "guild_id", "role_furcaster", "role_admin",
        "webhook_warnings", "webhook_broadcast", "webhook_logs", "webhook_applications", "log_level", "instance", "connect")

#: Where a login goes once it is done.
HOME = {"furcaster": "/furcaster", "admin": "/admin"}

LOG_EVERY_S = 30.0
LOG_PER_HOUR = 10
LOG_SAME_S = 3600.0
#: Message ids kept per warning, newest last.
KEEP_IDS = 300
META_WARNINGS = "discord.warnings"
META_BROADCAST = "discord.broadcast"
META_EVENTS = "discord.events"

SNOWFLAKE = re.compile(r"^\d{15,22}$")
WEBHOOK = re.compile(r"^https://(?:ptb\.|canary\.)?discord(?:app)?\.com/api(?:/v\d+)?/webhooks/(\d{15,22})/([\w-]{20,100})$")

# ---------------------------------------------------------------- settings

_lock = threading.RLock()
_explicit: Optional[Dict[str, str]] = None
_file: Dict[str, Any] = {"path": None, "mtime": None, "values": {}}


def use(values: Optional[Dict[str, str]]) -> None:
    """Fixed settings instead of the file and the environment (tests); None
    goes back to them."""
    global _explicit
    with _lock:
        _explicit = dict(values) if values is not None else None
        _file.update(path=None, mtime=None, values={})


def env_path() -> Optional[Path]:
    if named := os.environ.get("EFW_DISCORD_ENV"):
        return Path(named)
    directory = config.data_dir()
    return directory / "discord.env" if directory else None


def _read_file(where: Path) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for line in where.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip().removeprefix("export ").strip()
        value = value.strip().strip('"').strip("'")
        if name.startswith("DISCORD_") and value and value != "...":
            out[name[len("DISCORD_"):].lower()] = value
    return out


def conf() -> Dict[str, str]:
    """Every setting, an empty string where none is set."""
    with _lock:
        if _explicit is not None:
            values = dict(_explicit)
        else:
            values = {}
            where = env_path()
            if where is not None:
                try:
                    mtime = where.stat().st_mtime
                except OSError:
                    mtime = None
                if mtime is None:
                    _file.update(path=str(where), mtime=None, values={})
                elif _file["path"] != str(where) or _file["mtime"] != mtime:
                    try:
                        _file.update(path=str(where), mtime=mtime, values=_read_file(where))
                    except (OSError, UnicodeError) as exc:
                        logger.warning("Could not read %s: %s", where, exc)
                values = dict(_file["values"])
            for key in KEYS:
                if env := os.environ.get(f"DISCORD_{key.upper()}"):
                    values[key] = env
    return {key: str(values.get(key, "") or "") for key in KEYS}


def login_available(role: str) -> bool:
    """A Discord login for ``role`` is set up: the application, the server and
    a role that gives it (the Admin role gives the furcaster desk too)."""
    c = conf()
    if not (c["client_id"] and c["client_secret"]):
        return False
    if role == "admin":
        return bool(c["guild_id"] and c["role_admin"])
    if c["guild_id"] and (c["role_furcaster"] or c["role_admin"] or any(r["can"] for r in permissions.table()["roles"])):
        return True
    return any(e.get("guild_id") and e.get("role_furcaster") for e in event_settings().values())


# ---------------------------------------------------------------- per event


def event_settings() -> Dict[str, Dict[str, str]]:
    """Each event's own Discord: ``{slug: {guild_id, role_furcaster,
    webhook_warnings}}``."""
    try:
        raw = content.get_meta(META_EVENTS)
        data = json.loads(raw) if raw else {}
    except Exception:  # noqa: BLE001 - no database: no event settings
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): {f: str(v.get(f, "") or "") for f in ("guild_id", "role_furcaster", "webhook_warnings")}
            for k, v in data.items() if isinstance(v, dict)}


def set_event(slug: str, guild_id: str, role_furcaster: str, webhook: Optional[str]) -> Dict[str, str]:
    """Save an event's Discord. ``webhook`` None keeps the one there, ""
    removes it. Raises ValueError with a sentence for the admin."""
    guild_id, role_furcaster = guild_id.strip(), role_furcaster.strip()
    for value, what in ((guild_id, "The server ID"), (role_furcaster, "The role ID")):
        if value and not SNOWFLAKE.match(value):
            raise ValueError(f"{what} is a long number: in Discord, right-click and Copy ID.")
    if bool(guild_id) != bool(role_furcaster):
        raise ValueError("A furcaster login needs both: the server ID and the role ID.")
    with _lock:
        all_events = event_settings()
        entry = all_events.get(slug, {"webhook_warnings": ""})
        if webhook is not None:
            webhook = webhook.strip()
            if webhook and not WEBHOOK.match(webhook):
                raise ValueError("That is not a Discord webhook address (https://discord.com/api/webhooks/...).")
            entry["webhook_warnings"] = webhook
        entry.update(guild_id=guild_id, role_furcaster=role_furcaster)
        if any(entry.values()):
            all_events[slug] = entry
        else:
            all_events.pop(slug, None)
        content.set_meta(META_EVENTS, json.dumps(all_events))
    logger.info("Discord settings for %s saved", slug)
    return entry


def forget_event(slug: str) -> None:
    """The event is gone: its server, role and webhook too."""
    with _lock:
        all_events = event_settings()
        if all_events.pop(slug, None) is not None:
            content.set_meta(META_EVENTS, json.dumps(all_events))


def webhook_hint(url: str) -> str:
    """A webhook address with its key cut short: enough to tell two apart."""
    found = WEBHOOK.match(url or "")
    return f"webhooks/{found.group(1)}/{found.group(2)[:4]}…" if found else ""


def instance_name() -> str:
    c = conf()
    if c["instance"]:
        return c["instance"]
    public = config.settings.site.public_url
    return urlsplit(public).netloc or public or config.settings.site.name


def public_base() -> str:
    return config.settings.site.public_url.rstrip("/")


# ---------------------------------------------------------------- logging in

router = APIRouter(prefix=STATE_PATH, include_in_schema=False)


def callback_url(request: Request) -> str:
    """Where Discord sends the member back: this very site, as the browser
    reached it (the public address through the tunnel, the home address over
    the VPN). Discord only accepts the addresses registered with the
    application, so nothing else can be slipped in here."""
    scheme = request.headers.get("x-forwarded-proto") or request.url.scheme
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return f"{scheme}://{host}{STATE_PATH}/callback"


def _page(title: str, text: str, link: str, link_text: str, move_on: bool = False, status: int = 200) -> HTMLResponse:
    refresh = f'<meta http-equiv="refresh" content="0;url={html.escape(link)}">' if move_on else ""
    body = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
{refresh}
<title>{html.escape(title)}</title>
<link rel="stylesheet" href="/theme.css">
<link rel="stylesheet" href="/press.css">
<link rel="stylesheet" href="/style.css">
</head>
<body>
<main style="max-width:32rem;margin:15vh auto;padding:0 1.25rem">
<h1>{html.escape(title)}</h1>
<p>{html.escape(text)}</p>
<p><a class="press is-primary" href="{html.escape(link)}">{html.escape(link_text)}</a></p>
</main>
</body>
</html>"""
    return HTMLResponse(assets.stamp(body), status_code=status, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


def _refuse(role: str, text: str, status: int = 403) -> HTMLResponse:
    return _page("Not logged in", text, HOME.get(role, "/"), "Back to the login", status=status)


def _reachable(request: Request, role: str) -> None:
    if not config.settings.admin.enabled or role not in auth.ROLES or not login_available(role):
        raise HTTPException(status_code=404, detail="Not found")
    if role == "admin" and not auth.admin_reachable(request):
        raise HTTPException(status_code=404, detail="Not found")


@router.get("/start")
def start(request: Request, role: str = "furcaster") -> RedirectResponse:
    _reachable(request, role)
    nonce = secrets.token_urlsafe(24)
    back = callback_url(request)
    state = auth.sign({"n": nonce, "r": role, "u": back, "e": int(time.time()) + STATE_S})
    query = urlencode({
        "client_id": conf()["client_id"],
        "response_type": "code",
        "redirect_uri": back,
        "scope": SCOPES,
        "state": nonce,
        "prompt": "none",
    })
    # Discord refuses any address not registered with the application
    # ("Invalid OAuth2 redirect_uri"): this line says which one to register.
    logger.info("Discord login for %s starts, back to %s", role, back)
    response = RedirectResponse(f"{AUTHORIZE}?{query}", status_code=303, headers={"Cache-Control": "no-store"})
    response.set_cookie(STATE_COOKIE, state, max_age=STATE_S, path=STATE_PATH, httponly=True,
                        samesite="lax", secure=auth._secure(request))  # noqa: SLF001
    return response


class LoginRefused(LookupError):
    """Discord did not let the login through: ``text`` is for the member."""

    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.text = text


def _exchange(code: str, redirect_uri: str) -> str:
    c = conf()
    answer = requests.post(
        f"{API}/oauth2/token",
        data={"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri},
        auth=(c["client_id"], c["client_secret"]),
        timeout=TIMEOUT_S,
    )
    if answer.status_code != 200:
        raise LoginRefused(f"Discord refused the login ({answer.status_code}).")
    token = answer.json().get("access_token")
    if not token:
        raise LoginRefused("Discord sent no access token.")
    return str(token)


def _member(token: str, guild_id: str) -> Optional[Dict[str, Any]]:
    """The member in a server, or None if they are not in it."""
    answer = requests.get(f"{API}/users/@me/guilds/{guild_id}/member",
                          headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT_S)
    if answer.status_code == 404:
        return None
    if answer.status_code != 200:
        raise LoginRefused(f"Discord would not say which roles you have ({answer.status_code}).")
    data = answer.json()
    return data if isinstance(data, dict) else None


def _revoke(token: str) -> None:
    c = conf()
    try:
        requests.post(f"{API}/oauth2/token/revoke", data={"token": token, "token_type_hint": "access_token"},
                      auth=(c["client_id"], c["client_secret"]), timeout=TIMEOUT_S)
    except requests.RequestException:
        pass


def member_name(member: Dict[str, Any]) -> str:
    user = member.get("user") or {}
    name = member.get("nick") or user.get("global_name") or user.get("username") or "Discord member"
    return " ".join(str(name).split())[:40]


@router.get("/callback")
def callback(request: Request, code: str = "", state: str = "", error: str = "") -> HTMLResponse:
    from app.signup import discord_connect  # noqa: PLC0415  (it imports this module)

    if state.startswith(discord_connect.MARK):
        return discord_connect.finish(request, code, state, error)
    kept = auth.unsign(request.cookies.get(STATE_COOKIE)) or {}
    role = kept.get("r") if kept.get("r") in auth.ROLES else "furcaster"
    _reachable(request, role)

    def done(page: HTMLResponse) -> HTMLResponse:
        page.delete_cookie(STATE_COOKIE, path=STATE_PATH)
        return page

    if error:
        return done(_refuse(role, "The login was cancelled in Discord."))
    if not kept or int(kept.get("e", 0)) < time.time() or not state or not secrets.compare_digest(str(kept.get("n", "")), state):
        return done(_refuse(role, "That login link is old or was opened in another browser. Try again.", 400))
    allowed, _remaining, retry = auth.login_limiter.check(f"discord:{ratelimit.client_key(request)}")
    if not allowed:
        return done(_refuse(role, f"Too many tries. Wait {retry // 60 + 1} minutes.", 429))
    try:
        token = _exchange(code, str(kept.get("u", "")))
        try:
            found = grants(token, role)
        finally:
            _revoke(token)
    except (requests.RequestException, LookupError, ValueError) as exc:
        logger.warning("Discord login failed: %s", exc)
        text = exc.text if isinstance(exc, LoginRefused) else "Discord could not be reached. Try again, or use the password."
        return done(_refuse(role, text, 502))
    wanted = "Admin" if role == "admin" else "Furcaster"
    if not found["member"]:
        return done(_refuse(role, "You are not in a Discord server this site uses."))
    name, user_id = found["name"], found["id"]
    if not found["roles"]:
        logger.warning("Discord login as %s refused for %s: no role for it", role, name)
        return done(_refuse(role, f"You are in the server, {name}, but you do not have the {wanted} role."))
    page = _page("Logged in", f"Hello {name}. Taking you on.", HOME[role], "Go on", move_on=True)
    auth.set_session(page, request, role, who={"name": name, "id": user_id, "events": found["events"], "roles": found["roles"]})
    if role == "furcaster":
        from app.desk import second  # noqa: PLC0415  (app.second imports this module)

        second.seen(user_id, name)
    through = getattr(request.state, "access_email", "")
    logger.info("Discord login as %s: %s (%s)%s", role, name,
                "every event" if found["events"] is None else ", ".join(found["events"]),
                f", through Cloudflare Access as {through}" if through else "")
    return done(page)


def grants(token: str, role: str) -> Dict[str, Any]:
    """What a member may do: ``events`` None (every event: the instance's
    own server and role), a list of event slugs (their cons' servers and
    roles), or an empty list (none by a con's role); ``roles`` its rows of the
    permission table (app/desk/permissions.py), none: no login; ``member`` whether they are in any
    server asked; ``name`` and ``id``. The admin only from the instance's
    own server. Each server is asked once."""
    c = conf()
    members: Dict[str, Optional[Dict[str, Any]]] = {}

    def member_of(guild_id: str) -> Optional[Dict[str, Any]]:
        if guild_id not in members:
            members[guild_id] = _member(token, guild_id)
        return members[guild_id]

    out: Dict[str, Any] = {"events": [], "roles": [], "member": False, "name": "", "id": ""}

    def note(member: Dict[str, Any], first: bool = False) -> None:
        out["member"] = True
        if first or not out["name"]:
            out["name"] = member_name(member)
            out["id"] = str((member.get("user") or {}).get("id", ""))

    if c["guild_id"]:
        member = member_of(c["guild_id"])
        if member is not None:
            note(member)
            held = permissions.held(member.get("roles") or [], c["role_furcaster"], c["role_admin"])
            if role == "admin":
                if "admin" in held:
                    out.update(events=None, roles=["admin"])
                return out
            out["roles"] = held
            if set(permissions.PER_EVENT) <= permissions.granted(held):
                out["events"] = None  # nothing a con's own role could add
                return out
    if role != "furcaster":
        return out
    for slug, entry in sorted(event_settings().items()):
        if not (entry.get("guild_id") and entry.get("role_furcaster")):
            continue
        member = member_of(entry["guild_id"])
        if member is None:
            continue
        if entry["role_furcaster"] in {str(r) for r in member.get("roles") or []}:
            note(member, first=not out["events"])
            out["events"].append(slug)
        else:
            note(member)
    if out["events"]:
        out["roles"].append("con")
    return out


# ---------------------------------------------------------------- posting


class _Poster:
    """One thread, one queue: posts go out in order, never in a request."""

    def __init__(self) -> None:
        self._queue: "queue.Queue[Callable[[], None]]" = queue.Queue(maxsize=500)
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    def add(self, job: Callable[[], None]) -> None:
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, name="discord-poster", daemon=True)
                self._thread.start()
        try:
            self._queue.put_nowait(job)
        except queue.Full:
            pass

    def _run(self) -> None:
        while True:
            job = self._queue.get()
            try:
                job()
            except Exception as exc:  # noqa: BLE001 - the thread must live on
                logger.warning("Discord post failed: %s", logbuffer.redact(str(exc)))

    def drain(self, timeout: float = 5.0) -> None:
        """Wait until everything queued is out (tests)."""
        end = time.monotonic() + timeout
        while not self._queue.empty() and time.monotonic() < end:
            time.sleep(0.02)
        time.sleep(0.05)


poster = _Poster()
#: Set by the tests: jobs run at once, in the caller.
run_now = False


def _queue(job: Callable[[], None]) -> None:
    if not run_now:
        poster.add(job)
        return
    try:
        job()
    except Exception as exc:  # noqa: BLE001 - as on the thread: a post never breaks a request
        logger.warning("Discord post failed: %s", logbuffer.redact(str(exc)))


def _send(method: str, url: str, payload: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """One call to a webhook, once more after a 429. The answer's JSON, or
    None (an edit or delete, or a message that is gone)."""
    body = dict(payload or {})
    if body:
        body["allowed_mentions"] = {"parse": []}
    for _attempt in range(2):
        answer = requests.request(method, url, json=body or None, timeout=TIMEOUT_S)
        if answer.status_code == 429:
            try:
                wait = float(answer.json().get("retry_after", 2))
            except ValueError:
                wait = 2.0
            time.sleep(min(wait, 15.0))
            continue
        if answer.status_code == 404:
            return None
        if answer.status_code >= 400:
            raise RuntimeError(f"Discord answered {answer.status_code} to a webhook {method}")
        try:
            return answer.json() if answer.content else None
        except ValueError:
            return None
    raise RuntimeError("Discord kept saying slow down")


def post(url: str, payload: Dict[str, Any]) -> Optional[str]:
    """A new message; its id."""
    answer = _send("POST", f"{url}?wait=true", payload)
    return str(answer.get("id")) if answer and answer.get("id") else None


def edit(url: str, message_id: str, payload: Dict[str, Any]) -> bool:
    """Change a message; False if it is gone."""
    return _send("PATCH", f"{url}/messages/{message_id}", payload) is not None


def _ts(iso: str, style: str = "f") -> str:
    try:
        moment = datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return iso
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return f"<t:{int(moment.timestamp())}:{style}>"


def _color(hex_colour: str) -> int:
    try:
        return int(hex_colour.lstrip("#"), 16)
    except ValueError:
        return 0x888888


GREY = 0x8a8f98


def _footer() -> Dict[str, str]:
    return {"text": instance_name()}


# ---------------------------------------------------------------- warnings


def _message_ids(key: str) -> "OrderedDict[str, str]":
    try:
        raw = content.get_meta(key)
        data = json.loads(raw) if raw else {}
    except Exception:  # noqa: BLE001
        data = {}
    return OrderedDict(data) if isinstance(data, dict) else OrderedDict()


def _keep_id(key: str, item_id: str, message_id: str) -> None:
    ids = _message_ids(key)
    ids[item_id] = message_id
    ids.move_to_end(item_id)
    while len(ids) > KEEP_IDS:
        ids.popitem(last=False)
    content.set_meta(key, json.dumps(ids))


def warning_message(item: Dict[str, Any], state: str = "") -> Dict[str, Any]:
    """The message for a warning. ``state``: "" (as it stands), ``ended`` or
    ``withdrawn``."""
    from app.cons import events  # noqa: PLC0415  (furcasters imports this module)
    from app.desk import furcasters  # noqa: PLC0415  (furcasters imports this module)

    level = furcasters.LEVELS.get(item.get("level", ""), {"label": item.get("level", ""), "color": "#888888"})
    kind = furcasters.KIND_LABELS.get(item.get("kind", "other"), "Something else")
    event = events.get(item.get("event", ""))
    event_name = event.name if event else item.get("event", "")
    page = f"{public_base()}/e/{item.get('event', '')}" if public_base() else ""
    title = f"{level['label']}: {item.get('title', '')}"
    lines = []
    if item.get("text"):
        lines.append(str(item["text"]))
    when = f"{_ts(item.get('start', ''))} to {_ts(item.get('end', ''), 't')}"
    colour = _color(level["color"])
    if item.get("test"):
        title = f"Test, please ignore: {item.get('title', '')}"
        colour = GREY
    if state == "ended":
        title = f"Ended: {item.get('title', '')}"
        colour = GREY
        when = f"Ended {_ts(item.get('end', ''), 'R')}"
    elif state == "withdrawn":
        title = f"Withdrawn: {item.get('title', '')}"
        colour = GREY
        lines = ["This warning was taken back."]
    embed: Dict[str, Any] = {
        "title": title[:256],
        "description": "\n".join(lines)[:2000],
        "color": colour,
        "fields": [
            {"name": "Event", "value": (f"[{event_name}]({page})" if page else event_name)[:1024] or "?", "inline": True},
            {"name": "What", "value": kind[:1024], "inline": True},
            {"name": "When", "value": when[:1024], "inline": False},
        ],
        "author": {"name": f"Furcaster {item.get('author', '')}"[:256]},
        "footer": _footer(),
    }
    if page:
        embed["url"] = page
    return {"embeds": [embed]}


def warning_targets(slug: str) -> List[Tuple[str, str]]:
    """Where an event's warnings go: ``(tag, url)``, the con's own channel
    ("e") and the instance's ("i")."""
    out = []
    own = event_settings().get(slug, {}).get("webhook_warnings", "")
    if own:
        out.append(("e", own))
    instance = conf()["webhook_warnings"]
    if instance and instance != own:
        out.append(("i", instance))
    return out


def _warning_job(item: Dict[str, Any], state: str) -> None:
    payload = warning_message(item, state)
    ids = _message_ids(META_WARNINGS)
    for tag, url in warning_targets(str(item.get("event", ""))):
        key = f"{item.get('id')}|{tag}"
        known = ids.get(key) or (ids.get(str(item.get("id"))) if tag == "i" else None)
        try:
            if known and edit(url, known, payload):
                continue
            if state == "withdrawn" and not known:
                continue
            new_id = post(url, payload)
        except (requests.RequestException, RuntimeError) as exc:
            logger.warning("Discord warning post failed: %s", logbuffer.redact(str(exc)))
            continue
        if new_id:
            _keep_id(META_WARNINGS, key, new_id)


def warning_changed(item: Dict[str, Any], state: str = "") -> None:
    """Post or edit the warning's message, in the background."""
    if not warning_targets(str(item.get("event", ""))):
        return
    _queue(lambda: _warning_job(dict(item), state))


def warning_test(item: Dict[str, Any]) -> Dict[str, str]:
    """The desk's test notification, posted while the desk waits: one line of
    its report. Only to the con's own channel if it has one."""
    targets = warning_targets(str(item.get("event", "")))
    if not targets:
        return {"state": "skipped", "why": "No Discord webhook for warnings is set up for this event."}
    tag, url = targets[0]
    where = "the con's warnings channel" if tag == "e" else "the warnings channel"
    try:
        new_id = post(url, warning_message(item))
    except (requests.RequestException, RuntimeError) as exc:
        logger.warning("Discord test post failed: %s", logbuffer.redact(str(exc)))
        return {"state": "failed", "why": "Discord did not take the post. The admin can see why in the log."}
    if new_id:
        _keep_id(META_WARNINGS, f"{item.get('id')}|{tag}", new_id)
    return {"state": "sent", "why": f"Posted in {where}, marked as a test."}


# ---------------------------------------------------------------- the broadcast

BROADCAST_COLOURS = {"info": 0x3b82f6, "maintenance": 0xf59e0b, "critical": 0xe5484d}
BROADCAST_LABELS = {"info": "Info", "maintenance": "Maintenance", "critical": "Critical"}


def broadcast_message(message: Dict[str, Any], cleared: bool = False) -> Dict[str, Any]:
    level = message.get("level", "info")
    title = f"{BROADCAST_LABELS.get(level, level)}: {message.get('title', '')}"
    lines = [str(message.get("text", ""))] if message.get("text") else []
    if message.get("start") and message.get("end"):
        lines.append(f"From {_ts(message['start'])} to {_ts(message['end'])}")
    elif message.get("end"):
        lines.append(f"Until {_ts(message['end'])}")
    if message.get("link"):
        lines.append(str(message["link"]))
    colour = BROADCAST_COLOURS.get(level, GREY)
    if cleared:
        title = f"Over: {message.get('title', '')}"
        colour = GREY
        lines = ["This message is no longer on the site."]
    embed = {"title": title[:256], "description": "\n".join(lines)[:2000], "color": colour, "footer": _footer()}
    if public_base():
        embed["url"] = public_base()
    return {"embeds": [embed]}


def _broadcast_job(message: Optional[Dict[str, Any]], cleared_one: Optional[Dict[str, Any]]) -> None:
    url = conf()["webhook_broadcast"]
    if not url:
        return
    try:
        kept = json.loads(content.get_meta(META_BROADCAST) or "{}")
    except (ValueError, TypeError):
        kept = {}
    known = kept.get("message_id") if isinstance(kept, dict) else None
    if message is None:
        if known and cleared_one is not None:
            edit(url, known, broadcast_message(cleared_one, cleared=True))
        content.set_meta(META_BROADCAST, "")
        return
    payload = broadcast_message(message)
    if known and edit(url, known, payload):
        return
    new_id = post(url, payload)
    if new_id:
        content.set_meta(META_BROADCAST, json.dumps({"message_id": new_id}))


def broadcast_changed(message: Optional[Dict[str, Any]], before: Optional[Dict[str, Any]] = None) -> None:
    """The site broadcast was saved (``message``) or cleared (None; ``before``
    is what was there). Only a message for visitors goes to Discord."""
    if not conf()["webhook_broadcast"]:
        return
    if message is not None and not message.get("visitors"):
        # Now for operators only: what Discord shows from before is over.
        if not (before and before.get("visitors")):
            return
        message = None
    _queue(lambda: _broadcast_job(message, before))


# ---------------------------------------------------------------- applications


def application_message(item: Dict[str, Any], what: str) -> Dict[str, Any]:
    """A con asking to be listed (app/signup/applications.py): never its email."""
    proof = item.get("proof") or {}
    proved = {"well-known": "the file on its website", "dns": "a DNS record"}.get(proof.get("method", ""), "")
    fields = [
        {"name": "When", "value": f"{item.get('start')} to {item.get('end')}", "inline": True},
        {"name": "Where", "value": (", ".join(p for p in (item.get("venue"), item.get("city")) if p) or "On the map")[:1024], "inline": True},
        {"name": "Website", "value": str(item.get("website", ""))[:1024] or "None", "inline": False},
        {"name": "Proof", "value": f"Yes, by {proved}" if proof.get("ok") else "Not yet" if item.get("website") else "No website", "inline": True},
        {"name": "Own Discord", "value": "Yes" if item.get("discord_guild") else "No", "inline": True},
    ]
    embed = {
        "title": f"{what}: {item.get('name', '')}"[:256],
        "description": (str(item.get("note", ""))[:600] or "No note.") + "\n\nDecide in the admin, under Applications.",
        "color": 0x2FA35A if proof.get("ok") else 0x3B82F6,
        "fields": fields,
        "footer": _footer(),
    }
    return {"embeds": [embed]}


def application_posted(item: Dict[str, Any], what: str) -> None:
    url = conf()["webhook_applications"]
    if not url:
        return
    payload = application_message(dict(item), what)
    _queue(lambda: post(url, payload))


# ---------------------------------------------------------------- the log

#: Loggers never sent: this module's own, and the HTTP library under it.
QUIET = ("app.discord", "urllib3", "requests")


class LogHandler(logging.Handler):
    """ERROR and up, bundled and posted (see the module's notes)."""

    def __init__(self) -> None:
        super().__init__(level=logging.ERROR)
        self._lock_lines = threading.Lock()
        self._lines: "OrderedDict[Tuple[str, str, str], Dict[str, Any]]" = OrderedDict()
        self._sent: List[float] = []
        self._held_back = 0
        #: When each line was last posted, and its repeats since.
        self._last: Dict[Tuple[str, str, str], float] = {}
        self._repeats: Dict[Tuple[str, str, str], int] = {}
        self._timer: Optional[threading.Timer] = None

    def emit(self, record: logging.LogRecord) -> None:
        if record.name.startswith(QUIET) or record.levelno < logging.ERROR:
            return
        try:
            c = conf()
            if not c["webhook_logs"]:
                return
            if c["log_level"].lower() == "critical" and record.levelno < logging.CRITICAL:
                return
            text = logbuffer.redact(record.getMessage())
            trace = ""
            if record.exc_info:
                trace = logbuffer.redact(logging.Formatter().formatException(record.exc_info))[-900:]
            key = (record.levelname, record.name, str(record.msg)[:200])
            with self._lock_lines:
                line = self._lines.get(key)
                if line is None:
                    self._lines[key] = {"key": key, "level": record.levelname, "logger": record.name, "text": text,
                                        "trace": trace, "count": 1, "first": record.created}
                else:
                    line["count"] += 1
                if self._timer is None:
                    self._timer = threading.Timer(LOG_EVERY_S, self.flush_now)
                    self._timer.daemon = True
                    self._timer.start()
        except Exception:  # noqa: BLE001 - logging must never raise
            pass

    def flush_now(self) -> None:
        with self._lock_lines:
            lines, self._lines = list(self._lines.values()), OrderedDict()
            self._timer = None
        if not lines:
            return
        _queue(lambda: self._post(lines))

    def _post(self, lines: List[Dict[str, Any]]) -> None:
        url = conf()["webhook_logs"]
        if not url:
            return
        now = time.time()
        fresh = []
        for line in lines:
            if now - self._last.get(line["key"], 0.0) < LOG_SAME_S:
                self._repeats[line["key"]] = self._repeats.get(line["key"], 0) + line["count"]
            else:
                line["count"] += self._repeats.pop(line["key"], 0)
                fresh.append(line)
        lines = fresh
        if not lines:
            return
        self._sent = [t for t in self._sent if now - t < 3600]
        room = LOG_PER_HOUR - len(self._sent)
        if room <= 0:
            self._held_back += sum(line["count"] for line in lines)
            return
        # One post, up to ten lines in it (Discord's limit of embeds).
        shown, rest = lines[:10], lines[10:]
        self._held_back += sum(line["count"] for line in rest)
        embeds = []
        for line in shown:
            description = line["text"][:1500]
            if line["trace"]:
                description += f"\n```\n{line['trace'].replace('```', "'''")}\n```"
            count = f" ×{line['count']}" if line["count"] > 1 else ""
            embeds.append({
                "title": f"{line['level']}{count}: {line['logger']}"[:256],
                "description": description[:4000],
                "color": 0x9b1c1c if line["level"] == "CRITICAL" else 0xe5484d,
                "footer": _footer(),
                "timestamp": datetime.fromtimestamp(line["first"], timezone.utc).isoformat(),
            })
        payload: Dict[str, Any] = {"embeds": embeds}
        if self._held_back:
            payload["content"] = f"{self._held_back} more error lines held back (at most {LOG_PER_HOUR} posts an hour). The admin's log has them all."
        post(url, payload)
        self._sent.append(now)
        self._held_back = 0
        for line in shown:
            self._last[line["key"]] = now
        if len(self._last) > 500:
            self._last = {k: t for k, t in self._last.items() if now - t < LOG_SAME_S}


log_handler = LogHandler()


def install() -> LogHandler:
    """The log handler on the root logger, once."""
    root = logging.getLogger()
    if log_handler not in root.handlers:
        root.addHandler(log_handler)
    return log_handler


# ---------------------------------------------------------------- the admin's section

admin_router = APIRouter(prefix="/admin/api/discord", include_in_schema=False)
_admin = auth.require("admin")
_names: Dict[str, Tuple[float, Dict[str, str]]] = {}
NAME_TTL_S = 600.0


def _no_store(payload: Any) -> JSONResponse:
    return JSONResponse(payload, headers={"Cache-Control": "no-store"})


def webhook_info(url: str) -> Dict[str, str]:
    """``{"state": "ok"|"gone"|"unknown", "name", "guild_id"}``: what Discord
    says about a webhook (its name, not its key), kept ten minutes."""
    if not url:
        return {"state": "", "name": "", "guild_id": ""}
    kept = _names.get(url)
    if kept and time.monotonic() - kept[0] < NAME_TTL_S:
        return kept[1]
    found = WEBHOOK.match(url)
    if not found:  # typed into the settings file: never asked anywhere else
        return {"state": "unknown", "name": "", "guild_id": ""}
    try:
        answer = requests.get(f"{API}/webhooks/{found.group(1)}/{found.group(2)}", timeout=TIMEOUT_S)
        if answer.status_code in (401, 404):
            info = {"state": "gone", "name": "", "guild_id": ""}
        else:
            data = answer.json() if answer.status_code == 200 else {}
            info = {"state": "ok" if data.get("id") else "unknown", "name": str(data.get("name", ""))[:80],
                    "guild_id": str(data.get("guild_id", ""))}
    except (requests.RequestException, ValueError):
        info = {"state": "unknown", "name": "", "guild_id": ""}
    _names[url] = (time.monotonic(), info)
    return info


def _hook(url: str) -> Dict[str, Any]:
    return {"set": bool(url), "hint": webhook_hint(url), **webhook_info(url)}


def admin_view(request: Request) -> Dict[str, Any]:
    from app.cons import events  # noqa: PLC0415

    c = conf()
    where = env_path()
    per_event = event_settings()
    now = datetime.now(timezone.utc)
    listed = []
    for event in sorted(events.local_catalogue(), key=lambda e: e.start):
        entry = per_event.get(event.slug, {})
        listed.append({
            "slug": event.slug, "name": event.name, "start": event.start.isoformat(),
            "over": event.end < now, "sample": bool(getattr(event, "sample", False)),
            "guild_id": entry.get("guild_id", ""), "role_furcaster": entry.get("role_furcaster", ""),
            "webhook": _hook(entry.get("webhook_warnings", "")),
        })
    public = public_base()
    redirects = [f"{public}{STATE_PATH}/callback"] if public else []
    here = callback_url(request)
    if here not in redirects:
        redirects.append(here)
    return {
        "file": str(where) if where else "",
        "file_found": bool(where and where.exists()),
        "app": {"client_id": c["client_id"], "client_secret": bool(c["client_secret"])},
        "server": {"guild_id": c["guild_id"], "role_furcaster": c["role_furcaster"], "role_admin": c["role_admin"]},
        "login": {"furcaster": login_available("furcaster"), "admin": login_available("admin")},
        "webhooks": {name: _hook(c[f"webhook_{name}"]) for name in ("warnings", "broadcast", "logs", "applications")},
        "log_level": (c["log_level"] or "error").lower(),
        "instance": instance_name(),
        "redirects": redirects,
        "session_hours": auth.DISCORD_HOURS,
        "events": listed,
        "permissions": {
            "labels": permissions.LABELS, "con_may": sorted(permissions.CON_MAY),
            "password": sorted(permissions.PASSWORD_MAY), **permissions.table(),
        },
    }


@admin_router.get("")
def admin_get(request: Request, _role: str = Depends(_admin)) -> JSONResponse:
    return _no_store(admin_view(request))


def _test_payload(what: str) -> Dict[str, Any]:
    return {"embeds": [{"title": "Test, please ignore", "color": GREY, "footer": _footer(),
                        "description": f"The admin is checking that {what} reach this channel. Nothing has happened."}]}


@admin_router.post("/test/{which}")
def admin_test(which: str, _role: str = Depends(_admin)) -> JSONResponse:
    what = {"warnings": "furcaster warnings", "broadcast": "broadcast messages", "logs": "error lines from the log",
            "applications": "event applications"}
    if which not in what:
        raise HTTPException(status_code=404, detail="Not found")
    url = conf()[f"webhook_{which}"]
    if not url:
        raise HTTPException(status_code=409, detail="No webhook for that is set up in the settings file.")
    try:
        post(url, _test_payload(what[which]))
    except (requests.RequestException, RuntimeError) as exc:
        raise HTTPException(status_code=502, detail=f"Discord did not take it: {logbuffer.redact(str(exc))}") from exc
    return _no_store({"sent": which})


class RoleIn(BaseModel):
    id: str = Field("", max_length=30)
    name: str = Field("", max_length=60)
    can: List[str] = []


class PermissionsIn(BaseModel):
    furcaster: List[str]
    con: List[str]
    roles: List[RoleIn] = []


@admin_router.put("/permissions")
def admin_permissions_put(body: PermissionsIn, request: Request, _role: str = Depends(_admin)) -> JSONResponse:
    c = conf()
    try:
        permissions.save(body.furcaster, body.con, [r.model_dump() for r in body.roles],
                         taken=(c["role_furcaster"], c["role_admin"]))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _no_store(admin_view(request))


class EventDiscordIn(BaseModel):
    guild_id: str = Field("", max_length=30)
    role_furcaster: str = Field("", max_length=30)
    #: None: keep the webhook there; "": remove it.
    webhook: Optional[str] = Field(None, max_length=300)


@admin_router.put("/events/{slug}")
def admin_event_put(slug: str, body: EventDiscordIn, request: Request, _role: str = Depends(_admin)) -> JSONResponse:
    from app.cons import events  # noqa: PLC0415

    if events.get(slug) is None:
        raise HTTPException(status_code=404, detail="No such event")
    try:
        entry = set_event(slug, body.guild_id, body.role_furcaster, body.webhook)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    note = ""
    if body.webhook:
        info = webhook_info(entry["webhook_warnings"])
        if info["state"] == "gone":
            note = "Saved, but Discord does not know that webhook: it may have been deleted."
        elif entry["guild_id"] and info["guild_id"] and info["guild_id"] != entry["guild_id"]:
            note = "Saved. Note: the webhook posts into another server than the one whose role logs in."
    view = admin_view(request)
    view["note"] = note
    return _no_store(view)


@admin_router.post("/events/{slug}/test")
def admin_event_test(slug: str, _role: str = Depends(_admin)) -> JSONResponse:
    url = event_settings().get(slug, {}).get("webhook_warnings", "")
    if not url:
        raise HTTPException(status_code=409, detail="This event has no webhook of its own.")
    try:
        post(url, _test_payload("this con's furcaster warnings"))
    except (requests.RequestException, RuntimeError) as exc:
        raise HTTPException(status_code=502, detail=f"Discord did not take it: {logbuffer.redact(str(exc))}") from exc
    return _no_store({"sent": slug})


@admin_router.post("/end-logins")
def admin_end_logins(_role: str = Depends(_admin)) -> JSONResponse:
    auth.end_discord_sessions()
    return _no_store({"ended": True})
