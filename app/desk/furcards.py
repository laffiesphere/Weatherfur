"""The furcasters' cards, edited at the desk (2026-12-26).

A card is what the front page and /furcasters show of a furcaster: picture,
own words, what they know best, their links. Until now a file in the code
(static/furcasters/furcasters.json); that file is read in once, into the admin
database, and from then on the cards are edited at ``/furcaster/cards``.
``/furcasters/furcasters.json`` is still where the pages read them, answered
from the database (``public``).

Who may change what (app/desk/permissions.py), checked here on every write:

* ``card_own``    ``WORDS`` of the card that is linked to their Discord account
* ``cards_all``   ``WORDS`` of every card
* ``card_facts``  ``FACTS`` of every card, new cards and removing them. The
  degree is among them: it says something about a person's qualification.

Someone who may edit their own card and has none asks for one: it is made
under their Discord name, linked to them and hidden, until someone with
``card_facts`` shows it. So nobody has to copy account ids, and nobody puts
themselves on the front page.
"""

from __future__ import annotations

import io
import json
import logging
import re
import threading
import unicodedata
from typing import Any, Dict, List, Optional, Set

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app import auth, config, content, images, ratelimit
from app.desk import permissions

logger = logging.getLogger(__name__)

WORDS = ("about", "specialty", "region", "species", "links", "image", "icon", "font", "contact")
FACTS = ("name", "number", "degree", "lead", "shown", "owner")
#: What the public file has; never the owner's Discord id.
PUBLIC = ("name", "slug", "lead", "image", "fallback", "icon", "specialty", "region", "species", "number", "degree",
          "about", "links", "font", "contact")
#: What a name can be set in; "" is the site's own font. The files and their
#: looks are in static/furcards.css and static/furcards.js.
FONTS = ("", "fredoka", "bangers", "bebas", "marker", "pacifico", "orbitron", "pixel", "cinzel")
DEGREES = ("hobby", "bachelor", "master")
PICTURES = {"card": "furcard", "face": "furface"}
MAX_UPLOAD = 12 * 1024 * 1024
MOST_CARDS = 200

_lock = threading.RLock()
upload_limiter = ratelimit.SlidingWindowLimiter(limit=30, window=3600)


# ---------------------------------------------------------------- reading


def _file() -> List[Dict[str, Any]]:
    """The cards that come with the code."""
    where = config.ROOT / "static" / "furcasters" / "furcasters.json"
    try:
        data = json.loads(where.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        logger.error("Could not read %s: %s", where, exc)
        return []
    return [dict(f, slug=f.get("slug") or _slug(f["name"], set()), shown=True)
            for f in data.get("furcasters") or [] if isinstance(f, dict) and f.get("name")]


def cards() -> List[Dict[str, Any]]:
    """Every card, hidden ones too, in their order."""
    with _lock:
        if not content.get_meta("cards.imported"):
            for card in _file():
                content.put_card(card)
            content.set_meta("cards.imported", "1")
        return content.card_rows()


def public() -> List[Dict[str, Any]]:
    """The cards the pages show. Without a database: those in the code."""
    try:
        found = cards()
    except content.ContentError as exc:
        logger.error("%s", exc)
        found = _file()
    return [{key: card[key] for key in PUBLIC if key in card} for card in found if card.get("shown")]


def _find(slug: str) -> Dict[str, Any]:
    for card in cards():
        if card["slug"] == slug:
            return card
    raise HTTPException(status_code=404, detail="No such card")


def _slug(name: str, taken: Set[str]) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii").lower()
    base = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:40] or "furcaster"
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    return slug


# ---------------------------------------------------------------- writing


class Link(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(min_length=1, max_length=30)
    url: str = Field(max_length=300, pattern=r"^https?://[^\s]+$")


class About(BaseModel):
    model_config = ConfigDict(extra="forbid")
    en: str = Field(default="", max_length=600)
    de: str = Field(default="", max_length=600)


class Contact(BaseModel):
    """How they like to be asked: a link, an email address, or a name to
    look for ("Discord", "nightpaw"). Both empty: no preference."""

    model_config = ConfigDict(extra="forbid")
    how: str = Field(default="", max_length=30)
    to: str = Field(default="", max_length=200)

    @field_validator("how", "to")
    @classmethod
    def _one_line(cls, value: str) -> str:
        return " ".join(value.split())

    @model_validator(mode="after")
    def _both(self) -> "Contact":
        if bool(self.how) != bool(self.to):
            raise ValueError("say how (Telegram, Discord, email) and where")
        return self


class CardIn(BaseModel):
    """Only the fields that changed; the others stay as they are."""

    model_config = ConfigDict(extra="forbid")
    about: Optional[About] = None
    specialty: Optional[str] = Field(default=None, max_length=80)
    region: Optional[str] = Field(default=None, max_length=60)
    species: Optional[str] = Field(default=None, max_length=40)
    links: Optional[List[Link]] = Field(default=None, max_length=8)
    contact: Optional[Contact] = None
    image: Optional[str] = Field(default=None, max_length=100)
    icon: Optional[str] = Field(default=None, max_length=100)
    name: Optional[str] = Field(default=None, min_length=1, max_length=40)
    number: Optional[int] = Field(default=None, ge=1, le=999)
    font: Optional[str] = None
    degree: Optional[str] = None
    lead: Optional[bool] = None
    shown: Optional[bool] = None
    owner: Optional[str] = Field(default=None, pattern=r"^(\d{15,22})?$")

    @field_validator("name", "specialty", "region", "species")
    @classmethod
    def _one_line(cls, value: Optional[str]) -> Optional[str]:
        return " ".join(value.split()) if value is not None else None

    @field_validator("font")
    @classmethod
    def _a_font(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in FONTS:
            raise ValueError(f"one of {', '.join(FONTS[1:])}")
        return value

    @field_validator("degree")
    @classmethod
    def _a_degree(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in DEGREES:
            raise ValueError(f"one of {', '.join(DEGREES)}")
        return value


def fields_for(card: Dict[str, Any], can: Set[str], user_id: str) -> List[str]:
    """Which fields of this card a login may change."""
    own = bool(user_id) and card.get("owner") == user_id
    out: List[str] = []
    if "cards_all" in can or (own and "card_own" in can):
        out.extend(WORDS)
    if "card_facts" in can:
        out.extend(FACTS)
    return out


def _checked_picture(url: str, field: str, card: Dict[str, Any]) -> None:
    """Only a picture uploaded here for this purpose, or the one there."""
    if url in ("", card.get(field) or ""):
        return
    found = re.fullmatch(r"/uploads/([0-9a-f]{8,64})\.webp", url)
    wanted = PICTURES["card" if field == "image" else "face"]
    if not found or not any(i["id"] == found.group(1) and i["kind"] == wanted for i in content.images()):
        raise HTTPException(status_code=422, detail="Upload the picture here first")


def change(slug: str, body: CardIn, can: Set[str], user_id: str) -> Dict[str, Any]:
    new = {key: value for key, value in body.model_dump(exclude_unset=True).items() if value is not None}
    with _lock:
        card = _find(slug)
        may = fields_for(card, can, user_id)
        refused = [key for key in new if key not in may]
        if refused or not may:
            raise HTTPException(status_code=403, detail=f"Your role may not change this: {', '.join(refused) or 'this card'}")
        for field in ("image", "icon"):
            if field in new:
                _checked_picture(new[field], field, card)
        if new.get("name") == "":
            raise HTTPException(status_code=422, detail="A card needs a name")
        everyone = cards()
        if new.get("owner") and any(c.get("owner") == new["owner"] and c["slug"] != slug for c in everyone):
            raise HTTPException(status_code=422, detail="That Discord account has another card already")
        if "image" in new and new["image"] != card.get("image"):
            card.pop("fallback", None)  # the JPEG of the picture before
        card.update(new)
        # The hand on the front page has one middle card.
        if new.get("lead"):
            for other in everyone:
                if other["slug"] != slug and other.get("lead"):
                    content.put_card(dict(other, lead=False))
        content.put_card(card)
    return card


def _add(name: str, owner: str = "") -> Dict[str, Any]:
    """A new card, hidden until someone shows it."""
    with _lock:
        everyone = cards()
        if len(everyone) >= MOST_CARDS:
            raise HTTPException(status_code=409, detail="There are too many cards")
        card = {
            "name": name, "slug": _slug(name, {c["slug"] for c in everyone}), "shown": False, "owner": owner,
            "lead": False, "image": "", "icon": "", "specialty": "", "region": "", "species": "",
            "number": min(999, max([int(c.get("number") or 0) for c in everyone], default=0) + 1),
            "degree": "hobby", "about": {"en": "", "de": ""}, "links": [],
        }
        content.put_card(card)
    return card


# ---------------------------------------------------------------- the API

router = APIRouter(prefix="/furcaster/api/cards", include_in_schema=False)
_furcaster = auth.require("furcaster")


def _no_store(payload: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(payload, status_code=status, headers={"Cache-Control": "no-store"})


def _view(card: Dict[str, Any], can: Set[str], user_id: str) -> Dict[str, Any]:
    out = {k: v for k, v in card.items() if k != "owner"}
    out["may"] = fields_for(card, can, user_id)
    out["mine"] = bool(user_id) and card.get("owner") == user_id
    if "card_facts" in can:
        out["owner"] = card.get("owner", "")
    return out


def _who(request: Request) -> str:
    info = permissions.session(request)
    return f"{info.get('name') or 'someone'} ({info.get('id') or info.get('via')})"


@router.get("")
def list_cards(request: Request, _role: str = Depends(_furcaster)) -> Response:
    """The cards this login may change something of."""
    can, user_id = permissions.of(request), permissions.session(request).get("id", "")
    found = [view for view in (_view(card, can, user_id) for card in cards()) if view["may"]]
    return _no_store({
        "cards": found,
        "may_add": "card_facts" in can,
        "may_ask": "card_own" in can and bool(user_id) and not any(card.get("owner") == user_id for card in cards()),
        "discord": bool(user_id),
        "me": user_id,
    })


@router.post("/mine")
def ask_for_card(request: Request, _role: str = Depends(_furcaster)) -> Response:
    permissions.require(request, "card_own")
    info = permissions.session(request)
    if not info.get("id"):
        raise HTTPException(status_code=403, detail="Log in with Discord for a card of your own")
    with _lock:
        if any(card.get("owner") == info["id"] for card in cards()):
            raise HTTPException(status_code=409, detail="You have a card already")
        card = _add(info["name"] or "Furcaster", info["id"])
    logger.info("Furcaster card %s asked for by %s", card["slug"], _who(request))
    return _no_store(_view(card, permissions.of(request), info["id"]), status=201)


class NewCard(BaseModel):
    name: str = Field(min_length=1, max_length=40, pattern=r"\S")


@router.post("")
def add_card(body: NewCard, request: Request, _role: str = Depends(_furcaster)) -> Response:
    permissions.require(request, "card_facts")
    card = _add(" ".join(body.name.split()))
    logger.info("Furcaster card %s added by %s", card["slug"], _who(request))
    return _no_store(_view(card, permissions.of(request), permissions.session(request).get("id", "")), status=201)


@router.put("/{slug}")
def put_card(slug: str, body: CardIn, request: Request, _role: str = Depends(_furcaster)) -> Response:
    can, user_id = permissions.of(request), permissions.session(request).get("id", "")
    card = change(slug, body, can, user_id)
    logger.info("Furcaster card %s changed by %s: %s", slug, _who(request), ", ".join(sorted(body.model_fields_set)))
    return _no_store(_view(card, can, user_id))


@router.delete("/{slug}")
def delete_card(slug: str, request: Request, _role: str = Depends(_furcaster)) -> Response:
    permissions.require(request, "card_facts")
    if not content.delete_card(slug):
        raise HTTPException(status_code=404, detail="No such card")
    logger.info("Furcaster card %s removed by %s", slug, _who(request))
    return _no_store({"deleted": slug})


def _face_of(webp: bytes) -> bytes:
    """The upper middle of a card picture, square: where a face mostly is."""
    with Image.open(io.BytesIO(webp)) as image:
        side = min(image.size)
        left, top = (image.width - side) // 2, (image.height - side) // 5
        out = io.BytesIO()
        image.crop((left, top, left + side, top + side)).save(out, "PNG")
    return out.getvalue()


def _store_picture(data: bytes, which: str) -> Dict[str, Any]:
    kept = images.store(data, PICTURES[which], max_pixels=40_000_000, formats=("JPEG", "PNG", "WEBP"))
    out = {"url": kept["url"]}
    if which == "card":
        # A face to go with it, for whoever has none yet.
        webp = content.get_image(str(kept["id"]))
        out["face"] = images.store(_face_of(webp[0]), PICTURES["face"])["url"] if webp else ""
    return out


@router.post("/{slug}/picture")
async def upload_picture(
    slug: str,
    request: Request,
    which: str = Query(..., pattern="^(card|face)$"),
    _role: str = Depends(_furcaster),
) -> Response:
    """The file itself as the body. It is on the card once the card is saved."""
    user_id = permissions.session(request).get("id", "")
    if "image" not in fields_for(_find(slug), permissions.of(request), user_id):
        raise HTTPException(status_code=403, detail="Your role may not change this card")
    allowed, _left, retry = upload_limiter.check(user_id or ratelimit.client_key(request))
    if not allowed:
        raise HTTPException(status_code=429, detail=f"Too many pictures. Wait {retry // 60 + 1} minutes.")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > MAX_UPLOAD:
            raise HTTPException(status_code=413, detail=f"At most {MAX_UPLOAD // (1024 * 1024)} MB")
    try:
        kept = await run_in_threadpool(_store_picture, bytes(data), which)
    except images.ImageError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    logger.info("Furcaster card %s: a %s picture uploaded by %s", slug, which, _who(request))
    return _no_store(kept, status=201)
