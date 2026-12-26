"""The recommended chains (app/providers/recommend.py, 2026-12-26)."""

from __future__ import annotations

import pytest

from app.dwd import stations
from app.providers import catalogue, recommend, sources


@pytest.fixture(autouse=True)
def a_station_near(monkeypatch):
    monkeypatch.setattr(stations, "nearest", lambda lat, lon, max_km=60: (object(), 5.0))


def ids(chain, part="forecast"):
    return [link["model"] for link in chain[part]]


@pytest.mark.parametrize("place, forecast", [
    ((53.56, 9.99, "DE"), ["icon_d2", "icon_eu", "ecmwf_ifs", "mosmix"]),
    ((50.29, 19.0, "PL"), ["icon_eu", "ecmwf_ifs", "mosmix"]),  # Katowice: outside ICON-D2
    ((48.86, 2.35, "FR"), ["arome_france", "icon_eu", "ecmwf_ifs", "mosmix"]),
    ((52.45, -1.71, "GB"), ["ukmo_ukv", "icon_eu", "ecmwf_ifs", "mosmix"]),
    ((59.33, 18.07, "SE"), ["icon_eu", "ecmwf_ifs", "mosmix"]),  # never Canada's RDPS
    ((41.98, -87.86, "US"), ["hrrr", "rrfs", "ecmwf_ifs", "mosmix"]),
    ((49.28, -123.1, "CA"), ["gem_hrdps", "gem_rdps", "ecmwf_ifs", "mosmix"]),
    ((-37.75, 145.0, "AU"), ["ecmwf_ifs", "mosmix"]),
    ((35.69, 139.75, "JP"), ["ecmwf_ifs"]),  # one model unchanged, by law
])
def test_each_region_gets_models_that_reach_it(place, forecast):
    chain = recommend.for_place(*place)
    assert ids(chain) == forecast
    # Each model but the backup reaches further than the one before it.
    horizons = [catalogue.get(m).horizon_h for m in forecast if m != "mosmix"]
    assert horizons == sorted(set(horizons))
    for model_id in ids(chain) + ids(chain, "probability"):
        assert model_id == "mosmix" or catalogue.get(model_id).covers(*place[:2])[0]
    assert all(catalogue.get(m).members >= 10 for m in ids(chain, "probability"))
    if place[2] != "JP":  # no ensemble there: it would be a second model
        assert sources.parse(chain).warnings() == []


def test_without_a_station_gfs_is_the_backup(monkeypatch):
    monkeypatch.setattr(stations, "nearest", lambda lat, lon, max_km=60: (None, None))
    assert ids(recommend.for_place(-37.75, 145.0, "AU")) == ["ecmwf_ifs", "gfs"]


def test_one_chain_for_events_on_two_continents():
    chain = recommend.for_places([(53.56, 9.99, "DE"), (41.98, -87.86, "US")])
    assert ids(chain) == ["icon_d2", "hrrr", "rrfs", "icon_eu", "ecmwf_ifs", "mosmix"]
    assert recommend.for_places([]) is None
