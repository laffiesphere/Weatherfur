"""How far the radar map may be scrolled: the box around an event that a radar sees.

Neither composite is a rectangle on the map. DWD's is the union of its radars'
circles inside a slanted frame, and what no radar reaches is painted grey over
the map; OPERA's frame is slanted too. The page holds the map inside the box
worked out here (static/mapfence.js), so none of that is ever on screen.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Callable, Optional, Tuple

import numpy as np

Box = Tuple[float, float, float, float]  # south, west, north, east

#: DWD's weather radars (lat, lon), the network behind the composite.
DWD_RADARS = (
    (53.564, 6.748),   # Borkum
    (54.004, 10.047),  # Boostedt
    (54.176, 12.058),  # Rostock
    (52.460, 9.695),   # Hannover
    (52.160, 11.176),  # Ummendorf
    (52.649, 13.858),  # Prötzel
    (51.406, 6.967),   # Essen
    (51.311, 8.802),   # Flechtdorf
    (51.125, 13.769),  # Dresden
    (50.500, 11.135),  # Neuhaus
    (50.110, 6.548),   # Neuheilenbach
    (49.985, 8.713),   # Offenthal
    (49.541, 12.403),  # Eisberg
    (48.585, 9.783),   # Türkheim
    (48.175, 12.102),  # Isen
    (48.042, 10.219),  # Memmingen
    (47.874, 8.004),   # Feldberg
)
#: Measured on the composite of 2026-12-26 (points in tests/test_reach.py), just
#: inside the line DWD draws round it.
DWD_RADAR_KM = 176.0

#: The ground drawn under OPERA (static/vendor/europe.geo.json) ends here.
OPERA_GROUND: Box = (33.0, -25.0, 68.0, 45.0)

#: Room wanted around the event, in degrees. The same as static/mapfence.js.
ROOM_LAT, ROOM_LON = 1.0, 2.0
#: Less than this on a side, and another radar shows the event better.
ENOUGH_LAT, ENOUGH_LON = 0.3, 0.5

_STEP = 0.05


def dwd_sees(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    seen = np.zeros(np.broadcast(lat, lon).shape, dtype=bool)
    for r_lat, r_lon in DWD_RADARS:
        a = (np.sin(np.radians(lat - r_lat) / 2) ** 2
             + np.cos(np.radians(lat)) * np.cos(np.radians(r_lat)) * np.sin(np.radians(lon - r_lon) / 2) ** 2)
        seen |= 2 * 6371.0 * np.arcsin(np.sqrt(a)) <= DWD_RADAR_KM
    return seen


def opera_sees(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Inside OPERA's frame. (No radar everywhere in it, but nothing is
    painted there either: the map simply stays dry.)"""
    from app.mapping import opera  # noqa: PLC0415 -- opera is only needed for this

    col, row = opera.to_pixels(np.asarray(lat), np.asarray(lon))
    return (col >= 0) & (col < 1900) & (row >= 0) & (row < 2200)


def largest_box(sees: Callable, lat: float, lon: float, within: Box, step: float = _STEP) -> Optional[Box]:
    """The largest box around a place that ``sees`` covers whole, one that
    leaves the place some room before one that does not. None where the
    place itself is not covered."""
    south, west, north, east = within
    if not (south <= lat <= north and west <= lon <= east) or not bool(sees(np.array(lat), np.array(lon))):
        return None
    # A grid through the place itself, so it is always on a line.
    ups = np.arange(0, (north - lat) / step, 1.0) * step + lat
    downs = lat - np.arange(0, (lat - south) / step, 1.0) * step
    rights = np.arange(0, (east - lon) / step, 1.0) * step + lon
    lefts = lon - np.arange(0, (lon - west) / step, 1.0) * step

    def runs(lats: np.ndarray, lons: np.ndarray) -> np.ndarray:
        """Per row outward, how many columns are covered without a gap in it
        and every row before it."""
        grid = sees(lats[:, None], lons[None, :])
        reach = np.where(grid.all(axis=1), grid.shape[1], np.argmin(grid, axis=1))
        return np.minimum.accumulate(reach)

    up_r, up_l = runs(ups, rights), runs(ups, lefts)
    down_r, down_l = runs(downs, rights), runs(downs, lefts)
    right = (np.minimum(up_r[:, None], down_r[None, :]) - 1) * step
    left = (np.minimum(up_l[:, None], down_l[None, :]) - 1) * step
    up = np.arange(len(ups))[:, None] * step
    down = np.arange(len(downs))[None, :] * step
    score = (
        (up + down) * (left + right)
        * np.minimum(1, np.minimum(up, down) / ROOM_LAT) ** 2
        * np.minimum(1, np.minimum(left, right) / ROOM_LON) ** 2
    )
    score = np.where((left < 0) | (right < 0), 0, score)
    i, j = np.unravel_index(int(np.argmax(score)), score.shape)
    if score[i, j] <= 0:
        return None
    return (
        round(float(downs[j]), 3), round(float(lon - left[i, j]), 3),
        round(float(ups[i]), 3), round(float(lon + right[i, j]), 3),
    )


@lru_cache(maxsize=512)
def dwd_box(lat: float, lon: float) -> Optional[Box]:
    return largest_box(dwd_sees, lat, lon, (45.5, 1.0, 56.5, 19.0))


@lru_cache(maxsize=512)
def opera_box(lat: float, lon: float) -> Optional[Box]:
    return largest_box(opera_sees, lat, lon, OPERA_GROUND, step=0.25)


def roomy(box: Optional[Box], lat: float, lon: float) -> bool:
    """Whether the place is far enough from the box's edge to look around it."""
    if box is None:
        return False
    south, west, north, east = box
    return min(lat - south, north - lat) >= ENOUGH_LAT and min(lon - west, east - lon) >= ENOUGH_LON
