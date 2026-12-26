"""The box a map is held inside: only ground the data covers, the event in it."""

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from app.dwd import pollen, radar, reach

ROOT = Path(__file__).resolve().parent.parent
GERMANY = {
    "Hamburg": (53.561, 9.986), "Berlin": (52.52, 13.41), "München": (48.14, 11.58), "Freiburg": (47.99, 7.85),
    "Aachen": (50.78, 6.08), "Görlitz": (51.15, 14.99), "Flensburg": (54.78, 9.44), "Garmisch": (47.49, 11.1),
}


def test_dwd_reach_matches_the_composite():
    # Read off DWD's picture of 2026-12-26: clear ground, and its grey.
    seen = [(53.0, 5.0), (52.6, 16.0), (55.6, 12.0), (46.6, 8.0), (50.0, 15.0)]
    grey = [(52.4, 4.6), (48.21, 16.37), (55.0, 5.0), (46.6, 5.9), (56.0, 9.0), (49.0, 16.0)]
    assert [bool(reach.dwd_sees(np.array(a), np.array(b))) for a, b in seen] == [True] * len(seen)
    assert [bool(reach.dwd_sees(np.array(a), np.array(b))) for a, b in grey] == [False] * len(grey)


@pytest.mark.parametrize("place", GERMANY)
def test_dwd_box_holds_the_event_and_nothing_unseen(place):
    lat, lon = GERMANY[place]
    south, west, north, east = reach.dwd_box(lat, lon)
    assert south < lat < north and west < lon < east
    lats, lons = np.linspace(south, north, 150), np.linspace(west, east, 150)
    assert reach.dwd_sees(lats[:, None], lons[None, :]).all()
    first = radar.sources_for(lat, lon)[0]
    assert first["id"] == "dwd" and first["view"] == [south, west, north, east]


def test_beside_dwds_edge_opera_comes_first():
    assert [s["id"] for s in radar.sources_for(54.9, 8.3)] == ["opera", "dwd"]  # Sylt
    assert [s["id"] for s in radar.sources_for(55.6073, 12.9944)] == ["opera"]  # Malmö, on the very edge
    assert [s["id"] for s in radar.sources_for(48.2082, 16.3738)] == ["opera"]  # Vienna: DWD is all grey there


@pytest.mark.parametrize("lat, lon", [(48.86, 2.35), (64.1, -21.9), (60.17, 24.9), (38.7, -9.1), (37.98, 23.7)])
def test_opera_box(lat, lon):
    south, west, north, east = reach.opera_box(lat, lon)
    assert south < lat < north and west < lon < east
    assert reach.opera_sees(np.linspace(south, north, 60)[:, None], np.linspace(west, east, 60)[None, :]).all()


def test_pollen_only_where_the_event_is_on_its_grid():
    assert pollen.covers_place(52.52, 13.41)
    assert not pollen.covers_place(48.86, 2.35)  # Paris: only a corner of its map


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_page_finds_the_part_of_a_field_with_numbers():
    """static/mapfence.js reach(): a model whose edge runs aslant."""
    script = """
    global.window = {};
    require(process.argv[1]);
    const nx = 60, ny = 40, value = new Float32Array(nx * ny);
    for (let r = 0; r < ny; r++) for (let c = 0; c < nx; c++) value[r * nx + c] = c > 40 + r / 4 ? NaN : 1;
    const field = { bbox: [45, 5, 51, 20], nx, ny, layers: { value } };
    const full = { bbox: [45, 5, 51, 20], nx, ny, layers: { value: new Float32Array(nx * ny) } };
    const F = window.FW_MAPFENCE;
    console.log(JSON.stringify([F.reach(field, 48, 13), F.reach(full, 48, 13), F.reach(field, 48, 19.9)]));
    """
    out = subprocess.run(["node", "-e", script, str(ROOT / "static" / "mapfence.js")],
                         capture_output=True, text=True, check=True).stdout
    held, full, outside = json.loads(out)
    (south, west), (north, east) = held
    assert south < 48 < north and west == 5 and 13 < east < 18
    for lat in np.linspace(south, north, 30):
        row = (51 - lat) / 6 * 39
        assert (east - 5) / 15 * 59 <= 40 + np.ceil(row) / 4 + 1e-6 or (east - 5) / 15 * 59 <= 40 + np.floor(row) / 4 + 1
    whole = [[45, 5], [51, 20]]
    assert full == whole and outside == whole  # no hole; the place itself has no number
