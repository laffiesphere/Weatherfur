"""Which models a place's forecast comes from: the ``sources`` setting.

In ``config.json`` (the default for every event) or on one event in
``events.json``::

    "sources": {
      "forecast": [{"model": "icon_d2", "until_h": 48}, "ecmwf_ifs"],
      "fill": ["ecmwf_ifs"],
      "probability": ["icon_d2_eps", "ecmwf_ens"]
    }

* ``forecast`` -- the chain. For every hour the first model that covers the
  place and that hour wins. ``until_h`` stops a model that many hours from now,
  so a later one takes over even where the first still reaches.
* ``fill`` -- models that only fill in variables the chosen one lacks
  (ECMWF AIFS has no gusts). They never replace a value.
* ``probability`` -- ensembles for the rain probability of hours whose model has
  none of its own. MOSMIX carries its own (R101) and keeps it unless
  ``replace_own_probability`` is true.
* ``rain_threshold_mm`` -- a member counts as "rain" from this much in the hour.

Leaving ``sources`` out means the best chain for the place's region
(app/providers/recommend.py; MOSMIX alone before 2026-12-26).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from app.providers import catalogue
from app.providers.catalogue import CatalogueError


@dataclass(frozen=True)
class Link:
    """One model in a chain."""

    model: str
    #: Hours from now after which the next model takes over. None: as far as
    #: the model reaches.
    until_h: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"model": self.model}
        if self.until_h is not None:
            out["until_h"] = self.until_h
        return out


@dataclass(frozen=True)
class Sources:
    forecast: Tuple[Link, ...] = (Link("mosmix"),)
    fill: Tuple[str, ...] = ()
    probability: Tuple[Link, ...] = ()
    replace_own_probability: bool = False
    rain_threshold_mm: float = 0.1

    @property
    def mosmix_only(self) -> bool:
        """The chain the site had before there were chains, unchanged."""
        return (
            [link.model for link in self.forecast] == ["mosmix"]
            and self.forecast[0].until_h is None
            and not self.fill
            and not self.probability
        )

    @property
    def uses_mosmix(self) -> bool:
        return any(link.model == "mosmix" for link in self.forecast) or "mosmix" in self.fill

    def models(self) -> List[str]:
        seen: List[str] = []
        for model_id in [l.model for l in self.forecast] + list(self.fill) + [
            l.model for l in self.probability
        ]:
            if model_id not in seen:
                seen.append(model_id)
        return seen

    def warnings(self) -> List[str]:
        """Things that are allowed but probably not meant."""
        out = []
        deterministic = [
            catalogue.get(l.model) for l in self.forecast if not catalogue.get(l.model).probability
        ]
        if deterministic and not self.probability:
            names = ", ".join(m.name for m in deterministic)
            out.append(
                f"{names} carry no rain probability and no ensemble is configured: "
                "their rain hours count as certain"
            )
        for link in self.probability:
            model = catalogue.get(link.model)
            if 0 < model.members < 10:
                out.append(
                    f"{model.name} has only {model.members} members here: its rain probability "
                    f"moves in steps of {round(100 / model.members)} %"
                )
        filled = set()
        for model_id in self.fill:
            filled |= set(catalogue.VARIABLES) - set(catalogue.get(model_id).variables_missing)
        for link in self.forecast:
            model = catalogue.get(link.model)
            gaps = [v for v in model.variables_missing if v not in filled and v != "visibility"]
            if gaps:
                out.append(
                    f"{model.name} has no {', '.join(g.replace('_', ' ') for g in gaps)} "
                    "; no fill model supplies them"
                )
        return out

    def to_dict(self) -> Dict[str, Any]:
        return {
            "forecast": [link.to_dict() for link in self.forecast],
            "fill": list(self.fill),
            "probability": [link.to_dict() for link in self.probability],
            "replace_own_probability": self.replace_own_probability,
            "rain_threshold_mm": self.rain_threshold_mm,
        }


DEFAULT = Sources()


def _link(raw: Any, where: str) -> Link:
    if isinstance(raw, str):
        model_id, until = raw, None
    elif isinstance(raw, dict):
        model_id, until = raw.get("model"), raw.get("until_h")
    else:
        raise CatalogueError(f"{where}: a model is a name or {{\"model\": ..., \"until_h\": ...}}")
    if not isinstance(model_id, str) or not model_id:
        raise CatalogueError(f"{where}: model name missing")
    catalogue.get(model_id)  # raises for an unknown one
    if until is not None:
        try:
            until = int(until)
        except (TypeError, ValueError):
            raise CatalogueError(f"{where}: until_h must be a whole number of hours") from None
        if until <= 0:
            raise CatalogueError(f"{where}: until_h must be positive")
    return Link(model_id, until)


def parse(raw: Optional[Dict[str, Any]], where: str = "sources") -> Sources:
    """A ``sources`` block, checked against the catalogue. None: the default."""
    if raw is None:
        return DEFAULT
    if not isinstance(raw, dict):
        raise CatalogueError(f"{where} must be an object")
    unknown = set(raw) - {"forecast", "fill", "probability", "replace_own_probability", "rain_threshold_mm"}
    if unknown:
        raise CatalogueError(f"{where}: unknown keys {sorted(unknown)}")

    forecast = tuple(_link(item, f"{where}.forecast") for item in raw.get("forecast") or ["mosmix"])
    for link in forecast:
        if catalogue.get(link.model).kind == "ensemble":
            raise CatalogueError(
                f"{where}.forecast: {link.model} is an ensemble; ensembles go in `probability`"
            )
    fill = tuple(_link(item, f"{where}.fill").model for item in raw.get("fill") or ())
    for model_id in fill:
        if catalogue.get(model_id).kind == "ensemble":
            raise CatalogueError(f"{where}.fill: {model_id} is an ensemble")
    probability = tuple(_link(item, f"{where}.probability") for item in raw.get("probability") or ())
    for link in probability:
        if catalogue.get(link.model).kind != "ensemble":
            raise CatalogueError(f"{where}.probability: {link.model} is not an ensemble")

    try:
        threshold = float(raw.get("rain_threshold_mm", 0.1))
    except (TypeError, ValueError):
        raise CatalogueError(f"{where}.rain_threshold_mm must be a number") from None
    if not 0.0 < threshold <= 5.0:
        raise CatalogueError(f"{where}.rain_threshold_mm must be between 0 and 5 mm")

    return Sources(
        forecast=forecast,
        fill=fill,
        probability=probability,
        replace_own_probability=bool(raw.get("replace_own_probability", False)),
        rain_threshold_mm=threshold,
    )
