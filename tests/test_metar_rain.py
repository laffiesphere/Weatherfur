"""Rain in METARs (app/weather/observing.py): inches to millimetres, per hour."""

from datetime import datetime, timezone

import pytest

from app.weather import observing


def _metar(at, raw, precip=None):
    when = datetime.fromisoformat(f"2026-12-04T{at}:00+00:00").astimezone(timezone.utc)
    item = {"icaoId": "KORD", "obsTime": int(when.timestamp()), "temp": 10, "dewp": 8, "rawOb": raw}
    return {**item, "precip": precip} if precip is not None else item


@pytest.mark.parametrize(
    "item, mm",
    [
        (_metar("09:51", "KORD RMK AO2 P0012", 0.12), 3.0),
        (_metar("09:51", "KORD RMK AO2 P0000", 0.005), 0.0),  # a trace: not measurable
        (_metar("09:51", "KORD RMK AO2 SLP147"), 0.0),  # a gauge, and nothing in it
        (_metar("09:51", "KORD RMK AO2 PNO $"), None),  # the gauge is broken
        (_metar("09:50", "EDDB 1500 -RA"), None),  # no amounts in Europe
    ],
)
def test_amounts(item, mm):
    assert observing.metar_point(item).precipitation == mm


def test_a_special_report_keeps_the_hours_rain():
    points = [observing.metar_point(i) for i in (
        _metar("08:51", "KORD RMK AO2 P0100", 1.0), _metar("09:51", "KORD RMK AO2 P0012", 0.12), _metar("10:06", "KORD RMK AO2"),
    )]
    newest = observing.with_hour_rain(points)
    assert newest.precipitation == 3.0 and newest.time == points[-1].time
