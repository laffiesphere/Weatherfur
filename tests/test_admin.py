"""The admin, the furcasters and their logins (phase 2, 2026-11-21).

/admin only answers on the home network; passwords are scrypt hashes;
sessions are signed cookies that die with a new password; every write needs
the site's own header. The furcasters post warnings that show wherever their
event's weather does, marked as theirs.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import auth, content
from app.cons import events
from app.desk import furcasters
from app.config import settings
from app.main import app

W = {"X-FW-Request": "1"}
CF = {"CF-Connecting-IP": "203.0.113.7", "CF-Ray": "abc"}


def _day(offset: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=offset)).date().isoformat()


@pytest.fixture
def catalogue(tmp_path, monkeypatch):
    """A small events.json of the test's own, which the admin writes to."""
    path = tmp_path / "events.json"
    path.write_text(json.dumps({"_readme": ["kept"], "events": [{
        "slug": "test-meet", "name": "Test Meet", "kind": "meet",
        "start": f"{_day(1)}T12:00", "end": f"{_day(1)}T18:00", "timezone": "Europe/Berlin",
        "location": {"city": "Hamburg", "latitude": 53.56, "longitude": 9.98},
        "links": [{"label": "Chat", "url": "https://example.org/chat"}],
    }]}), encoding="utf-8")
    monkeypatch.setattr(settings.events, "file", str(path))
    monkeypatch.delenv("EFW_DATA_DIR", raising=False)
    events._loaded.update({"mtime": None, "path": None, "events": []})
    events.clear_cache()
    yield path
    events._loaded.update({"mtime": None, "path": None, "events": []})
    events.clear_cache()


def admin_client() -> TestClient:
    client = TestClient(app)
    auth.set_password("admin", "correct horse battery")
    response = client.post("/admin/api/login", json={"password": "correct horse battery"}, headers=W)
    assert response.status_code == 200, response.text
    return client


# ---------------------------------------------------------------- passwords


def test_a_password_is_kept_as_a_hash_only(tmp_path):
    auth.set_password("furcaster", "fluffy tail 2027")
    stored = json.loads(auth.path().read_text())
    assert "fluffy tail 2027" not in auth.path().read_text()
    assert stored["furcaster"]["hash"].startswith("scrypt$")
    assert auth.check_password("furcaster", "fluffy tail 2027")
    assert not auth.check_password("furcaster", "fluffy tail 2028")
    assert not auth.check_password("admin", "fluffy tail 2027")  # no admin password at all


def test_short_passwords_are_refused():
    with pytest.raises(ValueError):
        auth.set_password("admin", "short")


def test_a_session_dies_with_a_new_password_and_with_time():
    auth.set_password("furcaster", "first password!")
    token, lasts = auth.issue("furcaster")
    assert auth.session_role(token) == "furcaster"
    assert auth.session_role(token, now=datetime.now().timestamp() + lasts + 1) is None
    assert auth.session_role(token[:-2] + "xx") is None  # signature broken
    auth.set_password("furcaster", "second password!")
    assert auth.session_role(token) is None


# ---------------------------------------------------------------- reachability


def test_the_admin_is_not_there_through_the_tunnel(catalogue):
    client = TestClient(app)
    assert client.get("/admin").status_code == 200
    assert client.get("/admin", headers=CF).status_code == 404
    assert client.get("/admin/admin-core.js").status_code == 200
    assert client.get("/admin/admin-core.js", headers=CF).status_code == 404
    assert client.get("/admin/api/session", headers=CF).status_code == 404
    assert client.get("/admin/api/session", headers={"X-Forwarded-For": "203.0.113.7"}).status_code == 404
    # Its files are not in static/, so the catch-all cannot serve them either.
    assert client.get("/admin.html").status_code == 404
    assert client.get("/admin-core.js").status_code == 404


def test_the_furcasters_page_is_there_from_anywhere():
    client = TestClient(app)
    assert client.get("/furcaster", headers=CF).status_code == 200
    assert client.get("/furcaster/api/session", headers=CF).json()["password_set"] is False


# ---------------------------------------------------------------- logging in


def test_the_first_admin_password_is_set_from_home_only(catalogue):
    client = TestClient(app)
    assert client.get("/admin/api/session").json()["can_setup"] is True
    # Not without the site's own header.
    assert client.post("/admin/api/setup", json={"password": "a long password"}).status_code == 403
    response = client.post("/admin/api/setup", json={"password": "a long password"}, headers=W)
    assert response.status_code == 200
    assert client.get("/admin/api/session").json()["role"] == "admin"
    again = client.post("/admin/api/setup", json={"password": "another long one"}, headers=W)
    assert again.status_code == 409


def test_wrong_passwords_are_counted_and_stopped(catalogue):
    auth.set_password("admin", "the real password")
    client = TestClient(app)
    for _ in range(8):
        assert client.post("/admin/api/login", json={"password": "guess"}, headers=W).status_code == 401
    assert client.post("/admin/api/login", json={"password": "the real password"}, headers=W).status_code == 429


def test_without_a_session_there_is_nothing(catalogue):
    client = TestClient(app)
    assert client.get("/admin/api/events").status_code == 401
    assert client.get("/admin/api/health").status_code == 401


def test_a_write_needs_the_sites_own_header(catalogue):
    client = admin_client()
    entry = {"slug": "test-meet", "name": "Renamed", "kind": "meet", "start": _day(1), "end": _day(1),
             "location": {"latitude": 53.5, "longitude": 10.0}}
    assert client.put("/admin/api/events/test-meet", json=entry).status_code == 403
    foreign = {**W, "Origin": "https://evil.example"}
    assert client.put("/admin/api/events/test-meet", json=entry, headers=foreign).status_code == 403


# ---------------------------------------------------------------- events


def test_the_admin_saves_an_event_and_keeps_what_it_does_not_edit(catalogue):
    client = admin_client()
    listed = client.get("/admin/api/events").json()
    assert listed["storage"]["writable"] is True
    assert listed["storage"]["in_database"] is False  # until the first save
    raw = listed["events"][0]
    assert listed["checked"]["test-meet"]["ok"] is True
    raw["name"] = "Test Meet, renamed"
    response = client.put("/admin/api/events/test-meet", json=raw, headers=W)
    assert response.status_code == 200, response.text
    saved = json.loads(catalogue.read_text())
    assert saved["_readme"] == ["kept"]
    assert saved["events"][0]["name"] == "Test Meet, renamed"
    assert saved["events"][0]["links"][0]["url"] == "https://example.org/chat"
    assert list((catalogue.parent / "backups").glob("events-*.json"))
    assert events.get("test-meet").name == "Test Meet, renamed"  # the site reads it at once
    # The first save moved the events into the database; the file is a copy.
    assert content.events_owned()
    assert client.get("/admin/api/events").json()["storage"]["in_database"] is True
    history = client.get("/admin/api/events/test-meet/history").json()["versions"]
    assert history and history[0]["entry"]["name"] == "Test Meet"


def test_a_broken_event_is_not_saved(catalogue):
    client = admin_client()
    before = catalogue.read_text()
    bad = {"slug": "bad-one", "name": "Bad", "kind": "meet", "start": _day(3), "end": _day(2),
           "location": {"latitude": 50, "longitude": 10}}
    response = client.put("/admin/api/events/bad-one", json=bad, headers=W)
    assert response.status_code == 422 and "not after start" in response.json()["detail"]
    chain = {"slug": "bad-two", "name": "Bad", "kind": "meet", "start": _day(3),
             "location": {"latitude": 50, "longitude": 10}, "sources": {"forecast": ["no_such_model"]}}
    assert client.put("/admin/api/events/bad-two", json=chain, headers=W).status_code == 422
    assert catalogue.read_text() == before


def test_events_are_added_and_deleted(catalogue):
    client = admin_client()
    new = {"slug": "new-walk", "name": "New Walk", "kind": "furwalk", "tier": "event",
           "start": f"{_day(5)}T14:00", "end": f"{_day(5)}T17:00", "timezone": "Europe/Berlin",
           "location": {"city": "Kiel", "latitude": 54.32, "longitude": 10.13},
           "sources": {"forecast": [{"model": "icon_d2", "until_h": 45}, "ecmwf_ifs"], "probability": ["ecmwf_ens"]}}
    assert client.put("/admin/api/events/new-walk", json=new, headers=W).status_code == 200
    assert events.get("new-walk").sources is not None
    assert client.delete("/admin/api/events/new-walk", headers=W).status_code == 200
    assert events.get("new-walk") is None
    assert client.delete("/admin/api/events/new-walk", headers=W).status_code == 404


def test_models_say_whether_they_cover_a_place(catalogue):
    client = admin_client()
    hamburg = {m["id"]: m for m in client.get("/admin/api/models", params={"lat": 53.56, "lon": 9.98}).json()["models"]}
    assert hamburg["icon_d2"]["covers"] is True
    assert hamburg["mosmix"]["covers"] is True and hamburg["mosmix"]["station"]["id"]
    lisbon = {m["id"]: m for m in client.get("/admin/api/models", params={"lat": 38.7, "lon": -9.14}).json()["models"]}
    assert lisbon["icon_d2"]["covers"] is False and lisbon["icon_d2"]["why"]
    assert lisbon["ecmwf_ifs"]["covers"] is True


def test_health_counts_the_open_meteo_calls(catalogue):
    from app.providers import openmeteo

    client = admin_client()
    openmeteo._count_call()
    openmeteo._count_call()
    om = client.get("/admin/api/health").json()["openmeteo"]
    assert om["day"] >= 2 and om["hour"] >= 2 and om["month"] >= 2
    assert om["limits"]["day"] == 10_000
    assert len(om["days"]) == 30 and len(om["hours_today"]) == 24


# ---------------------------------------------------------------- furcasters


def furcaster_client() -> TestClient:
    client = TestClient(app)
    auth.set_password("furcaster", "paws up 2027!")
    response = client.post("/furcaster/api/login", json={"password": "paws up 2027!"}, headers={**W, **CF})
    assert response.status_code == 200, response.text
    return client


def _warning(**changes):
    now = datetime.now(timezone.utc)
    body = {"event": "test-meet", "kind": "thunderstorm", "level": "warning", "title": "Storm over the park",
            "text": "Suits inside by 15:00.", "start": now.isoformat(), "end": (now + timedelta(hours=3)).isoformat(),
            "author": "Laffie"}
    body.update(changes)
    return body


def test_a_furcaster_posts_from_anywhere_and_it_shows(catalogue):
    client = furcaster_client()
    response = client.post("/furcaster/api/warnings", json=_warning(), headers={**W, **CF})
    assert response.status_code == 201, response.text
    shown = furcasters.public("test-meet")
    assert len(shown) == 1 and shown[0]["author"] == "Laffie" and shown[0]["source"] == "furcaster"
    assert shown[0]["active"] is True and shown[0]["color"]
    # With their picture, and their place on the furcasters' page.
    assert client.get(shown[0]["author_icon"]).status_code == 200
    assert shown[0]["author_page"] == "/furcasters#laffie" and client.get("/furcasters").status_code == 200
    # Not for another event, and gone once it is over.
    assert furcasters.public("other-event") == []
    furcasters.end_now(shown[0]["id"])
    assert furcasters.public("test-meet") == []


def test_furcaster_warnings_are_checked(catalogue):
    client = furcaster_client()
    now = datetime.now(timezone.utc)
    for bad in (
        _warning(event="no-such-event"),
        _warning(kind="meteor"),
        _warning(end=(now - timedelta(hours=1)).isoformat()),
        _warning(end=(now + timedelta(days=5)).isoformat()),
        # A pre-warning is at most six hours ahead.
        _warning(start=(now + timedelta(hours=7)).isoformat(), end=(now + timedelta(hours=8)).isoformat()),
        _warning(title=""),
    ):
        assert client.post("/furcaster/api/warnings", json=bad, headers=W).status_code == 422, bad


def test_without_the_password_nobody_posts(catalogue):
    client = TestClient(app)
    assert client.post("/furcaster/api/login", json={"password": "x"}, headers=W).status_code == 503
    auth.set_password("furcaster", "paws up 2027!")
    assert client.post("/furcaster/api/login", json={"password": "wrong"}, headers=W).status_code == 401
    assert client.post("/furcaster/api/warnings", json=_warning(), headers=W).status_code == 401
    # The admin's cookie is no furcaster's cookie.
    admin = admin_client()
    assert admin.post("/furcaster/api/warnings", json=_warning(), headers=W).status_code == 401


def test_the_admin_closes_the_furcasters_page_and_ends_warnings(catalogue):
    poster = furcaster_client()
    made = poster.post("/furcaster/api/warnings", json=_warning(), headers=W).json()
    admin = admin_client()
    assert admin.get("/admin/api/furcasters").json()["warnings"][0]["id"] == made["id"]
    assert admin.post(f"/admin/api/furcasters/warnings/{made['id']}/end", headers=W).status_code == 200
    assert furcasters.public("test-meet") == []
    assert admin.post("/admin/api/password", json={"role": "furcaster", "password": ""}, headers=W).status_code == 200
    assert poster.get("/furcaster/api/warnings").status_code == 401


# ---------------------------------------------------------------- one login for both


def test_the_admin_login_opens_the_desk_too(catalogue):
    client = admin_client()
    assert client.get("/furcaster/api/session").json()["role"] is None
    assert client.post("/admin/api/desk", headers=W).status_code == 200
    session = client.get("/furcaster/api/session").json()
    assert session["role"] == "furcaster" and session["via"] == "admin" and session["events"] is None
    assert {"cards_all", "card_facts", "advisories", "forecasts", "models"} <= set(session["can"])
    assert client.get("/furcaster/api/cards").json()["may_add"] is True
    # Out of the admin is out of both.
    client.post("/admin/api/logout", headers=W)
    assert client.get("/furcaster/api/session").json()["role"] is None
    assert client.post("/admin/api/desk", headers=W).status_code == 401


def test_a_desk_login_opens_no_admin(catalogue):
    auth.set_password("admin", "correct horse battery")
    auth.set_password("furcaster", "fluffy tail 2027")
    client = TestClient(app)
    assert client.post("/furcaster/api/login", json={"password": "fluffy tail 2027"}, headers=W).status_code == 200
    desk = client.cookies.get("fw_furcaster")
    assert client.post("/admin/api/desk", headers=W).status_code == 401
    # Neither a desk session nor one that came from the admin is good as the admin's.
    made, _lasts = auth.desk_from_admin(auth.issue("admin")[0])
    for token in (desk, made):
        assert auth.desk_from_admin(token) is None
        other = TestClient(app, cookies={"fw_admin": token})
        assert other.get("/admin/api/furcasters").status_code == 401
        assert other.post("/admin/api/desk", headers=W).status_code == 401


def test_the_desk_from_the_admin_needs_the_admins_own_checks(catalogue):
    client = admin_client()
    assert client.post("/admin/api/desk", headers={**W, **CF}).status_code == 404  # not from outside
    assert client.post("/admin/api/desk").status_code == 403  # not from another site's page
    assert client.get("/furcaster/api/session").json()["admin_near"] is True
    assert client.get("/furcaster/api/session", headers=CF).json()["admin_near"] is False


def test_the_desk_from_the_admin_ends_with_the_admin_session():
    auth.set_password("admin", "correct horse battery")
    now = datetime.now().timestamp()
    admin, lasts = auth.issue("admin", now=now)
    desk, left = auth.desk_from_admin(admin, now=now + 600)
    assert abs(left - (lasts - 600)) <= 1  # not a new stretch of time
    assert auth.session_role(desk, now=now + lasts - 5) == "furcaster"
    assert auth.session_role(desk, now=now + lasts + 5) is None
    auth.set_password("admin", "another horse battery")
    assert auth.session_role(desk) is None
