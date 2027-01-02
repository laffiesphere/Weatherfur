# Spec: API v2 for any place, with a daily limit and tokens

- Status: approved
- Date: 2027-01-02

## Goal

A developer gets the score and the forecast for any event or any place, not only for
the instance's own venue. The daily limit protects the free weather sources that the
event pages need. A developer who needs more applies for a token, and an admin decides.

## How it is today

- Only `/api/v1/point` takes coordinates. `/fsi`, `/current`, `/forecast`, `/daily`,
  `/warnings` and `/overview` answer for the venue (on weatherfur.org: Eurofurence), or
  for an event with `?event=`. No address lists the events.
- Yes, a point comes from model data. The server asks Open-Meteo for each model of the
  chain at that point, then works out the score.
- An event or a place that is already loaded costs no new request.

One new place costs this many requests to Open-Meteo. We counted them with a stand-in
for the weather service:

| Place | Requests |
|---|---|
| Hamburg, Paris | 7 |
| Chicago | 5 |
| Sydney | 3 |
| Tokyo | 2 |

- Open-Meteo allows 10,000 calls a day for free. We ask for 13 values, and Open-Meteo
  counts a request with more than 10 values as more than one call.
- Our limit is 100 requests **a minute** for each address, and 30 new places a minute
  for all callers. 30 places with 7 requests each are 210 a minute. That uses up the
  free day in less than 50 minutes. Then the event pages get no new forecasts.

## What changes

```mermaid
flowchart LR
    subgraph Before
        A[Anyone] -- 100 a minute --> B[API] --> C[Venue or event]
        A -- 100 a minute --> P[Point] --> O[Open-Meteo]
    end
```

```mermaid
flowchart LR
    subgraph After
        N[No token] -- 100 a day --> L{Daily limit}
        T[Token] -- 1000 a day --> L
        W[Widget] -- 20 places a day --> G
        L --> G{Place already loaded?}
        G -- yes --> R[Answer]
        G -- no --> S{Less than 60 % of<br/>the free day used?}
        S -- yes --> O[Open-Meteo] --> R
        S -- no --> X[503, try again later]
    end
```

**Version 2, for any place**

- `/api/v2` has the weather addresses of v1: `/fsi`, `/current`, `/forecast`, `/daily`,
  `/warnings`, `/overview`, `/point` and `/scale`.
- Each one needs a location: `lat` and `lon`, or `event`. `lat` and `lon` are enough.
  Only `/scale` needs none.
- Without a location, the answer is `400`. It says what is missing and gives an example.
- At coordinates, `/current` gives the forecast for this hour and says so.
- The new `/api/v2/events` lists the events with their slug, dates and place. It needs
  no location.

**Version 1 stays, with a notice**

- v1 answers as today, also without a location. Old programs continue to work.
- Each weather answer of v1 tells its users to move to v2: in the headers `Deprecation`
  and `Link`, and in a new field `notice`.
- v1 has no end date yet. The maintainer sets one later.
- Furcaster advisories, the hub's addresses and the sensor readings stay on `/api/v1`.
  They get no notice.

**The limit**

- Without a token: 100 requests a day for each address. That is one every 15 minutes.
- With a token: 1000 a day. An admin can change the number for one token.
- Each request for weather data counts as one, in v1 and v2 together, also when the
  answer was already loaded.
- The day starts at 00:00 UTC. Each answer says how many requests are left.
- The limit of 100 a minute stays, so that nobody sends the whole day at once.
- These do not count against the day: furcaster advisories and their RSS feed (apps ask
  once a minute), the hub's addresses, and readings from sensors.
- We do not store the addresses of callers. Thus, a restart of the server starts their
  day again. The count of a token survives a restart.

**Protection of the free day**

- We round a place to 0.01°, about 1 km. That is as fine as the finest model we use.
  Neighbours then share one forecast.
- When the server has used 60 % of the free day, new places wait until the next day.
  Events and loaded places continue to work.
- Forecasts for API places get their own memory. They cannot push out an event's.

**Tokens**

```mermaid
flowchart LR
    F[Form: name, purpose,<br/>email, website] --> Q[Waits in the admin] --> D{Admin}
    D -- approve --> M[Email with a link] --> K[Page shows the token once]
    D -- decline --> E[Email says no]
```

- A program sends its token as `Authorization: Bearer ...`, never in the address.
- The server keeps only a hash. A lost token is replaced, not read again.
- A wrong or stopped token gets `401`.
- The admin gets the page "API access": requests that wait, and a list of the tokens
  with name, purpose, requests today and in the last 30 days, and the limit. The admin
  can change the limit, or stop a token.
- The form and the API page say: "If you don't want to apply for an API key, you can host
  an instance yourself instead."
- An admin can delete a stopped token. Its counts and the email address go with it.

  ![The page in the admin, with made-up data](img/api-access.webp)
- An admin can also make a token without a request. An instance without email needs this.

**The widget**

- The widget has its own data address, so the API's limit does not hold it. It needs a
  limit of its own, or a program could use the widget in place of the API.
- A widget for an event has no new limit.
- A widget for coordinates: 20 different places a day for each reader's address. To load
  the same place again is free. A person who reads a page with a widget never meets this.
- When a reader meets the limit, the widget says so in one short line.

**The API page**

- It starts with three ways to ask: an event, a place, a token.
- Each example names its place. The limits and the form for a token are on the page.

## What does not change

- The address `/api/v1` and the fields of its answers. Only the notice is new.
- The site's own pages and their limit.
- The widget's address and its options.
- There are no paid plans. Open-Meteo's free service is for non-commercial use only.
- Official warnings for free coordinates stay out. `checked: false` says so.

## Questions for the maintainer

| Question | My proposal | Answer |
|---|---|---|
| 100 and 1000 requests for which period? | For each day. | Yes. |
| Who can get a token? | Anyone who fills in a short form of its own. An admin approves each one. A con that is already listed uses the same form. | Yes, an admin approves each one. Say that hosting an own instance is the other way. |
| What does the API answer without a place? | The venue, as today. Otherwise, programs that use it now break. | Yes, in v1, with a warning to update. A new v2 gives an error without a location. |

## How we know that it works

- Tests: request 101 without a token gets `429`, and so does request 1001 with one.
  Advisories still answer then.
- Tests: v2 without a location gets `400`. v1 without one gets the venue and the notice.
- Tests: a stopped token gets `401`. The database holds no readable token.
- Tests: at 60 % of the free day, a new place gets `503` and an event gets its forecast.
- Tests: two places in the same 0.01° cause the requests of one.
- Pages to open: API page, widget, form, "API access" in the admin.

## Pull requests

| | Pull request |
|---|---|
| 1 | This spec and [ADR 0004](../adr/0004-api-tokens.md) |
| 2 | Protect the free day: round places, own memory, stop at 60 %. From 80 % on, only events fetch |
| 3 to 5 | The notice in v1, then `/api/v2` |
| 6 | Widget: limit for places |
| 7 | Daily limit of 100 |
| 8 to 10 | Tokens: storage, counts, check with the limit of 1000 |
| 11 | Admin page "API access" |
| 12 to 15 | Form, decision and emails, page for the token, requests in the admin |
| 16 | API page and the notes on the other pages |

Two agents built 2 to 6 and 7 to 15 at the same time. Each pull request has the one
before it as its base. Pull request 2 can go live alone, and it helps at once.
