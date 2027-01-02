# Applications

**Applications (2026-12-22).** `app/signup/applications.py`, the form at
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
the email only in the admin, encrypted in the database (`app/signup/vault.py`, the key
comes from `auth.json`), deleted on decision or after 60 days; with the con's
tick it stays while the event is listed.
Without that `auth.json` the saved addresses cannot be read, so back it up; a
backup that holds both files opens them. The version before the encryption can
still run on the data: it sees those addresses as empty.
New applications and found proofs go to `DISCORD_WEBHOOK_APPLICATIONS`;
approving one with a Discord server and role sets up the con's own login.

**A con connects its Discord (2026-12-28).** `app/signup/discord_connect.py`,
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

**The con's own pictures and colours (`app/signup/applook.py`, 2026-12-28).** On the
same page (`static/my-event.js`) a con adds a logo, a banner and colours. An
upload becomes WebP at once and waits in `pending_images`, readable only with
the con's link or in the admin; it moves to `images`, and so to its public
address, when the admin approves. The admin sees the look now and the one asked
for side by side. At most 12 MB and 50 megapixels a picture, 8 waiting for one
request and 150 MB in all; unused ones go after a day. The address the con may
leave for news gets letters, never links (`/contact`).

The search for the venue also takes coordinates in the usual spellings
(`static/coords.js`); the city then comes from Nominatim.

**The link (`app/signup/applinks.py`, 2026-12-28).** A con has no account: a link
opens its request. The email address is who it is; a link is a key, and new
ones can always be made. Lost: the con types its address
(`POST /api/applications/link`, the same answer whether it is known or not) and
gets a new link. Leaked: "Make a new link" (`/renew`) stops all others. The
mailbox gone too: the admin sends a link to another address. After the
decision only an HMAC of the address stays, until the event is over. Links
sent on request count only once opened, so a stranger who types the address
cannot push out the team's links.

**Email (2026-12-28).** `app/signup/mail.py` sends over SMTP, through any provider,
and is off until `mail.env` in the data directory holds `MAIL_HOST`,
`MAIL_USER`, `MAIL_PASSWORD` and `MAIL_FROM` (optional `MAIL_PORT`, 587, and
`MAIL_REPLY_TO`) and `site.public_url` is an https address. `python -m app.cli
mail` says what is missing; `--to you@example.org` sends a test. The letters
(`app/signup/letters.py`) bring an applicant back to their request and tell them their
event is online, the second with a key of its own. The first one's link
holds the applicant's key, so it is written while they send it and cannot be
sent again later; turn the provider's click and open tracking off, or the link
passes through its redirect. The address may be a stranger's: the letter
carries no text of the applicant's but a plain name, and at most 3 letters go
out for one request, 2 a day to one mailbox and 100 a day in all.
