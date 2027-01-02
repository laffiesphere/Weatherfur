"""What the long-range outlook knows, and the thread that keeps it fresh.

Pages never fetch anything for the outlook: they read what is here. A
background thread (started beside the native model worker in main.py's
lifespan, off with ``EFW_WORKER=0`` as in the tests) looks every
``POLL_MINUTES`` at which events need an outlook and refreshes what is older
than ``longrange.refresh_hours``:

* per place: EC46 weeks and SEAS5 months (a few kB each);
* once for Europe: ECMWF's regime chart and the NAO from EC46 and SEAS5;
* once per event, ever: its ERA5 climate (``climate.py``).

Everything is kept in ``longrange/state.json`` in the data directory, so a
restart shows the last outlook at once rather than "preparing".
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from app.config import settings

logger = logging.getLogger(__name__)

POLL_MINUTES = 15
#: The NAO climate never changes; the regime chart and the forecasts do.
KINDS = ("ec46", "seas5", "regimes", "nao_climate", "nao_ec46", "nao_seas5")

_lock = threading.RLock()
_state: Optional[Dict[str, Any]] = None
_state_path: Optional[Path] = None


def directory() -> Path:
    from app import store  # noqa: PLC0415

    return store.path().parent / "longrange"


def _path() -> Path:
    return directory() / "state.json"


def _load() -> Dict[str, Any]:
    global _state, _state_path
    with _lock:
        path = _path()
        if _state is not None and _state_path == path:
            return _state
        _state, _state_path = {kind: {} for kind in KINDS}, path
        try:
            with open(path, encoding="utf-8") as handle:
                stored = json.load(handle)
            for kind in KINDS:
                _state[kind] = stored.get(kind) or {}
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            logger.warning("Long-range state %s unreadable, starting empty: %s", path, exc)
        return _state


def _save() -> None:
    with _lock:
        path = _path()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump(_load(), handle, separators=(",", ":"))
            tmp.replace(path)
        except OSError as exc:
            logger.warning("Long-range state not saved: %s", exc)


def get(kind: str, key: str = "") -> Optional[Any]:
    entry = _load()[kind].get(key)
    return entry["value"] if entry else None


def age_hours(kind: str, key: str = "") -> Optional[float]:
    entry = _load()[kind].get(key)
    if not entry:
        return None
    return (time.time() - entry["at"]) / 3600


def stamp(kind: str, key: str = "") -> Optional[float]:
    """When ``kind``/``key`` was last stored: a version for caches."""
    entry = _load()[kind].get(key)
    return entry["at"] if entry else None


def put(kind: str, key: str, value: Any) -> None:
    with _lock:
        _load()[kind][key] = {"at": time.time(), "value": value}
        _save()


def reset() -> None:
    """Forget what is in memory (tests; a new data directory)."""
    global _state, _state_path
    with _lock:
        _state, _state_path = None, None


def place_key(latitude: float, longitude: float) -> str:
    return f"{latitude:.3f},{longitude:.3f}"


# ---------------------------------------------------------------- refresh


def wanted(now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """The events that have days only an outlook can cover: not over, and a
    last day at least ``REACH_DAYS`` ahead (the hourly forecast's reach).
    A sample shown as a preview counts by its real dates; test entries with
    relative dates live inside the forecast and need none."""
    from app.cons import events  # noqa: PLC0415 - events imports this package
    from app.longrange import REACH_DAYS  # noqa: PLC0415

    now = now or datetime.now(timezone.utc)
    out = []
    for event in events.catalogue():
        if event.phase(now) == "past":
            continue
        dates = [d["date"] for d in event.days()]
        today = now.astimezone(event.tz).date()
        if max(dates) < today + timedelta(days=REACH_DAYS):
            continue
        out.append({"event": event, "dates": dates})
    return out


def _stale(kind: str, key: str = "") -> bool:
    hours = age_hours(kind, key)
    return hours is None or hours >= settings.longrange.refresh_hours


def _low_spec() -> bool:
    from app import switches  # noqa: PLC0415

    try:
        return switches.low_spec()
    except Exception:  # noqa: BLE001
        return False


def cycle(now: Optional[datetime] = None, say: Callable[[str], None] = logger.info) -> List[str]:
    """One look at what is needed; fetch what is missing or old. Returns
    what was done, for ``python -m app.cli longrange``."""
    from app.longrange import climate, nao, regimes, sources  # noqa: PLC0415

    done: List[str] = []
    if not settings.longrange.enabled:
        return done
    targets = wanted(now)
    if not targets:
        return done

    def attempt(label: str, job: Callable[[], None]) -> None:
        try:
            job()
            done.append(label)
            say(f"long range: {label}")
        except Exception as exc:  # noqa: BLE001 - one source down, the rest go on
            logger.warning("Long range: %s failed: %s", label, exc)
            done.append(f"{label} FAILED: {exc}")

    # The admin's low spec mode (app/switches.py): no new outlook; only an
    # event's own ERA5 climate, fetched once ever, below.
    lean = _low_spec()
    if lean:
        say("long range: low spec mode, no new outlook")
    if not lean and settings.longrange.regimes and _stale("regimes"):
        attempt("regimes", lambda: put("regimes", "", regimes.from_chart(sources.ecmwf_chart(regimes.PRODUCT))))
    if not lean and get("nao_climate") is None:
        attempt("nao climate", lambda: put("nao_climate", "", nao.build_climate()))
    if not lean and get("nao_climate") is not None:
        if _stale("nao_ec46"):
            attempt("nao ec46", lambda: put("nao_ec46", "", nao.forecast_ec46(get("nao_climate"))))
        if _stale("nao_seas5"):
            attempt("nao seas5", lambda: put("nao_seas5", "", nao.forecast_seas5(get("nao_climate"))))

    seen = set()
    for target in targets:
        event = target["event"]
        key = place_key(event.latitude, event.longitude)
        if key not in seen and not lean:
            seen.add(key)
            if _stale("ec46", key):
                attempt(f"ec46 {key}", lambda: put("ec46", key, sources.ec46_weekly(event.latitude, event.longitude, event.timezone)))
            if _stale("seas5", key):
                attempt(f"seas5 {key}", lambda: put("seas5", key, sources.seas5_monthly(event.latitude, event.longitude, event.timezone)))
        window = climate.Window.around(event.latitude, event.longitude, event.timezone, target["dates"])
        if climate.find(window) is None:
            attempt(f"climate {event.slug}", lambda: climate.fetch(window, say))
    return done


class Refresher:
    """The background thread. One per process; harmless if two processes run
    one each (they would fetch the same few kB twice)."""

    def __init__(self) -> None:
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self.last_cycle: Optional[str] = None
        self.last_done: List[str] = []

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> bool:
        if self.running:
            return True
        if os.environ.get("EFW_WORKER") == "0" or not settings.longrange.enabled:
            logger.info("Long-range refresher is off")
            return False
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="longrange", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.last_done = cycle()
            except Exception:  # noqa: BLE001 - the thread must outlive one bad cycle
                logger.exception("Long-range cycle failed")
            self.last_cycle = datetime.now(timezone.utc).isoformat()
            self._stop.wait(POLL_MINUTES * 60)

    def status(self) -> Dict[str, Any]:
        return {
            "running": self.running,
            "last_cycle": self.last_cycle,
            "last_done": self.last_done,
            "ages_h": {
                kind: {key: round(age_hours(kind, key) or 0, 1) for key in _load()[kind]} for kind in KINDS
            },
        }


refresher = Refresher()
