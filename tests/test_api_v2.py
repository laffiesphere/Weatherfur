"""API v2: the weather for any place.

Open-Meteo is faked (tests/test_free_day.py): coordinates are forecast by the
world chain, and the fake counts what they cost. DWD is stubbed for the events.
"""

from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app import store, switches
from app.cons import events
from app.config import settings
from app.dwd import warnings as dwd_warnings
from app.main import app
from app.providers import openmeteo
from app.weather import service
from tests.test_event_api import world  # noqa: F401 - the fixture client uses
from tests.test_free_day import fake_openmeteo  # noqa: F401 - autouse: no test asks the network

PLACE = {"lat": 0.5, "lon": -30.0}
LOCATED = ("fsi", "current", "forecast", "daily", "warnings", "overview", "point")


@pytest.fixture
def client(world):
    """The venue's and one event's DWD data stubbed (tests/test_event_api.py): munich-meet."""
    return TestClient(app)


# ------------------------------------------------------------ the place is asked for


@pytest.mark.parametrize("name", LOCATED)
def test_no_place_is_a_400_that_says_what_is_missing(client, fake_openmeteo, name):
    response = client.get(f"/api/v2/{name}")
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert "lat" in detail and "lon" in detail and "event" in detail
    assert f"/api/v2/{name}?lat=53.55&lon=10.0" in detail
    assert fake_openmeteo == []


def test_only_one_of_lat_and_lon_is_a_400(client):
    for params in ({"lat": 10}, {"lon": 10}):
        assert "both lat and lon" in client.get("/api/v2/fsi", params=params).json()["detail"]


def test_an_event_together_with_coordinates_is_a_422(client):
    response = client.get("/api/v2/fsi", params={**PLACE, "event": "munich-meet"})
    assert response.status_code == 422
    assert "not both" in response.json()["detail"]


def test_scale_and_events_need_no_place(client):
    assert client.get("/api/v2/scale").json()["bands"]
    assert client.get("/api/v2/events").status_code == 200


def test_the_events_of_another_instance_are_not_forecast_here(client, monkeypatch):
    own = events.get("munich-meet")
    monkeypatch.setattr(events, "get", lambda slug: replace(own, remote="https://other.example") if slug == "far" else None)
    response = client.get("/api/v2/fsi", params={"event": "far"})
    assert response.status_code == 404
    assert "own site" in response.json()["detail"]


# ------------------------------------------------------------ coordinates


@pytest.mark.parametrize("name", LOCATED)
def test_every_address_answers_for_coordinates(client, fake_openmeteo, name):
    response = client.get(f"/api/v2/{name}", params=PLACE)
    assert response.status_code == 200, response.text
    assert "notice" not in response.json()
    assert "deprecation" not in response.headers


def test_all_the_addresses_together_cost_the_requests_of_one_place(client, fake_openmeteo):
    client.get("/api/v2/fsi", params=PLACE)
    cost = len(fake_openmeteo)
    assert cost >= 3
    for name in LOCATED:
        client.get(f"/api/v2/{name}", params={"lat": 0.503, "lon": -29.997})
    assert len(fake_openmeteo) == cost


def test_coordinates_have_no_event_and_now_is_the_forecast(client):
    body = client.get("/api/v2/current", params=PLACE).json()
    assert body["meta"]["event"] is None
    assert body["source"] == "forecast"
    fsi = client.get("/api/v2/fsi", params=PLACE).json()
    assert fsi["meta"]["event"] is None and fsi["meta"]["timezone"] == "Atlantic/Azores"
    # None of DWD's data is in a place on the global models: it is not credited.
    assert "Deutscher Wetterdienst" not in fsi["meta"]["attribution"]
    overview = client.get("/api/v2/overview", params=PLACE).json()
    assert overview["current"]["source"] == "forecast"


def test_warnings_for_coordinates_say_they_were_not_checked(client):
    body = client.get("/api/v2/warnings", params=PLACE).json()
    assert body["checked"] is False and body["warnings"] == []


def test_a_place_costs_no_station_report_no_pollen_and_no_warnings(client, monkeypatch):
    def never(*a, **k):
        raise AssertionError("asked upstream for a place nobody listed")

    monkeypatch.setattr(service, "_current_observation", never)
    monkeypatch.setattr(service, "_pollen_here", never)
    monkeypatch.setattr(service.worldwarn, "for_place", never)
    monkeypatch.setattr(dwd_warnings, "fetch_warnings", never)
    monkeypatch.setattr(settings.pollen, "enabled", True)
    assert client.get("/api/v2/overview", params=PLACE).status_code == 200


def test_the_stop_and_the_budget_reach_the_caller_as_503(client, fake_openmeteo):
    store.add_call("openmeteo", n=int(0.7 * openmeteo.LIMITS["day"]))
    openmeteo._day_count = (0.0, None, 0)
    for name in ("fsi", "point"):
        response = client.get(f"/api/v2/{name}", params=PLACE)
        assert response.status_code == 503 and "00:00 UTC" in response.json()["detail"]
    assert fake_openmeteo == []


def test_the_point_is_a_point_and_knows_its_zone(client):
    body = client.get("/api/v2/point", params={"lat": 0.504, "lon": -30.004}).json()
    assert body["mode"] == "point" and body["timezone"] == "Atlantic/Azores"


# ------------------------------------------------------------ events


def test_an_event_answers_as_v1_does_with_a_source(client):
    body = client.get("/api/v2/current", params={"event": "munich-meet"}).json()
    assert body["meta"]["event"] and body["source"] == "forecast"
    assert "notice" not in body
    assert client.get("/api/v2/point", params={"event": "munich-meet"}).json()["mode"] == "event"


def test_the_list_holds_the_own_listed_events_only(client, monkeypatch):
    own = events.get("munich-meet")
    others = [replace(own, slug="away", remote="https://other.example"), replace(own, slug="sample", sample=True)]
    monkeypatch.setattr(events, "listed", lambda now=None: [own, *others])
    body = client.get("/api/v2/events").json()
    assert body["count"] == 1
    entry = body["events"][0]
    assert entry["slug"] == "munich-meet" and entry["url"].endswith("/e/munich-meet")
    assert set(entry) == {
        "slug", "name", "short_name", "start", "end", "dates", "timezone", "city", "country",
        "latitude", "longitude", "url",
    }


# ------------------------------------------------------------ the switch and the schema


def test_the_admin_switch_turns_v2_off_like_v1(client):
    switches.save(public_api=False)
    try:
        for path in ("/api/v2/fsi", "/api/v2/events", "/api/v2/scale", "/api/v1/fsi"):
            response = client.get(path, params=PLACE)
            assert response.status_code == 404 and response.json()["api"] == "off"
    finally:
        switches.save(public_api=True)


def test_the_site_setting_turns_it_off_too(monkeypatch):
    monkeypatch.setattr(settings.api, "public_api_enabled", False)
    assert switches.api_blocked("/api/v2/fsi") and switches.api_blocked("/api/v2/whatever")
    assert switches.api_blocked("/api/v1/fsi")
    assert not switches.api_blocked("/api/v1/manifest")


def test_v2_has_its_own_tag_in_the_schema(client):
    paths = client.get("/openapi.json").json()["paths"]
    for name in (*LOCATED, "scale", "events"):
        assert paths[f"/api/v2/{name}"]["get"]["tags"] == ["Public API v2"]
    assert paths["/api/v1/fsi"]["get"]["tags"] == ["Public API v1"]


def test_the_api_page_names_what_the_answers_link_to():
    """The headers and the error texts point at these places on the page."""
    page = TestClient(app).get("/api-docs").text
    for anchor in ('id="v2"', 'id="limits"', 'id="token"', 'href="/api-key"', "/api/v2/fsi?lat="):
        assert anchor in page
    assert "host an instance yourself" in page
