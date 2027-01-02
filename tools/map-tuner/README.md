# Map tuner

One HTML file with sliders for every model map (`KINDS` in app/mapping/maps.py; the
six pollen maps count as one, the radar is not in it), drawn by the site's own
`fieldlayer.js` on real fields from seven places. Only the pollen amounts are
made up. No server needed.

    export EFW_DATA_DIR=<an empty folder>
    python tools/map-tuner/samples.py SAMPLES          # current model runs
    python tools/map-tuner/build.py SAMPLES OUT.html
    python tools/map-tuner/check.py SAMPLES            # same as the site until a slider moves

Its result is what differs from the site, for example
`{"maps":4,"changes":{"wind.colours.opacity":0.6}}`. The number goes up
(`ROUND` in tuner.js) whenever the look in the code changes. The paths are
those of `current()` in build.py, by map; `all` counts for every map, and
`grasses` stands for all pollen. `resolve.js` says what each does.

To take one over:

- overview: the `OVERVIEW_*` constants of app/mapping/maps.py
- clouds, layers: `CLOUD_*`, `RAIN_BANDS`, `LAYER_*`
- the others: their `Kind` (`bands`, `contours`, `label_every`, `opacity`) and
  their ramp in `RAMPS`. Maps can share a ramp: give a map its own if only one
  of them changes. Saturation and lightness are worked into the stops (`tint`).
- line looks, arrows, coast lines and label sizes are fixed in
  `fieldlayer.js` (see PATCHES in build.py).
