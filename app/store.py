"""The instance's own store: point series fetched from native model output.

The worker (``app/worker.py``) downloads whole model fields, keeps only the
grid cells the events need, and writes them here; pages read them back without
going near DWD. SQLite, in the data directory, so a restart keeps what was
fetched -- a native run costs hundreds of megabytes to fetch again.

Tables:

* ``series`` -- one model run at one place: the payload the provider reads.
* ``runs`` -- which runs were fetched, when, for how many places and bytes.
* ``usage`` -- bytes downloaded per UTC day, against the daily budget.
* ``cells`` -- the nearest grid cell of each place, per grid.
* ``calls`` -- requests to an outside service per UTC hour (Open-Meteo's
  free tier is counted in calls a minute, an hour, a day and a month).
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app import config

logger = logging.getLogger(__name__)

#: Runs older than this are deleted: nothing reads them any more.
KEEP_DAYS = 3

_lock = threading.RLock()
_connection: Optional[sqlite3.Connection] = None
_path: Optional[Path] = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS series (
    model TEXT NOT NULL, run TEXT NOT NULL, place TEXT NOT NULL,
    created REAL NOT NULL, payload TEXT NOT NULL,
    PRIMARY KEY (model, run, place)
);
CREATE TABLE IF NOT EXISTS runs (
    model TEXT NOT NULL, run TEXT NOT NULL, fetched_at REAL NOT NULL,
    places INTEGER NOT NULL, steps INTEGER NOT NULL, bytes INTEGER NOT NULL,
    PRIMARY KEY (model, run)
);
CREATE TABLE IF NOT EXISTS usage (day TEXT PRIMARY KEY, bytes INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS calls (
    service TEXT NOT NULL, hour TEXT NOT NULL, n INTEGER NOT NULL,
    PRIMARY KEY (service, hour)
);
CREATE TABLE IF NOT EXISTS cells (
    grid TEXT NOT NULL, place TEXT NOT NULL, cell INTEGER NOT NULL,
    latitude REAL NOT NULL, longitude REAL NOT NULL, distance_km REAL NOT NULL,
    PRIMARY KEY (grid, place)
);
"""


def place_key(latitude: float, longitude: float) -> str:
    """A place as the store knows it: its coordinates to ~10 m."""
    return f"{latitude:.4f},{longitude:.4f}"


def default_path() -> Path:
    """EFW_STORE; else furweather.sqlite in the data directory if it can be
    written to; else the temp directory, which does not survive a restart."""
    if explicit := os.environ.get("EFW_STORE"):
        return Path(explicit)
    directory = config.data_dir() or (config.ROOT / "data")
    if directory.is_dir() and os.access(directory, os.W_OK):
        return directory / "furweather.sqlite"
    fallback = Path(tempfile.gettempdir()) / "furweather.sqlite"
    logger.warning("%s is not writable: the store is %s and will not survive a restart", directory, fallback)
    return fallback


def path() -> Path:
    return _path or default_path()


def _db() -> sqlite3.Connection:
    global _connection, _path
    with _lock:
        if _connection is None:
            _path = _path or default_path()
            _path.parent.mkdir(parents=True, exist_ok=True)
            _connection = sqlite3.connect(str(_path), check_same_thread=False, timeout=30)
            _connection.execute("PRAGMA journal_mode=WAL")
            _connection.executescript(SCHEMA)
        return _connection


def use(location: Optional[Path]) -> None:
    """Point the store at another file (the tests), or back at the default."""
    global _connection, _path
    with _lock:
        if _connection is not None:
            _connection.close()
        _connection, _path = None, Path(location) if location else None


def _iso(run: datetime) -> str:
    return run.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def _parse(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------- series


def put_run(model: str, run: datetime, payloads: Dict[str, Dict[str, Any]], steps: int, size: int) -> None:
    """A fetched run: one payload per place, written together."""
    now = time.time()
    with _lock:
        db = _db()
        with db:
            db.executemany(
                "INSERT OR REPLACE INTO series VALUES (?, ?, ?, ?, ?)",
                [(model, _iso(run), place, now, json.dumps(payload, separators=(",", ":"))) for place, payload in payloads.items()],
            )
            db.execute(
                "INSERT OR REPLACE INTO runs VALUES (?, ?, ?, ?, ?, ?)",
                (model, _iso(run), now, len(payloads), steps, size),
            )


def latest(model: str, place: str) -> Optional[Tuple[datetime, Dict[str, Any]]]:
    """The newest run of ``model`` stored for ``place``."""
    with _lock:
        row = _db().execute(
            "SELECT run, payload FROM series WHERE model = ? AND place = ? ORDER BY run DESC LIMIT 1",
            (model, place),
        ).fetchone()
    if row is None:
        return None
    return _parse(row[0]), json.loads(row[1])


def recent(model: str, place: str, limit: int = 4) -> List[Tuple[datetime, Dict[str, Any]]]:
    """The newest ``limit`` runs of ``model`` stored for ``place``, newest first."""
    with _lock:
        rows = _db().execute(
            "SELECT run, payload FROM series WHERE model = ? AND place = ? ORDER BY run DESC LIMIT ?",
            (model, place, limit),
        ).fetchall()
    return [(_parse(run), json.loads(payload)) for run, payload in rows]


def runs(model: Optional[str] = None, limit: int = 20) -> List[Dict[str, Any]]:
    query = "SELECT model, run, fetched_at, places, steps, bytes FROM runs"
    args: tuple = ()
    if model:
        query += " WHERE model = ?"
        args = (model,)
    query += " ORDER BY run DESC, model LIMIT ?"
    with _lock:
        rows = _db().execute(query, args + (limit,)).fetchall()
    return [
        {
            "model": m,
            "run": _parse(r),
            "fetched_at": datetime.fromtimestamp(f, timezone.utc),
            "places": p,
            "steps": s,
            "bytes": b,
        }
        for m, r, f, p, s, b in rows
    ]


def places_of(model: str, run: datetime) -> List[str]:
    with _lock:
        rows = _db().execute(
            "SELECT place FROM series WHERE model = ? AND run = ?", (model, _iso(run))
        ).fetchall()
    return [r[0] for r in rows]


def prune(now: Optional[float] = None) -> int:
    """Delete runs nothing reads any more. Returns how many series went."""
    cutoff = datetime.fromtimestamp((now or time.time()) - KEEP_DAYS * 86400, timezone.utc)
    with _lock:
        db = _db()
        with db:
            gone = db.execute("DELETE FROM series WHERE run < ?", (_iso(cutoff),)).rowcount
            db.execute("DELETE FROM runs WHERE run < ?", (_iso(cutoff),))
            db.execute("DELETE FROM usage WHERE day < ?", (cutoff.date().isoformat(),))
    return gone


# ---------------------------------------------------------------- usage


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def add_usage(size: int) -> None:
    with _lock:
        db = _db()
        with db:
            db.execute(
                "INSERT INTO usage VALUES (?, ?) ON CONFLICT(day) DO UPDATE SET bytes = bytes + excluded.bytes",
                (_today(), int(size)),
            )


def usage_today() -> int:
    with _lock:
        row = _db().execute("SELECT bytes FROM usage WHERE day = ?", (_today(),)).fetchone()
    return int(row[0]) if row else 0


# ---------------------------------------------------------------- calls

#: Hourly counts are kept this long: a month and a bit, for the monthly limit.
KEEP_CALL_DAYS = 40


def add_call(service: str, when: Optional[datetime] = None, n: int = 1) -> None:
    hour = (when or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H")
    with _lock:
        db = _db()
        with db:
            db.execute(
                "INSERT INTO calls VALUES (?, ?, ?) ON CONFLICT(service, hour) DO UPDATE SET n = n + excluded.n",
                (service, hour, int(n)),
            )


def calls(service: str, since: datetime) -> List[Tuple[str, int]]:
    """(UTC hour as "YYYY-MM-DDTHH", requests) from ``since`` on, oldest
    first. Old hours are dropped on the way."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=KEEP_CALL_DAYS)).strftime("%Y-%m-%dT%H")
    with _lock:
        db = _db()
        with db:
            db.execute("DELETE FROM calls WHERE hour < ?", (cutoff,))
        rows = db.execute(
            "SELECT hour, n FROM calls WHERE service = ? AND hour >= ? ORDER BY hour",
            (service, since.strftime("%Y-%m-%dT%H")),
        ).fetchall()
    return [(row[0], int(row[1])) for row in rows]


# ---------------------------------------------------------------- cells


def get_cell(grid: str, place: str) -> Optional[Dict[str, Any]]:
    with _lock:
        row = _db().execute(
            "SELECT cell, latitude, longitude, distance_km FROM cells WHERE grid = ? AND place = ?",
            (grid, place),
        ).fetchone()
    if row is None:
        return None
    return {"index": row[0], "latitude": row[1], "longitude": row[2], "distance_km": row[3]}


def put_cell(grid: str, place: str, cell: Dict[str, Any]) -> None:
    with _lock:
        db = _db()
        with db:
            db.execute(
                "INSERT OR REPLACE INTO cells VALUES (?, ?, ?, ?, ?, ?)",
                (grid, place, cell["index"], cell["latitude"], cell["longitude"], cell["distance_km"]),
            )
