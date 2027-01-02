"""The admin from outside, behind Cloudflare Access (2026-12-22).

The admin answers only straight from the home network (app/auth.py,
``from_home``). An admin who is not at home reaches it at its own address
(``admin.access_host``, e.g. ``admin.weatherfur.org``), which goes through
the Cloudflare tunnel to this site and is guarded by a Cloudflare Access
application: before any request gets here, Cloudflare has asked who it is
(a code sent to an email on the application's list) and adds a signed token
saying so, the header ``Cf-Access-Jwt-Assertion``.

This module checks that token, and only on that one address:

* signed with RS256 by one of the team's keys, read from
  ``https://<team>/cdn-cgi/access/certs`` (kept an hour; a key not known is
  looked up again, at most once a minute);
* ``aud`` holds the application's audience tag (``admin.access_aud``), so a
  token for another Access application of the same team does not count;
* ``iss`` is the team (``https://<team>``), and it has not expired.

A good token makes the request count as "the admin may be reached"
(``auth.admin_reachable``), nothing more: the admin's own login (password
or the Discord Admin role) still comes after. The first password is still
set from the home network only, and a hub's Broadcast section still answers
only from home. Verified events (app/hub/verify.py) open here too since
2026-12-28.

The RSA check is written out here (PKCS#1 v1.5 with SHA-256, the whole
padded block compared), so the image needs no crypto library.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import threading
import time
from typing import Any, Dict, Optional, Tuple

import requests
from fastapi import Request

from app.config import settings

logger = logging.getLogger(__name__)

HEADER = "cf-access-jwt-assertion"
KEYS_TTL_S = 3600.0
KEYS_RETRY_S = 60.0
LEEWAY_S = 60
#: DER prefix of a SHA-256 DigestInfo (RFC 8017, 9.2 note 1).
SHA256_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")

_lock = threading.Lock()
_keys: Dict[str, Any] = {"team": "", "at": 0.0, "tried": 0.0, "keys": {}}


def _b64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _int(text: str) -> int:
    return int.from_bytes(_b64(text), "big")


def configured() -> bool:
    a = settings.admin
    return bool(a.access_host and a.access_team and a.access_aud)


def _team() -> str:
    team = settings.admin.access_team.strip().lower()
    return team.removeprefix("https://").rstrip("/")


def fetch_keys(team: str) -> Dict[str, Tuple[int, int]]:
    """The team's signing keys: ``{kid: (n, e)}``."""
    answer = requests.get(f"https://{team}/cdn-cgi/access/certs", timeout=10)
    answer.raise_for_status()
    out = {}
    for key in answer.json().get("keys") or []:
        if key.get("kty") == "RSA" and key.get("kid") and key.get("n") and key.get("e"):
            out[str(key["kid"])] = (_int(key["n"]), _int(key["e"]))
    return out


def _key(kid: str) -> Optional[Tuple[int, int]]:
    team = _team()
    now = time.monotonic()
    with _lock:
        fresh = _keys["team"] == team and now - _keys["at"] < KEYS_TTL_S
        known = _keys["keys"].get(kid) if _keys["team"] == team else None
        if known and fresh:
            return known
        if now - _keys["tried"] < KEYS_RETRY_S and _keys["team"] == team:
            return known
        _keys["tried"] = now
    try:
        found = fetch_keys(team)
    except (requests.RequestException, ValueError) as exc:
        logger.warning("Cloudflare Access keys could not be read: %s", exc.__class__.__name__)
        return known
    with _lock:
        _keys.update(team=team, at=now, keys=found)
    return found.get(kid)


def rsa_sha256_ok(message: bytes, signature: bytes, n: int, e: int) -> bool:
    """RSASSA-PKCS1-v1_5 with SHA-256."""
    size = (n.bit_length() + 7) // 8
    if len(signature) != size or size < 256:  # 2048 bits at least
        return False
    s = int.from_bytes(signature, "big")
    if s >= n:
        return False
    block = pow(s, e, n).to_bytes(size, "big")
    digest = SHA256_PREFIX + hashlib.sha256(message).digest()
    expected = b"\x00\x01" + b"\xff" * (size - len(digest) - 3) + b"\x00" + digest
    return hmac.compare_digest(block, expected)


def verify(token: Optional[str], now: Optional[float] = None) -> Optional[Dict[str, Any]]:
    """The token's claims if Cloudflare Access issued it for this
    application and it is still good; else None."""
    if not token or not configured() or token.count(".") != 2 or len(token) > 8192:
        return None
    head_b64, body_b64, sig_b64 = token.split(".")
    try:
        head = json.loads(_b64(head_b64))
        claims = json.loads(_b64(body_b64))
        signature = _b64(sig_b64)
    except (ValueError, TypeError):
        return None
    if not isinstance(head, dict) or not isinstance(claims, dict) or head.get("alg") != "RS256":
        return None
    key = _key(str(head.get("kid", "")))
    if key is None or not rsa_sha256_ok(f"{head_b64}.{body_b64}".encode("ascii"), signature, *key):
        return None
    now = now or time.time()
    aud = claims.get("aud")
    auds = aud if isinstance(aud, list) else [aud]
    if settings.admin.access_aud not in auds:
        return None
    if claims.get("iss") != f"https://{_team()}":
        return None
    try:
        if float(claims.get("exp", 0)) < now - LEEWAY_S or float(claims.get("nbf", 0)) > now + LEEWAY_S:
            return None
    except (TypeError, ValueError):
        return None
    return claims


def host(request: Request) -> str:
    return (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").split(":")[0].lower()


def admin_through_access(request: Request) -> bool:
    """The request came to the admin's own address, through Cloudflare
    Access, with a token Access signed for the admin application."""
    if not configured() or host(request) != settings.admin.access_host.lower():
        return False
    claims = verify(request.headers.get(HEADER))
    if claims is None:
        return False
    request.state.access_email = str(claims.get("email", ""))
    return True
