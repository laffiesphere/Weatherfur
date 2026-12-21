"""The admin's two site switches (2026-12-21, app/switches.py).

The WeatherFur API: off, the weather data under /api/v1, /openapi.json and the
API pages answer 404, while the site's own pages, the hub's manifest, the
furcasters' warning feeds and the stations' readings go on. Low spec mode:
the downloads a visitor can do without stop, the forecast does not.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import content, longrange, switches
from app.config import settings
from app.dwd import radar
from app.main import app
from app.providers import catalogue, openmeteo, usage
from tests.test_admin import W, admin_client
from tests.test_longrange import far_event  # noqa: F401 - a fixture


@pytest.fixture(autouse=True)
def _fresh_switches():
    switches.reset_cache()
    yield
    switches.reset_cache()


# ---------------------------------------------------------------- storage


def test_defaults_are_api_on_and_low_spec_off():
    assert switches.public_api() is True
    assert switches.low_spec() is False
    assert content.get_meta(switches.KEY) is None


def test_saving_one_switch_keeps_the_other_and_says_who():
    switches.save(low_spec=True, by="admin")
    value = switches.get(force=True)
    assert value["low_spec"] is True and value["public_api"] is True
    assert value["low_spec_by"] == "admin" and value["low_spec_since"]
    switches.save(public_api=False)
    value = switches.get(force=True)
    assert value["low_spec"] is True and value["public_api"] is False


def test_a_broken_entry_falls_back_to_the_defaults():
    content.set_meta(switches.KEY, "not json")
    assert switches.get(force=True)["public_api"] is True
    content.set_meta(switches.KEY, '{"public_api": "no", "low_spec": 1}')
    value = switches.get(force=True)
    assert value["public_api"] is True and value["low_spec"] is False


def test_config_json_switch_still_wins(monkeypatch):
    monkeypatch.setattr(settings.api, "public_api_enabled", False)
    assert switches.public_api() is False


# ---------------------------------------------------------------- the WeatherFur API


def test_the_admin_switches_the_api_off_and_on():
    client = admin_client()
    assert client.get("/admin/api/switches").json()["public_api"] is True
    response = client.put("/admin/api/switches", json={"public_api": False}, headers=W)
    assert response.status_code == 200, response.text
    assert response.json()["public_api"] is False and response.json()["low_spec"] is False
    assert client.get("/api/v1/scale").status_code == 404
    client.put("/admin/api/switches", json={"public_api": True}, headers=W)
    assert client.get("/api/v1/scale").status_code == 200


def test_switches_need_the_admin():
    client = TestClient(app)
    assert client.get("/admin/api/switches").status_code in (401, 403)
    assert client.put("/admin/api/switches", json={"public_api": False}, headers=W).status_code in (401, 403)
    assert switches.public_api() is True


def test_off_the_weather_data_and_its_pages_answer_404():
    switches.save(public_api=False)
    client = TestClient(app)
    for path in ("/api/v1/fsi", "/api/v1/forecast", "/api/v1/point?lat=53.5&lon=10", "/api/v1/overview", "/openapi.json"):
        response = client.get(path)
        assert response.status_code == 404, path
        assert response.json() == {"detail": "The WeatherFur API is switched off on this site.", "api": "off"}
    for path in ("/api-docs", "/docs", "/api-docs.html", "/reference.html"):
        response = client.get(path, headers={"Accept": "text/html"})
        assert response.status_code == 404, path
        assert "text/html" in response.headers["content-type"]


def test_off_the_site_its_widget_and_its_neighbours_keep_working():
    switches.save(public_api=False)
    client = TestClient(app)
    # The widget is not the API; the site's own plumbing is not under /api/v1.
    assert client.get("/widget").status_code == 200
    assert client.get("/api/scale").status_code == 200
    nav = client.get("/api/nav").json()
    assert nav["api"] is False and nav["low_spec"] is False
    # The hub reads the manifest; the furcasters' feeds reach phones.
    assert client.get("/api/v1/manifest").status_code == 200
    for path in ("/api/v1/furcaster-warnings?event=nope", "/api/v1/furcaster-warnings.rss?event=nope"):
        response = client.get(path)
        is_json = response.headers["content-type"].startswith("application/json")
        assert not (is_json and response.json().get("api") == "off"), path
    # The venue's sensors keep reporting (their own router).
    assert client.get("/api/v1/measurements/latest").status_code == 200


def test_nav_says_the_api_is_on_by_default():
    assert TestClient(app).get("/api/nav").json()["api"] is True


def test_api_blocked_spares_the_exempt_paths():
    switches.save(public_api=False)
    assert switches.api_blocked("/api/v1/fsi")
    assert switches.api_blocked("/api/v1")
    assert not switches.api_blocked("/api/v1/manifest")
    assert not switches.api_blocked("/api/v1/furcaster-warnings.rss")
    assert not switches.api_blocked("/api/v1/measurements")
    assert not switches.api_blocked("/api/summary")
    assert not switches.api_blocked("/widget")


# ---------------------------------------------------------------- low spec


def test_low_spec_estimate_is_smaller():
    model = catalogue.get("icon_d2")
    normal = usage.openmeteo_cost(model, 3)
    lean = usage.openmeteo_cost(model, 3, low_spec=True)
    assert lean["calls_per_day"] <= normal["calls_per_day"]
    assert lean["mb_per_day"] < normal["mb_per_day"]
    hourly = next(m for m in catalogue.models().values() if m.update_h == 1 and m.family != "dwd_mosmix")
    assert usage.openmeteo_cost(hourly, 1, low_spec=True)["calls_per_day"] == 8
    est = usage.estimate((47.0, 5.5, 55.0, 15.0), ["icon_d2", "ecmwf_ifs"], 2, low_spec=True)
    assert est["low_spec"] is True
    assert est["openmeteo"]["mb_per_day"] < usage.estimate((47.0, 5.5, 55.0, 15.0), ["icon_d2", "ecmwf_ifs"], 2)["openmeteo"]["mb_per_day"]


def test_low_spec_checks_for_runs_less_often():
    assert openmeteo.meta_ttl() == openmeteo.META_TTL
    switches.save(low_spec=True)
    assert openmeteo.meta_ttl() == switches.LOW_SPEC_RUN_CHECK_S


def test_low_spec_leaves_out_opera_but_keeps_dwd():
    assert [s["id"] for s in radar.sources_for(53.56, 9.99)] == ["dwd", "opera"]
    switches.save(low_spec=True)
    assert [s["id"] for s in radar.sources_for(53.56, 9.99)] == ["dwd"]
    client = TestClient(app)
    assert client.get("/api/radar/opera").status_code == 404
    assert client.get("/tiles/opera/202612211200/6/34/20.png").status_code == 404


def test_low_spec_has_no_public_maps_but_says_why():
    switches.save(low_spec=True)
    client = TestClient(app)
    offer = client.get("/api/maps")
    assert offer.status_code == 200
    body = offer.json()
    assert body["models"] == [] and body["low_spec"] is True and body["pollen_on"] is False
    for path in ("/api/map.field?model=icon_d2&kind=clouds", "/api/map.png?model=icon_d2&kind=clouds", "/api/model.png"):
        assert client.get(path).status_code == 404, path


def test_low_spec_outlook_is_off_not_preparing(far_event):  # noqa: F811
    info = longrange.status(far_event, longrange.page_days(far_event))
    assert info["preparing"] is True
    switches.save(low_spec=True)
    info = longrange.status(far_event, longrange.page_days(far_event))
    assert info["preparing"] is False and info["available"] is False and info["low_spec"] is True


def test_low_spec_long_range_cycle_fetches_no_outlook(far_event, monkeypatch):  # noqa: F811
    from app.longrange import climate as clim
    from app.longrange import sources, state

    asked = []
    for name in ("ec46_weekly", "seas5_monthly", "ecmwf_chart"):
        monkeypatch.setattr(sources, name, lambda *a, _n=name, **k: asked.append(_n) or {})
    monkeypatch.setattr(clim, "fetch", lambda *a, **k: asked.append("climate"))
    monkeypatch.setattr(settings.longrange, "enabled", True)
    switches.save(low_spec=True)
    state.cycle(datetime.now(timezone.utc) + timedelta(seconds=1), say=lambda _m: None)
    assert "ec46_weekly" not in asked and "seas5_monthly" not in asked and "ecmwf_chart" not in asked
    # An event's own climate is fetched once ever and stays.
    assert "climate" in asked


def test_low_spec_climate_refresher_fetches_nothing(monkeypatch):
    from app.climate import cckp, data

    monkeypatch.setattr(settings.climate, "enabled", True)
    monkeypatch.setattr(cckp, "fetch", lambda *a, **k: pytest.fail("CCKP fetched in low spec mode"))
    switches.save(low_spec=True)
    assert data.cycle(say=lambda _m: None) == []


def test_low_spec_pauses_the_native_worker(monkeypatch):
    from app import worker as worker_module

    called = []
    monkeypatch.setattr(worker_module, "cycle", lambda *a, **k: called.append(1) or [])
    w = worker_module.Worker()
    switches.save(low_spec=True)
    # One pass of the loop, without its waits: the first is the start-up
    # pause, the second the one after the pass.
    waits = []
    monkeypatch.setattr(w._stop, "wait", lambda *_a: waits.append(1) or (len(waits) > 1 and w._stop.set()))
    w._loop()
    assert called == [] and w.paused == "low spec mode"
    assert w.status()["paused"] == "low spec mode"


def test_admin_low_spec_review_and_payload():
    client = admin_client()
    body = client.get("/admin/api/instance").json()
    assert body["switches"]["low_spec"] is False
    assert {item["key"] for item in body["switches"]["low_spec_off"]} >= {"maps", "opera", "longrange", "climate", "native", "runs"}
    assert body["low_spec"] is False
    review = dict(areas=body["areas"], allowed=["icon_d2", "ecmwf_ifs"], sources={"forecast": ["icon_d2", "ecmwf_ifs"]})
    normal = client.post("/admin/api/instance/review", json=review, headers=W).json()
    lean = client.post("/admin/api/instance/review", json={**review, "low_spec": True}, headers=W).json()
    assert lean["low_spec"] is True
    assert lean["estimate"]["openmeteo"]["mb_per_day"] < normal["estimate"]["openmeteo"]["mb_per_day"]
    # A review saves nothing.
    assert switches.low_spec() is False
    saved = client.put("/admin/api/switches", json={"low_spec": True}, headers=W).json()
    assert saved["low_spec"] is True and saved["public_api"] is True
    assert client.get("/api/nav").json()["low_spec"] is True


def test_low_spec_climate_place_without_data_says_off(far_event, monkeypatch):  # noqa: F811
    from app import climate
    from app.climate import normals, projection

    monkeypatch.setattr(settings.climate, "enabled", True)
    monkeypatch.setattr(projection, "compute", lambda *a, **k: None)
    assert climate.status(far_event)["preparing"] is True
    switches.save(low_spec=True)
    info = climate.status(far_event)
    assert info["preparing"] is False and info["disabled"] is True and info["low_spec"] is True
    monkeypatch.setattr(normals, "_read", lambda _p: None)
    started = []
    monkeypatch.setattr(normals.threading, "Thread", lambda *a, **k: started.append(1))
    body = normals.for_event(far_event)
    assert body == {"available": False, "preparing": False, "low_spec": True} and started == []
