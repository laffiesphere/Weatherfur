"""The widget's crystal ball (app/longrange/span.py, embed._embed_crystal;
2026-11-29): Europe only, for a range the forecast does not reach yet."""

from datetime import date, datetime, timedelta, timezone

from app.routes import embed
from app.longrange import span as lr_span


def _payload(status="pending", ranged=True, days_ahead=60, tz="Europe/Berlin"):
    start = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0) + timedelta(days=days_ahead)
    return {
        "status": status,
        "timezone": tz,
        "window": {"ranged": ranged, "start": start.isoformat(), "end": (start + timedelta(days=3)).isoformat()},
    }


def _lr(**extra):
    week = {
        "from": "2027-02-01", "to": "2027-02-03", "basis": "ec46_far", "confidence": "low",
        "climate": {"temp_max": 4.2, "temp_min": -1.0, "median": 7.1, "label": "Good", "color": "#7cc243", "p_wet_day": 0.4},
        "outlook": {"temp_max": 5.6, "temp_min": 0.1, "median": 7.4, "label": "Good", "color": "#7cc243", "band_key": "good", "p_wet_day": 0.3},
        "anomaly": {"temperature_k": 1.3, "p_warmer": 0.7, "p_wetter": 0.35},
        "tendency": {"temperature": "warmer", "rain": "drier"},
    }
    out = {"available": True, "preparing": False, "tier": "super_crystal_ball", "weeks": [week],
           "climate": {"years": [1996, 2025]}, "credits": ["Climate: ERA5"]}
    out.update(extra)
    return out


def test_europe_is_a_box_round_it():
    assert lr_span.in_europe(53.56, 9.98)  # Hamburg
    assert lr_span.in_europe(64.1, -21.9)  # Reykjavík
    assert not lr_span.in_europe(41.98, -87.86)  # Rosemont
    assert not lr_span.in_europe(35.68, 139.69)  # Tokyo


def test_a_span_is_shaped_like_an_event():
    start = datetime(2027, 2, 1, 10, tzinfo=timezone.utc)
    span = lr_span.Span(53.56, 9.98, "Europe/Berlin", start, start + timedelta(days=2))
    assert span.local_dates() == [date(2027, 2, 1), date(2027, 2, 2), date(2027, 2, 3)]
    lo, hi = span.core_hours(date(2027, 2, 2))
    assert lo.hour == 7 and hi.hour == 23
    # The first day starts at the range's own start, not at seven.
    assert span.core_hours(date(2027, 2, 1))[0] == start


def test_only_a_pending_range_gets_one():
    assert embed._embed_crystal(_payload(status="complete"), None, 53.56, 9.98, "en") is None
    assert embed._embed_crystal(_payload(ranged=False), None, 53.56, 9.98, "en") is None


def test_outside_europe_says_so(monkeypatch):
    called = []
    monkeypatch.setattr(lr_span, "outlook", lambda *a, **k: called.append(1) or _lr())
    body = embed._embed_crystal(_payload(tz="America/Chicago"), None, 41.98, -87.86, "en")
    assert body == {"available": False, "outside": True}
    assert not called


def test_a_place_in_europe_gets_typical_temperatures_and_ecmwf_leans(monkeypatch):
    monkeypatch.setattr(lr_span, "outlook", lambda *a, **k: _lr())
    body = embed._embed_crystal(_payload(), None, 53.56, 9.98, "en")
    assert body["available"] and body["years"] == [1996, 2025]
    week = body["weeks"][0]
    assert week["typical"]["high_c"] == 4.2 and week["typical"]["low_c"] == -1.0
    assert week["outlook"]["high_c"] == 5.6
    assert week["temperature"] == "warmer" and week["rain"] == "drier"
    assert week["anomaly_k"] == 1.3


def test_a_new_place_is_prepared_in_the_background(monkeypatch):
    started = []
    monkeypatch.setattr(lr_span, "_missing", lambda span: ["ec46", "seas5", "climate"])
    monkeypatch.setattr(lr_span, "_fetch", lambda span, kinds: started.append(kinds))
    monkeypatch.setattr(lr_span, "_running", {})
    start = datetime.now(timezone.utc) + timedelta(days=60)
    span = lr_span.Span(48.14, 11.58, "Europe/Berlin", start, start + timedelta(days=2))
    out = lr_span.outlook(span, None, "en")
    assert out["preparing"] and not out["available"]
    for thread in list(lr_span._running.values()):
        thread.join(timeout=2)
    assert started == [["ec46", "seas5", "climate"]]


def test_the_widget_sizes_the_hours_sky_itself():
    """The widget does not load style.css, so the icon chart.js draws needs its
    size in embed.css; without it the picture filled the card (2026-12-26)."""
    from pathlib import Path

    css = (Path(__file__).resolve().parent.parent / "static" / "embed.css").read_text(encoding="utf-8")
    rule = css.split(".sky-img {", 1)[1].split("}", 1)[0]
    assert "width: 1.2em" in rule and "height: 1.2em" in rule
