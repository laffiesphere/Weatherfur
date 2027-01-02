"""City, country and DWD warning area from a pin (app/cons/placeinfo.py). Offline:
the two services are stubbed."""

from __future__ import annotations

import pytest

from app.cons import placeinfo


class _Response:
    def __init__(self, body, status=200):
        self._body = body
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._body


class _Session:
    def __init__(self, nominatim, dwd):
        self.nominatim, self.dwd, self.urls = nominatim, dwd, []

    def get(self, url, timeout=None):
        self.urls.append(url)
        answer = self.nominatim if "nominatim" in url else self.dwd
        if isinstance(answer, Exception):
            raise answer
        return _Response(answer)


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    placeinfo._cache.clear()
    monkeypatch.setattr(placeinfo, "_last_call", 0.0)


def _use(monkeypatch, nominatim, dwd, zone="Europe/Berlin"):
    session = _Session(nominatim, dwd)
    monkeypatch.setattr(placeinfo, "get_session", lambda: session)
    monkeypatch.setattr(placeinfo, "timezone_of", lambda lat, lon: zone)
    return session


def test_a_place_in_germany_gets_its_warning_area(monkeypatch):
    _use(monkeypatch,
         {"address": {"city": "Hamburg", "country_code": "de"}},
         {"features": [{"properties": {"WARNCELLID": 102000000, "NAME": "Hansestadt Hamburg"}}]})
    info = placeinfo.lookup(53.5614, 9.9811)
    assert info["city"] == "Hamburg" and info["country"] == "DE"
    assert info["in_germany"] is True
    assert info["warncells"] == [{"id": "102000000", "name": "Hansestadt Hamburg"}]


def test_a_place_abroad_has_no_dwd_warnings(monkeypatch):
    _use(monkeypatch, {"address": {"town": "Pittsburgh", "country_code": "us"}}, {"features": []}, "America/New_York")
    info = placeinfo.lookup(40.44, -79.99)
    assert (info["city"], info["country"], info["in_germany"], info["warncells"]) == ("Pittsburgh", "US", False, [])
    assert info["timezone"] == "America/New_York"


def test_without_nominatim_the_country_comes_from_natural_earth(monkeypatch):
    _use(monkeypatch, RuntimeError("down"), RuntimeError("down"))
    info = placeinfo.lookup(48.8566, 2.3522)
    assert info["country"] == "FR" and info["city"] == ""
    assert info["warncells_known"] is False and info["in_germany"] is False
    assert placeinfo._cache == {}, "a half answer is asked again next time"


def test_answers_are_kept(monkeypatch):
    session = _use(monkeypatch, {"address": {"city": "Hamburg", "country_code": "de"}}, {"features": []})
    placeinfo.lookup(53.5614, 9.9811)
    placeinfo.lookup(53.56141, 9.98112)
    assert len(session.urls) == 2  # one Nominatim, one DWD, then the cache


def test_the_time_zone_comes_from_open_meteo(monkeypatch):
    from app.providers import openmeteo

    asked = {}

    def fake_get(url, params):
        asked.update(params)
        return {"timezone": "Europe/Stockholm", "utc_offset_seconds": 3600}

    monkeypatch.setattr(openmeteo, "_get", fake_get)
    assert placeinfo.timezone_of(59.33, 18.07) == "Europe/Stockholm"
    assert asked["timezone"] == "auto"

    monkeypatch.setattr(openmeteo, "_get", lambda url, params: (_ for _ in ()).throw(RuntimeError("down")))
    assert placeinfo.timezone_of(59.33, 18.07) == ""
