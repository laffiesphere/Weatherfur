"""Native ICON output from DWD's ``opendata.dwd.de/weather/nwp/v1`` tree.

The ``v1`` tree is the model on its own icosahedral grid -- no regridding, no
interpolation -- one uncompressed GRIB2 file per variable, run, step (and
ensemble member), CCSDS-packed (``app/dwd/ccsds.py``)::

    v1/m/<model>/p/<VARIABLE>/r/<run, ISO>/s/PT<hhh>H00M.grib2
    v1/m/<model>/p/<VARIABLE>/r/<run, ISO>/e/<member>/s/PT<hhh>H00M.grib2

A point forecast reads the one grid cell nearest each place, from every file:
whole fields are downloaded (a cell cannot be cut out of a CCSDS stream) and
reduced to a handful of numbers at once. What is kept per place is an hourly
series in the units the rest of the site uses.

Measured 2026-11-16: an ICON-D2 run of the ten variables a point forecast
needs is ~350 MB to +48 h; ICON-EU ~480 MB to +51 h; ICON-D2-EPS precipitation
(20 members, +48 h) ~620 MB; ICON-EU-EPS (40 members) ~1 GB to +120 h.
"""

from __future__ import annotations

import logging
import math
import re
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from app import config, store
from app.config import settings
from app.dwd.client import get_session
from app.dwd.grib2 import STAT_ACCUMULATION, STAT_AVERAGE, Message, decode_message
from app.weather.meteo import relative_humidity

logger = logging.getLogger(__name__)

BASE_URL = "https://opendata.dwd.de/weather/nwp/v1/m"

#: Variables of a deterministic point forecast, and the reference one whose
#: listing says how far a run has got.
DETERMINISTIC = ("T_2M", "TD_2M", "U_10M", "V_10M", "VMAX_10M", "CLCT", "TOT_PREC", "ASWDIR_S", "ASWDIFD_S", "WW")
ENSEMBLE = ("TOT_PREC",)
REFERENCE = {False: "T_2M", True: "TOT_PREC"}

EARTH_RADIUS_KM = 6371.0
DOWNLOAD_THREADS = 6

_STEP = re.compile(r'href="PT(\d{3})H00M\.grib2">[^<]*</a>\s+\S+ \S+\s+(\d+)')
_RUN = re.compile(r'href="(\d{4}-\d{2}-\d{2}T\d{2}%3A\d{2})/"')


class NativeError(RuntimeError):
    pass


# ---------------------------------------------------------------- listings


#: Seconds one file may take from first to last byte, unless the caller says.
FILE_LIMIT = 180.0


def _get(url: str, timeout: Optional[float] = None, within: float = FILE_LIMIT) -> bytes:
    """``timeout`` only limits the silence between two pieces; a connection
    that trickles never reaches it (ICON-RUC took over six minutes one evening,
    2026-12-27). ``within`` limits the whole download."""
    until = time.monotonic() + within
    with get_session().get(url, timeout=timeout or settings.request_timeout, stream=True) as response:
        if response.status_code == 404:
            raise FileNotFoundError(url)
        response.raise_for_status()
        data = bytearray()
        # Small pieces: the clock is only looked at between two of them.
        for part in response.iter_content(8192):
            data += part
            if time.monotonic() > until:
                # Leaving the block drops the connection, so the next try gets a new one.
                raise TimeoutError(f"{url} was not here after {within:.0f} s")
        return bytes(data)


def _run_text(run: datetime) -> str:
    return urllib.parse.quote(run.strftime("%Y-%m-%dT%H:%M"), safe="")


def run_url(product: str, variable: str, run: datetime, member: Optional[int] = None) -> str:
    tail = f"e/{member:02d}/s/" if member else "s/"
    return f"{BASE_URL}/{product}/p/{variable}/r/{_run_text(run)}/{tail}"


def file_url(product: str, variable: str, run: datetime, step: int, member: Optional[int] = None) -> str:
    return f"{run_url(product, variable, run, member)}PT{step:03d}H00M.grib2"


def runs(product: str, variable: str) -> List[datetime]:
    """Runs DWD currently holds for ``variable``, newest first."""
    html = _get(f"{BASE_URL}/{product}/p/{variable}/r/").decode("utf-8", "replace")
    found = [
        datetime.strptime(urllib.parse.unquote(text), "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
        for text in _RUN.findall(html)
    ]
    return sorted(found, reverse=True)


def steps(product: str, variable: str, run: datetime, member: Optional[int] = None) -> Dict[int, int]:
    """Full-hour steps published so far for a run: lead hour -> file size."""
    try:
        html = _get(run_url(product, variable, run, member)).decode("utf-8", "replace")
    except FileNotFoundError:
        return {}
    return {int(step): int(size) for step, size in _STEP.findall(html)}


# ---------------------------------------------------------------- grids


@dataclass
class Grid:
    product: str
    uuid: str
    latitude: np.ndarray  # degrees, one per cell
    longitude: np.ndarray

    def nearest(self, latitude: float, longitude: float) -> Dict[str, Any]:
        lat, lon = np.radians(self.latitude), np.radians(self.longitude)
        p, q = math.radians(latitude), math.radians(longitude)
        h = np.sin((lat - p) / 2) ** 2 + math.cos(p) * np.cos(lat) * np.sin((lon - q) / 2) ** 2
        index = int(np.argmin(h))
        return {
            "index": index,
            "latitude": round(float(self.latitude[index]), 5),
            "longitude": round(float(self.longitude[index]), 5),
            "distance_km": round(2 * EARTH_RADIUS_KM * math.asin(math.sqrt(float(h[index]))), 2),
        }


_grids: Dict[str, Grid] = {}


def _grid_file(product: str) -> Path:
    directory = config.data_dir() or (config.ROOT / "data")
    target = directory if directory.is_dir() else store.path().parent
    return target / "grids" / f"{product}.npz"


def grid(product: str, ensemble: bool) -> Grid:
    """The cell coordinates of ``product`` (CLAT/CLON), kept on disk: they only
    change when DWD changes the grid, which the UUID would show."""
    if product in _grids:
        return _grids[product]
    path = _grid_file(product)
    if path.exists():
        try:
            with np.load(path) as saved:
                loaded = Grid(product, str(saved["uuid"]), saved["latitude"], saved["longitude"])
            _grids[product] = loaded
            return loaded
        except Exception as exc:  # noqa: BLE001 - fetched again below
            logger.warning("Grid cache %s unreadable (%s); fetching it again", path, exc)

    run = runs(product, "CLAT")[0]
    member = 1 if ensemble else None
    lat = decode_message(_get(file_url(product, "CLAT", run, 0, member), timeout=60))
    lon = decode_message(_get(file_url(product, "CLON", run, 0, member), timeout=60))
    if lat.grid_uuid != lon.grid_uuid:
        raise NativeError(f"{product}: CLAT and CLON are on different grids")
    fetched = Grid(product, lat.grid_uuid, lat.values.astype(np.float32), lon.values.astype(np.float32))
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(path, uuid=fetched.uuid, latitude=fetched.latitude, longitude=fetched.longitude)
    except OSError as exc:
        logger.warning("Could not keep the %s grid at %s: %s", product, path, exc)
    _grids[product] = fetched
    logger.info("%s grid %s: %d cells", product, fetched.uuid[:8], fetched.latitude.size)
    return fetched


def cells(product: str, ensemble: bool, places: Dict[str, Tuple[float, float]]) -> Dict[str, Dict[str, Any]]:
    """The nearest cell of every place, remembered in the store."""
    the_grid = grid(product, ensemble)
    out = {}
    for key, (latitude, longitude) in places.items():
        cell = store.get_cell(the_grid.uuid, key)
        if cell is None:
            cell = the_grid.nearest(latitude, longitude)
            store.put_cell(the_grid.uuid, key, cell)
        out[key] = cell
    return out


# ---------------------------------------------------------------- time series


def per_interval(messages: Sequence[Optional[Message]], values: Sequence[Optional[float]]) -> List[Optional[float]]:
    """The value of each step for the hour ending at it.

    Read off the time range each GRIB product states (checked 2026-11-16 for
    ICON-D2 and ICON-EU):

    * instantaneous (CLCT, T_2M, WW): the value itself;
    * one hour of its own (VMAX_10M, "maximum since the last output"): itself;
    * from the start of the run (TOT_PREC accumulated, ASWDIR_S/ASWDIFD_S
      averaged): the difference to the step before, weighted by the spans.

    Anything else -- step 0, a missing neighbour, steps more than an hour
    apart -- is None rather than a guess."""
    out: List[Optional[float]] = []
    for index, (message, value) in enumerate(zip(messages, values)):
        if message is None or value is None:
            out.append(None)
            continue
        if message.statistic is None:
            out.append(value)
            continue
        kind, span = message.statistic
        if span == 60:
            out.append(max(0.0, value) if kind in (STAT_ACCUMULATION, STAT_AVERAGE) else value)
            continue
        previous = messages[index - 1] if index else None
        previous_value = values[index - 1] if index else None
        if (
            previous is None
            or previous_value is None
            or previous.statistic is None
            or previous.statistic[0] != kind
            or previous.forecast_minutes != message.forecast_minutes
            or span - previous.statistic[1] != 60
        ):
            out.append(None)
        elif kind == STAT_ACCUMULATION:
            out.append(max(0.0, value - previous_value))
        elif kind == STAT_AVERAGE:
            out.append(max(0.0, (value * span - previous_value * previous.statistic[1]) / 60.0))
        else:
            out.append(None)
    return out


def _round(value: Optional[float], digits: int = 2) -> Optional[float]:
    if value is None or not math.isfinite(value):
        return None
    return round(value, digits)


def deterministic_series(
    run: datetime,
    lead: List[int],
    fields: Dict[str, List[Optional[float]]],
    messages: Dict[str, List[Optional[Message]]],
) -> Dict[str, Any]:
    """One place's hourly series from the raw values of every step."""
    hourly_precip = per_interval(messages["TOT_PREC"], fields["TOT_PREC"])
    direct = per_interval(messages["ASWDIR_S"], fields["ASWDIR_S"])
    diffuse = per_interval(messages["ASWDIFD_S"], fields["ASWDIFD_S"])
    gusts = per_interval(messages["VMAX_10M"], fields["VMAX_10M"])

    out: Dict[str, List[Optional[float]]] = {name: [] for name in (
        "temperature", "dewpoint", "humidity", "wind_speed", "wind_direction", "wind_gust",
        "cloud_cover", "precipitation", "solar_radiation", "weather_code",
    )}
    for i, _step in enumerate(lead):
        t = fields["T_2M"][i]
        td = fields["TD_2M"][i]
        u, v = fields["U_10M"][i], fields["V_10M"][i]
        temperature = t - 273.15 if t is not None else None
        dewpoint = td - 273.15 if td is not None else None
        out["temperature"].append(_round(temperature))
        out["dewpoint"].append(_round(dewpoint))
        out["humidity"].append(
            relative_humidity(temperature, dewpoint) if temperature is not None and dewpoint is not None else None
        )
        if u is not None and v is not None:
            out["wind_speed"].append(_round(math.hypot(u, v)))
            # Where the wind comes from, as meteorology counts it.
            out["wind_direction"].append(_round(math.degrees(math.atan2(-u, -v)) % 360.0, 0))
        else:
            out["wind_speed"].append(None)
            out["wind_direction"].append(None)
        out["wind_gust"].append(_round(gusts[i]))
        out["cloud_cover"].append(_round(fields["CLCT"][i], 0))
        out["precipitation"].append(_round(hourly_precip[i]))
        radiation = None if direct[i] is None or diffuse[i] is None else direct[i] + diffuse[i]
        out["solar_radiation"].append(_round(radiation, 1))
        code = fields["WW"][i]
        out["weather_code"].append(int(round(code)) if code is not None and math.isfinite(code) else None)
    return {"times": [int((run + timedelta(hours=h)).timestamp()) for h in lead], "fields": out}


def ensemble_series(
    run: datetime,
    lead: List[int],
    members: List[Tuple[List[Optional[Message]], List[Optional[float]]]],
) -> Dict[str, Any]:
    """Every member's rain for each hour, from its accumulations."""
    hourly = [[_round(v) for v in per_interval(msgs, vals)] for msgs, vals in members]
    return {"times": [int((run + timedelta(hours=h)).timestamp()) for h in lead], "members": hourly}


# ---------------------------------------------------------------- fetching


@dataclass
class Fetched:
    payloads: Dict[str, Dict[str, Any]]
    size: int
    files: int


def _read(url: str, indices: Dict[str, int], uuid: str, optional: bool = False):
    """(message, values at the cells, bytes), or (None, {}, 0) for an optional
    file that is not there: ICON-D2 publishes no WW for step 0."""
    try:
        data = _get(url, timeout=120)
    except FileNotFoundError:
        if optional:
            return None, {}, 0
        raise
    message = decode_message(data)
    if message.grid_uuid and uuid and message.grid_uuid != uuid:
        raise NativeError(f"{url} is on grid {message.grid_uuid[:8]}, not {uuid[:8]}")
    values = {}
    for key, index in indices.items():
        value = float(message.values[index])
        values[key] = value if math.isfinite(value) else None
    # Only the few numbers leave this function, not the field.
    message.values = np.empty(0)
    return message, values, len(data)


def fetch_run(
    product: str,
    ensemble: bool,
    run: datetime,
    last_step: int,
    places: Dict[str, Tuple[float, float]],
    members: int = 0,
    on_progress: Optional[Callable[[int, int], None]] = None,
) -> Fetched:
    """Download steps 0..last_step of a run and keep the places' cells."""
    located = cells(product, ensemble, places)
    uuid = grid(product, ensemble).uuid
    indices = {key: cell["index"] for key, cell in located.items()}
    lead = list(range(0, last_step + 1))
    variables = ENSEMBLE if ensemble else DETERMINISTIC
    member_list = list(range(1, members + 1)) if ensemble else [None]

    jobs = [(variable, member, step) for variable in variables for member in member_list for step in lead]
    results: Dict[Tuple[str, Optional[int], int], Tuple[Message, Dict[str, Optional[float]]]] = {}
    size = 0
    done = 0
    with ThreadPoolExecutor(DOWNLOAD_THREADS) as pool:
        futures = {
            pool.submit(_read, file_url(product, variable, run, step, member), indices, uuid, step == 0): (variable, member, step)
            for variable, member, step in jobs
        }
        for future, job in futures.items():
            message, values, nbytes = future.result()  # one missing file (but step 0) fails the run
            results[job] = (message, values)
            size += nbytes
            done += 1
            if on_progress and done % 50 == 0:
                on_progress(done, len(jobs))

    payloads: Dict[str, Dict[str, Any]] = {}
    for key, cell in located.items():
        if ensemble:
            per_member = []
            for member in member_list:
                msgs = [results[("TOT_PREC", member, step)][0] for step in lead]
                vals = [results[("TOT_PREC", member, step)][1].get(key) for step in lead]
                per_member.append((msgs, vals))
            series = ensemble_series(run, lead, per_member)
        else:
            fields = {v: [results[(v, None, step)][1].get(key) for step in lead] for v in variables}
            msgs = {v: [results[(v, None, step)][0] for step in lead] for v in variables}
            series = deterministic_series(run, lead, fields, msgs)
        payloads[key] = {"cell": cell, "grid": uuid, **series}
    return Fetched(payloads=payloads, size=size, files=len(jobs))


def estimate(product: str, ensemble: bool, run: datetime, last_step: int, members: int = 0) -> int:
    """Bytes a run would cost to fetch, from the listing of its reference
    variable (member 1 for an ensemble). Close enough for a budget."""
    listed = steps(product, REFERENCE[ensemble], run, 1 if ensemble else None)
    one = sum(size for step, size in listed.items() if step <= last_step)
    return one * (members if ensemble else len(DETERMINISTIC))
