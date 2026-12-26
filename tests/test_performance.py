"""What was made faster on 2026-12-26 must still give the same answers."""

from __future__ import annotations

import gzip
import threading
import time

import pytest
from fastapi.testclient import TestClient

from app import compress, events, profiles
from app.config import settings
from app.dwd import stations
from app.main import app

client = TestClient(app)


def raw(path, **headers):
    """Status, headers and the bytes as sent, before the client unpacks them."""
    with client.stream("GET", path, headers=headers) as answer:
        return answer, b"".join(answer.iter_raw())


@pytest.mark.parametrize("path", ["/", "/app.js", "/style.css", "/icon.svg", "/openapi.json"])
def test_text_is_packed_and_unpacks_to_the_same(path):
    plain, full = raw(path, **{"accept-encoding": "identity"})
    answer, body = raw(path, **{"accept-encoding": "gzip"})
    assert "content-encoding" not in plain.headers
    assert answer.headers["content-encoding"] == "gzip"
    assert int(answer.headers["content-length"]) == len(body) < len(full)
    assert gzip.decompress(body) == full
    for one in (plain, answer):
        assert "accept-encoding" in one.headers["vary"].lower()


def test_a_packed_file_can_still_be_revalidated():
    first, _ = raw("/app.js", **{"accept-encoding": "gzip"})
    again, body = raw("/app.js", **{"accept-encoding": "gzip", "if-none-match": first.headers["etag"]})
    assert again.status_code == 304 and body == b""


@pytest.mark.parametrize("path,headers", [
    ("/apple-touch-icon.png", {}),
    ("/app.js", {"range": "bytes=0-99"}),
    ("/app.js", {"accept-encoding": "gzip;q=0"}),
    ("/api/load", {}),  # no-store
])
def test_what_stays_as_it_is(path, headers):
    answer, _ = raw(path, **{"accept-encoding": "gzip", **headers})
    assert answer.status_code in (200, 206)
    assert "content-encoding" not in answer.headers


def test_the_kept_copies_have_a_ceiling(monkeypatch):
    monkeypatch.setattr(compress, "KEEP_BYTES", 500)
    for n in range(30):
        assert gzip.decompress(compress.packed(b"%d " % n * 400)) == b"%d " % n * 400
    assert compress._kept_bytes == sum(map(len, compress._kept.values())) <= 500


def test_weather_icons_are_not_asked_for_again_each_time():
    assert client.get("/icons/weather/overcast.svg").headers["cache-control"] == "public, max-age=14400"
    assert "no-cache" in client.get("/style.css").headers["cache-control"]


@pytest.fixture
def counted(monkeypatch):
    calls = []

    def page_summary(event, lang, profile, allergies=()):
        calls.append((event.slug, lang, profile.token(), allergies))
        time.sleep(0.05)
        return {"n": len(calls)}

    events.clear_cache()
    monkeypatch.setattr(events, "page_summary", page_summary)
    yield calls
    events.clear_cache()


def test_a_rush_on_one_page_is_worked_out_once(counted):
    event = events.catalogue()[0]
    full = profiles.default()
    got = []
    crowd = [threading.Thread(target=lambda: got.append(events.page_summary_shared(event, "en", full))) for _ in range(12)]
    [t.start() for t in crowd]
    [t.join() for t in crowd]
    assert got == [{"n": 1}] * 12 and len(counted) == 1
    # Another language, outfit or allergy is another answer.
    events.page_summary_shared(event, "de", full)
    events.page_summary_shared(event, "en", profiles.preset("partial"))
    events.page_summary_shared(event, "en", full, ("birch",))
    assert len(counted) == 4


def test_a_change_is_seen_at_once_and_time_runs_out(counted, monkeypatch):
    from dataclasses import replace

    event, full = events.catalogue()[0], profiles.default()
    events.page_summary_shared(event, "en", full)
    events.page_summary_shared(replace(event, name="Renamed"), "en", full)
    assert len(counted) == 2
    events.clear_cache()  # what every save in the admin does
    events.page_summary_shared(event, "en", full)
    assert len(counted) == 3
    monkeypatch.setattr(events, "SHARE_SECONDS", 0.0)
    events.page_summary_shared(event, "en", full)
    assert len(counted) == 4


def test_a_failure_is_not_shared(counted, monkeypatch):
    event, full = events.catalogue()[0], profiles.default()
    good = events.page_summary
    monkeypatch.setattr(events, "page_summary", lambda *a: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        events.page_summary_shared(event, "en", full)
    monkeypatch.setattr(events, "page_summary", good)
    assert events.page_summary_shared(event, "en", full)["n"] == 1


def test_nearest_station_follows_the_catalogue(monkeypatch):
    def station(id_, lat):
        return stations.Station(id=id_, name=id_, latitude=lat, longitude=10.0, elevation=0)

    here = [station("A", 50.0), station("B", 53.0)]
    monkeypatch.setattr(stations, "_load", lambda: here)
    assert stations.nearest(52.9, 10.0)[0].id == "B"
    assert stations.nearest(52.9, 10.0)[0].id == "B"
    monkeypatch.setattr(stations, "_load", lambda newer=[station("C", 52.9)]: newer)
    assert stations.nearest(52.9, 10.0) == (station("C", 52.9), 0.0)
    assert stations.nearest(0.0, 100.0) == (None, None)


def test_an_operators_exposure_table_counts_at_once(monkeypatch):
    head = profiles.SuitProfile(frozenset({"head"}))
    usual = head.exposure("heat")
    assert usual == profiles.DEFAULT_EXPOSURE["head"]["heat"]
    monkeypatch.setitem(settings.fsi.suit, "exposure", {"head": {"heat": 0.9}})
    assert head.exposure("heat") == 0.9
    monkeypatch.setitem(settings.fsi.suit, "exposure", {})
    assert head.exposure("heat") == usual


def test_the_widgets_additions_stay_out_of_the_shared_answer(monkeypatch):
    from app import point

    made = []

    def forecast(**kw):
        made.append(kw)
        return {"window": {"ranged": False, "start": None, "end": None}, "status": "ok", "now": None}

    monkeypatch.setattr(point, "forecast", forecast)
    events.clear_cache()
    first = client.get("/api/embed?lat=50&lon=8").json()
    assert client.get("/api/embed?lat=50&lon=8").json() == first and len(made) == 1
    assert "bands" in first and "bands" not in next(iter(events._shared.values()))[2]
    client.get("/api/embed?lat=51&lon=8")
    assert len(made) == 2
    events.clear_cache()


def test_past_hours_are_kept_small_and_read_the_same():
    from datetime import datetime, timedelta

    from app.longrange import climate

    first = datetime(2001, 3, 24)
    # The clocks change on 25 March: the source leaves out 02:00.
    times = [t for t in (first + timedelta(hours=n) for n in range(72)) if t != datetime(2001, 3, 25, 2)]
    column = {name: [float(n) for n in range(71)] for name in ("t", "td", "rh", "rain", "wind", "gust", "sw", "cloud", "code")}
    column["t"][5] = None
    column["rain"] = [0.05, None] + [1.0] * 69
    stored = climate.Climate({"timezone": "Europe/Berlin", "years": {"2001": {"time": [t.isoformat() for t in times], **column}}})
    start = first.replace(tzinfo=stored.tz)
    rows = stored.window_hours(2001, start - timedelta(hours=3), start + timedelta(hours=80))
    assert [r["at"].replace(tzinfo=None) for r in rows] == times
    assert rows[5]["t"] is None and rows[6]["t"] == 6.0 and rows[6]["code"] == 6
    assert rows[0]["rain"] == rows[1]["rain"] == 0.0 and rows[40]["rain24"] == 24.0
    assert stored.temperatures(2001, start, start + timedelta(hours=8)) == [0, 1, 2, 3, 4, 6, 7]
    assert stored.window_hours(1999, start, start + timedelta(hours=8)) == []
    full = profiles.default()
    once = [stored.score(r, 1.0, full, "fullsuit") for r in rows]
    assert once == [stored.score(r, 1.0, full, "fullsuit") for r in rows]
    [stored.score(r, 9.0, full, "fullsuit") for r in rows]
    # Two warmings: a short column each, not an entry per hour.
    assert {k: [len(c) for c in t.values()] for k, t in stored._scores.items()} == {
        ("fullsuit", 1.0): [71], ("fullsuit", 9.0): [71]}


def test_memory_settings_are_only_for_glibc_and_the_operators_come_first(monkeypatch):
    from app import memory

    monkeypatch.setenv("MALLOC_ARENA_MAX", "4")
    assert memory.limit_pools() is False
    monkeypatch.delenv("MALLOC_ARENA_MAX")
    monkeypatch.setattr(memory, "_glibc", lambda: None)
    assert memory.limit_pools() is memory.trim() is memory.start() is False
