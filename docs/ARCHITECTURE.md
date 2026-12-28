# Weatherfur architecture

Where the project is going, the decisions it rests on, and what is built. The
README says how to run it; this says why it is shaped the way it is.

## Goals

- **A public repository anyone can run.** A meteorologist sets up an instance
  for their convention with their own choice of models, in their own Docker
  container, without touching code.
- **Europe first, DWD at the core.** Germany is covered best, Poland next (there
  is interest from there). The US is left to forks for now.
- **One hub, many instances.** The hub on weatherfur.org lists every
  convention. Large conventions (Eurofurence) host their own instance. Small
  ones run on the hub's machine, administered by its operator.

## Decisions

Taken 2026-11-12 between the developer and the meteorologist who owns the
project.

| # | Question | Decision |
|---|---|---|
| 1 | Rain probability for models that have none of their own | From ensembles: the share of members with at least 0.1 mm in the hour, which is MOSMIX's R101 definition. |
| 2 | One forecast or a choice of models for visitors | One stitched forecast for most visitors. A per-model view comes later, for people who know the models' strengths. |
| 3 | MOSMIX first everywhere? | No. MOSMIX is one model among others. Which one leads at a venue depends on the place, so verification against observations will decide (roadmap). |
| 4 | How to get model output | Open-Meteo as the default route, with its own processing switched off where possible. A native DWD route (GRIB from opendata.dwd.de) follows under the same model ids. |
| 5 | A hub listing all instances | Yes. |
| 6 | Accounts for convention staff | No. One admin per instance. Staff accounts add an attack surface for no real gain. |
| 7 | Hub domain | weatherfur.org (since 2026-11-29). |
| 8 | One repository or two | One public repository for the code, MIT. The hub is the same image with `hub.enabled`; its own config, events and data stay in its data directory, outside the repository. The name and the mark are not covered by the licence (README, "Licence"). (2026-11-24) |
| 9 | What the hub shows without asking | Nothing new: a new event, and a changed logo or website, wait for the hub admin. Dates, place and words of an approved event update by themselves. (2026-11-24) |
| 10 | An instance takes its consent back | Its events leave the hub at the next read; nothing of them is kept. (2026-11-24) |

## Roles: instance and hub

```
            hub on weatherfur.org (Weatherfur brand)
            ┌──────────────────────────────────────────────┐
            │ overview of every event, map, "trusted by"   │
            │ /ef31   ── redirect ──►  EF's own instance   │
            │ /e/smallcon              served right here   │
            └───────┬───────────────────────────┬──────────┘
   reads each instance's manifest (built)       │ its own events
                    │                           │
   ┌────────────────▼───────────┐   ┌───────────▼──────────────┐
   │ EF's instance on EF's box  │   │ hub machine: one         │
   │ EF theme, EF's admin       │   │ container, hub + small   │
   └────────────────────────────┘   │ conventions              │
                                    └──────────────────────────┘
```

- **One image, two roles.** An instance serves its own events. A hub is an
  instance that also lists other instances. The role is configuration.
- **Federation is pull-based** (built 2026-11-24, see below). Each instance publishes a manifest of
  its events at `/api/v1/manifest`. The hub keeps a curated list of instances to
  read; nobody can list themselves, so the list is the operator's "trusted by"
  decision. If an instance is unreachable, the hub shows the last manifest it
  read and says so.
- **Stable short links.** `laffiesphere.com/.../ef31` redirects to wherever EF
  hosts. QR codes printed on badges keep working if EF moves servers.
- **Small conventions share one container.** Each one would cost about 50 MB,
  so memory is not the reason. One container means one thing to update, one
  admin login, and downloads shared between events in the same area.

## Model framework (built)

Code: `app/providers/`.

### Products, providers, chains

**Products** are what a page needs: point forecast, "now", warnings, map
fields, radar, pollen, long range. Only the point forecast goes through the
framework so far.

**Providers** come in *families*: one adapter per way of fetching data. The
*models* themselves are data, in [`app/providers/models.toml`](../app/providers/models.toml):
id, domain (bounding box plus a boundary margin), horizon, native output steps,
member count, upstream id, metadata id, attribution and licence, and a
retirement date. An upstream rename, a new horizon or a retired model is an
edit to that file.

| Family | Models | Notes |
|---|---|---|
| `dwd_mosmix` | `mosmix` | Station MOS, as before. Carries its own rain probability (R101) and weather code. |
| `dwd_icon` | `icon_d2`, `icon_eu` | Native grid from opendata.dwd.de (phase 1b), with Open-Meteo as the fallback under the same id. |
| `dwd_icon_ensemble` | `icon_d2_eps`, `icon_eu_eps` | The same, member by member, for rain probability. |
| `openmeteo` | `icon_global`, `ecmwf_ifs`, `ecmwf_aifs` | One model per request, nearest grid cell, no downscaling. |
| `openmeteo_ensemble` | `ecmwf_ens`, `ecmwf_aifs_ens` | Used only for rain probability. |

**Chains** say, per event (or for the whole instance), which models a forecast
comes from:

```json
"sources": {
  "forecast": [{"model": "icon_d2", "until_h": 45}, {"model": "icon_eu", "until_h": 114}, "ecmwf_ifs"],
  "fill": ["ecmwf_ifs"],
  "probability": ["icon_d2_eps", "icon_eu_eps", "ecmwf_ens"]
}
```

For every hour, from local midnight to the horizon:

1. **Choose.** The first model that covers the place, has the hour, and whose
   `until_h` (hours from now) has not run out.
2. **Fill.** Variables the chosen model lacks come from the `fill` models.
   ECMWF AIFS, for example, has no gusts. A fill never replaces a value.
3. **Probability.** An hour without a rain probability of its own takes the
   first `probability` ensemble that covers it. MOSMIX keeps its own R101
   unless `replace_own_probability` is set.

Models are fetched lazily. A model the place is outside of is skipped with a
reason ("outside the DWD ICON-D2 domain"), and a model that fails hands over to
the next one. With no `sources` anywhere, every place gets the best chain for
its region (`app/providers/regions.toml`, since 2026-12-26; MOSMIX alone
before). `"sources": {"forecast": ["mosmix"]}` is still MOSMIX alone.

**The regions.** One table names, for each region, the models in order and
says why: the finest model made for the place first, ICON-EU to 78 h in
Europe (beyond that DWD publishes only every third hour), ECMWF IFS to day 15.
The first region whose country and measured model domain fit a place is its
region; the last one fits everywhere. `app/providers/recommend.py` leaves out
what does not reach the place and adds a backup: MOSMIX near a DWD station,
because it does not come through Open-Meteo, else GFS. Changing what a region
uses is a change to that table only.

### What every payload says about itself

`/api/summary` carries `sources`:

- `segments`: which model each stretch of hours came from, and which run;
- `probability`: which ensemble supplied the rain probability, when;
- `fills`, `skipped`, `problems`, `warnings`.

It also carries `credits`, which the footer shows. ECMWF data and Open-Meteo's
service are CC BY 4.0, so every model in use is credited. DWD is always
credited, because warnings, radar and observations are theirs. For MOSMIX alone,
`attribution` is unchanged.

The event page names the models in order ("Forecast from DWD ICON-EU, then
ECMWF IFS HRES. Rain probability from DWD ICON-EU-EPS, ECMWF ENS."). The footer
lists each model's run.

### A change in the index

The rain sub-score used to treat a missing probability next to a rain amount
as *measured* rain. That only held while MOSMIX, which always has R101, was the
only forecast. Now an hour counts as measured only when it is an observation
(`WeatherPoint.source == "poi"`). A forecast hour without a probability still
counts as certain rain, the cautious reading for a suit, but says so. The
score is unchanged. A chain with deterministic models and no ensemble gets a
warning in `sources.warnings`.

## How far the models agree (2026-12-23)

Code: `app/providers/spread.py`; event pages only (`events.page_summary`), not
widgets, the kiosk or the API. Six weather services' models (DWD, ECMWF, NOAA,
Met Office, Météo-France, ECCC), temperature only, in **one** request per
place, kept three hours. A coming day gets `temp_spread` (highs and lows from
lowest to highest model), its hours `temp_from`/`temp_to`.

- **At the venue's height**, unlike the chain's raw cells: for Innsbruck raw
  cells lay 10° apart, at one height 4° (measured 2026-12-23).
- **Far out**, with fewer than four models covering the whole day (from about
  day 8), the middle 80 % of ECMWF's ensemble widens the range. It is asked
  only then, at most twice a day per place. Two models without it: no range.
- The page says "high 5 to 8°" from 2° apart, draws a band on the meteogram,
  and the summary calls a day's high open from 5° apart. It never says
  "ensemble". The score does not change.
- Not where a country's law forbids combining models (`stitch`,
  app/worldwarn/policy.py), and off with
  `providers.openmeteo.model_spread: false`.

## What Open-Meteo does to model output

It serves raw NWP, not MOS. From their documentation and our own checks:

- **Grid cell.** By default (`cell_selection=land`) it picks a land cell "with
  similar elevation" from a 90 m terrain model, possibly kilometres away. We
  ask for `nearest`. For ICON that is the nearest cell of DWD's own icosahedral
  grid: the coordinates are identical to the native route's (checked
  2026-11-16 at Hamburg, Poznań and Munich).
- **Downscaling.** By default it corrects for the height difference between
  the cell and the place. We send `elevation=nan`, which uses the cell's own
  model height.
- **Blending.** `best_match` and the "seamless" models mix models and runs. We
  name one model per request and never use `best_match`.
- **Time steps.** 3- and 6-hourly output is interpolated to hourly, and
  `temporal_resolution=native` only changes that where Open-Meteo stores the
  native steps (the ECMWF ensemble), not for ICON-EU. So the chain works out
  the interpolated hours itself, from the catalogue's `steps` and the run's
  start. **The chain's order decides, interpolated or not** (2026-12-26): the
  first model that has the hour is used, and the page says from when its hours
  are interpolated. ICON-EU therefore leads to +120 h, 3-hourly after +78 h.
  Before, a later model with a real hour went first, so ICON-D2, ICON-EU,
  ECMWF, GFS gave days 4 to 6 as ECMWF, then GFS, then ECMWF again. To hand
  over where the hourly output stops, give the model an "until".
- **Weather codes.** Thunderstorm codes are explicit for ICON and derived from
  instability for ECMWF (`thunder` in the catalogue).
- **Their own `precipitation_probability`** comes from 0.25° ensembles. We do
  not use it; we compute ours from the ensemble members the chain names.
- **Run times** come from `/data/<id>/static/meta.json`. For the DWD models the
  id is the `*_native` dataset (`dwd_icon_d2_eps_native` and so on). The older
  ids stopped updating on 2026-10-06. That is why the DWD ensembles used to be
  "run not confirmed": we were reading the abandoned dataset. With the new
  ids every run is confirmed.
- **Traffic.** One answer is 2-7 kB gzipped per model and place, fetched once
  per run; the run check is 327 bytes every 10 minutes per model. A five-model
  chain for an event costs under 0.5 MB a day, less than the MOSMIX file it
  replaces (19 kB per fetch, about 0.9 MB a day).

Free use covers non-commercial sites, and a volunteer site with a tip jar is
named as one in their terms. The limit is 10,000 calls a day. A self-hosted
Open-Meteo or a paid key changes only `providers.openmeteo` in `config.json`
(`forecast_url`, `ensemble_url`, `meta_url`, `api_key`).

## Native DWD route (phase 1b, built, off by default)

**Decided 2026-11-16: the native route is opt-in.** DWD publishes whole fields
only: every variable, every hour, the whole model domain, in one file. A point
forecast therefore means downloading hundreds of megabytes per run to keep a
few numbers, which this machine's traffic budget cannot carry. Open-Meteo has
done exactly that download once for everyone and answers with the same
model's same native grid cell in 2-7 kB. So `providers.dwd_icon.enabled`
defaults to false, and the ICON models come through Open-Meteo (see "What
Open-Meteo does to model output"). The route stays for an instance with the
bandwidth to spare, such as Eurofurence on its own servers.

Code: `app/dwd/ccsds.py`, `app/dwd/grib2.py` (`decode_message`),
`app/dwd/icon_native.py`, `app/store.py`, `app/providers/dwd_icon.py`,
`app/worker.py`.

### The source: `opendata.dwd.de/weather/nwp/v1`

DWD's newer tree has the model on its own icosahedral grid, one uncompressed
GRIB2 file per variable, run, step and ensemble member:

```
v1/m/<model>/p/<VARIABLE>/r/<run>/s/PT<hhh>H00M.grib2
v1/m/<model>/p/<VARIABLE>/r/<run>/e/<member>/s/PT<hhh>H00M.grib2
```

That is direct model output: no regridding (the old `regular-lat-lon` files
are interpolated by DWD) and no interpolation in time. The files are
CCSDS-packed (template 5.42), so a single cell cannot be cut out with a range
request. Each field is downloaded and reduced at once to the cells the events
need. The coordinates come from `CLAT`/`CLON` and are cached in
`data/grids/`; every field's grid UUID is checked against them.

Checked against real data on 2026-11-16:

- **The nearest native cell is Open-Meteo's cell.** For Hamburg, Poznań and
  Munich it is the same coordinates, e.g. 53.557, 9.996.
- **Values agree** with Open-Meteo's ICON-D2 within what a different run
  explains.
- **The time ranges are as documented.** `TOT_PREC` is accumulated from the run
  start; `ASWDIR_S`/`ASWDIFD_S` are averaged from the run start; `VMAX_10M` is
  the maximum of the last hour. Hourly values are taken from the product
  template's stated range, never assumed. ICON-D2 has no `WW` at step 0.
- **Hourly output reaches:** ICON-D2 and ICON-D2-EPS 48 h; ICON-EU 78 h in the
  00/06/12/18 UTC runs and 51 h in the others; ICON-EU-EPS 75 h. Native reading
  stops where hourly output stops, and the chain's next model takes over:
  **no interpolation anywhere on this route.**
- **Native output has no sunshine duration.** A day without one now shows no
  sun line rather than "0 h".

### Cost per run

Measured, for the hourly reach of one run:

| Model | Files | Download |
|---|---|---|
| ICON-D2, 10 variables | 490 | ~350 MB |
| ICON-EU, 10 variables, to 78 h | 790 | ~740–780 MB |
| ICON-D2-EPS rain, 20 members | 980 | ~620 MB |
| ICON-EU-EPS rain, 40 members, to 75 h | 3,040 | ~850 MB |

On this machine a run takes 2–5 minutes. The store keeps a few kilobytes per
place per run.

### The worker

It runs inside the server process. A lock file ensures that only one process
fetches. Every 10 minutes it does the following:

1. **Plan.** For each open or live event (and the venue, if `config.json`'s
   default chain names native models), it lists the native models of the chain
   that cover the place, and how far ahead they are needed: to the event's end
   plus travel days, at least 30 h for the strip, and at most the link's
   `until_h` and the model's hourly reach. A model no open event needs is not
   fetched. Sample events are skipped unless `include_samples` is set.
2. **Pick the run.** It takes the newest run that is complete to the needed
   step, newer than the stored one, and on the model's `every_h` schedule. The
   run is fetched to the step needed plus one schedule interval, so the data
   still reaches far enough until the next run arrives.
3. **Budget.** A run that would push the day's download over
   `max_mb_per_day` waits for the next UTC day; the stored runs stay in use.

Pages never wait for the worker. `app/providers/dwd_icon.py` reads the store
and fills today's elapsed hours from earlier runs, the way MOSMIX keeps its
morning. Until a run is stored for a place, it answers through the model's
Open-Meteo fallback under the same id. The same happens when the data is stale
or native fetching is off. The page footer then says "via Open-Meteo", and the
payload carries `via` and `fallback_reason`.

Settings (`providers.dwd_icon` in `config.json`): `enabled` (false), `every_h`
(6), `every_h_by_model` (e.g. `{"icon_d2": 3}`), `max_mb_per_day` (6000),
`include_samples` (false), `poll_minutes` (10), `stale_after_h` (18).

Tools:

- `python -m app.cli fetch --dry-run` shows what would be fetched and at what
  cost.
- `python -m app.cli fetch` fetches it in the foreground.
- `/api/worker` shows the last cycle, the stored runs and today's download.

The image now includes `libaec0`.

## Coverage: Germany and Poland

| Product | Germany | Poland |
|---|---|---|
| Point forecast | MOSMIX, ICON-D2, ICON-EU, ECMWF | MOSMIX (71 stations); ICON-D2 west of 20.34° E only; ICON-EU; ECMWF |
| "Now" | DWD POI reports, own sensors | DWD POI at some stations (12375 Warszawa-Okęcie has it). IMGW's public synop API (`danepubliczne.imgw.pl/api/data/synop`) is a candidate |
| Warnings | DWD WarnWetter | MeteoAlarm, like the rest of Europe (app/worldwarn/meteoalarm.py, 2026-12-26) |
| Radar | DWD WMS | EUMETNET OPERA via MeteoGate, drawn here (app/opera.py, 2026-11-28); NOAA MRMS WMS for the US |
| Radar forecast (optional, admin's Maps page) | DWD's RV product, two hours ahead: pictures straight from the WMS, the rain at the event through app/dwd/raincast.py (2026-12-27); then ICON-D2-RUC to six hours, numbers only (app/dwd/ruc.py, its own switch). Europe: OPERA's newest scan moved along its own movement (app/operacast.py). US mainland: ECCC's extrapolation from MSC GeoMet (app/geomet.py) | none |
| Lightning | EUMETSAT Lightning Imager WMS, read by the browser (app/lightning.py, 2026-12-04) | The same; NOAA nowCOAST WMS for the Americas and the Pacific |
| Model maps | ICON-D2 fields | ICON-D2 covers western Poland; ICON-EU needs CCSDS |
| Pollen | ICON-ART | Not checked yet |

## Configuration and data (phase 0, built)

- **The data directory.** The image sets `EFW_DATA_DIR=/data`, and
  `docker-compose.yml` mounts `./data` there. A `config.json` or `events.json`
  in it wins over the bundled copy. An empty directory changes nothing, so an
  existing install keeps working. `events.json` is re-read when it changes.
  Updating the image never touches `data/`. Later, the admin's writes and the
  worker's store go there too.
- **One schema.** `config.json` is read into pydantic models (`app/config.py`).
  It stays JSON: existing files keep working and no dependency is added.
  - Every value is type-checked. A value of the wrong type keeps its default
    and is reported, rather than stopping the site.
  - Unknown keys are reported. Keys starting with `_` are comments.
  - `config_version` (now 2) with `MIGRATIONS` lets an old file be rewritten
    on load.
- **`python -m app.cli`:**
  - `check` reads config and events the way the site does. It lists problems,
    broken events, typos in chains, and models that do not cover an event's
    place, and exits with 1 on errors. CI runs it.
  - `init` seeds a data directory.
  - `schema` prints the JSON Schema the admin forms will come from.
- **One event per address.** The plan was to turn "the venue" into the default
  event. Instead the venue stays the default for requests that name no event,
  so nothing changes for existing users of the API or the board, and everything
  can also be addressed by event:
  - `/e/<slug>/display`, the info kiosk, with a QR code to the event's page;
  - `/embed?event=<slug>`, the widget, showing the event's own hours;
  - `?event=<slug>` on every `/api/v1` endpoint, including `/point`.
- **Publishing.** `.github/workflows/image.yml` builds
  `ghcr.io/laffiesphere/weatherfur` for amd64 and arm64 on a version tag.
  `tests.yml` runs the tests and `check` on every push.
  `compose.example.yml` is the starting point for running the published
  image. The image starts through `python -m app`, so `network.bind_host`
  decides where it listens.
- **Not done:** renaming the container (`eurofurence-weather`), because
  machine-health and the HA status push look for that name.

## Admin (started 2026-11-21)

There is one admin per instance (decision 6), and `/admin` is reachable only
from the LAN (later also behind Cloudflare Access on the hub machine). A request
counts as from the LAN when it comes from a private address and carries none
of the headers a proxy adds: through the Cloudflare tunnel every request
arrives from the machine itself, but always with `CF-Connecting-IP`. The page
is served from `app/admin_ui/`, not `static/`, so none of it leaks through the
public site. Code: `app/auth.py` (passwords and sessions), `app/admin.py`
(its API), `app/furcasters.py` (the furcasters' warnings), `app/content.py`
(the database), `app/images.py` (pictures), `app/observing.py` (stations).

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

**A second factor for advisories (2026-12-28).** `app/second.py`. Optional
per furcaster: the desk asks each Discord login to set it up, and the admin can
make it a must for everyone (Furcasters section). Posting, changing, ending or
deleting an advisory, and the test notification, then also need a six-digit code
from the furcaster's authenticator app (TOTP, RFC 6238, written out with the standard
library). The check is in `furcasters._may`, in front of each of those routes;
the desk only asks when the server refuses (header `X-FW-Second`: `code`, `setup`
or `discord`) and then repeats the change by itself. One code unlocks that
browser for 30 minutes (cookie `fw_second`, tied to the Discord account and the
phone). Setting up needs a setup code from the admin (once, 48 hours, one
Discord account), so a stolen Discord login cannot add a phone; a new setup code
is also the way back after a lost phone, and stops the old one at once. The
shared password names nobody, so it cannot post advisories once it is a must. A
desk opened from the admin needs no code: the admin's own checks are in front
of it. With `admin.lan_only` off that is the admin login alone. The shared key
is an HMAC of a random salt (table `second_factors`) with the instance's secret in
`auth.json`: losing `auth.json` means setting up every phone again.

**Applications (2026-12-22).** `app/applications.py`, the form at
`/add-event` (the front page's "Yes, add my event" and For organisers lead
there). Four steps (2026-12-28): the event, where it is, an email address, and
extras. Only the email is a must; a con without a website is as welcome, and
the search for the venue asks Nominatim through `/api/applications/places`
(on the button only, 30 an hour per address). An application never publishes anything: it waits in the admin's
Applications section. Proof that the applicant runs the con: the
`/.well-known/weatherfur.json` file the Verified tick reads, listing this site
and the proposed slug (approved: verified, re-checked daily), or a DNS TXT
record `_weatherfur.<domain>` with a per-application code (approved: vouched
for). English and German (static/i18n.js, `apply.*`). Without proof it still arrives, marked. Against abuse: Cloudflare
Turnstile (`turnstile.env` in the data directory; the widget "Weatherfur add
event" is for weatherfur.org only, a test copy uses Cloudflare's test keys),
a hidden trap
field, a signed ticket (at least 4 s, at most a day), 3 a day per address,
50 open at most, plain text only, no weather fetched before approval. The
applicant's key stays in the address fragment (the server keeps its hash);
the email only in the admin, encrypted in the database (`app/vault.py`, the key
comes from `auth.json`), deleted on decision or after 60 days; with the con's
tick it stays while the event is listed.
Without that `auth.json` the saved addresses cannot be read, so back it up; a
backup that holds both files opens them. The version before the encryption can
still run on the data: it sees those addresses as empty.
New applications and found proofs go to `DISCORD_WEBHOOK_APPLICATIONS`;
approving one with a Discord server and role sets up the con's own login.

**A con connects its Discord (2026-12-28).** `app/discord_connect.py`,
`static/add-discord.js`, on with `DISCORD_CONNECT=on` in `discord.env`. "Add to
Discord" in the form opens Discord's window; the con picks its server there, and
its Furcaster role by name in the form. Discord names a server's roles only to an
application that is in it, so the site's application is added as a bot with no
permissions; Discord's answer to the code then holds the server and its roles.
No bot runs and there is no bot token, and the con may remove the bot again. Only
somebody with "Manage Server" can add it, and the server is read from Discord's
answer, not from the address. The chosen role comes back with the application as
a signed pick, so typed IDs are refused while this is on. In the developer portal
the login's application needs "Public Bot" and "Requires OAuth2 Code Grant"; the
redirect address is the login's. Off: the form asks for the two IDs.

Until it is decided, the applicant changes the details on the request's own
page (`/edit`, 2026-12-28). Another website drops the proof and its code; the
admin sees what stood there before, and approving names the version that was
read (`rev`), so a request changed in between is refused.

After the approval the same page suggests changes to the live event
(`suggest`, 2026-12-28): name, kind, dates, place, website. They wait in the
admin, old beside new, and go online with "Put it online" (`accept_change`),
which writes only those fields. A pin more than 5 km away drops the stations
and warning areas picked for the old place; a new website without proof drops
the Verified tick. The link works until the event is over.

**The con's own pictures and colours (`app/applook.py`, 2026-12-28).** On the
same page (`static/my-event.js`) a con adds a logo, a banner and colours. An
upload becomes WebP at once and waits in `pending_images`, readable only with
the con's link or in the admin; it moves to `images`, and so to its public
address, when the admin approves. The admin sees the look now and the one asked
for side by side. At most 12 MB and 50 megapixels a picture, 8 waiting for one
request and 150 MB in all; unused ones go after a day. The address the con may
leave for news gets letters, never links (`/contact`).

The search for the venue also takes coordinates in the usual spellings
(`static/coords.js`); the city then comes from Nominatim.

**The link (`app/applinks.py`, 2026-12-28).** A con has no account: a link
opens its request. The email address is who it is; a link is a key, and new
ones can always be made. Lost: the con types its address
(`POST /api/applications/link`, the same answer whether it is known or not) and
gets a new link. Leaked: "Make a new link" (`/renew`) stops all others. The
mailbox gone too: the admin sends a link to another address. After the
decision only an HMAC of the address stays, until the event is over. Links
sent on request count only once opened, so a stranger who types the address
cannot push out the team's links.

**Email (2026-12-28).** `app/mail.py` sends over SMTP, through any provider,
and is off until `mail.env` in the data directory holds `MAIL_HOST`,
`MAIL_USER`, `MAIL_PASSWORD` and `MAIL_FROM` (optional `MAIL_PORT`, 587, and
`MAIL_REPLY_TO`) and `site.public_url` is an https address. `python -m app.cli
mail` says what is missing; `--to you@example.org` sends a test. The letters
(`app/letters.py`) bring an applicant back to their request and tell them their
event is online, the second with a key of its own. The first one's link
holds the applicant's key, so it is written while they send it and cannot be
sent again later; turn the provider's click and open tracking off, or the link
passes through its redirect. The address may be a stranger's: the letter
carries no text of the applicant's but a plain name, and at most 3 letters go
out for one request, 2 a day to one mailbox and 100 a day in all.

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

**"Right now".** `app/observing.py` decides where an event's current reading
comes from: the station chosen in the admin (`observed: {source, id}` with
source `dwd`, `noaa` or `own`), else the forecast station if DWD publishes
reports for it (the POI directory listing, read every six hours, says which
of ~970 do), else the nearest station that reported in the last two hours
within `observing.max_km`: a DWD one, or an airport METAR from NOAA's Aviation
Weather Center (one bounding-box request, kept ten minutes). NOAA's inventory
of ~7,700 METAR stations is kept in the data directory for a week, for the
admin's list of nearby stations. A METAR becomes a WeatherPoint (knots to m/s,
cloud groups to a share of the sky, the weather group to the site's WMO
codes); it has no precipitation amounts, so it never fills elapsed hours of
the chart (`_fill_elapsed_gaps` stays with DWD's reports). An own station is
one sensor of `/api/v1/measurements`; its key (`fws_...`, shown once, kept as
SHA-256) writes only as that sensor, and needs no instance token.

A picked DWD or NOAA station that sends nothing is replaced for "now" by the
station the site would choose itself (`observing.current`); an own station is
not. A silent station is logged as a warning, a failed request as an error.

**Furcaster warnings** are a traffic light: `green` (good to know, all clear),
`yellow` (take care), `red` (act now); the first version's `info`, `caution`
and `warning` are read as those. 24 kinds in seven groups, in words: no emojis
on any page.

Every page draws a warning with the same card (`static/warncard.js`, 2026-12-04):
the picture of the weather, a warning sign at yellow and red, the minutes left,
title, text, and the furcaster with their picture. One that has not begun is a
pre-warning, at most 6 hours ahead (`FURTHEST`). Who the furcasters are (card,
own words, links, picture) is in the `cards` table, shown on `/furcasters` and
edited on the desk's Profiles page, `/furcaster/cards` (`app/furcards.py`). `static/furcasters/furcasters.json`
only fills the table on the first start; the address of the same name is answered
from the table.

**Whose name is on it** (2026-12-28, `furcasters.signature`): the server decides,
not the browser. A Discord login signs as itself: the name on the profile linked
to that account, or else its Discord name. The shared password signs with a typed
name, but not with one linked to a Discord account; the admin password picks any.
Correcting an advisory without changing what it says keeps its author.

**What a role may change** (`app/permissions.py`, 2026-12-26) is a table in the
admin's Discord section: advisories, forecasts, the models, one's own card, everyone's card,
and a card's facts (name, degree, number, lead, adding and removing). The Admin
role may do everything; the instance's Furcaster role, a con's own and any further
role of the server have their boxes; the shared password keeps advisories,
forecasts and models. The session holds the roles from the login, the table is read on every
request, and each write asks `permissions.require(request, key)`.

**Forecasts in a person's own words** (2026-12-26, `app/forecasts.py`): a
furcaster writes a headline and a text for one day of an event or all of it;
several can work on a draft at the desk and sign it together, each from their own
login (`_signers`; a save that began
from an older version is a 409). The event page shows it with their names and
pictures (`static/forecastcard.js`), several by the same people under one
mention of them, until that day is over. Never part of a score, never a notification. Where
`policy.allows(country, "words")` says no (Japan, mainland China, Taiwan) none
can be written and none is shown.

**Contacts** (2026-12-26, `app/contacts.py`): a furcaster puts themselves down as
a contact for an event, on site or not, until it is over. The event page names
them, unless a forecast on it already does; pressing the names, or the faces on a forecast, opens their cards under
"Ask us about it" with the contact each prefers (`contact` on the card,
`static/askcard.js`), or all their links if they chose none.

**Warning notifications** (2026-12-04, an experiment): a warning with `notify`
(the desk's "Also send it to apps and feed readers") is also in
`/api/v1/furcaster-warnings?event=` and, as RSS 2.0, in
`/api/v1/furcaster-warnings.rss?event=` (`app/warnfeed.py`). Clients poll;
nothing is pushed and no subscriber is stored. Both list what stands now or is
to come, so a warning that is gone is over. An unreadable database is a 503,
never an empty list. The RSS id holds the time of the last change, so readers
show a changed warning again. Warnings posted before this, or without the
tick, stay on the pages only. Both sit under `/api/` because the bot check on
the pages would stop a feed reader.

Built: **Events** (cards with cover, logo, link and dates; an editor with a
live preview: name and link, dates, pictures, its own colours (taken from the
cover, `app/look.py`), the place on a map with the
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

Code: `app/instance.py`, `app/providers/usage.py`, `app/providers/health.py`;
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
   region, see "The regions" above. Or by hand: one chain for the site, or one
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

**The line to the hub (2026-11-28, `app/hublink.py`).** Health has a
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

### Data use

| Route | What it costs | Area-aware? |
|---|---|---|
| Open-Meteo | one call per model, place and run (+ a 1 kB run check every 10 min) | No need: it answers for one grid cell |
| NOAA NOMADS grib filter (GFS, GEFS) | 3.9 kB per step for 8 fields over 3°x3° (measured); one request per step | **Yes, cut on their server** |
| Météo-France API (ARPEGE, AROME) | one request per variable and step (~500-1,000 a run), free account | **Yes, cut on their server** |
| Météo-France packages (meteo.data.gouv.fr) | 330-780 MB per 6-hour file, ~5 GB per AROME run | No: whole domain |
| DWD opendata v1 (ICON, built) | 350-850 MB per run (measured) | No: whole domain, cut after download |
| Met Office on AWS (UKV, Global, MOGREPS) | 0.5-1 MB per UKV field and step, ~410 MB a run; global ~3.4 GB | No: whole domain |
| ECMWF open data | byte ranges per global field, ~0.6 GB per IFS run | No: whole globe per field |

So "never the full domain" means two things. The area always limits what the
instance forecasts, stores and shows. Only NOAA and Météo-France's API also
limit what is **downloaded**. For DWD, the Met Office and ECMWF, a native
route costs the whole domain, whatever the area is. That is why Open-Meteo
stays the default. The estimates in `usage.py` say which numbers were
measured and which were worked out.

### What we learned

- **Open-Meteo's metadata BBOX is not always the domain.** For the UKV it
  is not the grid. Bisecting Open-Meteo's own answers showed the real grid:
  a Lambert equal-area rectangle, x −1158…924 km and y −1036…902 km around
  54.9 N 2.5 W. At 52.5 N it ends at 11.2 E, so Hamburg is inside and
  Berlin is not. The catalogue now has `laea` for such domains.
- **An area outside the domain fails the whole request.** Open-Meteo
  answers "No data is available for this location". The chain hands over to
  the next model and says so, but the coverage check has to be right first.
- **Short runs are patched from long ones.** The UKV runs every hour, but
  most runs reach only about 13 h. The answer goes out to +48 h, and the
  hours past the newest run's end come from older runs. The same happens
  with AROME, ARPEGE and ICON-EU. The run named in the footer is exact only
  up to the newest run's reach.
- **MOGREPS-UK gives 3 members per run** at Open-Meteo, so its rain
  probability moves in 33 % steps. The chain check warns. A real
  probability needs the lagged runs together.
- **GEFS is stored 3-hourly** at Open-Meteo, so it is a probability of last
  resort for hourly hours.
- **AROME HD lacks six variables** (pressure, cloud, radiation, sunshine,
  visibility, weather code). It needs a fill model, and the chain check now
  says when one is missing.
- **Delays differ a lot.** From run start to availability at Open-Meteo:
  ICON-D2-EPS about 2 h, ICON-EU about 3 h, AROME about 4 h, UKV about 4.5 h,
  GFS about 7 h, ECMWF ENS about 10 h. Health judges each model against its
  own delay and cadence, not one fixed age.

## Hub and federation (phase 3, built 2026-11-24)

Code: `app/federation.py` (the hub), `manifest` in `app/api_v1.py` (every
instance), the admin's Hub tab. Tests: `tests/test_federation.py`, which run
a fake instance that misbehaves on purpose.

**Every instance** publishes `/api/v1/manifest` once its admin ticks "Show
us in the hub" (Area and models): `manifest_version` 1, its name, venue and
upcoming events (never samples, and never events it lists from others, so
two hubs cannot feed each other). A field may be added within a version; a
change of meaning needs a new number. The hub reads a newer version as far
as it understands it.

**A hub** (`hub.enabled`) reads the instances on its admin's list every
`hub.refresh_minutes`. Nothing is ever sent to the hub, so federation adds
no endpoint, token or login to it. What it reads is hostile until checked:

| Threat | What the hub does |
|---|---|
| A name that resolves into the home network (the hub runs beside HA, the FRITZ!Box, the VMs) | Every address the name resolves to must be public (`is_global`; IPv4-mapped IPv6 unwrapped). One private answer is enough to refuse. |
| DNS rebinding between check and request | The socket goes to the very address checked; TLS still checks the certificate against the name (SNI). |
| Redirects (to 169.254.169.254, the router ...) | Not followed. |
| Plain http, bad certificates | Refused (`check_base_url`, CERT_REQUIRED). |
| A flood, a slow drip, a gzip bomb | `max_manifest_kb` (Content-Length first, then counted), `timeout_seconds` for the whole request (read piece by piece, `read1`), `Accept-Encoding: identity` and any compressed answer refused. |
| Broken or deep JSON, wrong types | ManifestError; the last good list stays. |
| Markup, control and bidi characters in names | Strings only, NFC, control/format characters and `<` `>` removed, cut to length. The pages set text, never HTML. |
| `javascript:` and other links | Websites https only, no credentials, no quotes or spaces. |
| An event page pointing elsewhere | The hub's `/e/<slug>` leads to *the address its admin entered* + `/e/<slug>`; the manifest's own `url` is not used. |
| Logos (tracking, swapping, image bombs, SVG script) | Only `/uploads/<hash>.webp` of the instance itself; copied once at approval, as `image/webp`, WebP only, at most 16 Mpx, re-encoded and served by the hub. A bad logo leaves the placeholder, never blocks the event. |
| Too many events, absurd dates | At most 50; at most three weeks long, within three years. |
| A slug the hub already has | The hub's own event keeps it; between instances, the first added. The Hub tab says so. |
| An instance that is down | The last good list stays, marked on the overview once it is old ("last read ..."); after `hub.stale_days` it leaves the overview. Failures back off to once a day. |

**Feedback totals (2026-12-13).** An instance whose admin turns on "Share
feedback with the Weatherfur hub" (`hub.share_feedback` in the instance
settings, **off by default**, unlike the listing: the answers are the
visitors', so passing on even their totals is the instance's choice) adds to
each listed event a `feedback` block: `count`, `average` (one decimal),
`distribution` (how many gave "1" to "5") and `updated` (a day, not a time).
Never the words people wrote, the answers' ids or their times: the hub's
admin needs to know how the forecasts landed, not who said what. An event
with fewer than 5 answers sends nothing (`feedback.SHARE_FLOOR`), because
"two answers, both 1" from a small meet points at people someone may know;
the hub refuses a smaller count too. Totals still change answer by answer,
so a hub comparing two reads can see the score of the newest answer, never
who gave it. The hub checks every number against the others (whole numbers,
the spread adds up to the count, the average matches the spread within the
rounding) and drops a block that is not exactly right, keeping the event and
the last good totals; a manifest without the block clears them, and
withdrawing takes them with the events. They are kept in `hub_events.feedback`
and shown only to the hub's admin (Feedback tab, `hub`). An event's totals
reach the hub only while it is in the manifest, that is, until it ends.

Remote events join the catalogue (`events.catalogue()`); everything that
fetches model data for events uses `events.local_catalogue()`, so the hub
never downloads native model fields for someone else's venue. The hub
scores a listed event itself from its coordinates with its own chain.

`hub.allow_private` and `hub.allow_http` exist for testing on the home
network (the admin shows a red notice while they are on). A live test on
2026-11-24 ran a hub, a fake EF instance and a hostile server as containers
on :8796, :8797 and :8795.

Not done yet: signed manifests (the instance's key recorded when it is
added, against a lapsed or taken-over domain); an alias when two slugs
clash; the hub's map of instances by venue.

### Hub and federation: Verification (2026-12-21)

Anyone can run Weatherfur in Docker and call an event "Eurofurence". The hub
therefore vouches, per event, that the con's own staff run its page: a small
drawn tick beside the name (event page title, front page rows, featured card),
in the text's colour, with a popover ("Verified: run by the con's own staff.
weatherfur.org checked on 21 Dec 2026 that eurofurence.org points here.") and
a link to the hub's public record. Code: `app/verify.py`, `static/verify.js`,
the admin's Verified tab (`app/admin_ui/admin-verify.js`). Tests:
`tests/test_verify.py`.

**The proof** is that the con's official website points at the instance. The
hub's admin enters the official domain (a suggestion comes from the event's
*approved* website: a website change is gated). The con publishes either
`https://<domain>/.well-known/weatherfur.json`:

```json
{"weatherfur": 1,
 "instances": [{"url": "https://weather.example-con.org", "events": ["example-con-2027"]}]}
```

(read first: machine-checkable, and nothing else on a site can be mistaken
for it), or a link `<a href="https://weather.example-con.org">` (or to its
`/e/<slug>`) on its front page or on a page the admin names, on the domain.
Both are read with `federation.fetch` (public addresses only, HTTPS, no
redirects, 32 KB for the file, 512 KB for the page, no compressed answers);
the file is parsed field by field (https URLs only, slugs by the slug
pattern, at most 20 entries), the page's `<a href>` values compared after
normalising (scheme, host, port, path; a lookalike host never matches).

**The admin decides.** A passing check is not the tick: "Verify" gives it
(an instance's event only while its check passes; the hub's own events also
directly, method `admin`), "Revoke" takes it away, a new domain revokes it.
Kept in `hub_verify` (admin database): domain, page, verified, method, the
instance address it was verified for, first verified, last checked, last
good check, failures in a row, last result, a log of 30 lines.

**Kept true.** The hub's reader (`federation.Reader`) re-reads every verified
proof once a day. A failed day counts; after `GRACE_FAILURES` (3) in a row
the tick goes and the log says why; a good day resets the count. "Check now"
in the admin never counts a failure (three clicks are not three days). The
public record is withheld when the event is not shown on the hub (pending,
rejected, its instance withdrawn or stale) or when the instance's address on
the hub's list is no longer the one verified.

**From home or through Access.** Every verify endpoint for the admin
(`/admin/api/verify...`) uses `verify._guard`: `hub.enabled`, then either
`auth.from_home` (a private or loopback address *and* none of
CF-Connecting-IP, CF-Ray, X-Forwarded-For, X-Real-IP, Forwarded) or, since
2026-12-28, Cloudflare Access on the admin's own address
(`access.admin_through_access`), then the admin login. Unlike the rest of
/admin it ignores `admin.lan_only`: turning that off does not open
verification on the public address. Public: `/api/v1/verify/<slug>` (the record,
nothing the admin typed before the tick, no log), `/api/v1/verified` (the
ticks of the listed events), `/verify/<slug>` (the record as a page). Both API
paths stay up with the WeatherFur API switched off (`switches.API_EXEMPT`).

**Other instances never claim it themselves.** An instance that is not the
hub asks the hub's `/api/v1/verify/<slug>` for its own events only, with the
same guarded fetch, in the background, cached 6 hours (a failed read retried
after an hour, the last good answer kept up to 3 days). It shows the tick only
when the hub says `verified: true` for *its own* `site.public_url`, and the
tick links to the hub's record (`/verify/<slug>` there; on an instance that
path redirects to the hub). A rogue copy can draw a tick, but one click shows
the hub's record with the real address. The simpler option (never a tick on
instances, only on the hub) was weighed: the con's own instance is exactly
where people meet the page, so it gets the tick, from the hub only.

### Broadcast message (2026-12-21)

One message at a time for everybody (`app/broadcast.py`, kept in the admin
database's `meta` table, written in the admin's Broadcast section). Level
info, maintenance or critical; English and optional German; plain text only,
length-limited. It is shown from a chosen time until its end or until it is
cleared, and a planned window (start and end) is told to each visitor in
their own time zone. **Visitors** get a thin strip under the top bar of every
page and on the kiosk (`static/broadcast.js`, loaded by `nav.js`, read from
`/api/broadcast`, dismissable per message except critical). **Instance
operators** are addressed only by a hub: `/api/v1/broadcast/operators` (open
with the WeatherFur API switched off, like the verify records). An instance
reads it with the guarded fetch, cached 6 hours (retry after 1 hour, last good
answer kept 3 days, as for the tick), re-checks every field, and shows it only
at the top of its own LAN-only admin, never to its visitors. Managing it is
`/admin/api/broadcast`: on a hub only straight from the home network
(whatever `admin.lan_only` says; unlike Verification, not through Access
either), elsewhere like the rest of the admin.

## Phases

| Phase | What | State |
|---|---|---|
| 1a | Model framework: catalogue, families, chains, provenance, credits, index fix | Done 2026-11-12 |
| 0 | Data directory, typed config with `check`, event addresses, image workflow | Done 2026-11-12 |
| 1b | Native DWD route: worker, CCSDS, icosahedral grid and ensembles, calendar-driven fetching | Done 2026-11-16, opt-in |
| 2 | Admin: events, sources, health, furcasters | Started 2026-11-21: events, sources, health and furcaster warnings built; model lab and verification to come |
| 3 | Hub and federation | Built 2026-11-24: manifest, hub reader, approvals, Hub tab; signed manifests to come |
| 4 | Verification; ensemble long-range outlook (index per member) | |
| 5 | More of Europe: IMGW, MeteoAlarm, radar outside Germany | |
| 2b | Per-instance area and models, data estimate, model health, furcaster switch | Built 2026-11-24 (preview) |
| later | Model selection for visitors (decision 2) | |

Phase 0 went before 1b because the worker's store needs the data directory
to survive restarts.

## Open questions

- **ECMWF's own steps.** The catalogue says IFS is hourly to 90 h, then 3- and
  6-hourly, from Open-Meteo's documentation. That has not been checked against
  ECMWF's open data (data.ecmwf.int), which would also be the native route for
  it.
