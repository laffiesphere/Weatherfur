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
| ev-menu (round 2) | list (icon beside label, 10rem column, default) / rail (icon over label, 5.25rem, the forecast keeps more width) — screens >= 1340 px only; phones and laptops get the sliding row either way. Settled 2026-12-13: list | http://192.168.178.93:8815/e/test-con-paris?ab&ev-menu=list vs ?ab&ev-menu=rail | event |
| ov-temp (round 2) | t2m (2 m temperature as the overview map's ground, default) / t850 (850 hPa: the air masses, no day-night swing). Settled 2026-12-13: t2m (the 850 hPa layer left the overview's field; the key's note names the 2 m level) | http://192.168.178.93:8815/e/test-con-paris/maps?ab&model=overview&ov-temp=t2m vs ?ab&model=overview&ov-temp=t850 | maps |
| cl-hero (round 2) | days (three 10 x 10 grids, one square per day around the con: orange from 25 °C, red from 30 °C, then / now / soon, default) / stripes (the con's own warming stripes, big, with the average afternoon high under then / now / soon). A con with neither warm days nor frost always gets the stripes. Settled 2026-12-13: stripes (now real Hawkins stripes, one per year, a "now" mark, the models' part labelled as projection; the grids went) | http://192.168.178.93:8815/climate?ab&cl-hero=days vs ?ab&cl-hero=stripes (winter con: /climate?ab&cl-hero=days#nfc-2027) | climate |
| cl-risk (round 2) | calm ("In a suit, heat is a health risk", "Heatstroke: call for help", default) / direct ("Heat in a suit can make you seriously ill", + "Heatstroke is a medical emergency. It can kill.", "Heatstroke: call 112 or 911 now"). Same facts and advice in both. Settled 2026-12-13: direct | http://192.168.178.93:8815/climate?ab&cl-risk=calm#in-a-suit vs ?ab&cl-risk=direct#in-a-suit | climate |
| desk-phone | tabs (one part at a time, bottom tab bar Write / Posted / Weather / Maps, default) / scroll (all parts stacked on one long page, write first). Below 960 px only; wider screens show the parts side by side either way | log in, then http://192.168.178.93:8815/furcaster?ab&desk-phone=tabs vs ?ab&desk-phone=scroll on a phone width | desk |
| desk-start | open (templates and the fields below them, default) / templates (only the templates until one is picked or "Write your own") | log in, then http://192.168.178.93:8815/furcaster?ab&desk-start=open vs ?ab&desk-start=templates | desk |
| desk-light | buttons (three wide tinted buttons Good to know / Take care / Act now, default) / lamps (the old dark traffic-light housing) | log in, then http://192.168.178.93:8815/furcaster?ab&desk-light=buttons vs ?ab&desk-light=lamps | desk |
| adm-nav | side (the sections as a sidebar at the left edge, grouped Weather / People, default) / top (the same buttons as one row of tabs over the page, which then gets the whole width). Screens >= 1000 px; phones get the sliding row either way | log in, then http://192.168.178.93:8815/admin?ab&adm-nav=side vs ?ab&adm-nav=top | admin |

## Round 1 picks (owner, 2026-12-13)
Settled: edges=tone, front-days=tiles, front-below=more, ev-controls=two,
ev-time=days, ev-maps=off, ev-details=pair, tone=furry, tagline=plain.
1. Day mode loses its box edges too (tone steps, like the night).
2. Front-page side rail: drop it.
3. Menu link to /guide is fine, but the guide's "How it works" must get much easier.
4. Event page: crystal ball, kiosk etc. must not hide behind Details. Show them as a menu on the left of the page.
5. Drop "not a real forecast"; word it as an uncertain forecast instead. "Volunteer project" only in the footer.
6. Lead's tweaks: drop the "Open source" heading on the front, fill the empty space under the day tiles, fix the 1920 overflow.

Settling a variant = the picked one becomes plain CSS/JS for everyone, the losers'
rules and branches are removed, and the experiment's entry leaves EXPERIMENTS in
static/ab.js with a dated line in the "Settled" comment above it (see the earlier rounds there).

## Round 2 feedback (owner, 2026-12-13)
- ev-menu=list (settle).
- Event page: the 16:9 fit is not working properly (check several screen sizes).
- Model maps: the picker panels never collapse.
- /climate: much easier; many people need to be educated about the risks.

## Round 3 requests (owner, 2026-12-13)
- Covers: minimum resolution (done: 1600 x 400 in app/images.py, small old covers hidden).
- /climate: show a classic climate diagram (Walter-Lieth: monthly temperature line + precipitation bars).
- Crystal ball: no test event was 15-46 days out; test server got test-con-vienna (+24 days, test data only).
- Allergies: in the left menu, several types, a note beside Simple | Details, the FSI takes pollen into account, shown in the detailed forecast.
- Guide: warnings explained without assuming DWD knowledge: official warnings + furcasters, which regions have them and which not yet.
- Model maps: smooth clouds (no hard 0/8 edge), composite "Overview" map.

## Round 4 requests (owner, 2026-12-13)
1. Event simple view: morning / afternoon / evening temperatures, each with its FSI.
2. "Forecast for Sun 15" note: move it next to a new clock on the page.
3. The FSI card ("Excellent – Perfect suiting conditions"): rework with custom texts that fit the weather.
4. Mascot image/animation placeholder: a bit larger.
5. New page to suggest fanart: owner-managed reference image(s); artists add their info/socials and can change them later with a token (remind them to keep it; Discord contact if lost).
6. Admin panel and staff panel (furcaster desk): rework entirely, in the clean style.
7. Feedback: a slider for how happy they were.
Before 6: the warnings worktree (~/Weatherfur-warnings, furcaster warning cards + /furcasters page) is merged into clean.
Done 2026-12-13: one warning card everywhere (static/warncard.js/.css: event page, front page,
kiosk, widget, furcaster desk), no outline, a pre-warning (up to 6 h ahead) hatched; /furcasters
(static/furcasters.*, furcards.*) is the menu's Furcasters link, the guide's #en-furcasters stays
linked from it; the event page shows its warnings as one row of cards (style.css .ev-alerts).

## Round 5 (owner, 2026-12-13)
Settled: desk-phone=tabs (the later of two picks; the first said scroll), desk-start=templates, desk-light=buttons, adm-nav=side.
1. Desk: sections for the warnings, for readability; a test notification for debugging.
2. Admin System: show logs with levels (debug, info, warning, error, critical).
3. Rename the fanart feature to "Mascot".
4. Event page: the points lost go directly next to the index.
5. A bug fix (message cut off: ask the owner).
