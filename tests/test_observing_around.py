"""The stations around an event, for its small map (observing.around): what
each card shows besides the temperature (2026-12-07)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.weather import observing
from app.models import WeatherPoint


def _station(icao: str, km: float, lat: float) -> dict:
    return {"source": "noaa", "id": icao, "name": icao, "lat": lat, "lon": -87.9, "km": km}


def _around(monkeypatch, pairs):
    monkeypatch.setattr(observing, "nearby", lambda lat, lon, limit, max_km: {"dwd": []})
    monkeypatch.setattr(observing, "reporting_near", lambda lat, lon, km: pairs)
    monkeypatch.setattr(observing.settings.observing, "noaa", True)
    observing.cache.clear()  # the answer is kept per place for ten minutes
    return observing.around(41.97, -87.9)


def test_cards_carry_dew_point_wind_and_rain(monkeypatch):
    now = datetime.now(timezone.utc) - timedelta(minutes=5)
    point = WeatherPoint(
        time=now, temperature=7.24, dewpoint=5.61, wind_speed=7.7, wind_direction=310.0, precipitation=0.25,
    )
    [row] = _around(monkeypatch, [(_station("KORD", 6.1, 41.96), point)])
    assert row["temperature"] == 7.2
    assert row["dewpoint"] == 5.6
    assert row["wind_speed_kmh"] == 28.0  # 7.7 m/s
    assert row["wind_direction"] == 310.0
    assert row["rain_1h"] == 0.2  # rounded half to even, a tenth of a millimetre


def test_what_a_station_does_not_say_stays_none(monkeypatch):
    now = datetime.now(timezone.utc) - timedelta(minutes=5)
    point = WeatherPoint(time=now, temperature=2.0, dewpoint=float("nan"), wind_speed=1.0)
    [row] = _around(monkeypatch, [(_station("EDDH", 9.0, 53.63), point)])
    assert row["dewpoint"] is None
    assert row["wind_speed_kmh"] == 4.0
    assert row["wind_direction"] is None  # a variable wind
    assert row["rain_1h"] is None  # no gauge in a European METAR
