"""The broadcast message (2026-12-21, app/hub/broadcast.py).

One message for everybody: a banner for visitors, and, from the hub, a
notice for the operators of other instances. The hub's side of managing it
answers only straight from the home network. What an instance reads from the
hub is treated as untrusted text.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict

import pytest
from fastapi.testclient import TestClient

from app import content, switches
from app.hub import broadcast
from app.config import settings
from app.main import app
from tests.test_admin import CF, W, admin_client

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)


def stamp(hours: float) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


def body(**over: Any) -> Dict[str, Any]:
    out = {"level": "maintenance", "title": "Maintenance tonight", "text": "Expect reduced availability.",
           "visitors": True, "operators": False}
    out.update(over)
    return out


@pytest.fixture(autouse=True)
def _fresh():
    broadcast.reset_cache()
    broadcast.reset_remote()
    yield
    broadcast.reset_cache()
    broadcast.reset_remote()


@pytest.fixture
def hub(monkeypatch):
    monkeypatch.setattr(settings.hub, "enabled", True)


# ---------------------------------------------------------------- the message


def test_a_message_is_checked_and_tidied():
    msg = broadcast.make(body(title="  Hello \n there ", text="a\r\nb", version="1.2"), NOW)
    assert msg["title"] == "Hello there" and msg["text"] == "a b" and msg["version"] == "1.2"
    assert msg["show_from"] == "" and msg["end"] == "" and len(msg["id"]) == 12
    assert broadcast.make(body(text="other"), NOW)["id"] != msg["id"]


@pytest.mark.parametrize("change,fragment", [
    ({"level": "loud"}, "level"),
    ({"title": ""}, "title is needed"),
    ({"title": "x" * 121}, "too long"),
    ({"text": "x" * 601}, "too long"),
    ({"text_de": "x" * 601}, "too long"),
    ({"version": "x" * 41}, "too long"),
    ({"visitors": False, "operators": False}, "who sees it"),
    ({"operators": True}, "Only the hub"),
    ({"link": "http://example.org/x"}, "https"),
    ({"link": "javascript:alert(1)"}, "https"),
    ({"link": "https://example.org/a b"}, "characters"),
    ({"start": "2026-12-22T04:00", "end": "2026-12-22T02:00"}, "after the start"),
    ({"start": "not a time"}, "not a time"),
    ({"title": 5}, "text"),
])
def test_bad_messages_are_refused(change, fragment):
    with pytest.raises(broadcast.BroadcastError) as caught:
        broadcast.make(body(**change), NOW)
    assert fragment in str(caught.value)


def test_markup_is_kept_as_plain_text_and_control_characters_go():
    msg = broadcast.make(body(title="<b>Hi</b>\x00\u202e there"), NOW)
    assert msg["title"].startswith("<b>Hi</b>") and msg["title"].endswith("there")
    assert "\x00" not in msg["title"] and "\u202e" not in msg["title"]


def test_times_without_an_offset_are_the_sites_own(monkeypatch):
    monkeypatch.setattr(settings.location, "timezone", "Europe/Berlin")
    msg = broadcast.make(body(start="2026-12-22T02:00", end="2026-12-22T04:00Z"), NOW)
    assert msg["start"] == "2026-12-22T01:00:00Z"  # CET is UTC+1
    assert msg["end"] == "2026-12-22T04:00:00Z"


def test_the_time_window():
    def at(show_from="", start="", end=""):
        return {"show_from": show_from, "start": start, "end": end}

    assert broadcast.phase(at(), NOW) == "active"
    assert broadcast.phase(at(show_from="2026-12-21T13:00:00Z"), NOW) == "waiting"
    assert broadcast.phase(at(start="2026-12-21T14:00:00Z", end="2026-12-21T16:00:00Z"), NOW) == "planned"
    assert broadcast.phase(at(start="2026-12-21T11:00:00Z", end="2026-12-21T16:00:00Z"), NOW) == "active"
    assert broadcast.phase(at(start="2026-12-21T09:00:00Z", end="2026-12-21T12:00:00Z"), NOW) == "ended"
    assert broadcast.phase(at(show_from="2026-12-21T13:00:00Z", end="2026-12-21T11:00:00Z"), NOW) == "ended"


# ---------------------------------------------------------------- the public endpoint


def test_visitors_see_a_saved_message_until_it_ends_or_is_cleared():
    client = TestClient(app)
    assert client.get("/api/broadcast").json() == {"message": None}
    broadcast.save(body(end=stamp(2), start=stamp(1)))
    got = client.get("/api/broadcast")
    assert got.headers["cache-control"] == "public, max-age=60"
    msg = got.json()["message"]
    assert msg["level"] == "maintenance" and msg["phase"] == "planned" and msg["title"] == "Maintenance tonight"
    assert "operators" not in msg and "version" not in msg and "show_from" not in msg
    broadcast.clear()
    assert client.get("/api/broadcast").json() == {"message": None}


def test_a_message_waiting_for_its_time_or_ended_is_not_shown():
    broadcast.save(body(show_from=stamp(3)))
    assert broadcast.visitor_message() is None
    broadcast.save(body(end=stamp(-1)))
    assert broadcast.visitor_message() is None


def test_an_operator_only_message_is_not_for_visitors(hub):
    broadcast.save(body(visitors=False, operators=True))
    assert broadcast.visitor_message() is None
    assert TestClient(app).get("/api/broadcast").json() == {"message": None}


def test_the_public_banner_endpoint_is_open_with_the_api_switched_off():
    switches.save(public_api=False)
    try:
        assert TestClient(app).get("/api/broadcast").status_code == 200
    finally:
        switches.save(public_api=True)
        switches.reset_cache()


# ---------------------------------------------------------------- the operator endpoint


def test_the_hub_publishes_its_message_to_operators(hub):
    client = TestClient(app)
    assert client.get("/api/v1/broadcast/operators").json() == {"message": None}
    broadcast.save(body(level="critical", title="Critical update", version="2.0.1",
                        link="https://example.org/notes", visitors=False, operators=True))
    msg = client.get("/api/v1/broadcast/operators").json()["message"]
    assert msg["level"] == "critical" and msg["version"] == "2.0.1" and msg["link"] == "https://example.org/notes"


def test_the_operator_endpoint_stays_up_with_the_api_switched_off(hub):
    switches.save(public_api=False)
    try:
        assert TestClient(app).get("/api/v1/broadcast/operators").status_code == 200
        assert TestClient(app).get("/api/v1/fsi").status_code == 404
    finally:
        switches.save(public_api=True)
        switches.reset_cache()


def test_an_instance_has_no_operator_endpoint():
    assert TestClient(app).get("/api/v1/broadcast/operators").status_code == 404


# ---------------------------------------------------------------- an instance reads the hub


def answer(message: Any) -> bytes:
    return json.dumps({"message": message}).encode()


class FakeHub:
    def __init__(self, reply: Any = None) -> None:
        self.reply, self.calls = reply, []

    def __call__(self, url: str, max_bytes: int, accept: str):
        self.calls.append((url, max_bytes, accept))
        if isinstance(self.reply, Exception):
            raise self.reply
        return 200, self.reply, {"content-type": "application/json"}


def test_an_instance_reads_the_hubs_message_and_caches_it(monkeypatch):
    fake = FakeHub(answer({"level": "critical", "title": "Update now", "text": "Security fix.",
                           "version": "2.0.1", "link": "https://example.org/notes", "end": stamp(5)}))
    monkeypatch.setattr(broadcast, "fetch_url", fake)
    found = broadcast.hub_notice(wait=True)
    assert found["level"] == "critical" and found["title"] == "Update now" and found["version"] == "2.0.1"
    assert fake.calls[0][0] == "https://weatherfur.org/api/v1/broadcast/operators"
    assert fake.calls[0][1] == broadcast.MAX_REMOTE_ANSWER
    assert broadcast.hub_notice(wait=True)["title"] == "Update now"
    assert len(fake.calls) == 1  # cached


def test_what_the_hub_sends_is_checked_again(monkeypatch):
    def read(**fields):
        broadcast.reset_remote()
        monkeypatch.setattr(broadcast, "fetch_url", FakeHub(answer({"level": "critical", "text": "ok", **fields})))
        return broadcast.hub_notice(wait=True)

    assert read(title="<script>alert(1)</script>" + "x" * 500) is None  # too long: dropped whole
    assert read(title="Hi", link="javascript:alert(1)") is None  # not an https link: dropped whole
    assert read(title="Hi", link="http://example.org/") is None
    found = read(title="<b>Hi</b>", link="https://example.org/notes")
    assert found["title"] == "<b>Hi</b>"  # plain text: it is inserted as text where shown
    for bad in (b"not json", answer("text"), answer({"level": "loud", "title": "x"}), answer({"level": "info"}),
                answer({"level": "info", "title": "old", "end": stamp(-2)})):
        assert broadcast.clean_remote(bad) is None


def test_a_failed_read_is_retried_after_an_hour_and_the_last_good_one_kept(monkeypatch):
    good = FakeHub(answer({"level": "info", "title": "Hello"}))
    monkeypatch.setattr(broadcast, "fetch_url", good)
    assert broadcast.hub_notice(wait=True)["title"] == "Hello"
    with broadcast._remote_lock:
        broadcast._remote["at"] -= broadcast.HUB_TTL_S + 1
    failing = FakeHub(OSError("down"))
    monkeypatch.setattr(broadcast, "fetch_url", failing)
    assert broadcast.hub_notice(wait=True)["title"] == "Hello"  # kept
    assert len(failing.calls) == 1
    assert broadcast.hub_notice(wait=True)["title"] == "Hello"
    assert len(failing.calls) == 1  # not asked again at once
    with broadcast._remote_lock:
        assert broadcast.HUB_TTL_S - (broadcast.time.time() - broadcast._remote["at"]) <= broadcast.HUB_RETRY_S


def test_a_wrong_content_type_is_refused(monkeypatch):
    monkeypatch.setattr(broadcast, "fetch_url", lambda *a: (200, answer({"level": "info", "title": "x"}), {"content-type": "text/html"}))
    assert broadcast.hub_notice(wait=True) is None


def test_the_hub_does_not_read_itself(hub, monkeypatch):
    fake = FakeHub(answer({"level": "info", "title": "x"}))
    monkeypatch.setattr(broadcast, "fetch_url", fake)
    assert broadcast.hub_notice(wait=True) is None
    assert not fake.calls


def test_the_hubs_message_never_reaches_this_instances_visitors(monkeypatch):
    monkeypatch.setattr(broadcast, "fetch_url", FakeHub(answer({"level": "critical", "title": "Update now"})))
    assert broadcast.hub_notice(wait=True)
    assert TestClient(app).get("/api/broadcast").json() == {"message": None}


# ---------------------------------------------------------------- the admin's side


def test_the_admin_manages_the_message():
    client = admin_client()
    assert client.get("/admin/api/broadcast").json()["message"] is None
    assert client.put("/admin/api/broadcast", json=body()).status_code == 403  # writes need the page's header
    day = (datetime.now(timezone.utc) + timedelta(days=5)).date().isoformat()  # not over yet, whenever this runs
    start, end = f"{day}T02:00", f"{day}T04:00"
    done = client.put("/admin/api/broadcast", json=body(start=start, end=end), headers=W)
    assert done.status_code == 200
    message = done.json()["message"]
    assert message["start_local"] == start and message["end_local"] == end
    assert TestClient(app).get("/api/broadcast").json()["message"]["title"] == "Maintenance tonight"
    assert client.put("/admin/api/broadcast", json=body(title=""), headers=W).status_code == 400
    assert client.put("/admin/api/broadcast", json=body(operators=True), headers=W).status_code == 400  # not a hub
    assert client.delete("/admin/api/broadcast", headers=W).json()["message"] is None
    assert TestClient(app).get("/api/broadcast").json() == {"message": None}


def test_the_admin_needs_the_login():
    assert TestClient(app).get("/admin/api/broadcast").status_code == 401
    assert TestClient(app).put("/admin/api/broadcast", json=body(), headers=W).status_code == 401


PROXIED = [
    CF,
    {"CF-Connecting-IP": "192.168.178.20"},
    {"X-Forwarded-For": "203.0.113.7"},
    {"Forwarded": "for=203.0.113.7"},
]


def _routes():
    return [
        ("GET", "/admin/api/broadcast", None),
        ("PUT", "/admin/api/broadcast", body()),
        ("DELETE", "/admin/api/broadcast", None),
        ("GET", "/admin/api/broadcast/notice", None),
    ]


@pytest.mark.parametrize("headers", PROXIED)
def test_the_admin_side_is_not_there_through_a_proxy(headers):
    client = admin_client()
    for method, path, payload in _routes():
        response = client.request(method, path, json=payload, headers={**W, **headers})
        assert response.status_code == 404, (method, path, headers)
    assert broadcast.get(force=True) is None


def test_on_a_hub_the_admin_side_stays_closed_even_with_lan_only_off(hub, monkeypatch):
    client = admin_client()
    monkeypatch.setattr(settings.admin, "lan_only", False)
    assert client.get("/admin/api/session", headers=CF).status_code == 200
    for method, path, payload in _routes():
        assert client.request(method, path, json=payload, headers={**W, **CF}).status_code == 404, path
        public = TestClient(app, client=("8.8.4.4", 4000))
        public.cookies.update(client.cookies)
        assert public.request(method, path, json=payload, headers=W).status_code == 404, path
    assert broadcast.get(force=True) is None


def test_the_hub_addresses_operators_from_home(hub):
    client = admin_client()
    data = client.get("/admin/api/broadcast").json()
    assert data["hub"] is True and data["timezone"] == settings.location.timezone
    done = client.put("/admin/api/broadcast", headers=W, json=body(
        level="critical", title="Critical update", version="2.0.1", visitors=False, operators=True))
    assert done.status_code == 200 and done.json()["message"]["operators"] is True
    assert client.get("/admin/api/broadcast/notice").json() == {"notice": None}  # the hub shows its own elsewhere
    assert TestClient(app).get("/api/v1/broadcast/operators").json()["message"]["title"] == "Critical update"


def test_an_instances_admin_shows_the_hubs_notice(monkeypatch):
    monkeypatch.setattr(broadcast, "fetch_url", FakeHub(answer({"level": "critical", "title": "Update now", "version": "2.0.1"})))
    broadcast.hub_notice(wait=True)
    client = admin_client()
    notice = client.get("/admin/api/broadcast/notice").json()["notice"]
    assert notice["title"] == "Update now" and notice["level"] == "critical"
