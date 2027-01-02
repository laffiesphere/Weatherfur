"""The map kinds (2026-11-28): every kind draws, the derived fields are right,
weather charts get their wider box, and the order covers every kind.

No network: ``maps.fields`` is replaced by synthetic arrays."""

import math
from datetime import datetime, timezone

import numpy as np
import pytest

from app.mapping import maps
from app.providers import catalogue

BOX = (52.0, 4.0, 55.0, 16.0)
WHEN = datetime(2026, 11, 28, 12, tzinfo=timezone.utc)


def _synthetic(name: str, shape=(40, 90)) -> np.ndarray:
    y, x = np.mgrid[0 : shape[0], 0 : shape[1]]
    ramp = x / shape[1]
    if name.startswith("temperature_2m"):
        return 2.0 + 20.0 * ramp
    if name.startswith("temperature_"):
        return -10.0 + 15.0 * ramp
    if name.startswith("relative_humidity"):
        return 40.0 + 55.0 * ramp
    if name.startswith(("wind_u_", "wind_v_")):
        return 5.0 + 40.0 * ramp
    if name.startswith("wind_speed_"):
        return 5.0 + 40.0 * ramp
    if name.startswith("wind_direction_"):
        return 270.0 + 0 * ramp
    if name == "pressure_msl":
        return 1000.0 + 30.0 * ramp
    if name.startswith("geopotential_height_500"):
        return 5300.0 + 400.0 * ramp
    if name.startswith("cloud_cover"):
        return 100.0 * ramp
    if name == "visibility":
        return 100.0 + 9000.0 * ramp
    if name == "snow_depth":
        return 0.5 * ramp
    if name == "freezing_level_height":
        return 3000.0 * ramp
    if "radiation" in name:
        return 600.0 * ramp
    return 3.0 * ramp


@pytest.fixture()
def fake_fields(monkeypatch):
    def fields(model, kind_key, valid, bbox):
        option = maps.KINDS[kind_key].needs[0]
        return {
            "arrays": {name: _synthetic(name) for name in option},
            "option": option,
            "run": WHEN,
            "step_h": 1.0,
        }

    monkeypatch.setattr(maps, "fields", fields)


def test_order_names_every_kind_once():
    assert sorted(maps.ORDER) == sorted(maps.KINDS)
    assert len(set(maps.ORDER)) == len(maps.ORDER)
    for kind in maps.KINDS.values():
        assert kind.group in maps.GROUPS


def test_new_kinds_are_off_by_default():
    defaults = maps.defaults()["kinds"]
    for key in ("feels", "dewpoint", "sun", "fog", "layers", "freezing", "snowdepth", "t850", "upper", "jet"):
        assert defaults[key] == "off"
    # What the instance always showed stays as it was, and the overview
    # chart (2026-12-13) is public from the start.
    assert [k for k, v in defaults.items() if v == "public"] == ["overview", "clouds", "temperature", "wind"]


@pytest.mark.parametrize("key", sorted(maps.KINDS))
def test_every_kind_draws(fake_fields, key):
    model = catalogue.get("icon_eu")
    result = maps.render(model, key, WHEN, maps.widen(BOX, maps.KINDS[key].wide), width=360)
    assert result["png"].startswith(b"\x89PNG")
    assert result["min"] is not None


@pytest.mark.parametrize("key", sorted(maps.KINDS))
def test_every_kind_has_a_key(key):
    legend = maps.legend(key)
    assert legend["bands"]
    assert legend["group"] == maps.KINDS[key].group in maps.GROUPS


def test_dew_point_and_apparent_temperature():
    # 20 °C at 50 %: dew point 9.3 °C (Magnus).
    assert maps.dew_point(np.array([20.0]), np.array([50.0]))[0] == pytest.approx(9.26, abs=0.05)
    # Saturated air: dew point is the temperature.
    assert maps.dew_point(np.array([12.0]), np.array([100.0]))[0] == pytest.approx(12.0, abs=0.01)
    # Wind cools, humidity warms (Steadman, no sun).
    calm = maps.apparent(np.array([25.0]), np.array([80.0]), np.array([0.0]))[0]
    windy = maps.apparent(np.array([25.0]), np.array([80.0]), np.array([8.0]))[0]
    dry = maps.apparent(np.array([25.0]), np.array([20.0]), np.array([0.0]))[0]
    assert windy < calm and dry < calm


def test_wind_from_any_level():
    arrays = {"wind_speed_300hPa": np.array([10.0]), "wind_direction_300hPa": np.array([270.0])}
    u, v = maps._wind(arrays, ("wind_speed_300hPa", "wind_direction_300hPa"))
    assert u[0] == pytest.approx(10.0) and v[0] == pytest.approx(0.0, abs=1e-9)  # from the west: eastward
    arrays = {"wind_u_component_300hPa": np.array([3.0]), "wind_v_component_300hPa": np.array([4.0])}
    u, v = maps._wind(arrays, ("wind_u_component_300hPa", "wind_v_component_300hPa"))
    assert (u[0], v[0]) == (3.0, 4.0)


def test_weather_charts_are_wider_and_cost_more():
    wide = maps.widen(BOX, 2.5)
    assert wide[2] - wide[0] == pytest.approx((BOX[2] - BOX[0]) * 2.5)
    assert (wide[0] + wide[2]) / 2 == pytest.approx((BOX[0] + BOX[2]) / 2)
    assert maps.widen(BOX, 1.0) == BOX
    assert maps.field_weight("temperature") == 1
    assert maps.field_weight("clouds") == 2
    assert maps.field_weight("upper") == pytest.approx(2 * maps.KINDS["upper"].wide ** 2)


def test_fog_is_clear_above_five_km(fake_fields):
    from io import BytesIO

    from PIL import Image

    model = catalogue.get("icon_eu")
    png = maps.render(model, "fog", WHEN, BOX, width=200, contours=False)["png"]
    alpha = np.asarray(Image.open(BytesIO(png)))[..., 3]
    # The synthetic visibility grows west to east past 5 km: the east is clear.
    assert alpha[:, :20].mean() > 100
    assert alpha[:, -20:].max() == 0


# ---------------------------------------------------------------- the field as data (2026-11-28)

import json
import shutil
import subprocess
from pathlib import Path


def _decode(body: bytes):
    """What static/fieldlayer.js does, in numpy."""
    assert body[:4] == maps.FIELD_MAGIC
    length = int.from_bytes(body[4:8], "little")
    header = json.loads(body[8 : 8 + length])
    offset, n = 8 + length, header["ny"] * header["nx"]
    out = {}
    for layer in header["layers"]:
        chunk = body[offset : offset + layer["bytes"]]
        offset += layer["bytes"]
        mask = None
        if layer.get("mask"):
            size = (n + 7) // 8
            mask = np.unpackbits(np.frombuffer(chunk[:size], np.uint8), bitorder="little")[:n].astype(bool)
            chunk = chunk[size:]
        low = np.frombuffer(chunk[:n], np.uint8).astype(np.int64)
        high = np.frombuffer(chunk[n : 2 * n], np.uint8).astype(np.int64)
        delta = low | (high << 8)
        delta = np.where(delta >= 32768, delta - 65536, delta).reshape(header["ny"], header["nx"])
        first = np.cumsum(delta[:, 0])
        q = np.cumsum(np.concatenate([first[:, None], delta[:, 1:]], axis=1), axis=1)
        values = layer["lo"] + q * layer["step"]
        if mask is not None:
            values = np.where(mask.reshape(values.shape), np.nan, values)
        out[layer["name"]] = values
    return header, out


@pytest.mark.parametrize("key", sorted(maps.KINDS))
def test_every_kind_as_data(fake_fields, key):
    model = catalogue.get("icon_eu")
    body = maps.field_data(model, key, WHEN, maps.widen(BOX, maps.KINDS[key].wide))["body"]
    header, layers = _decode(body)
    assert header["kind"] == key and header["paint"]["type"] in ("bands", "clouds", "layers", "overview")
    if key in ("wind", "jet"):
        assert set(layers) >= {"u", "v"} and "value" not in layers  # the page works out the speed
    elif key == "clouds":
        assert set(layers) == {"cloud", "rain"}
    elif key == "layers":
        assert set(layers) == {"low", "mid", "high"}
    elif key == "overview":
        assert set(layers) == {"t2m", "cloud", "precip", "snow", "pmsl", "z500"}
        assert [line["layer"] for line in header["isolines"]] == ["pmsl", "z500"]
        return
    else:
        assert "value" in layers
    if maps.KINDS[key].contours:
        assert "lines" in layers and header["contours"]["levels"] == list(maps.KINDS[key].contours)


def test_field_round_trip_is_within_one_step(fake_fields):
    model = catalogue.get("icon_eu")
    got = maps.fields(model, "temperature", WHEN, BOX)
    truth = got["arrays"]["temperature_2m"].copy()
    truth[3:6, 10:14] = np.nan  # a gap: the edge of a model's domain
    values, step = None, None
    data, meta = maps._encode_layer(truth)
    header = {"ny": truth.shape[0], "nx": truth.shape[1], "layers": [{"name": "value", **meta, "bytes": len(data)}]}
    text = json.dumps(header).encode()
    text += b" " * (-len(text) % 4)
    _, layers = _decode(maps.FIELD_MAGIC + len(text).to_bytes(4, "little") + text + data)
    values, step = layers["value"], meta["step"]
    assert np.array_equal(np.isnan(values), np.isnan(truth))
    assert np.nanmax(np.abs(values - truth)) <= step / 2 + 1e-9
    assert step <= (np.nanmax(truth) - np.nanmin(truth)) / 250


def test_field_compresses_well(fake_fields):
    import gzip

    model = catalogue.get("icon_eu")
    body = maps.field_data(model, "temperature", WHEN, BOX)["body"]
    assert len(gzip.compress(body)) < len(body) / 3


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_the_page_decodes_what_the_server_sends(fake_fields, tmp_path):
    model = catalogue.get("icon_eu")
    body = maps.field_data(model, "wind", WHEN, BOX)["body"]
    _, layers = _decode(body)
    (tmp_path / "field.bin").write_bytes(body)
    script = Path(__file__).resolve().parent.parent / "static" / "fieldlayer.js"
    probe = f"""
      globalThis.window = globalThis;
      require({json.dumps(str(script))});
      const buf = require('fs').readFileSync({json.dumps(str(tmp_path / 'field.bin'))});
      const f = window.FW_FIELD.decode(buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.length));
      const pick = (name) => [0, 7, f.nx * 3 + 11, f.ny * f.nx - 1].map((i) => f.layers[name][i]);
      console.log(JSON.stringify({{ u: pick('u'), lines: pick('lines'), value: pick('value') }}));
    """
    out = json.loads(subprocess.run(["node", "-e", probe], capture_output=True, text=True, check=True).stdout)
    nx = layers["u"].shape[1]
    flat_u, flat_lines = layers["u"].ravel(), layers["lines"].ravel()
    for k, i in enumerate([0, 7, nx * 3 + 11, flat_u.size - 1]):
        assert out["u"][k] == pytest.approx(flat_u[i], abs=1e-4)
        if np.isfinite(flat_lines[i]):
            assert out["lines"][k] == pytest.approx(flat_lines[i], abs=1e-3)
        speed = math.hypot(layers["u"].ravel()[i], layers["v"].ravel()[i]) * 3.6
        assert out["value"][k] == pytest.approx(speed, rel=1e-3, abs=0.05)


def test_basemap_levels_are_built():
    root = Path(__file__).resolve().parent.parent / "static" / "vendor" / "basemap"
    coarse = json.loads((root / "l0.json").read_text())["layers"]
    assert {"land", "coast", "border"} <= set(coarse)
    for level in ("l1", "l2"):
        index = json.loads((root / f"{level}.index.json").read_text())
        assert index["tiles"] and all((root / level / f"{x}_{y}.json").is_file() for x, y in index["tiles"])
        # The world, not Europe: tiles on every continent.
        size = index["tile"]
        have = {tuple(t) for t in index["tiles"]}
        for lat, lon in ((40.4, -80.0), (-33.9, 151.2), (35.7, 139.7), (-23.5, -46.6), (-1.3, 36.8)):
            assert (math.floor(lon / size), math.floor(lat / size)) in have, (level, lat, lon)
    places = json.loads((root / "places.json").read_text())["features"]
    assert any(p["properties"]["name"] == "Tokyo" for p in places)


@pytest.mark.parametrize("lat, lon", [(53.55, 9.99), (40.44, -79.99), (-36.85, 174.76), (64.15, -21.94), (1.35, 103.82), (-33.9, 151.2), (78.2, 15.6)])
def test_the_box_is_on_the_globe_anywhere(lat, lon):
    for factor in (1.0, maps.KINDS["upper"].wide):
        south, west, north, east = maps.widen(maps.box_around(lat, lon), factor)
        assert -85 <= south < north <= 85 and -180 <= west < east <= 180
        if factor == 1.0 and abs(lat) < 80:
            assert south <= lat <= north and west <= lon <= east
    # On the map (Web Mercator) the box keeps its shape wherever it is.
    south, west, north, east = maps.box_around(lat, lon)
    if abs(lat) < 70:
        tall = math.degrees(math.log(math.tan(math.pi / 4 + math.radians(north) / 2)) - math.log(math.tan(math.pi / 4 + math.radians(south) / 2)))
        assert (east - west) / tall == pytest.approx(maps.ASPECT, rel=0.12)


def test_a_kind_with_digits_reaches_the_map_endpoints():
    """t850 (850 hPa temperature) was refused by the query pattern [a-z]
    on every map endpoint, so the chart never loaded (found 2026-12-04)."""
    from fastapi.testclient import TestClient

    from app.main import app

    answer = TestClient(app).get("/api/map.field?model=nosuchmodel&kind=t850&time=2026-12-04T1800")
    assert answer.status_code != 422 or "pattern" not in answer.text


def test_a_model_that_misses_the_con_is_not_on_its_page(monkeypatch):
    """2026-12-05: hidden, not greyed. One the admin has not switched on stays."""
    models = ["icon_eu", "icon_d2", "gfs"]
    view = {"models": models, "kinds": ["temperature"], "states": {}, "default_model": "icon_eu", "contours": True, "radar": True, "pollen": False}
    monkeypatch.setattr(maps, "visible", lambda level: view)
    monkeypatch.setattr(maps, "kinds_of", lambda model: {"temperature": ("temperature_2m",)})
    monkeypatch.setattr(maps, "times_of", lambda model: {"run": WHEN, "times": [WHEN]})

    chicago = (41.98, -87.86)
    info = maps.describe("public", maps.box_around(*chicago), chicago)
    assert [m["id"] for m in info["models"]] == ["gfs"]
    listed = {m["id"]: m["why"] for m in info["catalogue"]}
    assert "icon_d2" not in listed and "ukmo_ukv" not in listed
    assert listed["ecmwf_ifs"] == "not_offered"
    assert info["place"] == {"latitude": 41.98, "longitude": -87.86}

    # ICON-D2 reaches part of the box around Warsaw, but not Warsaw.
    warsaw = (52.23, 21.0)
    box = maps.box_around(*warsaw)
    assert maps._covers_box(catalogue.get("icon_d2"), box) == "part"  # noqa: SLF001
    assert [m["id"] for m in maps.describe("public", box, warsaw)["models"]] == ["icon_eu", "gfs"]
    # Credited as the maps are read: Open-Meteo's files, not DWD's own.
    assert info["models"][0]["attribution"] == "NOAA GFS via Open-Meteo.com"
    assert maps.describe("public", box, warsaw)["models"][0]["attribution"] == "DWD ICON-EU via Open-Meteo.com"


@pytest.mark.parametrize("place, opens", [
    ((53.56, 9.99), "icon_d2"),   # Hamburg: the admin's choice
    ((48.21, 16.37), "icon_d2"),  # Vienna: near the edge, with room to spare
    ((54.44, 18.57), "icon_eu"),  # Sopot: ICON-D2 has it, and ends right beside it
    ((41.98, -87.86), "gfs"),     # Chicago: neither reaches it
])
def test_maps_open_with_a_model_that_has_room_around_the_event(monkeypatch, place, opens):
    models = ["icon_d2", "gfs", "icon_eu"]
    view = {"models": models, "kinds": ["temperature"], "states": {}, "default_model": "icon_d2", "contours": True, "radar": True, "pollen": False}
    monkeypatch.setattr(maps, "visible", lambda level: view)
    monkeypatch.setattr(maps, "kinds_of", lambda model: {"temperature": ("temperature_2m",)})
    monkeypatch.setattr(maps, "times_of", lambda model: {"run": WHEN, "times": [WHEN]})
    info = maps.describe("public", maps.box_around(*place), place)
    assert info["default_model"] == opens
    if place == (54.44, 18.57):
        assert "icon_d2" in [m["id"] for m in info["models"]]
