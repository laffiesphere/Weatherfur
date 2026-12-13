"""How happy people were with a forecast (app/feedback.py), the slider from
1 to 5 since 2026-12-13, and the likes and dislikes from before it."""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import content, feedback
from app.main import app
from tests.test_admin import W, admin_client, catalogue  # noqa: F401

A, B, C = "a" * 32, "b" * 32, "c" * 32


@pytest.fixture(autouse=True)
def _fresh_limit():
    feedback.limiter.reset()


def _send(answer_id=A, **changes):
    body = {"id": answer_id, "event": "test-meet", "happy": 2, **changes}
    return TestClient(app).post("/api/feedback", json=body).status_code


def test_answers_reach_the_admin(catalogue):  # noqa: F811
    assert _send(B, happy=5) == 204
    assert _send(C, happy=3) == 204
    assert _send() == 204
    assert _send(text="  Too warm by 5 degrees ") == 204  # the same answer, now with a few words
    admin = admin_client()
    data = admin.get("/admin/api/feedback").json()
    [summary] = data["summary"]
    assert summary["event"] == "test-meet"
    assert summary["count"] == 3
    assert summary["average"] == 3.33
    assert summary["distribution"] == {"1": 0, "2": 1, "3": 1, "4": 0, "5": 1}
    assert summary["texts"] == 1
    assert summary["old"] == {"likes": 0, "dislikes": 0}
    assert data["events"] == [{"event": "test-meet", "up": 1, "down": 1}]  # 3 is neither
    assert [(t["text"], t["happy"]) for t in data["texts"]] == [("Too warm by 5 degrees", 2)]

    assert _send(happy=4) == 204  # a changed mind replaces the answer, words and all
    data = admin.get("/admin/api/feedback").json()
    assert data["summary"][0]["distribution"] == {"1": 0, "2": 0, "3": 1, "4": 1, "5": 1}
    assert data["texts"] == []
    assert admin.delete(f"/admin/api/feedback/{A}", headers=W).status_code == 200
    assert admin.get("/admin/api/feedback").json()["summary"][0]["count"] == 2


def test_a_happy_answer_can_say_something_too(catalogue):  # noqa: F811
    assert _send(happy=5, text="Spot on for the parade") == 204
    assert [t["happy"] for t in content.feedback_texts()] == [5]


def test_an_old_page_still_counts(catalogue):  # noqa: F811
    """A tab opened before the slider sends its thumb: a like is a 4, a
    dislike a 2."""
    assert _send(A, happy=None, vote="up") == 204
    assert _send(B, happy=None, vote="down", text="Rain all day, none forecast") == 204
    [summary] = content.feedback_summary()
    assert summary["distribution"] == {"1": 0, "2": 1, "3": 0, "4": 1, "5": 0}
    assert content.feedback_texts()[0]["happy"] == 2


def test_the_summary_for_one_event(catalogue):  # noqa: F811
    assert _send() == 204
    assert [s["event"] for s in content.feedback_summary("test-meet")] == ["test-meet"]
    assert content.feedback_summary("no-answers-yet") == []


def test_only_the_admin_reads_it(catalogue):  # noqa: F811
    assert TestClient(app).get("/admin/api/feedback").status_code == 401


@pytest.mark.parametrize("changes", [
    {"happy": 0}, {"happy": 6}, {"happy": 2.5}, {"happy": "4"}, {"happy": True},
    {"happy": None},  # no answer at all
    {"happy": 4, "vote": "up"},  # two at once
    {"happy": None, "vote": "meh"},
    {"text": "x" * 1001},
])
def test_what_is_refused(catalogue, changes):  # noqa: F811
    assert _send(**changes) == 422


def test_unknown_event_and_bad_id(catalogue):  # noqa: F811
    assert _send(event="no-such-event") == 404
    assert _send("not-an-id") == 422


def test_the_store_refuses_a_value_off_the_scale():
    with pytest.raises(ValueError):
        content.put_feedback(A, "test-meet", 9)


def test_a_flood_is_stopped(catalogue, monkeypatch):  # noqa: F811
    monkeypatch.setattr(feedback.limiter, "limit", 2)
    assert [_send(), _send(), _send()] == [204, 204, 429]


def test_a_file_from_before_the_slider(tmp_path):
    """An admin.sqlite with the old table and its likes and dislikes: it
    gains the column, keeps every row, and the old answers count as 4 and 2."""
    old = tmp_path / "old.sqlite"
    with sqlite3.connect(old) as db:
        db.execute(
            "CREATE TABLE feedback (id TEXT PRIMARY KEY, event TEXT NOT NULL, vote TEXT NOT NULL,"
            " text TEXT NOT NULL, at REAL NOT NULL)"
        )
        db.executemany("INSERT INTO feedback VALUES (?, ?, ?, ?, ?)", [
            (A, "nfc-2027", "up", "", 1.0),
            (B, "nfc-2027", "down", "Too cold", 2.0),
        ])
    db.close()
    content.use(old)
    content.put_feedback(C, "nfc-2027", 5)
    [summary] = content.feedback_summary()
    assert summary["count"] == 3
    assert summary["average"] == 3.67
    assert summary["old"] == {"likes": 1, "dislikes": 1}
    assert content.feedback_counts() == [{"event": "nfc-2027", "up": 2, "down": 1}]
    assert content.feedback_texts()[0]["text"] == "Too cold"
