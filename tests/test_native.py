"""Phase 1b: native DWD ICON. The GRIB reader for the native grid, the series
built from it, the store, the provider with its fallback, and the worker."""

from __future__ import annotations

import json
import math
import struct
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from app import store, worker
from app.cons import events
from app.config import settings
from app.dwd import ccsds, icon_native
from app.dwd.grib2 import STAT_ACCUMULATION, STAT_AVERAGE, STAT_MAXIMUM, Message, decode_message
from app.cons.places import Place
from app.providers import catalogue, chain, dwd_icon, openmeteo, sources

HOUR = timedelta(hours=1)
POZNAN = (52.4064, 16.9252)
WARSAW = (52.2297, 21.0122)

needs_libaec = pytest.mark.skipif(not ccsds.available(), reason="libaec is not installed")


@pytest.fixture(autouse=True)
def _native_on(monkeypatch):
    """Native fetching is off by default (it costs hundreds of MB a run);
    these tests are about it, so it is on unless a test says otherwise."""
    monkeypatch.setitem(settings.providers, "dwd_icon", {"enabled": True})


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)


# ---------------------------------------------------------------- GRIB, native grid


def _native_message(values, bitmap=None, statistic=None, start_minutes=0, member=None, uuid=b"\x11" * 16):
    """A GRIB2 message as DWD writes them in nwp/v1: grid 3.101, CCSDS 5.42."""
    values = np.asarray(values, dtype=float)
    points = len(bitmap) if bitmap is not None else len(values)
    decimal = 1
    packed = np.round(values * 10 ** decimal).astype(np.int64)
    flags = ccsds.AEC_DATA_PREPROCESS | ccsds.AEC_DATA_MSB
    stream = ccsds.encode(packed, 16, flags, block_size=32, rsi=128)

    sec1 = struct.pack(">IBHHBBBHBBBBBBB", 21, 1, 78, 255, 31, 1, 1, 2026, 11, 16, 9, 0, 0, 0, 1)
    sec3 = struct.pack(">IBBIBBH", 35, 3, 0, points, 0, 0, 101) + bytes([6]) + b"\x00\x00\x1a" + bytes([1]) + uuid
    template = 0
    if statistic is not None:
        template = 11 if member else 8
    elif member:
        template = 1
    head = bytes([1, 52, 2, 0, 0]) + struct.pack(">HB", 0, 0) + bytes([1]) + struct.pack(">i", start_minutes // 60)
    surfaces = bytes([1, 0]) + struct.pack(">i", 0) + bytes([255, 0]) + struct.pack(">i", 0)
    pdt = head + surfaces
    if member:
        pdt += bytes([3, member, 20])
    if statistic is not None:
        kind, span = statistic
        pdt += struct.pack(">HBBBBB", 2026, 11, 16, 9, 0, 0) + bytes([1]) + struct.pack(">I", 0)
        pdt += bytes([kind, 2, 0]) + struct.pack(">I", span) + bytes([255]) + struct.pack(">I", 0)
    sec4 = struct.pack(">IBHH", 9 + len(pdt), 4, 0, template) + pdt
    sec5 = struct.pack(">IBIHfhhBBBBH", 25, 5, len(values), 42, 0.0, 0, decimal, 16, 0, flags, 32, 128)
    if bitmap is not None:
        bits = np.packbits(np.asarray(bitmap, dtype=np.uint8)).tobytes()
        sec6 = struct.pack(">IBB", 6 + len(bits), 6, 0) + bits
    else:
        sec6 = struct.pack(">IBB", 6, 6, 255)
    sec7 = struct.pack(">IB", 5 + len(stream), 7) + stream
    body = sec1 + sec3 + sec4 + sec5 + sec6 + sec7 + b"7777"
    return b"GRIB" + b"\x00\x00" + bytes([0, 2]) + struct.pack(">Q", 16 + len(body)) + body


@needs_libaec
def test_ccsds_round_trip():
    samples = np.array([0, 1, 2, 65535, 300, 300, 300, 7], dtype=np.int64)
    flags = ccsds.AEC_DATA_PREPROCESS
    packed = ccsds.encode(samples, 16, flags)
    assert list(ccsds.decode(packed, len(samples), 16, flags, 32, 128)) == list(samples)


@needs_libaec
def test_a_native_message_with_a_bitmap_decodes_to_one_value_per_cell():
    message = decode_message(_native_message([1.0, 2.5, 3.0], bitmap=[1, 0, 1, 1]))
    assert message.grid_template == 101
    assert message.grid_uuid == "11" * 16
    assert message.values[0] == pytest.approx(1.0)
    assert math.isnan(message.values[1])
    assert list(message.values[2:]) == pytest.approx([2.5, 3.0])
    assert message.reference_time == datetime(2026, 11, 16, 9, tzinfo=timezone.utc)


@needs_libaec
def test_the_time_range_of_an_accumulation_is_read():
    message = decode_message(_native_message([0.4, 0.0], statistic=(STAT_ACCUMULATION, 300)))
    assert message.statistic == (STAT_ACCUMULATION, 300)
    assert message.forecast_minutes == 0
    assert message.valid_time == datetime(2026, 11, 16, 14, tzinfo=timezone.utc)


@needs_libaec
def test_an_ensemble_member_is_read():
    message = decode_message(_native_message([0.0], statistic=(STAT_ACCUMULATION, 60), member=7))
    assert message.member == 7
    assert message.statistic == (STAT_ACCUMULATION, 60)


# ---------------------------------------------------------------- series


def _msg(statistic=None, start=0) -> Message:
    return Message(values=np.empty(0), reference_time=datetime(2026, 11, 16, tzinfo=timezone.utc),
                   category=0, number=0, forecast_minutes=start, statistic=statistic)


def test_accumulations_from_the_run_start_become_hourly_amounts():
    msgs = [_msg((STAT_ACCUMULATION, 60 * n)) for n in range(4)]
    assert icon_native.per_interval(msgs, [0.0, 0.5, 0.5, 1.7]) == [None, 0.5, 0.0, pytest.approx(1.2)]


def test_averages_from_the_run_start_become_hourly_means():
    msgs = [_msg((STAT_AVERAGE, 60 * n)) for n in range(3)]
    # mean 100 over hour 1, then 200 over hour 2: the 2-hour mean is 150.
    assert icon_native.per_interval(msgs, [0.0, 100.0, 150.0]) == [None, 100.0, pytest.approx(200.0)]


def test_a_maximum_of_the_last_hour_is_taken_as_it_is():
    msgs = [_msg((STAT_MAXIMUM, 0))] + [_msg((STAT_MAXIMUM, 60), start=60 * (n - 1)) for n in range(1, 3)]
    assert icon_native.per_interval(msgs, [None, 9.5, 11.0]) == [None, 9.5, 11.0]


def test_a_gap_is_none_rather_than_a_guess():
    msgs = [_msg((STAT_ACCUMULATION, 60)), None, _msg((STAT_ACCUMULATION, 180))]
    assert icon_native.per_interval(msgs, [0.3, None, 1.0]) == [0.3, None, None]


def test_the_deterministic_series_is_in_the_sites_units():
    run = datetime(2026, 11, 16, 9, tzinfo=timezone.utc)
    lead = [0, 1]
    acc = [_msg((STAT_ACCUMULATION, 0)), _msg((STAT_ACCUMULATION, 60))]
    avg = [_msg((STAT_AVERAGE, 0)), _msg((STAT_AVERAGE, 60))]
    gust = [_msg((STAT_MAXIMUM, 0)), _msg((STAT_MAXIMUM, 60))]
    inst = [_msg(), _msg(start=60)]
    fields = {
        "T_2M": [283.15, 284.15], "TD_2M": [278.15, 279.15],
        "U_10M": [0.0, -5.0], "V_10M": [-5.0, 0.0],
        "VMAX_10M": [None, 12.0], "CLCT": [87.4, 100.0],
        "TOT_PREC": [0.0, 0.8], "ASWDIR_S": [0.0, 150.0], "ASWDIFD_S": [0.0, 50.0], "WW": [None, 61.0],
    }
    messages = {"TOT_PREC": acc, "ASWDIR_S": avg, "ASWDIFD_S": avg, "VMAX_10M": gust}
    messages.update({k: inst for k in ("T_2M", "TD_2M", "U_10M", "V_10M", "CLCT", "WW")})
    series = icon_native.deterministic_series(run, lead, fields, messages)
    f = series["fields"]
    assert series["times"] == [int(run.timestamp()), int((run + HOUR).timestamp())]
    assert f["temperature"] == [10.0, 11.0]
    assert f["humidity"][0] == pytest.approx(71, abs=1)
    # v = -5: blowing south, so from the north; u = -5: from the east.
    assert f["wind_direction"] == [0.0, 90.0]
    assert f["wind_speed"] == [5.0, 5.0]
    assert f["wind_gust"] == [None, 12.0]
    assert f["precipitation"] == [None, 0.8]
    assert f["solar_radiation"] == [None, 200.0]
    assert f["weather_code"] == [None, 61]
    assert f["cloud_cover"] == [87.0, 100.0]


def test_the_nearest_cell():
    grid = icon_native.Grid("x", "u", np.array([52.0, 52.41, 53.56], dtype=np.float32),
                            np.array([16.0, 16.91, 9.99], dtype=np.float32))
    cell = grid.nearest(*POZNAN)
    assert cell["index"] == 1 and cell["distance_km"] < 2


# ---------------------------------------------------------------- the provider


def _place(lat_lon, name="Somewhere") -> Place:
    return Place(name=name, latitude=lat_lon[0], longitude=lat_lon[1], timezone="Europe/Warsaw", station_id="")


def _det_payload(run, hours=12, **overrides):
    times = [int((run + HOUR * n).timestamp()) for n in range(hours)]
    fields = {name: [None] + [v] * (hours - 1) for name, v in dict(
        temperature=8.0, dewpoint=5.0, humidity=81.0, wind_speed=4.0, wind_direction=200.0, wind_gust=9.0,
        cloud_cover=90.0, precipitation=0.2, solar_radiation=50.0, weather_code=61).items()}
    fields["temperature"][0] = 7.5
    fields.update(overrides)
    return {"cell": {"index": 1, "latitude": 52.41, "longitude": 16.91, "distance_km": 1.4}, "grid": "u",
            "times": times, "fields": fields}


def test_stored_native_data_is_served_as_dwd(monkeypatch):
    run = _now() - 3 * HOUR
    place = _place(POZNAN)
    store.put_run("icon_d2", run, {store.place_key(*POZNAN): _det_payload(run)}, 11, 1000)
    result = dwd_icon.fetch(catalogue.get("icon_d2"), place, 24)
    assert result["via"] == "dwd" and result["issued"] == run and result["run_confirmed"]
    point = next(p for p in result["points"] if p.time == run + HOUR)
    assert point.source == "icon_d2" and point.weather_code == 61 and point.precipitation == 0.2
    assert result["attribution"] == "DWD ICON-D2 (native grid)"


def test_without_stored_data_open_meteo_answers_and_says_why(monkeypatch):
    called = {}

    def fake(model, lat, lon, hours):
        called["model"] = model.upstream
        return {"points": [], "issued": None, "run_confirmed": False, "grid": {}}

    monkeypatch.setattr(openmeteo, "fetch", fake)
    result = dwd_icon.fetch(catalogue.get("icon_d2"), _place(POZNAN), 24)
    assert called["model"] == "icon_d2"
    assert result["via"] == "openmeteo" and result["fallback_reason"] == "not fetched yet"
    assert result["attribution"] == "DWD ICON-D2 via Open-Meteo.com"


def test_a_stale_run_falls_back(monkeypatch):
    run = _now() - 3 * 24 * HOUR
    store.put_run("icon_d2", run, {store.place_key(*POZNAN): _det_payload(run, hours=100)}, 99, 1)
    monkeypatch.setattr(openmeteo, "fetch", lambda *a, **k: {"points": [], "issued": None, "run_confirmed": False})
    result = dwd_icon.fetch(catalogue.get("icon_d2"), _place(POZNAN), 24)
    assert result["via"] == "openmeteo" and "old" in result["fallback_reason"]


def test_native_fetching_is_off_by_default_and_falls_back(monkeypatch):
    monkeypatch.setitem(settings.providers, "dwd_icon", {})
    run = _now() - HOUR
    store.put_run("icon_d2", run, {store.place_key(*POZNAN): _det_payload(run)}, 11, 1)
    monkeypatch.setattr(openmeteo, "fetch", lambda *a, **k: {"points": [], "issued": None, "run_confirmed": False})
    assert dwd_icon.fetch(catalogue.get("icon_d2"), _place(POZNAN), 24)["fallback_reason"] == "native fetching is off"


def test_native_ensemble_probability():
    run = _now() - 2 * HOUR
    times = [int((run + HOUR * n).timestamp()) for n in range(4)]
    members = [[None, 0.0, 0.1, 2.0], [None, 0.0, 0.0, 1.0], [None, 0.3, 0.06, 0.0], [None, 0.0, 0.0, 0.0]]
    store.put_run("icon_d2_eps", run, {store.place_key(*POZNAN): {"cell": {}, "times": times, "members": members}}, 3, 1)
    result = dwd_icon.fetch_probability(catalogue.get("icon_d2_eps"), _place(POZNAN), 24, 0.1)
    p = result["probability"]
    assert result["via"] == "dwd" and result["members"] == 4
    assert p[run + HOUR] == 25.0
    assert p[run + 2 * HOUR] == 25.0  # 0.06 mm is dry at 0.1 mm
    assert p[run + 3 * HOUR] == 50.0
    assert run not in p  # step 0 has no hour of its own


def test_the_chain_credits_native_data_as_dwd_and_a_fallback_as_open_meteo(monkeypatch):
    run = _now() - 3 * HOUR
    store.put_run("icon_d2", run, {store.place_key(*POZNAN): _det_payload(run, hours=60)}, 59, 1)
    monkeypatch.setattr(openmeteo, "fetch_probability", lambda m, lat, lon, h, t: {
        "probability": {_now() + HOUR * n: 10.0 for n in range(-12, 48)}, "issued": None, "run_confirmed": False,
        "members": 20})
    place = _place(POZNAN)
    place = Place(**{**place.__dict__, "sources": sources.parse(
        {"forecast": ["icon_d2"], "probability": ["icon_d2_eps"]})})
    out = chain.forecast(place, 24)
    segment = out["sources"]["segments"][0]
    assert segment["model"] == "icon_d2" and segment["via"] == "dwd" and segment["run_confirmed"]
    prob = out["sources"]["probability"][0]
    assert prob["via"] == "openmeteo" and prob["fallback_reason"] == "not fetched yet"
    texts = [c["text"] for c in out["sources"]["credits"]]
    assert texts == ["DWD ICON-D2 (native grid)", "DWD ICON-D2-EPS via Open-Meteo.com"]


# ---------------------------------------------------------------- the worker


def _day(offset):
    return (datetime.now(timezone.utc).astimezone(events.ZoneInfo("Europe/Berlin")).date() + timedelta(days=offset)).isoformat()


@pytest.fixture
def calendar(tmp_path, monkeypatch):
    def write(*entries):
        path = tmp_path / "events.json"
        path.write_text(json.dumps({"events": list(entries)}), encoding="utf-8")
        monkeypatch.setattr(settings.events, "file", str(path))
        events._loaded.update({"mtime": None, "path": None, "events": []})
        events.clear_cache()

    yield write
    events._loaded.update({"mtime": None, "path": None, "events": []})
    events.clear_cache()


def _event(slug, lat_lon, chain_sources, start_day=1, **extra):
    entry = {"slug": slug, "name": slug, "kind": "meet", "start": f"{_day(start_day)}T12:00",
             "end": f"{_day(start_day)}T18:00", "location": {"latitude": lat_lon[0], "longitude": lat_lon[1]},
             "sources": chain_sources}
    entry.update(extra)
    return entry


D2_CHAIN = {"forecast": [{"model": "icon_d2", "until_h": 45}, "icon_eu"], "probability": ["icon_d2_eps"]}


def test_the_plan_follows_the_calendar(calendar):
    calendar(
        _event("poznan", POZNAN, D2_CHAIN),
        _event("warsaw", WARSAW, D2_CHAIN),                       # outside ICON-D2
        _event("sample", POZNAN, {"forecast": ["icon_eu"]}, sample=True),
        _event("far-away", POZNAN, {"forecast": ["icon_eu"]}, start_day=40),  # not open yet
        _event("mosmix", POZNAN, None),
    )
    needs = worker.plan()
    assert set(needs) == {"icon_d2", "icon_d2_eps", "icon_eu"}
    assert list(needs["icon_d2"].labels.values()) == ["poznan"]
    assert sorted(needs["icon_eu"].labels.values()) == ["poznan", "warsaw"]
    assert needs["icon_d2_eps"].labels and "warsaw" not in needs["icon_d2_eps"].labels.values()
    # As far as the event ends, at least the strip, at most until_h and the hourly output.
    assert 30 <= needs["icon_d2"].lead_h <= 45
    assert needs["icon_eu"].lead_h <= catalogue.get("icon_eu").hourly_until_h


def test_samples_are_fetched_only_when_asked(calendar, monkeypatch):
    calendar(_event("sample", POZNAN, {"forecast": ["icon_eu"]}, sample=True))
    assert worker.plan() == {}
    monkeypatch.setitem(settings.providers, "dwd_icon", {"include_samples": True})
    assert set(worker.plan()) == {"icon_eu"}


@pytest.fixture
def dwd(monkeypatch):
    """A fake opendata.dwd.de: runs, their listings, and fetch_run."""
    state = {"runs": [], "steps": {}, "fetched": []}

    monkeypatch.setattr(icon_native, "runs", lambda product, var: sorted(state["runs"], reverse=True))
    monkeypatch.setattr(icon_native, "steps",
                        lambda product, var, run, member=None: state["steps"].get(run, {}))

    def fetch_run(product, ensemble, run, last, places, members=0, on_progress=None):
        state["fetched"].append((product, run, last))
        payloads = {key: _det_payload(run, hours=last + 1) for key in places}
        return icon_native.Fetched(payloads=payloads, size=1_000_000 * (last + 1), files=last + 1)

    monkeypatch.setattr(icon_native, "fetch_run", fetch_run)
    return state


def _complete(state, run, last=48):
    state["runs"].append(run)
    state["steps"][run] = {step: 100_000 for step in range(last + 1)}


def test_a_cycle_fetches_the_newest_complete_run_and_then_waits(calendar, dwd):
    calendar(_event("poznan", POZNAN, {"forecast": [{"model": "icon_d2", "until_h": 45}]}))
    now = _now()
    older = now.replace(hour=(now.hour // 6) * 6) - 6 * HOUR
    _complete(dwd, older)
    newer = older + 3 * HOUR
    dwd["runs"].append(newer)
    dwd["steps"][newer] = {0: 1, 1: 1}  # still being written

    report = worker.cycle(now=now)
    assert report[0]["action"] == "fetched" and report[0]["run"] == older
    assert dwd["fetched"][0][1] == older
    assert store.latest("icon_d2", store.place_key(*POZNAN))[0] == older

    # Nothing new: no download.
    assert worker.cycle(now=now)[0]["action"] == "up to date"
    assert len(dwd["fetched"]) == 1

    # The 3-hourly run completes, but at every_h 6 it is not on the schedule.
    dwd["steps"][newer] = {step: 1 for step in range(49)}
    assert worker.cycle(now=now)[0]["action"] == "up to date"
    assert len(dwd["fetched"]) == 1


def test_a_cycle_respects_the_budget(calendar, dwd, monkeypatch):
    monkeypatch.setitem(settings.providers, "dwd_icon", {"max_mb_per_day": 1})
    calendar(_event("poznan", POZNAN, {"forecast": ["icon_d2"]}))
    _complete(dwd, _now() - 6 * HOUR)
    report = worker.cycle()
    assert report[0]["action"] == "over budget"
    assert dwd["fetched"] == []


def test_a_dry_run_fetches_nothing(calendar, dwd):
    calendar(_event("poznan", POZNAN, {"forecast": ["icon_d2"]}))
    _complete(dwd, _now() - 6 * HOUR)
    report = worker.cycle(dry_run=True)
    assert report[0]["action"] == "would fetch" and report[0]["estimate_mb"] > 0
    assert dwd["fetched"] == []


def test_the_last_step_reaches_past_the_next_run():
    need = worker.Need(catalogue.get("icon_d2"), lead_h=30)
    now = _now()
    # A run 4 h old, needed 30 h ahead, next one due in 6 h: steps to 40.
    assert worker._last_step(need, now - 4 * HOUR, now) == 40
    # Never past the hourly output.
    assert worker._last_step(worker.Need(catalogue.get("icon_eu"), lead_h=114), now, now) == 78


def test_elapsed_hours_come_from_earlier_runs():
    now = _now()
    older, newer = now - 9 * HOUR, now - 3 * HOUR
    key = store.place_key(*POZNAN)
    store.put_run("icon_d2", older, {key: _det_payload(older, hours=24, temperature=[1.0] * 24)}, 23, 1)
    store.put_run("icon_d2", newer, {key: _det_payload(newer, hours=24, temperature=[2.0] * 24)}, 23, 1)
    result = dwd_icon.fetch(catalogue.get("icon_d2"), _place(POZNAN), 24)
    by_hour = {p.time: p for p in result["points"]}
    assert by_hour[older + HOUR].temperature == 1.0      # before the newer run: the older one
    assert by_hour[newer].temperature == 1.0             # the newer run's step 0: the older run's hour
    assert by_hour[newer].precipitation == 0.2
    assert by_hour[newer + HOUR].temperature == 2.0      # from then on: the newer run
    assert result["issued"] == newer
