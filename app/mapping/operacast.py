"""The next hour on the European radar: OPERA's newest scan, moved along.

OPERA publishes what has fallen, not a forecast, so this makes the simplest
one there is: find out where the rain around an event has been going over the
last three scans (half an hour), and move the newest scan on in that direction.
It lets no shower grow, fade or turn, which is why it ends after an hour.

The movement comes from phase correlation: two scans of the same rain differ
mostly by a shift, which is a sharp peak in their correlation. The best few
peaks are tried on what is already known, and the one that carries the rain
best from scan to scan is taken. Where none does (a few scattered cells, rain
that forms and dies on the spot), there is no forecast.

Checked on 2026-12-27 at twelve places from Dublin to Warsaw, eleven times over
the day: the overlap with the rain that then fell was 0.60 after 15 minutes,
0.44 after 45 and 0.35 after 75, against 0.50, 0.36 and 0.27 for the scan left
where it was.

Cost: around each event 256 x 256 cells of three scans, 0.4 MB, worked out once
per scan and only while somebody looks. The map tiles are drawn by app/mapping/opera.py
from the scan it holds anyway, read a little further upwind.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from app.mapping import opera

logger = logging.getLogger(__name__)

#: Cells of 2 km on a side of the window around the event: 512 km.
WINDOW = 256
SCAN_MINUTES = 15
#: Rain from 0.1 mm/h, as elsewhere on the site.
WET = 0.1
#: Fewer wet cells than this say nothing about a direction (0.5 % of the window).
MIN_WET = 330
#: Nothing this close: dry for the hour, whichever way it blows (km, at 120 km/h).
REACH_KM = 130.0
MAX_KMH = 150.0
#: What the test on the known scans has to reach (overlap of wet cells, 0..1).
MIN_OVERLAP = 0.2
#: Minutes after the scan's own time, and the step of the buttons.
LIMIT = 75
STEP = 10
RETRY = 60
MAX_PLACES = 32

Shift = Tuple[float, float]  # rows down, columns right, in cells per scan


# ---------------------------------------------------------------- movement

def _surface(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    """How well each shift brings ``first`` onto ``second`` (0/1 masks)."""
    taper = np.hanning(first.shape[0])[:, None] * np.hanning(first.shape[1])[None, :]
    a = np.fft.rfft2((first - first.mean()) * taper)
    b = np.fft.rfft2((second - second.mean()) * taper)
    cross = a.conj() * b
    return np.fft.irfft2(cross / np.maximum(np.abs(cross), 1e-12), s=first.shape)


def _candidates(surface: np.ndarray, count: int = 8) -> List[Shift]:
    """The highest separate peaks, only for speeds rain can have, and rest."""
    steps = np.fft.fftfreq(WINDOW, 1 / WINDOW)
    surface = surface.copy()
    surface[np.hypot(steps[:, None], steps[None, :]) > MAX_KMH * SCAN_MINUTES / 60 / 2] = -1
    found: List[Shift] = [(0.0, 0.0)]
    for _ in range(count):
        r, c = np.unravel_index(int(np.argmax(surface)), surface.shape)
        found.append((float(steps[r]), float(steps[c])))
        around = np.arange(-1, 2)
        surface[np.ix_((r + around) % WINDOW, (c + around) % WINDOW)] = -1
    return found


def _moved(field: np.ndarray, shift: Shift, scans: float) -> np.ndarray:
    """``field`` moved on by whole cells; what comes in from outside is NaN."""
    dr, dc = round(shift[0] * scans), round(shift[1] * scans)
    out = np.full(field.shape, np.nan, dtype=np.float32)
    h, w = field.shape
    if abs(dr) < h and abs(dc) < w:
        out[max(0, dr):h + min(0, dr), max(0, dc):w + min(0, dc)] = \
            field[max(0, -dr):h + min(0, -dr), max(0, -dc):w + min(0, -dc)]
    return out


def overlap(forecast: np.ndarray, seen: np.ndarray) -> float:
    """Cells wet in both over cells wet in either (the critical success index)."""
    known = np.isfinite(forecast)
    f, s = (forecast >= WET) & known, (seen >= WET) & known
    either = int((f | s).sum())
    return float((f & s).sum()) / either if either else 0.0


def movement(fields: Sequence[np.ndarray]) -> Tuple[str, Optional[Shift]]:
    """What the last three scans say: ("moving", shift), ("dry", None) or
    ("unclear", None). Oldest first."""
    first, second, third = fields
    half = WINDOW / 2
    near = np.hypot(*np.mgrid[0:WINDOW, 0:WINDOW] - half + 0.5) * 2 <= REACH_KM
    if not (third[near] >= WET).any():
        return "dry", None
    wet = [(f >= WET).astype(np.float32) for f in fields]
    if min(int(w.sum()) for w in wet) < MIN_WET:
        return "unclear", None
    # Ground echoes and the edge of a radar's reach stand still, and their peak
    # at "no movement" is often the sharpest one while the rain does move
    # (Oslo and Zurich, 2026-12-27). So several peaks are tried on the rain
    # itself, and the one that carries it best from scan to scan wins.
    def carries(shift: Shift) -> float:
        return overlap(_moved(first, shift, 1), second) + overlap(_moved(second, shift, 1), third)

    best = max(_candidates(_surface(wet[0], wet[1]) + _surface(wet[1], wet[2])), key=carries)
    best = max(((best[0] + r, best[1] + c) for r in (0, -1, 1) for c in (0, -1, 1)), key=carries)
    # Half cells show over two scans: 4 km/h instead of 8.
    best = max(((best[0] + r, best[1] + c) for r in (0, -0.5, 0.5) for c in (0, -0.5, 0.5)),
               key=lambda shift: overlap(_moved(first, shift, 2), third))
    if overlap(_moved(second, best, 1), third) < MIN_OVERLAP:
        return "unclear", None
    return "moving", best


# ---------------------------------------------------------------- an event

class _Place:
    __slots__ = ("stamp", "valid", "state", "shift", "crops", "busy", "next", "failed")

    def __init__(self) -> None:
        self.stamp: Optional[str] = None  # the scan all of this is about
        self.valid: Optional[datetime] = None
        self.state = ""
        self.shift: Optional[Shift] = None
        self.crops: "OrderedDict[str, np.ndarray]" = OrderedDict()
        self.busy = False
        self.next = float("-inf")
        self.failed = False


_places: "OrderedDict[str, _Place]" = OrderedDict()
#: Movements whose tiles may be asked for: (stamp, name) -> shift. Free ones in
#: an address would let anybody make this server draw without end.
_moves: "OrderedDict[Tuple[str, str], Shift]" = OrderedDict()
_lock = threading.Lock()


def reset() -> None:
    with _lock:
        _places.clear()
        _moves.clear()


def crop(scan: "opera.Scan", lat: float, lon: float) -> np.ndarray:
    """The window around a place, mm/h, 0 where dry or unseen."""
    col, row = opera.to_pixels(np.array(lat), np.array(lon))
    half = WINDOW // 2
    cols, rows = np.meshgrid(
        np.arange(int(col) - half, int(col) + half), np.arange(int(row) - half, int(row) + half)
    )
    values = scan.sample(0, cols, rows)
    return np.where(np.isfinite(values) & (values > 0), values, 0).astype(np.float16)


def _name(shift: Shift) -> str:
    return f"{round(shift[0] * 10)}_{round(shift[1] * 10)}"


def _work_out(place: _Place, lat: float, lon: float) -> None:
    ok = False
    try:
        newest = opera.latest()
        scans = opera.recent(3)
        if len(scans) < 3 or scans[-1].stamp != newest.stamp:
            raise opera.OperaUnavailable("fewer than three scans in a row")
        crops: "OrderedDict[str, np.ndarray]" = OrderedDict()
        for scan in scans:
            held = place.crops.get(scan.stamp)
            crops[scan.stamp] = held if held is not None else crop(scan, lat, lon)
        gaps = {(b.valid - a.valid) for a, b in zip(scans, scans[1:])}
        if gaps != {timedelta(minutes=SCAN_MINUTES)}:
            raise opera.OperaUnavailable("a scan is missing")
        fields = [f.astype(np.float32) for f in crops.values()]
        state, shift = movement(fields)
        with _lock:
            place.stamp, place.valid = newest.stamp, newest.valid
            place.state, place.shift, place.crops = state, shift, crops
            if shift is not None:
                _moves[(newest.stamp, _name(shift))] = shift
                while len(_moves) > 2 * MAX_PLACES:
                    _moves.popitem(last=False)
        ok = True
    except Exception as exc:  # noqa: BLE001 -- the map keeps its scan, without a row
        logger.warning("OPERA forecast unavailable: %s", exc)
    finally:
        with _lock:
            place.busy, place.failed = False, not ok
            place.next = time.monotonic() + (0 if ok else RETRY)


def _rate(field: np.ndarray, shift: Shift, minutes: float) -> Optional[float]:
    """Rain rate at the event that long after the scan: what is upwind now.
    The mean of 3 x 3 cells: the place of a shower is not known to 2 km."""
    r = round(WINDOW / 2 - shift[0] * minutes / SCAN_MINUTES)
    c = round(WINDOW / 2 - shift[1] * minutes / SCAN_MINUTES)
    if not (1 <= r < WINDOW - 1 and 1 <= c < WINDOW - 1):
        return None
    return float(field[r - 1:r + 2, c - 1:c + 2].astype(np.float32).mean())


def _amount(place: _Place, minutes: float) -> Optional[float]:
    """mm in the ten minutes before that time."""
    if place.state == "dry":
        return 0.0
    field = place.crops[place.stamp]
    rates = [_rate(field, place.shift, max(0, minutes - back)) for back in (0, 3, 6, 9)]
    return None if None in rates else round(sum(rates) / len(rates) / 6, 3)


def at_point(lat: float, lon: float, now: Optional[datetime] = None) -> Dict[str, Any]:
    """The buttons for an event, at once; a new scan is worked out in the
    background and ``pending`` says so (as in app/dwd/raincast.py)."""
    now = now or datetime.now(timezone.utc)
    current = opera.newest_known()
    key = f"{lat:.3f},{lon:.3f}"
    with _lock:
        place = _places.setdefault(key, _Place())
        _places.move_to_end(key)
        while len(_places) > MAX_PLACES:
            _places.popitem(last=False)
        due = not place.busy and time.monotonic() >= place.next and (
            place.stamp is None or current is None or current != place.stamp)
        if due:
            place.busy = True
        pending = place.busy
        frames: List[Dict[str, Any]] = []
        state = place.state
        old = place.valid is None or now - place.valid > opera.MAX_AGE
        if not old and state in ("dry", "moving"):
            scan_at = place.valid
            frames.append({"t": int(scan_at.timestamp()), "mm": _amount(place, 0)})
            at = now.replace(minute=now.minute - now.minute % STEP, second=0, microsecond=0) + timedelta(minutes=STEP)
            while at <= scan_at + timedelta(minutes=LIMIT):
                lead = int((at - scan_at).total_seconds() // 60)
                frame: Dict[str, Any] = {"t": int(at.timestamp()), "mm": _amount(place, lead)}
                if state == "moving":
                    frame["tiles"] = f"/tiles/opera/{place.stamp}/{_name(place.shift)}/{lead}/{{z}}/{{x}}/{{y}}.png"
                frames.append(frame)
                at += timedelta(minutes=STEP)
    if due:
        threading.Thread(target=_work_out, args=(place, lat, lon), daemon=True, name="operacast").start()
    return {"state": "" if old else state, "frames": frames if len(frames) > 1 else [], "pending": pending}


def ahead(stamp: str, name: str, minutes: int) -> Optional[Shift]:
    """How far a tile's address says the scan has moved, in cells; None for
    one this server did not hand out."""
    if not 0 < minutes <= LIMIT:
        return None
    with _lock:
        shift = _moves.get((stamp, name))
    return (shift[0] * minutes / SCAN_MINUTES, shift[1] * minutes / SCAN_MINUTES) if shift else None
