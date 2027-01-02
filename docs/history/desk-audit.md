# Furcaster desk: audit (clean round, 2026-12-13)

The desk as it was before the rework: `/furcaster` (static/furcaster.html,
furcaster.js, deskmaps.js, the desk part of console.css), API in
app/furcasters.py, login in app/auth.py. Screenshots:
`/tmp/claude-1000/clean-shots/desk/before-*` (desk at 1920, 1366, 1024 and
390 wide, night and day; login; the states below at 1366). Logged in with a
session issued inside the test container (`auth.issue("furcaster")`), no
password touched.

## What a furcaster does there

| # | task | how (before) |
|---|---|---|
| 1 | Log in | one shared furcaster password; "desk is closed" when the admin has set none |
| 2 | Pick the event | select in step 1, the one on now first, else the last one used (remembered) |
| 3 | Say who they are | select of the known furcasters (furcasters.json) or "Someone else..." + a name (remembered) |
| 4 | See the weather there | "Right now in Paris": temperature, sky, gusts; FSI now and for the next three hours with change from now; official warnings in force |
| 5 | Start from a template | eight templates (level, kind, headline, what to do, how long) + "Your recent ones" (last four, deduplicated) |
| 6 | Set how serious | traffic light: Good to know (green), Take care (yellow), Act now (red), with a hint line |
| 7 | Set what about | nine common kinds as icon tiles, "More kinds" opens all 26 in seven groups |
| 8 | Write it | headline (80, counter, suggested from kind + time until typed in), what to do (600) |
| 9 | Set when | Starts now / In 1 h / 3 h / 6 h; For 1 h / 3 h / 6 h / Until midnight; exact From/Until behind "Set exact times"; a line that checks it (ends before it starts, over 4 days, already over, pre-warning over 6 h) |
| 10 | Notify | tick "Also send it to apps and feed readers" (when the public API is on), RSS and API links |
| 11 | Check it | live preview with the same warning card as every page (warncard.js) |
| 12 | Post | Post it (or Ctrl + Enter); message after |
| 13 | Manage posted ones | list of all events' warnings (on now, coming, over): +1 h, Change (fills the form), It is over (ends now), Delete (tap twice) |
| 14 | Look at maps | model maps with the full picker (models, parameters), slider, play 1x/2x, lines, full screen |
| 15 | Forecast models | the chain in one line, health folded, recent changes; switch lead / rain-chance model with a reason (when the admin allows) |
| 16 | Go to the event page | "Its page" in the top bar |
| 17 | Log out | top bar |

## What is in the way

Layout and time pressure
- Five things compete on one long page: templates, a six-row form, the
  weather, the posted list, then maps and models far below the form
  (1366: the maps start at about 1 000 px, the models at 1 800 px).
  Nothing fits one 16:9 screen; the side column scrolls inside itself.
- The weather now is small and only says the FSI: 10.0, 10.0, 10.0, 10.0.
  The temperature, rain and gusts of the next hours, the things a warning is
  about, are not there.
- Editing scrolls the page to the top; on a phone the posted list is far
  below the form, so Change and the form are never on screen together.
- "Starts now / In 1 h" and "For 1 h / 3 h" never show which one is set;
  only the summary line under them does.
- The event and the name sit inside the form as step 1, between the
  templates and the light, though they are set once per shift.
- Phone (390): the page is 560 px wide: the name select, the light and the
  template row run off the right edge (horizontal scroll).

Touch targets
- +1 h / Change / It is over / Delete are 2 rem small pills, close together.
- Kind chips under "More kinds", the time chips and the model pills are
  2.3 rem or less.

Clean-round rules broken
- ALL-CAPS: the eyebrow "FURCASTER DESK", every row label ("ONE TAP, THEN
  POST", "FOR WHICH EVENT", "HOW SERIOUS", "WHAT ABOUT", "SAY IT", "WHEN",
  "NOTIFY", "YOUR RECENT ONES"), "RIGHT NOW IN PARIS", "HOW IT LOOKS ON THE
  EVENT'S PAGE", the kind groups ("STORMS"...), the tags "ON NOW", "COMING",
  "OVER", "ON TIME", the model pills' "NOW", the light's colour names.
- Borders: templates carry a 4 px coloured left edge plus an outline; the
  preview sits in a dashed box; the time chips are dashed pills; the model
  switch's confirm box is dashed; lines between the form rows.
- By day the traffic light stays a near-black slab on the light card.
- Words: a hero with a heading, a sentence and a note about official
  warnings before anything can be done.

Code
- One 1 040-line file (furcaster.js) holds login, form, templates,
  weather, list, posting and the model switch; dead switches from old A/Bs
  (`QUICK = true`, `commonFirst = true`, a `host.hidden` check after setting
  it false) and the layout moved by script (`quickLayout()` builds the side
  column, `deskmaps.js below()` moves the maps out of the grid).
- console.css is shared with the admin, so the desk's look is tangled with
  the admin's.

## What stays (every function above)
All 17 tasks keep working in the new desk; the API (app/furcasters.py) is
unchanged.
