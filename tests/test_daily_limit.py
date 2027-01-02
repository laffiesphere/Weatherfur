"""The limit a day for weather data (2027-01-02, spec api-limits-and-tokens)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import config, main, ratelimit
from app.main import app

SCALE = "/api/v1/scale"
FURCASTER = "/api/v1/furcaster-warnings?event=test-meet"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main.daily_limiter, "limit", 3)
    return TestClient(app)


def _from(address):
    return {"CF-Connecting-IP": address}


def test_request_after_the_limit_gets_429_and_advisories_still_answer(client):
    assert [client.get(SCALE).status_code for _ in range(3)] == [200, 200, 200]
    refused = client.get(SCALE)
    assert refused.status_code == 429
    body = refused.json()
    assert "/api-docs#limits" in body["detail"]
    assert body["retry_after_seconds"] == int(refused.headers["retry-after"]) > 0
    assert refused.headers["x-ratelimit-remaining-day"] == "0"
    assert client.get(FURCASTER).status_code != 429  # 404 here: no such event, but not refused


def test_every_answer_says_what_is_left(client):
    first = client.get(SCALE)
    assert first.headers["x-ratelimit-limit-day"] == "3"
    assert first.headers["x-ratelimit-remaining-day"] == "2"
    assert 0 < int(first.headers["x-ratelimit-reset-day"]) <= 86400
    assert client.get(SCALE).headers["x-ratelimit-remaining-day"] == "1"


def test_the_headers_can_be_read_from_another_site(client):
    answer = client.get(SCALE, headers={"Origin": "https://elsewhere.example"})
    exposed = answer.headers["access-control-expose-headers"]
    for name in ("X-RateLimit-Limit-Day", "X-RateLimit-Remaining-Day", "X-RateLimit-Reset-Day"):
        assert name in exposed


def test_v2_counts_with_v1(client, monkeypatch):
    """The prefix counts even before the v2 routes exist: a 404 is still a call."""
    client.get(SCALE)
    client.get("/api/v2/fsi")
    client.get(SCALE)
    assert client.get("/api/v2/fsi").status_code == 429


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/manifest",
        FURCASTER,
        "/api/v1/furcaster-warnings.rss?event=test-meet",
        "/api/v1/verified",
        "/api/v1/broadcast/current",
        "/api/health",
        "/api/scale",
    ],
)
def test_exempt_paths_are_not_counted(client, path):
    for _ in range(6):
        client.get(path)
    assert client.get(SCALE).headers["x-ratelimit-remaining-day"] == "2"
    assert "x-ratelimit-limit-day" not in client.get(path).headers


def test_a_request_refused_by_the_day_does_not_use_up_the_minute(client, monkeypatch):
    monkeypatch.setattr(main.limiter, "limit", 4)
    for _ in range(3):
        client.get(SCALE)
    for _ in range(10):
        assert client.get(SCALE).status_code == 429
    # Only the 3 answered calls are in the minute: the 4th hit is the last one.
    assert main.limiter.check("testclient")[:2] == (True, 0)
    assert main.limiter.check("testclient")[0] is False


def test_a_request_refused_by_the_minute_does_not_use_up_the_day(client, monkeypatch):
    monkeypatch.setattr(main.limiter, "limit", 1)
    assert client.get(SCALE).status_code == 200
    assert client.get(SCALE).status_code == 429
    assert client.get(SCALE).status_code == 429
    monkeypatch.setattr(main.limiter, "limit", 100)
    ratelimit.SlidingWindowLimiter.reset(main.limiter)
    assert client.get(SCALE).headers["x-ratelimit-remaining-day"] == "1"


def test_the_day_starts_again_at_midnight_utc(client, monkeypatch):
    moment = datetime(2027, 1, 2, 23, 59, 30, tzinfo=timezone.utc)
    monkeypatch.setattr(ratelimit, "_utc_now", lambda: moment)
    for _ in range(3):
        client.get(SCALE)
    refused = client.get(SCALE)
    assert refused.status_code == 429
    assert refused.headers["retry-after"] == "30"
    monkeypatch.setattr(ratelimit, "_utc_now", lambda: moment + timedelta(seconds=31))
    assert client.get(SCALE).status_code == 200


def test_an_ipv6_home_counts_as_one_caller(client):
    """A /64 holds millions of addresses; one caller must not get a day for each."""
    for last in ("1", "2", "3"):
        assert client.get(SCALE, headers=_from(f"2001:db8:1:2::{last}")).status_code == 200
    assert client.get(SCALE, headers=_from("2001:db8:1:2:aaaa::9")).status_code == 429
    assert client.get(SCALE, headers=_from("2001:db8:1:3::1")).status_code == 200


def test_ipv4_callers_count_each_on_their_own(client):
    for _ in range(3):
        client.get(SCALE, headers=_from("203.0.113.5"))
    assert client.get(SCALE, headers=_from("203.0.113.5")).status_code == 429
    assert client.get(SCALE, headers=_from("203.0.113.6")).status_code == 200


def test_caller_network_folds_the_forms_of_one_address():
    assert ratelimit.caller_network("::ffff:203.0.113.5") == "203.0.113.5"
    assert ratelimit.caller_network("2001:db8::1") == ratelimit.caller_network("2001:db8::ffff")
    assert ratelimit.caller_network("testclient") == "testclient"


def test_no_address_is_kept_in_the_table(client):
    client.get(SCALE, headers=_from("203.0.113.5"))
    assert all("203.0.113" not in key for key in main.daily_limiter._counts)


def test_a_limit_of_zero_is_no_limit(client, monkeypatch):
    monkeypatch.setattr(main.daily_limiter, "limit", 0)
    assert [client.get(SCALE).status_code for _ in range(8)] == [200] * 8
    assert "x-ratelimit-limit-day" not in client.get(SCALE).headers


def test_the_table_is_bounded_and_keeps_the_busy_caller(monkeypatch):
    monkeypatch.setattr(ratelimit.DailyLimiter, "MAX_KEYS", 5)
    day = ratelimit.DailyLimiter(2)
    day.check("heavy")
    day.check("heavy")
    for n in range(20):
        day.check(f"new{n}")
        day.check("heavy")
    assert len(day._counts) <= 5
    assert day.check("heavy")[0] is False


def test_reset_all_empties_the_daily_limiter_too():
    day = ratelimit.DailyLimiter(1)
    day.check("a")
    ratelimit.reset_all()
    assert day.check("a")[0]


def test_the_setting_has_an_environment_override_and_a_check(monkeypatch, tmp_path):
    assert config.Settings().api.daily_limit == 100
    (tmp_path / "config.json").write_text('{"api": {"daily_limit": 7}}', encoding="utf-8")
    assert config.load_settings(tmp_path / "config.json").api.daily_limit == 7
    monkeypatch.setenv("EFW_DAILY_LIMIT", "12")
    assert config.load_settings(tmp_path / "config.json").api.daily_limit == 12
    monkeypatch.delenv("EFW_DAILY_LIMIT")
    (tmp_path / "config.json").write_text('{"api": {"daily_limit": -5}}', encoding="utf-8")
    report: dict = {}
    assert config.load_settings(tmp_path / "config.json", report).api.daily_limit == 100
    assert any("daily_limit" in message for message in report["problems"])
