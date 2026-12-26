"""Forecasts in a person's own words (app/forecasts.py): shown with the name,
gone when their day is over, never where the weather law forbids them."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import auth, duties, events, forecasts, furcasters, permissions
from app.config import settings
from app.main import app

W = {"X-FW-Request": "1"}
API = "/furcaster/api/forecasts"


def _day(offset: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=offset)).date().isoformat()


def _event(slug: str, country: str, city: str, lat: float, lon: float, zone: str) -> dict:
    return {"slug": slug, "name": slug, "kind": "convention", "start": f"{_day(3)}T12:00", "end": f"{_day(5)}T18:00",
            "timezone": zone, "location": {"city": city, "latitude": lat, "longitude": lon, "country": country}}


@pytest.fixture
def client(tmp_path, monkeypatch):
    path = tmp_path / "events.json"
    path.write_text(json.dumps({"events": [
        _event("test-con", "DE", "Hamburg", 53.56, 9.98, "Europe/Berlin"),
        _event("tokyo-con", "JP", "Tokyo", 35.68, 139.76, "Asia/Tokyo"),
    ]}), encoding="utf-8")
    monkeypatch.setattr(settings.events, "file", str(path))
    monkeypatch.delenv("EFW_DATA_DIR", raising=False)
    events._loaded.update({"mtime": None, "path": None, "events": []})
    events.clear_cache()
    auth.set_password("furcaster", "paws up 2027!")
    c = TestClient(app)
    assert c.post("/furcaster/api/login", json={"password": "paws up 2027!"}, headers=W).status_code == 200
    yield c
    events._loaded.update({"mtime": None, "path": None, "events": []})
    events.clear_cache()


def _body(**changes) -> dict:
    return {"event": "test-con", "day": "", "title": "Dry, then showers", "text": "A front comes in.",
            "authors": ["Laffie"], **changes}


def test_it_shows_with_the_name_and_picture(client):
    assert client.post(API, json=_body(), headers=W).status_code == 201
    shown = forecasts.public("test-con")
    assert [p["name"] for p in shown[0]["authors"]] == ["Laffie"] and shown[0]["text"] == "A front comes in."
    assert shown[0]["authors"][0]["icon"] and "by" not in shown[0]
    assert forecasts.public("tokyo-con") == []


def test_change_and_delete(client):
    made = client.post(API, json=_body(), headers=W).json()
    assert client.put(f"{API}/{made['id']}", json=_body(title="Dry after all", base=made["updated"]), headers=W).status_code == 200
    assert [f["title"] for f in forecasts.public("test-con")] == ["Dry after all"]
    assert client.delete(f"{API}/{made['id']}", headers=W).status_code == 200
    assert forecasts.public("test-con") == []
    assert client.delete(f"{API}/{made['id']}", headers=W).status_code == 404


def test_it_leaves_when_its_day_is_over(client):
    client.post(API, json=_body(day=_day(3), title="First day"), headers=W)
    client.post(API, json=_body(title="All of it"), headers=W)
    assert [f["title"] for f in forecasts.public("test-con")] == ["All of it", "First day"]
    second = datetime.fromisoformat(f"{_day(4)}T10:00+00:00")
    assert [f["title"] for f in forecasts.public("test-con", second)] == ["All of it"]
    assert forecasts.public("test-con", second + timedelta(days=5)) == []


def test_what_is_refused(client):
    assert client.post(API, json=_body(day=_day(9)), headers=W).status_code == 422
    assert client.post(API, json=_body(day="soon"), headers=W).status_code == 422
    assert client.post(API, json=_body(event="nowhere"), headers=W).status_code == 422
    assert client.post(API, json=_body(text="   "), headers=W).status_code == 422
    assert client.post(API, json=_body(text="x" * 1501), headers=W).status_code == 422
    assert client.post(API, json=_body()).status_code == 403  # not from the site's own page
    assert TestClient(app).post(API, json=_body(), headers=W).status_code == 401
    assert TestClient(app).get(API).status_code == 401


def test_the_weather_law_is_respected(client, monkeypatch):
    refused = client.post(API, json=_body(event="tokyo-con"), headers=W)
    assert refused.status_code == 422 and "Japan" in refused.json()["detail"]
    about = client.get(API).json()["events"]
    assert about["tokyo-con"]["allowed"] is False and about["test-con"]["allowed"] is True
    assert about["test-con"]["days"] == [d["date"].isoformat() for d in events.get("test-con").days()]
    # One already stored, before the country was known, stays off the page.
    forecasts.content.put_forecast(dict(_body(event="tokyo-con"), id="fcold", updated=_day(0)))
    assert forecasts.public("tokyo-con") == []


def test_a_login_for_one_con_keeps_to_it(client, monkeypatch):
    made = client.post(API, json=_body(), headers=W).json()
    monkeypatch.setattr(furcasters, "allowed_events", lambda request, key="": ["tokyo-con"])
    assert client.post(API, json=_body(), headers=W).status_code == 403
    assert client.put(f"{API}/{made['id']}", json=_body(), headers=W).status_code == 403
    assert client.delete(f"{API}/{made['id']}", headers=W).status_code == 403
    assert client.get(API).json()["forecasts"] == []


def test_the_event_page_gets_it(client, monkeypatch):
    client.post(API, json=_body(), headers=W)
    monkeypatch.setattr(events, "page_summary", lambda *a, **k: {"event": {"status": "locked"}})
    page = client.get("/api/summary", params={"event": "test-con"}).json()
    assert page["furcaster_forecasts"][0]["authors"][0]["name"] == "Laffie" and page["furcaster_duties"] == []


def test_several_work_on_a_draft_and_sign_it(client):
    made = client.post(API, json=_body(draft=True), headers=W).json()
    assert forecasts.public("test-con") == [] and client.get(API).json()["forecasts"][0]["draft"] is True
    both = _body(authors=["Laffie", " Night  paw ", "Laffie"], text="Two of us.", base=made["updated"])
    done = client.put(f"{API}/{made['id']}", json=both, headers=W)
    assert done.status_code == 200
    shown = forecasts.public("test-con")[0]
    assert [p["name"] for p in shown["authors"]] == ["Laffie", "Night paw"] and shown["authors"][1]["icon"] is None
    # A save that began from the version before is refused, and changes nothing.
    late = client.put(f"{API}/{made['id']}", json=_body(text="Old", base=made["updated"]), headers=W)
    assert late.status_code == 409 and forecasts.public("test-con")[0]["text"] == "Two of us."
    assert client.post(API, json=_body(authors=[]), headers=W).status_code == 422


def test_one_from_before_there_were_several_authors(client):
    old = {"id": "fc1", "event": "test-con", "day": "", "title": "Old", "text": "x", "author": "Laffie", "updated": _day(0)}
    forecasts.content.put_forecast(old)
    assert forecasts.public("test-con")[0]["authors"][0]["name"] == "Laffie"


# ---------------------------------------------------------------- who is there (app/duties.py)

DUTIES = "/furcaster/api/duties"


def _duty(**changes) -> dict:
    return {"event": "tokyo-con", "who": ["Laffie", "Nightpaw"], "start": f"{_day(3)}T12:00",
            "end": f"{_day(3)}T18:00", "place": "Info desk", **changes}


def test_who_is_there_and_who_comes_next(client):
    made = client.post(DUTIES, json=_duty(), headers=W)
    assert made.status_code == 201, made.text
    shown = duties.public("tokyo-con")
    # Its own clock: noon in Tokyo is 03:00 UTC.
    assert shown[0]["start"] == f"{_day(3)}T12:00:00+09:00" and shown[0]["active"] is False
    assert [p["name"] for p in shown[0]["who"]] == ["Laffie", "Nightpaw"] and shown[0]["who"][0]["icon"]
    assert duties.public("tokyo-con", datetime.fromisoformat(f"{_day(3)}T04:00+00:00"))[0]["active"] is True
    assert duties.public("tokyo-con", datetime.fromisoformat(f"{_day(3)}T09:00+00:00")) == []
    path = f"{DUTIES}/{made.json()['id']}"
    assert client.put(path, json=_duty(who=["Nightpaw"]), headers=W).status_code == 200
    assert client.get(DUTIES).json()["duties"][0]["start_there"] == f"{_day(3)}T12:00"
    assert client.delete(path, headers=W).status_code == 200 and duties.public("tokyo-con") == []


def test_assignments_are_checked(client, monkeypatch):
    for bad in (_duty(end=f"{_day(3)}T11:00"), _duty(start=f"{_day(-9)}T10:00"), _duty(who=[" "]),
                _duty(event="nowhere"), _duty(start=f"{_day(3)}T12:00Z")):
        assert client.post(DUTIES, json=bad, headers=W).status_code == 422, bad
    assert TestClient(app).post(DUTIES, json=_duty(), headers=W).status_code == 401
    monkeypatch.setattr(permissions, "PASSWORD_MAY", frozenset({"forecasts"}))
    assert client.post(DUTIES, json=_duty(), headers=W).status_code == 403
