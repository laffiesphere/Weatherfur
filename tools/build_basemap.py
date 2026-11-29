"""Build the vector ground for the model maps from Natural Earth shapefiles:
land, coastlines, borders, states, lakes and rivers, for the whole world
(2026-11-28; Europe only before that), and the cities outside Europe.

static/fieldlayer.js draws the land under the model field and the lines on
top of it, finer the closer the map is zoomed:

    static/vendor/basemap/l0.json            110m  land, coast, borders, lakes      zoom < 5
    static/vendor/basemap/l1/<x>_<y>.json     50m  + states, rivers, 20-degree tiles 5 to 7
    static/vendor/basemap/l2/<x>_<y>.json     10m  + all of it, 5-degree tiles      zoom >= 7
    static/vendor/basemap/l1.index.json, l2.index.json   which tiles exist
    static/vendor/basemap/places.json        cities of 150,000 and more, and capitals

Only the tiles on screen load. Natural Earth is public domain. To update it,
fetch the zips named in LEVELS (and ne_10m_populated_places_simple) from
https://naciscdn.org/naturalearth/<scale>/<physical|cultural>/<name>.zip and:

    python tools/build_basemap.py <dir with the zips>

Needs pyshp (``pip install pyshp``) and numpy, build tools only: the app never
reads shapefiles. A tile is ``{"layers": {name: [line, ...]}}`` where a line
(or a ring, for land and lakes) is ``[lon0, lat0, dlon1, dlat1, ...]`` in
thousandths of a degree, each point after the first as the step from the one
before (small numbers, small files).
"""

from __future__ import annotations

import io
import json
import math
import sys
import zipfile
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple

import numpy as np
import shapefile  # pyshp

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "static" / "vendor" / "basemap"

WORLD = (-180.0, -85.0, 180.0, 85.0)  # west, south, east, north (Web Mercator's reach)

Line = List[Tuple[float, float]]

#: per level: (zip stem, layer, polygon?)
LEVELS: Dict[str, List[Tuple[str, str, bool]]] = {
    "l0": [
        ("ne_110m_land", "land", True),
        ("ne_110m_lakes", "lake", True),
        ("ne_110m_coastline", "coast", False),
        ("ne_110m_admin_0_boundary_lines_land", "border", False),
    ],
    "l1": [
        ("ne_50m_land", "land", True),
        ("ne_50m_lakes", "lake", True),
        ("ne_50m_coastline", "coast", False),
        ("ne_50m_admin_0_boundary_lines_land", "border", False),
        ("ne_50m_admin_1_states_provinces_lines", "state", False),
        ("ne_50m_rivers_lake_centerlines", "river", False),
    ],
    "l2": [
        ("ne_10m_land", "land", True),
        ("ne_10m_lakes", "lake", True),
        ("ne_10m_lakes_europe", "lake", True),
        ("ne_10m_coastline", "coast", False),
        ("ne_10m_admin_0_boundary_lines_land", "border", False),
        ("ne_10m_admin_1_states_provinces_lines", "state", False),
        ("ne_10m_rivers_lake_centerlines", "river", False),
        ("ne_10m_rivers_europe", "river", False),
    ],
}

#: Tile size in degrees (0: one file for the world).
TILE = {"l0": 0, "l1": 20.0, "l2": 5.0}

#: Douglas-Peucker tolerance in degrees: about a pixel at the zoom the level
#: is shown from.
TOLERANCE = {"l0": 0.03, "l1": 0.008, "l2": 0.0012}


def read(zips: Path, stem: str) -> Iterable[List[Line]]:
    with zipfile.ZipFile(zips / f"{stem}.zip") as archive:
        names = {Path(n).suffix.lower(): n for n in archive.namelist() if Path(n).stem == stem}
        reader = shapefile.Reader(
            shp=io.BytesIO(archive.read(names[".shp"])),
            shx=io.BytesIO(archive.read(names[".shx"])),
            dbf=io.BytesIO(archive.read(names[".dbf"])),
        )
        for shape in reader.iterShapes():
            if not shape.points:
                continue
            parts = list(shape.parts) + [len(shape.points)]
            yield [[(float(x), float(y)) for x, y in shape.points[a:b]] for a, b in zip(parts, parts[1:])]


def simplify(line: Line, tolerance: float, closed: bool = False) -> Line:
    """Douglas-Peucker, iterative, the distances with numpy."""
    if len(line) < 3:
        return line
    pts = np.asarray(line, dtype=np.float64)
    keep = np.zeros(len(pts), dtype=bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        x0, y0 = pts[a]
        x1, y1 = pts[b]
        dx, dy = x1 - x0, y1 - y0
        inner = pts[a + 1 : b]
        length = math.hypot(dx, dy)
        if length < 1e-12:
            d = np.hypot(inner[:, 0] - x0, inner[:, 1] - y0)
        else:
            d = np.abs(dy * (inner[:, 0] - x0) - dx * (inner[:, 1] - y0)) / length
        i = int(np.argmax(d))
        if d[i] > tolerance:
            at = a + 1 + i
            keep[at] = True
            stack.append((a, at))
            stack.append((at, b))
    out = [tuple(p) for p in pts[keep]]
    if closed and len(out) < 4:
        return []
    return out


def clip_line(line: Line, west: float, south: float, east: float, north: float) -> List[Line]:
    """The runs of a line inside a box, each with the first point outside on
    either end so the line reaches the edge."""
    inside = [west <= x <= east and south <= y <= north for x, y in line]
    runs: List[Line] = []
    current: Line = []
    for i, (point, ok) in enumerate(zip(line, inside)):
        if ok:
            if not current and i > 0:
                current.append(line[i - 1])
            current.append(point)
        elif current:
            current.append(point)
            runs.append(current)
            current = []
    if current:
        runs.append(current)
    return [r for r in runs if len(r) >= 2]


def clip_ring(ring: Line, west: float, south: float, east: float, north: float) -> Line:
    """Sutherland-Hodgman against the box: the part of a polygon ring inside,
    still a ring (its cut edges run along the box, which a fill never shows)."""
    def cut(points: Line, inside, cross) -> Line:
        out: Line = []
        if not points:
            return out
        prev = points[-1]
        for point in points:
            if inside(point):
                if not inside(prev):
                    out.append(cross(prev, point))
                out.append(point)
            elif inside(prev):
                out.append(cross(prev, point))
            prev = point
        return out

    def at_x(x):
        return lambda p, q: (x, p[1] + (q[1] - p[1]) * (x - p[0]) / (q[0] - p[0]))

    def at_y(y):
        return lambda p, q: (p[0] + (q[0] - p[0]) * (y - p[1]) / (q[1] - p[1]), y)

    pts = ring
    pts = cut(pts, lambda p: p[0] >= west, at_x(west))
    pts = cut(pts, lambda p: p[0] <= east, at_x(east))
    pts = cut(pts, lambda p: p[1] >= south, at_y(south))
    pts = cut(pts, lambda p: p[1] <= north, at_y(north))
    return pts if len(pts) >= 3 else []


def encode(line: Line) -> List[int]:
    out: List[int] = []
    px = py = 0
    for i, (x, y) in enumerate(line):
        ix, iy = round(x * 1000), round(y * 1000)
        if i == 0:
            out += [ix, iy]
        else:
            if ix == px and iy == py:
                continue
            out += [ix - px, iy - py]
        px, py = ix, iy
    return out


def bounds(line: Line) -> Tuple[float, float, float, float]:
    xs = [p[0] for p in line]
    ys = [p[1] for p in line]
    return min(xs), min(ys), max(xs), max(ys)


def load_level(zips: Path, level: str) -> Dict[str, List[Tuple[bool, Line, Tuple[float, float, float, float]]]]:
    tol = TOLERANCE[level]
    layers: Dict[str, List[Tuple[bool, Line, Tuple[float, float, float, float]]]] = {}
    for stem, name, polygon in LEVELS[level]:
        if not (zips / f"{stem}.zip").exists():
            print(f"  missing {stem}.zip, left out")
            continue
        for parts in read(zips, stem):
            for part in parts:
                simple = simplify(part, tol, closed=polygon)
                if len(simple) >= (4 if polygon else 2):
                    layers.setdefault(name, []).append((polygon, simple, bounds(simple)))
    return layers


def tile_of(layers, west: float, south: float, east: float, north: float) -> Dict[str, List[List[int]]]:
    tile: Dict[str, List[List[int]]] = {}
    for name, items in layers.items():
        for polygon, line, (x0, y0, x1, y1) in items:
            if x1 < west or x0 > east or y1 < south or y0 > north:
                continue
            if polygon:
                if x0 >= west and x1 <= east and y0 >= south and y1 <= north:
                    pieces = [line]
                else:
                    ring = clip_ring(line, west, south, east, north)
                    pieces = [ring] if ring else []
            else:
                pieces = clip_line(line, west, south, east, north)
            for piece in pieces:
                enc = encode(piece)
                if len(enc) >= 4:
                    tile.setdefault(name, []).append(enc)
    return tile


def write(path: Path, body: Dict) -> int:
    path.write_text(json.dumps(body, separators=(",", ":")))
    return path.stat().st_size


def build_level(zips: Path, level: str) -> None:
    layers = load_level(zips, level)
    size = TILE[level]
    if not size:
        n = write(OUT / f"{level}.json", {"layers": tile_of(layers, *WORLD)})
        print(f"{level}.json: {n / 1024:.0f} kB")
        return
    folder = OUT / level
    folder.mkdir(exist_ok=True)
    for old in folder.glob("*.json"):
        old.unlink()
    # Big rings (a continent) are cut to the coarse tiles of 20 degrees
    # first, then each piece to its own tiles, so no tile sees the whole of
    # Eurasia.
    coarse = 20.0 if size < 20 else size
    index = []
    total = 0
    west, south, east, north = WORLD
    for cx in range(math.floor(west / coarse), math.ceil(east / coarse)):
        for cy in range(math.floor(south / coarse), math.ceil(north / coarse)):
            cw, cs = cx * coarse, cy * coarse
            part = tile_of(layers, cw, cs, cw + coarse, cs + coarse) if coarse != size else None
            if part is not None:
                sub = {
                    name: [(name in ("land", "lake"), decoded, bounds(decoded)) for decoded in (_decode(e) for e in lines)]
                    for name, lines in part.items()
                }
            for tx in range(int(round(cw / size)), int(round((cw + coarse) / size))):
                for ty in range(int(round(cs / size)), int(round((cs + coarse) / size))):
                    w, s = tx * size, ty * size
                    if s >= north or s + size <= south:
                        continue
                    tile = tile_of(sub if part is not None else layers, w, s, w + size, s + size)
                    if not tile:
                        continue
                    total += write(folder / f"{tx}_{ty}.json", {"layers": tile})
                    index.append([tx, ty])
    write(OUT / f"{level}.index.json", {"tile": size, "tiles": index})
    print(f"{level}/: {len(index)} tiles, {total / 1024 / 1024:.1f} MB")


def _decode(enc: Sequence[int]) -> Line:
    out: Line = []
    x = y = 0
    for k in range(0, len(enc), 2):
        x = enc[0] if k == 0 else x + enc[k]
        y = enc[1] if k == 0 else y + enc[k + 1]
        out.append((x / 1000, y / 1000))
    return out


def build_places(zips: Path) -> None:
    """Cities outside the countries static/vendor/europe.geo.json already
    names, in its shape: {name, a3, pop, capital}."""
    europe = json.loads((ROOT / "static" / "vendor" / "europe.geo.json").read_text())
    known = {f["properties"].get("a3") for f in europe["features"] if f["geometry"]["type"] == "Point"}
    with zipfile.ZipFile(zips / "ne_10m_populated_places_simple.zip") as archive:
        stem = "ne_10m_populated_places_simple"
        names = {Path(n).suffix.lower(): n for n in archive.namelist() if Path(n).stem == stem}
        reader = shapefile.Reader(
            shp=io.BytesIO(archive.read(names[".shp"])),
            shx=io.BytesIO(archive.read(names[".shx"])),
            dbf=io.BytesIO(archive.read(names[".dbf"])),
        )
        fields = [f[0] for f in reader.fields[1:]]
        features = []
        for record, shape in zip(reader.iterRecords(), reader.iterShapes()):
            row = dict(zip(fields, record))
            a3 = row.get("adm0_a3") or ""
            capital = "capital" in (row.get("featurecla") or "").lower() and "admin-0" in (row.get("featurecla") or "").lower()
            pop = int(row.get("pop_max") or 0)
            if a3 in known or not (capital or pop >= 150000):
                continue
            lon, lat = shape.points[0]
            features.append({
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [round(lon, 3), round(lat, 3)]},
                "properties": {"name": row.get("name"), "a3": a3, "pop": pop, "capital": capital},
            })
    n = write(OUT / "places.json", {"type": "FeatureCollection", "features": features})
    print(f"places.json: {len(features)} cities, {n / 1024:.0f} kB")


def build(zips: Path) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for level in LEVELS:
        build_level(zips, level)
    build_places(zips)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    build(Path(sys.argv[1]))
