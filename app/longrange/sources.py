"""What the long-range outlook is made of, fetched.

All of it is small. A place's six weeks of ECMWF extended range are about 2 kB,
its SEAS5 months about 30 kB, the regime chart 250 kB a day for the whole of
Europe, and a place's ERA5 climate a few hundred kB once, kept for good.

* **EC46** -- ECMWF's extended-range ensemble (46 days, daily runs, published
  about 20:30 UTC) through Open-Meteo's seasonal API: weekly means and
  anomalies against the model's own re-forecast climate, and ECMWF's own
  weekly probabilities (anomaly above 0/1/2 K, EFI).
* **SEAS5** -- ECMWF's seasonal system (seven months, once a month), monthly
  anomalies of the ensemble mean, and daily members for the odds.
* **ERA5** -- the reanalysis, through Open-Meteo's archive: the hours of the
  same days in past years, which is what the score is computed on.
* **The weather regime chart** -- ECMWF publishes the four Euro-Atlantic
  regimes of each extended-range run as a picture only (``app/longrange/regimes.py``).

Every request goes through the same session and call counter as the forecast
(``app/providers/openmeteo.py``), and a self-hosted Open-Meteo can be named in
config.json's ``providers.openmeteo`` (``seasonal_url``, ``archive_url``).
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from app.config import settings
from app.dwd.client import fetch_bytes, get_session
from app.providers import openmeteo

logger = logging.getLogger(__name__)

SEASONAL_URL = "https://seasonal-api.open-meteo.com/v1/seasonal"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
CHARTS_URL = "https://charts.ecmwf.int/opencharts-api/v1/products/{product}/"
SCHEMA_URL = "https://charts.ecmwf.int/opencharts-api/v1/schema/?package=openchart&product={product}"

#: EC46 weekly fields: Open-Meteo name -> our key. Means and anomalies are
#: against the model climate; the probabilities are ECMWF's, in %.
EC46_WEEKLY = {
    "temperature_2m_mean": "t_mean",
    "temperature_2m_anomaly": "t_anom",
    "temperature_max6h_2m_anomaly": "tmax_anom",
    "temperature_2m_anomaly_gt0": "p_t_gt0",
    "temperature_2m_anomaly_gt1": "p_t_gt1",
    "temperature_2m_anomaly_gt2": "p_t_gt2",
    "temperature_2m_anomaly_ltm1": "p_t_ltm1",
    "temperature_2m_anomaly_ltm2": "p_t_ltm2",
    "temperature_2m_efi": "t_efi",
    "precipitation_mean": "rain_mean",
    "precipitation_anomaly": "rain_anom",
    "precipitation_anomaly_gt0": "p_rain_gt0",
    "precipitation_efi": "rain_efi",
    "pressure_msl_anomaly": "mslp_anom",
    "pressure_msl_anomaly_gt0": "p_mslp_gt0",
    "sunshine_duration_anomaly": "sun_anom",
    "wind_speed_10m_anomaly": "wind_anom",
}

SEAS5_MONTHLY = {
    "temperature_2m_mean": "t_mean",
    "temperature_2m_anomaly": "t_anom",
    "precipitation_mean": "rain_mean",
    "precipitation_anomaly": "rain_anom",
    "pressure_msl_anomaly": "mslp_anom",
    "sunshine_duration_anomaly": "sun_anom",
}

#: ERA5 hourly fields for the score: Open-Meteo name -> our key.
ERA5_HOURLY = {
    "temperature_2m": "t",
    "dew_point_2m": "td",
    "relative_humidity_2m": "rh",
    "precipitation": "rain",
    "wind_speed_10m": "wind",
    "wind_gusts_10m": "gust",
    "shortwave_radiation": "sw",
    "cloud_cover": "cloud",
    "weather_code": "code",
}


class SourceError(RuntimeError):
    pass


def _url(key: str, default: str) -> str:
    return (settings.providers.get("openmeteo") or {}).get(key) or default


def _get(url: str, params: Dict[str, Any]) -> Any:
    """One Open-Meteo call. Several coordinates come back as a list."""
    key = (settings.providers.get("openmeteo") or {}).get("api_key")
    if key:
        params = {**params, "apikey": key}
    openmeteo._count_call()  # noqa: SLF001 - one budget for all Open-Meteo calls
    response = get_session().get(url, params=params, timeout=max(settings.request_timeout, 30))
    try:
        payload = response.json()
    except ValueError:
        payload = None
    if response.status_code != 200 or payload is None or (isinstance(payload, dict) and payload.get("error")):
        reason = payload.get("reason") if isinstance(payload, dict) else None
        raise SourceError(f"Open-Meteo {response.status_code}: {reason or 'no usable answer'}")
    return payload


def _columns(block: Dict[str, Any], names: Dict[str, str]) -> List[Dict[str, Any]]:
    """Open-Meteo's column arrays as one dict per time step, with our keys.
    Steps where every field is empty (beyond the model's reach) are dropped."""
    times = block.get("time") or []
    rows = []
    for i, at in enumerate(times):
        row: Dict[str, Any] = {"time": at}
        for theirs, ours in names.items():
            column = block.get(theirs)
            row[ours] = column[i] if column and i < len(column) else None
        if any(row[k] is not None for k in names.values()):
            rows.append(row)
    return rows


def ec46_weekly(latitude: float, longitude: float, tz: str) -> Dict[str, Any]:
    """The extended range's weeks (Monday to Sunday) at a place."""
    payload = _get(
        _url("seasonal_url", SEASONAL_URL),
        {
            "latitude": latitude,
            "longitude": longitude,
            "models": "ecmwf_ec46_ensemble_mean",
            "weekly": ",".join(EC46_WEEKLY),
            "timezone": tz,
        },
    )
    weeks = _columns(payload.get("weekly") or {}, EC46_WEEKLY)
    if not weeks:
        raise SourceError("EC46: no weeks in the answer")
    return {
        "weeks": weeks,
        "cell": {"latitude": payload.get("latitude"), "longitude": payload.get("longitude")},
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }


def seas5_monthly(latitude: float, longitude: float, tz: str) -> Dict[str, Any]:
    """SEAS5's months at a place: the ensemble mean's anomalies, and from the
    51 daily members, each member's monthly anomaly -- the model's own monthly
    climate being the ensemble mean minus its anomaly."""
    mean = _get(
        _url("seasonal_url", SEASONAL_URL),
        {
            "latitude": latitude,
            "longitude": longitude,
            "models": "ecmwf_seas5_ensemble_mean",
            "monthly": ",".join(SEAS5_MONTHLY),
            "timezone": tz,
        },
    )
    months = _columns(mean.get("monthly") or {}, SEAS5_MONTHLY)
    if not months:
        raise SourceError("SEAS5: no months in the answer")
    members = _get(
        _url("seasonal_url", SEASONAL_URL),
        {
            "latitude": latitude,
            "longitude": longitude,
            "models": "ecmwf_seas5",
            "daily": "temperature_2m_mean,precipitation_sum",
            "forecast_days": 215,
            "timezone": tz,
        },
    )
    daily = members.get("daily") or {}
    times = daily.get("time") or []
    for month in months:
        key = month["time"][:7]
        idx = [i for i, at in enumerate(times) if at.startswith(key)]
        month["days_covered"] = len(idx)
        month["member_t_anom"] = _member_anomalies(daily, "temperature_2m_mean", idx, month, "t", mean_of=True)
        month["member_rain_anom"] = _member_anomalies(daily, "precipitation_sum", idx, month, "rain", mean_of=False)
    return {
        "months": months,
        "cell": {"latitude": mean.get("latitude"), "longitude": mean.get("longitude")},
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }


def _member_anomalies(
    daily: Dict[str, Any], field: str, idx: List[int], month: Dict[str, Any], kind: str, mean_of: bool
) -> Optional[List[float]]:
    """Each member's anomaly for a month it covers completely, or None."""
    if not idx or month.get(f"{kind}_mean") is None or month.get(f"{kind}_anom") is None:
        return None
    first = date.fromisoformat(month["time"][:10])
    nxt = date(first.year + (first.month == 12), first.month % 12 + 1, 1)
    if len(idx) < (nxt - first).days:
        return None  # the run starts or ends inside this month
    # The model's own climate for the month. Temperature is a monthly mean,
    # precipitation a monthly total, so members' days are averaged or summed.
    climate = month[f"{kind}_mean"] - month[f"{kind}_anom"]
    out = []
    for name in [k for k in daily if k == field or k.startswith(field + "_member")]:
        column = daily[name]
        values = [column[i] for i in idx if column[i] is not None]
        if len(values) < len(idx):
            continue
        value = sum(values) / len(values) if mean_of else sum(values)
        out.append(round(value - climate, 2))
    return out or None


def era5_hours(latitude: float, longitude: float, start: date, end: date, tz: str) -> Dict[str, List[Any]]:
    """ERA5's hours from ``start`` to ``end`` (inclusive), local time."""
    payload = _get(
        _url("archive_url", ARCHIVE_URL),
        {
            "latitude": latitude,
            "longitude": longitude,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "hourly": ",".join(ERA5_HOURLY),
            "wind_speed_unit": "ms",
            "models": "era5",
            "timezone": tz,
        },
    )
    hourly = payload.get("hourly") or {}
    if not hourly.get("time"):
        raise SourceError("ERA5: no hours in the answer")
    out: Dict[str, List[Any]] = {"time": hourly["time"]}
    for theirs, ours in ERA5_HOURLY.items():
        out[ours] = hourly.get(theirs) or [None] * len(hourly["time"])
    return out


def era5_daily_mslp(points: List[tuple], start: date, end: date) -> List[Dict[str, Any]]:
    """Daily mean sea-level pressure at several points (GMT days)."""
    payload = _get(
        _url("archive_url", ARCHIVE_URL),
        {
            "latitude": ",".join(f"{p[0]}" for p in points),
            "longitude": ",".join(f"{p[1]}" for p in points),
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "daily": "pressure_msl_mean",
            "models": "era5",
            "timezone": "GMT",
        },
    )
    payload = payload if isinstance(payload, list) else [payload]
    return [p.get("daily") or {} for p in payload]


def ec46_daily_mslp(points: List[tuple]) -> List[Dict[str, Any]]:
    """Daily mean sea-level pressure of every EC46 member at several points."""
    payload = _get(
        _url("seasonal_url", SEASONAL_URL),
        {
            "latitude": ",".join(f"{p[0]}" for p in points),
            "longitude": ",".join(f"{p[1]}" for p in points),
            "models": "ecmwf_ec46",
            "daily": "pressure_msl_mean",
            "forecast_days": 46,
            "timezone": "GMT",
        },
    )
    payload = payload if isinstance(payload, list) else [payload]
    return [p.get("daily") or {} for p in payload]


def seas5_monthly_mslp(points: List[tuple]) -> List[Dict[str, Any]]:
    """SEAS5's monthly sea-level pressure anomaly (ensemble mean) at points."""
    payload = _get(
        _url("seasonal_url", SEASONAL_URL),
        {
            "latitude": ",".join(f"{p[0]}" for p in points),
            "longitude": ",".join(f"{p[1]}" for p in points),
            "models": "ecmwf_seas5_ensemble_mean",
            "monthly": "pressure_msl_anomaly",
            "timezone": "GMT",
        },
    )
    payload = payload if isinstance(payload, list) else [payload]
    return [p.get("monthly") or {} for p in payload]


def ecmwf_chart(product: str) -> Dict[str, Any]:
    """The newest image of an ECMWF open chart, with its base time."""
    response = get_session().get(CHARTS_URL.format(product=product), timeout=settings.request_timeout)
    response.raise_for_status()
    meta = response.json()
    link = ((meta.get("data") or {}).get("link") or {}).get("href")
    if not link:
        raise SourceError(f"ECMWF chart {product}: no image link")
    return {
        "image": fetch_bytes(link, timeout=60),
        "url": link,
        "licence": (meta.get("meta") or {}).get("licence"),
        "base_time": _chart_base_time(product),
    }


def _chart_base_time(product: str) -> Optional[str]:
    """The run the newest chart shows: the default of its base_time parameter."""
    try:
        response = get_session().get(SCHEMA_URL.format(product=product), timeout=settings.request_timeout)
        response.raise_for_status()
        for path in (response.json().get("paths") or {}).values():
            for param in (path.get("get") or {}).get("parameters") or []:
                if param.get("name") == "base_time":
                    return (param.get("schema") or {}).get("default")
    except Exception as exc:  # noqa: BLE001 - the chart stands without it
        logger.warning("ECMWF chart %s: base time unknown: %s", product, exc)
    return None
