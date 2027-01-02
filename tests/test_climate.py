"""The climate view (app/climate): model changes, the delta method, the API."""

from __future__ import annotations

import gzip
import json
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import climate
from app.cons import events, profiles
from app.climate import data, projection
from app.longrange import climate as clim


@pytest.fixture
def con(tmp_path, monkeypatch):
    """A summer con with real dates, and a test entry counted from today."""
    catalogue = {
        "events": [
            {
                "slug": "summer-con",
                "name": "Summer Con",
                "tier": "convention",
                "kind": "convention",
                "start": f"{date.today().year + 1}-07-15",
                "end": f"{date.today().year + 1}-07-17",
                "timezone": "Europe/Berlin",
                "location": {"name": "Hall", "city": "Hamburg", "country": "DE", "latitude": 53.56, "longitude": 9.99},
                "dwd": {"station_id": "10147", "station_name": "Hamburg"},
            },
            {
                "slug": "test-today",
                "name": "Test Today",
                "tier": "convention",
                "kind": "convention",
                "start": "+0",
                "end": "+1",
                "timezone": "Europe/Berlin",
                "location": {"name": "Hall", "city": "Paris", "country": "FR", "latitude": 48.85, "longitude": 2.35},
            },
        ]
    }
    path = tmp_path / "events.json"
    path.write_text(json.dumps(catalogue))
    monkeypatch.setattr(events.settings.events, "file", str(path))
    events.clear_cache()
    projection._cache.clear()
    yield events.get("summer-con")
    events.clear_cache()
    projection._cache.clear()


def _era5_years(window, years, warm=0.0):
    """Synthetic ERA5 hours: days from 16 to 25 degrees in the afternoon,
    rain at noon every fourth day."""
    out = {}
    for year in years:
        lo, hi = window.span(year)
        times, cols = [], {k: [] for k in ("t", "td", "rh", "rain", "wind", "gust", "sw", "cloud", "code")}
        at = datetime(lo.year, lo.month, lo.day)
        while at < datetime(hi.year, hi.month, hi.day) + timedelta(days=1):
            n = (at.date() - lo).days
            peak = 16.0 + (n * 7 + year) % 10 + warm
            times.append(at.strftime("%Y-%m-%dT%H:%M"))
            cols["t"].append(peak - (8 if at.hour < 9 or at.hour > 20 else 0))
            cols["td"].append(11.0 + warm / 2)
            cols["rh"].append(None)
            wet = n % 4 == 0 and at.hour == 12
            cols["rain"].append(3.0 if wet else 0.0)
            cols["wind"].append(3.0)
            cols["gust"].append(6.0)
            cols["sw"].append(500.0 if 8 <= at.hour <= 18 else 0.0)
            cols["cloud"].append(40.0)
            cols["code"].append(61 if wet else 2)
            at += timedelta(hours=1)
        out[str(year)] = {"time": times, **cols}
    return out


def _write(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        json.dump(body, handle)


def _store_all(event, models=True):
    window = data.window_of(event)
    head = {"latitude": window.latitude, "longitude": window.longitude, "timezone": window.tz}
    _write(clim._file(window), {**head, "years": _era5_years(window, range(clim.FIRST_YEAR, clim.last_year() + 1))})
    _write(data.era5_then_path(window), {**head, "years": _era5_years(window, data.then_years(), warm=-1.5)})
    if not models:
        return window
    names = list(data.settings.climate.models)[:3]
    years = {}
    future = set(data.future_years())
    for year in data.model_years():
        lo, hi = window.span(year)
        days = [(lo + timedelta(days=k)) for k in range((hi - lo).days + 1)]
        block = {"time": [d.isoformat() for d in days]}
        for m, name in enumerate(names):
            tmax, tmin, td, rain = [], [], [], []
            for k, _ in enumerate(days):
                base = 16.0 + (k * 7 + year) % 10
                # The future: cool days 1 degree warmer, hot days 3 degrees.
                extra = (1.0 + (base - 16.0) / 9 * 2.0 + 0.2 * m) if year in future else 0.0
                tmax.append(base + extra)
                tmin.append(base - 8 + (1.0 if year in future else 0.0))
                td.append(11.0 + (0.6 if year in future else 0.0))
                rain.append(3.0 if k % 4 == 0 else 0.0)
            block[name] = {"tmax": tmax, "tmin": tmin, "td": td, "rain": rain}
        years[str(year)] = block
    _write(data.models_path(window), {**head, "models": names, "years": years})
    return window


def test_a_days_change_is_read_off_its_rank():
    change = projection.Change(tmax_q=[1.0, 1.0, 1.0, 1.0, 1.5, 2.0, 2.0, 2.0, 3.0], tmin=1.0, td=0.5, tmean=1.2)
    assert change.tmax_at(0.0) == 1.0  # held, not extrapolated
    assert change.tmax_at(0.45) == pytest.approx(1.25)
    assert change.tmax_at(0.99) == 3.0
    assert change.rain_factor == pytest.approx(1 + 0.07 * 1.2)


def test_the_hot_end_of_the_models_warms_faster(con):
    window = _store_all(con)
    body = data.models(window)
    days = projection._pool_days(con)
    base = clim.base_years()
    change = projection.model_change(body, body["models"][0], base, data.future_years(), days, window.anchor)
    assert change.tmax_q[-1] > change.tmax_q[0] + 1.0
    assert change.tmin == pytest.approx(1.0, abs=0.1)
    assert change.td == pytest.approx(0.6, abs=0.01)


def test_only_events_with_real_dates_have_a_climate(con):
    assert [e.slug for e in climate.places()] == ["summer-con"]


def test_without_the_models_the_climate_is_preparing(con):
    _store_all(con, models=False)
    result = climate.status(con, profiles.default(), "en")
    assert result["preparing"] and not result["available"]


def test_then_now_and_soon(con):
    _store_all(con)
    result = climate.status(con, profiles.preset("fullsuit"), "en")
    assert result["available"]
    periods = {p["key"]: p for p in result["periods"]}
    assert list(periods) == ["then", "now", "soon"]
    then, now, soon = periods["then"], periods["now"], periods["soon"]
    assert then["facts"]["tmax_mean"] < now["facts"]["tmax_mean"] < soon["facts"]["tmax_mean"]
    # The hot afternoons move more than the mean: more hot days than a
    # plain shift by the mean would give.
    assert soon["facts"]["summer_days"] > now["facts"]["summer_days"]
    assert result["change"]["hot_day_k"] > result["change"]["cool_day_k"]
    # Warmer and muggier in a full suit in July: the index goes down.
    assert soon["stats"]["median"] <= now["stats"]["median"]
    lo, hi = soon["range"]["median"]
    assert lo <= hi
    assert result["change"]["models"] == 3
    assert result["check"]["measured_k"] == pytest.approx(1.5, abs=0.2)
    # Wet hours heavier by Clausius-Clapeyron.
    assert soon["facts"]["wettest_hour"] > now["facts"]["wettest_hour"]


def test_the_api(con):
    from app.main import app

    _store_all(con)
    client = TestClient(app)
    listing = client.get("/api/climate").json()
    assert [p["slug"] for p in listing["places"]] == ["summer-con"]
    assert listing["periods"]["soon"] == [2036, 2050]
    one = client.get("/api/climate?event=summer-con&suit=none&lang=de")
    assert one.status_code == 200 and one.json()["available"]
    assert client.get("/api/climate?event=test-today").status_code == 404
    assert client.get("/climate").status_code == 200


# ---------------------------------------------------------------- to 2100


def _store_cckp(warm_by_2090=4.0):
    """A CCKP store where Germany warms evenly towards ``warm_by_2090``
    (median; p10 half, p90 one and a half of it), and two countries for the map."""
    from app.climate import cckp

    products = {}
    for scenario_n, scenario in enumerate(cckp.SCENARIOS):
        scale = (scenario_n + 1) / len(cckp.SCENARIOS)
        for period in cckp.PERIODS:
            share = (cckp.middle(period) - cckp.REFERENCE_MIDDLE) / (2089.5 - cckp.REFERENCE_MIDDLE)
            for pct, f in (("p10", 0.5), ("median", 1.0), ("p90", 1.5)):
                products[f"tas/{scenario}/{period}/{pct}"] = {"DEU": [warm_by_2090 * scale * share * f] * 12}
        for period in ("2040-2059", "2080-2099"):
            products[f"hi35/{scenario}/{period}"] = {"DEU": [0.0], "BGD": [50.0 * (scenario_n + 1)]}
            products[f"tasyear/{scenario}/{period}"] = {"DEU": [2.0 + scenario_n], "BGD": [1.5 + scenario_n * 0.8]}
    products["hi35/historical/1995-2014"] = {"DEU": [0.0], "BGD": [68.0]}
    cckp._write({"products": products, "source": "test"})


def test_the_scenarios_to_2100(con):
    from app.climate import cckp

    _store_all(con)
    _store_cckp()
    result = climate.status(con, profiles.preset("fullsuit"), "en")
    assert result["scenarios_ready"]
    assert result["stripes"]["years"][0] == 1961 and result["stripes"]["reference"] is not None
    scen = projection.scenarios(con, profiles.preset("fullsuit"), "en")
    assert scen["country"] == "DEU" and scen["months"] == [7]
    low = scen["scenarios"]["ssp126"][-1]
    high = scen["scenarios"]["ssp585"][-1]
    # More warming, a lower index in a July full suit, and more hot days.
    assert high["warming_k"]["median"] > low["warming_k"]["median"] > 0
    assert high["fsi"]["median"] < low["fsi"]["median"]
    assert high["facts"]["summer_days"] >= low["facts"]["summer_days"]
    # The percentiles are ordered the right way round.
    assert high["fsi"]["p90"] <= high["fsi"]["median"] <= high["fsi"]["p10"]
    # The step curve falls with warming.
    medians = [s["median"] for s in scen["steps"]]
    assert medians[-1] < medians[0]
    assert cckp.warming("XXX", [7]) is None


def test_the_world_map(con):
    from app.main import app

    _store_cckp()
    client = TestClient(app)
    world = client.get("/api/climate/world").json()
    assert world["available"]
    assert world["countries"]["BGD"]["hi35_then"] == 68.0
    assert world["countries"]["BGD"]["hi35"]["ssp585/2080-2099"] == 200.0
    assert world["countries"]["DEU"]["warming"]["ssp245/2080-2099"] == 3.0
    _store_all(con)
    scen = client.get("/api/climate?event=summer-con&scenarios=1").json()
    assert scen["available"] and set(scen["scenarios"]) == {"ssp126", "ssp245", "ssp370", "ssp585"}


def test_an_event_off_the_hour_has_a_climate(tmp_path, monkeypatch):
    """A walk from 11:30: its stored hours are on the hour, and none was
    found (2026-12-27, a server error instead of the view)."""
    day = f"{date.today().year + 1}-07-15"
    path = tmp_path / "events.json"
    path.write_text(json.dumps({"events": [{
        "slug": "walk", "name": "Walk", "kind": "convention", "timezone": "Europe/Warsaw",
        "start": f"{day}T11:30:00+02:00", "end": f"{day}T13:30:00+02:00",
        "location": {"name": "Park", "city": "Katowice", "country": "PL", "latitude": 50.26, "longitude": 19.02},
    }]}))
    monkeypatch.setattr(events.settings.events, "file", str(path))
    events.clear_cache()
    projection._cache.clear()
    try:
        walk = events.get("walk")
        _store_all(walk)
        result = climate.status(walk, profiles.preset("fullsuit"), "en")
        assert result["available"]
        assert all(p["facts"]["days"] > 0 for p in result["periods"])
    finally:
        events.clear_cache()
        projection._cache.clear()


def test_window_hours_start_with_the_hour_the_start_lies_in(con):
    window = _store_all(con, models=False)
    climate_ = clim.load(clim._file(window))
    year = climate_.years[0]
    noon = datetime(year, 7, 15, 11, 30, tzinfo=climate_.tz)
    rows = climate_.window_hours(year, noon, noon + timedelta(hours=2))
    assert [r["at"].hour for r in rows] == [11, 12, 13]
    assert len(climate_.temperatures(year, noon, noon + timedelta(hours=2))) == 3
