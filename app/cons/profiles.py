"""Suit profiles: what a person is wearing, and how much of the weather reaches it.

The index was built for a full fursuit. Most people at a furry event are not in
one: some wear a head, paws and a tail, some only a head for photos, and a lot
of them wear nothing furry at all. Each of those feels the same weather very
differently, so the index is scored *for a profile*.

A profile is a set of suit parts. Every part carries a share of each kind of
exposure the index cares about, and a profile's exposure to a factor is the sum
over the parts it wears:

    heat    blocks evaporative cooling and insulates (the head and the body
            dominate: the face is where people shed heat and breathe)
    sun     dark fur soaking up direct sunshine
    rain    parts that soak up rain and stay wet (foam heads, fur, tails)
    ground  parts that touch wet or muddy ground (feet paws, tails, legs)
    gust    parts the wind can catch or knock off (mostly the head)

A full suit wears every part, so every exposure is 1.0 and the index is the
original fursuit index, number for number. No suit wears none, and the index
becomes an ordinary outdoor comfort score. Anything in between is a blend.

The shares and the "out of suit" end of every scale are in config.json under
``fsi.suit`` so they can be tuned without touching code; the defaults below are
a starting point, not a measurement.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Dict, FrozenSet, Iterable, List, Optional, Tuple

from app.config import settings

#: Every part a profile can wear, in the order they are listed to people.
PARTS: Tuple[str, ...] = ("head", "body", "handpaws", "feetpaws", "tail")

#: Factors a part contributes to. See the module docstring.
FACTORS: Tuple[str, ...] = ("heat", "sun", "rain", "ground", "gust")

#: The named profiles people pick from. "custom" is any other combination.
PRESETS: Dict[str, Tuple[str, ...]] = {
    "none": (),
    "partial": ("head", "handpaws", "tail"),
    "fullpartial": ("head", "handpaws", "feetpaws", "tail"),
    "fullsuit": ("head", "body", "handpaws", "feetpaws", "tail"),
}

#: What the API means when nobody says: the index as it always was.
DEFAULT_PRESET = "fullsuit"

#: Share of each factor carried by each part. Each factor's column sums to 1.0
#: over all parts, so a full suit is exactly 1.0 everywhere.
DEFAULT_EXPOSURE: Dict[str, Dict[str, float]] = {
    "head": {"heat": 0.35, "sun": 0.30, "rain": 0.30, "ground": 0.00, "gust": 0.70},
    "body": {"heat": 0.45, "sun": 0.55, "rain": 0.30, "ground": 0.15, "gust": 0.20},
    "handpaws": {"heat": 0.07, "sun": 0.05, "rain": 0.10, "ground": 0.00, "gust": 0.00},
    "feetpaws": {"heat": 0.08, "sun": 0.05, "rain": 0.15, "ground": 0.60, "gust": 0.00},
    "tail": {"heat": 0.05, "sun": 0.05, "rain": 0.15, "ground": 0.25, "gust": 0.10},
}


@dataclass(frozen=True)
class SuitProfile:
    """A set of worn parts and the exposures that follow from it."""

    parts: FrozenSet[str]

    @property
    def key(self) -> str:
        """The preset this is, or "custom"."""
        for name, parts in PRESETS.items():
            if frozenset(parts) == self.parts:
                return name
        return "custom"

    @property
    def suited(self) -> bool:
        """Wearing anything at all. Decides the index's name and its advice."""
        return bool(self.parts)

    @property
    def is_full(self) -> bool:
        return self.parts == frozenset(PARTS)

    def exposure(self, factor: str) -> float:
        """0.0 (none of this factor reaches a suit part) to 1.0 (a full suit)."""
        # Asked eight times for every scored hour, so the defaults are added
        # up once; an operator's own table (config.json) is read each time.
        if not settings.fsi.suit.get("exposure"):
            return _default_exposure(self.parts, factor)
        return _exposure(exposure_table(), self.parts, factor)

    def token(self) -> str:
        """The shortest way to write this profile in a query string."""
        key = self.key
        if key != "custom":
            return key
        return ",".join(part for part in PARTS if part in self.parts)

    def to_dict(self) -> Dict[str, object]:
        return {
            "key": self.key,
            "token": self.token(),
            "parts": [part for part in PARTS if part in self.parts],
            "suited": self.suited,
            "exposure": {factor: self.exposure(factor) for factor in FACTORS},
        }


def _exposure(table: Dict[str, Dict[str, float]], parts: FrozenSet[str], factor: str) -> float:
    total = sum(table.get(part, {}).get(factor, 0.0) for part in parts)
    return max(0.0, min(1.0, round(total, 4)))


@lru_cache(maxsize=1024)
def _default_exposure(parts: FrozenSet[str], factor: str) -> float:
    return _exposure(DEFAULT_EXPOSURE, parts, factor)


def exposure_table() -> Dict[str, Dict[str, float]]:
    """The defaults with whatever config.json overrides on top."""
    override = settings.fsi.suit.get("exposure") or {}
    table: Dict[str, Dict[str, float]] = {}
    for part in PARTS:
        row = dict(DEFAULT_EXPOSURE[part])
        row.update({k: float(v) for k, v in (override.get(part) or {}).items() if k in FACTORS})
        table[part] = row
    return table


def preset(name: str) -> SuitProfile:
    return SuitProfile(frozenset(PRESETS[name]))


def default() -> SuitProfile:
    return preset(DEFAULT_PRESET)


def parse(text: Optional[str]) -> SuitProfile:
    """``"partial"``, ``"head,tail"`` or nothing (the full suit).

    Raises ValueError for anything else, so an endpoint can say what was wrong
    rather than quietly scoring a profile nobody asked for.
    """
    if text is None:
        return default()
    token = text.strip().lower()
    if not token:
        return default()
    if token in PRESETS:
        return preset(token)
    parts = [p.strip() for p in token.split(",") if p.strip()]
    unknown = [p for p in parts if p not in PARTS]
    if unknown:
        raise ValueError(
            f"Unknown suit part(s): {', '.join(unknown)}. Use a preset "
            f"({', '.join(PRESETS)}) or parts from: {', '.join(PARTS)}"
        )
    return SuitProfile(frozenset(parts))


def from_parts(parts: Iterable[str]) -> SuitProfile:
    return SuitProfile(frozenset(p for p in parts if p in PARTS))


def catalogue() -> List[Dict[str, object]]:
    """The presets as the frontend lists them."""
    return [{"key": name, "parts": list(parts)} for name, parts in PRESETS.items()]
