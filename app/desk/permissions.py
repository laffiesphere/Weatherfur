"""What each Discord role may change at the furcaster desk (2026-12-26).

A login says who someone is; this says what they may do. The admin sets it
with checkboxes (Discord section), kept in the admin database's ``meta`` as
``permissions``:

    furcaster   the instance's own Furcaster role
    con         a con's own Furcaster role: only ever for that con, so never
                more than ``CON_MAY``, whatever is stored
    roles       more roles of the instance's server, by id, each with a name

The Admin role may do everything, always, and so may whoever comes to the desk
from the admin (``auth.desk_from_admin``). The shared password may do what it
always could (``PASSWORD_MAY``): it does not say who is there, so nobody can
have a card of their own with it.

The session cookie holds which of these roles its member had when they logged
in, not what the roles may do. That is looked up on every request, so a box
unticked in the admin counts at once. A role given or taken away in Discord
counts from the next login (at most ``auth.DISCORD_HOURS`` later).

``require(request, "cards_all")`` in a route is the check; the pages use
``can`` in ``/furcaster/api/session`` only to hide what would be refused.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, Iterable, List, Optional, Set

from fastapi import HTTPException, Request

from app import auth, content

logger = logging.getLogger(__name__)

META = "permissions"

#: Every permission, as the admin's table names it.
LABELS: Dict[str, str] = {
    "advisories": "Post advisories",
    "forecasts": "Write forecasts",
    "contacts": "Be a contact for an event",
    "models": "Switch the forecast models",
    "card_own": "Edit their own profile",
    "cards_all": "Edit everyone's profile",
    "card_facts": "Name, degree, number, lead, add and remove profiles",
}
PASSWORD_MAY = frozenset({"advisories", "forecasts", "contacts", "models"})
CON_MAY = frozenset({"advisories", "forecasts", "contacts", "card_own"})
#: What is written for one con: a con's own role covers only its con.
PER_EVENT = ("advisories", "forecasts", "contacts")
#: Until the admin saves a choice.
DEFAULTS: Dict[str, List[str]] = {
    "furcaster": ["advisories", "forecasts", "contacts", "models", "card_own"],
    "con": ["advisories", "forecasts", "contacts"],
}
MOST_ROLES = 20
_SNOWFLAKE = re.compile(r"^\d{15,22}$")


def _known(keys: Any, within: Iterable[str] = LABELS) -> List[str]:
    keys = keys if isinstance(keys, list) else []
    return [key for key in LABELS if key in keys and key in within]


def table() -> Dict[str, Any]:
    """``{"furcaster": [...], "con": [...], "roles": [{"id", "name", "can"}]}``."""
    try:
        raw = content.get_meta(META)
        data = json.loads(raw) if raw else {}
    except ValueError:
        logger.error("The stored permissions cannot be read: the defaults count")
        data = {}
    if not isinstance(data, dict):
        data = {}
    return {
        "furcaster": _known(data.get("furcaster", DEFAULTS["furcaster"])),
        "con": _known(data.get("con", DEFAULTS["con"]), CON_MAY),
        "roles": [
            {"id": str(r["id"]), "name": str(r.get("name", "")), "can": _known(r.get("can"))}
            for r in data.get("roles") or []
            if isinstance(r, dict) and r.get("id")
        ],
    }


def save(furcaster: List[str], con: List[str], roles: List[Dict[str, Any]], taken: Iterable[str] = ()) -> None:
    """Raises ValueError with a sentence for the admin. ``taken``: the role
    ids that have a row of their own already."""
    seen = {t for t in taken if t}
    kept = []
    for role in roles:
        role_id, name = str(role.get("id", "")).strip(), " ".join(str(role.get("name", "")).split())[:40]
        if not _SNOWFLAKE.match(role_id):
            raise ValueError("The role ID is a long number: in Discord, right-click the role and Copy Role ID.")
        if role_id in seen:
            raise ValueError(f"The role {name or role_id} is in the table twice.")
        seen.add(role_id)
        kept.append({"id": role_id, "name": name or role_id, "can": _known(role.get("can"))})
    if len(kept) > MOST_ROLES:
        raise ValueError(f"At most {MOST_ROLES} more roles.")
    content.set_meta(META, json.dumps({"furcaster": _known(furcaster), "con": _known(con, CON_MAY), "roles": kept}))
    logger.info("Desk permissions saved")


def held(member_roles: Iterable[str], role_furcaster: str, role_admin: str) -> List[str]:
    """Which rows of the table a member of the instance's own server is in:
    ``admin``, ``furcaster`` and ids of further roles that may do anything."""
    have = {str(r) for r in member_roles}
    out = []
    if role_admin and role_admin in have:
        out.append("admin")
    if role_furcaster and role_furcaster in have:
        out.append("furcaster")
    out.extend(r["id"] for r in table()["roles"] if r["can"] and r["id"] in have)
    return out


def granted(roles: Iterable[str]) -> Set[str]:
    """What these rows may do together."""
    rows = table()
    by_id = {r["id"]: r["can"] for r in rows["roles"]}
    out: Set[str] = set()
    for role in roles:
        if role == "admin":
            return set(LABELS)
        out.update(rows[role] if role in ("furcaster", "con") else by_id.get(role, []))
    return out


def session(request: Request) -> Dict[str, Any]:
    """The desk login of this request, or an empty dict."""
    return auth.session_info(request.cookies.get(auth.COOKIES["furcaster"])) or {}


def of(request: Request) -> Set[str]:
    """What this request's desk login may do."""
    info = session(request)
    if not info:
        return set()
    if info["via"] == "password":
        return set(PASSWORD_MAY)
    return granted(info["roles"])


def events_for(request: Request, key: str) -> Optional[List[str]]:
    """The events this login may use ``key`` (one of ``PER_EVENT``) for: None
    for every one, because a role of the instance's own server gives it, else
    the cons whose own role it has."""
    info = session(request)
    if not info or info["events"] is None or key in granted(r for r in info["roles"] if r != "con"):
        return None
    return info["events"]


def require(request: Request, key: str) -> None:
    if key not in of(request):
        raise HTTPException(status_code=403, detail="Your role may not change this. The admin decides which role may.")
