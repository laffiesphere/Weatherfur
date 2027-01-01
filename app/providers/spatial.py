"""Model fields as grids, cut to the area: Open-Meteo's spatial open data.

Open-Meteo publishes every model it serves a second time, one file per
forecast hour with the whole domain and every field, on AWS open data
(``data_spatial/<dataset>/<run>/<valid>.om``). A file is 25 to 100 MB, but it
is stored in 32 by 32 cell chunks behind an index at its end, so a reader that
asks for byte ranges gets only the chunks over the area. Measured on
2026-11-25 for a 3° by 4.5° box: 0.7 to 1 MB a forecast hour for seven
fields, out of 33 to 96 MB files. No API call is spent: the bucket is open
data, outside the 10,000 calls a day.

* ``latest(dataset)``: the newest complete run, its hours and its fields;
* ``read(...)``: fields of one hour, resampled onto a regular latitude and
  longitude grid over the box, north up, NaN outside the model's domain.

The grids are regular latitude/longitude, or (the Met Office UK models) a
rectangle on a Lambert azimuthal equal-area projection, whose extents come from
the catalogue's ``laea`` (the file's own BBOX is only the enclosing box), or
ICON's own triangles (``CELL_GRIDS``): one long row of cells, in the order of
DWD's CLAT and CLON files. The regular copies of ICON stopped on 2026-11-30.

Reads go through 64 kB blocks kept in memory (``BLOCK_CACHE_MB``): the index
and the chunks of the next hour of the same field are often in a block already
fetched. Every byte read is counted per dataset and day (``usage()``).

Decoding is the ``omfiles`` package (Open-Meteo's own, needs only numpy).
"""

from __future__ import annotations

import logging
import math
import re
import threading
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import requests

from app.dwd.client import TTLCache, get_session

logger = logging.getLogger(__name__)

BASE_URL = "https://openmeteo.s3.amazonaws.com/data_spatial"
BLOCK = 64 * 1024
BLOCK_CACHE_MB = 64
#: A read larger than this goes in one request and is not kept: a chunk of
#: data, read once, where the blocks are for the index that is read again.
DIRECT_READ = 4 * BLOCK
LATEST_TTL = 300
TIMEOUT = 30

_latest = TTLCache(max_entries=64)


class SpatialError(RuntimeError):
    pass


# ------------------------------------------------------------- byte ranges

_usage_lock = threading.Lock()
_usage: Dict[str, Dict[str, int]] = {}  # day -> dataset -> bytes


_local = threading.local()


def thread_bytes() -> int:
    """Bytes this thread has read so far: a render's cost is the difference."""
    return getattr(_local, "bytes", 0)


def _count(dataset: str, size: int) -> None:
    _local.bytes = getattr(_local, "bytes", 0) + size
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _usage_lock:
        per_day = _usage.setdefault(day, {})
        per_day[dataset] = per_day.get(dataset, 0) + size
        for old in sorted(_usage)[:-7]:
            del _usage[old]


def usage() -> Dict[str, Any]:
    """Bytes read today and in the last seven days, per dataset."""
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _usage_lock:
        today = dict(_usage.get(day, {}))
        week: Dict[str, int] = {}
        for per_day in _usage.values():
            for dataset, size in per_day.items():
                week[dataset] = week.get(dataset, 0) + size
    return {"today": today, "week": week, "today_mb": round(sum(today.values()) / 1e6, 2)}


class _Blocks:
    """64 kB blocks of remote files, least recently used out first."""

    def __init__(self, limit_bytes: int) -> None:
        self.limit = limit_bytes
        self.size = 0
        self.data: "OrderedDict[Tuple[str, int], bytes]" = OrderedDict()
        self.lock = threading.Lock()

    def get(self, key: Tuple[str, int]) -> Optional[bytes]:
        with self.lock:
            value = self.data.get(key)
            if value is not None:
                self.data.move_to_end(key)
            return value

    def put(self, key: Tuple[str, int], value: bytes) -> None:
        with self.lock:
            if key in self.data:
                return
            self.data[key] = value
            self.size += len(value)
            while self.size > self.limit and self.data:
                _k, old = self.data.popitem(last=False)
                self.size -= len(old)


_blocks = _Blocks(BLOCK_CACHE_MB * 1024 * 1024)
#: Blocks under way: whoever needs one too waits for it (the variables of a
#: map are read at the same time and share the file's index).
_coming: Dict[Tuple[str, int], "Future[bytes]"] = {}
_coming_lock = threading.Lock()
_sizes: Dict[str, int] = {}


def _ask(method: str, url: str, **kwargs: Any) -> requests.Response:
    """One request, and once more when the connection drops: the server closes
    idle ones, and the next request on such a connection fails."""
    try:
        return get_session().request(method, url, timeout=TIMEOUT, **kwargs)
    except requests.ConnectionError:
        return get_session().request(method, url, timeout=TIMEOUT, **kwargs)


class RangeFS:
    """What omfiles' reader asks of a file system: ``size`` and ``cat_file``.

    One per dataset, so the bytes are counted where they belong."""

    def __init__(self, dataset: str) -> None:
        self.dataset = dataset

    def size(self, path: str) -> int:
        if path not in _sizes:
            response = _ask("HEAD", path)
            if response.status_code == 404:
                raise FileNotFoundError(path)
            response.raise_for_status()
            _sizes[path] = int(response.headers["Content-Length"])
            if len(_sizes) > 2048:
                _sizes.pop(next(iter(_sizes)))
        return _sizes[path]

    def _get(self, path: str, start: int, end: int) -> bytes:
        response = _ask("GET", path, headers={"Range": f"bytes={start}-{end - 1}"})
        response.raise_for_status()
        _count(self.dataset, len(response.content))
        return response.content

    def _block(self, path: str, index: int) -> bytes:
        key = (path, index)
        with _coming_lock:
            found = _blocks.get(key)
            if found is not None:
                return found
            coming = _coming.get(key)
            mine = coming is None
            if coming is None:
                coming = _coming[key] = Future()
        if not mine:
            return coming.result()
        try:
            start = index * BLOCK
            found = self._get(path, start, min(self.size(path), start + BLOCK))
            _blocks.put(key, found)
            coming.set_result(found)
            return found
        except BaseException as exc:
            coming.set_exception(exc)
            raise
        finally:
            with _coming_lock:
                del _coming[key]

    def cat_file(self, path: str, start: Optional[int] = None, end: Optional[int] = None, **_kw: Any) -> bytes:
        size = self.size(path)
        start = start or 0
        end = size if end is None else min(end, size)
        if end <= start:
            return b""
        if end - start > DIRECT_READ:
            return self._get(path, start, end)
        first, last = start // BLOCK, (end - 1) // BLOCK
        joined = b"".join(self._block(path, i) for i in range(first, last + 1))
        offset = start - first * BLOCK
        return joined[offset : offset + end - start]


# ----------------------------------------------------------------- runs


def _when(text: str) -> datetime:
    return datetime.strptime(text.replace("Z", "")[:16], "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)


def latest(dataset: str) -> Dict[str, Any]:
    """``{"run", "valid_times", "variables", "crs_wkt"}`` of the newest complete run."""

    def fetch() -> Dict[str, Any]:
        response = get_session().get(f"{BASE_URL}/{dataset}/latest.json", timeout=TIMEOUT)
        if response.status_code in (403, 404):
            raise SpatialError(f"no spatial data for {dataset}")
        response.raise_for_status()
        _count(dataset, len(response.content))
        raw = response.json()
        return {
            "run": _when(raw["reference_time"]),
            "valid_times": [_when(v) for v in raw.get("valid_times") or []],
            "variables": sorted(set(raw.get("variables") or [])),
            "crs_wkt": raw.get("crs_wkt") or "",
            "completed": bool(raw.get("completed", True)),
        }

    return _latest.get_or_fetch(f"latest:{dataset}", LATEST_TTL, fetch)


def file_url(dataset: str, run: datetime, valid: datetime) -> str:
    return f"{BASE_URL}/{dataset}/{run:%Y/%m/%d/%H%M}Z/{valid:%Y-%m-%dT%H%M}.om"


# ----------------------------------------------------------------- grids


@dataclass(frozen=True)
class Grid:
    """Where a file's cells are. ``kind`` "ll": rows from ``south`` to
    ``north``, columns from ``west`` to ``east``. "laea": rows from ``y0`` to
    ``y1`` and columns from ``x0`` to ``x1`` km on the projection about
    (``lat0``, ``lon0``)."""

    kind: str
    ny: int
    nx: int
    south: float = 0.0
    west: float = 0.0
    north: float = 0.0
    east: float = 0.0
    lat0: float = 0.0
    lon0: float = 0.0
    x0: float = 0.0
    x1: float = 0.0
    y0: float = 0.0
    y1: float = 0.0

    @property
    def step_deg(self) -> float:
        if self.kind == "ll":
            return max((self.north - self.south) / max(1, self.ny - 1), (self.east - self.west) / max(1, self.nx - 1))
        return (self.x1 - self.x0) / max(1, self.nx - 1) / 111.2

    def fractional(self, lats: np.ndarray, lons: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Row and column, as fractions, of each point."""
        if self.kind == "ll":
            row = (lats - self.south) / (self.north - self.south) * (self.ny - 1)
            col = (lons - self.west) / (self.east - self.west) * (self.nx - 1)
            return row, col
        x, y = laea_xy(self.lat0, self.lon0, lats, lons)
        row = (y - self.y0) / (self.y1 - self.y0) * (self.ny - 1)
        col = (x - self.x0) / (self.x1 - self.x0) * (self.nx - 1)
        return row, col


def laea_xy(lat0: float, lon0: float, lats: np.ndarray, lons: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """app.providers.catalogue.laea_xy for arrays (km, the Met Office sphere)."""
    radius = 6371.229
    phi0, lam0 = math.radians(lat0), math.radians(lon0)
    phi, lam = np.radians(lats), np.radians(lons)
    denominator = 1 + math.sin(phi0) * np.sin(phi) + math.cos(phi0) * np.cos(phi) * np.cos(lam - lam0)
    k = np.sqrt(2 / np.maximum(denominator, 1e-9))
    x = radius * k * np.cos(phi) * np.sin(lam - lam0)
    y = radius * k * (math.cos(phi0) * np.sin(phi) - math.sin(phi0) * np.cos(phi) * np.cos(lam - lam0))
    return x, y


_BBOX = re.compile(r"BBOX\[([^\]]+)\]")


def grid_of(crs_wkt: str, shape: Sequence[int], laea: Optional[Sequence[float]] = None) -> Grid:
    ny, nx = int(shape[0]), int(shape[1])
    if "Lambert Azimuthal" in crs_wkt:
        if not laea:
            raise SpatialError("a Lambert equal-area grid needs the catalogue's laea extents")
        lat0, lon0, x0, x1, y0, y1 = (float(v) for v in laea)
        return Grid("laea", ny, nx, lat0=lat0, lon0=lon0, x0=x0, x1=x1, y0=y0, y1=y1)
    if not crs_wkt.lstrip().startswith("GEOGCRS"):
        raise SpatialError("only regular latitude/longitude and Lambert equal-area grids are read")
    found = _BBOX.search(crs_wkt)
    if not found:
        raise SpatialError("the grid has no BBOX")
    south, west, north, east = (float(v) for v in found.group(1).split(","))
    return Grid("ll", ny, nx, south=south, west=west, north=north, east=east)


# ------------------------------------------------------------ ICON's cells

#: Datasets on ICON's triangles -> the DWD product whose grid they are on.
CELL_GRIDS = {"dwd_icon_d2_native": "icon-d2", "dwd_icon_eu_native": "icon-eu", "dwd_icon_global_native": "icon"}
CELL_CHUNK = 1024
#: Unwanted chunks read along rather than starting another request.
CELL_GAP = 6
NEIGHBOURS = 6

_layouts = TTLCache(max_entries=12)


@dataclass(frozen=True)
class CellLayout:
    """How a box's regular grid is made of cells: the stretches of cells to
    read, and for every point its nearest cells and their weights."""

    shape: Tuple[int, int]
    runs: Tuple[Tuple[int, int], ...]  # first and last+1 cell of each stretch
    cells: np.ndarray  # (points, NEIGHBOURS), positions in the stretches put end to end
    weights: np.ndarray  # the same shape, each row adding up to 1
    inside: np.ndarray  # points the model covers


def cell_layout(latitude: np.ndarray, longitude: np.ndarray, bbox: Sequence[float]) -> CellLayout:
    """The layout of ``bbox`` on cells at ``latitude``/``longitude`` (degrees)."""
    # The area of a cell from how many there are: the spacing in degrees.
    inner = np.abs(latitude - np.median(latitude)) < 2
    box_w = float(np.ptp(longitude[inner])) * math.cos(math.radians(float(np.median(latitude))))
    spacing = math.sqrt(box_w * 4.0 / max(1, int(inner.sum())))
    lats, lons = target_grid(bbox, spacing)
    shape = (len(lats), len(lons))
    south, west, north, east = bbox
    pad = 4 * spacing
    shrink = math.cos(math.radians((south + north) / 2))
    pad_lon = pad / max(0.1, shrink)
    wanted = np.where(
        (latitude > south - pad) & (latitude < north + pad) & (longitude > west - pad_lon) & (longitude < east + pad_lon)
    )[0]
    points = shape[0] * shape[1]
    if wanted.size == 0:
        none = np.zeros((points, NEIGHBOURS), dtype=np.int32)
        return CellLayout(shape, (), none, none.astype(np.float32), np.zeros(points, dtype=bool))

    chunks = np.unique(wanted // CELL_CHUNK)
    breaks = np.where(np.diff(chunks) > CELL_GAP)[0] + 1
    runs = tuple(
        (int(part[0]) * CELL_CHUNK, min(int(part[-1] + 1) * CELL_CHUNK, latitude.size)) for part in np.split(chunks, breaks)
    )
    offsets = np.cumsum([0] + [stop - start for start, stop in runs])
    which = np.searchsorted([start for start, _stop in runs], wanted, side="right") - 1
    position = wanted - np.array([start for start, _stop in runs])[which] + offsets[which]

    # Cells sorted into square bins a little wider than a cell, so a point's
    # neighbours are in its own bin and the eight around it.
    size = 1.6 * spacing
    cy = (latitude[wanted] - (south - pad)) / size
    cx = (longitude[wanted] - (west - pad_lon)) * shrink / size
    ny, nx = int(cy.max()) + 3, int(cx.max()) + 3
    bins = (cy.astype(int) + 1) * nx + cx.astype(int) + 1
    order = np.argsort(bins, kind="stable")
    ordered = bins[order]
    count = np.bincount(ordered, minlength=ny * nx)
    first = np.concatenate(([0], np.cumsum(count)[:-1]))
    table = np.full((ny * nx, int(count.max())), -1, dtype=np.int32)
    table[ordered, np.arange(ordered.size) - first[ordered]] = order

    mesh_lat, mesh_lon = np.meshgrid(lats, lons, indexing="ij")
    py = ((mesh_lat - (south - pad)) / size).ravel()
    px = ((mesh_lon - (west - pad_lon)) * shrink / size).ravel()
    row, col = py.astype(int) + 1, px.astype(int) + 1
    near_cells = np.zeros((points, NEIGHBOURS), dtype=np.int32)
    near = np.full((points, NEIGHBOURS), np.inf, dtype=np.float32)
    around = [(dy, dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
    for start in range(0, points, 20000):  # in slices: a few MB at a time
        part = slice(start, min(points, start + 20000))
        found = []
        for dy, dx in around:
            r, c = row[part] + dy, col[part] + dx
            ok = (r >= 0) & (r < ny) & (c >= 0) & (c < nx)
            got = table[np.where(ok, r * nx + c, 0)]
            found.append(np.where(ok[:, None], got, -1))
        candidates = np.concatenate(found, axis=1)
        dist = np.hypot(cy[candidates] - py[part][:, None], cx[candidates] - px[part][:, None])
        dist = np.where(candidates < 0, np.inf, dist)
        if candidates.shape[1] > NEIGHBOURS:
            best = np.argpartition(dist, NEIGHBOURS - 1, axis=1)[:, :NEIGHBOURS]
        else:
            best = np.arange(candidates.shape[1])[None, :].repeat(candidates.shape[0], axis=0)
        width = best.shape[1]
        near_cells[part, :width] = position[np.maximum(np.take_along_axis(candidates, best, axis=1), 0)]
        near[part, :width] = np.take_along_axis(dist, best, axis=1)
    nearest = near.min(axis=1)
    inside = nearest * size < 1.5 * spacing
    # Relative to the nearest cell, so the weights never all round to nothing.
    closest = np.where(np.isfinite(nearest), nearest, 0)[:, None]
    reach = 0.7 * spacing / size
    weights = np.where(np.isfinite(near), np.exp(-(near**2 - closest**2) / reach**2), 0)
    total = weights.sum(axis=1, keepdims=True)
    weights = (weights / np.where(total > 0, total, 1)).astype(np.float32)
    return CellLayout(shape, runs, near_cells, weights, inside)


def _layout_for(dataset: str, bbox: Sequence[float], size: int) -> CellLayout:
    from app.dwd import icon_native  # noqa: PLC0415 - only for ICON's own grid

    product = CELL_GRIDS.get(dataset)
    if product is None:
        raise SpatialError(f"{dataset} is on a grid of cells nobody has described")
    grid = icon_native.grid(product, False)
    if grid.latitude.size != size:
        raise SpatialError(f"{dataset}: {size} cells, but DWD's {product} grid has {grid.latitude.size}")
    key = f"{grid.uuid}:" + ",".join(f"{v:.3f}" for v in bbox)
    return _layouts.get_or_fetch(key, 24 * 3600, lambda: cell_layout(grid.latitude, grid.longitude, bbox))


def _read_cells(child: Any, layout: CellLayout) -> np.ndarray:
    if not layout.runs:
        return np.full(layout.shape, np.nan, dtype=np.float32)
    values = np.concatenate([np.asarray(child[0:1, a:b], dtype=np.float32).ravel() for a, b in layout.runs])
    out = (values[layout.cells] * layout.weights).sum(axis=1)
    return np.where(layout.inside, out, np.nan).astype(np.float32).reshape(layout.shape)


# ----------------------------------------------------------------- reading

_readers_lock = threading.Lock()
_readers: "OrderedDict[str, Tuple[Any, threading.Lock]]" = OrderedDict()


def _reader(dataset: str, url: str) -> Tuple[Any, threading.Lock]:
    """An open reader per file, kept for the next field of the same hour."""
    import omfiles  # noqa: PLC0415 - only the maps need it

    with _readers_lock:
        found = _readers.get(url)
        if found is not None:
            _readers.move_to_end(url)
            return found
    try:
        reader = omfiles.OmFileReader.from_fsspec(RangeFS(dataset), url)
    except FileNotFoundError:
        raise
    except Exception as exc:  # noqa: BLE001 - the decoder reports I/O as RuntimeError
        if "404" in str(exc) or "Not Found" in str(exc):
            raise FileNotFoundError(url) from exc
        raise SpatialError(f"{dataset}: cannot open {url.rsplit('/', 1)[-1]}: {exc}") from exc
    entry = (reader, threading.Lock())
    with _readers_lock:
        _readers[url] = entry
        while len(_readers) > 24:
            _url, (old, _lock) = _readers.popitem(last=False)
            try:
                old.close()
            except Exception:  # noqa: BLE001
                pass
    return entry


#: The variables of a map are downloaded at the same time (2027-01-01): one
#: after the other, an overview waited 5 seconds for some 20 answers.
_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="maps-read")


def target_grid(bbox: Sequence[float], step_deg: float, most: int = 420) -> Tuple[np.ndarray, np.ndarray]:
    """Latitudes (south to north) and longitudes of a regular grid over the box,
    about as fine as the model's own, at most ``most`` points a side."""
    south, west, north, east = bbox
    # One step for both axes, so the grid keeps the box's shape when capped.
    step = max(step_deg, (north - south) / (most - 1), (east - west) / (most - 1))
    ny = int(max(8, round((north - south) / step) + 1))
    nx = int(max(8, round((east - west) / step) + 1))
    return np.linspace(south, north, ny), np.linspace(west, east, nx)


def read(
    dataset: str,
    run: datetime,
    valid: datetime,
    variables: Sequence[str],
    bbox: Sequence[float],
    laea: Optional[Sequence[float]] = None,
) -> Dict[str, np.ndarray]:
    """``variables`` of one forecast hour over ``bbox`` (south, west, north,
    east), as arrays north up on ``target_grid``. A variable the file lacks is
    left out of the answer."""
    import omfiles  # noqa: PLC0415 - only the maps need it

    url = file_url(dataset, run, valid)
    reader, lock = _reader(dataset, url)
    with lock:
        names = {reader.get_child_by_index(i).name for i in range(reader.num_children)}
        try:
            crs = reader.get_child_by_name("crs_wkt").read_scalar()
        except Exception:  # noqa: BLE001
            crs = latest(dataset)["crs_wkt"]
        here = [name for name in variables if name in names]
        if len(here) == 1:
            return {here[0]: _read_one(dataset, reader, here[0], crs, bbox, laea)}

    def one(name: str) -> Tuple[np.ndarray, int]:
        # A reader is not safe in two threads, so each has its own. Opening it
        # costs no download: the file's index is in the blocks by now.
        before = thread_bytes()
        own = omfiles.OmFileReader.from_fsspec(RangeFS(dataset), url)
        try:
            values = _read_one(dataset, own, name, crs, bbox, laea)
        finally:
            own.close()
        return values, thread_bytes() - before

    out: Dict[str, np.ndarray] = {}
    for name, (values, size) in zip(here, _pool.map(one, here)):
        out[name] = values
        _local.bytes = thread_bytes() + size  # read for this thread's map
    return out


def _read_one(
    dataset: str, reader: Any, name: str, crs: str, bbox: Sequence[float], laea: Optional[Sequence[float]]
) -> np.ndarray:
    """One variable of an open file over the box, north up."""
    child = reader.get_child_by_name(name)
    if dataset in CELL_GRIDS:
        return _read_cells(child, _layout_for(dataset, bbox, int(child.shape[-1])))[::-1]
    grid = grid_of(crs, child.shape, laea)
    lats, lons = target_grid(bbox, grid.step_deg)
    mesh_lat, mesh_lon = np.meshgrid(lats, lons, indexing="ij")
    rows, cols = grid.fractional(mesh_lat, mesh_lon)
    inside = (rows >= 0) & (rows <= grid.ny - 1) & (cols >= 0) & (cols <= grid.nx - 1)
    if not inside.any():
        return np.full(mesh_lat.shape, np.nan, dtype=np.float32)[::-1]
    r0 = int(max(0, math.floor(rows[inside].min())))
    r1 = int(min(grid.ny, math.ceil(rows[inside].max()) + 2))
    c0 = int(max(0, math.floor(cols[inside].min())))
    c1 = int(min(grid.nx, math.ceil(cols[inside].max()) + 2))
    window = np.asarray(child[r0:r1, c0:c1], dtype=np.float32)
    return _bilinear(window, rows - r0, cols - c0, inside)[::-1]


def _bilinear(window: np.ndarray, rows: np.ndarray, cols: np.ndarray, inside: np.ndarray) -> np.ndarray:
    ny, nx = window.shape
    r = np.clip(rows, 0, ny - 1)
    c = np.clip(cols, 0, nx - 1)
    r0 = np.floor(r).astype(int)
    c0 = np.floor(c).astype(int)
    r1 = np.minimum(r0 + 1, ny - 1)
    c1 = np.minimum(c0 + 1, nx - 1)
    fr, fc = r - r0, c - c0
    value = (
        window[r0, c0] * (1 - fr) * (1 - fc)
        + window[r0, c1] * (1 - fr) * fc
        + window[r1, c0] * fr * (1 - fc)
        + window[r1, c1] * fr * fc
    )
    return np.where(inside, value, np.nan).astype(np.float32)


def nearest_valid(times: Sequence[datetime], when: datetime) -> Optional[datetime]:
    return min(times, key=lambda t: abs((t - when).total_seconds()), default=None)


def hours_from(times: Sequence[datetime], start: datetime, hours: int) -> List[datetime]:
    """The forecast hours from ``start`` (rounded down to the hour) to
    ``hours`` later."""
    start = start.replace(minute=0, second=0, microsecond=0)
    end = start.timestamp() + hours * 3600
    return [t for t in times if start <= t and t.timestamp() <= end]
