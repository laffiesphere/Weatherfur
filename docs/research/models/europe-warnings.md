# Official warnings in Europe: sources compared (2026-12-26)

Question: read each national service, or one shared source? Everything below
was fetched on 2026-12-26 unless it says otherwise.

**Decision: MeteoAlarm for all of Europe but Germany** (`app/worldwarn/
meteoalarm.py`, one row per country in `policy.py`). Germany stays with DWD.

## MeteoAlarm

Run by GeoSphere Austria for EUMETNET, the network of the national services.
WMO's register names its feeds as the official source for most of these
countries (severeweather.wmo.int/json/sources.json).

| | |
|---|---|
| Access | No key. Atom feed per country, `feeds.meteoalarm.org/feeds/meteoalarm-legacy-atom-<country>`, linking one CAP 1.2 file per warning. The same address family has everything as one JSON document, `feeds.meteoalarm.org/api/v1/warnings/feeds-<country>` |
| Licence | "Terms equivalent to CC BY 4.0" plus the conditions below (meteoalarm.org, Terms and Conditions, section 5; also in every feed's `rights`) |
| Levels | Yellow, orange, red on one scale for all countries, set by the issuing service. Green means nothing to be aware of |
| Areas | Shapes (CH, SE, NO, EE, UA, AD, GB, mostly LV, IS) or region codes: EMMA_ID, NUTS2/3, CISORP, FIPS |
| Languages | The service's own and nearly always English |

What the terms ask, and where it is done:

| Condition | Here |
|---|---|
| Unmodified | Headline, text and advice word for word; only the title is composed, as the Style Guide v1.0 (2.1) prescribes: colour and hazard |
| Name the national service (one country) or "EUMETNET – MeteoAlarm" (several) | `issuer` on every warning; the credits page |
| Time of issue | On every warning |
| Link to meteoalarm.org and the disclaimer, word for word | Under the warnings, in the API's `via`, on the credits page |
| Under five minutes' delay on average, never over ten | Read every 2 minutes while asked for; a list over 5 minutes old is not passed on (`TTL_S`, `STALE_S`); the front page's answer is rebuilt after 7 (`WARNINGS_MAX_AGE_S`) |

Things found while testing all countries:

- **The Atom feed stops at tomorrow night.** Warnings starting later were only
  in the JSON (Spain 11, Estonia 11, Croatia 4, Finland 2 that night). So the
  JSON is read first. It is not described anywhere we found, so the Atom feed
  is the fallback, and `python -m app.cli` freshness reports when it is used.
- **The Netherlands' JSON is 35 MB**: 16,000 green reports by
  Rijkswaterstaat. There the Atom feed is read, up to tomorrow night only.
- **CAP severity and colour can differ.** Belgium sends green reports as
  "Moderate". The colour counts.
- **An empty country is not a calm one.** Cyprus, Luxembourg, Malta, North
  Macedonia and Romania had nothing at all in their lists, not even green or
  expired reports. That may be calm weather or a service that stopped
  sending, so the page says where the warnings are, not "no warnings".
- **One code, two places.** Germany's EMMA_ID DE112 and NUTS3 DE112 differ
  (109 such codes), so codes are compared together with their type.
- **The outlines are coarse**: Helsinki is 3 km out at sea by them. The
  nearest land region within 10 km is used, and regions numbered from 800
  (sea and shore) count only for coastal and flood warnings, not for gales.

The regions' outlines (31 MB, gitlab.com/meteoalarm-pm-group/documents) are
"Content" in the terms' words, and only the warnings are licensed for passing
on. So each site fetches them itself into its data directory (12 MB packed),
as with BoM's table. The Faroe Islands and Greenland have no row.

MeteoAlarm also offers push (WebSub, MQTT) and an EDR API. MQTT and EDR need
an approved account (api.meteoalarm.org); nothing here needs them.

## The national services' own feeds

| Country | Own source | Terms | Why not used |
|---|---|---|---|
| Poland | IMGW `danepubliczne.imgw.pl/api/data/warningsmeteo`, no key | Free, a fixed source line, and another if processed | Polish only, one more format (TERYT codes). MeteoAlarm carries the same warnings: the fog warning for Wrocław matched in both |
| United Kingdom | Met Office NSWWS | Its own open licence: nearly the same conditions as MeteoAlarm's | Same content |
| Switzerland | MeteoSwiss | CC BY 4.0; warnings only "promptly" and unaltered (art. 5 MetO) | Same content |
| Austria | GeoSphere `warnungen.zamg.at/wsapp/api`, no key, by point | Not checked | Same content |
| Netherlands | KNMI Data Platform | CC BY 4.0 | The warnings dataset was deprecated in October 2026; its successor was not checked. Would lift the "tomorrow night" limit |
| Ireland, Finland | Met Éireann, FMI | CC BY 4.0 | Same content |
| Norway, Sweden, Denmark, France, Spain, Czechia | Own services exist | Not verified: their pages did not answer our reader, or do not mention warnings | Same content |

One reader for 37 countries is less to maintain than nine formats. A national
feed is worth adding where it says more, as DWD does for Germany.

## Adding a country

One row in `COUNTRIES` (`app/worldwarn/policy.py`):

    _europe("PL", "poland", "IMGW-PIB", "https://meteo.imgw.pl"),

The second value is the country's name in MeteoAlarm's feed address;
`shapes=True` if every warning is drawn. A service with an RSS or Atom list
of CAP files is a plain `Country(...)` row. Then run the freshness check.

## Sources

- Terms: meteoalarm.org/en/live/page/terms-and-conditions (last updated there 15/03/2024); Redistribution Hub: meteoalarm.org/en/live/page/redistribution-hub
- CAP Profile v2.0, Style Guide v1.0, geocodes and aliases of 2026-11-13: gitlab.com/meteoalarm-pm-group/documents
- IMGW: danepubliczne.imgw.pl (Regulamin), danepubliczne.imgw.pl/pl/apiinfo
- Met Office: metoffice.gov.uk/api/assets/file/NSWWSOpenLicencepdf
- MeteoSwiss: opendatadocs.meteoswiss.ch/general/terms-of-use
- KNMI: dataplatform.knmi.nl/dataset/waarschuwingen-nederland-48h-1-0
- Met Éireann: met.ie/about-us/specialised-services/open-data; FMI: en.ilmatieteenlaitos.fi/open-data-licence
