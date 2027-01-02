"""v1 tells its users that v2 exists: a header pair and a field ``notice``.

Only on the weather addresses. The furcasters' warnings, the manifest and the
hub's addresses stay in v1 for good and say nothing.
"""

from __future__ import annotations

import pytest

from app import api_v1
from tests.test_api_v1 import client, clean_state  # noqa: F401 - the stubbed DWD of the v1 tests
from tests.test_free_day import fake_openmeteo  # noqa: F401 - autouse: no test asks the network

WEATHER = ("fsi", "current", "forecast", "daily", "warnings", "scale", "overview")


@pytest.mark.parametrize("name", WEATHER)
def test_weather_answers_carry_the_notice_and_the_headers(client, name):
    response = client.get(f"/api/v1/{name}")
    assert response.status_code == 200
    assert response.json()["notice"] == api_v1.NOTICE
    assert "/api/v2" in api_v1.NOTICE
    assert response.headers["deprecation"] == "@1798848000"
    assert response.headers["link"] == '</api-docs#v2>; rel="deprecation"'


def test_point_carries_them_too_and_still_answers_the_venue(client):
    venue = client.get("/api/v1/point")
    assert venue.status_code == 200 and venue.json()["mode"] == "venue"
    assert venue.json()["notice"] == api_v1.NOTICE and "deprecation" in venue.headers
    assert client.get("/api/v1/point", params={"lat": 0.5, "lon": -30.0}).json()["notice"] == api_v1.NOTICE


def test_without_a_place_it_is_still_the_venue(client):
    assert client.get("/api/v1/fsi").json()["meta"]["event"]


def test_nothing_else_changes_in_the_answer(client):
    current = client.get("/api/v1/current").json()
    assert "wind_speed_mph" not in current  # still left out when not asked for
    assert "source" not in current
    assert set(client.get("/api/v1/fsi").json()) >= {"score", "band", "subscores", "meta", "notice"}


@pytest.mark.parametrize("path", ("/api/v1/furcaster-warnings?event=ef31", "/api/v1/manifest", "/api/v1/verified"))
def test_the_rest_of_v1_has_no_notice(client, path):
    response = client.get(path)
    assert "deprecation" not in response.headers and "link" not in response.headers
    assert "notice" not in response.text


def test_the_browser_may_read_the_two_headers(client):
    response = client.get("/api/v1/fsi", headers={"Origin": "https://example.org"})
    exposed = response.headers["access-control-expose-headers"].lower()
    assert "deprecation" in exposed and "link" in exposed
