# East Asia: Japan, Mainland China, Taiwan (research 2026-12-22)

Scope: Japan (JMA), Mainland China (CMA), Taiwan (CWA). Hong Kong and Korea
only where they touch the answers. Written from the point of view of a
forecaster who has worked with JMA, CWA and CMA products.

Verification key: **[v]** = I called it on 2026-12-22 and it answered as
described; **[r]** = read about it (search/page text), not called; **[m]** =
from my own operational knowledge, not re-checked today.

---

## 1. The forecaster's view

### Japan (JMA)

Climate and what matters for a costumed event: a long, hot, very humid summer
(July-September, WBGT above 31 is common in Tokyo/Osaka/Nagoya, heat-stroke
alerts are issued by JMA and the Ministry of the Environment), the **tsuyu**
rainy season (early June to mid July, stationary front, training heavy rain,
senjo kousui-tai "linear rainbands" are the big flood killer), **typhoons**
(July-October, Okinawa to Kanto), localized afternoon thunderstorms with
sudden "guerrilla" rain and gusts, and in winter heavy snow on the Sea of
Japan side (Niigata, Hokuriku, Tohoku, Hokkaido) while the Pacific side is
dry and sunny and cold. Spring has "haru ichiban"/bomb cyclones with strong
wind.

Which models a forecaster uses:

- Short range (0-3 d): **MSM** (5 km, the workhorse), **LFM** (2 km, hourly,
  rapid update, for the next 10-18 h, nowcast-style convection), and the
  **radar nowcasts** (hi-res precipitation nowcast, 250 m, 5-minute update,
  to +60 min, then to +6 h). MSM is weak on the exact timing of linear rain
  bands; the ensembles **MEPS** (5 km, 21 members, 39 h) and the new **LEPS**
  (2 km, 21 members, 21 h, operational since 2026-03-18 [r]) exist because of
  that, they feed the probability of heavy rain.
- Medium range: **GSM** (13 km, to 11 d) and the **GEPS** (one-week
  ensemble). In practice forecasters cross-check against **ECMWF IFS/ENS**,
  which they trust most beyond day 3, especially for typhoon tracks.
- Long range: JMA 2-week temperature probability, 1-month EPS and 3/6-month
  seasonal (JMA/MRI-CPS3), published as maps and probability tables.
- The national go-to for the general public is the **JMA forecast text and
  areal guidance** (weather icon, PoP in 6-h blocks, temperature, weekly
  forecast with A/B/C reliability), available as JSON on the JMA site.

Known biases/weak spots: MSM over-forecasts light rain on the Pacific coast in
cold-air outbreaks, under-resolves snow bands and the Sea of Japan "JPCZ"
convergence zone; sea-breeze fronts around Tokyo Bay and Osaka Bay shift by
30 min to 2 h; MSM has a warm/wet tendency in the tsuyu season on the exact
location of the front.

### Mainland China (CMA)

Climate: enormous. North: dry cold winters (cold waves, dust storms and
sand-dust in spring in the north/northwest, "heavy haze" episodes in winter
in the North China Plain). East/Central: **Meiyu** (mid June to mid July,
Yangtze valley, weeks of rain), then violent heat and humidity in July-August
(Chongqing, Wuhan, Nanjing, Shanghai often 38-40 C). South (Guangdong,
Guangxi, Hainan, Fujian, Zhejiang): the **pre-flood season** (April-June
heavy rain), **typhoons** (June-October) and humid heat. Southwest
(Sichuan/Chengdu): cloudy and humid, night rain, few extremes. Events are
usually in the big cities (Shanghai, Beijing, Chengdu, Guangzhou, Shenzhen,
Hangzhou).

Models a CMA forecaster uses: **CMA-MESO** (3 km, hourly rapid update, the
regional workhorse), **CMA-TRAMS** (3 km, South China and typhoon rain),
**CMA-GFS (GRAPES-GFS)** (12.5 km, 87 levels, 10 d), **CMA-GEPS** (30+1
members, 15 d, 0.25 deg), plus heavy use of **ECMWF IFS** and **ECMWF ENS**,
which is the reference everywhere beyond day 3. Nowcasting: radar mosaic
extrapolation (SWAN). Haze/dust: CUACE and the CMA-CW sand-and-dust system.
Weak spots: CMA-GFS is a good global model but the open forecast products are
only 3-hourly; there is no open regional model, and typhoon rain bands and
the Meiyu front are the main error sources for every model. Long range: CMA
climate centre (BCC-CPS) monthly/seasonal outlooks, not openly machine
readable.

Reality for Weatherfur: **mainland China has no accessible regional model and
no machine-readable public forecast with terms of use.** The realistic chain
is ECMWF/ICON/GFS plus CMA-GFS as a cross-check.

### Taiwan (CWA, formerly CWB)

Climate: subtropical to tropical, steep terrain (3952 m Yushan within 50 km
of the sea). Winter: north-east monsoon, grey drizzle in Taipei, dry and
sunny in the south and west. Spring: **plum rain** (Meiyu, May-June). Summer:
hot (33-36 C), humid, daily **afternoon thunderstorms** in the mountains and
Taipei basin, and **typhoons** (July-October, the island is hit on average
3-4 times a year, sea and land warnings with area-specific closures: "typhoon
day off"). Terrain produces strong rain gradients on a 10 km scale.

Models a CWA forecaster uses: the CWA **WRF** regional models (15 km and 3 km,
"WRF_D"), the typhoon model **TWRF** (hourly output to 126 h, four runs a
day), **TGFS** (global, 0.25 deg, 384 h) and the **ensembles** (TEPS, TWRF-EPS
[m]), with **ECMWF IFS** as the external reference and JMA/NCEP as typhoon
track guidance. The public product is the **township forecast** (22 counties,
each with its districts, 4-day hourly/3-hourly and 7-day 12-hourly) that CWA
issues through its open-data channels. That is the local gold standard;
forecasters edit it by hand around typhoons.

Weak spots: terrain-forced convection in summer; WRF precipitation timing on
the windward side during north-east monsoon; track error for slow/looping
typhoons.

### What matters for a costumed event, ranked for the region

1. Heat plus humidity (WBGT) in summer: Japan, Taiwan, South and East China.
   Apparent temperature and dew point matter more than air temperature.
2. Typhoons: a hard cancel/evacuate threshold. Needs RSMC Tokyo / CWA / CMA
   typhoon advisories shown, not only a model rain value.
3. Heavy rain and thunderstorms (tsuyu, Meiyu, plum rain, afternoon storms).
4. Winter: snow on the Sea of Japan side, cold waves in North China, wind.
5. Air quality: haze, dust (China, spring Japan/Korea "kosa") and UV.
   Not covered by the weather models and out of scope here.

---

## 2. Models

Open-Meteo checks: one small request per model on 2026-12-22 (HTTP 200
unless noted), at Tokyo, Sapporo, Naha, Shanghai, Guangzhou, Beijing, Chengdu,
Taipei, Seoul, Jakarta. `meta.json` read from
`https://api.open-meteo.com/data/<meta>/static/meta.json` (HTTP 200).

| Suggested id | Name | Operator | Kind | Grid | Domain (S,W,N,E) | Horizon / update | Open-Meteo id | Official endpoint | Licence | Priority |
|---|---|---|---|---|---|---|---|---|---|---|
| `jma_msm` | MSM (Meso-Scale Model) | JMA | nwp | 0.05 deg (~5 km) | 22.4, 120.0, 47.6, 150.0 (meta.json BBOX) | 78 h on the 00/12 UTC runs, 39 h on the other 3-hourly runs; 8 runs/day [m]; OM `update_interval` 3 h, hourly steps. Meta 2026-12-22: init 09:00 UTC, available 12:30 UTC (3.5 h latency) | **yes**: `jma_msm`, `meta = jma_msm` [v]. Tokyo, Sapporo, Naha, Shanghai, Taipei, Seoul answer; Guangzhou, Beijing, Chengdu, Jakarta and Hengchun (22.0 N) and Fuzhou (26 N, 119.5 E) are outside [v]. Variables there: temperature, humidity, dew point, apparent temp, precipitation/rain/snowfall, weather code, pressure, cloud cover, low cloud, 10 m wind, shortwave radiation; **no** gusts, visibility, CAPE, UV, rain probability [v] | JMBSC (paid, GRIB2) or Kyoto Univ. RISH (research only, irregular, see 5); no free JMA download of MSM files [r] | JMA: Public Data Licence v1.0; credit "出典: 気象庁ホームページ" and say it was processed [r]. Open-Meteo page says "limited version of data" | **must** (Japan, Okinawa, Taipei, Shanghai-Korea edge) |
| `jma_gsm` | GSM (Global Spectral Model) | JMA | nwp | 0.5 deg at Open-Meteo (the model itself is ~13 km, TL959 [m]) | global | 11 d, 6-hourly steps (interpolated to hourly), run every 6 h; meta 2026-12-22: init 00:00, available 09:35 UTC | **yes**: `jma_gsm`, `meta = jma_gsm` [v]; all 168 h non-null everywhere I tested; no shortwave, gusts, visibility, CAPE | JMBSC (paid) / RISH | as above | nice (typhoon-track cross-check, not an hourly chain model) |
| `jma_seamless` | MSM merged with GSM | JMA via OM | nwp | 5 km then 55 km | global | 11 d | **yes**: `jma_seamless` [v] (all 168 h non-null at all 10 points) | none | as above | skip (a Weatherfur chain does the merging itself) |
| `jma_lfm` | LFM (Local Forecast Model) | JMA | nwp | 2 km | Japan | hourly runs, 10-18 h [m] | **no** (`jma_lfm` meta 404 [v]) | JMBSC only; LFM model-level GPV from 2026-03-17 [r] | JMA | skip: no open access |
| `jma_meps` / `jma_leps` | MEPS 5 km 21 mem 39 h; LEPS 2 km 21 mem 21 h, 4 runs/day (00/06/12/18), 3-hourly output | JMA | ensemble | 5 / 2 km | Japan | see left | **no** (`jma_meps`, `jma_msm_ensemble` meta 404 [v]) | JMBSC / JMA cloud only; LEPS "detail set" only from the JMA cloud [r] | JMA | skip: no open access |
| `jma_geps` | GEPS (one-week global EPS) | JMA | ensemble | ~27 km [m] | global | 11 d [m] | **no** (7 candidate ids rejected by the ensemble API: `jma_geps`, `jma_gepsl`, `jma_gsm_ensemble` and others) [v] | JMBSC | JMA | skip: use ECMWF ENS/GEFS |
| `cma_grapes_global` | CMA-GFS (GRAPES-GFS) | CMA | nwp | 0.125 deg (~12.5 km), 87 levels [r WIS2] | global (-89.94..89.94, -180..179.88) | 10 d on 00/12 UTC, 5 d on 06/18 UTC [r WIS2]; OM: 3-hourly, update 6 h. I saw 127 hourly values from 00 UTC after the 06 UTC run (~5.3 d). Meta: init 06:00 UTC, available 13:26 UTC (**7.5 h latency**) | **yes**: `cma_grapes_global`, `meta = cma_grapes_global` [v]; temp, humidity, wind **with gusts**, visibility, CAPE, cloud, radiation, weather code all non-null; no UV, no rain probability | WIS2 node of CMA `wis2node.wis.cma.cn` (see 5), MQTT notifications + GRIB2 via Global Cache [r]. CMA's own data.cma.cn needs registration and is rate-limited; Open-Meteo says it is "heavily overloaded" [r] | CMA: no licence stated on the WIS2 record (`rights` empty) [v]; attribute "CMA" | nice (the only CMA model that is reachable; good Chinese cross-check) |
| `cma_geps` | CMA-GEPS v1.3 | CMA | ensemble | 0.25 deg | global | 15 d, 30 perturbed + control, 00/12 UTC [r] | **no** (`cma_geps`, `cma_grapes_global_ensemble`, `cma_grapes_geps` rejected [v]) | WIS2 (topic `cache/a/wis2/cn-cma/data/core/weather/prediction/forecast/medium-range/probabilistic/global`) [r] | not stated | skip for now: heavy to ingest, ECMWF ENS covers it |
| `cma_meso` / `cma_trams` | CMA-MESO 3 km, CMA-TRAMS 3 km (South China, typhoon) | CMA | nwp | 3 km | China / South China | hourly rapid update [m] | **no** (meta 404 [v]) | none public [m] | n/a | skip: not accessible |
| `cwa_township` | Township forecast (human-edited / blended product) | CWA | mos-like | per district (368 towns) | Taiwan incl. islands | **hourly** temperature, dew point, humidity, apparent temperature, comfort index; **3-hourly** wind, direction, 3-h precipitation probability, weather phenomenon text, to +4 d (3-day file, 56 time steps from 2026-12-22 18:00 to 12-26 15:00 [v]); 7-day file at 12-h steps (15 steps [v]); refreshed several times a day (file Last-Modified 2026-12-22 10:41 UTC [v]) | **no** (not a model) | keyless public S3: `https://cwaopendata.s3.ap-northeast-1.amazonaws.com/Forecast/F-D0047-061.json` (Taipei City, 3 d, 963 kB, HTTP 200 [v]); `F-D0047-063.json` (Taipei 7 d, 600 kB [v]). 48 `F-D0047-*.json` files in the bucket, one per county and span (001..096, odd 3-day / 7-day pairs) [v]. Keyed API: `https://opendata.cwa.gov.tw/api/v1/rest/datastore/F-D0047-061?Authorization=CWA-...` (HTTP 401 without a key [v]) | Taiwan Government Open Data Licence v1 (AWS registry) [v-read]; credit "提供機關/交通部中央氣象署 [data name]" [r] | **must** for Taiwan (needs a new family `cwa_township`, small JSON, no key) |
| `cwa_wrf_3km` | WRF 3 km (WRF_D, M-A0064) | CWA | nwp | 3 km, 1158 x 673, Lambert | 14.02-32.12 N, 105.25-140.91 E [v] (json metadata) | 4 runs/day (00/06/12/18), **6-hourly** files 000, 006 ... 084 only (15 files) [v]. Operational model is hourly to 84 h [r] but the open files are not | **no** | keyless S3 `.../Model/M-A0064-006.grb2` etc. HEAD of -000: HTTP 200, 180.8 MB **per forecast hour**, Last-Modified 2026-12-22 10:48 UTC [v]. Metadata JSON next to each file (`InitialTime`, `ForecastHour`) [v] | CWA open-data rules / Taiwan Open Data Licence [r] | skip for the chain (6-hourly, 180 MB a step); nice for a Taiwan map layer only |
| `cwa_wrf_15km` | WRF 15 km (M-A0061) | CWA | nwp | 15 km | larger | same 15 files as above [v] | **no** | same S3 | same | skip |
| `cwa_tgfs` | TGFS global 0.25 deg (M-A0060) | CWA | nwp | 0.25 deg, 1440 x 721 [v] | global | 52 files to 384 h [v], 6-hourly init | **no** | same S3 | same | skip (ECMWF/GFS already cover) |
| `cwa_twrf` | TWRF typhoon model | CWA | nwp | 3 km nests [m] | West Pacific | 126 h hourly [r] | **no** | not in the public bucket's Model/ list (only M-A0060/61/64 as GRIB2 there [v]) | n/a | skip: no open files seen |
| `kma_gdps`, `kma_ldps` | KMA global 12 km / Korea 1.5 km | KMA | nwp | | global / Korea | | ids accepted by the forecast API but **every hour null since 2026-03-31/04-01**: meta last run `kma_gdps` 2026-04-01 01:10, `kma_ldps` init 2026-03-31 12:00; at 10 locations `temperature_2m` non-null count = 0/168 [v]. `kma_seamless` also all null [v] | | | skip: stale at Open-Meteo; re-check later |
| (already in catalogue) | ECMWF IFS/AIFS/ENS, GFS/GEFS, ICON global | | | | | | in `models.toml` | | | **must** as the global backbone: ECMWF is the reference every forecaster in all three countries checks first |

Long range (weeks to a season):

| Product | Where | Machine-readable? | Priority |
|---|---|---|---|
| ECMWF EC46 / SEAS5 (already built) | existing | yes | must (keep) |
| JMA/MRI-CPS3 seasonal and JMA 1-month EPS | GPV via JMBSC (paid) [r]; JMA seasonal maps on the JMA site (HTML/PNG); Copernicus C3S multi-system seasonal includes the JMA system [m], free with a CDS account | maps only from JMA; GRIB via C3S | nice, later |
| JMA 2-week/1-month temperature probability CSV | linked from the JMA developer page as `csv_k2w.php` / `csv_k1.php`; **the old URL answers 404 on 2026-12-22 [v]**, new location not found | would be ideal (per-region probabilities) | nice, find the new URL |
| CMA climate outlooks (BCC-CPS), CWA seasonal | CMA/CWA websites, Chinese, no feed found | no | skip |

Other useful data (not models) found while checking:

- JMA forecast JSON: `https://www.jma.go.jp/bosai/forecast/data/forecast/<officeCode>.json`
  (e.g. 130000 Tokyo), HTTP 200, Last-Modified 2026-12-22 07:38 UTC [v].
  Two blocks: 3-day (weather code and text, wind, waves, 6-hourly PoP,
  temperature) and 7-day (weather code, PoP, **reliability A/B/C**, min/max
  with upper/lower bounds). Not a documented API, the JMA site reads it.
  This is Japan's equivalent of the Taiwan township forecast. Office codes
  and the area tree: `https://www.jma.go.jp/bosai/common/const/area.json`
  (262 kB, HTTP 200 [v]).
- JMA precipitation nowcast tile index
  `https://www.jma.go.jp/bosai/jmatile/data/nowc/targetTimes_N1.json`
  (observed, 5-minute steps) and `targetTimes_N2.json` (forecast, to +1 h),
  HTTP 200 [v]: a radar source for the existing radar page.
- WBGT (heat-stroke index) forecast for ~840 Japanese stations, 3-hourly,
  3 days, Ministry of the Environment:
  `https://www.wbgt.env.go.jp/prev15WG/dl/yohou_all.csv`, HTTP 200 but
  **Last-Modified 2026-10-21 and the content starts 2026-10-22 03**, so the
  file is not refreshed outside the season (roughly April to October) [v].
  Worth a look in spring for any event in Japan.
- CWA radar and observations on the same S3 bucket (`Observation/O-A0058-*`
  radar composites, `O-A0001-*` stations) [v listing].

---

## 3. Suggested forecast chains

Weatherfur chains are best local first, global last. Fill models supply the
variables the local one lacks.

**Japan (inside 22.4-47.6 N, 120-150 E; includes Okinawa, Hokkaido)**

1. `jma_msm` (0-78 h; no gusts/CAPE/visibility, use `fill` from ECMWF/ICON)
2. `ecmwf_ifs`
3. `icon_global` (13 km, DWD, covers wind gusts, CAPE)
4. `gfs`
5. optional `jma_gsm` after ECMWF for typhoon-season cross-checking only.

Beyond day 3 MSM ends and ECMWF takes over (4 day horizon in Open-Meteo).
Short-range convection (0-6 h): the real answer is JMA's radar nowcast, not a
model; use the nowcast tiles on the radar page.

**Taiwan**

1. `cwa_township` (new family, official, 0-4 d, PoP included)
2. `jma_msm` for places north of 22.4 N and east of 120 E (all of Taiwan except
   the far south tip, Penghu and Kinmen/Matsu)
3. `ecmwf_ifs`
4. `icon_global`
5. `gfs`

PoP: the township forecast already carries a 3-hourly rain probability, so it
sets `probability = true`. Add `ecmwf_ens` for the probability beyond day 4.

**Mainland China**

1. `ecmwf_ifs` (the practical best: all CMA forecasters check it first)
2. `icon_global`
3. `cma_grapes_global` (gusts, visibility, CAPE come with it; use it as the
   second opinion and for the typhoon-rain regions)
4. `gfs`
5. East coast and Shanghai/Zhejiang edge only: `jma_msm` is available north of
   22.4 N and east of 120 E (Shanghai answered [v]); it is a 5 km model, but
   the western domain boundary is near, set `edge_deg` about 1.

Be honest on the page: for mainland China, "no regional model; global models
only". Use ECMWF ENS for probability.

---

## 4. Official warnings

| Country | Provider | URL | Format | Coverage / key | Rate | Language | Checked | Notes |
|---|---|---|---|---|---|---|---|---|
| Japan | JMA, **warnings JSON (current)** | `https://www.jma.go.jp/bosai/warning/data/r8/map.json` (national, 901 kB) and `.../r8/<officeCode>.json` (e.g. 130000, 33 kB) | JSON; array of reports, each with `dataTypeCode` (VPWW55 heavy rain, 56 landslide, 57 storm surge, 58 wind, 59 waves, 60, 61 thunder/fog etc.), `warning.class10Items` (forecast sub-areas) and `class20Items` (municipalities) with `kinds[{code,status}]` | all of Japan; no key; keyed by JMA area code, **no polygons** (need the JMA GIS shapefile `https://www.data.jma.go.jp/developer/gis.html`, HTTP 200 [v]) | updates as issued (Last-Modified 2026-12-22 13:09 UTC) | Japanese | 200 [v] | **Warning: the old URL `.../bosai/warning/data/warning/<code>.json` still answers HTTP 200 but is frozen since 2026-05-28** (`reportDatetime` 2026-05-28, Last-Modified 2026-05-28) [v]. JMA started its new 防災気象情報 system on 2026-05-29 (new level-4 "danger warning" class) [r]. r8 is not an announced public API, the JMA warning page reads it; formats can change. Treat the file freshness as a health check, not the HTTP code |
| Japan | JMA **disaster prevention XML (PULL, ATOM)** | `https://www.data.jma.go.jp/developer/xml/feed/extra.xml` (frequent, 37 kB), `regular.xml` (234 kB), `extra_l.xml`/`regular_l.xml` (long, 2.8/4.6 MB), `eqvol.xml` | ATOM feed, entries link to JMA-XML (JMX) reports, e.g. `.../xml/data/20261222130926_0_VPWW54_070000.xml` (VPWW54 = warnings/advisories per prefecture office) | all Japan; no key, no registration; unlimited but "be kind"; hub link `alert-hub.appspot.com` in the feed | feed updated within minutes (extra.xml `updated` 2026-12-22T22:09 JST) | Japanese (a multilingual dictionary exists on the developer page, updated 2026-11-12) | 200 [v] | the official, supported route (JMA: "PULL type"). Heavier to parse than r8. Licence: Public Data Licence v1.0, credit "出典: 気象庁ホームページ", mark processed data; **Meteorological Service Act Arts. 17 and 23: only JMA may issue warnings, others may relay JMA's text** [r]; Weatherfur must show JMA's warnings unchanged and not make its own "warnings" for Japan |
| Japan | JMA CAP | none | | the WMO Register of Alerting Authorities (record 77, OID 2.49.0.0.392.0) has the "CAP Feed URL(s)" **blank** [r]; `severeweather.wmo.int/v2/cap-alerts/jp-jma-xx/rss.xml` = 404 [v] | | | | No CAP feed from Japan. Use the XML or r8 JSON |
| Japan | RSMC Tokyo typhoons | `https://www.jma.go.jp/bosai/typhoon/data/targetTc.json` (list of active TCs, currently `[]`) | JSON; per-TC files under the same path [m, not seen: none active in December] | WNP; no key | | Japanese + English text on the RSMC page | 200 [v] (`[]`, Last-Modified 2026-11-12) | RSMC Tokyo products (best track archive page `.../rsmc-hp-pub-eg/trackarchives.html`, HTTP 200 [v]). JTWC/JMA/CWA tracks differ; show JMA (official RSMC) |
| Japan | Heat-stroke alert and WBGT | `https://www.wbgt.env.go.jp/` | CSV (see above) | seasonal | | Japanese/English | 200 [v] | May appear in r8 as heat warnings too [m] |
| Taiwan | **NCDR CAP aggregator**, includes CWA | `https://alerts.ncdr.nat.gov.tw/RssAtomFeed.ashx` (ATOM, 64 kB, 84 entries: 54 CWA, 21 WRA, 9 highway bureau) and `.../JSONAtomFeed.ashx` (JSON, 57 kB) | ATOM with `cap:*` extensions; entries link to a CAP 1.2 file, e.g. `https://alerts.ncdr.nat.gov.tw/Capstorage/CWA/2026/Weather_warnings_WIND/fifows_strong-wind_202612221633.cap` (HTTP 200 [v]) | Taiwan incl. islands; **no key**; areas are township/district geocodes `Taiwan_Geocode_103`, **no polygon** in the file I read; urgency/severity/certainty filled; `parameter` carries the colour level ("強風黃色燈號") | **429 "access interval 3 seconds"** if you call faster than every 3 s [v]; feed `updated` 2026-12-22T21:08 +08:00 | Traditional Chinese (`zh-TW`); no English version seen | 200 [v] | `<rights>Public Domain</rights>` in the feed [v]. Categories seen: strong wind, heavy rain, low temperature, thunderstorm, earthquake, reservoir release, road closure, flood sensors [v]. This is the best machine-readable feed of the three countries. Event codes e.g. `profile:CAP-TWP:Event:1.0` = `strongWind` |
| Taiwan | CWA open data warnings | keyless: `https://cwaopendata.s3.ap-northeast-1.amazonaws.com/Warning/W-C0033-001.json` (per county hazards), `W-C0033-003.cap`, `W-C0033-004..006`, `W-C0034-004/005` (typhoon), `W-C0034-001.cap` | JSON / CAP / KMZ | whole Taiwan; no key | updated as issued (sent 2026-12-22T16:34 +08:00) | Chinese | listing and W-C0033-001 HTTP 200 [v] | Same data as above with different framing. Keyed twin: `opendata.cwa.gov.tw/api/v1/rest/datastore/W-C0033-001` needs a free member key (401 without) [v] |
| Taiwan | CWA open-data key terms | `https://opendata.cwa.gov.tw/` | | free member registration, key starts with `CWA-`; quoted limits: 1000 downloads/24 h for lightly-used unregistered access [r, from the platform page], 20,000 calls/day per key in another source [r, unconfirmed]; Terms: Taiwan Open Government Data Licence v1, credit "提供機關/交通部中央氣象署" | | | 200 [v] | Prefer the S3 bucket: no key, no quota, same files |
| China | **CMA warnings via WMO SWIC** | `https://severeweather.wmo.int/v2/cap-alerts/cn-cma-xx/rss.xml` | RSS 2.0 with `cap:` extensions, 500 newest items (453 kB, covering ~11 h on 2026-12-22); each item links to a **CAP 1.2** file with an English (en-US) and a Chinese (zh-CN) `info` block | all of China, issued by provincial/prefecture/county observatories; areas by `CPEAS Geographic Code` (12-digit county code, e.g. 532523000000) and area name; **no polygon**; no key | feed rebuilt each few minutes (`Last-Modified` 2026-12-22 13:37 UTC) | English (machine translation) + Chinese | feed 200, CAP file 200 [v] | `<copyright>public domain</copyright>` [v]. Events seen: icy road, dense fog, cold, cold wave, frost, gale, low temperature, forest fire, blizzard. Severity filled, urgency/certainty "Unknown". A Weatherfur client must map the 12-digit code to a coordinate (needs a county gazetteer) |
| China | CMA's own registered CAP | `http://www.12379.cn/rss/china_rss.xml` (WMO register) | | | | | **404** [v] | dead; do not use. Alert Hub also lists `cn-cma-xx` (about 15,800 alerts/month [r]) |
| China | CMA public site APIs | `https://weather.cma.cn/api/weather/view?stationid=54511` (HTTP 200 JSON), `https://www.nmc.cn/rest/weather?stationid=54511` (HTTP 200, empty data) | JSON, undocumented | | | Chinese | [v] | no terms, no stability promise, may stop for outside IPs. Do not depend on them |
| Hong Kong (for completeness) | HKO | `https://alerts.weather.gov.hk/V1/cap_atom.xml` | ATOM CAP 1.2 | HK; no key | | EN/ZH | 200 [v] | rights page `hko.gov.hk/en/IPRightNotice-and-Disclaimer.html` |
| Mongolia/Korea/Indonesia | not covered by this report except WMO register records | | | | | | | |

Notes on country authorisation (from memory, **ask the owner to check before
any China or Japan launch**): [m]
- Japan: the Meteorological Service Act (Arts. 17, 23) reserves "forecast
  business" and warnings. JMA's own page excludes content restricted by those
  articles from its open use. Weatherfur's fursuiting score is derived, not a
  forecast of a phenomenon, but a public hourly "forecast" for a Tokyo event
  may touch Art. 17. Needs a legal read.
- China: the Meteorological Law (Art. 22) says only CMA-authorised stations
  issue public forecasts and warnings. Showing CMA's own warnings unchanged is
  the safe route.

---

## 5. Keeping up

| Operator | What to watch | URL | Machine-readable? |
|---|---|---|---|
| JMA, disaster prevention XML | change notices, technical material, format updates (last update 2026-12-10) | `https://xml.kishou.go.jp/revise.html` (10 years of changes, HTTP 200 [v]); `https://xml.kishou.go.jp/tec_material.html` (HTTP 200 [v]) | web page only (poll for a changed hash). **Mailing list**: e-mail `jmaxml@met.kishou.go.jp` with subject "＜メール配信希望＞気象庁防災情報XMLフォーマット" [r] |
| JMA, XML delivery itself | outages/maintenance: JMA says delivery may stop or be late [r] | `https://www.data.jma.go.jp/developer/index.html` (news section, last items 2026-12-02 GIS data, 2026-11-12 multilingual dictionary) | web page; watch the ATOM `updated` field in `extra.xml` as a health check |
| JMA, warnings JSON (r8) | **no announcement found**: the freeze of the old file on 2026-05-28 was not announced in any place I could find; developers noticed by stale content [r: Qiita and codeagent.jp articles] | health check: `Last-Modified`/`reportDatetime` of `r8/map.json` | poll daily |
| JMA, GPV / numerical forecast data | distribution notices ("配信資料に関するお知らせ" e.g. `https://www.data.jma.go.jp/suishin/oshirase/pdf/20260217c.pdf`, 3 MB PDF [v], LEPS start; "技術情報" numbered e.g. `.../suishin/jyouhou/pdf/619.pdf` [r]) | `https://www.data.jma.go.jp/suishin/` (index pages answer 404 from here [v]; PDFs answer) | PDFs only, no feed found; JMBSC lists new data on `https://www.jmbsc.or.jp/jp/online/x-online0.html` (HTTP 200 [v]) |
| JMA model changes (MSM, GSM, LFM upgrades) | JMA NWP news | `https://www.jma.go.jp/jma/jma-eng/jma-center/nwp/nwp-top.htm` [r] | web page |
| Open-Meteo, `jma_*`/`cma_*` | model additions, retirements | GitHub releases ATOM `https://github.com/open-meteo/open-meteo/releases.atom` (HTTP 200 [v]); docs page `https://open-meteo.com/en/docs/model-updates` (HTTP 200 [v]); status `https://status.open-meteo.com/` (HTTP 200 [v]) | yes, ATOM; plus the best check: poll each used model's `meta.json` and alarm if `last_run_availability_time` is older than 2 x update interval. That is exactly how the KMA stale state shows (last run 2026-04-01 on 2026-12-22) |
| CWA | open data announcements, dataset changes | `https://opendata.cwa.gov.tw/` ("最新消息" / news pages answer a JavaScript shell, HTTP 200 [v]); contact `od@cwa.gov.tw` (AWS registry [v-read]) | no feed found; poll the bucket: `Model/M-A0064-000.json` carries `InitialTime`, and the S3 listing `https://cwaopendata.s3.ap-northeast-1.amazonaws.com/?prefix=Forecast/&max-keys=1000` shows `Last-Modified` per file (HTTP 200 [v]); NCDR CAP feed `updated` field |
| NCDR (Taiwan CAP) | feed format/URL changes (`/web` redirect already appears at the site root: "document has moved" [v]) | `https://alerts.ncdr.nat.gov.tw/` | no; health-check the feed |
| CMA, WIS2 node | dataset additions/retirements, GRAPES version (GEPS v1.3, CMA-CW v1 added 2026-01-08 [v]) | catalogue `https://wis2node.wis.cma.cn/oapi/collections/discovery-metadata/items?f=json` (HTTP 200, 6 datasets [v]); WMO Global Discovery Catalogue; MQTT `gb.wis.cma.cn:8883` (public credentials in the metadata links [r]) | yes: OGC API JSON and MQTT notifications |
| WMO alerting register | alerting authority CAP URL changes | `https://alertingauthority.wmo.int/rss.xml` (HTTP 200, 303 items, 253 kB [v]) | yes, RSS |
| WMO SWIC | CMA CAP source health | `https://severeweather.wmo.int/json/wmo_all.json` (HTTP 200, 3272 alerts [v]) and the Alert Hub source list `https://alert-hub.s3.amazonaws.com/cap-sources.html` (HTTP 200 [v]) | yes |
| RSMC Tokyo | typhoon product format | `https://www.jma.go.jp/jma/jma-eng/jma-center/rsmc-hp-pub-eg/RSMC_HP.htm` (HTTP 200 [v]) | web page |

Recommended: one health script that fetches the six freshness values daily
(JMA r8 map `Last-Modified`, `extra.xml` `updated`, `meta.json` of
`jma_msm`/`jma_gsm`/`cma_grapes_global`, NCDR feed `updated`, CMA SWIC feed
`Last-Modified`, CWA `M-A0064-000.json` `sent`) and flags anything older than a
set limit. It would also have caught the JMA warnings freeze and the KMA stall.

---

## 6. Top 3 for Weatherfur

1. **Official warnings for Japan, Taiwan and China as one new "CAP/JMA" feed
   family.** Most value, lowest cost, no keys: Taiwan NCDR CAP feed (CAP 1.2,
   public domain, 3 s min interval), China CMA via WMO SWIC (CAP 1.2, public
   domain, English text present), Japan JMA `r8` JSON (use `VPWW5x`, areas by
   JMA code) with the XML PULL feed as the supported fallback. Mind the old
   JMA JSON that has been silently frozen since 2026-05-28. Typhoon alerts come
   for free in all three. The geographic mapping is the real work: Taiwan has
   town geocodes, China a 12-digit county code, Japan the municipality/area
   code; none has a polygon.
2. **`jma_msm` + `jma_gsm` (TOML-only) and a new `cwa_township` family.**
   `jma_msm` covers Japan, Okinawa, Taiwan north of 22.4 N and the Shanghai
   coast, verified at Open-Meteo, hourly 5 km, 78 h; set `bbox [22.4, 120.0,
   47.6, 150.0]`, `horizon_h 78`, `update_h 3`, `variables_missing =
   [gusts, visibility, cape, uv, probability]`, `thunder derived`. `cwa_township` is the
   Taiwan official product (hourly temperature, 3-hourly PoP/wind, keyless
   S3 JSON, ~1 MB per county) and is what a Taiwanese forecaster would
   expect. This turns the three countries from "global models only" into a
   regional answer.
3. **`cma_grapes_global` (TOML-only) as the second opinion for mainland China
   and a freshness health check for every Open-Meteo `meta.json`.** CMA-GFS has
   gusts, visibility and CAPE; with ECMWF first it covers China as well as
   anything open can. Do not add KMA (stale since 2026-03-31) or any JMA/CMA
   ensemble (none reachable). The health check is cheap and catches both
   silent model stalls (KMA) and endpoint freezes (JMA warnings).

Not recommended now: CWA WRF 3 km GRIB2 (180 MB per step, only 6-hourly),
LFM/MEPS/LEPS (JMBSC paid), CMA-MESO/TRAMS (no access), scraping the
undocumented CMA site APIs.
