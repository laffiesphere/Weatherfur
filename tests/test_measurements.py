"""Readings from your own sensors: the token, the checks, and where they show."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.weather import measurements
from app.config import settings
from app.main import app

TOKEN = "test-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture(autouse=True)
def fresh_store(monkeypatch):
    measurements.store.clear()
    monkeypatch.setattr(settings.measurements, "token", TOKEN)
    yield
    measurements.store.clear()


@pytest.fixture
def client():
    return TestClient(app)


def test_a_reading_goes_in_and_comes_back(client):
    response = client.post(
        "/api/v1/measurements",
        json={"sensor_id": "door", "label": "Main door", "temperature_c": 23.4, "humidity_percent": 55},
        headers=AUTH,
    )
    assert response.status_code == 201, response.text
    assert response.json()["fresh"] is True

    latest = client.get("/api/v1/measurements/latest").json()
    assert latest["count"] == 1
    assert latest["readings"][0]["temperature_c"] == 23.4
    assert latest["readings"][0]["label"] == "Main door"


def test_no_token_configured_means_no_ingest(client, monkeypatch):
    monkeypatch.setattr(settings.measurements, "token", "")
    response = client.post("/api/v1/measurements", json={"temperature_c": 20}, headers=AUTH)
    assert response.status_code == 503


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}, {"Authorization": TOKEN}])
def test_a_wrong_or_missing_token_is_refused(client, headers):
    response = client.post("/api/v1/measurements", json={"temperature_c": 20}, headers=headers)
    assert response.status_code == 401
    assert measurements.store.latest() == []


@pytest.mark.parametrize(
    "body",
    [
        {"temperature_c": 99},
        {"temperature_c": 20, "humidity_percent": 140},
        {"temperature_c": 20, "sensor_id": "has spaces"},
        {"temperature_c": 20, "time": "2026-08-12T14:00:00"},  # no offset: ambiguous
    ],
)
def test_nonsense_is_refused(client, body):
    assert client.post("/api/v1/measurements", json=body, headers=AUTH).status_code == 422


def test_a_reading_from_the_future_is_refused(client):
    later = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    response = client.post("/api/v1/measurements", json={"temperature_c": 20, "time": later}, headers=AUTH)
    assert response.status_code == 422


def test_late_readings_land_in_order_and_old_ones_are_not_fresh(client):
    now = datetime.now(timezone.utc)
    for minutes, value in ((5, 21.0), (40, 19.0), (20, 20.0)):
        stamp = (now - timedelta(minutes=minutes)).isoformat()
        client.post("/api/v1/measurements", json={"temperature_c": value, "time": stamp}, headers=AUTH)

    history = client.get("/api/v1/measurements").json()["readings"]
    assert [r["temperature_c"] for r in history] == [19.0, 20.0, 21.0]
    latest = client.get("/api/v1/measurements/latest").json()["readings"][0]
    assert latest["temperature_c"] == 21.0 and latest["fresh"] is True

    measurements.store.clear()
    stale = (now - timedelta(minutes=40)).isoformat()
    client.post("/api/v1/measurements", json={"temperature_c": 19.0, "time": stale}, headers=AUTH)
    assert client.get("/api/v1/measurements/latest").json()["readings"][0]["fresh"] is False
    assert measurements.fresh_readings() == []


def test_history_can_be_asked_for_one_sensor(client):
    for sensor in ("a", "b"):
        client.post("/api/v1/measurements", json={"sensor_id": sensor, "temperature_c": 20}, headers=AUTH)
    readings = client.get("/api/v1/measurements", params={"sensor_id": "b"}).json()["readings"]
    assert [r["sensor_id"] for r in readings] == ["b"]


def test_fresh_readings_are_what_the_page_gets():
    measurements.store.add(
        {"sensor_id": "door", "label": None, "temperature_c": 22.0, "humidity_percent": None,
         "pressure_hpa": None, "wind_speed_kmh": None,
         "time": datetime.now(timezone.utc), "received_at": "x"}
    )
    (reading,) = measurements.fresh_readings()
    assert reading["temperature_c"] == 22.0 and reading["fresh"]
