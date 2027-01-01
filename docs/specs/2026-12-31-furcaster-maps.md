# Spec: Furcaster maps: new tab, locked time, saved image

- Status: draft
- Date: 2026-12-31

## Goal

A furcaster compares model maps. Now they can open a map in a browser tab, keep
all maps at the same time, and save a map as an image to share.

## What changes

```mermaid
flowchart LR
    subgraph Before
      A[Map] --> B[Own window]
      A --> C[Other map or tab:<br/>play stops, first hour<br/>or other hour]
    end
    subgraph After
      D[Map] --> E[Browser tab]
      D --> F[Own window]
      D --> G[Other map, tab or window:<br/>same time, play goes on]
      D --> H[Image]
    end
```

New tab
- The map has a button "Open in a new tab". It is a link, so the browser's own
  gestures work too. Phones have it.
- The button "Open in its own window" stays, with a window icon.

Locked time
- "Lock time" stands beside "Lines". It is on at the start. The browser remembers the choice.
- When it is on, all maps show the same time: the tabs in the desk, the browser
  tabs and the windows.
- When a map changes (parameter, model or tab), the time stays and play goes on.
- When a model has no map for that time, it shows the nearest one. If the time
  is after its last hour, the line at the top says so. The locked time itself does not change.
- One map plays, the others follow. When its browser tab goes to the back, the
  map in front takes over.

Saved image
- A button saves the map as a PNG, as it is on the screen, in double resolution.
- The logo and the text lie on the map, at the bottom left, partly transparent.
  There is no strip under the map.
- The text names the parameter, the valid time with its time zone, the model,
  the run, the lead time and the source of the data. On a narrow map it takes two lines.

Removed text
- "Now: ICON-D2, then ICON-EU, ..." under "Forecast models" goes away. The
  buttons there still mark the leading model with "now".

## What does not change

- The maps on the event page.
- The city names and the look of the time selection. A different task does that.
- The image has no colour scale. The request was a very narrow text.

## Questions for the maintainer

| Question | My proposal | Answer |
|---|---|---|
| Is "Lock time" on or off at the start? | Off: two maps at different hours stay possible. | On (2027-01-01) |

## How we know that it works

- Two browser tabs and one window in a real browser: pick an hour, play, change
  the model, hide the playing tab.
- Saved images of a wide map and of a phone map, compared with the screen.

## Pull requests

1. This spec, and the removed text.
2. The new tab.
3. The locked time.
4. The saved image.
