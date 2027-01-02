---
paths:
  - "app/{dwd,providers,worldwarn,longrange,climate,geo}/**"
  - "app/{worker,store}.py"
---

# Data sources

- `app/providers/` holds the models: `models.toml` is the catalogue, `regions.toml` says
  which models lead where, `chain.py` joins them.
- `app/dwd/` reads DWD files, `app/worldwarn/` the official warnings outside Germany,
  `app/longrange/` the outlook, `app/climate/` the climate data.
- Traps:
  - Each source needs its licence and its credit (`app/attributions.py`).
  - The weather law of a country comes first: `app/worldwarn/policy.py`.
  - A source that goes quiet is not an error at once (`app/outages.py`).
  - DWD's own files are large. The native route is off by default.
- Tests: `tests/test_providers.py`, `tests/test_recommend.py`, `tests/test_worldwarn.py`,
  `tests/test_meteoalarm.py`, `tests/test_native.py`.
- More: `docs/ARCHITECTURE.md`, "Model framework" and "What Open-Meteo does".
