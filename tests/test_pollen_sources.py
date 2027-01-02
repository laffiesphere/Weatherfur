"""Pollen beyond Germany (2026-11-29): CAMS Europe for the forecast and as
map parameters, and the admin's choice of source. Offline."""

from __future__ import annotations

from datetime import datetime, timezone

from app.mapping import maps
from app.providers import cams, openmeteo


def _fake_hourly(values):
    def fake_get(url, params):
        times = [f"2026-05-10T{h:02d}:00" for h in range(24)] + [f"2026-05-11T{h:02d}:00" for h in range(24)]
        hourly = {"time": times}
        for variable in cams.SPECIES.values():
            hourly[variable] = [values.get(variable, 0.0)] * 48
        return {"hourly": hourly}
    return fake_get


def test_cams_reads_like_dwd_heaviest_first(monkeypatch):
    from app.dwd.client import cache

    monkeypatch.setattr(cache, "get_or_fetch", lambda key, ttl, fetch: fetch())
    monkeypatch.setattr(openmeteo, "_get", _fake_hourly({"birch_pollen": 120.0, "grass_pollen": 12.0, "olive_pollen": 0.1}))
    readings = cams.at_point(41.39, 2.17, now=datetime(2026, 5, 10, 6, tzinfo=timezone.utc))
    assert [r["key"] for r in readings] == ["birch", "grasses"]  # olive: next to nothing
    assert readings[0]["level"] == "high" and readings[0]["warn"] is True
    assert readings[0]["source"] == "cams"


def test_cams_stays_in_europe():
    assert cams.at_point(40.44, -79.99) == []


def test_cams_is_a_map_model_with_six_pollen_parameters():
    model = maps.get_model("cams_europe")
    assert model in maps.map_models()
    pollen = [k for k, kind in maps.KINDS.items() if kind.group == "pollen"]
    assert sorted(pollen) == sorted(cams.SPECIES)
    legend = maps.legend("ragweed")
    assert [b["from"] for b in legend["bands"]][1:] == [3.0, 10.0, 25.0]


def test_cams_maps_need_no_allowing(monkeypatch):
    monkeypatch.setattr(maps, "_allowed_models", lambda: ["ecmwf_ifs"])
    monkeypatch.setattr(maps.content, "set_meta", lambda key, value: None)
    monkeypatch.setattr(maps, "current", lambda: {})
    maps.save({"models": ["ecmwf_ifs", "cams_europe"], "kinds": {"birch": "public"}})


def test_the_pollen_source_is_checked():
    import pytest

    from app.cons import instance

    assert instance._pollen_choice(None) == "auto"
    assert instance._pollen_choice("cams") == "cams"
    with pytest.raises(instance.InstanceError):
        instance._pollen_choice("google")
