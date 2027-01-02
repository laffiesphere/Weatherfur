"""The forecast for a place and a time range -- the widget and /api/v1/point --
and the fog fix: an official warning that is no danger in a suit.

Offline: the station catalogue is the bundled copy, and every DWD fetch is
stubbed with a forecast built here.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import main
from app.weather import point, service
from app.dwd import mosmix, observations, pollen, stations
from app.dwd import warnings as dwd_warnings
from app.dwd.client import cache, field_cache
from app.main import app
from app.models import Warning, WeatherPoint

HOUR = timedelta(hours=1)


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    cache.clear()
    field_cache.clear()
    mosmix.station_cache.clear()
    main.limiter.reset()
    point._new_station_budget.reset()
    monkeypatch.setattr(pollen, "at_point", lambda *a, **k: [])
    # Never the network: the catalogue is the copy that ships with the code.
    monkeypatch.setattr(
        stations,
        "fetch_bytes",
        lambda *a, **k: stations.BUNDLED.read_bytes(),
    )
    yield
    cache.clear()
    mosmix.station_cache.clear()
    main.limiter.reset()


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)


def _points(hours: int = 72, rainy_from: int | None = None) -> list[WeatherPoint]:
    base = _now()
    out = []
    for offset in range(hours):
        rainy = rainy_from is not None and offset >= rainy_from
        out.append(
            WeatherPoint(
                time=base + offset * HOUR,
                temperature=14.0 + (offset % 8),
                dewpoint=8.0,
                humidity=60.0,
                wind_speed=2.5,
                wind_gust=5.0,
                wind_direction=250.0,
                pressure=1014.0,
                cloud_cover=50.0,
                precipitation=1.5 if rainy else 0.0,
                precipitation_prob=90.0 if rainy else 5.0,
                weather_code=61 if rainy else 2,
            )
        )
    return out


def _warning(kind: str, hours_from_now: float = -1, length: float = 6, advance=False) -> Warning:
    start = datetime.now(timezone.utc) + timedelta(hours=hours_from_now)
    return Warning(
        event="NEBEL" if kind == "fog" else "STURMBÖEN",
        event_en=f"{kind.title()} warning (minor)",
        headline="Amtliche WARNUNG",
        description="",
        instruction="",
        severity="minor",
        level=2,
        kind=kind,
        region="Hansestadt Hamburg",
        advance=advance,
        start=start,
        end=start + timedelta(hours=length),
        hazard=kind not in dwd_warnings.NON_HAZARD_KINDS,
    )


@pytest.fixture
def stubs(monkeypatch):
    """Everything upstream, stubbed. Returns a dict the test may change."""
    state = {"points": _points(), "warnings": [], "station_points": _points(), "fetched": []}

    # A station report, as the POI feed marks it.
    monkeypatch.setattr(
        observations, "fetch_current", lambda *a, **k: replace(state["points"][0], source="poi")
    )
    monkeypatch.setattr(observations, "fetch_recent", lambda *a, **k: [])
    monkeypatch.setattr(
        mosmix,
        "fetch_forecast",
        lambda *a, **k: {
            "points": state["points"],
            "issued": datetime.now(timezone.utc),
            "station_name": "HAMBURG-FU.",
            "extremes": {},
        },
    )
    monkeypatch.setattr(dwd_warnings, "fetch_warnings", lambda *a, **k: state["warnings"])

    def fetch_station(station_id, hours=mosmix.FULL_HORIZON_HOURS):
        state["fetched"].append(station_id)
        return {
            "points": state["station_points"],
            "issued": _now() - 3 * HOUR,
            "station_name": station_id,
            "coordinates": None,
            "extremes": {},
        }

    monkeypatch.setattr(mosmix, "fetch_station", fetch_station)
    return state


@pytest.fixture
def client(stubs):
    return TestClient(app)


# ------------------------------------------------------------ the catalogue


def test_catalogue_coordinates_are_degrees_and_minutes():
    """Hamburg-Fuhlsbüttel is listed as 53.38 10.00: 53°38' N, not 53.38°."""
    assert stations._degrees_minutes("53.38") == pytest.approx(53.6333, abs=1e-3)
    assert stations._degrees_minutes("-8.40") == pytest.approx(-8.6667, abs=1e-3)
    assert stations._degrees_minutes("-0.30") == pytest.approx(-0.5, abs=1e-3)
    assert stations._degrees_minutes("10.00") == 10.0


def test_bundled_catalogue_parses_including_odd_ids():
    parsed = stations.parse_catalogue(stations.BUNDLED.read_text(encoding="latin-1"))
    assert len(parsed) > 5000
    by_id = {s.id: s for s in parsed}
    assert by_id["10147"].latitude == pytest.approx(53.633, abs=0.01)
    # Ids are not all numbers, and some come with a leading space in the file.
    assert "P0489" in by_id and "C720" in by_id


def test_nearest_station_to_the_cch_is_in_the_city():
    station, km = stations.nearest(53.5614, 9.9811)
    assert station is not None and km < 5


def test_nothing_within_reach_mid_atlantic():
    assert stations.nearest(0.0, -30.0) == (None, None)


# --------------------------------------------------------- the point service


def test_live_venue_uses_the_measurement_for_now(client):
    body = client.get("/api/v1/point").json()
    assert body["mode"] == "venue" and body["status"] == "live"
    assert body["now"]["source"] == "observed"
    assert len(body["hours"]) == point.LIVE_HOURS
    assert all(h["in_range"] for h in body["hours"])
    # The venue's own station's position, not the venue's.
    assert body["station"]["latitude"] == pytest.approx(53.633, abs=0.01)


def test_a_range_gets_its_travel_margin_and_a_summary_of_its_own_hours(client, stubs):
    start = (_now() + 24 * HOUR).astimezone(timezone.utc)
    end = start + 4 * HOUR
    body = client.get(
        "/api/v1/point",
        params={"lat": 53.5614, "lon": 9.9811, "start": start.isoformat(), "end": end.isoformat()},
    ).json()
    assert body["status"] == "complete"
    assert body["window"]["margin_hours"] == 4
    assert len(body["hours"]) == 4 + 4 + 4
    assert [h["in_range"] for h in body["hours"]] == [False] * 4 + [True] * 4 + [False] * 4
    assert body["summary"]["hours_total"] == 4
    assert body["station"]["distance_km"] is not None
    assert body["now"]["source"] == "forecast"  # a MOSMIX station measures nothing for us
    assert "from" in body["window"]  # published under its real name, not from_


def test_the_summary_ignores_the_margins(client, stubs):
    start = _now() + 10 * HOUR
    # Rain only from the hour the range ends: inside the trailing margin.
    stubs["station_points"] = _points(rainy_from=14)
    body = client.get(
        "/api/v1/point",
        params={"lat": 53.5614, "lon": 9.9811, "start": start.isoformat(), "end": (start + 4 * HOUR).isoformat()},
    ).json()
    assert body["summary"]["precipitation_probability_max"] == 5.0
    margin_after = [h for h in body["hours"] if not h["in_range"]][-1]
    assert margin_after["precipitation_probability"] == 90.0


def test_a_bare_date_covers_the_whole_day(client):
    tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).date().isoformat()
    body = client.get("/api/v1/point", params={"start": tomorrow, "end": tomorrow, "margin": 0}).json()
    assert len(body["hours"]) in (23, 24, 25)  # a clock change makes 23 or 25


def test_too_far_ahead_is_pending_with_a_date(client):
    start = _now() + timedelta(days=200)
    body = client.get(
        "/api/v1/point", params={"start": start.isoformat(), "end": (start + 4 * HOUR).isoformat()}
    ).json()
    assert body["status"] == "pending"
    assert body["summary"] is None
    assert all(h["score"] is None for h in body["hours"])
    opens = datetime.fromisoformat(body["available_from"])
    assert opens < start and opens > datetime.now(timezone.utc)


def test_partly_reachable_is_partial(client, stubs):
    stubs["station_points"] = _points(hours=30)
    start = _now() + 26 * HOUR
    body = client.get(
        "/api/v1/point", params={"start": start.isoformat(), "end": (start + 8 * HOUR).isoformat(), "margin": 0}
    ).json()
    assert body["status"] == "partial"
    assert body["summary"]["hours_covered"] == 4 and body["summary"]["hours_total"] == 8


def test_over_is_past(client):
    start = _now() - timedelta(days=3)
    body = client.get(
        "/api/v1/point", params={"start": start.isoformat(), "end": (start + 2 * HOUR).isoformat()}
    ).json()
    assert body["status"] == "past"


@pytest.mark.parametrize(
    "params, status",
    [
        ({"lat": 53.5}, 422),
        ({"start": "2030-01-01T10:00"}, 422),
        ({"start": "2030-01-01T10:00", "end": "2030-01-01T09:00"}, 422),
        ({"start": "soon", "end": "later"}, 422),
        ({"start": "2030-01-01", "end": "2030-01-20"}, 422),
        ({"margin": 99}, 422),
    ],
)
def test_bad_requests_are_explained(client, params, status):
    response = client.get("/api/v1/point", params=params)
    assert response.status_code == status
    assert response.json()["detail"]


def test_new_stations_are_budgeted_across_callers(client, monkeypatch):
    monkeypatch.setattr(point._new_station_budget, "limit", 1)
    assert client.get("/api/v1/point", params={"lat": 53.5614, "lon": 9.9811}).status_code == 200
    response = client.get("/api/v1/point", params={"lat": 48.14, "lon": 11.58})
    assert response.status_code == 503


# ---------------------------------------------------------------- the widget


def test_embed_page_may_be_framed_anywhere(client):
    response = client.get("/embed")
    assert response.status_code == 200
    assert "frame-ancestors *" in response.headers["content-security-policy"]


def test_embed_payload_carries_what_the_widget_draws(client):
    body = client.get("/api/embed").json()
    for key in ("now", "summary", "hours", "mood", "site", "bands", "window"):
        assert key in body
    assert body["site"]["mascot"]["images"]["danger"]


def test_fog_never_turns_the_mascot_to_danger(client, stubs):
    stubs["warnings"] = [_warning("fog")]
    assert client.get("/api/embed").json()["mood"] != "danger"


def test_a_real_hazard_does(client, stubs):
    stubs["warnings"] = [_warning("wind")]
    assert client.get("/api/embed").json()["mood"] == "danger"


def test_an_advance_notice_does_not(client, stubs):
    stubs["warnings"] = [_warning("wind", advance=True)]
    assert client.get("/api/embed").json()["mood"] != "danger"


def test_embed_errors_are_json_with_a_reason(client):
    response = client.get("/api/embed", params={"lat": 53.5})
    assert response.status_code == 422
    assert "lat and lon" in response.json()["detail"]


def test_a_point_far_from_any_station_is_forecast_by_global_models(client, monkeypatch):
    """Since 2026-11-29 a point is the instance's chain there: with no
    station in reach MOSMIX is left out, and the zone is the point's own."""
    from app.cons import placeinfo

    seen = {}
    monkeypatch.setattr(placeinfo, "timezone_of", lambda lat, lon: "Atlantic/Azores")
    monkeypatch.setattr(point, "_point_cache", {})

    def chain(place, hours):
        seen["models"] = place.sources.models()
        seen["zone"] = place.timezone
        return {"points": _points(), "issued": None, "sources": {"segments": [{"name": "ECMWF IFS HRES"}], "credits": []}}

    monkeypatch.setattr(service, "_station_forecast", chain)
    body = client.get("/api/v1/point", params={"lat": 0, "lon": -30}).json()
    assert "mosmix" not in seen["models"]
    assert seen["zone"] == "Atlantic/Azores"
    assert body["timezone"] == "Atlantic/Azores"
    assert body.get("station") is None
    assert not body["attribution"].startswith("Data: Deutscher Wetterdienst")


# ------------------------------------------------------------------- fog


def test_dwd_fog_is_marked_harmless():
    fog = dwd_warnings._normalise({"type": 59, "level": 2, "event": "NEBEL", "start": 0, "end": 1})
    wind = dwd_warnings._normalise({"type": 1, "level": 2, "event": "WINDBÖEN"})
    thunder = dwd_warnings._normalise({"type": 0, "level": 2, "event": "GEWITTER"})
    assert fog.kind == "fog" and fog.hazard is False
    assert wind.hazard is True and thunder.hazard is True


def test_hazards_sort_ahead_of_fog_even_when_fog_is_worse():
    feed = (
        'warnWetter.loadWarnings({"warnings": {"102000000": ['
        '{"type": 59, "level": 3, "event": "STARKER NEBEL", "start": 1000},'
        '{"type": 1, "level": 2, "event": "WINDBÖEN", "start": 2000}'
        "]}, \"vorabInformation\": {}});"
    ).encode()
    parsed = dwd_warnings._parse_feed(feed, ["102000000"])
    assert [w.kind for w in parsed] == ["wind", "fog"]


def test_v1_warnings_publish_the_hazard_flag(client, stubs):
    stubs["warnings"] = [_warning("fog"), _warning("wind")]
    items = client.get("/api/v1/warnings").json()["warnings"]
    assert {w["kind"]: w["hazard"] for w in items} == {"fog": False, "wind": True}
