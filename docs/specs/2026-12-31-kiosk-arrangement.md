# Spec: Organizers arrange the info kiosk

- Status: approved
- Date: 2026-12-31

## Goal

Organizers choose what their info kiosk shows, and where. They drag the blocks on
a picture of the real board. The Simple board becomes usable, because its blocks
now fill the screen.

## What changes

The Simple board, before (left) and after (right), with the same weather:

![The Simple board before and after](img/kiosk-simple.webp)

The admin, under "Info kiosk". "Right now" is on its way to the right column:

![The editor in the admin](img/kiosk-editor.webp)

```mermaid
flowchart LR
    subgraph Before
        A[Detailed or Simple] --> B[Kiosk]
    end
    subgraph After
        C[Start from Detailed or Simple] --> D[Drag, add, remove, switch] --> E[Kiosk]
    end
```

There are five blocks. Three of them have two forms:

| Block | Forms |
|---|---|
| Fursuiting index | one |
| Right now | large, or with more values |
| Warnings | one |
| Next hours | 8 hours, or the 24-hour chart |
| Day by day | by time of day, or with scores |

- When you drag a block, a line shows where it goes. The arrow keys move it too.
- When you remove a block, it waits below the board. A click brings it back.
- A landscape screen has one or two columns. A portrait screen has one. Each has its
  own arrangement.
- The blocks of a column share its height, so no part of the screen stays empty.
- When you remove the warnings, the editor advises against it.
- When a column has no room for a block, the board leaves out its last block. The
  editor then says "no room there".
- When the event has no forecast yet, the editor shows the weather of the
  instance's own place, and says so.
- One screen can differ from the others: `/display?layout=score|now,hours`.

## What does not change

- The Detailed board stays the default and looks the same.
- The name, the suits, the QR code, the clock and the data credits stay in place.
- The addresses `?view=simple` and `?view=detailed` still work.
- There are no new blocks, such as a radar map or a text of the con.

## Questions for the maintainer

| Question | My proposal | Answer |
|---|---|---|
| Can an organizer remove the warnings? | No. They can only move them. Without a warning, the block takes no space. | Yes, but the editor advises against it. |
| Do events that use Simple today get the new Simple board? | Yes, with the deploy. They do not have to do anything. | It does not matter. They do not use the board yet. |
| Which block comes next? | A short text of the con, such as "Fursuit walk at 15:00". It gets its own spec. | |

## How we know that it works

- Tests: the server cleans each arrangement, and the server and the page know the
  same blocks.
- The Detailed board has each tile in the same place as the live site, for three
  events, in landscape and portrait.
- In a browser: drag, arrow keys, remove, add, switch, save, and open again.

## Pull requests

One, as the maintainer asked, with
[ADR 0002](../adr/0002-kiosk-arrangement-as-text.md).
