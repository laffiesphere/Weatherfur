"""Round of 2026-12-21: rain a station reports but does not measure, events
that run past midnight, day and night per hour, the thunderstorm chance in the
public API, and the retired fan art page."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.cons import events
from app.weather import fsi, service
from app.dwd import mosmix, observations, pollen
from app.dwd import warnings as dwd_warnings
from app.dwd.client import cache, field_cache
from app.main import app
from app.weather.meteo import is_daylight, solar_elevation, sun_times
from app.models import WeatherPoint
from app.weather.weather_codes import wet_rate
from tests.test_events import _entry, _today, catalogue, forecast  # noqa: F401 - fixtures

HOUR = timedelta(hours=1)
BERLIN = ZoneInfo("Europe/Berlin")


# ------------------------------------------------- rain reported, not measured


def _observed(**kwargs) -> WeatherPoint:
    base = dict(
        time=datetime(2026, 12, 21, 20, tzinfo=timezone.utc),
        temperature=7.0,
        dewpoint=6.0,
        humidity=93.0,
        wind_speed=6.7,
        cloud_cover=100.0,
        precipitation=None,
        precipitation_prob=None,
        weather_code=61,
        source="metar",
    )
    base.update(kwargs)
    return WeatherPoint(**base)


def test_a_reported_light_rain_is_not_read_as_dry():
    """Paris, 2026-12-21: a METAR "-RA" with no amount scored 10 for rain and
    9.6 in all, while the forecast for the same hour said "Bad"."""
    result = fsi.compute(_observed(), "en")
    rain = result.subscores["precipitation"]
    assert rain["score"] <= 3.0
    assert "Light rain reported" in rain["reason"]
    assert result.score < 5.0


def test_a_dry_report_stays_dry():
    result = fsi.compute(_observed(weather_code=3), "en")
    assert result.subscores["precipitation"]["score"] == 10.0


def test_a_measured_amount_wins_over_the_code():
    measured = fsi.compute(_observed(precipitation=0.0), "en")
    assert measured.subscores["precipitation"]["score"] == 10.0
    assert "reported" not in measured.subscores["precipitation"]["reason"]


def test_a_forecast_hour_is_never_read_as_reported():
    """A model hour without an amount is no report of anything."""
    hour = _observed(source="icon_d2", precipitation_prob=0.0)
    assert fsi.compute(hour, "en").subscores["precipitation"]["score"] == 10.0


def test_a_reported_thunderstorm_still_caps_the_rain_score():
    assert fsi.compute(_observed(weather_code=95), "en").subscores["precipitation"]["score"] <= 2.0


def test_wet_codes_and_dry_ones():
    assert wet_rate(61) == 0.5
    assert wet_rate(58) is not None  # by its decade
    for dry in (None, 0, 3, 45, 21):  # 21: rain in the past hour, not now
        assert wet_rate(dry) is None


def test_german_reason():
    reason = fsi.compute(_observed(), "de").subscores["precipitation"]["reason"]
    assert "gemeldet" in reason


def test_a_report_that_says_nothing_about_rain_borrows_the_forecast_hour():
    seen = _observed(weather_code=None, source="own")
    hour = WeatherPoint(time=seen.time, precipitation=0.8, precipitation_prob=100.0, source="icon_d2")
    scored = service._rain_for_score(seen, [hour])
    assert (scored.precipitation, scored.precipitation_prob) == (0.8, 100.0)
    assert fsi.compute(scored, "en").subscores["precipitation"]["score"] <= 2.0
    # A report with a code, or an amount, is left as it is.
    assert service._rain_for_score(_observed(), [hour]) == _observed()
    assert service._rain_for_score(_observed(precipitation=0.0), [hour]).precipitation == 0.0


@pytest.fixture
def rainy(monkeypatch):
    """The venue: a station reporting light rain without an amount, and a
    forecast of 0.8 mm at 100 % for the same hours."""
    cache.clear()
    field_cache.clear()
    monkeypatch.setattr(pollen, "at_point", lambda *a, **k: [])
    monkeypatch.setattr(dwd_warnings, "fetch_warnings", lambda *a, **k: [])
    monkeypatch.setattr(observations, "fetch_recent", lambda *a, **k: [])
    now = service.hour_now()
    points = [
        WeatherPoint(
            time=now + HOUR * n, temperature=7.5, humidity=87.0, wind_speed=4.6, wind_gust=9.0,
            cloud_cover=100.0, precipitation=0.8, precipitation_prob=100.0, thunder_prob=20.0,
            weather_code=61,
        )
        for n in range(48)
    ]
    monkeypatch.setattr(
        mosmix, "fetch_forecast",
        lambda *a, **k: {"points": points, "issued": now, "station_name": "X", "extremes": {}},
    )
    state = {"observed": _observed(time=now, source="poi")}
    monkeypatch.setattr(observations, "fetch_current", lambda *a, **k: state["observed"])
    yield state
    cache.clear()
    field_cache.clear()


def test_now_scores_the_reported_rain(rainy):
    client = TestClient(app)
    body = client.get("/api/v1/fsi").json()
    rain = next(s for s in body["subscores"] if s["key"] == "precipitation")
    assert rain["score"] <= 3.0 and "reported" in rain["reason"]
    assert body["score"] < 5.0
    # "Current" still says what was measured: nothing.
    assert client.get("/api/v1/current").json()["precipitation_mm"] is None


def test_now_without_a_code_scores_the_forecast_rain(rainy):
    rainy["observed"] = _observed(time=service.hour_now(), source="poi", weather_code=None)
    body = TestClient(app).get("/api/v1/fsi").json()
    rain = next(s for s in body["subscores"] if s["key"] == "precipitation")
    assert rain["score"] <= 2.0 and "100% chance" in rain["reason"]


# ------------------------------------------------------------ thunderstorms


def test_the_public_api_carries_the_thunderstorm_chance(rainy):
    client = TestClient(app)
    hour = client.get("/api/v1/forecast?hours=2").json()["hours"][0]
    assert hour["thunder_probability"] == 20.0
    day = client.get("/api/v1/daily").json()["days"][0]
    assert day["thunder_probability"] == 20.0
    schema = client.get("/openapi.json").json()["components"]["schemas"]
    assert "thunder_probability" in schema["ForecastHour"]["properties"]
    assert "thunder_probability" in schema["DailyEntry"]["properties"]


# ------------------------------------------------------------- day and night


def test_the_sun_is_where_the_almanac_says():
    berlin = (52.52, 13.40)
    # Berlin, 2026-12-21: sunrise 08:15, sunset 15:54 local.
    at = lambda h, m=0: datetime(2026, 12, 21, h, m, tzinfo=BERLIN)  # noqa: E731
    assert not is_daylight(at(8, 0), *berlin)
    assert is_daylight(at(8, 30), *berlin)
    assert is_daylight(at(15, 30), *berlin)
    assert not is_daylight(at(16, 30), *berlin)
    # The highest the sun gets over Hamburg at midsummer: 90 - 53.55 + 23.44.
    noon = datetime(2026, 6, 21, 11, 40, tzinfo=timezone.utc)
    assert abs(solar_elevation(noon, 53.55, 10.0) - 59.9) < 0.5


def test_is_day_uses_the_place_when_given_and_the_old_guess_otherwise():
    evening = datetime(2026, 12, 21, 16, 30, tzinfo=BERLIN)
    assert service._is_day(evening, BERLIN) is True  # 06:00-21:00
    assert service._is_day(evening, BERLIN, (52.52, 13.40)) is False


def test_every_hour_of_the_summary_says_day_or_night(rainy):
    body = TestClient(app).get("/api/summary").json()
    assert all(isinstance(entry["is_day"], bool) for entry in body["fsi_series"])
    assert {entry["is_day"] for entry in body["fsi_series"]} == {True, False}
    assert all("is_day" in hour for day in body["daily"] for hour in day["series"])
    assert isinstance(body["current"]["is_day"], bool)


# -------------------------------------------------------- past midnight


def test_a_dance_past_midnight_keeps_its_small_hours(catalogue, forecast):  # noqa: F811
    today = _today()
    catalogue(_entry("dance", "+0T20:00", "+1T02:00", kind="dance"))
    body = TestClient(app).get("/api/summary?event=dance").json()
    (day,) = body["event"]["days"]
    assert day["to"].startswith((today + timedelta(days=1)).isoformat() + "T02:00")
    dates = [entry["date"] for entry in body["daily"]]
    tomorrow = (today + timedelta(days=1)).isoformat()
    assert dates == [today.isoformat(), tomorrow]
    assert body["daily"][1]["continues"] == today.isoformat()
    assert "continues" not in body["daily"][0]
    # The hours to the end are in the series, 01:00 included.
    late = datetime.combine(today + timedelta(days=1), datetime.min.time(), tzinfo=BERLIN) + HOUR
    times = {datetime.fromisoformat(e["time"]) for e in body["fsi_series"]}
    assert late in times


def test_a_cons_last_night_past_midnight_is_no_day_of_its_own(catalogue):  # noqa: F811
    catalogue(_entry("night-con", "2030-03-15T18:00", "2030-03-17T02:00"))
    event = events.get("night-con")
    assert event.local_dates() == [date(2030, 3, 15), date(2030, 3, 16)]
    lo, hi = event.core_hours(date(2030, 3, 16))
    assert lo.astimezone(BERLIN).hour == 7
    assert hi == event.end
    # The first day is cut to the start, as before.
    first_lo, first_hi = event.core_hours(date(2030, 3, 15))
    assert first_lo == event.start and first_hi.astimezone(BERLIN).hour == 23


def test_a_con_ending_in_the_afternoon_is_unchanged(catalogue):  # noqa: F811
    catalogue(_entry("day-con", "2030-03-15T10:00", "2030-03-17T16:00"))
    event = events.get("day-con")
    assert event.local_dates() == [date(2030, 3, 15), date(2030, 3, 16), date(2030, 3, 17)]
    assert event.core_hours(date(2030, 3, 17))[1] == event.end


# ------------------------------------------------------------------ fan art


def test_the_old_fan_art_links_lead_to_the_front_page():
    client = TestClient(app)
    for path in ("/fanart", "/fanart/edit"):
        answer = client.get(path, follow_redirects=False)
        assert answer.status_code == 302 and answer.headers["location"] == "/"
    assert client.get("/mascot", follow_redirects=False).status_code == 404


@pytest.mark.parametrize("day, zone, where, sunrise, sunset", [
    # As the almanac has them (checked against astral 3.2).
    (date(2027, 7, 9), "Europe/Berlin", (52.52, 13.41), "04:54", "21:27"),
    (date(2027, 1, 15), "Europe/Berlin", (52.52, 13.41), "08:10", "16:21"),
    (date(2027, 3, 28), "Europe/Berlin", (52.52, 13.41), "06:51", "19:32"),
    (date(2027, 1, 15), "Australia/Melbourne", (-37.81, 144.96), "06:14", "20:43"),
])
def test_sunrise_and_sunset(day, zone, where, sunrise, sunset):
    found = sun_times(day, ZoneInfo(zone), *where)
    for name, wanted in (("sunrise", sunrise), ("sunset", sunset)):
        minutes = found[name].hour * 60 + found[name].minute
        hour, minute = wanted.split(":")
        assert abs(minutes - int(hour) * 60 - int(minute)) <= 3, (name, found[name])


def test_a_polar_day_has_no_sunrise():
    assert sun_times(date(2027, 6, 21), ZoneInfo("Europe/Oslo"), 69.65, 18.96) == {"sunrise": None, "sunset": None}
