"""Shared HTTP session and a small TTL cache for DWD OpenData requests.

Everything here is deliberately synchronous: the endpoints are hit at most a
few times per hour thanks to the cache, and FastAPI runs sync route helpers in
a threadpool.
"""

from __future__ import annotations

import contextvars
import logging
import threading
import time
from typing import Any, Callable, Dict, Optional, Tuple

import requests

from app import net
from app.weather import outages
from app.config import settings

logger = logging.getLogger(__name__)

_session: Optional[requests.Session] = None
_session_lock = threading.Lock()


def get_session() -> requests.Session:
    global _session
    with _session_lock:
        if _session is None:
            # The address-family pin has to be in place before the first
            # connection is made; see app/net.py.
            net.apply_ip_family(settings.network.ip_family)
            _session = requests.Session()
            _session.headers.update({"User-Agent": settings.user_agent})
        return _session


#: How long a request waits for a refresh while it holds an older value.
PATIENCE_S = 1.0
LONG_STALE_S = 3600


class TTLCache:
    """Cache that also keeps the last good value as a fallback.

    If DWD is briefly unreachable we would rather show slightly stale data than
    an error page, so ``get_or_fetch`` falls back to the expired entry when the
    refresh raises.

    One refresh per key runs at a time. Without that, the moment an entry
    expires every request that happens to be in flight fetches the same file
    from DWD at once -- a hundred people opening the page in the same second
    turned into a hundred identical downloads. Callers that already hold a stale
    value get it back immediately rather than queueing behind the refresh; only
    a cold key waits.

    Nor does the one who starts the refresh wait for long: after ``PATIENCE_S``
    it goes on with the old value, and the refresh ends in the background. DWD
    and aviationweather.gov once took 20 seconds each to not answer, and every
    page that hit that said "Unable to fetch services" (static/sw.js gives the
    network 3.5 seconds; 2026-12-28). Only a value that is ``LONG_STALE_S``
    past its time is worth the whole wait.

    ``max_entries`` bounds the store for caches of large values (the decoded
    model fields are megabytes each and are keyed per run and forecast hour, so
    an unbounded store grows until the container is killed).
    """

    def __init__(self, max_entries: Optional[int] = None) -> None:
        self._data: Dict[str, Tuple[float, Any]] = {}
        self._lock = threading.Lock()
        self._refreshing: Dict[str, threading.Lock] = {}
        self._max_entries = max_entries

    def get_or_fetch(
        self,
        key: str,
        ttl: int,
        fetch: Callable[[], Any],
        fallback: Optional[Callable[[Exception], Optional[Any]]] = None,
    ) -> Any:
        """``fallback`` is asked when a cold key cannot be fetched, with the
        error: what it returns is served but not stored, so the next request
        tries again. None means there is nothing to serve."""
        entry = self._get(key)
        if entry and time.time() - entry[0] < ttl:
            return entry[1]

        refresh = self._refresh_lock(key)
        if entry is not None and not refresh.acquire(blocking=False):
            return entry[1]  # someone else is already fetching it
        if entry is None:
            refresh.acquire()
        elif time.time() - entry[0] < ttl + LONG_STALE_S:
            return self._refresh_behind(key, ttl, fetch, refresh, entry[1])
        return self._refresh(key, ttl, fetch, fallback, refresh)

    def _refresh_behind(self, key: str, ttl: int, fetch: Callable[[], Any], refresh: threading.Lock, old: Any) -> Any:
        """The new value if it comes soon, else ``old``. Holds ``refresh``,
        which the thread lets go of."""
        done = threading.Event()
        context = contextvars.copy_context()

        def run() -> None:
            try:
                context.run(self._refresh, key, ttl, fetch, None, refresh)
            except Exception as exc:  # noqa: BLE001 - emptied meanwhile: nobody waits for it
                logger.debug("Background refresh of %s: %s", key, exc)
            finally:
                done.set()

        try:
            threading.Thread(target=run, name="cache-refresh", daemon=True).start()
        except RuntimeError:  # no more threads
            refresh.release()
            return old
        done.wait(PATIENCE_S)
        entry = self._get(key)
        return old if entry is None else entry[1]

    def _refresh(
        self,
        key: str,
        ttl: int,
        fetch: Callable[[], Any],
        fallback: Optional[Callable[[Exception], Optional[Any]]],
        refresh: threading.Lock,
    ) -> Any:
        """Fetch and keep ``key``; ``refresh``, its lock, is held and let go."""
        try:
            # Whoever waited for the lock may have been given what they wanted.
            entry = self._get(key)
            now = time.time()
            if entry and now - entry[0] < ttl:
                return entry[1]

            try:
                value = fetch()
            except Exception as exc:  # noqa: BLE001 - upstream failures must not 500
                if entry is not None:
                    age = int(now - entry[0])
                    logger.warning(
                        "Refresh of %s failed (%s); serving %ss old data", key, exc, age
                    )
                    return entry[1]
                stand_in = fallback(exc) if fallback else None
                if stand_in is not None:
                    logger.warning("Fetch of %s failed (%s); serving what came before it", key, exc)
                    return stand_in
                # A plain LookupError is an answer: the source was reached and
                # has nothing (a station that sends no reports). Not an outage.
                # Nor is a source that has only just stopped answering.
                level = logging.WARNING if type(exc) is LookupError else outages.level(exc)
                logger.log(level, "Fetch of %s failed with no cached fallback: %s", key, exc)
                raise

            self._store(key, now, value)
            return value
        finally:
            refresh.release()

    def peek(self, key: str, max_age: float) -> Optional[Any]:
        """The value held for ``key`` if it is younger than ``max_age`` seconds."""
        entry = self._get(key)
        return entry[1] if entry and time.time() - entry[0] < max_age else None

    def age(self, key: str) -> Optional[float]:
        entry = self._get(key)
        return None if entry is None else time.time() - entry[0]

    def youngest(self, prefix: str) -> Optional[float]:
        """The age of the newest entry whose key starts with ``prefix``."""
        with self._lock:
            stamps = [entry[0] for key, entry in self._data.items() if key.startswith(prefix)]
        return time.time() - max(stamps) if stamps else None

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self._refreshing.clear()

    def _get(self, key: str) -> Optional[Tuple[float, Any]]:
        with self._lock:
            return self._data.get(key)

    def _refresh_lock(self, key: str) -> threading.Lock:
        with self._lock:
            lock = self._refreshing.get(key)
            if lock is None:
                lock = self._refreshing[key] = threading.Lock()
            return lock

    def _store(self, key: str, stamp: float, value: Any) -> None:
        with self._lock:
            self._data[key] = (stamp, value)
            if self._max_entries is None or len(self._data) <= self._max_entries:
                return
            # Oldest first. Insertion order is fetch order, and an entry is only
            # ever written once per refresh, so the first key is the coldest.
            for old in list(self._data)[: len(self._data) - self._max_entries]:
                del self._data[old]
                lock = self._refreshing.get(old)
                # A lock in use belongs to a fetch still running for that key.
                if lock is not None and not lock.locked():
                    del self._refreshing[old]


cache = TTLCache()

#: Decoded GRIB2 and NetCDF grids: one ICON-D2 field is a 1215x746 float64
#: array, about 7 MB, and the map card can ask for 48 forecast hours of five of
#: them. Capped so a run through the animation cannot walk the container into
#: its memory limit; evicted fields are re-fetched from DWD if asked for again.
field_cache = TTLCache(max_entries=32)


def fetch_bytes(url: str, timeout: Optional[int] = None) -> bytes:
    response = get_session().get(url, timeout=timeout or settings.request_timeout)
    response.raise_for_status()
    return response.content
