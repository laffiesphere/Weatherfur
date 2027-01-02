"""Slow and overloaded services (2026-12-28): a page does not wait for them, a
hiccup is not reported, and Open-Meteo is asked before the full hour."""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest
import requests

from app.weather import observing, outages
from app.dwd import client
from app.dwd.client import TTLCache
from app.providers import catalogue, openmeteo
from app.worldwarn import feeds, policy

RUSH = openmeteo._rush  # the real one; conftest.py switches it off


def _age(cache, seconds):
    with cache._lock:
        for key, (stamp, value) in list(cache._data.items()):
            cache._data[key] = (stamp - seconds, value)


# ---------------------------------------------------------------- the cache


def test_a_slow_refresh_does_not_hold_up_the_page(monkeypatch):
    monkeypatch.setattr(client, "PATIENCE_S", 0.05)
    cache, gate = TTLCache(), threading.Event()
    cache.get_or_fetch("x", 60, lambda: "old")
    _age(cache, 90)

    def slow():
        gate.wait(5)
        return "new"

    started = time.monotonic()
    assert cache.get_or_fetch("x", 60, slow) == "old"
    assert cache.get_or_fetch("x", 60, lambda: pytest.fail("a second refresh")) == "old"
    assert time.monotonic() - started < 1
    gate.set()
    for _ in range(100):
        if cache.age("x") < 60:
            break
        time.sleep(0.02)
    assert cache.get_or_fetch("x", 60, lambda: "newer") == "new"


def test_a_quick_refresh_is_waited_for():
    cache = TTLCache()
    cache.get_or_fetch("x", 60, lambda: "old")
    _age(cache, 90)
    assert cache.get_or_fetch("x", 60, lambda: "new") == "new"


def test_a_failed_refresh_keeps_the_old_value_and_lets_the_next_one_try():
    cache = TTLCache()
    cache.get_or_fetch("x", 60, lambda: "old")
    _age(cache, 90)

    def broken():
        raise RuntimeError("no")

    assert cache.get_or_fetch("x", 60, broken) == "old"
    assert cache.get_or_fetch("x", 60, lambda: "new") == "new"


def test_a_very_old_value_is_worth_the_wait(monkeypatch):
    monkeypatch.setattr(client, "PATIENCE_S", 0.01)
    cache = TTLCache()
    cache.get_or_fetch("x", 60, lambda: "old")
    _age(cache, 60 + client.LONG_STALE_S + 5)
    assert cache.get_or_fetch("x", 60, lambda: time.sleep(0.1) or "new") == "new"


# ---------------------------------------------------------------- the grace period


def _fail(at, monkeypatch, source="om"):
    monkeypatch.setattr(outages.time, "monotonic", lambda: at)
    exc = RuntimeError("503")
    outages.failed(source, exc)
    return outages.level(exc)


def test_only_an_outage_that_lasts_is_an_error(monkeypatch):
    assert _fail(1000, monkeypatch) == logging.WARNING
    assert _fail(1000 + outages.GRACE_S - 1, monkeypatch) == logging.WARNING
    assert _fail(1000 + outages.GRACE_S, monkeypatch) == logging.ERROR
    assert _fail(1000 + outages.GRACE_S, monkeypatch, "another") == logging.WARNING
    outages.worked("om")
    assert _fail(1000 + outages.GRACE_S + 1, monkeypatch) == logging.WARNING


def test_two_hiccups_hours_apart_are_no_outage(monkeypatch):
    assert _fail(1000, monkeypatch) == logging.WARNING
    assert _fail(1000 + outages.APART_S + 1, monkeypatch) == logging.WARNING


def test_any_other_failure_is_reported_at_once():
    assert outages.level(RuntimeError("no such column")) == logging.ERROR


# ---------------------------------------------------------------- Open-Meteo


@pytest.fixture
def busy(monkeypatch):
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    state = {"init": now - timedelta(hours=6), "answers": [], "calls": 0, "confirmed": True}
    good = {"hourly": {"time": [int((now + timedelta(hours=h)).timestamp()) for h in range(24)],
                       "temperature_2m": [5.0] * 24, "dew_point_2m": [2.0] * 24}}

    class _Answer:
        def __init__(self, status):
            self.status_code = status

        def json(self):
            return good if self.status_code == 200 else {"error": True, "reason": "The service is overloaded"}

    class _Session:
        def get(self, url, params=None, timeout=None):
            state["calls"] += 1
            return _Answer(state["answers"].pop(0) if state["answers"] else 200)

    monkeypatch.setattr(openmeteo, "get_session", lambda: _Session())
    monkeypatch.setattr(openmeteo, "run_info",
                        lambda model: {"init": state["init"], "available": None, "confirmed": state["confirmed"]})
    monkeypatch.setattr(openmeteo, "ahead", openmeteo.Ahead())
    monkeypatch.setattr(openmeteo.Ahead, "PAUSE_S", 0)
    openmeteo.forecast_cache.clear()
    openmeteo._last_run.clear()
    yield state
    openmeteo.forecast_cache.clear()
    openmeteo._last_run.clear()


def _fetch():
    return openmeteo.fetch(catalogue.get("icon_eu"), 53.561, 9.986, 24)


@pytest.mark.parametrize("minute, rush", [(47, False), (56, False), (57, True), (0, True), (9, True), (10, False),
                                          (17, False), (28, True), (30, True), (34, True), (35, False)])
def test_the_busy_minutes(minute, rush):
    assert RUSH(datetime(2026, 12, 28, 17, minute, tzinfo=timezone.utc)) is rush


def test_a_503_is_tried_a_second_time(busy):
    busy["answers"] = [503]
    assert _fetch()["points"]
    assert busy["calls"] == 2


def test_a_503_that_stays_is_no_error_in_the_log_yet(busy, caplog):
    busy["answers"] = [503] * 4
    with caplog.at_level("INFO"), pytest.raises(openmeteo.Busy):
        _fetch()
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert [r for r in caplog.records if r.levelno == logging.WARNING]


def test_in_the_busy_minutes_the_run_at_hand_is_kept(busy, monkeypatch):
    first = _fetch()
    busy["init"] += timedelta(hours=3)
    monkeypatch.setattr(openmeteo, "_rush", lambda now=None: True)
    assert _fetch() is first and busy["calls"] == 1
    monkeypatch.setattr(openmeteo, "_rush", lambda now=None: False)
    assert _fetch()["issued"] == busy["init"] and busy["calls"] == 2


def test_in_the_busy_minutes_a_cold_page_still_asks(busy, monkeypatch):
    monkeypatch.setattr(openmeteo, "_rush", lambda now=None: True)
    assert _fetch()["points"]


def test_a_new_run_is_fetched_ahead_of_the_visitor(busy):
    _fetch()
    assert openmeteo.ahead.cycle() == 1 and busy["calls"] == 1  # still the newest run
    busy["init"] += timedelta(hours=3)
    openmeteo.ahead.cycle()
    assert busy["calls"] == 2
    assert _fetch()["issued"] == busy["init"] and busy["calls"] == 2


def test_a_forecast_without_a_known_run_is_renewed_before_it_runs_out(busy):
    busy["confirmed"] = False
    _fetch()
    openmeteo.ahead.cycle()
    assert busy["calls"] == 1
    _age(openmeteo.forecast_cache, 20 * 60)
    _fetch()
    assert busy["calls"] == 1  # a page still takes it
    openmeteo.ahead.cycle()
    assert busy["calls"] == 2


def test_what_nobody_looks_at_any_more_is_left_alone(busy):
    _fetch()
    with openmeteo.ahead._lock:
        openmeteo.ahead._used = {k: (v[0] - openmeteo.Ahead.USED_S - 1, *v[1:]) for k, v in openmeteo.ahead._used.items()}
    assert openmeteo.ahead.cycle() == 0


def test_the_round_comes_before_the_hour():
    at = datetime(2026, 12, 28, 17, 30, tzinfo=timezone.utc)
    assert at + timedelta(seconds=openmeteo.Ahead._until_next(at)) == at.replace(minute=47, second=20)
    late = at.replace(minute=50)
    assert late + timedelta(seconds=openmeteo.Ahead._until_next(late)) == datetime(2026, 12, 28, 18, 17, 20, tzinfo=timezone.utc)
    assert not any(RUSH(at.replace(minute=minute)) for minute in openmeteo.AHEAD_MIN)


def test_a_page_shows_the_run_before_while_the_new_one_loads(busy, monkeypatch):
    first = _fetch()
    busy["init"] += timedelta(hours=3)
    monkeypatch.setattr(openmeteo, "NEW_RUN_WAIT_S", 0)
    gate, ask = threading.Event(), openmeteo._ask
    monkeypatch.setattr(openmeteo, "_ask", lambda *a: gate.wait(5) and ask(*a))
    started = time.monotonic()
    assert _fetch() is first and _fetch() is first
    assert time.monotonic() - started < 1
    gate.set()
    for _ in range(100):
        if not openmeteo._loading:
            break
        time.sleep(0.02)
    assert _fetch()["issued"] == busy["init"] and busy["calls"] == 2  # one fetch for both


def test_the_newest_run_is_not_asked_for_in_the_busy_minutes(monkeypatch):
    assert openmeteo.meta_ttl() == openmeteo.META_TTL
    monkeypatch.setattr(openmeteo, "_rush", lambda now=None: True)
    assert openmeteo.meta_ttl() == openmeteo.RUSH_META_S


@pytest.mark.parametrize("status, level", [(503, logging.WARNING), (404, logging.ERROR)])
def test_a_503_for_the_newest_run_is_no_error_yet(monkeypatch, caplog, status, level):
    answer = requests.Response()
    answer.status_code = status

    class _Session:
        def get(self, url, timeout=None):
            return answer

    monkeypatch.setattr(openmeteo, "get_session", lambda: _Session())
    openmeteo.cache.clear()
    with caplog.at_level(logging.WARNING):
        assert openmeteo.run_info(catalogue.get("gfs"))["confirmed"] is False
    assert max(r.levelno for r in caplog.records) == level


def test_a_short_silence_of_the_airport_server_is_no_error(monkeypatch):
    def silent(url, timeout=None):
        raise requests.ReadTimeout("no answer")

    monkeypatch.setattr(observing, "fetch_bytes", silent)
    with pytest.raises(requests.ReadTimeout) as caught:
        observing._noaa("https://example.org")
    assert outages.level(caught.value) == logging.WARNING


# ---------------------------------------------------------------- Chile


def test_a_server_that_is_not_found_is_looked_up_again(monkeypatch):
    monkeypatch.setattr(feeds, "RETRY_S", 0)
    tries = []

    def get(url, max_bytes):
        tries.append(url)
        if len(tries) < 3:
            raise requests.ConnectionError("Temporary failure in name resolution")
        return b"ok"

    monkeypatch.setattr(feeds, "_get", get)
    assert feeds._patient(int(policy.COUNTRIES["CL"].extra["tries"]))("https://example.org", 10) == b"ok"
    tries.clear()
    with pytest.raises(requests.ConnectionError):
        feeds._patient(1)("https://example.org", 10)
    assert len(tries) == 1


def test_an_answer_that_is_an_error_is_not_asked_for_again(monkeypatch):
    calls = []

    def get(url, max_bytes):
        calls.append(url)
        raise requests.HTTPError("404")

    monkeypatch.setattr(feeds, "_get", get)
    with pytest.raises(requests.HTTPError):
        feeds._patient(4)("https://example.org", 10)
    assert len(calls) == 1
