"""The example day behind "How it works" (app/cons/howdemo.py, 2026-11-29)."""

from fastapi.testclient import TestClient

from app.cons import howdemo, profiles
from app.main import app


def test_day_is_24_hours_scored_by_the_real_maths():
    body = howdemo.payload("en")
    hours = body["featured"]["next_hours"]
    assert body["demo"] is True
    assert len(hours) == 24
    assert all(isinstance(h["score"], (int, float)) for h in hours)
    assert all(h["parts"] and h["costs_most"] for h in hours)
    # The thunder shower costs the evening its rain part.
    shower = hours[18 - howdemo.START_HOUR]
    assert shower["costs_most"] == "precipitation"


def test_every_outfit_is_scored_and_a_suit_costs_on_a_hot_day():
    suits = howdemo.payload("en")["featured"]["by_suit"]["suits"]
    assert len(suits) == 3 + (1 << len(profiles.PARTS))
    assert suits["fullsuit"]["score"] < suits["partial"]["score"] < suits["none"]["score"]
    assert suits["-"]["score"] == suits["none"]["score"]


def test_endpoint_answers_without_weather_data_in_both_languages():
    client = TestClient(app)
    for lang in ("en", "de"):
        response = client.get(f"/api/howdemo?lang={lang}")
        assert response.status_code == 200
        body = response.json()
        assert body["bands"] and body["weights"]
    assert client.get("/api/howdemo?lang=xx").status_code == 422


def test_every_outfit_carries_its_own_hours():
    """The bar under "Hour by hour" follows the outfit picked (2026-11-30)."""
    suits = howdemo.payload("en")["featured"]["by_suit"]["suits"]
    for suit in suits.values():
        assert len(suit["hours"]["score"]) == 24
        assert len(suit["hours"]["costs_most"]) == 24
        assert all(len(column) == 24 for column in suit["hours"]["parts"].values())
    # A fullsuit in the hot afternoon scores lower than no suit at all.
    hot = 15 - howdemo.START_HOUR
    assert suits["fullsuit"]["hours"]["score"][hot] < suits["none"]["hours"]["score"][hot]
