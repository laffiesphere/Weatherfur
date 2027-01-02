"""The widget's limit for places: a few different places a day for each reader.

Open-Meteo is faked (tests/test_free_day.py). The limit is lowered to three so
that no test forecasts twenty places.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import widgetlimit
from app.main import app
from tests.test_event_api import world  # noqa: F401 - munich-meet, and the venue, offline
from tests.test_free_day import fake_openmeteo  # noqa: F401 - autouse: no test asks the network

ME = {"CF-Connecting-IP": "203.0.113.7"}


@pytest.fixture(autouse=True)
def few_places(monkeypatch):
    monkeypatch.setattr(widgetlimit, "PLACES_PER_DAY", 3)
    widgetlimit.reset()
    yield
    widgetlimit.reset()


@pytest.fixture
def client(world):
    return TestClient(app)


def _place(client, n, headers=ME):
    return client.get("/api/embed", params={"lat": 10 + n, "lon": -40}, headers=headers)


def test_the_limit_is_twenty_different_places_a_day(monkeypatch):
    monkeypatch.undo()
    assert widgetlimit.PLACES_PER_DAY == 20


def test_the_next_new_place_is_a_429_that_says_so(client):
    assert [_place(client, n).status_code for n in range(3)] == [200, 200, 200]
    response = _place(client, 3)
    assert response.status_code == 429
    body = response.json()
    assert body["limit"] == "places" and "00:00 UTC" in body["detail"]
    assert 0 < body["retry_after_seconds"] <= 86_400
    assert response.headers["retry-after"] == str(body["retry_after_seconds"])


def test_a_place_that_was_shown_is_free_and_so_is_its_neighbour(client, fake_openmeteo):
    for n in range(3):
        _place(client, n)
    assert _place(client, 3).status_code == 429
    assert _place(client, 0).status_code == 200
    near = client.get("/api/embed", params={"lat": 10.004, "lon": -40.003}, headers=ME)
    assert near.status_code == 200


def test_a_429_costs_the_weather_service_nothing(client, fake_openmeteo):
    for n in range(3):
        _place(client, n)
    asked = len(fake_openmeteo)
    _place(client, 9)
    assert len(fake_openmeteo) == asked


def test_another_reader_has_a_day_of_its_own(client):
    for n in range(4):
        _place(client, n)
    assert _place(client, 0, {"CF-Connecting-IP": "203.0.113.8"}).status_code == 200
    assert _place(client, 7, {"CF-Connecting-IP": "203.0.113.8"}).status_code == 200


def test_a_reader_on_ipv6_counts_by_its_64(client):
    mine = {"CF-Connecting-IP": "2001:db8:1:2::1"}
    same_64 = {"CF-Connecting-IP": "2001:db8:1:2:ffff::9"}
    other_64 = {"CF-Connecting-IP": "2001:db8:1:3::1"}
    for n in range(3):
        _place(client, n, mine)
    assert _place(client, 3, same_64).status_code == 429
    assert _place(client, 3, other_64).status_code == 200


def test_the_venue_and_an_event_have_no_limit(client):
    for n in range(3):
        _place(client, n)
    _place(client, 3)
    assert client.get("/api/embed", headers=ME).status_code == 200
    assert client.get("/api/embed", params={"event": "munich-meet"}, headers=ME).status_code == 200


def test_the_memory_holds_no_address_and_is_bounded(client, monkeypatch):
    monkeypatch.setattr(widgetlimit, "MAX_CALLERS", 3)
    for last in range(6):
        _place(client, 0, {"CF-Connecting-IP": f"203.0.113.{last}"})
    assert len(widgetlimit._callers) == 3
    assert not any("203.0.113" in key for key in widgetlimit._callers)


def test_a_new_day_starts_again(client, monkeypatch):
    for n in range(4):
        _place(client, n)
    monkeypatch.setattr(widgetlimit, "_day", "2000-01-01")
    assert _place(client, 3).status_code == 200


def test_the_widget_says_it_in_both_languages():
    script = Path(__file__).resolve().parent.parent / "static" / "embed.js"
    text = script.read_text(encoding="utf-8")
    assert text.count("placesLimit:") == 2
    assert "body.limit === 'places'" in text
