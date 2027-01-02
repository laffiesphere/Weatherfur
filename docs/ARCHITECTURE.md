# Weatherfur architecture

Where the project is going, the decisions it rests on, and what is built. The
README says how to run it; this says why it is shaped the way it is.

Each area has a page of its own in `docs/areas/`: [weather and score](areas/weather.md),
[data sources](areas/sources.md), [furcaster desk](areas/desk.md),
[applications](areas/signup.md), [hub](areas/hub.md) and [admin](areas/admin.md).
New decisions are in `docs/adr/`.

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
- **Federation is pull-based** (built 2026-11-24, see
  [areas/hub.md](areas/hub.md)). Each instance publishes a manifest of
  its events at `/api/v1/manifest`. The hub keeps a curated list of instances to
  read; nobody can list themselves, so the list is the operator's "trusted by"
  decision. If an instance is unreachable, the hub shows the last manifest it
  read and says so.
- **Stable short links.** `laffiesphere.com/.../ef31` redirects to wherever EF
  hosts. QR codes printed on badges keep working if EF moves servers.
- **Small conventions share one container.** Each one would cost about 50 MB,
  so memory is not the reason. One container means one thing to update, one
  admin login, and downloads shared between events in the same area.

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
