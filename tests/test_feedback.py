"""Likes and dislikes of a forecast (app/feedback.py)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import feedback
from app.main import app
from tests.test_admin import W, admin_client, catalogue  # noqa: F401

A, B = "a" * 32, "b" * 32


@pytest.fixture(autouse=True)
def _fresh_limit():
    feedback.limiter.reset()


def _vote(vote_id=A, **changes):
    body = {"id": vote_id, "event": "test-meet", "vote": "down", **changes}
    return TestClient(app).post("/api/feedback", json=body).status_code


def test_votes_and_texts_reach_the_admin(catalogue):  # noqa: F811
    assert _vote(B, vote="up", text="a like has no text") == 204
    assert _vote() == 204
    assert _vote(text="  Too warm by 5 degrees ") == 204  # the same vote, now with its reason
    admin = admin_client()
    data = admin.get("/admin/api/feedback").json()
    assert data["events"] == [{"event": "test-meet", "up": 1, "down": 1}]
    assert [t["text"] for t in data["texts"]] == ["Too warm by 5 degrees"]
    assert _vote(vote="up") == 204  # a changed mind takes the reason along
    data = admin.get("/admin/api/feedback").json()
    assert data == {"events": [{"event": "test-meet", "up": 2, "down": 0}], "texts": []}
    assert admin.delete(f"/admin/api/feedback/{A}", headers=W).status_code == 200
    assert admin.get("/admin/api/feedback").json()["events"][0]["up"] == 1


def test_only_the_admin_reads_it(catalogue):  # noqa: F811
    assert TestClient(app).get("/admin/api/feedback").status_code == 401


def test_what_is_refused(catalogue):  # noqa: F811
    assert _vote(event="no-such-event") == 404
    assert _vote(vote="meh") == 422
    assert _vote("not-an-id") == 422
    assert _vote(text="x" * 1001) == 422


def test_a_flood_is_stopped(catalogue, monkeypatch):  # noqa: F811
    monkeypatch.setattr(feedback.limiter, "limit", 2)
    assert [_vote(), _vote(), _vote()] == [204, 204, 429]
