# Africa: models and official warnings (research, 2026-12-22)

Written from the seat of a forecaster who has worked at the South African
Weather Service (SAWS). South Africa first, then the rest of the continent.

Everything marked **verified** was fetched on 2026-12-22 with a small request
(status codes given). Everything marked **read** comes from a web search or my
own forecasting practice and was not fetched from the operator.

## 1. The forecaster's view

### South Africa

**Highveld (Johannesburg, Pretoria, Gauteng, Free State, Mpumalanga).**
Summer (Oct-Mar) is thunderstorm season. A typical day is clear and hot in the
morning, cumulus by 12:00, storms from about 14:00 to 20:00, often with large
hail, 60-90 km/h outflow gusts, flash floods in the townships and a lot of
lightning. Johannesburg sits at about 1700 m, so the days are hot but never
humid in the morning, and UV is very high. What matters for costumes: heat
before the storm, and the storm itself (people must get indoors; a fursuit
con with an outdoor part needs a lightning plan). Winter (May-Aug) is dry,
sunny, cold at night, with frost and veld fires.

What I look at: the **SAWS Unified Model** (UM, 4.4 km over southern Africa,
1.5 km over South Africa, four runs a day, read from SAWS and papers) for
timing, because a 1.5 km model at least has storms; the global models
(**ECMWF IFS, UKMO, ICON, GFS**) for the setup (moisture from the north-east,
the trough, steering flow). Convection-permitting models place storms
better in shape but not in position, so I read CAPE, shear and the
ensemble's rain probability rather than one deterministic rain amount. Global
9-25 km models smear storms into broad light rain over a large area and
underplay both peak gusts and hail. For an event page, "storm risk this
afternoon: likely" matters more than "3 mm at 16:00".

**Cape Town and the Western Cape.** Mediterranean climate: dry, windy summer
with the **south-easter** ("Cape Doctor", 50-80 km/h gusts funnelled round
Table Mountain, often with a clear sky and a "table cloth" on the mountain),
mild wet winter driven by **cold fronts** from the west (May-Sep). The
**berg wind** (hot, dry offshore easterly) brings 38 C+ days and fire
weather in autumn and spring. Global models handle fronts well (AIFS and IFS
are good here) but underestimate the wind in the Cape Peninsula and on the
passes because 9-25 km grids do not resolve the mountains. Cape Town summer
heat plus wind plus fire danger matters more than rain for an event.

**Durban, KwaZulu-Natal and the east coast.** Humid subtropical:
hot, sticky summers (heat index above 35 C), afternoon storms inland,
and torrential rain when a **cut-off low** or a ridging high over the
Indian Ocean feeds moist air onto the escarpment (the April 2022 floods).
Coastal lows and the "coastal low" along the south coast produce
sudden wind shifts. Models: IFS/UKMO/ICON for the synoptic signal; the global
models usually get cut-off lows right 3-5 days ahead but their rain amounts
are unreliable by a factor of 2-3. The Open-Meteo humidity and heat-index
variables matter here more than anywhere else in the country.

**Other things that matter.** Veld fires and smoke (Highveld winter, Cape
summer), UV (very high everywhere, 11+ at the coast in summer), cold snaps
and snow on the Drakensberg/Eastern Cape in winter, and tropical cyclones
that hit Mozambique and sometimes Durban's rain (Idai 2019 type). Load-
shedding is not weather but it is the thing that spoils an indoor event in
a thunderstorm; not Weatherfur's business.

**Season context (read).** SARCOF-33 (Swakopmund, 25-28 Aug 2026) favoured
below-normal rain for Oct-Dec 2026 over most of South Africa, and for Jan-Mar 2027
over parts of it, with a strong El Nino. Above-normal temperatures were
favoured for most of the SADC region. Sources: the statement on
`sadc.int/sites/default/files/2026-08/EN_FINAL SARCOF-33 STATEMENT-final-28Aug1600hrs_0.pdf`
and `csc.sadc.int/statement-thirty-third-southern-africa-regional-climate-outlook-forum-sarcof-33`
(search result; I did not fetch the PDF; `csc.sadc.int` timed out from
here, `www.sadc.int` answered 200).

### Rest of the continent, in brief

| Region | What matters | Models a forecaster uses |
|---|---|---|
| East Africa (Kenya, Tanzania, Ethiopia, Uganda) | Two rainy seasons (long rains Mar-May, short rains Oct-Dec), strong afternoon convection, Lake Victoria night storms, cool highlands (Nairobi 1700 m), ITCZ position, ENSO/Indian Ocean Dipole in the short rains. | Global models are weak at the equator for rain timing; ECMWF IFS and its ensemble, UKMO global; RSMC Nairobi guidance. At KMD the WRF 4 km (read) and the Met Office Africa-wide runs (read, not open). |
| West Africa (Nigeria, Ghana, Senegal) | Monsoon (Apr-Oct): squall lines at night/morning, flooding, humid heat (Lagos 30 C at 80 % RH); Harmattan dust and haze Dec-Mar (visibility under 1 km, which is on the live NiMet CAP feed today); heat in the Sahel before the rains. | ECMWF IFS/ENS, ARPEGE (Meteo-France supports Dakar), GFS; satellite/lightning nowcasting. Dust: CAMS (Open-Meteo air-quality API, verified). |
| North Africa (Morocco, Algeria, Tunisia, Egypt) | Mediterranean regime: winter storms and flash floods, Atlas snow (Morocco), spring Khamsin/sirocco dust, extreme heat in summer. | Europe's regional models cover the north: **ICON-EU** (domain from 29.5 N) and **ARPEGE Europe** (from 20 N) both answered at Marrakech, Casablanca, Algiers, Tunis and Cairo (verified, Open-Meteo, 2026-12-22). AROME France does not cover it. Local: AEMET (Canary Islands, read), Morocco DGM, Egyptian EMA. |
| Indian Ocean islands and Mozambique (Madagascar, Mauritius, Reunion, Mozambique) | Tropical cyclones (Nov-Apr), heavy rain, heat. | RSMC La Reunion (Meteo-France) is the cyclone authority; **AROME Outre-mer Indian Ocean** 2.5 km (open data, account needed, read). |

**WMO programmes (read).** The **Severe Weather Forecasting Programme (SWFP,
formerly SWFDP)**: global centres (ECMWF, UKMO, NCEP, DWD, Meteo-France)
supply model guidance, a regional centre (RSMC Pretoria for southern Africa
since 2006, RSMC Nairobi for East Africa since 2011, RSMC Dakar for West
Africa) writes a daily 1-5 day hazard guidance, and national services issue
the warnings. This is what stands behind most African warnings you will see;
the regional guidance itself is not public (`rsmc.weathersa.co.za` answers
200 but only shows a login page, verified). The Meteoalarm equivalent in
Africa does not exist as one service: instead the **WMO Register of Alerting
Authorities** plus the **WMO Severe Weather Information Centre (SWIC)** list
each country's CAP feed (section 4), the Google Public Alerts programme reads
the same registered feeds, and WMO's "Early Warnings for All" initiative is
pushing more countries onto CAP.

## 2. Models

Open-Meteo checks used `api.open-meteo.com/v1/forecast?latitude=-26.2&longitude=28.0&hourly=temperature_2m&models=<id>&forecast_days=1`
(Johannesburg; all 24 hours non-null = "yes"), ensembles the same on
`ensemble-api.open-meteo.com`. Dates and HTTP status: all 2026-12-22, 200.

| Suggested id | Name | Operator | Kind | Grid km | Domain | Horizon / update | Open-Meteo id | Official endpoint | Licence | Priority |
|---|---|---|---|---|---|---|---|---|---|---|
| `saws_um_1p5` | SAWS Unified Model 1.5 km | SAWS (UM from Met Office) | NWP, convection-permitting | 1.5 | South Africa (read) | about 48-72 h, runs 00/06/12/18 UTC (read) | none | None found. SAWS sells data and forecasts (re3data lists "feeRequired"; AfriGIS resells SAWS feeds as a paid API, read). Not open. | Not open | **skip** until SAWS opens it; "must" in value, unavailable |
| `saws_um_4p4` | SAWS Unified Model 4.4 km | SAWS | NWP | 4.4 | southern Africa (read) | 72 h at 00/12 UTC, 48 h at 06, 60 h at 18 (read) | none | Same as above | Not open | skip (same) |
| `saws_wrf` | SAWS WRF (backup model) | SAWS | NWP | about 4.4 (read) | southern Africa | read: back-up of the UM | none | None found | Not open | skip |
| `csir_ccam` | CSIR CCAM (Conformal Cubic Atmospheric Model) | CSIR / CSIRO model, run in SA | NWP, variable grid, 3-9 km runs | 3-9 (read) | southern Africa | research/experimental | none | None found | Not open | skip |
| `ecmwf_ifs` | ECMWF IFS HRES | ECMWF | NWP | 9 | global | 360 h, 6 h | `ecmwf_ifs` yes (already in models.toml) | already used | CC BY 4.0 | **must**, best global for all of Africa |
| `ecmwf_aifs` | ECMWF AIFS | ECMWF | AI | 25 | global | 360 h, 6 h | `ecmwf_aifs025_single` yes (already in toml) | already used | CC BY 4.0 | **must** for fronts (Cape), no CAPE/gust output (verified: CAPE and gusts null) |
| `ecmwf_ens` | ECMWF ENS | ECMWF | ensemble, 51 | 25 | global | 360 h, 6 h | `ecmwf_ifs025` yes, 51 members (already in toml) | already used | CC BY 4.0 | **must** for rain/storm probability |
| `gfs`, `gefs` | NOAA GFS / GEFS | NOAA | NWP / 31 members | 25 | global | already in toml | `gfs_global` yes, `gfs025` ensemble yes 31 members | already used | public domain | nice (fills gaps) |
| `icon_global` | ICON global | DWD | NWP | 13 | global | already in toml | `icon_global` yes | DWD open data (already used natively) | DWD open data | **must** |
| `icon_global_eps` | ICON global ensemble (EPS) | DWD | ensemble, 40 members here | 26 | global | 180 h, 12 h update | ensemble `icon_global` yes (40 members); meta `dwd_icon_global_eps_native` 200, last run 2026-12-22 | `opendata.dwd.de/weather/nwp/v1/m/icon-eps/` (the native family in models.toml already handles `icon_eps`-style folders; folder name not checked by me) | DWD open data | **must**: new TOML entry, the third independent ensemble over Africa |
| `ukmo_global` | Met Office Global 10 km | Met Office | NWP | 10 | global | 168 h, 6 h | `ukmo_global_deterministic_10km` yes (already in toml) | already used (AWS open data) | CC BY-SA 4.0 | **must**. UM family, the same core as SAWS's own model, so it is the closest open relative of what the SAWS forecaster sees |
| `mogreps_g` | MOGREPS-G | Met Office | ensemble | 20 | global | already in toml | `ukmo_global_ensemble_20km` yes, 18 members (all 24 hours) | already used | CC BY-SA 4.0 | nice |
| `arpege_world` | ARPEGE World | Meteo-France | NWP | 25 | global | already in toml | `meteofrance_arpege_world` yes | already used | Etalab Open Licence 2.0 | nice |
| `arpege_europe` | ARPEGE Europe | Meteo-France | NWP | 10 | 20-72 N, -32 to 42 E | already in toml | `meteofrance_arpege_europe` yes at Marrakech, Casablanca, Algiers, Tunis, Cairo | already used | Etalab 2.0 | **must for North Africa** (just put it in those chains) |
| `icon_eu` | ICON-EU | DWD | NWP | 6.5 | 29.5-70.5 N, -23.5-62.5 E | already in toml | `icon_eu` yes at the same five North African points | already used | DWD open data | **must for North Africa** |
| `gem_global` | GEM Global | Environment Canada (ECCC) | NWP | 15 | global | 240 h, 12 h | `gem_global` returned 24 values, but meta `cmc_gem_gdps` says the last run initialised 2026-05-26 (stale), while `cmc_gem_geps` is current. Treat as unclear. | ECCC datamart (read) | Open Government Licence Canada | skip until the stale meta is explained |
| `cma_grapes` | CMA GRAPES Global | CMA | NWP | 15 | global | 240 h, 6 h | `cma_grapes_global` yes, meta current (run 2026-12-22 00 UTC) | CMA (not checked) | not checked | nice: an independent system; weaker over Africa in my practice, so skip as a default chain member |
| `jma_gsm` | JMA GSM | JMA | NWP | 55 | global | 264 h | `jma_gsm` yes, but CAPE and gusts are missing (verified) | JMA | not checked | skip |
| `bom_access_global` | BOM ACCESS Global | BOM | NWP | 15 | global | discontinued 2025-06-26 per the Open-Meteo docs page; API returns 0 of 24 values (verified) | skip |
| `kma_gdps` | KMA GDPS | KMA | NWP | 13 | global | discontinued 2026-03-31 per docs; 0 of 24 values (verified) | skip |
| `arome_om_indien` | AROME Outre-mer, south-west Indian Ocean | Meteo-France | NWP | 2.5 | around Reunion/Mauritius/Madagascar | about 42 h (read) | none | `portail-api.meteofrance.fr` (package API, account needed, 350 requests/min, GRIB2) (read) | Etalab Open Licence 2.0 | **nice** for Madagascar, Mauritius, Reunion, Mayotte events; needs a new GRIB family, so not a TOML-only entry |
| `ec46`, `seas5` | ECMWF extended range / seasonal | ECMWF | ensemble | 36-100 | global | up to 46 days / 7 months | `seasonal-api.open-meteo.com/v1/seasonal` answered 200 with 50 members for 45 days; `models=ecmwf_seas5` and `models=ecmwf_ec46` accepted, `ncep_cfsv2` and `cfs` returned 400 (verified) | C3S/ECMWF (CDS key; not needed via Open-Meteo) | CC BY 4.0 (read) | **must** for the long-range page; Weatherfur already reads EC46, the same code works at an African point |
| `cams_aq` | CAMS global atmospheric composition | ECMWF/Copernicus | NWP, aerosol | 40 | global | 5 days | Open-Meteo `air-quality-api.open-meteo.com` answered with PM2.5, dust and UV non-null for Johannesburg (verified) | Copernicus ADS | CC BY 4.0 (read) | **nice**: dust for Sahel/Nigeria/Egypt, smoke for Highveld winter, UV |
| `marine_ewam` | Marine waves | ECMWF WAM / Open-Meteo | wave model | 25 | global | 8 days | `marine-api.open-meteo.com` wave_height non-null for Cape Town (verified) | Open-Meteo | CC BY 4.0 | nice for Cape Town, Durban, Mombasa, Lagos beach events |

**Long-range seasonal sources that exist, none machine-readable (read):**
SAWS monthly and 3-month outlook (published as images/PDF on the SAWS site,
`/forecast/SeasonalForecast` is a script-built page, I could not find a feed),
SARCOF consensus outlook (PDF at `sadc.int`), ICPAC GHACOF for East Africa
(`icpac.net` answers 200), ACMAD in Algiers (`acmad.org` 200). The honest
position: Weatherfur cannot read these automatically. It can show ECMWF
EC46/SEAS5 and link to the national outlook.

**What is open and what is not (honest summary).** The best forecast over
South Africa, the SAWS UM 1.5 km, is not available. SAWS is a trading entity
that sells data (read), its public site is a script-built page without a data
API, and I found no open GRIB/NetCDF. The Met Office's Africa regional
configurations (4.4 km) are not open either (read). So for any African event
Weatherfur has the same set it has for Melbourne: global models only,
supplemented by ensembles. The way to make that honest is the page text
("no local high-resolution model is available for this place") plus the
official warnings, not by pretending.

## 3. Suggested forecast chains (best first, global last)

Weatherfur chains need local-first, but nothing local is open, so the order is
"best global for this weather type".

| Sub-region | Chain | Why |
|---|---|---|
| Highveld (Johannesburg, Pretoria) | `ecmwf_ifs`, `ukmo_global`, `icon_global`, `gfs`; probability from `ecmwf_ens`, `icon_global_eps`, `gefs`, `mogreps_g` | IFS/UKMO have the best 3-day setup; storms are decided by the ensemble share, not by the deterministic rain. UKMO is the closest to SAWS's UM boundary conditions. |
| Cape Town / Western Cape | `ecmwf_ifs`, `ecmwf_aifs`, `ukmo_global`, `icon_global`, `gfs` | Fronts are synoptic; AIFS and IFS are strong. Treat gusts as underestimated near mountains and add a note. |
| Durban / KZN / east coast | `ecmwf_ifs`, `ukmo_global`, `icon_global`, `gfs`; ensembles as above | Cut-off lows: rain amounts uncertain by factor 2-3; show the probability. |
| East Africa (Nairobi, Mombasa, Dar es Salaam, Addis Ababa) | `ecmwf_ifs`, `ukmo_global`, `icon_global`, `gfs`; `ecmwf_ens` | Convective rain timing is poor in every model; weight the probability. |
| West Africa (Lagos, Accra, Dakar) | `ecmwf_ifs`, `arpege_world`, `icon_global`, `gfs`; `ecmwf_ens`; air quality for dust in the dry season | Meteo-France is the SWFP partner for Dakar. |
| North Africa (Casablanca, Marrakech, Algiers, Tunis, Cairo) | `icon_eu`, `arpege_europe`, `ecmwf_ifs`, `icon_global`, `gfs`; `icon_eu_eps` | The two European regional models answer here (verified). Their edge is a lateral boundary, so for points near 29.5 N (Agadir) or 20 N the `edge_deg` setting from models.toml applies. |
| Indian Ocean islands (Mauritius, Reunion, Madagascar) | `ecmwf_ifs`, `arpege_world`, `ukmo_global`, `icon_global`; later AROME-OM | Cyclone season: lean on ECMWF tracks. |

## 4. Official warnings

Method: the WMO SWIC list `https://severeweather.wmo.int/json/sources.json`
(verified 200, 135 KB, JSON) contains the CAP feed URL, the register URL, a
status and a region number per country. I took region 1 (Africa): 48 sources,
all marked `operating`. I then fetched each feed's start on 2026-12-22.
The WMO register itself (`https://alertingauthority.wmo.int/`, verified 200)
is the authority list; entry for South Africa: `authorities.php?recId=152`
(verified 200): OID `2.49.0.0.710.0`, hazard category Met, area box
-21/14 to -36/34, CAP feed `http://caps.weathersa.co.za/Home/RssFeed`,
English, authorization basis: only SAWS may issue severe-weather warnings in
South Africa.

### South Africa (SAWS)

| Item | Finding |
|---|---|
| Feed | `https://caps.weathersa.co.za/Home/RssFeed`: HTTP 200, `application/rss+xml`, IIS server, 630,743 bytes, `Cache-Control: private`. The register lists the `http://` URL; plain port 80 did not accept my connection (curl error 7), use `https://`. |
| What it is | RSS 2.0, `<copyright>Public Domain</copyright>` (a public-domain claim in the feed; I found no separate licence page). 943 `<item>` entries, 602 unique, so entries are duplicated (same `link` repeated). Newest 2026-12-21 10:35, oldest 2025-05-09. The whole history since then is returned every time (a developer on GitHub also notes this, read), so fetch it at most every few minutes and drop old items. `lastBuildDate` is a fixed midnight stamp, not a real change time. |
| Item | `title` (event name, with leading space), `description` (impact text), `pubDate`, `guid`=`link`= the CAP file `http://www.weathersa.co.za/Documents/Warnings/<PROV>_CAP_<Event>_<YYYYMMDD>_<HHMMSS>.xml`. Use `https://` for those too. |
| Coverage in the feed | Province prefixes seen: KZN 249, EC 193, WC 173, FS 165, GP 163 items. **No Limpopo, Mpumalanga, North West or Northern Cape** in the whole feed, although SAWS issues for those (news reports a red Level 10 for Limpopo and Mpumalanga in Jan 2026, read). So the feed is incomplete; treat "no alert in the feed" as "no alert known", never "safe". Event types in the feed: Severe Thunderstorms 458, Damaging Winds 225, Damaging Waves 107, Disruptive Rain 99, Disruptive Snow 42, Reduced Visibility 8, Storm surges 4. |
| Fetch quirk | The newest 5 entries (2026-12-19 to 2026-12-21) returned **404** for their CAP file, twice (first pass and a retry a few minutes later). Older ones answered 200 (20 of 25 tested). The KZN level 5 warning for 21 Dec that the news mentioned (read) was not in the feed at all. So the feed can run ahead of or behind the files. The adapter must tolerate 404 and retry later. |
| CAP content | CAP 1.2 (`urn:oasis:names:tc:emergency:cap:1.2`). Example (KZN, 2026-12-18): sender `fadnfc@weathersa.co.za`, `status` Actual, `msgType` Update (always Update in my 14-file sample), `scope` **Restricted** (in all samples; so ignore `scope` when filtering), `onset`, `expires`, `event`, `headline`, `description`, `instruction`, `senderName` (e.g. SAWSKZNRegionalOffice), `language` en-EN. Impact level is in `<parameter><valueName>alertType</valueName><value>Warning Level 2</value>`, **not** only in `severity`. In my sample 13 of 14 files had Level 2 with `severity` Minor; one had Level 4 and 2 with `severity` Moderate; `urgency` varied (Immediate/Future/Expected), `certainty` Observed or Possible. There is no `effective`, no `geocode` anywhere in the 14 files, and no `<expires>` guarantee beyond what was in the sample. |
| Area | One `<area>` per municipality (4-76 per file), `areaDesc` like "Inkosi Langalibalele - Escourt / Escourt", with a `<polygon>` of "lat,lon" pairs. So a point-in-polygon test is the way to match an event; there is no municipality code to join on. |
| Levels | SAWS impact-based warnings use Level 1-10 (impact times likelihood), colour-banded. News sources disagree on the bands (yellow 1-4 / orange 5-7 or 5-8 / red 8-10 or 9-10); the official SAWS guide must settle it (`/images/warnColors.JPG` appears in the site's code; I did not open it). Do not hard-code the colours from the news. |
| Language | English. |
| Key / registration | None. |
| Update rate | When a warning is issued, 1-3 a day in the sample; also revised ("Update") several times. |
| SAWS website | `https://www.weathersa.co.za/Warnings` returns 200 but it is a script-built single page (1.5 KB shell, no data in the HTML). I found no JSON warnings API in its code (only a WordPress `/api/wp` proxy for news). |

**Verdict:** usable, public, no key, structured, with a polygon per
municipality; needs care: filter by time, tolerate 404 on new files, do not
use `scope`, read the level from the `alertType` parameter, treat the missing
provinces as unknown. Treat as **must** for South African events.

### Other African countries (WMO list, fetched 2026-12-22)

All 48 region-1 sources are marked `operating` in the SWIC list. Feeds I
fetched (all HTTP 200, RSS 2.0 unless noted); "latest" is the newest item date
in the feed; a stale date does not mean the feed is broken, only that nothing
was issued.

| Country | Feed | Items | Latest |
|---|---|---|---|
| Kenya (KMD) | `https://meteo.go.ke/api/cap/rss.xml` | 1 | 2026-10-24 |
| Nigeria (NiMet) | `https://cap-sources.s3.amazonaws.com/ng-nimet-en/rss.xml` (+ `ng-nimet-ha` Hausa) | 7 | 2026-12-18 (dust haze) |
| Egypt (EMA) | `https://cap-sources.s3.amazonaws.com/eg-ema-en/rss.xml` (+ `eg-ema-ar`) | 5 | 2026-12-18 |
| Ghana | `https://www.meteo.gov.gh/api/cap/rss.xml` | 1 | 2026-12-02 |
| Ethiopia | `https://www.ethiomet.gov.et/api/cap/rss.xml` | 1 | 2026-12-02 |
| Tanzania | `https://cap-sources.s3.amazonaws.com/tz-tma-en/rss.xml` (+ Swahili) | 1 | 2026-12-12 |
| Zimbabwe | `https://www.weatherzw.org.zw/api/cap/rss.xml` | 2 | 2026-12-15 |
| Mozambique | `https://cap-sources.s3.amazonaws.com/mz-inam-pt/rss.xml` (Portuguese) | 50 | 2026-11-02 |
| Mauritius | `https://cap-sources.s3.amazonaws.com/mu-mms-en/rss.xml` | 3 | 2026-12-22 |
| Madagascar | `https://cap-sources.s3.amazonaws.com/mg-meteo-en/rss.xml` (+ French) | 11 | 2026-12-20 |
| Botswana | `https://cap-sources.s3.amazonaws.com/bw-met-en/rss.xml` | 7 | 2026-12-17 |
| Eswatini | `https://cap-sources.s3.amazonaws.com/sz-met-en/rss.xml` | 4 | 2026-11-20 |
| Zambia | `https://zmd.gov.zm/api/cap/rss.xml` | 2 | 2026-07-23 |
| Algeria (ONM) | `https://ametvigilance.meteo.dz/rss/rss_meteo_dz.xml` (Atom entries, French) | 117 | 2026-12-22 |
| Senegal | `https://cap-sources.s3.amazonaws.com/sn-anacim-fr/rss.xml` | 0 | none |
| Uganda | `https://wids.mwe.go.ug/api/v1/cap/feed` (Atom, 857 bytes) | 0 | none |

Others listed as operating, not fetched by me: Angola, Benin, Burkina Faso,
Burundi, Cameroon, CAR, Chad, Comoros, Congo, Cote d'Ivoire, DR Congo, Djibouti,
Gabon, Gambia, Guinea, Guinea-Bissau, Lesotho, Liberia, Libya, Malawi, Mali,
Mauritania, Niger, Sao Tome, Seychelles, Sierra Leone, Somalia, South Sudan,
Sudan, Togo, Tunisia. **Not in the SWIC list at all (no CAP feed known to
WMO): Morocco, Namibia, Rwanda** (Morocco and Namibia are in the register's
country list; I did not open their entries).

Patterns that make a generic adapter cheap:

- About 25 of the 48 feeds use the same URL shape `https://<site>/api/cap/rss.xml`
  with the same item layout (title, link to a `<uuid>.xml` CAP file, description,
  author, pubDate, `guid` = `urn:oid:2.49.0.1.<country>...`). It is one shared
  platform; one parser covers them.
- Another large group is hosted on `cap-sources.s3.amazonaws.com/<id>/rss.xml`
  (the Google Public Alerts "Alert Hub" mirror of the national feed). Note
  that `za-saws-en` on that same bucket is a stale test feed from 2018
  (items about Rwanda and Alaska); **do not use it for South Africa**, use the
  caps.weathersa.co.za URL. I checked; the SWIC list uses the right one.
- Feeds are tiny (1-8 KB) except SAWS (630 KB) and Mozambique/Algeria.
- Every feed says "public domain" or similar; no keys; none checked for a
  formal licence text.
- Many feeds carry few or no alerts for months, so "no alert" must be shown as
  "no alert in the national feed", with the feed's age.
- Languages: English, French, Portuguese, Arabic, Swahili, Hausa.

Continent-wide: WMO SWIC `https://severeweather.wmo.int/` (200) is the map
of all CAP feeds (the data comes from `json/sources.json`); the page of
the new SWIC v2 answered **403** to my request, so rely on the JSON file
above. Google Public Alerts is the other aggregator (read; it uses the
registered feeds; I found no separate machine endpoint for it).

## 5. Keeping up

| Operator | Source | Format / machine-readable | Verified |
|---|---|---|---|
| WMO register of alerting authorities | `https://alertingauthority.wmo.int/rss.xml` and `/atom.xml`: "updates occur whenever there is a change to one of the official source records"; every item carries the feed URL as `raa:capAlertFeed`. | RSS/Atom, pollable. This is the best signal that a country moved its CAP feed. Channel date 2026-11-19. | 200 |
| WMO SWIC | `https://severeweather.wmo.int/json/sources.json` | JSON, pollable: diff `capAlertFeed` and `capAlertFeedStatus` (operating or not). Poll daily. | 200 |
| SAWS | No change feed found. News on `weathersa.co.za` (script page) and social media; registry entry `recId=152` is the only structured trace. SAWS feed health must be watched by our own probe: HTTP status, age of the newest item, and the 404 rate of the newest CAP files. | email/social only | n/a |
| Open-Meteo | GitHub releases Atom `https://github.com/open-meteo/open-meteo/releases.atom` (latest v1.10.0 on 2026-12-14); docs page `https://open-meteo.com/en/docs/model-updates` (HTML, lists retirements: BOM ACCESS 2025-06-26, KMA 2026-03-31, NAM 2026-11-01, AROME Austria 2026-11-04); status `https://status.open-meteo.com/`; `https://api.open-meteo.com/data/<meta>/static/meta.json` for the run time of each model (the cheap staleness check; this is how I found `cmc_gem_gdps` stale). | Atom, JSON: pollable | 200 each |
| ECMWF | `https://www.ecmwf.int/en/forecasts/documentation-and-support/changes-ecmwf-model` (list of model cycle changes) | HTML | 200 |
| NOAA | NCO change notices `https://www.nco.ncep.noaa.gov/pmb/changes/`; Service Change Notices `https://www.weather.gov/notification/` | HTML (SCN also has e-mail lists) | 200 |
| Met Office open data | AWS Open Data registry page `https://registry.opendata.aws/met-office-global-deterministic/` | HTML | 200 |
| DWD | the DWD open-data "neuigkeiten" URL I guessed returned **404**; do not rely on it. Use the DWD open data mailing list (read). | e-mail | n/a |
| Meteo-France | Confluence "Open Data Meteo-France" and the `portail-api.meteofrance.fr` notices (read) | HTML / e-mail | not fetched |
| SADC / ICPAC / ACMAD | seasonal outlook pages only, no feeds | HTML/PDF | `sadc.int` 200, `icpac.net` 200, `acmad.org` 200, `csc.sadc.int` timed out |

Minimum maintenance set for Africa: poll the WMO register Atom, the SWIC
`sources.json` and Open-Meteo's releases Atom daily; probe each active CAP
feed (status, newest item age) and each used model's `meta.json` run time
every hour; alert the hub owner on any change.

## 6. Top 3 for Weatherfur

1. **A CAP adapter, South Africa first (`app/saws/` style, like `app/dwd/warnings.py`).**
   The SAWS feed answers, is public domain, has per-municipality polygons and
   impact levels. This puts official Highveld storm / Cape wind / KZN rain
   warnings on the event page, which is what an SA forecaster would expect
   first. Handle the quirks: https rewrite, dedupe, drop old items, tolerate
   404, read `alertType`, match by polygon, missing provinces mean unknown.
2. **Make that adapter generic (WMO CAP), driven by `sources.json`.** One RSS
   parser for the `/api/cap/rss.xml` shape plus the S3 mirror gives about 45
   African countries and, from the same list, the rest of the world (a
   country is a row, a feed URL and a polygon test). Kenya, Nigeria, Egypt,
   Ghana, Mauritius, Madagascar and Botswana were live today. Show "official
   source: national feed, last item N days ago" so silence is not read as
   safety.
3. **Add `icon_global_eps` and a thunderstorm-probability treatment for
   Africa (TOML only).** There is no open local model, so for the Highveld,
   East Africa and the Guinea coast the most useful thing the site can give is
   the ensemble share (ICON global EPS 40 members, ECMWF ENS 51, GEFS 31,
   MOGREPS-G 18, all verified answering) rather than one deterministic rain
   number; and put `icon_eu` plus `arpege_europe` into the North African chains,
   which already answer from Marrakech to Cairo. Optional afterwards: CAMS dust
   and UV for the Sahel/Nigeria and Highveld winter, and AROME Outre-mer for
   the Indian Ocean islands.

## Not verified

- Anything about SAWS's UM, WRF and CCAM beyond web search results (grid,
  runs, horizons).
- That no SAWS open data portal exists; I searched and read the site code and
  found none, but SAWS may offer data on request.
- SARCOF-33 text beyond the search summary; SAWS seasonal outlook format.
- Licences of the national CAP feeds (only the "public domain" statement in
  the SAWS and S3 feeds).
- ICON global EPS folder name on `opendata.dwd.de`.
- The 21 Dec KZN level-5 warning (news only), and whether Limpopo and
  Mpumalanga are published somewhere other than the feed.
