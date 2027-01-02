"""The links that open a con's request, and how one gets back in (2026-12-28).

A con has no account and no password: a link opens its request, and later its
event, for whoever holds it. What keeps that from locking anyone out is the
email address. **The address says who the con is; a link is only a key it was
handed**, and any number of keys can be made:

* **Lost the link?** The con types its address and gets a new link by email.
  What is on file is a fingerprint of the address (``mark``: an HMAC with this
  instance's secret), so the address itself can still be deleted once the
  request is decided. The letter goes to the address that was typed.
* **The link got into wrong hands?** With a working link the con makes a new
  one (``reset``), and every older one stops.
* **The address is gone too?** The admin sends a new link to another address,
  which takes the old one's place.

**Only hashes are kept** of the keys, so a link cannot be read out of the
database, and a lost one is replaced, never repeated.

**A link someone asked for waits apart** (``waiting``) until it is first
opened. Anyone may type a con's address into the form: that must not push out
the links its team uses, and it cannot, because only the mailbox's owner can
open what was sent.

An application holds: ``links`` (hashes that work), ``waiting`` (hashes sent on
request, not opened yet), ``owner`` (the fingerprint). ``key_hash`` and
``more_keys`` are what the first version kept; they go on working.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Any, Dict, List, Optional

from app import auth

MAX_LINKS = 10
MAX_WAITING = 3
FIELDS = ("key_hash", "more_keys", "links", "waiting", "owner")


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def mark(address: str) -> str:
    """The fingerprint of an address. Nothing without the instance's secret,
    not even a test of a guess."""
    if not address:
        return ""
    return hmac.new(auth.instance_secret(), b"application-owner:" + address.strip().lower().encode(), hashlib.sha256).hexdigest()


def owner(item: Dict[str, Any]) -> str:
    """Whom a lost link goes to. Kept from the approval on, so a contact added
    later (applications.contact) does not take the event over."""
    return item.get("owner") or mark(item.get("email") or "")


def issue(item: Dict[str, Any], waiting: bool = False) -> str:
    """One more key, the others stay. Returned once and kept nowhere."""
    key = secrets.token_urlsafe(24)
    field, most = ("waiting", MAX_WAITING) if waiting else ("links", MAX_LINKS)
    item[field] = (list(item.get(field) or []) + [_hash(key)])[-most:]
    return key


def reset(item: Dict[str, Any]) -> str:
    """A new key, and every other one stops."""
    item.update(links=[], waiting=[])
    item.pop("key_hash", None)
    item.pop("more_keys", None)
    return issue(item)


def _in(hashed: str, known: List[str]) -> bool:
    return any([secrets.compare_digest(hashed, k) for k in known])


def opens(item: Dict[str, Any], key: Optional[str]) -> bool:
    """Whether the key opens this request. One that waited is a link like the
    others from now on: ``item`` changes, see ``first_use``."""
    if not key:
        return False
    hashed = _hash(key)
    if _in(hashed, [item.get("key_hash") or "", *(item.get("more_keys") or []), *(item.get("links") or [])]):
        return True
    return first_use(item, hashed)


def first_use(item: Dict[str, Any], hashed: str) -> bool:
    waiting = item.get("waiting") or []
    if not _in(hashed, waiting):
        return False
    item["waiting"] = [k for k in waiting if k != hashed]
    item["links"] = (list(item.get("links") or []) + [hashed])[-MAX_LINKS:]
    return True
