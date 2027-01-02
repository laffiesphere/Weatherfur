---
paths:
  - "app/{maps,opera,operacast,geomet,lightning}.py"
  - "static/{fieldlayer,fieldgl,windlines,mappick,mapfence,mapcredit,mapsave,raincast,lightning,europe}.js"
---

# Maps and radar

- `maps.py` reads and serves the model fields. The browser draws them:
  `static/fieldlayer.js`, and `static/fieldgl.js` on the graphics chip (ADR 0003).
- Radar: Germany from DWD (`app/dwd/radar.py`), Europe from OPERA (`opera.py`), the US
  from NOAA with Canada's next hour (`geomet.py`).
- Traps:
  - The event page and the furcaster desk use the same map scripts. Look at both.
  - `static/fieldlayer.js` and `static/fieldgl.js` must paint the same picture.
  - A server picture costs a download and a render. Keep its size limit.
- Tests: `tests/test_maps_kinds.py`, `tests/test_maps_overview.py`,
  `tests/test_field_painters.py`, `tests/test_opera.py`, `tests/test_operacast.py`.
- More: `docs/adr/0003-maps-painted-by-the-graphics-chip.md`.
