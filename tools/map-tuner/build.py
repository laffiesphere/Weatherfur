"""One HTML file to adjust the model maps with (the overview 2026-12-26, all of
them 2026-12-27).

    EFW_DATA_DIR=<empty folder> python tools/map-tuner/samples.py SAMPLES
    python tools/map-tuner/build.py SAMPLES OUT.html

The page draws with the site's own static/fieldlayer.js, mapfence.js and
europe.js, so what it shows is what the site would show. What the server
decides (app/mapping/maps.py: colours, steps, lines, smoothing) the page rebuilds from
its sliders (tuner.js, resolve). A few looks are fixed inside fieldlayer.js
(coast lines, arrows, the dark lines, label sizes); PATCHES makes the copy in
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
    ("ctx.font = '700 11px system-ui, sans-serif';", "ctx.font = `700 ${set.text_size || 11}px system-ui, sans-serif`;"),
    # A set of lines without labels.
    ("for (const spot of labelSpots(traced, Math.max(1, set.label_every || 1),",
     "if (set.label_every !== 0) for (const spot of labelSpots(traced, Math.max(1, set.label_every || 1),"),
    # The single set of dark lines (drawContours).
    ("ctx.strokeStyle = 'rgba(24, 28, 38, 0.82)';", "ctx.strokeStyle = spec.ink || 'rgba(24, 28, 38, 0.82)';"),
    ("ctx.lineWidth = strong ? 2.6 : major ? 1.5 : 0.8;",
     "ctx.lineWidth = strong ? (spec.major || 1.5) + 1.1 : major && spec.label_every !== 0 ? spec.major || 1.5 : spec.minor || 0.8;"),
    ("ctx.font = '700 12px system-ui, sans-serif';\n    ctx.textAlign = 'center';\n    ctx.textBaseline = 'middle';\n    for (",
     "ctx.font = `700 ${spec.size || 12}px system-ui, sans-serif`;\n    ctx.textAlign = 'center';\n    ctx.textBaseline = 'middle';\n"
     "    if (spec.label_every !== 0) for ("),
    ("labelSpots(traced, every, 170, width, height)", "labelSpots(traced, every, spec.cell || 170, width, height)"),
    ("labelText(spot.line.level, spec, unitF), 'rgb(24, 28, 38)',", "labelText(spot.line.level, spec, unitF), spec.text || 'rgb(24, 28, 38)',"),
    # The arrows.
    ("    const spacing = 56;", "    const look = field_tune().arrows || {};\n    if (look.show === false) return;\n    const spacing = look.spacing || 56;"),
    ("const length = Math.min(spacing * 0.44, 9 + speed * 1.5);", "const length = Math.min(spacing * 0.44, 9 + speed * 1.5) * (look.length || 1);"),
    ("ctx.strokeStyle = 'rgba(20, 24, 34, 0.55)';\n    ctx.lineWidth = 4;",
     "ctx.strokeStyle = look.rim || 'rgba(20, 24, 34, 0.55)';\n    ctx.globalAlpha = look.rim ? look.rim_alpha : 1;\n    ctx.lineWidth = look.width ? look.width + 2 : 4;"),
    ("ctx.strokeStyle = 'rgba(255, 255, 255, 0.92)';\n    ctx.lineWidth = 2;\n    ctx.stroke();",
     "ctx.strokeStyle = look.ink || 'rgba(255, 255, 255, 0.92)';\n    ctx.globalAlpha = look.ink ? look.alpha : 1;\n    ctx.lineWidth = look.width || 2;\n"
     "    ctx.stroke();\n    ctx.globalAlpha = 1;"),
)


def patched(source: str) -> str:
    for old, new in PATCHES:
        if source.count(old) != 1:
            raise SystemExit(f"fieldlayer.js has changed, look at PATCHES: {old!r} is there {source.count(old)} times")
        source = source.replace(old, new)
    return source


def colour(rgb) -> str:
    return "#%02x%02x%02x" % tuple(rgb[:3])


def even(values):
    """The step of an evenly spaced list, else None."""
    step = values[1] - values[0]
    return step if len(values) > 5 and all(abs(b - a - step) < 1e-6 for a, b in zip(values, values[1:])) else None


def typed(values) -> str:
    return ", ".join(f"{v:g}" for v in values)


def ramp_kind(kind: maps.Kind) -> dict:
    """A map in one ramp of colours, with its dark lines and arrows."""
    step = even(kind.bands)
    stops = []
    for at, *rgb in maps.RAMPS[kind.ramp]:
        if stops and stops[-1]["colour"] == colour(rgb):
            stops[-1]["at"].append(at)  # pollen: one colour from here to there
        else:
            stops.append({"at": [at], "colour": colour(rgb)})
    out = {
        "colours": {"show": True, "opacity": round(kind.opacity / 255, 3), "saturation": 1, "lightness": 0, "stops": stops},
        "scale": {"from": kind.bands[0], "to": kind.bands[-1], "step": step} if step else {"edges": typed(kind.bands)},
    }
    if kind.contours:
        step = even(kind.contours)
        out["lines"] = {
            "show": True,
            **({"from": kind.contours[0], "to": kind.contours[-1], "step": step} if step else {"levels": typed(kind.contours)}),
            "ink": "#181c26", "alpha": 0.82, "thin": 0.8, "thick": 1.5, "smooth_km": maps.CONTOUR_SMOOTH_KM,
            "label_every": kind.label_every, "label_size": 12, "label_cell": 170,
        }
    if kind.key in ("wind", "jet"):
        out["arrows"] = {"show": True, "ink": "#ffffff", "alpha": 0.92, "width": 2, "spacing": 56, "length": 1,
                         "rim": "#141822", "rim_alpha": 0.55}
    return out


def current() -> dict:
    """Every map as the site has it now, in the tuner's own terms."""
    def cloud(bands):
        return {"colours": [colour(b) for b in bands], "alphas": [b[3] for b in bands]}

    out = {
        "all": {"borders": {"ink": "#181c26", "alpha": 0.8, "width": 1.0, "halo_alpha": 0.35}},
        "overview": overview(),
        "clouds": {
            "clouds": {"show": True, "from_eighths": [round(e / 12.5 + 0.5) for e in maps.CLOUD_EDGES[:-1]]},
            "day": cloud(maps.CLOUD_BANDS["day"]), "night": cloud(maps.CLOUD_BANDS["night"]),
            "precip": {"show": True, "from_mm": maps.RAIN_EDGES[0], "strength": 1, "colours": [colour(b) for b in maps.RAIN_BANDS]},
        },
        "layers": {
            **{name.rsplit("_", 1)[1]: {"show": True, "colour": colour(rgb), "alpha": most} for name, rgb, most in maps.LAYER_INKS},
            "steps": {"some": maps.LAYER_EDGES[0], "much": maps.LAYER_EDGES[1], "thin": 0.6},
        },
    }
    for key in maps.ORDER:
        if key not in out and maps.KINDS[key].group != "pollen":
            out[key] = ramp_kind(maps.KINDS[key])
    # Six maps, one look; where "high" starts is DWD's word, not a setting.
    out["grasses"] = ramp_kind(maps.KINDS["grasses"])
    return {key: out[key] for key in ["all", *maps.ORDER] if key in out}


def fixed() -> dict:
    """What a map brings along that is no setting."""
    pollen = {"name": "Pollen (all six)", "why": "The steps are DWD's thresholds, so only the colours can be changed."}
    return {
        key: {
            "name": kind.name, "unit": kind.unit, "group": kind.group, "ramp": kind.ramp, "stored_step": kind.stored_step,
            "clear_below": kind.clear_below, "clear_above": kind.clear_above, **(pollen if key == "grasses" else {}),
        }
        for key, kind in maps.KINDS.items() if kind.group != "pollen" or key == "grasses"
    }


def overview() -> dict:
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

    return {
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
            "show": True, "from_mm": maps.RAIN_EDGES[0], "rain_alpha": maps.OVERVIEW_RAIN_ALPHA, "snow_alpha": maps.OVERVIEW_SNOW_ALPHA,
            "rain_colours": [colour(b) for b in maps.OVERVIEW_RAIN_BANDS], "snow_colours": [colour(b) for b in maps.SNOW_BANDS],
        },
        "isobars": lines(0, maps.OVERVIEW_PMSL_SMOOTH_KM),
        "heights": lines(1, maps.OVERVIEW_Z500_SMOOTH_KM),
        "centres": {"show": True, "high": maps.CENTRE_COLOURS["H"], "low": maps.CENTRE_COLOURS["L"], "size": maps.CENTRE_SIZE},
        "paper": {"colour": maps.OVERVIEW_PAPER},
    }


def settings() -> dict:
    """What resolve.js needs besides the fields."""
    return {
        "current": current(), "fixed": fixed(),
        "rain_edges": list(maps.RAIN_EDGES), "snow_edges": list(maps.SNOW_EDGES), "rain_alphas": [b[3] for b in maps.RAIN_BANDS],
    }


def assets(samples: Path) -> dict:
    """What the scripts would fetch, by path."""
    base = STATIC / "vendor" / "basemap"
    index = json.loads((base / "l1.index.json").read_text())
    size = index["tile"]
    wanted = set()
    for place in json.loads((samples / "index.json").read_text()):
        south, west, north, east = maps.widen(maps.box_around(place["lat"], place["lon"]), 2.0)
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
        **settings(),
        "places": json.loads((samples / "index.json").read_text()),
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
