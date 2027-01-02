"""The admin's database and what came with it (2026-11-21, round 2).

Events move from events.json into admin.sqlite and a readable copy is
written after every save; pictures are made into WebP and served by their
hash; the furcasters' warnings are traffic lights in words; "Right now" is
measured at DWD's, NOAA's or the instance's own stations, and own stations
can send with a key of their own.
"""

from __future__ import annotations

import io
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import auth, content, images
from app.cons import events
from app.weather import measurements, observing
from app.desk import furcasters
from app.config import settings
from app.main import app
from app.models import WeatherPoint
from app.cons.places import Place

W = {"X-FW-Request": "1"}


def _day(offset: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=offset)).date().isoformat()


@pytest.fixture
def catalogue(tmp_path, monkeypatch):
    path = tmp_path / "events.json"
    path.write_text(json.dumps({"_readme": ["kept"], "events": [
        {"slug": "test-meet", "name": "Test Meet", "kind": "meet",
         "start": f"{_day(1)}T12:00", "end": f"{_day(1)}T18:00", "timezone": "Europe/Berlin",
         "location": {"city": "Hamburg", "latitude": 53.56, "longitude": 9.98}},
        {"slug": "paris-con", "name": "Paris Con", "kind": "convention",
         "start": _day(20), "end": _day(23), "timezone": "Europe/Paris",
         "location": {"city": "Paris", "latitude": 48.86, "longitude": 2.35}},
    ]}), encoding="utf-8")
    monkeypatch.setattr(settings.events, "file", str(path))
    monkeypatch.delenv("EFW_DATA_DIR", raising=False)
    events._loaded.update({"mtime": None, "path": None, "events": []})
    events.clear_cache()
    yield path
    events._loaded.update({"mtime": None, "path": None, "events": []})
    events.clear_cache()
    measurements.store.clear()


def admin_client() -> TestClient:
    client = TestClient(app)
    auth.set_password("admin", "correct horse battery")
    assert client.post("/admin/api/login", json={"password": "correct horse battery"}, headers=W).status_code == 200
    return client


def _png(width=800, height=400, alpha=False) -> bytes:
    image = Image.new("RGBA" if alpha else "RGB", (width, height), (40, 120, 200, 128) if alpha else (40, 120, 200))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


# ---------------------------------------------------------------- events


def test_events_move_into_the_database_once_and_a_copy_stays(catalogue):
    assert not content.events_owned()
    assert [e.slug for e in events.catalogue()] == ["test-meet", "paris-con"]
    assert events.adopt() is True
    assert events.adopt() is False  # once
    assert content.events_owned()
    # The file no longer counts: the site reads the database.
    catalogue.write_text(json.dumps({"events": []}), encoding="utf-8")
    assert [e.slug for e in events.catalogue()] == ["test-meet", "paris-con"]
    # A change in the database shows at once, without a restart.
    entry = content.event_entries()[0]
    entry["name"] = "Test Meet, renamed"
    content.put_event(entry)
    assert events.get("test-meet").name == "Test Meet, renamed"
    assert content.event_history("test-meet")[0]["entry"]["name"] == "Test Meet"
    assert content.events_document()["_readme"] == ["kept"]


def test_the_admin_saves_writes_a_copy_and_notices_hand_edits(catalogue):
    client = admin_client()
    raw = client.get("/admin/api/events").json()["events"][0]
    raw["cover"] = {"image": "/uploads/abcdef0123456789abcdef01.webp", "credit": "Photo: Laffie", "focus": 30}
    raw["observed"] = {"source": "noaa", "id": "EDDH"}
    assert client.put("/admin/api/events/test-meet", json=raw, headers=W).status_code == 200
    copy = json.loads(catalogue.read_text())
    assert copy["events"][0]["cover"]["credit"] == "Photo: Laffie"
    event = events.get("test-meet")
    assert event.cover_image.endswith(".webp") and event.cover_focus == 30
    assert event.observed == ("noaa", "EDDH")
    assert event.to_dict()["cover"]["credit"] == "Photo: Laffie"
    storage = client.get("/admin/api/events").json()["storage"]
    assert storage["in_database"] and not storage["copy_changed"]
    # Someone edits the copy by hand: the admin says so, and can take it over.
    import os
    import time

    copy["events"] = copy["events"][:1]
    catalogue.write_text(json.dumps(copy), encoding="utf-8")
    later = time.time() + 10
    os.utime(catalogue, (later, later))
    assert client.get("/admin/api/events").json()["storage"]["copy_changed"] is True
    result = client.post("/admin/api/events/import", json={"source": "copy"}, headers=W).json()
    assert result["imported"] == 1
    assert [e.slug for e in events.catalogue()] == ["test-meet"]


def test_a_bad_observed_station_or_picture_is_refused(catalogue):
    client = admin_client()
    raw = client.get("/admin/api/events").json()["events"][0]
    bad = dict(raw, observed={"source": "somewhere", "id": "X"})
    assert client.put("/admin/api/events/test-meet", json=bad, headers=W).status_code == 422
    # A picture address that is neither the site's own nor https is dropped.
    odd = dict(raw, partner={"logo": "javascript:alert(1)"}, cover={"image": "http://example.org/x.jpg"})
    assert client.put("/admin/api/events/test-meet", json=odd, headers=W).status_code == 200
    assert events.get("test-meet").partner.logo == "" and events.get("test-meet").cover_image == ""


# ---------------------------------------------------------------- pictures


def test_a_picture_becomes_webp_and_is_served_by_its_hash(catalogue):
    client = admin_client()
    response = client.post("/admin/api/images?kind=cover&name=venue.png", content=_png(4000, 1500), headers={**W, "Content-Type": "image/png"})
    assert response.status_code == 201, response.text
    stored = response.json()
    assert stored["width"] <= 2400 and stored["height"] <= 1400 and stored["url"].endswith(".webp")
    served = TestClient(app).get(stored["url"])
    assert served.status_code == 200 and served.headers["content-type"] == "image/webp"
    assert "immutable" in served.headers["cache-control"]
    assert Image.open(io.BytesIO(served.content)).format == "WEBP"
    # The same picture again is the same file.
    again = client.post("/admin/api/images?kind=cover", content=_png(4000, 1500), headers={**W, "Content-Type": "image/png"})
    assert again.json()["id"] == stored["id"]
    # A logo keeps its transparency and is small.
    logo = client.post("/admin/api/images?kind=logo", content=_png(1000, 1000, alpha=True), headers=W).json()
    assert logo["width"] == 640 and Image.open(io.BytesIO(TestClient(app).get(logo["url"]).content)).mode == "RGBA"


def test_not_a_picture_is_refused_and_unknown_ones_are_404(catalogue):
    client = admin_client()
    response = client.post("/admin/api/images?kind=logo", content=b"<svg onload=alert(1)>", headers=W)
    assert response.status_code == 422
    assert client.post("/admin/api/images?kind=banner", content=_png(), headers=W).status_code == 422
    assert TestClient(app).get("/uploads/0123456789abcdef01234567.webp").status_code == 404
    assert TestClient(app).get("/uploads/../admin.sqlite").status_code == 404
    # Without logging in, nothing is taken.
    assert TestClient(app).post("/admin/api/images?kind=logo", content=_png(), headers=W).status_code == 401


def test_pictures_strip_exif_and_turn_upright():
    # Stored sideways, as a phone does: 500 wide as stored, 1800 wide once
    # upright, so it also shows the cover minimum (1600 x 400, 2026-12-13)
    # is checked on the upright picture.
    image = Image.new("RGB", (500, 1800), (200, 30, 30))
    exif = Image.Exif()
    exif[0x0112] = 6  # rotated 90 degrees
    exif[0x010F] = "PhoneMaker"
    out = io.BytesIO()
    image.save(out, "JPEG", exif=exif)
    webp, width, height = images.convert(out.getvalue(), "cover")
    assert (width, height) == (1800, 500)
    assert not Image.open(io.BytesIO(webp)).getexif()


# ---------------------------------------------------------------- furcasters


def test_the_first_versions_warnings_come_over_as_traffic_lights(catalogue, tmp_path):
    now = datetime.now(timezone.utc)
    legacy = tmp_path / "furcaster_warnings.json"
    legacy.write_text(json.dumps({"warnings": [
        {"id": "fwold1", "event": "test-meet", "kind": "rain", "level": "warning", "title": "Old one",
         "start": now.isoformat(), "end": (now + timedelta(hours=2)).isoformat(), "author": "Laffie"},
        {"id": "fwold2", "event": "test-meet", "kind": "sun", "level": "info", "title": "Sunny",
         "start": now.isoformat(), "end": (now + timedelta(hours=2)).isoformat(), "author": "Laffie"},
    ]}), encoding="utf-8")
    furcasters.use(legacy)
    shown = {w["id"]: w for w in furcasters.public("test-meet")}
    assert shown["fwold1"]["level"] == "red" and shown["fwold1"]["level_label"] == "Act now"
    assert shown["fwold2"]["level"] == "green" and shown["fwold2"]["kind_label"] == "Strong sun, UV"
    # Read in once: the file is left alone, and deleting here sticks.
    furcasters.delete("fwold1")
    assert [w["id"] for w in furcasters.public("test-meet")] == ["fwold2"]
    assert legacy.exists()


def test_new_kinds_and_lights_are_taken_and_old_names_still_work(catalogue):
    client = TestClient(app)
    auth.set_password("furcaster", "paws up 2027!")
    assert client.post("/furcaster/api/login", json={"password": "paws up 2027!"}, headers=W).status_code == 200
    session = client.get("/furcaster/api/session").json()
    assert set(session["levels"]) == {"green", "yellow", "red"}
    kinds = [k["id"] for group in session["kinds"] for k in group["kinds"]]
    assert {"hail", "fog", "smoke", "pollen", "heavy_rain", "wind_chill"} <= set(kinds)
    now = datetime.now(timezone.utc)
    body = {"event": "test-meet", "kind": "hail", "level": "green", "title": "Hail passed",
            "start": now.isoformat(), "end": (now + timedelta(hours=1)).isoformat(), "author": "Laffie"}
    assert client.post("/furcaster/api/warnings", json=body, headers=W).status_code == 201
    assert client.post("/furcaster/api/warnings", json=dict(body, level="caution"), headers=W).json()["level"] == "yellow"
    assert client.post("/furcaster/api/warnings", json=dict(body, level="purple"), headers=W).status_code == 422
    # No emojis anywhere in what the pages get.
    text = json.dumps(furcasters.public("test-meet"), ensure_ascii=False)
    assert all(ord(c) < 0x2600 for c in text)


# ---------------------------------------------------------------- observing


METAR = {
    "icaoId": "LFPB", "obsTime": 1795273200, "temp": 11, "dewp": 7, "wdir": 160, "wspd": 6, "wgst": 18,
    "visib": "6+", "altim": 1016, "lat": 48.967, "lon": 2.428, "elev": 50, "name": "Paris/Le Bourge Arpt, ID, FR",
    "wxString": "-SHRA", "clouds": [{"cover": "FEW", "base": 1500}, {"cover": "BKN", "base": 4000}],
}


def test_a_metar_reads_as_a_weather_point():
    point = observing.metar_point(METAR)
    assert point.source == "metar" and point.temperature == 11 and point.dewpoint == 7
    assert point.wind_speed == pytest.approx(3.1, abs=0.05) and point.wind_gust == pytest.approx(9.3, abs=0.05)
    assert point.cloud_cover == 75 and point.visibility == 10000 and point.pressure == 1016
    assert point.weather_code == 80 and 70 <= point.humidity <= 80
    assert observing.metar_point(dict(METAR, wdir="VRB")).wind_direction is None


@pytest.mark.parametrize("wx, cloud, code", [
    ("TSRA", 75, 95), ("+TSGR", 100, 99), ("FZRA", 100, 66), ("SN", 100, 73), ("-DZ", 100, 51),
    ("BR", 100, 3), ("FG", 100, 45), ("", 0, 0), ("", 44, 2), ("VCTS", 44, 17), ("+RA", 100, 65),
])
def test_metar_weather_maps_onto_the_sites_codes(wx, cloud, code):
    assert observing.weather_code(wx, cloud) == code


def test_the_poi_listing_says_who_reports():
    now = datetime(2026, 11, 21, 16, 0, tzinfo=timezone.utc)
    html = (
        '<a href="10147-BEOB.csv">10147-BEOB.csv</a>      21-Nov-2026 15:43:03     7282\n'
        '<a href="P0026-BEOB.csv">P0026-BEOB.csv</a>      21-Nov-2026 15:43:03     7282\n'
        '<a href="10389-BEOB.csv">10389-BEOB.csv</a>      01-Mar-2024 10:00:00     7282\n'
    )
    assert observing.parse_poi_index(html, now) == ["10147", "P0026"]


def test_the_noaa_inventory_keeps_metar_stations():
    import gzip

    raw = gzip.compress(json.dumps([
        {"id": "EDDH", "icaoId": "EDDH", "wmoId": "10147", "site": "Hamburg Arpt", "lat": 53.633, "lon": 9.988,
         "elev": 8, "country": "DE", "siteType": ["METAR", "TAF"]},
        {"id": "32012", "icaoId": None, "site": "A buoy", "lat": 19.6, "lon": -85.5, "siteType": []},
    ]).encode())
    assert [s["id"] for s in observing.parse_inventory(raw)] == ["EDDH"]


def _place(**changes) -> Place:
    base = dict(name="Paris", latitude=48.86, longitude=2.35, timezone="Europe/Paris", station_id="07150")
    base.update(changes)
    return Place(**base)


def test_now_comes_from_the_nearest_station_that_reports(monkeypatch):
    monkeypatch.setattr(settings.observing, "noaa", True)
    # DWD publishes no reports for 07150 (Le Bourget), but does for 07149.
    monkeypatch.setattr(observing, "poi_index", lambda: frozenset({"07149"}))
    point = observing.metar_point(METAR)
    near = [({"source": "noaa", "id": "LFPB", "name": "Paris/Le Bourget", "wmo": "07150", "lat": 48.967, "lon": 2.428, "km": 13.5}, point)]
    monkeypatch.setattr(observing, "reporting_near", lambda lat, lon, km: near)
    station = observing.resolve(_place())
    assert station["source"] == "noaa" and station["id"] == "LFPB"
    got, source = observing.current(_place())
    assert got is point and source["id"] == "LFPB"
    # A DWD station that reports and is nearer wins.
    farther = [(dict(near[0][0], km=30.0), point)]
    monkeypatch.setattr(observing, "reporting_near", lambda lat, lon, km: farther)
    assert observing.resolve(_place())["source"] == "dwd"
    # The forecast station itself reporting comes first of all.
    monkeypatch.setattr(observing, "poi_index", lambda: frozenset({"07150"}))
    assert observing.resolve(_place())["id"] == "07150"


def test_a_chosen_own_station_measures_now(catalogue):
    content.put_station({"id": "door", "name": "Venue door", "latitude": 48.861, "longitude": 2.351, "sensor_id": "door-1"})
    now = datetime.now(timezone.utc)
    measurements.store.add({"sensor_id": "door-1", "temperature_c": 18.5, "humidity_percent": 60.0,
                            "wind_speed_kmh": 7.2, "time": now})
    point, station = observing.current(_place(observed=("own", "door")))
    assert point.source == "own" and point.temperature == 18.5 and point.wind_speed == 2.0
    assert station["name"] == "Venue door" and station["chosen"] is True and station["km"] < 1


# ---------------------------------------------------------------- own stations


def test_an_own_station_gets_a_key_that_writes_only_as_itself(catalogue, monkeypatch):
    monkeypatch.setattr(settings.measurements, "token", "")
    admin = admin_client()
    station = {"id": "door", "name": "Venue door", "latitude": 53.56, "longitude": 9.98, "sensor_id": "door-1"}
    assert admin.put("/admin/api/stations/door", json=station, headers=W).status_code == 200
    key = admin.post("/admin/api/stations/door/key", headers=W).json()["key"]
    assert key.startswith("fws_") and key not in (content.path().read_bytes().decode("latin-1"))
    device = TestClient(app)
    sent = device.post("/api/v1/measurements", json={"sensor_id": "someone-else", "temperature_c": 21.0},
                       headers={"Authorization": f"Bearer {key}"})
    assert sent.status_code == 201, sent.text
    assert sent.json()["sensor_id"] == "door-1" and sent.json()["label"] == "Venue door"
    # Without the instance token, nothing else gets in.
    assert device.post("/api/v1/measurements", json={"temperature_c": 21.0},
                       headers={"Authorization": "Bearer fws_guess"}).status_code == 503
    # A new key retires the old one.
    admin.post("/admin/api/stations/door/key", headers=W)
    assert device.post("/api/v1/measurements", json={"temperature_c": 21.0},
                       headers={"Authorization": f"Bearer {key}"}).status_code == 503
    listed = admin.get("/admin/api/stations").json()
    assert listed["stations"][0]["has_key"] and listed["stations"][0]["latest"]["temperature_c"] == 21.0


def test_readings_survive_a_restart(catalogue, monkeypatch):
    monkeypatch.setattr(settings.measurements, "token", "t0ken")
    client = TestClient(app)
    assert client.post("/api/v1/measurements", json={"sensor_id": "door-1", "temperature_c": 19.0},
                       headers={"Authorization": "Bearer t0ken"}).status_code == 201
    measurements.store.clear()
    assert measurements.load_kept() == 1
    assert measurements.latest_of("door-1")["temperature_c"] == 19.0


def test_a_sensor_belongs_to_one_station(catalogue):
    admin = admin_client()
    one = {"id": "door", "name": "Door", "latitude": 53.5, "longitude": 9.9, "sensor_id": "s1"}
    two = {"id": "roof", "name": "Roof", "latitude": 53.5, "longitude": 9.9, "sensor_id": "s1"}
    assert admin.put("/admin/api/stations/door", json=one, headers=W).status_code == 200
    assert admin.put("/admin/api/stations/roof", json=two, headers=W).status_code == 422
    assert admin.delete("/admin/api/stations/door", headers=W).status_code == 200
    assert admin.delete("/admin/api/stations/door", headers=W).status_code == 404


def test_the_admin_knows_the_home_event(catalogue, monkeypatch):
    monkeypatch.setattr(settings.site, "home_event", "paris-con")
    session = TestClient(app).get("/admin/api/session").json()
    assert session["site"]["home_event"]["page"] == "/e/paris-con"
    assert TestClient(app).get("/furcaster/api/session").json()["site"]["home_event"]["slug"] == "paris-con"
