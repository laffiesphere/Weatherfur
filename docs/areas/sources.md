# Data sources

## Model framework (built)

Code: `app/providers/`.

### Products, providers, chains

**Products** are what a page needs: point forecast, "now", warnings, map
fields, radar, pollen, long range. Only the point forecast goes through the
framework so far.

**Providers** come in *families*: one adapter per way of fetching data. The
*models* themselves are data, in [`app/providers/models.toml`](../../app/providers/models.toml):
id, domain (bounding box plus a boundary margin), horizon, native output steps,
member count, upstream id, metadata id, attribution and licence, and a
retirement date. An upstream rename, a new horizon or a retired model is an
edit to that file.

| Family | Models | Notes |
|---|---|---|
| `dwd_mosmix` | `mosmix` | Station MOS, as before. Carries its own rain probability (R101) and weather code. |
| `dwd_icon` | `icon_d2`, `icon_eu` | Native grid from opendata.dwd.de (phase 1b), with Open-Meteo as the fallback under the same id. |
| `dwd_icon_ensemble` | `icon_d2_eps`, `icon_eu_eps` | The same, member by member, for rain probability. |
| `openmeteo` | `icon_global`, `ecmwf_ifs`, `ecmwf_aifs` | One model per request, nearest grid cell, no downscaling. |
| `openmeteo_ensemble` | `ecmwf_ens`, `ecmwf_aifs_ens` | Used only for rain probability. |

**Chains** say, per event (or for the whole instance), which models a forecast
comes from:

```json
"sources": {
  "forecast": [{"model": "icon_d2", "until_h": 45}, {"model": "icon_eu", "until_h": 114}, "ecmwf_ifs"],
  "fill": ["ecmwf_ifs"],
  "probability": ["icon_d2_eps", "icon_eu_eps", "ecmwf_ens"]
}
```

For every hour, from local midnight to the horizon:

1. **Choose.** The first model that covers the place, has the hour, and whose
   `until_h` (hours from now) has not run out.
2. **Fill.** Variables the chosen model lacks come from the `fill` models.
   ECMWF AIFS, for example, has no gusts. A fill never replaces a value.
3. **Probability.** An hour without a rain probability of its own takes the
   first `probability` ensemble that covers it. MOSMIX keeps its own R101
   unless `replace_own_probability` is set.

Models are fetched lazily. A model the place is outside of is skipped with a
reason ("outside the DWD ICON-D2 domain"), and a model that fails hands over to
the next one. With no `sources` anywhere, every place gets the best chain for
its region (`app/providers/regions.toml`, since 2026-12-26; MOSMIX alone
before). `"sources": {"forecast": ["mosmix"]}` is still MOSMIX alone.

**The regions.** One table names, for each region, the models in order and
says why: the finest model made for the place first, ICON-EU to 78 h in
Europe (beyond that DWD publishes only every third hour), ECMWF IFS to day 15.
The first region whose country and measured model domain fit a place is its
region; the last one fits everywhere. `app/providers/recommend.py` leaves out
what does not reach the place and adds a backup: MOSMIX near a DWD station,
because it does not come through Open-Meteo, else GFS. Changing what a region
uses is a change to that table only.

### What every payload says about itself

`/api/summary` carries `sources`:

- `segments`: which model each stretch of hours came from, and which run;
- `probability`: which ensemble supplied the rain probability, when;
- `fills`, `skipped`, `problems`, `warnings`.

It also carries `credits`, which the footer shows. ECMWF data and Open-Meteo's
service are CC BY 4.0, so every model in use is credited. DWD is always
credited, because warnings, radar and observations are theirs. For MOSMIX alone,
`attribution` is unchanged.

The event page names the models in order ("Forecast from DWD ICON-EU, then
ECMWF IFS HRES. Rain probability from DWD ICON-EU-EPS, ECMWF ENS."). The footer
lists each model's run.

## How far the models agree (2026-12-23)

Code: `app/providers/spread.py`; event pages only (`events.page_summary`), not
widgets, the kiosk or the API. Six weather services' models (DWD, ECMWF, NOAA,
Met Office, Météo-France, ECCC), temperature only, in **one** request per
place, kept three hours. A coming day gets `temp_spread` (highs and lows from
lowest to highest model), its hours `temp_from`/`temp_to`.

- **At the venue's height**, unlike the chain's raw cells: for Innsbruck raw
  cells lay 10° apart, at one height 4° (measured 2026-12-23).
- **Far out**, with fewer than four models covering the whole day (from about
  day 8), the middle 80 % of ECMWF's ensemble widens the range. It is asked
  only then, at most twice a day per place. Two models without it: no range.
- The page says "high 5 to 8°" from 2° apart, draws a band on the meteogram,
  and the summary calls a day's high open from 5° apart. It never says
  "ensemble". The score does not change.
- Not where a country's law forbids combining models (`stitch`,
  app/worldwarn/policy.py), and off with
  `providers.openmeteo.model_spread: false`.

## What Open-Meteo does to model output

It serves raw NWP, not MOS. From their documentation and our own checks:

- **Grid cell.** By default (`cell_selection=land`) it picks a land cell "with
  similar elevation" from a 90 m terrain model, possibly kilometres away. We
  ask for `nearest`. For ICON that is the nearest cell of DWD's own icosahedral
  grid: the coordinates are identical to the native route's (checked
  2026-11-16 at Hamburg, Poznań and Munich).
- **Downscaling.** By default it corrects for the height difference between
  the cell and the place. We send `elevation=nan`, which uses the cell's own
  model height.
- **Blending.** `best_match` and the "seamless" models mix models and runs. We
  name one model per request and never use `best_match`.
- **Time steps.** 3- and 6-hourly output is interpolated to hourly, and
  `temporal_resolution=native` only changes that where Open-Meteo stores the
  native steps (the ECMWF ensemble), not for ICON-EU. So the chain works out
  the interpolated hours itself, from the catalogue's `steps` and the run's
  start. **The chain's order decides, interpolated or not** (2026-12-26): the
  first model that has the hour is used, and the page says from when its hours
  are interpolated. ICON-EU therefore leads to +120 h, 3-hourly after +78 h.
  Before, a later model with a real hour went first, so ICON-D2, ICON-EU,
  ECMWF, GFS gave days 4 to 6 as ECMWF, then GFS, then ECMWF again. To hand
  over where the hourly output stops, give the model an "until".
- **Weather codes.** Thunderstorm codes are explicit for ICON and derived from
  instability for ECMWF (`thunder` in the catalogue).
- **Their own `precipitation_probability`** comes from 0.25° ensembles. We do
  not use it; we compute ours from the ensemble members the chain names.
- **Run times** come from `/data/<id>/static/meta.json`. For the DWD models the
  id is the `*_native` dataset (`dwd_icon_d2_eps_native` and so on). The older
  ids stopped updating on 2026-10-06. That is why the DWD ensembles used to be
  "run not confirmed": we were reading the abandoned dataset. With the new
  ids every run is confirmed.
- **Traffic.** One answer is 2-7 kB gzipped per model and place, fetched once
  per run; the run check is 327 bytes every 10 minutes per model. A five-model
  chain for an event costs under 0.5 MB a day, less than the MOSMIX file it
  replaces (19 kB per fetch, about 0.9 MB a day).

Free use covers non-commercial sites, and a volunteer site with a tip jar is
named as one in their terms. The limit is 10,000 calls a day. A self-hosted
Open-Meteo or a paid key changes only `providers.openmeteo` in `config.json`
(`forecast_url`, `ensemble_url`, `meta_url`, `api_key`).

## Native DWD route (phase 1b, built, off by default)

**Decided 2026-11-16: the native route is opt-in.** DWD publishes whole fields
only: every variable, every hour, the whole model domain, in one file. A point
forecast therefore means downloading hundreds of megabytes per run to keep a
few numbers, which this machine's traffic budget cannot carry. Open-Meteo has
done exactly that download once for everyone and answers with the same
model's same native grid cell in 2-7 kB. So `providers.dwd_icon.enabled`
defaults to false, and the ICON models come through Open-Meteo (see "What
Open-Meteo does to model output"). The route stays for an instance with the
bandwidth to spare, such as Eurofurence on its own servers.

Code: `app/dwd/ccsds.py`, `app/dwd/grib2.py` (`decode_message`),
`app/dwd/icon_native.py`, `app/store.py`, `app/providers/dwd_icon.py`,
`app/worker.py`.

### The source: `opendata.dwd.de/weather/nwp/v1`

DWD's newer tree has the model on its own icosahedral grid, one uncompressed
GRIB2 file per variable, run, step and ensemble member:

```
v1/m/<model>/p/<VARIABLE>/r/<run>/s/PT<hhh>H00M.grib2
v1/m/<model>/p/<VARIABLE>/r/<run>/e/<member>/s/PT<hhh>H00M.grib2
```

That is direct model output: no regridding (the old `regular-lat-lon` files
are interpolated by DWD) and no interpolation in time. The files are
CCSDS-packed (template 5.42), so a single cell cannot be cut out with a range
request. Each field is downloaded and reduced at once to the cells the events
need. The coordinates come from `CLAT`/`CLON` and are cached in
`data/grids/`; every field's grid UUID is checked against them.

Checked against real data on 2026-11-16:

- **The nearest native cell is Open-Meteo's cell.** For Hamburg, Poznań and
  Munich it is the same coordinates, e.g. 53.557, 9.996.
- **Values agree** with Open-Meteo's ICON-D2 within what a different run
  explains.
- **The time ranges are as documented.** `TOT_PREC` is accumulated from the run
  start; `ASWDIR_S`/`ASWDIFD_S` are averaged from the run start; `VMAX_10M` is
  the maximum of the last hour. Hourly values are taken from the product
  template's stated range, never assumed. ICON-D2 has no `WW` at step 0.
- **Hourly output reaches:** ICON-D2 and ICON-D2-EPS 48 h; ICON-EU 78 h in the
  00/06/12/18 UTC runs and 51 h in the others; ICON-EU-EPS 75 h. Native reading
  stops where hourly output stops, and the chain's next model takes over:
  **no interpolation anywhere on this route.**
- **Native output has no sunshine duration.** A day without one now shows no
  sun line rather than "0 h".

### Cost per run

Measured, for the hourly reach of one run:

| Model | Files | Download |
|---|---|---|
| ICON-D2, 10 variables | 490 | ~350 MB |
| ICON-EU, 10 variables, to 78 h | 790 | ~740–780 MB |
| ICON-D2-EPS rain, 20 members | 980 | ~620 MB |
| ICON-EU-EPS rain, 40 members, to 75 h | 3,040 | ~850 MB |

On this machine a run takes 2–5 minutes. The store keeps a few kilobytes per
place per run.

### The worker

It runs inside the server process. A lock file ensures that only one process
fetches. Every 10 minutes it does the following:

1. **Plan.** For each open or live event (and the venue, if `config.json`'s
   default chain names native models), it lists the native models of the chain
   that cover the place, and how far ahead they are needed: to the event's end
   plus travel days, at least 30 h for the strip, and at most the link's
   `until_h` and the model's hourly reach. A model no open event needs is not
   fetched. Sample events are skipped unless `include_samples` is set.
2. **Pick the run.** It takes the newest run that is complete to the needed
   step, newer than the stored one, and on the model's `every_h` schedule. The
   run is fetched to the step needed plus one schedule interval, so the data
   still reaches far enough until the next run arrives.
3. **Budget.** A run that would push the day's download over
   `max_mb_per_day` waits for the next UTC day; the stored runs stay in use.

Pages never wait for the worker. `app/providers/dwd_icon.py` reads the store
and fills today's elapsed hours from earlier runs, the way MOSMIX keeps its
morning. Until a run is stored for a place, it answers through the model's
Open-Meteo fallback under the same id. The same happens when the data is stale
or native fetching is off. The page footer then says "via Open-Meteo", and the
payload carries `via` and `fallback_reason`.

Settings (`providers.dwd_icon` in `config.json`): `enabled` (false), `every_h`
(6), `every_h_by_model` (e.g. `{"icon_d2": 3}`), `max_mb_per_day` (6000),
`include_samples` (false), `poll_minutes` (10), `stale_after_h` (18).

Tools:

- `python -m app.cli fetch --dry-run` shows what would be fetched and at what
  cost.
- `python -m app.cli fetch` fetches it in the foreground.
- `/api/worker` shows the last cycle, the stored runs and today's download.

The image now includes `libaec0`.

## Coverage: Germany and Poland

| Product | Germany | Poland |
|---|---|---|
| Point forecast | MOSMIX, ICON-D2, ICON-EU, ECMWF | MOSMIX (71 stations); ICON-D2 west of 20.34° E only; ICON-EU; ECMWF |
| "Now" | DWD POI reports, own sensors | DWD POI at some stations (12375 Warszawa-Okęcie has it). IMGW's public synop API (`danepubliczne.imgw.pl/api/data/synop`) is a candidate |
| Warnings | DWD WarnWetter | MeteoAlarm, like the rest of Europe (app/worldwarn/meteoalarm.py, 2026-12-26) |
| Radar | DWD WMS | EUMETNET OPERA via MeteoGate, drawn here (app/mapping/opera.py, 2026-11-28); NOAA MRMS WMS for the US |
| Radar forecast (optional, admin's Maps page) | DWD's RV product, two hours ahead: pictures straight from the WMS, the rain at the event through app/dwd/raincast.py (2026-12-27); then ICON-D2-RUC to six hours, numbers only (app/dwd/ruc.py, its own switch). Europe: OPERA's newest scan moved along its own movement (app/mapping/operacast.py). US mainland: ECCC's extrapolation from MSC GeoMet (app/mapping/geomet.py) | none |
| Lightning | EUMETSAT Lightning Imager WMS, read by the browser (app/mapping/lightning.py, 2026-12-04) | The same; NOAA nowCOAST WMS for the Americas and the Pacific |
| Model maps | ICON-D2 fields | ICON-D2 covers western Poland; ICON-EU needs CCSDS |
| Pollen | ICON-ART | Not checked yet |

## Data use

| Route | What it costs | Area-aware? |
|---|---|---|
| Open-Meteo | one call per model, place and run (+ a 1 kB run check every 10 min) | No need: it answers for one grid cell |
| NOAA NOMADS grib filter (GFS, GEFS) | 3.9 kB per step for 8 fields over 3°x3° (measured); one request per step | **Yes, cut on their server** |
| Météo-France API (ARPEGE, AROME) | one request per variable and step (~500-1,000 a run), free account | **Yes, cut on their server** |
| Météo-France packages (meteo.data.gouv.fr) | 330-780 MB per 6-hour file, ~5 GB per AROME run | No: whole domain |
| DWD opendata v1 (ICON, built) | 350-850 MB per run (measured) | No: whole domain, cut after download |
| Met Office on AWS (UKV, Global, MOGREPS) | 0.5-1 MB per UKV field and step, ~410 MB a run; global ~3.4 GB | No: whole domain |
| ECMWF open data | byte ranges per global field, ~0.6 GB per IFS run | No: whole globe per field |

So "never the full domain" means two things. The area always limits what the
instance forecasts, stores and shows. Only NOAA and Météo-France's API also
limit what is **downloaded**. For DWD, the Met Office and ECMWF, a native
route costs the whole domain, whatever the area is. That is why Open-Meteo
stays the default. The estimates in `usage.py` say which numbers were
measured and which were worked out.

## What we learned

- **Open-Meteo's metadata BBOX is not always the domain.** For the UKV it
  is not the grid. Bisecting Open-Meteo's own answers showed the real grid:
  a Lambert equal-area rectangle, x −1158…924 km and y −1036…902 km around
  54.9 N 2.5 W. At 52.5 N it ends at 11.2 E, so Hamburg is inside and
  Berlin is not. The catalogue now has `laea` for such domains.
- **An area outside the domain fails the whole request.** Open-Meteo
  answers "No data is available for this location". The chain hands over to
  the next model and says so, but the coverage check has to be right first.
- **Short runs are patched from long ones.** The UKV runs every hour, but
  most runs reach only about 13 h. The answer goes out to +48 h, and the
  hours past the newest run's end come from older runs. The same happens
  with AROME, ARPEGE and ICON-EU. The run named in the footer is exact only
  up to the newest run's reach.
- **MOGREPS-UK gives 3 members per run** at Open-Meteo, so its rain
  probability moves in 33 % steps. The chain check warns. A real
  probability needs the lagged runs together.
- **GEFS is stored 3-hourly** at Open-Meteo, so it is a probability of last
  resort for hourly hours.
- **AROME HD lacks six variables** (pressure, cloud, radiation, sunshine,
  visibility, weather code). It needs a fill model, and the chain check now
  says when one is missing.
- **Delays differ a lot.** From run start to availability at Open-Meteo:
  ICON-D2-EPS about 2 h, ICON-EU about 3 h, AROME about 4 h, UKV about 4.5 h,
  GFS about 7 h, ECMWF ENS about 10 h. Health judges each model against its
  own delay and cadence, not one fixed age.
