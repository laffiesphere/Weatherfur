"""An admin decides on a token request, and the developer fetches the token
(2027-01-02). The form's side: tests/test_api_key_requests.py."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from app import content, main, switches
from app.apikeys import keyrequests, tokens
from app.config import settings
from app.main import app
from app.signup import letters, mail
from tests.test_admin import CF, W, admin_client
from tests.test_api_key_requests import ADDRESS, _send, quick  # noqa: F401  (a fixture)
from tests.test_applications import MAIL, _words

BASE = "/admin/api/api-access"


@pytest.fixture
def post(monkeypatch):
    out = []
    monkeypatch.setattr(settings.site, "public_url", "https://weatherfur.org")
    monkeypatch.setattr(mail, "run_now", True)
    monkeypatch.setattr(mail, "deliver", out.append)
    mail.use(MAIL)
    return out


def _asked(**over):
    assert _send(TestClient(app), **over).status_code == 201
    return content.api_requests("open")[-1]["id"]


def _claim(request_id, key, path="claim"):
    return TestClient(app).post(f"/api/api-key/{path}", json={"id": request_id, "key": key}, headers={**W, **CF})


def _split(link):
    return link.split("#", 1)[1].split(".", 1)


# ---------------------------------------------------------------- the admin


@pytest.mark.parametrize("path", ["approve", "decline"])
def test_strangers_cannot_decide(quick, path):
    request_id = _asked()
    client = TestClient(app)
    assert client.post(f"{BASE}/requests/{request_id}/{path}", json={}, headers=W).status_code == 401
    assert client.post(f"{BASE}/requests/{request_id}/{path}", json={}, headers={**W, **CF}).status_code == 404
    assert content.get_api_request(request_id)["status"] == "open"


def test_the_admin_sees_the_request_with_the_address(quick):
    _asked()
    [row] = admin_client().get(BASE).json()["requests"]
    assert (row["name"], row["email"], row["status"], row["website"]) == (
        "Fur Weather Bot", ADDRESS, "open", "https://bot.example.org")


def test_without_mail_the_admin_gets_the_link_to_pass_on(quick):
    request_id = _asked()
    done = admin_client().post(f"{BASE}/requests/{request_id}/approve", json={}, headers=W).json()
    assert "/api-key#" in done["link"]
    assert _split(done["link"])[0] == request_id
    assert done["requests"][0]["status"] == "approved"


def test_with_mail_the_developer_gets_the_link_and_the_admin_does_not(quick, post):
    request_id = _asked()
    done = admin_client().post(f"{BASE}/requests/{request_id}/approve", json={}, headers={**W}).json()
    assert done["link"] is None and len(post) == 1
    message = post[0]
    assert message["To"] == ADDRESS and "Your API token" in message["Subject"]
    assert f"https://weatherfur.org/api-key#{request_id}." in _words(message)


def test_a_new_link_stops_the_old_one(quick):
    request_id = _asked()
    admin = admin_client()
    first = _split(admin.post(f"{BASE}/requests/{request_id}/approve", json={}, headers=W).json()["link"])
    second = _split(admin.post(f"{BASE}/requests/{request_id}/approve", json={}, headers=W).json()["link"])
    assert _claim(*first).status_code == 404
    assert _claim(*second).status_code == 200


def test_declining_sends_a_short_no_and_forgets_the_address(quick, post):
    request_id = _asked()
    answer = admin_client().post(f"{BASE}/requests/{request_id}/decline", json={"note": "Not this time."}, headers=W)
    assert answer.status_code == 200 and answer.json()["requests"] == []
    assert content.api_requests() == []
    [message] = post
    assert "Not this time." in _words(message) and "host an instance" in _words(message)


def test_a_decided_request_cannot_be_declined_again(quick):
    request_id = _asked()
    admin = admin_client()
    admin.post(f"{BASE}/requests/{request_id}/decline", json={}, headers=W)
    assert admin.post(f"{BASE}/requests/{request_id}/decline", json={}, headers=W).status_code == 404


def test_the_letters_carry_no_text_of_the_applicant_but_a_plain_name(quick, post):
    for name in ("Win at evil.example", "Call 0900123456"):
        request_id = _asked(name=name, email=f"{len(post)}x@example.org", purpose="buy now from evil.example")
        admin = admin_client()
        admin.post(f"{BASE}/requests/{request_id}/approve", json={}, headers=W)
        said = _words(post[-1]) + post[-1]["Subject"]
        assert name not in said and "evil" not in said and "buy now" not in said
    assert letters.safe_name("Fur Weather Bot") == "Fur Weather Bot"


# ---------------------------------------------------------------- the developer


def test_the_token_is_made_when_the_button_is_pressed_not_when_the_link_is_opened(quick):
    request_id = _asked()
    key = _split(admin_client().post(f"{BASE}/requests/{request_id}/approve", json={}, headers=W).json()["link"])[1]
    # A scanner opening the link, or the page asking whose it is: nothing is used up.
    for _ in range(3):
        assert _claim(request_id, key, "peek").json() == {"name": "Fur Weather Bot"}
    assert content.token_rows() == []
    got = _claim(request_id, key)
    assert got.status_code == 200 and got.headers["cache-control"] == "no-store"
    token = got.json()["token"]
    assert tokens.find(token).name == "Fur Weather Bot" and tokens.find(token).limit == settings.api.token_daily_limit
    # Once only, and nothing of the request is left.
    assert _claim(request_id, key).status_code == 404
    assert content.api_requests() == []


def test_the_address_moves_to_the_token_still_sealed(quick):
    request_id = _asked()
    key = _split(admin_client().post(f"{BASE}/requests/{request_id}/approve", json={}, headers=W).json()["link"])[1]
    token = _claim(request_id, key).json()["token"]
    dump = "\n".join(content._db().iterdump())
    assert ADDRESS not in dump and token not in dump and key not in dump
    [row] = content.token_rows()
    assert tokens.owner_contact(row) == ADDRESS
    assert admin_client().get(BASE).json()["tokens"][0]["contact"] == ADDRESS


def test_the_new_token_works_in_the_api(quick, monkeypatch):
    monkeypatch.setattr(main.daily_limiter, "limit", 2)
    request_id = _asked()
    key = _split(admin_client().post(f"{BASE}/requests/{request_id}/approve", json={}, headers=W).json()["link"])[1]
    token = _claim(request_id, key).json()["token"]
    codes = [TestClient(app).get("/api/v1/scale", headers={"Authorization": f"Bearer {token}"}).status_code for _ in range(3)]
    assert codes == [200, 200, 200]


@pytest.mark.parametrize("what", ["wrong key", "not approved", "no such request"])
def test_a_link_that_does_not_fit_gets_one_answer(quick, what):
    request_id = _asked()
    if what == "wrong key":
        key = _split(admin_client().post(f"{BASE}/requests/{request_id}/approve", json={}, headers=W).json()["link"])[1]
        assert _claim(request_id, key + "x").status_code == 404
    elif what == "not approved":
        assert _claim(request_id, "anything").status_code == 404
    else:
        assert _claim("nope", "anything").status_code == 404


def test_the_link_runs_out_30_days_after_the_approval(quick):
    request_id = _asked()
    key = _split(admin_client().post(f"{BASE}/requests/{request_id}/approve", json={}, headers=W).json()["link"])[1]
    content.update_api_request(request_id, decided=time.time() - 31 * 86400)
    assert _claim(request_id, key).status_code == 404


def test_guessing_keys_is_held(quick, monkeypatch):
    request_id = _asked()
    keyrequests.per_claim.limit = 3
    codes = [_claim(request_id, f"guess{n}").status_code for n in range(5)]
    assert codes == [404, 404, 404, 429, 429]


def test_the_claim_needs_the_sites_own_header_and_the_api_on(quick, monkeypatch):
    request_id = _asked()
    key = _split(admin_client().post(f"{BASE}/requests/{request_id}/approve", json={}, headers=W).json()["link"])[1]
    client = TestClient(app)
    assert client.post("/api/api-key/claim", json={"id": request_id, "key": key}, headers=CF).status_code == 403
    monkeypatch.setattr(switches, "public_api", lambda: False)
    assert _claim(request_id, key).status_code == 404
