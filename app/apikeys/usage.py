"""How many requests each token made today, and for the last 30 days.

The count of the day lives in memory and is written to the database in
batches: at most every ``FLUSH_S`` seconds, when the day changes and when
the process ends (``atexit``, which a normal stop by SIGTERM reaches). What a
crash (or SIGKILL) loses is the requests of the last ``FLUSH_S`` seconds, so a
token may get a few requests more that day. The limit is a ceiling for a free
service, not a bill. What is written is the whole count, not an addition, so
a second write of the same number does nothing wrong.

One server process only: with several, each holds its own count of the day
and a token gets the limit once for each process (ADR 0004, Results).
"""

from __future__ import annotations

import atexit
import logging
import threading
import time
from datetime import date, timedelta
from typing import Dict, Optional, Set, Tuple

from app import content

logger = logging.getLogger(__name__)

FLUSH_S = 5.0
#: Days the database keeps.
KEEP_DAYS = 30


def _today() -> date:
    # Through ratelimit, so one test moves the day for both limits.
    from app import ratelimit  # noqa: PLC0415

    return ratelimit._utc_now().date()


class TokenUsage:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._day: Optional[str] = None
        self._counts: Dict[str, int] = {}
        self._dirty: Set[str] = set()
        self._flushed_at = time.monotonic()

    def hit(self, token_id: str, limit: int) -> Tuple[bool, int]:
        """Count one request. Returns (allowed, remaining); a refused one is
        not counted."""
        today = _today().isoformat()
        with self._lock:
            self._roll(today)
            if token_id not in self._counts:
                # First sight of this token in this process today: carry on
                # from what the database holds, after a restart.
                try:
                    self._counts[token_id] = content.token_day(token_id, today)
                except content.ContentError as exc:
                    logger.error("API token counts unreadable: %s", exc)
                    self._counts[token_id] = 0
            used = self._counts[token_id]
            if used >= limit:
                return False, 0
            self._counts[token_id] = used + 1
            self._dirty.add(token_id)
            due = time.monotonic() - self._flushed_at >= FLUSH_S
        if due:
            self.flush()
        return True, limit - used - 1

    def _roll(self, today: str) -> None:
        """A new day: write the old one out and start from empty."""
        if self._day == today:
            return
        if self._day is not None:
            self._write(self._day, {t: self._counts[t] for t in self._dirty if t in self._counts})
            self._prune(today)
        self._day, self._counts, self._dirty = today, {}, set()

    def _write(self, day: str, counts: Dict[str, int]) -> bool:
        try:
            content.save_token_days(counts, day)
            return True
        except Exception as exc:  # noqa: BLE001 - counting must not take a request down
            logger.error("API token counts not saved: %s", exc)
            return False

    def _prune(self, today: str) -> None:
        cutoff = (date.fromisoformat(today) - timedelta(days=KEEP_DAYS)).isoformat()
        try:
            content.drop_token_days_before(cutoff)
        except Exception as exc:  # noqa: BLE001
            logger.error("Old API token counts not removed: %s", exc)

    def flush(self) -> None:
        with self._lock:
            self._flushed_at = time.monotonic()
            day = self._day
            batch = {t: self._counts[t] for t in self._dirty if t in self._counts}
            self._dirty = set()
        if day and batch and not self._write(day, batch):
            with self._lock:
                # Not lost: the next flush tries again, if it is still today.
                if self._day == day:
                    self._dirty |= set(batch)

    def today(self, token_id: str) -> Optional[int]:
        """The count in memory, or None if this process has not seen the token today."""
        with self._lock:
            return self._counts.get(token_id) if self._day == _today().isoformat() else None

    def reset(self) -> None:
        """Forget the memory without writing it: a restart, in a test."""
        with self._lock:
            self._day, self._counts, self._dirty = None, {}, set()


usage = TokenUsage()
atexit.register(usage.flush)


def totals() -> Dict[str, Dict[str, int]]:
    """Per token: requests today and in the last 30 days, with what is still
    only in memory."""
    usage.flush()
    today = _today()
    since = (today - timedelta(days=KEEP_DAYS - 1)).isoformat()
    return content.token_day_totals(today.isoformat(), since)
