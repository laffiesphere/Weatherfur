"""ICON's own triangles on the maps (app/providers/spatial.py, cell_layout)."""

import numpy as np
import pytest

from app.providers import catalogue, spatial

BOX = (50.0, 8.0, 53.0, 13.0)


def _cells(seed=1, step=0.04):
    """Scattered cells over 45-58 N, 0-20 E, in DWD's manner: no rows."""
    rng = np.random.default_rng(seed)
    lats, lons = np.meshgrid(np.arange(45, 58, step), np.arange(0, 20, step * 1.6), indexing="ij")
    lat = (lats + rng.uniform(-step / 4, step / 4, lats.shape)).ravel().astype(np.float32)
    lon = (lons + rng.uniform(-step / 3, step / 3, lons.shape)).ravel().astype(np.float32)
    return lat, lon


class _Child:
    def __init__(self, values):
        self.values = values[None, :]
        self.read = 0

    def __getitem__(self, key):
        part = self.values[key]
        self.read += part.size
        return part


def test_a_place_gets_its_own_weather():
    lat, lon = _cells()
    layout = spatial.cell_layout(lat, lon, BOX)
    child = _Child(lat * 2 + lon)
    out = spatial._read_cells(child, layout)
    lats, lons = np.linspace(BOX[0], BOX[2], out.shape[0]), np.linspace(BOX[1], BOX[3], out.shape[1])
    want = lats[:, None] * 2 + lons[None, :]
    assert layout.inside.all()
    assert np.abs(out - want).max() < 0.12  # a cell is 0.04 to 0.064 degrees
    assert child.read < lat.size * 0.6  # only the stretches over the box


def test_outside_the_model_is_empty():
    lat, lon = _cells()
    out = spatial._read_cells(_Child(lat), spatial.cell_layout(lat, lon, (56.0, 17.0, 60.0, 23.0)))
    assert np.isnan(out[-1]).all() and np.isnan(out[:, -1]).all()
    assert np.isfinite(out[0, 0])
    far = spatial._read_cells(_Child(lat), spatial.cell_layout(lat, lon, (20.0, -90.0, 24.0, -80.0)))
    assert np.isnan(far).all()


@pytest.mark.parametrize("model", ["icon_d2", "icon_eu"])
def test_icon_maps_read_the_datasets_still_updated(model):
    assert all(name in spatial.CELL_GRIDS for name in catalogue.get(model).maps)
