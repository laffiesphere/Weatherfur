"""The keys themselves (ADR 0004).

A token is ``wf_`` and 32 random bytes as URL-safe text. The server keeps its
SHA-256 and never the token, so a lost token is replaced, not read again, and
a stolen database gives no working key. A token is a long random secret and
not a password: a fast hash is right, nothing to stretch.

A look-up goes through a short cache, because every weather request with a
token asks. Changing a token in this process clears it, so a stopped token
stops at once here; a second server process sees the change after ``CACHE_S``.
"""

from __future__ import annotations

import hashlib
import logging
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from app import content
from app.config import settings
from app.signup import vault

logger = logging.getLogger(__name__)

PREFIX = "wf_"
ACTIVE, STOPPED = "active", "stopped"
#: Seconds a known token is trusted without a look into the database.
CACHE_S = 30.0
#: The cache never holds more than this many tokens; past it, it starts over.
CACHE_MAX = 1024

_lock = threading.Lock()
_cache: Dict[str, Tuple[float, "Token"]] = {}


@dataclass(frozen=True)
class Token:
    id: str
    name: str
    status: str
    limit: int  # requests a day, the token's own or the default

    @property
    def active(self) -> bool:
        return self.status == ACTIVE


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def default_limit() -> int:
    return int(settings.api.token_daily_limit)


def _from_row(row: Dict[str, Any]) -> Token:
    own = row.get("day_limit")
    return Token(row["id"], row["name"], row["status"], int(own) if own else default_limit())


def forget() -> None:
    """Drop what the cache knows. Called by every change, and by the tests."""
    with _lock:
        _cache.clear()


def find(token: str) -> Optional[Token]:
    """The token for what a caller sent, or None when it is unknown. A stopped
    token is found (``active`` is False), so the caller can say why."""
    if not token.startswith(PREFIX) or len(token) > 200:
        return None
    key = hash_token(token)
    now = time.monotonic()
    with _lock:
        hit = _cache.get(key)
        if hit and hit[0] > now:
            return hit[1]
    try:
        row = content.token_by_hash(key)
    except content.ContentError as exc:
        # The database cannot be read: no token can be proven, so no token
        # gets the higher limit. The caller meets a 401, not a silent downgrade.
        logger.error("API tokens unreadable: %s", exc)
        return None
    if row is None:
        return None
    found = _from_row(row)
    with _lock:
        if len(_cache) >= CACHE_MAX:
            _cache.clear()
        _cache[key] = (now + CACHE_S, found)
    return found


def _new_secret() -> str:
    return PREFIX + secrets.token_urlsafe(32)


def create(name: str, purpose: str = "", contact: str = "", limit: Optional[int] = None, note: str = "") -> Tuple[str, str]:
    """Make a token. Returns (id, token): the token is shown once and is not
    kept; the email is sealed before it is written."""
    token = _new_secret()
    token_id = secrets.token_hex(4)
    content.put_token(
        {
            "id": token_id,
            "hash": hash_token(token),
            "name": name.strip()[:80] or "Unnamed",
            "purpose": purpose.strip()[:400],
            "contact": vault.seal(contact.strip()[:200]),
            "day_limit": limit,
            "note": note[:200],
        }
    )
    forget()
    logger.info("API token %s made for %r", token_id, name.strip()[:80])
    return token_id, token


def replace(token_id: str) -> Optional[str]:
    """A new token for the same owner, with the same counts. The old one stops
    at once: its hash is gone."""
    token = _new_secret()
    if not content.update_token(token_id, hash=hash_token(token)):
        return None
    forget()
    logger.info("API token %s replaced", token_id)
    return token


def set_status(token_id: str, status: str) -> bool:
    if status not in (ACTIVE, STOPPED):
        raise ValueError("status is active or stopped")
    changed = content.update_token(token_id, status=status)
    forget()
    return changed


def delete(token_id: str) -> bool:
    """A stopped token goes for good, with its counts and its owner's email."""
    gone = content.delete_token(token_id)
    forget()
    return gone


def set_limit(token_id: str, limit: Optional[int]) -> bool:
    """A limit of its own, or None for the default again."""
    if limit is not None and limit < 1:
        raise ValueError("the limit is at least 1; stop the token to block it")
    changed = content.update_token(token_id, day_limit=limit)
    forget()
    return changed


def owner_contact(row: Dict[str, Any]) -> str:
    """The owner's address, for the admin only."""
    return vault.unseal(row.get("contact"))


def rows() -> List[Dict[str, Any]]:
    return content.token_rows()
