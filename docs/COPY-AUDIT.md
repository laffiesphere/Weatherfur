# Copy audit: where the site explains itself (2026-12-13)

Owner's note: branding is over-explained. Below every place that explains the
site, brand or method, and what happened to it. "Other agent" = file outside
the copy brief; listed so the lead can decide.

## Inventory
| where | what it explains | status |
|---|---|---|
| i18n `site.tagline` | "Weather for furry conventions and events, in suit or out." | kept; A/B candidates below |
| i18n `home.lead` | "One score from 0 to 10 for every furry event, in suit or out." (repeats tagline) | other agent (front page) |
| i18n `home.free`, `tips.heading/body`, `footer.disclaimer`, api-docs.html:364, guide "What it is" | "volunteer project, not for profit" said 5 times | footer shortened; guide cut to one sentence; rest: lead decides (keep it in the footer only) |
| i18n `home.how*` (How it works, 3 blocks + 14/10 days timeline) | method | other agent; overlaps guide "How it works" |
| i18n `home.myth*` (myth vs fact) | why climate is predictable but next month is not | other agent; overlaps /climate intro (climate.js) |
| i18n `lr.disclaimer`, guide "How far ahead", footer of crystal ball | "not a real forecast" | said 3 times; one line under the crystal ball is enough |
| guide.html header + "What Weatherfur is" (2 paragraphs, EN+DE) | what the site is | cut to one tagline + one sentence |
| guide.html "How it works" (7 blocks) | sources, score, range, now, warnings | one sentence + rest folded in `<details>` |
| guide.html "Running your own instance" | Docker setup | one sentence + steps folded |
| attributions intro + `attr.intro` | "built on open data, we calculate the score, nobody vouches" | one short sentence |
| furcaster.html desk lead | where a warning shows | shortened (event page, kiosk, widget, with your name) |
| reference.html / api-docs.html subtitle | listed all five model providers | "Free weather JSON and a widget for your own page. No key needed." (providers stay on /attributions) |
| reference.html intro | endpoints + Try it out | one line |
| 404 | "Something went wrong." (wrong message for a missing page) | "This page is not here." + A/B tone |
| climate.css, longrange.css | ALL-CAPS labels (text-transform: uppercase) | sentence case everywhere in these two files |
| climate.js intro texts | climate method | not mine (charts file); lead to assign |

## A/B (logged also in CLEAN-ROUND.md)
- `tagline` on /guide: `plain` "For organisers, and every number on the site in plain words." | `suit` "Weather for your con, in suit or out." | `ask` "Can I go out in this? Every hour, for every outfit." Compare: http://192.168.178.93:8815/guide?ab&tagline=suit
- `tone` (404, all pages in panel): `plain` "This page is not here." | `furry` "This page wandered off to the headless lounge." Compare: http://192.168.178.93:8815/nope?ab&tone=furry (reload after switching in the panel)
