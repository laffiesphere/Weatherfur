"""The background worker: native DWD model runs, fetched by the calendar.

Every ``poll_minutes`` it asks three questions:

1. **What is needed?** (``plan``) For every event whose forecast is open or
   live -- and the venue, if config.json's default chain names native models --
   which native models its chain uses, whether they cover the place, and how
   far ahead they are needed: to the event's end (plus travel days), at least
   the next 30 hours for the strip, at most the chain's ``until_h`` and the
   model's hourly output. A model no open event needs is not fetched at all:
   ICON-D2-EPS costs nothing in February and ~600 MB a run during a con.
2. **Is there a new run?** The newest run on opendata.dwd.de that is complete
   to the step needed, newer than what is stored, and on the model's
   ``every_h`` schedule (00/06/12/18 UTC at 6 h).
3. **Is there budget?** ``max_mb_per_day`` across all models. Over it, the
   stored runs stay in use until the next UTC day.

Pages never wait for this: they read the store, and the Open-Meteo fallback
covers whatever is not fetched yet.
"""

from __future__ import annotations

import logging
import math
import os
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from app import store
from app.config import settings
from app.dwd import icon_native
from app.providers import catalogue, chain as forecast_chain, dwd_icon
from app.providers.sources import Link
from app.providers.catalogue import Model

logger = logging.getLogger(__name__)

#: The strip on every open event's page: the next 26 hours, and a margin.
MIN_LEAD_H = 30
#: How many of the newest runs to look at for one that is complete.
CANDIDATE_RUNS = 4


@dataclass
class Need:
    model: Model
    places: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    labels: Dict[str, str] = field(default_factory=dict)
    #: Hours from now the model is needed for.
    lead_h: int = 0


def _hours(delta: timedelta) -> int:
    return max(0, math.ceil(delta.total_seconds() / 3600))


def plan(now: Optional[datetime] = None) -> Dict[str, Need]:
    """Which native models are needed where, and how far ahead."""
    from app.cons import events  # noqa: PLC0415 - events imports the providers
    from app.cons.places import venue  # noqa: PLC0415

    now = now or datetime.now(timezone.utc)
    opts = dwd_icon.options()
    needs: Dict[str, Need] = {}

    def consider(sources, latitude: float, longitude: float, label: str, until: datetime) -> None:
        wanted = max(MIN_LEAD_H, _hours(until - now))
        links = list(sources.forecast) + list(sources.probability)
        links += [Link(model_id) for model_id in sources.fill]
        for link in links:
            model = catalogue.get(link.model)
            if not model.is_native or model.is_retired():
                continue
            if not model.covers(latitude, longitude)[0]:
                continue
            lead = min(model.hourly_until_h, link.until_h or model.horizon_h, wanted)
            need = needs.setdefault(model.id, Need(model))
            key = store.place_key(latitude, longitude)
            need.places[key] = (latitude, longitude)
            need.labels[key] = label
            need.lead_h = max(need.lead_h, lead)

    # Only the instance's own events: a hub never downloads model fields for
    # the venues it lists from other instances (app/hub/federation.py).
    for event in events.local_catalogue():
        if event.sample and not opts["include_samples"]:
            continue
        if event.phase(now) not in ("open", "live"):
            continue
        until = event.end + timedelta(days=event.travel_days)
        consider(event.chain(), event.latitude, event.longitude, event.slug, until)

    place = venue()
    default = forecast_chain.default_sources(place.latitude, place.longitude, place.country)
    if not default.mosmix_only:
        consider(default, place.latitude, place.longitude, "venue", now + timedelta(hours=settings.forecast_hours))
    return needs


def _last_step(need: Need, run: datetime, now: datetime) -> int:
    """The last step of ``run`` to fetch: as far as the need reaches, plus one
    schedule interval so it still reaches when the next run is not in yet."""
    wanted = _hours(now - run) + need.lead_h + dwd_icon.every_h(need.model.id)
    return min(need.model.hourly_until_h, need.model.horizon_h, wanted)


def cycle(dry_run: bool = False, now: Optional[datetime] = None, say: Callable[[str], None] = logger.info) -> List[Dict[str, Any]]:
    """One pass: fetch every needed model's new run, if due and affordable."""
    now = now or datetime.now(timezone.utc)
    opts = dwd_icon.options()
    budget = int(opts["max_mb_per_day"]) * 1_000_000
    report: List[Dict[str, Any]] = []

    for model_id, need in plan(now).items():
        model = need.model
        ensemble = model.kind == "ensemble"
        entry: Dict[str, Any] = {"model": model_id, "places": sorted(need.labels.values()), "lead_h": need.lead_h}
        stored = store.runs(model_id, limit=1)
        newest = stored[0]["run"] if stored else None
        every = dwd_icon.every_h(model_id)
        try:
            candidates = icon_native.runs(model.native, icon_native.REFERENCE[ensemble])[:CANDIDATE_RUNS]
        except Exception as exc:  # noqa: BLE001 - try again next time
            entry.update(action="error", detail=f"listing failed: {exc}")
            report.append(entry)
            continue

        entry.update(action="up to date", run=newest)
        for run in candidates:
            if newest is not None and run <= newest:
                break
            if newest is not None and run.hour % every:
                continue  # not on this model's schedule
            last = _last_step(need, run, now)
            listed = icon_native.steps(model.native, icon_native.REFERENCE[ensemble], run, 1 if ensemble else None)
            if last not in listed:
                continue  # still being written, or a short run that never gets there
            size = sum(s for step, s in listed.items() if step <= last) * (
                model.members if ensemble else len(icon_native.DETERMINISTIC)
            )
            entry.update(run=run, last_step=last, estimate_mb=round(size / 1e6))
            used = store.usage_today()
            if used + size > budget:
                entry.update(action="over budget", detail=f"{used / 1e6:.0f} of {budget / 1e6:.0f} MB used today")
                break
            if dry_run:
                entry.update(action="would fetch")
                break
            say(f"{model.name} {run:%Y-%m-%d %H} UTC: fetching steps 0-{last} for {len(need.places)} place(s), ~{size / 1e6:.0f} MB")
            started = time.time()
            try:
                fetched = icon_native.fetch_run(
                    model.native, ensemble, run, last, need.places, members=model.members,
                    on_progress=lambda done, total: logger.debug("%s: %d/%d files", model_id, done, total),
                )
            except Exception as exc:  # noqa: BLE001 - next cycle tries again
                logger.error("%s run %s failed: %s", model.name, run, exc)
                entry.update(action="error", detail=str(exc))
                break
            store.add_usage(fetched.size)
            store.put_run(model_id, run, fetched.payloads, last, fetched.size)
            entry.update(
                action="fetched",
                size_mb=round(fetched.size / 1e6),
                files=fetched.files,
                seconds=round(time.time() - started),
            )
            say(f"{model.name} {run:%Y-%m-%d %H} UTC: {fetched.files} files, {fetched.size / 1e6:.0f} MB in {entry['seconds']} s")
            break
        report.append(entry)

    if not dry_run:
        store.prune()
    return report


# ---------------------------------------------------------------- the thread


def _low_spec() -> bool:
    from app import switches  # noqa: PLC0415

    try:
        return switches.low_spec()
    except Exception:  # noqa: BLE001
        return False


class Worker:
    def __init__(self) -> None:
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._lock_file = None
        self.last_cycle: Optional[datetime] = None
        self.last_report: List[Dict[str, Any]] = []
        self.last_error: Optional[str] = None
        self.paused: Optional[str] = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _claim(self) -> bool:
        """Only one process fetches: a lock file beside the store."""
        try:
            import fcntl  # noqa: PLC0415 - POSIX only

            handle = open(store.path().with_suffix(".lock"), "w")  # noqa: SIM115 - held for the process
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (ImportError, OSError):
            return False
        self._lock_file = handle
        return True

    def start(self) -> bool:
        if self.running:
            return True
        if os.environ.get("EFW_WORKER") == "0" or not dwd_icon.options()["enabled"]:
            logger.info("Native model worker is off")
            return False
        if not self._claim():
            logger.info("Another process runs the native model worker")
            return False
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="furweather-worker", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        # Let the server come up first; a cycle can take minutes.
        self._stop.wait(20)
        while not self._stop.is_set():
            try:
                if _low_spec():
                    # The admin's low spec mode (app/switches.py): no native
                    # files; the ICON models answer through Open-Meteo, as
                    # they do whenever the store has nothing fresh.
                    self.paused = "low spec mode"
                else:
                    self.paused = None
                    self.last_report = cycle()
                self.last_error = None
            except Exception as exc:  # noqa: BLE001 - the worker must outlive a bad cycle
                logger.exception("Worker cycle failed")
                self.last_error = str(exc)
            self.last_cycle = datetime.now(timezone.utc)
            self._stop.wait(max(60, int(dwd_icon.options()["poll_minutes"]) * 60))

    def status(self) -> Dict[str, Any]:
        def clean(entry: Dict[str, Any]) -> Dict[str, Any]:
            return {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in entry.items()}

        return {
            "enabled": dwd_icon.options()["enabled"],
            "running": self.running,
            "last_cycle": self.last_cycle.isoformat() if self.last_cycle else None,
            "last_error": self.last_error,
            "paused": self.paused or ("low spec mode" if _low_spec() else None),
            "report": [clean(e) for e in self.last_report],
            "usage_today_mb": round(store.usage_today() / 1e6),
            "budget_mb": int(dwd_icon.options()["max_mb_per_day"]),
            "runs": [clean(r) for r in store.runs(limit=12)],
        }


worker = Worker()
