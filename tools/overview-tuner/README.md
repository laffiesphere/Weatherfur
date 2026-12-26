# Overview tuner

One HTML file with sliders for the overview map (`KINDS["overview"]`), drawn by
the site's own `fieldlayer.js` on seven real fields. No server needed.

    export EFW_DATA_DIR=<an empty folder>
    python tools/overview-tuner/samples.py SAMPLES          # current model runs
    python tools/overview-tuner/build.py SAMPLES OUT.html
    python tools/overview-tuner/check.py OUT.html SAMPLES    # same as the site until a slider moves

Its result is what differs from the site, for example
`{"overview":2,"changes":{"temperature.alpha":0.6}}`. The number goes up
(`ROUND` in tuner.js) whenever the look in the code changes. The paths are those of
`current()` in build.py; `resolve.js` says what each does. To take one over:
the values go into the `OVERVIEW_*` constants of `app/maps.py`. Saturation and
lightness are worked into the colour stops (`tint`). Label size and the coast lines are fixed in `fieldlayer.js` (see PATCHES in
build.py).
