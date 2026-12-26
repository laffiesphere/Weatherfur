"""Real model fields for the overview tuner (build.py), as /api/map.field
sends them, but with the two line fields left unsmoothed: the page smooths
them itself, so the smoothing can be adjusted too.

    EFW_DATA_DIR=<empty folder> python tools/overview-tuner/samples.py OUT_DIR
"""
import gzip
import json
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app import maps  # noqa: E402

# id, what the list says, model, place, hours after the first forecast hour
PLACES = (
    ("berlin", "Berlin, ICON-EU, dry and mild", "icon_eu", 52.52, 13.41, 0),
    ("berlin2", "Berlin, ICON-EU, rain coming in", "icon_eu", 52.52, 13.41, 20),
    ("reykjavik", "Reykjavik, ICON global, snow and lows", "icon_global", 64.15, -21.94, 15),
    ("rome", "Rome, ICON-EU, broken cloud", "icon_eu", 41.90, 12.50, 0),
    ("seattle", "Seattle, GFS, a deep low", "gfs", 47.61, -122.33, 0),
    ("tokyo", "Tokyo, GFS, rain and snow", "gfs", 35.68, 139.69, 15),
    ("brisbane", "Brisbane, GFS, summer heat", "gfs", -27.47, 153.03, 15),
)


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    index = []
    for key, name, model_id, lat, lon, ahead in PLACES:
        model = maps.get_model(model_id)
        box = maps.widen(maps.box_around(lat, lon), maps.KINDS["overview"].wide)
        times = maps.times_of(model)["times"]
        want = times[0] + timedelta(hours=ahead)
        when = min(times, key=lambda t: abs(t - want))
        smooth = maps.OVERVIEW_PMSL_SMOOTH_KM, maps.OVERVIEW_Z500_SMOOTH_KM
        # The centres as the site finds them, then the raw lines.
        plain = maps.field_data(model, "overview", when, box)["body"]
        maps.OVERVIEW_PMSL_SMOOTH_KM = maps.OVERVIEW_Z500_SMOOTH_KM = 0.0
        try:
            raw = maps.field_data(model, "overview", when, box)["body"]
        finally:
            maps.OVERVIEW_PMSL_SMOOTH_KM, maps.OVERVIEW_Z500_SMOOTH_KM = smooth

        def split(body):
            size = int.from_bytes(body[4:8], "little")
            return json.loads(body[8 : 8 + size]), body[8 + size :]

        head, rest = split(raw)
        head["centres"] = split(plain)[0]["centres"]
        text = json.dumps(head, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        body = maps.FIELD_MAGIC + len(text).to_bytes(4, "little") + text + rest
        (out / f"{key}.gz").write_bytes(gzip.compress(body, 9))
        index.append({"id": key, "name": name, "lat": lat, "lon": lon, "bbox": head["bbox"], "valid": head["valid"], "run": head["run"]})
        print(key, head["ny"], head["nx"], head["valid"], head["snow_rule"], head["centres"], (out / f"{key}.gz").stat().st_size)
    (out / "index.json").write_text(json.dumps(index))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
