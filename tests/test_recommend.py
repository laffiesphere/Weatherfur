"""The best chain per region (app/providers/regions.toml, recommend.py, 2026-12-26)."""

from __future__ import annotations

import json

import pytest

from app import cli, content
from app.cons import instance
from app.mapping import maps
from app.config import settings
from app.dwd import stations
from app.providers import catalogue, recommend, sources
from app.providers.chain import default_sources

HAMBURG = (53.56, 9.99, "DE")
CHICAGO = (41.98, -87.86, "US")
AREA = [50.0, 5.0, 56.0, 15.0]


@pytest.fixture(autouse=True)
def a_station_near(monkeypatch):
    monkeypatch.setattr(stations, "nearest", lambda lat, lon, max_km=60: (object(), 5.0))


@pytest.fixture
def no_config_chain(monkeypatch):
    monkeypatch.setattr(settings, "sources", {})


def ids(chain, part="forecast"):
    return [link.model for link in getattr(chain, part)]


@pytest.mark.parametrize("place, region, forecast", [
    (HAMBURG, "central_europe", ["icon_d2", "icon_eu", "ecmwf_ifs", "mosmix"]),
    ((48.21, 16.37, "AT"), "central_europe", ["icon_d2", "icon_eu", "ecmwf_ifs", "mosmix"]),
    ((50.29, 19.0, "PL"), "europe", ["icon_eu", "ecmwf_ifs", "mosmix"]),  # Katowice: outside ICON-D2
    ((48.86, 2.35, "FR"), "france_iberia", ["arome_france", "icon_eu", "ecmwf_ifs", "mosmix"]),
    ((38.72, -9.14, "PT"), "europe", ["icon_eu", "ecmwf_ifs", "mosmix"]),  # Lisbon: outside AROME
    ((52.45, -1.71, "GB"), "britain", ["ukmo_ukv", "icon_eu", "ecmwf_ifs", "mosmix"]),
    ((59.33, 18.07, "SE"), "europe", ["icon_eu", "ecmwf_ifs", "mosmix"]),  # never Canada's RDPS
    (CHICAGO, "united_states", ["hrrr", "rrfs", "ecmwf_ifs", "mosmix"]),
    ((49.28, -123.1, "CA"), "canada", ["gem_hrdps", "gem_rdps", "ecmwf_ifs", "mosmix"]),
    ((-37.75, 145.0, "AU"), "world", ["ecmwf_ifs", "mosmix"]),
    ((-23.55, -46.63, "BR"), "world", ["ecmwf_ifs", "mosmix"]),
    ((35.69, 139.75, "JP"), "japan", ["ecmwf_ifs"]),  # one model unchanged, by law
])
def test_each_region_gets_models_that_reach_it(place, region, forecast):
    assert recommend.region_of(*place).id == region
    chain = recommend.chain_for(*place)
    assert ids(chain) == forecast
    # Each model but the backup tells hours the one before it does not.
    ends = [link.until_h or catalogue.get(link.model).horizon_h for link in chain.forecast if link.model != "mosmix"]
    assert ends == sorted(set(ends))
    assert ends[-1] == 360  # the whole forecast, whatever the region
    for model_id in ids(chain) + ids(chain, "probability"):
        assert model_id == "mosmix" or catalogue.get(model_id).covers(*place[:2])[0]
    assert all(catalogue.get(m).members >= 10 for m in ids(chain, "probability"))
    if place[2] != "JP":  # no ensemble there: it would be a second model
        assert chain.warnings() == []
    assert sources.parse(chain.to_dict()) == chain


def test_every_place_on_earth_has_a_chain():
    for lat in range(-85, 86, 17):
        for lon in range(-180, 180, 24):
            assert "ecmwf_ifs" in ids(recommend.chain_for(lat, lon, "XX"))


def test_icon_eu_hands_over_where_its_hourly_steps_end():
    link = recommend.chain_for(*HAMBURG).forecast[1]
    model = catalogue.get("icon_eu")
    assert (link.model, link.until_h) == ("icon_eu", model.hourly_until_h)


def test_an_event_without_a_country_gets_it_from_the_borders():
    assert recommend.region_of(52.45, -1.71, "").id == "britain"


def test_without_a_station_gfs_is_the_backup(monkeypatch):
    monkeypatch.setattr(stations, "nearest", lambda lat, lon, max_km=60: (None, None))
    assert ids(recommend.chain_for(-37.75, 145.0, "AU")) == ["ecmwf_ifs", "gfs"]


def test_a_retired_model_leaves_its_region_the_next(monkeypatch):
    real = recommend._reaches
    monkeypatch.setattr(recommend, "_reaches", lambda m, lat, lon: m != "hrrr" and real(m, lat, lon))
    assert ids(recommend.chain_for(*CHICAGO)) == ["rrfs", "ecmwf_ifs", "mosmix"]


def test_a_broken_table_still_leaves_a_forecast(monkeypatch):
    def broken(*_place):
        raise LookupError("no region")

    monkeypatch.setattr(recommend, "chain_for", broken)
    assert recommend.automatic(*HAMBURG) == sources.DEFAULT


def test_automatic_unless_someone_chose(no_config_chain, monkeypatch):
    assert ids(default_sources(*HAMBURG))[0] == "icon_d2"
    assert ids(default_sources(*CHICAGO))[0] == "hrrr"
    monkeypatch.setattr(settings, "sources", {"forecast": ["gfs"]})
    assert ids(default_sources(*CHICAGO)) == ["gfs"]


def test_a_chain_by_hand_wins_and_automatic_beats_config(monkeypatch):
    monkeypatch.setattr(settings, "sources", {"forecast": ["gfs"]})
    hand = {"forecast": ["ecmwf_ifs"], "probability": ["ecmwf_ens"]}
    instance.save(AREA, ["ecmwf_ifs", "ecmwf_ens"], hand, furcasters_may_switch=True)
    assert not instance.automatic()
    assert ids(default_sources(*HAMBURG)) == ["ecmwf_ifs"]

    # Back to automatic, as a furcaster may: no chain at all.
    saved = instance.switch_chain({}, by="furcaster Test")
    assert saved["sources"] is None and instance.automatic() and instance.is_set_up()
    assert ids(default_sources(*HAMBURG))[0] == "icon_d2"
    assert instance.history()[0]["chain"] == "automatic, by region"
    # And the change can be taken back.
    instance.undo(0, by="admin")
    assert ids(default_sources(*HAMBURG)) == ["ecmwf_ifs"]


def test_automatic_needs_no_model_ticked():
    value = instance.save(AREA, [], {}, furcasters_may_switch=False)
    assert value["sources"] is None
    places = instance.places_in(AREA)
    assert set(instance.automatic_models(places)) <= set(value["allowed"])


def test_a_map_model_no_longer_allowed_does_not_block_a_save():
    kinds = {"temperature": "public"}
    maps.save({"models": ["icon_d2", "ukmo_global"], "kinds": kinds})
    instance.save(AREA, ["icon_d2", "icon_d2_eps"], {"forecast": ["icon_d2"], "probability": ["icon_d2_eps"]}, furcasters_may_switch=False)
    saved = maps.save({"models": ["icon_d2", "ukmo_global"], "kinds": kinds})
    assert saved["models"] == ["icon_d2"] and saved["default_model"] == ""
    with pytest.raises(maps.MapsError):  # a new one still has to be allowed first
        maps.save({"models": ["icon_d2", "gfs"], "kinds": kinds})


def test_the_check_command_names_the_chain_the_site_uses(capsys, tmp_path):
    """It said "automatic" beside a chain set by hand (found on live, 2026-12-26)."""
    config_file, events_file = tmp_path / "config.json", tmp_path / "events.json"
    events_file.write_text(json.dumps({"events": [{
        "slug": "hh", "name": "Hamburg Con", "start": "2027-08-18", "end": "2027-08-22", "timezone": "Europe/Berlin",
        "location": {"name": "CCH", "city": "Hamburg", "country": "DE", "latitude": HAMBURG[0], "longitude": HAMBURG[1]},
    }]}))

    def printed(config_sources=None):
        config_file.write_text(json.dumps({"sources": config_sources} if config_sources else {}))
        cli.main(["check", "--config", str(config_file), "--events", str(events_file)])
        return capsys.readouterr().out

    assert "default chain: automatic, by region" in printed()
    assert not content.path().exists()  # a check leaves no database behind
    assert "default chain: gfs (config.json)" in printed({"forecast": ["gfs"]})

    hand = {"forecast": ["ecmwf_ifs"], "probability": ["ecmwf_ens"]}
    instance.save(AREA, ["ecmwf_ifs", "ecmwf_ens"], hand, furcasters_may_switch=False)
    out = printed({"forecast": ["gfs"]})
    assert "default chain: ecmwf_ifs (set in the admin)" in out
    assert "hh: ecmwf_ifs; probability ecmwf_ens" in out

    instance.save(AREA, [], {}, furcasters_may_switch=False)
    out = printed({"forecast": ["gfs"]})
    assert "default chain: automatic, by region" in out and "hh: icon_d2 → icon_eu" in out
