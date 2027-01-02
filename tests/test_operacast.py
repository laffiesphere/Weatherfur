"""OPERA's newest scan moved along (app/mapping/operacast.py). No network: the rain is
drawn here."""

import time
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.mapping import maps, opera, operacast
from app.main import app

W = operacast.WINDOW
PARIS = (48.86, 2.35)
SCAN_AT = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)


def _rain(down=0, right=0, seed=3):
    """Showers of several sizes, moved by whole cells."""
    rng = np.random.default_rng(seed)
    rows, cols = np.mgrid[0:W, 0:W]
    field = np.zeros((W, W), dtype=np.float32)
    for r, c, size in zip(rng.uniform(-40, W + 40, 60), rng.uniform(-40, W + 40, 60), rng.uniform(3, 11, 60)):
        field += 4 * np.exp(-((rows - r - down) ** 2 + (cols - c - right) ** 2) / (2 * size**2))
    return np.where(field > 0.3, field, 0).astype(np.float32)


def test_finds_the_movement():
    state, shift = operacast.movement([_rain(3 * i, 9 * i) for i in range(3)])
    assert state == "moving"
    assert shift == pytest.approx((3, 9), abs=0.6)


def test_echoes_that_stand_still_do_not_stop_the_rain():
    clutter = np.zeros((W, W), dtype=np.float32)
    clutter[np.random.default_rng(1).integers(0, W, 500), np.random.default_rng(2).integers(0, W, 500)] = 2
    state, shift = operacast.movement([np.maximum(_rain(-4 * i, 7 * i), clutter) for i in range(3)])
    assert state == "moving"
    assert shift == pytest.approx((-4, 7), abs=0.6)


def test_dry_and_unclear():
    dry = np.zeros((W, W), dtype=np.float32)
    assert operacast.movement([dry] * 3) == ("dry", None)
    # A drop near the event and nothing to tell a direction from.
    drop = dry.copy()
    drop[W // 2, W // 2] = 1
    assert operacast.movement([drop] * 3) == ("unclear", None)
    # Other showers in every scan: no direction carries them.
    noise = [(np.random.default_rng(i).random((W, W)) > 0.95).astype(np.float32) for i in range(3)]
    assert operacast.movement(noise) == ("unclear", None)


class _Scan:
    def __init__(self, i):
        self.valid = SCAN_AT + timedelta(minutes=15 * (i - 2))
        self.stamp = self.valid.strftime("%Y%m%d%H%M")
        self.field = _rain(3 * i, 9 * i)


@pytest.fixture
def scans(monkeypatch):
    found = [_Scan(i) for i in range(3)]
    monkeypatch.setattr(opera, "latest", lambda: found[-1])
    monkeypatch.setattr(opera, "newest_known", lambda: found[-1].stamp)
    monkeypatch.setattr(opera, "recent", lambda count: found[-count:])
    monkeypatch.setattr(opera, "known", lambda stamp: next((s for s in found if s.stamp == stamp), None))
    monkeypatch.setattr(operacast, "crop", lambda scan, lat, lon: scan.field.astype(np.float16))
    monkeypatch.setattr(maps, "current", lambda: {**maps.defaults(), "radar_forecast": True})
    operacast.reset()
    yield found
    operacast.reset()


def _wait(now):
    for _ in range(200):
        body = operacast.at_point(*PARIS, now)
        if not body["pending"]:
            return body
        time.sleep(0.02)
    raise AssertionError("never finished")


def test_frames_are_the_clocks_ten_minutes(scans):
    now = SCAN_AT + timedelta(minutes=17)
    assert operacast.at_point(*PARIS, now)["pending"] is True  # never waits
    body = _wait(now)
    assert body["state"] == "moving"
    minutes = [(f["t"] - SCAN_AT.timestamp()) / 60 for f in body["frames"]]
    assert minutes == [0, 20, 30, 40, 50, 60, 70]
    assert "tiles" not in body["frames"][0]
    assert body["frames"][1]["tiles"].startswith(f"/tiles/opera/{scans[-1].stamp}/")
    assert all(f["mm"] is None or f["mm"] >= 0 for f in body["frames"])


def test_the_rain_upwind_arrives(scans):
    body = _wait(SCAN_AT + timedelta(minutes=17))
    truth = _rain(3 * 2 + 3 * 2, 9 * 2 + 9 * 2)  # half an hour on
    here = truth[W // 2 - 1:W // 2 + 2, W // 2 - 1:W // 2 + 2].mean() / 6
    assert body["frames"][2]["mm"] == pytest.approx(here, abs=0.15)


def test_an_old_scan_gives_no_forecast(scans):
    _wait(SCAN_AT + timedelta(minutes=17))
    assert operacast.at_point(*PARIS, SCAN_AT + opera.MAX_AGE + timedelta(minutes=1))["frames"] == []


def test_only_movements_handed_out_are_drawn(scans, monkeypatch):
    drawn = []
    monkeypatch.setattr(opera, "in_domain", lambda z, x, y: True)
    monkeypatch.setattr(opera, "tile_png", lambda scan, z, x, y, ahead=(0, 0): drawn.append(ahead) or b"png")
    client = TestClient(app)
    path = _wait(SCAN_AT + timedelta(minutes=17))["frames"][2]["tiles"].format(z=6, x=32, y=22)
    assert client.get(path).status_code == 200
    assert drawn[0] == pytest.approx((6, 18), abs=1.2)  # two scans' worth
    stamp = scans[-1].stamp
    assert client.get(f"/tiles/opera/{stamp}/55_55/30/6/32/22.png").status_code == 404
    assert client.get(path.replace("/30/", "/500/")).status_code == 404
    assert len(drawn) == 1
