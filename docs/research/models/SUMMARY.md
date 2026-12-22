# Models and warnings worldwide: what to add (2026-12-22)

Five regional reports in this folder, one brief (`BRIEF.md`). This page is the
combined list in the order worth building. Open-Meteo ids below were checked
again on 2026-12-22 (temperature for one day at a city in the domain).

## 1. Guard first: models that answer with nothing

Three models answer HTTP 200 with every value null:

| Model | Open-Meteo id | Since |
|---|---|---|
| NOAA NAM CONUS | `ncep_nam_conus` | 2026-11-03 (retired by NWS, replaced by RRFS) |
| BoM ACCESS-G (+ ensemble) | `bom_access_global` | 2025-06-26 (BoM grids are paid now) |
| KMA GDPS / LDPS | `kma_gdps`, `kma_ldps` | 2026-03-31 |

And `meta.json` can lie the other way: `cmc_gem_gdps` / `cmc_gem_rdps` say
2026-05-26 while the data are fresh (current meta ids:
`cmc_gem_gdps_15km`, `cmc_gem_rdps_10km`, `cmc_gem_geps`).

`app/providers/health.py` already marks a model stale from its meta. Add: a
model whose answer is all null for the asked hours counts as unavailable, and
the chain moves on. Without it, any of these in a chain would blank a page.

## 2. TOML only (Open-Meteo, no code)

| Region | Add | Open-Meteo id | Why |
|---|---|---|---|
| USA | HRRR 3 km, 18-48 h, hourly runs | `ncep_hrrr_conus` | the convection model US forecasters open first |
| USA | RRFS 3 km, 84 h | `ncep_rrfs_conus` | NAM's successor |
| USA | NBM, 11 days | `ncep_nbm_conus` | calibrated blend with its own rain probability (MOS-like) |
| Canada | HRDPS 2.5 km | `gem_hrdps_continental` | Canada's short range |
| Canada (BC, AB) | HRDPS West 1 km, experimental | `gem_hrdps_west` | mountains |
| Canada, Mexico | RDPS 10 km | `gem_regional` | reaches Mexico City and Puerto Vallarta |
| Mexico | RRFS North America 3 km, experimental | `ncep_rrfs_north_america` | Mexico City, Guadalajara, Monterrey, Cancún |
| Worldwide | GEM global + 21-member ensemble | `gem_global`, `gem_global_ensemble` | another global voice |
| Japan, Taiwan north, Shanghai | JMA MSM 5 km, 78 h | `jma_msm` | Japan's short range |
| East Asia | JMA GSM | `jma_gsm` | Japan's global |
| China | CMA GRAPES global | `cma_grapes_global` | the only open Chinese model (arrives ~7.5 h late) |
| Africa, worldwide | ICON global ensemble | `icon_global_eps` (check upstream id) | thunder probability from the ensemble |

Gaps: none of these has UV; RRFS and HRDPS no rain probability; Alaska and
Hawaii are outside HRRR/NBM; `jma_msm` has no gusts, CAPE or visibility.

**No open local model** for Australia, New Zealand, South Africa, Chile or
mainland China: those chains start with ECMWF IFS, then AIFS, ICON, UKMO, GFS.

## 3. Official warnings: one CAP reader for most of the world

There are no official warnings outside Germany today. Most services publish
CAP 1.2, so one generic reader (beside `app/dwd/warnings.py`) covers most of them.

| Country | Feed | Notes |
|---|---|---|
| USA | `api.weather.gov/alerts/active?point=lat,lon` | GeoJSON, no key; plus SPC outlooks, NHC `CurrentStorms.json` |
| Canada | `dd.weather.gc.ca/today/alerts/cap/` or `api.weather.gc.ca/collections/weather-alerts` | EN/FR |
| Mexico | `smn.conagua.gob.mx/tools/PHP/feedsmn/cap.php` | Atom of CAP files; NHC for cyclones |
| Brazil | `apiprevmet3.inmet.gov.br/avisos/rss` | the URL in the WMO register is dead |
| Argentina | `ssl.smn.gob.ar/CAP/AR.php` | `sent` says -03:00 but is UTC |
| Chile | `archivos.meteochile.gob.cl/portaldmc/rss/rss.php` | heat alerts live today |
| South Africa | `caps.weathersa.co.za/Home/RssFeed` | 5 of 9 provinces only, duplicates, level in `alertType` |
| ~45 more African countries | WMO `severeweather.wmo.int/json/sources.json` | ~25 share one layout |
| China | `severeweather.wmo.int/v2/cap-alerts/cn-cma-xx/rss.xml` | CMA's own URL is 404; county codes, no polygons |
| Taiwan | NCDR CAP | township codes; 429 if faster than one call / 3 s |
| Japan | JMA XML ATOM (`extra.xml`) or `bosai/.../r8/*.json` | no CAP; the old warning JSON froze 2026-05-28 |
| Indonesia | BMKG nowcast CAP | polygons; credit "Sumber: BMKG", 60/min |
| New Zealand | MetService CAP | CC BY 4.0 |
| Australia | BoM CAP on the anonymous FTP | **licence: no passing on** (see the question below) |
| Victoria | VicEmergency GeoJSON | CC BY 3.0 AU, but it did not carry today's BoM heatwave warning |

Areas come three ways: polygons (Americas, Indonesia, South Africa), area codes
(China, Taiwan, BoM) and points (NWS). The reader needs all three; codes need
a lookup table per country.

## 4. New code, later

- `cwa_township`: Taiwan's official township forecast (keyless JSON on S3).
- SMN Argentina WRF 4 km on AWS (`s3://smn-ar-wrf`, CC BY 2.5 AR, also covers Santiago): NetCDF, range reads.
- SMN Mexico municipal hourly JSON (MOS-like, 48 h, ~100 MB for the country).
- Watch only: INPE MONAN (operational 2026-09-04, 5 GB files on an unstructured mesh).

## 5. Keeping up: one daily freshness script

Each of the dead feeds above went quietly: no error, just old or empty data.
Polling beats e-mail lists:

- Per model: newest run age and a non-null probe (catches NAM, KMA, BoM, the stale GEM meta).
- Per warning feed: status, age of the newest item, rate of 404 items (caught the JMA freeze, SAWS 404s).
- Machine-readable change feeds: Open-Meteo GitHub `releases.atom`; WMO alerting-authority register `rss.xml`; WMO SWIC `sources.json`; Alert Hub `alert-hub-sources.s3.amazonaws.com/json`; BoM `Notification_of_file_removal.txt`; INPE Atom; SMN Argentina AWS-registry Atom.
- E-mail / page only (subscribe by hand): NWS notifications (weather.gov/notification), ECCC `dd_info` list, JMA XML `revise.html`.

The result fits the existing Systemchecks push (machine-health) or the admin's model health card.

## Questions for the owner

1. **BoM licence**: the free CAP warnings may not be passed on. The warnings bundle costs AUD 358 a year; the agent suggests asking webreg@bom.gov.au first. Until then Victoria could show VicEmergency.
2. **Japan / China law**: the East Asia agent recalls that Japanese and Chinese law limit publishing your own forecasts and warnings (unchecked). Relaying official warnings unchanged is the safe course either way.

## Built (2026-12-22, uncommitted in ~/Weatherfur-clean)

- **Guard**: a model with only past hours left fails like one with none
  (`openmeteo.has_future`); the chain takes the next.
- **Models** (models.toml): `hrrr`, `rrfs`, `nbm`, `gem_hrdps`, `gem_hrdps_west`,
  `gem_rdps`, `gem_global`, `geps`, `jma_msm`, `jma_gsm`, `cma_grapes`,
  `icon_global_eps`. New domain types `lcc` and `rotated` (catalogue.py),
  every edge checked against Open-Meteo. Left out: RRFS North America (its
  grid is no rotated rectangle), KMA, BoM ACCESS (all null), NAM (retired).
  The admin's "Suggest" no longer counts missing visibility against a model.
- **Warnings** (`app/worldwarn/`): one CAP reader for CA, MX, BR, AR, CL, ZA,
  KE, NZ, ID, AU (WMO copy), CN (WMO copy), plus NWS by point for the US.
  Matched by polygon or circle; Australia and China need area codes on the
  event (admin: "Warning area codes outside Germany"). Each card credits the
  issuer, the time and links the original. Japan and Taiwan: not read yet
  (JMA XML, NCDR CAP). Forecast-law notes (`forecast_policy`) for JP, CN, TW.
- **Freshness**: `python -m app.cli freshness [--json]` (app/freshness.py).
  First run 2026-12-22: 27 of 27 models fine; SAWS's newest CAP files all 404.
