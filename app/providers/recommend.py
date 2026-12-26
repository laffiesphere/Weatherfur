"""The chain Weatherfur recommends for a place (2026-12-26).

One rule, so the admin can read it off the page:

1. **The first two or three days: the finest model made for the place.** The
   Met Office UKV in Britain and Ireland, AROME in France and Iberia, else
   ICON-D2 where it reaches, else AROME; HRRR and then RRFS in the United States, HRDPS and then RDPS in Canada.
2. **To day five in Europe: ICON-EU**, 6.5 km.
3. **To day fifteen: ECMWF IFS**, 9 km, worldwide.
4. **A backup that gets no hour while the others answer.** MOSMIX where a
   station is near: it comes from DWD itself, so it stands in even when
   Open-Meteo, the way to every other model, does not answer. Else GFS.

The chance of rain comes from ensembles in the same order (ICON-D2-EPS,
ICON-EU-EPS, ECMWF ENS); ECMWF IFS fills in what a finer model lacks. An
ensemble of a handful of members (MOGREPS-UK has 3 here) is never proposed.

Japan's law allows one model passed on unchanged and no stitching
(app/worldwarn/policy.py), so a place there gets the one that reaches all
fifteen days.

The ranges and grids are the producers', as Open-Meteo documents them
(open-meteo.com/en/docs, read 2026-12-26) and models.toml keeps them. This is
a proposal: a con's own checks at its venue beat it.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from app.dwd import stations
from app.providers import catalogue
from app.providers.sources import parse

#: (latitude, longitude, country as two letters or "")
Spot = Tuple[float, float, str]

UKV_COUNTRIES = ("GB", "UK", "IE", "IM")
AROME_COUNTRIES = ("FR", "MC", "AD", "ES", "PT")

#: The fine models by who comes first at a place none of the countries above
#: claims. Only those that reach the place are used. RDPS is Canada's alone: its
#: grid lies over the pole and reaches Hamburg, where it has no business.
FINE = ("icon_d2", "arome_france", "hrrr", "rrfs", "gem_hrdps")
LONG = "ecmwf_ifs"
ENSEMBLES = ("icon_d2_eps", "icon_eu_eps", "ecmwf_ens")


def _reaches(model_id: str, spot: Spot) -> bool:
    model = catalogue.models().get(model_id)
    if model is None or model.is_retired():
        return False
    if model.family == "dwd_mosmix":
        return stations.nearest(spot[0], spot[1])[0] is not None
    return model.covers(spot[0], spot[1])[0]


def _fine(spot: Spot) -> List[str]:
    """The fine models for a place: one, or two where the second reaches
    further (HRRR to 48 h, RRFS to 84 h)."""
    country = (spot[2] or "").upper()
    first: Sequence[str] = ()
    if country in UKV_COUNTRIES:
        first = ("ukmo_ukv",)
    elif country in AROME_COUNTRIES:
        first = ("arome_france",)
    elif country == "CA":
        first = ("gem_hrdps", "gem_rdps")
    out: List[str] = []
    reach = 0
    for model_id in list(first) + [m for m in FINE if m not in first]:
        horizon = catalogue.get(model_id).horizon_h
        # A second fine model has to add at least a day.
        if _reaches(model_id, spot) and horizon >= reach + 24:
            out.append(model_id)
            reach = horizon
    return out


def for_place(latitude: float, longitude: float, country: str = "") -> Dict[str, Any]:
    """The recommended ``sources`` for one place."""
    from app.worldwarn import policy  # noqa: PLC0415 - policy reads the site's settings

    spot = (latitude, longitude, country)
    if not policy.allows(country, "stitch"):
        return _sources([LONG], ())
    forecast = _fine(spot)
    if _reaches("icon_eu", spot):
        forecast.append("icon_eu")
    forecast.append(LONG)
    forecast.append("mosmix" if _reaches("mosmix", spot) else "gfs")
    return _sources(forecast, [m for m in ENSEMBLES if _reaches(m, spot)])


def _sources(forecast: Sequence[str], probability: Sequence[str]) -> Dict[str, Any]:
    raw: Dict[str, Any] = {"forecast": list(forecast), "probability": list(probability)}
    # Only where a finer model leads: ECMWF does not fill in its own gaps.
    if forecast[0] != LONG:
        raw["fill"] = [LONG]
    return parse(raw, "recommended").to_dict()


def for_places(spots: Iterable[Spot]) -> Optional[Dict[str, Any]]:
    """One chain for several places, the most important first. A model that
    does not reach a place is skipped there, so the places' chains can be laid
    into one another; where two want different models for the same ground, the
    earlier place wins and the later one is better off with its own chain:
    the admin page says which. None without a place."""
    chains = [for_place(*spot) for spot in spots]
    if not chains:
        return None
    ids = [[link["model"] for link in chain["forecast"]] for chain in chains]
    rest = ("icon_eu", LONG, "mosmix", "gfs")
    fine = list(dict.fromkeys(m for chain in ids for m in chain if m not in rest))
    wide = [m for m in rest if any(m in chain for chain in ids)]
    ensembles = [m for m in ENSEMBLES if any(m == p["model"] for c in chains for p in c["probability"])]
    return _sources(fine + wide, ensembles)


def reaching(latitude: float, longitude: float) -> List[str]:
    """Every model that reaches a place: the admin's bars leave the others
    out, as the forecast does."""
    spot = (latitude, longitude, "")
    return [model_id for model_id in catalogue.models() if _reaches(model_id, spot)]
