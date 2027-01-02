"""Logins for the admin and the furcasters (2026-11-21).

Two roles, one password each per instance: no personal accounts (decision 6
in docs/ARCHITECTURE.md). Since 2026-12-22 also a Discord login
(app/discord.py): a role in the instance's Discord server gives the same
session, with the member's name in it, for at most ``DISCORD_HOURS``; the
passwords stay beside it. Whoever is logged in to the admin gets the desk
without a second login (``desk_from_admin``, 2026-12-26), never the other way
round. The admin runs the instance from the home network;
the furcasters, the con's weather volunteers, post warnings from their phones
at the venue, so their page is reachable wherever the site is.

``auth.json`` in the data directory holds, per role, the password as a scrypt
hash (never the password) and a session version; plus one random secret that
signs the session cookies. Setting a new password changes the version, which
logs out everyone who was logged in with the old one. The file is written
with mode 0600.

A session is a cookie, ``<payload>.<signature>``: the role, when it ends and
the version, signed with HMAC-SHA256. HttpOnly, SameSite=Strict, Secure on
HTTPS. Anything that changes data also needs the header ``X-FW-Request: 1``:
a page on another site cannot send that without a CORS preflight, which this
site only answers for GET.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import logging
import os
import secrets
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

from fastapi import HTTPException, Request, Response

from app import config, ratelimit
from app.config import settings

logger = logging.getLogger(__name__)

ROLES = ("admin", "furcaster")
COOKIES = {"admin": "fw_admin", "furcaster": "fw_furcaster"}
#: Where each cookie is sent: only to its own pages and their API.
COOKIE_PATHS = {"admin": "/admin", "furcaster": "/furcaster"}
MIN_LENGTH = 10

#: scrypt at the strength OWASP names as the minimum: 16 MiB of memory a try.
_N, _R, _P, _LEN = 2**14, 8, 1, 32

#: Eight tries per ten minutes per address and role, then a wait.
login_limiter = ratelimit.SlidingWindowLimiter(limit=8, window=600)

_lock = threading.RLock()
_explicit: Optional[Path] = None


# ---------------------------------------------------------------- the file


def path() -> Path:
    """EFW_AUTH; else auth.json in the data directory (or data/ beside the
    code outside a container)."""
    if _explicit is not None:
        return _explicit
    if named := os.environ.get("EFW_AUTH"):
        return Path(named)
    directory = config.data_dir() or (config.ROOT / "data")
    return directory / "auth.json"


def use(location: Optional[Path]) -> None:
    """Point at another file (tests)."""
    global _explicit
    with _lock:
        _explicit = Path(location) if location else None


def _load() -> Dict[str, Any]:
    try:
        data = json.loads(path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        logger.error("Could not read %s: %s", path(), exc)
        return {}


def _save(data: Dict[str, Any]) -> None:
    target = path()
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=target.parent, prefix=".auth-", suffix=".json")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(data, out, indent=2)
        os.chmod(temp, 0o600)
        os.replace(temp, target)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


# ---------------------------------------------------------------- passwords


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=_N, r=_R, p=_P, dklen=_LEN)
    return f"scrypt${_N}${_R}${_P}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = _unb64(digest)
        given = hashlib.scrypt(
            password.encode("utf-8"), salt=_unb64(salt), n=int(n), r=int(r), p=int(p), dklen=len(expected)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(given, expected)


def has_password(role: str) -> bool:
    with _lock:
        return bool((_load().get(role) or {}).get("hash"))


def set_password(role: str, password: str) -> None:
    """A new password for ``role``; everyone logged in as it is logged out."""
    if role not in ROLES:
        raise ValueError(f"no such role: {role}")
    if len(password) < MIN_LENGTH:
        raise ValueError(f"at least {MIN_LENGTH} characters")
    with _lock:
        data = _load()
        data.setdefault("secret", _b64(secrets.token_bytes(32)))
        data[role] = {"hash": hash_password(password), "version": secrets.token_hex(8), "set_at": int(time.time())}
        _save(data)
    logger.info("New %s password set", role)


def clear_password(role: str) -> None:
    """No password: nobody can log in as ``role`` until one is set."""
    with _lock:
        data = _load()
        if data.pop(role, None) is not None:
            _save(data)


def check_password(role: str, password: str) -> bool:
    with _lock:
        entry = _load().get(role) or {}
    stored = entry.get("hash")
    return bool(stored) and verify_password(password, stored)


def status() -> Dict[str, Any]:
    """Which roles have a password, and since when (no hashes)."""
    with _lock:
        data = _load()
    return {role: {"set": bool((data.get(role) or {}).get("hash")), "set_at": (data.get(role) or {}).get("set_at")} for role in ROLES}


# ---------------------------------------------------------------- sessions


def _secret() -> bytes:
    with _lock:
        data = _load()
        if not data.get("secret"):
            data["secret"] = _b64(secrets.token_bytes(32))
            _save(data)
        return _unb64(data["secret"])


def instance_secret() -> bytes:
    """The secret of this instance, for what is worked out from it (app/desk/second.py)."""
    return _secret()


def _hours(role: str) -> int:
    return max(1, settings.admin.admin_hours if role == "admin" else settings.admin.furcaster_hours)


def sign(data: Dict[str, Any]) -> str:
    """``data`` as ``<payload>.<signature>``, signed with this instance's secret."""
    payload = _b64(json.dumps(data, separators=(",", ":")).encode("utf-8"))
    signature = _b64(hmac.new(_secret(), payload.encode("ascii"), hashlib.sha256).digest())
    return f"{payload}.{signature}"


def unsign(token: Optional[str]) -> Optional[Dict[str, Any]]:
    """What ``sign`` put in, or None if the signature does not match."""
    if not token or "." not in token:
        return None
    payload, signature = token.rsplit(".", 1)
    expected = _b64(hmac.new(_secret(), payload.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        data = json.loads(_unb64(payload))
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None


#: A Discord login lasts at most this long, whatever the role's hours: a role
#: taken away in Discord is then gone from the site by the next day. Logging
#: in again is one click (2026-12-22).
DISCORD_HOURS = 12


def discord_version() -> str:
    """Changes when every Discord login is to end (``end_discord_sessions``)."""
    with _lock:
        return str((_load().get("discord") or {}).get("version", ""))


def end_discord_sessions() -> None:
    with _lock:
        data = _load()
        data["discord"] = {"version": secrets.token_hex(8), "set_at": int(time.time())}
        _save(data)
    logger.info("Every Discord login ended")


def issue(role: str, now: Optional[float] = None, who: Optional[Dict[str, Any]] = None) -> Tuple[str, int]:
    """A signed session for ``role``, and how many seconds it lasts. ``who``
    (a Discord login): ``{"name", "id", "events"}``, kept in the session and
    tied to the Discord version instead of the password's; ``events`` None
    for every event, else the slugs it may post for. ``roles``: which rows of
    the permission table (app/desk/permissions.py) it was in at the login."""
    lasts = _hours(role) * 3600
    if who:
        lasts = min(lasts, DISCORD_HOURS * 3600)
        data = {"r": role, "e": int((now or time.time()) + lasts), "v": discord_version(), "s": "discord",
                "n": str(who.get("name", ""))[:40], "d": str(who.get("id", ""))[:24],
                "ro": [str(r)[:24] for r in who.get("roles") or []]}
        if who.get("events") is not None:
            data["ev"] = [str(slug)[:80] for slug in who["events"]][:50]
    else:
        with _lock:
            version = (_load().get(role) or {}).get("version", "")
        data = {"r": role, "e": int((now or time.time()) + lasts), "v": version}
    return sign(data), lasts


def desk_from_admin(token: Optional[str], now: Optional[float] = None) -> Optional[Tuple[str, int]]:
    """A desk session for whoever holds this good admin session, and how many
    seconds it lasts; None if it is not one. It ends when the admin session
    does, and with whatever ends that one early: a new admin password, or
    ending the Discord logins. It is good for the desk only."""
    info = session_info(token, now)
    if info is None or info["role"] != "admin":
        return None
    admin = unsign(token) or {}
    data = {"r": "furcaster", "e": admin["e"], "v": admin["v"], "s": "admin"}
    if info["via"] == "discord":
        data.update(s="discord", n=info["name"], d=info["id"], ro=["admin"], a=1)
    return sign(data), int(admin["e"] - (now or time.time()))


def session_info(token: Optional[str], now: Optional[float] = None) -> Optional[Dict[str, Any]]:
    """``{"role", "via", "name", "events"}`` for a good session cookie
    (``events`` None: every event), or None:
    unsigned, expired, or issued before the role's password last changed (a
    password login) or before Discord logins were ended or switched off (a
    Discord login). ``via`` "admin": a desk session that came from an admin
    password login (``desk_from_admin``), tied to the admin's password.
    ``from_admin``: any desk session that came from the admin, which needs no
    second factor (app/desk/second.py)."""
    data = unsign(token)
    if data is None:
        return None
    role = data.get("r")
    if role not in ROLES or int(data.get("e", 0)) < (now or time.time()):
        return None
    if data.get("s") == "discord":
        from app import discord  # noqa: PLC0415  (app.discord imports this module)

        if not discord.login_available(role) or data.get("v") != discord_version():
            return None
        events = data.get("ev")
        # A login from before the permission table: the row it would be in.
        roles = data["ro"] if isinstance(data.get("ro"), list) else ["con" if isinstance(events, list) else "furcaster"]
        return {"role": role, "via": "discord", "name": str(data.get("n", "")),
                "events": [str(e) for e in events] if isinstance(events, list) else None,
                "id": str(data.get("d", "")), "roles": [str(r) for r in roles],
                "from_admin": role == "furcaster" and data.get("a") == 1}
    from_admin = role == "furcaster" and data.get("s") == "admin"
    with _lock:
        entry = _load().get("admin" if from_admin else role) or {}
    if not entry.get("hash") or data.get("v") != entry.get("version"):
        return None
    if from_admin:
        return {"role": role, "via": "admin", "name": "", "events": None, "id": "", "roles": ["admin"],
                "from_admin": True}
    return {"role": role, "via": "password", "name": "", "events": None}


def session_role(token: Optional[str], now: Optional[float] = None) -> Optional[str]:
    """The role a session cookie is good for, or None (``session_info``)."""
    info = session_info(token, now)
    return info["role"] if info else None


# ---------------------------------------------------------------- requests


#: Headers a proxy in front adds. Any of them means "not straight from the
#: home network", whatever the address the request arrives from: through the
#: Cloudflare tunnel every request comes from the machine itself.
PROXY_HEADERS = ("cf-connecting-ip", "cf-ray", "x-forwarded-for", "x-real-ip", "forwarded")


def from_home(request: Request) -> bool:
    """A request straight from the home network: a private or loopback
    address, and nothing in front of it."""
    if any(name in request.headers for name in PROXY_HEADERS):
        return False
    host = request.client.host if request.client else ""
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return host == "testclient"  # Starlette's test client
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return address.is_private or address.is_loopback


def admin_reachable(request: Request) -> bool:
    """From home; or through Cloudflare Access on the admin's own address
    (app/access.py); or anywhere if ``lan_only`` is off."""
    if not settings.admin.enabled:
        return False
    if from_home(request) or not settings.admin.lan_only:
        return True
    from app import access  # noqa: PLC0415

    return access.admin_through_access(request)


def _secure(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "") == "https"


def set_session(response: Response, request: Request, role: str, who: Optional[Dict[str, Any]] = None) -> None:
    _set_cookie(response, request, role, *issue(role, who=who))


def set_desk_from_admin(response: Response, request: Request) -> bool:
    """The desk's cookie from this request's admin session, if it has one."""
    made = desk_from_admin(request.cookies.get(COOKIES["admin"]))
    if made is not None:
        _set_cookie(response, request, "furcaster", *made)
    return made is not None


def _set_cookie(response: Response, request: Request, role: str, token: str, lasts: int) -> None:
    response.set_cookie(
        COOKIES[role],
        token,
        max_age=lasts,
        path=COOKIE_PATHS[role],
        httponly=True,
        samesite="strict",
        secure=_secure(request),
    )


def end_session(response: Response, role: str) -> None:
    response.delete_cookie(COOKIES[role], path=COOKIE_PATHS[role], httponly=True, samesite="strict")


def _same_origin(request: Request) -> bool:
    """A write must carry our own header, and an Origin (if the browser
    sends one) of this very site."""
    if request.headers.get("x-fw-request") != "1":
        return False
    origin = request.headers.get("origin")
    if not origin:
        return True
    host = request.headers.get("x-forwarded-host") or request.headers.get("host", "")
    return origin.split("://", 1)[-1].rstrip("/") == host


def require(role: str) -> Callable[[Request], str]:
    """A FastAPI dependency: the request is logged in as ``role``. The admin
    handles furcaster warnings through its own API, so each role has its own
    cookie on its own path. Writes also need ``_same_origin``."""

    def dependency(request: Request) -> str:
        if not settings.admin.enabled:
            raise HTTPException(status_code=404, detail="Not found")
        if role == "admin" and not admin_reachable(request):
            raise HTTPException(status_code=404, detail="Not found")
        found = session_role(request.cookies.get(COOKIES[role]))
        if found != role:
            raise HTTPException(status_code=401, detail="Log in first")
        if request.method not in ("GET", "HEAD") and not _same_origin(request):
            raise HTTPException(status_code=403, detail="Send writes from this site's own page")
        return found

    return dependency


def try_login(request: Request, role: str, password: str) -> bool:
    """Check a password, within the login rate limit. Raises 429 when the
    address has tried too often."""
    allowed, _remaining, retry = login_limiter.check(f"{role}:{ratelimit.client_key(request)}")
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Too many tries. Wait {retry // 60 + 1} minutes.",
            headers={"Retry-After": str(retry)},
        )
    ok = check_password(role, password)
    if not ok:
        logger.warning("Failed %s login from %s", role, ratelimit.anonymised(ratelimit.client_key(request)))
    return ok
