"""The climate of an event's days: what the same days were like in past years.

ERA5 (Copernicus reanalysis, via Open-Meteo's archive) at the event's place,
every hour of a window around its dates, for every year from 1993 to the last
complete one. Fetched once per event and kept in the data directory: the past
does not change. One Open-Meteo call per year, a few kB each.

Why hours rather than daily means: the score is computed on hours (heat at
14:00 is not the daily mean's heat), and an outlook is only as good as the
days it is built from. Every past day is scored exactly as a forecast day is
(``fsi.compute`` over the event's own hours), with the visitor's suit.

The **base years** are the last ``longrange.climate_years`` (20) complete
years: the same 20 years ECMWF's extended range measures its anomalies
against, and recent enough that a warming climate does not drag "normal"
back into the 1990s. The years before (from 1993) are only there to put
SEAS5's anomalies, which are against 1993-2016, on the same footing.
"""

from __future__ import annotations

import gzip
import json
import logging
import time as clock
from array import array
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from zoneinfo import ZoneInfo

from app.weather import fsi
from app.config import settings
from app.longrange import sources
from app.models import WeatherPoint
from app.cons.profiles import SuitProfile

logger = logging.getLogger(__name__)

FIRST_YEAR = 1993
SEAS5_YEARS = (1993, 2016)
#: Extra days fetched beyond the scoring window, for the 24-hour rain sum.
PAD = 2
#: ERA5 drizzles: under this much in an hour is a dry hour, as everywhere
#: else on the site (the rain threshold the forecast uses).
DRY_BELOW_MM = 0.1


def same_day(day: date, year: int) -> date:
    """``day`` in another year; 29 February becomes the 28th."""
    try:
        return day.replace(year=year)
    except ValueError:
        return day.replace(year=year, day=28)


def in_year(day: date, anchor: date, year: int) -> date:
    """``day`` moved to the stored ``year`` of a window anchored at
    ``anchor``: by its distance from the anchor, so an event across New Year
    keeps its days in one stored year."""
    return same_day(anchor, year) + (day - anchor)


def last_year(today: Optional[date] = None) -> int:
    """The last year ERA5 has complete (it runs about five days behind)."""
    today = today or date.today()
    return today.year - 1 if today >= date(today.year, 1, 10) else today.year - 2


def base_years(today: Optional[date] = None) -> List[int]:
    end = last_year(today)
    return list(range(end - settings.longrange.climate_years + 1, end + 1))


@dataclass(frozen=True)
class Window:
    """Which days of each year a place's climate covers: from ``anchor``
    (month-day of the first date) minus ``before`` to plus ``after`` days."""

    latitude: float
    longitude: float
    tz: str
    anchor: date  # any year; only month and day count
    before: int
    after: int

    @classmethod
    def around(cls, latitude: float, longitude: float, tz: str, dates: List[date]) -> "Window":
        first, last = min(dates), max(dates)
        reach = settings.longrange.window_days + PAD
        return cls(round(latitude, 3), round(longitude, 3), tz, first, reach, (last - first).days + reach)

    def span(self, year: int) -> Tuple[date, date]:
        middle = same_day(self.anchor, year)
        return middle - timedelta(days=self.before), middle + timedelta(days=self.after)

    def covers(self, other: "Window") -> bool:
        if (self.latitude, self.longitude, self.tz) != (other.latitude, other.longitude, other.tz):
            return False
        lo, hi = self.span(2001)
        olo, ohi = other.span(2001)
        return lo <= olo and ohi <= hi

    @property
    def name(self) -> str:
        return f"{self.latitude:.3f},{self.longitude:.3f}_{self.anchor:%m-%d}-{self.before}+{self.after}"


def directory() -> Path:
    from app import store  # noqa: PLC0415 - next to the instance's store

    return store.path().parent / "longrange" / "climate"


def _file(window: Window) -> Path:
    return directory() / f"{window.name}.json.gz"


def find(window: Window) -> Optional[Path]:
    """A stored climate that covers ``window``, if there is one."""
    exact = _file(window)
    if exact.exists():
        return exact
    folder = directory()
    if not folder.is_dir():
        return None
    for path in folder.glob(f"{window.latitude:.3f},{window.longitude:.3f}_*.json.gz"):
        try:
            stored = _window_of(path, window)
        except ValueError:
            continue
        if stored.covers(window):
            return path
    return None


def _window_of(path: Path, like: Window) -> Window:
    stem = path.name[: -len(".json.gz")]
    _, rest = stem.split("_", 1)
    anchor, reach = rest[:5], rest[6:]
    before, after = reach.split("+")
    return Window(like.latitude, like.longitude, like.tz, date(2001, int(anchor[:2]), int(anchor[3:])), int(before), int(after))


def fetch(window: Window, say=logger.info, pause: float = 0.5) -> Path:
    """Download and keep a place's climate: one call per year."""
    years: Dict[str, Any] = {}
    for year in range(FIRST_YEAR, last_year() + 1):
        lo, hi = window.span(year)
        years[str(year)] = sources.era5_hours(window.latitude, window.longitude, lo, hi, window.tz)
        clock.sleep(pause)
    path = _file(window)
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {
        "latitude": window.latitude,
        "longitude": window.longitude,
        "timezone": window.tz,
        "anchor": window.anchor.isoformat()[5:],
        "fetched_at": datetime.utcnow().isoformat() + "Z",
        "source": "ERA5 (Copernicus Climate Change Service) via Open-Meteo",
        "years": years,
    }
    tmp = path.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as handle:
        json.dump(body, handle, separators=(",", ":"))
    tmp.replace(path)
    say(f"climate {window.name}: {len(years)} years")
    return path


_loaded: Dict[Path, Tuple[float, "Climate"]] = {}


def load(path: Path) -> "Climate":
    mtime = path.stat().st_mtime
    cached = _loaded.get(path)
    if cached and cached[0] == mtime:
        return cached[1]
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        climate = Climate(json.load(handle))
    _loaded[path] = (mtime, climate)
    return climate


NAN = float("nan")
#: Suits and warmings whose scores a place keeps: some 150 kB each.
SCORE_TABLES = 60
#: The hourly values a year keeps, a column each.
COLUMNS = ("t", "td", "rh", "rain", "rain24", "wind", "gust", "sw", "cloud", "code")
_HOUR = timedelta(hours=1)


def _on_the_hour(at: datetime) -> datetime:
    """The hour ``at`` lies in. Hours are stored on the hour, so counting on
    from an event's 11:30 met none of them (2026-12-27)."""
    return at.replace(minute=0, second=0, microsecond=0)


class _Year:
    """One year's stored hours: a column of plain numbers per value, and a
    row made only when it is asked for (2026-12-26). As a dict per hour the
    stored places took 17 MB each, and an instance keeps all of its places."""

    __slots__ = ("start", "count", "places", "columns")

    def __init__(self, columns: Dict[str, List[Any]]) -> None:
        # Local wall clock, as stored.
        times = [datetime.fromisoformat(stamp) for stamp in columns["time"]]
        self.start = times[0] if times else None
        self.count = len(times)
        #: Where each hour is, only for a year that does not run hour by hour
        #: (the clocks changed): otherwise it is counted from ``start``.
        self.places: Optional[Dict[datetime, int]] = None
        if any(at != self.start + n * _HOUR for n, at in enumerate(times)):
            self.places = {at: n for n, at in enumerate(times)}
        rain: List[float] = []
        rain24: List[float] = []
        for n, value in enumerate(columns["rain"][: self.count]):
            rain.append(0.0 if value is None or value < DRY_BELOW_MM else float(value))
            rain24.append(round(sum(rain[max(0, n - 23) :]), 2))
        code = [None if v is None else int(v) for v in columns["code"]]
        given = {**columns, "rain": rain, "rain24": rain24, "code": code}
        # A gap is NaN here and None again in the row.
        self.columns = [array("d", (NAN if v is None else v for v in given[name])) for name in COLUMNS]

    def find(self, at: datetime) -> Optional[int]:
        """The place of a wall-clock hour (naive), or None."""
        if self.places is not None:
            return self.places.get(at)
        if self.start is None:
            return None
        n, rest = divmod(at - self.start, _HOUR)
        return n if not rest and 0 <= n < self.count else None

    def row(self, year: int, n: int, at: datetime) -> Dict[str, Any]:
        out: Dict[str, Any] = {"at": at, "place": (year, n)}
        for name, column in zip(COLUMNS, self.columns):
            value = column[n]
            out[name] = value if value == value else None
        if out["code"] is not None:
            out["code"] = int(out["code"])
        return out


class Climate:
    """A place's stored hours, by year, ready to be scored."""

    def __init__(self, body: Dict[str, Any]) -> None:
        self.tz = ZoneInfo(body["timezone"])
        self.hours: Dict[int, _Year] = {int(year): _Year(columns) for year, columns in body["years"].items()}
        #: Suit and warming -> year -> a score per stored hour, NaN: not yet.
        self._scores: Dict[Tuple[str, float], Dict[int, array]] = {}

    @property
    def years(self) -> List[int]:
        return sorted(self.hours)

    def window_hours(self, year: int, start: datetime, end: datetime) -> List[Dict[str, Any]]:
        """The stored hours of ``year`` from ``start`` up to ``end`` (local),
        the hour ``start`` lies in included."""
        stored = self.hours.get(year)
        if stored is None:
            return []
        out, at = [], _on_the_hour(start)
        while at < end:
            n = stored.find(at.replace(tzinfo=None))
            if n is not None:
                out.append(stored.row(year, n, at))
            at += _HOUR
        return out

    def temperatures(self, year: int, start: datetime, end: datetime) -> List[float]:
        """The temperatures of ``window_hours``, without making the rows."""
        stored = self.hours.get(year)
        if stored is None:
            return []
        column, out = stored.columns[0], []
        at, end = _on_the_hour(start).replace(tzinfo=None), end.replace(tzinfo=None)
        while at < end:
            n = stored.find(at)
            if n is not None and column[n] == column[n]:
                out.append(column[n])
            at += _HOUR
        return out

    def score(self, row: Dict[str, Any], shift: float, profile: SuitProfile, key: str) -> float:
        """One past hour's index, ``shift`` K warmer (dew point with it)."""
        year, n = row["place"]
        table = self._scores.get((key, round(shift, 1)))
        if table is None:
            if len(self._scores) >= SCORE_TABLES:
                self._scores = {}
            table = self._scores.setdefault((key, round(shift, 1)), {})
        scores = table.get(year)
        if scores is None:
            scores = table.setdefault(year, array("d", [NAN]) * self.hours[year].count)
        found = scores[n]
        if found == found:
            return found
        point = WeatherPoint(
            time=row["at"],
            temperature=None if row["t"] is None else row["t"] + shift,
            dewpoint=None if row["td"] is None else row["td"] + shift,
            humidity=row["rh"],
            wind_speed=row["wind"],
            wind_gust=row["gust"],
            cloud_cover=row["cloud"],
            precipitation=row["rain"],
            precipitation_24h=row["rain24"],
            solar_radiation=row["sw"],
            weather_code=row["code"],
            source="era5",
        )
        if shift:
            point.humidity = None  # recomputed from the shifted pair
        value = fsi.compute(point, "en", profile).score
        scores[n] = value
        return value


@dataclass
class PastDay:
    """One past day as it would have scored."""

    year: int
    day: date
    score: float
    temp_max: Optional[float]
    rain_mm: float
    #: The lowest of the scored hours (the day's own hours, not the night).
    temp_min: Optional[float] = None
    #: The whole calendar day's high and low, night included.
    high: Optional[float] = None
    low: Optional[float] = None


def past_days(
    climate: Climate,
    anchor: date,
    target: date,
    clock_window: Tuple[float, float],
    years: Iterable[int],
    shift: float,
    profile: SuitProfile,
    profile_key: str,
) -> List[PastDay]:
    """Every day within ``window_days`` of ``target``'s date in each of
    ``years``, scored over the same hours of the day as the target
    (``clock_window``: hours after local midnight, the end may pass 24)."""
    reach = settings.longrange.window_days
    out = []
    for year in years:
        middle = in_year(target, anchor, year)
        for k in range(-reach, reach + 1):
            day = middle + timedelta(days=k)
            midnight = datetime(day.year, day.month, day.day, tzinfo=climate.tz)
            hours = climate.window_hours(
                year,
                midnight + timedelta(hours=clock_window[0]),
                midnight + timedelta(hours=clock_window[1]),
            )
            if len(hours) < max(1, (clock_window[1] - clock_window[0]) * 0.75):
                continue
            scores = [climate.score(h, shift, profile, profile_key) for h in hours]
            temps = [h["t"] + shift for h in hours if h["t"] is not None]
            whole = [t + shift for t in climate.temperatures(year, midnight, midnight + timedelta(hours=24))]
            whole = whole if len(whole) >= 20 else []
            out.append(
                PastDay(
                    year=year,
                    day=day,
                    score=round(sum(scores) / len(scores), 2),
                    temp_max=round(max(temps), 1) if temps else None,
                    rain_mm=round(sum(h["rain"] for h in hours), 1),
                    temp_min=round(min(temps), 1) if temps else None,
                    high=round(max(whole), 1) if whole else None,
                    low=round(min(whole), 1) if whole else None,
                )
            )
    return out


def rain_total(climate: Climate, year: int, anchor: date, first: date, last: date) -> Optional[float]:
    """mm over whole local days ``first`` to ``last`` (moved to ``year`` as
    in_year does), or None where they are not all stored."""
    first, last = in_year(first, anchor, year), in_year(last, anchor, year)
    start = datetime(first.year, first.month, first.day, tzinfo=climate.tz)
    end = datetime(last.year, last.month, last.day, tzinfo=climate.tz) + timedelta(days=1)
    hours = climate.window_hours(year, start, end)
    expected = int((end - start).total_seconds() // 3600)
    if len(hours) < expected * 0.9:
        return None
    return sum(h["rain"] for h in hours)


def mean_temperature(climate: Climate, years: Iterable[int], anchor: date, target: date) -> Optional[float]:
    """Mean temperature of the days within ``window_days`` of ``target``,
    over ``years``: to tell one set of base years from another."""
    reach = settings.longrange.window_days
    values = []
    for year in years:
        middle = in_year(target, anchor, year)
        start = datetime(middle.year, middle.month, middle.day, tzinfo=climate.tz) - timedelta(days=reach)
        values.extend(climate.temperatures(year, start, start + timedelta(days=2 * reach + 1)))
    return sum(values) / len(values) if values else None
