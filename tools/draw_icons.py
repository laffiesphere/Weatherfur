"""The site's own weather icons, drawn in the manner of the logo (media/logo.png):
the same lopsided cloud, the same ring of a sun with its loose rays, the same
bolt, a thick pen. Writes static/icons/drawn/<name>.svg, the names that
static/chart.js (SKY) asks for.

    python tools/draw_icons.py

To put your own drawing in the place of one of these: save it as an SVG under
the same name, about square, and do not run this again for it.
"""
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "static" / "icons" / "drawn"
INK, WHITE, GREY, SUN, RAIN = "#0f1720", "#ffffff", "#b4c3d3", "#ffc928", "#4ea3ee"
PEN = 6

CLOUD = ("M15 72 C9 61 14 53 25 51 C18 38 27 26 39 27 C47 27 52 31 56 37 C60 29 67 25 75 27 "
         "C86 30 93 39 93 49 C93 53 90 55 86 56 C75 58 65 60 55 63 C42 67 29 70 15 72 Z")
BOLT = "M47 2 L65 6 L55 22 L67 24 L38 55 L46 32 L34 30 Z"
MOON = "M62 10 C38 12 22 32 26 55 C30 78 54 92 78 82 C84 79 87 76 89 73 C70 77 53 65 50 47 C48 32 53 19 62 10 Z"


def at(inner: str, x: float = 0, y: float = 0, size: float = 1, turn: float = 0) -> str:
    return f'<g transform="translate({x} {y}) scale({size}) rotate({turn})">{inner}</g>'


def shape(path: str, fill: str, pen: float = PEN) -> str:
    return f'<path d="{path}" fill="{fill}" stroke="{INK}" stroke-width="{pen}"/>'


def strokes(path: str, color: str, width: float = 6) -> str:
    """A coloured stroke with the pen's ink round it."""
    return (f'<path d="{path}" fill="none" stroke="{INK}" stroke-width="{width + 5}"/>'
            f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{width}"/>')


def sun(x: float, y: float, r: float, rays: list[tuple[float, float, float, float]]) -> str:
    path = " ".join(f"M{a} {b} L{c} {d}" for a, b, c, d in rays)
    return (strokes(path, SUN)
            + f'<path d="M{x - r} {y + 1} C{x - r} {y - r * .6} {x - r * .55} {y - r} {x + 1} {y - r} '
              f'C{x + r * .6} {y - r} {x + r} {y - r * .5} {x + r} {y} '
              f'C{x + r} {y + r * .6} {x + r * .5} {y + r} {x - 1} {y + r} '
              f'C{x - r * .6} {y + r} {x - r} {y + r * .55} {x - r} {y + 1} Z" '
              f'fill="{SUN}" stroke="{INK}" stroke-width="{PEN}"/>')


# The rays of a whole sun: no two the same length, none quite straight out.
RAYS = [(49, 7, 51, 19), (79, 17, 72, 27), (93, 48, 81, 50), (83, 81, 74, 73),
        (52, 94, 50, 82), (19, 84, 27, 74), (6, 53, 19, 51), (17, 19, 26, 28)]
# Beside a cloud only the ones that show.
RAYS_SIDE = [(66, 2, 67, 12), (93, 11, 86, 19), (98, 39, 88, 38), (39, 11, 46, 19)]

cloud = shape(CLOUD, WHITE)
grey = shape(CLOUD, GREY)
two_clouds = at(grey, 27, -1, .74) + at(cloud, -3, 14, .92)
high = at(grey, 30, -11, .7) + at(cloud, -1, -10, .92)
side_sun = sun(67, 36, 17, RAYS_SIDE)
high_sun = at(side_sun, 2, -1, .9)
DROPS = "M31 72 L26 86 M50 69 L44 89 M69 64 L64 78"


def flake(x: float, y: float, r: float = 6) -> str:
    return f"M{x} {y - r} L{x} {y + r} M{x - r} {y - r * .5} L{x + r} {y + r * .5} M{x - r} {y + r * .5} L{x + r} {y - r * .5}"


ICONS = {
    "clear-day": sun(50, 50, 20, RAYS),
    "clear-night": shape(MOON, "#f3e3a0") + strokes(flake(76, 33, 6), "#f3e3a0", 3),
    "mostly-clear-day": at(sun(50, 50, 20, RAYS), 2, -3, .95) + at(cloud, 2, 43, .56),
    "partly-cloudy-day": side_sun + at(cloud, -4, 19, .88),
    "overcast": two_clouds,
    "fog": at(cloud, 8, -10, .84)
           + strokes("M12 66 C24 60 34 70 47 65 C60 60 72 69 88 63 M20 82 C32 76 42 86 54 81 C64 77 72 84 80 80", "#dfe8f0"),
    "sleet": high + strokes("M30 72 L25 87 M69 64 L64 79", RAIN) + strokes(flake(48, 80), WHITE, 4),
    "partly-cloudy-day-rain": high_sun + at(cloud, -2, 2, .84) + strokes("M28 72 L23 86 M46 69 L40 89 M63 64 L58 78", RAIN),
    "overcast-rain": high + strokes(DROPS, RAIN),
    "overcast-snow": high + strokes(" ".join([flake(27, 78), flake(49, 84), flake(69, 72)]), WHITE, 4),
    "snow": strokes(" ".join([flake(34, 32, 15), flake(70, 56, 12), flake(33, 78, 9)]), WHITE, 5),
    # Not skies: the crystal ball (an outlook of weeks), the thermometer (the
    # climate) and the drop behind a chance of rain (theme.css .drop-mark).
    "crystal-ball": shape("M24 78 C34 72 67 71 77 77 L86 94 C62 98 36 98 13 95 Z", "#6b4a8f")
        + shape("M50 7 C72 5 90 22 90 44 C91 66 73 83 51 83 C28 84 10 67 10 45 C10 23 28 8 50 7 Z", "#a78bfa")
        + strokes("M27 43 C28 31 36 23 47 22", WHITE, 4).replace(f'stroke="{INK}"', 'stroke="none"')
        + strokes(flake(62, 55, 8), WHITE, 3).replace(f'stroke="{INK}"', 'stroke="none"'),
    "thermometer": shape("M38 18 C37 6 59 5 60 17 L61 54 C73 61 74 79 64 88 C54 97 38 94 31 84 C24 73 28 60 38 54 Z", WHITE)
        + '<path d="M49 30 L49 72" stroke="#f2702a" stroke-width="9"/><circle cx="49" cy="73" r="12" fill="#f2702a"/>'
        + strokes("M73 22 L84 21 M74 38 L88 39 M73 54 L83 56", SUN, 5),
    "drop": shape("M52 6 C62 28 78 42 79 62 C80 80 67 93 50 93 C33 93 20 81 21 63 C22 43 42 28 52 6 Z", RAIN, 7),
    "thunderstorms-overcast-rain": high + at(shape(BOLT, SUN, 6), 9, 49, .88) + strokes("M25 73 L20 87 M76 62 L71 76", RAIN),
}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, inner in ICONS.items():
        (OUT / f"{name}.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-4 -5 108 108" fill="none" '
            f'stroke-linecap="round" stroke-linejoin="round">{inner}</svg>\n', encoding="utf-8")
    print(len(ICONS), "icons in", OUT)
