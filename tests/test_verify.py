"""Verified events (2026-12-21, app/hub/verify.py).

The hub checks that a con's official website points at the Weatherfur
instance its event comes from, and shows a tick when its admin says yes.
What the con's site sends is hostile; the fetch is the hub's guarded one,
replaced here by a fake (a test cannot own a public HTTPS address), never
loosened. The managing side answers only from the home network or through
Cloudflare Access on the admin's own address.
"""

from __future__ import annotations

import json
import socket
import time
from typing import Any, Dict, List, Tuple

import pytest
from fastapi.testclient import TestClient

from app import auth, content
from app.cons import events
from app.hub import federation, verify
from app.config import settings
from app.main import app
from tests.test_access import behind_access, through, token  # noqa: F401 - fixture
from tests.test_admin import CF, W, admin_client, catalogue  # noqa: F401 - fixture
from tests.test_federation import event as manifest_event

BASE = "https://weather.nfc.example.org"
DOMAIN = "nfc.example.org"
SLUG = "nfc-test"


class FakeWeb:
    """The con's website, as the check sees it: url -> (status or error, body, type)."""

    def __init__(self) -> None:
        self.pages: Dict[str, Tuple[Any, bytes, str]] = {}
        self.asked: List[Tuple[str, int, str]] = []

    def __call__(self, url: str, max_bytes: int, accept: str):
        self.asked.append((url, max_bytes, accept))
        status, body, kind = self.pages.get(url, (federation.FetchError(f"{url} answered HTTP 404"), b"", ""))
        if isinstance(status, Exception):
            raise status
        if len(body) > max_bytes:
            raise federation.FetchError("more than allowed")
        return 200, body, {"content-type": kind}

    def well_known(self, payload: Any, kind: str = "application/json", domain: str = DOMAIN) -> None:
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.pages[f"https://{domain}/.well-known/weatherfur.json"] = (200, body, kind)

    def page(self, html: str, url: str = f"https://{DOMAIN}/", kind: str = "text/html; charset=utf-8") -> None:
        self.pages[url] = (200, html.encode(), kind)


def good_file(url: str = BASE, slugs=(SLUG,)) -> Dict[str, Any]:
    return {"weatherfur": 1, "instances": [{"url": url, "events": list(slugs)}]}


@pytest.fixture(autouse=True)
def _fresh():
    verify._cache.clear()
    verify._busy.clear()
    verify._ready["db"] = None
    federation._built.update({"key": None, "events": []})
    yield
    verify._cache.clear()
    federation._built.update({"key": None, "events": []})


@pytest.fixture
def web(monkeypatch):
    fake = FakeWeb()
    monkeypatch.setattr(verify, "fetch_url", fake)
    return fake


@pytest.fixture
def hub(monkeypatch, catalogue):  # noqa: F811 - the fixture imported above
    """This instance as the hub, at weatherfur.org, with one instance on its
    list (at an https address, put in the database as the admin would) whose
    event NFC is approved."""
    monkeypatch.setattr(settings.hub, "enabled", True)
    monkeypatch.setattr(settings.site, "public_url", "https://weatherfur.org")
    with content._lock:
        db = federation._db()
        db.execute(
            "INSERT INTO hub_instances (id, base_url, added, state) VALUES (?, ?, ?, ?)",
            ("nfc", BASE, time.time(), json.dumps({"listed": True, "name": "NFC Weather", "last_ok": time.time()})),
        )
        db.commit()
    entry = federation.clean_event(manifest_event(), BASE)
    federation._apply("nfc", {"events": [entry], "feedback": {}, "feedback_refused": []})
    federation.approve("nfc", SLUG)
    events.clear_cache()
    yield
    events.clear_cache()


# ---------------------------------------------------------------- the well-known file


def test_a_good_file_is_read_and_tidied():
    entries = verify.parse_well_known(json.dumps(good_file("https://Weather.NFC.example.org/")).encode())
    assert entries == [{"url": BASE, "events": [SLUG]}]
    assert verify.well_known_lists(entries, BASE + "/", SLUG)
    assert not verify.well_known_lists(entries, BASE, "other-con")
    assert not verify.well_known_lists(entries, "https://weather.nfc.example.org.evil.net", SLUG)


@pytest.mark.parametrize("body", [
    b"", b"not json", b"\xff\xfe", b"[]", b'"text"', b"{}",
    b'{"instances": {"url": "x"}}',
    b'{"instances": [1, "two", null]}',
    b'{"instances": [{"url": 42, "events": ["nfc-test"]}]}',
    b'{"instances": [{"url": "https://weather.nfc.example.org", "events": "nfc-test"}]}',
    b'{"instances": [{"url": "http://weather.nfc.example.org", "events": ["nfc-test"]}]}',
    b'{"instances": [{"url": "javascript:alert(1)", "events": ["nfc-test"]}]}',
    b'{"instances": [{"url": "https://user:pw@weather.nfc.example.org", "events": ["nfc-test"]}]}',
    b'{"instances": [{"url": "https://weather.nfc.example.org", "events": ["NFC TEST", 7, "<b>", "../x"]}]}',
    b"[" * 100000 + b"]" * 100000,
])
def test_a_hostile_or_broken_file_is_refused(body):
    with pytest.raises(verify.VerifyError):
        verify.parse_well_known(body)


def test_only_the_first_entries_and_good_slugs_are_read():
    many = {"instances": [{"url": f"https://w{i}.example.org", "events": ["a"]} for i in range(500)]}
    assert len(verify.parse_well_known(json.dumps(many).encode())) == verify.MAX_ENTRIES
    mixed = {"instances": [{"url": BASE, "events": ["NFC", 3, SLUG, "x" * 60]}]}
    assert verify.parse_well_known(json.dumps(mixed).encode())[0]["events"] == [SLUG]


# ---------------------------------------------------------------- the page link


def test_the_link_must_lead_to_the_instance():
    page = "https://nfc.example.org/"
    yes = [
        f'<a href="{BASE}">Weather</a>',
        f"<a class=x href='{BASE}/'>Weather</a>",
        f'<A HREF="{BASE}/e/{SLUG}">Weather</A>',
        f'<a href="{BASE}/e/{SLUG}/radar?x=1#top">Radar</a>',
    ]
    no = [
        '<a href="https://weather.nfc.example.org.evil.net/">x</a>',
        '<a href="https://weather.nfc.example.orgx/">x</a>',
        f'<a href="{BASE}/e/other-con">x</a>',
        f'<link href="{BASE}">',
        f'<p>{BASE}</p>',
        f'<a href="javascript:location=\'{BASE}\'">x</a>',
        '<a href="/weather">relative, on the con\'s own host</a>',
        f'<a href="{BASE.replace("https", "http")}">plain http</a>',
    ]
    for html in yes:
        assert verify.page_links_to(verify.links_in(html), page, BASE, SLUG), html
    for html in no:
        assert not verify.page_links_to(verify.links_in(html), page, BASE, SLUG), html


def test_broken_markup_does_not_break_the_check():
    junk = "<a href=" + "<" * 5000 + "<script><a href='" + "x" * 10000 + "'>" + "</a>" * 5000
    assert verify.links_in(junk) is not None
    assert not verify.page_links_to(verify.links_in(junk), "https://nfc.example.org/", BASE, SLUG)


# ---------------------------------------------------------------- domains and pages


@pytest.mark.parametrize("given, kept", [
    ("eurofurence.org", "eurofurence.org"),
    ("  EuroFurence.org. ", "eurofurence.org"),
    ("https://www.eurofurence.org/en/", "www.eurofurence.org"),
])
def test_domains_are_tidied(given, kept):
    assert verify.clean_domain(given) == kept


@pytest.mark.parametrize("given", ["", "localhost", "192.168.178.1", "a b.org", "evil.org\nx", "https://u:p@x.org", "-x.org", "x" * 300 + ".org", 7])
def test_bad_domains_are_refused(given):
    with pytest.raises(verify.VerifyError):
        verify.clean_domain(given)


def test_the_page_must_be_on_the_domain():
    assert verify.clean_page("https://www.nfc.example.org/about", DOMAIN) == "https://www.nfc.example.org/about"
    assert verify.clean_page("", DOMAIN) == ""
    for bad in ("http://nfc.example.org/", "https://nfc.example.org.evil.net/", "https://evil.net/nfc.example.org",
                "https://nfc.example.org:8443/", "https://a@nfc.example.org/", 'https://nfc.example.org/"x'):
        with pytest.raises(verify.VerifyError):
            verify.clean_page(bad, DOMAIN)


# ---------------------------------------------------------------- the check


def test_the_file_comes_first_then_the_link(web):
    web.well_known(good_file())
    result = verify.check(DOMAIN, "", BASE, SLUG, fetch=web)
    assert result["ok"] and result["method"] == "well-known"
    assert web.asked == [(f"https://{DOMAIN}/.well-known/weatherfur.json", verify.MAX_WELL_KNOWN, "application/json")]

    web.pages.clear()
    web.asked.clear()
    web.page(f'<html><body><a href="{BASE}">Con weather</a></body></html>')
    result = verify.check(DOMAIN, "", BASE, SLUG, fetch=web)
    assert result["ok"] and result["method"] == "link"
    assert web.asked[-1] == (f"https://{DOMAIN}/", verify.MAX_PAGE, "text/html")


def test_a_failed_check_says_why(web):
    web.pages[f"https://{DOMAIN}/.well-known/weatherfur.json"] = (
        federation.FetchError(f"{DOMAIN} answered with a redirect (301); redirects are not followed"), b"", "")
    web.page("<a href='https://elsewhere.example.net/'>x</a>")
    result = verify.check(DOMAIN, "", BASE, SLUG, fetch=web)
    assert not result["ok"]
    assert "redirect" in result["detail"] and "www." in result["detail"]
    assert "has no link" in result["detail"]


def test_a_file_served_as_a_web_page_does_not_count(web):
    # Many sites answer every address with their front page.
    web.well_known(good_file(), kind="text/html")
    assert not verify.check(DOMAIN, "", BASE, SLUG, fetch=web)["ok"]


def test_an_oversized_answer_is_not_read(web):
    web.well_known(json.dumps(good_file()).encode() + b" " * (verify.MAX_WELL_KNOWN + 1))
    assert not verify.check(DOMAIN, "", BASE, SLUG, fetch=web)["ok"]


def test_the_real_fetch_never_reaches_the_home_network(monkeypatch):
    """No fake here: the hub's own guarded fetch, with the domain made to
    resolve into the home network. Nothing is connected to."""
    def resolving(host, port, *a, **kw):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.178.1", port))]

    monkeypatch.setattr(federation.socket, "getaddrinfo", resolving)
    monkeypatch.setattr(settings.hub, "allow_private", False)
    result = verify.check(DOMAIN, "", BASE, SLUG)
    assert not result["ok"]
    assert "refused" in result["detail"]


# ---------------------------------------------------------------- the admin's flow (on the hub)


def test_a_federated_event_is_verified_only_after_its_check_passes(hub, web):
    with pytest.raises(verify.VerifyError, match="domain"):
        verify.mark_verified("nfc", SLUG)
    verify.set_domain("nfc", SLUG, "https://NFC.example.org/")
    with pytest.raises(verify.VerifyError, match="did not pass"):
        verify.mark_verified("nfc", SLUG)
    assert not verify.public_record(SLUG)["verified"]

    web.well_known(good_file())
    rec = verify.mark_verified("nfc", SLUG)
    assert rec["verified"] and rec["method"] == "well-known" and rec["base_url"] == BASE
    public = verify.public_record(SLUG)
    assert public["verified"] and public["domain"] == DOMAIN and public["instance_url"] == BASE
    assert public["event_url"] == f"{BASE}/e/{SLUG}" and public["checked_by"] == "weatherfur.org"
    assert "last_result" not in public and "log" not in public


def test_a_new_domain_takes_the_tick_away(hub, web):
    web.well_known(good_file())
    verify.set_domain("nfc", SLUG, DOMAIN)
    verify.mark_verified("nfc", SLUG)
    rec = verify.set_domain("nfc", SLUG, "other.example.org")
    assert not rec["verified"]
    assert rec["log"][0]["what"] in ("Domain set", "Revoked")
    assert any(line["what"] == "Revoked" for line in rec["log"])


def test_the_hubs_own_event_can_be_verified_directly(hub):
    rec = verify.mark_verified(verify.OWN, "test-meet")
    assert rec["verified"] and rec["method"] == "admin"
    public = verify.public_record("test-meet")
    assert public["verified"] and public["method"] == "admin"
    assert public["instance_url"] == "https://weatherfur.org"
    verify.revoke(verify.OWN, "test-meet")
    assert not verify.public_record("test-meet")["verified"]


def test_the_owner_can_verify_any_event_by_hand(hub, web):
    # No domain, no proof: the hub owner vouches for it.
    rec = verify.vouch("nfc", SLUG)
    assert rec["verified"] and rec["method"] == "admin" and rec["base_url"] == BASE
    assert rec["log"][0]["what"] == "Verified by hand"
    assert verify.public_record(SLUG)["verified"]
    # The daily check never touches it, even with a domain whose proof fails.
    verify.set_domain("nfc", SLUG, DOMAIN)
    assert verify.public_record(SLUG)["verified"]
    _age("nfc", SLUG, days=5)
    assert verify.recheck_due(now=time.time() + 5 * 86400) == []
    assert verify.public_record(SLUG)["verified"]
    verify.revoke("nfc", SLUG)
    assert not verify.public_record(SLUG)["verified"]


def test_the_tick_is_only_for_what_the_hub_shows(hub, web):
    web.well_known(good_file())
    verify.set_domain("nfc", SLUG, DOMAIN)
    verify.mark_verified("nfc", SLUG)
    assert SLUG in verify.verified_map()
    federation.reject("nfc", SLUG)  # hidden on the hub: no tick, no record
    events.clear_cache()
    assert SLUG not in verify.verified_map()
    assert verify.public_record(SLUG) == {
        "slug": SLUG, "verified": False, "listed": False, "checked_by": "weatherfur.org", "verify_url": f"/verify/{SLUG}",
    }


def test_a_moved_instance_is_not_verified_any_more(hub, web):
    web.well_known(good_file())
    verify.set_domain("nfc", SLUG, DOMAIN)
    verify.mark_verified("nfc", SLUG)
    with content._lock:
        db = federation._db()
        db.execute("UPDATE hub_instances SET base_url = ? WHERE id = 'nfc'", ("https://somewhere.else.example",))
        db.commit()
    federation._bump()
    assert not verify.public_record(SLUG)["verified"]


# ---------------------------------------------------------------- every day, and the grace


def _verified(web):
    web.well_known(good_file())
    verify.set_domain("nfc", SLUG, DOMAIN)
    return verify.mark_verified("nfc", SLUG)


def test_three_failed_days_take_the_tick_away(hub, web):
    _verified(web)
    web.pages.clear()  # the file and the link are gone
    start = time.time()
    assert verify.recheck_due(now=start) == []  # checked just now: not due
    for n in (1, 2):
        done = verify.recheck_due(now=start + n * 86400)
        assert done and done[0]["verified"] and done[0]["failures"] == n
        assert verify.public_record(SLUG)["verified"]
        _age("nfc", SLUG)
    done = verify.recheck_due(now=start + 3 * 86400)
    assert not done[0]["verified"]
    assert done[0]["log"][0]["what"] == "Tick dropped"
    assert not verify.public_record(SLUG)["verified"]
    assert verify.recheck_due(now=start + 9 * 86400) == []  # no tick, nothing to re-check


def _age(instance, slug, days=1.0):
    """Pretend the last check was a day ago."""
    with content._lock:
        db = verify._db()
        db.execute("UPDATE hub_verify SET last_checked = last_checked - ? WHERE instance = ? AND slug = ?",
                   (days * 86400, instance, slug))
        db.commit()


def test_a_good_day_resets_the_count_and_a_click_never_counts(hub, web):
    _verified(web)
    saved = dict(web.pages)
    web.pages.clear()
    _age("nfc", SLUG)
    assert verify.recheck_due()[0]["failures"] == 1
    for _ in range(5):
        rec = verify.run_check("nfc", SLUG)  # "Check now", clicked again and again
    assert rec["verified"] and rec["failures"] == 1
    web.pages.update(saved)
    _age("nfc", SLUG)
    rec = verify.recheck_due()[0]
    assert rec["verified"] and rec["failures"] == 0 and rec["log"][0]["what"] == "Check passed again"


def test_the_proof_may_move_from_the_file_to_the_link(hub, web):
    _verified(web)
    web.pages.clear()
    web.page(f'<a href="{BASE}/e/{SLUG}">Weather</a>')
    _age("nfc", SLUG)
    rec = verify.recheck_due()[0]
    assert rec["verified"] and rec["method"] == "link"


# ---------------------------------------------------------------- the admin's API: home network or Cloudflare Access


def _routes():
    return [
        ("GET", "/admin/api/verify", None),
        ("PUT", f"/admin/api/verify/nfc/{SLUG}", {"domain": DOMAIN}),
        ("POST", f"/admin/api/verify/nfc/{SLUG}/check", None),
        ("POST", f"/admin/api/verify/nfc/{SLUG}/verify", None),
        ("POST", f"/admin/api/verify/nfc/{SLUG}/revoke", None),
        ("POST", f"/admin/api/verify/_own/test-meet/verify", None),
    ]


PROXIED = [
    CF,
    {"CF-Connecting-IP": "192.168.178.20"},  # a home address in the header changes nothing
    {"X-Forwarded-For": "203.0.113.7"},
    {"X-Forwarded-For": "127.0.0.1"},
    {"X-Real-IP": "10.0.0.2"},
    {"Forwarded": "for=192.168.178.20"},
    {"CF-Ray": "abc"},
]


@pytest.mark.parametrize("headers", PROXIED)
def test_the_admin_side_is_not_there_through_the_tunnel(hub, web, headers):
    client = admin_client()  # logged in, from home
    for method, path, body in _routes():
        response = client.request(method, path, json=body, headers={**W, **headers})
        assert response.status_code == 404, (method, path, headers, response.text)
    assert not verify.public_record(SLUG)["verified"]
    assert verify.record("nfc", SLUG) is None


def test_the_admin_side_stays_closed_even_with_lan_only_off(hub, web, monkeypatch):
    client = admin_client()
    monkeypatch.setattr(settings.admin, "lan_only", False)
    # The rest of the admin would answer through the tunnel now ...
    assert client.get("/admin/api/session", headers=CF).status_code == 200
    # ... this never does, nor from a public address.
    assert client.get("/admin/api/verify", headers=CF).status_code == 404
    public = TestClient(app, client=("8.8.4.4", 4000))  # public: TEST-NET counts as private in ipaddress
    public.cookies.update(client.cookies)
    assert public.get("/admin/api/verify").status_code == 404
    assert public.post(f"/admin/api/verify/_own/test-meet/verify", headers=W).status_code == 404


def test_through_access_it_needs_the_token_the_address_and_the_admin_login(hub, web, behind_access, monkeypatch):
    client = admin_client()
    web.well_known(good_file())
    good = {**W, **through(token())}
    assert client.get("/admin/api/verify", headers=good).status_code == 200
    for method, path, body in _routes():
        response = client.request(method, path, json=body, headers=good)
        assert response.status_code == 200, (method, path, response.text)
    # Access alone is not the admin login, and neither is a furcaster's.
    assert TestClient(app).get("/admin/api/verify", headers=good).status_code == 401
    desk = TestClient(app)
    auth.set_password("furcaster", "a furcaster password")
    desk.cookies.set("fw_admin", auth.issue("furcaster")[0])
    assert desk.get("/admin/api/verify", headers=good).status_code == 401
    # Without a good token, or on the public address, it is not there; also
    # with the rest of the admin opened up.
    for lan_only in (True, False):
        monkeypatch.setattr(settings.admin, "lan_only", lan_only)
        for headers in (through(), through("a.b.c"), through(token(kid="k2")), through(token(), "weatherfur.test")):
            for method, path, body in _routes():
                response = client.request(method, path, json=body, headers={**W, **headers})
                assert response.status_code == 404, (lan_only, method, path, response.text)


def test_from_home_it_needs_the_admin_login_and_a_hub(hub, web, monkeypatch):
    assert TestClient(app).get("/admin/api/verify").status_code == 401
    client = admin_client()
    data = client.get("/admin/api/verify").json()
    assert {(e["key"], e["slug"]) for e in data["events"]} >= {("_own", "test-meet"), ("nfc", SLUG)}
    row = next(e for e in data["events"] if e["slug"] == SLUG)
    assert row["suggested_domain"] == DOMAIN  # from the approved website
    assert row["example"] == good_file()
    # Writes need the page's own header.
    assert client.put(f"/admin/api/verify/nfc/{SLUG}", json={"domain": DOMAIN}).status_code == 403
    web.well_known(good_file())
    assert client.put(f"/admin/api/verify/nfc/{SLUG}", json={"domain": DOMAIN}, headers=W).status_code == 200
    assert client.post(f"/admin/api/verify/nfc/{SLUG}/verify", headers=W).status_code == 200
    assert client.post(f"/admin/api/verify/nfc/{SLUG}/nonsense", headers=W).status_code == 404
    bad = client.put(f"/admin/api/verify/nfc/{SLUG}", json={"domain": "not a domain"}, headers=W)
    assert bad.status_code == 400
    monkeypatch.setattr(settings.hub, "enabled", False)
    assert client.get("/admin/api/verify").status_code == 404


# ---------------------------------------------------------------- the public side


def test_the_public_record_and_page(hub, web):
    client = TestClient(app)
    answer = client.get(f"/api/v1/verify/{SLUG}", headers=CF)
    assert answer.status_code == 200 and answer.json()["verified"] is False
    assert "public" in answer.headers["cache-control"]
    assert "domain" not in answer.json()  # nothing the admin typed shows before the tick
    verify.set_domain("nfc", SLUG, DOMAIN)
    assert "domain" not in client.get(f"/api/v1/verify/{SLUG}").json()
    web.well_known(good_file())
    verify.mark_verified("nfc", SLUG)
    assert client.get(f"/api/v1/verify/{SLUG}", headers=CF).json()["verified"] is True
    listing = client.get("/api/v1/verified", headers=CF).json()
    assert set(listing["events"]) == {SLUG}
    page = client.get(f"/verify/{SLUG}", headers=CF)
    assert page.status_code == 200 and "verify.js" in page.text
    assert client.get("/verify/no-such-con").status_code == 200  # the page says "not verified"
    assert client.get("/api/v1/verify/no-such-con").json() == {
        "slug": "no-such-con", "verified": False, "listed": False, "checked_by": "weatherfur.org",
        "verify_url": "/verify/no-such-con",
    }
    assert client.get("/api/v1/verify/BAD_slug").status_code in (404, 422)


def test_the_record_stays_up_with_the_api_switched_off(hub):
    """Instances read it from the hub: the admin's API switch leaves it on."""
    from app import switches

    switches.save(public_api=False)
    try:
        client = TestClient(app)
        assert client.get("/api/v1/verify/test-meet").status_code == 200
        assert client.get("/api/v1/verified").status_code == 200
    finally:
        switches.save(public_api=True)


# ---------------------------------------------------------------- an instance that is not the hub


@pytest.fixture
def instance(monkeypatch, catalogue):  # noqa: F811
    monkeypatch.setattr(settings.hub, "enabled", False)
    monkeypatch.setattr(settings.site, "public_url", "https://weather.example-con.org/")
    yield


def hub_says(web, slug="test-meet", **over):
    answer = {
        "slug": slug, "verified": True, "listed": True, "checked_by": "weatherfur.org",
        "domain": "example-con.org", "method": "well-known", "first_verified": "2026-12-01",
        "last_checked": "2026-12-21", "instance_url": "https://weather.example-con.org",
        "event_url": f"https://weather.example-con.org/e/{slug}", "verify_url": f"/verify/{slug}",
    }
    answer.update(over)
    web.pages[f"https://weatherfur.org/api/v1/verify/{slug}"] = (200, json.dumps(answer).encode(), "application/json")


def test_an_instance_shows_the_tick_only_when_the_hub_names_its_address(instance, web):
    hub_says(web)
    found = verify.hub_view("test-meet", wait=True)
    assert found and found["domain"] == "example-con.org"
    record = verify.public_record("test-meet")
    assert record["verified"] and record["verify_url"] == "https://weatherfur.org/verify/test-meet"
    assert record["source"] == "hub"


@pytest.mark.parametrize("over", [
    {"instance_url": "https://rogue.example.net"},  # the hub verified someone else
    {"verified": "true"},
    {"verified": False},
    {"slug": "other"},
    {"method": "trust-me"},
    {"domain": "<script>"},
])
def test_an_instance_believes_nothing_else(instance, web, over):
    hub_says(web, **over)
    assert verify.hub_view("test-meet", wait=True) is None
    assert verify.public_record("test-meet")["verified"] is False


def test_an_instance_never_asks_about_slugs_it_does_not_have(instance, web):
    assert verify.hub_view("someone-elses-con", wait=True) is None
    assert web.asked == []


def test_an_instance_keeps_the_hubs_word_through_a_short_outage(instance, web):
    hub_says(web)
    assert verify.hub_view("test-meet", wait=True)
    web.pages.clear()
    verify._cache["test-meet"]["at"] -= verify.HUB_TTL_S + 1
    assert verify.hub_view("test-meet", wait=True)  # the hub is down: kept
    verify._cache["test-meet"]["at"] -= verify.HUB_TTL_S + 1
    verify._cache["test-meet"]["good_at"] -= verify.HUB_KEEP_S + 1
    assert verify.hub_view("test-meet", wait=True) is None  # down too long


def test_an_instance_sends_the_record_page_to_the_hub(instance):
    answer = TestClient(app).get("/verify/test-meet", follow_redirects=False)
    assert answer.status_code == 302
    assert answer.headers["location"] == "https://weatherfur.org/verify/test-meet"
    assert TestClient(app).get("/admin/api/verify").status_code == 404
