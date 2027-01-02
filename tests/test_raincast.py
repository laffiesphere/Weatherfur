"""DWD's radar forecast: the admin's switch, the numbers at an event
(app/dwd/raincast.py) and the row under the map (static/raincast.js).
No network: DWD's answer is written here."""

import json
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.mapping import maps
from app.dwd import radar, raincast
from app.main import app

HAMBURG = (53.56, 9.99)
ROW_JS = Path(__file__).resolve().parents[1] / "static" / "raincast.js"


def _body(*values):
    return {"features": [
        {"properties": {"RV_ANALYSIS": v, "TIME": f"2026-12-27T20:{5 * i:02d}:00Z"}} for i, v in enumerate(values)
    ]}


@pytest.fixture
def switched_on(monkeypatch):
    monkeypatch.setattr(maps, "current", lambda: {**maps.defaults(), "radar_forecast": True})
    raincast._places.clear()
    yield
    raincast._places.clear()


def test_dry_and_holes():
    values = raincast.parse(_body(-0.001, 0.111, 4294967.0, None))
    assert [mm for _, mm in values] == [0.0, 0.111, None, None]
    assert values[1][0] - values[0][0] == 300


def test_asks_for_no_time_that_may_not_exist():
    asked = raincast.params(*HAMBURG, datetime(2026, 12, 27, 20, 58, 31, tzinfo=timezone.utc))
    assert asked["time"] == "2026-12-27T20:50:00.000Z/2026-12-27T22:45:00.000Z"


def test_off_by_default():
    assert maps.defaults()["radar_forecast"] is False
    assert all("forecast_minutes" not in s for s in radar.sources_for(*HAMBURG))
    assert TestClient(app).get("/api/radar/nowcast").status_code == 404


def test_the_admins_choice_is_kept():
    maps.save({**maps.defaults(), "radar_forecast": True})
    assert maps.current()["radar_forecast"] is True
    dwd = next(s for s in radar.sources_for(*HAMBURG) if s["id"] == "dwd")
    assert dwd["forecast_minutes"] == raincast.MINUTES
    maps.save({**maps.defaults()})
    assert maps.current()["radar_forecast"] is False


def test_only_dwds_radar_has_it(switched_on):
    by_id = {s["id"]: s for s in radar.sources_for(*HAMBURG)}
    assert by_id["dwd"]["forecast_minutes"] == 120
    assert "forecast_minutes" not in by_id["opera"]
    assert all("forecast_minutes" not in s for s in radar.sources_for(48.86, 2.35))  # Paris


def test_answers_at_once_and_asks_once(switched_on, monkeypatch):
    calls = []

    def slow(lat, lon):
        calls.append((lat, lon))
        time.sleep(0.2)
        return [[0, 0.1]]

    monkeypatch.setattr(raincast, "_fetch", slow)
    first = raincast.at_point(*HAMBURG)
    second = raincast.at_point(*HAMBURG)
    assert first == second == {"step_minutes": 5, "unit": "mm", "values": [], "pending": True}
    time.sleep(0.5)
    assert raincast.at_point(*HAMBURG)["values"] == [[0, 0.1]]
    assert not raincast.at_point(*HAMBURG)["pending"]
    assert len(calls) == 1


def test_leaves_dwd_alone_after_a_failure(switched_on, monkeypatch):
    calls = []

    def broken(lat, lon):
        calls.append(1)
        raise OSError("away")

    monkeypatch.setattr(raincast, "_fetch", broken)
    raincast.at_point(*HAMBURG)
    time.sleep(0.2)
    assert raincast.at_point(*HAMBURG) == {"step_minutes": 5, "unit": "mm", "values": [], "pending": False}
    assert len(calls) == 1


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_row_in_words():
    script = """
      global.window = {};
      require(process.argv[1]);
      const R = window.FW_RAINCAST, five = 300000;
      const times = R.timesFrom(Date.UTC(2026, 11, 27, 20, 58, 31), 120);
      const row = (...mm) => R.summary(mm, times.slice(0, mm.length));
      console.log(JSON.stringify({
        n: times.length, first: R.iso(times[0]), last: R.iso(times[times.length - 1]),
        clock: times.slice(1).every((t) => t % 600000 === 0),
        sum: R.tenMinutes([[times[0] / 1000 - 300, 0.1], [times[0] / 1000, 0.2], [times[2] / 1000, 1]], [times[0], times[2]]),
        dry: row(0, 0, 0), from: row(0, 0.3, 0), until: row(0.3, 0.3, 0), lasts: row(0.3, 0.3), gap: row(0.3, 0, 0.3), hole: row(0, null, 0), late: row(0, 0, null), one: row(0, null),
        t1: times[1], t2: times[2],
      }));
    """
    out = json.loads(subprocess.run(["node", "-e", script, str(ROW_JS)], check=True, capture_output=True, text=True).stdout)
    assert (out["n"], out["first"], out["last"]) == (12, "2026-12-27T20:55:00.000Z", "2026-12-27T22:40:00.000Z")
    assert out["clock"]
    assert out["sum"][0] == pytest.approx(0.3) and out["sum"][1] is None
    assert out["dry"] == ["radar.fcDry", out["t2"]]
    assert out["from"] == ["radar.fcFrom", out["t1"]]
    assert out["until"] == ["radar.fcUntil", out["t2"]]
    assert out["gap"] == ["radar.fcLasts", out["t2"]]
    assert out["lasts"] == ["radar.fcLasts", out["t1"]]
    assert out["hole"] is None and out["one"] is None
    assert out["late"] == ["radar.fcDry", out["t1"]]
