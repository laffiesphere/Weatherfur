# Latin America: Mexico, Brazil, Argentina, Chile (research 2026-12-22)

Scope: models and official warnings for Mexico (SMN/CONAGUA), Brazil (INMET,
CPTEC/INPE, Defesa Civil), Argentina (SMN) and Chile (DMC). Research only, no
code changed.

How to read "verified": I made the request on 2026-12-22 from the research
host and saw the stated HTTP status and content. "Read" means I only found it
in documentation or a web search and did not request it myself.

## 1. The forecaster's view

Common to all four: outside Mexico's north there is **no Open-Meteo regional
model at all**. Open-Meteo serves only global models for South America
(verified: ICON-D2/EU, HRRR, NBM, HRDPS and RDPS all return "No data is
available" at Sao Paulo and Buenos Aires). A local forecaster there uses the
national service's own WRF/Eta/BRAMS plus ECMWF and GFS, and trusts the
national warnings over any model. The forecaster-practice statements below
(biases, what matters) are from operational experience, not from a source I
fetched.

**Mexico (SMN/CONAGUA).** Climate: tropical/subtropical, most of the rain
June to October (monsoon and the Atlantic and Eastern Pacific hurricane
seasons), dry and cool winter in the north with cold fronts ("frentes
frios", "Norte" wind events on the Gulf coast) and the occasional winter
storm. Mexico City sits at 2240 m: afternoon thunderstorms with hail from
May to October, cool nights all year. What matters for a costume event:
afternoon convection (central highlands, Gulf and Pacific coast), heat and
humidity on the coasts (Cancun, Veracruz, Pacific resorts), tropical cyclones
(NHC), Norte winds, air quality and smoke in the Valley of Mexico. Models: a
forecaster uses GFS and ECMWF for the medium range and SMN's own WRF (about
7 km, read) plus the Gulf/Pacific tropical cyclone guidance from NHC. Weak
spots: global models smear the Sierra Madre and the high plateau (temperature
needs an elevation correction), the diurnal convection cycle is early or late
in coarse models. A convection-allowing model helps a lot in the rainy
season.

**Brazil (INMET, CPTEC/INPE).** Climate: mostly tropical. Sao Paulo and Rio
have a hot, humid summer (December to March) with late-afternoon storms,
squall lines, hail in the south-east; the south (Parana, Santa Catarina, Rio
Grande do Sul) gets cold fronts, severe convection and winter cold. The
north is the Amazon wet season. What matters: heat index, afternoon/evening
thunderstorms (flash floods, lightning, hail, microbursts), UV, cold
snaps in the south in June to August. Models: forecasters read ECMWF and GFS,
and the CPTEC suite (BAM global, Eta 8 km, BRAMS 8 km, WRF 7 km,
all for South America) plus the new MONAN. Weak spots: all models are poor
at the timing and placement of tropical convection; ensembles and
nowcasting (radar/satellite, not available as open data from here) beat
single deterministic runs inside 12 h.

**Argentina (SMN).** Climate: temperate pampas around Buenos Aires (hot
humid summers up to 40 C, heat waves; the pampero cold front that ends them
with a gust front; sudestada storm surge on the Rio de la Plata), dry Andean
west (Mendoza, Zonda wind), Patagonia (strong westerly wind, cold). Summer
convection in the pampas and the north-east is among the most severe in the
world (large hail, damaging wind). What matters: heat waves, severe storms
with hail, wind, fog. Models: SMN's own WRF 4 km convection-permitting
deterministic run is what local forecasters and SMN's own warnings lean on;
ECMWF and GFS for the medium range. Weak spots: global models underpredict
organised convection near the Andes foothills.

**Chile (DMC).** Climate: a very long, narrow country. North: the Atacama
desert, almost no rain, extreme UV, heat in the valleys; centre (Santiago,
Valparaiso): Mediterranean climate, hot dry summers (heat above 35 C
inland, coastal low cloud "camanchaca/nubosidad costera" burning off by
midday), wet winters with frontal systems and atmospheric rivers; south:
cool, wet, wind. Right now (2026-12-22) the DMC feed carries extreme-heat
alerts for the north and Valparaiso coast. What matters: heat, UV, wildfire
smoke in summer in the central zone, frontal rain and wind in winter, the
Andean "puelche" and "raco" winds. Models: DMC runs WRF (read: 4 zones with
nests of 36/12/4 km, GFS-driven, 08:00 and 20:00 local) but publishes it only
as graphics and a token-protected JSON time series; practically ECMWF and GFS
carry the forecast. Weak spots: coastal low cloud (coarse models miss the
timing of burn-off), steep Andes terrain, valley inversions.

## 2. Models

Open-Meteo `models=` ids were each checked with one request at Sao Paulo
(and, where noted, Buenos Aires or Mexico City) on 2026-12-22. "meta" is the
id for `/data/<meta>/static/meta.json`; ids ending without a suffix like
`cmc_gem_gdps` are stale there (last run 2026-05-26), the current ones are
the spatial-folder names (`cmc_gem_gdps_15km`, `cmc_gem_rdps_10km`,
`cmc_gem_geps`), all verified fresh (run of 2026-12-22 00 or 06 UTC).

| Suggested id | Name | Operator | Kind | Grid km | Domain | Horizon / update | Open-Meteo id (verified) | Official endpoint | Licence | Priority |
|---|---|---|---|---|---|---|---|---|---|---|
| `ecmwf_ifs`, `ecmwf_aifs`, `ecmwf_ens`, `gfs`, `gefs`, `icon_global`, `arpege_world`, `ukmo_global` | already in models.toml | ECMWF, NOAA, DWD, MF, Met Office | global | 9 to 25 | global | as today | yes (all work at Sao Paulo) | n/a | as today | **must** (the real backbone for South America) |
| `gem_global` | GEM GDPS | Environment Canada (ECCC) | NWP | 15 | global | 10 d, 00/12 UTC | `models=gem_global` yes; meta `cmc_gem_gdps_15km` | ECCC MSC Datamart | Open Government Licence Canada (read) | **nice** (fourth independent global deterministic; TOML only) |
| `gem_global_ensemble` | GEM GEPS | ECCC | ensemble | about 39 | global | 16 d (read), 00/12 UTC | ensemble API `gem_global_ensemble` yes, 21 series (verified at Sao Paulo); meta `cmc_gem_geps` | MSC Datamart | OGL-Canada (read) | **nice** (adds spread where only ECMWF/GFS ensembles exist; TOML only) |
| `gem_regional` | GEM RDPS | ECCC | NWP | 10 | North America incl. Mexico | 84 h, 4 runs/day | `gem_regional` yes at Mexico City, Puerto Vallarta, Tijuana (data to 2026-12-25 18 UTC); no data at Sao Paulo/Buenos Aires; meta `cmc_gem_rdps_10km` | MSC Datamart | OGL-Canada (read) | **nice** for Mexico (TOML only) |
| `rrfs_na` | RRFS North America (prototype) | NOAA/NCEP | NWP, convection-allowing | about 3 | North America; checked: covers Mexico City, Merida, Cancun, Guadalajara, Monterrey; no data at Acapulco, Guatemala City, Panama (so roughly north of 17 N) | 84 h at the checked point, 4 runs/day (update 21600 s) | `models=ncep_rrfs_north_america` yes at Mexico City; meta `ncep_rrfs_north_america` fresh | NOAA open data (AWS `noaa-rrfs-pds`, not checked) | US public domain | **must** for central/northern Mexico (only convection-allowing model there; TOML only). Caveat: NOAA runs it as an experimental prototype, expect changes |
| `gfs_hrrr`, `ncep_nbm_conus` | HRRR, NBM | NOAA | NWP / blend | 3 | CONUS | 48 h / 264 h | yes at Monterrey and Tijuana; no data at Mexico City or Puerto Vallarta | NOAA | public domain | skip for Mexico: only the far north is covered, the US agents list them; use only as a border-city extra |
| `smn_ar_wrf` | WRF-ARW 4 km (SAP.SMN-DET) | SMN Argentina | NWP, convection-permitting | 4 (Lambert, 1249 x 999 points, centre 35 S 65 W) | southern South America: Argentina, Chile, Uruguay, Paraguay, parts of Bolivia and Brazil; estimated bbox about 53 S to 17 S and 92 W to 38 W, from the stated 4 km spacing, 1249 x 999 points and centre 35 S 65 W (**an estimate, confirm from the lat/lon arrays in a file**) | 72 h, runs 00/06/12/18 UTC (06 and 18 added 2023-06); a 06 UTC run was complete about 2.6 h after nominal time (observed 2026-12-22) | **no** | AWS open data bucket `s3://smn-ar-wrf` (us-west-2), also plain HTTPS `https://smn-ar-wrf.s3.amazonaws.com/DATA/WRF/DET/{yyyy}/{mm}/{dd}/{HH}/WRFDETAR_01H_{yyyymmdd}_{HH}_{lead:03d}.nc`; NetCDF4/HDF5 (verified file magic), one file per lead hour, about 37 MB each, so a point read needs HTTP range requests into HDF5 or a heavy download; also `10M` (precip every 10 min) and `24H` (Tmax/Tmin) files. No key. Since 2025-11-17 initialised from SMN's own LETKF analysis (before: GFS). Variables: T2m, RH2m, 10 m wind speed/direction, surface pressure, precipitation (1 h and 10 min), long/short-wave radiation, soil T/moisture, freezing level, daily Tmax/Tmin (T2m, wind and Tmax/Tmin calibrated against stations). **No cloud cover, gusts, CAPE or weather code**: a chain needs `fill` models for those | CC BY 2.5 Argentina (AWS registry). Attribution: "Servicio Meteorologico Nacional de Argentina"; registry asks to cite the dataset and gives contact odp-aws@smn.gov.ar | **must** for Buenos Aires, Cordoba, Santiago de Chile, Montevideo, Asuncion (only open regional model in the region with a clear licence); needs a new adapter family (HDF5 range reads or a regridding step) |
| `cptec_wrf_7km` | WRF 7 km South America | CPTEC/INPE | NWP | 7 | South America ("ams") | about 7.5 d (last file seen +180 h), 00 UTC run listed (12 UTC not checked); 00 UTC run posted by about 07:05 (server clock, time zone not stated) | no | `https://dataserver.cptec.inpe.br/dataserver_modelos/wrf/ams_07km/brutos/{yyyy}/{mm}/{dd}/{HH}/WRF_cpt_07KM_{yyyymmddHH}_{valid yyyymmddHH}.grib2` (listing 200, fresh today); one GRIB2 per valid time (about 200 MB for the checked file), `.grib2.idx` here is a binary GrADS index, **not** a wgrib2 text index, so byte-range subsetting means scanning GRIB headers; HTTP range requests are accepted (verified `accept-ranges: bytes`). No key | no licence text found on the server or on the INPE pages I read; treat as "cite CPTEC/INPE" and ask INPE before depending on it | **nice** (Brazil only; heavy files; no verification of skill) |
| `cptec_eta_8km` | Eta 8 km South America | CPTEC/INPE | NWP | 8 | South America | file names run to +11 d; 00 UTC run listed (00 UTC posted about 08:08 server time) | no | `.../dataserver_modelos/eta/ams_08km/brutos/{yyyy}/{mm}/{dd}/{HH}/Eta_ams_08km_{init}_{valid}.grib2` (about 81 MB per valid time, listing 200); also `ams_40km`, `rjsp_01km` (1 km Rio-Sao Paulo, not checked in depth) | as above, unconfirmed | **nice** (Eta is the CPTEC regional workhorse for Brazil's cold fronts and convection; same heavy-file problem) |
| `cptec_brams_8km` | BRAMS 8 km | CPTEC/INPE | NWP | 8 (also 5 and 20 km folders) | South America | file names to +8 d | no | `.../dataserver_modelos/brams/ams_08km/brutos/...` | as above | **skip** for now (overlaps WRF/Eta, same cost) |
| `cptec_bam` | BAM TQ0666L064 (about 20 km) | CPTEC/INPE | NWP global | about 20 | global | file names to +11 d | no | `.../dataserver_modelos/bam/TQ0666L064/brutos/...` GRIB2 + GrADS ctl | as above | **skip**: INPE says MONAN is "significantly superior" and BAM is kept only temporarily |
| `monan_10km` | MONAN (MPAS dynamical core, INPE physics) | INPE | NWP global, variable-resolution grid | about 10 (near uniform) | global | 11 d, 2 runs/day (00 and 12 UTC per INPE; only the 00 UTC run of 2026-12-22 seen, posted 06:26 server time); 3-hourly output | no | `https://dataserver.cptec.inpe.br/dataserver_modelos/monan/10km/brutos/{yyyy}/{mm}/{dd}/{HH}/MONAN_DIAG_G_POS_GFS_{init}_{valid}.00.00.x5898242L55.nc` (verified listing). **Unstructured MPAS mesh NetCDF, about 5.1 GB per output time** (name says GFS-initialised): not usable by point reads without a mesh-aware reader or INPE regridded products. Folders `03km` and `05km` exist but showed no entries | none stated | **nice / watch**: INPE announced it 2026-09-04 as operational (the first delivery is global 10 km); a 5 km regional model and a 0 to 6 h nowcast are announced for later, no dates. Re-check in 6 months. Not worth an adapter until INPE publishes a regular-grid product |
| `smn_mx_municipal` | SMN Mexico municipal forecast 48 h (hourly) and 3-day (daily) | SMN/CONAGUA | MOS-like post-processed (source model not stated; SMN runs WRF about 7 km, read) | per municipality (about 2,400 points with lat/lon) | Mexico | 48 h hourly, updated hourly at :15 (stated on the SMN page); the file I fetched had a 12:30 UTC timestamp at 13:42 UTC | no | `https://smn.conagua.gob.mx/tools/GUI/webservices/index.php?method=3` (hourly, gzip, **about 7.5 MB compressed, about 100 MB JSON for the whole country**; verified 200), `method=1` (daily, my one attempt did not return a body, not confirmed). Fields: `temp`, `hr`, `dpt`, `velvien`, `dirvieng`, `raf` (gust), `prec`, `probprec`, `desciel`, `hloc`, `lat`, `lon`, `nmun`, `nes`. No key | not stated on the page; contact ventanillaunica.smn@conagua.gob.mx; keep attribution to SMN-CONAGUA | **nice** (a rare official MOS-like product with gusts and rain probability; the national-file size and no per-point query make it costly: fetch once an hour and index) |
| `inmet_forecast` | INMET municipal forecast (text) | INMET | official text forecast | per municipality (IBGE geocode) | Brazil | daily, 7 d, by period (morning/afternoon/night) | no | `https://apiprevmet3.inmet.gov.br/previsao/{geocode}` (verified 200 JSON for 3550308 Sao Paulo; Tmax/Tmin, wind direction and class, text summary, icon; no hourly) | public use with source credit (feed header says public domain, "reproducible citing the source"; read) | **skip** for chains (daily text, no hourly), maybe useful as a "what INMET says" line |
| `cptec_city_xml` | CPTEC city forecast XML | CPTEC/INPE | official text forecast | per city | Brazil | 4 days, daily Tmax/Tmin + UV | no | `http://servicos.cptec.inpe.br/XML/cidade/{id}/previsao.xml` (verified 200; ISO-8859-1; ids via `/XML/listaCidades?city=`), http only | none stated | **skip** (daily only; the same data is proxied by BrasilAPI) |
| DMC WRF | WRF 36/12/4 km | DMC Chile | NWP | 4 (zone nests) | 4 zones (north, centre, south, austral) | 5 d, 08:00 and 20:00 local (read) | no | none open: station time series JSON at `https://climatologia.meteochile.gob.cl/application/servicios/...` need a user and token (verified: unauthenticated call answers HTTP 200 with a JSON "tiene que indicar el usuario y un token valido"); registration is on the DMC climate-services site (read) | not found | **skip** until DMC offers open files; an e-mail asking for model GRIB access is the cheap next step |
| SMN Mexico WRF | WRF about 7 km | SMN Mexico | NWP | 7 (read) | Mexico | 7 d (read) | no | none open found (only web viewers: thermodiagrams, SIPROMAT; e.g. `https://smn.conagua.gob.mx/tools/GUI/modelos/termodiagramas/` answers 200) | n/a | **skip**: no data endpoint; the municipal JSON above is the open product |

Long range (all four countries): ECMWF EC46 and SEAS5 already work through
Open-Meteo's seasonal API (verified: `models=ecmwf_seas5` and `ecmwf_ec46`
accepted at Sao Paulo; `ncep_cfsv2` is not a valid id there, so CFSv2 is not
available through Open-Meteo). Regional extras, none needed for the page but
good context:

- CPTEC seasonal (BAM-1.2, 15-member ensemble mean, 3-month and monthly
  anomalies against 1981 to 2010) at `https://dataserver.cptec.inpe.br/dataserver_sazonal/` and subseasonal (11 members, weekly/14/21/30
  day anomalies, 1999 to 2018 climatology) at `.../dataserver_subsaz/`, GrADS
  binary + ctl, README files verified; web pages `https://sazonal.cptec.inpe.br/`
  and `https://subsazonal.cptec.inpe.br/` answer 200. Priority **skip**
  (anomaly maps only, GrADS binary).
- Regional climate outlook forums (read, not checked): the South American
  southern-cone forum (COSR-SSA) and CIIFEN for the Pacific coast; they
  publish PDF outlooks, not machine-readable data. Priority **skip**.

## 3. Suggested forecast chains

Weatherfur's rule: best local first, global last. Ids in `monospace` that
exist today are from models.toml; new ones are named in section 2.

| Sub-region | Chain (first tried first) | Notes |
|---|---|---|
| Mexico, centre and north (Mexico City, Guadalajara, Monterrey, Merida, Cancun) | `rrfs_na` -> `gem_regional` -> `ecmwf_ifs` -> `gfs` -> `icon_global` | RRFS and RDPS are limited-area (use `edge_deg`): RRFS stops near 17 N. Medium range (beyond 84 h) falls through to ECMWF. Optional `smn_mx_municipal` first for hours 0 to 48, once the adapter exists. Mexico City: elevation 2240 m, check that Open-Meteo's elevation downscaling is on |
| Mexico, south and Pacific coast (Acapulco, Oaxaca, Chiapas) | `gem_regional` (verified at Puerto Vallarta) -> `ecmwf_ifs` -> `gfs` -> `icon_global` | RRFS has no data at Acapulco. Tropical cyclones: show NHC (section 4) |
| Brazil (Sao Paulo, Rio, Brasilia, Curitiba, Porto Alegre, Recife, Salvador) | `ecmwf_ifs` -> `icon_global` -> `gfs` -> `arpege_world` -> `ukmo_global` | No open regional model in Open-Meteo. Optional later: `cptec_eta_8km` or `cptec_wrf_7km` as first element if INPE confirms licence and a lighter format. Add `gem_global_ensemble` and the ECMWF/GFS ensembles for spread, since convection timing is the main uncertainty |
| Argentina (Buenos Aires, Cordoba, Rosario, Mendoza, Patagonia) | `smn_ar_wrf` -> `ecmwf_ifs` -> `icon_global` -> `gfs` | `smn_ar_wrf` lacks cloud, gusts, CAPE and weather code: set `variables_missing` and `fill` from ECMWF. Horizon 72 h, then ECMWF takes over |
| Chile (Santiago, Valparaiso, Concepcion, Punta Arenas, north) | `smn_ar_wrf` (covers about 17 S southwards and out to the Pacific, includes Santiago; confirm domain) -> `ecmwf_ifs` -> `icon_global` -> `gfs` -> `arpege_world` | Coastal low cloud and the Andes are the weak spots: prefer ECMWF for cloud. Northern Chile (Arica, Antofagasta) is probably at or past the SMN-AR domain edge: global only |
| Long range (all) | existing EC46 / SEAS5 path | no change |

## 4. Official warnings

All checked 2026-12-22.

| Country | Service and feed | Format | Coverage and addressing | Key? | Licence | Update | Language | Verified |
|---|---|---|---|---|---|---|---|---|
| Mexico | SMN/CONAGUA `https://smn.conagua.gob.mx/tools/PHP/feedsmn/cap.php` (WMO register OID 2.49.0.0.484.0, Alert Hub id `mx-smn-es`) | Atom feed; each entry links to a CAP 1.2 XML in `/tools/PHP/feedsmn/FILES/xml_cap/avisossmn-{lluvias,frentefrio,ciclontropical}-<date/id>_cap.xml` | Whole country. Areas are state abbreviations in `areaDesc` (e.g. "DGO, SIN") **plus CAP polygons**; so point-in-polygon is the way. Types seen: rain (`lluvias`), cold front, tropical cyclone. 509 entries in the 327 KB feed, i.e. it includes history, filter on `expires` | none | CC BY 4.0 (stated in the feed's `rights`) | on issue; feed `updated` 07:35 local the day I read it | es-MX | 200 `application/xml`; CAP sample read: severity Moderate, effective/expires with -06:00 offset, `parameter` blocks (author, reviewer), Google region parameter |
| Mexico | NHC for Atlantic and East Pacific tropical cyclones: `https://www.nhc.noaa.gov/CurrentStorms.json`, RSS `https://www.nhc.noaa.gov/index-at.xml` and `index-ep.xml`, GIS RSS `gis-at.xml`/`gis-ep.xml`, GIS data index `https://www.nhc.noaa.gov/gis/` | JSON, RSS, shapefile/KMZ | basin-wide, per storm: cone, track, watches/warnings | none | US government public domain | per advisory (3 or 6 h); out of season now (`activeStorms: []`) | en, es | all 200 |
| Brazil | INMET `https://apiprevmet3.inmet.gov.br/avisos/rss` (WMO id `br-inmet-pt`; the register still lists an older `alert-as.inmet.gov.br` URL that **resets the connection from here, do not use**) | RSS 2.0; each item links to a full **CAP 1.2** XML at `https://apiprevmet3.inmet.gov.br/avisos/rss/{id}`; the same data as JSON at `https://apiprevmet3.inmet.gov.br/avisos/ativos` (`hoje` and `futuro` lists with GeoJSON polygon, IBGE municipality list and `geocodes`, severity colour) | Whole country (the channel says "Avisos atuais na America do Sul"); by IBGE geocode and polygon. Severity words: Perigo Potencial (yellow), Perigo (orange), Grande Perigo (red). Events seen today: Tempestade, Chuvas Intensas, Baixa Umidade. | none | feed header: "public domain" and "may be reproduced citing the source" | 174 KB RSS / 279 KB JSON at the time; changes as INMET issues | pt-BR | 200 both; CAP sample read (sender `info.aviso@inmet.gov.br`, urgency/severity/certainty, onset/expires with -03:00, municipalities in a `parameter`). The 404 at `/avisos/cap/{id}` shows the CAP route is `/avisos/rss/{id}` |
| Brazil | Defesa Civil (SEDEC/MIDR, IDAP, the "Defesa Civil Alerta" platform) `https://idapfile.mdr.gov.br/idap/api/rss/cap` (`br-sedec-pt`) | Atom feed with CAP 1.2 **embedded** in each entry | Whole country, issued by state and municipal civil-defence offices (e.g. "Defesa Civil Estadual do Rio Grande do Sul": storm, wind, hail, flood, landslide); IBGE geocodes in the CAP | none | none stated | HTTP header says nginx caches for 5 minutes; third parties report about 12 h retention and a feed of about 38 MB (read, **I did not download the full feed**) | pt-BR | 200 `application/rss+xml`, first 1.5 KB read |
| Argentina | SMN `https://ssl.smn.gob.ar/CAP/AR.php` (WMO id `ar-smn-es`) | RSS 2.0, one CAP 1.2 XML per warning: `https://ssl.smn.gob.ar/feeds/CAP/avisocortoplazo/{yyyy_mm_dd_hhmm}_cap_es.xml` | Whole country. `areaDesc` lists provinces and departments ("CORRIENTES: CONCEPCION - EMPEDRADO - ...") and each area has a **polygon** (lat,lon pairs). About 97 recent items (146 KB). Colour in the headline ("AVISO NARANJA POR TORMENTAS SEVERAS...") and CAP severity (Severe = orange) | none | CC BY 4.0 (feed copyright line) | per issue; short-term warnings also in a small feed `https://ssl.smn.gob.ar/feeds/CAP/avisocortoplazo/rss_acpCAP.xml` (3.4 KB, 200) | es | 200 both. **Time-zone trap, observed:** `sent` reads `13:19:00-03:00` while the feed's own pubDate was 13:32 GMT, so the values are UTC with a wrong "-03:00" label; subtract nothing from the number, ignore the offset. The root `ssl.smn.gob.ar/` and `www.smn.gob.ar` sit behind a Cloudflare challenge (HTTP 403 "Just a moment" to a script); the `/CAP/` and `/feeds/` paths answered normally, but this can change |
| Chile | DMC `https://archivos.meteochile.gob.cl/portaldmc/rss/rss.php` (`cl-meteo-es`) | RSS 2.0 ("Sistema de Alerta Temprana", generator SIDAT); each item links to a CAP 1.2 XML `.../rss/meteochile_{A684-11_2026}_cap.xml` | Whole country. Three levels: Aviso (CAP Minor/Moderate), Alerta, Alarma. Per-area polygons with names like "Antofagasta: Precordillera Salar"; many areas in one alert. Event codes (OET-nnn). 9 items now (9 KB feed), e.g. "Aviso A684-11/2026 [Actualizacion]: Altas Temperaturas" and "Alerta AA211-2/2026 extreme heat" | none | feed says "public domain" | on issue; updates re-use the number with a suffix (`-11`) and `msgType` Update with `references` | es-CL | 200 both; CAP sample read (22 KB, one alert with about 10 polygons) |
| Chile | SENAPRED (civil protection, SAE cell-broadcast alerts) | no official CAP or API found | scrapers exist (read: web pages `senapred.cl/alertas`, `/eventos`) | n/a | n/a | n/a | es | **not confirmed**: do not rely on it |
| Regional aggregator | Google/WMO Alert Hub source registry `https://alert-hub-sources.s3.amazonaws.com/json` (verified 200, 172 KB) | JSON with `sourceId`, `capAlertFeed`, status (`operating`) for each authority | lists the 6 feeds above for AR, BR (INMET, SEDEC, a university observatory `br-obsis-pt`), CL, MX | none | per source | when a source changes | | verified: the current URLs of all four national feeds match what I tested |

Notes for the parser (all four national feeds are CAP 1.2 with polygons, so
one adapter serves all, and the Australian and other regions will probably use
the same): match by polygon first; fall back to IBGE geocode (Brazil) or the
`areaDesc` text (Argentina, Mexico, Chile) only for display. Respect `expires`.
Keep the original language and add a short translated label per hazard kind
(`thunderstorm`, `heat`, `wind`, `rain`, `cold`, `tropical_cyclone`) like
`TYPES` in `app/dwd/warnings.py`. Severity maps cleanly from CAP
severity (Minor/Moderate/Severe/Extreme).

## 5. Keeping up

| Operator | What to watch | Machine-readable? | URL / how |
|---|---|---|---|
| Open-Meteo (all `openmeteo` models) | releases and model changes | yes (poll) | `https://github.com/open-meteo/open-meteo/releases.atom` (verified 200 Atom); model update page `https://open-meteo.com/en/docs/model-updates` (200, HTML); `https://status.open-meteo.com/` (200). Also poll each model's `meta.json` (`last_run_initialisation_time`): this caught a real case today, the old ids `cmc_gem_gdps` and `cmc_gem_rdps` are stale since 2026-05-26 while `cmc_gem_gdps_15km` and `cmc_gem_rdps_10km` are fresh. `bom_access_global`'s meta is also stale (last run 2025-06); not my region but worth a check in the Oceania report |
| SMN Argentina, WRF data | new variables, grid or initialisation changes | partly | Documentation has a "Novedades" page (`https://odp-aws-smn.github.io/documentation_wrf_det/Novedades/`, verified; latest entries 2025-11-17 initial-condition change, 2023-09 freezing level, 2023-06 06/18 UTC runs) and a "Suscripcion a novedades" page (`.../Suscripcion_a_novedades/`): a form that adds you to an e-mail distribution list (**e-mail only, someone has to subscribe**). The AWS registry entry changes are visible as a GitHub Atom feed `https://github.com/awslabs/open-data-registry/commits/main/datasets/smn-ar-wrf-dataset.yaml.atom` (verified 200) and the registry's `https://registry.opendata.aws/rss.xml` (200). A cheap health check is listing the bucket with `list-type=2&prefix=DATA/WRF/DET/{today}/` and testing for the expected `...070.nc`..`072.nc` keys. Contact: odp-aws@smn.gov.ar. Note: the registry page says two runs a day while the bucket has four, so the registry text lags the data |
| SMN Argentina, warnings | feed URL change, Cloudflare challenge on the host | partly | Alert Hub JSON (below) for the URL; a daily test fetch of `CAP/AR.php` for status 200 and well-formed XML. No news feed reachable (the main site answers 403 to scripts) |
| CPTEC/INPE (CPTEC, MONAN, Eta, WRF, BAM) | directory moves (April 2026: `ftp.cptec.inpe.br/modelos/tempo/...` now redirects into `dataserver.cptec.inpe.br/dataserver_modelos/...`), model retirement (BAM), MONAN regional/nowcast launch | partly | INPE news as Atom: `https://www.gov.br/inpe/pt-br/assuntos/ultimas-noticias/RSS` and `https://www.gov.br/inpe/pt-br/RSS` (both 200 `application/atom+xml`); directory listings on the dataserver carry last-modified dates and can be polled; the MONAN announcement is at `https://www.gov.br/inpe/pt-br/assuntos/ultimas-noticias/inpe-anuncia-inicio-da-operacao-do-monan-para-previsoes-de-tempo-1` (2026-09-04). No mailing list found |
| INMET | warning feed and API changes | yes (poll) | no change notices found. The API host is undocumented (an Azure API-management developer portal appeared on a related path), so poll `https://apiprevmet3.inmet.gov.br/avisos/rss` daily and alert on non-200 or a schema change. The WMO register still shows the dead `alert-as.inmet.gov.br`, so INMET updates the register slowly: use Alert Hub as the source of truth |
| Defesa Civil (MIDR/SEDEC) | IDAP feed changes | yes (poll) | no notices found; poll the feed's status and `updated` |
| SMN Mexico | web-service changes, new feeds | partly | the web-service page `https://smn.conagua.gob.mx/es/web-service-api` (verified 200) lists the two JSON services and the contact `ventanillaunica.smn@conagua.gob.mx` (e-mail only); no RSS of notices found. Poll the CAP Atom feed's `updated` and the municipal file's size/timestamp. Note that the SMN webservices URL `/webservices/?method=1` moves (301) to `/es/webservices?method=1` while the path in the docs is `/tools/GUI/webservices/index.php?method=3`, so the URLs have already shifted once |
| DMC Chile | feed changes | yes (poll) | no change-notice page found; poll `rss.php`. The RSS carries its own `<generator>SIDAT (appweb)</generator>`. Ask DMC (meteochile@meteochile.cl, address in the feed) to be told of changes |
| NHC | product changes | yes | NHC service change notices are the US-agent report's job (NWS SCN/TIN); NHC RSS index `https://www.nhc.noaa.gov/aboutrss.shtml` (200) |
| WMO / Google Alert Hub | any feed URL change in AR, BR, CL, MX | **yes, the best single watchdog** | poll `https://alert-hub-sources.s3.amazonaws.com/json` daily and diff `capAlertFeed` and `capAlertFeedStatus` for `ar-smn-es`, `br-inmet-pt`, `br-sedec-pt`, `cl-meteo-es`, `mx-smn-es`; the WMO register feed `https://alertingauthority.wmo.int/rss.xml` shows register edits |

## 6. Top 3 for Weatherfur

1. **CAP warnings adapter, one parser for Argentina, Chile, Mexico and
   Brazil (INMET first, Defesa Civil second).** Outside Germany Weatherfur has
   no official warnings at all. All four national feeds are open, keyless,
   CAP 1.2 with polygons, and all answered today. Costs one generic
   CAP-by-polygon adapter plus a hazard-kind map. Handle Argentina's UTC-labelled
   `-03:00` timestamps. NHC is a separate small adapter for Mexico's cyclone season.
2. **Open-Meteo additions that need only a models.toml entry:**
   `rrfs_na` (3 km convection-allowing for central/northern Mexico; verified
   at Mexico City, Guadalajara, Monterrey, Merida, Cancun; mark it
   experimental), `gem_regional` (RDPS 10 km, Mexico, use `meta =
   "cmc_gem_rdps_10km"`), and `gem_global` / `gem_global_ensemble` (use
   `cmc_gem_gdps_15km` / `cmc_gem_geps`) as an extra global voice for South
   America. Do not use the old `cmc_gem_*` meta ids.
3. **SMN Argentina WRF 4 km (`smn_ar_wrf`) as a new native family.** It is the
   only open, clearly licensed (CC BY 2.5 AR), convection-permitting model in
   South America, 4 runs a day, 72 h, covering Argentina, Chile's centre and
   south, Uruguay and Paraguay. It needs a new reader (HDF5 range reads of
   about 37 MB hourly files, or a regrid step) and a `fill` for cloud, gusts
   and weather code. Do this after 1 and 2. Brazil and Chile stay on global
   models until INPE (MONAN regional 5 km, announced) or DMC publish usable
   open files.

## What I could not verify

- SMN Mexico's and DMC Chile's WRF details (read only), and any open file
  access to them.
- Licence terms for CPTEC/INPE model data (none found), for SMN Mexico's
  municipal JSON, and for the Defesa Civil feed.
- MONAN `03km`/`05km` folders (empty listings), 12 UTC runs of the CPTEC
  models and of MONAN, and exactly how many hours Eta and BRAMS run in
  reality (I only saw file names).
- The SMN Argentina WRF domain corners (approximate), and the daily SMN Mexico
  `method=1` response (one attempt returned no body).
- The full IDAP feed size and its retention (third-party figures).
- `https://ssl.smn.gob.ar/dpd/` and `https://www.smn.gob.ar/*` (HTTP 403,
  Cloudflare challenge to a script); `ws.smn.gob.ar` answered 503; the
  mobile API `apimobilecloud.smn.gob.ar` needs a token. None of these is used.
