"""An event's own colours (2026-12-04).

The admin picks a style and two colours for an event, or takes them from its
cover photo; its page and its info kiosk then wear them. ``css()`` turns the
pick into the tokens of static/theme.css, and app/routes/pages.py writes them into the
page's head, so nothing flashes blue first.

A picked colour gives its hue and how strong it is, never its lightness: the
ground and the text keep the lightness of the neutral theme, and the accent is
moved until it reads on them. So no pick, however dark or bright, can make a
page unreadable, by day or by night. The index's own colours (green to pink)
are never touched: they mean something. And an accent whose hue is one of
theirs is worn quietly (2026-12-21, the owner: an event's orange and a bad
score's looked the same): it keeps its hue and loses most of its strength,
so a button never reads as a score. Blue, cyan and violet keep it all.

Colours are worked out in OKLCH, where the same lightness looks equally light
in every hue.
"""

from __future__ import annotations

import io
import math
import re
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

from app import content

#: What an event may wear: only buttons and links in its colour; the ground
#: and the cards tinted too; or a glow of both colours behind the page as well.
STYLES = ("accent", "tint", "glow")

_HEX = re.compile(r"^#[0-9a-f]{6}$")

RGB = Tuple[float, float, float]
LCH = Tuple[float, float, float]

#: The neutral scale of static/theme.css, night and day: its lightness is kept.
NIGHT = {
    "950": "#0e1116", "900": "#13171d", "850": "#181d24", "800": "#1e242c", "700": "#2a313b",
    "600": "#3a434f", "400": "#8a94a2", "300": "#a9b2be", "200": "#d3d9e0", "100": "#eef1f4",
}
DAY = {
    "950": "#b3cdec", "900": "#ecf3fc", "850": "#d8e7f7", "800": "#d2e2f4", "700": "#9dbbdb",
    "600": "#9fb4ca", "400": "#5f6b7a", "300": "#4b5563", "200": "#2a3340", "100": "#0f1720",
}
#: The day sky behind the page, top to bottom.
SKY = ("#8fb6e6", "#b3cdec", "#d6e6f6")

#: How much colour each step of the scale may carry: the ground most, the
#: text next to none.
NIGHT_CHROMA = {"950": 0.026, "900": 0.03, "850": 0.032, "800": 0.036, "700": 0.04, "600": 0.04,
                "400": 0.03, "300": 0.024, "200": 0.014, "100": 0.008}
DAY_CHROMA = {"950": 0.06, "900": 0.014, "850": 0.026, "800": 0.032, "700": 0.06, "600": 0.045,
              "400": 0.03, "300": 0.03, "200": 0.028, "100": 0.022}

#: The index's hues (app/weather/fsi.py, BANDS, in OKLCH: green, yellow, orange,
#: pink) and the red of a warning between pink and orange.
INDEX_HUES = (143.0, 134.0, 94.0, 51.0, 351.0, 25.0)
#: An accent this close to one of them (degrees) keeps only QUIET of its
#: strength; from NEAR to FAR away more and more of it; past FAR all of it.
NEAR, FAR = 18.0, 40.0
QUIET = 0.05

#: Text on its ground (WCAG AA).
READABLE = 4.5
#: A pick with less colour than this is a grey: it has no hue to give.
GREY = 0.012


# ---------------------------------------------------------------- colour


def parse(raw: Any) -> Tuple[Tuple[str, str], ...]:
    """An event's ``look``; anything unknown is dropped, never fatal."""
    if not isinstance(raw, dict):
        return ()
    style = str(raw.get("style") or "").strip().lower()
    accent = str(raw.get("accent") or "").strip().lower()
    ground = str(raw.get("ground") or "").strip().lower()
    if style not in STYLES or not _HEX.match(accent):
        return ()
    return (("style", style), ("accent", accent), ("ground", ground if _HEX.match(ground) else accent))


def _rgb(value: str) -> RGB:
    return tuple(int(value[i : i + 2], 16) / 255 for i in (1, 3, 5))  # type: ignore[return-value]


def _hex(rgb: RGB) -> str:
    return "#" + "".join(f"{round(max(0.0, min(1.0, c)) * 255):02x}" for c in rgb)


def _linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _gamma(c: float) -> float:
    return c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


_TO_LMS = np.array([[0.4122214708, 0.5363325363, 0.0514459929],
                    [0.2119034982, 0.6806995451, 0.1073969566],
                    [0.0883024619, 0.2817188376, 0.6299787005]])
_TO_LAB = np.array([[0.2104542553, 0.7936177850, -0.0040720468],
                    [1.9779984951, -2.4285922050, 0.4505937099],
                    [0.0259040371, 0.7827717662, -0.8086757660]])
_FROM_LAB = np.linalg.inv(_TO_LAB)
_FROM_LMS = np.linalg.inv(_TO_LMS)


def _lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB (0 to 1, last axis) as OKLab."""
    linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    return np.cbrt(linear @ _TO_LMS.T) @ _TO_LAB.T


def lch(value: str) -> LCH:
    light, a, b = _lab(np.array(_rgb(value)))
    return float(light), float(math.hypot(a, b)), math.degrees(math.atan2(b, a)) % 360


def from_lch(light: float, chroma: float, hue: float) -> str:
    """The colour as hex; one a screen cannot show loses strength, not hue."""
    while True:
        angle = math.radians(hue)
        lab = np.array([light, chroma * math.cos(angle), chroma * math.sin(angle)])
        linear = ((lab @ _FROM_LAB.T) ** 3) @ _FROM_LMS.T
        if chroma <= 0.001 or (linear.min() >= -0.0005 and linear.max() <= 1.0005):
            return _hex(tuple(_gamma(max(0.0, float(c))) for c in linear))  # type: ignore[arg-type]
        chroma = max(0.0, chroma - 0.004)


def contrast(one: str, two: str) -> float:
    def luminance(value: str) -> float:
        r, g, b = (_linear(c) for c in _rgb(value))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    high, low = sorted((luminance(one), luminance(two)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def clear_of_index(colour: LCH) -> LCH:
    """The colour, quiet if its hue is one of the index's."""
    light, chroma, hue = colour
    away = min(abs((hue - h + 180) % 360 - 180) for h in INDEX_HUES)
    if away >= FAR or chroma <= QUIET:
        return colour
    share = max(0.0, (away - NEAR) / (FAR - NEAR))
    return light, QUIET + (chroma - QUIET) * share, hue


def _readable(colour: LCH, grounds: List[str], step: float) -> str:
    """The colour, made lighter (step > 0) or darker until it reads on every
    one of the grounds."""
    light, chroma, hue = colour
    while True:
        value = from_lch(light, chroma, hue)
        if min(contrast(value, g) for g in grounds) >= READABLE or light == (1.0 if step > 0 else 0.0):
            return value
        light = min(1.0, max(0.0, light + step))


# ---------------------------------------------------------------- the theme


def _scale(neutral: Dict[str, str], most: Dict[str, float], ground: LCH) -> Dict[str, str]:
    """The neutral scale in the ground's hue. A pale pick tints less than a
    strong one, and a grey one not at all."""
    share = 0.0 if ground[1] < GREY else min(1.0, 0.45 + ground[1] * 5)
    return {step: from_lch(lch(value)[0], most[step] * share, ground[2]) for step, value in neutral.items()}


def palette(look: Dict[str, str]) -> Dict[str, Dict[str, str]]:
    """Every token of the look, by night and by day."""
    accent, ground = clear_of_index(lch(look["accent"])), lch(look["ground"])
    tinted = look["style"] != "accent"
    night = _scale(NIGHT, NIGHT_CHROMA, ground) if tinted else dict(NIGHT)
    day = _scale(DAY, DAY_CHROMA, ground) if tinted else dict(DAY)

    out: Dict[str, Dict[str, str]] = {"night": {}, "day": {}}
    for name, scale, full in (("night", night, NIGHT), ("day", day, DAY)):
        tokens = out[name]
        if tinted:
            tokens.update({f"--n-{step}": value for step, value in scale.items()})
            tokens["--map-bg"] = scale["950"]
        if name == "night":
            tokens["--blue"] = _readable(accent, [scale["900"], scale["800"]], 0.01)
            tokens["--blue-soft"] = _readable((0.83, min(accent[1], 0.1), accent[2]), [scale["800"]], 0.01)
            tokens["--accent-ink"] = from_lch(0.18, min(accent[1], 0.03), accent[2])
        else:
            tokens["--blue"] = _readable(accent, [scale["850"], "#ffffff"], -0.01)
            tokens["--blue-soft"] = _readable((0.48, accent[1], accent[2]), [scale["950"]], -0.01)
            tokens["--accent-ink"] = "#ffffff"
        tokens["--tint"] = tokens["--blue"]
    return out


def _sky(look: Dict[str, str]) -> List[str]:
    """The day's sky in the event's colours: the ground's hue, and with a glow
    the accent's overhead."""
    ground = lch(look["ground"])
    top = lch(look["accent"]) if look["style"] == "glow" else ground
    stops = []
    for neutral, colour in zip(SKY, (top, ground, ground)):
        light, chroma, _ = lch(neutral)
        stops.append(from_lch(light, 0.0 if colour[1] < GREY else min(chroma, colour[1]), colour[2]))
    return stops


def day_foot(look: Any) -> str:
    """The foot of the day's sky: the plain ground of an email (app/signup/letters.py)."""
    return _sky(dict(look))[2]


def glow(look: Dict[str, str]) -> Tuple[str, str]:
    """The night's two lights behind the page: dark enough for the quiet text."""
    return tuple(  # type: ignore[return-value]
        from_lch(0.27, 0.0 if c[1] < GREY else min(c[1], 0.11), c[2])
        for c in (lch(look["accent"]), lch(look["ground"]))
    )


def css(look: Any) -> str:
    """The look as a stylesheet that goes after the page's own; "" for none."""
    chosen = dict(look or ())
    if not chosen:
        return ""

    def block(tokens: Dict[str, str]) -> str:
        return ";".join(f"{k}:{v}" for k, v in tokens.items())

    tokens = palette(chosen)
    rules = [f":root{{{block(tokens['night'])}}}", f":root[data-theme='light']{{{block(tokens['day'])}}}"]
    if chosen["style"] != "accent":
        top, middle, foot = _sky(chosen)
        rules.append(
            ":root[data-theme='light'],:root[data-theme='light'] body"
            f"{{background:linear-gradient(180deg,{top} 0%,{middle} 45%,{foot} 100%) fixed}}"
        )
    if chosen["style"] == "glow":
        one, two = glow(chosen)
        rules.append(
            ".backdrop{background:"
            f"radial-gradient(ellipse 75% 70% at 0% 0%,{one},transparent 75%),"
            f"radial-gradient(ellipse 75% 70% at 100% 20%,{two},transparent 75%),"
            "var(--backdrop-base)}"
        )
    return "\n".join(rules)


def dress(html: str, look: Any) -> str:
    """A page's HTML with the look at the end of its head."""
    sheet = css(look)
    return html.replace("</head>", f'<style id="event-look">{sheet}</style>\n</head>', 1) if sheet else html


# ---------------------------------------------------------------- the cover


def _as_hex(lab: np.ndarray) -> str:
    return from_lch(float(lab[0]), float(math.hypot(lab[1], lab[2])), math.degrees(math.atan2(lab[2], lab[1])) % 360)


def suggest(picture: bytes) -> Dict[str, Any]:
    """Colours from a cover photo: its average, the average of its brightest
    and of its darkest fifth, and its strongest colours, most of it first.
    See-through parts do not count."""
    with Image.open(io.BytesIO(picture)) as opened:
        image = opened.convert("RGBA")
    image.thumbnail((160, 160), Image.Resampling.BOX)
    pixels = np.asarray(image, dtype=float).reshape(-1, 4) / 255
    pixels = pixels[pixels[:, 3] > 0.5]
    if not len(pixels):
        return {"average": None, "bright": None, "dark": None, "strong": [], "accent": None, "ground": None}
    lab = _lab(pixels[:, :3])
    order = np.argsort(lab[:, 0])
    fifth = max(1, len(order) // 5)
    average = _as_hex(lab.mean(axis=0))
    out: Dict[str, Any] = {
        "average": average,
        "bright": _as_hex(lab[order[-fifth:]].mean(axis=0)),
        "dark": _as_hex(lab[order[:fifth]].mean(axis=0)),
    }

    # The strongest: the hue with the most colour in the photo, then the next
    # one at least 35 degrees away, and so on.
    chroma = np.hypot(lab[:, 1], lab[:, 2])
    hue = np.degrees(np.arctan2(lab[:, 2], lab[:, 1])) % 360
    weight = np.where(chroma > 0.05, chroma, 0.0)
    total = float(weight.sum())
    strong: List[str] = []
    left = weight.copy()
    while len(strong) < 4 and total > 0:
        bins = np.bincount((hue // 10).astype(int) % 36, weights=left, minlength=36)
        wide = bins + np.roll(bins, 1) + np.roll(bins, -1)
        best = int(wide.argmax())
        if wide[best] < 0.02 * total:
            break
        away = np.abs((hue - (best * 10 + 5) + 180) % 360 - 180)
        near = (away <= 15) & (left > 0)
        # The more colourful half of them: the average would be muddy.
        keep = near & (chroma >= np.median(chroma[near]))
        strong.append(_as_hex(lab[keep].mean(axis=0)))
        left[away <= 35] = 0.0
    out["strong"] = strong
    out["accent"] = strong[0] if strong else average
    # Yellow and khaki turn to mud as a night ground: the next one, or the average.
    out["ground"] = next((c for c in strong[1:] if not 60 <= lch(c)[2] <= 130), average)
    return out


def picture(address: Optional[str]) -> Optional[bytes]:
    """An uploaded picture's bytes. Only this instance's own: nothing is
    fetched from elsewhere for its colours."""
    found = re.match(r"^/uploads/([0-9a-z]{1,64})\.webp$", str(address or ""))
    stored = content.get_image(found.group(1)) if found else None
    return stored[0] if stored else None
