"""What the climate view is made of, fetched once per place and kept.

* **ERA5 now** -- the long-range outlook's own store (``app/longrange/
  climate.py``, 1993 onwards). Fetched here too when the outlook has not
  (a con that is under way has no outlook, but it has a climate).
* **ERA5 then** -- the same hours for ``climate.then_years``, in a store of
  its own beside it: ``<data>/climate/era5/``. One Open-Meteo archive call
  per year, a few kB each.
* **The models** -- daily maximum and minimum temperature, mean dew point
  and rain of every model in ``climate.models``, for the same days, in
  every year the view needs (then, the base years, the future):
  ``<data>/climate/models/``. One climate-API call per year, about 7 kB.
  Years already stored are never fetched again, so a new base year (every
  January) costs one call.

A background thread (``Refresher``, started beside the long-range one; off
with ``EFW_WORKER=0``) looks every ``POLL_MINUTES`` for what is missing.
"""

from __future__ import annotations

import gzip
import json
import logging
import os
import threading
import time as clock
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.config import settings
from app.longrange import climate as clim
from app.longrange import sources

logger = logging.getLogger(__name__)

CLIMATE_URL = "https://climate-api.open-meteo.com/v1/climate"
#: The last day the HighResMIP models have.
MODELS_END = date(2050, 12, 31)
POLL_MINUTES = 30
#: Open-Meteo name -> our key, per model.
DAILY = {
    "temperature_2m_max": "tmax",
    "temperature_2m_min": "tmin",
    "dew_point_2m_mean": "td",
    "precipitation_sum": "rain",
}


def directory() -> Path:
    from app import store  # noqa: PLC0415 - next to the instance's store

    return store.path().parent / "climate"


def window_of(event: Any) -> clim.Window:
    """The days the view covers: the event's (with travel days) and the
    outlook's ``window_days`` either side, the same window the outlook
    stores, so one ERA5 download serves both."""
    dates = [d["date"] for d in event.days()]
    return clim.Window.around(event.latitude, event.longitude, event.timezone, dates)


def _years(span: List[int]) -> List[int]:
    return list(range(int(span[0]), int(span[1]) + 1))


def then_years() -> List[int]:
    return _years(settings.climate.then_years)


def early_years() -> List[int]:
    """ERA5 years this view keeps itself: from the first "then" year up to
    where the long-range store starts (1993). "Then" for the index, all of
    them for the warming stripes."""
    return list(range(int(settings.climate.then_years[0]), clim.FIRST_YEAR))


def future_years() -> List[int]:
    return _years(settings.climate.future_years)


def model_years(today: Any = None) -> List[int]:
    return sorted(set(then_years()) | set(clim.base_years(today)) | set(future_years()))


# ------------------------------------------------------------------ files


def _read(path: Path) -> Optional[Dict[str, Any]]:
    try:
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        logger.warning("Climate file %s unreadable: %s", path, exc)
        return None


def _write(path: Path, body: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as handle:
        json.dump(body, handle, separators=(",", ":"))
    tmp.replace(path)


def era5_then_path(window: clim.Window) -> Path:
    return directory() / "era5" / f"{window.name}.json.gz"


def models_path(window: clim.Window) -> Path:
    return directory() / "models" / f"{window.name}.json.gz"


_loaded: Dict[Path, Tuple[float, Any]] = {}


def _cached(path: Path, build: Callable[[Dict[str, Any]], Any]) -> Optional[Any]:
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return None
    hit = _loaded.get(path)
    if hit and hit[0] == mtime:
        return hit[1]
    body = _read(path)
    if body is None:
        return None
    value = build(body)
    _loaded[path] = (mtime, value)
    return value


def era5_now(window: clim.Window) -> Optional[clim.Climate]:
    path = clim.find(window)
    return None if path is None else clim.load(path)


def era5_then(window: clim.Window) -> Optional[clim.Climate]:
    """The stored "then" years, if all of them are there."""
    found = _cached(era5_then_path(window), clim.Climate)
    if found is None or any(y not in found.hours for y in then_years()):
        return None
    return found


def models(window: clim.Window) -> Optional[Dict[str, Any]]:
    """The stored model days: {"models": [...], "years": {year: {"time":
    [...], model: {"tmax": [...], ...}}}}. None until every year the view
    needs is there."""
    found = _cached(models_path(window), lambda body: body)
    if found is None:
        return None
    have = found.get("years") or {}
    if any(str(y) not in have for y in model_years()):
        return None
    return found


def stamp(window: clim.Window) -> Tuple[Optional[float], ...]:
    """A version of everything a window's result is built from, for caches."""
    out = []
    for path in (clim.find(window), era5_then_path(window), models_path(window)):
        try:
            out.append(path.stat().st_mtime if path else None)
        except OSError:
            out.append(None)
    return tuple(out)


# ------------------------------------------------------------------ fetch


def model_days(window: clim.Window, year: int) -> Dict[str, Any]:
    """Every model's days of ``year``'s window, one climate-API call."""
    lo, hi = window.span(year)
    # A con late in December reaches into January, past where the models end:
    # the whole year was refused, and its climate never came.
    hi = min(hi, MODELS_END)
    names = list(settings.climate.models)
    params: Dict[str, Any] = {
        "latitude": window.latitude,
        "longitude": window.longitude,
        "start_date": lo.isoformat(),
        "end_date": hi.isoformat(),
        "models": ",".join(names),
        "daily": ",".join(DAILY),
        "timezone": window.tz,
    }
    payload = sources._get(sources._url("climate_url", CLIMATE_URL), params)  # noqa: SLF001 - one call counter
    daily = payload.get("daily") or {}
    if not daily.get("time"):
        raise sources.SourceError("Climate API: no days in the answer")
    out: Dict[str, Any] = {"time": daily["time"]}
    for model in names:
        columns = {}
        for theirs, ours in DAILY.items():
            # One model asked for: no suffix. Several: "<name>_<model>".
            column = daily.get(f"{theirs}_{model}") if len(names) > 1 else daily.get(theirs)
            columns[ours] = column or [None] * len(daily["time"])
        out[model] = columns
    return out


def fetch_models(window: clim.Window, say: Callable[[str], None] = logger.info, pause: float = 0.6) -> int:
    """The years still missing from a place's model store. Saved after
    every few years, so a failure halfway keeps what came."""
    path = models_path(window)
    body = _read(path) or {}
    if body.get("models") != list(settings.climate.models):
        body = {}  # another set of models: start again
    body.setdefault("latitude", window.latitude)
    body.setdefault("longitude", window.longitude)
    body.setdefault("timezone", window.tz)
    body["models"] = list(settings.climate.models)
    body["source"] = "CMIP6 HighResMIP via Open-Meteo climate API"
    years = body.setdefault("years", {})
    missing = [y for y in model_years() if str(y) not in years]
    for n, year in enumerate(missing, start=1):
        years[str(year)] = model_days(window, year)
        if n % 5 == 0:
            _write(path, body)
        clock.sleep(pause)
    if missing:
        body["fetched_at"] = datetime.now(timezone.utc).isoformat()
        _write(path, body)
        say(f"climate models {window.name}: {len(missing)} years")
    return len(missing)


def fetch_era5_then(window: clim.Window, say: Callable[[str], None] = logger.info, pause: float = 0.5) -> int:
    path = era5_then_path(window)
    body = _read(path) or {
        "latitude": window.latitude,
        "longitude": window.longitude,
        "timezone": window.tz,
        "anchor": window.anchor.isoformat()[5:],
        "source": "ERA5 (Copernicus Climate Change Service) via Open-Meteo",
        "years": {},
    }
    years = body["years"]
    missing = [y for y in sorted(set(then_years()) | set(early_years())) if str(y) not in years]
    for n, year in enumerate(missing, start=1):
        lo, hi = window.span(year)
        years[str(year)] = sources.era5_hours(window.latitude, window.longitude, lo, hi, window.tz)
        if n % 5 == 0:
            _write(path, body)
        clock.sleep(pause)
    if missing:
        body["fetched_at"] = datetime.now(timezone.utc).isoformat()
        _write(path, body)
        say(f"climate era5 then {window.name}: {len(missing)} years")
    return len(missing)


def cycle(say: Callable[[str], None] = logger.info) -> List[str]:
    """One look at what every place needs; fetch what is missing. Returns
    what was done, for ``python -m app.cli climate``."""
    from app import climate  # noqa: PLC0415

    from app.climate import cckp  # noqa: PLC0415

    done: List[str] = []
    if not settings.climate.enabled:
        return done
    from app.longrange import state as lr_state  # noqa: PLC0415

    if lr_state._low_spec():
        # The admin's low spec mode (app/switches.py): what is stored stays,
        # nothing new is fetched.
        return done
    try:
        if cckp.fetch(say):
            done.append("cckp scenarios")
    except Exception as exc:  # noqa: BLE001 - the scenarios are an extra
        logger.warning("Climate: CCKP failed: %s", exc)
        done.append(f"cckp FAILED: {exc}")
    seen = set()
    for event in climate.places():
        window = window_of(event)
        if window.name in seen:
            continue
        seen.add(window.name)
        steps = [
            ("era5 now", lambda: clim.find(window) is None and clim.fetch(window, say)),
            ("era5 then", lambda: fetch_era5_then(window, say)),
            ("models", lambda: fetch_models(window, say)),
        ]
        for label, job in steps:
            try:
                if job():
                    done.append(f"{label} {event.slug}")
            except Exception as exc:  # noqa: BLE001 - one source down, the rest go on
                logger.warning("Climate: %s for %s failed: %s", label, event.slug, exc)
                done.append(f"{label} {event.slug} FAILED: {exc}")
    return done


class Refresher:
    """The background thread, like the long-range one."""

    def __init__(self) -> None:
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self.last_cycle: Optional[str] = None
        self.last_done: List[str] = []
        self._warmed = False

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> bool:
        if self.running:
            return True
        if os.environ.get("EFW_WORKER") == "0" or not settings.climate.enabled:
            logger.info("Climate refresher is off")
            return False
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="climate", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        # Let the forecast and the long range have the first minute.
        if self._stop.wait(60):
            return
        while not self._stop.is_set():
            try:
                self.last_done = cycle()
                if self.last_done or not self._warmed:
                    _warm()
                    self._warmed = True
            except Exception:  # noqa: BLE001 - the thread must outlive one bad cycle
                logger.exception("Climate cycle failed")
            self.last_cycle = datetime.now(timezone.utc).isoformat()
            self._stop.wait(POLL_MINUTES * 60)

    def status(self) -> Dict[str, Any]:
        return {"running": self.running, "last_cycle": self.last_cycle, "last_done": self.last_done}


def _warm() -> None:
    """Score every place once for each suit preset, so the first visitor
    does not wait for it (a few seconds a place and suit)."""
    from app import climate  # noqa: PLC0415
    from app.cons import profiles  # noqa: PLC0415
    from app.climate import projection  # noqa: PLC0415

    for event in climate.places():
        for name in profiles.PRESETS:
            try:
                projection.compute(event, profiles.preset(name), "en")
            except Exception:  # noqa: BLE001
                logger.exception("Climate warm-up for %s failed", event.slug)


refresher = Refresher()
