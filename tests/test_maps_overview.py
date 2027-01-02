"""The overview chart (2026-12-13): the snow rule, the highs and lows, the
regridding, the line layers' storage, and the look the owner asked for
(white paper, see-through layers, solid 500 hPa lines, stepped colours).

No network: synthetic fields only."""

import math

import numpy as np
import pytest

from app.mapping import maps

# A box over central Europe, 20 by 40 degrees, on a 0.2 degree grid.
BIG = (40.0, -10.0, 60.0, 30.0)
SHAPE = (101, 201)


def _km_grid(bbox=BIG, shape=SHAPE):
    """km north and east of the box's south-west corner, per grid point."""
    south, west, north, east = bbox
    lat = np.linspace(north, south, shape[0])[:, None]
    lon = np.linspace(west, east, shape[1])[None, :]
    y = (lat - south) * 111.2
    x = (lon - west) * 111.2 * np.cos(np.radians((south + north) / 2))
    return np.broadcast_to(y, shape), np.broadcast_to(x, shape), lat, lon


def _blob(lat0, lon0, depth, sigma_km=400.0):
    """A round pressure system of ``depth`` hPa (negative: a low)."""
    y, x, _, _ = _km_grid()
    south, west, north, _ = BIG
    y0 = (lat0 - south) * 111.2
    x0 = (lon0 - west) * 111.2 * math.cos(math.radians((south + north) / 2))
    return depth * np.exp(-((y - y0) ** 2 + (x - x0) ** 2) / (2 * sigma_km ** 2))


# ------------------------------------------------------------ snow or rain

def test_snow_from_the_models_own_snowfall():
    precip = np.array([[1.0, 1.0, 0.0]])
    arrays = {"snowfall_water_equivalent": np.array([[0.6, 2.0, 0.0]]), "rain": np.array([[0.4, 0.0, 0.0]])}
    snow, rule = maps.snow_part(arrays, precip, 1.0)
    assert rule == "model"
    # Never more snow than precipitation, whatever the two fields say.
    assert snow.tolist() == [[0.6, 1.0, 0.0]]


def test_snow_is_the_rest_of_the_rain_without_a_snow_field():
    precip = np.array([[1.0, 2.0]])
    snow, rule = maps.snow_part({"rain": np.array([[0.25, 2.0]])}, precip, 1.0)
    assert rule == "model rain"
    assert snow.tolist() == [[0.75, 0.0]]


def test_snow_from_the_2m_temperature_as_a_last_resort():
    t2m = np.array([[-3.0, 0.5, 1.5, 2.5, 8.0]])
    precip = np.ones_like(t2m)
    snow, rule = maps.snow_part({"temperature_2m": t2m}, precip, 1.0)
    assert rule == "2 m temperature"
    # All snow at or below 0.5 °C, all rain from 2.5 °C, half at 1.5 °C.
    assert snow.ravel() == pytest.approx([1.0, 1.0, 0.5, 0.0, 0.0])


def test_snow_per_hour_over_longer_steps():
    precip = np.array([[1.0]])  # already mm/h
    snow, _ = maps.snow_part({"snowfall_water_equivalent": np.array([[3.0]])}, precip, 3.0)
    assert snow.item() == pytest.approx(1.0)  # 3 mm in 3 hours


# ------------------------------------------------------------ highs and lows

def test_a_high_and_a_low_are_found_with_their_pressure():
    pmsl = 1013.0 + _blob(50.0, 0.0, 15.0) + _blob(50.0, 20.0, -20.0)
    centres = maps.pressure_centres(pmsl, BIG)
    kinds = sorted(c["type"] for c in centres)
    assert kinds == ["H", "L"]
    high = next(c for c in centres if c["type"] == "H")
    low = next(c for c in centres if c["type"] == "L")
    assert high["lat"] == pytest.approx(50.0, abs=0.5) and high["lon"] == pytest.approx(0.0, abs=0.5)
    assert low["lat"] == pytest.approx(50.0, abs=0.5) and low["lon"] == pytest.approx(20.0, abs=0.5)
    # The unsmoothed central pressure, in whole hPa.
    assert high["hpa"] == 1028 and low["hpa"] == 993


def test_a_low_at_the_edge_of_the_map_is_not_named():
    # Its centre is off the map: the lowest point on the map is only where
    # the map stops.
    pmsl = 1013.0 + _blob(50.0, -10.5, -20.0)
    assert [c for c in maps.pressure_centres(pmsl, BIG) if c["type"] == "L"] == []


def test_a_shallow_dip_is_not_a_low():
    pmsl = 1013.0 + _blob(50.0, 10.0, -1.0)  # 1 hPa: under the 2 hPa it must stand out
    assert maps.pressure_centres(pmsl, BIG) == []


def test_few_centres_the_most_prominent_first():
    # Five closed lows, tight enough (250 km) that each is a low of its own,
    # not a lobe on its neighbour's trough.
    pmsl = 1013.0 + sum(_blob(lat, lon, -d, sigma_km=250.0) for lat, lon, d in
                        ((45, 0, 8.0), (45, 12, 20.0), (45, 24, 12.0), (55, 6, 16.0), (55, 18, 6.0)))
    assert len([c for c in maps.pressure_centres(pmsl, BIG, most=9) if c["type"] == "L"]) == 5
    lows = [c for c in maps.pressure_centres(pmsl, BIG) if c["type"] == "L"]
    assert len(lows) == maps.CENTRE_MOST
    prominence = [c["prominence"] for c in lows]
    assert prominence == sorted(prominence, reverse=True)
    assert [(round(c["lat"]), round(c["lon"])) for c in lows] == [(45, 12), (55, 6), (45, 24)]


# ------------------------------------------------------------ the grid

def test_regrid_keeps_the_corners_on_the_corners():
    y, x = np.mgrid[0:20, 0:30]
    plane = 3.0 * y + 2.0 * x  # bilinear keeps a plane exactly
    finer = maps.regrid(plane, 39, 59)
    assert finer[0, 0] == pytest.approx(plane[0, 0])
    assert finer[-1, -1] == pytest.approx(plane[-1, -1])
    assert finer[0, -1] == pytest.approx(plane[0, -1]) and finer[-1, 0] == pytest.approx(plane[-1, 0])
    assert finer[19, 29] == pytest.approx(plane.mean(), abs=0.05)  # the middle stays the middle


def test_regrid_coarser_does_not_invent_values():
    rng = np.random.default_rng(1)
    noisy = 10.0 + rng.normal(0.0, 1.0, (200, 300))
    coarse = maps.regrid(noisy, 40, 60)
    assert coarse.shape == (40, 60)
    assert noisy.min() <= coarse.min() and coarse.max() <= noisy.max()
    # Blurred before it is thinned: a fifth of the points do not keep the noise.
    assert coarse.std() < noisy.std() / 2


# ------------------------------------------------------------ storage

def test_line_layers_are_stored_off_the_round_levels():
    # A flat-bottomed low exactly at 516 gpdm: stored on the level, its 516
    # line ran around the plateau's cells in straight pieces.
    z500 = np.full((30, 40), 540.0)
    z500[10:20, 10:30] = 516.0
    _, meta = maps._encode_layer(z500, for_lines=True)
    stored = (516.0 - meta["lo"]) / meta["step"]
    assert abs(stored - round(stored)) == pytest.approx(0.5, abs=1e-6)
    _, plain = maps._encode_layer(z500)
    assert meta["step"] == pytest.approx(plain["step"] / 10)


@pytest.mark.parametrize("key", [k for k, kind in maps.KINDS.items() if kind.stored_step])
def test_stored_steps_never_sit_on_an_edge(key):
    """Rain stored in 0.1 mm: an edge at 0.1 would follow the grid's cells.
    The page's edges sit midway between two stored values."""
    kind = maps.KINDS[key]
    q = kind.stored_step
    for number, edge in zip(kind.bands, maps._paint(key)["edges"]):
        steps = edge / q
        assert abs(steps - round(steps)) == pytest.approx(0.5, abs=1e-6)  # midway
        below, above = math.floor(steps) * q, math.ceil(steps) * q
        # The stored value under the key's number stays under the edge, the
        # one at or above it stays above.
        assert below < number - 1e-9 and above >= number - 1e-9


# ------------------------------------------------------------ the look

def test_the_overview_is_printed_on_white_paper():
    paint = maps._paint("overview")
    assert paint["type"] == "overview" and paint["paper"] == "#ffffff"
    # Layers see-through, bottom to top: temperature, cloud, then rain and snow.
    assert max(c[3] for c in paint["temperature"]["colors"]) < 255
    assert max(c[3] for c in paint["clouds"]["colors"]) < 0.9 * 255
    for bands, most in ((paint["precip"]["rain"], maps.OVERVIEW_RAIN_ALPHA), (paint["precip"]["snow_bands"], maps.OVERVIEW_SNOW_ALPHA)):
        assert max(c[3] for c in bands["colors"]) <= round(most * 255)
    # The ground is everywhere: colder than the scale is its first colour.
    assert paint["temperature"]["clear_below"] is False


def test_the_two_line_sets_differ_by_colour_and_width_not_dashes():
    pmsl, z500 = maps.OVERVIEW_LINES
    assert (pmsl["layer"], z500["layer"]) == ("pmsl", "z500")
    assert pmsl["dash"] is None and z500["dash"] is None
    assert pmsl["ink"].lower() == "#ffffff" and z500["ink"].lower() != pmsl["ink"].lower()
    assert z500["width"] > pmsl["width"]
    assert pmsl["levels"][1] - pmsl["levels"][0] == 4.0  # hPa
    assert z500["levels"][1] - z500["levels"][0] == 4.0  # gpdm


def test_neighbouring_temperature_steps_can_be_told_apart():
    bands = maps.overview_temperature_bands()
    assert len(bands) == len(maps.OVERVIEW_TEMP_EDGES) - 1
    for a, b in zip(bands, bands[1:]):
        assert max(abs(a[k] - b[k]) for k in range(3)) >= 8, (a, b)
    # 0 °C is an edge: the freezing line is a step's border, not inside one.
    assert 0.0 in maps.OVERVIEW_TEMP_EDGES


def test_the_overview_key_has_rain_and_snow_and_opaque_swatches():
    key = maps.legend("overview")
    assert [row["label"] for row in key["overlays"]] == ["Rain", "Snow"]
    assert all(band["color"].startswith("rgb(") for band in key["bands"])
    assert key["contours"] is True
