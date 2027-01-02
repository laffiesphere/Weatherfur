"""Official warnings outside Germany: CAP read as hostile input (2026-12-22)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app import worldwarn
from app.cons.places import Place
from app.worldwarn import cap, feeds, policy

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)


def _cap(identifier="A1", msg="Alert", sent="2026-12-22T10:00:00+00:00", expires="2026-12-23T10:00:00+00:00",
         event="Extreme Heat Warning", severity="Severe", area="<polygon>-38,144 -38,146 -37,146 -37,144 -38,144</polygon>",
         references="", language="en-AU", scope="Public", status="Actual", parameters="") -> bytes:
    refs = f"<references>{references}</references>" if references else ""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">
  <identifier>{identifier}</identifier><sender>test@example.org</sender><sent>{sent}</sent>
  <status>{status}</status><msgType>{msg}</msgType><scope>{scope}</scope>{refs}
  <info>
    <language>{language}</language><category>Met</category><event>{event}</event>
    <urgency>Expected</urgency><severity>{severity}</severity><certainty>Likely</certainty>
    <onset>2026-12-22T11:00:00+00:00</onset><expires>{expires}</expires>
    <senderName>Test Weather Service</senderName><headline>{event} for the test area</headline>
    <description>Very hot.
Drink water.</description><instruction>Stay inside.</instruction>
    <web>https://example.org/warning</web>{parameters}
    <area><areaDesc>Test area</areaDesc>{area}</area>
  </info>
</alert>""".encode()


def test_a_cap_alert_is_read():
    alert = cap.parse(_cap())
    info = alert["infos"][0]
    assert alert["identifier"] == "A1" and alert["msg_type"] == "alert"
    assert info["event"] == "Extreme Heat Warning" and info["severity"] == "severe"
    assert info["description"] == "Very hot.\nDrink water."
    assert cap.placeable(info) and cap.kind_of(info["event"]) == "heat"


@pytest.mark.parametrize("body", [
    b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><alert xmlns="urn:oasis:names:tc:emergency:cap:1.2"/>',
    b"<rss/>",
    b"not xml at all",
    b"<alert xmlns='urn:oasis:names:tc:emergency:cap:1.2'><identifier>x</identifier></alert>",
    b"x" * (cap.MAX_BYTES + 1),
])
def test_hostile_or_broken_documents_are_refused(body):
    with pytest.raises(cap.CapError):
        cap.parse(body)


def test_areas_by_polygon_circle_and_code():
    info = cap.parse(_cap())["infos"][0]
    area = info["areas"][0]
    assert cap.area_holds(area, -37.8, 145.0)
    assert not cap.area_holds(area, -33.9, 151.2)
    circle = cap.parse(_cap(area="<circle>-37.8,145.0 20</circle>"))["infos"][0]["areas"][0]
    assert cap.area_holds(circle, -37.9, 145.1) and not cap.area_holds(circle, -38.5, 145.0)
    coded = cap.parse(_cap(area="<geocode><valueName>AMOC-AreaCode</valueName><value>VIC_PW007</value></geocode>"))
    area = coded["infos"][0]["areas"][0]
    assert not cap.placeable(coded["infos"][0])
    assert cap.area_holds(area, 0, 0, codes=["vic_pw007"]) and not cap.area_holds(area, 0, 0, codes=["VIC_PW001"])


def test_kinds_are_whole_words_in_many_languages():
    assert cap.kind_of("Advance notice") == "other"  # "ice" is not in "notice"
    assert cap.kind_of("Aviso por Altas temperaturas") == "heat"
    assert cap.kind_of("Peringatan Dini Cuaca Hujan Lebat") == "rain"
    assert cap.kind_of("暴雨蓝色预警") == "rain"
    assert cap.kind_of("Severe Thunderstorm Warning") == "thunderstorm"
    assert cap.kind_of("Winter Weather Advisory") == "snow"
    assert cap.info_only("Sheep Grazier Warning") and not cap.info_only("Heatwave Warning")


def test_a_saws_impact_level_raises_the_severity():
    body = _cap(severity="Minor", parameters="<parameter><valueName>alertType</valueName><value>Warning Level 6</value></parameter>")
    assert cap.severity_of(cap.parse(body)["infos"][0]) == "moderate"


def test_updates_and_cancels_replace_what_they_reference():
    first = cap.parse(_cap("A1"))
    update = cap.parse(_cap("A2", msg="Update", sent="2026-12-22T11:00:00+00:00", references="test@example.org,A1,2026-12-22T10:00:00+00:00"))
    other = cap.parse(_cap("B1", event="Severe Weather Warning"))
    cancel = cap.parse(_cap("C1", msg="Cancel", references="test@example.org,B1,2026-12-22T10:00:00+00:00"))
    exercise = cap.parse(_cap("D1", status="Exercise"))
    assert [a["identifier"] for a in feeds.current([first, update, other, cancel, exercise])] == ["A2"]


def test_rss_and_atom_lists_are_read():
    rss = b"""<rss version="2.0"><channel><title>t</title><link>https://example.org</link>
      <item><title>a</title><link>https://example.org/a.xml</link><pubDate>Tue, 22 Dec 2026 10:00:00 +0000</pubDate></item>
      <item><title>b</title><link>javascript:alert(1)</link></item></channel></rss>"""
    atom = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><updated>2026-12-22T10:00:00Z</updated>
      <link rel="alternate" href="https://example.org/page"/><link type="application/cap+xml" href="https://example.org/b.xml"/></entry></feed>"""
    assert feeds.parse_index(rss) == [("https://example.org/a.xml", datetime(2026, 12, 22, 10, tzinfo=timezone.utc))]
    assert feeds.parse_index(atom)[0][0] == "https://example.org/b.xml"
    with pytest.raises(feeds.FeedError):
        feeds.parse_index(b'<!DOCTYPE x><rss/>')


def _web(pages):
    def fetch(url, max_bytes):
        if url not in pages:
            raise OSError("404")
        return pages[url]
    return fetch


def test_a_feed_is_read_once_per_file_and_old_items_are_skipped():
    feeds.reset()
    index = b"""<rss version="2.0"><channel>
      <item><link>https://example.org/new.xml</link><pubDate>Tue, 22 Dec 2026 10:00:00 +0000</pubDate></item>
      <item><link>https://example.org/old.xml</link><pubDate>Tue, 01 Dec 2026 10:00:00 +0000</pubDate></item>
      <item><link>https://example.org/gone.xml</link><pubDate>Tue, 22 Dec 2026 09:00:00 +0000</pubDate></item>
    </channel></rss>"""
    asked = []
    pages = {"https://example.org/feed": index, "https://example.org/new.xml": _cap("N1")}

    def fetch(url, max_bytes):
        asked.append(url)
        return _web(pages)(url, max_bytes)

    result = feeds.read_feed("https://example.org/feed", now=NOW, fetch=fetch)
    assert [a["identifier"] for a in result["alerts"]] == ["N1"]
    assert result["unreadable"] == 1 and "https://example.org/old.xml" not in asked
    asked.clear()
    feeds.read_feed("https://example.org/feed", now=NOW, fetch=fetch)
    assert asked == ["https://example.org/feed"]  # the files are not fetched again
    feeds.reset()


def _place(country, lat=-37.81, lon=144.96, codes=()):
    return Place(name="Melbourne", latitude=lat, longitude=lon, timezone="Australia/Melbourne", station_id="",
                 country=country, warn_codes=tuple(codes))


def test_warnings_for_a_place(monkeypatch):
    alerts = [
        {**cap.parse(_cap("A1")), "url": "https://example.org/a1.xml"},
        {**cap.parse(_cap("E1", expires="2026-12-22T11:00:00+00:00")), "url": "x"},
        {**cap.parse(_cap("F1", area="<polygon>10,10 10,11 11,11 11,10 10,10</polygon>")), "url": "x"},
    ]
    country = policy.Country("XX", "Test Service", feeds=("https://example.org/feed",), home="https://example.org")
    monkeypatch.setitem(policy.COUNTRIES, "XX", country)
    monkeypatch.setattr(feeds, "alerts_for", lambda c, wait=0: {"alerts": alerts, "feeds": [{"ok": True}]})
    found, scope = worldwarn.for_place(_place("XX"), "en", now=NOW)
    assert scope == "Melbourne"
    assert [w.headline for w in found] == ["Extreme Heat Warning for the test area"]
    warning = found[0]
    assert warning.issuer == "Test Weather Service" and warning.web == "https://example.org/warning"
    assert warning.severity == "severe" and warning.kind == "heat" and warning.source == "cap"
    assert warning.sent == datetime(2026, 12, 22, 10, tzinfo=timezone.utc) and warning.language == "en-au"


def test_code_only_feeds_need_the_events_codes(monkeypatch):
    coded = {**cap.parse(_cap(area="<geocode><valueName>AMOC-AreaCode</valueName><value>VIC_PW007</value></geocode>")), "url": "x"}
    monkeypatch.setattr(feeds, "alerts_for", lambda c, wait=0: {"alerts": [coded], "feeds": [{"ok": True}]})
    assert worldwarn.for_place(_place("AU"), "en", now=NOW) == ([], None)  # silence is not "none"
    found, scope = worldwarn.for_place(_place("AU", codes=["VIC_PW007"]), "en", now=NOW)
    assert scope == "Melbourne" and len(found) == 1


def test_germany_japan_and_unknown_countries_are_not_read_here():
    assert worldwarn.for_place(_place("DE"), "en", now=NOW) == ([], None)
    # Japan without its municipality code: nothing can be looked up.
    assert worldwarn.for_place(_place("JP"), "en", now=NOW) == ([], None)
    assert worldwarn.for_place(_place("ZZ"), "en", now=NOW) == ([], None)


def test_the_weather_laws_are_known():
    assert policy.mode_of("US") == {"mode": "full", "note": ""}
    assert policy.mode_of("JP")["mode"] == "relay" and "unchanged" in policy.mode_of("JP")["note"]
    assert policy.mode_of("CN")["mode"] == "none"
    assert policy.mode_of("TW")["mode"] == "official"


# ---------------------------------------------------------------- the freshness check


def test_freshness_catches_a_model_that_only_answers_with_nulls():
    from app.weather import freshness
    from app.providers import catalogue

    model = catalogue.get("gfs")
    now = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)
    times = [(now + timedelta(hours=h - 12)).strftime("%Y-%m-%dT%H:00") for h in range(48)]

    def dead(url, params=None):
        if "meta.json" in url:
            return {"last_run_initialisation_time": (now - timedelta(days=50)).timestamp(), "data_end_time": now.timestamp() - 1}
        return {"hourly": {"time": times, "temperature_2m": [1.0] * 10 + [None] * 38}}

    row = freshness.check_model(model, now=now, get=dead)
    assert any("nothing from now on" in p for p in row["problems"])
    assert any("last run" in p for p in row["problems"]) and any("ends in the past" in p for p in row["problems"])

    def alive(url, params=None):
        if "meta.json" in url:
            return {"last_run_initialisation_time": now.timestamp() - 3600, "data_end_time": now.timestamp() + 86400}
        return {"hourly": {"time": times, "temperature_2m": [1.0] * 48}}

    assert freshness.check_model(model, now=now, get=alive)["problems"] == []


def test_freshness_catches_a_moved_feed_and_dead_files(monkeypatch):
    from app.weather import freshness

    monkeypatch.setattr(freshness, "PAUSE_S", 0)
    monkeypatch.setattr(policy, "COUNTRIES", {"CL": policy.Country("CL", "DMC", feeds=("https://old.example/rss",))})
    index = b"""<rss version="2.0"><channel><item><link>https://old.example/a.xml</link>
      <pubDate>Tue, 22 Dec 2026 10:00:00 +0000</pubDate></item></channel></rss>"""

    def get(url, max_bytes):
        if url == "https://old.example/rss":
            return index
        raise OSError("404")

    register = {"sources": [{"source": {"sourceId": "cl-meteo-es", "capAlertFeed": "https://new.example/rss",
                                        "capAlertFeedStatus": "operating"}}]}
    [row] = freshness.check_warnings(get_bytes=get, register=register, now=NOW)
    assert any("another feed" in p for p in row["problems"])
    assert any("newest CAP files" in p for p in row["problems"])


# ---------------------------------------------------------------- local laws, enforced (2026-12-22)


def test_what_each_country_may_be_shown():
    assert all(policy.allows("US", what) for what in ("forecast", "stitch", "words", "maps", "longrange"))
    assert policy.allows("JP", "forecast") and policy.allows("JP", "maps")
    assert not any(policy.allows("JP", what) for what in ("stitch", "words", "longrange"))
    for code in ("CN", "TW"):
        assert not any(policy.allows(code, what) for what in policy.SHOWS["full"])
        assert policy.mode_of(code)["forecast_home"].startswith("https://")


def test_our_own_words_are_left_out_where_they_would_be_a_forecast():
    from app.weather import service

    payload = {"fsi": {"score": 7, "verdict": {"headline": "Bright and mild"}},
               "daily": [{"date": "x", "verdict": {}, "day_parts": [{"part": "morning", "verdict": {}}]}]}
    assert service.respect_law(payload, "US")["fsi"]["verdict"]
    out = service.respect_law(payload, "JP")
    assert out == {"fsi": {"score": 7}, "daily": [{"date": "x", "day_parts": [{"part": "morning"}]}]}


def test_a_feed_that_failed_too_long_ago_passes_nothing_on(monkeypatch):
    country = policy.country("AU")
    monkeypatch.setattr(feeds, "alerts_for", lambda c, wait=0: {
        "alerts": [cap.parse(_cap(area="<geocode><valueName>AMOC</valueName><value>VIC_ME001</value></geocode>"))],
        "feeds": [{"ok": False}], "at": NOW.timestamp(), "stale_since": NOW.timestamp() - 3600})
    place = Place("Melbourne", -37.81, 144.96, "Australia/Melbourne", "", country="AU", warn_codes=("VIC_ME001",))
    assert worldwarn._from_cap(place, country, "en", NOW) == ([], None)


def test_a_feed_can_be_narrowed_to_one_issuer_and_read_slowly(monkeypatch):
    feeds.reset()
    feeds._files._data.clear()
    listing = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><updated>2026-12-22T10:00:00Z</updated><link href="https://x.test/Capstorage/CWA/2026/wind/a.cap"/></entry>
<entry><updated>2026-12-22T10:00:00Z</updated><link href="https://x.test/Capstorage/WRA/2026/dam/b.cap"/></entry>
<entry><updated>2026-12-22T10:00:00Z</updated><link href="https://x.test/Capstorage/CWA/2026/Earthquake/c.cap"/></entry>
</feed>"""
    asked, slept = [], []
    monkeypatch.setattr(feeds.time, "sleep", lambda s: slept.append(s))

    def fetch(url, limit):
        asked.append(url)
        return listing if url.endswith("feed") else _cap(identifier=url)

    keep = policy.country("TW").extra["keep"]
    out = feeds.read_feed("https://x.test/feed", now=NOW, fetch=fetch, keep=keep, pace_s=3.5)
    assert asked == ["https://x.test/feed", "https://x.test/Capstorage/CWA/2026/wind/a.cap"]
    assert slept == [3.5] and out["recent"] == 1


JMA_LIST = b"""<?xml version="1.0" encoding="utf-8"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>t</title><updated>2026-12-22T10:00:00Z</updated>
<link type="application/xml" href="https://www.data.jma.go.jp/developer/xml/data/20261222100000_0_VPWW54_130000.xml"/></entry>
<entry><title>t</title><updated>2026-12-22T09:00:00Z</updated>
<link type="application/xml" href="https://www.data.jma.go.jp/developer/xml/data/20261222090000_0_VPWW54_130000.xml"/></entry>
<entry><title>t</title><updated>2026-12-22T09:00:00Z</updated>
<link type="application/xml" href="https://www.data.jma.go.jp/developer/xml/data/20261222090000_0_VPWW53_130000.xml"/></entry>
</feed>"""

JMA_REPORT = """<?xml version="1.0" encoding="UTF-8"?>
<Report xmlns="http://xml.kishou.go.jp/jmaxml1/" xmlns:jmx_ib="http://xml.kishou.go.jp/jmaxml1/informationBasis1/">
<Control><Title>気象警報・注意報（Ｈ２７）</Title><PublishingOffice>気象庁</PublishingOffice></Control>
<jmx_ib:Head><jmx_ib:Title>東京都気象警報・注意報</jmx_ib:Title><jmx_ib:ReportDateTime>2026-12-22T19:00:00+09:00</jmx_ib:ReportDateTime></jmx_ib:Head>
<Body xmlns="http://xml.kishou.go.jp/jmaxml1/body/meteorology1/">
<Warning type="気象警報・注意報（市町村等）">
<Item><Kind><Name>大雨警報</Name><Status>発表</Status></Kind><Kind><Name>雷注意報</Name><Status>継続</Status></Kind>
<Kind><Name>濃霧注意報</Name><Status>解除</Status></Kind><Area><Name>千代田区</Name><Code>1310100</Code></Area></Item>
<Item><Kind><Status>発表警報・注意報はなし</Status></Kind><Area><Name>八王子市</Name><Code>1320100</Code></Area></Item>
</Warning></Body></Report>""".encode()


def test_jma_reports_are_read_by_municipality():
    from app.worldwarn import jma

    newest = jma.parse_list(JMA_LIST)
    assert newest == {"130000": "https://www.data.jma.go.jp/developer/xml/data/20261222100000_0_VPWW54_130000.xml"}
    report = jma.parse_report(JMA_REPORT)
    assert report["areas"]["1310100"] == {"name": "千代田区", "kinds": ["大雨警報", "雷注意報"]}
    assert report["areas"]["1320100"]["kinds"] == []
    assert report["sent"].isoformat() == "2026-12-22T19:00:00+09:00"
    assert jma.english("大雨警報") == ("Heavy Rain Warning", 2)
    assert jma.english("大雨特別警報") == ("Heavy Rain Emergency Warning", 4)
    with pytest.raises(feeds.FeedError):
        jma.parse_list(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><feed/>')


def test_japan_passes_jmas_warnings_on_as_jma_names_them(monkeypatch):
    from app.worldwarn import jma

    jma.reset()
    bodies = {jma.FEED: JMA_LIST, jma.FEED_LONG: JMA_LIST}
    jma.refresh(fetch=lambda url, limit: bodies.get(url, JMA_REPORT))
    place = Place("Tokyo", 35.69, 139.75, "Asia/Tokyo", "", country="JP", warn_codes=("1310100",))
    found, scope = worldwarn.for_place(place, "en", now=NOW)
    assert scope == "Tokyo"
    assert [(w.event, w.event_en, w.severity) for w in found] == [
        ("大雨警報", "Heavy Rain Warning", "moderate"), ("雷注意報", "Thunderstorm Advisory", "minor")]
    assert found[0].issuer.startswith("Japan Meteorological Agency") and "1310100" in found[0].web
    # A municipality no report holds: not known, so not "none".
    other = Place("Naha", 26.2, 127.7, "Asia/Tokyo", "", country="JP", warn_codes=("4720100",))
    assert worldwarn.for_place(other, "en", now=NOW) == ([], None)
    jma.reset()


# ---------------------------------------------------------------- area codes from coordinates (2026-12-22)


@pytest.mark.parametrize("village, geocode", [
    ("63000020001", "6300200"),  # Taipei, Xinyi: a special municipality
    ("67000170005", "6701700"),  # Tainan, Beimen
    ("10007240003", "1000724"),  # Changhua County, Dacheng
    ("10013240003", "1001324"),  # Pingtung County, Manzhou
    ("bad", ""),
])
def test_taiwan_village_codes_become_cwa_geocodes(village, geocode):
    from app.worldwarn import areas

    assert areas.taiwan_geocode(village) == geocode


def test_japan_codes_follow_jmas_own_list():
    from app.worldwarn import areas

    def report(*codes):
        return {"areas": {c: {"name": c, "kinds": []} for c in codes}, "sent": None, "office": "", "link": "x"}

    reports = {"130000": report("1310100", "1320100"), "140000": report("1410011", "1410012", "1413000"),
               "270000": report("2710000", "2714000"), "280000": report("2811000")}
    assert areas.japan_codes("13101", reports) == ["1310100"]  # a Tokyo ward is its own
    assert areas.japan_codes("27127", reports) == ["2710000"]  # Osaka's Kita-ku is Osaka
    assert areas.japan_codes("27141", reports) == ["2714000"]  # Sakai's ward is Sakai
    assert areas.japan_codes("14101", reports) == ["1410011", "1410012"]  # Yokohama: both parts
    assert areas.japan_codes("14131", reports) == ["1413000"]  # Kawasaki
    assert areas.japan_codes("28110", reports) == ["2811000"]  # Kobe lists its wards
    assert areas.japan_codes("13201", reports) == ["1320100"]
    assert areas.japan_codes("99201", reports) == []


def test_china_keeps_county_city_and_province():
    from app.worldwarn import areas

    assert areas.china_codes("310101") == ["310101000000", "310100000000", "310000000000"]
    assert areas.china_codes("x") == []


def test_australia_takes_the_nearest_bom_place_and_its_districts():
    from app.worldwarn import areas

    rows = [
        {"AAC": "VIC_PT042", "PT_NAME": "Melbourne", "LAT": "-37.8136", "LON": "144.9631", "LAND_FLAG": "1",
         "AAC_PW": "VIC_PW007", "AAC_FW": "VIC_FW007", "AAC_ME": "VIC_ME001 VIC_ME004"},
        {"AAC": "VIC_PT001", "PT_NAME": "Aireys Inlet", "LAT": "-38.4583", "LON": "144.0883", "LAND_FLAG": "1",
         "AAC_PW": "VIC_PW007", "AAC_FW": "VIC_FW007", "AAC_ME": ""},
        {"AAC": "VIC_PT999", "PT_NAME": "At sea", "LAT": "-37.80", "LON": "144.96", "LAND_FLAG": "0",
         "AAC_PW": "", "AAC_FW": "", "AAC_ME": ""},
    ]
    found = areas.australia_codes(rows, -37.80, 144.97)
    assert found["codes"] == ["VIC_PT042", "VIC_PW007", "VIC_FW007", "VIC_ME001", "VIC_ME004"]
    assert areas.australia_codes(rows, -25.0, 133.0)["codes"] == []  # nothing within 60 km


def test_a_dbase_table_is_read():
    import struct

    from app.worldwarn import areas

    fields = [(b"AAC", 9), (b"LAT", 6)]
    header = 32 + 32 * len(fields) + 1
    record = 1 + sum(n for _, n in fields)
    head = struct.pack("<BBBBIHH20x", 3, 126, 1, 1, 2, header, record)
    for name, size in fields:
        head += name.ljust(11, b"\0") + b"C" + b"\0" * 4 + bytes([size]) + b"\0" * 15
    head += b"\r"
    rows = b" VIC_PT042-37.81" + b"*NSW_PT001-33.86"
    assert areas.read_dbf(head + rows) == [{"AAC": "VIC_PT042", "LAT": "-37.81"}]


def test_codes_found_before_serve_an_event_without_its_own(monkeypatch):
    from app.worldwarn import areas

    areas.reset()
    monkeypatch.setattr(areas, "_file", lambda: None)
    monkeypatch.setitem(areas.FINDERS, "AU", lambda lat, lon: {"codes": ["VIC_ME001"], "label": "Melbourne"})
    assert areas.known(-37.81, 144.96, "AU") is None  # asked in the background now
    for _ in range(100):
        if areas.known(-37.81, 144.96, "AU"):
            break
        import time
        time.sleep(0.02)
    assert areas.known(-37.81, 144.96, "AU") == ("VIC_ME001",)
    assert areas.known(48.2, 16.37, "AT") is None  # Austria needs none
    place = Place("Melbourne", -37.81, 144.96, "Australia/Melbourne", "", country="AU")
    assert worldwarn._codes(place, "AU") == ("VIC_ME001",)
    own = Place("Melbourne", -37.81, 144.96, "Australia/Melbourne", "", country="AU", warn_codes=("VIC_PW007",))
    assert worldwarn._codes(own, "AU") == ("VIC_PW007",)
    areas.reset()


def test_a_list_whose_files_are_gone_is_not_no_warnings(monkeypatch):
    def look(unreadable):
        monkeypatch.setattr(feeds, "alerts_for", lambda c, wait=0: {
            "alerts": [], "feeds": [{"ok": True, "recent": 10, "unreadable": unreadable, "left": 0}]})
        return worldwarn.for_place(_place("ZA"), "en", now=NOW)

    assert look(10) == ([], None) and look(1) == ([], "Melbourne")


def test_a_warning_file_is_fetched_once_even_across_a_restart(monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr(feeds, "_kept_directory", lambda: tmp_path / "warning_files")
    monkeypatch.setattr(feeds, "_get", lambda url, m: asked.append(url) or (b"<html/>" if "broken" in url else _cap()))
    for _ in range(2):
        assert feeds._read_file("https://example.org/a.xml", feeds._get)["identifier"] == "A1"
        assert feeds._read_file("https://example.org/broken.xml", feeds._get) is None
    assert asked.count("https://example.org/a.xml") == 1 and asked.count("https://example.org/broken.xml") == 2
    feeds._drop_old_files()
    assert len(list((tmp_path / "warning_files").iterdir())) == 1
