"""A developer asks for an API token (2027-01-02): the form's side. The admin's
side and the token's handing over: tests/test_api_key_decisions.py."""

from __future__ import annotations

import logging
import time

import pytest
from fastapi.testclient import TestClient

from app import content, ratelimit, switches
from app.apikeys import keyrequests
from app.config import settings
from app.main import app
from app.signup import applications
from tests.test_admin import CF, W

ADDRESS = "dev-owner@example.org"


@pytest.fixture
def quick(monkeypatch):
    monkeypatch.setattr(applications, "FORM_MIN_S", 0)


def _body(client, **over):
    body = {
        "ticket": client.get("/api/api-key/ticket").json()["ticket"],
        "name": "Fur Weather Bot", "purpose": "Shows the score in our con's chat bot.",
        "email": ADDRESS, "website": "https://bot.example.org", "agree": True, "lang": "en",
    }
    body.update(over)
    return body


def _send(client, **over):
    return client.post("/api/api-key/request", json=_body(client, **over), headers={**W, **CF})


def test_a_request_waits_and_nothing_is_given(quick):
    client = TestClient(app)
    assert _send(client).status_code == 201
    [row] = content.api_requests("open")
    assert (row["name"], row["status"], row["website"]) == ("Fur Weather Bot", "open", "https://bot.example.org")
    assert content.get_api_request(row["id"])["claim"] == ""
    assert content.token_rows() == []


def test_the_email_is_sealed_and_never_in_the_database_or_the_log(quick, caplog):
    caplog.set_level(logging.DEBUG)
    _send(TestClient(app))
    dump = "\n".join(content._db().iterdump())
    assert ADDRESS not in dump and "dev-owner" not in dump
    assert keyrequests.waiting()[0]["email"] == ADDRESS  # the admin can read it
    assert ADDRESS not in caplog.text


def test_the_form_needs_the_sites_own_header_a_ticket_and_the_tick(quick):
    client = TestClient(app)
    assert client.post("/api/api-key/request", json=_body(client), headers=CF).status_code == 403
    assert _send(client, ticket="forged.ticket").status_code == 400
    assert _send(client, agree=False).status_code == 422
    assert content.api_requests() == []


def test_a_ticket_of_another_form_does_not_work(quick):
    client = TestClient(app)
    other = client.get("/api/applications/ticket").json()["ticket"]
    assert _send(client, ticket=other).status_code == 400


def test_the_form_is_not_sent_faster_than_a_person_could():
    client = TestClient(app)
    assert _send(client).status_code == 400


def test_the_trap_field_catches_a_bot(quick):
    assert _send(TestClient(app), fax="http://spam.example").status_code == 400


@pytest.mark.parametrize("over", [
    {"name": ""}, {"purpose": "  "}, {"email": ""}, {"email": "not-an-address"},
    {"website": "http://plain.example.org"}, {"name": "x" * 90},
])
def test_what_is_wrong_is_said(quick, over):
    assert _send(TestClient(app), **over).status_code == 422


def test_the_website_is_optional(quick):
    assert _send(TestClient(app), website="").status_code == 201


def test_plain_text_only(quick):
    assert _send(TestClient(app), name="Bot\x00\u202e  two\nlines").status_code == 201
    assert content.api_requests()[0]["name"] == "Bot two lines"


def test_a_few_a_day_per_address(quick):
    client = TestClient(app)
    codes = [_send(client, email=f"dev{n}@example.org").status_code for n in range(4)]
    assert codes == [201, 201, 201, 429]


def test_a_cap_on_open_requests(quick, monkeypatch):
    monkeypatch.setattr(keyrequests, "MAX_OPEN", 2)
    monkeypatch.setattr(keyrequests, "PER_DAY", 100)
    keyrequests.per_address.limit = 100
    client = TestClient(app)
    codes = [_send(client, email=f"dev{n}@example.org").status_code for n in range(3)]
    assert codes == [201, 201, 503]


def test_one_request_a_mailbox_and_the_same_answer_again(quick):
    client = TestClient(app)
    assert _send(client).status_code == 201
    assert _send(client).status_code == 201
    assert len(content.api_requests("open")) == 1


def test_open_requests_older_than_60_days_go(quick):
    _send(TestClient(app))
    [row] = content.api_requests()
    assert keyrequests.waiting()
    later = row["created"] + 61 * 86400
    keyrequests.tidy(later)
    assert content.api_requests() == []


def test_a_decided_request_goes_30_days_after_the_decision():
    content.put_api_request({"id": "a1", "created": 1.0, "name": "X", "purpose": "y", "email": "", "owner": "o",
                             "status": "approved", "decided": time.time() - 31 * 86400, "claim": "h"})
    content.put_api_request({"id": "a2", "created": 1.0, "name": "X", "purpose": "y", "email": "", "owner": "p",
                             "status": "approved", "decided": time.time() - 2 * 86400, "claim": "h"})
    keyrequests.tidy(time.time())
    assert [r["id"] for r in content.api_requests()] == ["a2"]


def test_with_the_api_off_there_is_nothing_to_ask_for(quick, monkeypatch):
    client = TestClient(app)
    monkeypatch.setattr(switches, "public_api", lambda: False)
    assert client.get("/api/api-key/ticket").status_code == 404
    assert client.post("/api/api-key/request", json={}, headers={**W, **CF}).status_code == 404
    assert client.get("/api-key").status_code == 404


def test_with_turnstile_a_token_cloudflare_confirms_is_needed(quick, tmp_path, monkeypatch):
    keys = tmp_path / "turnstile.env"
    keys.write_text("TURNSTILE_SITE_KEY=0x4site\nTURNSTILE_SECRET_KEY=0x4secret\n", encoding="utf-8")
    monkeypatch.setenv("EFW_TURNSTILE_ENV", str(keys))

    class Answer:
        def __init__(self, ok):
            self.ok = ok

        def json(self):
            return {"success": self.ok, "action": "add-event"}

    monkeypatch.setattr(applications.requests, "post", lambda url, data=None, timeout=None: Answer(data["response"] == "good"))
    client = TestClient(app)
    assert client.get("/api/api-key/ticket").json()["turnstile"] == "0x4site"
    assert _send(client).status_code == 400
    assert _send(client, turnstile="bad").status_code == 400
    assert _send(client, turnstile="good").status_code == 201
