"""The admin's own data, in SQLite (2026-11-21): ``admin.sqlite``.

What the admin and the furcasters write lives here, in the data directory:

* ``events`` -- every event's entry, as events.json has it (the same JSON,
  unknown keys kept), in the order the file had them. ``event_history``
  keeps every earlier version of an entry, and the deleted ones.
* ``images`` -- logos and cover photos uploaded in the admin, already WebP
  (``app/images.py``), served at ``/uploads/<id>.webp``.
* ``pending_images`` -- pictures a con uploaded for its event, until the admin
  says yes (``app/signup/applook.py``): not public.
* ``warnings`` -- the furcasters' warnings (``app/desk/furcasters.py``).
* ``forecasts`` -- forecasts in a person's own words (``app/desk/forecasts.py``).
* ``contacts`` -- whom to ask at which event (``app/desk/contacts.py``).
* ``cards`` -- who the furcasters are (``app/desk/furcards.py``).
* ``stations`` -- the instance's own weather stations, each one sensor of
  the measurements API (``app/weather/measurements.py``), and ``readings``, what
  those sensors sent, so a restart no longer loses them.
* ``feedback`` -- how happy people were with a forecast, 1 to 5 (the likes
  and dislikes from before 2026-12-13 kept) (``app/feedback.py``).
* ``api_tokens`` and ``api_token_days`` -- the API's keys: only the SHA-256 of
  a key, its owner's sealed email, and the requests of each of the last 30 days
  (``app/apikeys/``).
* ``api_requests`` -- developers who ask for an API token, until an admin decides
  (``app/apikeys/keyrequests.py``); the email is sealed.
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
CREATE TABLE IF NOT EXISTS pending_images (
    app TEXT NOT NULL, id TEXT NOT NULL, kind TEXT NOT NULL,
    width INTEGER NOT NULL, height INTEGER NOT NULL, data BLOB NOT NULL,
    created REAL NOT NULL, PRIMARY KEY (app, id)
);
CREATE TABLE IF NOT EXISTS warnings (
    id TEXT PRIMARY KEY, event TEXT NOT NULL, start TEXT NOT NULL,
    "end" TEXT NOT NULL, entry TEXT NOT NULL, updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS forecasts (
    id TEXT PRIMARY KEY, event TEXT NOT NULL, entry TEXT NOT NULL,
    updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS contacts (
    event TEXT NOT NULL, who TEXT NOT NULL, onsite INTEGER NOT NULL,
    since REAL NOT NULL, PRIMARY KEY (event, who)
);
CREATE TABLE IF NOT EXISTS second_factors (
    who TEXT PRIMARY KEY, name TEXT NOT NULL, seen REAL NOT NULL,
    salt TEXT NOT NULL DEFAULT '', since REAL, last_step INTEGER NOT NULL DEFAULT 0,
    invite TEXT NOT NULL DEFAULT '', invite_until REAL
);
CREATE TABLE IF NOT EXISTS cards (
    slug TEXT PRIMARY KEY, entry TEXT NOT NULL, updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS stations (
    id TEXT PRIMARY KEY, entry TEXT NOT NULL, key_hash TEXT NOT NULL DEFAULT '',
    updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS readings (
    sensor TEXT NOT NULL, at TEXT NOT NULL, entry TEXT NOT NULL,
    PRIMARY KEY (sensor, at)
);
CREATE TABLE IF NOT EXISTS api_tokens (
    id TEXT PRIMARY KEY, hash TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
    purpose TEXT NOT NULL DEFAULT '', contact TEXT NOT NULL DEFAULT '',
    day_limit INTEGER, status TEXT NOT NULL DEFAULT 'active',
    created REAL NOT NULL, note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS api_token_days (
    token TEXT NOT NULL, day TEXT NOT NULL, count INTEGER NOT NULL,
    PRIMARY KEY (token, day)
);
CREATE TABLE IF NOT EXISTS api_requests (
    id TEXT PRIMARY KEY, created REAL NOT NULL, name TEXT NOT NULL,
    purpose TEXT NOT NULL, website TEXT NOT NULL DEFAULT '', email TEXT NOT NULL,
    owner TEXT NOT NULL, lang TEXT NOT NULL DEFAULT 'en',
    status TEXT NOT NULL DEFAULT 'open', decided REAL, claim TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS feedback (
    id TEXT PRIMARY KEY, event TEXT NOT NULL, vote TEXT NOT NULL,
    text TEXT NOT NULL, at REAL NOT NULL, happy INTEGER
);
"""

#: Columns that came after their table: (table, column, declaration).
#: CREATE TABLE IF NOT EXISTS leaves a table that is already there as it is,
#: so a file made before a column existed gets it here, its old rows NULL.
ADDED_COLUMNS = (
    ("feedback", "happy", "INTEGER"),  # the happiness slider, 2026-12-13
)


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
                # What is deleted is overwritten too, not only let go of: a con's
                # address, a picture that was refused.
                connection.execute("PRAGMA secure_delete=ON")
                connection.executescript(SCHEMA)
                _add_missing_columns(connection)
            except (OSError, sqlite3.Error) as exc:
                raise ContentError(f"Cannot open {target}: {exc}") from exc
            try:
                os.chmod(target, 0o600)
            except OSError:
                pass
            _connection, _path = connection, target
        return _connection


def _add_missing_columns(connection: sqlite3.Connection) -> None:
    """Bring a file from before ADDED_COLUMNS up to date. Adding a column
    keeps every row, so an older file loses nothing."""
    for table, column, declaration in ADDED_COLUMNS:
        have = {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
        if column not in have:
            connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}")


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


def drop_event_rows(slug: str) -> None:
    """What the desk kept for an event (app/cons/leftovers.py)."""
    with _lock:
        db = _db()
        with db:
            for table in ("warnings", "forecasts", "contacts"):
                db.execute(f"DELETE FROM {table} WHERE event = ?", (slug,))  # noqa: S608 - fixed names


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


def put_pending_image(app: str, image_id: str, kind: str, data: bytes, width: int, height: int) -> None:
    with _lock:
        db = _db()
        with db:
            db.execute("INSERT OR REPLACE INTO pending_images VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (app, image_id, kind, width, height, sqlite3.Binary(data), time.time()))


def pending_image(app: str, image_id: str) -> Optional[Tuple[str, bytes, int, int]]:
    """(kind, WebP, width, height)."""
    with _lock:
        row = _db().execute("SELECT kind, data, width, height FROM pending_images WHERE app = ? AND id = ?", (app, image_id)).fetchone()
    return (row[0], bytes(row[1]), row[2], row[3]) if row else None


def pending_images() -> List[Dict[str, Any]]:
    with _lock:
        rows = _db().execute("SELECT app, id, kind, length(data), created FROM pending_images").fetchall()
    return [{"app": r[0], "id": r[1], "kind": r[2], "bytes": r[3], "created": r[4]} for r in rows]


def drop_pending_image(app: str, image_id: str) -> None:
    with _lock:
        db = _db()
        with db:
            db.execute("DELETE FROM pending_images WHERE app = ? AND id = ?", (app, image_id))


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
        # Logos a hub copied from other instances (app/hub/federation.py).
        try:
            for (text,) in db.execute("SELECT approved FROM hub_events").fetchall():
                keep.update(image_ids(text))
        except sqlite3.OperationalError:
            pass  # not a hub
        for (text,) in db.execute("SELECT entry FROM cards").fetchall():
            keep.update(image_ids(text))
        # Fanart pieces and the owner's reference sheets (legacy/mascot-page):
        # the page is gone, the pictures are kept.
        try:
            for (image_id,) in db.execute("SELECT image FROM fanart_pieces UNION SELECT image FROM fanart_refs").fetchall():
                keep.add(image_id)
        except sqlite3.OperationalError:
            pass  # no fanart tables yet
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


# ---------------------------------------------------------------- forecasts


def forecast_rows(event: Optional[str] = None) -> List[Dict[str, Any]]:
    """The forecasts written for one event, or every one."""
    with _lock:
        rows = _db().execute(
            "SELECT entry FROM forecasts WHERE ? IS NULL OR event = ? ORDER BY updated", (event, event)
        ).fetchall()
    return [json.loads(r[0]) for r in rows]


def put_forecast(item: Dict[str, Any]) -> None:
    with _lock:
        db = _db()
        with db:
            db.execute(
                "INSERT OR REPLACE INTO forecasts VALUES (?, ?, ?, ?)",
                (item["id"], item["event"], _dumps(item), time.time()),
            )


def delete_forecast(forecast_id: str) -> bool:
    with _lock:
        db = _db()
        with db:
            cursor = db.execute("DELETE FROM forecasts WHERE id = ?", (forecast_id,))
    return cursor.rowcount > 0


# ---------------------------------------------------------------- contacts


def contact_rows(event: str) -> List[Dict[str, Any]]:
    """Whom to ask at one event, the first to offer first."""
    with _lock:
        rows = _db().execute("SELECT who, onsite FROM contacts WHERE event = ? ORDER BY since", (event,)).fetchall()
    return [{"who": who, "onsite": bool(onsite)} for who, onsite in rows]


def put_contact(event: str, who: str, onsite: bool) -> None:
    with _lock:
        db = _db()
        with db:
            db.execute(
                "INSERT INTO contacts VALUES (?, ?, ?, ?) ON CONFLICT (event, who) DO UPDATE SET onsite = excluded.onsite",
                (event, who, int(onsite), time.time()),
            )


def delete_contact(event: str, who: str) -> bool:
    with _lock:
        db = _db()
        with db:
            cursor = db.execute("DELETE FROM contacts WHERE event = ? AND who = ?", (event, who))
    return cursor.rowcount > 0


# ---------------------------------------------------------------- second factors (app/desk/second.py)

#: Someone who never set one up and has not logged in for this long is forgotten.
SECOND_FACTOR_IDLE_S = 90 * 86400
_SECOND = ("who", "name", "seen", "salt", "since", "last_step", "invite", "invite_until")


def second_factors() -> List[Dict[str, Any]]:
    """Everyone who logged in to the desk with Discord, by name."""
    with _lock:
        rows = _db().execute(f"SELECT {', '.join(_SECOND)} FROM second_factors ORDER BY name COLLATE NOCASE").fetchall()  # noqa: S608
    return [dict(zip(_SECOND, row)) for row in rows]


def second_factor(who: str) -> Optional[Dict[str, Any]]:
    with _lock:
        row = _db().execute(f"SELECT {', '.join(_SECOND)} FROM second_factors WHERE who = ?", (who,)).fetchone()  # noqa: S608
    return dict(zip(_SECOND, row)) if row else None


def note_second_factor(who: str, name: str) -> None:
    now = time.time()
    with _lock:
        db = _db()
        with db:
            db.execute(
                "INSERT INTO second_factors (who, name, seen) VALUES (?, ?, ?) "
                "ON CONFLICT (who) DO UPDATE SET name = excluded.name, seen = excluded.seen",
                (who, name, now),
            )
            db.execute("DELETE FROM second_factors WHERE since IS NULL AND seen < ?", (now - SECOND_FACTOR_IDLE_S,))


def invite_second_factor(who: str, salt: str, invite: str, until: float) -> bool:
    """Start again for one person: a new salt, so whatever was set up stops."""
    with _lock:
        db = _db()
        with db:
            cursor = db.execute(
                "UPDATE second_factors SET salt = ?, since = NULL, last_step = 0, invite = ?, invite_until = ? WHERE who = ?",
                (salt, invite, until, who),
            )
    return cursor.rowcount > 0


def use_second_factor(who: str, salt: str, step: int, first: bool) -> bool:
    """Take the code of ``step``, in one statement: False if it or a later one
    was taken before, or the phone was replaced meanwhile. ``first`` sets the
    phone up and uses up the setup code."""
    with _lock:
        db = _db()
        with db:
            if first:
                cursor = db.execute(
                    "UPDATE second_factors SET last_step = ?, since = ?, invite = '', invite_until = NULL "
                    "WHERE who = ? AND salt = ? AND last_step < ? AND invite != ''",
                    (step, time.time(), who, salt, step),
                )
            else:
                cursor = db.execute(
                    "UPDATE second_factors SET last_step = ? WHERE who = ? AND salt = ? AND last_step < ? AND since IS NOT NULL",
                    (step, who, salt, step),
                )
    return cursor.rowcount > 0


# ---------------------------------------------------------------- cards


def card_rows() -> List[Dict[str, Any]]:
    """Oldest first: a card keeps its place when it is changed."""
    with _lock:
        rows = _db().execute("SELECT entry FROM cards ORDER BY rowid").fetchall()
    return [json.loads(r[0]) for r in rows]


def put_card(card: Dict[str, Any]) -> None:
    with _lock:
        db = _db()
        with db:
            db.execute(
                "INSERT INTO cards VALUES (?, ?, ?)"
                " ON CONFLICT (slug) DO UPDATE SET entry = excluded.entry, updated = excluded.updated",
                (card["slug"], _dumps(card), time.time()),
            )


def delete_card(slug: str) -> bool:
    with _lock:
        db = _db()
        with db:
            cursor = db.execute("DELETE FROM cards WHERE slug = ?", (slug,))
    return cursor.rowcount > 0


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

#: The newest answers kept: anyone can send one.
KEEP_FEEDBACK = 20000

#: The slider (2026-12-13): 1 very unhappy, 3 okay, 5 very happy.
HAPPY_MIN, HAPPY_MAX = 1, 5
#: A like or dislike from before the slider, on its scale. A thumb says happy
#: or not, never how much, so it counts as the plain "happy" (4) and
#: "unhappy" (2) rather than pulling the average to either end.
LIKE_AS_HAPPY, DISLIKE_AS_HAPPY = 4, 2

#: Every answer as 1 to 5, the old likes and dislikes included. A row only
#: has a ``happy`` once the slider wrote it; before that it has ``vote``.
_SCORE = f"COALESCE(happy, CASE vote WHEN 'up' THEN {LIKE_AS_HAPPY} WHEN 'down' THEN {DISLIKE_AS_HAPPY} END)"


def put_feedback(vote_id: str, event: str, happy: int, text: str = "") -> None:
    """Keep one answer. The same ``vote_id`` again replaces it: a browser
    that changes its mind is still one answer."""
    if not HAPPY_MIN <= happy <= HAPPY_MAX:
        raise ValueError(f"happy is {HAPPY_MIN} to {HAPPY_MAX}, not {happy}")
    with _lock:
        db = _db()
        with db:
            db.execute(
                "INSERT OR REPLACE INTO feedback (id, event, vote, text, at, happy) VALUES (?, ?, 'happy', ?, ?, ?)",
                (vote_id, event, text, time.time(), happy),
            )
            db.execute(
                "DELETE FROM feedback WHERE rowid <= (SELECT MAX(rowid) FROM feedback) - ?", (KEEP_FEEDBACK,)
            )


def feedback_summary(event: Optional[str] = None) -> List[Dict[str, Any]]:
    """How happy people were with each event's forecast, the event answered
    last first. ``event`` narrows it to one (an empty list: no answers yet).

    Each entry: ``count`` answers; their ``average`` on the 1 to 5 scale (two
    decimals); ``distribution``, how many gave "1" to "5"; ``texts``, how many
    wrote something; ``old``, the likes and dislikes from before the slider,
    already counted above as 4 and 2; ``last``, the newest answer (Unix time).
    """
    where, args = ("AND event = ?", (event,)) if event else ("", ())
    with _lock:
        rows = _db().execute(
            f"""SELECT event, score, COUNT(*), SUM(text != ''), SUM(happy IS NULL AND vote = 'up'),
                       SUM(happy IS NULL AND vote = 'down'), MAX(at)
                FROM (SELECT *, {_SCORE} AS score FROM feedback)
                WHERE score IS NOT NULL {where}
                GROUP BY event, score""",  # noqa: S608 - fixed text, the value goes in as an argument
            args,
        ).fetchall()
    summaries: Dict[str, Dict[str, Any]] = {}
    for slug, score, count, texts, likes, dislikes, last in rows:
        entry = summaries.setdefault(slug, {
            "event": slug, "count": 0, "average": None, "total": 0,
            "distribution": {str(n): 0 for n in range(HAPPY_MIN, HAPPY_MAX + 1)},
            "texts": 0, "old": {"likes": 0, "dislikes": 0}, "last": last,
        })
        entry["count"] += count
        entry["total"] += score * count
        entry["distribution"][str(score)] += count
        entry["texts"] += texts
        entry["old"]["likes"] += likes
        entry["old"]["dislikes"] += dislikes
        entry["last"] = max(entry["last"], last)
    for entry in summaries.values():
        entry["average"] = round(entry.pop("total") / entry["count"], 2)
    return sorted(summaries.values(), key=lambda entry: entry["last"], reverse=True)


def feedback_counts() -> List[Dict[str, Any]]:
    """Per event, how many were happy (4 or 5, an old like among them) and how
    many were not (1 or 2), the event answered last first. What the admin's
    Feedback tab showed before the slider; feedback_summary() has it all."""
    with _lock:
        rows = _db().execute(
            f"SELECT event, SUM({_SCORE} >= 4), SUM({_SCORE} <= 2) FROM feedback GROUP BY event ORDER BY MAX(at) DESC"  # noqa: S608 - fixed text
        ).fetchall()
    return [{"event": e, "up": up or 0, "down": down or 0} for e, up, down in rows]


def feedback_texts(limit: int = 200) -> List[Dict[str, Any]]:
    """What people wrote, newest first, each with how happy they were
    (``happy``, 1 to 5; an old dislike's text shows as 2)."""
    with _lock:
        rows = _db().execute(
            f"SELECT id, event, text, at, {_SCORE} FROM feedback WHERE text != '' ORDER BY at DESC LIMIT ?",  # noqa: S608 - fixed text
            (limit,),
        ).fetchall()
    return [{"id": i, "event": e, "text": t, "at": at, "happy": happy} for i, e, t, at, happy in rows]


def delete_feedback(vote_id: str) -> bool:
    with _lock:
        db = _db()
        with db:
            cursor = db.execute("DELETE FROM feedback WHERE id = ?", (vote_id,))
    return cursor.rowcount > 0


# ---------------------------------------------------------------- API tokens

_TOKEN_COLUMNS = "id, hash, name, purpose, contact, day_limit, status, created, note"


def _token_row(row: Tuple[Any, ...]) -> Dict[str, Any]:
    keys = _TOKEN_COLUMNS.split(", ")
    return dict(zip(keys, row))


def put_token(entry: Dict[str, Any]) -> None:
    """A new token: ``hash`` is the SHA-256 of the key, ``contact`` the
    owner's address, already sealed (app/signup/vault.py)."""
    with _lock:
        db = _db()
        with db:
            db.execute(
                "INSERT INTO api_tokens (id, hash, name, purpose, contact, day_limit, status, created, note) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    entry["id"], entry["hash"], entry["name"], entry.get("purpose", ""),
                    entry.get("contact", ""), entry.get("day_limit"), entry.get("status", "active"),
                    entry.get("created", time.time()), entry.get("note", ""),
                ),
            )


def token_rows() -> List[Dict[str, Any]]:
    with _lock:
        rows = _db().execute(f"SELECT {_TOKEN_COLUMNS} FROM api_tokens ORDER BY created DESC").fetchall()  # noqa: S608
    return [_token_row(r) for r in rows]


def token_by_hash(key_hash: str) -> Optional[Dict[str, Any]]:
    with _lock:
        row = _db().execute(f"SELECT {_TOKEN_COLUMNS} FROM api_tokens WHERE hash = ?", (key_hash,)).fetchone()  # noqa: S608
    return _token_row(row) if row else None


def get_token(token_id: str) -> Optional[Dict[str, Any]]:
    with _lock:
        row = _db().execute(f"SELECT {_TOKEN_COLUMNS} FROM api_tokens WHERE id = ?", (token_id,)).fetchone()  # noqa: S608
    return _token_row(row) if row else None


def update_token(token_id: str, **fields: Any) -> bool:
    """Change ``hash``, ``status``, ``day_limit``, ``name``, ``purpose``,
    ``contact`` or ``note`` of one token."""
    allowed = {"hash", "status", "day_limit", "name", "purpose", "contact", "note"}
    if not fields or not set(fields) <= allowed:
        raise ValueError("unknown token field")
    names = ", ".join(f"{name} = ?" for name in fields)
    with _lock:
        db = _db()
        with db:
            cursor = db.execute(f"UPDATE api_tokens SET {names} WHERE id = ?", (*fields.values(), token_id))  # noqa: S608
    return cursor.rowcount > 0


def delete_token(token_id: str) -> bool:
    with _lock:
        db = _db()
        with db:
            db.execute("DELETE FROM api_token_days WHERE token = ?", (token_id,))
            cursor = db.execute("DELETE FROM api_tokens WHERE id = ?", (token_id,))
    return cursor.rowcount > 0


def token_day(token_id: str, day: str) -> int:
    with _lock:
        row = _db().execute("SELECT count FROM api_token_days WHERE token = ? AND day = ?", (token_id, day)).fetchone()
    return row[0] if row else 0


def save_token_days(counts: Dict[str, int], day: str) -> None:
    """The count of each token for one day, as the whole number (not an
    addition): writing the same number twice does no harm."""
    if not counts:
        return
    with _lock:
        db = _db()
        with db:
            db.executemany(
                "INSERT INTO api_token_days (token, day, count) VALUES (?, ?, ?) "
                "ON CONFLICT(token, day) DO UPDATE SET count = excluded.count",
                [(token, day, count) for token, count in counts.items()],
            )


def token_day_totals(today: str, since: str) -> Dict[str, Dict[str, int]]:
    """Per token: the requests on ``today`` and from ``since`` on."""
    with _lock:
        rows = _db().execute(
            "SELECT token, SUM(CASE WHEN day = ? THEN count ELSE 0 END), SUM(count) "
            "FROM api_token_days WHERE day >= ? GROUP BY token",
            (today, since),
        ).fetchall()
    return {token: {"today": today_n or 0, "month": month_n or 0} for token, today_n, month_n in rows}


def drop_token_days_before(day: str) -> int:
    with _lock:
        db = _db()
        with db:
            cursor = db.execute("DELETE FROM api_token_days WHERE day < ?", (day,))
    return cursor.rowcount


# ---------------------------------------------------------------- API requests

_REQUEST_COLUMNS = "id, created, name, purpose, website, email, owner, lang, status, decided, claim"


def _request_row(row: Tuple[Any, ...]) -> Dict[str, Any]:
    return dict(zip(_REQUEST_COLUMNS.split(", "), row))


def put_api_request(entry: Dict[str, Any]) -> None:
    with _lock:
        db = _db()
        with db:
            db.execute(
                f"INSERT INTO api_requests ({_REQUEST_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",  # noqa: S608
                (entry["id"], entry["created"], entry["name"], entry["purpose"], entry.get("website", ""),
                 entry["email"], entry["owner"], entry.get("lang", "en"), entry.get("status", "open"),
                 entry.get("decided"), entry.get("claim", "")),
            )


def api_requests(status: Optional[str] = None) -> List[Dict[str, Any]]:
    where, args = ("WHERE status = ?", (status,)) if status else ("", ())
    with _lock:
        rows = _db().execute(f"SELECT {_REQUEST_COLUMNS} FROM api_requests {where} ORDER BY created", args).fetchall()  # noqa: S608
    return [_request_row(r) for r in rows]


def get_api_request(request_id: str) -> Optional[Dict[str, Any]]:
    with _lock:
        row = _db().execute(f"SELECT {_REQUEST_COLUMNS} FROM api_requests WHERE id = ?", (request_id,)).fetchone()  # noqa: S608
    return _request_row(row) if row else None


def update_api_request(request_id: str, **fields: Any) -> bool:
    allowed = {"status", "decided", "claim", "email"}
    if not fields or not set(fields) <= allowed:
        raise ValueError("unknown request field")
    names = ", ".join(f"{name} = ?" for name in fields)
    with _lock:
        db = _db()
        with db:
            cursor = db.execute(f"UPDATE api_requests SET {names} WHERE id = ?", (*fields.values(), request_id))  # noqa: S608
    return cursor.rowcount > 0


def delete_api_request(request_id: str) -> bool:
    with _lock:
        db = _db()
        with db:
            cursor = db.execute("DELETE FROM api_requests WHERE id = ?", (request_id,))
    return cursor.rowcount > 0


def drop_api_requests(open_before: float, decided_before: float) -> int:
    """Forget the open requests made before ``open_before`` and the decided
    ones decided before ``decided_before``."""
    with _lock:
        db = _db()
        with db:
            cursor = db.execute(
                "DELETE FROM api_requests WHERE (status = 'open' AND created < ?) "
                "OR (status != 'open' AND COALESCE(decided, created) < ?)",
                (open_before, decided_before),
            )
    return cursor.rowcount


# ---------------------------------------------------------------- health


def status() -> Dict[str, Any]:
    """For the admin's health page."""
    try:
        with _lock:
            db = _db()
            counts = {
                table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]  # noqa: S608 - fixed names
                for table in ("events", "event_history", "images", "warnings", "forecasts", "contacts", "stations", "readings")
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
