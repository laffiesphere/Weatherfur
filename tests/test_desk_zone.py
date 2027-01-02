"""The desk writes times on the venue's clock (static/desk-zone.js)."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ZONE_JS = Path(__file__).resolve().parent.parent / "static" / "desk-zone.js"


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_times_are_the_venues():
    script = """
      global.window = {};
      require(process.argv[1]);
      const at = (zone) => window.FW_DESKZONE(() => zone);
      const moment = new Date('2027-01-02T05:58:00Z');
      const round = (zone, text) => at(zone).local(at(zone).fromLocal(text));
      const denver = at('America/Denver');
      console.log(JSON.stringify({
        denver: [denver.clock.format(moment), denver.local(moment), denver.away(moment)],
        here: [at('').clock.format(moment), at('').local(moment), at('').away(moment)],
        midnight: denver.fromLocal('2027-01-01T23:59').toISOString(),
        half: at('Asia/Kolkata').fromLocal('2027-01-02T08:00').toISOString(),
        // The night the clocks go forward in Denver, and back in Berlin.
        spring: round('America/Denver', '2027-03-14T03:30'),
        autumn: round('Europe/Berlin', '2027-10-31T03:30'),
        moved: denver.local(denver.fromLocal('2027-01-02T06:58', 'Europe/Berlin')),
      }));
    """
    out = json.loads(subprocess.run(["node", "-e", script, str(ZONE_JS)], check=True, capture_output=True, text=True,
                                    env={**os.environ, "TZ": "Europe/Berlin"}).stdout)
    assert out["denver"] == ["22:58", "2027-01-01T22:58", True]
    assert out["here"] == ["06:58", "2027-01-02T06:58", False]
    assert out["midnight"] == "2027-01-02T06:59:00.000Z"
    assert out["half"] == "2027-01-02T02:30:00.000Z"
    assert (out["spring"], out["autumn"]) == ("2027-03-14T03:30", "2027-10-31T03:30")
    assert out["moved"] == "2027-01-01T22:58"
