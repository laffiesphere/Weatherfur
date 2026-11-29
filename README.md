# Weatherfur

Weatherfur is weather for furry conventions and events, **in suit or out**. It is
for fursuiters, partial suiters and everybody else at the con, and it is meant
for people who do not read weather maps for fun but would like to know a bit
more than "it might rain".

It is a volunteer project and is not run for profit. If it helps you, a tip
towards hosting and the work is appreciated:

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/B0B6BCXY7)

It started as Eurofurence Weather, for one question my friends and I kept asking
at EF in Hamburg: **can I go outside in suit right now?** It now answers that
question for every partner convention and event, for whatever you wear.

It is built on [DWD OpenData](https://opendata.dwd.de): MOSMIX point forecasts,
official DWD warnings, pollen data, the current radar, and ICON-D2 model maps.

- **The front page** at `/`, in parts, a 16:9 screen each on a desktop (one
  column on a phone). First: a headline and one sentence beside the **biggest
  current convention's weather** (the index as a tile in its colour, the sky,
  its days, what to bring), with the partners who **trust the project** moving
  along its foot. Then **How it works** (the score, the suit profiles drawn on
  the figure, two weeks ahead). Then every **convention and event** beside a
  map. Scrolling settles on a part, the first fades as it leaves and the others
  come in (`initParts` in `static/overview.js`; off with reduced motion).
  "Biggest" is the `attendance` in `events.json`. A con under way wins, then
  the biggest one whose forecast is open, then the biggest one still to come
- **Support the project**: a Ko-fi-styled button in the top bar of the front
  page and the event pages, a plain link to `site.tip_url` (no Ko-fi script).
  The languages are flags. The footer is quiet: the units without a box, then
  the links and credits in small type
- **What are you wearing?** Each **event page** has a bar under its name: *No
  suit*, *Partial* or *Fullsuit*, with *Customise* opening a cross-section of a
  suit to click parts on and off (and *Full partial*). Every score on the site
  then follows that choice (see [Suit profiles](#suit-profiles)), kept in this
  browser only
- **Event pages** read like the info kiosk: the name, one line of when and
  where and the website, the suit bar, then the weather. Before the event, its
  days in one column; while it is on, on a wide screen, the index and "Right
  now" on the left, the next 24 hours and the days on the right. On a phone it
  is one column. The partner's own words wait behind "About" at the foot
- **The description of the site** at `/guide`, EN and DE, under *For organisers*
  in the top bar (it was the weather guide until 2026-11-28). First, for
  organisers: what the site is, how a forecast is made, what an event gets
  (page, info kiosk, widget, API, furcasters), how to get listed, and how to
  run your own instance with Docker step by step. Then every number on the site in
  plain words: the index and its bands, wet-bulb and dew point, what "40 % chance
  of rain" means, wind speeds, how far ahead to trust a forecast, suits and the
  weather, the warning levels, and staying safe in suit
- **What to bring**: the forecast turned into a packing list, one icon and two
  words each (rain cover, warm layer, water, shade, secure your head); the full
  sentence and its days are the item's tooltip (`static/bring.js`, `short`)
- **An event page** at `/e/<slug>` for each event: a link to its website, and
  the index for each of its days, with an arrival and a departure
  day either side of a convention. A day opens into its hour-by-hour chart.
  While the event is on (or starts within a day), the page adds the index *right
  now*, the next 24 hours and the current conditions. The rain radar and model
  maps sit on `/e/<slug>/radar` and `/e/<slug>/maps`, centred on the event
- **Two weeks ahead**: an event's forecast opens 14 days before its first day.
  Until then it says when to come back. DWD's hourly forecast reaches about ten
  days, so the days in between are held for a **long-range outlook**, which is
  not built yet (`app/longrange.py`, see [ROADMAP.md](ROADMAP.md))
- **The index** itself: a 0–10 score, now with its breakdown folded away behind
  *Why this score?* so the answer comes first
- **Warnings** with a severity badge in the level's colour, an icon and the word
  (Minor, Moderate, Severe, Extreme), instead of the old coloured stripe down the
  left of every card. **Fog is not a danger**: DWD warns for it because of
  traffic. It is still listed, but calmly, in lilac, and marked "No danger".
  Warnings carry `hazard: false` for it in the API
- **Your own measurements**: sensors at a venue can post readings, which show up in
  the "now" card (see [Your own measurements](#your-own-measurements))
- **Rain radar**: DWD in and around Germany, EUMETNET OPERA (via MeteoGate) for
  the rest of Europe, NOAA MRMS in the US, whichever covers the event; and
  **model maps** (ICON-D2 cloud, rain, temperature, wind, with
  play) and **pollen** for the allergic
- **Works offline**: the page and the last forecast are cached, so it still opens
  on a congested convention network and says how old the numbers are
- **Info kiosk** at `/display` (`?event=<slug>` for an event): a full-screen
  board for an info desk
- **A widget for other sites** at `/embed`, and a **public API** at `/api/v1`, both
  with `?suit=`. The API pages are three tabs: `/api-docs` (overview), `/widget`
  (builder) and `/docs` (the reference: Swagger UI 5.34.1, self-served from
  `static/vendor/swagger-ui`, drawn in the site's own page)
- **EN/DE**, °C/°F, 24/12 h, km/h, mph or knots

The look is deliberately **neutral** for now (slate, system fonts, outline
placeholders for the icon and the mascot). The EF31 "Midnight at the Lab" theme
is kept in `static/themes/ef31.css`, and its mascot drawings in
`static/mascot/ef31/`.

## Events

The overview reads `events.json` (path in `config.json` under `events.file`, or
`EFW_EVENTS`). It is re-read whenever it changes, so in development an edit
shows up on the next page load. In the container it is baked into the image like
`config.json`, so there a change needs a rebuild.

```json
{
  "slug": "ef31",
  "name": "Eurofurence 31",
  "short_name": "EF31",
  "tier": "convention",
  "kind": "convention",
  "start": "2027-08-18",
  "end": "2027-08-21",
  "tbc": true,
  "timezone": "Europe/Berlin",
  "location": { "name": "CCH", "city": "Hamburg", "country": "DE", "latitude": 53.5613, "longitude": 9.9863 },
  "dwd": { "station_id": "10147", "station_name": "Hamburg-Fuhlsbüttel", "warncells": ["102000000"] },
  "website": "https://www.eurofurence.org",
  "partner": { "tagline": "…", "blurb": "…", "logo": "/partners/ef.svg", "spotlight": true },
  "links": [{ "label": "Eurofurence Notifications", "url": "https://t.me/efnotifications" }],
  "travel_days": 1
}
```

| Key | Does |
|---|---|
| `slug` | The address, `/e/<slug>`: lower-case letters, digits, dashes |
| `tier` | `convention` (several days, listed first, gets a partner spotlight) or `event` (dances, furwalks, meets) |
| `kind` | `convention`, `dance`, `furwalk`, `meet`, `party` or `other`: the badge |
| `start`, `end` | A bare date is the whole day. A date-time without an offset is local time, e.g. `"2026-11-14T13:00"`. An event up to 24 h long (a dance from 20:00 to 02:00) counts as one evening, not two days. `"+2"` or `"+2T20:00"` counts days from today at the venue: for test entries that should always have a forecast |
| `tbc` | Dates not confirmed yet: said next to them |
| `attendance` | Roughly how many people come. The biggest current convention is featured on the front page |
| `dwd.station_id` | Leave out to use the nearest MOSMIX station within 60 km. `station_name` overrides DWD's abbreviated one |
| `dwd.warncells` | DWD warning areas to show warnings for. Leave out where there are none (outside Germany): the page then says so rather than show none |
| `partner` | The introduction, in the partner's own words (behind "About" on the event page). `logo` is a file in `static/partners/`. `name` is the organisation, shown once in the "trusted by" strip however many editions are listed |
| `links` | Extra links on the event page (http/https only) |
| `travel_days` | Arrival and departure days either side, shown and scored but not counted in the event's own score. Default 1 for conventions, 0 otherwise |
| `measurements` | Your own venue sensors report from this event's venue |
| `sample` | An entry that only shows how the site looks: marked *Sample* everywhere, never listed under "trusted by" |
| `preview` | For a sample, on unless `false`. Until its own forecast opens, its page and the front page show the coming days at its venue, as if it started today, labelled *Preview*. The real dates stay in the header |

Each day is scored over its daytime hours (07:00–23:00), or over the event's own
hours on a day it starts or ends part-way. The event's overall score covers its
own days. An event leaves the overview once it is over. Its page stays up and
says so. `/radar` and `/maps`, the old single-venue addresses, lead to the event
named in `site.home_event`.

The overview is `/api/events?lang=&suit=` and an event page is
`/api/summary?event=<slug>&suit=`. Both are the site's own plumbing, like
`/api/summary` always was, not part of `/api/v1`.

## Suit profiles

The index used to be for a full suit only. It is now scored for a **profile**: the
set of parts someone wears, out of `head`, `body`, `handpaws`, `feetpaws` and
`tail`. The presets are:

| Preset | Parts |
|---|---|
| Fullsuit | head, body suit, hand paws, feet paws, tail |
| Full partial | head, hand paws, feet paws, tail |
| Partial | head, hand paws, tail |
| No suit | none: an ordinary outdoor comfort score |

Every part carries a share of five **exposures**, and a profile's exposure is the
sum over its parts (`app/profiles.py`; each column sums to 1, so a full suit is 1
everywhere):

| Part | heat | sun | rain | ground | gust |
|---|---|---|---|---|---|
| head | 0.35 | 0.30 | 0.30 | 0 | 0.70 |
| body | 0.45 | 0.55 | 0.30 | 0.15 | 0.20 |
| handpaws | 0.07 | 0.05 | 0.10 | 0 | 0 |
| feetpaws | 0.08 | 0.05 | 0.15 | 0.60 | 0 |
| tail | 0.05 | 0.05 | 0.15 | 0.25 | 0.10 |

Each sub-score then sits between its **full-suit** value (exactly the index as it
always was; the tests hold it to that) and an **out-of-suit** value, by exposure:

- **Heat**: the effective wet-bulb moves down by `(1 − heat) × 3 K` (sweat can
  evaporate), and the sun load shrinks to 35 % on bare skin. Out of suit the
  **cold** starts to count, from the wind chill (≥ 10 °C: no effect, 0 °C: 8,
  −10 °C: 5), which a full suit is warm enough to ignore
- **Rain**: the "if it falls" scale blends towards a gentler one (a jacket takes
  light rain), and the chance of rain is weighed as `p^(1 − 0.5 × rain)`: the
  square root in a full suit, the plain chance out of one. **Wet ground** costs
  `2 × ground`, so feet paws and tails, not heads. Thunderstorms cap everyone at 2
- **Wind**: dead calm only hurts in proportion to heat exposure. Strong gusts
  (≥ 15 m/s) cap at 3 with a head on, up to 6 without. Severe gusts (≥ 20 m/s)
  cap everyone at 1
- **Humidity**: the dew-point steps move up by `(1 − heat) × 2 K`, and the
  calm-air penalty scales with heat exposure

The knobs are in `config.json` under `fsi.suit` (`heat_relief`, `sun_floor`,
`dew_relief`, `strong_gust_cap`, and `exposure` to override any part's shares).
They are a reasoned starting point, not a measurement, and want tuning.

The API takes `?suit=` (`partial`, or parts such as `head,tail`) on `/api/v1/fsi`,
`/forecast`, `/daily`, `/overview` and `/point`, and says which profile it scored
in `meta.suit`. Without it, it is the full suit, so existing clients see no change.

### The suit figure

The picker draws `static/suit/figure.svg`, a placeholder cross-section, and reads
it as markup so its parts can be clicked. To use your own drawing, replace that
file. The contract (also written at the top of the file):

- every element with `data-part="head|body|handpaws|feetpaws|tail"` is one
  clickable region. A part made of several shapes (two paws, two ears) is one
  `<g data-part="…">`
- the page adds `is-on` to a worn part and fills its shapes with the accent
  colour; off, they are outlines. The file's own colours are overridden
- shapes with `class="line"` are detail drawn on top (toe beans, seams), never
  filled. `class="decor"` is ignored for clicks
- draw back to front (tail first), portrait, roughly 2:3

Scripts in the file are stripped. Without the file, the checkbox list beside it
does the same job.

## Info kiosk

`/display` is a self-refreshing board for a screen at an info or ConOps desk.
`/e/<slug>/display` (or `/display?event=<slug>`) shows an event's place instead
of the venue in `config.json`, with a QR code to the event's page (rounded dots,
the site's brand mark in the middle; error correction H, square eyes so every
scanner reads it), a phone and an arrow nudging towards it instead of words. It is
built for a screen
**standing on its end (portrait)**: the clock, the index with the mascot, the
conditions with any warnings in force, the next 24 hours and the event's days, top to
bottom. On a screen
lying on its side the same tiles fall into two columns. Warnings are marked directly on
the hourly bars. Open it fullscreen (F11) and leave it.

The index **takes turns between a full suit, a partial suit (head, hand paws, tail)
and no suit**, ten seconds each. Under the title the three suits stand on a tilted
ring, each with its number: the one at the front is full size, lit in its band colour
and filling up over its turn, and is what the score, the bars and the days show; the
two behind are smaller and darker. Each turn the ring rotates and the next suit swings
round to the front (drawn in 2D from the ring's angle, `placeSuits`). `?suit=` holds
the board on one profile instead.

Nothing moves while the suits take turn: digits are all one width, both index names
share one cell, and the band and advice keep the height of the tallest text any suit
could put there (measured on the board itself).

The day list starts tomorrow (today is the chart's). The days fit themselves: each day
has a fixed height, the chart takes the rest, and the chart gives way (from 12 % of the
screen down to 7 %) until three days fit. Days that
still do not fit whole are left out. An event of a single day gets one card for
its own hours instead (an evening past midnight included): its weather, temperatures,
rain, gusts, score and the hours as numbered bars.

By default it is a plain monitor: nothing on it responds to a click, because most boards
are a screen on a wall with no input device near them.

Add `?touch` — `/display?touch` — on a screen that really is a touchscreen. Tapping a bar
then switches the conditions strip to that hour, which is handy at the desk when someone
asks about tonight. It says so in the heading and goes back to live conditions by itself
after 90 seconds, so an unattended board never sits on a forecast. Tapping a suit chip
holds that suit for the same 90 seconds.

It fills the screen exactly in either orientation and never scrolls. Might not work in
older versions of browsers.

The heads-up line beside the clock (rain from, gusts, golden hour) was removed on
2026-11-16 in favour of the suit rotation; it is in the snapshot
`~/.cache/furweather-snapshots/pre-round4-display-widget-2026-11-16.tar.gz`.

## Widget for other sites

`/embed` is a page made to sit in someone else's `<iframe>`, for a meet-up page, a
group's site or the con's own. Everything is set in its address, and `/widget`
has a builder that writes the code with a live preview:

| Parameter | Does |
|---|---|
| `lat`, `lon` | A place. The nearest DWD MOSMIX station within 60 km is used and named. Leave out for the venue |
| `start`, `end` | A time range, ISO 8601 (a bare date is the whole day; no offset means venue time). Without one: the next 24 hours |
| `margin` | Hours either side of the range for travel, default 4. The range itself is outlined on the bars |
| `title`, `lang`, `theme` (`dark`/`light`/`auto`), `layout` (`card`/`bar`), `units`, `clock`, `mascot=0` | The look |
| `accent` | The host's brand colour as hex (`e8590c`): links, the name, the corner glow. Mixed towards the ink where it would not read (4.5:1) |
| `bg` | The card's colour as hex. Decides light or dark ink by itself, so it wins over `theme` |
| `suit` | Not yet read by the widget; `/api/v1/point` takes it |

The snippet sets `color-scheme:normal` on the iframe and the widget declares none:
a frame whose colour scheme differs from its iframe element gets an opaque backdrop,
which put white (or black) squares behind the card's round corners.

The widget reads `/api/embed`; the published version of the same forecast is
`/api/v1/point`. It reports its height to the host page with `postMessage`
(`{type: "efweather:height", height, id}`), so a few lines there can size the frame.
Stations other than the venue's are cached for half an hour in a bounded cache, and new
ones are capped at 30 a minute across all callers. The station catalogue is fetched from
DWD weekly, with a copy in `app/dwd/mosmix_stations.cfg` for when that fails.

---

## Quick start

```bash
docker compose up -d
```

Open <http://localhost:8000>. The overview lists what is in `events.json`: EF31;
NordicFuzzCon 2027 and Gdakon 2027 as samples with their real dates and venues
(previews until their forecasts open); and two test entries, a convention in
Paris and a dance in Berlin, whose dates count from today.

Without Docker:

```bash
pip install -r requirements.txt
python -m app          # listens on network.bind_host (0.0.0.0), port 8000
```

### Running it for your own convention

From the published image, with your own files in `data/`: follow the steps at
the top of [`compose.example.yml`](compose.example.yml). In short, seed `data/`
with `python -m app.cli init`, put your venue in `data/config.json` and your
event in `data/events.json`, check them with `python -m app.cli check`, and
start it. Updating is `docker compose pull && docker compose up -d`; `data/` is
never touched by the image.

### Your own files: `data/`

The container reads `config.json` and `events.json` from `/data` (`data/` beside
`docker-compose.yml`) if they are there, and the bundled copies otherwise.
`events.json` is re-read whenever it changes, so adding an event needs no
restart; a change to `config.json` needs `docker compose restart`.

`python -m app.cli check` reads both the way the site does and says what is
wrong: values of the wrong type (which fall back to their default rather than
stopping the site), unknown keys, broken events, a typo in a model chain, and
models that do not cover an event's place. `python -m app.cli schema` prints
the JSON Schema of `config.json`.

### The admin and the furcasters

`/admin` runs the instance from a browser. It answers only on the home
network: through the Cloudflare tunnel, or any proxy, it is not there at all
(`admin.lan_only`). Its tabs:

* **Events**: every event as a card (cover photo, logo, name, its link, its
  dates). The editor has a live preview of the card and covers the name and
  link, the dates, the pictures (uploaded here and made into WebP), the place
  on a map, the weather stations, the front-page text and the forecast models.
  Every save keeps the version before it, and any earlier version can be put
  back into the form.
* **Stations**: the instance's own weather stations (one sensor each, see
  below), and the station lists of the world it keeps.
* **Health**: Open-Meteo's free-tier limits against the requests this instance
  sent (a minute, an hour, a day, a month, and the last 30 days), the database,
  the native models, the long-range outlook.
* **Furcasters**: their password, and their warnings.

What the admin and the furcasters write lives in `data/admin.sqlite`, apart
from `furweather.sqlite`, which is a cache that may be deleted. The first start
with a data directory reads `events.json` into it; after that every save
writes `data/events.json` again as a readable copy (the one before it goes to
`data/backups/`), but the site reads the database. If the copy is edited by
hand, the Events tab offers to take it over.

`/furcaster` is the furcaster desk, where the con's weather volunteers post
warnings for an event from their phones, wherever they are: a traffic light
(green good to know or all clear, yellow take care, red act now), what it is
about (24 kinds, from thunderstorm to Saharan dust, in words), a headline and
what to do, and the time. A warning shows at once on the event's page, its
info kiosk, the widget and the front page, with the furcaster's name, never
looking like an official DWD warning.

**"Right now" worldwide.** An event's "Right now" is measured at its DWD
station if that publishes reports. If it does not (most stations abroad, and
some in Germany), the nearest station that reported in the last two hours
stands in, within `observing.max_km` (40 km): another DWD station, or an
airport's METAR through NOAA's Aviation Weather Center. NOAA's inventory of
METAR stations is kept in `data/noaa-stations.json` for a week. The admin can
choose the station instead, or one of the instance's own: each own station is
a sensor of `POST /api/v1/measurements`, and can get a key of its own that
writes only as that sensor (shown once, kept as a hash). Readings are kept in
the database and survive a restart. `observing.noaa: false` asks NOAA nothing.

Each has one password per instance, kept only as a scrypt hash in
`data/auth.json`. The admin's first visit from the home network sets its own;
the admin sets the furcasters' on the Furcasters tab. From the command line:

```sh
docker compose exec eurofurence-weather python -m app.cli password admin
docker compose exec eurofurence-weather python -m app.cli password furcaster
docker compose exec eurofurence-weather python -m app.cli password furcaster --off
```

A new password logs out everyone who was logged in with the old one.

### One event per address

Everything can be about one event rather than the venue in `config.json`: its
page `/e/<slug>`, its info kiosk `/e/<slug>/display`, the widget
`/embed?event=<slug>`, and every `/api/v1` endpoint with `?event=<slug>`.

## Making it your own

The site is written so it can be run by changing files, not code.

**`events.json`** is what the overview lists (see [Events](#events)).

**`config.json`** says the rest. Its `location` and `dwd` are the *venue*: the place
the info kiosk, the widget and `/api/v1` describe when no event or coordinates
are given:

| Key | What it sets |
|---|---|
| `radar.dwd`, `radar.opera`, `radar.mrms`, `radar.meteogate_api_key` | Which rain radars are offered (all on; each only where it covers the event). OPERA is drawn by this server from MeteoGate's open data, fetched only while someone looks: a key from devportal.meteogate.eu lifts the 200 calls/hour anonymous limit, which the radar keeps well under |
| `site.name`, `site.tip_url`, `site.home_event` | The site's name, where a tip can go (shown as a plain link, no third-party script), and the event the old `/radar` and `/maps` addresses lead to |
| `events` | The catalogue file, `access_days` (14: when a forecast opens) and how long the overview caches a scored answer |
| `fsi.suit` | The suit-profile knobs (see [Suit profiles](#suit-profiles)) |
| `event.short_name` | The venue's event, named by the info kiosk and the API |
| `location` | Name, coordinates and timezone of the venue. The name is shown above the title |
| `dwd.station_id`, `dwd.station_name`, `dwd.warncells` | The DWD station the forecast and the measurements come from, and the warning areas to watch |
| `mascot.images` | One picture per band of the index (`excellent`, `good`, `fair`, `poor`, `bad`), plus `danger`, shown instead whenever an official DWD warning that is a real hazard (not fog) is in force for the hour on show. Put the files in `static/mascot/`; PNG, SVG or an animated GIF. A missing one shows `mascot.placeholder`, now a neutral outline. Empty for now; the EF31 drawings are in `static/mascot/ef31/`. `mascot.enabled: false` removes it |
| `sources` | The default forecast chain for every event without its own (see [Forecast sources](#forecast-sources)). Empty: MOSMIX alone |
| `providers.openmeteo` | A self-hosted or paid Open-Meteo: `forecast_url`, `ensemble_url`, `meta_url`, `api_key` |
| `map.basemap_url` | The detailed map under the radar and the model fields. Any keyless XYZ tile service works. The default is [basemap.de](https://basemap.de) (BKG, CC BY 4.0), which needs no key but covers Germany only. Under it, every map draws Europe's countries and, on the event maps, its larger cities from [Natural Earth](https://www.naturalearthdata.com) (public domain, `static/vendor/europe.geo.json`, served by the site itself), so an event outside Germany is not on a blank map. The front page's map is Natural Earth alone. `map.basemap_invert` turns a light map dark to match the site |

**`static/theme.css`** is the look: the palette, the typefaces, the backdrop and the
cards. It is neutral for now: slate and the system's own fonts. The layout files
only read its tokens, so re-branding means editing that one file.
`static/themes/ef31.css` is the EF31 "Midnight at the Lab" theme, kept whole:
point the `<link>` at it to bring it back. Its fonts (Fredoka, Nunito, SIL OFL)
are still self-hosted in `static/vendor/fonts/`, never loaded from Google, which a
German court has ruled needs consent. The index colours are deliberately in
neither: they come from `app/fsi.py`, so the page, the board and the API agree.

The site icon (`static/icon.svg`, also `--brand-mark` in the theme), the mascot
and the partner logos are neutral outline placeholders for now.

**Pages.** An event's forecast, radar and model maps are one document
(`static/index.html`). Each card sits in a block with a `data-page` attribute, so
moving a card to another page is changing that attribute. The overview is
`static/overview.html`.

## Your own measurements

DWD's station is a few kilometres out of town. A sensor at the venue can post its own
readings, and the site shows the newest one in "Right now" (on the event page of an
event with `"measurements": true`, and on the info kiosk)
while it is younger than `measurements.max_age_seconds` (15 minutes by default).

Set a token first, in a `.env` file next to `docker-compose.yml` (never in the repo):

```bash
EFW_MEASUREMENT_TOKEN=some-long-random-string
```

Then any device that can make an HTTPS request sends readings, for example once a minute:

```bash
curl -X POST https://<host>/api/v1/measurements \
     -H "Authorization: Bearer $EFW_MEASUREMENT_TOKEN" \
     -H "Content-Type: application/json" \
     -d '{"sensor_id": "cch-entrance", "label": "CCH main entrance", "temperature_c": 23.4, "humidity_percent": 55}'
```

Only `temperature_c` is required; `humidity_percent`, `pressure_hpa`, `wind_speed_kmh`
and `time` (ISO 8601 with an offset, default: when it arrives) are optional. Without a
token configured the endpoint refuses every post. Readings are public to read:
`GET /api/v1/measurements/latest` and `GET /api/v1/measurements?sensor_id=…&hours=…`.

They are kept in memory for `measurements.history_hours`, so a restart clears the history
(the next post refills "now"). The index is still scored from the DWD station: it needs
wind and rain as well as temperature. Feeding venue readings into the score is the
natural next step once the sensors exist.

## Data sources

By default everything comes from DWD, which publishes free of charge under the
[GeoNutzV](https://www.dwd.de/DE/service/copyright/copyright_node.html) terms.
An event's forecast can also come from a chain of models (see
[Forecast sources](#forecast-sources)): DWD's ICON models and ECMWF's,
through [Open-Meteo](https://open-meteo.com) (CC BY 4.0), or the ICON models
straight from opendata.dwd.de if you switch that on. All are credited on the page.

| Source | What it provides | Updates |
|---|---|---|
| [MOSMIX_L](https://opendata.dwd.de/weather/local_forecasts/mos/MOSMIX_L/single_stations/) | Hourly point forecast, ~10 days, per station | 4x/day |
| [POI reports](https://opendata.dwd.de/weather/weather_reports/poi/) | Surface observations, current plus the last ~24 h | hourly |
| [WarnWetter](https://www.dwd.de/DWD/warnungen/warnapp/json/warnings.json) | Official warnings per Warncell | ~every few minutes |
| [maps.dwd.de GeoServer](https://maps.dwd.de/geoserver/dwd/wms) | Radar composite + warning areas (WMS) | every 5 min |
| [basemap.de](https://basemap.de) (BKG, not DWD) | The background map under radar and model fields, CC BY 4.0 | |
| [ICON-D2 GRIB2](https://opendata.dwd.de/weather/nwp/icon-d2/grib/) | Cloud cover, temperature, wind on a 2 km grid | every 3 h |
| [ICON-ART pollen NetCDF](https://opendata.dwd.de/climate_environment/health/forecasts/pollen/) | Daily mean pollen concentration, 6 days, ~6.5 km grid. **season only** | daily, ~03:35 UTC |

## Forecast sources

Which models an event's forecast comes from is its `sources` (in `events.json`,
or in `config.json` as the default for every event). Without one, it is MOSMIX
alone, as it always was.

```json
"sources": {
  "forecast": [{"model": "icon_d2", "until_h": 45}, {"model": "icon_eu", "until_h": 114}, "ecmwf_ifs"],
  "fill": ["ecmwf_ifs"],
  "probability": ["icon_d2_eps", "icon_eu_eps", "ecmwf_ens"]
}
```

For each hour the first model that covers the place wins. `fill` supplies
variables a model lacks. `probability` names ensembles for the rain
probability: the share of members with at least 0.1 mm in the hour. The models,
with their domains, horizons and credits, are listed in
[`app/providers/models.toml`](app/providers/models.toml). The page names the
models it used and each one's run. The rules and the reasoning are in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

| Id | Model | Reach |
|---|---|---|
| `mosmix` | DWD MOSMIX-L, station MOS | ~5,600 stations, 10 days |
| `icon_d2` / `icon_d2_eps` | DWD ICON-D2, 2.2 km, ensemble of 20 | Germany and neighbours (to 20.34° E), 48 h |
| `icon_eu` / `icon_eu_eps` | DWD ICON-EU, 6.5 km, ensemble of 40, hourly to 78 h (75 h) | Europe, 5 days |
| `icon_global` | DWD ICON, 13 km | global, 7.5 days |
| `ecmwf_ifs` / `ecmwf_ens` | ECMWF IFS 9 km, ensemble of 51 | global, 15 days |
| `ecmwf_aifs` / `ecmwf_aifs_ens` | ECMWF AIFS (machine learning), 0.25° | global, 15 days |

### Native DWD models (optional)

By default the ICON models come through Open-Meteo, which answers with the
nearest cell of DWD's own grid in a few kB. If you have the bandwidth, the
container can read them from DWD itself instead (`opendata.dwd.de/weather/nwp/v1`):
the same cell, with no third party in between. DWD publishes whole fields only,
so that means downloading hundreds of MB per run. A worker inside the container
does it in the background, only for models an open event's chain uses. Pages
only read what it stored. Switch it on with `"providers": {"dwd_icon": {"enabled": true}}`.

| Per run | Download |
|---|---|
| ICON-D2 (to 48 h) | ~350 MB |
| ICON-EU (to 78 h) | ~780 MB |
| ICON-D2-EPS, 20 members (to 48 h) | ~620 MB |
| ICON-EU-EPS, 40 members (to 75 h) | ~850 MB |

Set the pace in `config.json`:

```json
"providers": {"dwd_icon": {"enabled": true, "every_h": 6, "every_h_by_model": {"icon_d2": 3}, "max_mb_per_day": 6000}}
```

`include_samples: true` fetches for sample events too. `python -m app.cli fetch --dry-run` says what would be
fetched and what it costs. `/api/worker` shows what the worker did. Until a
run is in for a place, the same model comes through Open-Meteo, and the page
footer says so. The image includes `libaec0`, which decodes DWD's CCSDS
packing. Outside Docker, install it yourself (`apt install libaec0`).

### Open-Meteo

Open-Meteo is asked for one model at a time, at the nearest grid cell, without
its elevation downscaling. Each run is confirmed from its metadata and named
on the page. Where Open-Meteo interpolates between a model's 3- or 6-hourly
steps, those hours are used only if no model in the chain has real output for
them, and the page says from when. One answer is a few kB. A self-hosted Open-Meteo or a paid key goes in
`providers.openmeteo` in `config.json` (`forecast_url`, `ensemble_url`,
`meta_url`, `api_key`, or `EFW_OPENMETEO_API_KEY`).

## The Fursuiting Index

The index rates suiting conditions from 0 (stay out of suit) to 10 (perfect). What
follows is the full-suit index. Every other profile is a blend of it with an
out-of-suit version (see [Suit profiles](#suit-profiles)), and with no suit at all
it is called the *Outdoor Index*. Four weighted sub-scores feed it:

| Factor | Weight | Why it matters |
|---|---|---|
| Temperature | 50 % | **Wet-bulb temperature** plus a sun load. A suit blocks the sweat evaporation your body relies on, so this dominates. The bands sit on the [heat index](https://de.wikipedia.org/wiki/Hitzeindex) steps — 18.5 °C effective wet-bulb is where its *caution* begins, 24 °C *extreme caution*, 27 °C *danger* — with the suit in the sun load added before them rather than in tighter thresholds. |
| Rain | 30 % | Rain rate blended with probability, plus a penalty for ground still wet from the last 24 h. Steep at the bottom: a suit soaks rain up and stays wet, so 0.3 mm in an hour is already a problem. |
| Wind | 12 % | U-shaped: dead calm turns a suit into an oven, gales are dangerous. Best around 1–3 m/s. |
| Humidity | 8 % | Dew point. |

**Heat and rain are ceilings, not just terms in the mean**, so a good sub-score can never
mask a bad hour: the index is the *lowest* of the weighted mean, the temperature score and
the rain score. Without this, "it isn't raining" (10/10) would drag a dangerously hot hour
up into the middle of the scale — and, the other way round, rain is only 30 % of the mean,
so on an otherwise perfect afternoon the worst it could do was take three points off. An
hour that ends with a suit too wet to wear is not a three-point problem.

There is nothing else to read: when heat or rain decides an hour, the index simply equals
that bar in the breakdown. The chance of rain is folded into the rain score as its square
root, not raw: being caught out in suit is far worse than a dry hour is good, and it is a
call you make an hour ahead.

Warnings are shown **on the hourly bars**, over the hours they cover. A
*Vorabinformation*. DWD flagging possible severe weather before it is certain enough to
warn on, is drawn with **red diagonal hatching** so it is never mistaken for a warning in
force. On the public site the wording collapses to a single line that expands on click;
the board shows the marks only.

Overlapping warnings are packed into as few rows as they need, and the chart reserves
exactly that much space, the row count is handed to the stylesheet, so a fourth warning
grows the panel instead of landing across the bars. A band too narrow to hold its wording
(a one-hour warning is a sliver of a 24-hour chart) keeps the marker and moves its label
out to whichever side has room.

## Declaration

AI decliration: AI was used in this project to assist in the building process.

## Licence

MIT — see [LICENSE](LICENSE). Weather data © Deutscher Wetterdienst.

The licence covers the code. The name "Weatherfur" and its mark are not part
of it: run your own instance under the name (that is what it is for), but a
public fork that runs a hub or a service of its own needs a name of its own,
so visitors know whose site they are on. The hub at weatherfur.org lists
instances whose admins agreed to it; see docs/ARCHITECTURE.md, "Hub and
federation".
