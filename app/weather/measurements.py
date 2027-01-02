"""Readings from your own sensors at the venue.

DWD's station is a few kilometres out of town; a thermometer at the venue door
says what it is like where people actually stand. This is the way in for one:

    POST /api/v1/measurements          a sensor sends a reading (needs the token)
    GET  /api/v1/measurements/latest   the newest reading from every sensor
    GET  /api/v1/measurements          the history, up to history_hours back

A reading is a temperature, and optionally humidity, pressure and wind, from a
named sensor. Anything that can make an HTTPS request can send one -- an ESP32,
a Raspberry Pi, a phone shortcut:

    curl -X POST https://<host>/api/v1/measurements \\
         -H "Authorization: Bearer $EFW_MEASUREMENT_TOKEN" \\
         -H "Content-Type: application/json" \\
         -d '{"sensor_id": "cch-entrance", "temperature_c": 23.4, "humidity_percent": 55}'

The site shows the newest fresh reading in "Right now". The index is not
scored from them (yet): it needs wind and rain as well, which a single
thermometer cannot give, and the station's numbers stay what it is built on.

Kept in memory for the pages, and since 2026-11-21 also in the admin's
database (``app/content.py``), so a restart keeps the history.

Each of the instance's own stations (the admin's Stations tab) is one
sensor here. A station can have a key of its own: a device sending with it
needs no instance token, and can only ever write as that station's sensor.
"""

from __future__ import annotations

import hmac
import itertools
import logging
import threading
from bisect import insort
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Header, HTTPException, Query, Response

from app import schemas
from app.config import settings

logger = logging.getLogger(__name__)

#: How far ahead of the server's clock a reading may claim to be. A sensor's
#: clock drifts; one an hour fast is a misconfiguration, not drift.
MAX_FUTURE = timedelta(minutes=5)
#: Bounds on memory whatever a sensor (or a stranger with the token) sends.
MAX_SENSORS = 20
MAX_READINGS_PER_SENSOR = 3000


class MeasurementStore:
    """Readings per sensor, oldest first, trimmed to the history window."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._readings: Dict[str, List[tuple]] = {}
        self._order = itertools.count()  # breaks ties between equal times

    def clear(self) -> None:
        with self._lock:
            self._readings.clear()

    def add(self, reading: Dict) -> None:
        sensor = reading["sensor_id"]
        with self._lock:
            if sensor not in self._readings and len(self._readings) >= MAX_SENSORS:
                raise OverflowError(f"at most {MAX_SENSORS} sensors")
            series = self._readings.setdefault(sensor, [])
            # Sorted by time, so a reading that arrives late still lands in its
            # place. The counter breaks ties so two dicts are never compared.
            insort(series, (reading["time"], next(self._order), reading))
            self._trim(series)

    def _trim(self, series: List[tuple]) -> None:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=settings.measurements.history_hours)
        while series and (series[0][0] < cutoff or len(series) > MAX_READINGS_PER_SENSOR):
            series.pop(0)

    def latest(self) -> List[Dict]:
        with self._lock:
            for series in self._readings.values():
                self._trim(series)
            return [series[-1][2] for _, series in sorted(self._readings.items()) if series]

    def history(self, sensor: Optional[str], hours: int) -> List[Dict]:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        with self._lock:
            chosen = [sensor] if sensor else sorted(self._readings)
            out = []
            for name in chosen:
                out.extend(item[2] for item in self._readings.get(name, []) if item[0] >= cutoff)
            return out


store = MeasurementStore()


def _persist(reading: Dict) -> None:
    try:
        from app import content  # noqa: PLC0415

        row = {**reading, "time": reading["time"].astimezone(timezone.utc).isoformat()}
        content.add_reading(reading["sensor_id"], row["time"], row)
    except Exception as exc:  # noqa: BLE001 - the page still has it in memory
        logger.warning("Could not keep a reading: %s", exc)


def load_kept() -> int:
    """At start: the readings the database kept, back into memory."""
    from app import content  # noqa: PLC0415

    cutoff = datetime.now(timezone.utc) - timedelta(hours=settings.measurements.history_hours)
    try:
        content.drop_readings_before(cutoff.isoformat())
        rows = content.readings_since(cutoff.isoformat())
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not read the kept readings: %s", exc)
        return 0
    loaded = 0
    for row in rows:
        try:
            store.add({**row, "time": datetime.fromisoformat(row["time"])})
            loaded += 1
        except (KeyError, ValueError, OverflowError):
            continue
    return loaded


def latest_of(sensor_id: str) -> Optional[Dict]:
    """The newest fresh reading of one sensor (an own station's "now")."""
    for reading in store.latest():
        if reading.get("sensor_id") == sensor_id:
            age = (datetime.now(timezone.utc) - reading["time"]).total_seconds()
            return reading if age <= settings.measurements.max_age_seconds else None
    return None


def key_hash(key: str) -> str:
    """A station key as the database keeps it. The keys are long random
    strings, so a plain SHA-256 is enough: there is nothing to guess."""
    import hashlib  # noqa: PLC0415

    return hashlib.sha256(key.strip().encode("utf-8")).hexdigest()


def _tz() -> ZoneInfo:
    return ZoneInfo(settings.location.timezone)


def present(reading: Dict) -> Dict:
    """A stored reading as the API and the page show it: local time, its age,
    and whether it is fresh enough to stand for "now"."""
    age = (datetime.now(timezone.utc) - reading["time"]).total_seconds()
    return {
        **{key: value for key, value in reading.items() if key != "time"},
        "time": reading["time"].astimezone(_tz()).isoformat(),
        "age_seconds": max(0, int(age)),
        "fresh": age <= settings.measurements.max_age_seconds,
    }


def fresh_readings() -> List[Dict]:
    """The newest reading of every sensor that is still fresh, for the page."""
    if not settings.measurements.enabled:
        return []
    return [entry for entry in map(present, store.latest()) if entry["fresh"]]


# ---------------------------------------------------------------------- API

router = APIRouter(prefix="/api/v1/measurements", tags=["Your own measurements"])


def _station_for(given: str) -> Optional[Dict]:
    if not given.startswith("fws_"):
        return None
    try:
        from app import content  # noqa: PLC0415

        return content.station_by_key_hash(key_hash(given))
    except Exception:  # noqa: BLE001
        return None


def _authorise(authorization: Optional[str]) -> Optional[Dict]:
    """None for the instance token; the station for a station's own key."""
    scheme, _, given = (authorization or "").partition(" ")
    given = given.strip()
    if scheme.lower() == "bearer" and given:
        station = _station_for(given)
        if station is not None:
            return station
    token = settings.measurements.token
    if not token:
        # Not set up, rather than "wrong token": the operator has to act.
        raise HTTPException(status_code=503, detail="Measurement ingest has no token configured")
    if scheme.lower() != "bearer" or not hmac.compare_digest(given, token):
        raise HTTPException(
            status_code=401,
            detail="Send the token as 'Authorization: Bearer <token>'",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return None


@router.post(
    "",
    status_code=201,
    response_model=schemas.Measurement,
    summary="Send a reading from your own sensor",
    description="Needs the token from `measurements.token` (or `EFW_MEASUREMENT_TOKEN`) "
    "as a Bearer token, or a station's own key from the admin (it starts with `fws_` and "
    "always writes as that station's sensor). Without `time`, the reading is stamped on arrival.",
    responses={401: {"model": schemas.Problem}, 503: {"model": schemas.Problem}},
)
def ingest(
    reading: schemas.MeasurementIn,
    authorization: Optional[str] = Header(None),
) -> schemas.Measurement:
    station = _authorise(authorization)
    if station is not None:
        # A station's key writes as that station's sensor, whatever it says.
        reading = reading.model_copy(update={"sensor_id": station.get("sensor_id") or reading.sensor_id,
                                             "label": reading.label or station.get("name")})

    now = datetime.now(timezone.utc)
    at = reading.time.astimezone(timezone.utc) if reading.time else now
    if at > now + MAX_FUTURE:
        raise HTTPException(status_code=422, detail="Reading is in the future; check the sensor's clock")
    if at < now - timedelta(hours=settings.measurements.history_hours):
        raise HTTPException(status_code=422, detail="Reading is older than the history kept")

    stored = {
        **reading.model_dump(exclude={"time"}),
        "time": at,
        "received_at": now.astimezone(_tz()).isoformat(),
    }
    try:
        store.add(stored)
    except OverflowError as exc:
        raise HTTPException(status_code=422, detail=f"Too many sensors: {exc}") from exc
    _persist(stored)
    logger.info("Measurement from %s: %.1f °C", reading.sensor_id, reading.temperature_c)
    return schemas.Measurement(**present(stored))


@router.get(
    "/latest",
    response_model=schemas.Measurements,
    summary="The newest reading from every sensor",
    description="Includes stale ones; check `fresh` before calling a reading current.",
)
def latest(response: Response) -> schemas.Measurements:
    response.headers["Cache-Control"] = "public, max-age=30"
    items = [schemas.Measurement(**present(item)) for item in store.latest()]
    return schemas.Measurements(readings=items, count=len(items))


@router.get(
    "",
    response_model=schemas.Measurements,
    summary="Recent readings, oldest first",
)
def history(
    response: Response,
    sensor_id: Optional[str] = Query(None, pattern=schemas.SENSOR_ID_PATTERN),
    hours: int = Query(24, ge=1, le=168),
) -> schemas.Measurements:
    response.headers["Cache-Control"] = "public, max-age=30"
    hours = min(hours, settings.measurements.history_hours)
    items = [schemas.Measurement(**present(item)) for item in store.history(sensor_id, hours)]
    return schemas.Measurements(readings=items, count=len(items))
