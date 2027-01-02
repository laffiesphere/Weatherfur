"""Pictures uploaded in the admin, made into WebP (2026-11-21).

An event has a logo (its card on the front page, "Trusted by") and may have
a cover photo (the top of its own page). Whatever comes in -- a phone's
JPEG, a PNG with transparency, a GIF -- leaves as one WebP of a sensible
size, turned the right way up, without its EXIF data (a phone photo carries
where it was taken). Kept in the admin's database (``app/content.py``) and
served at ``/uploads/<id>.webp``; the id is the picture's own hash, so the
same picture twice is one file, and an address never changes its picture.
"""

from __future__ import annotations

import hashlib
import io
from typing import Dict, Optional, Sequence, Tuple

from PIL import Image, ImageOps, UnidentifiedImageError

from app import content

#: Largest upload taken at all, and the most pixels decoded.
MAX_BYTES = 25 * 1024 * 1024
MAX_PIXELS = 60_000_000

#: kind -> (longest side for a logo / the box a cover fits in, quality)
KINDS: Dict[str, Tuple[Tuple[int, int], int]] = {
    "logo": ((640, 640), 88),
    "cover": ((2400, 1400), 80),
    # Fanart (the mascot page, now in legacy/mascot-page, 2026-12-13): an artist's piece, sharp on a big
    # screen, and the owner's reference sheets, a bit larger and finer, since
    # artists zoom in on them for the details.
    "fanart": ((2000, 2000), 85),
    "fanart-ref": ((2560, 2560), 90),
    # A furcaster's card, and their face beside a warning (app/desk/furcards.py).
    "furcard": ((960, 1200), 86),
    "furface": ((320, 320), 86),
}


#: kind -> the smallest picture taken, (width, height) in pixels (2026-12-13).
#: A cover is stretched across the whole width of its page, so a small one
#: comes out blurred: IberconTest's 532 x 375 photo did on a 1920 px screen.
#: 1600 px across stays sharp on a full HD screen (shown at most 1.2 times
#: its size); 400 px high is enough for the strip the page crops it to.
MIN_SIZE: Dict[str, Tuple[int, int]] = {
    "cover": (1600, 400),
    # A fanart piece fills a gallery tile and opens full size on a click.
    "fanart": (600, 600),
}


#: Cut to their box, not only made to fit in it.
CROPPED = ("furface",)


class ImageError(ValueError):
    pass


def too_small(kind: str, width: int, height: int) -> Optional[str]:
    """Why a picture of this size is too small for its kind, or None if it is
    big enough. Shared by the upload (below) and the admin's list of pictures."""
    if kind not in MIN_SIZE:
        return None
    least_w, least_h = MIN_SIZE[kind]
    if width >= least_w and height >= least_h:
        return None
    return (
        f"This picture is {width} x {height} pixels. A {kind} needs at least "
        f"{least_w} x {least_h}, or it looks blurred across the page."
    )


def convert(
    data: bytes, kind: str, *, max_pixels: int = MAX_PIXELS, formats: Optional[Sequence[str]] = None
) -> Tuple[bytes, int, int]:
    """The upload as WebP, and its size. ImageError says what is wrong.

    ``max_pixels`` and ``formats`` narrow what is decoded: a picture another
    instance offers the hub (app/hub/federation.py) must be a WebP, and small."""
    if kind not in KINDS:
        raise ImageError(f"kind is one of {', '.join(KINDS)}")
    if not data:
        raise ImageError("The file is empty")
    if len(data) > MAX_BYTES:
        raise ImageError(f"At most {MAX_BYTES // (1024 * 1024)} MB")
    box, quality = KINDS[kind]
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    allowed = list(formats) if formats else None
    try:
        with Image.open(io.BytesIO(data), formats=allowed) as probe:
            if probe.width * probe.height > max_pixels:
                raise ImageError("That picture has too many pixels")
            probe.verify()
        image = Image.open(io.BytesIO(data), formats=allowed)
        image.seek(0)  # an animation: its first frame
        image.load()
    except ImageError:
        raise
    except Image.DecompressionBombError as exc:
        raise ImageError("That picture has too many pixels") from exc
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        if allowed:
            raise ImageError(f"Not a {' or '.join(allowed)} picture") from exc
        raise ImageError("Not a picture this server can read: use JPEG, PNG, WebP or GIF (not HEIC)") from exc
    image = ImageOps.exif_transpose(image)
    # Checked after turning it upright: a phone's portrait photo is stored
    # sideways, and its width is only known once it stands the right way.
    small = too_small(kind, image.width, image.height)
    if small:
        raise ImageError(small)
    has_alpha = image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info)
    image = image.convert("RGBA" if has_alpha else "RGB")
    if kind in CROPPED:
        image = ImageOps.fit(image, box, Image.Resampling.LANCZOS)
    else:
        image.thumbnail(box, Image.Resampling.LANCZOS)
    out = io.BytesIO()
    image.save(out, "WEBP", quality=quality, method=6)
    return out.getvalue(), image.width, image.height


def store(data: bytes, kind: str, name: str = "", **narrow: object) -> Dict[str, object]:
    """Convert, keep, and say where it is."""
    webp, width, height = convert(data, kind, **narrow)  # type: ignore[arg-type]
    image_id = hashlib.sha256(webp).hexdigest()[:24]
    content.put_image(image_id, kind, webp, width, height, name)
    return {
        "id": image_id,
        "url": f"/uploads/{image_id}.webp",
        "kind": kind,
        "width": width,
        "height": height,
        "bytes": len(webp),
        "uploaded_bytes": len(data),
    }
