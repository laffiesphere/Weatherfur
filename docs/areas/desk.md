# Furcaster desk

**A second factor for advisories (2026-12-28).** `app/desk/second.py`. Optional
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

**Furcaster warnings** are a traffic light: `green` (good to know, all clear),
`yellow` (take care), `red` (act now); the first version's `info`, `caution`
and `warning` are read as those. 24 kinds in seven groups, in words: no emojis
on any page.

Every page draws a warning with the same card (`static/warncard.js`, 2026-12-04):
the picture of the weather, a warning sign at yellow and red, the minutes left,
title, text, and the furcaster with their picture. One that has not begun is a
pre-warning, at most 6 hours ahead (`FURTHEST`). Who the furcasters are (card,
own words, links, picture) is in the `cards` table, shown on `/furcasters` and
edited on the desk's Profiles page, `/furcaster/cards` (`app/desk/furcards.py`). `static/furcasters/furcasters.json`
only fills the table on the first start; the address of the same name is answered
from the table.

**Whose name is on it** (2026-12-28, `furcasters.signature`): the server decides,
not the browser. A Discord login signs as itself: the name on the profile linked
to that account, or else its Discord name. The shared password signs with a typed
name, but not with one linked to a Discord account; the admin password picks any.
Correcting an advisory without changing what it says keeps its author.

**What a role may change** (`app/desk/permissions.py`, 2026-12-26) is a table in the
admin's Discord section: advisories, forecasts, the models, one's own card, everyone's card,
and a card's facts (name, degree, number, lead, adding and removing). The Admin
role may do everything; the instance's Furcaster role, a con's own and any further
role of the server have their boxes; the shared password keeps advisories,
forecasts and models. The session holds the roles from the login, the table is read on every
request, and each write asks `permissions.require(request, key)`.

**Forecasts in a person's own words** (2026-12-26, `app/desk/forecasts.py`): a
furcaster writes a headline and a text for one day of an event or all of it;
several can work on a draft at the desk and sign it together, each from their own
login (`_signers`; a save that began
from an older version is a 409). The event page shows it with their names and
pictures (`static/forecastcard.js`), several by the same people under one
mention of them, until that day is over. Never part of a score, never a notification. Where
`policy.allows(country, "words")` says no (Japan, mainland China, Taiwan) none
can be written and none is shown.

**Contacts** (2026-12-26, `app/desk/contacts.py`): a furcaster puts themselves down as
a contact for an event, on site or not, until it is over. The event page names
them, unless a forecast on it already does; pressing the names, or the faces on a forecast, opens their cards under
"Ask us about it" with the contact each prefers (`contact` on the card,
`static/askcard.js`), or all their links if they chose none.

**Warning notifications** (2026-12-04, an experiment): a warning with `notify`
(the desk's "Also send it to apps and feed readers") is also in
`/api/v1/furcaster-warnings?event=` and, as RSS 2.0, in
`/api/v1/furcaster-warnings.rss?event=` (`app/weather/warnfeed.py`). Clients poll;
nothing is pushed and no subscriber is stored. Both list what stands now or is
to come, so a warning that is gone is over. An unreadable database is a 503,
never an empty list. The RSS id holds the time of the last change, so readers
show a changed warning again. Warnings posted before this, or without the
tick, stay on the pages only. Both sit under `/api/` because the bot check on
the pages would stop a feed reader.
