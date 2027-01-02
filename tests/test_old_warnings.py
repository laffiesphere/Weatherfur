"""DWD's warnings when DWD does not answer: a list is not passed off as
current for long (2026-12-27: 41 minutes, without a word)."""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.weather import service
from app.dwd import warnings as dwd_warnings
from app.dwd.client import cache
from app.main import app
from app.cons.places import Place

CELL = "102000000"


def _feed(*hours_left):
    now = time.time()
    entries = [
        {"type": 1, "level": 3, "event": f"STURM {n}", "headline": "Sturm", "regionName": "Hamburg",
         "start": int((now - 3600) * 1000), "end": int((now + left * 3600) * 1000)}
        for n, left in enumerate(hours_left)
    ]
    return f"warnWetter.loadWarnings({json.dumps({'warnings': {CELL: entries}, 'vorabInformation': {}})});".encode()


@pytest.fixture
def dwd(monkeypatch):
    cache.clear()
    monkeypatch.setattr(dwd_warnings, "_failing", False)
    state = {"body": _feed(5)}

    def fetch(url, *a, **k):
        if state["body"] is None:
            raise RuntimeError("403")
        return state["body"]

    monkeypatch.setattr(dwd_warnings, "fetch_bytes", fetch)

    def older(minutes):
        with cache._lock:
            for key, (stamp, value) in list(cache._data.items()):
                if key.startswith("warnings:"):
                    cache._data[key] = (stamp - minutes * 60, value)

    state["older"] = older
    yield state
    cache.clear()


def _summary(monkeypatch):
    monkeypatch.setattr(service, "_current_observation", lambda place: None)
    monkeypatch.setattr(service, "_station_forecast", lambda place, hours: {"points": [], "issued": None, "extremes": {}})
    place = Place(name="Hamburg", latitude=53.56, longitude=9.98, timezone="Europe/Berlin", country="DE",
                  station_id="10147", warncells=(CELL,))
    return service.build_summary("en", place)


def test_a_current_list_carries_no_note(dwd, monkeypatch):
    body = _summary(monkeypatch)
    assert len(body["warnings"]) == 1 and body["warnings_scope"] == "Hamburg"
    assert body["warnings_old_since"] is None


def test_a_short_outage_is_bridged(dwd, monkeypatch):
    _summary(monkeypatch)
    dwd["older"](10)
    dwd["body"] = None
    body = _summary(monkeypatch)
    assert body["warnings"] and body["warnings_scope"] and body["warnings_old_since"] is None


def test_an_old_list_says_so_and_drops_what_is_over(dwd, monkeypatch):
    dwd["body"] = _feed(5, -0.1)
    _summary(monkeypatch)
    dwd["older"](41)
    dwd["body"] = None
    body = _summary(monkeypatch)
    assert [w["event"] for w in body["warnings"]] == ["Sturm 0"]
    assert body["warnings_scope"] is None
    read = datetime.fromisoformat(body["warnings_old_since"])
    assert timedelta(minutes=40) < datetime.now(timezone.utc) - read < timedelta(minutes=42)
    # And it is over as soon as DWD answers again.
    dwd["body"] = _feed()
    body = _summary(monkeypatch)
    assert body["warnings"] == [] and body["warnings_scope"] and body["warnings_old_since"] is None


def test_an_old_empty_list_is_not_no_warnings(dwd, monkeypatch):
    dwd["body"] = _feed()
    _summary(monkeypatch)
    dwd["older"](41)
    dwd["body"] = None
    body = _summary(monkeypatch)
    assert body["warnings"] == [] and body["warnings_scope"] is None and body["warnings_old_since"]


def test_never_read_is_not_no_warnings(dwd, monkeypatch):
    dwd["body"] = None
    body = _summary(monkeypatch)
    assert body["warnings_scope"] is None and body["warnings_old_since"] is None


def test_health_knows_the_warnings_age_in_any_language(dwd):
    client = TestClient(app)
    assert client.get("/api/health").json()["cache_age_seconds"]["warnings"] is None
    dwd_warnings.fetch_warnings([CELL], "de")
    dwd["older"](5)
    assert 300 <= client.get("/api/health").json()["cache_age_seconds"]["warnings"] < 310
