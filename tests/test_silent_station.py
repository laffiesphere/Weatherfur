"""A station picked for an event that sends no reports (2026-12-23, YMEN)."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import pytest

from app import observing, service
from app.config import settings
from app.dwd.client import TTLCache
from app.models import WeatherPoint
from app.places import Place

NEAR = {"source": "noaa", "id": "YMMB", "name": "Melbourne/Moorabbin", "wmo": None,
        "lat": -37.98, "lon": 145.1, "km": 26.7}


def _con(*observed) -> Place:
    return Place(name="Melbourne", latitude=-37.7463, longitude=145.0088, timezone="Australia/Melbourne",
                 station_id="", country="AU", observed=observed)


@pytest.fixture
def silent(monkeypatch):
    asked = []
    point = WeatherPoint(time=datetime.now(timezone.utc), temperature=18.0, source="metar")

    def nothing(icao, hours=3):
        asked.append(icao)
        raise LookupError(f"no METAR from {icao}")

    monkeypatch.setattr(settings.observing, "noaa", True)
    monkeypatch.setattr(observing, "metar_points", nothing)
    monkeypatch.setattr(observing, "reporting_near", lambda lat, lon, km: [(NEAR, point)])
    return asked


def test_the_nearest_reporting_station_stands_in(silent):
    for _ in range(3):
        point, station = observing.current(_con("noaa", "YMEN"))
        assert point.temperature == 18.0
        # The page credits the station the reading is really from.
        assert station["id"] == "YMMB" and station["chosen"] is False
    assert silent == ["YMEN"]  # asked once an hour, not on every page


def test_with_nobody_near_it_is_the_picked_station_that_is_missing(silent, monkeypatch):
    monkeypatch.setattr(observing, "reporting_near", lambda lat, lon, km: [])
    with pytest.raises(LookupError, match="no METAR from YMEN"):
        observing.current(_con("noaa", "YMEN"))


def test_an_own_station_that_is_off_is_not_replaced(silent):
    with pytest.raises(LookupError, match="no own station"):
        observing.current(_con("own", "door"))


def _raise(exc):
    raise exc


def test_no_reports_is_a_warning_and_an_outage_an_error(caplog):
    caplog.set_level(logging.WARNING)
    for exc, level in ((LookupError("no METAR from YMEN"), "WARNING"), (ConnectionError("down"), "ERROR"),
                       (KeyError("temp"), "ERROR")):  # a KeyError is a LookupError, and a bug
        caplog.clear()
        with pytest.raises(type(exc)):
            TTLCache().get_or_fetch("x", 60, lambda exc=exc: _raise(exc))
        service._collect(lambda exc=exc: _raise(exc), "observations", None)
        assert [r.levelname for r in caplog.records] == [level, level]
    caplog.clear()
    service._collect(lambda: _raise(LookupError("nothing")), "forecast", None)
    assert [r.levelname for r in caplog.records] == ["ERROR"]
