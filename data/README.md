# data/

This instance's own files, mounted into the container at `/data`.

- `config.json` here wins over the one baked into the image.
- `events.json` here wins too, and is re-read whenever it changes.

The container also writes here:

- `furweather.sqlite`, the point series of the native model runs the worker
  fetched (small: a few kB per place and run);
- `grids/`, the cell coordinates of each native ICON grid (a few MB each).

Delete either and it is fetched again.

Empty, the bundled files are used. To start from them:

    cp config.json events.json data/

or, inside the container, `python -m app.cli init`. Check what you wrote with
`python -m app.cli check` (on the host with the project's Python, or
`docker compose exec eurofurence-weather python -m app.cli check`).

Everything here except this README is ignored by git.
