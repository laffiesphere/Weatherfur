"""The graphics chip's painter and the page's own give the same map (docs/adr/0003).

Needs a Chromium; without one it is skipped. It paints without a real chip, so
it says nothing about speed.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from app.mapping import maps

STATIC = Path(__file__).resolve().parent.parent / "static"
BROWSER = next(filter(None, map(shutil.which, ("chromium", "chromium-browser", "google-chrome"))), None)

PAGE = """<!doctype html><html data-theme="dark"><body>
<script>window.L = { Control: { extend: () => 0 } };</script>
<script>%(gl)s</script><script>%(layer)s</script><script>
  FW_FIELDGL.allowSlow = true;
  const nx = 60, ny = 50, n = nx * ny, width = 400, height = 300;
  const wave = (a, b, low, high) => Float32Array.from({ length: n }, (x, i) =>
    low + (high - low) * (0.5 + 0.5 * Math.sin((i %% nx) / a) * Math.cos(Math.floor(i / nx) / b)));
  const out = {};
  for (const [name, paint] of Object.entries(%(paints)s)) {
    const precip = wave(5, 6, -2, 12);
    const layers = { value: wave(7, 9, -5, 70), cloud: wave(4, 8, 0, 100), rain: precip, t2m: wave(9, 7, -25, 38),
      low: wave(4, 5, 0, 100), mid: wave(6, 5, 0, 100), high: wave(5, 9, 0, 100),
      precip, snow: wave(11, 4, 0, 1).map((share, i) => share * Math.max(0, precip[i])) };
    for (const values of Object.values(layers)) values.fill(NaN, 20 * nx + 10, 20 * nx + 18); // a gap in the data
    const field = { nx, ny, bbox: [44, 3, 56, 18], layers, header: { paint } };
    const project = { lon: (x) => 2 + x * 0.04, lat: (y) => 56.5 - y * 0.04 }; // wider than the data
    const paper = () => Object.assign(document.createElement('canvas'), { width, height }).getContext('2d');
    const [chip, page] = [paper(), paper()];
    const used = FW_FIELD.paintField(field, project, width, height, chip);
    const gl = window.FW_FIELDGL;
    window.FW_FIELDGL = null;
    FW_FIELD.paintField(field, project, width, height, page);
    window.FW_FIELDGL = gl;
    const [a, b] = [chip, page].map((ctx) => ctx.getImageData(0, 0, width, height).data);
    let far = 0, painted = 0;
    for (let i = 0; i < a.length; i += 4) {
      // Seen on black: a clear pixel's colour means nothing.
      const gap = [0, 1, 2].map((k) => Math.abs(a[i + k] * a[i + 3] - b[i + k] * b[i + 3]) / 255);
      if (Math.max(...gap, Math.abs(a[i + 3] - b[i + 3])) > 4) far++;
      if (b[i + 3]) painted++;
    }
    out[name] = { chip: used, far: far / (width * height), painted: painted / (width * height) };
  }
  document.body.textContent = '[[' + JSON.stringify(out) + ']]';
</script></body></html>"""


@pytest.mark.skipif(not BROWSER, reason="needs a Chromium")
def test_both_painters_give_the_same_map(tmp_path):
    paints = {kind: maps._paint(kind) for kind in ("overview", "clouds", "layers", "wind", "temperature")}
    page = tmp_path / "page.html"
    page.write_text(PAGE % {
        "gl": (STATIC / "fieldgl.js").read_text(),
        "layer": (STATIC / "fieldlayer.js").read_text(),
        "paints": json.dumps(paints),
    })
    run = subprocess.run(
        [BROWSER, "--headless", "--no-sandbox", "--enable-unsafe-swiftshader", "--use-angle=swiftshader",
         f"--user-data-dir={tmp_path / 'profile'}", "--dump-dom", page.as_uri()],
        capture_output=True, text=True, timeout=60,
    )
    found = re.search(r"\[\[(.*)\]\]</body>", run.stdout)
    assert found, run.stdout[-500:] + run.stderr[-2000:]
    for kind, result in json.loads(found.group(1)).items():
        assert result["chip"], f"{kind}: the graphics chip's painter failed\n{run.stderr[-2000:]}"
        assert result["painted"] > 0.3, kind
        assert result["far"] < 0.005, f"{kind}: {result['far']:.2%} of the pixels differ"
