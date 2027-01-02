"""API tokens (2027-01-02, ADR 0004): a higher limit for an approved developer."""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

from app import logbuffer, main
from app.apikeys import tokens, usage
from app.config import settings
from app.main import app

SCALE = "/api/v1/scale"
EMAIL = "dev-owner@example.org"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main.daily_limiter, "limit", 2)
    monkeypatch.setattr(settings.api, "token_daily_limit", 5)
    return TestClient(app)


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _codes(client, token, n):
    return [client.get(SCALE, headers=_auth(token)).status_code for _ in range(n)]


def test_a_token_gets_its_own_bigger_limit(client):
    _, token = tokens.create("Bot", contact=EMAIL)
    assert _codes(client, token, 6) == [200] * 5 + [429]
    refused = client.get(SCALE, headers=_auth(token))
    assert refused.headers["x-ratelimit-limit-day"] == "5"
    assert "for this token" in refused.json()["detail"]


def test_request_1001_with_a_token_gets_429(client, monkeypatch):
    monkeypatch.setattr(settings.api, "token_daily_limit", 1000)
    monkeypatch.setattr(main.limiter, "limit", 5000)
    _, token = tokens.create("Big")
    for _ in range(1000):
        assert usage.usage.hit(tokens.find(token).id, 1000)[0]
    assert client.get(SCALE, headers=_auth(token)).status_code == 429


def test_the_token_is_not_counted_against_the_address(client):
    _, token = tokens.create("Bot")
    _codes(client, token, 3)
    # The address still has its own two requests a day.
    assert [client.get(SCALE).status_code for _ in range(3)] == [200, 200, 429]


def test_the_minute_limit_is_for_the_token_then(client, monkeypatch):
    monkeypatch.setattr(main.limiter, "limit", 2)
    _, one = tokens.create("One")
    _, two = tokens.create("Two")
    assert _codes(client, one, 3) == [200, 200, 429]
    assert _codes(client, two, 1) == [200]
    assert client.get(SCALE).status_code == 200  # the address has its own minute


def test_a_limit_of_its_own_wins_over_the_default(client):
    token_id, token = tokens.create("Small", limit=1)
    assert _codes(client, token, 2) == [200, 429]
    tokens.set_limit(token_id, 3)
    assert _codes(client, token, 2) == [200, 200]
    assert client.get(SCALE, headers=_auth(token)).status_code == 429
    tokens.set_limit(token_id, None)
    assert tokens.find(token).limit == 5


@pytest.mark.parametrize("bad", ["wf_unknown-token-value", "nonsense", "", "wf_" + "x" * 300])
def test_an_unknown_token_is_401_and_never_anonymous(client, bad):
    answer = client.get(SCALE, headers=_auth(bad))
    assert answer.status_code == 401
    assert "not valid or was stopped" in answer.json()["detail"]
    assert answer.headers["www-authenticate"] == "Bearer"


def test_a_stopped_token_is_401_at_once_and_starts_again(client):
    token_id, token = tokens.create("Bot")
    assert client.get(SCALE, headers=_auth(token)).status_code == 200  # now cached
    tokens.set_status(token_id, tokens.STOPPED)
    assert client.get(SCALE, headers=_auth(token)).status_code == 401
    tokens.set_status(token_id, tokens.ACTIVE)
    assert client.get(SCALE, headers=_auth(token)).status_code == 200


def test_a_replaced_token_stops_the_old_one_at_once(client):
    token_id, old = tokens.create("Bot")
    assert client.get(SCALE, headers=_auth(old)).status_code == 200
    new = tokens.replace(token_id)
    assert client.get(SCALE, headers=_auth(old)).status_code == 401
    assert client.get(SCALE, headers=_auth(new)).status_code == 200


def test_guessing_is_held_by_the_addresss_minute_limit(client, monkeypatch):
    monkeypatch.setattr(main.limiter, "limit", 3)
    codes = [client.get(SCALE, headers=_auth(f"wf_guess{n}")).status_code for n in range(5)]
    assert codes == [401, 401, 401, 429, 429]


def test_only_weather_paths_look_at_the_token(client, monkeypatch):
    """The sensors' own bearer token and the advisories work as before."""
    monkeypatch.setattr(settings.measurements, "token", "sensor-secret")
    wrong = {"Authorization": "Bearer wf_not-a-real-token-here"}
    assert client.get("/api/v1/manifest", headers=wrong).status_code == 200
    assert client.get("/api/v1/measurements/latest", headers=wrong).status_code == 200
    body = {"sensor_id": "door", "temperature_c": 21.0}
    sent = client.post("/api/v1/measurements", json=body, headers=_auth("sensor-secret"))
    assert sent.status_code in (200, 201, 202)
    assert client.get("/api/health", headers=wrong).status_code == 200


def test_another_scheme_is_no_token(client):
    assert client.get(SCALE, headers={"Authorization": "Basic Zm9vOmJhcg=="}).status_code == 200


def test_the_headers_say_the_tokens_day(client):
    _, token = tokens.create("Bot")
    answer = client.get(SCALE, headers=_auth(token))
    assert answer.headers["x-ratelimit-limit-day"] == "5"
    assert answer.headers["x-ratelimit-remaining-day"] == "4"


def test_no_daily_limit_means_no_token_check(client, monkeypatch):
    monkeypatch.setattr(main.daily_limiter, "limit", 0)
    assert client.get(SCALE, headers=_auth("wf_whatever")).status_code == 200


def test_a_token_never_reaches_the_log(client, caplog):
    caplog.set_level(logging.DEBUG)
    _, token = tokens.create("Bot")
    client.get(SCALE, headers=_auth(token))
    client.get(SCALE, headers=_auth(token + "x"))
    assert token not in caplog.text
    assert token not in logbuffer.redact(f"token {token} sent")
