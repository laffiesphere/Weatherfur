# Admin audit (clean round, 2026-12-13)

The staff area at `/admin` (home network only): `app/admin_ui/admin.html`,
its script and styles, `app/admin.py` (the API), `app/auth.py` (logins).
Screenshots of every part as it was: `/tmp/claude-1000/clean-shots/admin/before-*`
(1920 x 1080 and 1366 x 768, day and night; `-fold` = the first screen).

## How it was built

- One page, one script: `admin.js` (4,266 lines, one closure) and the shared
  `static/console.css` (also the furcaster desk's stylesheet).
- Seven tabs as a pill row under a big "Admin" title: Events, Area and
  models, Maps, Stations, Health, Furcasters, Feedback (+ Hub on a hub).
- Under them the public site's top bar (nav.js) with Log out.

## Every function, by tab

### Logging in
- First visit from the home network with no password: set the admin password (twice).
- No password and not from home: the CLI command to set one.
- Log in; log out (top bar).
- A 401 anywhere sends back to the login.

### Events
- Cards of every event (cover, logo, phase tag: on now / forecast open / coming / over,
  sample, dates not confirmed, error), sorted live, open, coming, past.
- Each card: copy its public link, Edit (Look when read only), open its page.
- Add an event.
- "/data/events.json was changed" warning when the readable copy was hand-edited.
- Where the events are kept (folded): database, since when, the copy;
  take events.json over again; take the bundled events.json (each asks twice).

### The event editor
- Sticky bar: back to all events, title, open its page.
- Side column: live preview card ("How it looks"), save state + Save, jump links.
- Name and link: name, short name, link (slug: follows the name for a new event,
  locked afterwards), kind, attendance, website.
- Dates: whole days switch, from / until (date or date and time; relative "+N"
  for test entries), summary in words, time zone (common + all), travel days,
  dates not confirmed.
- Pictures: logo and cover by click, drop or paste (Ctrl+V); remove; cover
  focus slider and drag-the-photo; photo credit; too-small cover warning (1600 x 400).
- Colours: style (Weatherfur / Accents / Tinted / Glow), two colours with
  swatches suggested from the cover, live page preview in a frame, dark / light.
- Place: map (click or drag the pin; DWD / NOAA / own stations as dots),
  venue, city, country, latitude, longitude; city / country / time zone / DWD
  warning area filled in from the pin (never over a hand edit; "Use these" offer).
- Weather stations: "Right now" station (automatic or a chosen DWD / NOAA / own
  one, nearest first, also by clicking a dot); in Germany: MOSMIX station
  (nearest or chosen) and DWD warning area; link to its forecast models.
- On the front page: show under "Trusted by", alternative full name; folded:
  tagline and about for the hub and the API; testing: sample, show the coming days.
- Info kiosk: layout (detailed / simple), quick unit sets (screen's own, Europe,
  UK, US), temperature, wind, clock; link to the kiosk.
- More: earlier versions (put one back in the form), the entry as JSON, delete
  (asks twice).
- Unsaved changes: "Not saved yet", leave dialog on back / tab switch,
  browser warning on closing the page.

### Area and models (first tab until the instance is set up)
- Set up hello for a new instance.
- Your convention: pick one of the events, edit it / add another,
  "Show us in the hub" (opt-out, with what leaving means).
- Areas: map with boxes (drag corners, move), numbers for the chosen box,
  centre on the venue, fit to our events, add an area, remove an area, size and limit.
- Events in the area: one tick or the list outside.
- Models: tiles with coverage, grid, range, runs, members, missing variables,
  costs (Open-Meteo, native); sort by producer / update / size / range;
  domain outline on hover; Discord / fork note.
- Forecast chain: explanation, bar along the days, "Suggest a chain",
  forecast / rain probability / fill-in lists (drag, arrows, until hours, add,
  remove); furcasters may switch; chains per event (switch; a row per event
  with a mini bar; default or own chain editor with a validity check).
- Pollen source: automatic / DWD / CAMS / off, with what it means per event.
- Data use: three tiles (calls, Open-Meteo download, producers' files), notes, problems.
- Test the connection: each ticked model at the venue now.
- Changes: the latest five, put back what was before.
- Save panel (shared with Maps): what is unsaved, data use before -> after
  (calls, data, maps, ICON files, monthly), light / noticeable / heavy, note, Save.

### Maps
- Map models (tiles with parameter chips coloured public / desk / off,
  "shown first", cost), each map's audience (off / desk / public), every map at
  once, contour lines, radar page, pollen, use summary, back to the usual maps.
- Test build: every map of a model, or one map for every model.

### Stations
- Own stations (beta): list (reporting, own key, last reading, used by),
  add / change (map, id from the name, sensor id), new key (shown once with a
  curl example), delete.
- Stations of the world: NOAA / DWD inventory facts, fetch NOAA's list now.

### Health (refreshes every 30 s)
- Open-Meteo: four meters, 30 days and today by hour.
- Models: status table.
- Weatherfur hub: listed switch, reachability, last read, what it gets, check now.
- The rest: native worker, long range, database, stations, passwords, data directory, events.

### Furcasters
- Furcaster password: state, set (twice), close their page.
- Their warnings: traffic light, state, end now, delete.
- Your own admin password.

### Feedback
- Likes and dislikes per event; texts with delete.

### Hub (only with hub.enabled)
- Add an instance; per instance: status, read now, take off the list;
  per offered event: show / not this one / hide, accept or keep a changed logo or website.

## What did not work for one volunteer

1. Seven pills in a row plus the site's own menu: two navigations, no sense of
   where the main work is. The editor replaced the event list, so switching
   between events meant back, scroll, edit.
2. ALL-CAPS everywhere: status tags, "HOW IT LOOKS", meter labels, the
   producer above each model, the cover slider's "TOP / BOTTOM".
3. Boxes drawn with edges (dashed storage box, tiles, rows, the hub tick box)
   and long lead paragraphs on every card.
4. Rare settings (coordinates, MOSMIX station, warning area, testing flags,
   kiosk units one by one) at the same weight as the name and the dates.
5. Area and models is one very long page; Health mixes status with a switch;
   your own password sat under Furcasters.
6. Shared stylesheet: any change to the furcaster desk's console.css moved the admin too.
7. Bug: two functions named `ago` in the one closure, so the hub line on Health
   formatted "last read 10 min ago" as a date in January 1970.
8. Nowhere to moderate fanart; feedback only as likes and dislikes.

## The new structure (built 2026-12-13)

See the end of this file, "After".

## After

- A sidebar at the left edge (a little narrower below 1500 px, a scrolling
  row on a phone): Events; Weather: Forecast models, Model maps, Stations;
  People: Warnings, Furcasters, Mascot, Feedback; then System and (on a hub) Hub.
  Counts beside Events, Warnings (on now or coming) and Mascot (waiting).
  A/B `adm-nav` (a tab row along the top instead) settled 2026-12-13: the sidebar.
- Each section is a page of its own: a title, one short line, the main action on the right.
- The whole width beside the sidebar, no centred column (style.css gives every
  `<main>` the event page's 820 px; `.adm-main` lifts it). Grows with the window
  (checked at 1366, 1920 and 2560): the event list and the editor's side column
  widen a little, the editor's cards go to two columns once it has room (a
  container query), and Stations, Feedback and System put their cards side by side.
- Events: the list of events on the left stays while one is edited; the
  overview cards when none is open. The editor keeps its side column (preview,
  the save with its state, jump links), the leave dialog and every field.
  Order: name, dates, place, stations, pictures, colours, front page, kiosk, more.
  Folded: coordinates, MOSMIX station and warning area, testing flags, each
  kiosk unit, the hub texts, earlier versions, the JSON.
- Forecast models and Model maps keep the one save panel with the data use
  before -> after; Test the connection and Changes folded.
- Warnings (the furcasters' warnings) and Furcasters (their password, their
  desk) are two pages; your own password moved to System (with health and the hub listing).
- Mascot (the former Fanart): removed on 2026-12-20 with the public page /mascot;
  its files are in `legacy/mascot-page/`.
- System: the server's log (round 5, `app/logbuffer.py`, GET
  `/admin/api/logs`): the newest 2000 lines in memory, DEBUG up for the
  buffer while stdout and docker logs keep INFO up; secrets hidden before a
  line is kept. Counts per level for the last 24 h (a click shows that level
  and up), a minimum level, the part of the server (with its parents), a
  search, newest first, follow live every 4 s; tracebacks folded.
- Feedback: per event a bar of how happy people were (1 to 5) and the
  average, the old likes and dislikes counted in; what people wrote, with how happy they were.
  A switch "Share with the Weatherfur hub" (only totals of events with 5 or more
  answers, never the words), the same switch as under System, Weatherfur hub.
  On a hub: "From other instances", the same bars, approved first, waiting and
  not shown ones greyed.
- The address keeps the section (`/admin#feedback`), so a reload or a link opens it.
- Status words in sentence case (Healthy, OK, Idle...): the tags were in capitals before.
- Script split by section: `admin-core.js` (helpers, login, navigation, the
  leave dialog, map helpers), `admin-events.js`, `admin-models.js`,
  `admin-maps.js`, `admin-stations.js`, `admin-people.js`, `admin-system.js`.
  Styles in `app/admin_ui/admin.css` (the admin no longer loads console.css).
  The old `admin.js` stays in the folder, unused.
