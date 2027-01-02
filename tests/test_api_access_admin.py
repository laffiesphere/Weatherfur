"""The admin's "API access" page (2027-01-02): only the admin, and what it does."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main
from app.apikeys import tokens, usage
from app.config import settings
from app.main import app
from tests.test_admin import CF, W, admin_client

BASE = "/admin/api/api-access"
ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def admin():
    return admin_client()


def _make(admin, **body):
    body.setdefault("name", "Weather bot")
    answer = admin.post(f"{BASE}/tokens", json=body, headers=W)
    assert answer.status_code == 200, answer.text
    return answer.json()


# ---------------------------------------------------------------- strangers


@pytest.mark.parametrize(
    "method, path",
    [
        ("get", ""),
        ("post", "/tokens"),
        ("post", "/tokens/abc/limit"),
        ("post", "/tokens/abc/stop"),
        ("post", "/tokens/abc/start"),
        ("post", "/tokens/abc/replace"),
        ("post", "/tokens/abc/delete"),
    ],
)
def test_a_stranger_gets_nothing(method, path):
    client = TestClient(app)
    asked = getattr(client, method)
    extra = {"json": {"name": "x"}} if method == "post" else {}
    assert asked(BASE + path, headers=W, **extra).status_code == 401
    # Through the tunnel the admin is not there at all, password or not.
    assert asked(BASE + path, headers={**W, **CF}, **extra).status_code == 404


def test_a_write_needs_the_sites_own_header(admin):
    assert admin.post(f"{BASE}/tokens", json={"name": "x"}).status_code == 403


def test_the_page_asset_is_served_to_the_home_network_only(admin):
    assert admin.get("/admin/admin-api-access.js").status_code == 200
    assert admin.get("/admin/admin-api-access.js", headers=CF).status_code == 404
    page = (ROOT / "app" / "admin_ui" / "admin.html").read_text(encoding="utf-8")
    assert "/admin/admin-api-access.js" in page and 'id="tab-api-access"' in page


# ---------------------------------------------------------------- what it does


def test_a_token_made_by_hand_is_shown_once(admin):
    made = _make(admin, purpose="A test", email="owner@example.org", limit=50)
    token = made["token"]
    assert token.startswith("wf_")
    listing = admin.get(BASE)
    assert token not in listing.text and listing.headers["cache-control"] == "no-store"
    row = listing.json()["tokens"][0]
    assert (row["name"], row["purpose"], row["contact"], row["limit"], row["status"]) == (
        "Weather bot", "A test", "owner@example.org", 50, "active"
    )
    assert tokens.find(token).limit == 50


def test_a_token_needs_a_name(admin):
    assert admin.post(f"{BASE}/tokens", json={"name": "  "}, headers=W).status_code == 422
    assert admin.post(f"{BASE}/tokens", json={"name": "x", "limit": 0}, headers=W).status_code == 422


def test_the_limit_can_change_and_go_back_to_the_default(admin):
    made = _make(admin)
    path = f"{BASE}/tokens/{made['token_id']}/limit"
    assert admin.post(path, json={"limit": 7}, headers=W).json()["tokens"][0]["limit"] == 7
    back = admin.post(path, json={"limit": None}, headers=W).json()["tokens"][0]
    assert back["limit"] == settings.api.token_daily_limit and not back["own_limit"]


def test_stop_and_start_take_effect_on_the_api_at_once(admin, monkeypatch):
    monkeypatch.setattr(main.daily_limiter, "limit", 5)
    made = _make(admin)
    asked = {"Authorization": f"Bearer {made['token']}"}
    api = TestClient(app)
    assert api.get("/api/v1/scale", headers=asked).status_code == 200
    admin.post(f"{BASE}/tokens/{made['token_id']}/stop", headers=W)
    assert api.get("/api/v1/scale", headers=asked).status_code == 401
    assert admin.get(BASE).json()["tokens"][0]["status"] == "stopped"
    admin.post(f"{BASE}/tokens/{made['token_id']}/start", headers=W)
    assert api.get("/api/v1/scale", headers=asked).status_code == 200


def test_only_a_stopped_token_can_be_deleted(admin):
    made = _make(admin, email="owner@example.org")
    path = f"{BASE}/tokens/{made['token_id']}"
    assert admin.post(f"{path}/delete", headers=W).status_code == 409
    admin.post(f"{path}/stop", headers=W)
    assert admin.post(f"{path}/delete", headers=W).json()["tokens"] == []
    assert tokens.find(made["token"]) is None


def test_replace_gives_a_new_token_and_stops_the_old_one(admin, monkeypatch):
    monkeypatch.setattr(main.daily_limiter, "limit", 5)
    made = _make(admin)
    new = admin.post(f"{BASE}/tokens/{made['token_id']}/replace", headers=W).json()["token"]
    api = TestClient(app)
    assert new != made["token"]
    assert api.get("/api/v1/scale", headers={"Authorization": f"Bearer {made['token']}"}).status_code == 401
    assert api.get("/api/v1/scale", headers={"Authorization": f"Bearer {new}"}).status_code == 200


def test_the_list_shows_requests_today_and_in_30_days(admin, monkeypatch):
    monkeypatch.setattr(main.daily_limiter, "limit", 5)
    made = _make(admin)
    api = TestClient(app)
    for _ in range(3):
        api.get("/api/v1/scale", headers={"Authorization": f"Bearer {made['token']}"})
    row = admin.get(BASE).json()["tokens"][0]
    assert (row["today"], row["month"]) == (3, 3)
    usage.usage.reset()


def test_an_unknown_token_is_a_404(admin):
    assert admin.post(f"{BASE}/tokens/nope/stop", headers=W).status_code == 404
    assert admin.post(f"{BASE}/tokens/nope/replace", headers=W).status_code == 404


def test_the_page_draws_the_requests_and_asks_the_right_addresses():
    script = (ROOT / "app" / "admin_ui" / "admin-api-access.js").read_text(encoding="utf-8")
    for path in ("/requests/${r.id}/approve", "/requests/${r.id}/decline"):
        assert path in script
    assert "ak-requests" in script and "innerHTML = ''" in script
    # What a stranger wrote goes in as text, never as markup.
    assert "insertAdjacentHTML" not in script and "outerHTML" not in script
