"""The logo files (tools/build_brand.py) are there and the pages point at them."""

import json
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "static"


def test_the_manifest_names_icons_that_exist():
    manifest = json.loads((STATIC / "site.webmanifest").read_text())
    assert manifest["name"] == "Weatherfur"
    for icon in manifest["icons"]:
        assert (STATIC / icon["src"].lstrip("/")).is_file(), icon["src"]


def test_every_page_with_a_tab_icon_has_the_whole_set():
    for page in STATIC.glob("*.html"):
        html = page.read_text()
        if 'rel="icon"' not in html:
            continue
        for href in ("/favicon.ico", "/icon.svg", "/apple-touch-icon.png", "/site.webmanifest"):
            assert f'href="{href}"' in html, f"{page.name} lacks {href}"
            assert (STATIC / href.lstrip("/")).is_file()


def test_the_logo_comes_in_black_and_white():
    for name in ("logo", "logo-blank", "mark"):
        black = (STATIC / "brand" / f"{name}.svg").read_text()
        white = (STATIC / "brand" / f"{name}-inverted.svg").read_text()
        assert 'fill="#000"' in black and 'fill="#fff"' in white
        # The same drawing, only the colour differs.
        assert black.replace('fill="#000"', "") == white.replace('fill="#fff"', "")


def test_the_css_masks_exist():
    for name in ("logo-blank.svg", "logo-name.svg", "mark.svg", "mark-inverted.svg"):
        assert (STATIC / "brand" / name).is_file()
