# Brief: weather models and official warnings by region (2026-12-22)

Weatherfur (this repo) forecasts the weather for furry conventions: an event
page with a "fursuiting score", hourly forecasts for the con's few days, model
maps, radar, and official warnings. It started in Germany and now gets events
worldwide (the owner just tested one in Melbourne). Outside Europe it has only
global models and no official warnings at all.

## What Weatherfur has today

- Model catalogue: `app/providers/models.toml` (read its header for the
  keys). Families: `dwd_mosmix`, `dwd_icon`, `dwd_icon_ensemble` (DWD native
  open data) and `openmeteo`, `openmeteo_ensemble` (Open-Meteo, by its
  `models=` id). A model reachable through Open-Meteo is added with a TOML
  entry only, no code. Today: DWD MOSMIX, ICON-D2/EU/global (+EPS), ECMWF
  IFS/AIFS/ENS, NOAA GFS/GEFS, Météo-France ARPEGE/AROME, Met Office
  Global/UKV/MOGREPS.
- Forecast chains: per event, a list of models tried in order (best local
  first, global last).
- Maps: Open-Meteo spatial datasets (`app/maps.py`, `app/providers/spatial.py`).
- Official warnings: DWD only (`app/dwd/warnings.py`), Germany only.

## Your role

Act as an experienced operational meteorologist working in your region. Ask
yourself, and answer from that practice:

1. Which models do forecasters there trust for the **short range** (0-48 h:
   convection-allowing / limited-area models, nowcasting), the **medium range**
   (3-10 days) and the **long range** (weeks to a season)? Why those, what are
   their known biases or weak spots (terrain, sea breeze, monsoon, tropical
   convection, snow)?
2. What is a forecaster's go-to local source there: the national service's
   own model, its post-processed (MOS-like) product, an ensemble?
3. What weather actually matters for an outdoor/indoor event with people in
   costumes: heat and humidity, thunderstorms, tropical cyclones, smoke, snow,
   wind, UV?

## What to find for each model

- Name, operator, kind (deterministic NWP / ensemble / MOS / AI), grid
  spacing, domain (bbox south, west, north, east), forecast horizon, how
  often a run lands, members (ensembles).
- **Open-Meteo**: is it there, under which `models=` id? Check it with ONE
  small request, e.g.
  `https://api.open-meteo.com/v1/forecast?latitude=..&longitude=..&hourly=temperature_2m&models=<id>&forecast_days=1`
  (ensembles: `https://ensemble-api.open-meteo.com/v1/ensemble?...`).
  Also check `https://api.open-meteo.com/data/<meta>/static/meta.json`
  if you can find the metadata id (look at how models.toml uses `meta`).
- **Official endpoint** from the operator itself (open data portal, AWS/GCP
  open data bucket, THREDDS, OGC WMS, API), its format (GRIB2, NetCDF,
  JSON), whether it needs a key or registration, and the licence and the
  attribution text the operator asks for.
- Priority for Weatherfur: **must** (a forecaster there would expect it),
  **nice**, or **skip** (with why).

## What to find for official warnings

Per country: the national service's warnings, ideally as **CAP** (Common
Alerting Protocol) or another machine-readable feed (ATOM/RSS, GeoJSON, an
API). Give the URL, format, coverage (whole country? by region/polygon/
county code?), key or registration, licence, update rate, language. Check
that the URL answers (HTTP status) and note what the response looks like.
WMO's register of alerting authorities (https://alertingauthority.wmo.int/)
and the Google/WMO CAP feeds lists are good starting points.

## Keeping up with changes (maintenance)

For each operator, how would Weatherfur learn that an endpoint changes or a
model is retired? Look for: change-notice pages, RSS/ATOM feeds of service
notices (e.g. NOAA's SCN/TIN notices), mailing lists you can subscribe to,
status pages, GitHub repos or changelogs (Open-Meteo's own changelog and
GitHub releases count too). Give URLs, and say whether it is machine-readable
(could be polled by a script) or e-mail only.

## Rules

- Research only: do NOT change any code or any file except your own report.
  Do not run git commands that change anything.
- Network: small requests only (a few KB to check that an endpoint answers);
  never download model files. Use a generic User-Agent, never any personal
  details.
- Say what you verified (with the date and HTTP status) and what you only
  read about. Do not invent URLs: if you could not confirm one, say so.
- Write plainly and concisely, English, no emoji. Tables are welcome.

## Your report

Write it to `docs/research/models/<your-region>.md` with these sections:

1. **The forecaster's view**: a short paragraph per country/sub-region:
   climate, what matters, which models they look at and why.
2. **Models** (table): suggested id (lower_snake_case, like models.toml),
   name, operator, kind, grid km, domain, horizon / update, Open-Meteo id
   (verified yes/no), official endpoint, licence, priority.
3. **Suggested forecast chain** per sub-region (best local first, global
   last), as Weatherfur would use it.
4. **Official warnings** (table) per country.
5. **Keeping up**: change-notice sources per operator.
6. **Top 3 for Weatherfur**: what to add first and why.

Finish by answering with a 5-line summary of your report.
