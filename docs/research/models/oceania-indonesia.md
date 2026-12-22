# Oceania and Indonesia: models and official warnings (research, 2026-12-22)

Scope: Australia (focus Melbourne/Victoria; also Sydney, Brisbane, Perth), New
Zealand, Pacific islands (brief), Indonesia. Written from the point of view of a
forecaster who has worked with BoM and BMKG. Research only; no code was changed.

How to read "verified": I made the request on 2026-12-22 (about 13:30-14:30 UTC)
and saw the HTTP status and content. "Read" means I only read it in a web page
or search result.

## 0. Findings that change the plan

1. **BoM ACCESS-G is dead on Open-Meteo, but the API does not say so.**
   `models=bom_access_global` and `bom_access_global_ensemble` answer HTTP 200
   with every value `null`. Their `meta.json` says the last run was initialised
   2025-06-26 18:00 UTC (verified). Open-Meteo's own page and GitHub issue
   #1416 say BoM stopped publishing open data; as of June 2026 BoM told users it
   upgraded ACCESS to APS4 and the open feed was not restored, and Open-Meteo
   said it uses ECMWF IFS HRES for Australia (read). Weatherfur must therefore
   treat "all hourly values null" as "model unavailable", not only HTTP errors.
   Do not put a `bom_access_*` model in a chain.
2. **All BoM numerical grids are paid.** ACCESS-G/GE/C/CE/S and the ADFD grids
   are sold to Registered Users (AUD, annual). There is no open ACCESS feed
   (the NCI distribution is gone, the anonymous FTP `nwp/` and `adfd/`
   directories are empty, verified).
3. **BoM free products may not be republished.** The anonymous FTP and the
   public web feeds are "not for commercial use" and, under BoM's copyright
   notice, "you must not supply it to any other person"; "users intending to
   publish Bureau data should do so as Registered Users" (read on the BoM FTP
   and copyright pages, 2026-12-22). A public Weatherfur page that shows BoM
   warnings is publishing. A Warnings bundle with CAP costs AUD 358/year plus
   registration fees (see section 4). Ask BoM (webreg@bom.gov.au) before using
   BoM warnings in production.
4. **BoM's unofficial app API is blocked.** `api.weather.bom.gov.au/v1/...`
   answers HTTP 403 (Akamai) to my requests (verified); projects report it
   failing since 2026-12-09 (read). A replacement `api.bom.gov.au/apikey/v1`
   exists but is undocumented; my guessed paths gave 404 "No Mapping Rule
   matched" (verified). Do not build on either.
5. **BMKG is moving its endpoints right now.** `api.bmkg.go.id/publik/prakiraan-cuaca?adm4=...`
   answered 200 in my first two requests and 301 in all later ones, redirecting
   to `https://www.bmkg.go.id/publik/cuaca/{adm4}` (verified, 200 JSON).
   `data.bmkg.go.id/` and its `DataMKG/TEWS/*.json` now 301 to `www.bmkg.go.id/...`.
   Use the new URLs and follow redirects.
6. **Open-Meteo pollen is Europe only.** `grass_pollen` for Melbourne returns
   all `null` (verified). That is the same cause as the owner's "outside the
   pollen domain" message; for Australia, thunderstorm asthma needs a different
   source (section 4).
7. **Live case today.** A Victorian severe heatwave warning (max 38-42 C on
   Tue 22 Dec) ends with a south-westerly change on 23 Dec: BoM's Melbourne
   forecast says max 23 C, 15-40 mm rain, thunderstorm chance, "morning cool
   change, becoming windy", UV 11-12 Extreme on the 23rd (all verified in
   BoM's own XML). This is the typical Melbourne event pattern and a good test
   case.

## 1. The forecaster's view

### Australia, Melbourne and Victoria

Melbourne's summer weather is a sequence of hot northerly days ended by a
south-westerly **cool change** (a trough or front crossing the state). The
temperature drops 10-20 C in under an hour, gusts jump to 60-90 km/h, and
thunderstorms, hail and dust ride on the change. The timing is the whole
forecast: global models (12-25 km) get the day right but the hour wrong by 3-6
h; the ACCESS-C 1.5 km "VicTas" domain and BoM's own forecaster-edited ADFD
grid (3 km in Victoria) are what Melbourne forecasters trust for the change
timing. The Port Phillip Bay sea breeze, the Dandenongs and the Otways add
local detail; models smear them. In the cool season the same models struggle
with showers off Bass Strait.

What matters for an outdoor/indoor fursuit event, in order: **heat** (40 C plus,
high UV 11-12; costumes make 35 C dangerous: the score must use apparent
temperature), **cool change timing and wind**, **thunderstorms** (hail, lightning),
**bushfire weather** (Fire Danger Ratings under the Australian Fire Danger
Rating System, AFDRS: Moderate, High, Extreme, Catastrophic; Total Fire Ban days;
grass fires near the city are common, one burned near Dereel today), **smoke**
(PM2.5 from bushfires and planned burns), and **epidemic thunderstorm asthma**
(Victoria's season is 1 Oct to 31 Dec: grass pollen plus a thunderstorm outflow;
the Department of Health publishes a 3-day Low/Moderate/High risk forecast per
weather district, read; I found no machine-readable feed).

Go-to sources of a Victorian forecaster: ECMWF (ENS for risk, AIFS as a check),
ACCESS-C VicTas for convection and change timing, ACCESS-GE for probabilities,
ADFD/Meteye for the public forecast, radar and lightning for nowcasting,
BoM's text district forecast for the official wording and fire danger.

### Australia, other cities

* **Sydney** (NSW): east-coast lows, southerly busters (a southerly change like
  Melbourne's but at night), severe thunderstorms and hail on the Blue Mountains
  side, heat with westerlies. ACCESS-C Sydney.
* **Brisbane** (SE Queensland): humid heat, severe afternoon storms with hail
  (Nov-Mar), tropical cyclone remnants in Feb-Mar. ACCESS-C Brisbane. Humidity
  and wet-bulb matter more than the dry temperature.
* **Perth** (WA): dry heat with easterlies, the afternoon sea breeze ("Fremantle
  Doctor") cuts the temperature by 8-10 C, bushfire weather in the Swan
  region (the live feed today has an Extreme Fire Weather Warning for Swan
  Inland North). ACCESS-C Perth.
* **Darwin/north**: a wet season Nov-Apr, monsoon, tropical cyclones (BoM's
  TCWC Darwin/Brisbane/Perth). Only relevant if a con is held there.

### New Zealand

Mid-latitude westerlies hit the Southern Alps: heavy rain on the West Coast,
a foehn (nor'wester) in Canterbury, and funnelled gusts at Wellington. Weather
changes within hours and a model at 12-25 km mostly misses the terrain. The
local high-resolution models are NIWA's (now Earth Sciences New Zealand since
2025-07-01): NZLAM 4.4 km, NZCSM 1.5 km (48 h, four runs a day), NZENS 4.5 km
ensemble (18 members, 120 h), and MetService's own WRF at 4 km (read from
MetService's data page). None of these is open data (section 2). Forecasters
use MetService's text and point forecasts and ECMWF. What matters for an event:
wind, rain, a cold southerly in summer, high UV (NZ has very high UV from clean
air), and in North Island summer, thunderstorms and ex-tropical cyclones.

### Pacific islands (brief)

Tropical: trade winds, heavy showers, the South Pacific cyclone season (Nov-Apr)
and heat/humidity. The reference is RSMC Nadi (Fiji Meteorological Service),
which issues Tropical Disturbance Advisories and Tropical Cyclone advisories in
text; the national services of Vanuatu and Solomon Islands publish CAP feeds
that are live; most other island CAP feeds in the WMO collection are stale
(section 4). No regional open model exists. Use ECMWF/GFS and show the RSMC
text for cyclones. Priority: low (a con in the Pacific is unlikely).

### Indonesia

Equatorial: the temperature barely changes (about 24-33 C), the whole question
is **rain and thunderstorms**. Convection is strongly diurnal (afternoon over
land, night/early morning over coast and sea) and organised by the monsoon,
the Madden-Julian Oscillation and equatorial waves. Rainy season is roughly
Nov-Mar over Java (west monsoon). Jakarta floods follow multi-day wet spells
and La Nina, and sea-level rise plus tides; heavy short-duration rain
(50-150 mm in a few hours) is the hazard. Humidity is 70-90%, so costume heat
stress comes from humidity, not from dry temperature. Haze from peat and forest
fires affects Sumatra and Kalimantan (and Singapore, Malaysia) in dry years,
typically Aug-Oct.

Global models (ECMWF, GFS, ICON) have no skill at the hour and place of a
single tropical storm; they give the day's risk. BMKG forecasters use InaNWP
(WRF at 9 km and 3 km, runs twice a day, read), satellite (Himawari), radar,
lightning, and a **nowcasting** system that issues storm alerts by district a
few hours ahead. That nowcast CAP is the most valuable free source: it is
the warning a Jakarta forecaster would send.

## 2. Models

Priority: **must** = a forecaster there would expect it and it is available;
**nice** = adds value; **skip** = do not add (with the reason).

| Suggested id | Name | Operator | Kind | Grid | Domain | Horizon / update | Open-Meteo id (verified) | Official endpoint | Licence | Priority |
|---|---|---|---|---|---|---|---|---|---|---|
| `ecmwf_ifs`, `ecmwf_aifs`, `ecmwf_ens` | ECMWF IFS / AIFS / ENS (already in models.toml) | ECMWF | nwp / ai / ensemble | 9 / 25 km | global | 15 d / 6-12 h | yes: `ecmwf_ifs` (361 non-null hours at Melbourne), `ecmwf_ifs025`, `ecmwf_aifs025_single` (367 h); ensemble API `ecmwf_ifs025` 51 members, 240 h | ECMWF open data (not checked here) | CC BY 4.0 (ECMWF open data) | **must**, the first model of every chain in Oceania |
| `gfs`, `gefs` | NOAA GFS / GEFS (already) | NOAA | nwp / ensemble | 13 / 25 km | global | 16 d | yes: `gfs_global` 384 h; `gfs025` ensemble 31 members, 240 h | NOAA | public domain | must (already there) |
| `gem_global`, `gem_global_ensemble` | Canadian GDPS / GEPS | ECCC | nwp / ensemble | 15 km | global | 10 d, 21 members | yes: `gem_global` 241 h (verified Melbourne); ensemble API `gem_global` 21 members, 240 h | ECCC MSC datamart (not checked here) | Open Government Licence Canada (read) | nice: a third independent view where no regional model is free. The Canada researcher may add it too: do not duplicate |
| `jma_gsm` | JMA GSM | JMA | nwp | about 55 km | global | 11 d | yes: `jma_gsm` 265 h (verified Melbourne) | JMA (not checked here) | JMA terms (check) | nice (low): coarse, but independent and good over the tropics/western Pacific. Coordinate with the Japan region |
| `ukmo_global` | Met Office Global 10 km (already) | Met Office | nwp | 10 km | global | 7 d | yes (169 h at Melbourne) | AWS open data | CC BY-SA 4.0 | already there |
| `icon_global` | DWD ICON global (already) | DWD | nwp | 13 km | global | 7.5 d | yes (181 h at Melbourne) | DWD open data | DWD terms | already there |
| `cma_grapes_global` | CMA GRAPES Global | CMA | nwp | about 12-25 km | global | 5 d here | yes (127 h at Melbourne) | not checked | not checked | skip: short and no gain over the above; the China researcher may take it |
| `bom_access_g` | BoM ACCESS-G (APS4) | BoM | nwp | 12 km mid-lat, 17 km tropics | global | 240 h hourly, 4 runs/day (00/06/12/18Z) | **id exists, but dead**: `bom_access_global`, all null, last run 2025-06-26 | Registered User FTP: grid files GRIB2/NetCDF4, "Surface only" AUD 6,019 a year, full bundle AUD 16,047 (BoM catalogue, read) | BoM data licence (paid, no open data) | **skip** until BoM reopens it. Optional: a TOML entry with `retired = "2025-06-26"` so old chains show a clear notice |
| `bom_access_ge` | BoM ACCESS-GE | BoM | ensemble | 33 km | global | 10 d (3-hourly to 5 d, 6-hourly after), 4 runs/day | **id exists, dead**: `bom_access_global_ensemble` (returns 18 member columns, all null) | Registered User: Australian domain AUD 6,019 (catalogue, read) | paid | **skip** (same reason) |
| `bom_access_c` | BoM ACCESS-C city domains (APS4) | BoM | nwp (convection-allowing) | 1.5 km | Sydney, Victoria+Tasmania ("VicTas", includes Melbourne), Brisbane/SE Qld, Perth, Adelaide, Darwin, North Qld; bbox per domain not verified | 36 h (42 h on 18Z), hourly, 4 runs/day | no | Registered User: surface only AUD 6,019, all fields AUD 16,047, GRIB2/NetCDF4 (product IDBY0023 family; catalogue read) | paid | **nice, blocked by cost and licence**: this is the model a Melbourne forecaster trusts for the cool change; worth a request to BoM only if the project gets a BoM licence anyway |
| `bom_access_ce` | BoM ACCESS-CE city ensemble | BoM | ensemble | 2 km | same as ACCESS-C | about 36 h | no | Listed on BoM's NWP page; no price line found in the public catalogue | not clear | skip |
| `bom_access_s` | BoM ACCESS-S (seasonal / multi-week) | BoM | ensemble | 5 km Australia (calibrated), 60 km global | Australia / global | daily to 210 d (seasonal) and 42 d (multi-week), one run/day | no | Registered User: AUD 6,019 (Australia 5 km) / AUD 16,047 (global) (catalogue, read) | paid | skip. Substitute: ECMWF extended range / SEAS5, which Weatherfur already has (`app/longrange`). Open-Meteo's seasonal API (`seasonal-api.open-meteo.com/v1/seasonal`) answers for Melbourne (verified, member columns) |
| `bom_adfd` | BoM ADFD gridded official forecast (forecaster-edited, "MOS-like" product) | BoM | post-processed grid | 3 km Vic/Tas, 6 km elsewhere | Australia by state | hourly/3-hourly/daily to 7 d, 4 runs/day | no | Registered User: state bundle AUD 4,239 (GRIB2/NetCDF3); hourly point CSV AUD 1,098 (catalogue, read) | paid | nice; see the free equivalent next row |
| `bom_forecast_xml` | BoM official city/town/district forecast (the text and numbers on the BoM site) | BoM | official forecast, per place | per forecast area | Australia | 7 d, daily (min/max, precis text, chance of rain, rain range) and issued about four times a day | no | **free**: `https://reg.bom.gov.au/fwo/IDV10753.xml` (Victoria towns, 417 KB, HTTP 200, `VIC_PT042` = Melbourne), `IDV10752.xml` (districts, includes `fire_danger` rating text and `uv_alert`), same on `ftp://ftp.bom.gov.au/anon/gen/fwo/`; state IDs `IDN`, `IDQ`, `IDW`, `IDS`, `IDT`, `IDD` (verified). XML schema in product.xsd v1.7 | BoM Copyright Notice: **personal or in-organisation use, no supply to other persons, no commercial use**. Publication needs a Registered User Text Forecasts bundle (AUD 358 a year, IDBZ0009, read) | **must (if licensed)**: it is what Australians see; show it next to the model chain, plus its fire danger rating and UV text. Needs a new adapter (like MOSMIX), not TOML |
| `bom_ocf` | BoM OCF (Operational Consensus Forecast, a MOS-like blend) | BoM | MOS | point | Australia | hourly to 72 h, every 6 h | no | Registered User AUD 1,098 | paid | skip |
| `nzcsm` | NZCSM | NIWA / Earth Sciences NZ | nwp (convection-allowing) | 1.5 km | New Zealand (rotated 1350x1200 grid; bbox not verified) | 48 h, 4 runs/day | no | NIWA says it can deliver "by API" after a request form; no open endpoint (read) | commercial | skip (no open access) |
| `nzlam`, `nzens` | NZLAM 4.4 km, NZENS | NIWA / Earth Sciences NZ | nwp, ensemble | 4.4 / 4.5 km | New Zealand | NZENS 18 members, 120 h | no | as above | commercial | skip |
| `metservice_wrf` | MetService WRF 4 km and Point Forecast API | MetService | nwp, point forecast | 4 km | New Zealand | not stated | no | developer.metservice.com; **key required**; Point Forecast API is "Classic", XML, "maintenance mode"; new platform in beta (read; `api.metservice.com` answers 403 "Missing Authentication Token", verified) | commercial, pricing on data.metservice.com | skip for now; ask MetService if an open tier exists |
| `bmkg_village` | BMKG village/kelurahan forecast (based on InaNWP WRF, basis not stated on the page) | BMKG | official forecast, per village | per adm4 area (every village in Indonesia) | Indonesia | 3 days, 3-hourly, updated twice a day | no | **`https://www.bmkg.go.id/publik/cuaca/{adm4}`** (e.g. `31.71.03.1001` Kemayoran, Jakarta): HTTP 200 JSON, 3 days = 24 steps (verified). Fields: `t` C, `hu` %, `ws` km/h, `wd`, `tcc` %, `vs`, `weather` code (with `weather_desc_en`), `utc_datetime`, `analysis_date`. Old URL `api.bmkg.go.id/publik/prakiraan-cuaca?adm4=` redirects here | BMKG terms: attribute **"Sumber: BMKG"**, use the BMKG logo as required, give a link; limit **60 requests per minute per IP**; automatic access only through the open-data page/API; commercial use needs written permission (read on `www.bmkg.go.id/ketentuan-penggunaan` and `/data/prakiraan-cuaca`) | **must** for Indonesia: the only official free forecast; needs an adm4 code per venue (Kemendagri code list) and a new adapter |
| `bmkg_inanwp` | BMKG InaNWP (WRF 9 km and 3 km), InaCAWO coupled model | BMKG | nwp | 9 / 3 km | Indonesia | 3 d, 2 runs/day (read) | no | no public grids found | n/a | skip |

Notes on the Open-Meteo checks. Every `models=` test above used
`latitude=-37.81&longitude=144.96&hourly=temperature_2m&forecast_days=16` on
2026-12-22 and counted non-null hours. The `bom_access_global` and
`bom_access_global_ensemble` `meta.json` files answer 200
(`https://api.open-meteo.com/data/<id>/static/meta.json`) with
`last_run_initialisation_time` 1750960800 (2025-06-26 18:00 UTC) and
`data_end_time` 1751266800 and 1751857200 respectively. A simple health
rule that catches this class of failure: if `now - last_run_initialisation_time`
is more than three times `update_interval_seconds`, mark the model stale. I
did not find any other Oceania-specific model on Open-Meteo. Its "Model Updates"
page lists DWD, NOAA, Meteo-France, ECMWF, UK Met Office, JMA, MeteoSwiss, MET
Norway, GEM, CMA, KNMI, DMI, ItaliaMeteo, GeoSphere Austria and CHMI; BoM is no
longer in the list.

Open-Meteo also serves CAMS **air quality** for Melbourne
(`air-quality-api.open-meteo.com`, `pm2_5` and `aerosol_optical_depth` returned
numbers, verified): useful for a smoke-risk hint, not for station-grade values.

## 3. Suggested forecast chains

Weatherfur's rule: best local first, global last. Today there is no usable
local model for any of these regions, so the chains are global models ordered
by skill, and the official forecast is shown as a comparison where licensed.

| Region | Chain (first = preferred) | Notes |
|---|---|---|
| Melbourne / Victoria, and Australia in general | `ecmwf_ifs` -> `ecmwf_aifs` -> `gfs` -> `ukmo_global` -> `icon_global` ; optional comparison `bom_forecast_xml` (licensed) ; ensemble view `ecmwf_ens` + `gefs` (+ `gem_global_ensemble`) | Never `bom_access_*`. For the cool change, show the range of the ensemble, and say in plain words that the timing is uncertain by hours. The fire danger text (`fire_danger` in `IDV10752.xml`) is a good card even without a model |
| Sydney, Brisbane, Perth | same | ACCESS-C would be the local model, not available |
| New Zealand | `ecmwf_ifs` -> `ecmwf_aifs` -> `ukmo_global` -> `gfs` -> `icon_global` | The Met Office global model is the parent of NZLAM/NZCSM, so it is a reasonable second |
| Pacific islands | `ecmwf_ifs` -> `gfs` -> `ecmwf_aifs` | Add the RSMC Nadi cyclone text when a system is active |
| Indonesia | `bmkg_village` (when built, 3 days, per village) -> `ecmwf_ifs` -> `gfs` -> `ecmwf_aifs` -> `icon_global` | Add the BMKG nowcast CAP to every Indonesian event. Treat any model hour of rain as "risk of an afternoon storm", not a time |

## 4. Official warnings

All URLs were requested on 2026-12-22.

| Country | Source | URL | Format | Coverage | Key / registration | Licence | Update | Language | Checked |
|---|---|---|---|---|---|---|---|---|---|
| Australia | BoM warnings as **CAP 1.2** (profile CAP-AU:1.0) on the anonymous FTP | `ftp://ftp.bom.gov.au/anon/gen/fwo/ID<state letter><number>.cap.xml`. 24 CAP files were present at the time, e.g. `IDV21013` (Victoria heatwave, an active Severe Heatwave warning with a cancellation block), `IDV20600` (Victoria wind), `IDV29000` (sheep grazier), `IDN21033` and `IDQ21033` (severe thunderstorm), `IDW30100` (Extreme Fire Weather, Swan Inland North), `IDT21013` (Tasmania heatwave) | CAP XML; also `.amoc.xml`, `.xml`, `.txt`, `.pdf` per product | All states. The area is **not a polygon**: the CAP has `geocode AMOC-AreaCode` such as `VIC_PW005`. These are the forecast-district codes (`aac`) that also appear in the forecast XML (Melbourne `VIC_PT042` has parent `VIC_PW007`), so a point maps to a district through the forecast XML, not through a polygon | none for anonymous FTP | **Not for commercial use, no supply to other persons**; publishing needs a Registered User licence: "Warnings Australia Bundle" IDBZ0011 (includes cap.xml, GML, shapefile) AUD 358 a year, state bundle also AUD 358 (read); Registered User FTP AUD 1,282 a year, set-up AUD 1,335 (catalogue, read; the page still has an old "2015/16" fee block next to a "2026/27" heading, so confirm with BoM) | event driven, 5-10 min | English (en-AU) | FTP directory listing and 3 CAP files fetched OK. A product file is only present while a warning is current ("delete time"); a missing file is normal. Note: IDV severe thunderstorm and fire weather IDs for Victoria were not present today, so I could not confirm their numbers. Use `IDN21033` and `IDW30100` as patterns, or list the directory and match `<event>` |
| Australia | BoM state RSS summary | `https://www.bom.gov.au/fwo/IDZ00059.warnings_vic.xml` (Victoria); others `IDZ00054` NSW, `55` NT, `56` Qld, `57` SA, `58` Tas, `60` WA, `85` ACT; also `_land_` and `_marine_` variants (full list at `https://www.bom.gov.au/rss/`) | RSS 2.0, ttl 10 min | whole state, title + link to the HTML page only (no text, no area) | none | same BoM terms | 10 min | English | HTTP 200 (Victoria feed had 3 items: marine wind, heatwave, sheep). Good as a "something is active" trigger only |
| Australia | **VicEmergency** (Emergency Management Victoria) | `https://emergency.vic.gov.au/public/osom-geojson.json` (HTTP 200, 51 KB) and `https://emergency.vic.gov.au/public/events-geojson.json` (HTTP 200, 78 KB; the map's own feed, 46 features today) ; fallback `https://data.emergency.vic.gov.au/Show?pageId=getIncidentJSON` (HTTP 200, reduced data) | GeoJSON with CAP fields (`cap.event`, `urgency`, `severity`, `certainty`, `senderName`), point + polygon geometry | Victoria: Emergency Warning / Watch and Act / Advice / Community Update for fire, plus incidents (bushfire, tree down, planned burn) and `Met` items (gale, strong wind). The BoM heatwave warning was **not** in the feed today | none | State of Victoria, **CC BY 3.0 AU**; attribute "State of Victoria", link the notice, and show the last-update time (read; the `events-geojson.json` file is not officially documented, the OSOM one is the published feed) | about 1 min | English | Best free machine-readable source for a Victoria event |
| Australia | NSW Rural Fire Service | `https://www.rfs.nsw.gov.au/feeds/majorIncidents.json` (HTTP 200, 62 KB) and `.xml`; fire danger by district `https://www.rfs.nsw.gov.au/feeds/fdrToban.xml` (HTTP 200) | GeoJSON, RSS, XML | NSW incidents; fire danger rating and Total Fire Ban by district | none | licence not checked | few min | English | Useful for Sydney |
| Australia | Other states | WA `emergency.wa.gov.au` (page 200, its API gives 403 without key), Qld QFES (Incapsula bot wall), SA CFS `data.eso.sa.gov.au/...` ("File currently unavailable") | | | | | | | not usable now |
| Australia | **EPA Victoria AirWatch** (smoke, PM2.5) | `https://portal.api.epa.vic.gov.au/` (HTTP 200); API gateway `gateway.api.epa.vic.gov.au/environmentMonitoring/v1/...` (read) | JSON | Victorian monitoring sites, hourly + forecast | **free subscription key** (portal sign-up) | listed as CC BY 4.0 on DataVic (read; Data.gov.au shows 3.0 AU: confirm) | hourly | English | portal reachable; API not called (needs a key) |
| Australia | Thunderstorm asthma forecast (Vic Dept of Health) | `https://www.health.vic.gov.au/environmental-health/epidemic-thunderstorm-asthma-program` (HTTP 200); also on VicEmergency site/app and melbournepollen.com.au | web page / app | 9 Victorian weather districts, Low/Moderate/High, 3 days, 1 Oct to 31 Dec | | | daily | English | **No machine-readable feed found.** Link to the page from Victorian events in the season instead of scraping |
| New Zealand | **MetService CAP** (Severe Weather Warnings and Watches, Severe Thunderstorm, Road Snowfall; not marine, not outlooks) | `https://alerts.metservice.com/cap/rss` (HTTP 200) and `https://alerts.metservice.com/cap/atom` (HTTP 200) | RSS/Atom listing CAP alerts (CAP-NZ standard) | all of NZ, areas by region/polygon in the CAP items | none to read; MetService asks developers to register by e-mail (read) | **Creative Commons BY 4.0** (stated in the feed's `copyright`/`rights`) | event driven; poll every 5 min | English | Both feeds were valid and **empty** at the time (no active warnings, 2026-12-23 02:36 NZDT). I could not see an alert item, so the CAP detail layout is unverified. A "CAP Feed User Guide" exists (read) |
| Indonesia | **BMKG nowcast CAP** (storm, heavy rain, strong wind) | list `https://www.bmkg.go.id/alerts/nowcast/en` and `/id` (also `/en/rss.xml`, HTTP 200, 29 KB); detail `https://www.bmkg.go.id/alerts/nowcast/en/{code}_alert.xml` (HTTP 200) | RSS list per province; CAP 1.2 detail | all provinces; the CAP has **`<polygon>` elements** for the districts (kecamatan) affected, `effective`/`expires`, `urgency`, `severity`, `eventCode OET-194` (Thunderstorm), `web` = infographic URL | none | feed says "public domain"; BMKG terms ask for **"Sumber: BMKG"** and a link; limit 60 requests/min/IP (read) | "any time" | **English and Indonesian** (two feeds) | At the time it listed Thunderstorm Tonight for Jawa Barat and Nusa Tenggara Barat. Good fit with Weatherfur's polygon logic |
| Indonesia | BMKG other warnings (heavy rain, tropical cyclone, high waves, coastal flooding "rob", drought, tsunami) | pages under `https://www.bmkg.go.id/` (menu "Peringatan Dini") | web | | | | | Indonesian | CAP URLs not found for these: only the nowcast is documented on `https://www.bmkg.go.id/data/cap`. Ask BMKG or watch their open-data page |
| Indonesia | WMO CAP collection copy | `https://cap-sources.s3.amazonaws.com/id-bmkg-en/rss.xml` | RSS | | | | | English | HTTP 200 but **stale** (last build 2018): do not use |
| Pacific | RSMC Nadi (Fiji Met Service) tropical advisories | `https://www.met.gov.fj/warnings/` (HTTP 200), shows Tropical Disturbance Advisories and marine warnings as text | HTML text (WMO bulletins WTPS11 NFFN) | equator to 25 S, 160 E to 120 W | none | not checked | per advisory | English | Text only. The old CAP copy `fj-fms-en` in the WMO collection stopped on 2024-05-03 (stale); `adila.met.gov.fj` did not connect from here |
| Pacific | Vanuatu, Solomon Islands CAP via WMO collection | `https://cap-sources.s3.amazonaws.com/vu-vmgd-en/rss.xml` (last build 2026-12-13), `.../sb-met-en/rss.xml` (2026-12-20) | RSS + CAP | national | none | not checked | event driven | English | live. Other Pacific feeds (Samoa, Tonga, PNG, NZ NEMA) were last built in 2018 |
| Registry | WMO Register of Alerting Authorities | `https://alertingauthority.wmo.int/rss.xml` (HTTP 200, 303 entries) | RSS | lists BoM (Geo Met Fire Health Env CBRNE), BMKG (Geo Met), MetService (Met), Fiji MS, Vanuatu, Samoa, Tonga and others as registered authorities | | | | | It lists authorities, not feed URLs |

## 5. Keeping up with changes

| Operator | What to watch | URL | Machine-readable? |
|---|---|---|---|
| BoM anonymous FTP | **`Notification_of_file_removal.txt`**: a plain list with dates of products withdrawn from the free FTP (it shows e.g. tropical cyclone bulletins left on 2026-11-01, flood summaries on 2025-05-22). Compare its hash daily | `ftp://ftp.bom.gov.au/anon/gen/Notification_of_file_removal.txt` (verified, readable) | **yes**, plain text, pollable |
| BoM FTP | `README` in the same directory (host name is given as `ftp2.bom.gov.au`; `ftp.bom.gov.au` also works) | `ftp://ftp.bom.gov.au/anon/gen/README` | yes, pollable |
| BoM | "Weather Data Services" page, has a "Last updated" line (23 Feb 2026 when read); anonymous users cannot be contacted by BoM, it says so on the page | `https://www.bom.gov.au/catalogue/data-feeds.shtml` | hash the page |
| BoM | Registered Users get notifications of service/product changes; contact `webreg@bom.gov.au` (data feeds), `weatherquestions@bom.gov.au` (products on the removal list) | e-mail | e-mail only |
| BoM | ACCESS NWP data page (APS version, product IDs, resolution) | `https://www.bom.gov.au/nwp/doc/access/NWPData.shtml` (HTTP 200) | hash the page |
| BoM | Product catalogue and charges | `https://reg.bom.gov.au/other/charges.shtml` (HTTP 200) | hash the page |
| BoM | Warning product user guide (PDF), AMOC/XML schema `http://www.bom.gov.au/schema/v1.7/product.xsd` | `https://www.bom.gov.au/catalogue/Bureau_of_Meteorology_warning_products_user_guide.pdf` | schema version can be checked in each file's header |
| Open-Meteo | GitHub releases feed; issue #1416 (BoM ACCESS-G) shows the BoM history | `https://github.com/open-meteo/open-meteo/releases.atom` (HTTP 200), `https://github.com/open-meteo/open-meteo/issues/1416` | yes (Atom) |
| Open-Meteo | per-model `meta.json` (`last_run_initialisation_time`, `update_interval_seconds`): use it as a **staleness alarm**; this is how the BoM freeze can be caught automatically | `https://api.open-meteo.com/data/<meta>/static/meta.json` (HTTP 200) | **yes**, JSON |
| Open-Meteo | model status pages | `https://open-meteo.com/en/docs/model-updates`, `https://status.open-meteo.com/` (both HTTP 200, HTML) | scrape only |
| BMKG | Open-data pages (forecast, CAP, terms): watch for redirects/changes. Announcements ("Pengumuman") page exists in the site menu but I did not find a feed. The `data.bmkg.go.id` -> `www.bmkg.go.id/data` move shows that URLs change without notice | `https://www.bmkg.go.id/data`, `https://www.bmkg.go.id/data/prakiraan-cuaca`, `https://www.bmkg.go.id/data/cap`, `https://www.bmkg.go.id/ketentuan-penggunaan` | hash the pages; also treat any 301 as an alarm |
| MetService | Developer docs (no changelog or status page is linked); the CAP user guide and registration via the CAP address on the CAP page; roadmap said to be on data.metservice.com (`/roadmap` gave 404) | `https://developer.metservice.com/docs/`, `https://www.metservice.com/about/common-alerting-protocol` | no; e-mail the CAP contact to be told about changes |
| NIWA / Earth Sciences NZ | data services page and request form | `https://niwa.co.nz/climate-and-weather/weather-and-climate-forecasting-services/weather-and-climate-forecasting-data-services` | hash the page |
| EMV (VicEmergency) | feed notice and licence on the data pages; the `data.emergency.vic.gov.au` fallback exists if the main feed changes | `https://emergency.vic.gov.au/` | no |
| WMO | register of alerting authorities (new or changed CAP sources) and the SWIC CAP collection bucket | `https://alertingauthority.wmo.int/rss.xml`, `https://cap-sources.s3.amazonaws.com/` (listing works, HTTP 200) | yes (RSS, XML listing) |

## 6. Top 3 for Weatherfur

1. **Make the Oceania model chains honest: ECMWF first, no BoM ACCESS, plus a
   null guard.** Add the chains in section 3 and make the forecast reader treat
   "all values null for the requested hours" and a stale `meta.json` as
   "model unavailable" (so the page says so, and the next model takes over).
   This fixes the Melbourne test event immediately, costs only config, and
   protects every future Open-Meteo model. Optionally add `gem_global` (plus its
   ensemble) and `jma_gsm` as three-line TOML entries for a third and fourth
   opinion; coordinate with the Canada and Japan researchers.
2. **Add two free, official warning feeds with polygons: BMKG nowcast CAP
   (Indonesia) and MetService CAP (New Zealand).** Both work without a key,
   need no payment, and state their licence (BMKG: public domain plus "Sumber:
   BMKG"; MetService: CC BY 4.0). BMKG's CAP carries polygons for districts,
   which fits Weatherfur's point-in-area logic and gives real value for
   Jakarta, where short heavy storms are the hazard. A CAP parser written for
   these two also reads BoM's CAP later. Watch the BMKG URL move (section 0).
3. **Australia warnings: ask BoM, and start with VicEmergency for Victoria.**
   The Melbourne event needs heat and fire warnings that only BoM issues (the
   VicEmergency feed did not carry the heatwave warning today). BoM's free CAP
   on the anonymous FTP is not licensed for public republication; the legal
   route is a Registered User subscription (Warnings bundle AUD 358 a year plus
   FTP registration) or written permission. Write to `webreg@bom.gov.au`
   first, saying that Weatherfur is a free, non-commercial site for furry
   conventions. Meanwhile use the VicEmergency GeoJSON (CC BY 3.0 AU, polygons,
   updates every minute) for Victoria and the NSW RFS feeds for NSW, and add a
   link card for the thunderstorm asthma forecast during 1 Oct to 31 Dec. If
   BoM agrees, add the BoM text forecast XML (`bom_forecast_xml`, with the fire
   danger rating and UV text) as the official comparison in the card.

## Sources and limits

Verified by request (2026-12-22): Open-Meteo forecast, ensemble, seasonal and
air-quality APIs and the two BoM `meta.json` files; BoM anonymous FTP
(listing, README, removal notice, CAP, forecast XML), BoM data-feeds, RSS,
NWP data, charges and copyright pages; `api.weather.bom.gov.au` and
`api.bom.gov.au/apikey/v1` (403/404); MetService CAP feeds, data and developer
pages; BMKG forecast API, CAP feeds, terms and data pages; VicEmergency, NSW
RFS, EPA Victoria portal, WA/Qld/SA pages; Fiji met page, WMO alerting
authority RSS, the WMO CAP collection bucket.

Read only (web search or page text, not checked by me): the contents of the
Open-Meteo issue #1416, NIWA model specifications, MetService's WRF claim,
BMKG InaNWP/InaCAWO details, the BoM unofficial-API block reports, the EPA
Victoria API licence and gateway path, the thunderstorm asthma forecast
details, ASMC haze pages (no data feed found; hotspot maps are web pages only).

Not found: an open ACCESS or NZCSM/NZLAM feed; a machine-readable thunderstorm
asthma forecast; BMKG CAP for warnings other than the nowcast; a documented
BoM API.
