"""Real model fields for the map tuner (build.py): every map kind at a few
places, as /api/map.field sends them, but with the line fields left
unsmoothed: the page smooths them itself, so the smoothing can be tuned too.

    EFW_DATA_DIR=<empty folder> python tools/map-tuner/samples.py OUT_DIR

One field is not real: pollen. There is next to none for half the year, so
"pollen" is a made-up pattern over Germany, and the page says so.
"""
import gzip
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app import maps  # noqa: E402

# id, what the list says, model, place, hour of the day in UTC (daylight, for
# the sunshine map; it must be one of the 3-hourly ones)
PLACES = (
    ("hamburg", "Hamburg, ICON-D2", "icon_d2", 53.55, 9.99, 12),
    ("berlin", "Berlin, ICON-EU", "icon_eu", 52.52, 13.41, 12),
    ("rome", "Rome, ICON-EU", "icon_eu", 41.90, 12.50, 12),
    ("reykjavik", "Reykjavik, ICON global", "icon_global", 64.15, -21.94, 12),
    ("seattle", "Seattle, GFS", "gfs", 47.61, -122.33, 21),
    ("tokyo", "Tokyo, GFS", "gfs", 35.68, 139.69, 3),
    ("brisbane", "Brisbane, GFS, summer", "gfs", -27.47, 153.03, 3),
)
SMOOTHING = ("OVERVIEW_PMSL_SMOOTH_KM", "OVERVIEW_Z500_SMOOTH_KM", "CONTOUR_SMOOTH_KM")


def split(body):
    size = int.from_bytes(body[4:8], "little")
    return json.loads(body[8 : 8 + size]), body[8 + size :]


def joined(head, rest):
    text = json.dumps(head, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    return maps.FIELD_MAGIC + len(text).to_bytes(4, "little") + text + rest


def unsmoothed(model, kind, when, box):
    """field_data without the smoothing of its lines."""
    was = {name: getattr(maps, name) for name in SMOOTHING}
    for name in SMOOTHING:
        setattr(maps, name, 0.0)
    try:
        return split(maps.field_data(model, kind, when, box)["body"])
    finally:
        for name, value in was.items():
            setattr(maps, name, value)


def made_up_pollen():
    """Grass pollen as it might look on a June day: smooth noise from none to
    beyond "very high"."""
    lat, lon = 51.0, 10.5
    box = maps.box_around(lat, lon)
    noise = np.random.default_rng(7).normal(size=(60, 170))
    smooth = maps.blur(noise, 7.0)
    share = (smooth - smooth.min()) / (smooth.max() - smooth.min())
    values = maps.KINDS["grasses"].bands[-1] * 0.8 * share ** 3
    data, meta = maps._encode_layer(values)
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    head = {"v": 2, "kind": "grasses", "model": "made_up", "ny": 60, "nx": 170, "bbox": list(box), "run": now, "valid": now,
            "unit": maps.KINDS["grasses"].unit, "paint": maps._paint("grasses"),
            "layers": [{"name": "value", **meta, "bytes": len(data)}]}
    return joined(head, data), lat, lon


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    places = []
    for key, name, model_id, lat, lon, hour in PLACES:
        model = maps.get_model(model_id)
        times = maps.times_of(model)["times"]
        when = next(t for t in times if t.hour == hour)
        have = []
        for kind in maps.ORDER:
            if maps.KINDS[kind].group == "pollen" or kind not in maps.kinds_of(model):
                continue
            box = maps.widen(maps.box_around(lat, lon), maps.KINDS[kind].wide)
            try:
                head, rest = unsmoothed(model, kind, when, box)
                if kind == "overview":  # the centres as the site finds them
                    head["centres"] = split(maps.field_data(model, kind, when, box)["body"])[0]["centres"]
            except Exception as exc:  # noqa: BLE001 - a hole in the samples, said below
                print("  no", key, kind, exc)
                continue
            (out / f"{key}.{kind}.gz").write_bytes(gzip.compress(joined(head, rest), 9))
            have.append(kind)
        size = sum(p.stat().st_size for p in out.glob(f"{key}.*.gz"))
        print(key, when.isoformat(), len(have), "maps", size // 1024, "KB", flush=True)
        places.append({"id": key, "name": name, "lat": lat, "lon": lon, "valid": when.isoformat(), "kinds": have})
    body, lat, lon = made_up_pollen()
    (out / "pollen.grasses.gz").write_bytes(gzip.compress(body, 9))
    places.append({"id": "pollen", "name": "Germany, made-up amounts", "lat": lat, "lon": lon, "valid": "", "kinds": ["grasses"]})
    (out / "index.json").write_text(json.dumps(places))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
