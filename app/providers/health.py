"""Per model: did the last fetches work, and is its run on time?

Every fetch the chain makes is recorded here (in memory: a restart starts
fresh, and the first page views refill it). The run's age comes from
Open-Meteo's metadata for the model, which is also the run the fallback route
serves. Status, worst first:

* ``failing`` -- the last fetch failed (and none since worked);
* ``stale`` -- no new run for more than twice the model's cadence plus the
  usual delay: the producer or Open-Meteo has stopped;
* ``late`` -- the next run is overdue by more than two hours;
* ``unknown`` -- no metadata (MOSMIX, or a model without ``meta``);
* ``ok``;
* ``idle`` -- allowed but no page has asked for it since the start.
"""

from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from app.providers.catalogue import Model

_lock = threading.Lock()
_seen: Dict[str, Dict[str, Any]] = {}


def record(model_id: str, ok: bool, error: str = "", place: str = "") -> None:
    now = datetime.now(timezone.utc)
    with _lock:
        entry = _seen.setdefault(model_id, {"ok": 0, "failed": 0})
        if ok:
            entry["ok"] += 1
            entry["last_ok"] = now
        else:
            entry["failed"] += 1
            entry["last_failure"] = now
            entry["last_error"] = (error or "failed")[:200]
            entry["last_failure_place"] = place
        entry["last"] = now
        entry["last_was_ok"] = ok


def seen(model_id: str) -> Dict[str, Any]:
    with _lock:
        return dict(_seen.get(model_id) or {})


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat(timespec="seconds") if value else None


def model_health(model: Model, meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """``meta``: Open-Meteo's metadata for the model, or None to look it up."""
    now = datetime.now(timezone.utc)
    fetches = seen(model.id)
    out: Dict[str, Any] = {
        "fetches_ok": fetches.get("ok", 0),
        "fetches_failed": fetches.get("failed", 0),
        "last_ok": _iso(fetches.get("last_ok")),
        "last_failure": _iso(fetches.get("last_failure")),
        "last_error": fetches.get("last_error", ""),
        "update_h": model.update_h,
    }
    if meta is None and model.meta:
        from app.providers import openmeteo  # noqa: PLC0415

        meta = openmeteo.meta_of(model)
    run = available = None
    interval_h = float(model.update_h)
    if meta:
        stamp = lambda key: (  # noqa: E731
            datetime.fromtimestamp(int(meta[key]), timezone.utc) if meta.get(key) else None
        )
        run, available = stamp("last_run_initialisation_time"), stamp("last_run_availability_time")
        if meta.get("update_interval_seconds"):
            interval_h = float(meta["update_interval_seconds"]) / 3600
    out["run"] = _iso(run)
    out["available"] = _iso(available)
    if run is not None:
        out["run_age_h"] = round((now - run).total_seconds() / 3600, 1)
    if available is not None and run is not None:
        out["delay_h"] = round((available - run).total_seconds() / 3600, 1)

    if fetches and not fetches.get("last_was_ok", True):
        status, why = "failing", fetches.get("last_error") or "the last fetch failed"
    elif available is None:
        status, why = ("unknown", "no run times for this model") if not fetches else ("ok", "")
    else:
        since = now - available
        if since > timedelta(hours=2 * interval_h + 6):
            status, why = "stale", f"no new run for {round(since.total_seconds() / 3600)} h"
        elif since > timedelta(hours=interval_h + 2):
            status, why = "late", f"next run overdue, last one {round(since.total_seconds() / 3600, 1)} h ago"
        elif not fetches:
            status, why = "idle", "not asked for since the start"
        else:
            status, why = "ok", ""
    out["status"], out["why"] = status, why
    return out
