"""A con's own logo, banner and colours (2026-12-28, app/signup/applications.py).

With the link to its event a con uploads pictures and picks colours. Nothing
of it is public before the admin says yes:

* A picture is made into WebP at once (app/images.py, with narrower limits:
  strangers upload here) and waits in a table of its own, ``pending_images``.
  Only the holder of the con's link and the admin can see it there.
* It already has the address it will have, ``/uploads/<id>.webp`` (the id is
  its hash), so the application just names it. Until ``publish`` moves it to
  the public pictures, on approval, that address finds nothing.
* An application may only name pictures it uploaded itself, or what its page
  shows already.

What is not used is dropped (``sweep``): with the request it belongs to, or
after a day.
"""

from __future__ import annotations

import hashlib
import re
import threading
import time
from typing import Any, Dict, Iterable, List, Optional

from app import content, images
from app.cons import look

#: What an application says about its looks, and what holds without a word.
EMPTY: Dict[str, Any] = {"logo": "", "cover": "", "cover_focus": 50, "cover_credit": "", "style": "", "accent": "", "ground": ""}
FIELDS = tuple(EMPTY)
COLOURS = ("style", "accent", "ground")
COVER = ("cover", "cover_focus", "cover_credit")

MAX_BYTES = 12 * 1024 * 1024
MAX_PIXELS = 50_000_000
FORMATS = ("JPEG", "PNG", "WEBP", "GIF")
#: Pictures one application keeps waiting; the oldest unused goes first.
MAX_EACH = 8
#: All that wait together.
MAX_WAITING = 150 * 1024 * 1024
UNUSED_S = 86400

ADDRESS = re.compile(r"^/uploads/([0-9a-f]{24})\.webp$")
HEX = re.compile(r"^#[0-9a-f]{6}$")

#: One picture is worked on at a time: a large one takes 200 MB while it is.
_working = threading.Lock()


class LookError(ValueError):
    """Something about the picture or the colours: the text says what."""


def of(item: Dict[str, Any]) -> Dict[str, Any]:
    """The looks of an application, also of one from before there were any."""
    return {key: item[key] if item.get(key) is not None else empty for key, empty in EMPTY.items()}


def of_event(event: Any) -> Dict[str, Any]:
    """What an event's page wears now."""
    worn = dict(event.look or ())
    return {
        "logo": event.partner.logo, "cover": event.cover_image,
        "cover_focus": event.cover_focus if event.cover_image else 50,
        "cover_credit": event.cover_credit if event.cover_image else "",
        "style": worn.get("style", ""), "accent": worn.get("accent", ""), "ground": worn.get("ground", ""),
    }


# ---------------------------------------------------------------- pictures


def keep(app_id: str, data: bytes, kind: str, used: Iterable[str] = ()) -> Dict[str, Any]:
    """A picture somebody uploaded: made ready, and waiting. ``used``: the
    addresses the application names already. Raises images.ImageError."""
    with _working:
        webp, width, height = images.convert(data, kind, max_pixels=MAX_PIXELS, formats=FORMATS)
        picks = look.suggest(webp)
    image_id = hashlib.sha256(webp).hexdigest()[:24]
    rows = [r for r in content.pending_images() if (r["app"], r["id"]) != (app_id, image_id)]
    if sum(r["bytes"] for r in rows) + len(webp) > MAX_WAITING:
        raise LookError("Too many pictures are waiting. Please try again in a few days.")
    named = _ids(used)
    spare = sorted((r for r in rows if r["app"] == app_id and r["id"] not in named), key=lambda r: r["created"])
    mine = sum(1 for r in rows if r["app"] == app_id)
    for row in spare[: max(0, mine + 1 - MAX_EACH)]:
        content.drop_pending_image(app_id, row["id"])
    content.put_pending_image(app_id, image_id, kind, webp, width, height)
    return {"address": f"/uploads/{image_id}.webp", "width": width, "height": height, "picks": picks}


def picture(app_id: str, address: str) -> Optional[bytes]:
    """The bytes of a picture an application may name: one that waits, or one
    that is public anyway."""
    found = ADDRESS.match(address or "")
    if not found:
        return None
    waiting = content.pending_image(app_id, found.group(1))
    return waiting[1] if waiting else look.picture(address)


def _ids(addresses: Iterable[str]) -> List[str]:
    return [m.group(1) for a in addresses if (m := ADDRESS.match(a or ""))]


def publish(app_id: str, looks: Dict[str, Any]) -> None:
    """The pictures the admin said yes to, where everyone can see them."""
    for key in ("logo", "cover"):
        for image_id in _ids([looks[key]]):
            if waiting := content.pending_image(app_id, image_id):
                kind, data, width, height = waiting
                content.put_image(image_id, kind, data, width, height, "from the con")
                content.drop_pending_image(app_id, image_id)


def sweep(items: List[Dict[str, Any]], now: Optional[float] = None) -> None:
    """Forget the pictures nobody will ask for again."""
    now = now or time.time()
    known = {i["id"]: i for i in items if i["status"] in ("open", "approved")}
    for row in content.pending_images():
        item = known.get(row["app"])
        if item is not None:
            source = item if item["status"] == "open" else item.get("pending") or {}
            if row["id"] in _ids([of(source)["logo"], of(source)["cover"]]) or now - row["created"] < UNUSED_S:
                continue
        content.drop_pending_image(row["app"], row["id"])


# ---------------------------------------------------------------- what the con says


def read(body: Any, app_id: str, old: Dict[str, Any], shown: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """The looks in ``body`` (applications.DetailsIn), checked. What it does
    not name stays as in ``old``; ``shown`` is what the page wears now."""
    old = of(old)
    out = {key: old[key] if getattr(body, key) is None else getattr(body, key) for key in FIELDS}
    for key, what in (("logo", "logo"), ("cover", "banner")):
        address = str(out[key]).strip()
        if address and address not in (old[key], (shown or old)[key]):
            found = ADDRESS.match(address)
            waiting = content.pending_image(app_id, found.group(1)) if found else None
            if not waiting or waiting[0] != key:
                raise LookError(f"The {what} is no longer here. Please upload it again.")
        out[key] = address
    out["cover_focus"] = max(0, min(100, int(out["cover_focus"])))
    out["cover_credit"] = " ".join(re.sub(r"[\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069]", " ", str(out["cover_credit"])).split())[:120]
    if not out["cover"]:
        out.update(cover_focus=50, cover_credit="")
    for key in COLOURS:
        out[key] = str(out[key]).strip().lower()
    if not out["style"]:
        out.update(accent="", ground="")
    elif out["style"] not in look.STYLES or not HEX.match(out["accent"]):
        raise LookError("Pick the colours once more.")
    elif not HEX.match(out["ground"]):
        out["ground"] = out["accent"]
    return out


def into(raw: Dict[str, Any], looks: Dict[str, Any], fields: Iterable[str]) -> None:
    """The named ``fields`` of ``looks`` into an event's entry; all else in it
    stays as the admin has it."""
    fields = set(fields)
    if "logo" in fields:
        partner = dict(raw.get("partner") or {})
        partner.pop("logo", None)
        if looks["logo"]:
            partner["logo"] = looks["logo"]
        raw["partner"] = partner
        if not partner:
            raw.pop("partner")
    if fields & set(COVER):
        cover = raw.get("cover") or {}
        cover = dict(cover) if isinstance(cover, dict) else {"image": cover}
        for key, name in (("cover", "image"), ("cover_focus", "focus"), ("cover_credit", "credit")):
            if key in fields:
                cover[name] = looks[key]
        raw["cover"] = cover
        if not cover.get("image"):
            raw.pop("cover")
    if fields & set(COLOURS):
        raw["look"] = {key: looks[key] for key in COLOURS}
        if not looks["style"]:
            raw.pop("look")


def worn(looks: Dict[str, Any]) -> Any:
    return look.parse({key: looks.get(key) for key in COLOURS})


def shades(looks: Dict[str, Any]) -> Dict[str, Dict[str, str]]:
    """A page in these colours in five of them, by day and by night, for a
    small preview."""
    chosen = dict(worn(looks))
    plain = {"night": dict(ground=look.NIGHT["950"], strong=look.NIGHT["100"], button="#6fa8ff", ink="#0b1220"),
             "day": dict(ground=look.SKY[1], strong=look.DAY["100"], button="#2f6fdb", ink="#ffffff")}
    if not chosen:
        return plain
    tokens = look.palette(chosen)
    for name in plain:
        t = tokens[name]
        plain[name].update(ground=t.get("--n-950", plain[name]["ground"]), strong=t.get("--n-100", plain[name]["strong"]),
                           button=t["--blue"], ink=t["--accent-ink"])
    return plain
