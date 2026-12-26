"""The edge of the picture on a furcaster's card (static/furcards.css).

Two masks, 128 x 163 units, the shape of the picture:

* ``edge-clouds.svg``   a bank of clouds along the left side: the foil rim
* ``edge-picture.svg``  the same bank, coming apart into the dots of a
  printed comic towards the bottom left: the picture itself

Run it again after changing a number: ``python tools/build_card_edge.py``.
"""

from __future__ import annotations

import math
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "static" / "furcasters"
W, H = 128, 163
#: The clouds from the top down: radius and how far right each one sits.
PUFFS = [(15, 36), (20, 41), (13, 32), (18, 37), (22, 32), (14, 33), (19, 28), (16, 29), (21, 25), (15, 26), (18, 23)]
#: The dots: their spacing, where they start (on the left side) and over how
#: many units they shrink to nothing.
STEP, START, LENGTH = 4.0, 86.0, 26.0


def clouds() -> str:
    out, y = [], -6.0
    for radius, x in PUFFS:
        out.append(f'<circle cx="{x}" cy="{y:.0f}" r="{radius}"/>')
        y += radius * 1.12
    return f'<path d="M34 0H{W}V{H}H18Z"/>' + "".join(out)


def depth(x: float, y: float) -> float:
    """How far into the dissolving corner a point lies: 0 at its edge, 1 gone."""
    return (y - START - max(0.0, x - 14) * 0.85) / math.hypot(1, 0.85) / LENGTH


def dots() -> str:
    out, row, y = [], 0, START - STEP
    while y < H + STEP:
        x = -STEP + (STEP / 2 if row % 2 else 0)
        while x < W:
            deep = depth(x, y)
            if -0.12 < deep < 1:
                radius = STEP * 0.72 * (1 - max(0.0, deep)) ** 0.8
                if radius > 0.25:
                    out.append(f"M{x - radius:.1f} {y:.1f}a{radius:.1f} {radius:.1f} 0 1 0 {2 * radius:.1f} 0a{radius:.1f} {radius:.1f} 0 1 0 {-2 * radius:.1f} 0")
            x += STEP
        row += 1
        y += STEP * 0.866
    return "".join(out)


def svg(body: str) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="none">{body}</svg>\n'


if __name__ == "__main__":
    (OUT / "edge-clouds.svg").write_text(svg(clouds()), encoding="utf-8")
    whole = f"M-10 -10H{W}V{START + (W - 14) * 0.85:.0f}L14 {START:.0f}H-10Z"
    (OUT / "edge-picture.svg").write_text(svg(
        f'<clipPath id="c">{clouds()}</clipPath><g clip-path="url(#c)"><path d="{whole}"/><path d="{dots()}"/></g>'
    ), encoding="utf-8")
