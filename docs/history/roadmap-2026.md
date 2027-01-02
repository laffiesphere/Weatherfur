# The roadmap until the end of 2026

Kept as it was. What is still open is in [ROADMAP.md](../../ROADMAP.md).

What is planned, in roughly the order it is wanted. Done items move to the README.

The bigger picture -- instances and a hub, the model framework, the admin, and
the phases they come in -- is in [docs/ARCHITECTURE.md](../ARCHITECTURE.md),
with the decisions taken on 2026-11-12.

Done 2026-11-12: the model framework (phase 1a). Forecasts come from a chain of
models per event (`sources`): MOSMIX, ICON-D2/EU/global and ECMWF IFS/AIFS,
with rain probability from ICON-D2-EPS, ICON-EU-EPS and ECMWF ENS. Every page
says which model and run each stretch of hours came from. Without `sources`
nothing changes: MOSMIX alone.

Done 2026-11-12: phase 0. `data/` (mounted at `/data`) holds an instance's own
`config.json` and `events.json`; the config is type-checked, and
`python -m app.cli check` says what is wrong in both. Every page and API
answer can be about one event (`/e/<slug>/display`, `/embed?event=`,
`/api/v1/...?event=`). The image workflow builds `ghcr.io/laffiesphere/weatherfur`
on a version tag.

Done 2026-11-16: phase 1b, the native DWD route, as an option (off by
default). ICON-D2, ICON-EU and their ensembles can be read from DWD's
native-grid output (opendata.dwd.de/weather/nwp/v1) by a background worker that
fetches only what open events need, within a daily budget. By default they come
through Open-Meteo, the same grid cell in a few kB. Details and
costs in docs/areas/sources.md, "Native DWD route".

## Now: fine-tuning the site (round 4)

Done 2026-11-16, from the meteorologist's list:

- The events section: one heading and one compact list (conventions first),
  without the kicker, the note and the sub-headings. Each day shows its index
  and its chance of rain. No type tags (the names say what an event is), no
  taglines in the list, no "across the event" average (front page and event
  page).
- Icons lead to the forecast: the logo or date of every row, the featured
  convention's logo, the "trusted by" strip (to the partner's next event) and
  the logo on the event page.
- Maps show Europe: Natural Earth countries under every map (self-served, no
  tile server), cities outside Germany on the event maps, the front page map
  framed on Europe.

Done 2026-11-16, part 2:

- The info display: no glow on the clock, the heads-up line gone. The index
  takes turns between full suit, partial suit and no suit, with all three
  numbers as chips under the score. "Right now" is laid out as the weather
  and temperature large, the rest in a grid with smaller units. The QR code
  has rounded dots and the brand mark in the middle. A one-day event gets one
  card for its own hours instead of a stretched day list (the server now
  keeps an evening event's hours past midnight).
- The widget: larger small print, and the host's own colours (`accent`, `bg`)
  with pickers in the builder. "? km away" for events is gone, and so is
  the white box behind the card's corners on pages of another colour scheme.

Done 2026-11-16, part 3: the board holds still while the suits take turns
(equal-width digits, fixed heights measured on the board), the suit chips sit
under the title, a phone and an arrow point at the QR code instead of a line
of text, the warnings are in the Right now tile, and the chart gives way
until three days fit. Later the same day: the suits on a turning tilted
ring, today out of the day list, a bigger score.

Done 2026-11-17: the front page and the event pages made minimal, in the
direction of the info display. The front page is a headline and one sentence
beside the featured con with the partners strip at its foot, then "How it
works", then the events, a 16:9 screen each; the organisers band and the fact
tiles are gone. A Ko-fi "Support the project!" button in the top bar replaced
the tip card, the languages are flags, and the footer is quieter. Event pages lost the partner card (its words are behind
"About"), the big suit figure (behind "Customise"), the hints and the
explanations under the readings; "What to bring" is an icon and two words
each.

Still open: the texts (the meteorologist writes them; the new one-line lead
on the front page is a placeholder).

## Round 5: the front page, design (started 2026-11-20)

The meteorologist's list; they decide the look, the texts and the art, the
code follows. Built in the tree and on the test site, not live yet.

Built 2026-11-20:

- Buttons you could press (`static/press.css`): a hard black slab under a
  key with a thin light rim and a gloss. Ko-fi, "Full forecast", the flags,
  units and clock, the website arrows in the event list, "Become a furcaster".
  Front page only so far; an event page takes it by loading the file.
- The rail: bottom left, the parts' names reading upwards, the one on screen
  lit, a line filling beside them.
- The featured convention laid out across its card (it was all on the left):
  "Full forecast" beside the name; score, sky and what to bring in a row;
  the days stretched over the width. A day that is over is a grey box, not
  a dash.
- "Trusted by" half-way between the card and the cue to scroll on.
- How it works without boxes: the Fursuiting Score (FSI) as a ring of its
  parts that closes, then counts up to the featured con's score, with the
  scale under it; the suit figure with dotted lines to its parts, the three
  outfits taking turns until one is clicked, the FSI changing with them.
- Two weeks ahead, its own part: a line drawn by scrolling, a hairline
  fourteen days out and thicker towards the day, the days counting down,
  each step named as the line reaches it, until the line fills the screen.
- Furcasters, on the colour the line filled: con volunteers for weather
  questions on site, sample cards with room for art, "Become a furcaster"
  (`site.furcaster_url`; empty uses the feedback form).
- The events beside a still map (`static/stillmap.js`, no Leaflet on the
  front page): Europe drawn once, a city with events a dot in its index
  colour that opens its event (several: a small list). More room per row.
- The test site: `furweather-a` on :8798 is the page as it was,
  `furweather-preview` on :8799 the new one. `?ab` on :8799 opens a panel
  with the open design questions (`static/ab.js`), each built both ways.

Decided 2026-11-20: the buttons matte, with the slab offset (retro); the
rail as one line down the whole left edge, the names set on it with the line
cut open behind them, the part on screen glowing (no dots); the FSI on the
14-day line: no, too much.

Built 2026-11-20, second pass:

- The rows in the event list stay rounded under the pointer (the square
  box came from the border every row after the first had).
- The 14-day line thicker and a little faded; before it, a faint haze for
  "beyond 14 days": broad ranges only.
- Furcasters as cards from a collectible card game, held in a hand: fanned
  about one point, the lead in the middle, a card pulled out on hover (or
  tap), a foil light following the pointer. One card for now, its face
  question marks; `?ab&hand=five` shows the fan.
- "Hour by hour" as the third block of How it works: the featured con's next
  24 hours in the event page's own chart.
- "Your con, anywhere in the world": open source, three steps, the compose
  command, the code and the widget, a turning globe of dots with the
  events' cities lit.

Third pass, 2026-11-20:

- The rail without glow: the line's colour runs through each name as the
  page is read. On a phone the part's name shows for a moment over the line
  as the part begins, then fades back.
- How it works shorter, without descriptions: left the FSI ring, the scale,
  the next 24 hours as one coloured bar and "More about the score" (to the
  guide); the whole right side for what you wear.
- The strip: the haze closes in as x² + a (a = the narrowest width, at 14
  days), the line opens as u^(1/2) (u^(1/3) on the test site); at the end
  the whole screen fades smoothly into the furcasters' colour.
- Events: a larger title, larger day boxes, a larger map.
- Furcasters: five unknown cards in the hand, with a holographic foil (the
  card tilts towards the pointer, a rainbow and a glare move with it).

Fourth pass, 2026-11-20:

- How it works larger (the suit figure most), the score centred on a phone,
  no scroll snapping on phones (it made scrolling feel sticky there).
- The line floods the screen again at the end (the fade is gone, the user
  preferred the flood). On the test site: √x, or x²/a with a = 0.5, 1, 2.
- Furcaster cards: every card holographic (drifting at rest, following the
  pointer when pointed at), the site's mark on them in foil, stars as the
  card's degree instead of "lead furcaster", the hover no longer flickers
  (the card's place takes the pointer, only its inside moves). `.hand-paw`
  is reserved for the paw that will hold them (art to come).
- The events map takes half the screen, edges fading into the page, and
  shrinks into the turning globe as "Your con" comes up (wide screens).
- "Join the project" unfolds the three ways from ARCHITECTURE.md: run your
  own, be on the hub's map, or be hosted on the hub's machine.
- A cat licks the globe round, faintly, behind it (media/cat_lick.webm and
  .mp4, 80 to 100 kB, made from the 8.5 MB gif, which stays); each lick in
  the video gives the globe a push.

Fifth pass, 2026-11-20:

- The strip is one shape from "beyond 14 days" (grey) to the day, x²/a with
  a = 1 all along (decided; the variant is gone).
- One outfit switch above How it works drives the FSI ring (it counts to the
  outfit's score, with the change under it) and the figure; the figure has
  the whole right side, as tall as a 16:9 screen allows. A larger hourly bar.
- Cards: the site's mark as a diagonal foil mosaic; the card tilts as one
  flat piece (frame and foil tilting apart cut through each other).
- Map into globe: the globe is always there; a light canvas copy of the map
  flies into it (the real map hands over at once).
- The cat: the gif as it is, behind the globe's top right (8.5 MB, lazily
  loaded; to be cut or redrawn).

Sixth pass, 2026-11-20:

- The strip as one shape: broad and grey beyond 14 days, closing in as x² to
  its narrowest at 14 days, opening as x² to the day; it starts drawing as
  the part comes up (no thin line at the hand-over).
- The foil mosaic sparse (two marks per 4.5rem tile), the gloss on the marks
  (a white sweep with the pointer), only a faint sheen elsewhere.
- The map and the globe are one object (static/world.js, one canvas fixed
  over the page): the map is the globe seen close (orthographic, same as
  the still map), and it pulls back into the opaque turning globe. World land
  from Natural Earth 1:110m (static/vendor/world.land.json, public domain).
- Day and night: a sun in the top bar that sets into a moon (static/theme.js,
  the light palette in theme.css). Night stays the default. Front page only
  so far.

Seventh pass, 2026-11-20:

- Day or night is a sun (disc, corona, rays turning with the scroll) or a
  moon (craters, shadowed side) high in the top left under the menu; a click
  switches. By day the ground is a light sky blue.
- The furcasters' ground and the strip's flood are the accent (decided; the
  variant is gone).
- The foil: finer rainbow, larger marks in the mosaic.
- Map and globe without lag: at rest each is a canvas in its own place,
  scrolling with the page; only the flight between them uses a canvas fixed
  over the window, drawn in the scroll handler. Close up the sea is the
  page's own ground (no water patch), pulling back it becomes the ocean; the
  fade is centred on the globe. The globe arrives where the page ends if that
  comes before the middle of the window.
- The cat appears, and the globe turns, only once the globe has arrived.

Eighth pass, 2026-11-20:

- The sun a white blur with god rays (turning with the scroll), the moon a
  cooler blur with faint rays; nothing more.
- The foil lighter overall, with a fine Gaussian grain.
- The globe's flight cheaper per frame: every point a 3D vector from the
  start (no trigonometry per frame), Europe's detail only while the globe is
  large, the fade drawn in the canvas instead of a CSS mask changed every
  frame, the flight at single resolution, the places measured once instead
  of on every scroll. About 2x faster drawing large, 5x small, and no
  full-window mask repaint any more. If it still lags: move the flight's
  position to a CSS scroll-driven animation (the compositor moves it) and
  let the canvas only zoom.

Ninth pass, 2026-11-20:

- The globe's flight is prerendered and run by the browser: the map canvas
  itself moves and shrinks, a large whole globe drawn once grows in under
  it; the moves are CSS keyframes on the page's scroll (scroll-driven
  animations, the compositor runs them; elsewhere the script sets the same
  values). Nothing is drawn in flight, nothing is swapped, so no sharpness
  jump (it showed at night) and no corner jump. The globe at rest now faces
  the events' latitude, as the map does.
- No scroll snapping around the events and "Your con": a snap at the end of
  a scroll jumped the flight forward (the lag felt).
- The cards keep their own colours by day and night; the name in foil too;
  the foil lighter still; a glare slides over each card now and then and
  follows the pointer when pointed at.

Open, for the meteorologist:

- The variants left in the `?ab` panel (the dividers in How it works, five or
  seven cards).
- Day and night on the event pages, the guide and the display (their own
  hard-coded colours need a look first).
- Night by default, or follow the device, or the sun at the visitor's place?
- The cat gif is 8.5 MB: cut it, or use the 79 kB media/cat_lick.webm.
- The paw holding the cards (`--paw-art` on `.hand-paw`).
- The texts of the new parts are placeholders: the timeline's steps, the
  furcasters, "Hour by hour", "Your con".
- "Fursuiting Score (FSI)" is on the front page; the event page still says
  "Fursuiting Index". Rename everywhere?
- Furcasters for real: who they are per event (events.json), their card art,
  the card's fields (what replaces the question marks), how someone signs up
  (`site.furcaster_url`).
- "Beyond 14 days" promises the long-range outlook, which is not built yet
  (see "Long-range outlook" below).
- "Anywhere in the world": outside Germany the forecast runs on the global
  models through Open-Meteo, without DWD's warnings, radar and station
  reports. Say so on the page, or in the README for whoever sets one up?
- The buttons on the event pages, the guide and the display too?

Later in round 5: the German translations of everything new (the English
words fall back for now) and of the renamed FSI title.

## Then: phase 2, the admin

## Download budget (decided 2026-11-16)

Native DWD fetching is off by default: a run is hundreds of MB, and this server
cannot carry that. The ICON models come through Open-Meteo, which serves the
same native grid cell in a few kB. Since 2026-11-16 their runs are all
confirmed (we had been reading abandoned metadata ids), and interpolated hours
are only used where no model in the chain has real output. An instance with the
bandwidth can switch native on (`providers.dwd_icon.enabled`).

## Model maps: earlier runs (asked 2026-12-07)

A run picker on the model maps: besides the newest run, the earlier ones of
the same model, so you can see how the forecast for a given hour has changed
from run to run. A forecaster checks this to judge how much to trust a map: if
each run says the same thing, trust it more; if it jumps, trust it less.

- Offer only the runs that can still be read: no promise of a history we
  do not keep. The maps read Open-Meteo's spatial open data
  (`data_spatial/<dataset>/<YYYY/MM/DD>/<HHMM>Z/`, app/providers/spatial.py),
  and on 2026-12-07 that bucket held about a week: GFS, ECMWF IFS and ARPEGE
  from 2026-11-29 on, four runs a day. The regular ICON copies stopped
  on 2026-11-30, so ICON runs come from the `*_native` datasets, with their
  own retention. The list of runs comes from a cached listing of the bucket
  (one prefix query per dataset and day), not from a fixed number.
- The hour stays the same when the run changes (valid time, not lead time), and
  the run line under the map says which run is shown and how old it is.
- Cost: an older run costs as many bytes as the newest one. The field cache
  already keys on the run (maps.fields), but the download budget has to
  count these reads.
- Later, maybe: a "how runs changed" view of the same hour across the last
  four runs side by side.

## To investigate

- ECMWF's real output steps (the catalogue takes them from Open-Meteo's docs),
  and ECMWF's own open data as a native route for it.

## Publishing the image

Push a version tag (`v3.1.0`) and `.github/workflows/image.yml` publishes
`ghcr.io/laffiesphere/weatherfur`. GHCR packages start private: make it public
once in the package settings.

Done 2026-11-11: the warnings UI overhaul (severity badges replace the coloured
left border), the weather guide, and the front page redone as a 16:9 landing
page (introduction, biggest current con's weather, moving "trusted by" strip,
suit example), with two-column event pages on wide screens.

## Long-range outlook

Built 2026-11-21 (tree and preview only), plan and method in `app/longrange/`:

- Every day the hourly forecast does not reach (an open event's days 10-14,
  and all days of an event whose forecast is not open yet) gets an outlook:
  the same hours of the days within 7 days of its date in 2006-2025 (ERA5),
  scored with the visitor's suit, then tilted by ECMWF. EC46 week (to ~46
  days): temperature shifted by the weekly anomaly, past years weighted by
  P(wetter week). SEAS5 month (to ~7 months): the same with the monthly
  anomaly (moved from its 1993-2016 base onto ours) and odds from its 51
  members. Beyond that: climate alone. Shown as a band distribution per day,
  "likely X, usually Y", warmer/cooler and wetter/drier.
- The big picture when ECMWF reaches the event: the four Euro-Atlantic
  regimes read off ECMWF's regime chart (numbers are not published), and a
  station NAO (Azores minus Iceland) from EC46's 51 members or SEAS5.
- Cost: ~30 kB a day for all of it, ERA5 ~250 kB once per event. A
  background thread (`state.py`), `python -m app.cli longrange`,
  `/api/longrange`. config.json `longrange` section.
- Front end: `static/longrange.js` + `longrange.css`, a card on the event
  page. Strings are in longrange.js (EN only) until they move to i18n.js.

Second pass 2026-11-21 (user):

- Tiers by the first event day's lead: up to 14 days "Long-range outlook"
  (dashed card), 15-30 "Crystal ball", beyond 30 "Super crystal ball": a
  violet card with a drawn crystal ball and a NOT A FORECAST chip, a plain
  warning that it is too vague for a forecast (with the opening date, so the
  "Too early" card is hidden), then "But if you are interested in looking
  into a crystal ball:". `longrange.tier()`.
- One look per week, never per day (`outlook.weeks_of`: at most 7 days,
  split evenly): the week's days pooled into one distribution. The user:
  nothing on the daily synoptic scale is serious at this range.
- Samples shown as a preview: the crystal ball for their real dates comes
  first; "Show today's weather as a preview" swaps to the stand-in forecast,
  "Back to the crystal ball" swaps back (not remembered across loads).

Third pass 2026-11-21 (user: "the violet is a great colour scheme"):

- Front page: the featured con opens on its crystal ball (violet panel,
  first week, "Open the crystal ball", "Show today's weather as a preview",
  and back); list rows of far or preview events show a crystal-ball pill
  instead of day boxes, with "Opens <date>"; no "Happening now"/PREVIEW
  badges then. The 14-days line's beyond part is violet, its mark is
  "Crystal ball" with an orb.
- Pills and buttons instead of "·" lists and dashes: date tags with an
  arrow, band verdict pill, "Average year", better/worse, tendency chips,
  source pills (low confidence), "How this is made" fold with the credits.
  The "not a forecast" chips are gone; the text says it.
- ECMWF's own charts as outbound buttons only (EC46 weekly anomalies and
  regimes, or SEAS5 maps and the teleconnection plume).
- NAO as a gauge (-2..+2, mean and the members' 10-90 % range), member
  shares, a short explanation and a Wikipedia button (en/de).
- Light theme tokens in longrange.css (--lr-ink etc.).

Fourth pass 2026-11-21 (user: "still quite cluttered", front page "too much"):

- Front page crystal ball is one quiet block: a violet rule, small orb and
  name, opening date, one line, thin bar, verdict plus non-normal
  tendencies, "Open the crystal ball" and "Today's weather".
- Event card: opening date as text under the title, one line per week
  (verdict and at most three chips), sources and ECMWF charts in one fold,
  NAO explanation and Wikipedia in "What is the NAO?", softer glow.
- The featured card turns through `rotation` (featured con, conventions,
  events; at most 6) every 10 s: slide out left, in from the right, edges
  fading; dots with a filling bar; holds on hover/focus, hidden tab, open
  preview; card only grows.

Fifth pass 2026-11-21 (user: crystal ball should look like the normal
forecast, animation not good, arrows on top):

- Front page crystal ball uses the forecast's own layout: tile with the
  typical FSI (median, band colour, violet edge), orb with the typical high
  where the sky is, side with tier name, one line, non-normal chips and
  "Today's weather"; the con's week as one wide band bar with percentages
  where the hours are. Head button reads "Open the crystal ball".
- Rotation: nav bar on top (prev arrow, dots, next arrow, wraps around);
  both slides share one grid cell and move at once (18 %, 520 ms), old one
  fading out fast, new one fading in 120 ms later; no edge mask.

Open, for the user (meteorology):

- Method choices to confirm: shift-by-mean for temperature (keeps the
  climatological spread, conservative) vs. reweighting years by the
  forecast's anomaly distribution; 20 base years; ±7 days; Tmax6h anomaly
  for daytime instead of the daily mean anomaly.
- Station NAO reads Scandinavian blocking as negative; an EOF NAO would need
  Z500 fields (ECMWF S2S via the Data Store, an account).
- Regime impact at the con's place: composites (FSI by regime, from ERA5 and
  our own regime/NAO history) instead of the generic one-liners.
- Verification: hindcast the tilt (ERA5 + past EC46/SEAS5) before saying
  more than "low confidence".

Open, for the user (product/texts):

- German strings; the event page's "Beyond 14 days" promise on the front
  page is now true for the climate part.

## Front page, next steps

- Real partner logos for the "trusted by" strip (`partner.logo` in events.json),
  and real `attendance` figures: EF31's 5000 is a placeholder.
- A real contact route for organisers ("Get in touch" goes to the feedback form).
- A per-event share image or QR code for posting in group chats.
- Furcasters section: the user will draw a cirrus PNG to lay over the sunset
  gradient (2026-11-23). Put it in static/ (e.g. static/sky/cirrus.png, with
  transparency) and add it as a second background layer on `.furcast` in
  home.css, above the gradient, wide and near the top, maybe drifting slowly.
- Done 2026-11-23/24 (rounds 8 and 9, preview only): the featured card with
  fixed slots, the user's A/B picks baked in; one top bar on every page
  (static/nav.js, /api/nav; Staff menu on the home network only; a side
  panel on phones); the quick furcaster desk (templates, recent ones, the
  weather now and the next three hours, location-aware official note);
  the deep day sky and the dusk at night.
- Done 2026-11-24 (round 10): the event page has Forecast and Crystal ball
  as tabs (/e/<slug>/crystal), the one with nothing grey; the crystal ball
  in the front page's slots, then "Week by week"; no preview note, no
  "About" card; Customise a button of its own. A/B open: tabs, grey tab,
  header, outfit place, Customise button, disclaimer.
- Deploy: rounds 2 to 9 are only on the preview; the live site is round 1.

## Suit figure

`static/suit/figure.svg` is a placeholder. Replace it with the real drawing,
following the contract at the top of the file and in README "The suit figure".

## Branding

- The site icon (`static/icon.svg`, `--brand-mark` in `static/theme.css`), the
  mascot (`static/mascot/placeholder.svg`) and partner logos
  (`static/partners/placeholder.svg`) are neutral outline placeholders.
- `static/theme.css` is neutral on purpose until a Weatherfur look exists. The EF31
  theme is in `static/themes/ef31.css`.

## Partners

- `events.json` holds EF31 (dates not confirmed: `tbc`) and four sample entries.
  Replace the samples with real partners, their own words and their logos.

## Phase 2: the admin (started 2026-11-21)

Built, in the tree and on the test site:

- `/admin`, home network only: the events (map, dates, partner text, flags,
  each event's forecast models with their coverage at the place), health
  (Open-Meteo calls against the free tier: minute, hour, day, month, 30 days),
  and the furcasters (their password, their warnings). The first visit from
  the home network sets the admin password.
- `/furcaster`, from anywhere with the shared furcaster password: warnings for
  an event, shown with the furcaster's name on its page, its info display, the
  widget and the front page.
- Passwords as scrypt hashes in `data/auth.json`; `python -m app.cli password`.

Also on 2026-11-21: light and dark on the event pages, the guide and the API
pages (a plain button; the device's setting until clicked; the front page keeps
its sun and moon, the info display stays dark), and the cat behind the globe as
the 79 kB video instead of the 8.5 MB gif.

Round 2, the same day:

- The admin overhauled: event cards with cover, logo, link and dates; an editor
  in sections with a live preview, "slug" now called the link and filled in
  from the name; logo and cover photo uploaded and made into WebP; earlier
  versions of every event; the home event's page in the top bar.
- A database for all of it, `data/admin.sqlite` (events, pictures, warnings,
  own stations, their readings); events.json stays as a readable copy.
- "Right now" worldwide: DWD where it reports, else the nearest reporting DWD
  station or airport METAR (NOAA), or an own station with a key of its own.
- The furcaster desk: a traffic light, 24 kinds in words, a preview, no emojis
  anywhere.

Built 2026-11-24 (preview), see docs/areas/admin.md "Each instance chooses
its area and models": GFS/GEFS, ARPEGE, AROME (+HD), UKMO Global/UKV,
MOGREPS-G/UK in the catalogue; the admin's Area and models tab (capped area,
coverage, data estimate per route, chain, history with undo); model health;
furcasters may switch the lead model if the admin allows it.

Open from that:
- A native route that cuts the area on the producer's server: NOAA NOMADS
  (GFS, a few MB a day) first, then the Météo-France API (needs an account
  per instance). DWD, Met Office and ECMWF stay whole-domain downloads.
- Check the Met Office Global's and MOGREPS-G's output steps against their
  own files (taken from their documentation for now).
- MOGREPS-UK as a lagged ensemble (the last 6-12 runs together).
- Run attribution beyond a short run's end (UKV, AROME, ARPEGE, ICON-EU).
- Health pushes to the operator (HA / ntfy) when a model in a chain stays
  `failing` or `stale`.

Experiment 2026-12-04: furcaster warnings as notifications, through
`/api/v1/furcaster-warnings` and an RSS feed per event (docs/areas/desk.md,
"Warning notifications"). Open: whether anyone follows them, and then real push
(Web Push or webhooks) and a feed link on the event pages.

Next in phase 2: the model lab, verification against observations, finding
DWD warning areas from a place, German for the new pages.

## Tuning the suit profiles

The exposure shares and the out-of-suit scales (`fsi.suit` in `config.json`,
`app/profiles.py`, `app/fsi.py`) are a reasoned first guess. Compare against what
partial suiters and people out of suit actually report at a con.

## Verification

Which model leads at a venue depends on the place (decision 3 in
docs/ARCHITECTURE.md). Store every run's forecast for each venue, compare with
the observations (POI, own sensors), and show bias and error per model and lead
time, the index included.

## Poland and the rest of Europe

- Warnings: done 2026-12-26 for 37 countries through MeteoAlarm
  (docs/research/models/europe-warnings.md). Open: KNMI's own feed for the
  Netherlands beyond tomorrow night.
- "Now": IMGW synop for stations without a DWD POI report.
- Radar outside Germany.
- `sample-meet-warsaw` in events.json shows a Polish event on model output.

## Infrastructure (needs a decision, not code)

- Name and domain: settled 2026-11-29. The site is **Weatherfur** at
  `weatherfur.org` (it was FurWeather on `furweather.laffiesphere.com`, and
  furweather.com belongs to someone else). `furweather.laffiesphere.com` and
  `efweather.laffiesphere.com` answer with a 301 to the same path on
  weatherfur.org (Cloudflare redirect rule in the laffiesphere.com zone), so
  printed QR codes keep working; `www.weatherfur.org` redirects to the apex.
  Internal names stay: the container `eurofurence-weather`, `furweather.sqlite`,
  the `efw` cache and storage keys. A hub still recognises the old
  "FurWeather/<version> hub" User-Agent.
- The container is still called `eurofurence-weather`; machine-health and the HA
  status push look for that name, so renaming it means updating those too.
- `/privacy` still redirects to Eurofurence's privacy notice (`PRIVACY_URL` in
  `app/main.py`). Once the site is not EF's, it needs its own.
- Repository: settled 2026-11-29. The code is public at
  `laffiesphere/Weatherfur` (renamed from `laffiie/EurofurenceWeather`; GitHub
  redirects the old names). weatherfur.org's own deployment (its config,
  events, compose file, deploy notes) is in the private
  `laffiesphere/WeatherfurHub`.

## Phase 3: hub and federation (built 2026-11-24)

Built, in the tree, tested (`tests/test_federation.py`) and tried live with
three throwaway containers (hub :8796, a fake EF instance :8797, a hostile
server :8795). Not on the live site yet. Details and the threat table:
docs/areas/hub.md, "Hub and federation".

Before the live site becomes the hub:

- Rebuild the live container with this tree and set `"hub": {"enabled": true}`
  in its config. Leave `allow_private` and `allow_http` off there.
- Take EF31 out of the hub's own events once EF runs its own instance, so
  `/e/ef31` (printed QR codes) leads to theirs.
- Move the hub's own config.json and events.json out of the repository into
  the data directory, with a config.example.json in their place (decision 8).
  Needs the Dockerfile's `COPY config.json` and the compose file changed.
- Repository renamed to `laffiesphere/Weatherfur` (2026-11-29), matching the
  image `ghcr.io/laffiesphere/weatherfur`. Never create a new repository
  under the old name `EurofurenceWeather`: it would take over the redirect
  that EF's fork and old links rely on.

Later: signed manifests; an alias for clashing slugs; the instances on the
hub's map.

## Climate view (orange), built 2026-11-28 (tree only)

The user: sub-seasonal and seasonal prediction are real science, so the
crystal ball (kept as a gag) needs a serious companion. `/climate`, orange,
in the top bar and as a "Climate" tab on every event page (to `/climate#<slug>`).

- Why it matters in a suit: +7 % water per °C (Clausius-Clapeyron), hot
  extremes rise fastest (IPCC AR6: once-in-10-years heat 2.8× at +1 °C,
  5.6× at +2 °C), heavier downpours. Then "how far ahead can anyone see":
  forecast, sub-seasonal, seasonal, climate, each with where it is on the site.
- Per event (real dates only; "+N" test entries and hub-listed events are
  left out): its days ± a week, its own hours, scored with the visitor's suit:
  then = ERA5 1961-1980, now = ERA5 base years (2006-2025), soon = 2036-2050
  from 7 CMIP6 HighResMIP models (Open-Meteo climate API) by the delta method:
  Tmax by quantile, Tmin mean, dew point by the models' change, wet hours
  +7 %/K, rain frequency unchanged (models' verdict shown beside). Soon =
  all models pooled, range = models one by one. A "models against
  measurements" line compares their 1961-80 → now warming with ERA5's.
- `app/climate/` (data.py fetch + refresher thread, projection.py), config
  `climate` section, `/api/climate`, `python -m app.cli climate`,
  static/climate.{html,css,js} (EN + DE inside), nav.js entry + event tab.
- Cost: once per place ~75 Open-Meteo calls, ~200 kB kept. Scoring ~3.5 s per
  place and suit, cached 6 h; the refresher warms the four presets.
- Open: the user's review of wording and method; a link from the super
  crystal ball card itself (longrange.js was being edited elsewhere).

Second pass 2026-11-28 (user: Global South must stand out, colours on to
red, ladder like warming stripes, compact cards with graphs, CMIP scenarios
to 2100 behind an expander):

- "Who feels it most": the north warms more in degrees, the south crosses
  the dangerous thresholds. Equal Earth world map (static/vendor/
  world.countries.json from Natural Earth 1:110m via tools/build_countries.py)
  of extra days with heat index > 35 °C (CCKP hi35) or warming in °C, per
  SSP and 2040-59 / 2080-99; dumbbells for 8 northern and 8 southern
  countries; IPCC AR6 vulnerability numbers.
- World Bank CCKP (CMIP6 0.25°, CC BY 4.0) in app/climate/cckp.py: 65
  all_countries products, ~250 kB once (<data>/climate/cckp.json.gz).
- Scenarios per event (`/api/climate?event=&scenarios=1`, on opening the
  card's expander): the daily models' pattern per degree × the CCKP warming
  of the event's months in its country (p10/median/p90, less what already
  happened by "now"); hours scored at 0..7 K steps and read off between.
  EF31 full suit by 2080-99: SSP1-2.6 6.5, SSP2-4.5 6.1, SSP3-7.0 5.4,
  SSP5-8.5 5.1 (now 6.9).
- Cards: warming stripes of the event's weeks 1961-2025 (ERA5, store now
  starts 1961) + hatched models block, headline + chips, FSI timeline,
  then/now/soon bars; expander: scenario chart + table, full table, checks.
  `?open=<slug>|all` opens the expander.
- Ladder: four rungs in the warming-stripes palette, blue to deep red.
