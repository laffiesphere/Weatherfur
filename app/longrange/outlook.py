"""The outlook for one event's far days: past years, tilted by ECMWF.

For each day the hourly forecast does not reach yet:

1. **Which forecast says something about it.** The EC46 week it falls in
   (Monday to Sunday) while the extended range reaches it (~6 weeks); else
   the SEAS5 month (~7 months); else nothing, and the day is climate alone.
2. **The past days it is compared with.** The same hours of the days within
   ``window_days`` of its date, in each of the base years (``climate.py``),
   scored as a forecast hour is, with the visitor's suit.
3. **The tilt.**
   * Temperature: every past hour is moved by the forecast's anomaly (the
     ensemble mean's: EC46 week or SEAS5 month), dew point with it, so the
     humidity stays what it was. A SEAS5 anomaly is against 1993-2016, so it
     is first moved onto the base years (the difference of their means at
     this place and time of year). The spread of the past days stays as it
     was: a conservative choice, since a forecast is usually narrower.
   * Rain: past years are weighted so that wet and dry ones are as likely as
     the forecast says. A year is "wet" if the forecast period (the EC46 week,
     or the week around the day for SEAS5) had more rain than the base
     years' mean; with ``p`` the forecast's chance of a wetter than normal
     period and ``q`` the share of wet past years, a wet year counts ``p/q``
     and a dry one ``(1-p)/(1-q)``.
4. **The answer, one per week.** Nothing on the scale of a day's weather is
   predictable this far ahead, and a row per day would pretend it is. So the
   event's days are taken a week at a time (``weeks_of``), their tilted past
   days pooled into one distribution of the index (quantiles, and the share
   of days in each band), beside the untilted climate, so the page can say
   "better than usual" and mean it.

Heat waves, storms and all their timing are not forecast this way: what is
carried weeks ahead is a shift in the odds, never a day's weather.
"""

from __future__ import annotations

import logging
import threading
import time as clock
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from app.weather import fsi
from app.config import settings
from app.longrange import climate as clim
from app.longrange import nao, regimes, state
from app.cons.profiles import SuitProfile

logger = logging.getLogger(__name__)

#: How sure each basis is, plainly. ECMWF's own verification: the extended
#: range beats climate for 2 m temperature to about week 3-4 in Europe, rain
#: hardly past week 2; SEAS5 over Europe only a little, mostly in winter.
CONFIDENCE = {"ec46_near": "some", "ec46_far": "low", "seas5": "low", "climate": "none"}

#: A tilt below this is "about normal".
WARMER_K = 0.5
WETTER_P = 0.6
#: Wet/dry weights never go beyond these: 20 years is not many.
WEIGHT_RANGE = (0.2, 3.0)

_cache: Dict[tuple, Tuple[float, Any]] = {}
_cache_lock = threading.Lock()
CACHE_SECONDS = 1800


def _weighted_quantile(pairs: List[Tuple[float, float]], q: float) -> Optional[float]:
    pairs = sorted(pairs)
    total = sum(w for _, w in pairs)
    if not pairs or total <= 0:
        return None
    running = 0.0
    for value, weight in pairs:
        running += weight
        if running >= q * total:
            return value
    return pairs[-1][0]


def _basis(day: date, today: date, ec46: Optional[Dict], seas5: Optional[Dict]) -> Tuple[str, Optional[Dict]]:
    for week in (ec46 or {}).get("weeks") or []:
        start = date.fromisoformat(week["time"][:10])
        if start <= day <= start + timedelta(days=6) and week.get("t_anom") is not None:
            return ("ec46_near" if (day - today).days <= 21 else "ec46_far"), week
    for month in (seas5 or {}).get("months") or []:
        if month["time"][:7] == day.isoformat()[:7] and month.get("t_anom") is not None:
            return "seas5", month
    return "climate", None


def _rain_weights(
    climate: clim.Climate, anchor: date, years: List[int], first: date, last: date, p_wet: Optional[float]
) -> Dict[int, float]:
    if p_wet is None:
        return {y: 1.0 for y in years}
    totals = {y: clim.rain_total(climate, y, anchor, first, last) for y in years}
    totals = {y: v for y, v in totals.items() if v is not None}
    if len(totals) < 5:
        return {y: 1.0 for y in years}
    mean = sum(totals.values()) / len(totals)
    wet = {y: v > mean for y, v in totals.items()}
    q = min(0.9, max(0.1, sum(wet.values()) / len(wet)))
    lo, hi = WEIGHT_RANGE
    return {
        y: min(hi, max(lo, (p_wet / q) if wet.get(y) else ((1 - p_wet) / (1 - q)))) if y in wet else 1.0
        for y in years
    }


def _stats(pool: List[Tuple[clim.PastDay, float]], lang: str, profile: SuitProfile) -> Dict[str, Any]:
    """A pool of weighted past days as a distribution of the day's index."""
    pairs = [(d.score, w) for d, w in pool]
    total = sum(w for _, w in pairs) or 1.0
    scale = fsi.band_scale(lang, profile)
    shares = {}
    for n, band in enumerate(scale):
        upper = scale[n - 1]["min"] if n else 11.0
        shares[band["key"]] = round(sum(w for s, w in pairs if band["min"] <= s < upper) / total, 3)
    median = _weighted_quantile(pairs, 0.5)
    band = next((b for b in scale if median is not None and median >= b["min"]), scale[-1])
    temps = [(d.temp_max, w) for d, w in pool if d.temp_max is not None]
    lows = [(d.temp_min, w) for d, w in pool if d.temp_min is not None]
    wet = sum(w for d, w in pool if d.rain_mm >= 1.0) / total
    # The climate view pools days of its own kind, without these two.
    day_highs = [(d.high, w) for d, w in pool if getattr(d, "high", None) is not None]
    day_lows = [(d.low, w) for d, w in pool if getattr(d, "low", None) is not None]
    whole_days = {}
    if day_highs and day_lows:
        whole_days = {
            "high": _weighted_quantile(day_highs, 0.5),
            "low": _weighted_quantile(day_lows, 0.5),
            # Eight days in ten lie between these.
            "high_range": [_weighted_quantile(day_highs, 0.1), _weighted_quantile(day_highs, 0.9)],
            "low_range": [_weighted_quantile(day_lows, 0.1), _weighted_quantile(day_lows, 0.9)],
        }
    return {
        **whole_days,
        "median": median,
        "p10": _weighted_quantile(pairs, 0.1),
        "p25": _weighted_quantile(pairs, 0.25),
        "p75": _weighted_quantile(pairs, 0.75),
        "p90": _weighted_quantile(pairs, 0.9),
        "bands": shares,
        "band_key": band["key"],
        "label": band["label"],
        "color": band["color"],
        "temp_max": _weighted_quantile(temps, 0.5),
        "temp_min": _weighted_quantile(lows, 0.5),
        "p_wet_day": round(wet, 2),
        "days": len(pool),
    }


def weeks_of(days: List[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
    """The days in looks of at most a week, as even as possible: nine days
    are five and four, not seven and two."""
    if not days:
        return []
    count = -(-len(days) // 7)
    size = -(-len(days) // count)
    return [days[i : i + size] for i in range(0, len(days), size)]


def _mean(values: List[Optional[float]]) -> Optional[float]:
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def _clock_window(day: Dict[str, Any], tz) -> Tuple[float, float]:
    """The scored hours of a page day, as hours after its local midnight."""
    lo = datetime.fromisoformat(day["from"]).astimezone(tz)
    hi = datetime.fromisoformat(day["to"]).astimezone(tz)
    midnight = datetime(lo.year, lo.month, lo.day, tzinfo=tz)
    return (lo - midnight).total_seconds() / 3600, (hi - midnight).total_seconds() / 3600


def _tendency(basis: str, source: Optional[Dict], shift: float, p_warm: Optional[float], p_wet: Optional[float]) -> Dict[str, Any]:
    if basis == "climate" or source is None:
        return {"temperature": None, "rain": None}
    temperature = "normal"
    if shift >= WARMER_K and (p_warm is None or p_warm >= 0.55):
        temperature = "warmer"
    elif shift <= -WARMER_K and (p_warm is None or p_warm <= 0.45):
        temperature = "cooler"
    rain = None
    if p_wet is not None:
        rain = "wetter" if p_wet >= WETTER_P else ("drier" if p_wet <= 1 - WETTER_P else "normal")
    return {"temperature": temperature, "rain": rain}


def _profile_key(profile: SuitProfile) -> str:
    return ",".join(sorted(getattr(profile, "parts", []) or [])) or "none"


def compute(
    event: Any,
    days: List[Dict[str, Any]],
    profile: SuitProfile,
    lang: str = "en",
    today: Optional[date] = None,
) -> Optional[Dict[str, Any]]:
    """The outlook for ``days`` (page day entries: date, role, number, from,
    to) of ``event``. None when its climate is not fetched yet."""
    if not days:
        return None
    tz = event.tz
    today = today or datetime.now(tz).date()
    all_dates = [d["date"] for d in event.days()]
    window = clim.Window.around(event.latitude, event.longitude, event.timezone, all_dates)
    path = clim.find(window)
    if path is None:
        return None
    key = state.place_key(event.latitude, event.longitude)
    ec46, seas5 = state.get("ec46", key), state.get("seas5", key)
    versions = tuple(state.stamp(kind, k) for kind, k in (("ec46", key), ("seas5", key), ("regimes", ""), ("nao_ec46", "")))
    cache_key = (event.slug, tuple(d["date"] for d in days), _profile_key(profile), lang, today, str(path), versions)
    with _cache_lock:
        hit = _cache.get(cache_key)
        if hit and clock.time() - hit[0] < CACHE_SECONDS:
            return hit[1]

    climate = clim.load(path)
    anchor = min(all_dates)
    base = [y for y in clim.base_years(today) if y in climate.hours]
    seas5_base = [y for y in range(clim.SEAS5_YEARS[0], clim.SEAS5_YEARS[1] + 1) if y in climate.hours]
    pkey = _profile_key(profile)
    out_weeks = []
    for chunk in weeks_of(days):
        tilted_pool: List[Tuple[clim.PastDay, float]] = []
        plain_pool: List[Tuple[clim.PastDay, float]] = []
        looks = []
        for day in chunk:
            target = date.fromisoformat(day["date"])
            basis, source = _basis(target, today, ec46, seas5)
            window_hours = _clock_window(day, tz)
            shift, p_warm, p_wet, offset = 0.0, None, None, None
            rain_first, rain_last = target - timedelta(days=3), target + timedelta(days=3)
            if basis.startswith("ec46"):
                shift = float(source["t_anom"])
                p_warm = None if source.get("p_t_gt0") is None else source["p_t_gt0"] / 100
                p_wet = None if source.get("p_rain_gt0") is None else source["p_rain_gt0"] / 100
                rain_first = date.fromisoformat(source["time"][:10])
                rain_last = rain_first + timedelta(days=6)
            elif basis == "seas5":
                now_mean = clim.mean_temperature(climate, base, anchor, target)
                old_mean = clim.mean_temperature(climate, seas5_base, anchor, target)
                offset = 0.0 if now_mean is None or old_mean is None else now_mean - old_mean
                shift = float(source["t_anom"]) - offset
                members_t = source.get("member_t_anom")
                members_r = source.get("member_rain_anom")
                if members_t:
                    p_warm = sum(v - offset > 0 for v in members_t) / len(members_t)
                if members_r:
                    p_wet = sum(v > 0 for v in members_r) / len(members_r)
            weights = _rain_weights(climate, anchor, base, rain_first, rain_last, p_wet)
            tilted = clim.past_days(climate, anchor, target, window_hours, base, shift, profile, pkey)
            plain = (
                tilted
                if basis == "climate"
                else clim.past_days(climate, anchor, target, window_hours, base, 0.0, profile, pkey)
            )
            tilted_pool.extend((d, weights.get(d.year, 1.0)) for d in tilted)
            plain_pool.extend((d, 1.0) for d in plain)
            looks.append(
                {
                    "basis": basis,
                    "source": source,
                    "shift": shift,
                    "p_warm": p_warm,
                    "p_wet": p_wet,
                    "offset": offset,
                    "lead": (target - today).days,
                }
            )
        if not plain_pool:
            continue
        # One look for the whole week: its days pooled, each with the tilt of
        # its own EC46 week or SEAS5 month. Which forecast it leans on is the
        # one most of its days lean on.
        bases = [look["basis"] for look in looks]
        basis = max(set(bases), key=bases.count)
        tilting = [look for look in looks if look["basis"] != "climate"]
        shift = _mean([look["shift"] for look in tilting]) if tilting else 0.0
        p_warm = _mean([look["p_warm"] for look in tilting])
        p_wet = _mean([look["p_wet"] for look in tilting])
        outlook = _stats(tilted_pool, lang, profile)
        normal = _stats(plain_pool, lang, profile)
        out_weeks.append(
            {
                "from": chunk[0]["date"],
                "to": chunk[-1]["date"],
                "days": [{"date": d["date"], "role": d.get("role"), "number": d.get("number")} for d in chunk],
                "basis": basis,
                "bases": sorted(set(bases)),
                "confidence": CONFIDENCE[basis],
                "lead_days": min(look["lead"] for look in looks),
                "outlook": outlook,
                "climate": normal,
                "shift": None
                if outlook["median"] is None or normal["median"] is None
                else round(outlook["median"] - normal["median"], 1),
                "anomaly": {
                    "temperature_k": round(shift, 1) if tilting else None,
                    "p_warmer": None if p_warm is None else round(p_warm, 2),
                    "p_wetter": None if p_wet is None else round(p_wet, 2),
                    "pressure_hpa": _mean([(look["source"] or {}).get("mslp_anom") for look in tilting]),
                    "seas5_base_offset_k": _mean([look["offset"] for look in tilting]),
                },
                "tendency": _tendency(basis, tilting[0]["source"] if tilting else None, shift, p_warm, p_wet),
                "ec46_weeks": sorted({look["source"]["time"][:10] for look in looks if look["basis"].startswith("ec46")}),
                "seas5_months": sorted({look["source"]["time"][:7] for look in looks if look["basis"] == "seas5"}),
            }
        )

    own = [date.fromisoformat(d["date"]) for d in days if d.get("role") == "day"] or [
        date.fromisoformat(d["date"]) for d in days
    ]
    result = {
        "weeks": out_weeks,
        "context": {
            "regimes": regimes.over(state.get("regimes"), own),
            "nao": nao.over(state.get("nao_ec46"), state.get("nao_seas5"), own),
        },
        "climate": {
            "years": [base[0], base[-1]] if base else None,
            "window_days": settings.longrange.window_days,
        },
        "credits": _credits(out_weeks),
    }
    with _cache_lock:
        if len(_cache) > 256:
            _cache.clear()
        _cache[cache_key] = (clock.time(), result)
    return result


def _credits(weeks: List[Dict[str, Any]]) -> List[str]:
    bases = {b for w in weeks for b in w["bases"]}
    credits = ["Climate: ERA5, Copernicus Climate Change Service (via Open-Meteo)"]
    if bases & {"ec46_near", "ec46_far"}:
        credits.append("ECMWF extended range (EC46) via Open-Meteo, CC BY 4.0")
    if "seas5" in bases:
        credits.append("ECMWF SEAS5 via Open-Meteo, CC BY 4.0")
    return credits
