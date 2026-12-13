# Clean round (2026-12-13)

Worktree `~/Weatherfur-clean`, branch `clean`. Test server: http://192.168.178.93:8815
(static/ is mounted live: reload the browser, no rebuild. Changes in app/ need
`docker restart furweather-clean`; tell the lead instead of rebuilding.)

## What the owner asked for
- Branding is over-explained. Condense. Self-explanatory beats explained.
- Less text, fewer capital letters (no ALL-CAPS labels/eyebrows), clean areas.
- Night mode: no white/light borders on boxes that have the same colour as the
  page. Separate areas by a slightly different surface tone or space, not lines.
- 16:9 first screens, clean.
- Top bar: logo/icon left-aligned (not centred). Sun/moon theme switch on the right.
- Front page: the featured weather forecast centred. The line
  "Be prepared for the weather" sits directly above the weather card.
  The card may show a timeline of the event (days of the con).
- Event pages: fewer buttons, easier access. The simple view must be simple
  enough for everyday users; detail stays behind one control.
- Audience: furries (suiters, partial suiters, con-goers). Use real fandom words
  where they help (con, fursuit, partial, suiter, headless lounge, dealers' den,
  fursuit parade, "suit up", paws) — check WikiFur / Furry dictionary, never invent.
- Human-readable code: short, named functions, a comment that says *why*.
  The owner wants to learn from it.

## A/B
Hard or taste-dependent choices go through `static/ab.js` (see its header:
data-ab-name on <html>, panel with ?ab). Add the experiment, keep both variants,
and log it below (name, variants, URL to compare). Do not decide taste alone.

## Rules
- Never delete files; replaced things can stay unused.
- Stay inside your own files (listed in your brief). Shared files (style.css,
  theme.css, i18n.js, nav.js) only through small, targeted edits.
- No deploy, no commits; the lead commits.

## A/B log
| name | variants | where | owner |
|---|---|---|---|
| front-days | tiles (day tiles, default) / bar (thin bar) / rows (before) | / : http://192.168.178.93:8815/?ab&front-days=tiles vs ?ab&front-days=bar vs ?ab&front-days=rows | front |
| front-below | short (events + organisers, default) / more (+ partners, furcasters) / all (before) | http://192.168.178.93:8815/?ab&front-below=short vs =more vs =all | front |
| tagline | plain / suit / ask | /guide?ab&tagline=suit | copy |
| tone | plain / furry | /any-missing-page?ab&tone=furry (404) | copy |
| ev-controls | two (suit + Details) / tabs (+ Forecast, Crystal ball tabs) | /e/<slug>?ab&ev-controls=tabs | event |
| ev-time | days (day list) / hours (hour row) / both | /e/<slug>?ab&ev-time=hours | event |
| ev-maps | off / on (small maps in simple view) | /e/<slug>?ab&ev-maps=on | event |
| ev-details | toggle (one "Details" button) / pair (Simple \| Details) | /e/<slug>?ab&ev-details=pair | event |
| edges | tone (no lines, default) / lines (old thin edges) | any page at night, ?ab&edges=lines | design (theme.css) |
