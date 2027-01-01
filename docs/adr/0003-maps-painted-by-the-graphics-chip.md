# ADR 0003: The graphics chip paints the maps, the backend stays Python

- Status: proposed (accepted when the maintainer merges it)
- Date: 2027-01-01
- Decided by: the maintainer

## Problem

Four model maps at the same time are slow. The idea was to write the backend for
the maps again in C++ or Rust. We measured first where the time goes.

## Measurements

One laptop (AMD Ryzen 5 5500U with its built-in graphics chip), Chromium, real
ICON-D2 and ICON-EU data. Each number is a median of a few runs.

The server, for one overview hour that is not in its memory:

| Part | Time |
|---|---|
| Wait for the download, 20 to 25 requests one after the other | about 5 s |
| Calculate the layers in Python | about 0.07 s |
| Compress | less than 0.01 s |

With all parameters downloaded at the same time, the wait was 2.1 to 2.4 s.

The browser, for one time step:

| Maps | JavaScript (now) | C++ (WebAssembly) | Graphics chip (WebGL) |
|---|---|---|---|
| 1 overview, 1900 × 900 | 146 ms | 92 ms | 20 ms |
| 4 overviews, 950 × 450 each | 296 ms | 158 ms | 28 ms |
| 4 overviews, 1270 × 630 each | 413 ms | 251 ms | 38 ms |
| 4 temperature maps, 1270 × 630 each | 92 ms | 85 ms | 47 ms |

The C++ picture is identical to the one of today. On the graphics chip, 98 of
800,000 pixels of the overview differ by more than 3 of 255 steps in a colour.
Many more differ by 1 to 3 steps, which nobody sees. We compared one hour of
four parameters.

## Decision

- The colours of a map are painted by the graphics chip, with WebGL 2.
- A browser without a usable graphics chip uses the JavaScript painter of today.
- The backend stays Python. It downloads the parts of a model file at the same
  time, and it tries again when a connection drops.

## Options

| Option | Good | Bad |
|---|---|---|
| **Graphics chip** | 7 to 11 times faster for the overview. No build step, no new dependency. | Two painters must give the same picture. |
| C++ or Rust in the browser | The same picture, 1.6 to 1.9 times faster for the overview. | It needs a compiler and a build step. We did not test Rust. |
| C++ or Rust on the server | | It can save at most 0.07 s of about 5 s. Two languages to maintain. |

## Results

Play with four maps stays smooth at 1× and 2×. A change in the painting needs a
change in both painters, and a test that compares them. To go back, remove the
new painter: the JavaScript one is still there.
