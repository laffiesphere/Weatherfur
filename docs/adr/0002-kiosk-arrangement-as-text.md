# ADR 0002: A kiosk's arrangement is a short text

- Status: proposed (accepted when the maintainer merges it)
- Date: 2026-12-31
- Decided by: the maintainer

## Problem

Each event must keep the arrangement of its info kiosk. The format is stored in
`events.json` and can stand in the kiosk's address, so it is hard to change later.

## Decision

An arrangement is a list of block names. A comma divides the blocks, and a bar
divides the two columns. An event has one for each way a screen can stand:

```json
"kiosk": {
  "landscape": "score,now,warnings|hours,parts",
  "portrait": "score,now,warnings,hours,parts"
}
```

The names are `score`, `now` or `facts`, `warnings`, `hours` or `chart`, and
`parts` or `days`. The server drops names that it does not know, and always keeps
`warnings`. An event without an arrangement gets the Detailed board.
`"view": "simple"` stays valid.

## Options

| Option | Good | Bad |
|---|---|---|
| **A short text** | The same text works in the address and in a file that people edit by hand. | It holds no sizes. |
| A grid with a position and a size for each block | Free sizes. | A con can build a board that nobody can read from a distance. |
| More ready-made boards | No editor. | Each con wants a different one. |

## Results

A new block needs one name in `static/kiosk-layout.js` and one in `app/events.py`.
A test compares the two lists. Sizes stay the board's own decision. To go back,
remove the two keys: the event then has the Detailed board again.
