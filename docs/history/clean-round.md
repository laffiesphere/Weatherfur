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
| desk-phone | tabs (one part at a time, bottom tab bar Write / Posted / Weather / Maps, default) / scroll (all parts stacked on one long page, write first). Below 960 px only; wider screens show the parts side by side either way. Settled 2026-12-13: tabs | log in, then http://192.168.178.93:8815/furcaster?ab&desk-phone=tabs vs ?ab&desk-phone=scroll on a phone width | desk |
| desk-start | open (templates and the fields below them, default) / templates (only the templates until one is picked or "Write your own"). Settled 2026-12-13: templates (round 5 also put the templates in sections by kind group) | log in, then http://192.168.178.93:8815/furcaster?ab&desk-start=open vs ?ab&desk-start=templates | desk |
| desk-light | buttons (three wide tinted buttons Good to know / Take care / Act now, default) / lamps (the old dark traffic-light housing). Settled 2026-12-13: buttons | log in, then http://192.168.178.93:8815/furcaster?ab&desk-light=buttons vs ?ab&desk-light=lamps | desk |
| adm-nav | side (the sections as a sidebar at the left edge, grouped Weather / People, default) / top (the same buttons as one row of tabs over the page, which then gets the whole width). Screens >= 1000 px; phones get the sliding row either way. Settled 2026-12-13 (round 5): side (the top variant's CSS went) | log in, then http://192.168.178.93:8815/admin?ab&adm-nav=side vs ?ab&adm-nav=top | admin |
| front-logo (2026-12-14) | hero (the square logo over "Be prepared for the weather", default; its FUR turns to the featured con's wordmark in round outline letters, in the drawing's green box) / none (before). The top bar's mark is the logo's face either way; icons, favicon and manifest from tools/build_brand.py Settled 2026-12-14: hero, then moved: the logo replaces the words in the top bar (event pages: their wordmark in plain bold capitals in the green box; front page: turns with the featured con), and stands in the footer ("Powered by" + logo) and on the kiosk | http://192.168.178.93:8815/ | brand |
| ~~ev-look~~ (round 6) | SETTLED 2026-12-20: phones = timetable, Details = meteogram, large screens = new round (ev-desk). "written" and the day tiles lost | | event |
| ~~font~~ (round 6) | SETTLED 2026-12-20: Signika. The other 19 are in legacy/font-test | | design |
| ev-desk (round 7) | board (default: now left, days beside it) / columns (now on top, today wide) / table. Screens from 760 px | http://192.168.178.93:8815/e/test-con-paris?ab&ev-desk=columns | event |
| front-trust (round 7) | sentence (default) / strip (the logos as before) | http://192.168.178.93:8815/?ab&front-trust=strip | front |
| sky (round 7) | drawn (default) / meteocons (as before) | http://192.168.178.93:8815/e/test-con-paris?ab&sky=meteocons | design |
| ground (round 7) | sky (default: night blue, day sky) / charcoal (and paper by day) / slate (as before) | http://192.168.178.93:8815/e/test-con-paris?ab&ground=charcoal | design |
| boxes (round 7) | open (default) / cards (flat boxes) | http://192.168.178.93:8815/e/test-con-paris?ab&boxes=cards | design |
| corners (round 7) | soft (default) / square / round. Best seen with boxes=cards | http://192.168.178.93:8815/e/test-con-paris?ab&boxes=cards&corners=round | design |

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

## Round 6 (owner, 2026-12-20): less like a generated site
1. A list of what makes a site look generated: docs/AI-TELLS.md, with where this site has it.
2. The owner marks the issues; then they are fixed one by one.
3. A better overview of the event page, compared: ev-look (static/evlook.js, evlook.css).
4. Twenty fonts to try. Picked: Signika (static/vendor/fonts, theme.css); the test is in legacy/font-test.
5. The mascot page is gone (page, API, admin section, menu); files in legacy/mascot-page.
   The mascot on the forecast card stays.
Known: tests/test_allergy.py test_the_event_page_scores_with_the_allergy fails between
00:00 and 01:00 (it mixes the UTC date with the local one), not a fault of the site.

## Round 7 (owner, 2026-12-20): all 16 points
Owner: tiles feel off on a large screen, the timetable is good on phones, the meteogram can
replace the detailed view, overhaul all points of docs/AI-TELLS.md, A/B where it helps.
- The open look is static/plain.css, linked last on the public pages (not kiosk, embed, desk, admin).
- The overview looks are static/evlook.js/.css. In Details a click on the meteogram picks the hour
  and the readings under it follow.
- Icons: static/icons/drawn, written by tools/draw_icons.py. A hand-drawn SVG under the same name replaces one
  (do not run the tool afterwards, it overwrites).
- After the picks: remove the losing variants, and renderEasyDays/renderEasyHours in app.js, which
  only the old tiles used.
- The embed widget keeps its own look: con sites choose its colours, corners and shadow themselves.
- State before the round: ~/.cache/furweather-snapshots/pre-human-round-2026-12-20.tar.gz

## Round 8 (owner, 2026-12-21)
Settled for everyone (ab.js EXPERIMENTS is empty now, the dated line is in its "Settled" comment):
- ev-desk = board (evlook.js; "columns" and the wide timetable went, the timetable stays for phones,
  now one flat box a day). The board's days count their gaps, so at 1366 px the fifth day no longer
  scrolls off; where they do not fit beside "now" they go under it.
- front-trust = strip (the one sentence went). Its label: "Also used by other conventions!"
  (was "Trusted by" / "Vertrauen uns").
- sky = meteocons (chart.js, desk-weather.js; the drawings stay in static/icons/drawn for the drop,
  the crystal ball and the thermometer). The weather icons are no longer darkened by day
  (style.css .sky-img filter and the desk's drop shadow removed).
- ground = slate (theme.css: the base palette, night and day; night blue and charcoal went).
- boxes = cards (plain.css, evlook.css; the open parts with a line went).
- corners = soft (theme.css; square and round went).

Also:
- The top bar is white by day and by night, with day ink of its own (plain.css, public pages).
- The top bar is in the same place on every page (style.css "Top bar"): it spans the window with
  one edge (--bar-edge); the front page's --edge padding, the event page's full width and the
  1340 px column of the others are gone. Before, nav.js built the bar only after /api/nav answered,
  so on a phone the menu button arrived late and pushed the logo 49 px right (and a second row of
  fallback links collapsed). Now the menu button's room is kept from the start, the fallback links
  are never shown, the language keeps its room before and after nav.js folds it (and on pages in one
  language), and nav.js builds the bar at once from the last /api/nav answer (localStorage fw.nav,
  without staff), rebuilding only if the answer differs. A page's own Support button shows as soon
  as the bar is built. Only on a first visit ever does Support appear a moment later, in empty space.
- Front page board: a typical value says "FSI" and "≈9.4" (was "FSI typical"); the crystal ball's
  rain reads "Rain on 2 of 5 days" (lr.rainDays, en + de) and may take two lines.
- Still open from round 7: renderEasyDays/renderEasyHours in app.js are still called (they draw
  hidden parts the board replaced); taking them out is a refactor of app.js's render flow.
