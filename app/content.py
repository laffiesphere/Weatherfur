"""The admin's own data, in SQLite (2026-11-21): ``admin.sqlite``.

What the admin and the furcasters write lives here, in the data directory:

* ``events`` -- every event's entry, as events.json has it (the same JSON,
  unknown keys kept), in the order the file had them. ``event_history``
  keeps every earlier version of an entry, and the deleted ones.
* ``images`` -- logos and cover photos uploaded in the admin, already WebP
  (``app/images.py``), served at ``/uploads/<id>.webp``.
* ``warnings`` -- the furcasters' warnings (``app/furcasters.py``).
* ``stations`` -- the instance's own weather stations, each one sensor of
  the measurements API (``app/measurements.py``), and ``readings``, what
  those sensors sent, so a restart no longer loses them.
* ``feedback`` -- likes and dislikes of a forecast (``app/feedback.py``).
* ``meta`` -- small facts: whether the events moved in from events.json yet,
  when, from where.

Kept apart from ``furweather.sqlite`` on purpose: that one is a cache of
model output that may be deleted at any time; this one is the instance's
own work and belongs in its backups.

events.json stays: the first start with a data directory (or the first save
in the admin) reads it in, and every save writes it out again, so there is
always a copy a person can read. After that the database is what counts.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app import config

logger = logging.getLogger(__name__)

FILE_NAME = "admin.sqlite"
#: Earlier versions kept per event.
HISTORY_PER_EVENT = 50

_lock = threading.RLock()
_connection: Optional[sqlite3.Connection] = None
_path: Optional[Path] = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
    slug TEXT PRIMARY KEY, position INTEGER NOT NULL,
    entry TEXT NOT NULL, updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS event_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT, slug TEXT NOT NULL,
    saved REAL NOT NULL, entry TEXT, note TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS event_history_slug ON event_history (slug, saved);
CREATE TABLE IF NOT EXISTS images (
    id TEXT PRIMARY KEY, kind TEXT NOT NULL, width INTEGER NOT NULL,
    height INTEGER NOT NULL, bytes INTEGER NOT NULL, data BLOB NOT NULL,
    created REAL NOT NULL, name TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS warnings (
    id TEXT PRIMARY KEY, event TEXT NOT NULL, start TEXT NOT NULL,
    "end" TEXT NOT NULL, entry TEXT NOT NULL, updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS stations (
    id TEXT PRIMARY KEY, entry TEXT NOT NULL, key_hash TEXT NOT NULL DEFAULT '',
    updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS readings (
    sensor TEXT NOT NULL, at TEXT NOT NULL, entry TEXT NOT NULL,
    PRIMARY KEY (sensor, at)
);
CREATE TABLE IF NOT EXISTS feedback (
    id TEXT PRIMARY KEY, event TEXT NOT NULL, vote TEXT NOT NULL,
    text TEXT NOT NULL, at REAL NOT NULL
);
"""


class ContentError(RuntimeError):
    """The database cannot be opened or written: say where, and why."""


# ---------------------------------------------------------------- the file


def default_path() -> Path:
    """EFW_ADMIN_DB; else admin.sqlite in the data directory (data/ outside a
    container). Never a temp file: what is written here must last."""
    if explicit := os.environ.get("EFW_ADMIN_DB"):
        return Path(explicit)
    directory = config.data_dir() or (config.ROOT / "data")
    return directory / FILE_NAME


def path() -> Path:
    return _path or default_path()


def _db() -> sqlite3.Connection:
    global _connection, _path
    with _lock:
        if _connection is None:
            target = _path or default_path()
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                connection = sqlite3.connect(str(target), check_same_thread=False, timeout=30)
                connection.execute("PRAGMA journal_mode=WAL")
                connection.execute("PRAGMA foreign_keys=ON")
                connection.executescript(SCHEMA)
            except (OSError, sqlite3.Error) as exc:
                raise ContentError(f"Cannot open {target}: {exc}") from exc
            try:
                os.chmod(target, 0o600)
            except OSError:
                pass
            _connection, _path = connection, target
        return _connection


def use(location: Optional[Path]) -> None:
    """Point at another file (the tests), or back at the default."""
    global _connection, _path
    with _lock:
        if _connection is not None:
            _connection.close()
        _connection, _path = None, Path(location) if location else None


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


# ---------------------------------------------------------------- meta


def get_meta(key: str, default: Optional[str] = None) -> Optional[str]:
    with _lock:
        row = _db().execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row[0] if row else default


def set_meta(key: str, value: str) -> None:
    with _lock:
        db = _db()
        with db:
            db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, value))


def _bump(db: sqlite3.Connection, key: str) -> None:
    row = db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, str(int(row[0]) + 1 if row else 1)))


# ---------------------------------------------------------------- events


def events_owned() -> bool:
    """Whether the events live here yet, rather than in events.json."""
    try:
        return get_meta("events.owner") == "db"
    except ContentError:
        return False


def events_revision() -> int:
    """Goes up with every change to the events: the catalogue re-reads then."""
    return int(get_meta("events.revision", "0") or 0)


def import_events(data: Dict[str, Any], source: str, note: str = "imported") -> int:
    """Every entry of an events.json, replacing what is here. The entries it
    replaces or drops go to the history first."""
    entries = [e for e in data.get("events") or [] if isinstance(e, dict) and e.get("slug")]
    now = time.time()
    with _lock:
        db = _db()
        with db:
            for slug, entry in db.execute("SELECT slug, entry FROM events").fetchall():
                db.execute(
                    "INSERT INTO event_history (slug, saved, entry, note) VALUES (?, ?, ?, ?)",
                    (slug, now, entry, f"before {note}"),
                )
            db.execute("DELETE FROM events")
            seen = set()
            for position, entry in enumerate(entries):
                slug = str(entry["slug"]).strip().lower()
                if slug in seen:
                    continue
                seen.add(slug)
                db.execute("INSERT INTO events VALUES (?, ?, ?, ?)", (slug, position, _dumps(entry), now))
            db.execute("INSERT OR REPLACE INTO meta VALUES ('events.owner', 'db')")
            db.execute("INSERT OR REPLACE INTO meta VALUES ('events.source', ?)", (source,))
            db.execute("INSERT OR REPLACE INTO meta VALUES ('events.imported_at', ?)", (str(now),))
            if isinstance(data.get("_readme"), list):
                db.execute("INSERT OR REPLACE INTO meta VALUES ('events.readme', ?)", (_dumps(data["_readme"]),))
            _bump(db, "events.revision")
    logger.info("Imported %d events from %s", len(seen), source)
    return len(seen)


def event_entries() -> List[Dict[str, Any]]:
    with _lock:
        rows = _db().execute("SELECT entry FROM events ORDER BY position, slug").fetchall()
    out = []
    for (text,) in rows:
        try:
            out.append(json.loads(text))
        except ValueError:
            continue
    return out


def events_document() -> Dict[str, Any]:
    """The events as an events.json document: the copy written after a save."""
    readme = get_meta("events.readme")
    document: Dict[str, Any] = {}
    if readme:
        try:
            document["_readme"] = json.loads(readme)
        except ValueError:
            pass
    document["events"] = event_entries()
    return document


def put_event(entry: Dict[str, Any], note: str = "saved") -> None:
    slug = str(entry["slug"]).strip().lower()
    now = time.time()
    with _lock:
        db = _db()
        with db:
            row = db.execute("SELECT position, entry FROM events WHERE slug = ?", (slug,)).fetchone()
            if row:
                position = row[0]
                db.execute(
                    "INSERT INTO event_history (slug, saved, entry, note) VALUES (?, ?, ?, ?)",
                    (slug, now, row[1], f"before {note}"),
                )
            else:
                last = db.execute("SELECT MAX(position) FROM events").fetchone()[0]
                position = (last or 0) + 1
            db.execute("INSERT OR REPLACE INTO events VALUES (?, ?, ?, ?)", (slug, position, _dumps(entry), now))
            _prune_history(db, slug)
            _bump(db, "events.revision")


def delete_event(slug: str) -> bool:
    now = time.time()
    with _lock:
        db = _db()
        with db:
            row = db.execute("SELECT entry FROM events WHERE slug = ?", (slug,)).fetchone()
            if not row:
                return False
            db.execute(
                "INSERT INTO event_history (slug, saved, entry, note) VALUES (?, ?, ?, 'deleted')",
                (slug, now, row[0]),
            )
            db.execute("DELETE FROM events WHERE slug = ?", (slug,))
            _bump(db, "events.revision")
    return True


def _prune_history(db: sqlite3.Connection, slug: str) -> None:
    db.execute(
        "DELETE FROM event_history WHERE slug = ? AND id NOT IN "
        "(SELECT id FROM event_history WHERE slug = ? ORDER BY saved DESC, id DESC LIMIT ?)",
        (slug, slug, HISTORY_PER_EVENT),
    )


def event_history(slug: str, limit: int = 20) -> List[Dict[str, Any]]:
    with _lock:
        rows = _db().execute(
            "SELECT id, saved, entry, note FROM event_history WHERE slug = ? ORDER BY saved DESC, id DESC LIMIT ?",
            (slug, limit),
        ).fetchall()
    return [
        {"id": row[0], "saved": row[1], "entry": json.loads(row[2]) if row[2] else None, "note": row[3]}
        for row in rows
    ]


# ---------------------------------------------------------------- images


def put_image(image_id: str, kind: str, data: bytes, width: int, height: int, name: str = "") -> None:
    with _lock:
        db = _db()
        with db:
            db.execute(
                "INSERT OR IGNORE INTO images VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (image_id, kind, width, height, len(data), sqlite3.Binary(data), time.time(), name[:120]),
            )


def get_image(image_id: str) -> Optional[Tuple[bytes, float]]:
    with _lock:
        row = _db().execute("SELECT data, created FROM images WHERE id = ?", (image_id,)).fetchone()
    return (bytes(row[0]), row[1]) if row else None


def images() -> List[Dict[str, Any]]:
    with _lock:
        rows = _db().execute(
            "SELECT id, kind, width, height, bytes, created, name FROM images ORDER BY created DESC"
        ).fetchall()
    return [
        {"id": r[0], "kind": r[1], "width": r[2], "height": r[3], "bytes": r[4], "created": r[5], "name": r[6],
         "url": f"/uploads/{r[0]}.webp"}
        for r in rows
    ]


def prune_images(referenced: Iterable[str], older_than_s: float = 30 * 86400) -> int:
    """Uploads no event and no kept version uses, after a month."""
    keep = set(referenced)
    with _lock:
        db = _db()
        for (text,) in db.execute("SELECT entry FROM event_history WHERE entry IS NOT NULL").fetchall():
            keep.update(image_ids(text))
        # Logos a hub copied from other instances (app/federation.py).
        try:
            for (text,) in db.execute("SELECT approved FROM hub_events").fetchall():
                keep.update(image_ids(text))
        except sqlite3.OperationalError:
            pass  # not a hub
        cutoff = time.time() - older_than_s
        old = [r[0] for r in db.execute("SELECT id FROM images WHERE created < ?", (cutoff,)).fetchall()]
        gone = [i for i in old if i not in keep]
        with db:
            db.executemany("DELETE FROM images WHERE id = ?", [(i,) for i in gone])
    return len(gone)


def image_ids(text: str) -> List[str]:
    """Every /uploads/<id>.webp named in a piece of JSON."""
    import re  # noqa: PLC0415

    return re.findall(r"/uploads/([0-9a-f]{8,64})\.webp", text or "")


# ---------------------------------------------------------------- warnings


def warning_rows() -> List[Dict[str, Any]]:
    with _lock:
        rows = _db().execute('SELECT entry FROM warnings ORDER BY start DESC').fetchall()
    return [json.loads(r[0]) for r in rows]


def put_warning(item: Dict[str, Any]) -> None:
    with _lock:
        db = _db()
        with db:
            db.execute(
                "INSERT OR REPLACE INTO warnings VALUES (?, ?, ?, ?, ?, ?)",
                (item["id"], item["event"], item["start"], item["end"], _dumps(item), time.time()),
            )


def delete_warning(warning_id: str) -> bool:
    with _lock:
        db = _db()
        with db:
            cursor = db.execute("DELETE FROM warnings WHERE id = ?", (warning_id,))
    return cursor.rowcount > 0


def drop_warnings_ended_before(iso: str) -> int:
    with _lock:
        db = _db()
        with db:
            cursor = db.execute('DELETE FROM warnings WHERE "end" < ?', (iso,))
    return cursor.rowcount


# ---------------------------------------------------------------- stations


def station_rows() -> List[Dict[str, Any]]:
    with _lock:
        rows = _db().execute("SELECT entry, key_hash != '' FROM stations ORDER BY id").fetchall()
    out = []
    for text, keyed in rows:
        entry = json.loads(text)
        entry["has_key"] = bool(keyed)
        out.append(entry)
    return out


def get_station(station_id: str) -> Optional[Dict[str, Any]]:
    with _lock:
        row = _db().execute("SELECT entry, key_hash != '' FROM stations WHERE id = ?", (station_id,)).fetchone()
    if not row:
        return None
    entry = json.loads(row[0])
    entry["has_key"] = bool(row[1])
    return entry


def put_station(entry: Dict[str, Any]) -> None:
    clean = {k: v for k, v in entry.items() if k != "has_key"}
    with _lock:
        db = _db()
        with db:
            db.execute(
                "INSERT INTO stations (id, entry, updated) VALUES (?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET entry = excluded.entry, updated = excluded.updated",
                (clean["id"], _dumps(clean), time.time()),
            )


def set_station_key(station_id: str, key_hash: str) -> None:
    with _lock:
        db = _db()
        with db:
            db.execute("UPDATE stations SET key_hash = ? WHERE id = ?", (key_hash, station_id))


def station_by_key_hash(key_hash: str) -> Optional[Dict[str, Any]]:
    if not key_hash:
        return None
    with _lock:
        rows = _db().execute("SELECT entry, key_hash FROM stations WHERE key_hash != ''").fetchall()
    import hmac  # noqa: PLC0415

    for text, stored in rows:
        if hmac.compare_digest(stored, key_hash):
            return json.loads(text)
    return None


def delete_station(station_id: str) -> bool:
    with _lock:
        db = _db()
        with db:
            cursor = db.execute("DELETE FROM stations WHERE id = ?", (station_id,))
    return cursor.rowcount > 0


# ---------------------------------------------------------------- readings


def add_reading(sensor: str, at: str, reading: Dict[str, Any]) -> None:
    with _lock:
        db = _db()
        with db:
            db.execute("INSERT OR REPLACE INTO readings VALUES (?, ?, ?)", (sensor, at, _dumps(reading)))


def readings_since(iso: str) -> List[Dict[str, Any]]:
    with _lock:
        rows = _db().execute("SELECT entry FROM readings WHERE at >= ? ORDER BY at", (iso,)).fetchall()
    return [json.loads(r[0]) for r in rows]


def drop_readings_before(iso: str) -> int:
    with _lock:
        db = _db()
        with db:
            cursor = db.execute("DELETE FROM readings WHERE at < ?", (iso,))
    return cursor.rowcount


# ---------------------------------------------------------------- feedback

#: The newest votes kept: anyone can send one.
KEEP_FEEDBACK = 20000


def put_feedback(vote_id: str, event: str, vote: str, text: str) -> None:
    with _lock:
        db = _db()
        with db:
            db.execute("INSERT OR REPLACE INTO feedback VALUES (?, ?, ?, ?, ?)", (vote_id, event, vote, text, time.time()))
            db.execute(
                "DELETE FROM feedback WHERE rowid <= (SELECT MAX(rowid) FROM feedback) - ?", (KEEP_FEEDBACK,)
            )


def feedback_counts() -> List[Dict[str, Any]]:
    """Likes and dislikes per event, the event voted on last first."""
    with _lock:
        rows = _db().execute(
            "SELECT event, SUM(vote = 'up'), SUM(vote = 'down') FROM feedback GROUP BY event ORDER BY MAX(at) DESC"
        ).fetchall()
    return [{"event": e, "up": up, "down": down} for e, up, down in rows]


def feedback_texts(limit: int = 200) -> List[Dict[str, Any]]:
    """What people wrote with a dislike, newest first."""
    with _lock:
        rows = _db().execute(
            "SELECT id, event, text, at FROM feedback WHERE text != '' ORDER BY at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [{"id": i, "event": e, "text": t, "at": at} for i, e, t, at in rows]


def delete_feedback(vote_id: str) -> bool:
    with _lock:
        db = _db()
        with db:
            cursor = db.execute("DELETE FROM feedback WHERE id = ?", (vote_id,))
    return cursor.rowcount > 0


# ---------------------------------------------------------------- health


def status() -> Dict[str, Any]:
    """For the admin's health page."""
    try:
        with _lock:
            db = _db()
            counts = {
                table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]  # noqa: S608 - fixed names
                for table in ("events", "event_history", "images", "warnings", "stations", "readings")
            }
            image_bytes = db.execute("SELECT COALESCE(SUM(bytes), 0) FROM images").fetchone()[0]
        size = path().stat().st_size if path().exists() else 0
        return {
            "path": str(path()),
            "bytes": size,
            "counts": counts,
            "image_bytes": image_bytes,
            "events_owned": events_owned(),
            "events_source": get_meta("events.source"),
            "events_imported_at": float(get_meta("events.imported_at", "0") or 0) or None,
        }
    except (ContentError, sqlite3.Error, OSError) as exc:
        return {"path": str(path()), "error": str(exc)}
