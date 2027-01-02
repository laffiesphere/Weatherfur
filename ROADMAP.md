# Roadmap

What is still open. What was built, and how, is in
[docs/history/roadmap-2026.md](docs/history/roadmap-2026.md). The decisions behind it
are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and `docs/adr/`.

This list was collected from the old roadmap on 2027-01-02. The order is not a plan.

## Forecasts and models

- **Verification:** store the forecast of every run for each venue, compare it with the
  observations, and show bias and error for each model and lead time, the index included.
- **Model lab** in the admin: every candidate model at the venue side by side.
- **Earlier runs on the model maps** (asked 2026-12-07): see how the forecast for an hour
  changed from run to run. The plan is in the old roadmap.
- **Suit profiles:** compare the shares in `fsi.suit` with what people report at a con.
- Long-range outlook: test it on past forecasts before it says more than "low confidence".
- A native route that the producer's server cuts to the area: NOAA NOMADS first, then
  Météo-France.
- Check the output steps of ECMWF, Met Office Global and MOGREPS-G against their own data.
- MOGREPS-UK from the last runs together. Name the right run past the end of a short run.

## Poland and the rest of Europe

- "Now" from IMGW's stations where DWD has no report.
- KNMI's own warnings for the Netherlands beyond tomorrow night.

## Admin, desk and hub

- Find the DWD warning areas from a place.
- Tell the operator when a model in a chain stays `failing` or `stale`.
- Furcaster advisories as notifications: real push, and a feed link on the event pages.
- Hub: signed manifests, another name when two slugs are the same, the instances on a map.

## Pages and art

- Real logos for the partners, and a real number of visitors for EF31.
- The suit figure, the mascot and the partner placeholders wait for real drawings.
- A cirrus layer over the furcasters' sunset on the front page.
- A picture or a QR code of each event for group chats.

## Running it

- `/privacy` leads to Eurofurence's notice (`PRIVACY_URL` in `app/routes/pages.py`). The site needs
  its own.
- The container is still called `eurofurence-weather`, because the monitoring looks for
  that name.
- To publish an image: push a version tag. `.github/workflows/image.yml` does the rest.
