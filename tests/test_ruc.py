"""ICON-RUC after the radar forecast (app/dwd/ruc.py). No network: the files
are stand-ins, one number per cell."""

import ctypes
import gc
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import switches
from app.mapping import maps
from app.dwd import ccsds, icon_native, radar, raincast, ruc
from app.main import app

HAMBURG = (53.56, 9.99)
RUN = datetime(2026, 12, 27, 20, tzinfo=timezone.utc)
NOW = datetime(2026, 12, 27, 20, 47, tzinfo=timezone.utc)


@pytest.fixture
def files(monkeypatch):
    """1 mm falls in every ten minutes at cell 0, none at cell 1."""
    asked = []

    def decode(url):
        hours, rest = url.rsplit("PT", 1)[1].split("H")
        minutes = int(hours) * 60 + int(rest[:2])
        asked.append(minutes)
        return SimpleNamespace(values=np.array([minutes / 10, 0.0]), statistic=(1, minutes), grid_uuid="g")

    monkeypatch.setattr(icon_native, "_get", lambda url, timeout=None, within=None: url)
    monkeypatch.setattr(ruc, "decode_message", decode)
    monkeypatch.setattr(icon_native, "grid", lambda *_: SimpleNamespace(uuid="g"))
    monkeypatch.setattr(icon_native, "cells", lambda p, e, places: {
        key: {"index": i, "distance_km": 0.5 if i < 2 else 80.0} for i, key in enumerate(places)
    })
    ruc.reset()
    yield asked
    ruc.reset()


def test_one_number_per_place_and_step(files):
    series = ruc.read_run(RUN, {"a": HAMBURG, "b": (52.5, 13.4), "far": (55.8, 18.9)}, NOW)
    assert min(files) == 130 and max(files) == 400 and len(files) == 28
    assert set(series) == {"a", "b"}
    assert all(mm == 1.0 for _, mm in series["a"]) and all(mm == 0 for _, mm in series["b"])
    # The first file is only there to be subtracted.
    assert series["a"][0][0] == int((RUN + timedelta(minutes=140)).timestamp())
    assert (series["a"][-1][0] - NOW.timestamp()) / 3600 == pytest.approx(5.9, abs=0.2)


def test_a_sum_that_does_not_start_at_the_run_is_refused(files, monkeypatch):
    monkeypatch.setattr(ruc, "decode_message", lambda _: SimpleNamespace(values=np.zeros(2), statistic=(1, 5), grid_uuid="g"))
    with pytest.raises(icon_native.NativeError):
        ruc.read_run(RUN, {"a": HAMBURG}, NOW)


def _wait():
    for _ in range(100):
        time.sleep(0.02)
        if not ruc._state["busy"]:
            return


def test_an_unfinished_run_gives_way_to_the_one_before(files, monkeypatch):
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    monkeypatch.setattr(icon_native, "runs", lambda *_: [now, now - timedelta(hours=1)])

    def get(url, timeout=None, within=None):
        if icon_native._run_text(now) in url:
            raise FileNotFoundError(url)
        return url

    monkeypatch.setattr(icon_native, "_get", get)
    first = ruc.at_point(*HAMBURG)
    assert first["pending"] and first["values"] == []
    _wait()
    got = ruc.at_point(*HAMBURG)
    assert ruc._state["run"] == now - timedelta(hours=1)
    assert got["values"] and not got["pending"]


def test_failure_is_quiet_and_not_repeated_at_once(files, monkeypatch):
    calls = []

    def broken(*_):
        calls.append(1)
        raise OSError("away")

    monkeypatch.setattr(icon_native, "runs", broken)
    ruc.at_point(*HAMBURG)
    _wait()
    assert ruc.at_point(*HAMBURG)["values"] == [] and len(calls) == 1


def test_its_own_switch(monkeypatch):
    def dwd():
        return next(s for s in radar.sources_for(*HAMBURG) if s["id"] == "dwd")

    monkeypatch.setattr(ruc, "at_point", lambda *_: {"values": [[1, 0.5]], "pending": False})
    monkeypatch.setattr(raincast, "at_point", lambda *_: {"values": [], "pending": False})
    client = TestClient(app)
    maps.save({**maps.defaults(), "radar_ruc": True})
    assert "later" not in dwd()  # only after the radar's own forecast
    maps.save({**maps.defaults(), "radar_forecast": True})
    assert "later" not in dwd()
    assert "later" not in client.get("/api/radar/nowcast").json()
    maps.save({**maps.defaults(), "radar_forecast": True, "radar_ruc": True})
    assert dwd()["later"] == "ICON-D2-RUC"
    assert client.get("/api/radar/nowcast").json()["later"]["values"] == [[1, 0.5]]
    switches.save(low_spec=True)
    assert "later" not in dwd() and dwd()["forecast_minutes"] == 120


class _Trickle:
    """A connection that is never silent and never done."""

    status_code = 200

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.closed = True

    def raise_for_status(self):
        pass

    def iter_content(self, _):
        while True:
            time.sleep(0.01)
            yield b"x"


def test_a_trickling_download_ends_and_drops_its_connection(monkeypatch):
    answer = _Trickle()
    monkeypatch.setattr(icon_native, "get_session", lambda: SimpleNamespace(get=lambda *a, **k: answer))
    with pytest.raises(TimeoutError):
        icon_native._get("http://dwd", timeout=10, within=0.05)
    assert answer.closed


def test_a_slow_file_is_asked_for_again(files, monkeypatch):
    slow = {"left": 2}

    def get(url, timeout=None, within=None):
        if "H20M" in url and slow["left"]:
            slow["left"] -= 1
            raise TimeoutError(url)
        return url

    monkeypatch.setattr(icon_native, "_get", get)
    assert len(ruc.read_run(RUN, {"a": HAMBURG}, NOW)["a"]) == 27


def test_the_next_try_goes_on_where_the_last_one_stopped(files, monkeypatch):
    away = {"now": True}

    def get(url, timeout=None, within=None):
        if away["now"] and url.endswith("PT005H00M.grib2"):
            raise TimeoutError(url)
        return url

    monkeypatch.setattr(icon_native, "_get", get)
    with pytest.raises(TimeoutError):
        ruc.read_run(RUN, {"a": HAMBURG}, NOW)
    read = len(files)
    away["now"] = False
    assert len(ruc.read_run(RUN, {"a": HAMBURG}, NOW)["a"]) == 27
    assert len(files) == 28 and read == 17


def test_the_whole_run_has_a_limit(files, monkeypatch):
    monkeypatch.setattr(ruc, "RUN_LIMIT", -1.0)
    with pytest.raises(TimeoutError):
        ruc.read_run(RUN, {"a": HAMBURG}, NOW)
    assert files == []


@pytest.mark.skipif(not ccsds.available(), reason="libaec is not installed")
def test_an_unpacked_field_leaves_nothing_behind():
    """No reference loops: each held a field's megabytes until Python's next
    full collection, some 40 MB for every run read."""
    samples = np.arange(4096) % 200
    packed = ccsds.encode(samples, 8, ccsds.AEC_DATA_PREPROCESS)
    ccsds.decode(packed, 4096, 8, ccsds.AEC_DATA_PREPROCESS, 32, 128)
    gc.collect()
    gc.disable()
    gc.set_debug(gc.DEBUG_SAVEALL)
    try:
        assert (ccsds.decode(packed, 4096, 8, ccsds.AEC_DATA_PREPROCESS, 32, 128) == samples).all()
        gc.collect()
        # ctypes' own small type objects may loop; the buffers must not.
        assert not [thing for thing in gc.garbage if isinstance(thing, ctypes.Array)]
    finally:
        gc.set_debug(0)
        gc.garbage.clear()
        gc.enable()
