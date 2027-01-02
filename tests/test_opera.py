"""The European radar (app/mapping/opera.py) and which radar covers which place
(app/dwd/radar.py). No network: the GeoTIFF is built here, byte by byte."""

import io
import struct
import zlib
from datetime import datetime, timezone

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.mapping import opera
from app.config import settings
from app.dwd import radar
from app.main import app


# ---------------------------------------------------------------- projection

@pytest.mark.parametrize(
    "lat, lon, col, row",
    [
        # The corners the ODIM twin of the composite states (/where).
        (67.0228327624372, -39.5357864125034, 0, 0),
        (67.6210371071631, 57.8119647501499, 1900, 0),
        (31.7462153182675, -10.4345768386404, 0, 2200),
        (31.987650276733, 29.421038635578, 1900, 2200),
    ],
)
def test_projection_lands_on_the_stated_corners(lat, lon, col, row):
    x, y = opera.to_pixels(np.array(lat), np.array(lon))
    assert float(x) == pytest.approx(col, abs=1e-3)
    assert float(y) == pytest.approx(row, abs=1e-3)


def test_frame_covers_europe_and_not_elsewhere():
    assert opera.covers(53.56, 9.99)  # Hamburg
    assert opera.covers(52.23, 21.0)  # Warsaw
    assert opera.covers(40.4, -3.7)  # Madrid
    assert not opera.covers(41.88, -87.63)  # Chicago
    assert not opera.covers(35.68, 139.69)  # Tokyo


# ---------------------------------------------------------------- the file

def _cog(width: int, height: int, tile: int, value_at) -> bytes:
    """A little-endian tiled TIFF as OPERA writes it: float32, two samples
    (rate, quality) interleaved, deflate, no predictor, one image."""
    across, down = -(-width // tile), -(-height // tile)
    blobs = []
    for ty in range(down):
        for tx in range(across):
            data = np.zeros((tile, tile, 2), dtype="<f4")
            for r in range(tile):
                for c in range(tile):
                    data[r, c, 0] = value_at(ty * tile + r, tx * tile + c)
                    data[r, c, 1] = 1.0
            blobs.append(zlib.compress(data.tobytes()))
    tags = [
        (256, 3, 1, width), (257, 3, 1, height), (258, 3, 2, None), (259, 3, 1, 8),
        (262, 3, 1, 1), (277, 3, 1, 2), (284, 3, 1, 1), (317, 3, 1, 1),
        (322, 3, 1, tile), (323, 3, 1, tile), (324, 4, len(blobs), "offsets"),
        (325, 4, len(blobs), "counts"), (339, 3, 2, None),
    ]
    ifd_at = 8
    extra_at = ifd_at + 2 + 12 * len(tags) + 4
    offsets_at = extra_at
    counts_at = offsets_at + 4 * len(blobs)
    data_at = counts_at + 4 * len(blobs)
    offsets, at = [], data_at
    for blob in blobs:
        offsets.append(at)
        at += len(blob)
    out = bytearray(b"II*\x00" + struct.pack("<I", ifd_at))
    out += struct.pack("<H", len(tags))
    for tag, kind, count, value in tags:
        if tag == 258:
            out += struct.pack("<HHIHH", tag, kind, count, 32, 32)
        elif tag == 339:
            out += struct.pack("<HHIHH", tag, kind, count, 3, 3)
        elif value == "offsets":
            out += struct.pack("<HHII", tag, kind, count, offsets_at) if count > 1 else struct.pack("<HHII", tag, kind, count, offsets[0])
        elif value == "counts":
            out += struct.pack("<HHII", tag, kind, count, counts_at) if count > 1 else struct.pack("<HHII", tag, kind, count, len(blobs[0]))
        else:
            out += struct.pack("<HHIHH", tag, kind, count, value, 0)
    out += struct.pack("<I", 0)
    out += struct.pack(f"<{len(blobs)}I", *offsets)
    out += struct.pack(f"<{len(blobs)}I", *[len(b) for b in blobs])
    for blob in blobs:
        out += blob
    return bytes(out)


class _FileScan(opera.Scan):
    def __init__(self, blob: bytes):
        super().__init__("20261128T1845", datetime(2026, 11, 28, 18, 45, tzinfo=timezone.utc), "mem://")
        self.blob = blob
        self.reads = []

    def _range(self, start, length):
        self.reads.append((start, length))
        return self.blob[start:start + length]


def test_reads_header_and_only_the_tiles_it_needs():
    blob = _cog(32, 32, 16, lambda r, c: float(r * 100 + c))
    scan = _FileScan(blob)
    levels = scan.levels()
    assert (levels[0].width, levels[0].height, levels[0].tile, levels[0].samples) == (32, 32, 16, 2)
    values = scan.sample(0, np.array([0, 17, 31]), np.array([0, 3, 31]))
    assert values.tolist() == [0.0, 317.0, 3131.0]
    # The header, then tiles 0, 1 and 3; tile 2 was never asked for.
    tile_reads = scan.reads[1:]
    assert len(tile_reads) == 3
    # A tile asked twice is read once.
    scan.sample(0, np.array([1]), np.array([1]))
    assert len(scan.reads) == 4


def test_outside_the_grid_is_nan():
    scan = _FileScan(_cog(16, 16, 16, lambda r, c: 5.0))
    values = scan.sample(0, np.array([-1, 16, 3]), np.array([0, 0, 3]))
    assert np.isnan(values[0]) and np.isnan(values[1]) and values[2] == 5.0


def test_other_encodings_are_refused_not_misdrawn():
    blob = bytearray(_cog(16, 16, 16, lambda r, c: 0.0))
    # Flip the predictor tag (317) from 1 to 3.
    at = blob.index(struct.pack("<HHI", 317, 3, 1))
    blob[at + 8:at + 10] = struct.pack("<H", 3)
    with pytest.raises(opera.OperaUnavailable):
        opera.parse_header(bytes(blob))


def test_tile_is_a_transparent_png_with_the_rain_on_it(monkeypatch):
    # Rain everywhere in a full-size grid stand-in: map every lookup to it.
    scan = _FileScan(_cog(16, 16, 16, lambda r, c: 4.0))

    def everywhere(level, cols, rows):
        return np.full(cols.shape, 4.0, dtype=np.float32)

    monkeypatch.setattr(scan, "sample", everywhere)
    png = opera.render_tile(scan, 6, 34, 20)  # over northern Germany
    image = Image.open(io.BytesIO(png)).convert("RGBA")
    assert image.size == (256, 256)
    assert image.getpixel((128, 128))[3] > 0  # drawn

    def dry(level, cols, rows):
        return np.full(cols.shape, np.nan, dtype=np.float32)

    monkeypatch.setattr(scan, "sample", dry)
    image = Image.open(io.BytesIO(opera.render_tile(scan, 6, 34, 20))).convert("RGBA")
    assert image.getpixel((128, 128))[3] == 0  # clear


def test_domain_limits_zoom_and_place():
    assert opera.in_domain(6, 34, 20)
    assert not opera.in_domain(2, 2, 1)  # too far out
    assert not opera.in_domain(11, 1088, 660)  # too far in
    assert not opera.in_domain(6, 16, 24)  # over America


# ---------------------------------------------------------------- endpoints

def test_unknown_scan_is_never_fetched():
    """A stamp this server has not looked up itself is a 404, not a fetch:
    free stamps would make every request a new upstream download."""
    client = TestClient(app)
    assert client.get("/tiles/opera/20990101T0000/6/34/20.png").status_code == 404
    assert client.get("/tiles/opera/nonsense/6/34/20.png").status_code == 404


def test_known_scan_tile_is_served_for_good(monkeypatch):
    scan = _FileScan(_cog(16, 16, 16, lambda r, c: 4.0))
    monkeypatch.setattr(opera, "known", lambda stamp: scan if stamp == scan.stamp else None)
    monkeypatch.setattr(opera, "tile_png", lambda s, z, x, y, ahead: b"\x89PNG fake")
    response = TestClient(app).get(f"/tiles/opera/{scan.stamp}/6/34/20.png")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert "immutable" in response.headers["cache-control"]
    # Outside the frame: no drawing at all.
    assert TestClient(app).get(f"/tiles/opera/{scan.stamp}/6/16/24.png").status_code == 404


def test_info_endpoint_says_unavailable_rather_than_failing(monkeypatch):
    def boom():
        raise opera.OperaUnavailable("MeteoGate down")

    monkeypatch.setattr(opera, "info", boom)
    assert TestClient(app).get("/api/radar/opera").status_code == 503


# ---------------------------------------------------------------- which radar

def _ids(lat, lon):
    return [source["id"] for source in radar.sources_for(lat, lon)]


def test_germany_gets_dwd_first_then_opera():
    assert _ids(53.56, 9.99) == ["dwd", "opera"]
    assert radar.radar_info(53.56, 9.99)["default"] == "dwd"


def test_rest_of_europe_gets_opera():
    assert _ids(52.23, 21.0) == ["opera"]  # Warsaw
    assert _ids(41.39, 2.17) == ["opera"]  # Barcelona


def test_us_gets_noaa_with_its_own_ground():
    sources = radar.sources_for(41.88, -87.63)  # Chicago
    assert [s["id"] for s in sources] == ["mrms"]
    assert sources[0]["layer"] == "conus_bref_qcd"
    assert sources[0]["basemap"]["url"].startswith("https://basemap.nationalmap.gov/")
    assert radar.sources_for(21.3, -157.86)[0]["layer"] == "hawaii_bref_qcd"


def test_nowhere_covered_says_so():
    info = radar.radar_info(35.68, 139.69)  # Tokyo
    assert info["sources"] == [] and info["default"] is None


def test_a_radar_switched_off_is_not_offered(monkeypatch):
    monkeypatch.setattr(settings.radar, "opera", False)
    assert _ids(53.56, 9.99) == ["dwd"]
    assert _ids(52.23, 21.0) == []
