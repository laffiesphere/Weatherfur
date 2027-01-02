"""The US radar's next hour from Canada's service (app/mapping/geomet.py). No network."""

import time
from datetime import datetime, timedelta, timezone

import pytest

from app.mapping import geomet, maps
from app.dwd import radar

XML = '<Dimension name="time" units="ISO8601" default="x" nearestValue="0">2026-12-27T11:54:00Z/2026-12-27T13:06:00Z/PT6M</Dimension>'
CHICAGO = (41.88, -87.63)
NOW = datetime(2026, 12, 27, 12, 2, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def clean():
    geomet.reset()
    yield
    geomet.reset()


def _wait():
    for _ in range(200):
        body = geomet.at_point(*CHICAGO, NOW)
        if not body["pending"]:
            return body
        time.sleep(0.02)
    raise AssertionError("never finished")


def test_steps_stay_on_the_services_times():
    first, last = geomet.parse_times(XML)
    found = geomet.steps(first, last)
    assert [at.minute for at in found] == [0, 12, 24, 36, 48, 0]
    assert all(first <= at <= last and (at - first) % timedelta(minutes=6) == timedelta(0) for at in found)
    with pytest.raises(ValueError):
        geomet.parse_times("<nothing/>")


def test_frames(monkeypatch):
    times = geomet.steps(*geomet.parse_times(XML))
    monkeypatch.setattr(geomet, "_fetch", lambda lat, lon: [(at, 6.0 if i else None) for i, at in enumerate(times)])
    assert geomet.at_point(*CHICAGO, NOW) == {"state": "", "frames": [], "pending": True}
    frames = _wait()["frames"]
    assert frames[0] == {"t": int(NOW.timestamp()), "mm": None}
    assert frames[1] == {"t": int(times[1].timestamp()), "mm": 1.0, "time": "2026-12-27T12:12:00Z"}
    assert len(frames) == 6


def test_a_failure_leaves_no_row_and_is_not_repeated(monkeypatch):
    calls = []

    def broken(lat, lon):
        calls.append(1)
        raise OSError("down")

    monkeypatch.setattr(geomet, "_fetch", broken)
    geomet.at_point(*CHICAGO, NOW)
    assert _wait()["frames"] == []
    geomet.at_point(*CHICAGO, NOW)
    assert len(calls) == 1


def test_only_the_mainland_and_only_when_on(monkeypatch):
    assert all("ahead" not in s for s in radar.sources_for(*CHICAGO))
    monkeypatch.setattr(maps, "current", lambda: {**maps.defaults(), "radar_forecast": True})
    assert radar.sources_for(*CHICAGO)[0]["ahead"]["layer"] == geomet.LAYER
    assert all("frames" not in s for s in radar.sources_for(21.31, -157.86))  # Honolulu
