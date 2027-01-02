"""Partner conventions and events: the catalogue, the access window, the pages."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.cons import events, profiles
from app.weather import service
from app.config import settings
from app.dwd import mosmix, observations, pollen
from app.dwd import warnings as dwd_warnings
from app.dwd.client import cache
from app.main import app
from app.models import WeatherPoint

HOUR = timedelta(hours=1)


def _today() -> date:
    return datetime.now(timezone.utc).astimezone(events.ZoneInfo("Europe/Berlin")).date()


def _entry(slug, start, end=None, **extra):
    entry = {
        "slug": slug,
        "name": slug.title(),
        "kind": extra.pop("kind", "convention"),
        "start": start,
        "end": end or start,
        "location": {"name": "Hall", "city": "Hamburg", "latitude": 53.56, "longitude": 9.98},
        "dwd": {"station_id": "10147", "warncells": ["102000000"]},
        "website": "https://example.org",
        "partner": {"tagline": "Hello", "blurb": "About us"},
    }
    entry.update(extra)
    return entry


@pytest.fixture
def catalogue(tmp_path, monkeypatch):
    """A catalogue file, re-read for each test."""

    def write(*entries):
        path = tmp_path / "events.json"
        path.write_text(json.dumps({"events": list(entries)}), encoding="utf-8")
        monkeypatch.setattr(settings.events, "file", str(path))
        events._loaded.update({"mtime": None, "path": None, "events": []})
        events.clear_cache()
        return path

    yield write
    events._loaded.update({"mtime": None, "path": None, "events": []})
    events.clear_cache()


@pytest.fixture
def forecast(monkeypatch):
    """MOSMIX for the next ``hours`` hours, mild and dry."""
    cache.clear()
    service._no_observations.clear()
    monkeypatch.setattr(pollen, "at_point", lambda *a, **k: [])
    monkeypatch.setattr(dwd_warnings, "fetch_warnings", lambda *a, **k: [])

    def no_poi(*a, **k):
        raise LookupError("no POI report")

    monkeypatch.setattr(observations, "fetch_current", no_poi)
    monkeypatch.setattr(observations, "fetch_recent", lambda *a, **k: [])
    #: ``whole_day``: from the day's first hour, as the real forecast is.
    state = {"hours": 5 * 24, "whole_day": False}

    def run(*a, **k):
        now = service.hour_now()
        if state["whole_day"]:
            now = mosmix.day_floor(now, "Europe/Berlin").astimezone(timezone.utc)
        points = [
            WeatherPoint(
                time=now + HOUR * n,
                temperature=17.0,
                humidity=60.0,
                wind_speed=2.5,
                wind_gust=5.0,
                cloud_cover=50.0,
                precipitation=0.0,
                precipitation_prob=5.0,
                weather_code=2,
            )
            for n in range(state["hours"])
        ]
        return {"points": points, "issued": now, "station_name": "HAMBURG-FU.", "extremes": {}}

    monkeypatch.setattr(mosmix, "fetch_station", run)
    monkeypatch.setattr(mosmix, "fetch_forecast", run)
    yield state
    cache.clear()


# ------------------------------------------------------------- catalogue


def test_broken_entries_are_skipped_not_fatal(catalogue):
    catalogue(
        _entry("good", "2030-01-01"),
        _entry("Bad Slug!", "2030-01-01"),
        _entry("nodate", "someday"),
        _entry("good", "2030-02-01"),  # duplicate slug
        {**_entry("noplace", "2030-01-01"), "location": {}},
    )
    assert [e.slug for e in events.catalogue()] == ["good"]


def test_only_web_links_survive(catalogue):
    catalogue(
        _entry(
            "links",
            "2030-01-01",
            website="javascript:alert(1)",
            links=[{"label": "ok", "url": "https://t.me/x"}, {"label": "no", "url": "data:x"}],
        )
    )
    event = events.get("links")
    assert event.website == ""
    assert [link.url for link in event.links] == ["https://t.me/x"]


def test_conventions_list_first_then_by_date(catalogue):
    catalogue(
        _entry("walk", "2030-01-01", kind="furwalk"),
        _entry("con-late", "2030-03-01", "2030-03-04"),
        _entry("con-early", "2030-02-01", "2030-02-04"),
        _entry("over", "2020-01-01", kind="dance"),
    )
    assert [e.slug for e in events.listed()] == ["con-early", "con-late", "walk"]


def test_conventions_get_a_travel_day_each_side(catalogue):
    catalogue(_entry("con", "2030-08-18", "2030-08-21"))
    days = events.get("con").days()
    assert [d["role"] for d in days] == ["arrival", "day", "day", "day", "day", "departure"]
    assert days[0]["date"] == date(2030, 8, 17)
    assert [d["number"] for d in days if d["role"] == "day"] == [1, 2, 3, 4]


def test_an_evening_past_midnight_is_one_event_day(catalogue):
    catalogue(_entry("dance", "2030-11-19T20:00", "2030-11-20T02:00", kind="dance"))
    event = events.get("dance")
    assert event.local_dates() == [date(2030, 11, 19)]
    lo, hi = event.core_hours(date(2030, 11, 19))
    assert (hi - lo) == timedelta(hours=6)


# ------------------------------------------------------------- access window


def test_forecast_opens_two_weeks_before_the_first_event_day(catalogue):
    catalogue(_entry("con", "2030-08-18", "2030-08-21"))
    opens = events.get("con").opens_at().astimezone(events.ZoneInfo("Europe/Berlin"))
    assert opens.date() == date(2030, 8, 4)
    assert opens.hour == 0


def test_phases_follow_the_calendar(catalogue):
    catalogue(_entry("con", "2030-08-18", "2030-08-21"))
    event = events.get("con")
    at = lambda text: datetime.fromisoformat(text).replace(tzinfo=timezone.utc)  # noqa: E731
    assert event.phase(at("2030-08-01T12:00")) == "locked"
    assert event.phase(at("2030-08-10T12:00")) == "open"
    assert event.phase(at("2030-08-19T12:00")) == "live"
    assert event.phase(at("2030-08-22T12:00")) == "past"


def test_a_locked_event_costs_no_dwd_request(catalogue, monkeypatch):
    catalogue(_entry("far", "2030-08-18", "2030-08-21"))

    def boom(*a, **k):
        raise AssertionError("asked DWD for a locked event")

    monkeypatch.setattr(mosmix, "fetch_station", boom)
    info = events.outlook(events.get("far"), "en", profiles.default())
    assert info["status"] == "locked"
    assert info["days"] == []


def test_days_beyond_the_forecast_are_long_range(catalogue, forecast):
    start = _today() + timedelta(days=3)
    catalogue(_entry("soon", start.isoformat(), (start + timedelta(days=3)).isoformat()))
    forecast["hours"] = 5 * 24
    info = events.outlook(events.get("soon"), "en", profiles.default())
    sources = [(d["role"], d["source"]) for d in info["days"]]
    assert ("day", "forecast") in sources and ("day", "longrange") in sources
    assert info["status"] == "partial"
    assert info["long_range"]["available"] is False
    assert info["long_range"]["dates"]


def test_an_event_inside_the_forecast_is_scored_per_day(catalogue, forecast):
    start = _today() + timedelta(days=2)
    catalogue(_entry("walk", f"{start.isoformat()}T13:00", f"{start.isoformat()}T17:00", kind="furwalk"))
    info = events.outlook(events.get("walk"), "en", profiles.preset("partial"))
    assert info["status"] == "forecast"
    (day,) = info["days"]
    assert day["covered"] == day["expected"] == 4
    assert day["summary"]["score"] == info["summary"]["score"]
    assert info["summary"]["band_key"]


def test_elapsed_days_of_a_live_event_are_past_not_long_range(catalogue, forecast):
    today = _today()
    catalogue(_entry("now", (today - timedelta(days=1)).isoformat(), (today + timedelta(days=1)).isoformat()))
    info = events.outlook(events.get("now"), "en", profiles.default())
    assert info["status"] == "live"
    first = info["days"][0]
    assert first["role"] == "arrival" and first["source"] == "past"
    assert info["long_range"] is None


# ------------------------------------------------------------- pages and API


def test_event_pages_and_old_addresses(catalogue, forecast, monkeypatch):
    catalogue(_entry("ef31", "2030-08-18", "2030-08-21"))
    monkeypatch.setattr(settings.site, "home_event", "ef31")
    client = TestClient(app)
    assert client.get("/e/ef31").status_code == 200
    assert client.get("/e/ef31/radar").status_code == 200
    # An unknown event is the 404 page, which names it and lists the events
    # (2026-11-24; it used to be a silent jump to the overview).
    missing = client.get("/e/nope", follow_redirects=False, headers={"accept": "text/html"})
    assert missing.status_code == 404 and "nf-cloud" in missing.text
    old = client.get("/maps", follow_redirects=False)
    assert old.headers["location"] == "/e/ef31/maps"


def test_overview_api_lists_and_scores(catalogue, forecast):
    start = _today() + timedelta(days=2)
    catalogue(
        _entry("con", start.isoformat(), (start + timedelta(days=1)).isoformat()),
        _entry("far", "2030-08-18", "2030-08-21"),
        _entry("walk", f"{start.isoformat()}T13:00", f"{start.isoformat()}T17:00", kind="furwalk"),
    )
    body = TestClient(app).get("/api/events?suit=partial").json()
    assert body["profile"]["key"] == "partial"
    assert [e["slug"] for e in body["events"]] == ["con", "far", "walk"]
    statuses = {e["slug"]: e["status"] for e in body["events"]}
    assert statuses == {"con": "forecast", "far": "locked", "walk": "forecast"}
    assert body["access_days"] == settings.events.access_days


def test_a_locked_event_page_answers_without_a_forecast(catalogue, forecast):
    catalogue(_entry("far", "2030-08-18", "2030-08-21"))
    response = TestClient(app).get("/api/summary?event=far")
    assert response.status_code == 200
    body = response.json()
    assert body["event"]["status"] == "locked"
    assert body["daily"] == [] and body["fsi"] is None


def test_an_open_event_page_carries_only_its_own_days(catalogue, forecast):
    start = _today() + timedelta(days=2)
    catalogue(_entry("con", start.isoformat(), (start + timedelta(days=1)).isoformat()))
    body = TestClient(app).get("/api/summary?event=con&suit=none").json()
    assert body["profile"]["key"] == "none"
    days = {d["date"] for d in body["event"]["days"]}
    assert {d["date"] for d in body["daily"]} <= days
    assert body["daily"], "the forecast reaches the event, so its days are there"
    assert body["event"]["summary"]["score"] is not None


def test_an_unknown_event_is_a_404(catalogue, forecast):
    catalogue(_entry("con", "2030-08-18"))
    assert TestClient(app).get("/api/summary?event=nope").status_code == 404


def test_the_weather_guide_is_served(catalogue):
    response = TestClient(app).get("/guide")
    assert response.status_code == 200
    assert 'data-lang="en"' in response.text and 'data-lang="de"' in response.text


def test_the_plain_scale_needs_no_dwd(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("the scale asked DWD")

    monkeypatch.setattr(mosmix, "fetch_forecast", boom)
    body = TestClient(app).get("/api/scale?lang=de&suit=none").json()
    assert [band["key"] for band in body["bands"]] == ["excellent", "good", "fair", "poor", "bad"]
    assert "Suit" not in body["bands"][0]["advice"]


def test_day_summaries_carry_what_to_bring_needs(catalogue, forecast):
    start = _today() + timedelta(days=2)
    catalogue(_entry("walk", f"{start.isoformat()}T13:00", f"{start.isoformat()}T17:00", kind="furwalk"))
    (day,) = events.outlook(events.get("walk"), "en", profiles.default())["days"]
    assert day["summary"]["gust_max"] == 18.0
    assert day["summary"]["cloud_mean"] == 50


# ------------------------------------------------------------- front page


def test_the_featured_convention_is_the_biggest_current_one(catalogue):
    today = _today()
    catalogue(
        _entry("small-now", (today + timedelta(days=3)).isoformat(), (today + timedelta(days=5)).isoformat(), attendance=300),
        _entry("big-now", (today + timedelta(days=6)).isoformat(), (today + timedelta(days=8)).isoformat(), attendance=4000),
        _entry("huge-later", "2030-08-18", "2030-08-21", attendance=9000),
        _entry("walk", (today + timedelta(days=1)).isoformat(), kind="furwalk", attendance=99999),
    )
    assert events.pick_featured(events.listed()).slug == "big-now"


def test_an_event_under_way_beats_a_bigger_one_ahead(catalogue):
    today = _today()
    catalogue(
        _entry("on", (today - timedelta(days=1)).isoformat(), (today + timedelta(days=1)).isoformat(), attendance=200),
        _entry("big-soon", (today + timedelta(days=4)).isoformat(), (today + timedelta(days=6)).isoformat(), attendance=4000),
    )
    assert events.pick_featured(events.listed()).slug == "on"


def test_with_nothing_current_the_biggest_ahead_is_featured(catalogue):
    catalogue(
        _entry("small", "2030-05-01", "2030-05-03", attendance=300),
        _entry("big", "2030-08-18", "2030-08-21", attendance=4000),
    )
    assert events.pick_featured(events.listed()).slug == "big"


def test_the_front_page_carries_featured_weather_and_partners(catalogue, forecast):
    start = _today() + timedelta(days=2)
    catalogue(
        _entry("con", start.isoformat(), (start + timedelta(days=1)).isoformat(), attendance=900,
               partner={"name": "Con e.V.", "tagline": "Hi"}),
        _entry("con-next-year", "2030-08-18", "2030-08-21", partner={"name": "Con e.V."}),
        _entry("walk", f"{start.isoformat()}T13:00", f"{start.isoformat()}T17:00", kind="furwalk"),
    )
    body = TestClient(app).get("/api/events").json()
    featured = body["featured"]
    assert featured["slug"] == "con"
    assert featured["now"]["score"] is not None
    assert len(featured["next_hours"]) == 24
    assert featured["by_suit"]["basis"] == "event"
    suits = featured["by_suit"]["suits"]
    # The three presets by name, and every one of the 32 outfits by its parts
    # (the figure in "What you wear" is clickable).
    assert {"fullsuit", "partial", "none"} <= set(suits)
    assert len(suits) == 3 + 32
    assert suits["body,feetpaws,handpaws,head,tail"] == suits["fullsuit"]
    assert suits["-"] == suits["none"]
    # One entry per partner, however many editions are listed.
    assert [p["name"] for p in body["partners"]] == ["Con e.V.", "Walk"]
    # The ring in "How it works": the weights the score is computed with,
    # heaviest first, adding up to the whole.
    weights = body["weights"]
    assert [w["key"] for w in weights][0] == "thermal_humidity"
    assert all(w["label"] for w in weights)
    assert abs(sum(w["weight"] for w in weights) - 1.0) < 1e-6
    assert "furcaster_url" in body["site"]


def test_a_partner_leads_to_the_forecast_of_its_next_event(catalogue, forecast):
    today = _today()
    old = _entry("con-old", (today - timedelta(days=400)).isoformat(), partner={"name": "SameCon"})
    new = _entry("con-new", (today + timedelta(days=30)).isoformat(), partner={"name": "SameCon"})
    later = _entry("con-later", (today + timedelta(days=400)).isoformat(), partner={"name": "SameCon"})
    catalogue(old, later, new)
    strip = events.partners(events.catalogue())
    assert len(strip) == 1
    assert strip[0]["page"] == "/e/con-new"


# ------------------------------------------------------------- samples, previews


def test_a_sample_previews_the_coming_days_until_its_forecast_opens(catalogue, forecast):
    today = _today()
    catalogue(
        _entry("far-con", "2030-03-17", "2030-03-21", sample=True, attendance=700),
        _entry("partner-con", "2030-08-18", "2030-08-21", attendance=5000),
        _entry("no-preview", "2030-05-01", "2030-05-02", sample=True, preview=False),
    )
    far = events.get("far-con")
    stand = far.stand_in()
    # Moved, not changed: its first own day is today, so it is under way.
    assert stand.local_dates()[0] == today
    assert len(stand.local_dates()) == len(far.local_dates())
    assert stand.phase() == "live"
    # Only a sample previews, and only while its forecast is closed.
    assert events.get("partner-con").stand_in() is None
    assert events.get("no-preview").stand_in() is None

    body = TestClient(app).get("/api/events").json()
    listed = {e["slug"]: e for e in body["events"]}
    con = listed["far-con"]
    assert con["start"].startswith("2030-03-17")  # the real dates stay
    assert con["preview"]["dates"][0] == today.isoformat()
    assert con["status"] == "live"
    assert any(d["source"] == "forecast" for d in con["days"])
    assert listed["partner-con"]["preview"] is None and listed["partner-con"]["days"] == []
    # The front page shows the preview, hour by hour for each of its days.
    featured = body["featured"]
    assert featured["slug"] == "far-con"
    assert [d["date"] for d in featured["day_hours"]] == [d["date"] for d in con["days"]]
    assert all(23 <= len(d["hours"]) <= 25 for d in featured["day_hours"])
    assert any(h["score"] is not None and h["color"] for d in featured["day_hours"] for h in d["hours"])

    page = TestClient(app).get("/api/summary?event=far-con").json()
    assert page["event"]["preview"]["dates"][0] == today.isoformat()
    assert page["event"]["status"] == "live"
    assert page["fsi_series"]


def test_a_real_con_beats_a_preview_and_a_preview_beats_a_test_entry(catalogue):
    today = _today()
    real = _entry("real", (today + timedelta(days=3)).isoformat(), (today + timedelta(days=5)).isoformat(), attendance=100)
    preview = _entry("preview", "2030-03-17", "2030-03-21", sample=True, attendance=6000)
    test = _entry("test", "+0", "+2", sample=True, attendance=9000)
    catalogue(real, preview, test)
    assert events.pick_featured(events.listed()).slug == "real"
    catalogue(preview, test)
    assert events.pick_featured(events.listed()).slug == "preview"
    catalogue(test)
    assert events.pick_featured(events.listed()).slug == "test"


def test_samples_are_never_partners(catalogue):
    catalogue(
        _entry("real", "2030-08-18", partner={"name": "Real e.V."}),
        _entry("demo", "2030-03-17", sample=True, partner={"name": "Somebody else"}),
    )
    assert [p["name"] for p in events.partners(events.catalogue())] == ["Real e.V."]


def test_a_partner_can_say_no_to_trusted_by(catalogue):
    catalogue(
        _entry("shown", "2030-08-18", partner={"name": "Shown e.V."}),
        _entry("quiet", "2030-03-17", partner={"name": "Quiet e.V.", "showcase": False}),
    )
    assert [p["name"] for p in events.partners(events.catalogue())] == ["Shown e.V."]


def test_dates_can_count_from_today(catalogue):
    today = _today()
    catalogue(
        _entry("test-con", "+0", "+3", sample=True),
        _entry("test-dance", "+1T20:00", "+2T02:00", kind="dance", sample=True),
        _entry("typo", "+x", "+2"),
    )
    con = events.get("test-con")
    assert con.local_dates() == [today + timedelta(days=n) for n in range(4)]
    assert con.phase() == "live"
    dance = events.get("test-dance")
    start = dance.start.astimezone(dance.tz)
    assert (start.date(), start.hour) == (today + timedelta(days=1), 20)
    assert dance.one_sitting and dance.local_dates() == [today + timedelta(days=1)]
    assert events.get("typo") is None


def test_not_found_is_a_page_for_browsers_and_json_for_scripts():
    client = TestClient(app)
    page = client.get("/no-such-page", headers={"accept": "text/html,application/xhtml+xml"})
    assert page.status_code == 404
    assert "text/html" in page.headers["content-type"] and "nf-cloud" in page.text
    data = client.get("/api/no-such-thing", headers={"accept": "text/html"})
    assert data.status_code == 404 and data.json() == {"detail": "Not Found"}
    asset = client.get("/no-such-picture.png", headers={"accept": "image/avif,image/webp,*/*"})
    assert asset.status_code == 404 and asset.headers["content-type"].startswith("application/json")


# ------------------------------------------------- short events (2026-11-28)


def test_a_short_event_gets_its_hours_across_midnight():
    days = [{"date": "2030-03-17", "role": "day", "number": 1,
             "from": "2030-03-17T20:00:00+01:00", "to": "2030-03-18T02:00:00+01:00"}]
    series = [
        {"time": f"2030-03-17T{h:02d}:00:00+01:00", "score": 8.0, "color": "#40ad3e", "label": "Good",
         "icon": "", "temperature": 4.0, "precipitation_prob": 10.0, "subscores": {}}
        for h in range(18, 24)
    ]
    hours = events._event_hours(days, series)
    # 20:00 to 02:00: six hours, the two after midnight beyond this forecast.
    assert len(hours) == 6
    assert [h["score"] for h in hours] == [8.0, 8.0, 8.0, 8.0, None, None]
    assert hours[0]["temperature"] == 4.0


def test_a_longer_event_keeps_its_day_rows():
    day = {"role": "day", "from": "2030-03-17T07:00:00+01:00", "to": "2030-03-17T23:00:00+01:00"}
    assert events._event_hours([dict(day, date=f"2030-03-1{i}") for i in range(7, 10)], []) == []
    assert len(events._event_hours([dict(day, date="2030-03-17")], [])) == 16


@pytest.mark.parametrize("hour", [0, 12, 22, 23])
def test_the_front_page_has_the_hours_of_a_one_day_sample(catalogue, forecast, monkeypatch, hour):
    """At any time of day: after 23:00 the event's hours have all gone by and
    show what they were. The clock is set, since a forecast that began with
    the current hour failed here every evening (2026-12-27)."""
    from zoneinfo import ZoneInfo

    clock = datetime(2029, 11, 14, hour, 20, tzinfo=ZoneInfo("Europe/Berlin")).astimezone(timezone.utc)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock.astimezone(tz)

    monkeypatch.setattr(events, "datetime", Clock)
    monkeypatch.setattr(service, "hour_now", lambda: clock.replace(minute=0))
    forecast["whole_day"] = True
    catalogue(_entry("one-day", "2030-03-17", "2030-03-17", sample=True, attendance=900, timezone="Europe/Berlin"))
    body = TestClient(app).get("/api/events").json()
    featured = body["featured"]
    assert featured["slug"] == "one-day"
    assert featured["event_hours"]
    assert len(featured["event_hours"]) == 16
    assert all(h["score"] is not None for h in featured["event_hours"])


# ------------------------------------------ when the hourly forecast opens


def test_hourly_at_counts_the_gap_the_forecast_still_has_to_cover():
    now = datetime(2030, 3, 1, 12, tzinfo=timezone.utc)
    series = [{"time": (now + timedelta(hours=h)).isoformat(), "score": 8.0} for h in range(0, 240)]
    days = [
        {"role": "arrival", "source": "longrange", "from": "2030-03-12T07:00:00+00:00"},
        {"role": "day", "source": "longrange", "from": "2030-03-13T07:00:00+00:00"},
    ]
    at = datetime.fromisoformat(events._hourly_at(days, series, now))
    # The forecast reaches 11 Mar 12:00; day one starts 13 Mar 07:00: 43 h to go.
    assert at == now + timedelta(hours=43)
    # Once an own day is in, nothing to count down.
    days[1]["source"] = "forecast"
    assert events._hourly_at(days, series, now) is None


def test_the_events_list_carries_the_opening(catalogue, forecast):
    far = (date.today() + timedelta(days=60)).isoformat()
    catalogue(_entry("later-con", far, far, attendance=900))
    body = TestClient(app).get("/api/events").json()
    con = {e["slug"]: e for e in body["events"]}["later-con"]
    assert con["status"] == "locked"
    assert datetime.fromisoformat(con["hourly_at"]) >= datetime.fromisoformat(con["opens_at"])


def test_a_resent_bot_check_form_gets_the_page(catalogue, forecast):
    # Cloudflare's check submits a form to the page; Safari sends it again on a
    # reload, which used to end in a bare "Method Not Allowed" (2026-12-04).
    client = TestClient(app, follow_redirects=False)
    html = {"accept": "text/html,application/xhtml+xml"}
    again = client.post("/climate?lang=de&__cf_chl_tk=abc", data={"x": "1"}, headers=html)
    assert again.status_code == 303 and again.headers["location"] == "/climate?lang=de"
    assert client.post("/", headers=html).headers["location"] == "/"
    # Never off the site, whatever the address looks like.
    off = client.post("http://testserver//elsewhere.example/", headers=html)
    assert off.status_code != 303 or off.headers["location"].startswith("/elsewhere")
    # Data keeps its honest 405, with or without a browser's Accept.
    assert client.post("/api/load", headers=html).status_code == 405
    assert client.post("/").status_code == 405


def test_travel_days_show_their_own_weather_not_the_whole_cons(catalogue):
    """A con with opening times: 17 August is before it, and was given all four
    days' hours, so arrival showed the con's coldest night and warmest noon."""
    catalogue(_entry("con", "2030-08-18T10:00", "2030-08-21T16:00"))
    event = events.get("con")
    for day in (date(2030, 8, 17), date(2030, 8, 22)):
        lo, hi = (at.astimezone(event.tz) for at in event.core_hours(day))
        assert (lo.date(), lo.hour, hi.hour) == (day, 7, 23)
    # Its own first day still begins with the con.
    assert event.core_hours(date(2030, 8, 18))[0] == event.start


def test_the_front_pages_now_takes_the_forecast_once_the_measurement_is_old():
    now = datetime(2030, 8, 18, 14, 29, tzinfo=timezone.utc)
    assert events._measured_long_ago("2030-08-18T15:00:00+02:00", now)
    assert not events._measured_long_ago("2030-08-18T16:00:00+02:00", now)
    assert not events._measured_long_ago(None, now)

    entry = {"time": "2030-08-18T14:00:00+00:00", "time_local": "2030-08-18T16:00:00+02:00", "score": 6.9, "label": "Okay",
             "color": "#fff", "temperature": 5.3, "weather": {"text": "Light rain"}, "precipitation_prob": 60.0}
    shown = events._now_from_forecast(entry, "en", profiles.preset("fullsuit"))
    assert shown["observed"] is False and shown["precipitation"] is None
    assert (shown["score"], shown["precipitation_prob"], shown["time"]) == (6.9, 60.0, "2030-08-18T16:00:00+02:00")
    assert shown["advice"]


@pytest.mark.parametrize("zone, first, last, hours", [
    ("Europe/Warsaw", "11:30", "13:30", 3),
    ("Asia/Kolkata", "10:00", "13:00", 4),  # 04:30 UTC: off the hour there
])
def test_an_event_off_the_hour_has_a_forecast(catalogue, forecast, zone, first, last, hours):
    """The forecast is on the hour (UTC): counted from 11:30, no hour of it
    was found and the day stayed without a forecast (2026-12-27)."""
    from zoneinfo import ZoneInfo

    day = (datetime.now(ZoneInfo(zone)) + timedelta(days=2)).date().isoformat()
    catalogue(_entry("walk", f"{day}T{first}", f"{day}T{last}", timezone=zone))
    event = events.get("walk")
    raw = service.place_forecast(event.place())
    series = service.scored_series(raw["points"], "en", profiles.default(), event.tz)
    days, overall = events.day_outlook(event, series, "en", profiles.default())
    own = next(d for d in days if d["role"] == "day")
    assert own["source"] == "forecast" and overall
    assert own["covered"] == own["expected"] == hours
