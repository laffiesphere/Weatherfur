"""The models' spread on an event page (app/providers/spread.py)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from app.providers import openmeteo, spread

ENABLED = spread.enabled  # the real one, before conftest switches it off
NOW = datetime(2026, 12, 23, 9, tzinfo=timezone.utc)
PLACE = SimpleNamespace(latitude=53.56, longitude=9.99, tz=ZoneInfo("Europe/Berlin"))
START = datetime(2026, 12, 22, tzinfo=timezone.utc)


@pytest.fixture
def asked(monkeypatch):
    """Spread on, Open-Meteo answering from ``answers``; returns both."""
    spread.reset()
    monkeypatch.setattr(spread, "enabled", lambda: True)
    state = SimpleNamespace(calls=[], models={}, members=[])

    def answer(url, params):
        state.calls.append((url, params))
        columns = {"temperature_2m_" + k: v for k, v in state.models.items()}
        if "ensemble" in url:
            columns = {f"temperature_2m_member{i:02d}": v for i, v in enumerate(state.members)}
        if not columns:
            raise openmeteo.ProviderError("down")
        stamps = [int((START + timedelta(hours=h)).timestamp()) for h in range(13 * 24)]
        return {"hourly": {"time": stamps, **columns}}

    monkeypatch.setattr(openmeteo, "_get", answer)
    yield state
    spread.reset()


def flat(value, days=13):
    """A model that says ``value`` all along, and ends after ``days``."""
    return [value if h < days * 24 else None for h in range(13 * 24)]


def page(*dates, high=6.0, low=4.0):
    tz = PLACE.tz
    series = []
    for date in dates:
        begin = datetime.fromisoformat(date).replace(tzinfo=tz)
        series += [{"time": (begin + timedelta(hours=h)).isoformat(), "temperature": 5.0} for h in range(24)]
    return {
        "daily": [{"date": d, "temp_max": high, "temp_min": low, "partial": False} for d in dates],
        "fsi_series": series, "credits": [{"text": "Deutscher Wetterdienst (DWD)"}],
    }


SIX = ("icon_seamless", "ecmwf_ifs", "gfs_seamless", "ukmo_seamless", "meteofrance_seamless", "gem_seamless")


def test_a_day_says_between_which_highs_the_models_lie(asked):
    asked.models = {name: flat(3.0 + i) for i, name in enumerate(SIX)}  # 3 to 8
    payload = page("2026-12-25")
    spread.add(payload, PLACE, NOW)
    day = payload["daily"][0]
    assert day["temp_spread"] == {"high": [3.0, 8.0], "low": [3.0, 8.0], "models": 6, "ensemble": False}
    assert {(e["temp_from"], e["temp_to"]) for e in payload["fsi_series"]} == {(3.0, 8.0)}
    assert day["temp_max"] == 6.0  # the forecast itself is untouched


def test_one_request_for_all_models_at_the_venues_height_and_then_the_cache(asked):
    asked.models = {name: flat(5.0) for name in SIX}
    for _ in range(3):
        spread.add(page("2026-12-25", "2026-12-26"), PLACE, NOW)
    assert len(asked.calls) == 1
    params = asked.calls[0][1]
    assert params["models"].split(",") == list(SIX)
    assert params["hourly"] == "temperature_2m"
    # Raw cells would compare mountains: Open-Meteo's height correction stays.
    assert "elevation" not in params and "cell_selection" not in params


def test_the_forecasts_own_value_is_always_inside(asked):
    asked.models = {name: flat(5.0) for name in SIX}
    payload = page("2026-12-25", high=9.0, low=1.0)
    spread.add(payload, PLACE, NOW)
    assert payload["daily"][0]["temp_spread"]["high"] == [5.0, 9.0]
    assert payload["daily"][0]["temp_spread"]["low"] == [1.0, 5.0]


def test_where_the_models_run_out_the_ensemble_widens_the_range(asked):
    # Two models left that agree by chance; the members run from 0 to 10.
    asked.models = {name: flat(5.0, days=13 if i < 2 else 6) for i, name in enumerate(SIX)}
    asked.members = [flat(float(t)) for t in range(11)]
    payload = page("2026-12-25", "2027-01-01")
    spread.add(payload, PLACE, NOW)
    near, far = (d["temp_spread"] for d in payload["daily"])
    assert near["ensemble"] is False and near["models"] == 6
    assert far == {"high": [1.0, 9.0], "low": [1.0, 9.0], "models": 2, "ensemble": True}
    assert len(asked.calls) == 2


def test_two_models_alone_are_no_range(asked):
    asked.models = {name: flat(5.0) for name in SIX[:2]}
    payload = page("2027-01-01")
    spread.add(payload, PLACE, NOW)
    assert "temp_spread" not in payload["daily"][0]
    assert "temp_from" not in payload["fsi_series"][0]


def test_a_model_that_ends_during_the_day_does_not_count_for_it(asked):
    asked.models = {name: flat(5.0) for name in SIX[:4]}
    asked.models["gem_seamless"] = flat(30.0, days=3.5)  # ends 25 Dec, noon
    payload = page("2026-12-25")
    spread.add(payload, PLACE, NOW)
    assert payload["daily"][0]["temp_spread"]["models"] == 4
    assert payload["daily"][0]["temp_spread"]["high"][1] == 6.0


def test_today_and_a_stub_of_a_day_have_none_but_their_hours_ahead_do(asked):
    asked.models = {name: flat(4.0 + i) for i, name in enumerate(SIX)}  # 4 to 9
    payload = page("2026-12-23", "2026-12-26")
    payload["daily"][1]["partial"] = True
    payload["fsi_series"] = payload["fsi_series"][:36]  # the stub ends at noon
    spread.add(payload, PLACE, NOW)
    assert not any("temp_spread" in d for d in payload["daily"])
    # It is 10:00 at the venue: that hour and all after it.
    assert ["temp_from" in e for e in payload["fsi_series"]] == [False] * 10 + [True] * 26
    assert (payload["fsi_series"][10]["temp_from"], payload["fsi_series"][10]["temp_to"]) == (4.0, 9.0)


def test_nothing_is_asked_for_hours_that_are_over(asked):
    asked.models = {name: flat(5.0) for name in SIX}
    payload = page("2026-12-22")
    spread.add(payload, PLACE, NOW)
    assert "temp_from" not in payload["fsi_series"][0] and asked.calls == []


def test_when_open_meteo_is_down_the_page_stands_and_waits_to_ask_again(asked):
    payload = page("2026-12-25")
    before = page("2026-12-25")
    spread.add(payload, PLACE, NOW)
    spread.add(payload, PLACE, NOW)
    assert payload == before
    assert len(asked.calls) == 1


def test_who_was_asked_is_credited_once(asked):
    asked.models = {name: flat(5.0) for name in SIX}
    payload = page("2026-12-25")
    payload["credits"].append({"text": "ECMWF IFS (CC BY 4.0) via Open-Meteo.com"})
    spread.add(payload, PLACE, NOW)
    texts = [c["text"] for c in payload["credits"]]
    assert len(texts) == len(set(texts)) == 7
    assert any("Met Office" in t for t in texts) and any("NOAA" in t for t in texts)


def test_the_day_the_clocks_change_has_its_own_hours():
    assert len(spread._hours_of(datetime(2027, 3, 28).date(), PLACE.tz)) == 23
    assert len(spread._hours_of(datetime(2026, 10, 25).date(), PLACE.tz)) == 25


def test_an_instance_can_switch_it_off(monkeypatch):
    monkeypatch.setattr(openmeteo, "_options", lambda: {"model_spread": False})
    assert ENABLED() is False
    monkeypatch.setattr(openmeteo, "_options", lambda: {})
    assert ENABLED() is True


def test_the_page_never_says_ensemble():
    look = (Path(__file__).parent.parent / "static" / "evlook.js").read_text(encoding="utf-8")
    assert "nsemble" not in look
