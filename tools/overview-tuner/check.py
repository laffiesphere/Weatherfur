"""Does the tuner draw the site's own overview until a slider moves?

    python tools/overview-tuner/check.py OUT.html SAMPLES

Runs resolve.js on every sample in node with the site's settings and compares
the header with the server's (still in the sample), and the smoothing with
app/maps.py smooth_km. Then a few settings that differ.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
import build  # noqa: E402
from app import maps  # noqa: E402

RUN = r"""
const fs = require('fs'), zlib = require('zlib');
global.window = global; global.document = { documentElement: { getAttribute: () => 'light' } };
const [work, samples] = process.argv.slice(2);
eval(fs.readFileSync(work + '/fieldlayer.js', 'utf8'));
eval(fs.readFileSync(work + '/resolve.js', 'utf8'));
const { now, edges, ids } = JSON.parse(fs.readFileSync(work + '/in.json'));
const out = {};
for (const id of ids) {
  const b = zlib.gunzipSync(fs.readFileSync(`${samples}/${id}.gz`));
  const f = FW_FIELD.decode(b.buffer.slice(b.byteOffset, b.byteOffset + b.length));
  const server = JSON.parse(JSON.stringify(f.header));
  const raw = { pmsl: Array.from(f.layers.pmsl), z500: Array.from(f.layers.z500) };
  TUNE_RESOLVE.apply(f, now, now, edges);
  out[id] = { server, mine: JSON.parse(JSON.stringify(f.header)), raw, tune: window.TUNE,
    smooth: { pmsl: Array.from(f.layers.pmsl), z500: Array.from(f.layers.z500) } };
}
fs.writeFileSync(work + '/out.json', JSON.stringify(out));
"""


def differences(a, b, path=""):
    """Where two JSON values differ. A colour channel may be off by one:
    Python rounds 0.5 to even, the page rounds it up."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [d for k in sorted({*a, *b}) for d in differences(a.get(k), b.get(k), f"{path}.{k}")]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [d for k, (x, y) in enumerate(zip(a, b)) for d in differences(x, y, f"{path}.{k}")]
    if ".colors." in path and None not in (a, b) and abs(a - b) <= 1:
        return []
    return [] if a == b else [f"{path}: site {a}, tuner {b}"]


def main(html: Path, samples: Path) -> None:
    assert "{{" not in html.read_text()[:3000]
    ids = [s["id"] for s in json.loads((samples / "index.json").read_text())]
    with tempfile.TemporaryDirectory() as work:
        w = Path(work)
        (w / "fieldlayer.js").write_text(build.patched((build.STATIC / "fieldlayer.js").read_text()))
        (w / "resolve.js").write_text((HERE / "resolve.js").read_text())
        (w / "run.js").write_text(RUN)
        (w / "in.json").write_text(json.dumps({"now": build.current(), "ids": ids,
                                               "edges": {"rain": maps.RAIN_EDGES, "snow": maps.SNOW_EDGES}}))
        subprocess.run(["node", str(w / "run.js"), work, str(samples)], check=True)
        out = json.loads((w / "out.json").read_text())
    bad = 0
    for key, got in out.items():
        server, mine = got["server"], got["mine"]
        for part in ("paint", "centres", "centre_colours", "centre_size"):
            for line in differences(server[part], mine[part], part):
                bad += 1
                print(key, line)
        for a, b in zip(server["isolines"], mine["isolines"]):
            for name, value in a.items():
                if b.get(name) != value and not (name == "halo_width" and not a["halo"]):
                    bad += 1
                    print(key, a["layer"], name, "differs", str(value)[:120], str(b.get(name))[:120])
        if got["tune"]["ground"] is not None:
            bad += 1
            print("the base map's lines are not the site's")
        for name in ("pmsl", "z500"):
            shape = (server["ny"], server["nx"])
            raw = np.array(got["raw"][name], dtype=float).reshape(shape)
            want = maps.smooth_km(raw, server["bbox"], maps.OVERVIEW_PMSL_SMOOTH_KM if name == "pmsl" else maps.OVERVIEW_Z500_SMOOTH_KM)
            have = np.array(got["smooth"][name], dtype=float).reshape(shape)
            off = float(np.nanmax(np.abs(want - have)))
            if off > 0.01 or (np.isnan(want) != np.isnan(have)).any():
                bad += 1
            print(key, name, "smoothing off by at most", round(off, 5))
    print("DIFFERENT" if bad else "the same as the site")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
