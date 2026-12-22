"""Which country a point is in, offline (2026-12-22).

From Natural Earth's 1:10m outlines, simplified to about 300 m
(tools/build_borders.py builds borders.json.gz). Exact enough for a venue:
Geneva is Swiss, Hong Kong and Macao are themselves, Kinmen is Taiwan,
Windsor is Canadian. A point just off the simplified coast (a harbour
hall, a pier) takes the nearest country within ``COAST_DEG``.

The weather laws and the official warnings both hang on the country
(app/worldwarn/policy.py): this is what decides it where nobody typed one
in, like a point asked for through the API.

Libraries that do this (reverse_geocode, reverse_geocoder) need SciPy and
hold every town of the world in memory: about 110 MB on disk and 150 MB of
memory, for an answer that is still wrong on a river border. This is 1.6 MB
and a few MB of memory, loaded on first use.
"""

from __future__ import annotations

import gzip
import json
import threading
from functools import lru_cache
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np

BORDERS = Path(__file__).resolve().parent / "borders.json.gz"
#: How far off the outline a point may lie and still count as on land.
COAST_DEG = 0.15

_lock = threading.Lock()
_rings: Optional[List[Tuple[str, np.ndarray, Tuple[float, float, float, float], float]]] = None


def _load() -> List[Tuple[str, np.ndarray, Tuple[float, float, float, float], float]]:
    global _rings
    with _lock:
        if _rings is None:
            try:
                with gzip.open(BORDERS, "rt", encoding="utf-8") as handle:
                    data = json.load(handle)
            except (OSError, ValueError):
                data = {"countries": []}
            rings = []
            for country in data.get("countries") or []:
                for flat in country.get("rings") or []:
                    points = np.asarray(flat, dtype=np.float64).reshape(-1, 2)
                    box = (points[:, 0].min(), points[:, 1].min(), points[:, 0].max(), points[:, 1].max())
                    rings.append((country["iso2"], points, box, (box[2] - box[0]) * (box[3] - box[1])))
            # The smallest ring first: an enclave (the Vatican, Lesotho) lies
            # inside its neighbour's outer ring too.
            rings.sort(key=lambda r: r[3])
            _rings = rings
        return _rings


def _inside(points: np.ndarray, lon: float, lat: float) -> bool:
    x, y = points[:, 0], points[:, 1]
    xj, yj = np.roll(x, 1), np.roll(y, 1)
    crosses = (y > lat) != (yj > lat)
    with np.errstate(divide="ignore", invalid="ignore"):
        at = (xj - x) * (lat - y) / (yj - y) + x
    return bool(np.count_nonzero(crosses & (lon < at)) % 2)


@lru_cache(maxsize=4096)
def country_at(lat: float, lon: float) -> str:
    """The two-letter country code at the point, or "" at sea."""
    lat, lon = float(lat), float(lon)
    rings = _load()
    for code, points, box, _area in rings:
        if box[0] <= lon <= box[2] and box[1] <= lat <= box[3] and _inside(points, lon, lat):
            return code
    best, nearest = COAST_DEG, ""
    for code, points, box, _area in rings:
        if box[0] - best <= lon <= box[2] + best and box[1] - best <= lat <= box[3] + best:
            scale = np.cos(np.radians(lat))
            distance = float(np.min(np.hypot((points[:, 0] - lon) * scale, points[:, 1] - lat)))
            if distance < best:
                best, nearest = distance, code
    return nearest
