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
}


class ImageError(ValueError):
    pass


def convert(
    data: bytes, kind: str, *, max_pixels: int = MAX_PIXELS, formats: Optional[Sequence[str]] = None
) -> Tuple[bytes, int, int]:
    """The upload as WebP, and its size. ImageError says what is wrong.

    ``max_pixels`` and ``formats`` narrow what is decoded: a picture another
    instance offers the hub (app/federation.py) must be a WebP, and small."""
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
    has_alpha = image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info)
    image = image.convert("RGBA" if has_alpha else "RGB")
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
