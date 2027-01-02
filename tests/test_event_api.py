"""Every page and API answer can be about one event (phase 0): ?event=<slug>
on /api/v1, the widget, and the info kiosk at /e/<slug>/display. Without an
event, everything is about the venue in config.json, as before."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.cons import events
from app.weather import service
from app.config import settings
from app.dwd import mosmix, observations, pollen
from app.dwd import warnings as dwd_warnings
from app.dwd.client import cache
from app.main import app
from app.models import WeatherPoint

HOUR = timedelta(hours=1)
client = TestClient(app)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)


def _day(offset: int) -> str:
    return (datetime.now(timezone.utc).astimezone(events.ZoneInfo("Europe/Berlin")).date()
            + timedelta(days=offset)).isoformat()


@pytest.fixture
def world(tmp_path, monkeypatch):
    """Two stations with different weather, and an event at the second."""
    cache.clear()
    service._no_observations.clear()
    monkeypatch.setattr(pollen, "at_point", lambda *a, **k: [])
    monkeypatch.setattr(dwd_warnings, "fetch_warnings", lambda *a, **k: [])

    def no_poi(*a, **k):
        raise LookupError("no POI report")

    monkeypatch.setattr(observations, "fetch_current", no_poi)
    monkeypatch.setattr(observations, "fetch_recent", lambda *a, **k: [])
    asked = []

    def run(station_id, *a, **k):
        asked.append(station_id)
        temperature = 30.0 if station_id == "10865" else 15.0  # Munich hot, venue mild
        now = _now()
        points = [
            WeatherPoint(time=now + HOUR * n, temperature=temperature, dewpoint=10.0, humidity=60.0,
                         wind_speed=2.0, wind_gust=4.0, cloud_cover=40.0, precipitation=0.0,
                         precipitation_prob=5.0, weather_code=2, source="mosmix")
            for n in range(-6, 24 * 9)
        ]
        return {"points": points, "issued": now, "station_name": station_id, "extremes": {}}

    monkeypatch.setattr(mosmix, "fetch_station", run)
    monkeypatch.setattr(mosmix, "fetch_forecast", run)

    path = tmp_path / "events.json"
    path.write_text(json.dumps({"events": [{
        "slug": "munich-meet", "name": "Munich Meet", "short_name": "MucMeet", "kind": "meet",
        "start": f"{_day(2)}T12:00", "end": f"{_day(2)}T18:00",
        "location": {"city": "München", "latitude": 48.14, "longitude": 11.58},
        "dwd": {"station_id": "10865", "station_name": "München-Stadt"},
    }]}), encoding="utf-8")
    monkeypatch.setattr(settings.events, "file", str(path))
    events._loaded.update({"mtime": None, "path": None, "events": []})
    events.clear_cache()
    yield asked
    events._loaded.update({"mtime": None, "path": None, "events": []})
    events.clear_cache()
    cache.clear()


def test_api_v1_answers_for_an_event(world):
    venue = client.get("/api/v1/current").json()
    event = client.get("/api/v1/current", params={"event": "munich-meet"}).json()
    assert venue["temperature_c"] == 15.0
    assert event["temperature_c"] == 30.0

    meta = client.get("/api/v1/overview", params={"event": "munich-meet"}).json()["meta"]
    assert meta["event"] == "MucMeet"
    assert meta["station_id"] == "10865"


def test_every_v1_endpoint_takes_the_event(world):
    for path in ("/api/v1/fsi", "/api/v1/forecast", "/api/v1/daily", "/api/v1/warnings", "/api/v1/overview"):
        response = client.get(path, params={"event": "munich-meet"})
        assert response.status_code == 200, (path, response.text)


def test_an_unknown_event_is_a_404(world):
    assert client.get("/api/v1/fsi", params={"event": "no-such-event"}).status_code == 404
    assert client.get("/api/embed", params={"event": "no-such-event"}).status_code == 404


def test_the_point_forecast_covers_the_events_own_hours(world):
    body = client.get("/api/v1/point", params={"event": "munich-meet"}).json()
    assert body["mode"] == "event"
    assert body["place"] == "München"
    assert body["window"]["ranged"] is True
    assert body["window"]["start"].startswith(f"{_day(2)}T12:00")
    assert body["window"]["end"].startswith(f"{_day(2)}T18:00")
    assert body["summary"]["temperature_max_c"] == 30.0
    assert body["timezone"] == "Europe/Berlin"


def test_an_event_and_coordinates_together_are_refused(world):
    response = client.get("/api/v1/point", params={"event": "munich-meet", "lat": 50, "lon": 10})
    assert response.status_code == 422


def test_the_widget_takes_an_event(world):
    body = client.get("/api/embed", params={"event": "munich-meet"}).json()
    assert body["event"]["slug"] == "munich-meet"
    assert body["mode"] == "event"
    assert body["station"]["id"] == "10865"


def test_the_info_display_has_an_address_per_event(world):
    response = client.get("/e/munich-meet/display", follow_redirects=False)
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    unknown = client.get("/e/nothing-here/display", follow_redirects=False)
    assert unknown.status_code == 307 and unknown.headers["location"] == "/display"


def test_without_an_event_everything_is_the_venue_as_before(world):
    body = client.get("/api/v1/point").json()
    assert body["mode"] == "venue"
    assert body["place"] == settings.location.name
    assert body["attribution"] == "Data: Deutscher Wetterdienst (DWD) OpenData"


def test_an_observation_hours_old_is_not_shown_as_now(world, monkeypatch):
    # A synoptic station reports every six hours: its 18 UTC reading is not "now" at midnight.
    old = WeatherPoint(time=_now() - 6 * HOUR, temperature=-5.0, humidity=90.0, source="poi")
    monkeypatch.setattr(observations, "fetch_current", lambda *a, **k: old)
    current = client.get("/api/summary").json()["current"]
    assert current["temperature"] == 15.0  # the forecast hour, not the old report
    assert current["source"] == "mosmix"

    fresh = WeatherPoint(time=_now() - HOUR, temperature=-5.0, humidity=90.0, source="poi")
    monkeypatch.setattr(observations, "fetch_current", lambda *a, **k: fresh)
    cache.clear()
    assert client.get("/api/summary").json()["current"]["temperature"] == -5.0


def test_an_evening_past_midnight_keeps_its_small_hours(world, tmp_path, monkeypatch):
    """The series is trimmed to the event's days, but a dance from 20:00 to
    02:00 also owns the two hours after midnight: the board's card for the
    night draws them."""
    path = tmp_path / "night.json"
    path.write_text(json.dumps({"events": [{
        "slug": "night", "name": "Night", "kind": "dance",
        "start": f"{_day(3)}T20:00", "end": f"{_day(4)}T02:00",
        "location": {"city": "München", "latitude": 48.14, "longitude": 11.58},
        "dwd": {"station_id": "10865", "station_name": "München-Stadt"},
    }]}), encoding="utf-8")
    monkeypatch.setattr(settings.events, "file", str(path))
    events._loaded.update({"mtime": None, "path": None, "events": []})
    events.clear_cache()

    body = client.get("/api/summary?event=night").json()
    tz = events.ZoneInfo("Europe/Berlin")
    local = [datetime.fromisoformat(e["time"]).astimezone(tz) for e in body["fsi_series"]]
    after_midnight = [t for t in local if t.date().isoformat() == _day(4)]
    assert [t.hour for t in after_midnight] == [0, 1]


def test_a_furcaster_warning_rides_along_with_its_event(world):
    """Fresh on every answer, however long the rest is cached (app/main.py)."""
    from app.desk import furcasters

    now = datetime.now(timezone.utc)
    furcasters.create(furcasters.WarningIn(
        event="munich-meet", kind="heat", level="caution", title="No shade on the square",
        start=now, end=now + timedelta(hours=2), author="Laffie",
    ))
    summary = client.get("/api/summary", params={"event": "munich-meet"}).json()
    assert summary["furcaster_warnings"][0]["title"] == "No shade on the square"
    widget = client.get("/api/embed", params={"event": "munich-meet"}).json()
    assert widget["furcaster_warnings"][0]["author"] == "Laffie"
    front = client.get("/api/events").json()
    if front.get("featured") and front["featured"].get("slug") == "munich-meet":
        assert front["featured"]["furcaster_warnings"]
