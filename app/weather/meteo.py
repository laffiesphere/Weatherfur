"""Meteorological helper formulas shared by the parsers and the FSI engine."""

from __future__ import annotations

import math
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Dict, Optional


def saturation_vapor_pressure(temp_c: float) -> float:
    """Magnus/Tetens saturation vapour pressure in hPa."""
    return 6.112 * math.exp(17.67 * temp_c / (temp_c + 243.5))


def relative_humidity(temp_c: float, dewpoint_c: float) -> float:
    """Relative humidity in % from temperature and dew point."""
    ratio = saturation_vapor_pressure(dewpoint_c) / saturation_vapor_pressure(temp_c)
    return round(max(0.0, min(100.0, ratio * 100.0)), 1)


def dewpoint(temp_c: float, humidity_percent: float) -> float:
    """Dew point in deg C from temperature and relative humidity (Magnus)."""
    humidity_percent = max(1.0, min(100.0, humidity_percent))
    a, b = 17.27, 237.7
    alpha = (a * temp_c) / (b + temp_c) + math.log(humidity_percent / 100.0)
    return round((b * alpha) / (a - alpha), 1)


def wetbulb(temp_c: float, humidity_percent: float) -> float:
    """Wet-bulb temperature in deg C via the Stull (2011) approximation.

    Valid for roughly -20..50 deg C and 5..99 % RH, which comfortably covers a
    Hamburg late-summer convention.
    """
    humidity_percent = max(1.0, min(100.0, humidity_percent))
    t, rh = temp_c, humidity_percent
    value = (
        t * math.atan(0.151977 * math.sqrt(rh + 8.313659))
        + math.atan(t + rh)
        - math.atan(rh - 1.676331)
        + 0.00391838 * (rh**1.5) * math.atan(0.023101 * rh)
        - 4.686035
    )
    return round(value, 1)


def apparent_solar_load(
    cloud_cover: Optional[float],
    solar_radiation: Optional[float],
    hour: int,
) -> float:
    """Extra perceived warmth (deg C) inside a fursuit from direct sun.

    Preference order: measured/forecast global radiation, then cloud cover
    scaled by time of day. A dark suit in full sun heats up far more than the
    shade temperature suggests, which is exactly what the index must capture.
    """
    if solar_radiation is not None and solar_radiation > 0:
        # ~800 W/m^2 is a clear summer noon in Hamburg; cap the bonus at 5 K.
        return round(min(5.0, 5.0 * (solar_radiation / 800.0)), 2)

    if 11 <= hour <= 13:
        base = 4.0
    elif 10 <= hour <= 14:
        base = 3.0
    elif 9 <= hour <= 15:
        base = 2.0
    else:
        return 0.0

    clear_fraction = 1.0 if cloud_cover is None else max(0.0, 1.0 - cloud_cover / 100.0)
    return round(base * clear_fraction, 2)


def beaufort(wind_speed_ms: Optional[float]) -> Optional[int]:
    """Beaufort force from wind speed in m/s."""
    if wind_speed_ms is None:
        return None
    limits = [0.3, 1.6, 3.4, 5.5, 8.0, 10.8, 13.9, 17.2, 20.8, 24.5, 28.5, 32.7]
    for force, limit in enumerate(limits):
        if wind_speed_ms < limit:
            return force
    return 12


def wind_direction_name(degrees: Optional[float]) -> Optional[str]:
    if degrees is None:
        return None
    names = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    return names[int((degrees % 360) / 45.0 + 0.5) % 8]


def wind_chill(temp_c: float, wind_speed_ms: Optional[float]) -> float:
    """How cold it feels on bare skin (deg C), Environment Canada / JAG-TI 2001.

    Only defined at or below 10 deg C and above walking pace (4.8 km/h); outside
    that the air temperature is the answer.
    """
    if wind_speed_ms is None:
        return temp_c
    kmh = wind_speed_ms * 3.6
    if temp_c > 10.0 or kmh < 4.8:
        return temp_c
    factor = kmh ** 0.16
    return round(13.12 + 0.6215 * temp_c - 11.37 * factor + 0.3965 * temp_c * factor, 1)


def solar_elevation(moment: "datetime", latitude: float, longitude: float) -> float:
    """The sun's height above the horizon in degrees, at an aware instant.

    NOAA's general solar position formulas (the "fractional year" series):
    good to a fraction of a degree, which is all a day or night icon needs.
    """
    utc = moment.astimezone(timezone.utc)
    hour = utc.hour + utc.minute / 60.0 + utc.second / 3600.0
    gamma = 2.0 * math.pi / 365.0 * (utc.timetuple().tm_yday - 1 + (hour - 12.0) / 24.0)
    eqtime = 229.18 * (
        0.000075
        + 0.001868 * math.cos(gamma)
        - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2 * gamma)
        - 0.040849 * math.sin(2 * gamma)
    )
    decl = (
        0.006918
        - 0.399912 * math.cos(gamma)
        + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2 * gamma)
        + 0.000907 * math.sin(2 * gamma)
        - 0.002697 * math.cos(3 * gamma)
        + 0.00148 * math.sin(3 * gamma)
    )
    true_solar_minutes = hour * 60.0 + eqtime + 4.0 * longitude
    hour_angle = math.radians(true_solar_minutes / 4.0 - 180.0)
    lat = math.radians(latitude)
    cos_zenith = math.sin(lat) * math.sin(decl) + math.cos(lat) * math.cos(decl) * math.cos(hour_angle)
    return 90.0 - math.degrees(math.acos(max(-1.0, min(1.0, cos_zenith))))


#: Sunrise and sunset as almanacs count them: the sun's upper edge on the
#: horizon, refraction included.
SUNRISE_ELEVATION = -0.833


def is_daylight(moment: "datetime", latitude: float, longitude: float) -> bool:
    """Whether the sun is up at ``moment`` at that place."""
    return solar_elevation(moment, latitude, longitude) > SUNRISE_ELEVATION


def sun_times(day: date, tz: tzinfo, latitude: float, longitude: float) -> Dict[str, Optional[datetime]]:
    """Sunrise and sunset of a local calendar day, in ``tz``.

    Either is None where the sun does not cross the horizon that day (a polar
    summer or winter). The crossing is looked for between steps of a quarter
    of an hour and then halved down to a few seconds.
    """
    begin = datetime.combine(day, time(), tzinfo=tz).astimezone(timezone.utc)
    end = datetime.combine(day + timedelta(days=1), time(), tzinfo=tz).astimezone(timezone.utc)
    found: Dict[str, Optional[datetime]] = {"sunrise": None, "sunset": None}
    at, up = begin, is_daylight(begin, latitude, longitude)
    while at < end:
        then = min(at + timedelta(minutes=15), end)
        then_up = is_daylight(then, latitude, longitude)
        if then_up != up:
            low, high = at, then
            while high - low > timedelta(seconds=5):
                middle = low + (high - low) / 2
                if is_daylight(middle, latitude, longitude) == up:
                    low = middle
                else:
                    high = middle
            found["sunrise" if then_up else "sunset"] = high.astimezone(tz)
        at, up = then, then_up
    return found
