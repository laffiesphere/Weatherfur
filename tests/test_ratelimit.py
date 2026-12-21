"""The two rate limits (2026-12-21): the documented one for the public API and
for anyone calling from outside the site, and a far higher one of its own for
the site's pages calling its undocumented endpoints."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import main, ratelimit
from app.main import app

OWN = {"Sec-Fetch-Site": "same-origin"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main.limiter, "limit", 2)
    monkeypatch.setattr(main.site_limiter, "limit", 50)
    return TestClient(app)


def _codes(client, path, n, headers=None):
    return [client.get(path, headers=headers or {}).status_code for _ in range(n)]


def test_the_sites_own_pages_are_not_held_to_the_public_limit(client):
    """A maps page asks 28 times; the public limit here is 2."""
    assert _codes(client, "/api/scale", 10, OWN) == [200] * 10
    answer = client.get("/api/scale", headers=OWN)
    assert answer.headers["x-ratelimit-limit"] == "50"


def test_the_same_endpoint_from_outside_the_site_meets_the_public_limit(client):
    assert _codes(client, "/api/scale", 4) == [200, 200, 429, 429]


@pytest.mark.parametrize("fetch_site", ["cross-site", "none"])
def test_another_sites_page_or_the_address_bar_is_not_the_site(client, fetch_site):
    codes = _codes(client, "/api/scale", 3, {"Sec-Fetch-Site": fetch_site})
    assert codes[-1] == 429


def test_the_public_api_keeps_its_documented_limit_even_from_the_site(client):
    """The hint cannot buy more of /api/v1: that limit is the documented one."""
    assert _codes(client, "/api/v1/scale", 3, OWN)[-1] == 429


def test_the_site_bucket_is_still_a_ceiling(client, monkeypatch):
    """The browser's word can be imitated, so it moves a caller to the higher
    limit, never past every limit."""
    monkeypatch.setattr(main.site_limiter, "limit", 3)
    assert _codes(client, "/api/scale", 5, OWN) == [200, 200, 200, 429, 429]


def test_the_two_buckets_do_not_eat_into_each_other(client):
    """A page load does not use up a reader's API allowance, nor the reverse."""
    assert _codes(client, "/api/scale", 10, OWN) == [200] * 10
    assert _codes(client, "/api/v1/scale", 2) == [200, 200]
    assert client.get("/api/v1/scale").status_code == 429
    assert client.get("/api/scale", headers=OWN).status_code == 200


def test_an_old_browser_is_known_by_its_referer(client):
    """No Sec-Fetch-Site: a Referer (or Origin) naming the host asked counts."""
    own = {"Referer": "http://testserver/e/test-con-paris/maps"}
    assert _codes(client, "/api/scale", 5, own) == [200] * 5
    other = {"Referer": "https://elsewhere.example/page"}
    assert _codes(client, "/api/scale", 3, other)[-1] == 429


def test_a_site_ceiling_of_zero_is_no_ceiling(client, monkeypatch):
    monkeypatch.setattr(main.site_limiter, "limit", 0)
    assert _codes(client, "/api/scale", 8, OWN) == [200] * 8


def test_pages_and_media_still_meet_no_limit(client):
    assert _codes(client, "/", 4) == [200] * 4


# --------------------------------------------------------------- who asks


def _request(peer: str, headers=None, path="/api/scale"):
    return SimpleNamespace(
        client=SimpleNamespace(host=peer),
        headers={k.lower(): v for k, v in (headers or {}).items()},
        url=SimpleNamespace(path=path),
    )


def test_cloudflare_is_believed_from_the_tunnel_on_this_machine():
    """cloudflared reaches the container over the Docker bridge."""
    assert ratelimit.client_key(_request("172.17.0.1", {"CF-Connecting-IP": "203.0.113.7"})) == "203.0.113.7"
    assert ratelimit.client_key(_request("127.0.0.1", {"CF-Connecting-IP": "203.0.113.7"})) == "203.0.113.7"


def test_a_caller_straight_from_the_internet_cannot_choose_its_address():
    """Past Cloudflare, "CF-Connecting-IP" is whatever the caller made up: a
    new identity per request, and a way past every limit."""
    for header in ("CF-Connecting-IP", "X-Forwarded-For"):
        forged = _request("9.9.9.9", {header: "203.0.113.7"})
        assert ratelimit.client_key(forged) == "9.9.9.9"


def test_the_public_paths():
    assert ratelimit.is_public_path("/api/v1/fsi")
    assert ratelimit.is_public_path("/api/v1")
    assert ratelimit.is_public_path("/api/health")
    assert not ratelimit.is_public_path("/api/map.field")
    assert not ratelimit.is_public_path("/api/v1x")


def test_reset_all_empties_every_limiter():
    one = ratelimit.SlidingWindowLimiter(1)
    two = ratelimit.SlidingWindowLimiter(1)
    one.check("a")
    two.check("a")
    ratelimit.reset_all()
    assert one.check("a")[0] and two.check("a")[0]
