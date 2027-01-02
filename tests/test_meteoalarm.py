"""Europe's warnings through MeteoAlarm (2026-12-26)."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone

import pytest

from app import worldwarn
from app.weather import service
from app.cons.places import Place
from app.worldwarn import areas, cap, feeds, meteoalarm, policy

NOW = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
SQUARE = "50,16 50,18 52,18 52,16 50,16"


def _info(level="2; yellow; Moderate", kind="1; Wind", language="en-GB", event="wind warning", area=None, **more):
    return {
        "language": language, "category": ["Met"], "event": event, "urgency": "Expected", "severity": "Moderate",
        "certainty": "Likely", "onset": "2026-12-26T11:00:00+00:00", "expires": "2026-12-27T11:00:00+00:00",
        "senderName": "IMGW-PIB", "headline": f"{event} for Wrocław", "description": "Gusts.\nHold on.",
        "instruction": "Be aware.", "web": "https://meteo.imgw.pl",
        "parameter": [{"valueName": "awareness_level", "value": level}, {"valueName": "awareness_type", "value": kind}],
        "area": area or [{"areaDesc": "Wrocław", "geocode": [{"valueName": "EMMA_ID", "value": "PL0264"}]}], **more}


def _document(*infos, **more) -> bytes:
    return json.dumps({"warnings": [
        {"uuid": str(n), "alert": {"identifier": f"A{n}", "sender": "x", "sent": "2026-12-26T10:00:00+00:00",
                                   "status": "Actual", "msgType": "Alert", "scope": "Public",
                                   "info": info if isinstance(info, list) else [info], **more}}
        for n, info in enumerate(infos)]}).encode()


def _look(monkeypatch, body, country="PL", codes=("EMMA_ID:PL0264",), lang="en"):
    alerts = feeds.current(meteoalarm.parse(body))
    items = len(json.loads(body)["warnings"])
    monkeypatch.setattr(feeds, "alerts_for", lambda c, wait=0: {
        "alerts": alerts, "feeds": [{"ok": True, "items": items}], "at": time.time()})
    monkeypatch.setattr(areas, "known", lambda *a: codes or None)
    monkeypatch.setitem(meteoalarm._held, "codes", {"PL": {"EMMA_ID:PL0264", "EMMA_ID:PL9999", "EMMA_ID:PL801"}})
    place = Place(name="Wrocław", latitude=51.1, longitude=17.0, timezone="Europe/Warsaw", station_id="", country=country)
    return worldwarn.for_place(place, lang, now=NOW)


def test_a_warning_keeps_its_words_colour_and_issuer(monkeypatch):
    found, scope = _look(monkeypatch, _document(_info()))
    warning = found[0]
    assert scope == "Wrocław" and len(found) == 1
    assert warning.event_en == "Yellow Wind Warning" and warning.color == "#ffda22" and warning.severity == "moderate"
    assert (warning.headline, warning.description, warning.instruction) == (
        "wind warning for Wrocław", "Gusts.\nHold on.", "Be aware.")
    assert warning.issuer == "IMGW-PIB" and warning.sent == datetime(2026, 12, 26, 10, tzinfo=timezone.utc)
    assert warning.source == "meteoalarm" and warning.kind == "wind" and warning.hazard


def test_the_title_is_translated_and_the_text_is_in_the_readers_language(monkeypatch):
    found, _ = _look(monkeypatch, _document([_info(), _info(language="de-DE", event="Sturm")]), lang="de")
    assert [w.event for w in found] == ["Sturm"] and found[0].event_en == "Warnstufe Gelb: Wind"


def test_green_and_all_clear_are_no_warnings(monkeypatch):
    # Belgium sends green reports with a CAP severity of Moderate.
    green, clear = _info(level="1; Green; Minor"), _info(responseType=["AllClear"])
    assert _look(monkeypatch, _document(green, clear)) == ([], "Wrocław")


def test_only_yellow_fog_is_called_harmless(monkeypatch):
    found, _ = _look(monkeypatch, _document(_info(kind="4; Fog"), _info(kind="4; Fog", level="3; orange; Severe")))
    assert {w.severity: w.hazard for w in found} == {"moderate": False, "severe": True}


def test_every_block_of_an_alert_is_read(monkeypatch):
    elsewhere = _info(area=[{"areaDesc": "Else", "geocode": [{"valueName": "EMMA_ID", "value": "PL9999"}]}])
    found, _ = _look(monkeypatch, _document([elsewhere, _info(level="4; red; Extreme")]))
    assert [w.severity for w in found] == ["extreme"]


def test_silence_is_only_none_when_it_is_certain(monkeypatch):
    def at(value, **more):
        return _info(area=[{"areaDesc": "x", "geocode": [{"valueName": "EMMA_ID", "value": value}]}], **more)

    assert _look(monkeypatch, _document(at("PL9999"))) == ([], "Wrocław")  # another region, known
    assert _look(monkeypatch, _document()) == ([], None)  # calm, or no longer sending: nobody can tell
    assert _look(monkeypatch, _document(at("PL7777"))) == ([], None)  # a region not in the list
    assert _look(monkeypatch, _document(at("PL9999")), codes=()) == ([], None)  # the venue's region not known yet
    assert _look(monkeypatch, _document(at("PL801")), codes=()) == ([], "Wrocław")  # a gale at sea


def test_a_shore_region_counts_for_floods_not_for_gales(monkeypatch):
    shore = [{"areaDesc": "Coast", "geocode": [{"valueName": "EMMA_ID", "value": "PL801"}]}]
    codes = ("EMMA_ID:PL0264", "EMMA_ID:PL801")
    found, scope = _look(monkeypatch, _document(_info(area=shore), _info(kind="7; Coastalevent", area=shore)), codes=codes)
    assert [w.kind for w in found] == ["coast"] and scope == "Wrocław"
    assert not meteoalarm.is_sea("EMMA_ID:AT801") and not meteoalarm.is_sea("NUTS3:PL801")


def test_the_issuer_says_whether_shape_or_code_counts(monkeypatch):
    both = [{"areaDesc": "x", "polygon": ["10,10 10,11 11,11 11,10 10,10"],
             "geocode": [{"valueName": "EMMA_ID", "value": "PL0264"}]}]
    info = _info(area=both)
    assert len(_look(monkeypatch, _document(info))[0]) == 1
    info["parameter"].append({"valueName": "use_polygon_over_geocode", "value": "True"})
    assert _look(monkeypatch, _document(info)) == ([], "Wrocław")


def test_shapes_need_no_codes(monkeypatch):
    drawn = _info(area=[{"areaDesc": "x", "polygon": [SQUARE]}])
    assert len(_look(monkeypatch, _document(drawn), country="CH", codes=())[0]) == 1


def test_a_list_that_is_too_old_is_not_passed_on(monkeypatch):
    country = policy.country("PL")
    assert country.stale_max_s <= 600  # MeteoAlarm's terms: never more than ten minutes
    monkeypatch.setattr(areas, "known", lambda *a: ("EMMA_ID:PL0264",))
    monkeypatch.setattr(feeds, "alerts_for", lambda c, wait=0: {
        "alerts": meteoalarm.parse(_document(_info())), "feeds": [{"ok": False}], "at": time.time(),
        "stale_since": time.time() - 700})
    place = Place(name="W", latitude=51.1, longitude=17.0, timezone="UTC", station_id="", country="PL")
    assert worldwarn.for_place(place, "en", now=NOW) == ([], None)


def test_the_first_visitor_after_a_quiet_hour_waits_for_the_new_list(monkeypatch):
    feeds.reset()
    country = policy.country("PL")
    feeds._state.data["PL"] = {"alerts": ["old"], "feeds": [{"ok": True}], "at": time.time() - 3600}
    monkeypatch.setattr(meteoalarm, "alerts", lambda *a, **k: {"alerts": ["new"], "items": 1, "url": "x"})
    assert feeds.alerts_for(country)["alerts"] == ["new"]
    feeds.reset()


ATOM = """<feed xmlns="http://www.w3.org/2005/Atom"><entry>
<link href="https://meteoalarm.org?geocode=EMMA_ID:PL0264"/>
<link type="application/cap+xml" href="https://feeds.meteoalarm.org/f/1"/>
<updated>2026-11-01T00:00:00Z</updated></entry></feed>"""
CAP = """<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2"><identifier>A</identifier><sender>s</sender>
<sent>2026-11-01T00:00:00+00:00</sent><status>Actual</status><msgType>Alert</msgType><scope>Public</scope>
<info><event>wind</event><area><areaDesc>x</areaDesc></area></info></alert>"""


def test_the_atom_feed_serves_when_the_json_does_not():
    feeds.reset()

    def fetch(url, _max):
        if "api/v1" in url:
            raise RuntimeError("gone")
        return (ATOM if "atom" in url else CAP).encode()

    result = meteoalarm.alerts("poland", fetch)
    assert [a["identifier"] for a in result["alerts"]] == ["A"]  # weeks old, and still in force
    feeds.reset()

    def broken(url, _max):
        if "atom" in url:
            return ATOM.encode()
        raise RuntimeError("gone")

    with pytest.raises(meteoalarm.MeteoAlarmError):  # a list with a hole is not a list
        meteoalarm.alerts("poland", broken)
    feeds.reset()


@pytest.mark.parametrize("body", [b"", b"[]", b"{}", b'{"warnings": [{}]}', b'{"warnings": [{"alert": 3}]}'])
def test_a_document_it_does_not_know_is_refused(body):
    with pytest.raises(meteoalarm.MeteoAlarmError):
        meteoalarm.parse(body)


def _region(code, name, *corners, country="FI"):
    return {"type": "Feature", "properties": {"code": code, "country": country, "name": name, "type": "EMMA_ID"},
            "geometry": {"type": "Polygon", "coordinates": [[list(c) for c in corners]]}}


def test_regions_are_found_kept_and_read_again_from_the_data_directory(monkeypatch, tmp_path):
    land = _region("FI034", "Uusimaa", (24, 60.2), (26, 60.2), (26, 61), (24, 61), (24, 60.2))
    sea = _region("FI806", "Gulf", (24, 59), (26, 59), (26, 60.2), (24, 60.2), (24, 59))
    asked = []

    def fetch(url, _max):
        asked.append(url)
        if url == meteoalarm.FILES_URL:
            return json.dumps([{"name": n} for n in (
                "MeteoAlarm_Geocodes_2025_01_01.json", "MeteoAlarm_Geocodes_2026_11_13.json",
                "MeteoAlarm_Geocodes-Aliases_2026_11_13.csv", "README.md")]).encode()
        if url.endswith(".csv"):
            return b"CODE,ALIAS_CODE,ALIAS_TYPE\nFI034,FI1B1,NUTS3\n"
        return json.dumps({"type": "FeatureCollection", "features": [land, sea]}).encode()

    monkeypatch.setattr(meteoalarm, "_directory", lambda: tmp_path)
    meteoalarm.reset()
    # Helsinki, 3 km out at sea by the outlines: its land all the same.
    found = meteoalarm.codes_at(60.17, 24.94, "FI", fetch)
    assert found == {"codes": ["EMMA_ID:FI034", "NUTS3:FI1B1", "EMMA_ID:FI806"], "label": "Uusimaa / Gulf"}
    assert meteoalarm.codes_at(60.6, 25, "FI", fetch)["codes"] == ["EMMA_ID:FI034", "NUTS3:FI1B1"]
    assert meteoalarm.codes_at(48.2, 16.4, "AT", fetch)["codes"] == []
    meteoalarm.reset()
    assert "EMMA_ID:FI806" in meteoalarm.known_codes("FI")  # after a restart, without the shapes
    asked.clear()
    assert meteoalarm.codes_at(60.6, 25, "FI", fetch)["label"] == "Uusimaa"
    assert asked == [meteoalarm.FILES_URL]
    meteoalarm.reset()


def test_the_credit_the_terms_ask_for():
    place = Place(name="Wrocław", latitude=51.1, longitude=17.0, timezone="UTC", station_id="", country="PL")
    issuer = service._warnings_issuer(place)
    assert issuer["name"] == "IMGW-PIB"
    assert issuer["via"]["url"] == meteoalarm.HOME and "Time delays" in issuer["via"]["note"]


def test_a_code_with_its_type_means_only_that_list():
    area = {"polygons": [], "circles": [], "geocodes": [("NUTS3", "DE112")]}
    assert cap.area_holds(area, 0, 0, ["NUTS3:DE112"]) and not cap.area_holds(area, 0, 0, ["EMMA_ID:DE112"])


def test_an_overview_with_foreign_warnings_is_not_served_ten_minutes_old(monkeypatch):
    from app.cons import events

    def held(country, warnings):
        value = {"events": [{"warnings": warnings, "location": {"country": country}}]}
        return events._swr({"k": (time.time() - 600, value)}, "k", lambda: "new")

    assert held("PL", [{"label": "x"}]) == "new"
    assert held("DE", [{"label": "x"}]) != "new" and held("PL", []) != "new"


def test_a_service_that_signs_with_a_job_title_gets_its_name(monkeypatch):
    drawn = _info(area=[{"areaDesc": "x &amp; y", "polygon": [SQUARE]}], senderName="Hnms Forecaster")
    warning = _look(monkeypatch, _document(drawn), country="GR")[0][0]
    assert warning.issuer == "Hellenic National Meteorological Service" and warning.region == "x & y"
