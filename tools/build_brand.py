#!/usr/bin/env python3
"""Build the site's logo files from the two drawings in media/.

    media/logo.png        the logo: WEATHER, the face, the clouds, FUR and .org
    media/logo_empty.png  the same without the name; a green box marks where
                          a name goes (the front page puts an event's there)

Both are black ink on a transparent square. Everything below is made from
them, so a redrawn logo only needs this script run again:

    static/brand/logo.svg             the whole logo, black ink
    static/brand/logo-inverted.svg    the same in white, for dark backgrounds
    static/brand/logo-blank.svg       without the name (+ -inverted)
    static/brand/logo-name.svg        only the name, cut to the name's area
    static/brand/mark.svg             the face alone, lines a little bolder,
                                      for small places (+ -inverted); the
                                      stump of the shoulder line cut off
                                      (trim_face)
    static/brand/logo-1024.png        the logo as a picture, for places that
                                      take no SVG: Discord, GitHub (+ -inverted)
    static/brand/mail-logo.png        the logo on a sky tile, sent inside the
                                      site's emails
    static/brand/icon-192.png, icon-512.png, icon-maskable-512.png
                                      home screen icons (site.webmanifest)
    static/brand/mark-mosaic.svg      the mark twice on a tile: the foil on the
                                      furcaster cards (a mask)
    static/icon.svg                   the tab icon: the face, black, or white
                                      when the browser is dark
    static/favicon.ico                16, 32 and 48 px for old browsers
    static/apple-touch-icon.png       180 px for iPhones

Why SVG: the logo is lines, and as curves it is sharp at every size and
smaller than any picture of it (about 35 kB). PNG and ICO are only made where
a platform asks for them.

Why the face alone for small sizes: at 32 px the lettering is grey mush;
the face still reads. Its lines are drawn bolder the smaller it gets (BOLDER),
or they would fade to a hairline.

Needs numpy, scipy, Pillow and potracer (pip install potracer); the site
does not:

    python tools/build_brand.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import potrace
from PIL import Image
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
MEDIA = ROOT / "media"
STATIC = ROOT / "static"
BRAND = STATIC / "brand"

BLACK, WHITE = "#000", "#fff"
#: The face, in the drawing's own pixels (left, top, right, bottom): a shape
#: belongs to the mark when most of it lies inside, so the bottoms of the
#: WEATHER letters and the sun stay out.
FACE = (95, 320, 1345, 1200)
#: Where the name may go: the green box, and above and right of it the parts
#: of FUR and .org that reach out of it. The name layer is cut to this.
NAME_AREA = (340, 1100, 1600, 1677)
#: Pixels added round every line of the mark, by the size it is shown at.
BOLDER = {16: 20, 32: 12, 48: 9, "svg": 10, 180: 3, 192: 3, 512: 0}


# ------------------------------------------------------------------ reading


def ink(path: Path) -> np.ndarray:
    """True where the drawing has black ink (the green box is not ink)."""
    rgba = np.asarray(Image.open(path).convert("RGBA"))
    return (rgba[..., 3] > 127) & (rgba[..., :3].mean(axis=-1) < 100)


def shapes_inside(drawing: np.ndarray, box) -> np.ndarray:
    """The connected shapes of ``drawing`` that lie mostly inside ``box``, cut
    to it (the face's outline runs on into the big cloud below)."""
    left, top, right, bottom = box
    labels, count = ndimage.label(drawing)
    inside = np.zeros(drawing.shape, bool)
    inside[top:bottom, left:right] = True
    total = ndimage.sum(drawing, labels, range(1, count + 1))
    within = ndimage.sum(drawing & inside, labels, range(1, count + 1))
    keep = [i + 1 for i in range(count) if total[i] and within[i] / total[i] >= 0.5]
    return np.isin(labels, keep) & inside


def shapes_not_in(drawing: np.ndarray, other: np.ndarray) -> np.ndarray:
    """Shapes of ``drawing`` that are mostly missing from ``other``: the name,
    which is the logo less the blank logo. Whole shapes, so no edge is cut."""
    labels, count = ndimage.label(drawing)
    total = ndimage.sum(drawing, labels, range(1, count + 1))
    missing = ndimage.sum(drawing & ~other, labels, range(1, count + 1))
    keep = [i + 1 for i in range(count) if total[i] and missing[i] / total[i] > 0.5]
    return np.isin(labels, keep)


def square(drawing: np.ndarray, margin: float) -> np.ndarray:
    """The ink's bounding box, made square and given ``margin`` (a share of
    the side) all round."""
    rows, cols = np.where(drawing)
    cut = drawing[rows.min() : rows.max() + 1, cols.min() : cols.max() + 1]
    side = max(cut.shape)
    pad = int(side * margin)
    out = np.zeros((side + 2 * pad, side + 2 * pad), bool)
    top = pad + (side - cut.shape[0]) // 2
    left = pad + (side - cut.shape[1]) // 2
    out[top : top + cut.shape[0], left : left + cut.shape[1]] = cut
    return out


def bolder(drawing: np.ndarray, pixels: int) -> np.ndarray:
    return ndimage.binary_dilation(drawing, iterations=pixels) if pixels else drawing


def trim_face(face: np.ndarray) -> np.ndarray:
    """The face without the stump of the shoulder line (2026-12-21, the owner:
    "something pokes out at the bottom left of the head"). Cutting the face
    out of the logo at FACE's bottom edge leaves the left shoulder's curve
    ending in a flat cut under the neck. The curve is joined to the neck fur
    (the short stroke under the zigzag) at about (437, 1100) of the drawing:
    the join is cut, the stump (now a shape of its own) is dropped, and the
    stroke it hung on gets a round end again. In the drawing's own pixels, so
    a redrawn logo needs these numbers looked at again."""
    cut = face.copy()
    cut[1085:1140, 428:446] = False  # the join
    labels, _ = ndimage.label(cut)
    stump = labels[1199, 290]  # the curve where FACE's bottom edge cut it
    if not stump:
        return face  # a redrawn logo: nothing there, nothing to cut
    out = cut & (labels != stump)
    # The neck stroke's end was flat where the join was: opened with a disc
    # (on a wide window, so the edges of the window do not eat the ink) and
    # taken back only for the end.
    r = 14
    yy, xx = np.ogrid[-r : r + 1, -r : r + 1]
    window = (slice(980, 1230), slice(380, 600))
    opened = out.copy()
    opened[window] = ndimage.binary_opening(out[window], structure=(xx**2 + yy**2 <= r * r))
    end = (slice(1085, 1140), slice(425, 485))
    out[end] = opened[end]
    return out


# ------------------------------------------------------------------ SVG


def trace(drawing: np.ndarray) -> str:
    """The ink as one SVG path (potrace: smooth curves round the pixels)."""
    # potracer traces the False pixels, hence the ~.
    curves = potrace.Bitmap(~drawing).trace(turdsize=8, alphamax=1.0, opticurve=True, opttolerance=0.2)

    def num(value: float) -> str:
        return f"{value:.1f}".rstrip("0").rstrip(".")

    parts = []
    for curve in curves:
        start = curve.start_point
        parts.append(f"M{num(start.x)} {num(start.y)}")
        for seg in curve.segments:
            end = seg.end_point
            if seg.is_corner:
                parts.append(f"L{num(seg.c.x)} {num(seg.c.y)}L{num(end.x)} {num(end.y)}")
            else:
                parts.append(
                    f"C{num(seg.c1.x)} {num(seg.c1.y)} {num(seg.c2.x)} {num(seg.c2.y)} {num(end.x)} {num(end.y)}"
                )
        parts.append("Z")
    return "".join(parts)


def svg(path: str, width: int, height: int, fill: str, title: str = "Weatherfur", style: str = "") -> str:
    # evenodd: the inside of a closed line (the face, the letters) is a hole.
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">'
        f"<title>{title}</title>{style}"
        f'<path fill="{fill}" fill-rule="evenodd" d="{path}"/></svg>\n'
    )


def write_pair(name: str, path: str, width: int, height: int) -> None:
    """``name``.svg in black and ``name``-inverted.svg in white."""
    (BRAND / f"{name}.svg").write_text(svg(path, width, height, BLACK))
    (BRAND / f"{name}-inverted.svg").write_text(svg(path, width, height, WHITE))


# ------------------------------------------------------------------ pictures


def picture(drawing: np.ndarray, size: int, ink_colour, paper=None, scale: float = 1.0) -> Image.Image:
    """``drawing`` at ``size`` px: ink on ``paper`` (None: transparent),
    shrunk to ``scale`` of the side and centred (room for a mask's circle)."""
    inner = max(1, round(size * scale))
    alpha = Image.fromarray(drawing.astype(np.uint8) * 255).resize((inner, inner), Image.LANCZOS)
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    offset = (size - inner) // 2
    layer.paste(Image.new("RGBA", (inner, inner), ink_colour), (offset, offset), alpha)
    if paper is None:
        return layer
    out = Image.new("RGBA", (size, size), paper)
    out.alpha_composite(layer)
    return out


def rounded_tile(image: Image.Image, radius: float) -> Image.Image:
    """``image`` with its corners cut round: a tab icon that reads as a tile."""
    mask = Image.new("L", image.size, 0)
    from PIL import ImageDraw  # noqa: PLC0415

    ImageDraw.Draw(mask).rounded_rectangle((0, 0, image.width - 1, image.height - 1), radius * image.width, fill=255)
    out = Image.new("RGBA", image.size, (0, 0, 0, 0))
    out.paste(image, (0, 0), mask)
    return out


# ------------------------------------------------------------------ build


def main() -> None:
    BRAND.mkdir(exist_ok=True)
    logo = ink(MEDIA / "logo.png")
    blank = ink(MEDIA / "logo_empty.png")
    side = logo.shape[0]

    # The whole logo, the blank one and the name: one square, so they lie
    # exactly on top of each other.
    write_pair("logo", trace(logo), side, side)
    write_pair("logo-blank", trace(blank), side, side)
    left, top, right, bottom = NAME_AREA
    name = shapes_not_in(logo, blank)[top:bottom, left:right]
    (BRAND / "logo-name.svg").write_text(svg(trace(name), right - left, bottom - top, BLACK))

    # The face.
    face = square(trim_face(shapes_inside(logo, FACE)), margin=0.03)
    mark_path = trace(bolder(face, BOLDER["svg"]))
    write_pair("mark", mark_path, face.shape[1], face.shape[0])
    # The furcaster cards' foil: the mark twice per 74-unit tile, the second
    # offset half a tile (static/furcards.css, .tcg-mosaic), as a mask.
    scale = 33.6 / face.shape[1]
    (BRAND / "mark-mosaic.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 74 74">'
        f'<defs><path id="m" fill-rule="evenodd" d="{mark_path}"/></defs>'
        f'<g transform="translate(2 2) scale({scale:.5f})"><use xlink:href="#m"/></g>'
        f'<g transform="translate(38 38) scale({scale:.5f})"><use xlink:href="#m"/></g></svg>\n'
    )
    # The tab icon follows the browser: black ink, white in a dark browser.
    scheme = f"<style>path{{fill:{BLACK}}}@media (prefers-color-scheme:dark){{path{{fill:{WHITE}}}}}</style>"
    (STATIC / "icon.svg").write_text(svg(mark_path, face.shape[1], face.shape[0], BLACK, style=scheme))

    # Pictures. The logo on its own square, at 1024 px, transparent.
    picture(logo, 1024, (0, 0, 0, 255)).save(BRAND / "logo-1024.png", optimize=True)
    picture(logo, 1024, (255, 255, 255, 255)).save(BRAND / "logo-1024-inverted.png", optimize=True)
    # On top of the site's emails (app/signup/letters.py): on the day sky, so the black
    # lines also read where a mail program turns the page dark.
    tile = rounded_tile(Image.new("RGBA", (1024, 1024), "#b3cdec"), 0.146)
    tile.alpha_composite(picture(logo, 860, (0, 0, 0, 255)), (82, 82))
    tile.resize((240, 240), Image.LANCZOS).quantize(64).save(BRAND / "mail-logo.png", optimize=True)

    # Icons on white paper: a tab, a home screen and an app list are any
    # colour, and black lines on white read on all of them.
    black, paper = (0, 0, 0, 255), (255, 255, 255, 255)
    ico = [rounded_tile(picture(bolder(face, BOLDER[s]), s, black, paper, 0.92), 0.2) for s in (16, 32, 48)]
    ico[-1].save(STATIC / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)], append_images=ico[:-1])
    # iOS rounds the corners itself and wants no transparency.
    picture(bolder(face, BOLDER[180]), 180, black, paper, 0.86).convert("RGB").save(
        STATIC / "apple-touch-icon.png", optimize=True
    )
    for s in (192, 512):
        picture(bolder(face, BOLDER[s]), s, black, paper, 0.88).save(BRAND / f"icon-{s}.png", optimize=True)
    # Android may cut a maskable icon to a circle: the drawing keeps to the
    # middle 80 % (the "safe zone").
    picture(bolder(face, BOLDER[512]), 512, black, paper, 0.72).save(BRAND / "icon-maskable-512.png", optimize=True)

    for path in sorted([*BRAND.glob("*"), STATIC / "icon.svg", STATIC / "favicon.ico", STATIC / "apple-touch-icon.png"]):
        print(f"{path.relative_to(ROOT)}  {path.stat().st_size / 1024:.1f} kB")
    print(json.dumps({"name_area": NAME_AREA, "green_box": green_box(MEDIA / "logo_empty.png"), "side": side}))


def green_box(path: Path):
    """The green box of the blank logo (left, top, right, bottom), for the
    numbers in home.css."""
    rgba = np.asarray(Image.open(path).convert("RGBA")).astype(int)
    green = (rgba[..., 1] > 180) & (rgba[..., 0] < 120) & (rgba[..., 2] < 120)
    rows, cols = np.where(green)
    return [int(cols.min()), int(rows.min()), int(cols.max()) + 1, int(rows.max()) + 1]


if __name__ == "__main__":
    main()
