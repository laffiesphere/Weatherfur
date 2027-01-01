# Spec: Furcaster maps side by side (groups), and moving wind

- Status: draft
- Date: 2027-01-01

## Goal

A furcaster compares up to four model maps at one look. They can also collect
several maps in a separate browser tab or window, for a second screen.

## What changes

```mermaid
flowchart LR
    subgraph Before
      A[Desk: up to 4 map tabs,<br/>one on show]
      B[Separate tab or window:<br/>one map]
    end
    subgraph After
      C[Desk: up to 4 map tabs,<br/>one on show or all side by side]
      D[Separate tab or window:<br/>the same]
    end
    A --> C
    B --> D
```

Group
- When two or more map tabs are open, a button "Group" stands after them.
- When it is on, all open maps are on show: two in one row, three or four in two rows.
- Each map has a label with its parameter, its model and its time.
- One map is selected and has an outline. The choice of parameter and model, the
  hours, "Lines", the legend and the corner buttons belong to it.
- A click on another map, or on its tab, selects that one.
- When "Lock time" is on, all maps show the same time, and play moves all of them.
- Play waits until the next hour of each map has loaded.
- When "Lock time" is off, the hours move only the selected map.
- All maps of a group pan and zoom together. A map that cannot go as far, because
  its data ends earlier, stays at its edge.
- The browser remembers the choice.
- On a screen narrower than 700 pixels the button is not there.

Separate tab or window
- It has the same map tabs, the "+" and "Group".
- Its address holds all its maps. A reload or a copied link opens the same ones.
- It does not change the tabs in the desk. Old links stay valid.

Saved groups
- The button "Saved" opens a list of groups. "Save" keeps the maps on show under a
  name: each parameter and model, and the view.
- A click on a name opens that group later. It opens at the time the maps show now.
- The browser keeps the groups, 12 at most. A different computer does not have them.

Moving wind
- On each map with wind arrows, thin lines move with the wind. Stronger wind moves
  them faster. The arrows stay.
- The lines stop while the map moves, when nobody can see the map, and for
  readers who ask their device for less motion. A saved image does not have them.

## What does not change

- The limit of four maps.
- The maps on the event page, except for the moving wind and the faster painter.
- The saved image holds the selected map only.

## Questions for the maintainer

| Question | My proposal | Answer |
|---|---|---|
| Do all maps pan and zoom together? | No: each map keeps its own view. | Together (2027-01-01) |
| Is four the limit in each window? | Yes. A second window gives four more. | |

## How we know that it works

- In a real browser: add, select, close and play maps, in the desk and in a
  separate tab, with "Lock time" on and off. Reload both.
- Screenshots with two, three and four maps.
- The time for one step with four maps, before and after the new painter
  ([ADR 0003](../adr/0003-maps-painted-by-the-graphics-chip.md)).

## Pull requests

1. This spec and ADR 0003.
2. Several maps can share one card (full screen, clean-up, memory for hours).
3. Each map tab has its own map.
4. "Group": the maps side by side in the desk.
5. Map tabs in the separate tab or window.
6. Saved groups.
7. The painter on the graphics chip.
8. The parts of a model file download at the same time.
9. Moving wind.
