"""The event's days then, now and soon, scored. Method: ``app/climate``."""

from __future__ import annotations

import bisect
import logging
import math
import threading
import time as clock
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from statistics import median
from typing import Any, Dict, List, Optional, Tuple

from app.weather import fsi
from app.climate import data
from app.config import settings
from app.longrange import climate as clim
from app.longrange.outlook import _stats
from app.models import WeatherPoint
from app.cons.profiles import SuitProfile

logger = logging.getLogger(__name__)

#: Where the daytime temperature change is read off the models' quantiles.
#: Beyond the outer ones it is held, not extrapolated: 15-20 years of a
#: month are too few for the tails.
QUANTILES = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
#: Clausius-Clapeyron: per degree of warming, this much more water in
#: saturated air, and about this much more rain in a heavy hour.
CC_RATE = 0.07
#: A rain factor never beyond these.
RAIN_FACTOR_RANGE = (0.85, 1.5)
#: The coolest hour of the day and twelve hours later the warmest, where
#: the minimum's and the maximum's change apply in full.
COOLEST_HOUR = 5
#: Thresholds for the plain facts. Summer day / hot day / frost day are
#: the DWD's (and the WMO's ETCCDI) definitions; muggy is the DWD's
#: "schwül" (dew point 16 degrees); a heavy rain day is ETCCDI's R10mm.
SUMMER_DAY, HOT_DAY, FROST_NIGHT = 25.0, 30.0, 0.0
MUGGY_DEWPOINT = 16.0
WET_DAY_MM, HEAVY_DAY_MM = 1.0, 10.0

CACHE_SECONDS = 6 * 3600
_cache: Dict[tuple, Tuple[float, Dict[str, Any]]] = {}
_lock = threading.Lock()


# ---------------------------------------------------------------- the models


@dataclass
class Change:
    """One way from the base years to another period: what the scoring
    moves every past hour by."""

    tmax_q: List[float]  # the daily maximum's change at QUANTILES
    tmin: float  # the daily minimum's mean change
    td: float  # the dew point's mean change
    tmean: float  # the mean of the maximum's and minimum's mean change
    wet_days: Optional[float] = None  # relative change in days >= 1 mm
    wet_intensity: Optional[float] = None  # relative change in rain per wet day
    name: str = ""

    @property
    def rain_factor(self) -> float:
        lo, hi = RAIN_FACTOR_RANGE
        return min(hi, max(lo, 1.0 + CC_RATE * self.tmean))

    def tmax_at(self, rank: float) -> float:
        """The daily maximum's change for a day at ``rank`` (0-1) of the
        base years' days."""
        if rank <= QUANTILES[0]:
            return self.tmax_q[0]
        if rank >= QUANTILES[-1]:
            return self.tmax_q[-1]
        n = bisect.bisect_right(QUANTILES, rank) - 1
        f = (rank - QUANTILES[n]) / (QUANTILES[n + 1] - QUANTILES[n])
        return self.tmax_q[n] + f * (self.tmax_q[n + 1] - self.tmax_q[n])


def _quantile(values: List[float], q: float) -> float:
    ordered = sorted(values)
    at = q * (len(ordered) - 1)
    lo = int(math.floor(at))
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (at - lo) * (ordered[hi] - ordered[lo])


def _mean(values: List[float]) -> Optional[float]:
    return sum(values) / len(values) if values else None


def _model_pool(body: Dict[str, Any], model: str, years: List[int], days: List[date], anchor: date) -> Dict[str, List[float]]:
    """A model's values on ``days`` (moved into each of ``years``)."""
    out: Dict[str, List[float]] = {"tmax": [], "tmin": [], "td": [], "rain": []}
    for year in years:
        block = (body.get("years") or {}).get(str(year))
        if not block:
            continue
        index = {stamp: n for n, stamp in enumerate(block["time"])}
        columns = block.get(model) or {}
        for day in days:
            n = index.get(clim.in_year(day, anchor, year).isoformat())
            if n is None:
                continue
            for key in out:
                column = columns.get(key) or []
                value = column[n] if n < len(column) else None
                if value is not None:
                    out[key].append(float(value))
    return out


def model_change(body: Dict[str, Any], model: str, base: List[int], other: List[int], days: List[date], anchor: date) -> Optional[Change]:
    a = _model_pool(body, model, base, days, anchor)
    b = _model_pool(body, model, other, days, anchor)
    if min(len(a["tmax"]), len(b["tmax"]), len(a["tmin"]), len(b["tmin"])) < 60:
        return None
    tmax_q = [_quantile(b["tmax"], q) - _quantile(a["tmax"], q) for q in QUANTILES]
    tmin = _mean(b["tmin"]) - _mean(a["tmin"])
    tmax = _mean(b["tmax"]) - _mean(a["tmax"])
    td = (_mean(b["td"]) - _mean(a["td"])) if a["td"] and b["td"] else tmin
    wet_a = [r for r in a["rain"] if r >= WET_DAY_MM]
    wet_b = [r for r in b["rain"] if r >= WET_DAY_MM]
    wet_days = intensity = None
    if a["rain"] and b["rain"] and wet_a and wet_b:
        wet_days = (len(wet_b) / len(b["rain"])) / (len(wet_a) / len(a["rain"])) - 1
        intensity = _mean(wet_b) / _mean(wet_a) - 1
    return Change(tmax_q, tmin, td, (tmax + tmin) / 2, wet_days, intensity, model)


def ensemble(changes: List[Change]) -> Dict[str, Change]:
    """The models' median change, part by part, and the coolest and the
    warmest model as they are."""
    centre = Change(
        tmax_q=[median(c.tmax_q[n] for c in changes) for n in range(len(QUANTILES))],
        tmin=median(c.tmin for c in changes),
        td=median(c.td for c in changes),
        tmean=median(c.tmean for c in changes),
        wet_days=_median_or_none([c.wet_days for c in changes]),
        wet_intensity=_median_or_none([c.wet_intensity for c in changes]),
        name="median",
    )
    ordered = sorted(changes, key=lambda c: c.tmean)
    return {"centre": centre, "low": ordered[0], "high": ordered[-1]}


def _median_or_none(values: List[Optional[float]]) -> Optional[float]:
    values = [v for v in values if v is not None]
    return median(values) if values else None


# ---------------------------------------------------------------- the hours


@dataclass
class Day:
    """One past day of the pool, scored over the event's hours."""

    year: int
    day: date
    score: float
    temp_max: Optional[float]
    temp_min: Optional[float]
    rain_mm: float
    rain_max_hour: float
    td_max: Optional[float]
    humidity_gkg: Optional[float]
    extra: Dict[str, Any] = field(default_factory=dict)


def specific_humidity(dewpoint: float, pressure_hpa: float = 1013.25) -> float:
    """g of water per kg of air at a dew point (Magnus)."""
    e = 6.112 * math.exp(17.62 * dewpoint / (243.12 + dewpoint))
    return 622.0 * e / (pressure_hpa - 0.378 * e)


def _point(row: Dict[str, Any], dt: float, dtd: float, rain_factor: float) -> WeatherPoint:
    t = None if row["t"] is None else row["t"] + dt
    td = None if row["td"] is None else row["td"] + dtd
    if t is not None and td is not None and td > t:
        td = t
    rain = row["rain"] * rain_factor if row["rain"] else row["rain"]
    moved = bool(dt or dtd)
    return WeatherPoint(
        time=row["at"],
        temperature=t,
        dewpoint=td,
        humidity=None if moved else row["rh"],
        wind_speed=row["wind"],
        wind_gust=row["gust"],
        cloud_cover=row["cloud"],
        precipitation=rain,
        precipitation_24h=None if row["rain24"] is None else row["rain24"] * rain_factor,
        solar_radiation=row["sw"],
        weather_code=row["code"],
        source="era5",
    )


def _diurnal(hour: int) -> float:
    """0 at the coolest hour, 1 twelve hours later, smooth between."""
    return (1 - math.cos(2 * math.pi * (hour - COOLEST_HOUR) / 24)) / 2


def score_days(
    climate: clim.Climate,
    years: List[int],
    days: List[date],
    anchor: date,
    clock_window: Tuple[float, float],
    profile: SuitProfile,
    change: Optional[Change] = None,
    ranks: Optional[List[float]] = None,
) -> List[Day]:
    """Every day of ``days`` in each of ``years``, as it was or, with a
    ``change``, as it would be: hours moved, then scored."""
    out: List[Day] = []
    for year in years:
        if year not in climate.hours:
            continue
        for day in days:
            moved = clim.in_year(day, anchor, year)
            midnight = datetime(moved.year, moved.month, moved.day, tzinfo=climate.tz)
            whole = climate.window_hours(year, midnight, midnight + timedelta(hours=24))
            if len(whole) < 18:
                continue
            temps = [h["t"] for h in whole if h["t"] is not None]
            if not temps:
                continue
            dtmax = dtmin = dtd = 0.0
            factor = 1.0
            if change is not None:
                rank = bisect.bisect_left(ranks or [], max(temps)) / max(1, len(ranks or []))
                dtmax, dtmin, dtd, factor = change.tmax_at(rank), change.tmin, change.td, change.rain_factor

            def shift(row: Dict[str, Any]) -> float:
                return dtmin + (dtmax - dtmin) * _diurnal(row["at"].hour)

            scored = climate.window_hours(
                year,
                midnight + timedelta(hours=clock_window[0]),
                midnight + timedelta(hours=clock_window[1]),
            )
            if len(scored) < max(1, (clock_window[1] - clock_window[0]) * 0.75):
                continue
            scores = [fsi.compute(_point(h, shift(h), dtd, factor), "en", profile).score for h in scored]
            t_all = [h["t"] + shift(h) for h in whole if h["t"] is not None]
            td_all = [h["td"] + dtd for h in whole if h["td"] is not None]
            rains = [(h["rain"] or 0.0) * factor for h in whole]
            out.append(
                Day(
                    year=year,
                    day=moved,
                    score=round(sum(scores) / len(scores), 2),
                    temp_max=round(max(t_all), 1),
                    temp_min=round(min(t_all), 1),
                    rain_mm=round(sum(rains), 1),
                    rain_max_hour=round(max(rains), 1),
                    td_max=round(max(td_all), 1) if td_all else None,
                    humidity_gkg=round(_mean([specific_humidity(v) for v in td_all]), 2) if td_all else None,
                )
            )
    return out


def daily_maxima(climate: clim.Climate, years: List[int], days: List[date], anchor: date) -> List[float]:
    """The base years' daily maxima, sorted: what a day's rank is read in."""
    out = []
    for year in years:
        for day in days:
            moved = clim.in_year(day, anchor, year)
            midnight = datetime(moved.year, moved.month, moved.day, tzinfo=climate.tz)
            temps = [h["t"] for h in climate.window_hours(year, midnight, midnight + timedelta(hours=24)) if h["t"] is not None]
            if temps:
                out.append(max(temps))
    return sorted(out)


def facts(pool: List[Day]) -> Dict[str, Any]:
    """The plain numbers beside the index, suit or no suit."""
    if not pool:
        return {}
    n = len(pool)

    def share(test) -> float:
        return round(sum(1 for d in pool if test(d)) / n, 3)

    by_year: Dict[int, float] = {}
    for d in pool:
        by_year[d.year] = max(by_year.get(d.year, 0.0), d.rain_max_hour)
    return {
        "days": n,
        "tmax_mean": round(_mean([d.temp_max for d in pool if d.temp_max is not None]) or 0, 1),
        "tmin_mean": round(_mean([d.temp_min for d in pool if d.temp_min is not None]) or 0, 1),
        "summer_days": share(lambda d: d.temp_max is not None and d.temp_max >= SUMMER_DAY),
        "hot_days": share(lambda d: d.temp_max is not None and d.temp_max >= HOT_DAY),
        "frost_days": share(lambda d: d.temp_min is not None and d.temp_min < FROST_NIGHT),
        "muggy_days": share(lambda d: d.td_max is not None and d.td_max >= MUGGY_DEWPOINT),
        "humidity_gkg": round(_mean([d.humidity_gkg for d in pool if d.humidity_gkg is not None]) or 0, 2),
        "wet_days": share(lambda d: d.rain_mm >= WET_DAY_MM),
        "heavy_rain_days": share(lambda d: d.rain_mm >= HEAVY_DAY_MM),
        "wettest_hour": round(median(by_year.values()), 1) if by_year else None,
    }


def _summary(pool: List[Day], lang: str, profile: SuitProfile) -> Dict[str, Any]:
    stats = _stats([(d, 1.0) for d in pool], lang, profile)
    stats.pop("temp_max", None)
    stats.pop("p_wet_day", None)
    return stats


# ---------------------------------------------------------------- the answer


def _clock_window(event: Any) -> Tuple[float, float]:
    """The hours of a typical event day that count, after local midnight."""
    own = [d for d in event.days() if d["role"] == "day"] or event.days()
    middle = own[len(own) // 2]["date"]
    lo, hi = event.core_hours(middle)
    tz = event.tz
    lo, hi = lo.astimezone(tz), hi.astimezone(tz)
    midnight = datetime(lo.year, lo.month, lo.day, tzinfo=tz)
    return (lo - midnight).total_seconds() / 3600, (hi - midnight).total_seconds() / 3600


def _pool_days(event: Any) -> List[date]:
    """The event's days and ``window_days`` either side: one season, pooled.
    Nothing on the scale of one day is climate."""
    dates = [d["date"] for d in event.days()]
    reach = settings.longrange.window_days
    first, last = min(dates) - timedelta(days=reach), max(dates) + timedelta(days=reach)
    return [first + timedelta(days=n) for n in range((last - first).days + 1)]


def _profile_key(profile: SuitProfile) -> str:
    return ",".join(sorted(getattr(profile, "parts", []) or [])) or "none"


def _pools(event: Any, profile: SuitProfile, today: Optional[date] = None) -> Optional[Dict[str, Any]]:
    """The scored days of every period and every model: the expensive part,
    the same in every language, so it is kept per event and suit."""
    window = data.window_of(event)
    key = (event.slug, _profile_key(profile), data.stamp(window), today, tuple(data.model_years(today)))
    with _lock:
        hit = _cache.get(key)
        if hit and clock.time() - hit[0] < CACHE_SECONDS:
            return hit[1]
    now_climate = data.era5_now(window)
    body = data.models(window)
    if now_climate is None or body is None:
        return None
    then_climate = data.era5_then(window)
    anchor = window.anchor
    days = _pool_days(event)
    clock_window = _clock_window(event)
    base = [y for y in clim.base_years(today) if y in now_climate.hours]
    then, future = data.then_years(), data.future_years()
    changes = [c for c in (model_change(body, m, base, future, days, anchor) for m in body["models"]) if c]
    if not changes:
        return None
    pasts = [c for c in (model_change(body, m, then, base, days, anchor) for m in body["models"]) if c]
    ranks = daily_maxima(now_climate, base, days, anchor)
    out = {
        "days": days,
        "clock": clock_window,
        "base": base,
        "then": then,
        "future": future,
        "changes": changes,
        "pasts": pasts,
        "now": score_days(now_climate, base, days, anchor, clock_window, profile),
        "then_pool": score_days(then_climate, then, days, anchor, clock_window, profile) if then_climate else [],
        "models": {c.name: score_days(now_climate, base, days, anchor, clock_window, profile, c, ranks) for c in changes},
        "stripes": stripes(then_climate, now_climate, days, anchor),
        "ranks": ranks,
    }
    with _lock:
        if len(_cache) > 128:
            _cache.clear()
        _cache[key] = (clock.time(), out)
    return out


def compute(event: Any, profile: SuitProfile, lang: str = "en", today: Optional[date] = None) -> Optional[Dict[str, Any]]:
    """The event's climate: None until its data is all stored.

    "Soon" is the models pooled: every model's days together, one
    distribution, as a multi-model ensemble is read. Its range is the
    spread of the models one by one."""
    pools = _pools(event, profile, today)
    if pools is None:
        return None
    base, then, future = pools["base"], pools["then"], pools["future"]
    changes, pasts = pools["changes"], pools["pasts"]
    periods: List[Dict[str, Any]] = []
    if pools["then_pool"]:
        periods.append({"key": "then", "years": [then[0], then[-1]], "source": "era5", **_period(pools["then_pool"], lang, profile)})
    periods.append({"key": "now", "years": [base[0], base[-1]], "source": "era5", **_period(pools["now"], lang, profile)})
    pooled = [d for pool in pools["models"].values() for d in pool]
    each = {name: _period(pool, lang, profile) for name, pool in pools["models"].items()}
    medians = sorted(p["stats"]["median"] for p in each.values() if p["stats"]["median"] is not None)
    fact_range: Dict[str, List[float]] = {}
    for p in each.values():
        for name, value in p["facts"].items():
            if isinstance(value, (int, float)) and name != "days":
                lo_hi = fact_range.setdefault(name, [value, value])
                lo_hi[0], lo_hi[1] = min(lo_hi[0], value), max(lo_hi[1], value)
    soon = _period(pooled, lang, profile)
    soon["facts"]["days"] = len(pools["now"])
    periods.append(
        {
            "key": "soon",
            "years": [future[0], future[-1]],
            "source": "models",
            **soon,
            "range": {"median": [medians[0], medians[-1]] if medians else None, "facts": fact_range},
            "by_model": {name: p["stats"]["median"] for name, p in each.items()},
        }
    )
    spread = ensemble(changes)
    centre = spread["centre"]

    def mean_t(facts: Dict[str, Any]) -> float:
        return (facts["tmax_mean"] + facts["tmin_mean"]) / 2

    # The warming as the table shows it: of the scored hours themselves.
    now_t = mean_t(_period(pools["now"], lang, profile)["facts"])
    warming = mean_t(soon["facts"]) - now_t
    by_model_k = sorted(mean_t(p["facts"]) - now_t for p in each.values())
    agree_drier = sum(1 for c in changes if c.wet_days is not None and c.wet_days < 0)
    days = pools["days"]
    return {
        "event": {
            "slug": event.slug,
            "name": event.name,
            "short_name": event.short_name,
            "tier": event.tier,
            "city": event.city or event.location_name,
            "country": event.country,
            "latitude": event.latitude,
            "longitude": event.longitude,
            "start": event.start.astimezone(event.tz).isoformat(),
            "end": event.end.astimezone(event.tz).isoformat(),
            "sample": bool(getattr(event, "sample", False)),
            "tbc": bool(getattr(event, "tbc", False)),
            "href": f"/e/{event.slug}",
        },
        "season": {"from": days[0].isoformat(), "to": days[-1].isoformat(), "hours": list(pools["clock"])},
        "periods": periods,
        "change": {
            "warming_k": round(warming, 1),
            "warming_range_k": [round(by_model_k[0], 1), round(by_model_k[-1], 1)],
            "hot_day_k": round(centre.tmax_q[-1], 1),
            "cool_day_k": round(centre.tmax_q[0], 1),
            "night_k": round(centre.tmin, 1),
            "dewpoint_k": round(centre.td, 1),
            "rain_factor": round(centre.rain_factor, 3),
            "wet_days": None if centre.wet_days is None else round(centre.wet_days, 3),
            "wet_days_drier_models": agree_drier,
            "wet_intensity": None if centre.wet_intensity is None else round(centre.wet_intensity, 3),
            "models": len(changes),
        },
        "check": _check(pools["then_pool"], pools["now"], pasts),
        "stripes": {**pools["stripes"], "soon": round(mean_t(soon["facts"]), 2), "soon_years": [future[0], future[-1]]},
        "scenarios_ready": _scenario_source(event) is not None,
        "credits": [
            "ERA5, Copernicus Climate Change Service (via Open-Meteo)",
            "CMIP6 HighResMIP models (via Open-Meteo climate API): " + ", ".join(c.name for c in changes),
        ],
    }


def stripes(then_climate: Optional[clim.Climate], now_climate: clim.Climate, days: List[date], anchor: date) -> Dict[str, Any]:
    """The warming stripes of the event's season: the mean temperature of
    its days (all hours) in every measured year."""
    out: Dict[int, float] = {}
    for source in (then_climate, now_climate):
        if source is None:
            continue
        for year in source.years:
            if year in out:
                continue
            values = []
            for day in days:
                moved = clim.in_year(day, anchor, year)
                midnight = datetime(moved.year, moved.month, moved.day, tzinfo=source.tz)
                values.extend(h["t"] for h in source.window_hours(year, midnight, midnight + timedelta(hours=24)) if h["t"] is not None)
            if len(values) > 24 * len(days) * 0.8:
                out[year] = round(sum(values) / len(values), 2)
    years = sorted(out)
    reference = [out[y] for y in years if 1961 <= y <= 1990]
    ref = sum(reference) / len(reference) if len(reference) >= 20 else (sum(out.values()) / len(out) if out else None)
    return {"years": years, "t": [out[y] for y in years], "reference": None if ref is None else round(ref, 2), "reference_years": [1961, 1990] if len(reference) >= 20 else None}


# ---------------------------------------------------------------- to 2100

#: The warming steps (K above "now") the hours are scored at; a scenario is
#: read off between them.
STEPS = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0]
#: What of each step the page shows.
STEP_FACTS = ("tmax_mean", "summer_days", "hot_days", "frost_days", "muggy_days", "heavy_rain_days", "humidity_gkg")


def per_degree(centre: Change) -> Change:
    """The models' pattern for one degree of warming of the event's days:
    how the hot and cool days, the nights and the dew point share it. With
    too little warming in the models to read a shape off, an even one."""
    if centre.tmean < 0.4:
        return Change([1.0] * len(QUANTILES), 1.0, 0.8, 1.0, name="even")
    clamp = lambda v, lo, hi: min(hi, max(lo, v))  # noqa: E731
    return Change(
        [clamp(q / centre.tmean, 0.3, 2.5) for q in centre.tmax_q],
        clamp(centre.tmin / centre.tmean, 0.3, 2.0),
        clamp(centre.td / centre.tmean, 0.2, 1.2),
        1.0,
        name="per_degree",
    )


def _scaled(pattern: Change, k: float) -> Change:
    return Change([q * k for q in pattern.tmax_q], pattern.tmin * k, pattern.td * k, k, name=f"{k:g}K")


def _event_months(event: Any) -> List[int]:
    own = [d["date"] for d in event.days() if d["role"] == "day"] or [d["date"] for d in event.days()]
    return sorted({d.month for d in own})


_iso3: Dict[str, str] = {}


def iso3(iso2: str) -> Optional[str]:
    if not _iso3:
        import json  # noqa: PLC0415
        from pathlib import Path  # noqa: PLC0415

        path = Path(__file__).resolve().parents[2] / "static" / "vendor" / "world.countries.json"
        try:
            for country in json.loads(path.read_text(encoding="utf-8"))["countries"]:
                if country.get("iso2"):
                    _iso3[country["iso2"]] = country["iso"]
        except (OSError, ValueError, KeyError):
            return None
    return _iso3.get((iso2 or "").upper())


def _scenario_source(event: Any) -> Optional[Dict[str, Any]]:
    from app.climate import cckp  # noqa: PLC0415

    code = iso3(event.country)
    return cckp.warming(code, _event_months(event)) if code else None


def _interp(xs: List[float], ys: List[Optional[float]], x: float) -> Optional[float]:
    x = min(max(x, xs[0]), xs[-1])
    for n in range(len(xs) - 1):
        if xs[n] <= x <= xs[n + 1]:
            a, b = ys[n], ys[n + 1]
            if a is None or b is None:
                return None
            f = (x - xs[n]) / (xs[n + 1] - xs[n])
            return a + f * (b - a)
    return ys[-1]


_scenario_cache: Dict[tuple, Tuple[float, Dict[str, Any]]] = {}


def scenarios(event: Any, profile: SuitProfile, lang: str = "en", today: Optional[date] = None) -> Optional[Dict[str, Any]]:
    """The four SSPs to 2100 in the event's index and facts.

    The amount: CCKP's CMIP6 ensemble, the event's months in its country
    (10th, 50th, 90th percentile), less what has already happened by "now"
    (its base years' middle, read off SSP2-4.5's first period). The shape:
    the daily models' pattern per degree (``per_degree``). The hours of "now"
    are scored at ``STEPS`` of warming and each scenario read off between."""
    from app.climate import cckp  # noqa: PLC0415

    pools = _pools(event, profile, today)
    source = _scenario_source(event)
    if pools is None or source is None:
        return None
    window = data.window_of(event)
    key = (event.slug, _profile_key(profile), lang, data.stamp(window), cckp.path().stat().st_mtime if cckp.path().exists() else None)
    with _lock:
        hit = _scenario_cache.get(key)
        if hit and clock.time() - hit[0] < CACHE_SECONDS:
            return hit[1]
    now_climate = data.era5_now(window)
    pattern = per_degree(ensemble(pools["changes"])["centre"])
    steps = []
    for k in STEPS:
        pool = pools["now"] if k == 0 else score_days(
            now_climate, pools["base"], pools["days"], window.anchor, pools["clock"], profile, _scaled(pattern, k), pools["ranks"]
        )
        summary = _period(pool, lang, profile)
        steps.append({"k": k, "median": summary["stats"]["median"], "bands": summary["stats"]["bands"], "facts": {f: summary["facts"].get(f) for f in STEP_FACTS}})
    medians = [s["median"] for s in steps]
    base_middle = (pools["base"][0] + pools["base"][-1]) / 2
    first = source["ssp245"][cckp.PERIODS[0]]["median"]
    already = first * (base_middle - cckp.REFERENCE_MIDDLE) / (cckp.middle(cckp.PERIODS[0]) - cckp.REFERENCE_MIDDLE)
    out: Dict[str, Any] = {}
    for scenario in cckp.SCENARIOS:
        rows = []
        for period in cckp.PERIODS:
            w = {pct: source[scenario][period][pct] - already for pct in cckp.PERCENTILES}
            fsi_values = {pct: _interp(STEPS, medians, max(0.0, w[pct])) for pct in cckp.PERCENTILES}
            facts_here = {f: _interp(STEPS, [s["facts"][f] for s in steps], max(0.0, w["median"])) for f in STEP_FACTS}
            rows.append(
                {
                    "period": period,
                    "middle": cckp.middle(period),
                    "warming_k": {pct: round(v, 2) for pct, v in w.items()},
                    "fsi": {pct: None if v is None else round(v, 2) for pct, v in fsi_values.items()},
                    "facts": {f: None if v is None else round(v, 3) for f, v in facts_here.items()},
                }
            )
        out[scenario] = rows
    result = {
        "slug": event.slug,
        "country": iso3(event.country),
        "months": _event_months(event),
        "already_k": round(already, 2),
        "now": {"middle": base_middle, "fsi": pools["now"] and _period(pools["now"], lang, profile)["stats"]["median"]},
        "scenarios": out,
        "steps": steps,
        "pattern": {"hot_per_k": round(pattern.tmax_q[-1], 2), "cool_per_k": round(pattern.tmax_q[0], 2), "night_per_k": round(pattern.tmin, 2), "dewpoint_per_k": round(pattern.td, 2), "even": pattern.name == "even"},
        "credits": ["CMIP6 scenarios: World Bank Climate Change Knowledge Portal (CC BY 4.0)"],
    }
    with _lock:
        if len(_scenario_cache) > 128:
            _scenario_cache.clear()
        _scenario_cache[key] = (clock.time(), result)
    return result


def _period(pool: List[Day], lang: str, profile: SuitProfile) -> Dict[str, Any]:
    return {"stats": _summary(pool, lang, profile), "facts": facts(pool)}


def _check(then_pool: List[Day], now_pool: List[Day], pasts: List[Change]) -> Optional[Dict[str, Any]]:
    """The models against what was measured: their warming from "then" to
    "now" beside ERA5's. If they get the past wrong here, say so."""
    if not then_pool or not now_pool or not pasts:
        return None

    def mean_t(pool: List[Day]) -> float:
        return _mean([(d.temp_max + d.temp_min) / 2 for d in pool if d.temp_max is not None and d.temp_min is not None])

    measured = mean_t(now_pool) - mean_t(then_pool)
    modelled = sorted(c.tmean for c in pasts)
    return {
        "measured_k": round(measured, 1),
        "models_k": round(median(modelled), 1),
        "models_range_k": [round(modelled[0], 1), round(modelled[-1], 1)],
    }
