# Product

<!-- impeccable:product-schema 1 -->

<!-- Draft. Every line comes from README.md, CONTRIBUTING.md, docs/ARCHITECTURE.md
     or docs/AI-TELLS.md, unless it says "inferred". The maintainer confirms or corrects it
     in the review of the pull request that adds this file. -->

## Platform

web

## Users

- **Con-goers, in suit or out.** They look at a phone and want one answer: can I
  go outside in suit now, and later today? (Primary user: inferred.)
- **Con staff.** They run an info kiosk, a widget on their website, or their own
  instance. They are not developers.
- **Furcasters.** Weather volunteers who post advisories from their phones.
- **Weather people.** They want the model maps and the details.

## Product Purpose

Weatherfur turns a forecast into one number from 0 to 10, the Fursuiting Score
(FSI), for a fullsuit, a partial or no suit. Conventions get weather for their
own venue, free, on weatherfur.org or on their own server. It works when a
visitor decides without having to study a chart (inferred).

## Positioning

Weather for the exact venue and days of a con, scored for what the visitor
wears. Open source, and a convention can host it with one Docker container.

## Operating Context

- Outdoors, on a phone, often with bad con wifi. The last forecast stays on the
  phone and shows its age.
- On a kiosk screen in a lobby, landscape or portrait, with nothing to click.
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
3. Be honest: say how old a forecast is and how sure it is.
4. A con can run it without a developer.

## Accessibility & Inclusion

No standard is set yet. Open question for the maintainer: WCAG 2.2 AA?
