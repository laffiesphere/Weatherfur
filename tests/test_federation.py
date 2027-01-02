"""The hub and the instances it lists (phase 3, 2026-11-24).

A fake instance runs on a real local HTTP server, and misbehaves on purpose:
redirects, floods, dribbles, compresses, lies about its pictures, writes
markup and control characters into its names, links to javascript:, offers
fifty-odd events, takes its consent back, and goes away. The hub must keep
standing, keep its last good list, and show nothing the admin has not said
yes to. The address guard is tested on its own with made-up DNS answers,
since a test cannot own a public address.
"""

from __future__ import annotations

import gzip
import io
import json
import socket
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import content
from app.cons import events, instance
from app.hub import federation
from app.config import settings
from app.main import app
from tests.test_admin import W, admin_client, catalogue  # noqa: F401 - fixture

# ---------------------------------------------------------------- a fake instance


def _webp(size=(64, 64), colour=(200, 40, 90)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, "WEBP")
    return out.getvalue()


def _png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (32, 32), (0, 0, 0)).save(out, "PNG")
    return out.getvalue()


def _day(offset: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=offset)).date().isoformat()


class Fake:
    """An instance that answers whatever the test tells it to."""

    def __init__(self) -> None:
        self.routes: Dict[str, Callable[[BaseHTTPRequestHandler], None]] = {}
        self.hits: Dict[str, int] = {}
        self.last_headers: Dict[str, str] = {}
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):  # noqa: N802
                fake.hits[self.path] = fake.hits.get(self.path, 0) + 1
                fake.last_headers = {k.lower(): v for k, v in self.headers.items()}
                route = fake.routes.get(self.path)
                if route is None:
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                try:
                    route(self)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def json(self, path: str, payload: Any, *, headers: Dict[str, str] | None = None, raw: bytes | None = None):
        body = raw if raw is not None else json.dumps(payload).encode()

        def route(h):
            if headers and headers.get("ETag") and h.headers.get("If-None-Match") == headers["ETag"]:
                h.send_response(304)
                h.send_header("ETag", headers["ETag"])
                h.send_header("Content-Length", "0")
                h.end_headers()
                return
            h.send_response(200)
            h.send_header("Content-Type", "application/json")
            for key, value in (headers or {}).items():
                h.send_header(key, value)
            h.send_header("Content-Length", str(len(body)))
            h.end_headers()
            h.wfile.write(body)

        self.routes[path] = route

    def manifest(self, payload: Any, **kw):
        self.json("/api/v1/manifest", payload, **kw)

    def file(self, path: str, body: bytes, kind: str):
        def route(h):
            h.send_response(200)
            h.send_header("Content-Type", kind)
            h.send_header("Content-Length", str(len(body)))
            h.end_headers()
            h.wfile.write(body)

        self.routes[path] = route

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


LOGO = "/uploads/" + "ab" * 12 + ".webp"


def event(slug="nfc-test", **over) -> Dict[str, Any]:
    entry = {
        "slug": slug, "name": "Nordic Fuzz Test", "short_name": "NFC", "kind": "convention",
        "tier": "convention", "timezone": "Europe/Stockholm", "all_day": True,
        "start": f"{_day(3)}T00:00:00+01:00", "end": f"{_day(6)}T00:00:00+01:00",
        "dates": [_day(3), _day(5)], "tbc": False, "attendance": 2500, "travel_days": 1,
        "latitude": 59.33, "longitude": 18.06,
        "location": {"name": "Clarion", "city": "Stockholm", "country": "Sweden"},
        "website": "https://nfc.example.org/",
        "partner": {"name": "NFC", "tagline": "Fluff in the north", "logo": None},
    }
    entry.update(over)
    return entry


def manifest(*evs, **over) -> Dict[str, Any]:
    body = {"listed": True, "manifest_version": 1, "name": "NFC Weather", "url": "x",
            "events": list(evs) or [event()]}
    body.update(over)
    return body


@pytest.fixture
def fake():
    instance = Fake()
    yield instance
    instance.stop()


@pytest.fixture
def hub(monkeypatch, catalogue):  # noqa: F811 - the fixture imported above
    """This instance as a hub that may read the local fake (on 127.0.0.1,
    over http): the two switches that exist for testing on a home network."""
    monkeypatch.setattr(settings.hub, "enabled", True)
    monkeypatch.setattr(settings.hub, "allow_private", True)
    monkeypatch.setattr(settings.hub, "allow_http", True)
    monkeypatch.setattr(settings.hub, "timeout_seconds", 3)
    federation._built.update({"key": None, "events": []})
    yield
    federation._built.update({"key": None, "events": []})


def remote(slug: str):
    return next((e for e in events.catalogue() if e.slug == slug and e.remote), None)


# ---------------------------------------------------------------- the guard


def _resolving(monkeypatch, *addresses: str):
    calls = []

    def fake(host, port, *a, **kw):
        calls.append(host)
        return [
            (socket.AF_INET6 if ":" in a_ else socket.AF_INET, socket.SOCK_STREAM, 6, "", (a_, port))
            for a_ in addresses
        ]

    monkeypatch.setattr(federation.socket, "getaddrinfo", fake)
    return calls


@pytest.mark.parametrize("address", [
    "127.0.0.1", "10.1.2.3", "172.16.5.4", "192.168.178.1", "192.168.178.94",
    "169.254.169.254", "100.64.0.1", "0.0.0.0", "224.0.0.1",
    "::1", "fe80::1", "fd00::1", "::ffff:192.168.178.1", "::",
])
def test_the_home_network_is_out_of_reach(monkeypatch, address):
    _resolving(monkeypatch, address)
    with pytest.raises(federation.FetchError, match="refused"):
        federation.vet_host("weather.example.org", 443)


def test_public_addresses_are_fine(monkeypatch):
    _resolving(monkeypatch, "93.184.215.14", "2606:2800:21f:cb07:6820:80da:af6b:8b2c")
    assert federation.vet_host("weather.example.org", 443) == "93.184.215.14"


def test_one_private_answer_among_public_ones_is_enough(monkeypatch):
    _resolving(monkeypatch, "93.184.215.14", "192.168.178.93")
    with pytest.raises(federation.FetchError, match="192.168.178.93"):
        federation.vet_host("weather.example.org", 443)


def test_the_connection_goes_to_the_address_checked(monkeypatch):
    """DNS rebinding: the name is looked up once, and the socket opened to
    that answer; a second lookup (which could say 127.0.0.1) never happens."""
    calls = _resolving(monkeypatch, "93.184.215.14")
    seen = {}

    class Stop(Exception):
        pass

    def pool(host, **kw):
        seen["host"], seen["sni"], seen["check"] = host, kw.get("server_hostname"), kw.get("assert_hostname")
        raise Stop

    monkeypatch.setattr(federation.urllib3, "HTTPSConnectionPool", pool)
    with pytest.raises(Stop):
        federation.fetch("https://weather.example.org/api/v1/manifest", 1000, "application/json")
    assert seen == {"host": "93.184.215.14", "sni": "weather.example.org", "check": "weather.example.org"}
    assert calls == ["weather.example.org"]


def test_plain_http_is_refused_unless_testing(monkeypatch):
    monkeypatch.setattr(settings.hub, "allow_http", False)
    with pytest.raises(federation.FetchError, match="scheme"):
        federation.fetch("http://weather.example.org/x", 10, "application/json")
    with pytest.raises(federation.HubError, match="https"):
        federation.check_base_url("http://weather.example.org")


@pytest.mark.parametrize("url", [
    "javascript:alert(1)", "ftp://weather.example.org", "https://user:pw@weather.example.org",
    "https://weather.example.org/?next=x", "https://weather.example.org/#x",
    "https://weather.example.org:port", "https://", "https://weather.example.org/a b",
    "https://weather.example.org/" + "a" * 300,
])
def test_odd_instance_addresses_are_refused(url):
    with pytest.raises(federation.HubError):
        federation.check_base_url(url)


def test_instance_addresses_are_tidied():
    assert federation.check_base_url(" https://Weather.Example.org/ ") == "https://weather.example.org"
    assert federation.check_base_url("https://weather.example.org:443/fw/") == "https://weather.example.org/fw"
    assert federation.check_base_url("https://weather.example.org:8443") == "https://weather.example.org:8443"


# ---------------------------------------------------------------- what an instance sends


def test_redirects_are_not_followed(hub, fake):
    def route(h):
        h.send_response(302)
        h.send_header("Location", "http://169.254.169.254/latest/meta-data/")
        h.send_header("Content-Length", "0")
        h.end_headers()

    fake.routes["/api/v1/manifest"] = route
    with pytest.raises(federation.FetchError, match="redirect"):
        federation.fetch(fake.base + "/api/v1/manifest", 10_000, "application/json")


def test_a_flood_is_cut_off(hub, fake):
    fake.manifest(None, raw=b"[" + b"0," * 300_000 + b"0]")
    with pytest.raises(federation.FetchError, match="more than"):
        federation.fetch(fake.base + "/api/v1/manifest", 256 * 1024, "application/json")

    def chunked(h):  # no Content-Length to go by
        h.send_response(200)
        h.send_header("Content-Type", "application/json")
        h.send_header("Transfer-Encoding", "chunked")
        h.end_headers()
        for _ in range(400):
            h.wfile.write(b"400\r\n" + b" " * 1024 + b"\r\n")
        h.wfile.write(b"0\r\n\r\n")

    fake.routes["/flood"] = chunked
    with pytest.raises(federation.FetchError, match="more than"):
        federation.fetch(fake.base + "/flood", 256 * 1024, "application/json")


def test_a_dribble_is_cut_off(hub, fake, monkeypatch):
    monkeypatch.setattr(settings.hub, "timeout_seconds", 2)

    def dribble(h):
        h.send_response(200)
        h.send_header("Content-Type", "application/json")
        h.send_header("Content-Length", "100")
        h.end_headers()
        for _ in range(100):
            h.wfile.write(b" ")
            h.wfile.flush()
            time.sleep(0.3)

    fake.routes["/slow"] = dribble
    started = time.monotonic()
    with pytest.raises(federation.FetchError, match="longer than"):
        federation.fetch(fake.base + "/slow", 10_000, "application/json")
    assert time.monotonic() - started < 4


def test_compressed_answers_are_refused(hub, fake):
    bomb = gzip.compress(b" " * 5_000_000)
    fake.manifest(None, raw=bomb, headers={"Content-Encoding": "gzip"})
    with pytest.raises(federation.FetchError, match="compressed"):
        federation.fetch(fake.base + "/api/v1/manifest", 256 * 1024, "application/json")
    assert fake.last_headers["accept-encoding"] == "identity"


def test_markup_and_control_characters_do_not_get_through():
    assert federation.clean_text('<img src=x onerror="alert(1)">EF', 80) == 'img src=x onerror="alert(1)"EF'
    assert federation.clean_text("Fur‮Con\u0000​ weather", 80) == "Fur Con weather"
    assert federation.clean_text({"name": "x"}, 80) == ""
    assert federation.clean_text("x" * 500, 80) == "x" * 80


@pytest.mark.parametrize("bad, why", [
    ({"slug": "../../admin"}, "bad slug"),
    ({"slug": "EF31"}, "bad slug"),
    ({"name": "   "}, "no name"),
    ({"timezone": "../../../etc/passwd"}, "timezone"),
    ({"timezone": "Mars/Olympus"}, "timezone"),
    ({"all_day": False, "start": "2027-08-01T10:00", "end": "2027-08-02T10:00"}, "offset"),
    ({"dates": [_day(5), _day(3)]}, "bad dates"),
    ({"dates": [_day(3), _day(60)]}, "three weeks"),
    ({"dates": [_day(2000), _day(2001)]}, "too far"),
    ({"latitude": float("nan")}, "latitude"),
    ({"latitude": 1e308}, "latitude"),
    ({"longitude": "18.06"}, "longitude"),
])
def test_a_bad_event_is_left_out(bad, why):
    with pytest.raises(federation.ManifestError, match=why):
        federation.clean_event(event(**bad), "https://nfc.example.org")


def test_links_and_logos_are_narrowed():
    base = "https://weather.nfc.example.org"
    clean = federation.clean_event(event(website="javascript:alert(1)", partner={"logo": base + LOGO}), base)
    assert clean["website"] == "" and clean["logo_src"] == base + LOGO
    for logo in [
        "https://elsewhere.example.org" + LOGO,  # another origin
        base + "/uploads/../admin/api/session",  # not an upload
        base + "/partners/logo.svg",  # an SVG can carry script
        base + LOGO + "?x=1",
        "http://weather.nfc.example.org" + LOGO,  # another scheme
    ]:
        assert federation.clean_event(event(partner={"logo": logo}), base)["logo_src"] == "", logo
    assert federation.clean_event(event(website='https://x.org/"><script>'), base)["website"] == ""
    assert federation.clean_event(event(website="https://u:p@x.org/"), base)["website"] == ""
    # An instance under a path keeps its pictures under it too.
    assert federation.clean_event(event(partner={"logo": base + "/fw" + LOGO}), base + "/fw")["logo_src"]
    assert not federation.clean_event(event(partner={"logo": base + LOGO}), base + "/fw")["logo_src"]


def test_a_broken_manifest_is_a_manifest_error_not_a_crash():
    for body in [b"\xff\xfe", b"not json", b"[" * 100_000 + b"]" * 100_000, b"[1, 2]", b'{"listed": true}',
                 b'{"listed": true, "name": "x", "events": "all"}', b'{"listed": true, "name": "x", "events": [], "manifest_version": -1}']:
        with pytest.raises(federation.ManifestError):
            federation.parse_manifest(body, "https://x.org")


def test_too_many_events_are_capped_and_twins_dropped():
    body = json.dumps(manifest(*[event(f"e{n}") for n in range(60)], event("e1"))).encode()
    parsed = federation.parse_manifest(body, "https://x.org")
    assert len(parsed["events"]) == federation.MAX_EVENTS
    assert any("only the first" in p for p in parsed["problems"])


def test_a_newer_manifest_is_still_read():
    body = json.dumps(manifest(manifest_version=7, shiny_new_field={"x": 1})).encode()
    parsed = federation.parse_manifest(body, "https://x.org")
    assert parsed["listed"] and parsed["events"] and "newer" in parsed["problems"][0]


# ---------------------------------------------------------------- the whole way round


def test_a_new_event_waits_for_the_admin(hub, fake):
    fake.manifest(manifest())
    found = federation.add_instance(fake.base)
    result = federation.refresh_instance(found["id"])
    assert result["outcome"] == "read" and result["new"] == 1
    assert remote("nfc-test") is None  # pending

    federation.approve(found["id"], "nfc-test")
    listed = remote("nfc-test")
    assert listed is not None and listed.remote_name == "NFC Weather"
    assert listed.remote_url == f"{fake.base}/e/nfc-test"
    assert listed.website == "https://nfc.example.org/"

    client = TestClient(app)
    page = client.get("/e/nfc-test", follow_redirects=False)
    assert page.status_code == 302 and page.headers["location"] == f"{fake.base}/e/nfc-test"
    assert client.get("/e/nfc-test/radar", follow_redirects=False).headers["location"] == f"{fake.base}/e/nfc-test/radar"
    # The hub's own manifest never passes on what it lists from others.
    assert "nfc-test" not in json.dumps(client.get("/api/v1/manifest").json())
    # The native worker never sees it.
    assert all(e.slug != "nfc-test" for e in events.local_catalogue())


def test_rejected_stays_hidden(hub, fake):
    fake.manifest(manifest())
    found = federation.add_instance(fake.base)
    federation.refresh_instance(found["id"])
    federation.reject(found["id"], "nfc-test")
    federation.refresh_instance(found["id"])
    assert remote("nfc-test") is None


def test_dates_and_words_follow_but_links_wait(hub, fake):
    fake.manifest(manifest())
    found = federation.add_instance(fake.base)
    federation.refresh_instance(found["id"])
    federation.approve(found["id"], "nfc-test")

    fake.manifest(manifest(event(name="Nordic Fuzz Con", dates=[_day(4), _day(6)],
                                 website="https://phish.example.net/login")))
    federation.refresh_instance(found["id"])
    listed = remote("nfc-test")
    assert listed.name == "Nordic Fuzz Con"
    assert listed.local_dates()[0].isoformat() == _day(4)
    assert listed.website == "https://nfc.example.org/"  # still the approved one
    row = federation.overview_for_admin([])["instances"][0]["events"][0]
    assert row["waiting"] == {"website": "https://phish.example.net/login"}

    federation.decline_changes(found["id"], "nfc-test")
    federation.refresh_instance(found["id"])
    assert federation.overview_for_admin([])["instances"][0]["events"][0]["waiting"] == {}
    assert remote("nfc-test").website == "https://nfc.example.org/"

    fake.manifest(manifest(event(website="https://nfc.example.org/2027")))
    federation.refresh_instance(found["id"])
    federation.accept_changes(found["id"], "nfc-test")
    assert remote("nfc-test").website == "https://nfc.example.org/2027"


def test_the_logo_is_copied_and_re_encoded(hub, fake):
    fake.file(LOGO, _webp(), "image/webp")
    fake.manifest(manifest(event(partner={"name": "NFC", "logo": fake.base + LOGO})))
    found = federation.add_instance(fake.base)
    federation.refresh_instance(found["id"])
    approved = federation.approve(found["id"], "nfc-test")["approved"]
    assert approved["logo"].startswith("/uploads/") and approved["logo_error"] == ""
    assert remote("nfc-test").partner.logo == approved["logo"]
    served = TestClient(app).get(approved["logo"])
    assert served.status_code == 200 and served.headers["content-type"] == "image/webp"
    assert fake.hits[LOGO] == 1  # read once, at approval; visitors never reach the instance


@pytest.mark.parametrize("body, kind, why", [
    (_png(), "image/webp", "Not a WEBP picture"),  # a PNG dressed as WebP
    (_webp(), "image/svg+xml", "image/webp"),
    (_webp((5000, 5000)), "image/webp", "too many pixels"),
    (b"\x00" * 3_000_000, "image/webp", "more than"),
])
def test_a_bad_logo_is_left_out_but_the_event_goes_ahead(hub, fake, body, kind, why):
    fake.file(LOGO, body, kind)
    fake.manifest(manifest(event(partner={"logo": fake.base + LOGO})))
    found = federation.add_instance(fake.base)
    federation.refresh_instance(found["id"])
    approved = federation.approve(found["id"], "nfc-test")["approved"]
    assert approved["logo"] == "" and why in approved["logo_error"]
    assert remote("nfc-test") is not None


def test_taking_consent_back_removes_everything_at_once(hub, fake):
    fake.manifest(manifest())
    found = federation.add_instance(fake.base)
    federation.refresh_instance(found["id"])
    federation.approve(found["id"], "nfc-test")
    assert remote("nfc-test")
    fake.manifest({"listed": False})
    result = federation.refresh_instance(found["id"])
    assert result["outcome"] == "not listed" and result["removed"] == 1
    assert remote("nfc-test") is None and federation.event_rows(found["id"]) == []


def test_an_outage_keeps_the_last_good_list(hub, fake):
    fake.manifest(manifest())
    found = federation.add_instance(fake.base)
    federation.refresh_instance(found["id"])
    federation.approve(found["id"], "nfc-test")
    for broken in [b"<html>oops</html>", b'{"listed": true}']:
        fake.manifest(None, raw=broken)
        assert federation.refresh_instance(found["id"])["outcome"] == "failed"
        assert remote("nfc-test") is not None
    fake.routes.clear()  # 404 everywhere
    assert federation.refresh_instance(found["id"])["outcome"] == "failed"
    assert remote("nfc-test") is not None
    state = federation.get_instance(found["id"])["state"]
    assert state["failures"] == 3 and "404" in state["last_error"]
    # Then too long: off the overview, still on the admin's list.
    state["last_ok"] = time.time() - (settings.hub.stale_days + 1) * 86400
    federation._save_state(found["id"], state)
    federation._bump()
    assert remote("nfc-test") is None
    assert federation.overview_for_admin([])["instances"][0]["events"][0]["note"].startswith("Not shown")


def test_backing_off_after_failures():
    now = time.time()
    every = settings.hub.refresh_minutes * 60
    assert federation._due({}, now)
    assert not federation._due({"last_try": now - every / 2}, now)
    assert federation._due({"last_try": now - every}, now)
    assert not federation._due({"last_try": now - every, "failures": 3}, now)
    assert federation._due({"last_try": now - 86400, "failures": 30}, now)


def test_unchanged_manifests_are_not_read_again(hub, fake):
    fake.manifest(manifest(), headers={"ETag": '"v1"'})
    found = federation.add_instance(fake.base)
    assert federation.refresh_instance(found["id"])["outcome"] == "read"
    assert federation.refresh_instance(found["id"])["outcome"] == "unchanged"
    assert fake.last_headers["if-none-match"] == '"v1"'


def test_the_wrong_content_type_is_refused(hub, fake):
    found = federation.add_instance(fake.base)

    def html(h):
        body = json.dumps(manifest()).encode()
        h.send_response(200)
        h.send_header("Content-Type", "text/html")
        h.send_header("Content-Length", str(len(body)))
        h.end_headers()
        h.wfile.write(body)

    fake.routes["/api/v1/manifest"] = html
    result = federation.refresh_instance(found["id"])
    assert result["outcome"] == "failed" and "text/html" in result["error"]


def test_an_own_event_keeps_its_address(hub, fake):
    """The test catalogue has "test-meet"; an instance offering one too is
    not shown under it, and the admin page says why."""
    fake.manifest(manifest(event("test-meet")))
    found = federation.add_instance(fake.base)
    federation.refresh_instance(found["id"])
    federation.approve(found["id"], "test-meet")
    assert remote("test-meet") is None
    assert not events.get("test-meet").remote
    own = [e.slug for e in events.local_catalogue()]
    assert "taken" in federation.overview_for_admin(own)["instances"][0]["events"][0]["note"]


def test_the_first_instance_keeps_a_shared_address(hub, fake):
    second = Fake()
    try:
        fake.manifest(manifest())
        second.manifest(manifest(name="Copycat"))
        a = federation.add_instance(fake.base)
        b = federation.add_instance(second.base)
        for found in (a, b):
            federation.refresh_instance(found["id"])
            federation.approve(found["id"], "nfc-test")
        assert remote("nfc-test").remote == a["id"]
    finally:
        second.stop()


def test_an_instance_is_listed_once(hub, fake):
    federation.add_instance(fake.base)
    with pytest.raises(federation.HubError, match="already"):
        federation.add_instance(fake.base + "/")


# ---------------------------------------------------------------- the admin's Hub tab


def test_the_hub_tab_needs_a_hub_and_a_login(catalogue, monkeypatch):  # noqa: F811
    assert TestClient(app).get("/admin/api/hub").status_code == 401
    assert admin_client().get("/admin/api/hub").status_code == 404  # not a hub
    monkeypatch.setattr(settings.hub, "enabled", True)
    assert admin_client().get("/admin/api/hub").status_code == 200
    # Writes need the page's own header, as every admin write does.
    assert admin_client().post("/admin/api/hub/instances", json={"base_url": "https://x.example.org"}).status_code == 403


def test_the_admin_adds_reads_and_approves(hub, fake):
    fake.manifest(manifest())
    client = admin_client()
    added = client.post("/admin/api/hub/instances", json={"base_url": fake.base}, headers=W)
    assert added.status_code == 200, added.text
    body = added.json()
    assert body["result"]["outcome"] == "read"
    inst = body["hub"]["instances"][0]
    assert inst["name"] == "NFC Weather" and inst["events"][0]["status"] == "pending"
    assert body["hub"]["testing"] == {"allow_private": True, "allow_http": True}

    ok = client.post(f"/admin/api/hub/events/{inst['id']}/nfc-test/approve", headers=W)
    assert ok.status_code == 200 and ok.json()["hub"]["instances"][0]["events"][0]["status"] == "approved"
    assert client.post(f"/admin/api/hub/events/{inst['id']}/nfc-test/explode", headers=W).status_code == 404
    assert client.post(f"/admin/api/hub/events/{inst['id']}/nope/approve", headers=W).status_code == 400
    bad = client.post("/admin/api/hub/instances", json={"base_url": "ftp://x.example.org"}, headers=W)
    assert bad.status_code == 400

    assert client.delete(f"/admin/api/hub/instances/{inst['id']}", headers=W).status_code == 200
    assert remote("nfc-test") is None


def test_the_overview_lists_a_remote_event(hub, fake, monkeypatch):
    fake.manifest(manifest())
    found = federation.add_instance(fake.base)
    federation.refresh_instance(found["id"])
    federation.approve(found["id"], "nfc-test")
    listed = remote("nfc-test")
    data = listed.to_dict()
    assert data["remote"]["instance"] == "NFC Weather" and data["page"] == "/e/nfc-test"
    assert data["remote"]["stale"] is False
    assert any(e.slug == "nfc-test" for e in events.listed())


# ---------------------------------------------------------------- feedback totals (2026-12-13)
#
# An instance may share how happy people were with each event's forecast:
# totals only, from five answers on. The hub checks every number against the
# others, keeps the last good totals and forgets them when they stop coming.


def _answers(slug: str, *scores: int, text: str = "") -> None:
    for n, score in enumerate(scores):
        content.put_feedback(f"{n + 1:032x}", slug, score, text)


#: Six answers: 2, 3, 4, 4, 5, 5. The average is 23 / 6 = 3.83.
GOOD = {"count": 6, "average": 3.8, "distribution": {"1": 0, "2": 1, "3": 1, "4": 2, "5": 2}, "updated": _day(-1)}


def test_the_manifest_carries_feedback_only_when_shared(catalogue):  # noqa: F811
    client = TestClient(app)
    _answers("test-meet", 5, 4, 4, 2, 3, text="the dealers' den was a sauna, ask for Mika")

    def meet():
        return next(e for e in client.get("/api/v1/manifest").json()["events"] if e["slug"] == "test-meet")

    assert "feedback" not in meet()  # off by default
    instance.set_share_feedback(True)
    shared = meet()["feedback"]
    assert shared == {
        "count": 5, "average": 3.6, "distribution": {"1": 0, "2": 1, "3": 1, "4": 2, "5": 1},
        "updated": datetime.now(timezone.utc).date().isoformat(),
    }
    # Totals only: no words, no ids, no times of single answers.
    body = client.get("/api/v1/manifest").text
    assert "sauna" not in body and "Mika" not in body and f"{1:032x}" not in body

    content.delete_feedback(f"{1:032x}")  # four answers: under the floor
    assert "feedback" not in meet()
    _answers("test-meet", 5)
    assert meet()["feedback"]["count"] == 5
    instance.set_share_feedback(False)
    assert "feedback" not in meet()


def test_a_good_block_is_kept_as_the_hub_reads_it():
    # Unknown fields are left behind, the average is the hub's own.
    kept = federation.clean_feedback({**GOOD, "average": 3.83, "texts": ["hello"], "ids": ["a" * 32]})
    assert kept == {**GOOD, "average": 3.8}
    assert federation.clean_feedback(None) is None


@pytest.mark.parametrize("bad, why", [
    ("lots", "not an object"),
    ([GOOD], "not an object"),
    ({**GOOD, "count": 4, "distribution": {"1": 0, "2": 0, "3": 0, "4": 4, "5": 0}, "average": 4.0}, "count"),
    ({**GOOD, "count": True}, "count"),
    ({**GOOD, "count": 6.0}, "count"),
    ({**GOOD, "count": 10**12}, "count"),
    ({**GOOD, "count": 7}, "add up"),
    ({**GOOD, "distribution": {"1": 0, "2": 1, "3": 1, "4": 2}}, "distribution"),
    ({**GOOD, "distribution": {**GOOD["distribution"], "0": 0}}, "distribution"),
    ({**GOOD, "distribution": [0, 1, 1, 2, 2]}, "distribution"),
    ({**GOOD, "distribution": {"1": -1, "2": 2, "3": 1, "4": 2, "5": 2}}, "whole numbers"),
    ({**GOOD, "distribution": {"1": 0, "2": 1, "3": 1, "4": 2, "5": 2.0}}, "whole numbers"),
    ({**GOOD, "average": 4.9}, "average"),
    ({**GOOD, "average": "3.8"}, "average"),
    ({**GOOD, "average": float("nan")}, "average"),
    ({k: v for k, v in GOOD.items() if k != "average"}, "average"),
    ({**GOOD, "updated": "2026-13-01"}, "updated"),
    ({**GOOD, "updated": _day(30)}, "updated"),
    ({**GOOD, "updated": "2010-01-01"}, "updated"),
    ({**GOOD, "updated": 1765000000}, "updated"),
])
def test_a_hostile_feedback_block_is_dropped_and_the_event_kept(bad, why):
    with pytest.raises(federation.ManifestError, match=why):
        federation.clean_feedback(bad)
    parsed = federation.parse_manifest(json.dumps(manifest(event(feedback=bad))).encode(), "https://x.org")
    assert [e["slug"] for e in parsed["events"]] == ["nfc-test"]
    assert parsed["feedback"] == {} and parsed["feedback_refused"] == ["nfc-test"]
    assert any("feedback left out" in p for p in parsed["problems"])


def _hub_rows(client):
    return client.get("/admin/api/feedback").json()["hub"]


def test_the_hub_keeps_the_last_good_totals_and_forgets_them(hub, fake):
    fake.manifest(manifest(event(feedback=GOOD)))
    found = federation.add_instance(fake.base)
    federation.refresh_instance(found["id"])
    [row] = federation.event_rows(found["id"])
    assert row["feedback"] == GOOD

    client = admin_client()
    data = client.get("/admin/api/feedback").json()
    assert data["hub_enabled"] is True and data["share_feedback"] is False
    assert data["hub"] == [{
        "instance": found["id"], "instance_name": "NFC Weather", "base_url": fake.base,
        "slug": "nfc-test", "name": "Nordic Fuzz Test", "status": "pending", **GOOD,
    }]

    # A broken block: the event stays, the last good totals with it.
    fake.manifest(manifest(event(feedback={**GOOD, "average": 1.2})))
    assert federation.refresh_instance(found["id"])["outcome"] == "read"
    assert federation.event_rows(found["id"])[0]["feedback"] == GOOD
    assert any("feedback" in p for p in federation.get_instance(found["id"])["state"]["problems"])

    newer = {"count": 7, "average": 4.0, "distribution": {"1": 0, "2": 1, "3": 1, "4": 2, "5": 3}, "updated": _day(0)}
    fake.manifest(manifest(event(feedback=newer)))
    federation.refresh_instance(found["id"])
    assert _hub_rows(client)[0]["count"] == 7

    # It stops sharing (or the event fell under the floor): gone at once.
    fake.manifest(manifest(event()))
    result = federation.refresh_instance(found["id"])
    assert result["updated"] == 0  # not a change to the event itself
    assert federation.event_rows(found["id"])[0]["feedback"] is None and _hub_rows(client) == []

    # Shared again, then the instance withdraws: nothing is kept.
    fake.manifest(manifest(event(feedback=GOOD)))
    federation.refresh_instance(found["id"])
    assert len(_hub_rows(client)) == 1
    fake.manifest({"listed": False})
    federation.refresh_instance(found["id"])
    assert _hub_rows(client) == []


def test_an_instance_feeds_the_hub_its_own_totals(hub, fake, catalogue):  # noqa: F811
    """The whole way: this instance's manifest, read by the hub's parser."""
    _answers("test-meet", 1, 2, 3, 4, 5, 5)
    instance.set_share_feedback(True)
    body = TestClient(app).get("/api/v1/manifest").content
    parsed = federation.parse_manifest(body, "https://x.org")
    assert parsed["feedback"]["test-meet"] == {
        "count": 6, "average": 3.3, "distribution": {"1": 1, "2": 1, "3": 1, "4": 1, "5": 2},
        "updated": datetime.now(timezone.utc).date().isoformat(),
    }
    assert parsed["feedback_refused"] == []


def test_not_a_hub_has_no_hub_feedback(catalogue):  # noqa: F811
    data = admin_client().get("/admin/api/feedback").json()
    assert data["hub"] == [] and data["hub_enabled"] is False


def test_a_hub_database_from_before_feedback_gets_the_column(tmp_path):
    path = tmp_path / "old-hub.sqlite"
    old = sqlite3.connect(path)
    old.executescript("""
        CREATE TABLE hub_events (
            instance TEXT NOT NULL, slug TEXT NOT NULL, status TEXT NOT NULL,
            entry TEXT NOT NULL, approved TEXT NOT NULL DEFAULT '{}',
            declined TEXT NOT NULL DEFAULT '{}', first_seen REAL NOT NULL,
            updated REAL NOT NULL, PRIMARY KEY (instance, slug)
        );
        INSERT INTO hub_events (instance, slug, status, entry, first_seen, updated)
            VALUES ('nfc', 'nfc-test', 'approved', '{"name": "Nordic Fuzz Test"}', 1, 1);
    """)
    old.commit()
    old.close()
    content.use(path)
    [row] = federation.event_rows()
    assert row["status"] == "approved" and row["entry"]["name"] == "Nordic Fuzz Test"
    assert row["feedback"] is None

