# Licences and weather laws: what they mean for Weatherfur (checked 2026-12-22)

Read from the sources themselves on 2026-12-22. Not legal advice: where a
case is borderline, the safe reading is given.

## The general rule: warnings pass on unchanged

Every service below, and WMO itself, asks the same of anyone who passes a
warning on: the issuer's own words, the issuer named, the time it was
issued, nothing added or taken away, nothing that makes the passer look like
the issuer. The warning reader is built that way everywhere (issuer, issue
time, original headline and text, link to the original).

## WMO SWIC: the shared way in

WMO's Severe Weather Information Centre carries the CAP warnings of more than
130 national services, one RSS feed each
(`https://severeweather.wmo.int/v2/cap-alerts/<source>/rss.xml`, list in
`https://severeweather.wmo.int/json/sources.json`). Its "Notes to User"
(severeweather.wmo.int/note.html) say:

> The information is free for re-use by media or other websites. When doing
> so, it should be indicated that they are issued by the respective Tropical
> Cyclone RSMCs, TCWCs or NMHSs.

WMO's Unified Data Policy (Resolution 1, Cg-Ext 2021) also counts warnings
among the data its members exchange free and unrestricted. So SWIC is the
licence-clean default for any country; a service's own feed is used where it
is better (NWS by point, ECCC).

## Australia (Bureau of Meteorology)

- BoM's copyright page: where no terms are stated, content is for "personal
  use, or use within your organisation. You must not supply it to any other
  person or use it for any commercial purpose." The free web/FTP products are
  "free to access and are not for commercial use". Scraping the site is
  forbidden. So the free FTP CAP files may not be shown on Weatherfur.
- BoM's paid data licence (2026) allows it, on condition that warnings are
  "reproduced in the precise terms used by the Bureau in at least as
  prominent an environment". The AUD 358 a year from the agent's report is
  unconfirmed.
- **BoM's CAP is on SWIC** (`au-bom-en`, live, items from today), under
  SWIC's re-use terms.

**Decision taken:** Australian warnings come from SWIC, unchanged, "Issued by
the Bureau of Meteorology", with a link to the warning on bom.gov.au. No
licence needed now. A short courtesy e-mail to BoM (webreg@bom.gov.au) is
worth sending once it is live. VicEmergency (CC BY 3.0 AU) can be added for
Victoria's emergency incidents (fire, flood), which BoM does not carry.

## Japan (Meteorological Service Act)

From the Act (Japanese Law Translation) and JMA's own licence FAQ
(jma.go.jp/jma/kishou/minkan/q_a_m.html) and application guide:

| Case | License? |
|---|---|
| Own forecasts for places in Japan, published repeatedly, **free or paid** | **yes** (Art. 17) |
| Done **from abroad** for Japan | **yes**, "as when done in Japan" |
| Software only, no human forecaster | **yes** |
| Interpolating model grids to a point, height correction, new elements | own forecast: **yes** |
| Model grids shown **unprocessed**, marked as model output that may hold large errors | no |
| A foreign weather company's forecast passed on **unchanged** | no (JMA recommends checking the provider is licensed) |
| JMA forecasts and warnings passed on or explained unchanged | no; don't use "JMA" in the service's name, say clearly it is JMA's |
| Advice from forecast data (umbrella, clothes, **whether outdoor activity suits**) | no, unless the advice gives away a temperature or rain forecast |
| **Warnings by anyone but JMA** | **forbidden** (Art. 23), with penalties |

What that means for an event in Japan:

- The model chain (several models stitched hour by hour), Weatherfur's own
  day texts and anything interpolated count as Weatherfur's **own forecast**:
  that needs a JMA license, from Germany too.
- Showing one provider's forecast unchanged (Open-Meteo's point forecast,
  credited) and the model maps as raw model output is allowed.
- The fursuiting score is advice about clothing and outdoor activity: allowed.
- **Furcaster warnings must not be warnings.** A con's furcasters may give
  advice (bring water, the hall is warm), but nothing worded as a weather
  warning. Official warnings come only from JMA, passed on unchanged with
  "Source: Japan Meteorological Agency" and the page link (Public Data License 1.0).

## Mainland China (Meteorological Law Art. 22, CMA Order No. 26 of 2015)

- Public forecasts (temperature, wind, rain, humidity ...) and warnings are
  published **only by CMA's stations**. "No other organisation or individual
  may publish weather forecasts to the public **in any form**" (Order 26 Art. 6).
- Passing one on is encouraged, but only the local CMA station's latest
  forecast, with the station's name and issue time, content and conclusions
  unchanged (Art. 9). Research results may go to CMA but not to the public (Art. 10).
- Fines up to CNY 50,000 (Art. 12). Scope: activities in China (Art. 2): a
  con in China showing a Weatherfur page is that.

What that means for an event in mainland China: no Weatherfur forecasts or
model maps at all. What stays: CMA's warnings from SWIC unchanged with station
and time, the climate pages (the past is not a forecast), the fursuiting tips
without numbers. Hong Kong and Macao have their own rules and are not covered by this.

## Taiwan (氣象法 Art. 17, 18, 24)

- Forecasts are published by CWA; others need a CWA permit, and even with one
  may not publish warnings or heavy-rain and typhoon forecasts. A forecast
  must name its issuer. Fines NT$100,000 to 500,000; unauthorised warnings
  NT$200,000 to 1,000,000.
- Passing on CWA's own forecast and warnings, credited, is not publishing
  one's own. The planned `cwa_township` adapter (CWA's township forecast,
  unchanged) is therefore the right way, and not only the best data.

What that means for an event in Taiwan: CWA's township forecast and CWA's
warnings, credited and unchanged; no model chain, no own texts. Maps as raw
model output (borderline, kept off to be safe).

## Indonesia (UU 31/2009)

Art. 36: public weather information services "are provided only by the
Agency" (BMKG). The law sets no penalty for others publishing forecasts (its
penalties are for station operators), and foreign weather apps work there
freely. Low risk. BMKG's CAP passes on with "Sumber: BMKG" as BMKG asks.

## The rest

USA, Canada, Mexico, Brazil, Argentina, Chile, South Africa, New Zealand: no
licence for forecasts; their CAP feeds are open (the US federal works are
public domain, NZ CC BY 4.0, SAWS "public domain", the rest via SWIC terms).

## Built from this

`app/worldwarn/policy.py` holds one row per country: where warnings come from,
what the credit says, and the **forecast mode**: `full` (everything),
`relay` (one provider unchanged, no chain or own texts, maps as raw model
output: Japan), `official` (the national service's own forecast only: Taiwan)
or `none` (no forecasts, warnings and climate only: mainland China).

**Owner's rule, 2026-12-22: Weatherfur respects local law.** The modes are
enforced (`policy.allows`): the model chain returns nothing for China and
Taiwan and one model unchanged for Japan (`chain._relay`); our own words
(`verdict`) are stripped in Japan (`service.respect_law`); no crystal ball in
any of the three; no model maps in China and Taiwan, maps marked "raw model
output" in Japan. The page, the kiosk and the maps say why and link to the
national service's forecast. Observations ("right now", measured) stay: they
are not forecasts.

## Can we just count the official warnings and link to them?

Asked by the owner on 2026-12-22. It is not a loophole, because it is not
needed: all three laws allow passing on the national service's own warnings.
What they forbid is issuing warnings of one's own.

- **Japan**: relaying JMA's warnings and advisories unchanged is allowed (JMA
  FAQ). Weatherfur now reads JMA's own XML (`app/worldwarn/jma.py`) and shows
  JMA's names as JMA issued them, with JMA's English terms, credited, linked.
- **Taiwan**: Art. 19 asks anyone passing on CWA's forecasts and warnings to
  do so "promptly and accurately" (適時據實). CWA's CAP comes through NCDR's
  public-domain feed.
- **Mainland China**: CMA Order 16 (2007) Art. 10 is the strictest: use the
  station's real-time signal, name the station and the issue time, **do not
  change or cut its content** (不得更改和删减), never pass on an outdated one.
  A bare count would cut the content, so China gets the warnings themselves,
  never only a number. Outdated is covered too: a feed that has failed for
  more than 30 minutes (5 for MeteoAlarm) passes nothing on any more (`stale_max_s`), and the
  page shows the link instead.

Where nothing can be read (no area codes, a feed down), every country gets
the same: "We cannot show the official warnings for this place here. X has
them", with the link. Never "no warnings".

## Warning area codes and the country, from the coordinates

Japan, Taiwan, Australia and mainland China name their warning areas by code
only. `app/worldwarn/areas.py` finds an event's codes from its pin, each from
that country's own service: GSI's reverse geocoder (Japan, checked against
the municipalities JMA's reports list), NLSC's township lookup (Taiwan), BoM's
table of forecast locations IDM00013 (Australia; fetched by each site into
its data directory, never shipped, as BoM's terms ask) and the division code
on OpenStreetMap's county boundary (China). The admin fills them in on a pin
drop; an event without them gets them by itself (kept in
`area_codes.json`).

The country itself comes from Natural Earth's 1:10m outlines (`app/geo`)
wherever nobody typed one in, and always for a bare API point. The
libraries for this (reverse_geocode, reverse_geocoder) were tried: right on
most border towns, but they need SciPy (about 110 MB) and about 150 MB of
memory, and still put Windsor, Ontario in Detroit. OpenStreetMap's Nominatim
files Hong Kong and Macao under China; the outlines decide those.

## Furcasters advise, they never warn

Owner's rule, 2026-12-22, for every country: furcasters post **advisories**
("Hinweise" in German), never warnings. Japan (Art. 23) and Taiwan (Art. 18,
24, fines up to NT$1,000,000) forbid warnings by anyone but the national
service. Only the words changed (desk, cards, guide, API docs, RSS); the API
paths stay as they were so nothing that follows them breaks. Note: "Advisory"
is also an official class in the US (NWS) and in JMA's English (注意報); a
furcaster card always says "Furcaster" and carries the volunteer's name, so
the two do not mix.

## Sources

- BoM copyright: bom.gov.au/other/copyright.shtml; data services: reg.bom.gov.au/catalogue/data-feeds.shtml; BoM data licence 2026 (PDF, bom.gov.au)
- WMO SWIC Notes to User: severeweather.wmo.int/note.html; WMO Unified Data Policy: public.wmo.int/wmo-unified-data-policy
- Japan: japaneselawtranslation.go.jp/en/laws/view/4474; jma.go.jp/jma/kishou/minkan/q_a_m.html; jma.go.jp/jma/kishou/minkan/tebiki/kishou_tebiki_en.pdf; jma.go.jp/jma/en/copyright.html
- China: Meteorological Law (npc.gov.cn, gov.cn); CMA Order 26: gov.cn/gongbao/content/2015/content_2901383.htm
- Taiwan: law.moj.gov.tw/LawClass/LawAll.aspx?pcode=K0100003 (Art. 17, 18, 19, 24)
- China, warning signals: CMA Order 16 (2007), 气象灾害预警信号发布与传播办法, Art. 7 and 10
- Indonesia: UU 31/2009, peraturan.bpk.go.id/Details/38769/uu-no-31-tahun-2009
