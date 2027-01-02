"""The European rain radar: EUMETNET OPERA's composite through MeteoGate.

DWD's radar (app/dwd/radar.py) is Germany and a rim around it. For everywhere
else in Europe there is OPERA, the composite of some 180 national radars that
EUMETNET publishes openly (CC BY 4.0) through MeteoGate's Open Radar Data API.

Unlike DWD, OPERA offers no map service: what it publishes is the composite
itself, one cloud-optimised GeoTIFF every 15 minutes (2 km cells, 1900 x 2200,
Lambert equal-area around 55N 10E, rain rate in mm/h). And the files sit in an
object store that sends no CORS header, so a browser cannot read them anyway.
So this module draws the map tiles itself, as little as it can get away with:

- the newest scan is looked up through the API at most every LATEST_TTL
  seconds, and only while somebody is looking at the map;
- of the file, only the header (one ranged read) and the 512-pixel tiles the
  map actually shows are fetched -- the coarser overviews for a wide view --
  so a reader in Hamburg costs a few hundred kB per scan, not the 1.7 MB file;
- each Web-Mercator tile is drawn once per scan from those numbers, in the
  site's own rain colours, and its address carries the scan time, so every
  cache between here and the reader may keep it for good.

Only the time of a scan we actually know is accepted in a tile address, and
only zoom levels the data can fill: free stamps would make every request a new
upstream fetch, which is the amplification main.py's comment warns about.
"""

from __future__ import annotations

import io
import logging
import math
import re
import struct
import threading
import time
import zlib
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

from app.config import settings
from app.dwd.client import get_session

logger = logging.getLogger(__name__)

#: The composite's place in the API, and its parameters.
LOCATION_ID = "0-20010-0-OPERA"
#: How often the newest scan is looked up. Scans come every 15 minutes and
#: appear about 12 minutes after their time; anonymous use allows 200 calls an
#: hour, and this makes at most 30.
LATEST_TTL = 120
#: A scan older than this is not shown as the current radar.
MAX_AGE = timedelta(minutes=75)
#: Scans kept in memory: the newest, and the one before for readers who
#: loaded the page just before the change.
KEEP_SCANS = 2
#: Bytes read for the header. GDAL writes every directory of a COG first; the
#: OPERA file's end well before 8 kB, and a longer read is retried below.
HEADER_BYTES = 16384

#: Zoom levels served. Below 3 the whole domain is a few pixels; above 10 a
#: 2 km cell is already 25 screen pixels, and Leaflet stretches tile 10.
MIN_ZOOM = 3
MAX_ZOOM = 10
TILE = 256

#: The projection, as the file's GeoKeys and the ODIM twin give it:
#: +proj=laea +lat_0=55 +lon_0=10 +x_0=1950000 +y_0=-2100000 +ellps=WGS84,
#: the top-left pixel corner at (0, 0) in those coordinates.
LAT0, LON0 = 55.0, 10.0
FALSE_EASTING, FALSE_NORTHING = 1950000.0, -2100000.0
_A = 6378137.0
_F = 1 / 298.257223563
_E2 = 2 * _F - _F * _F
_E = math.sqrt(_E2)

#: Undetect (no echo) is NaN in the GeoTIFF; outside every radar is this.
NODATA_BELOW = -1.0e6

#: The OPERA domain in lat/lon, generously: Iceland to Cyprus. Tiles outside
#: are never drawn (Leaflet is told the same bounds).
BOUNDS = (31.5, -40.0, 68.0, 58.0)  # south, west, north, east

ATTRIBUTION = "Radar © EUMETNET OPERA via MeteoGate (CC BY 4.0)"

_STAMP = re.compile(r"^\d{8}T\d{4}$")


class OperaUnavailable(RuntimeError):
    """No current scan could be found or read."""


# ---------------------------------------------------------------- projection

def _q(sin_phi: np.ndarray) -> np.ndarray:
    return (1 - _E2) * (
        sin_phi / (1 - _E2 * sin_phi * sin_phi)
        - (1 / (2 * _E)) * np.log((1 - _E * sin_phi) / (1 + _E * sin_phi))
    )


_QP = float(_q(np.array(1.0)))
_SIN0 = math.sin(math.radians(LAT0))
_BETA1 = math.asin(float(_q(np.array(_SIN0))) / _QP)
_RQ = _A * math.sqrt(_QP / 2)
_D = _A * (math.cos(math.radians(LAT0)) / math.sqrt(1 - _E2 * _SIN0 * _SIN0)) / (_RQ * math.cos(_BETA1))


def to_pixels(lat: np.ndarray, lon: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Lat/lon to (column, row) on the full-resolution grid, fractional.

    Snyder's ellipsoidal Lambert azimuthal equal-area, oblique aspect. Checked
    against the corners the ODIM file states: they land within 1e-6 pixel.
    """
    beta = np.arcsin(np.clip(_q(np.sin(np.radians(lat))) / _QP, -1.0, 1.0))
    dlon = np.radians(lon - LON0)
    cos_beta = np.cos(beta)
    denom = 1 + math.sin(_BETA1) * np.sin(beta) + math.cos(_BETA1) * cos_beta * np.cos(dlon)
    b = _RQ * np.sqrt(2 / np.maximum(denom, 1e-12))
    x = b * _D * cos_beta * np.sin(dlon)
    y = (b / _D) * (math.cos(_BETA1) * np.sin(beta) - math.sin(_BETA1) * cos_beta * np.cos(dlon))
    return (x + FALSE_EASTING) / 2000.0, (-(y + FALSE_NORTHING)) / 2000.0


def covers(lat: float, lon: float) -> bool:
    """Whether a place lies inside the composite's frame (not whether a radar
    reaches it: Greece, say, is inside the frame and has none in OPERA)."""
    south, west, north, east = BOUNDS
    if not (south <= lat <= north and west <= lon <= east):
        return False
    col, row = to_pixels(np.array(lat), np.array(lon))
    return 0 <= float(col) < 1900 and 0 <= float(row) < 2200


# ---------------------------------------------------------------- the file

class _Level:
    """One image of the COG: full resolution, or one of its overviews."""

    def __init__(self, tags: Dict[int, tuple]) -> None:
        self.width = tags[256][0]
        self.height = tags[257][0]
        self.tile = tags[322][0]
        self.samples = tags.get(277, (1,))[0]
        self.offsets = tags[324]
        self.counts = tags[325]
        self.across = -(-self.width // self.tile)
        if tags.get(259, (1,))[0] != 8 or tags.get(317, (1,))[0] != 1 or tags.get(339, (3,))[0] != 3:
            # Deflate, no predictor, float: what OPERA writes. Anything else is
            # a format change worth hearing about rather than misdrawing.
            raise OperaUnavailable("unexpected GeoTIFF encoding")


def parse_header(buf: bytes) -> List[_Level]:
    """The image directories of a little-endian TIFF, read from its first bytes."""
    if buf[:4] != b"II*\x00":
        raise OperaUnavailable("not a little-endian TIFF")
    sizes = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 11: 4, 12: 8, 16: 8}
    codes = {1: "B", 3: "H", 4: "I", 7: "B", 11: "f", 12: "d", 16: "Q"}
    levels: List[_Level] = []
    offset = struct.unpack("<I", buf[4:8])[0]
    while offset:
        if offset + 2 > len(buf):
            raise IndexError("header longer than read")
        count = struct.unpack("<H", buf[offset:offset + 2])[0]
        tags: Dict[int, tuple] = {}
        for i in range(count):
            entry = buf[offset + 2 + 12 * i: offset + 14 + 12 * i]
            tag, kind, n = struct.unpack("<HHI", entry[:8])
            if kind not in codes or tag not in (256, 257, 259, 277, 317, 322, 324, 325, 339):
                continue
            size = sizes[kind] * n
            if size <= 4:
                raw = entry[8:8 + size]
            else:
                start = struct.unpack("<I", entry[8:12])[0]
                if start + size > len(buf):
                    raise IndexError("header longer than read")
                raw = buf[start:start + size]
            tags[tag] = struct.unpack("<" + codes[kind] * n, raw)
        end = offset + 2 + 12 * count
        if end + 4 > len(buf):
            raise IndexError("header longer than read")
        levels.append(_Level(tags))
        offset = struct.unpack("<I", buf[end:end + 4])[0]
    if not levels:
        raise OperaUnavailable("no image in the TIFF")
    return levels


def decode_tile(raw: bytes, size: int, samples: int) -> np.ndarray:
    """One stored tile: deflated little-endian float32, samples interleaved.
    Only the first sample (the rain rate) is kept; the second is quality."""
    values = np.frombuffer(zlib.decompress(raw), "<f4")
    return values.reshape(size, size, samples)[:, :, 0].copy()


class Scan:
    """One composite: its time, its file, and the tiles read from it so far."""

    def __init__(self, stamp: str, valid: datetime, url: str) -> None:
        self.stamp = stamp
        self.valid = valid
        self.url = url
        self._levels: Optional[List[_Level]] = None
        self._tiles: Dict[Tuple[int, int], np.ndarray] = {}
        self._lock = threading.Lock()
        self._fetching = threading.Lock()

    def _range(self, start: int, length: int) -> bytes:
        response = get_session().get(
            self.url,
            headers={"Range": f"bytes={start}-{start + length - 1}"},
            timeout=settings.request_timeout,
        )
        response.raise_for_status()
        return response.content

    def levels(self) -> List[_Level]:
        with self._lock:
            if self._levels is None:
                length = HEADER_BYTES
                while True:
                    try:
                        self._levels = parse_header(self._range(0, length))
                        break
                    except IndexError:
                        if length >= 1 << 20:
                            raise OperaUnavailable("TIFF header too long")
                        length *= 4
            return self._levels

    def tile(self, level: int, index: int) -> np.ndarray:
        key = (level, index)
        with self._lock:
            found = self._tiles.get(key)
        if found is not None:
            return found
        info = self.levels()[level]
        with self._fetching:  # one reader per scan: no tile fetched twice
            with self._lock:
                found = self._tiles.get(key)
            if found is not None:
                return found
            raw = self._range(info.offsets[index], info.counts[index])
            values = decode_tile(raw, info.tile, info.samples)
            with self._lock:
                self._tiles[key] = values
        return values

    def sample(self, level: int, cols: np.ndarray, rows: np.ndarray) -> np.ndarray:
        """The values at integer pixel positions of one level; NaN outside."""
        info = self.levels()[level]
        out = np.full(cols.shape, np.nan, dtype=np.float32)
        inside = (cols >= 0) & (cols < info.width) & (rows >= 0) & (rows < info.height)
        if not inside.any():
            return out
        tile_index = (rows // info.tile) * info.across + (cols // info.tile)
        for index in np.unique(tile_index[inside]):
            pick = inside & (tile_index == index)
            data = self.tile(level, int(index))
            out[pick] = data[rows[pick] % info.tile, cols[pick] % info.tile]
        return out


# ---------------------------------------------------------------- newest scan

_scans: "OrderedDict[str, Scan]" = OrderedDict()
_latest: Dict[str, object] = {"checked": 0.0, "stamp": None}
_latest_lock = threading.Lock()


def _api_root() -> str:
    return settings.radar.meteogate_api.rstrip("/")


def _find_recent() -> List[Tuple[datetime, str]]:
    """The rain-rate composites of the last 75 minutes, oldest first: the time
    and the download address of each.

    The API answers with download links to whichever store is serving (it
    moved to a backup store once already), so the address is taken from it
    rather than built here."""
    now = datetime.now(timezone.utc)
    window = f"{(now - MAX_AGE):%Y-%m-%dT%H:%MZ}/{now:%Y-%m-%dT%H:%MZ}"
    headers = {}
    if settings.radar.meteogate_api_key:
        headers["apikey"] = settings.radar.meteogate_api_key
    response = get_session().get(
        f"{_api_root()}/collections/observations/locations/{LOCATION_ID}",
        params={"datetime": window, "standard_name": "RATE", "format": "GeoTIFF", "method": "comp"},
        headers=headers,
        timeout=settings.request_timeout,
    )
    if response.status_code == 204:
        raise OperaUnavailable("no composite in the last 75 minutes")
    response.raise_for_status()
    found_scans: Dict[datetime, str] = {}
    for link in response.json().get("links", []):
        href = link.get("href", "")
        found = re.search(r"OPERA@(\d{8}T\d{4})@0@RATE\.tiff?$", href)
        if link.get("rel") != "items" or not found:
            continue
        valid = datetime.strptime(found.group(1), "%Y%m%dT%H%M").replace(tzinfo=timezone.utc)
        found_scans[valid] = href
    if not found_scans:
        raise OperaUnavailable("the API listed no GeoTIFF")
    return sorted(found_scans.items())


def latest() -> Scan:
    """The newest scan, looked up at most every LATEST_TTL seconds."""
    with _latest_lock:
        stamp = _latest["stamp"]
        fresh = time.monotonic() - float(_latest["checked"]) < LATEST_TTL
        if stamp and fresh and stamp in _scans:
            return _scans[stamp]
        try:
            listed = _find_recent()
            valid, url = listed[-1]
        except Exception as exc:  # noqa: BLE001 -- any failure: keep the last one
            _latest["checked"] = time.monotonic()
            if stamp in _scans and datetime.now(timezone.utc) - _scans[stamp].valid < MAX_AGE:
                logger.warning("OPERA: newest scan not found (%s); keeping %s", exc, stamp)
                return _scans[stamp]
            raise OperaUnavailable(str(exc)) from exc
        _latest["checked"] = time.monotonic()
        stamp = f"{valid:%Y%m%dT%H%M}"
        if stamp not in _scans:
            _scans[stamp] = Scan(stamp, valid, url)
            while len(_scans) > KEEP_SCANS:
                _scans.popitem(last=False)
        _latest["stamp"] = stamp
        _latest["listed"] = listed
        return _scans[stamp]


def newest_known() -> Optional[str]:
    """The stamp of the newest scan as of the last look, or None when it is
    time to look again. Asks nobody."""
    with _latest_lock:
        if time.monotonic() - float(_latest["checked"]) >= LATEST_TTL:
            return None
        return _latest["stamp"]


def recent(count: int) -> List["Scan"]:
    """The last scans of the list, oldest first, for the forecast (app/
    operacast.py). Those no longer held for the map come as new ones, whose
    tiles go with them once read."""
    with _latest_lock:
        out = []
        for valid, url in (_latest.get("listed") or [])[-count:]:
            stamp = f"{valid:%Y%m%dT%H%M}"
            out.append(_scans.get(stamp) or Scan(stamp, valid, url))
        return out


def known(stamp: str) -> Optional[Scan]:
    """A scan by its stamp, only if this server has seen it."""
    if not _STAMP.match(stamp or ""):
        return None
    with _latest_lock:
        return _scans.get(stamp)


def info() -> Dict[str, object]:
    """What the map needs: the stamp to put in tile addresses, and the time."""
    scan = latest()
    return {
        "stamp": scan.stamp,
        "valid": scan.valid.isoformat().replace("+00:00", "Z"),
        "tiles": f"/tiles/opera/{scan.stamp}/{{z}}/{{x}}/{{y}}.png",
        "min_zoom": MIN_ZOOM,
        "max_zoom": MAX_ZOOM,
        "bounds": BOUNDS,
        "attribution": ATTRIBUTION,
        "refresh_seconds": LATEST_TTL,
    }


# ---------------------------------------------------------------- drawing

def _palette() -> np.ndarray:
    """The site's rain ramp (icon.RAMPS["rain"]), square-rooted between
    RAIN_MIN and RAIN_MAX as on the model maps, in 254 steps; index 0 is
    clear. Returned as a flat PIL palette."""
    from app.dwd import icon  # noqa: PLC0415 -- heavy module, only when drawing

    lut = icon.ramp_lookup(icon.RAMPS["rain"])  # 256 x 3
    pal = np.zeros((256, 3), dtype=np.uint8)
    pal[1:] = lut[np.linspace(0, 255, 255).astype(int)]
    return pal.reshape(-1)


_PALETTE: Optional[bytes] = None
_ALPHA = bytes([0] + [215] * 255)


def _indices(rate: np.ndarray) -> np.ndarray:
    from app.dwd import icon  # noqa: PLC0415

    out = np.zeros(rate.shape, dtype=np.uint8)
    wet = np.isfinite(rate) & (rate >= icon.RAIN_MIN)
    if wet.any():
        scaled = np.sqrt(np.clip(rate[wet], 0, icon.RAIN_MAX)) / math.sqrt(icon.RAIN_MAX)
        out[wet] = 1 + np.clip((scaled * 254).astype(int), 0, 254)
    return out


def _level_for(zoom: int, levels: List[_Level]) -> int:
    """The coarsest image whose cells are no bigger than about two screen
    pixels: overviews for a wide view, the full grid close in."""
    pixel_m = 156543.03 * math.cos(math.radians(LAT0)) / (2 ** zoom)
    full = levels[0].width
    best = 0
    for i, level in enumerate(levels):
        cell = 2000.0 * full / level.width
        if cell <= 2.0 * pixel_m:
            best = i
    return best


def tile_bounds(z: int, x: int, y: int) -> Tuple[float, float, float, float]:
    n = 2 ** z
    west = x / n * 360 - 180
    east = (x + 1) / n * 360 - 180
    north = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    south = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + 1) / n))))
    return south, west, north, east


def in_domain(z: int, x: int, y: int) -> bool:
    if not (MIN_ZOOM <= z <= MAX_ZOOM and 0 <= x < 2 ** z and 0 <= y < 2 ** z):
        return False
    south, west, north, east = tile_bounds(z, x, y)
    b_south, b_west, b_north, b_east = BOUNDS
    return south < b_north and north > b_south and west < b_east and east > b_west


def render_tile(scan: Scan, z: int, x: int, y: int, ahead: Tuple[float, float] = (0.0, 0.0)) -> bytes:
    """One 256-pixel Web-Mercator tile, as a paletted PNG. ``ahead``: the scan
    moved on by that many cells (down, right), app/mapping/operacast.py."""
    global _PALETTE
    n = 2 ** z
    px = (x + (np.arange(TILE) + 0.5) / TILE) / n
    py = (y + (np.arange(TILE) + 0.5) / TILE) / n
    lon = px * 360.0 - 180.0
    lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * py))))
    lon_grid, lat_grid = np.meshgrid(lon, lat)
    col, row = to_pixels(lat_grid, lon_grid)
    col, row = col - ahead[1], row - ahead[0]

    levels = scan.levels()
    level = _level_for(z, levels)
    factor = levels[0].width / levels[level].width
    cols = np.floor(col / factor).astype(np.int64)
    rows = np.floor(row / factor).astype(np.int64)
    rate = scan.sample(level, cols, rows)
    rate[rate < NODATA_BELOW] = np.nan

    if _PALETTE is None:
        _PALETTE = _palette().tobytes()
    image = Image.fromarray(_indices(rate), mode="P")
    image.putpalette(_PALETTE)
    out = io.BytesIO()
    image.save(out, format="PNG", optimize=True, transparency=_ALPHA)
    return out.getvalue()


#: Tiles drawn, kept per scan. A tile is 1-15 kB; a map view is about 20.
_drawn: "OrderedDict[tuple, bytes]" = OrderedDict()
_drawn_lock = threading.Lock()
MAX_DRAWN = 800


def tile_png(scan: Scan, z: int, x: int, y: int, ahead: Tuple[float, float] = (0.0, 0.0)) -> bytes:
    key = (scan.stamp, z, x, y, ahead)
    with _drawn_lock:
        found = _drawn.get(key)
        if found is not None:
            _drawn.move_to_end(key)
            return found
    png = render_tile(scan, z, x, y, ahead)
    with _drawn_lock:
        _drawn[key] = png
        while len(_drawn) > MAX_DRAWN:
            _drawn.popitem(last=False)
    return png
