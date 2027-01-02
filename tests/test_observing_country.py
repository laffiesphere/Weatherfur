"""'Right now' comes from the country's own service (2026-11-29): DWD in
Germany, NOAA's airport reports elsewhere, the nearest when not known."""

from __future__ import annotations

import pytest

from app.weather import observing
from app.cons.places import Place

DWD = {"source": "dwd", "id": "10147", "name": "Hamburg-Fu.", "km": 8.1, "label": "DWD", "chosen": False}
AIRPORT = {"source": "noaa", "id": "EDDH", "name": "Hamburg Arpt", "km": 8.0}


@pytest.fixture(autouse=True)
def stations(monkeypatch):
    monkeypatch.setattr(observing, "_nearest_dwd_reporting", lambda lat, lon: dict(DWD))
    monkeypatch.setattr(observing, "reporting_near", lambda lat, lon, km: [(dict(AIRPORT), None)])
    monkeypatch.setattr(observing.settings.observing, "noaa", True)


def _place(**extra):
    return Place("Hamburg", 53.56, 9.98, "Europe/Berlin", "", **extra)


def test_in_germany_dwd_even_when_the_airport_is_nearer():
    assert observing.resolve(_place(country="DE"))["source"] == "dwd"


def test_dwd_warning_areas_also_mean_germany():
    assert observing.resolve(_place(warncells=("102000000",)))["source"] == "dwd"


def test_abroad_the_airport_even_when_a_dwd_station_is_nearer(monkeypatch):
    monkeypatch.setattr(observing, "_nearest_dwd_reporting", lambda lat, lon: {**DWD, "km": 2.0})
    assert observing.resolve(_place(country="FR"))["source"] == "noaa"


def test_country_unknown_nearest_wins():
    assert observing.resolve(_place())["source"] == "noaa"
