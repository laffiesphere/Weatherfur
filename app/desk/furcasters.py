"""Warnings from the furcasters, the con's weather volunteers (2026-11-21).

A furcaster on site sees what a model does not: the storm cell building over
the river, the square in full sun with no shade. They post it here, for one
event and a stretch of time, and it shows wherever that event's weather does:
its page, its info kiosk, the widget and the front page. Always as theirs,
with their name: never mistaken for an official DWD warning.

Each warning is a traffic light: green (good to know, or all clear),
yellow (take care) or red (act now), and what it is about, in words: no
emojis. Kept in the admin's database (``app/content.py``); the JSON file
the first version wrote is read in once. A warning that ended a week ago is
dropped. Logging in is ``app/auth.py`` (one shared password per instance,
role "furcaster").

A furcaster can also send a warning out as a notification (``notify``,
2026-12-04, an experiment): apps and feed readers then get it from
``/api/v1/furcaster-warnings`` and its RSS feed (``app/api_v1.py``).

The desk can send a test notification (2026-12-13, for debugging): it goes
the same way, says it is a test, never shows on the pages, the kiosk or the
widget, and is gone after a few minutes. The desk is told what each channel
did with it (``send_test``).
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import auth, config, content, discord
from app.cons import events
from app.desk import furcards, permissions, second

logger = logging.getLogger(__name__)

#: What a warning can be about, in groups, as the furcasters' page lists them.
KIND_GROUPS = [
    ("Storms", [
        ("thunderstorm", "Thunderstorm"),
        ("lightning", "Lightning nearby"),
        ("hail", "Hail"),
        ("tornado", "Tornado or funnel cloud"),
    ]),
    ("Rain and water", [
        ("rain", "Rain"),
        ("heavy_rain", "Heavy rain"),
        ("flooding", "Flooding, standing water"),
    ]),
    ("Wind", [
        ("wind", "Strong wind"),
        ("gusts", "Storm gusts"),
    ]),
    ("Heat and sun", [
        ("heat", "Heat"),
        ("muggy", "Muggy, humid air"),
        ("sun", "Strong sun, UV"),
    ]),
    ("Cold and winter", [
        ("cold", "Cold"),
        ("wind_chill", "Wind chill"),
        ("frost", "Frost"),
        ("snow", "Snow"),
        ("sleet", "Sleet, freezing rain"),
        ("ice", "Ice, slippery ground"),
    ]),
    ("Air and sight", [
        ("fog", "Fog"),
        ("smoke", "Smoke"),
        ("dust", "Dust, Saharan dust"),
        ("pollen", "Pollen"),
        ("air", "Poor air quality"),
    ]),
    ("Anything else", [
        ("other", "Something else"),
    ]),
]
KIND_LABELS: Dict[str, str] = {kind: label for _, kinds in KIND_GROUPS for kind, label in kinds}
KINDS = tuple(KIND_LABELS)

#: The traffic light: its colour, and what it asks of people.
LEVELS: Dict[str, Dict[str, str]] = {
    "green": {"color": "#2fa35a", "label": "Good to know", "hint": "Nothing to worry about, or all clear again"},
    "yellow": {"color": "#f2b705", "label": "Take care", "hint": "Be ready, plan around it"},
    "red": {"color": "#e5484d", "label": "Act now", "hint": "Get inside, change the plan"},
}
#: The first version's three levels, read as the lights they became.
LEGACY_LEVELS = {"info": "green", "caution": "yellow", "warning": "red"}

#: A forecast names at most this many people.
MOST_NAMES = 6
#: Kept this long after it ended, then dropped.
KEEP = timedelta(days=7)
#: A warning lasts at most this long.
LONGEST = timedelta(days=4)
#: One that has not begun yet is a pre-warning, and at most this far ahead:
#: beyond it, it is a forecast (the user, 2026-12-04).
FURTHEST = timedelta(hours=6)
#: A test notification is gone after this long: long enough for an app that
#: polls once a minute to pick it up, short enough that nobody acts on it.
TEST_LASTS = timedelta(minutes=5)

_lock = threading.RLock()
_legacy: Optional[Path] = None


def level_of(value: Any) -> str:
    value = str(value or "").strip().lower()
    value = LEGACY_LEVELS.get(value, value)
    return value if value in LEVELS else "yellow"


# ---------------------------------------------------------------- storage


def legacy_path() -> Path:
    """The JSON file of the first version, read in once."""
    if _legacy is not None:
        return _legacy
    if named := os.environ.get("EFW_FURCASTER_WARNINGS"):
        return Path(named)
    directory = config.data_dir() or (config.ROOT / "data")
    return directory / "furcaster_warnings.json"


def use(location: Optional[Path]) -> None:
    """Point at another legacy file (tests)."""
    global _legacy
    with _lock:
        _legacy = Path(location) if location else None


def _adopt_legacy() -> None:
    """The first version's JSON file, into the database, once. The file is
    left where it is."""
    if content.get_meta("furcasters.imported"):
        return
    try:
        data = json.loads(legacy_path().read_text(encoding="utf-8"))
        items = data.get("warnings") if isinstance(data, dict) else None
    except FileNotFoundError:
        items = []
    except (OSError, ValueError) as exc:
        logger.error("Could not read %s: %s", legacy_path(), exc)
        return
    for item in items or []:
        if isinstance(item, dict) and item.get("id") and item.get("event") and item.get("start") and item.get("end"):
            item["level"] = level_of(item.get("level"))
            content.put_warning(item)
    content.set_meta("furcasters.imported", datetime.now(timezone.utc).isoformat())


def _when(text: str) -> datetime:
    moment = datetime.fromisoformat(text)
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _items(now: datetime) -> List[Dict[str, Any]]:
    """Every warning not yet dropped. Ones that ended a week ago go now."""
    with _lock:
        _adopt_legacy()
        content.drop_warnings_ended_before((now - KEEP).isoformat())
        items = content.warning_rows()
        # A test that ran out has nothing left to show: it goes at once.
        for item in [i for i in items if _test_over(i, now)]:
            content.delete_warning(item["id"])
            items.remove(item)
    for item in items:
        item["level"] = level_of(item.get("level"))
    return items


def _test_over(item: Dict[str, Any], now: datetime) -> bool:
    """A test notification whose minutes are up (or whose end is unreadable)."""
    if not item.get("test"):
        return False
    try:
        return _when(item["end"]) <= now
    except (KeyError, ValueError, TypeError):
        return True


def _find(warning_id: str, now: datetime) -> Dict[str, Any]:
    for item in _items(now):
        if item["id"] == warning_id:
            return item
    raise HTTPException(status_code=404, detail="No such warning")


# ---------------------------------------------------------------- reading


def all_warnings(now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Every warning not yet dropped, the newest first: for the furcasters'
    and the admin's own lists."""
    now = now or datetime.now(timezone.utc)
    # A test notification is no warning to manage: the desk reports it apart.
    items = [item for item in _items(now) if not item.get("test")]
    for item in items:
        item["color"] = LEVELS[item["level"]]["color"]
        item["level_label"] = LEVELS[item["level"]]["label"]
        item["kind_label"] = KIND_LABELS.get(item.get("kind", "other"), "Something else")
    return sorted(items, key=lambda w: w.get("start", ""), reverse=True)


def public(slug: str, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """What the pages show for one event: the warnings still to end, soonest
    first, as the reader needs them. Never a test notification."""
    try:
        return _standing(slug, now or datetime.now(timezone.utc), tests=False)
    except content.ContentError as exc:
        logger.error("%s", exc)
        return []


def notices(slug: str, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Those of them sent out as notifications. Raises ContentError when they
    cannot be read: an app would take an empty list for "all over". A test
    from the desk is among them, marked ``test``."""
    return [w for w in _standing(slug, now or datetime.now(timezone.utc), tests=True) if w["notify"]]


def _standing(slug: str, now: datetime, tests: bool) -> List[Dict[str, Any]]:
    shown = []
    faces = {who["name"]: who for who in profiles()}
    for item in _items(now):
        if item.get("event") != slug or (item.get("test") and not tests):
            continue
        try:
            # One called off before it began ends at its own start (end_now).
            if _when(item["end"]) <= max(now, _when(item["start"])):
                continue
        except (KeyError, ValueError, TypeError):
            continue
        level = item["level"]
        kind = item.get("kind", "other")
        shown.append(
            {
                "id": item["id"],
                "kind": kind,
                "kind_label": KIND_LABELS.get(kind, "Something else"),
                "level": level,
                "level_label": LEVELS[level]["label"],
                "color": LEVELS[level]["color"],
                "title": item.get("title", ""),
                "text": item.get("text", ""),
                "start": item["start"],
                "end": item["end"],
                "author": item.get("author", ""),
                # Their picture and page, when they have them.
                "author_icon": faces.get(item.get("author"), {}).get("icon"),
                "author_page": faces.get(item.get("author"), {}).get("page"),
                "active": _when(item["start"]) <= now,
                "source": "furcaster",
                "notify": bool(item.get("notify")),
                "test": bool(item.get("test")),
                "updated": item.get("updated") or item.get("created") or item["start"],
            }
        )
    return sorted(shown, key=lambda w: w["start"])


def profiles() -> List[Dict[str, Any]]:
    """The furcasters with a card (app/desk/furcards.py): name, small picture and
    their place on the furcasters' page."""
    return [
        {
            "name": str(f["name"]),
            "icon": f.get("icon") or f.get("image") or None,
            "page": f"/furcasters#{f['slug']}" if f.get("slug") else "/furcasters",
        }
        for f in furcards.public()
    ]


def faces() -> Dict[str, Dict[str, Any]]:
    return {who["name"]: who for who in profiles()}


def clean_names(found: List[str]) -> List[str]:
    """Names as typed or picked: trimmed, each once, in their order."""
    out: List[str] = []
    for name in found:
        name = " ".join(str(name).split())[:40]
        if name and name not in out:
            out.append(name)
    return out


def faces_of(found: List[str], known: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Each with their picture and page, when they have a card."""
    return [{"name": n, "icon": known.get(n, {}).get("icon"), "page": known.get(n, {}).get("page")} for n in found]


def names() -> List[str]:
    """The furcasters with a card, to pick a name from."""
    return [who["name"] for who in profiles()]


# ---------------------------------------------------------------- who signs (2026-12-28)
#
# A Discord login is one person: it signs with its own name and no other,
# whatever the page sends. The shared password does not say who is there, so
# a name is typed or picked, but never one that belongs to a Discord account.
# An admin password at the desk may pick any: it can change the cards as well.


def _same(one: str, other: str) -> bool:
    return " ".join(one.split()).casefold() == " ".join(other.split()).casefold()


def login_name(request: Request) -> str:
    """The name a Discord login signs with: the one on its card, else its
    Discord name. "" for the passwords, which do not say who is there."""
    info = permissions.session(request)
    if not info.get("id"):
        return ""
    cards = furcards.cards()
    own = next((card["name"] for card in cards if card.get("owner") == info["id"]), "")
    if own:
        return own
    name = " ".join(info.get("name", "").split()) or "Furcaster"
    # A Discord name is changed in a second: it must not become someone's card.
    if any(card.get("owner") and _same(card["name"], name) for card in cards):
        name = f"{name[:30]} (Discord)"
    return name


def _taken(request: Request, name: str) -> bool:
    """Whether this name belongs to a Discord account, for the shared password."""
    if permissions.session(request).get("via") != "password":
        return False
    return any(card.get("owner") and _same(card["name"], name) for card in furcards.cards())


def signature(request: Request, typed: str) -> str:
    """Who signs this write: the login, or for a password the name typed."""
    name = login_name(request) or " ".join(typed.split())
    if not name:
        raise HTTPException(status_code=422, detail="Say who you are: pick or type your name at the top.")
    if _taken(request, name):
        raise HTTPException(status_code=403, detail=f"{name} signs in with Discord. Type your own name at the top.")
    return name


def names_for(request: Request) -> List[str]:
    """The names this login may choose from; none when it has its own."""
    if login_name(request):
        return []
    return [name for name in names() if not _taken(request, name)]


# ---------------------------------------------------------------- writing


class WarningIn(BaseModel):
    event: str = Field(min_length=1, max_length=80)
    kind: str = "other"
    level: str = "yellow"
    title: str = Field(min_length=1, max_length=80)
    text: str = Field(default="", max_length=600)
    start: datetime
    end: datetime
    author: str = Field(min_length=1, max_length=40)
    #: Also sent to apps and feed readers. Left out: no for a new warning, as
    #: it was for a changed one.
    notify: Optional[bool] = None


def _checked(body: WarningIn, now: datetime) -> Dict[str, Any]:
    if events.get(body.event) is None:
        raise HTTPException(status_code=422, detail="No such event")
    if body.kind not in KINDS:
        raise HTTPException(status_code=422, detail=f"kind: one of {', '.join(KINDS)}")
    level = LEGACY_LEVELS.get(body.level, body.level)
    if level not in LEVELS:
        raise HTTPException(status_code=422, detail=f"level: one of {', '.join(LEVELS)}")
    start = body.start if body.start.tzinfo else body.start.replace(tzinfo=timezone.utc)
    end = body.end if body.end.tzinfo else body.end.replace(tzinfo=timezone.utc)
    if end <= start:
        raise HTTPException(status_code=422, detail="It has to end after it starts")
    if end - start > LONGEST:
        raise HTTPException(status_code=422, detail="Four days at most")
    if end <= now:
        raise HTTPException(status_code=422, detail="That time is already over")
    if start - now > FURTHEST:
        raise HTTPException(status_code=422, detail="An advance advisory is at most 6 hours ahead")
    return {
        "event": body.event,
        "kind": body.kind,
        "level": level,
        "title": " ".join(body.title.split()),
        "text": body.text.strip(),
        "start": start.astimezone(timezone.utc).isoformat(),
        "end": end.astimezone(timezone.utc).isoformat(),
        "author": " ".join(body.author.split()),
    }


def _stored(item: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in item.items() if k not in ("color", "level_label", "kind_label")}


def create(body: WarningIn) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    item = _checked(body, now)
    item.update(
        id=f"fw{secrets.token_hex(5)}", created=now.isoformat(), updated=now.isoformat(), notify=bool(body.notify)
    )
    with _lock:
        _items(now)
        content.put_warning(item)
    logger.info("Furcaster warning %s for %s by %s", item["id"], item["event"], item["author"])
    discord.warning_changed(item)
    return item


def update(warning_id: str, body: WarningIn) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    fresh = _checked(body, now)
    with _lock:
        item = _find(warning_id, now)
        item.update(fresh, updated=now.isoformat())
        if body.notify is not None:
            item["notify"] = body.notify
        content.put_warning(_stored(item))
    discord.warning_changed(item)
    return item


def end_now(warning_id: str) -> Dict[str, Any]:
    """Over before its time: it ends now and leaves the pages."""
    now = datetime.now(timezone.utc)
    with _lock:
        item = _find(warning_id, now)
        item["end"] = max(now, _when(item["start"])).isoformat()
        item["updated"] = now.isoformat()
        content.put_warning(_stored(item))
    discord.warning_changed(item, "ended")
    return item


def delete(warning_id: str) -> None:
    with _lock:
        try:
            item = _find(warning_id, datetime.now(timezone.utc))
        except HTTPException:
            item = {"id": warning_id}
        if not content.delete_warning(warning_id):
            raise HTTPException(status_code=404, detail="No such warning")
    discord.warning_changed(item, "withdrawn")


# ---------------------------------------------------------------- a test notification


class NoticeTest(BaseModel):
    event: str = Field(min_length=1, max_length=80)
    author: str = Field(min_length=1, max_length=40)


def _channel(key: str, name: str, state: str, why: str, url: str = "") -> Dict[str, str]:
    """One line of the desk's report: sent, skipped or failed, and why."""
    return {"id": key, "name": name, "state": state, "why": why, "url": url}


def _store_test(body: NoticeTest, now: datetime) -> Dict[str, Any]:
    """The test itself, stored like a warning with the notify tick. An earlier
    test for the same event goes first: one at a time is enough."""
    found = events.get(body.event)
    if found is None:
        raise HTTPException(status_code=422, detail="No such event")
    end = now + TEST_LASTS
    gone = end.astimezone(found.tz).strftime("%H:%M")
    author = " ".join(body.author.split())
    item = {
        "id": f"fwtest{secrets.token_hex(4)}",
        "event": body.event,
        "kind": "other",
        "level": "green",
        "title": "Test notification, please ignore",
        "text": f"{author} at the furcaster desk is checking that notifications arrive. "
        f"Nothing has happened. It is gone at {gone}.",
        "start": now.isoformat(),
        "end": end.isoformat(),
        "author": author,
        "created": now.isoformat(),
        "updated": now.isoformat(),
        "notify": True,
        "test": True,
    }
    with _lock:
        for old in _items(now):
            if old.get("test") and old.get("event") == body.event:
                content.delete_warning(old["id"])
        content.put_warning(item)
    logger.info("Furcaster test notification %s for %s by %s", item["id"], item["event"], author)
    return item


def _check_feeds(request: Request, item: Dict[str, Any]) -> List[Dict[str, str]]:
    """Read the test back through what apps and feed readers are served:
    the same functions as /api/v1/furcaster-warnings and its RSS feed."""
    from xml.etree import ElementTree as ET  # noqa: PLC0415

    from app import api_v1, schemas  # noqa: PLC0415  (api_v1 imports this module)
    from app.weather import warnfeed  # noqa: PLC0415  (api_v1 imports this module)

    # On this site, where the desk is: the public address may be another
    # instance's (a test copy of the live site).
    query = f"?event={item['event']}"
    api_url, rss_url = f"/api/v1/furcaster-warnings{query}", f"/api/v1/furcaster-warnings.rss{query}"
    if not config.settings.api.public_api_enabled:
        off = "The public API is off on this site (api.public_api_enabled), so there is nothing to follow."
        return [_channel("api", "Apps", "skipped", off), _channel("rss", "RSS feed", "skipped", off)]
    try:
        payload = api_v1._notices(request, item["event"])  # noqa: SLF001  (the endpoint's own reader)
    except HTTPException as exc:
        why = f"The feed answered {exc.status_code}: {exc.detail}"
        return [_channel("api", "Apps", "failed", why, api_url), _channel("rss", "RSS feed", "failed", why, rss_url)]
    out = []
    try:
        answer = schemas.FurcasterWarnings.model_validate(payload)
        mine = [w for w in answer.warnings if w.id == item["id"]]
        if mine and mine[0].test:
            out.append(_channel("api", "Apps", "sent", "In the feed apps follow, marked as a test. "
                                "They see it within a minute.", api_url))
        else:
            out.append(_channel("api", "Apps", "failed", "It is not in the feed apps follow.", api_url))
    except ValueError as exc:
        logger.error("Test notification: the feed would not be valid: %s", exc)
        out.append(_channel("api", "Apps", "failed", "The feed would not be valid. The admin's log says why.", api_url))
    try:
        guids = [g.text or "" for g in ET.fromstring(warnfeed.rss(payload)).iter("guid")]
        if any(g.startswith(f"{item['id']}-") for g in guids):
            out.append(_channel("rss", "RSS feed", "sent", "In the RSS feed, titled as a test. "
                                "Readers show it when they next look.", rss_url))
        else:
            out.append(_channel("rss", "RSS feed", "failed", "It is not in the RSS feed.", rss_url))
    except (ET.ParseError, KeyError, ValueError) as exc:
        logger.error("Test notification: the RSS feed could not be built: %s", exc)
        out.append(_channel("rss", "RSS feed", "failed", "The feed could not be built. The admin's log says why.", rss_url))
    return out


def send_test(request: Request, body: NoticeTest) -> Dict[str, Any]:
    """A test notification: stored, read back through every channel, and
    reported channel by channel. Weatherfur pushes nothing itself (apps and
    feed readers come and look), which the report says too, so nobody waits
    for a buzz that cannot come."""
    now = datetime.now(timezone.utc)
    item = _store_test(body, now)
    try:
        channels = _check_feeds(request, item)
    except content.ContentError as exc:
        logger.error("%s", exc)
        why = "The warnings cannot be read. The admin's log says why."
        channels = [_channel("api", "Apps", "failed", why), _channel("rss", "RSS feed", "failed", why)]
    if discord.warning_targets(item["event"]):
        posted = discord.warning_test(item)
        channels.append(_channel("discord", "Discord", posted["state"], posted["why"]))
    channels.append(_channel("push", "Push", "skipped", "This site sends no push of its own. "
                             "Apps that follow the feed notify on their own."))
    return {"id": item["id"], "event": item["event"], "start": item["start"], "end": item["end"], "channels": channels}


def postable_events(now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """The events a warning can be for: those not over yet, soonest first."""
    now = now or datetime.now(timezone.utc)
    out = []
    for event in events.local_catalogue():
        if event.end < now - timedelta(hours=6):
            continue
        out.append(
            {
                "slug": event.slug,
                "name": event.name,
                "start": event.start.isoformat(),
                "end": event.end.isoformat(),
                "timezone": event.timezone,
                "place": ", ".join(p for p in (event.location_name, event.city) if p),
                "city": event.city,
                # Whose official warnings stand beside the furcasters': DWD's
                # in Germany, the national service's elsewhere (2026-11-24).
                "country": event.country,
                "sample": event.sample,
                "page": f"/e/{event.slug}",
            }
        )
    return sorted(out, key=lambda e: e["start"])


# ---------------------------------------------------------------- the API


class Login(BaseModel):
    password: str = Field(min_length=1, max_length=200)


router = APIRouter(prefix="/furcaster/api", include_in_schema=False)
_furcaster = auth.require("furcaster")


def _no_store(payload: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(payload, status_code=status, headers={"Cache-Control": "no-store"})


@router.post("/login")
def login(body: Login, request: Request) -> Response:
    if not auth.has_password("furcaster"):
        raise HTTPException(status_code=503, detail="No furcaster password is set yet. The admin sets one.")
    if request.headers.get("x-fw-request") != "1":
        raise HTTPException(status_code=403, detail="Log in from this site's own page")
    if not auth.try_login(request, "furcaster", body.password):
        raise HTTPException(status_code=401, detail="Wrong password")
    response = _no_store({"role": "furcaster"})
    auth.set_session(response, request, "furcaster")
    return response


@router.post("/logout")
def logout() -> Response:
    response = _no_store({"role": None})
    auth.end_session(response, "furcaster")
    second.lock(response)
    return response


@router.get("/session")
def session(request: Request) -> Response:
    info = auth.session_info(request.cookies.get(auth.COOKIES["furcaster"])) or {}
    role = info.get("role")
    return _no_store(
        {
            "role": role if role == "furcaster" else None,
            # A Discord login: the one name it signs with. "": to be chosen.
            "name": login_name(request) if role == "furcaster" else "",
            "via": info.get("via", "") if role == "furcaster" else "",
            # A con's own Discord role: only that con's warnings, no model switch.
            "events": allowed_events(request) if role == "furcaster" else None,
            # What this login may change (app/desk/permissions.py).
            "can": sorted(permissions.of(request)),
            # Whether changing an advisory still needs a code (app/desk/second.py).
            "second": second.view(request) if role == "furcaster" else None,
            "discord": discord.login_available("furcaster"),
            # Whether an admin login in this browser could open the desk
            # (POST /admin/api/desk): elsewhere the page need not ask.
            "admin_near": auth.admin_reachable(request),
            "password_set": auth.has_password("furcaster"),
            "names": names_for(request) if role == "furcaster" else [],
            "profiles": profiles(),
            "kinds": [{"group": group, "kinds": [{"id": k, "label": label} for k, label in kinds]}
                      for group, kinds in KIND_GROUPS],
            "levels": LEVELS,
            # Whether there is a public API to send notifications through.
            "can_notify": config.settings.api.public_api_enabled,
            "site": events.site_info(),
        }
    )


def allowed_events(request: Request, key: str = "advisories") -> Optional[List[str]]:
    """The events this furcaster session may post for: None for every one (the
    password, or a role of the instance's own Discord), else the slugs of the
    cons whose Discord role logged it in (app/discord.py)."""
    return permissions.events_for(request, key)


def _may(request: Request, *slugs: str) -> None:
    """In front of every change to an advisory: the role, the con, and the
    second factor where the admin asks for one."""
    permissions.require(request, "advisories")
    allowed = allowed_events(request)
    if allowed is not None and any(slug not in allowed for slug in slugs):
        raise HTTPException(status_code=403, detail="Your Discord role is for another con.")
    second.require(request)


def _says_the_same(item: Dict[str, Any], body: WarningIn) -> bool:
    return (item["event"], item.get("kind", "other"), item["level"], item.get("title", ""), item.get("text", "")) == (
        body.event, body.kind, level_of(body.level), " ".join(body.title.split()), body.text.strip())


def _event_of(warning_id: str) -> str:
    return str(_find(warning_id, datetime.now(timezone.utc)).get("event", ""))


@router.get("/events")
def list_events(request: Request, _role: str = Depends(_furcaster)) -> Response:
    allowed = allowed_events(request)
    if any(allowed_events(request, key) is None for key in ("forecasts", "contacts")):
        allowed = None  # one of them for every con: the desk lists them all
    found = postable_events()
    if allowed is not None:
        found = [e for e in found if e["slug"] in allowed]
    return _no_store({"events": found})


@router.get("/warnings")
def list_warnings(request: Request, _role: str = Depends(_furcaster)) -> Response:
    allowed = allowed_events(request)
    found = all_warnings()
    if allowed is not None:
        found = [w for w in found if w.get("event") in allowed]
    return _no_store({"warnings": found})


@router.post("/warnings")
def post_warning(body: WarningIn, request: Request, _role: str = Depends(_furcaster)) -> Response:
    _may(request, body.event)
    body.author = signature(request, body.author)
    return _no_store(create(body), status=201)


@router.put("/warnings/{warning_id}")
def put_warning(warning_id: str, body: WarningIn, request: Request, _role: str = Depends(_furcaster)) -> Response:
    item = _find(warning_id, datetime.now(timezone.utc))
    _may(request, body.event, str(item.get("event", "")))
    # An hour more leaves it theirs; whoever changes what it says signs it.
    body.author = item["author"] if item.get("author") and _says_the_same(item, body) else signature(request, body.author)
    return _no_store(update(warning_id, body))


@router.post("/warnings/{warning_id}/end")
def end_warning(warning_id: str, request: Request, _role: str = Depends(_furcaster)) -> Response:
    _may(request, _event_of(warning_id))
    return _no_store(end_now(warning_id))


@router.delete("/warnings/{warning_id}")
def delete_warning(warning_id: str, request: Request, _role: str = Depends(_furcaster)) -> Response:
    _may(request, _event_of(warning_id))
    delete(warning_id)
    return _no_store({"deleted": warning_id})


@router.post("/test-notification")
def test_notification(body: NoticeTest, request: Request, _role: str = Depends(_furcaster)) -> Response:
    """Sent like a warning with the tick, marked as a test, gone in minutes.
    Taken down early with DELETE /warnings/{id}."""
    _may(request, body.event)
    body.author = signature(request, body.author)
    return _no_store(send_test(request, body), status=201)


# ---------------------------------------------------------------- models (2026-11-24)
#
# If the admin allows it, furcasters switch the instance's chain between the
# models the admin allowed: a forecaster on site knows when AROME has the
# convection right and ICON-D2 has not. Every switch is kept with the name
# and a note, and the admin can put any earlier one back.


class ModelSwitch(BaseModel):
    sources: Dict[str, Any]
    author: str = Field(min_length=1, max_length=40)
    note: str = Field(default="", max_length=200)


def _main_chain(venue: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    from app.providers.chain import default_sources  # noqa: PLC0415

    return default_sources(*((venue["latitude"], venue["longitude"]) if venue else ())).to_dict()


def _models_view() -> Dict[str, Any]:
    from app.cons import instance  # noqa: PLC0415
    from app.providers import catalogue  # noqa: PLC0415

    current = instance.raw() or {}
    allowed = current.get("allowed") or []
    health = instance.health() if allowed else {"status": "unknown", "models": []}
    by_id = {row["id"]: row for row in health["models"]}
    area = [list(box) for box in instance.areas_of(current)]
    models = []
    for model_id in allowed:
        try:
            model = catalogue.get(model_id)
        except Exception:  # noqa: BLE001
            continue
        from app.providers import usage  # noqa: PLC0415

        cover, why = usage.coverage(model, area) if area else ("full", "")
        row = by_id.get(model_id) or {}
        models.append(
            {
                "id": model.id,
                "name": model.name,
                "origin": model.origin,
                "grid_km": model.grid_km,
                "horizon_h": model.horizon_h,
                "update_h": model.update_h,
                "ensemble": model.kind == "ensemble",
                "members": model.members or None,
                "missing": list(model.variables_missing),
                "coverage": cover,
                "why": why,
                "status": row.get("status", "unknown"),
                "status_why": row.get("why", ""),
                "run": row.get("run"),
                "delay_h": row.get("delay_h"),
            }
        )
    return {
        "set_up": bool(area and allowed),
        "may_switch": bool(current.get("furcasters_may_switch")),
        # Automatic (2026-12-26): every event has its region's chain. What a
        # furcaster changes from there starts with the main event's.
        "automatic": instance.automatic(),
        "sources": current.get("sources") or _main_chain(instance.venue()),
        "models": models,
        "status": health["status"],
        "history": [{k: v for k, v in h.items() if k != "before"} for h in instance.history()[:8]],
    }


@router.get("/models")
def list_models(request: Request, _role: str = Depends(_furcaster)) -> Response:
    view = _models_view()
    if "models" not in permissions.of(request):
        view["may_switch"] = False
        view["scoped"] = True
    return _no_store(view)


@router.put("/models")
def switch_models(body: ModelSwitch, request: Request, _role: str = Depends(_furcaster)) -> Response:
    from app.cons import instance  # noqa: PLC0415

    # The chain is the whole instance's: not for a login that covers one con.
    permissions.require(request, "models")
    author = signature(request, body.author)

    try:
        instance.switch_chain(body.sources, by=f"furcaster {author}", note=body.note)
    except instance.InstanceError as exc:
        raise HTTPException(422, str(exc)) from None
    except Exception as exc:  # noqa: BLE001 - a CatalogueError from a hand-made body
        raise HTTPException(422, str(exc)) from None
    return _no_store(_models_view())


# ---------------------------------------------------------------- the maps (2026-11-25)
# The desk sees the maps the admin made public and those kept for the desk.


@router.get("/maps")
def desk_maps(event: Optional[str] = Query(None, max_length=80), _role: str = Depends(_furcaster)) -> Response:
    from app.mapping import maps  # noqa: PLC0415

    try:
        place = maps.place_for(event)
    except LookupError:
        raise HTTPException(404, "No such event") from None
    return JSONResponse(maps.describe("desk", maps.box_around(*place), place, maps.country_of(event)), headers={"Cache-Control": "no-store"})


@router.get("/map.png")
def desk_map(
    model: str = Query(..., pattern="^[a-z0-9_]{1,40}$"),
    kind: str = Query(..., pattern="^[a-z][a-z0-9]{0,19}$"),
    time: str = Query("", max_length=20),
    width: int = Query(720, ge=100, le=900),
    lines: int = Query(1, ge=0, le=1),
    event: Optional[str] = Query(None, max_length=80),
    _role: str = Depends(_furcaster),
) -> Response:
    from app.mapping import maps  # noqa: PLC0415

    try:
        result = maps.image(model, kind, time, maps.bbox_for(event), width=width, contours=bool(lines), level="desk")
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, "Model data unavailable") from exc
    return maps.response(result, 600, private=True)


@router.get("/map.field")
def desk_map_field(
    request: Request,
    model: str = Query(..., pattern="^[a-z0-9_]{1,40}$"),
    kind: str = Query(..., pattern="^[a-z][a-z0-9]{0,19}$"),
    time: str = Query("", max_length=20),
    event: Optional[str] = Query(None, max_length=80),
    _role: str = Depends(_furcaster),
) -> Response:
    """The desk's maps as numbers (2026-11-28, static/fieldlayer.js)."""
    from app.mapping import maps  # noqa: PLC0415

    try:
        result = maps.field(model, kind, time, maps.bbox_for(event), level="desk")
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, "Model data unavailable") from exc
    return maps.field_response(result, 600, request.headers.get("accept-encoding", ""), private=True)
