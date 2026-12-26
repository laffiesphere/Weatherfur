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

## Your Impressum

Who runs a site in Germany has to say so on it. The page at `/impressum` is
filled from `imprint` in **your** `config.json` here, never from the
repository's:

    "imprint": {
      "name": "First and last name, or the association",
      "address": ["Street 1", "12345 Town"],
      "email": "you@example.org",
      "contact_url": "https://example.org/contact"
    }

Name, address and e-mail are the least it takes; until they are there, the page
says nothing was entered and nothing links to it. Also possible: `phone`,
`responsible_name` and `responsible_address` (who answers for journalistic
content, § 18 (2) MStV), and `draft: true` to show it unfinished under a notice.
Restart the container after a change. What you need to enter is a legal question
this project cannot answer for you.

Everything here except this README is ignored by git.
