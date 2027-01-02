"""An event's own colours (app/cons/look.py)."""

import io

import pytest
from PIL import Image

from app.cons import events, look
from tests.test_kiosk_settings import _raw

#: The hard ones: too dark, too bright, grey, neon.
PICKS = ("#000000", "#ffffff", "#808080", "#1d130a", "#e1bc40", "#00ff00", "#0000ff", "#ff05cd")


def _photo(*stripes, mode="RGB"):
    image = Image.new(mode, (40 * len(stripes), 20))
    for i, colour in enumerate(stripes):
        image.paste(colour, (40 * i, 0, 40 * (i + 1), 20))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def test_a_look_is_read_and_a_wrong_one_is_dropped():
    event = events._parse_event(_raw(look={"style": "glow", "accent": "#D75D21", "ground": "#314b77"}))  # noqa: SLF001
    assert dict(event.look) == {"style": "glow", "accent": "#d75d21", "ground": "#314b77"}
    for wrong in (None, "red", {}, {"style": "glow"}, {"style": "loud", "accent": "#d75d21"},
                  {"style": "tint", "accent": "red;}body{display:none"}):
        assert events._parse_event(_raw(look=wrong)).look == ()  # noqa: SLF001


@pytest.mark.parametrize("style", look.STYLES)
@pytest.mark.parametrize("accent", PICKS)
@pytest.mark.parametrize("ground", PICKS)
def test_no_pick_makes_a_page_unreadable(style, accent, ground):
    made = look.palette({"style": style, "accent": accent, "ground": ground})
    for name, neutral in (("night", look.NIGHT), ("day", look.DAY)):
        tokens = made[name]
        n = {step: tokens.get(f"--n-{step}", value) for step, value in neutral.items()}
        assert look.contrast(tokens["--accent-ink"], tokens["--blue"]) >= 4.5
        assert look.contrast(tokens["--blue"], n["900"]) >= 4.5
        assert look.contrast(n["200"], n["900"]) >= 7
        # Quiet text reads as well as it does in the site's own colours.
        assert look.contrast(n["400"], n["900"]) >= look.contrast(neutral["400"], neutral["900"]) - 0.4
    if style == "glow":
        quiet = made["night"]["--n-400"]
        for light in look.glow({"accent": accent, "ground": ground}):
            assert look.contrast(quiet, light) >= 4.3


def test_the_cover_gives_its_average_its_ends_and_its_strong_colours():
    found = look.suggest(_photo("#000000", "#ffffff", "#e2571e", "#e2571e", "#2050c0"))
    assert found["dark"] == "#000000" and found["bright"] == "#ffffff"
    assert [round(look.lch(c)[2], -1) for c in found["strong"]] == [round(look.lch(c)[2], -1) for c in ("#e2571e", "#2050c0")]
    assert found["accent"] == found["strong"][0]
    # Yellow makes a muddy ground: the blue after it is suggested instead.
    sunset = look.suggest(_photo("#d75d21", "#d75d21", "#d75d21", "#e1bc40", "#e1bc40", "#314b77"))
    assert sunset["accent"] == sunset["strong"][0] and abs(look.lch(sunset["ground"])[2] - look.lch("#314b77")[2]) < 5
    # A see-through part is not a colour; a grey photo has no strong one.
    assert look.suggest(_photo((255, 0, 0, 0), (0, 80, 200, 255), mode="RGBA"))["strong"] == ["#0050c8"]
    assert look.suggest(_photo("#444444", "#bbbbbb"))["strong"] == []
    assert look.suggest(_photo((1, 2, 3, 0), mode="RGBA"))["accent"] is None


def test_only_an_upload_is_read_for_its_colours():
    for address in (None, "", "https://example.org/a.webp", "/uploads/../x.webp", "/partners/gdakon.webp", "/uploads/none.webp"):
        assert look.picture(address) is None


def test_the_look_is_in_the_page_only_when_there_is_one():
    page = "<head><title>x</title></head>"
    assert look.dress(page, ()) == page
    worn = look.dress(page, look.parse({"style": "tint", "accent": "#d75d21"}))
    assert '<style id="event-look">:root{' in worn and worn.endswith("</style>\n</head>")


def test_an_event_page_says_its_own_name():
    for short, word in (("MFF", "MFF"), ("NFC 2027", "NFC"), ("EF31", "EF31"), ("Test Dance Night Berlin", ""), ("2027", "")):
        assert events._parse_event(_raw(short_name=short)).wordmark == word  # noqa: SLF001

    from app.routes import pages

    page = pages._event_html("index.html", events._parse_event(_raw(short_name="A<b>&C"))).body.decode()  # noqa: SLF001
    assert "Weather<b>A&lt;b&gt;&amp;C</b><small>weatherfur</small>" in page
    plain = pages._event_html("index.html", events._parse_event(_raw(short_name="A Dance Night"))).body.decode()  # noqa: SLF001
    assert pages.WORDMARK in plain


def test_the_index_hues_are_the_index_bands():
    from app.weather.fsi import BANDS

    for _min, _key, colour in BANDS:
        hue = look.lch(colour)[2]
        assert min(abs((hue - h + 180) % 360 - 180) for h in look.INDEX_HUES) < 2


@pytest.mark.parametrize("pick", ("#f97316", "#ff8a3d", "#e89648", "#40ad3e", "#ffd633", "#f13ca3", "#d9363e"))
def test_an_accent_in_an_index_hue_is_worn_quietly(pick):
    for name in ("night", "day"):
        accent = look.lch(look.palette({"style": "accent", "accent": pick, "ground": pick})[name]["--blue"])
        assert accent[1] <= look.QUIET + 0.01


@pytest.mark.parametrize("pick", ("#314b77", "#18356c", "#2f6fdb", "#8b5cf6", "#0891b2"))
def test_an_accent_clear_of_the_index_keeps_its_colour(pick):
    accent = look.lch(look.palette({"style": "accent", "accent": pick, "ground": pick})["night"]["--blue"])
    assert accent[1] >= min(look.lch(pick)[1], 0.08) - 0.01


def test_an_event_page_loads_in_its_final_shape():
    from datetime import datetime, timedelta, timezone

    from app.routes import pages

    def page(start, kind="home", **own):
        first = datetime.now(timezone.utc).date() + timedelta(days=start)
        event = events._parse_event(_raw(name="Con <One>", start=f"{first}", end=f"{first + timedelta(days=1)}", **own))  # noqa: SLF001
        return pages._event_html("index.html", event, kind).body.decode(), event  # noqa: SLF001

    near, event = page(1, partner={"logo": "/uploads/own.png"})
    assert 'id="title">Con &lt;One&gt;</h1>' in near
    assert 'aria-hidden="true"><img class="ov-logo" id="ev-logo" alt="" src="/uploads/own.png">' in near
    assert '<body class="event-page has-look" data-page="home">' in near
    assert f'class="skeleton" id="skeleton" data-days="{min(4, len(event.days()))}"' in near
    assert '<body class="event-page" data-page="maps">' in page(200, "maps")[0]
    pages.warned[event.slug] = True  # noqa: SLF001
    try:
        assert 'class="skeleton is-warned"' in page(1)[0]
    finally:
        pages.warned.clear()  # noqa: SLF001
