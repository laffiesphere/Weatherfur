"""The long-range outlook: regime chart reading, NAO, the tilted climate."""

from __future__ import annotations

import gzip
import io
import json
from datetime import date, datetime, timedelta

import pytest

from app.cons import events, profiles
from app.longrange import climate as clim
from app.longrange import nao, outlook, regimes, state
import app.longrange as longrange


# ---------------------------------------------------------------- regimes


def _chart(shares, pitch=40.8, x0=134, top=350, bottom=1313):
    """A chart drawn like ECMWF's: a frame, one stacked bar per day, the
    first and last cut by the frame, thin lines between segments."""
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (2000, 1800), "white")
    draw = ImageDraw.Draw(image)
    x1 = int(x0 + pitch * (len(shares) - 1))
    draw.rectangle([x0, top - 2, x1 + 1, 1410], outline="black", width=2)
    order = ["nao_plus", "blocking", "nao_minus", "atlantic_ridge", "none"]
    for n, day in enumerate(shares):
        centre = x0 + n * pitch
        left, right = max(x0 + 2, int(centre - 17)), min(x1 - 1, int(centre + 17))
        y = bottom
        for name in order:
            height = (bottom - top) * day.get(name, 0.0)
            if height <= 0:
                continue
            draw.rectangle([left, int(y - height), right, int(y)], fill=regimes.COLOURS[name])
            draw.line([left, int(y - height), right, int(y - height)], fill=(80, 80, 80), width=1)
            y -= height
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def test_regime_chart_is_read_day_by_day():
    days = []
    for n in range(46):
        a = (n % 5) / 10
        days.append({"nao_plus": a, "blocking": 0.4 - a / 2, "nao_minus": 0.2, "atlantic_ridge": 0.1, "none": 0.3 - a / 2})
    read = regimes.from_chart({"image": _chart(days), "base_time": "2026-11-20T00:00:00Z"})
    assert len(read["days"]) == 46
    assert read["days"][0]["date"] == "2026-11-20" and read["days"][-1]["date"] == "2027-01-04"
    for got, want in zip(read["days"], days):
        for name in regimes.REGIMES:
            assert got[name] == pytest.approx(want[name], abs=0.03)


def test_a_picture_that_is_not_the_chart_is_refused():
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (800, 600), "white").save(out, "PNG")
    with pytest.raises(regimes.ChartError):
        regimes.read(out.getvalue())


def test_regimes_over_dates_need_every_date():
    forecast = {
        "base_time": "x",
        "days": [
            {"date": "2026-12-01", "nao_plus": 0.6, "nao_minus": 0.1, "blocking": 0.1, "atlantic_ridge": 0.1, "none": 0.1},
            {"date": "2026-12-02", "nao_plus": 0.4, "nao_minus": 0.1, "blocking": 0.3, "atlantic_ridge": 0.1, "none": 0.1},
        ],
    }
    both = regimes.over(forecast, [date(2026, 12, 1), date(2026, 12, 2)])
    assert both["leading"] == "nao_plus" and both["shares"]["nao_plus"] == pytest.approx(0.5)
    assert both["clear"] is True
    assert regimes.over(forecast, [date(2026, 12, 2), date(2026, 12, 3)]) is None


# ---------------------------------------------------------------- NAO


def _nao_climate():
    daily = {str(d): [1005.0, 10.0, 1020.0, 5.0, 1.5] for d in range(1, 366)}
    monthly = {str(m): [4.0, 2.0, 1.4] for m in range(1, 13)}
    return {"years": [1991, 2020], "daily": daily, "monthly": monthly}


def test_nao_index_is_azores_minus_iceland_normalised():
    climate = _nao_climate()
    # Azores one sigma high, Iceland one sigma low: (1 - -1) / 1.5
    assert nao._index(climate, date(2026, 12, 1), 995.0, 1025.0) == pytest.approx(2 / 1.5)
    assert nao.phase(0.6) == "positive" and nao.phase(-0.6) == "negative" and nao.phase(0.1) == "neutral"


def test_nao_over_prefers_members_then_months():
    ec46 = {"days": [{"date": "2026-12-01", "members": [1.0, 0.8, -0.2, 1.2]}]}
    seas5 = {"months": [{"month": "2026-12", "index": -0.7}, {"month": "2027-01", "index": 0.1}]}
    near = nao.over(ec46, seas5, [date(2026, 12, 1)])
    assert near["basis"] == "ec46" and near["phase"] == "positive" and near["p_positive"] == 0.75
    far = nao.over(ec46, seas5, [date(2026, 12, 20)])
    assert far["basis"] == "seas5" and far["phase"] == "negative"
    assert nao.over(ec46, seas5, [date(2027, 5, 1)]) is None


# ---------------------------------------------------------------- outlook


@pytest.fixture
def far_event(tmp_path, monkeypatch):
    """An event 20 days ahead in a catalogue of its own."""
    today = datetime.now().date()
    start = today + timedelta(days=20)
    catalogue = {
        "events": [
            {
                "slug": "far-con",
                "name": "Far Con",
                "tier": "convention",
                "kind": "convention",
                "start": start.isoformat(),
                "end": (start + timedelta(days=1)).isoformat(),
                "timezone": "Europe/Berlin",
                "location": {"name": "Hall", "city": "Hamburg", "country": "DE", "latitude": 53.56, "longitude": 9.99},
                "dwd": {"station_id": "10147", "station_name": "Hamburg"},
                "website": "https://example.org",
            }
        ]
    }
    path = tmp_path / "events.json"
    path.write_text(json.dumps(catalogue))
    monkeypatch.setattr(events.settings.events, "file", str(path))
    events.clear_cache()
    state.reset()
    yield events.get("far-con")
    events.clear_cache()
    state.reset()


def _store_climate(event, wet_years):
    """Synthetic ERA5: every year the same mild day, rain at noon in
    ``wet_years`` only."""
    window = clim.Window.around(event.latitude, event.longitude, event.timezone, [d["date"] for d in event.days()])
    years = {}
    for year in range(clim.FIRST_YEAR, clim.last_year() + 1):
        lo, hi = window.span(year)
        times, cols = [], {k: [] for k in ("t", "td", "rh", "rain", "wind", "gust", "sw", "cloud", "code")}
        at = datetime(lo.year, lo.month, lo.day)
        while at < datetime(hi.year, hi.month, hi.day) + timedelta(days=1):
            times.append(at.strftime("%Y-%m-%dT%H:%M"))
            cols["t"].append(14.0 + (4 if 10 <= at.hour <= 17 else 0))
            cols["td"].append(8.0)
            cols["rh"].append(None)
            cols["rain"].append(2.0 if year in wet_years and at.hour == 12 else 0.0)
            cols["wind"].append(3.0)
            cols["gust"].append(6.0)
            cols["sw"].append(300.0 if 8 <= at.hour <= 17 else 0.0)
            cols["cloud"].append(50.0)
            cols["code"].append(61 if year in wet_years and at.hour == 12 else 2)
            at += timedelta(hours=1)
        years[str(year)] = {"time": times, **cols}
    path = clim._file(window)
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        json.dump({"latitude": window.latitude, "longitude": window.longitude, "timezone": window.tz, "years": years}, handle)


def _store_ec46(event, t_anom, p_wet):
    today = datetime.now(event.tz).date()
    monday = today - timedelta(days=today.weekday())
    weeks = [
        {"time": (monday + timedelta(weeks=n)).isoformat(), "t_anom": t_anom, "p_t_gt0": 80 if t_anom > 0 else 20,
         "p_rain_gt0": p_wet * 100, "mslp_anom": -2.0, "t_efi": 0.1}
        for n in range(7)
    ]
    state.put("ec46", state.place_key(event.latitude, event.longitude), {"weeks": weeks})


def test_without_a_climate_the_outlook_is_preparing(far_event):
    info = longrange.status(far_event, longrange.page_days(far_event))
    assert info["available"] is False and info["preparing"] is True
    assert info["dates"][0] == far_event.days()[0]["date"].isoformat()


def test_warmer_and_wetter_forecast_tilts_the_climate(far_event):
    _store_climate(far_event, wet_years=set(range(clim.FIRST_YEAR, clim.last_year() + 1, 2)))
    days = longrange.page_days(far_event)
    _store_ec46(far_event, t_anom=0.0, p_wet=0.5)
    plain = longrange.status(far_event, days, profiles.parse("fullsuit"))
    assert plain["available"] is True
    assert len(plain["weeks"]) == 1  # four days are one look, not four
    first = plain["weeks"][0]
    assert first["basis"].startswith("ec46")
    assert first["outlook"]["temp_max"] == pytest.approx(first["climate"]["temp_max"])

    outlook._cache.clear()
    _store_ec46(far_event, t_anom=3.0, p_wet=0.9)
    tilted = longrange.status(far_event, days, profiles.parse("fullsuit"))
    day = tilted["weeks"][0]
    assert day["outlook"]["temp_max"] == pytest.approx(day["climate"]["temp_max"] + 3.0)
    assert day["outlook"]["p_wet_day"] > day["climate"]["p_wet_day"]
    assert day["tendency"] == {"temperature": "warmer", "rain": "wetter"}
    # Warmer and wetter is worse in a suit.
    assert day["shift"] <= 0


def test_locked_event_page_carries_the_outlook(far_event):
    _store_climate(far_event, wet_years=set())
    info = events.outlook(far_event, "en", profiles.default())
    assert info["status"] == "locked"
    assert info["long_range"]["available"] is True
    week = info["long_range"]["weeks"][0]
    assert {d["role"] for d in week["days"]} >= {"arrival", "day", "departure"}
    assert info["long_range"]["tier"] == "crystal_ball"


def test_days_are_looked_at_a_week_at_a_time():
    days = [{"date": str(n)} for n in range(9)]
    assert [len(w) for w in outlook.weeks_of(days)] == [5, 4]
    assert [len(w) for w in outlook.weeks_of(days[:7])] == [7]
    assert [len(w) for w in outlook.weeks_of([{"date": str(n)} for n in range(15)])] == [5, 5, 5]
    assert outlook.weeks_of([]) == []


def test_tier_by_distance_to_the_first_day(far_event):
    first = far_event.local_dates()[0]
    assert longrange.tier(far_event, first - timedelta(days=10)) == "long_range"
    assert longrange.tier(far_event, first - timedelta(days=20)) == "crystal_ball"
    assert longrange.tier(far_event, first - timedelta(days=45)) == "super_crystal_ball"
