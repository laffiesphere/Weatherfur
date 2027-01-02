"""The model framework: catalogue, sources, the Open-Meteo family and the chain."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.cons import events
from app.weather import fsi, service
from app.config import settings
from app.dwd import mosmix, observations, pollen
from app.dwd import warnings as dwd_warnings
from app.dwd.client import cache
from app.main import app
from app.models import WeatherPoint
from app.cons.places import Place
from app.providers import catalogue, chain, openmeteo, sources
from app.providers.catalogue import CatalogueError

HOUR = timedelta(hours=1)
POZNAN = (52.4064, 16.9252)
WARSAW = (52.2297, 21.0122)
HAMBURG = (53.5613, 9.9863)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)


def _place(lat_lon, chain_sources=None, station_id="", is_venue=False) -> Place:
    lat, lon = lat_lon
    return Place(
        name="Somewhere",
        latitude=lat,
        longitude=lon,
        timezone="Europe/Warsaw",
        station_id=station_id,
        is_venue=is_venue,
        sources=chain_sources,
    )


# ---------------------------------------------------------------- catalogue


def test_the_catalogue_loads_and_every_model_is_complete():
    models = catalogue.models()
    for model_id in ("mosmix", "icon_d2", "icon_eu", "icon_global", "ecmwf_ifs", "ecmwf_aifs",
                     "icon_d2_eps", "icon_eu_eps", "ecmwf_ens", "ecmwf_aifs_ens"):
        model = models[model_id]
        assert model.attribution and model.horizon_h > 0
    assert all(m.members > 1 for m in catalogue.ensembles())


def test_icon_d2_covers_poznan_but_not_warsaw():
    d2 = catalogue.get("icon_d2")
    assert d2.covers(*POZNAN) == (True, "")
    ok, reason = d2.covers(*WARSAW)
    assert not ok and "outside" in reason
    # Global models cover everything.
    assert catalogue.get("ecmwf_ifs").covers(*WARSAW)[0]


def test_the_domain_edge_is_not_covered():
    d2 = catalogue.get("icon_d2")
    # Inside the domain (rotated 5.5° E, here 18.8 °E) but within its 0.5° boundary zone.
    ok, reason = d2.covers(52.0, 18.6)
    assert not ok and "edge" in reason


def test_a_broken_catalogue_entry_is_refused():
    with pytest.raises(CatalogueError):
        catalogue.parse({"x": {"name": "X", "family": "openmeteo", "kind": "nwp", "horizon_h": 1, "attribution": "a"}})
    with pytest.raises(CatalogueError):
        catalogue.parse({"x": {"name": "X", "family": "grib", "kind": "nwp", "horizon_h": 1, "attribution": "a"}})
    with pytest.raises(CatalogueError):
        catalogue.parse({"x": {"name": "X", "family": "openmeteo", "upstream": "x", "kind": "nwp",
                               "horizon_h": 1, "attribution": "a", "bbox": [50, 10, 40, 20]}})


def test_native_steps():
    eu = catalogue.get("icon_eu")
    assert eu.native_step(10) == 1
    assert eu.native_step(100) == 3


# ---------------------------------------------------------------- sources


def test_no_sources_means_mosmix_alone():
    parsed = sources.parse(None)
    assert parsed.mosmix_only and parsed.uses_mosmix


def test_sources_are_checked_against_the_catalogue():
    with pytest.raises(CatalogueError, match="unknown model"):
        sources.parse({"forecast": ["icon_d3"]})
    with pytest.raises(CatalogueError, match="ensemble"):
        sources.parse({"forecast": ["ecmwf_ens"]})
    with pytest.raises(CatalogueError, match="not an ensemble"):
        sources.parse({"probability": ["icon_eu"]})
    with pytest.raises(CatalogueError, match="until_h"):
        sources.parse({"forecast": [{"model": "icon_d2", "until_h": -3}]})
    with pytest.raises(CatalogueError, match="unknown keys"):
        sources.parse({"forcast": ["icon_d2"]})


def test_a_deterministic_chain_without_ensemble_is_warned_about():
    parsed = sources.parse({"forecast": ["icon_eu"]})
    assert not parsed.mosmix_only
    assert any("count as certain" in w for w in parsed.warnings())
    assert sources.parse({"forecast": ["icon_eu"], "probability": ["icon_eu_eps"]}).warnings() == []


# ---------------------------------------------------------------- open-meteo parsing


def _om_payload(hours, **columns):
    now = _now()
    times = [int((now + HOUR * n).timestamp()) for n in range(hours)]
    return {"latitude": 52.25, "longitude": 21.0, "elevation": 102.0,
            "hourly": {"time": times, **columns}}


def test_the_hourly_answer_becomes_weather_points():
    payload = _om_payload(
        3,
        temperature_2m=[10.0, 11.0, None],
        dew_point_2m=[8.0, 8.0, None],
        relative_humidity_2m=[99, 99, None],
        sunshine_duration=[1800, 3600, None],
        weather_code=[61.0, 3.0, None],
        wind_gusts_10m=[None, None, None],
    )
    points = openmeteo.parse_forecast(payload, catalogue.get("icon_eu"), 48)
    assert len(points) == 2  # an hour without temperature is beyond the model's reach
    first = points[0]
    assert first.source == "icon_eu"
    assert first.sunshine_minutes == 30.0
    assert first.weather_code == 61 and isinstance(first.weather_code, int)
    assert first.wind_gust is None
    # Humidity from temperature and dew point, as MOSMIX's points carry it.
    assert first.humidity == pytest.approx(87.5, abs=0.5)


def test_rain_probability_is_the_share_of_wet_members():
    columns = {
        "precipitation": [0.0, 0.5, None],
        "precipitation_member01": [0.1, 0.0, None],
        "precipitation_member02": [0.0, 0.2, None],
        "precipitation_member03": [0.0, 0.0, 1.0],
    }
    model = catalogue.get("icon_d2_eps")
    model = type(model)(**{**model.__dict__, "members": 4})
    probability = openmeteo.parse_probability(_om_payload(3, **columns), model, 48, 0.1)
    now = _now()
    assert probability[now] == 25.0  # 0.1 mm counts: the values arrive rounded
    assert probability[now + HOUR] == 50.0
    # One of four members is fewer than half: no probability rather than 100 %.
    assert now + 2 * HOUR not in probability


def test_metadata_that_ends_in_the_past_does_not_confirm_a_run(monkeypatch):
    stale = {"last_run_initialisation_time": 1791266400, "data_end_time": 1791266400 + 48 * 3600}
    monkeypatch.setattr(cache, "get_or_fetch", lambda *a, **k: stale)
    info = openmeteo.run_info(catalogue.get("icon_d2_eps"))
    assert info == {"init": None, "available": None, "confirmed": False}

    later = int((_now() + 24 * HOUR).timestamp())
    fresh = {"last_run_initialisation_time": int(_now().timestamp()), "data_end_time": later}
    monkeypatch.setattr(cache, "get_or_fetch", lambda *a, **k: fresh)
    assert openmeteo.run_info(catalogue.get("icon_d2"))["confirmed"] is True


def test_the_request_asks_for_one_model_at_the_nearest_cell_without_downscaling(monkeypatch):
    seen = {}

    def fake_get(url, params):
        seen.update(params)
        return _om_payload(2, temperature_2m=[1.0, 2.0])

    monkeypatch.setattr(openmeteo, "_get", fake_get)
    monkeypatch.setattr(openmeteo, "run_info", lambda m: {"init": None, "available": None, "confirmed": False})
    openmeteo.forecast_cache.clear()
    openmeteo.fetch(catalogue.get("icon_eu"), *WARSAW, 48)
    assert seen["models"] == "icon_eu"
    assert seen["cell_selection"] == "nearest"
    assert seen["elevation"] == "nan"
    assert seen["wind_speed_unit"] == "ms"
    openmeteo.forecast_cache.clear()


# ---------------------------------------------------------------- the chain


def _points(model_id, hours, start=None, **values):
    start = start or _now()
    base = dict(temperature=12.0, dewpoint=8.0, wind_speed=3.0, wind_gust=6.0, cloud_cover=50.0,
                precipitation=0.0, weather_code=2)
    base.update(values)
    return [WeatherPoint(time=start + HOUR * n, source=model_id, **base) for n in range(hours)]


@pytest.fixture
def models(monkeypatch):
    """Fake Open-Meteo answers: model id -> points / probabilities."""
    answers = {"forecast": {}, "probability": {}, "fail": set(), "calls": []}

    def fetch(model, lat, lon, hours):
        answers["calls"].append(model.id)
        if model.id in answers["fail"]:
            raise openmeteo.ProviderError("down")
        return {"points": answers["forecast"][model.id], "issued": _now() - 3 * HOUR,
                "run_confirmed": True, "grid": {}}

    def fetch_probability(model, lat, lon, hours, threshold):
        answers["calls"].append(model.id)
        return {"probability": answers["probability"][model.id], "issued": None,
                "run_confirmed": False, "members": model.members}

    monkeypatch.setattr(openmeteo, "fetch", fetch)
    monkeypatch.setattr(openmeteo, "fetch_probability", fetch_probability)
    return answers


def test_the_first_model_wins_until_it_runs_out(models):
    models["forecast"]["icon_d2"] = _points("icon_d2", 48)
    models["forecast"]["ecmwf_ifs"] = _points("ecmwf_ifs", 120)
    chosen = sources.parse({"forecast": [{"model": "icon_d2", "until_h": 24}, "ecmwf_ifs"]})
    out = chain.forecast(_place(POZNAN, chosen), 100)

    by_hour = {p.time: p.source for p in out["points"]}
    now = _now()
    assert by_hour[now + 24 * HOUR] == "icon_d2"
    assert by_hour[now + 25 * HOUR] == "ecmwf_ifs"
    names = [s["model"] for s in out["sources"]["segments"]]
    assert names == ["icon_d2", "ecmwf_ifs"]
    assert out["sources"]["segments"][0]["hours"] == 25


@pytest.mark.parametrize("zone, lat_lon", [
    ("Asia/Kolkata", (18.52, 73.86)), ("Australia/Adelaide", (-34.93, 138.6)),
    ("America/St_Johns", (47.56, -52.71)), ("Asia/Kathmandu", (27.72, 85.32)),
])
def test_a_place_off_the_full_hour_gets_every_hour(models, zone, lat_lon):
    """Midnight there is not on a full hour in UTC, where the models' values are."""
    models["forecast"]["ecmwf_ifs"] = _points("ecmwf_ifs", 80, start=_now() - 30 * HOUR)
    place = replace(_place(lat_lon, sources.parse({"forecast": ["ecmwf_ifs"]})), timezone=zone)
    times = [p.time for p in chain.forecast(place, 24)["points"]]
    assert times[-1] == _now() + 24 * HOUR
    assert times == [times[0] + HOUR * n for n in range(len(times))]
    first = times[0].astimezone(ZoneInfo(zone))
    assert first.date() == _now().astimezone(ZoneInfo(zone)).date() and first.hour == 0


def test_a_model_outside_its_domain_is_skipped_and_said_so(models):
    models["forecast"]["ecmwf_ifs"] = _points("ecmwf_ifs", 48)
    chosen = sources.parse({"forecast": ["icon_d2", "ecmwf_ifs"]})
    out = chain.forecast(_place(WARSAW, chosen), 24)
    assert {p.source for p in out["points"]} == {"ecmwf_ifs"}
    assert out["sources"]["skipped"][0]["model"] == "icon_d2"
    assert "icon_d2" not in models["calls"]  # nothing fetched for it


def test_a_failing_model_hands_over_and_is_reported(models):
    models["fail"].add("icon_eu")
    models["forecast"]["ecmwf_ifs"] = _points("ecmwf_ifs", 48)
    out = chain.forecast(_place(WARSAW, sources.parse({"forecast": ["icon_eu", "ecmwf_ifs"]})), 24)
    assert {p.source for p in out["points"]} == {"ecmwf_ifs"}
    assert out["sources"]["problems"] == ["DWD ICON-EU unavailable"]


def test_no_model_at_all_is_an_error(models):
    models["fail"].add("icon_eu")
    with pytest.raises(RuntimeError, match="no model"):
        chain.forecast(_place(WARSAW, sources.parse({"forecast": ["icon_eu"]})), 24)


def test_later_models_are_not_fetched_while_the_first_covers_everything(models):
    models["forecast"]["icon_eu"] = _points("icon_eu", 72, start=_now() - 30 * HOUR)
    out = chain.forecast(_place(WARSAW, sources.parse({"forecast": ["icon_eu", "ecmwf_ifs"]})), 24)
    assert models["calls"] == ["icon_eu"]
    assert {p.source for p in out["points"]} == {"icon_eu"}


def test_fill_supplies_what_a_model_lacks_and_never_overwrites(models):
    models["forecast"]["ecmwf_aifs"] = _points("ecmwf_aifs", 24, wind_gust=None, temperature=10.0)
    models["forecast"]["ecmwf_ifs"] = _points("ecmwf_ifs", 24, wind_gust=14.0, temperature=99.0)
    chosen = sources.parse({"forecast": ["ecmwf_aifs"], "fill": ["ecmwf_ifs"]})
    out = chain.forecast(_place(WARSAW, chosen), 12)
    point = next(p for p in out["points"] if p.time == _now())
    assert point.wind_gust == 14.0
    assert point.temperature == 10.0
    assert point.source == "ecmwf_aifs"
    fills = out["sources"]["fills"]
    assert fills and fills[0]["variable"] == "wind_gust" and fills[0]["model"] == "ecmwf_ifs"
    # The cached answer the point came from is untouched.
    assert models["forecast"]["ecmwf_aifs"][0].wind_gust is None


def test_rain_probability_comes_from_the_ensemble(models):
    now = _now()
    models["forecast"]["icon_eu"] = _points("icon_eu", 24, precipitation=0.4)
    models["probability"]["icon_eu_eps"] = {now + HOUR * n: 35.0 for n in range(24)}
    chosen = sources.parse({"forecast": ["icon_eu"], "probability": ["icon_eu_eps"]})
    out = chain.forecast(_place(WARSAW, chosen), 12)
    point = next(p for p in out["points"] if p.time == now)
    assert point.precipitation_prob == 35.0
    segment = out["sources"]["probability"][0]
    assert segment["model"] == "icon_eu_eps" and segment["members"] == 40
    assert segment["run_confirmed"] is False


def test_mosmix_keeps_its_own_probability_unless_told_otherwise(models, monkeypatch):
    now = _now()
    monkeypatch.setattr(
        mosmix, "fetch_station",
        lambda *a, **k: {"points": _points("mosmix", 48, precipitation_prob=20.0), "issued": now,
                         "station_name": "POZNAN", "extremes": {}},
    )
    models["probability"]["icon_d2_eps"] = {now + HOUR * n: 80.0 for n in range(48)}
    keep = sources.parse({"forecast": ["mosmix"], "probability": ["icon_d2_eps"]})
    out = chain.forecast(_place(POZNAN, keep, station_id="12330"), 24)
    assert next(p for p in out["points"] if p.time == now).precipitation_prob == 20.0
    assert out["sources"]["own_probability"] == ["mosmix"]

    replace = sources.parse({"forecast": ["mosmix"], "probability": ["icon_d2_eps"],
                             "replace_own_probability": True})
    out = chain.forecast(_place(POZNAN, replace, station_id="12330"), 24)
    assert next(p for p in out["points"] if p.time == now).precipitation_prob == 80.0


def test_mosmix_alone_is_the_mosmix_answer_itself(monkeypatch):
    # A European station: gusts, rain and its probability all there.
    points = _points("mosmix", 24, precipitation_prob=10.0)
    answer = {"points": points, "issued": _now(), "station_name": "HAMBURG-FU.", "extremes": {"x": 1}}
    monkeypatch.setattr(mosmix, "fetch_forecast", lambda *a, **k: answer)
    out = chain.forecast(_place(HAMBURG, None, station_id="10147", is_venue=True), 24)
    assert out["points"] is points
    assert out["extremes"] == {"x": 1}
    assert out["sources"]["mosmix_only"] is True
    assert out["sources"]["segments"][0]["model"] == "mosmix"


def test_a_broken_default_chain_falls_back_to_mosmix(monkeypatch):
    monkeypatch.setattr(settings, "sources", {"forecast": ["no_such_model"]})
    assert chain.default_sources().mosmix_only
    monkeypatch.setattr(settings, "sources", {"forecast": ["icon_eu"]})
    assert [l.model for l in chain.default_sources().forecast] == ["icon_eu"]


# ---------------------------------------------------------------- the index


def test_a_forecast_rain_hour_without_probability_is_not_called_measured():
    at = datetime(2026, 9, 4, 14, tzinfo=timezone.utc)
    common = dict(time=at, temperature=15.0, humidity=70.0, wind_speed=2.0, precipitation=1.0)
    forecast = fsi.compute(WeatherPoint(source="icon_eu", **common))
    observed = fsi.compute(WeatherPoint(source="poi", **common))
    # Both count the rain as certain, so the score is the same...
    assert forecast.score == observed.score
    # ...but only the station report says it was measured.
    assert "measured" in observed.subscores["precipitation"]["reason"]
    assert "no probability" in forecast.subscores["precipitation"]["reason"]


# ---------------------------------------------------------------- events and pages


def _today() -> date:
    return datetime.now(timezone.utc).astimezone(events.ZoneInfo("Europe/Warsaw")).date()


@pytest.fixture
def catalogue_file(tmp_path, monkeypatch):
    def write(*entries):
        path = tmp_path / "events.json"
        path.write_text(json.dumps({"events": list(entries)}), encoding="utf-8")
        monkeypatch.setattr(settings.events, "file", str(path))
        events._loaded.update({"mtime": None, "path": None, "events": []})
        events.clear_cache()

    yield write
    events._loaded.update({"mtime": None, "path": None, "events": []})
    events.clear_cache()


@pytest.fixture
def quiet_dwd(monkeypatch):
    cache.clear()
    service._no_observations.clear()
    monkeypatch.setattr(pollen, "at_point", lambda *a, **k: [])
    monkeypatch.setattr(dwd_warnings, "fetch_warnings", lambda *a, **k: [])

    def no_poi(*a, **k):
        raise LookupError("no POI report")

    monkeypatch.setattr(observations, "fetch_current", no_poi)
    monkeypatch.setattr(observations, "fetch_recent", lambda *a, **k: [])
    yield
    cache.clear()


def _warsaw_meet(**extra):
    day = (_today() + timedelta(days=2)).isoformat()
    entry = {
        "slug": "warsaw-meet",
        "name": "Warsaw Meet",
        "kind": "meet",
        "start": f"{day}T12:00",
        "end": f"{day}T18:00",
        "timezone": "Europe/Warsaw",
        "location": {"name": "Park", "city": "Warszawa", "country": "PL",
                     "latitude": WARSAW[0], "longitude": WARSAW[1]},
        "sources": {"forecast": ["icon_d2", "icon_eu", "ecmwf_ifs"], "probability": ["icon_eu_eps", "ecmwf_ens"]},
    }
    entry.update(extra)
    return entry


def test_an_event_reads_its_own_chain(catalogue_file):
    catalogue_file(_warsaw_meet())
    event = events.get("warsaw-meet")
    assert [l.model for l in event.chain().forecast] == ["icon_d2", "icon_eu", "ecmwf_ifs"]
    assert event.sources_error == ""


def test_a_typo_in_an_events_chain_falls_back_to_the_default(catalogue_file):
    catalogue_file(_warsaw_meet(sources={"forecast": ["icon_eu_typo"]}))
    event = events.get("warsaw-meet")
    assert event is not None  # still listed
    assert event.chain().mosmix_only
    assert "icon_eu_typo" in event.sources_error


def test_an_event_page_says_which_models_and_credits_them(catalogue_file, quiet_dwd, models):
    now = _now()
    models["forecast"]["icon_eu"] = _points("icon_eu", 24 * 6, start=now - 30 * HOUR)
    models["forecast"]["ecmwf_ifs"] = _points("ecmwf_ifs", 24 * 12, start=now - 30 * HOUR)
    models["probability"]["icon_eu_eps"] = {now + HOUR * n: 10.0 for n in range(-30, 24 * 5)}
    models["probability"]["ecmwf_ens"] = {now + HOUR * n: 10.0 for n in range(-30, 24 * 12)}
    catalogue_file(_warsaw_meet())

    body = TestClient(app).get("/api/summary", params={"event": "warsaw-meet"}).json()
    used = [s["model"] for s in body["sources"]["segments"]]
    assert used[0] == "icon_eu" and "icon_d2" not in used
    assert body["sources"]["skipped"][0]["model"] == "icon_d2"
    texts = [c["text"] for c in body["credits"]]
    assert texts[0] == "Deutscher Wetterdienst (DWD)"
    assert any("Open-Meteo" in t for t in texts)
    assert "ECMWF" in body["attribution"] or "ICON-EU" in body["attribution"]
    assert body["event"]["days"]


def test_the_venue_page_is_unchanged_with_the_default_chain(quiet_dwd, monkeypatch):
    now = _now()
    monkeypatch.setattr(
        mosmix, "fetch_forecast",
        lambda *a, **k: {"points": _points("mosmix", 48, precipitation_prob=5.0), "issued": now,
                         "station_name": "HAMBURG-FU.", "extremes": {}},
    )
    body = TestClient(app).get("/api/summary").json()
    assert body["attribution"] == "Data: Deutscher Wetterdienst (DWD) OpenData"
    assert body["sources"]["mosmix_only"] is True
    assert [c["text"] for c in body["credits"]] == ["Deutscher Wetterdienst (DWD)"]


# ---------------------------------------------------------------- interpolated hours


def test_hours_beyond_a_models_hourly_output_are_marked_interpolated():
    run = _now() - 6 * HOUR
    times = [run + HOUR * n for n in range(0, 100)]
    marked = openmeteo.interpolated(catalogue.get("icon_eu"), times, run)
    assert run + 78 * HOUR not in marked and run + 79 * HOUR in marked
    assert openmeteo.interpolated(catalogue.get("icon_d2"), times, run) == frozenset()
    # ECMWF ENS is 3-hourly from the start: every hour is filled in.
    assert len(openmeteo.interpolated(catalogue.get("ecmwf_ens"), times, run)) == len(times) - 1


def test_the_chains_order_decides_even_for_an_interpolated_hour(models, monkeypatch):
    """ICON-EU is 3-hourly after 78 h, ECMWF after 90 h, GFS hourly to 120 h:
    until 2026-12-26 that gave ICON-EU, ECMWF, GFS and ECMWF again."""
    now = _now()
    reach = {"icon_eu": (120, 72), "ecmwf_ifs": (360, 84), "gfs": (384, 114)}
    for model_id, (hours, _) in reach.items():
        models["forecast"][model_id] = _points(model_id, hours, start=now - 6 * HOUR)
    original = openmeteo.fetch

    def fetch(model, lat, lon, hours):
        result = original(model, lat, lon, hours)
        cut = now + reach[model.id][1] * HOUR
        result["interpolated"] = frozenset(p.time for p in result["points"] if p.time > cut)
        return result

    monkeypatch.setattr(openmeteo, "fetch", fetch)
    out = chain.forecast(_place(WARSAW, sources.parse({"forecast": ["icon_eu", "ecmwf_ifs", "gfs"]})), 190)
    segments = out["sources"]["segments"]
    assert [(s["model"], s["interpolated"]) for s in segments] == [
        ("icon_eu", False), ("icon_eu", True), ("ecmwf_ifs", True),
    ]


def test_dwd_models_read_their_run_from_the_native_dataset():
    # The older Open-Meteo ids stopped updating on 2026-10-06.
    for model_id in ("icon_d2", "icon_eu", "icon_d2_eps", "icon_eu_eps"):
        assert catalogue.get(model_id).meta.endswith("_native")


CHICAGO = (41.9795, -87.8626)


def _blank_station(monkeypatch, hours=48):
    """MOSMIX outside Europe (72530 Chicago): no gusts, rain or probability."""
    now = _now()
    monkeypatch.setattr(
        mosmix, "fetch_station",
        lambda *a, **k: {"points": _points("mosmix", hours, wind_gust=None, precipitation=None),
                         "issued": now, "station_name": "CHICAGO", "extremes": {}},
    )
    return now


def test_a_station_with_blanks_is_filled_from_ecmwf(models, monkeypatch):
    now = _blank_station(monkeypatch)
    models["forecast"]["ecmwf_ifs"] = _points("ecmwf_ifs", 48, wind_gust=12.0, precipitation=0.8)
    models["probability"]["ecmwf_ens"] = {now + HOUR * n: 70.0 for n in range(48)}
    out = chain.forecast(_place(CHICAGO, None, station_id="72530"), 24)

    hour = next(p for p in out["points"] if p.time == now)
    assert hour.source == "mosmix"  # MOSMIX still leads
    assert (hour.wind_gust, hour.precipitation, hour.precipitation_prob) == (12.0, 0.8, 70.0)
    assert hour.wind_speed == 3.0  # never replaced
    assert out["sources"]["mosmix_only"] is False
    filled = {f["variable"]: f["model"] for f in out["sources"]["fills"]}
    assert filled["wind_gust"] == filled["precipitation"] == "ecmwf_ifs"
    assert out["sources"]["probability"][0]["model"] == "ecmwf_ens"
    credited = " ".join(c["text"] for c in out["sources"]["credits"])
    assert "ECMWF" in credited


def test_a_chosen_fill_beats_the_stand_ins(models, monkeypatch):
    _blank_station(monkeypatch)
    models["forecast"]["gfs"] = _points("gfs", 48, wind_gust=9.0, precipitation=0.2)
    models["probability"]["ecmwf_ens"] = {}
    chosen = sources.parse({"forecast": ["mosmix"], "fill": ["gfs"]})
    out = chain.forecast(_place(CHICAGO, chosen, station_id="72530"), 24)
    assert {f["model"] for f in out["sources"]["fills"]} == {"gfs"}
    assert "ecmwf_ifs" not in models["calls"]


def test_a_full_station_fetches_no_stand_in(models, monkeypatch):
    now = _now()
    monkeypatch.setattr(
        mosmix, "fetch_station",
        lambda *a, **k: {"points": _points("mosmix", 48, precipitation_prob=5.0), "issued": now,
                         "station_name": "POZNAN", "extremes": {}},
    )
    out = chain.forecast(_place(POZNAN, None, station_id="12330"), 24)
    assert out["sources"]["mosmix_only"] is True
    assert models["calls"] == []


# ---------------------------------------------------------------- conformal and rotated domains (2026-12-22)
# Each case was checked against Open-Meteo's answers on 2026-12-22.


@pytest.mark.parametrize(
    "model_id, inside, outside",
    [
        ("hrrr", [(39.1, -94.6), (49.28, -123.12), (25.2, -97.5)], [(23.5, -97.5), (53.4, -97.5), (21.3, -157.8)]),
        ("nbm", [(23.7, -97.9), (56.1, -99.0)], [(21.5, -97.8), (58.0, -99.1)]),
        ("gem_hrdps", [(43.65, -79.38), (66.3, -80.0), (40.7, -96.8)], [(39.1, -97.4), (37.1, -54.2), (25.8, -80.2)]),
        ("gem_hrdps_west", [(49.28, -123.12), (57.8, -125.0)], [(58.4, -125.5), (43.65, -79.38)]),
        ("gem_rdps", [(19.43, -99.13), (52.5, 13.4), (61.2, -149.9)], [(6.6, -93.9), (26.6, -162.0)]),
        ("jma_msm", [(35.68, 139.69), (25.03, 121.56)], [(39.9, 116.4), (22.3, 114.2)]),
    ],
)
def test_projected_domains_match_open_meteo(model_id, inside, outside):
    model = catalogue.get(model_id)
    for lat, lon in inside:
        assert model.covers(lat, lon)[0], (model_id, lat, lon)
    for lat, lon in outside:
        assert not model.covers(lat, lon)[0], (model_id, lat, lon)


def test_projections_go_there_and_back():
    x, y = catalogue.lcc_xy(38.5, 38.5, -97.5, 39.1, -94.6)
    assert catalogue.lcc_latlon(38.5, 38.5, -97.5, x, y) == pytest.approx((39.1, -94.6), abs=1e-6)
    r = catalogue.rotate(36.0885, 65.305, 43.65, -79.38)
    assert catalogue.unrotate(36.0885, 65.305, *r) == pytest.approx((43.65, -79.38), abs=1e-6)


def test_a_projected_outline_closes_around_the_domain():
    edge = catalogue.outline(catalogue.get("hrrr"), per_side=8)
    assert len(edge) == 32
    lats = [p[0] for p in edge]
    assert min(lats) == pytest.approx(21.14, abs=0.05) and max(lats) == pytest.approx(52.62, abs=0.1)


def test_a_model_with_only_past_hours_is_no_working_model():
    now = _now()
    assert openmeteo.has_future([now - 3 * HOUR, now], now=now)
    assert not openmeteo.has_future([now - 30 * HOUR, now - 2 * HOUR], now=now)


# ---------------------------------------------------------------- local weather laws (2026-12-22)


def _abroad(lat_lon, country, chain_sources, tz="Asia/Tokyo") -> Place:
    lat, lon = lat_lon
    return Place(name="Abroad", latitude=lat, longitude=lon, timezone=tz, station_id="",
                 sources=chain_sources, country=country)


TOKYO = (35.6895, 139.6917)


def test_where_only_the_national_service_may_forecast_nothing_is_fetched(models):
    chosen = sources.parse({"forecast": ["ecmwf_ifs"]})
    for country in ("CN", "TW"):
        out = chain.forecast(_abroad((25.03, 121.56), country, chosen, "Asia/Taipei"), 24)
        assert out["points"] == [] and out["sources"] is None
        assert out["restricted"]["mode"] in ("none", "official") and out["restricted"]["forecast_home"]
    assert models["calls"] == []


def test_japan_gets_one_model_unchanged_never_stitched_or_filled(models):
    # The first model runs out after 12 hours and lacks gusts: elsewhere the
    # second would take over and fill them; in Japan it stays one model.
    models["forecast"]["jma_msm"] = _points("jma_msm", 12, wind_gust=None)
    models["forecast"]["ecmwf_ifs"] = _points("ecmwf_ifs", 48, wind_gust=20.0)
    models["probability"]["ecmwf_ens"] = {}
    chosen = sources.parse({"forecast": ["jma_msm", "ecmwf_ifs"], "fill": ["ecmwf_ifs"],
                            "probability": ["ecmwf_ens"]})
    out = chain.forecast(_abroad(TOKYO, "JP", chosen), 24)
    assert {p.source for p in out["points"]} == {"jma_msm"}
    assert all(p.wind_gust is None for p in out["points"])
    assert out["sources"]["relay"] is True and out["sources"]["fills"] == []
    assert [s["model"] for s in out["sources"]["segments"]] == ["jma_msm"]
    assert models["calls"] == ["jma_msm"]
    # The same chain in the US stitches as ever.
    out = chain.forecast(_abroad((40.7, -74.0), "US", chosen, "America/New_York"), 24)
    assert "ecmwf_ifs" in {p.source for p in out["points"]}


def test_japan_falls_to_the_next_model_only_when_the_first_gives_nothing(models):
    models["fail"].add("jma_msm")
    models["forecast"]["ecmwf_ifs"] = _points("ecmwf_ifs", 48)
    out = chain.forecast(_abroad(TOKYO, "JP", sources.parse({"forecast": ["jma_msm", "ecmwf_ifs"]})), 24)
    assert {p.source for p in out["points"]} == {"ecmwf_ifs"}
    assert out["sources"]["problems"] == [f"{catalogue.get('jma_msm').name} unavailable"]


# ---------------------------------------------------------------- a busy Open-Meteo (2026-12-23)


class _Answer:
    def __init__(self, status, payload):
        self.status_code, self._payload = status, payload

    def json(self):
        return self._payload


@pytest.fixture
def two_runs(monkeypatch):
    """Open-Meteo with a run that moves on and an answer that can be spoilt."""
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    state = {"init": now - timedelta(hours=6), "status": 200, "reason": "The service is overloaded", "now": now}
    good = {"hourly": {"time": [int((now + timedelta(hours=h)).timestamp()) for h in range(24)],
                       "temperature_2m": [5.0] * 24, "dew_point_2m": [2.0] * 24}}

    class _Session:
        def get(self, url, params=None, timeout=None):
            if state["status"] == 200:
                return _Answer(200, good)
            return _Answer(state["status"], {"error": True, "reason": state["reason"]})

    monkeypatch.setattr(openmeteo, "get_session", lambda: _Session())
    monkeypatch.setattr(openmeteo, "run_info",
                        lambda model: {"init": state["init"], "available": None, "confirmed": True})
    openmeteo.forecast_cache.clear()
    openmeteo._last_run.clear()
    yield state
    openmeteo.forecast_cache.clear()
    openmeteo._last_run.clear()


@pytest.mark.parametrize("status", [429, 503])
def test_a_new_run_that_will_not_load_leaves_the_one_before_it(two_runs, status, caplog):
    model = catalogue.get("icon_eu")
    first = openmeteo.fetch(model, 53.561, 9.986, 24)
    old = two_runs["init"]
    two_runs.update(init=two_runs["now"] - timedelta(hours=3), status=status)
    with caplog.at_level("WARNING"):
        held = openmeteo.fetch(model, 53.561, 9.986, 24)
    assert held is first and held["issued"] == old
    assert not [r for r in caplog.records if r.levelname == "ERROR"]
    # Not kept as the new run's: the next request gets the real one.
    two_runs["status"] = 200
    assert openmeteo.fetch(model, 53.561, 9.986, 24)["issued"] == two_runs["init"]


def test_without_an_earlier_run_a_busy_open_meteo_is_still_an_error(two_runs):
    two_runs["status"] = 503
    with pytest.raises(openmeteo.Busy):
        openmeteo.fetch(catalogue.get("icon_eu"), 53.561, 9.986, 24)


def test_a_refusal_is_not_papered_over_with_the_run_before(two_runs):
    model = catalogue.get("icon_eu")
    openmeteo.fetch(model, 53.561, 9.986, 24)
    two_runs.update(init=two_runs["now"] - timedelta(hours=3), status=400, reason="no such model")
    with pytest.raises(openmeteo.ProviderError):
        openmeteo.fetch(model, 53.561, 9.986, 24)


@pytest.mark.parametrize("model_id, inside, outside", [
    # Asked of Open-Meteo on 2026-12-26; the outside ones are in the old boxes.
    ("icon_d2", [(53.56, 9.99), (46.05, 14.5), (48.86, 2.35), (52.4, 16.9)], [(50.29, 19.0), (57.5, -3.4), (44.0, -2.5)]),
    ("arome_france", [(48.86, 2.35), (40.4, -3.7), (52.47, 13.27)], [(38.72, -9.14), (48.19, 14.9), (46.05, 14.5)]),
])
def test_the_real_domains_of_icon_d2_and_arome(model_id, inside, outside):
    model = catalogue.get(model_id)
    assert all(model.covers(*p)[0] for p in inside)
    assert not any(model.covers(*p)[0] for p in outside)
