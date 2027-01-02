# Admin

## Admin (started 2026-11-21)

There is one admin per instance (decision 6), and `/admin` is reachable only
from the LAN (later also behind Cloudflare Access on the hub machine). A request
counts as from the LAN when it comes from a private address and carries none
of the headers a proxy adds: through the Cloudflare tunnel every request
arrives from the machine itself, but always with `CF-Connecting-IP`. The page
is served from `app/admin_ui/`, not `static/`, so none of it leaks through the
public site. Code: `app/auth.py` (passwords and sessions), `app/admin.py`
(its API), `app/desk/furcasters.py` (the furcasters' warnings), `app/content.py`
(the database), `app/images.py` (pictures), `app/weather/observing.py` (stations).

**Cloudflare Access (2026-12-22).** Optional, `app/access.py`. With
`admin.access_host`, `admin.access_team` and `admin.access_aud` set, a request
through the tunnel reaches /admin as well when it comes to that host name and
carries a `Cf-Access-Jwt-Assertion` the server checks itself: RS256 only, the
key by `kid` from `https://<team>/cdn-cgi/access/certs` (kept an hour), `aud`
must hold the application's tag, `iss` the team, `exp`/`nbf` with a minute of
leeway. Cloudflare's own check is not trusted alone: a request to the public
host name, or one without a good token, still gets 404. The Access e-mail goes
into the admin's log lines. On that host `/` leads to `/admin`. Verification
and the hub broadcast stay straight-from-home only.

**Discord (2026-12-22).** Optional, `app/discord.py`, set up in
`discord.env` in the data directory (mode 600, read again when it changes;
`DISCORD_*` environment variables win). *Login:* OAuth2 with the scopes
`identify` and `guilds.members.read`, no bot: the member's roles in the one
server decide. The Furcaster role (or Admin) gives the desk, the Admin role the
admin; the admin's home-network rule stays in front of it. The session is
the same signed cookie as a password login, with the member's name and id
(what they post is signed with it), for at most 12 hours, and ends when Discord
is switched off. The passwords stay. Register one redirect address per way
the site is reached: `https://<public>/auth/discord/callback` and, for the
admin, `http://<home address>:<port>/auth/discord/callback`. *Webhooks:*
furcaster warnings (one message each, edited as it changes, ends or is
withdrawn; the desk's test too, marked), the broadcast (visitor messages),
and the log (ERROR and CRITICAL, or `DISCORD_LOG_LEVEL=critical`; bundled,
one line at most once an hour, ten posts an hour at most, secrets hidden).
Posts go out from one background thread and never mention anybody.

**One login for both (2026-12-26).** Whoever is logged in to the admin gets the
desk without logging in again: a desk page without a login of its own asks
`POST /admin/api/desk`, which has the admin's checks in front of it (home network
or Access, the admin cookie, the site's own header) and sets a desk cookie from
the admin session. That cookie has the Admin role's rights at the desk, ends when
the admin session does, and is void once the admin password changes (or, after a
Discord login, once those are ended). It is never the other way round: a desk
login opens no admin. Logging out of the admin ends both. Both pages must be on
the same host, as cookies are per host: on the admin's own address the desk is
`/furcaster` there.

**The database.** What the admin and the furcasters write lives in
`admin.sqlite` in the data directory, apart from `furweather.sqlite`, which is
a cache of model output and may be deleted. Tables: `events` (each entry as
events.json has it, unknown keys kept) with `event_history` (every earlier
version, and deleted ones), `images` (WebP, served at `/uploads/<hash>.webp`,
cached for good), `warnings` and `forecasts` (the furcasters'), `cards` (who they are), `stations` (the instance's own,
with a hashed key each) and `readings` (what their sensors sent), and `meta`.
The first start with a data directory, or the first save in the admin, reads
events.json in (`events.adopt`); from then on the catalogue reads the database
(re-read when its revision changes, and every hour for the "+N" dates), and
every save writes events.json out again as a readable copy, with the one before
it in `backups/`. A copy edited by hand is noticed (its mtime is newer than the
last export) and can be taken over. The furcasters' first JSON file is read in
once and left where it is.

Built: **Events** (cards with cover, logo, link and dates; an editor with a
live preview: name and link, dates, pictures, its own colours (taken from the
cover, `app/cons/look.py`), the place on a map with the
stations near it, the stations for "now" and for MOSMIX, front-page text, the
forecast chain with each model's coverage, earlier versions), **Stations**
(own stations, their keys and last readings; the inventories), **Health**
(Open-Meteo calls against the free tier, counted per hour in the store; the
database; the native worker; the long-range refresher; the logins),
**Furcasters** (their shared password, their warnings). Still to come:

- **Events:** branding (an instance's colours and logo), and finding the DWD
  warning areas of a place instead of typing their ids.
- **Sources:** a bar showing which model covers which hours, from the event's
  own `sources.segments`.
- **Model lab:** meteograms of every candidate model at the venue, the index
  for each, and the ensemble spread.
- **Verification:** bias and mean absolute error per model and lead time
  against observations, including the index itself.
- **Health:** each model's run age against its cadence, and failures.

### Two site switches (2026-12-21)

Code: `app/switches.py`, kept in `admin.sqlite` (`meta`, key `site.switches`),
apart from the instance's area and models so an undo there never flips them.
Admin: `GET/PUT /admin/api/switches`.

- **WeatherFur API** (`public_api`, on by default; System tab, saved at once).
  Off: `/api/v1` (fsi, current, forecast, daily, warnings, scale, overview,
  point) and `/openapi.json` answer 404 JSON `{"api": "off"}`; `/api-docs`,
  `/docs` and their files the site's 404 page. `/api/nav` says `api: false`
  and `nav.js` drops the links (menus, footers, tabs; in running text the link
  becomes words). Not touched, because none of it is a third party reading
  the weather: the site's own pages, the widget and the kiosk (they read
  `/api/summary`, `/api/embed`, `/api/featured` and the like, never
  `/api/v1`), `/api/v1/manifest` (the hub; its own switch), the furcasters'
  warning feeds, `/api/v1/measurements` (the venue's sensors). `api.public_api_enabled`
  in config.json still wins.
- **Low spec mode** (`low_spec`, off; Forecast models tab, saved with the side
  bar, which shows the data use before and after). Off while on: the public
  model maps (`/api/maps` answers an empty offer with `low_spec`, the map
  pictures 404; the furcaster desk keeps its maps), OPERA radar (DWD/NOAA
  radar and lightning stay, the browser fetches those), new EC46/SEAS5/regimes/NAO,
  new climate-view data, the native ICON worker, and run checks every 10
  minutes (every 3 hours instead). Kept: the event forecast and its chain,
  "right now", official and furcaster warnings, pollen in the score, the hub.
  Pages say "off to save data" instead of "preparing".

## Each instance chooses its area and models (2026-11-24)

Code: `app/cons/instance.py`, `app/providers/usage.py`, `app/providers/health.py`;
the admin's **Area and models** tab; the furcaster desk's **Forecast models**
card.

**The catalogue grew to 20 models.** New, all through Open-Meteo: NOAA GFS and
GEFS, Météo-France ARPEGE (Europe, World), AROME and AROME HD, Met Office
Global 10 km, UKV 2 km, MOGREPS-G and MOGREPS-UK. Every answer is
2.7-6.6 kB gzipped, the same as ICON's (measured 2026-11-24).

**Setting up an instance.** The admin opens on this tab until the area and
models are saved:

1. **Area.** A box on the map (draggable corners or typed). It is capped at
   14° by 20°, and an allowed regional model's domain may be at most half
   covered by it: an instance never takes a whole domain. Events in and
   outside the area are listed.
2. **Models.** Each model shows how much of the area it covers (with its
   real domain outline on the map), its grid, horizon and cadence, what it
   lacks, and two costs a day: through Open-Meteo, and natively.
3. **Chain.** Automatic (2026-12-26): every event has the best chain for its
   region, see "The regions" in
   [Data sources](sources.md). Or by hand: one chain for the site, or one
   for an event. The page shows which model each event gets on which day,
   leaving out models that do not reach it, and marks an event whose own
   choice differs from its region's. The table is a judgement from the
   providers' documentation: verification at the venues may change it
   (decision 3).
4. Saved to `admin.sqlite` (`meta`, key `instance.models`, with a history of
   40 changes; automatic is `sources: null`). Precedence: an event's own
   chain, then the site's by hand or automatic, then `sources` in config.json,
   then automatic. Once set up, an event's
   chain picker offers only the allowed models.

**The venue and the hub (second pass, same night).** The tab starts with
"Your convention": a name, a point (typed, clicked on the map, or the pin
dragged) and a picture (uploaded as a cover, WebP). The area is suggested
around the venue (about 4° by 6°), "Centre on the venue" moves it there, and
a venue outside the area cannot be saved. "Show us in the Weatherfur hub" is
the instance's consent: `/api/v1/manifest` then gives the name, venue,
picture, address and upcoming events (no samples); otherwise only
`{"listed": false}`. The hub's operator still decides whom to list
(decision 5), and reading manifests is phase 3. The area box moves as a
whole by dragging it or its middle handle (also by touch); the models are a
dense grid of tiles, each naming its producer.

**The venue is one of the events (2026-11-28).** "Your convention" is now a
choice among the instance's events, not a second form: the venue's name, point
and picture (the event's cover, else its logo, if uploaded here) come from the
chosen event and follow it when it changes; `venue.event` keeps its slug. With
no events at all the tab opens "Add an event" first. A venue typed in before
stays until an event is chosen. Without a saved venue the tab preselects the
biggest real convention inside the saved area.

**The line to the hub (2026-11-28, `app/hub/hublink.py`).** Health has a
"Weatherfur hub" card: when a hub last read `/api/v1/manifest` (recognised by
its User-Agent "Weatherfur/<version> hub", kept in `meta` key
`hub.last_read`, written at most once a minute), whether the hub's address
answers from here (probed only when Health is open, cached 5 minutes), and a
toggle for the hub listing (`PUT /admin/api/hublink`, which changes only
`hub.listed`). Verdicts: ok, waiting (never read), quiet (no read for 3 h),
problem (hub not reachable), off.

**Discord** (`site.discord_url`, default the project's server, empty hides
it): "Ideas? Discord" in the For organisers menu, a footer link on the front
and event pages, a link in the front page's organisers band, and a
"suggest a model" line under the admin's models.

**Furcasters may switch** the chain's lead model and first ensemble between
the allowed models, if the admin ticks it. Each switch keeps their name and
note; the admin can put back any earlier setting from the history.

**Health per model:** the run Open-Meteo serves against the model's cadence
(`late` when the next run is two hours overdue, `stale` after two cadences
plus six hours), and the chain's fetches since the start (`failing` when the
last one failed). The instance's status is the worst of the models in its
chain. Shown in the tab, under Health, and on the desk.

**API access (2027-01-02).** `app/apikeys/admin.py` under `/admin/api/api-access`, with
`app/admin_ui/admin-api-access.js`. The admin lists the API tokens, makes one by hand,
changes its limit, stops, starts and replaces it. A new token is in the answer once.
