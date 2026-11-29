"""The four Euro-Atlantic weather regimes, as ECMWF forecasts them.

ECMWF sorts every member of its extended-range ensemble (101 members, 46 days)
into one of four regimes, or none, each day, and publishes the share of members
per regime as a chart: "Weather regimes probabilities - Sub-seasonal range
forecast" on charts.ecmwf.int (CC BY 4.0). The numbers themselves are not
published, so they are read off the picture: one stacked bar per day, flat
colours, a fixed 0-100 % axis.

The regimes (ECMWF's colours):

* NAO+ (blue): strong westerlies; mild, wet and windy in north-west Europe.
* NAO- (green): weak, southerly-displaced westerlies; colder and drier north,
  wetter south.
* BL (red), Scandinavian blocking: a high over northern Europe; settled, cold
  in winter and hot in summer.
* ATR (purple), Atlantic ridge: a ridge over the Atlantic; north-westerly,
  cool and showery in central Europe.

Reading a picture is brittle by nature. Every chart is checked: the frame
found, 30 to 60 bars of plausible width, every bar adding up to 100 % of
known colours. Anything else is refused, and the page simply leaves the
regimes out rather than showing a misread.
"""

from __future__ import annotations

import io
import logging
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

PRODUCT = "extended-regime-probabilities"

#: Regime -> the exact colour ECMWF draws it in.
COLOURS: Dict[str, Tuple[int, int, int]] = {
    "nao_plus": (0, 0, 255),
    "blocking": (255, 0, 0),
    "nao_minus": (0, 255, 0),
    "atlantic_ridge": (119, 17, 170),
    "none": (170, 170, 170),
}
REGIMES = ("nao_plus", "nao_minus", "blocking", "atlantic_ridge")
#: Antialiased edges are near, not on, a colour; this far is still it.
TOLERANCE = 40


class ChartError(ValueError):
    pass


def _classify(pixels) -> "Any":
    """Per pixel, the index into COLOURS of the colour it is, or -1."""
    import numpy as np  # noqa: PLC0415 - only the reader needs it

    names = list(COLOURS)
    best = np.full(pixels.shape[:2], -1, dtype=np.int8)
    best_d = np.full(pixels.shape[:2], TOLERANCE**2 * 3 + 1, dtype=np.int32)
    for i, name in enumerate(names):
        d = ((pixels - np.array(COLOURS[name], dtype=np.int32)) ** 2).sum(axis=2)
        hit = d < best_d
        best[hit] = i
        best_d[hit] = d[hit]
    best[best_d > TOLERANCE**2 * 3] = -1
    return best


def read(png: bytes) -> List[Dict[str, float]]:
    """The regime shares (0-1) of each day's bar, left to right, each with
    ``day``: how many days after the run it is."""
    import numpy as np  # noqa: PLC0415
    from PIL import Image  # noqa: PLC0415

    pixels = np.asarray(Image.open(io.BytesIO(png)).convert("RGB")).astype(np.int32)
    height, width, _ = pixels.shape
    labels = _classify(pixels)
    names = list(COLOURS)

    # The plot frame: the two longest dark vertical lines.
    dark = pixels.sum(axis=2) < 200
    columns = [x for x in range(width) if dark[:, x].sum() > height * 0.3]
    if len(columns) < 2 or columns[-1] - columns[0] < width * 0.5:
        raise ChartError("no plot frame")
    x0, x1 = columns[0], columns[-1]

    # Bars are the columns that are mostly regime colour from top to bottom;
    # the gaps between them are white all the way down. (A single row across
    # the plot would cut through the thin lines between a bar's segments.)
    share = (labels >= 0).mean(axis=0)
    on = share > max(0.15, float(np.median(share[x0 + 2 : x1 - 1])) * 0.5)
    bars: List[Tuple[int, int]] = []
    x = x0 + 2
    while x < x1 - 1:
        if on[x]:
            start = x
            while x < x1 - 1 and on[x]:
                x += 1
            bars.append((start, x - 1))
        x += 1
    if not bars:
        raise ChartError("no bars")
    widths = sorted(e - s for s, e in bars)
    typical = widths[len(widths) // 2]
    full = [(s, e) for s, e in bars if e - s >= typical * 0.6]
    if not 30 <= len(full) <= 60:
        raise ChartError(f"{len(full)} bars")
    # Day n is centred n pitches right of the frame: the first and last days
    # sit on the frame and are cut in half by it, but they are days too.
    # Bars are a whole number of pixels apart, the days are not: the pitch
    # is measured over the whole width, or the count drifts by a day.
    steps = sorted(b[0] - a[0] for a, b in zip(full, full[1:]))
    rough = steps[len(steps) // 2]
    if not typical < rough < typical * 3:
        raise ChartError("bars not evenly spaced")
    span = full[-1][0] - full[0][0]
    pitch = span / max(1, round(span / rough))
    bars = [(s, e) for s, e in bars if e - s >= typical * 0.25]
    days = [round(((s + e) / 2 - x0) / pitch) for s, e in bars]
    if days[0] != 0 or days != list(range(len(days))):
        raise ChartError("days missing or out of order")

    out, heights = [], []
    for start, end in bars:
        counts = np.zeros(len(names))
        spans = []
        for xc in range(start + max(1, (end - start) // 4), end - max(1, (end - start) // 4) + 1, max(1, (end - start) // 4)):
            column = labels[:, xc]
            ys = np.nonzero(column >= 0)[0]
            if not len(ys):
                continue
            # The stack is the longest run of colour, gaps of the thin
            # separator lines allowed; the hatched row below it is apart.
            groups, current = [], [ys[0]]
            for y in ys[1:]:
                if y - current[-1] <= 5:
                    current.append(y)
                else:
                    groups.append(current)
                    current = [y]
            groups.append(current)
            stack = max(groups, key=lambda g: g[-1] - g[0])
            spans.append(stack[-1] - stack[0])
            for y in stack:
                counts[column[y]] += 1
        if not spans or counts.sum() == 0:
            raise ChartError("empty bar")
        filled = counts.sum() / (len(spans) * (sum(spans) / len(spans) + 1))
        if filled < 0.85:
            raise ChartError("bar not made of known colours")
        heights.append(sum(spans) / len(spans))
        shares = counts / counts.sum()
        out.append({name: round(float(shares[i]), 3) for i, name in enumerate(names)})
    for n, entry in zip(days, out):
        entry["day"] = n

    middle = sorted(heights)[len(heights) // 2]
    if middle < 50 or any(abs(h - middle) > max(6, middle * 0.08) for h in heights):
        # Every bar is the whole ensemble, so they are all the same height;
        # one that is not was misread.
        raise ChartError("bars of different heights")
    return out


def from_chart(chart: Dict[str, Any]) -> Dict[str, Any]:
    """The regime forecast of a chart fetched by sources.ecmwf_chart."""
    shares = read(chart["image"])
    base = chart.get("base_time")
    if not base:
        raise ChartError("no base time")
    first = datetime.fromisoformat(base.replace("Z", "+00:00")).date()
    return {
        "base_time": base,
        "days": [
            {"date": (first + timedelta(days=entry.pop("day"))).isoformat(), **entry} for entry in shares
        ],
        "credit": "ECMWF extended-range weather regimes, CC BY 4.0",
    }


def over(forecast: Optional[Dict[str, Any]], dates: List[date]) -> Optional[Dict[str, Any]]:
    """The regimes over some dates: the mean share of each, and the leader.
    None if the forecast does not reach every one of them."""
    if not forecast:
        return None
    by_date = {d["date"]: d for d in forecast.get("days") or []}
    rows = [by_date.get(d.isoformat()) for d in dates]
    if not rows or any(r is None for r in rows):
        return None
    shares = {name: round(sum(r[name] for r in rows) / len(rows), 3) for name in (*REGIMES, "none")}
    lead = max(REGIMES, key=lambda name: shares[name])
    return {
        "shares": shares,
        "leading": lead,
        # "Leading" means little when four regimes split the members evenly.
        "clear": shares[lead] >= 0.4,
        "base_time": forecast.get("base_time"),
    }
