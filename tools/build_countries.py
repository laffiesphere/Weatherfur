"""Build static/vendor/world.countries.json for the climate page's world map.

Input: Natural Earth 1:110m admin-0 countries (public domain),
  https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_110m_admin_0_countries.geojson

    python -I tools/build_countries.py <ne_110m_admin_0_countries.geojson> static/vendor/world.countries.json

Output: {"countries": [{"iso": "DEU", "iso2": "DE", "name": "Germany", "de": "Deutschland",
"rings": [[lon, lat, lon, lat, ...], ...]}]}, coordinates to 0.1 degree,
consecutive repeats dropped. ISO_A3 where Natural Earth has one, ADM0_A3
otherwise (France and Norway carry -99), which is what the World Bank's
Climate Change Knowledge Portal keys its countries by. Antarctica is left out.
"""

import json
import sys


def ring(points):
    out = []
    for lon, lat in points:
        x, y = round(lon, 1), round(lat, 1)
        if len(out) >= 2 and out[-2] == x and out[-1] == y:
            continue
        out.extend([x, y])
    return out if len(out) >= 8 else None


def main(src, dst):
    with open(src, encoding="utf-8") as handle:
        data = json.load(handle)
    countries = []
    for feature in data["features"]:
        props = feature["properties"]
        iso = props.get("ISO_A3")
        if not iso or iso == "-99":
            iso = props.get("ISO_A3_EH") if props.get("ISO_A3_EH") not in (None, "-99") else props.get("ADM0_A3")
        iso2 = props.get("ISO_A2")
        if not iso2 or iso2 == "-99":
            iso2 = props.get("ISO_A2_EH") if props.get("ISO_A2_EH") not in (None, "-99") else ""
        if iso == "ATA":
            continue
        geometry = feature["geometry"]
        polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
        rings = [r for r in (ring(polygon[0]) for polygon in polygons) if r]
        countries.append({"iso": iso, "iso2": iso2, "name": props.get("NAME_EN") or props.get("NAME"), "de": props.get("NAME_DE") or props.get("NAME"), "rings": rings})
    with open(dst, "w", encoding="utf-8") as handle:
        json.dump({"source": "Natural Earth 1:110m admin-0 countries v5.1.2 (public domain)", "countries": countries}, handle, separators=(",", ":"), ensure_ascii=False)
    print(len(countries), "countries")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
