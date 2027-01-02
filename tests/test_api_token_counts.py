"""API tokens, the counts of each day (2027-01-02, ADR 0004)."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

import pytest

from app import content, ratelimit
from app.apikeys import tokens, usage


@pytest.fixture(autouse=True)
def _nothing_left_in_memory():
    usage.usage.reset()
    tokens.forget()
    yield
    # Else atexit would write a test's counts into the real database.
    usage.usage.reset()
    tokens.forget()


def _hit(token_id, n, limit=1000):
    return [usage.usage.hit(token_id, limit)[0] for _ in range(n)]


def test_request_1001_is_refused():
    _, token = tokens.create("Big")
    token_id = tokens.find(token).id
    assert _hit(token_id, 1000) == [True] * 1000
    assert usage.usage.hit(token_id, 1000) == (False, 0)


def test_counts_survive_a_restart():
    token_id, _ = tokens.create("Bot")
    assert _hit(token_id, 3, 5) == [True] * 3
    usage.usage.flush()
    usage.usage.reset()  # a restart: memory gone, the database stays
    assert usage.usage.hit(token_id, 5) == (True, 1)
    assert _hit(token_id, 2, 5) == [True, False]


def test_a_crash_loses_only_what_was_not_flushed():
    token_id, _ = tokens.create("Bot")
    _hit(token_id, 2, 5)
    usage.usage.flush()
    _hit(token_id, 2, 5)
    usage.usage.reset()  # the process died before the next flush
    assert usage.usage.hit(token_id, 5) == (True, 2)


def test_the_counts_are_batched_not_written_on_each_request(monkeypatch):
    writes = []
    real = content.save_token_days
    monkeypatch.setattr(content, "save_token_days", lambda counts, day: (writes.append(dict(counts)), real(counts, day)))
    monkeypatch.setattr(usage, "FLUSH_S", 3600)
    usage.usage._flushed_at = time.monotonic()
    token_id, _ = tokens.create("Bot")
    _hit(token_id, 4, 10)
    assert writes == []
    usage.usage.flush()
    assert writes == [{token_id: 4}]


def test_a_new_day_starts_from_zero_and_keeps_30_days(monkeypatch):
    moment = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(ratelimit, "_utc_now", lambda: moment)
    token_id, _ = tokens.create("Bot")
    content.save_token_days({token_id: 9}, "2026-11-01")  # too old
    content.save_token_days({token_id: 7}, "2026-12-10")  # inside 30 days
    assert _hit(token_id, 5, 5) == [True] * 5
    assert usage.usage.hit(token_id, 5) == (False, 0)
    monkeypatch.setattr(ratelimit, "_utc_now", lambda: moment + timedelta(days=1))
    assert usage.usage.hit(token_id, 5) == (True, 4)
    assert usage.totals()[token_id] == {"today": 1, "month": 5 + 7 + 1}
    assert content.token_day(token_id, "2026-11-01") == 0


def test_the_totals_include_what_is_only_in_memory():
    token_id, _ = tokens.create("Bot")
    _hit(token_id, 3)
    assert usage.totals()[token_id]["today"] == 3
