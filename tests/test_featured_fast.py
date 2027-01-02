"""The featured card, fast (2026-11-30): its order first, then each event
on its own, so the page can show the first that answers."""

from fastapi.testclient import TestClient

from app.cons import events
from app.main import app


def test_order_lists_the_top_event_first_and_scores_nothing():
    client = TestClient(app)
    body = client.get("/api/featured?lang=en").json()
    assert body["bands"] and body["profile"]
    if body["top"]:
        assert body["order"][0] == body["top"]
        assert len(body["order"]) == len(set(body["order"]))


def test_each_slide_matches_the_overviews_rotation():
    client = TestClient(app)
    order = client.get("/api/featured?lang=en&suit=fullsuit").json()["order"]
    full = client.get("/api/events?lang=en&suit=fullsuit").json()
    rotation = {block["slug"] for block in full["rotation"]}
    for slug in order:
        response = client.get(f"/api/featured/{slug}?lang=en&suit=fullsuit")
        assert response.status_code == 200
        body = response.json()
        assert body["event"]["slug"] == slug
        if slug in rotation:
            assert body["block"] and body["block"]["slug"] == slug


def test_unknown_or_odd_slugs_are_refused():
    client = TestClient(app)
    assert client.get("/api/featured/no-such-event").status_code == 404
    assert client.get("/api/featured/Bad_Slug").status_code == 422
    events.clear_cache()
