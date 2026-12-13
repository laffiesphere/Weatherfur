"""The minimum size for cover photos (app/images.py MIN_SIZE, 2026-12-13)."""

import io

import pytest
from PIL import Image

from app import images


def picture(width: int, height: int) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), (120, 160, 200)).save(out, "PNG")
    return out.getvalue()


def test_a_small_cover_is_refused_with_its_size():
    # IberconTest's cover was this size and came out blurred.
    with pytest.raises(images.ImageError, match="532 x 375"):
        images.convert(picture(532, 375), "cover")


def test_a_big_enough_cover_is_taken():
    webp, width, height = images.convert(picture(1600, 400), "cover")
    assert webp and (width, height) == (1600, 400)


def test_logos_have_no_minimum():
    assert images.too_small("logo", 64, 64) is None
    images.convert(picture(64, 64), "logo")
