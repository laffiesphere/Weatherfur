# Spec: Sort the project into clear areas

- Status: approved
- Date: 2027-01-02

## Goal

A person or an agent who works on one area reads only that area. The site does
not change for visitors, organizers or furcasters.

## What costs the most now

Measured on 2027-01-02, in the 44 logs of sessions and agents on the maintainer's machine:

- The median session reads 174,000 characters of command output. That is about
  45,000 tokens, if one token is 4 characters.
- Commands that search with `grep` gave about 60 % of all command output.
  Sessions search because nothing tells them where a thing is.
- Sessions open the same large, mixed files again and again:

| File | Lines | What is mixed in it |
|---|---|---|
| `app/main.py` | 1,422 | The start of the app, 57 addresses, the maps, the widget |
| `docs/ARCHITECTURE.md` | 961 | All areas, plans and history in one file |
| `static/app.js` | 3,366 | The whole event page |
| `app/maps.py` | 2,236 | Settings, reading, drawing and serving of the model maps |
| `app/admin_ui/admin.html` | 1,187 | All sections of the admin |

Two scripts are not used since 2026-12-13: `app/admin_ui/admin.js` (4,285 lines) and
`static/furcaster.js` (1,043 lines). Their replacements are in use. They cost few
tokens, but a reader can change the wrong file.

## What changes

```mermaid
flowchart LR
    subgraph Before
        direction TB
        a1["CLAUDE.md<br/>no map of the code"]
        a2["app/<br/>68 files side by side"]
        a3["ARCHITECTURE.md<br/>everything in one file"]
    end
    subgraph After
        direction TB
        b1["CLAUDE.md<br/>with a short map"] --> b2["One area:<br/>one folder in app/<br/>one page in docs/areas/<br/>one short rule file"]
        b1 --> b3["Shared base:<br/>the files directly in app/"]
    end
    Before ~~~ After
```

### The areas

| Area | Folder | What moves in | Its pages in `static/` |
|---|---|---|---|
| Weather and score | `app/weather/` | `fsi verdict meteo weather_codes allergy service point observing measurements outages warnfeed freshness` | `chart suit longrange climate` |
| Maps and radar | `app/mapping/` | `maps opera operacast geomet lightning` | `fieldlayer fieldgl mappick mapfence raincast` |
| Cons | `app/cons/` | `events places placeinfo look profiles instance howdemo` | `index app evlook overview display embed widget` |
| Furcaster desk | `app/desk/` | `furcasters furcards forecasts contacts permissions second` | `furcaster`, `desk-*`, `furcards` |
| Applications | `app/signup/` | `applications applinks applook letters mail vault discord_connect` | `add-event add-discord my-event` |
| Hub | `app/hub/` | `federation hublink verify broadcast` | `verify broadcast` |
| Admin | `app/admin.py`, `app/admin_ui/` | stays | `console.css` |
| Data sources | `app/dwd/`, `app/providers/`, `app/worldwarn/`, `app/longrange/`, `app/climate/`, `app/geo/` | stays | |

What stays directly in `app/` is the shared base, such as `config`, `content`,
`auth` and `discord`. Every area can use it.

### How a session finds its way

- `CLAUDE.md` gets the table above in short form. It loads in every session.
- Each area gets a rule file of at most 40 lines in `.claude/rules/`. It names
  the files, the tests and the traps of the area. Claude Code
  [loads it](https://code.claude.com/docs/en/memory) when a session opens a file
  of that area. A search alone does not load it, so `CLAUDE.md` needs the map too.
- A test checks that each path in the map exists, so the map cannot become old.

## What does not change

- Addresses, pages, settings, stored data, and the commands `python -m app` and
  `python -m app.cli`.
- Files in `static/` keep their folder. Their place is their public address, and
  browsers keep offline copies.
- No new dependency and no build step.
- `admin.html` and `i18n.js` stay whole. To split them, the server or the pages
  must work differently.

One thing is visible in the admin's log: the name of a moved module changes, for
example from `app.opera` to `app.mapping.opera`.

## Questions for the maintainer

| Question | My proposal | Answer |
|---|---|---|
| The clean round said "Never delete files". May we delete the two unused scripts? | Yes. Git keeps them. | Yes, these two. The rule stays: a file goes only when it is proven unused and the maintainer approves it. |
| GitHub counts a moved block twice, so most splits are above 500 lines. Do they get `large-ok`? | Yes, for pull requests that only move lines. Each one shows a check that no other line changed. | Yes |
| How far do we go? | Steps 2 to 7 first. Decide about step 8 after that, with new measurements. | Yes |

## How we know that it works

- All tests pass after each step. The moves change only imports in the tests.
- The list of all addresses of the app is the same before and after each step.
- For a move, a script compares the lines before and after.
- Each page opens in a browser without an error after steps 5 and 8.
- After ten new sessions, we measure the command output again. We do not promise a
  number now.

## Pull requests

The first steps help the most and risk the least. Before each step, we check that no
open pull request changes the same files.

| Step | What | Risk |
|---|---|---|
| 1 | This spec | none |
| 2 | The map and the delete rule in `CLAUDE.md`, the rule files, the test of the map | none for the site |
| 3 | Delete the two unused scripts | low |
| 4 | Divide `ARCHITECTURE.md` into `docs/areas/`. Move the audits, the clean round and the finished part of `ROADMAP.md` to `docs/history/`. The A/B choices that still apply go to `docs/TASTE.md`. | none for the site |
| 5 | Divide `main.py`: the start stays, the addresses go to `app/routes/` | medium: the order of the addresses matters |
| 6 | Move `signup`, `desk`, `hub` and `mapping`, one pull request each, about 50 to 90 changed lines | low |
| 7 | Move `weather` and `cons`, one pull request each, about 250 to 300 changed lines | medium: many files import them |
| 8 | Divide `maps.py` and `app.js` into parts of less than 800 lines | medium |
