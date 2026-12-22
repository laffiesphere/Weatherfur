"""Shared data structures passed between the DWD sources, the FSI engine and the API."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional


def _clean(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


#: ``WeatherPoint.source`` values that are measurements, not forecasts. "poi"
#: is the DWD station report, "metar" an airport's, "own" one of the instance's
#: sensors; forecasts carry their model's id.
OBSERVED_SOURCES = frozenset({"poi", "metar", "own"})


@dataclass
class WeatherPoint:
    """One point in time -- either an observation or a forecast step.

    All optional fields are ``None`` when DWD does not publish them, so the
    frontend can tell "no data" apart from "zero".
    """

    time: datetime
    temperature: Optional[float] = None  # deg C
    dewpoint: Optional[float] = None  # deg C
    humidity: Optional[float] = None  # %
    wind_speed: Optional[float] = None  # m/s
    wind_gust: Optional[float] = None  # m/s
    wind_direction: Optional[float] = None  # deg
    pressure: Optional[float] = None  # hPa
    cloud_cover: Optional[float] = None  # %
    precipitation: Optional[float] = None  # mm in the hour
    precipitation_prob: Optional[float] = None  # %
    #: Chance of a thunderstorm in the hour (%): an ensemble's share of
    #: members with a thunderstorm code, or MOSMIX's own (wwT). None when no
    #: source says, which is most deterministic models.
    thunder_prob: Optional[float] = None  # %
    precipitation_24h: Optional[float] = None  # mm
    solar_radiation: Optional[float] = None  # W/m^2
    sunshine_minutes: Optional[float] = None  # min in the hour
    visibility: Optional[float] = None  # m
    weather_code: Optional[int] = None  # WMO ww
    source: str = "dwd"

    def to_dict(self) -> Dict[str, Any]:
        return _clean(asdict(self))


@dataclass
class Warning:
    """A DWD warning, normalised to something the frontend can render directly."""

    event: str  # DWD's German event name, e.g. "Starke Hitze"
    event_en: str  # English label so international attendees can scan it
    headline: str
    description: str
    instruction: str
    severity: str  # minor | moderate | severe | extreme
    level: int  # DWD raw level
    kind: str  # thunderstorm | wind | rain | snow | ice | heat | ...
    region: str
    #: True for a "Vorabinformation": DWD signalling possible severe weather
    #: before it is certain enough to warn on. Rendered hatched, not solid.
    advance: bool = False
    start: Optional[datetime] = None
    end: Optional[datetime] = None
    color: str = "#facc15"
    #: False for a warning that is official but harmless to someone in a suit
    #: (fog). Listed like any other, but it never sets the mascot to "danger".
    hazard: bool = True
    #: Who issued it, as the page must credit it, and when (2026-12-22: the
    #: warnings from outside Germany, app/worldwarn). Empty for DWD's.
    issuer: str = ""
    sent: Optional[datetime] = None
    #: The issuer's own page for it.
    web: str = ""
    #: "dwd" or "cap" or "nws".
    source: str = "dwd"
    #: The language the issuer wrote it in ("en-au", "es-ar"); "" for DWD's (German).
    language: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return _clean(asdict(self))


@dataclass
class FSIResult:
    score: float
    label: str
    color: str
    advice: str
    subscores: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    #: Set on a couple of specific scores; purely cosmetic.
    easter_egg: Optional[str] = None
    wetbulb: Optional[float] = None
    effective_wetbulb: Optional[float] = None
    dewpoint: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return _clean(asdict(self))
