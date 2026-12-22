# North America: models and official warnings (research, 2026-12-22)

Region: USA (East, Midwest/Plains, West), Canada. Written from the view of a
forecaster who has worked at an NWS office and at ECCC.

"Verified" means I made the request on 2026-12-22 and got the HTTP status
or content stated. "Read" means I only read about it (search results, notice
text) and did not confirm it with a request.

Two facts shape everything below, both found in the first hour:

1. **The NAM, NAM nest, HiresW (outside Guam), HREF and SREF were switched
   off on 2026-11-03 and replaced by RRFS v1 and REFS** (NWS Service Change
   Notices 26-47 and 26-48, read; the NOAA AWS NAM bucket's last day is
   `nam.20261103`, verified; Open-Meteo's `ncep_nam_conus` stopped the same
   day, verified). A forecaster's old list (NAM, HREF, RAP) is out of date.
   **HRRR was not retired**; its retirement is tied to a later RRFS v2
   (read, secondary sources and the NWS webinar Q&A, no date).
2. Open-Meteo already serves almost everything a US/Canada forecaster uses
   (HRRR, RRFS, NBM, HRDPS, RDPS, GDPS, GEPS). These are TOML-only additions
   to `models.toml`, no code.

## 1. The forecaster's view

### USA East (Northeast, Mid-Atlantic, Southeast, Gulf coast)

Humid summers (heat index matters more than air temperature for people in
fursuits), sea breeze and Appalachian-lee convection, tropical cyclones June
to November on the Atlantic and Gulf coasts, nor'easters and lake-effect snow
(Great Lakes) in winter, ice storms in the Carolinas and Mid-Atlantic.
Short range (0-48 h): HRRR (3 km, hourly) for sea-breeze fronts and storm
timing, RRFS (3 km, replaces NAM nest) as a second opinion, the NBM for the
"official" temperature and rain probability. Hurricanes: the NHC cone and
track products first, then GFS/ECMWF/GEFS/ECENS tracks; convection-allowing
models do not resolve inner-core intensity well. Weak spots: HRRR runs warm
and too dry in cold-air damming and coastal wedges, and over-forecasts
freezing rain in some setups (the RRFS had the same problem; NOAA changed its
precipitation-type diagnosis on 2026-10-15, read from SCN 26-48). Ensemble
spread matters for nor'easter precipitation type and the rain/snow line.

### USA Midwest and Plains (Corn Belt, Great Lakes, Texas to Dakotas)

The home of severe convection: tornadoes, derechos, large hail, plus blizzards
and arctic outbreaks in winter, flash floods in the Ohio Valley. For summer outdoor events (July to September) thunderstorms are the main
risk here. Forecasters watch the SPC convective outlook first, then
HRRR and the 3 km RRFS/REFS ensemble (REFS replaces HREF; 5 members plus two
HRRR members, to 60 h) for storm mode and timing. The HRRR initial state from
radar is its great strength for the first 6-12 h; after that it drifts and an
ensemble is better. Known weak spots: HRRR convective initiation timing under
weak forcing and cold-pool propagation; models differ by hours on when a
squall line arrives, so the event page should show the SPC risk category, not
just a thunder icon. Winter: NBM snowfall and the GEFS/ECENS plumes for
timing; wind chill is the issue for outdoor queues.

### USA West (Pacific coast, mountains, deserts, Alaska/Hawaii as footnotes)

Pacific Northwest and California: atmospheric rivers (heavy rain, wind) in
winter, marine layer in summer, offshore wind events (Santa Ana, Diablo) and
wildfire smoke in late summer and autumn. Intermountain West and Southwest:
extreme heat (Phoenix, Las Vegas, Death Valley area), monsoon thunderstorms
July to September, high-altitude UV. The terrain is where 3 km models vary
most: the HRRR/RRFS have good valley-ridge detail but poor marine-layer
timing (stratus burn-off time is the main forecast for San Diego or Los
Angeles events). Smoke is the item with no good Open-Meteo model: HRRR-Smoke
(inside the HRRR files) and NOAA HMS smoke polygons are what forecasters use
(read). The NWS HeatRisk (WPC, 7-day, level 0-4, page verified 200) is what
the NWS tells the public. Alaska and Hawaii are outside the Open-Meteo HRRR
and NBM domains (verified: "No data is available" for 61 N/-150 and for
Honolulu), only global models there; RRFS has native Alaska, Hawaii and Puerto
Rico domains on NOMADS (read).

### Canada (ECCC; Atlantic, Quebec/Ontario, Prairies, BC, North)

Cold and winter-weather country: lake-effect and blizzard in the east, chinook
and arctic outbreaks on the Prairies, atmospheric rivers and snow in BC. For
summer events: hail and tornadoes in Alberta/Saskatchewan/southern Ontario,
heat domes (BC 2021), wildfire smoke (the main outdoor health risk in recent
summers). Humidex, not heat index, is the heat number there; EC's AQHI is the
smoke number (API collection `aqhi-forecasts-realtime` verified). Models:
HRDPS 2.5 km (48 h, covers Canada and the northern US; HRDPS West 1 km is
experimental), RDPS 10 km (84 h), GDPS 15 km (10 days), GEPS (21 members) for
the medium range and CanSIPS for the season. The HRDPS is trusted for
mountain and lake effects (it runs from a coupled lake model); a forecaster
checks it against RDPS/GDPS when the large-scale flow is uncertain. Weak
spots: HRDPS is deterministic only and sits only over southern Canada plus the
northern US strip (it also reaches the Canadian North in a separate "North"
domain, see section 5 note). The NBM covers CONUS in Open-Meteo; Canada has
no MOS-like product open in Open-Meteo (ECCC publishes statistical
post-processing under `model_*/stat-post-processing`, verified listing, not
read in detail).

### Long range (weeks to a season), all of North America

The standard US tools are the CPC outlooks (6-10 day, 8-14 day, week 3-4,
monthly, seasonal) built from CFSv2, ECMWF, GEFS and the NMME. Canada has
CanSIPS (seasonal, on Datamart `model_cansips`, and as a GeoMet OGC-API
collection `weather:cansips:*`, verified). The seasonal API of Open-Meteo is
ECMWF SEAS5 and EC46 only (verified from its docs page), it has no CFSv2. For
a con, long-range products only describe an anomaly category (warmer/colder
than normal, wetter/drier), never a day; the page should say so.

## 2. Models

Open-Meteo "ok" = one real request answered with non-null data on 2026-12-22
(HTTP 200). `meta` = the id under `https://api.open-meteo.com/data/<meta>/static/meta.json`.

| suggested id | name | operator | kind | grid km | domain (S,W,N,E) | horizon / update | Open-Meteo id (verified) | official endpoint | licence | priority |
|---|---|---|---|---|---|---|---|---|---|---|
| `hrrr_conus` | HRRR | NOAA NCEP/GSL | nwp | 3 | CONUS plus strip of S Canada/N Mexico (verified data at Vancouver, Houston, Minnesota) | hourly output; 18 h on hourly runs, 48 h on 00/06/12/18 UTC; hourly run | `ncep_hrrr_conus` yes (alias `gfs_hrrr` also answers); meta `ncep_hrrr_conus` ok (run 11Z available 12:29Z; update 3600 s) | NOMADS `https://nomads.ncep.noaa.gov/pub/data/nccf/com/hrrr/prod/` (directory index answered 200 with an empty body to my client; the grib filter script `cgi-bin/filter_hrrr_2d.pl` answered 200); AWS `s3://noaa-hrrr-bdp-pds` (listing 200, latest `hrrr.20261222`); GRIB2 | US public domain; attribute "NOAA" | **must** (CONUS) |
| `rrfs_conus` | RRFS v1 (replaces NAM nest, HiresW) | NOAA NCEP | nwp | 3 (CONUS, AK), 2.5 (HI, PR), 13 (NA); 1.5 km relocatable fire-weather run | North America | 84 h on 00/06/12/18 UTC, 18 h on other hourly cycles; hourly run | `ncep_rrfs_conus` yes (data to 12-25 19Z from the 06Z run; update 21600 s in meta; verified at New York, Los Angeles, Minnesota) | NOMADS `.../com/rrfs/prod/` (200 but empty index body); grib filter page `https://nomads.ncep.noaa.gov/gribfilter.php?ds=rrfs` 200; AWS `noaa-rrfs-pds` exists but only shows `retro_output_final/`, `rrfs_retro_maps/`, `rrfs_a/` (no production prefix found, so assume NOMADS only); file names in SCN 26-48 `rrfs.tCCz.prslev.3km.fFFF.conus.grib2` | US public domain | **must** (replaces NAM; new, young model: expect bias fixes) |
| `rrfs_refs` | REFS ensemble (replaces HREF) | NOAA NCEP | ensemble | 3 | CONUS, AK, HI, PR | 60 h on 00/06/12/18 UTC; 5 RRFS members, plus 2 HRRR members for CONUS/AK; products mean/spread/prob/PMM | not in Open-Meteo (ensemble-api tested `ncep_hrefv3`: invalid) | NOMADS `.../com/refs/prod/` (200, empty body); GRIB2 | public domain | nice (only if native GRIB reading is ever built; heavy) |
| `nbm_conus` | NBM v4.x (National Blend of Models, MOS-like) | NOAA NCEP/MDL | blend (statistical blend + bias correction of many models) | 2.5 | CONUS (also AK, HI, PR, Guam domains upstream) | hourly to 36 h then 3-6 hourly to 264 h (11 days); hourly run | `ncep_nbm_conus` yes (data to 2027-01-02 13Z, 277 hours; 48/48 non-null for temp, dew point, precip, **precipitation_probability**, wind, gusts, cloud; no UV, no pressure); meta ok (run 12Z available 13:20Z). No data for Honolulu | NOMADS `.../com/blend/prod/`; AWS `noaa-nbm-grib2-pds` (listing 200, latest `blend.20261222`) | public domain | **must** (the forecaster's official-forecast baseline, days 1-11; NWS point forecasts are built on it) |
| `gfs` / `gefs` | GFS, GEFS | NOAA | nwp / ensemble | 13 / 25 | global | already in Weatherfur | already in catalogue | `noaa-gfs-bdp-pds`, `noaa-gefs-pds` (both verified listing) | PD | exists; note GEFS upgraded to v12.3.25 on 2026-12-09 (SCN 26-107, read) and a GFS v17 comment request is open (PNS 26-29, read), so check ids/members after it lands |
| `aigfs_global` | AIGFS (NOAA AI global, GraphCast-based) | NOAA | AI | 25 | global | 6-hourly to about 16 days; 6-hourly run | `ncep_aigfs025` yes (non-null temp, precip, pressure; missing humidity, gusts, CAPE, radiation); meta ok (run 06Z, end 01-07) | `s3://noaa-gfs-bdp-pds` AI prefix not checked | PD | skip for now: only 6-hourly and many variables empty. The old `gfs_graphcast025` returns nulls (last run 2026-05-05, verified stale) |
| `nam_conus` | NAM CONUS nest | NOAA | nwp | 3 | CONUS | **retired 2026-11-03** | `ncep_nam_conus` exists but all-null since 2026-11-03 (meta run 11-03, verified) | AWS bucket ends `nam.20261103` | | **skip: retired**. Never add. Do not add HREF/SREF/HiresW/RAP either (RAP also ends with the RRFS move: not confirmed here, `ncep_rap_conus` does not exist in Open-Meteo) |
| `hrrr_smoke` | HRRR-Smoke (near-surface smoke MASSDEN in HRRR files) | NOAA GSL | nwp field | 3 | CONUS | 48 h | not in Open-Meteo (no id; not tested further) | in HRRR GRIB2 on NOMADS/AWS | PD | nice for the West, needs native GRIB, so a separate adapter. Cheaper: NOAA HMS smoke polygons (`https://www.ospo.noaa.gov/products/land/hms.html` page verified 200; data file URLs not checked) |
| `cfsv2` | CFS v2 | NOAA | ensemble, long-range | 100 | global | 9 months, 4 runs/day | not in Open-Meteo (seasonal-api is ECMWF only) | AWS `noaa-cfs-pds` (verified listing, latest `cfs.20261222`); NOMADS | PD | skip as raw model. Use the CPC outlook maps/GIS instead (see below) |
| `cpc_outlooks` | CPC 6-10, 8-14, week 3-4, monthly and seasonal categorical outlooks | NOAA CPC | official long-range outlook | n/a | USA | days 6-10 up to a season; daily to monthly | not in Open-Meteo | HTML `https://www.cpc.ncep.noaa.gov/products/predictions/814day/` 200; GIS file directory `https://www.cpc.ncep.noaa.gov/products/GIS/GIS_DATA/us_tempprcpfcst/` 200 (shapefiles, not opened) | PD | **nice** (one line on the event page: "CPC outlook for those dates: 60 % above normal") |
| `gem_hrdps` | HRDPS Continental (GEM 2.5 km) | ECCC (MSC) | nwp | 2.5 | southern Canada and northern US to about 40 N+ (verified data at Ottawa, Vancouver, Minnesota); a separate HRDPS North domain exists | 48 h; 4 runs/day (00/06/12/18Z); hourly | `cmc_gem_hrdps` yes (aliases `gem_hrdps_continental` also answer; data to 12-24 06Z); meta `cmc_gem_hrdps` ok (run 06Z, update 21600 s). Missing: visibility, probability, UV | Datamart `https://dd.weather.gc.ca/today/model_hrdps/continental/2.5km/{00,06,12,18}/` (200, verified index); GRIB2; GeoMet WMS/OGC | Open Government Licence - Canada | **must** (Canada) |
| `gem_hrdps_west` | HRDPS West experimental (1 km) | ECCC | nwp | 1 | western Canada (verified data at Vancouver and Calgary area; "no data" elsewhere) | 48 h; 2 runs/day | `cmc_gem_hrdps_west` yes (data to 12-24 00Z) | Datamart `model_hrdps/` (not separately checked) | OGL-Canada | nice (Vancouver, Calgary: terrain). It is marked experimental by Open-Meteo, so flag it and have a fallback to `gem_hrdps` |
| `gem_rdps` | RDPS (GEM regional 10 km) | ECCC | nwp | 10 | North America and polar | 84 h (3.5 d); 4 runs/day | `cmc_gem_rdps` yes (alias `gem_regional`; data to 12-25 18Z; no CAPE after day 1) | Datamart `.../today/model_rdps/10km/{00,06}/` (200) | OGL-Canada | **must** (Canada, 2-3.5 days; also the HRDPS fallback) |
| `gem_gdps` | GDPS (GEM global 15 km) | ECCC | nwp | 15 | global | 10 days (240 h); 2 runs/day, 3-hourly | `cmc_gem_gdps` yes (alias `gem_global`; data to 2027-01-01); **meta.json is stale** (run 05-26) although the data are fresh, so the per-hour run label cannot be read from it | Datamart `.../today/model_gdps/15km/` (listing 200; notice March 2026: `model_gem_global/15km` is gone, verified 404) | OGL-Canada | **must** (Canada days 4-10) |
| `gem_geps` | GEPS (global ensemble) | ECCC | ensemble | 50 (ens-api grid 0.5) | global | 16 days at 3-hourly in Open-Meteo (data to 2027-01-07 from the 00Z run); 21 members (verified: 21 series); 2 runs/day | `gem_global_ensemble` yes via `ensemble-api.open-meteo.com`; meta `cmc_gem_geps` ok (run 00Z) | Datamart `.../today/ensemble/geps/grib2/` (200) | OGL-Canada | **must** (Canada ensemble) |
| `gem_reps` | REPS (regional ensemble, 10 km, 20 members) | ECCC | ensemble | 10 | North America | 3.5 d | not in Open-Meteo (tested `gem_regional_ensemble`, `gem_reps`: invalid) | Datamart `.../today/ensemble/reps/10km/grib2/{00,06}/...` (200) | OGL-Canada | nice (only with native GRIB reading) |
| `naefs` | NAEFS (GEFS + GEPS blend, 2 m temperature etc., bias-corrected) | NOAA/ECCC/Mexico | ensemble blend | 100 | North America | 16 days | not in Open-Meteo | Datamart `.../today/ensemble/naefs/xml/` (200) | OGL-Canada | skip (xml products for cities; not a priority) |
| `cansips` | CanSIPS (seasonal) | ECCC | long-range ensemble | 100 | global | 12 months, monthly; 2026 additions: daily max/min tercile products and snow water equivalent (dd_info, read) | not in Open-Meteo | Datamart `model_cansips/`; GeoMet-API collections `weather:cansips:100km:forecast:monthly-products` (listed in `https://api.weather.gc.ca/collections`, 200) | OGL-Canada | nice (Canada season line) |
| `raqdps_fw` | RAQDPS / FireWork (smoke forecast) | ECCC | air quality | 10 | North America | 72 h | not in Open-Meteo | Datamart `model_raqdps/` exists (verified in listing; sub-paths for FireWork not checked); AQHI forecasts via API `aqhi-forecasts-realtime` | OGL-Canada | nice (smoke, one of the main summer risks in Canada) |
| `ecmwf_ifs`, `ecmwf_aifs`, `ecmwf_ens`, `ecmwf_aifs_ens` | in catalogue | | | | | | | | | keep as the global last link; ECMWF is what the forecaster trusts for days 4-10 in both countries |

Notes on id behaviour at Open-Meteo, for the TOML `upstream` and `meta` keys:
- HRRR: `upstream = "ncep_hrrr_conus"`, `meta = "ncep_hrrr_conus"` (there is also `ncep_hrrr_conus_15min`, 15-minute data, meta answered, not needed).
- RRFS: `ncep_rrfs_conus`; NBM: `ncep_nbm_conus`; HRDPS `cmc_gem_hrdps`, `cmc_gem_hrdps_west`; RDPS `cmc_gem_rdps`; GDPS `cmc_gem_gdps`; GEM ensemble `gem_global_ensemble` (ensemble API).
- `models=` also accepts the shorter aliases (`gem_regional`, `gem_global`, `gem_hrdps_continental`, `gfs_hrrr`); use the canonical `ncep_*`/`cmc_*` ids like the existing entries.
- Grid steps and variable gaps (verified, 2 days at a Minnesota point): NBM, HRRR, RRFS have temperature, dew point, apparent temperature, precipitation, wind, gusts, cloud, CAPE, visibility; **none has UV**; **RRFS and HRDPS carry no `precipitation_probability`** (the NBM does natively; HRRR and GDPS return one but it is probably derived by Open-Meteo, not a model field, so do not label it "MOS"); **HRDPS, RDPS, GDPS: no visibility**; `rdps` has CAPE only for 29/48 h. So the chain's `fill` models are needed for UV and probability.
- The static meta.json of `cmc_gem_rdps` and `cmc_gem_gdps` is stale although the data are not (run date 2026-05-26 for both while `/v1/forecast` returns data through 12-25 and 2027-01-01). If the code uses `meta` to label the run, use `cmc_gem_hrdps`, `ncep_*` and `cmc_gem_geps`, which are fresh, and for RDPS/GDPS treat the run as unknown. This should be reported upstream.

## 3. Suggested forecast chains

Points per sub-region; "fill" for what is missing (UV, probability).

| region | chain (best local first, global last) | note |
|---|---|---|
| USA East | `hrrr_conus` (to 18/48 h) -> `rrfs_conus` (to 84 h) -> `nbm_conus` (to 11 d) -> `gfs` -> `ecmwf_ifs`; fill UV/probability from `nbm_conus`/`ecmwf_ifs` | NBM is last among the "local" ones only because it is hourly after 36 h, 3-6 hourly after; its value is the calibration, so some users will prefer it first for days 2-7 |
| USA Midwest/Plains | same as East; surface the SPC outlook category on top; add `gefs`/`ecmwf_ens` for the rain/snow-probability row | convection timing: show the spread |
| USA West | `hrrr_conus` -> `rrfs_conus` -> `nbm_conus` -> `gfs` -> `ecmwf_ifs` | Alaska/Hawaii: only `gfs`/`ecmwf_ifs` (no HRRR/NBM in Open-Meteo) |
| Canada (south of 60 N) | `gem_hrdps` (48 h) -> `gem_rdps` (84 h) -> `gem_gdps` (10 d) -> `ecmwf_ifs`; BC/Alberta: put `gem_hrdps_west` ahead with `gem_hrdps` as fallback; cross-border (Vancouver, Toronto) points can also use `hrrr_conus` | the page must say HRDPS has no UV/probability |
| Canada North (above 60 N), Atlantic coast | `gem_rdps` -> `gem_gdps` -> `ecmwf_ifs` | HRDPS Continental stops at about the 60th-parallel region, the HRDPS North domain is separate and not in Open-Meteo (not verified there) |

## 4. Official warnings

| service | feed | format | coverage | key / registration | licence | update | language | verified |
|---|---|---|---|---|---|---|---|---|
| NWS (USA) | `https://api.weather.gov/alerts/active?point=40.7,-74` (also `?area=NY`, `?zone=`, `?status=actual&message_type=alert`) | GeoJSON (`application/geo+json`) with properties `event`, `severity`, `certainty`, `urgency`, `onset`, `ends`, `expires`, `headline`, `description`, `instruction`, `areaDesc`, `geocode`, `affectedZones`, `eventCode`; geometry is null for zone-based alerts, so query by `point` | all 50 states and territories, by point/zone/county/state | no key; a descriptive User-Agent is required | US public domain | cache header `max-age=5`; alerts are pushed by offices within seconds to minutes | English (Spanish via other products) | 200; `?point=` returned 1 alert with null geometry; `https://api.weather.gov/openapi.json` 200 (version 3.15.0) |
| NWS (USA) | `https://api.weather.gov/alerts/active.atom?area=NY` | Atom with CAP namespace `urn:oasis:names:tc:emergency:cap:1.2`, 34 kB for one state | per state/area | none | same | same | English | 200 `application/atom+xml` |
| SPC convective outlook | `https://www.spc.noaa.gov/products/outlook/day1otlk_cat.nolyr.geojson` (also `day2`, `day3`, `day4-8`; `_torn`, `_hail`, `_wind` layers; `.lyr.geojson` has layer info) | GeoJSON polygons, categories TSTM, MRGL, SLGT, ENH, MDT, HIGH | CONUS | none | PD | several times a day | English | 200, 6 kB; `https://www.spc.noaa.gov/products/spcrss.xml` RSS 200 |
| NHC (tropical cyclones) | `https://www.nhc.noaa.gov/CurrentStorms.json` (`{"activeStorms": []}` today), `index-at.xml`, `index-ep.xml`, `gis-at.xml` (RSS), GIS data page `https://www.nhc.noaa.gov/gis/` (KMZ, shapefile) | JSON / RSS / KMZ / shapefile | Atlantic and East Pacific; Central Pacific via CPHC | none | PD | advisories every 6 h, intermediate every 3 h | English (some Spanish) | 200 on the four; no active storm in December so no storm object was seen |
| NWS WPC HeatRisk | page `https://www.wpc.ncep.noaa.gov/heatrisk/` | web map; data service not located | CONUS | none | PD | daily | English | page 200; data endpoint not found, so unconfirmed |
| NOAA OSPO HMS smoke | page `https://www.ospo.noaa.gov/products/land/hms.html` | polygon files (shapefile/KML; URL not checked) | North America | none | PD | daily | English | page 200 only |
| ECCC (Canada) | Datamart CAP: `https://dd.weather.gc.ca/today/alerts/cap/YYYYMMDD/<office>/<hour>/*.cap` (offices CWHX, CWNT, CWTO, CWUL, CWVR, CWWG, CYQX) | CAP 1.2 XML (Canadian profile CAP-CP 0.4, sample `T_WSCN12_C_CWTO_..._0829431784.cap`), English and French blocks | all of Canada | none | Open Government Licence - Canada | new file per issuance; directory keeps ~30 days | English and French | 200; sample alert read: `sender cap-pac@canada.ca`, scope Public, status Actual. The old path `https://dd.weather.gc.ca/alerts/cap/` is 404: use `/today/` |
| ECCC (Canada) | OGC API: `https://api.weather.gc.ca/collections/weather-alerts/items?f=json&limit=1` | GeoJSON; properties `alert_code`, `alert_type` (warning/watch/advisory/statement), `alert_name_en/fr`, `alert_short_name_en/fr`, `publication_datetime`, `expiration_datetime`, `validity_datetime`, `event_end_datetime`, `alert_text_en/fr`, `risk_colour_en`; polygon geometry per forecast region; 429 items at the time (bbox -145 37 -48 88) | all of Canada | none | OGL-Canada | near real time | en + fr in one record | 200, 2.5 kB. Spatial filtering by `bbox` or `intersects` is standard OGC API but I did not test it. This is the simplest source for "which alert covers this point?" |
| ECCC / Alert Ready | NAAD (Pelmorex): TCP stream `streaming1.naad-adna.pelmorex.com` and `streaming2...`, RSS `rss.alertready.ca` (`rss.naad-adna.pelmorex.com` is being retired, said to be in late September 2026), `cap.alertready.ca` for fetches (read) | CAP-CP | all Canadian alerts, including the provinces' own issuers, plus Alert Ready broadcast-intrusive ones | none for public RSS | see Alert Ready terms | immediate | en + fr | `rss.alertready.ca` answered 200; stream not tried; third-party reports (read) that the RSS misses some alerts. Datamart ECCC CAP covers only ECCC's own weather alerts, NAAD covers also provinces' tsunami/AMBER etc. A con needs the weather ones only, so ECCC Datamart/API is enough |
| ECCC hurricanes | API collections `hurricanes-cyclone-realtime`, `hurricanes-track-realtime`, `hurricanes-error_cone-realtime`, `hurricanes-wind_radii-realtime` | GeoJSON | Canadian Hurricane Centre areas | none | OGL-Canada | per advisory | en/fr | collections listed in the 200 catalogue; items not opened |
| ECCC air quality | `aqhi-forecasts-realtime`, `aqhi-observations-realtime` | GeoJSON | Canadian stations | none | OGL-Canada | hourly/daily | en/fr | listed; not opened |

Alert-text rules: the NWS `event` is a closed list (Tornado Warning, Heat
Advisory, Excessive Heat Warning, Severe Thunderstorm Warning, Red Flag
Warning, Dense Smoke Advisory, Air Quality Alert...); Weatherfur's `TYPES`
mapping in `app/dwd/warnings.py` (thunderstorm, wind, rain, snow, heat...)
will need a second table by `event` string. ECCC uses `alert_type` plus
`alert_name_en` ("tornado warning", "heat warning", "special air quality
statement"). Colours: ECCC `risk_colour_en` (yellow/orange/red) matches DWD's
levels better than NWS's four-level severity.

## 5. Keeping up (maintenance)

| operator | what | URL | machine-readable? |
|---|---|---|---|
| NWS | Service Change Notices (SCN), Technical Implementation Notices, Public Information Statements (PNS) with comment windows | `https://www.weather.gov/notification/` (verified 200; no RSS/Atom feed link on the page); notices are also posted as PNS text products via `https://api.weather.gov/products/types` (types list verified 200; a script could poll the PNS product of office WSH, not tried) and `https://forecast.weather.gov/product.php?site=NWS&product=PNS&issuedby=WSH` (seen in search) | page is scrapeable HTML; PDFs at `https://www.weather.gov/media/notification/pdf_2026/scn26-048_...pdf` (text can be read with pdftotext) |
| NWS | e-mail list for all SCN/PNS | mailto subscribe address `nws.hq.afs.notify@noaa.gov` (from the notification page) | e-mail only |
| NCEP Central Operations (NCO) | model change history, product status, implementation notices | `https://www.nco.ncep.noaa.gov/pmb/changes/` (200, 217 kB table), `https://www.nco.ncep.noaa.gov/pmb/nwprod/prodstat/` (200), product pages `.../pmb/products/rrfs/`, `.../products/blend/`, `.../products/nam/` (all 200); dataflow contact `ncep.pmb.dataflow@noaa.gov` | scrapeable HTML |
| NWS API | `api.weather.gov` community: discussions and FAQ | `https://github.com/weather-gov/api/discussions` (200), `https://weather-gov.github.io/api/` (200); API version is in `openapi.json` (`info.version` 3.15.0 today): poll it and alert on a major change | JSON, pollable |
| NWS | planned alerting changes (PNS 26-62: proposal to make CAP the primary alert format and possibly drop VTEC; comments closed 2026-11-20, read) | `https://www.weather.gov/infoservicechanges/` (200) | HTML |
| NOAA data | HRRR NOMADS product change effective 2027-01-26 (SCN 26-113 updated 2026-12-21, read), GEFS 12.3.25 (SCN 26-107, 2026-12-09), GFS v17 (PNS 26-29, comments) | notification page above | HTML |
| NOAA AWS buckets | new/removed prefixes (`blend.`, `hrrr.`, `gfs.`, `gefs.`, `cfs.` all list daily dates; NAM stopped 2026-11-03) | `https://<bucket>.s3.amazonaws.com/?list-type=2&delimiter=/&prefix=...` verified for the buckets in section 2 | pollable XML, a cheap freshness check ("is today's prefix there?") |
| ECCC (MSC) | Datamart announcement list `dd_info` (all path and format changes: HRDPS WEonG rename 2026-10-27, SCRIBE matrices withdrawn Nov 2027, citypage XML update 2026-12-08, CAP-XML changes in fall 2026, GDPS path March 2026) | archive `https://comm.collab.science.gc.ca/mailman3/hyperkitty/list/dd_info@comm.collab.science.gc.ca/` (200; the `/feed/` path I guessed is 404, so no confirmed RSS), months under `.../2026/10/`, `.../2026/11/` | archive is scrapeable; subscribing is e-mail through the mailman3 page |
| ECCC | open-data documentation and GitHub | `https://eccc-msc.github.io/open-data/` (200), `https://github.com/ECCC-MSC/open-data` (200; the Releases API `https://api.github.com/repos/ECCC-MSC/open-data/releases` answered 200 JSON but I did not read it) | pollable JSON |
| ECCC | CAP service notices | the `<note>` field of every CAP file carries the current service notice (October 2026 text: coastal flooding alerts for Northern Ontario/Quebec, time-zone updates, event-value changes, new previous-risk-colour parameter, NAADS certificate update). A script can alert on a changed `note` string | yes, XML |
| Open-Meteo | model additions/retirements | `https://open-meteo.com/en/docs/model-updates` (200), `https://github.com/open-meteo/open-meteo/releases.atom` (200 Atom), `https://status.open-meteo.com/` (200), `CHANGELOG.md` in the repo (200) | Atom pollable |
| Open-Meteo | per-model freshness | `https://api.open-meteo.com/data/<meta>/static/meta.json` fields `last_run_initialisation_time`, `last_run_availability_time`, `data_end_time` (a stale `data_end_time` caught NAM, GraphCast, and the RDPS/GDPS meta mismatch today) | JSON; use as a daily health check |

## 6. Top 3 for Weatherfur

1. **`ncep_hrrr_conus` + `ncep_rrfs_conus` + `ncep_nbm_conus` as TOML entries
   (three `openmeteo` family entries, no code).** Most events in this region
   are in the CONUS; HRRR (hourly 3 km) is what a forecaster reads for 0-18 h,
   RRFS replaced the NAM family on 2026-11-03 and goes to 84 h, and the NBM is
   the calibrated "official" 11-day blend with its own rain probability. All
   three answered with data. Add a `retired` note on the retired NAM idea so
   nobody re-adds `ncep_nam_conus`.
2. **Canadian chain: `cmc_gem_hrdps`, `cmc_gem_rdps`, `cmc_gem_gdps`,
   `gem_global_ensemble`** (+ experimental `cmc_gem_hrdps_west` for BC and
   Alberta), also TOML only. Fix the stale `meta` ids for RDPS/GDPS (use none,
   or the run label from another source) so the page does not show a run date
   of May. This also makes the HRRR-less northern strip usable.
3. **Official warnings for the two countries: NWS `api.weather.gov/alerts/active?point=lat,lon`
   and ECCC `api.weather.gc.ca/collections/weather-alerts/items`** (both JSON,
   no key, both answer now), plus SPC outlook GeoJSON for convective risk and
   NHC `CurrentStorms.json` for tropical storms. New module beside
   `app/dwd/warnings.py`, with an `event`/`alert_type` -> kind mapping.
   Maintenance: poll the NWS notification page, `dd_info`, the Open-Meteo
   releases Atom and the `meta.json` freshness once a day, and the RRFS-era
   changes (HRRR NOMADS products 2027-01-26) are the first thing to watch.

## 7. Limits of this research and one slip

- I fetched `https://geo.weather.gc.ca/geomet?service=WMS&version=1.3.0&request=GetCapabilities`
  once to test that it answers and it returned 39.7 MB. That broke the
  "small requests only" rule; I did not repeat it. For capabilities use
  per-layer or the OGC API at `api.weather.gc.ca` instead. No model file was
  downloaded.
- NOMADS directory indexes (`.../hrrr/prod/` etc.) returned HTTP 200 with an
  empty body to my client; the grib-filter pages and AWS buckets are the ones
  I could actually read.
- Not verified: NWS alert `bbox`/rate limit details, ECCC API `bbox` filter,
  NAAD stream, HRRR-Smoke and HMS data URLs, WPC HeatRisk data, RAQDPS/FireWork
  sub-paths, HRDPS North, whether RRFS on AWS exists in production, the exact
  SCN 26-113 and 26-47 texts (only the notification page index and SCN 26-48
  PDF were read; 26-47 and 26-113 are cited from the index and search).
- Dates: all "verified" statements are from 2026-12-22 between about 12:00 and
  14:00 UTC. A User-Agent of the form "Mozilla/5.0 (compatible; research-bot)"
  was used, no personal details.
