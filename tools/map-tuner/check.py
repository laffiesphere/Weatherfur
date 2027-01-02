"""Does the tuner draw the site's own maps until a slider moves?

    python tools/map-tuner/check.py SAMPLES

Runs resolve.js on every sample in node with the site's settings and compares
the header with the server's (still in the sample), and the smoothing of the
lines with app/mapping/maps.py.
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
global.TUNER = JSON.parse(fs.readFileSync(work + '/in.json'));
eval(fs.readFileSync(work + '/resolve.js', 'utf8'));
for (const id of TUNER.ids) {
  const kind = id.split('.')[1];
  const b = zlib.gunzipSync(fs.readFileSync(`${samples}/${id}.gz`));
  const f = FW_FIELD.decode(b.buffer.slice(b.byteOffset, b.byteOffset + b.length));
  const server = JSON.parse(JSON.stringify(f.header));
  const names = ['pmsl', 'z500', 'lines'].filter((n) => f.layers[n]);
  const pick = () => Object.fromEntries(names.map((n) => [n, Array.from(f.layers[n])]));
  const raw = pick();
  TUNE_RESOLVE.apply(f, kind, TUNER.current, TUNER.current);
  fs.writeFileSync(`${work}/${id}.json`, JSON.stringify({ server, mine: f.header, raw, smooth: pick(), tune: window.TUNE }));
}
"""


def differences(a, b, path=""):
    """Where two JSON values differ. A colour channel may be off by one:
    Python rounds 0.5 to even, the page rounds it up."""
    if isinstance(a, dict) and isinstance(b, dict):
        # What the page adds for itself is no difference.
        return [d for k in sorted(a) for d in differences(a.get(k), b.get(k), f"{path}.{k}")]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [d for k, (x, y) in enumerate(zip(a, b)) for d in differences(x, y, f"{path}.{k}")]
    if ".colors." in path and None not in (a, b) and abs(a - b) <= 1:
        return []
    return [] if a == b else [f"{path}: site {str(a)[:200]}, tuner {str(b)[:200]}"]


def main(samples: Path) -> None:
    ids = sorted(p.stem for p in samples.glob("*.gz"))
    bad = []
    worst = 0.0
    with tempfile.TemporaryDirectory() as work:
        w = Path(work)
        (w / "fieldlayer.js").write_text(build.patched((build.STATIC / "fieldlayer.js").read_text()))
        (w / "resolve.js").write_text((HERE / "resolve.js").read_text())
        (w / "run.js").write_text(RUN)
        (w / "in.json").write_text(json.dumps({**build.settings(), "ids": ids}))
        subprocess.run(["node", str(w / "run.js"), work, str(samples)], check=True)
        for key in ids:
            got = json.loads((w / f"{key}.json").read_text())
            server, mine = got["server"], got["mine"]
            # The look comes from the code as it is now, not from the sample.
            server["paint"] = json.loads(json.dumps(maps._paint(server["kind"])))
            for part in ("paint", "contours", "centres", "centre_colours", "centre_size"):
                if part in server:
                    bad += [f"{key} {line}" for line in differences(server[part], mine.get(part), part)]
            for a, b in zip(server.get("isolines", []), mine.get("isolines", [])):
                bad += [f"{key} {line}" for line in differences({k: v for k, v in a.items() if k != "halo_width" or a["halo"]}, b, a["layer"])]
            if got["tune"].get("ground") is not None:
                bad.append(f"{key}: the base map's lines are not the site's")
            shape = (server["ny"], server["nx"])
            for name, raw in got["raw"].items():
                raw = np.array(raw, dtype=float).reshape(shape)
                want = maps._line_field(raw, server["bbox"]) if name == "lines" else maps.smooth_km(
                    raw, server["bbox"], maps.OVERVIEW_PMSL_SMOOTH_KM if name == "pmsl" else maps.OVERVIEW_Z500_SMOOTH_KM)
                have = np.array(got["smooth"][name], dtype=float).reshape(shape)
                if (np.isnan(want) != np.isnan(have)).any():
                    bad.append(f"{key} {name}: smoothed over another area ({int((np.isnan(want) != np.isnan(have)).sum())} cells)")
                spread = max(1.0, float(np.nanmax(np.abs(want))))
                worst = max(worst, float(np.nanmax(np.abs(want - have))) / spread)
    print("\n".join(bad[:40]))
    print(len(ids), "samples; smoothing off by at most", f"{worst:.1e}", "of the values")
    print("DIFFERENT" if bad or worst > 1e-5 else "the same as the site")
    sys.exit(bool(bad or worst > 1e-5))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
