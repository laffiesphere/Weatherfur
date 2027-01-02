# What makes a site look generated (2026-12-20)

A checklist for the "less like an AI made it" round. One of these is harmless;
five on one screen is the look. "Here" says where Weatherfur has it, checked on
the test server and by counting in `static/*.css`, before the overhaul. "Verdict" is
what was done the same day, after the owner asked for all of them.

| # | The tell | Here | Verdict |
|---|---|---|---|
| 1 | Everything is a rounded card; cards inside cards | Event tiles, index card (three boxes deep), climate, front page | Done. Boxes gone; space and thin lines separate. A/B `boxes` brings flat boxes back |
| 2 | Pills everywhere | 125 pill radii in the CSS; suit, view, rain, units, badges, buttons | Done. No pills; a choice is a word, the chosen one underlined. A/B `corners` |
| 3 | One neutral font for everything, heavy weights | System font; weight 600 to 900 in 493 of 523 places | Done. Signika (owner's pick), two weights: 400 and 650 |
| 4 | Near-black blue-grey page with one soft blue accent | `theme.css`: #0e1116, #6fa8ff | Done. Night blue and a flat day sky, accent is the ink. A/B `ground` |
| 5 | A grid of equal boxes, so nothing matters more | Five day tiles; climate "facts in brief" 3 x 3 | Done. Now large on the left, the days as columns; lists for the rest. A/B `ev-desk` |
| 6 | A huge number in a coloured box | The green index card: half the column, mostly empty | Done. The words are the headline, the score a stamp beside them |
| 7 | Emoji as icons | 💧 ☂️ 🧥 💨 🤧 in app.js, bring.js, display.js | Done. Words, or a drawn drop |
| 8 | A line icon before every label | The event menu | Done. The event menu is words only |
| 9 | Gradients, glow, shine | 48 gradients on the front page and the crystal ball; holo cards, sun rays | Done. No glow, shine, glass or grey-to-grey gradients. The holo cards stay: they are trading cards |
| 10 | Everything centred, the same gap everywhere | Day tiles, front page hero | Done. Left aligned, uneven columns (the hand-drawn circle around the best part went again 2026-12-21, the owner) |
| 11 | Sections that fade in on scroll, hover lift | Front page (`data-reveal`), press.css | Done. No fading in, no lift, no scroll snapping (it also blocked the mouse wheel) |
| 12 | "Trusted by" logo strip, hero line plus button | Front page | Done. One sentence: who is on board. A/B `front-trust` shows the logo strip |
| 13 | Small grey labels over every value, many text sizes | 59 different font sizes in rem | Mostly. Two weights, fewer labels, no spaced capitals; 59 font sizes are 43 now, most of the rest on the staff pages |
| 14 | Copy in threes, polished slogans, explaining itself | Climate page headings, "The facts in brief", "How we know" | Done. Headings say what is there; the owner's own lines untouched |
| 15 | Stock icon set | Meteocons, also used by many weather demos | Done. 15 icons drawn in the logo's line (tools/draw_icons.py). A/B `sky` |
| 16 | Every state has a badge | Sample, "Forecast for Sun 00:00", "Not needed" | Done. Plain words; badges only for warnings and the score |

2026-12-21, the owner's A/B picks (docs/history/clean-round.md, round 8): flat boxes (1), slightly
rounded corners (2), slate ground with a soft blue accent (4), the board (5), the logo strip under
"Also used by other conventions!" (12) and the Meteocons (15).

What is already human and should get more room: the hand-drawn logo, the
owner's own lines ("it fuckem wimdy"), Laffie's art, the fandom words, the
regime maps made for this site.

What to do instead, in general:
- Decide what the page is *for* and make that one thing big. Let the rest be plain.
- Separate with space and type, then a thin line, and only then a box.
- Colour carries one meaning. Here: the index.
- Two or three text sizes, two weights.
- Borrow from real things people know: a con book's timetable, a weather chart,
  a note from a friend. Not from dashboards.
- Uneven on purpose: something drawn, something off the grid, a real photo.
- Say it as you would to a friend at the con.
