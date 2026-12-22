"""Build app/geo/borders.json.gz: which country a point is in, for the server.

The climate page's world.countries.json is Natural Earth 1:110m at 0.1
degree: fine for a world map, wrong for a place (Geneva came out French,
Hong Kong Chinese, Taipei nothing). This is the 1:10m set, simplified to
about 300 m, kept only on the server (app/geo/__init__.py). Weather laws
and warnings depend on the country (app/worldwarn/policy.py), so Hong Kong,
Macao and Taiwan must come out as themselves.

Input: Natural Earth 1:10m admin-0 countries v5.1.2 (public domain),
  https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_10m_admin_0_countries.geojson

    python -I tools/build_borders.py <ne_10m_admin_0_countries.geojson> app/geo/borders.json && gzip -9 app/geo/borders.json

Output: {"source": ..., "countries": [{"iso2": "DE", "rings": [[lon, lat, ...], ...]}]},
outer rings only, coordinates to 0.001 degree. A ring inside another
country (the Vatican, Lesotho) is found because the reader tries the
smallest ring first.
"""

import json
import sys

TOLERANCE = 0.003  # degrees, about 300 m
#: Natural Earth's -99 cases that are plainly one country's ground.
FIXES = {"SOL": "SO", "CYN": "CY", "KAB": "KZ"}


def _simplify(points, tolerance):
    """Douglas-Peucker, iterative."""
    if len(points) < 3:
        return points
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        first, last = stack.pop()
        (x1, y1), (x2, y2) = points[first], points[last]
        dx, dy = x2 - x1, y2 - y1
        norm = (dx * dx + dy * dy) ** 0.5 or 1e-12
        worst, index = 0.0, None
        closed = dx == 0 and dy == 0  # a ring: its ends are one point
        for i in range(first + 1, last):
            x, y = points[i]
            if closed:
                distance = ((x - x1) ** 2 + (y - y1) ** 2) ** 0.5
            else:
                distance = abs(dy * x - dx * y + x2 * y1 - y2 * x1) / norm
            if distance > worst:
                worst, index = distance, i
        if index is not None and worst > tolerance:
            keep[index] = True
            stack += [(first, index), (index, last)]
    return [p for p, k in zip(points, keep) if k]


def ring(points):
    out = []
    for lon, lat in _simplify(points, TOLERANCE):
        x, y = round(lon, 3), round(lat, 3)
        if len(out) >= 2 and out[-2] == x and out[-1] == y:
            continue
        out.extend([x, y])
    return out if len(out) >= 8 else None


def iso2_of(props):
    for key in ("ISO_A2_EH", "ISO_A2"):
        code = str(props.get(key) or "")
        if len(code) == 2 and code.isalpha():
            return code
    return FIXES.get(props.get("ADM0_A3"), "")


def main(src, dst):
    with open(src, encoding="utf-8") as handle:
        data = json.load(handle)
    countries = []
    for feature in data["features"]:
        props = feature["properties"]
        code = iso2_of(props)
        if not code or props.get("ADM0_A3") == "ATA":
            continue
        geometry = feature["geometry"]
        polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
        rings = [r for r in (ring(polygon[0]) for polygon in polygons) if r]
        if rings:
            countries.append({"iso2": code, "rings": rings})
    with open(dst, "w", encoding="utf-8") as handle:
        json.dump({"source": "Natural Earth 1:10m admin-0 countries v5.1.2 (public domain), simplified to ~300 m",
                   "countries": countries}, handle, separators=(",", ":"))
    print(len(countries), "countries")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
