"""One HTML file to adjust the overview map with (2026-12-26).

    EFW_DATA_DIR=<empty folder> python tools/overview-tuner/samples.py SAMPLES
    python tools/overview-tuner/build.py SAMPLES OUT.html

The page draws with the site's own static/fieldlayer.js, mapfence.js and
europe.js, so what it shows is what the site would show. What the server
decides (app/maps.py: colours, steps, lines, smoothing) the page rebuilds from
its sliders (tuner.js, resolve). A few looks are fixed inside fieldlayer.js
(coast lines, the letters H and L, the label size); PATCHES makes the copy in
the page read them from window.TUNE. If one of those lines changes, this
stops instead of building a page that lies.
"""
import base64
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
STATIC = ROOT / "static"
sys.path.insert(0, str(ROOT))

from app import maps  # noqa: E402

PATCHES = (
    ("for (const [name, halo, ink, width, from, dash] of GROUND_STYLE) {",
     "for (const [name, halo, ink, width, from, dash] of (field_tune().ground || GROUND_STYLE)) {"),
    ("  function drawGround(ctx, sets, project, zoom) {",
     "  const field_tune = () => window.TUNE || {};\n  window.FW_GROUND_STYLE = GROUND_STYLE;\n"
     "  function drawGround(ctx, sets, project, zoom) {"),
    ("ctx.font = '800 34px system-ui, sans-serif';", "ctx.font = `800 ${field_tune().letter || 34}px system-ui, sans-serif`;"),
    ("ctx.strokeText(String(centre.hpa), x, y + 23);", "ctx.strokeText(String(centre.hpa), x, y + 6 + (field_tune().letter || 34) / 2);"),
    ("ctx.fillText(String(centre.hpa), x, y + 23);", "ctx.fillText(String(centre.hpa), x, y + 6 + (field_tune().letter || 34) / 2);"),
    ("ctx.font = '700 11px system-ui, sans-serif';", "ctx.font = `700 ${set.text_size || 11}px system-ui, sans-serif`;"),
    # A set of lines without labels.
    ("for (const spot of labelSpots(traced, Math.max(1, set.label_every || 1),",
     "if (set.label_every !== 0) for (const spot of labelSpots(traced, Math.max(1, set.label_every || 1),"),
)


def patched(source: str) -> str:
    for old, new in PATCHES:
        if source.count(old) != 1:
            raise SystemExit(f"fieldlayer.js has changed, look at PATCHES: {old!r} is there {source.count(old)} times")
        source = source.replace(old, new)
    return source


def current() -> dict:
    """The overview as app/maps.py has it now, in the tuner's own terms."""
    def lines(k, smooth):
        line = maps.OVERVIEW_LINES[k]
        ink, halo = line["ink"], line["halo"]
        rgba = re.match(r"rgba\((\d+), (\d+), (\d+), ([\d.]+)\)", halo) if halo else None
        return {
            "show": True, "step": line["levels"][1] - line["levels"][0], "smooth_km": smooth,
            "ink": ink, "width": line["width"], "dash": bool(line["dash"]),
            "halo": "#%02x%02x%02x" % tuple(int(rgba[i]) for i in (1, 2, 3)) if rgba else "#ffffff",
            "halo_alpha": float(rgba[4]) if rgba else 0.0, "halo_width": line.get("halo_width", 1.6),
            "label_every": line["label_every"], "label_cell": line["label_cell"], "label_size": 11,
        }

    def colour(band):
        return "#%02x%02x%02x" % tuple(band[:3])

    return {
        "paper": maps.OVERVIEW_PAPER,
        "temperature": {
            "show": True, "alpha": maps.OVERVIEW_TEMP_ALPHA,
            "step": maps.OVERVIEW_TEMP_EDGES[1] - maps.OVERVIEW_TEMP_EDGES[0], "saturation": 1.0, "lightness": 0.0,
            "stops": [[c[0], colour(c[1:])] for c in maps.OVERVIEW_TEMP_COLOURS],
        },
        "clouds": {
            "show": True,
            "from_eighths": [round(e / 12.5 + 0.5) for e in maps.OVERVIEW_CLOUD_EDGES[:3]],
            "colours": [colour(b) for b in maps.OVERVIEW_CLOUD_BANDS],
            "alphas": [b[3] for b in maps.OVERVIEW_CLOUD_BANDS],
        },
        "precip": {
            "show": True, "from_mm": maps.RAIN_EDGES[0], "rain_alpha": maps.OVERVIEW_PRECIP_ALPHA, "snow_alpha": maps.OVERVIEW_PRECIP_ALPHA,
            "rain_colours": [colour(b) for b in maps.RAIN_BANDS], "snow_colours": [colour(b) for b in maps.SNOW_BANDS],
        },
        "isobars": lines(0, maps.OVERVIEW_SMOOTH_KM),
        "heights": lines(1, maps.OVERVIEW_SMOOTH_KM),
        "centres": {"show": True, "high": maps.CENTRE_COLOURS["H"], "low": maps.CENTRE_COLOURS["L"], "size": 34},
        "borders": {"ink": "#181c26", "alpha": 0.8, "width": 1.0, "halo_alpha": 0.35},
    }


def assets(samples: Path) -> dict:
    """What the scripts would fetch, by path."""
    base = STATIC / "vendor" / "basemap"
    index = json.loads((base / "l1.index.json").read_text())
    size = index["tile"]
    wanted = set()
    for sample in json.loads((samples / "index.json").read_text()):
        south, west, north, east = sample["bbox"]
        for x in range(math.floor(west / size) - 1, math.floor(east / size) + 2):
            for y in range(math.floor(south / size) - 1, math.floor(north / size) + 2):
                wanted.add((x, y))
    tiles = [t for t in index["tiles"] if tuple(t) in wanted]
    europe = json.loads((STATIC / "vendor" / "europe.geo.json").read_text())
    europe["features"] = [f for f in europe["features"] if f["geometry"]["type"] == "Point"]
    out = {
        "/vendor/basemap/l0.json": json.loads((base / "l0.json").read_text()),
        "/vendor/basemap/l1.index.json": {**index, "tiles": tiles},
        "/vendor/europe.geo.json": europe,
        "/vendor/basemap/places.json": json.loads((base / "places.json").read_text()),
    }
    for x, y in tiles:
        out[f"/vendor/basemap/l1/{x}_{y}.json"] = json.loads((base / "l1" / f"{x}_{y}.json").read_text())
    return out


def main(samples: Path, target: Path) -> None:
    def script(text: str) -> str:
        return "<script>\n" + text.replace("</script", "<\\/script") + "\n</script>"

    data = {
        "current": current(),
        "rain_edges": list(maps.RAIN_EDGES), "snow_edges": list(maps.SNOW_EDGES),
        "samples": json.loads((samples / "index.json").read_text()),
        "fields": {p.stem: base64.b64encode(p.read_bytes()).decode() for p in sorted(samples.glob("*.gz"))},
        "assets": assets(samples),
    }
    parts = {
        "STYLE": (STATIC / "vendor" / "leaflet.css").read_text() + (HERE / "tuner.css").read_text(),
        "SCRIPTS": "\n".join([
            script("window.TUNER = " + json.dumps(data, separators=(",", ":"), ensure_ascii=False) + ";"),
            script((HERE / "offline.js").read_text()),
            script((STATIC / "vendor" / "leaflet.js").read_text().replace("//# sourceMappingURL=leaflet.js.map", "")),
            script((STATIC / "europe.js").read_text()),
            script(patched((STATIC / "fieldlayer.js").read_text())),
            script((STATIC / "mapfence.js").read_text()),
            script((HERE / "resolve.js").read_text()),
            script((HERE / "tuner.js").read_text()),
        ]),
    }
    page = (HERE / "tuner.html").read_text()
    for name, text in parts.items():
        page = page.replace("{{" + name + "}}", text)
    target.write_text(page)
    print(target, round(target.stat().st_size / 1e6, 2), "MB")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
