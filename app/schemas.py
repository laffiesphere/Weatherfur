"""Response models for the public v1 API.

These are a deliberate, stable contract -- not a mirror of the internal
``build_summary`` payload. Field names carry their unit (``temperature_c``,
``wind_speed_kmh``) so a consumer never has to guess, and the shapes stay put
even if the internals move. Anything reshaped here is safe to depend on; the
aggregate ``/api/summary`` is not.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import AwareDatetime, BaseModel, Field


#: Wind is measured in km/h and ``wind_speed_kmh`` is always present and always
#: km/h -- that is the contract and it does not move. ``?wind_unit=mph`` or
#: ``kn`` adds a second pair beside it, converted. The pair nobody asked for is
#: left out of the response entirely rather than sent as nulls: a forecast is a
#: hundred hours long, and empty keys on every one of them are pure freight.
MPH = "Only present with ?wind_unit=mph"
KNOTS = "Only present with ?wind_unit=kn"
#: v1 answers carry a notice to move to v2; v2 answers never do.
NOTICE = "Only in v1 answers: tells you to move your script to /api/v2. v2 answers have no such field."


class Meta(BaseModel):
    """Who and where the numbers describe, plus provenance."""

    event: Optional[str] = Field(description="The event asked for; null for coordinates (v2)", examples=["EF31"])
    location: str = Field(examples=["Hamburg"])
    latitude: float
    longitude: float
    timezone: str = Field(examples=["Europe/Berlin"])
    station_id: str = Field(description="DWD station used for observations and MOSMIX")
    generated_at: str = Field(description="ISO 8601, UTC")
    language: str = Field(examples=["en", "de"])
    attribution: str
    degraded: List[str] = Field(
        default_factory=list,
        description="Upstream sources that were unreachable for this response",
    )
    suit: str = Field(
        default="fullsuit",
        description="The suit profile the scores are for: a preset (none, partial, "
        "fullpartial, fullsuit) or the parts worn, comma-separated",
    )


class Suit(BaseModel):
    """A suit profile and what it is exposed to."""

    key: str = Field(description="none, partial, fullpartial, fullsuit or custom")
    token: str = Field(description="How to ask for this profile again in ?suit=")
    parts: List[str] = Field(description="Parts worn: head, body, handpaws, feetpaws, tail")
    suited: bool = Field(description="Wearing any part at all")
    exposure: Dict[str, float] = Field(
        description="0..1 per factor (heat, sun, rain, ground, gust); 1 everywhere is a full suit"
    )


class Band(BaseModel):
    """One step of the index scale."""

    min: float = Field(description="Lowest score in this band")
    key: str = Field(examples=["excellent", "good", "fair", "poor", "bad"])
    label: str = Field(description="Translated name")
    color: str = Field(examples=["#40ad3e"])


class SubScore(BaseModel):
    key: str = Field(examples=["thermal_humidity"])
    label: str
    score: float = Field(ge=0, le=10)
    weight: float = Field(ge=0, le=1)
    reason: str


class Weather(BaseModel):
    code: Optional[int] = Field(default=None, description="WMO ww significant weather code")
    text: Optional[str] = None
    icon: Optional[str] = None


class FsiNow(BaseModel):
    """The headline number. Small on purpose: made for bots and widgets."""

    score: float = Field(ge=0, le=10, examples=[6.9])
    band: str = Field(description="Translated band name", examples=["Okay"])
    band_key: str = Field(examples=["fair"])
    color: str
    advice: str
    easter_egg: Optional[str] = Field(default=None, description="Cosmetic only")
    wetbulb_c: Optional[float] = None
    effective_wetbulb_c: Optional[float] = Field(
        default=None, description="Wet-bulb plus the solar load a suit absorbs"
    )
    dewpoint_c: Optional[float] = None
    observed_at: Optional[str] = None
    subscores: List[SubScore] = Field(default_factory=list)
    meta: Meta
    notice: Optional[str] = Field(default=None, description=NOTICE)


class CurrentConditions(BaseModel):
    observed_at: str = Field(description="ISO 8601, station local time")
    temperature_c: Optional[float] = None
    dewpoint_c: Optional[float] = None
    humidity_percent: Optional[float] = None
    wind_speed_kmh: Optional[float] = None
    wind_gust_kmh: Optional[float] = None
    wind_speed_mph: Optional[float] = Field(default=None, description=MPH)
    wind_gust_mph: Optional[float] = Field(default=None, description=MPH)
    wind_speed_kn: Optional[float] = Field(default=None, description=KNOTS)
    wind_gust_kn: Optional[float] = Field(default=None, description=KNOTS)
    wind_direction_deg: Optional[float] = None
    wind_direction: Optional[str] = Field(default=None, examples=["NW"])
    beaufort: Optional[int] = None
    pressure_hpa: Optional[float] = None
    cloud_cover_percent: Optional[float] = None
    precipitation_mm: Optional[float] = Field(default=None, description="Last hour")
    visibility_m: Optional[float] = None
    weather: Weather
    source: Optional[str] = Field(
        default=None,
        description="v2 only. observed: measured by a station. forecast: the model's value for this hour "
        "(always so for coordinates)",
        examples=["forecast"],
    )
    meta: Meta
    notice: Optional[str] = Field(default=None, description=NOTICE)


class ForecastHour(BaseModel):
    time: str = Field(description="ISO 8601 with offset, local time")
    score: float = Field(ge=0, le=10)
    band: str
    color: str
    temperature_c: Optional[float] = None
    humidity_percent: Optional[float] = None
    wind_speed_kmh: Optional[float] = None
    wind_gust_kmh: Optional[float] = None
    wind_speed_mph: Optional[float] = Field(default=None, description=MPH)
    wind_gust_mph: Optional[float] = Field(default=None, description=MPH)
    wind_speed_kn: Optional[float] = Field(default=None, description=KNOTS)
    wind_gust_kn: Optional[float] = Field(default=None, description=KNOTS)
    precipitation_mm: Optional[float] = None
    precipitation_probability: Optional[float] = None
    thunder_probability: Optional[float] = Field(
        default=None,
        description="Chance of a thunderstorm in %: an ensemble's share of members with "
        "a thunderstorm, or MOSMIX's own. Null where no source says, which is most models",
    )
    weather: Weather


class Forecast(BaseModel):
    hours: List[ForecastHour]
    issued_at: Optional[str] = Field(default=None, description="MOSMIX run time")
    meta: Meta
    notice: Optional[str] = Field(default=None, description=NOTICE)


class Window(BaseModel):
    """A run of consecutive hours worth planning around, or avoiding."""

    start: str
    end: str
    hours: int
    score: float = Field(description="Best score in a good window, worst in a bad one")


class DailyEntry(BaseModel):
    date: str = Field(examples=["2026-09-04"])
    weekday: str
    partial: bool = Field(description="True when the horizon only covers part of the day")
    hour_count: int
    temperature_max_c: Optional[float] = None
    temperature_min_c: Optional[float] = None
    precipitation_mm: Optional[float] = None
    precipitation_probability: Optional[float] = None
    thunder_probability: Optional[float] = Field(
        default=None,
        description="Highest chance of a thunderstorm in any hour of the day, in %: an ensemble's share of members with "
        "a thunderstorm, or MOSMIX's own. Null where no source says, which is most models",
    )
    wind_speed_kmh: Optional[float] = None
    wind_gust_kmh: Optional[float] = None
    wind_speed_mph: Optional[float] = Field(default=None, description=MPH)
    wind_gust_mph: Optional[float] = Field(default=None, description=MPH)
    wind_speed_kn: Optional[float] = Field(default=None, description=KNOTS)
    wind_gust_kn: Optional[float] = Field(default=None, description=KNOTS)
    wind_direction_deg: Optional[float] = Field(
        default=None, description="Speed-weighted vector mean over the day"
    )
    wind_direction: Optional[str] = Field(default=None, examples=["NW"])
    humidity_percent: Optional[float] = None
    sunshine_hours: Optional[float] = None
    weather: Weather
    fsi_max: Optional[float] = Field(default=None, description="Best score of the hours 07:00 to 22:00 local time (today: those still to come)")
    fsi_min: Optional[float] = Field(default=None, description="Worst score of the hours 07:00 to 22:00 local time (today: those still to come)")
    fsi_avg: Optional[float] = Field(default=None, description="Mean score of the hours 07:00 to 22:00 local time (today: those still to come)")
    best_hour: Optional[str] = Field(default=None, examples=["07:00"])
    worst_hour: Optional[str] = Field(default=None, examples=["14:00"])
    best_window: Optional[Window] = Field(
        default=None, description="The stretch of hours the day's best hour sits in"
    )
    worst_window: Optional[Window] = Field(
        default=None, description="The stretch of hours the day's worst hour sits in"
    )
    good_windows: List[Window] = Field(
        default_factory=list,
        description="Stretches of daytime hours still ahead that score Good or better. "
        "Absolute, unlike best_window: empty on a day with no good hours",
    )
    avoid_windows: List[Window] = Field(
        default_factory=list,
        description="Stretches of daytime hours still ahead that score Poor or worse",
    )


class Daily(BaseModel):
    days: List[DailyEntry]
    meta: Meta
    notice: Optional[str] = Field(default=None, description=NOTICE)


class WarningItem(BaseModel):
    event: str = Field(description="The issuer's own name for it (DWD: German)")
    label: str = Field(description="Translated heading, e.g. 'Heat warning (moderate)'")
    kind: str = Field(examples=["heat", "thunderstorm", "wind", "rain"])
    severity: str = Field(examples=["minor", "moderate", "severe", "extreme"])
    advance: bool = Field(
        description="True for a Vorabinformation: possible severe weather, not yet certain"
    )
    level: int = Field(description="DWD's raw level; elsewhere 1 (minor) to 4 (extreme)")
    hazard: bool = Field(
        default=True,
        description="False for a warning that is official but no danger to someone in "
        "a fursuit: fog. Show it, but do not raise an alarm for it",
    )
    color: str
    region: str
    start: Optional[str] = None
    end: Optional[str] = None
    headline: str = Field(description="Official wording, in `language`")
    description: str = Field(description="Official wording, in `language`")
    instruction: str = Field(description="Official wording, in `language`")
    issuer: str = Field(description="The service that issued it: name it wherever you show the warning")
    sent: Optional[str] = Field(default=None, description="When it was issued; not known for DWD's")
    web: Optional[str] = Field(default=None, description="The issuer's own page for it")
    language: str = Field(description="Language of the official wording", examples=["de", "en-gb"])


class WarningsVia(BaseModel):
    name: str
    url: str
    note: str = Field(description="To be shown word for word with the warnings")


class Warnings(BaseModel):
    warnings: List[WarningItem]
    count: int
    checked: bool = Field(
        description="Whether the place's official warnings could be looked at. False: an empty list "
        "says nothing, and listed warnings may be out of date: point to `source_url`"
    )
    source: Optional[str] = Field(default=None, description="The place's official weather service")
    source_url: Optional[str] = None
    via: Optional[WarningsVia] = Field(default=None, description="Who passed them on (EUMETNET's MeteoAlarm)")
    meta: Meta
    notice: Optional[str] = Field(default=None, description=NOTICE)


class FurcasterWarning(BaseModel):
    id: str = Field(description="Stays the same when the warning is changed")
    updated: AwareDatetime = Field(description="Moves with every change: notify again when it does")
    level: str = Field(description="Traffic light: green, yellow or red", examples=["yellow"])
    level_label: str = Field(examples=["Take care"])
    color: str
    kind: str = Field(examples=["thunderstorm", "heat", "gusts"])
    kind_label: str = Field(examples=["Thunderstorm"])
    title: str = Field(description="As the furcaster wrote it, in their language")
    text: str = Field(description="What to do, in their words. Plain text, may be empty")
    start: AwareDatetime
    end: AwareDatetime
    active: bool = Field(description="False for a pre-warning: it has not begun yet, at most 6 hours ahead")
    author: str
    test: bool = Field(
        default=False,
        description="A test a furcaster sent from the desk to check that notifications arrive. "
        "Nothing has happened: show it as a test, or not at all. Gone within minutes",
    )


class WarnedEvent(BaseModel):
    slug: str
    name: str
    page: str = Field(description="The event's page, to link a notification to")
    city: str
    country: str
    latitude: float
    longitude: float
    timezone: str


class FurcasterWarnings(BaseModel):
    event: WarnedEvent
    warnings: List[FurcasterWarning] = Field(
        description="What stands now or is still to come. One that is gone from here is over or withdrawn"
    )
    count: int


class Scale(BaseModel):
    """The index scale, so a client can colour its own charts consistently."""

    bands: List[Band]
    suitable_from: float = Field(description="At or above this an hour counts as suitable")
    meta: Meta
    notice: Optional[str] = Field(default=None, description=NOTICE)


class Overview(BaseModel):
    """Everything at once, in the v1 shapes: one call for a full dashboard."""

    fsi: Optional[FsiNow] = None
    current: Optional[CurrentConditions] = None
    forecast: Forecast
    daily: Daily
    warnings: Warnings
    best_window: Optional[Window] = None
    worst_window: Optional[Window] = None
    good_windows: List[Window] = Field(
        default_factory=list, description="Next 24 hours: stretches scoring Good or better"
    )
    avoid_windows: List[Window] = Field(
        default_factory=list, description="Next 24 hours: stretches scoring Poor or worse"
    )
    scale: Scale
    meta: Meta
    notice: Optional[str] = Field(default=None, description=NOTICE)


# --------------------------------------------------------- forecast for a place


class PointStation(BaseModel):
    id: str = Field(examples=["10147"], description="DWD MOSMIX station id")
    name: str = Field(examples=["HAMBURG-FU."])
    latitude: float
    longitude: float
    elevation: Optional[float] = Field(default=None, description="Metres")
    distance_km: Optional[float] = Field(
        default=None, description="From the point you asked about; null for the venue"
    )


class PointWindow(BaseModel):
    ranged: bool = Field(description="False: the next 24 hours from now. True: your start/end")
    start: str = Field(description="Your range, ISO 8601 local, floored to the hour")
    end: str = Field(description="Exclusive, ceiled to the hour")
    from_: str = Field(alias="from", description="start minus the margin")
    to: str = Field(description="end plus the margin")
    margin_hours: int = Field(description="Hours either side of the range, for travelling")

    model_config = {"populate_by_name": True}


class PointHour(BaseModel):
    time: str = Field(description="ISO 8601 with offset, local time")
    in_range: bool = Field(description="Inside start/end rather than in the margin")
    score: Optional[float] = Field(
        default=None, ge=0, le=10, description="Null where the forecast does not reach"
    )
    band: Optional[str] = None
    band_key: Optional[str] = None
    color: Optional[str] = None
    temperature_c: Optional[float] = None
    precipitation_probability: Optional[float] = None
    precipitation_mm: Optional[float] = None
    thunder_probability: Optional[float] = Field(
        default=None,
        description="Chance of a thunderstorm in %: an ensemble's share of members with "
        "a thunderstorm, or MOSMIX's own. Null where no source says, which is most models",
    )
    wind_speed_kmh: Optional[float] = None
    wind_gust_kmh: Optional[float] = None
    weather: Optional[Weather] = None


class PointNow(BaseModel):
    time: Optional[str] = None
    source: str = Field(description="observed (the venue's station) or forecast")
    score: float = Field(ge=0, le=10)
    band: str
    band_key: str
    color: str
    advice: str
    temperature_c: Optional[float] = None
    weather: Optional[Weather] = None


class PointSummary(BaseModel):
    """The hours inside your range only; the margins are context."""

    score_avg: float
    band: str = Field(description="Band of the average")
    band_key: str
    color: str
    advice: str
    score_min: float
    score_min_at: str
    score_max: float
    score_max_at: str
    temperature_max_c: Optional[float] = None
    temperature_min_c: Optional[float] = None
    precipitation_probability_max: Optional[float] = None
    good_windows: List[Window] = Field(default_factory=list)
    hours_covered: int = Field(description="Hours of the range the forecast reaches")
    hours_total: int


class PointWarning(BaseModel):
    label: Optional[str] = None
    kind: Optional[str] = None
    severity: Optional[str] = None
    hazard: bool
    advance: bool
    color: Optional[str] = None
    start: Optional[str] = None
    end: Optional[str] = None


class PointForecast(BaseModel):
    """The forecast for a place and a stretch of time, as the embed shows it."""

    mode: str = Field(description="venue (no coordinates given), event (an event's slug given) or point")
    place: str
    station: Optional[PointStation] = Field(
        default=None,
        description="The nearest DWD MOSMIX station, if one is within 60 km; null elsewhere",
    )
    models: List[str] = Field(
        default_factory=list,
        description="The forecast models the hours came from, in order (the instance's chain at this place)",
    )
    window: PointWindow
    status: str = Field(
        description="live (no range), complete, partial (the forecast reaches part of "
        "the range), pending (not yet within reach) or past"
    )
    available_from: Optional[str] = Field(
        default=None,
        description="With status pending: roughly when the first hour comes into the forecast",
    )
    now: Optional[PointNow] = None
    summary: Optional[PointSummary] = None
    hours: List[PointHour]
    warnings: List[PointWarning] = Field(
        default_factory=list,
        description="The venue's DWD warnings over the window, only for points near the venue",
    )
    issued_at: Optional[str] = Field(default=None, description="Run time of the first model in the chain")
    generated_at: str
    timezone: str
    language: str
    degraded: List[str] = Field(default_factory=list)
    attribution: str
    profile: Optional[Suit] = Field(default=None, description="The suit profile scored for")
    notice: Optional[str] = Field(default=None, description=NOTICE)


class ApiEvent(BaseModel):
    """One event of this instance, as /api/v2/events lists it."""

    slug: str = Field(description="Use it as ?event= at the other v2 addresses", examples=["ef31"])
    name: str
    short_name: str
    start: str = Field(description="ISO 8601, in the event's own time zone")
    end: str
    dates: List[str] = Field(description="First and last day, YYYY-MM-DD")
    timezone: str = Field(examples=["Europe/Berlin"])
    city: str
    country: str = Field(description="ISO 3166-1 alpha-2")
    latitude: float
    longitude: float
    url: str = Field(description="The event's page on this instance")


class ApiEvents(BaseModel):
    events: List[ApiEvent]
    count: int


class Problem(BaseModel):
    detail: str


class RateLimited(BaseModel):
    detail: str
    retry_after_seconds: int


class SiteLoad(BaseModel):
    """How busy the machine serving this site is."""

    enabled: bool = Field(description="False means nothing is counted and the numbers are meaningless")
    visitors: int = Field(description="Distinct client addresses seen inside the window")
    level: str = Field(
        description="normal, busy or crowded: what the site shows a notice for",
        examples=["normal"],
    )
    in_flight_requests: int = Field(description="Requests being served at this instant")
    window_seconds: int = Field(description="How long since their last request someone still counts")
    busy_at: int
    crowded_at: int
    peak_visitors: int = Field(description="Highest count since the process started")


class Health(BaseModel):
    status: str
    event: str
    location: str
    station: str
    cache_age_seconds: Dict[str, Optional[int]]


# ------------------------------------------------------- your own measurements

SENSOR_ID_PATTERN = r"^[A-Za-z0-9_-]{1,40}$"


class MeasurementIn(BaseModel):
    """One reading from a sensor of your own. Only the temperature is required."""

    sensor_id: str = Field(
        "venue", pattern=SENSOR_ID_PATTERN, description="Your name for the sensor",
        examples=["cch-entrance"],
    )
    label: Optional[str] = Field(
        default=None, max_length=60, description="Where it is, as the page should say it",
        examples=["CCH main entrance"],
    )
    temperature_c: float = Field(ge=-50, le=60)
    humidity_percent: Optional[float] = Field(default=None, ge=0, le=100)
    pressure_hpa: Optional[float] = Field(default=None, ge=800, le=1100)
    wind_speed_kmh: Optional[float] = Field(default=None, ge=0, le=250)
    time: Optional[AwareDatetime] = Field(
        default=None,
        description="When it was measured, ISO 8601 with an offset. Omit to use the time it arrives",
    )


class Measurement(BaseModel):
    sensor_id: str
    label: Optional[str] = None
    temperature_c: float
    humidity_percent: Optional[float] = None
    pressure_hpa: Optional[float] = None
    wind_speed_kmh: Optional[float] = None
    time: str = Field(description="When it was measured, ISO 8601 in the venue's timezone")
    received_at: str
    age_seconds: int
    fresh: bool = Field(description="Young enough to be shown as the current reading")


class Measurements(BaseModel):
    readings: List[Measurement]
    count: int
