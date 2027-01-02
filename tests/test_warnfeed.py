"""Furcaster warnings sent out as notifications (2026-12-04): the API and its
RSS feed carry the ticked ones, and only while they stand."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from xml.etree import ElementTree as ET

from fastapi.testclient import TestClient

from app import content
from app.desk import furcasters
from app.main import app
from tests.test_admin import W, _warning, catalogue, furcaster_client  # noqa: F401

API = "/api/v1/furcaster-warnings?event=test-meet"
RSS = "/api/v1/furcaster-warnings.rss?event=test-meet"


def _post(client, **changes):
    response = client.post("/furcaster/api/warnings", json=_warning(**changes), headers=W)
    assert response.status_code == 201, response.text
    return response.json()


def _items():
    response = TestClient(app).get(RSS)
    assert response.status_code == 200 and response.headers["content-type"].startswith("application/rss+xml")
    return ET.fromstring(response.content).findall("channel/item")


def test_only_ticked_warnings_go_out(catalogue):  # noqa: F811
    client = furcaster_client()
    sent = _post(client, notify=True)
    _post(client, title="Only for the pages")
    payload = TestClient(app).get(API).json()
    assert [w["id"] for w in payload["warnings"]] == [sent["id"]] and payload["count"] == 1
    assert payload["event"]["page"].endswith("/e/test-meet")
    assert len(_items()) == 1
    assert len(furcasters.public("test-meet")) == 2


def test_a_change_keeps_the_choice_and_is_a_new_item(catalogue):  # noqa: F811
    client = furcaster_client()
    warning = _post(client, notify=True)
    before = _items()[0].findtext("guid")
    # As the desk's "+1 h" sends it: without the tick.
    assert client.put(f"/furcaster/api/warnings/{warning['id']}", json=_warning(), headers=W).status_code == 200
    assert _items()[0].findtext("guid") != before
    client.put(f"/furcaster/api/warnings/{warning['id']}", json=_warning(notify=False), headers=W)
    assert _items() == []


def test_one_ended_is_gone_even_before_it_began(catalogue):  # noqa: F811
    client = furcaster_client()
    start = datetime.now(timezone.utc) + timedelta(hours=2)
    for times in ({}, {"start": start.isoformat(), "end": (start + timedelta(hours=1)).isoformat()}):
        warning = _post(client, notify=True, **times)
        assert len(_items()) == 1
        client.post(f"/furcaster/api/warnings/{warning['id']}/end", headers=W)
        assert _items() == [] and furcasters.public("test-meet") == []


def test_a_pre_warning_is_announced_again_when_it_begins(catalogue, monkeypatch):  # noqa: F811
    start = datetime.now(timezone.utc) + timedelta(hours=2)
    _post(furcaster_client(), notify=True, start=start.isoformat(), end=(start + timedelta(hours=1)).isoformat())
    before = _items()[0]
    assert before.findtext("title") == "Advance advisory: Storm over the park"
    real = furcasters.notices
    monkeypatch.setattr(furcasters, "notices", lambda slug: real(slug, start + timedelta(minutes=1)))
    begun = _items()[0]
    assert begun.findtext("title") == "Act now: Storm over the park" and begun.findtext("guid") != before.findtext("guid")


def test_what_people_write_cannot_break_the_feed(catalogue):  # noqa: F811
    _post(furcaster_client(), notify=True, title="Wind > 60 & rain", text="<script>x</script>\x0b\nInside 🐾")
    item = _items()[0]
    assert item.findtext("title") == "Act now: Wind > 60 & rain"
    text = item.findtext("description")
    assert "<script>" not in text and "&lt;script&gt;x&lt;/script&gt;<br>Inside 🐾" in text


def test_a_failure_is_not_an_all_clear(catalogue, monkeypatch):  # noqa: F811
    def broken():
        raise content.ContentError("locked")

    monkeypatch.setattr(content, "warning_rows", broken)
    client = TestClient(app)
    assert client.get(API).status_code == 503 and client.get(RSS).status_code == 503
    assert client.get("/api/v1/furcaster-warnings").status_code == 422
    assert client.get("/api/v1/furcaster-warnings?event=no-such").status_code == 404
