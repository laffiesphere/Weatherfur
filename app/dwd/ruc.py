"""Rain at the events after the radar forecast ends: ICON-D2-RUC, hours two to six.

DWD starts ICON-D2-RUC every hour and publishes the rain in 5-minute steps
(opendata.dwd.de, the same tree and packing as app/dwd/icon_native.py), about
35 minutes after the start. Against the rain the radar saw on 2026-12-27 the
radar's own forecast was clearly better for the first hour and a half and level
with this model at two hours, so the model only takes over where that ends
(app/dwd/raincast.py).

A file is the whole of Germany (about 0.5 MB, 540,000 cells) and cannot be cut.
So each is read down to one number per event and dropped before the next is
unpacked: 24 files and about 12 MB a run, at most one run an
hour, and only while somebody looks at a radar page. What stays in memory is
some 25 numbers per event, and the grid's coordinates (4 MB).
"""

from __future__ import annotations

import logging
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import requests

from app.dwd import icon_native, reach
from app.dwd.grib2 import STAT_ACCUMULATION, decode_message

logger = logging.getLogger(__name__)

PRODUCT = "icon-d2-ruc"
STEP = 10
#: From a little before the radar forecast's last time to six hours ahead.
FROM_MIN, TO_MIN = 90, 360
#: A run's first hours are out this long after its start.
OUT_AFTER = timedelta(minutes=35)
#: Between two looks for a run that is late, and after a failure.
RETRY = 300
RETRY_FAILED = 60
#: A file is here in 1 to 3 s. One that takes longer than this is asked for
#: again on a new connection, so many times.
FILE_LIMIT, FILE_TRIES = 15.0, 3
#: The whole run. What was read by then is kept, and the next try goes on there.
RUN_LIMIT = 150.0
THREADS = 3
#: A place this far from its cell is outside the model.
MAX_CELL_KM = 3.0

Place = Tuple[float, float]

_lock = threading.Lock()
_state: Dict[str, Any] = {}


def reset() -> None:
    with _lock:
        _state.clear()
        _state.update(run=None, series={}, missed=set(), next=float("-inf"), busy=False, partial=None)


reset()


def _key(lat: float, lon: float) -> str:
    return f"{lat:.3f},{lon:.3f}"


def _places(asked: Place) -> Dict[str, Place]:
    """Every event DWD's radar sees, so that one download serves them all."""
    from app.cons import events  # noqa: PLC0415 -- both are heavy
    from app.mapping import maps  # noqa: PLC0415 -- both are heavy

    found = {_key(*asked): asked}
    for lat, lon in [maps.place_for()] + [(e.latitude, e.longitude) for e in events.listed()]:
        if lat is not None and lon is not None and reach.dwd_box(lat, lon):
            found[_key(lat, lon)] = (lat, lon)
    return found


def _url(run: datetime, minutes: int) -> str:
    return f"{icon_native.run_url(PRODUCT, 'TOT_PREC', run)}PT{minutes // 60:03d}H{minutes % 60:02d}M.grib2"


def _leads(run: datetime, now: datetime) -> List[int]:
    """Minutes after the start of the run, every ten, for the hours wanted."""
    age = (now - run).total_seconds() / 60
    first = max(0, math.floor((age + FROM_MIN) / STEP) * STEP)
    return list(range(first, math.floor((age + TO_MIN) / STEP) * STEP + 1, STEP))


def _file(url: str, until: float) -> bytes:
    for attempt in range(1, FILE_TRIES + 1):
        left = until - time.monotonic()
        if left <= 0:
            raise TimeoutError(f"the run was not here after {RUN_LIMIT:.0f} s")
        try:
            return icon_native._get(url, timeout=10, within=min(FILE_LIMIT, left))
        except (TimeoutError, requests.ConnectionError, requests.Timeout) as exc:
            if attempt == FILE_TRIES:
                raise
            logger.info("ICON-RUC: asking again (%s)", exc)
    raise AssertionError("unreachable")


def _totals(run: datetime, places: Dict[str, Place]) -> Dict[int, Dict[str, float]]:
    """The sums read so far for this run and these places, by minutes: a try
    that ran out of time leaves them for the next one."""
    held = _state["partial"]
    if held is None or held[0] != run or held[1] != set(places):
        held = _state["partial"] = (run, set(places), {})
    return held[2]


def read_run(run: datetime, places: Dict[str, Place], now: datetime) -> Dict[str, List[List[float]]]:
    """[[unix time, mm in the 10 minutes before it], ...] for each place."""
    until = time.monotonic() + RUN_LIMIT
    totals = _totals(run, places)
    cells = {
        key: cell["index"] for key, cell in icon_native.cells(PRODUCT, False, places).items()
        if cell["distance_km"] <= MAX_CELL_KM
    }
    uuid = icon_native.grid(PRODUCT, False).uuid
    series: Dict[str, List[List[float]]] = {key: [] for key in cells}
    leads = _leads(run, now)
    missing = [minutes for minutes in leads if minutes not in totals]
    pool = ThreadPoolExecutor(THREADS, thread_name_prefix="icon-ruc")
    try:
        # The packed files (0.5 MB) come side by side; each is unpacked alone.
        for minutes, data in zip(missing, pool.map(lambda m: _file(_url(run, m), until), missing)):
            message = decode_message(data)
            if message.grid_uuid and uuid and message.grid_uuid != uuid:
                raise icon_native.NativeError(f"ICON-RUC is on grid {message.grid_uuid[:8]}, not {uuid[:8]}")
            if minutes and (message.statistic or (None, 0)) != (STAT_ACCUMULATION, minutes):
                raise icon_native.NativeError("ICON-RUC's rain is not summed from the start of the run any more")
            totals[minutes] = {key: float(message.values[index]) for key, index in cells.items()}
            del message, data  # the field goes before the next one comes
    finally:
        pool.shutdown(wait=True, cancel_futures=True)

    before: Dict[str, float] = {}
    for minutes in leads:
        total = totals[minutes]
        at = int((run + timedelta(minutes=minutes)).timestamp())
        for key, mm in total.items():
            if key in before and math.isfinite(mm) and math.isfinite(before[key]):
                series[key].append([at, round(max(0.0, mm - before[key]), 3)])
        before = total
    return series


def _refresh(asked: Place) -> None:
    wait = RETRY_FAILED
    try:
        now = datetime.now(timezone.utc)
        places = _places(asked)
        for run in icon_native.runs(PRODUCT, "TOT_PREC")[:2]:
            try:
                series = read_run(run, places, now)
            except FileNotFoundError:
                continue  # still being written: the run before has these hours too
            with _lock:
                _state.update(run=run, series=series, missed=set(places) - set(series), partial=None)
            wait = RETRY
            logger.info("ICON-RUC %s read for %d places", run.strftime("%d %b %H:%M UTC"), len(series))
            return
        wait = RETRY
        logger.warning("ICON-RUC: no complete run found")
    except Exception as exc:  # noqa: BLE001 -- the row ends with the radar forecast
        logger.warning("ICON-RUC unavailable: %s", exc)
    finally:
        with _lock:
            _state.update(busy=False, next=time.monotonic() + wait)


def at_point(lat: float, lon: float) -> Dict[str, Any]:
    """What is held for a place, at once; what is due is fetched in the
    background, as in raincast.at_point."""
    key = _key(lat, lon)
    now = datetime.now(timezone.utc)
    with _lock:
        run: Optional[datetime] = _state["run"]
        newer = run is None or now >= run + timedelta(hours=1) + OUT_AFTER
        unknown = key not in _state["series"] and key not in _state["missed"]
        due = not _state["busy"] and (newer or unknown) and time.monotonic() >= _state["next"]
        if due:
            _state["busy"] = True
        values = [pair for pair in _state["series"].get(key, []) if pair[0] > now.timestamp()]
        pending = _state["busy"]
    if due:
        threading.Thread(target=_refresh, args=((lat, lon),), daemon=True, name="icon-ruc").start()
    return {
        "model": "ICON-D2-RUC",
        "run": run.isoformat().replace("+00:00", "Z") if run else None,
        "step_minutes": STEP,
        "values": values,
        "pending": pending,
    }
