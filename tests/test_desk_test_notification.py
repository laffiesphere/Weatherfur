"""The desk's test notification (2026-12-13): it goes out the way a warning
with the notify tick does, says it is a test, never shows on the pages, and
is gone after a few minutes. The desk gets a line per channel."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from xml.etree import ElementTree as ET

from fastapi.testclient import TestClient

from app import config, content
from app.desk import furcasters
from app.main import app
from tests.test_admin import W, catalogue, furcaster_client  # noqa: F401

URL = "/furcaster/api/test-notification"
API = "/api/v1/furcaster-warnings?event=test-meet"
RSS = "/api/v1/furcaster-warnings.rss?event=test-meet"


def _send(client, event="test-meet"):
    response = client.post(URL, json={"event": event, "author": "Laffie"}, headers=W)
    assert response.status_code == 201, response.text
    return response.json()


def _states(report):
    return {channel["id"]: channel["state"] for channel in report["channels"]}


def test_it_goes_out_marked_as_a_test_and_the_desk_hears_how(catalogue):  # noqa: F811
    report = _send(furcaster_client())
    assert _states(report) == {"api": "sent", "rss": "sent", "push": "skipped"}
    assert all(channel["why"] for channel in report["channels"]), "every line says why"
    assert report["channels"][0]["url"] == API, "a link on this site, where the desk is"

    feed = TestClient(app).get(API).json()
    assert [w["id"] for w in feed["warnings"]] == [report["id"]] and feed["warnings"][0]["test"] is True
    item = ET.fromstring(TestClient(app).get(RSS).content).find("channel/item")
    assert item.findtext("title") == "Test notification, please ignore"
    assert "Only a test" in item.findtext("description")


def test_it_never_shows_on_the_pages_or_in_the_lists(catalogue):  # noqa: F811
    client = furcaster_client()
    _send(client)
    assert furcasters.public("test-meet") == [], "pages, kiosk and widget read public()"
    assert client.get("/furcaster/api/warnings").json()["warnings"] == []
    assert furcasters.all_warnings() == [], "nor in the admin's list"


def test_it_is_gone_within_minutes(catalogue):  # noqa: F811
    report = _send(furcaster_client())
    end = datetime.fromisoformat(report["end"])
    assert end - datetime.fromisoformat(report["start"]) <= timedelta(minutes=10)
    assert furcasters.notices("test-meet", end + timedelta(seconds=1)) == []
    assert all(row["id"] != report["id"] for row in content.warning_rows()), "dropped, not kept a week"


def test_a_new_test_replaces_the_last_one(catalogue):  # noqa: F811
    client = furcaster_client()
    first = _send(client)
    second = _send(client)
    assert [w["id"] for w in furcasters.notices("test-meet")] == [second["id"]] != [first["id"]]


def test_it_can_be_taken_down_at_once(catalogue):  # noqa: F811
    client = furcaster_client()
    report = _send(client)
    assert client.delete(f"/furcaster/api/warnings/{report['id']}", headers=W).status_code == 200
    assert furcasters.notices("test-meet") == []


def test_real_warnings_stay_as_they_were(catalogue):  # noqa: F811
    client = furcaster_client()
    now = datetime.now(timezone.utc)
    real = client.post("/furcaster/api/warnings", headers=W, json={
        "event": "test-meet", "kind": "heat", "level": "yellow", "title": "Heat at the park",
        "start": now.isoformat(), "end": (now + timedelta(hours=2)).isoformat(), "author": "Laffie", "notify": True,
    }).json()
    _send(client)
    assert [w["id"] for w in furcasters.public("test-meet")] == [real["id"]]
    titles = [i.findtext("title") for i in ET.fromstring(TestClient(app).get(RSS).content).iter("item")]
    assert sorted(titles) == ["Take care: Heat at the park", "Test notification, please ignore"]


def test_without_the_public_api_both_feeds_are_skipped(catalogue, monkeypatch):  # noqa: F811
    monkeypatch.setattr(config.settings.api, "public_api_enabled", False)
    report = _send(furcaster_client())
    assert _states(report) == {"api": "skipped", "rss": "skipped", "push": "skipped"}
    assert "public API is off" in report["channels"][0]["why"]


def test_only_furcasters_send_tests(catalogue):  # noqa: F811
    response = TestClient(app).post(URL, json={"event": "test-meet", "author": "Laffie"}, headers=W)
    assert response.status_code == 401
    assert furcaster_client().post(URL, json={"event": "nowhere", "author": "Laffie"}, headers=W).status_code == 422
