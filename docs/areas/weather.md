# Weather and score

## A change in the index

The rain sub-score used to treat a missing probability next to a rain amount
as *measured* rain. That only held while MOSMIX, which always has R101, was the
only forecast. Now an hour counts as measured only when it is an observation
(`WeatherPoint.source == "poi"`). A forecast hour without a probability still
counts as certain rain, the cautious reading for a suit, but says so. The
score is unchanged. A chain with deterministic models and no ensemble gets a
warning in `sources.warnings`.

**"Right now".** `app/weather/observing.py` decides where an event's current reading
comes from: the station chosen in the admin (`observed: {source, id}` with
source `dwd`, `noaa` or `own`), else the forecast station if DWD publishes
reports for it (the POI directory listing, read every six hours, says which
of ~970 do), else the nearest station that reported in the last two hours
within `observing.max_km`: a DWD one, or an airport METAR from NOAA's Aviation
Weather Center (one bounding-box request, kept ten minutes). NOAA's inventory
of ~7,700 METAR stations is kept in the data directory for a week, for the
admin's list of nearby stations. A METAR becomes a WeatherPoint (knots to m/s,
cloud groups to a share of the sky, the weather group to the site's WMO
codes); it has no precipitation amounts, so it never fills elapsed hours of
the chart (`_fill_elapsed_gaps` stays with DWD's reports). An own station is
one sensor of `/api/v1/measurements`; its key (`fws_...`, shown once, kept as
SHA-256) writes only as that sensor, and needs no instance token.

A picked DWD or NOAA station that sends nothing is replaced for "now" by the
station the site would choose itself (`observing.current`); an own station is
not. A silent station is logged as a warning, a failed request as an error.
