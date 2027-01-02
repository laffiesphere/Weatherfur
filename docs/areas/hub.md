# Hub: many instances, verified events, broadcast

## Hub and federation (phase 3, built 2026-11-24)

Code: `app/hub/federation.py` (the hub), `manifest` in `app/api_v1.py` (every
instance), the admin's Hub tab. Tests: `tests/test_federation.py`, which run
a fake instance that misbehaves on purpose.

**Every instance** publishes `/api/v1/manifest` once its admin ticks "Show
us in the hub" (Area and models): `manifest_version` 1, its name, venue and
upcoming events (never samples, and never events it lists from others, so
two hubs cannot feed each other). A field may be added within a version; a
change of meaning needs a new number. The hub reads a newer version as far
as it understands it.

**A hub** (`hub.enabled`) reads the instances on its admin's list every
`hub.refresh_minutes`. Nothing is ever sent to the hub, so federation adds
no endpoint, token or login to it. What it reads is hostile until checked:

| Threat | What the hub does |
|---|---|
| A name that resolves into the home network (the hub runs beside HA, the FRITZ!Box, the VMs) | Every address the name resolves to must be public (`is_global`; IPv4-mapped IPv6 unwrapped). One private answer is enough to refuse. |
| DNS rebinding between check and request | The socket goes to the very address checked; TLS still checks the certificate against the name (SNI). |
| Redirects (to 169.254.169.254, the router ...) | Not followed. |
| Plain http, bad certificates | Refused (`check_base_url`, CERT_REQUIRED). |
| A flood, a slow drip, a gzip bomb | `max_manifest_kb` (Content-Length first, then counted), `timeout_seconds` for the whole request (read piece by piece, `read1`), `Accept-Encoding: identity` and any compressed answer refused. |
| Broken or deep JSON, wrong types | ManifestError; the last good list stays. |
| Markup, control and bidi characters in names | Strings only, NFC, control/format characters and `<` `>` removed, cut to length. The pages set text, never HTML. |
| `javascript:` and other links | Websites https only, no credentials, no quotes or spaces. |
| An event page pointing elsewhere | The hub's `/e/<slug>` leads to *the address its admin entered* + `/e/<slug>`; the manifest's own `url` is not used. |
| Logos (tracking, swapping, image bombs, SVG script) | Only `/uploads/<hash>.webp` of the instance itself; copied once at approval, as `image/webp`, WebP only, at most 16 Mpx, re-encoded and served by the hub. A bad logo leaves the placeholder, never blocks the event. |
| Too many events, absurd dates | At most 50; at most three weeks long, within three years. |
| A slug the hub already has | The hub's own event keeps it; between instances, the first added. The Hub tab says so. |
| An instance that is down | The last good list stays, marked on the overview once it is old ("last read ..."); after `hub.stale_days` it leaves the overview. Failures back off to once a day. |

**Feedback totals (2026-12-13).** An instance whose admin turns on "Share
feedback with the Weatherfur hub" (`hub.share_feedback` in the instance
settings, **off by default**, unlike the listing: the answers are the
visitors', so passing on even their totals is the instance's choice) adds to
each listed event a `feedback` block: `count`, `average` (one decimal),
`distribution` (how many gave "1" to "5") and `updated` (a day, not a time).
Never the words people wrote, the answers' ids or their times: the hub's
admin needs to know how the forecasts landed, not who said what. An event
with fewer than 5 answers sends nothing (`feedback.SHARE_FLOOR`), because
"two answers, both 1" from a small meet points at people someone may know;
the hub refuses a smaller count too. Totals still change answer by answer,
so a hub comparing two reads can see the score of the newest answer, never
who gave it. The hub checks every number against the others (whole numbers,
the spread adds up to the count, the average matches the spread within the
rounding) and drops a block that is not exactly right, keeping the event and
the last good totals; a manifest without the block clears them, and
withdrawing takes them with the events. They are kept in `hub_events.feedback`
and shown only to the hub's admin (Feedback tab, `hub`). An event's totals
reach the hub only while it is in the manifest, that is, until it ends.

Remote events join the catalogue (`events.catalogue()`); everything that
fetches model data for events uses `events.local_catalogue()`, so the hub
never downloads native model fields for someone else's venue. The hub
scores a listed event itself from its coordinates with its own chain.

`hub.allow_private` and `hub.allow_http` exist for testing on the home
network (the admin shows a red notice while they are on). A live test on
2026-11-24 ran a hub, a fake EF instance and a hostile server as containers
on :8796, :8797 and :8795.

Not done yet: signed manifests (the instance's key recorded when it is
added, against a lapsed or taken-over domain); an alias when two slugs
clash; the hub's map of instances by venue.

### Hub and federation: Verification (2026-12-21)

Anyone can run Weatherfur in Docker and call an event "Eurofurence". The hub
therefore vouches, per event, that the con's own staff run its page: a small
drawn tick beside the name (event page title, front page rows, featured card),
in the text's colour, with a popover ("Verified: run by the con's own staff.
weatherfur.org checked on 21 Dec 2026 that eurofurence.org points here.") and
a link to the hub's public record. Code: `app/hub/verify.py`, `static/verify.js`,
the admin's Verified tab (`app/admin_ui/admin-verify.js`). Tests:
`tests/test_verify.py`.

**The proof** is that the con's official website points at the instance. The
hub's admin enters the official domain (a suggestion comes from the event's
*approved* website: a website change is gated). The con publishes either
`https://<domain>/.well-known/weatherfur.json`:

```json
{"weatherfur": 1,
 "instances": [{"url": "https://weather.example-con.org", "events": ["example-con-2027"]}]}
```

(read first: machine-checkable, and nothing else on a site can be mistaken
for it), or a link `<a href="https://weather.example-con.org">` (or to its
`/e/<slug>`) on its front page or on a page the admin names, on the domain.
Both are read with `federation.fetch` (public addresses only, HTTPS, no
redirects, 32 KB for the file, 512 KB for the page, no compressed answers);
the file is parsed field by field (https URLs only, slugs by the slug
pattern, at most 20 entries), the page's `<a href>` values compared after
normalising (scheme, host, port, path; a lookalike host never matches).

**The admin decides.** A passing check is not the tick: "Verify" gives it
(an instance's event only while its check passes; the hub's own events also
directly, method `admin`), "Revoke" takes it away, a new domain revokes it.
Kept in `hub_verify` (admin database): domain, page, verified, method, the
instance address it was verified for, first verified, last checked, last
good check, failures in a row, last result, a log of 30 lines.

**Kept true.** The hub's reader (`federation.Reader`) re-reads every verified
proof once a day. A failed day counts; after `GRACE_FAILURES` (3) in a row
the tick goes and the log says why; a good day resets the count. "Check now"
in the admin never counts a failure (three clicks are not three days). The
public record is withheld when the event is not shown on the hub (pending,
rejected, its instance withdrawn or stale) or when the instance's address on
the hub's list is no longer the one verified.

**From home or through Access.** Every verify endpoint for the admin
(`/admin/api/verify...`) uses `verify._guard`: `hub.enabled`, then either
`auth.from_home` (a private or loopback address *and* none of
CF-Connecting-IP, CF-Ray, X-Forwarded-For, X-Real-IP, Forwarded) or, since
2026-12-28, Cloudflare Access on the admin's own address
(`access.admin_through_access`), then the admin login. Unlike the rest of
/admin it ignores `admin.lan_only`: turning that off does not open
verification on the public address. Public: `/api/v1/verify/<slug>` (the record,
nothing the admin typed before the tick, no log), `/api/v1/verified` (the
ticks of the listed events), `/verify/<slug>` (the record as a page). Both API
paths stay up with the WeatherFur API switched off (`switches.API_EXEMPT`).

**Other instances never claim it themselves.** An instance that is not the
hub asks the hub's `/api/v1/verify/<slug>` for its own events only, with the
same guarded fetch, in the background, cached 6 hours (a failed read retried
after an hour, the last good answer kept up to 3 days). It shows the tick only
when the hub says `verified: true` for *its own* `site.public_url`, and the
tick links to the hub's record (`/verify/<slug>` there; on an instance that
path redirects to the hub). A rogue copy can draw a tick, but one click shows
the hub's record with the real address. The simpler option (never a tick on
instances, only on the hub) was weighed: the con's own instance is exactly
where people meet the page, so it gets the tick, from the hub only.

### Broadcast message (2026-12-21)

One message at a time for everybody (`app/hub/broadcast.py`, kept in the admin
database's `meta` table, written in the admin's Broadcast section). Level
info, maintenance or critical; English and optional German; plain text only,
length-limited. It is shown from a chosen time until its end or until it is
cleared, and a planned window (start and end) is told to each visitor in
their own time zone. **Visitors** get a thin strip under the top bar of every
page and on the kiosk (`static/broadcast.js`, loaded by `nav.js`, read from
`/api/broadcast`, dismissable per message except critical). **Instance
operators** are addressed only by a hub: `/api/v1/broadcast/operators` (open
with the WeatherFur API switched off, like the verify records). An instance
reads it with the guarded fetch, cached 6 hours (retry after 1 hour, last good
answer kept 3 days, as for the tick), re-checks every field, and shows it only
at the top of its own LAN-only admin, never to its visitors. Managing it is
`/admin/api/broadcast`: on a hub only straight from the home network
(whatever `admin.lan_only` says; unlike Verification, not through Access
either), elsewhere like the rest of the admin.
