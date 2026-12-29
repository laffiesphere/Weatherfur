# Product

<!-- impeccable:product-schema 1 -->

<!-- Draft. Every line comes from README.md, CONTRIBUTING.md, docs/ARCHITECTURE.md
     or docs/AI-TELLS.md, unless it says "proposed" or "open". The maintainer confirms or corrects it
     in the review of the pull request that adds this file. -->

## Platform

web

## Users

- **Con-goers, in suit or out: the primary user.** They see the display at the
  con, scan its QR code and open the forecast on their own phone. The display and
  the phone are the two most important screens, and they belong together.
- **Con staff.** They put up the display, a widget on their website, or their own
  instance. They are not developers.
- **Furcasters.** Weather volunteers who post advisories from their phones.
- **Weather people.** They want the model maps and the details.

## Product Purpose

Weatherfur turns a forecast into one number from 0 to 10, the Fursuiting Score
(FSI), for a fullsuit, a partial or no suit. Conventions get weather for their
own venue, free, on weatherfur.org or on their own server.

## Positioning

Weather for the exact venue and days of a con, scored for what the visitor
wears. Open source, and a convention can host it with one Docker container.

## Operating Context

- Outdoors, on a phone, often with bad con wifi. The last forecast stays on the
  phone and shows its age.
- On a display in a lobby, landscape or portrait, with nothing to click. Its QR
  code takes people to the event page on their phone.
- As a widget inside a con's own website.

## Capabilities and Constraints

- Plain JavaScript (ES2018), no framework, no build step.
- The visitor's browser makes no third-party requests.
- Each data source has its credit on the page and on `/attributions`.
- English and German, °C or °F, 24 or 12 hours.
- Furcasters give advisories, not warnings. Official warnings come from the
  weather services.
- Words: `docs/LINGO.md`. On event pages it is "spread between the models", never
  "ensemble".

## Brand Commitments

- The name, the hand-drawn logo and Signika as the font.
- Art on the site is made by people.
- The maintainer's own lines stay as they are ("it fuckem wimdy" is a joke on purpose).
- The picked look: flat boxes, slightly rounded corners, a slate ground with a
  soft blue accent (`docs/AI-TELLS.md`, 2026-12-21).

## Evidence on Hand

- Screenshots in `docs/screenshots/`.
- Partner logos in `static/partners/`. Do not invent partners, quotes or numbers.

## Product Principles

1. One answer first, the detail behind one control.
2. The page explains itself. Less text is better.
3. Show weather data in the form that people understand fastest. Sometimes that is
   a chart. A chart can become complex and bloated, so keep it simple and review
   it with care.
4. Be honest: say how old a forecast is and how sure it is.
5. A con can run it without a developer.

## Accessibility & Inclusion

Proposed standard: **WCAG 2.2, level AA**, for all public pages and the display.

- It has clear limits that we can test: contrast, text size, touch targets,
  keyboard use.
- Contrast helps most where the site is used: outdoors on a phone, and on a
  display that people read from a distance.
- Colour must not be the only sign: the score also needs its number or its word.

This is a goal. Nobody has checked the full site against it yet.
