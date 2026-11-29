"""The North Atlantic Oscillation, as a station index.

The classic definition (Hurrell): the normalised sea-level pressure at the
Azores minus that in Iceland. Positive: a strong Azores high and Icelandic
low, westerlies driving mild, wet weather into north-west Europe. Negative:
both weak or reversed, the westerlies blocked or pushed south.

Two stations are cheap to forecast. EC46's 51 members at both points are
10 kB for the whole 46 days, which gives a distribution, not just a mean;
SEAS5's monthly anomalies of the ensemble mean carry it out to seven months.
Both are normalised against ERA5 1991-2020 at the same two points (day of
year, 31 days around it; month for SEAS5).

A station index is not the EOF-based NAO of NOAA CPC or ECMWF. It also reads
a Scandinavian block, with its high pressure in the north, as negative: which
is one reason the page shows ECMWF's four regimes beside it.
"""

from __future__ import annotations

import logging
import statistics
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from app.longrange import sources

logger = logging.getLogger(__name__)

#: (latitude, longitude): Reykjavik, Ponta Delgada.
ICELAND = (64.13, -21.90)
AZORES = (37.74, -25.67)
CLIMATE_YEARS = (1991, 2020)
#: Days either side of a day of the year that count as its season.
HALF_WINDOW = 15


def _doy(day: date) -> int:
    return min(day.timetuple().tm_yday, 365)


def build_climate() -> Dict[str, Any]:
    """Per day of the year and per month: means and spreads at both stations.
    Fetched once (one Open-Meteo call, ~85 kB) and kept."""
    iceland, azores = sources.era5_daily_mslp(
        [ICELAND, AZORES], date(CLIMATE_YEARS[0], 1, 1), date(CLIMATE_YEARS[1], 12, 31)
    )
    times = iceland.get("time") or []
    vi, va = iceland.get("pressure_msl_mean") or [], azores.get("pressure_msl_mean") or []
    by_doy: Dict[int, List[tuple]] = {}
    by_month: Dict[tuple, List[tuple]] = {}
    for at, i, a in zip(times, vi, va):
        if i is None or a is None:
            continue
        day = date.fromisoformat(at)
        by_doy.setdefault(_doy(day), []).append((i, a))
        by_month.setdefault((day.year, day.month), []).append((i, a))

    daily = {}
    for doy in range(1, 366):
        rows = [r for k in range(-HALF_WINDOW, HALF_WINDOW + 1) for r in by_doy.get((doy - 1 + k) % 365 + 1, [])]
        mi = statistics.fmean(r[0] for r in rows)
        ma = statistics.fmean(r[1] for r in rows)
        si = statistics.pstdev(r[0] for r in rows)
        sa = statistics.pstdev(r[1] for r in rows)
        diff = statistics.pstdev((r[1] - ma) / sa - (r[0] - mi) / si for r in rows)
        daily[str(doy)] = [round(mi, 2), round(si, 3), round(ma, 2), round(sa, 3), round(diff, 4)]

    monthly = {}
    for month in range(1, 13):
        means = [
            (statistics.fmean(r[0] for r in rows), statistics.fmean(r[1] for r in rows))
            for (_, m), rows in by_month.items()
            if m == month
        ]
        si = statistics.pstdev(m[0] for m in means)
        sa = statistics.pstdev(m[1] for m in means)
        mi = statistics.fmean(m[0] for m in means)
        ma = statistics.fmean(m[1] for m in means)
        diff = statistics.pstdev((m[1] - ma) / sa - (m[0] - mi) / si for m in means)
        monthly[str(month)] = [round(si, 3), round(sa, 3), round(diff, 4)]
    return {"years": list(CLIMATE_YEARS), "daily": daily, "monthly": monthly}


def _index(climate: Dict[str, Any], day: date, iceland: float, azores: float) -> float:
    mi, si, ma, sa, diff = climate["daily"][str(_doy(day))]
    return ((azores - ma) / sa - (iceland - mi) / si) / diff


def forecast_ec46(climate: Dict[str, Any]) -> Dict[str, Any]:
    """Every EC46 member's daily index, 46 days."""
    iceland, azores = sources.ec46_daily_mslp([ICELAND, AZORES])
    times = iceland.get("time") or []
    members = [k for k in iceland if k.startswith("pressure_msl_mean")]
    days = []
    for n, at in enumerate(times):
        day = date.fromisoformat(at)
        values = [
            round(_index(climate, day, iceland[k][n], azores[k][n]), 2)
            for k in members
            if k in azores and iceland[k][n] is not None and azores[k][n] is not None
        ]
        if values:
            days.append({"date": at, "members": values})
    if not days:
        raise sources.SourceError("EC46 NAO: no members")
    return {"days": days, "fetched_at": datetime.utcnow().isoformat() + "Z"}


def forecast_seas5(climate: Dict[str, Any]) -> Dict[str, Any]:
    """SEAS5's monthly index, from the ensemble mean's pressure anomalies."""
    iceland, azores = sources.seas5_monthly_mslp([ICELAND, AZORES])
    months = []
    for n, at in enumerate(iceland.get("time") or []):
        ai = (iceland.get("pressure_msl_anomaly") or [None])[n]
        aa = (azores.get("pressure_msl_anomaly") or [None])[n]
        if ai is None or aa is None:
            continue
        si, sa, diff = climate["monthly"][str(int(at[5:7]))]
        months.append({"month": at[:7], "index": round((aa / sa - ai / si) / diff, 2)})
    return {"months": months, "fetched_at": datetime.utcnow().isoformat() + "Z"}


def phase(value: float) -> str:
    if value >= 0.5:
        return "positive"
    if value <= -0.5:
        return "negative"
    return "neutral"


def over(ec46: Optional[Dict[str, Any]], seas5: Optional[Dict[str, Any]], dates: List[date]) -> Optional[Dict[str, Any]]:
    """The index over some dates: from EC46's members while it reaches all of
    them (each member's mean over the dates, so a distribution), else
    SEAS5's month, else None."""
    wanted = {d.isoformat() for d in dates}
    rows = [d for d in (ec46 or {}).get("days") or [] if d["date"] in wanted]
    if rows and len(rows) == len(wanted):
        count = min(len(r["members"]) for r in rows)
        means = sorted(statistics.fmean(r["members"][m] for r in rows) for m in range(count))
        mean = statistics.fmean(means)
        return {
            "basis": "ec46",
            "index": round(mean, 2),
            "phase": phase(mean),
            "p10": round(means[int(0.1 * (count - 1))], 2),
            "p90": round(means[int(0.9 * (count - 1))], 2),
            "p_positive": round(sum(v >= 0.5 for v in means) / count, 2),
            "p_negative": round(sum(v <= -0.5 for v in means) / count, 2),
            "members": count,
        }
    months = {m["month"]: m["index"] for m in (seas5 or {}).get("months") or []}
    keys = sorted({d.isoformat()[:7] for d in dates})
    if keys and all(k in months for k in keys):
        mean = statistics.fmean(months[k] for k in keys)
        return {"basis": "seas5", "index": round(mean, 2), "phase": phase(mean), "months": keys}
    return None
