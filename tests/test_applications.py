"""Applications: a con asks to be listed (2026-12-22).

Nothing goes on the site until the admin approves; the proof is the file the
Verified tick reads, or a DNS record; the applicant's key and email never
leave where they belong. Nothing here asks the internet.
"""

from __future__ import annotations

import json
import re
import smtplib
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import discord, ratelimit
from app.cons import events
from app.hub import verify
from app.signup import applications, letters, mail
from app.hub import federation
from app.config import settings
from app.main import app
from tests.test_admin import CF, W, admin_client, catalogue  # noqa: F401  (a fixture)


@pytest.fixture
def quick(monkeypatch):
    """The form may be sent at once (no wait after the ticket)."""
    monkeypatch.setattr(applications, "FORM_MIN_S", 0)
    monkeypatch.setattr(applications, "dns_txt", lambda name: [])
    yield


def _body(client: TestClient, **over):
    first = date.today() + timedelta(days=60)
    body = {
        "ticket": client.get("/api/applications/ticket").json()["ticket"],
        "name": "Fluffy Con", "kind": "convention",
        "start": first.isoformat(), "end": (first + timedelta(days=3)).isoformat(),
        "venue": "Hotel Fluff", "city": "Lyon", "latitude": 45.76, "longitude": 4.84,
        "website": "https://fluffycon.org", "email": "team@fluffycon.org", "note": "Hello!", "agree": True,
    }
    body.update(over)
    return body


def _send(client: TestClient, **over):
    return client.post("/api/applications", json=_body(client, **over), headers={**W, **CF})


def _file_for(slug: str):
    body = json.dumps({"weatherfur": 1, "instances": [{"url": verify.own_base(), "events": [slug]}]}).encode()
    return lambda url, max_bytes, accept: (200, body, {"content-type": "application/json"})


def test_an_application_waits_and_shows_nowhere(catalogue, quick):
    client = TestClient(app)
    answer = _send(client)
    assert answer.status_code == 201, answer.text
    data = answer.json()
    assert data["application"]["status"] == "open" and data["application"]["slug"].startswith("fluffy-con-")
    assert "email" not in data["application"] and "key_hash" not in json.dumps(data["application"])
    assert data["application"]["how"]["file"].count(data["application"]["slug"]) == 1
    # Not an event, not anywhere on the site.
    assert events.get(data["application"]["slug"]) is None
    # Its own page needs the key.
    assert client.get(f"/api/applications/{data['id']}").status_code == 404
    mine = client.get(f"/api/applications/{data['id']}", headers={"X-Application-Key": data["key"]})
    assert mine.status_code == 200 and mine.json()["name"] == "Fluffy Con"


def test_bots_and_hurry_are_refused(catalogue, monkeypatch):
    monkeypatch.setattr(applications, "dns_txt", lambda name: [])
    client = TestClient(app)
    assert _send(client).status_code == 400  # sent the moment the page opened
    monkeypatch.setattr(applications, "FORM_MIN_S", 0)
    assert _send(client, fax="buy now").status_code == 400
    assert _send(client, ticket="forged.ticket").status_code == 400
    assert client.post("/api/applications", json=_body(client), headers=CF).status_code == 403  # no own header


def test_nothing_is_taken_without_the_consent(catalogue, quick):
    client = TestClient(app)
    refused = _send(client, agree=False)
    assert refused.status_code == 422 and "agree" in refused.json()["detail"]
    assert applications.all_items() == []
    data = _send(client).json()
    item = applications.all_items()[0]
    assert item["agreed_at"] == item["created"] and "agreed_at" not in data["application"]


def test_three_a_day_from_one_address(catalogue, quick):
    client = TestClient(app)
    for n in range(3):
        assert _send(client, name=f"Con number {n}").status_code == 201
    assert _send(client, name="One more").status_code == 429


@pytest.mark.parametrize("change, fragment", [
    ({"website": "http://fluffycon.org"}, "https://"),
    ({"email": ""}, "email"),
    ({"website": "https://weatherfur.org/x"}, "not this site"),
    ({"end": "2020-01-01", "start": "2020-01-01"}, "over"),
    ({"latitude": None}, "pin"),
    ({"discord_guild": "123456789012345678"}, "both"),
    ({"email": "not an email"}, "email"),
])
def test_what_is_checked(catalogue, quick, change, fragment, monkeypatch):
    monkeypatch.setattr(settings.site, "public_url", "https://weatherfur.org")
    answer = _send(TestClient(app), **change)
    assert answer.status_code == 422 and fragment in answer.json()["detail"]


def test_the_proof_by_file_or_dns(catalogue, quick, monkeypatch):
    client = TestClient(app)
    data = _send(client).json()
    key = {"X-Application-Key": data["key"], **W, **CF}
    first = client.post(f"/api/applications/{data['id']}/check", headers=key).json()
    assert first["proof"]["ok"] is False
    monkeypatch.setattr(verify, "fetch_url", _file_for(data["application"]["slug"]))
    found = client.post(f"/api/applications/{data['id']}/check", headers=key).json()
    assert found["proof"]["ok"] is True and found["proof"]["method"] == "well-known"
    # DNS instead, with the code it was given.
    monkeypatch.setattr(verify, "fetch_url", lambda *a: (_ for _ in ()).throw(verify.VerifyError("no file")))
    token = data["application"]["how"]["dns_value"]
    monkeypatch.setattr(applications, "dns_txt", lambda name: [token] if name == "_weatherfur.fluffycon.org" else [])
    assert client.post(f"/api/applications/{data['id']}/check", headers=key).json()["proof"]["method"] == "dns"


def test_approving_makes_the_event_verified_with_its_discord(catalogue, quick, monkeypatch):
    from app.cons import placeinfo

    monkeypatch.setattr(settings.hub, "enabled", True)
    monkeypatch.setattr(placeinfo, "lookup", lambda lat, lon: {"timezone": "Europe/Paris", "country": "FR", "city": "Lyon"})
    client = TestClient(app)
    data = _send(client, discord_guild="999999999999999999", discord_role="888888888888888888").json()
    slug = data["application"]["slug"]
    monkeypatch.setattr(verify, "fetch_url", _file_for(slug))
    admin = admin_client()
    listed = admin.get("/admin/api/applications").json()
    assert listed["open"] == 1 and listed["applications"][0]["email"] == "team@fluffycon.org"
    done = admin.post(f"/admin/api/applications/{data['id']}/approve", json={}, headers=W)
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "approved" and done.json()["email"] == ""
    event = events.get(slug)
    assert event is not None and event.name == "Fluffy Con" and event.timezone == "Europe/Paris"
    assert verify.record(verify.OWN, slug)["verified"] is True
    assert discord.event_settings()[slug]["role_furcaster"] == "888888888888888888"
    # The applicant sees it, with the link.
    mine = client.get(f"/api/applications/{data['id']}", headers={"X-Application-Key": data["key"]}).json()
    assert mine["status"] == "approved" and mine["event"] == slug


def test_declining_keeps_no_email_and_tells_why(catalogue, quick):
    client = TestClient(app)
    data = _send(client).json()
    admin = admin_client()
    admin.post(f"/admin/api/applications/{data['id']}/decline", json={"note": "We could not reach you."}, headers=W)
    item = admin.get("/admin/api/applications").json()["applications"][0]
    assert item["status"] == "declined" and item["email"] == ""
    mine = client.get(f"/api/applications/{data['id']}", headers={"X-Application-Key": data["key"]}).json()
    assert mine["decided_note"] == "We could not reach you." and "how" not in mine


def test_the_queue_is_the_admins_only(catalogue, quick):
    assert TestClient(app).get("/admin/api/applications").status_code == 401
    assert admin_client().get("/admin/api/applications", headers=CF).status_code == 404


def test_new_applications_go_to_discord_without_the_email(catalogue, quick, monkeypatch):
    sent = []
    discord.use({"webhook_applications": "https://discord.test/api/webhooks/4/apps"})
    monkeypatch.setattr(discord, "run_now", True)
    monkeypatch.setattr(discord, "post", lambda url, payload: sent.append(payload) or "1")
    _send(TestClient(app))
    assert len(sent) == 1 and "team@fluffycon.org" not in json.dumps(sent[0])
    assert sent[0]["embeds"][0]["title"] == "New application: Fluffy Con"


def test_with_turnstile_a_token_cloudflare_confirms_is_needed(catalogue, quick, tmp_path, monkeypatch):
    keys = tmp_path / "turnstile.env"
    keys.write_text("TURNSTILE_SITE_KEY=0x4site\nTURNSTILE_SECRET_KEY=0x4secret\n", encoding="utf-8")
    monkeypatch.setenv("EFW_TURNSTILE_ENV", str(keys))
    asked = []

    class Answer:
        def __init__(self, data):
            self.data = data

        def json(self):
            return self.data

    def siteverify(url, data=None, timeout=None):
        asked.append(data)
        good = data["response"] == "good-token"
        return Answer({"success": good, "action": "add-event"} if good else {"success": False, "error-codes": ["invalid-input-response"]})

    monkeypatch.setattr(applications.requests, "post", siteverify)
    client = TestClient(app)
    assert client.get("/api/applications/ticket").json()["turnstile"] == "0x4site"
    assert _send(client).status_code == 400  # no token
    assert _send(client, turnstile="bad-token").status_code == 400
    assert _send(client, turnstile="good-token").status_code == 201
    assert asked[-1]["secret"] == "0x4secret" and asked[-1]["remoteip"] == CF["CF-Connecting-IP"]


def test_a_token_for_another_form_is_refused(catalogue, quick, tmp_path, monkeypatch):
    keys = tmp_path / "turnstile.env"
    keys.write_text("TURNSTILE_SITE_KEY=0x4site\nTURNSTILE_SECRET_KEY=0x4secret\n", encoding="utf-8")
    monkeypatch.setenv("EFW_TURNSTILE_ENV", str(keys))

    class Answer:
        def json(self):
            return {"success": True, "action": "login"}

    monkeypatch.setattr(applications.requests, "post", lambda *a, **k: Answer())
    assert _send(TestClient(app), turnstile="token").status_code == 400


def test_the_applicant_reads_no_address_of_this_network(monkeypatch):
    monkeypatch.setattr(federation.socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("192.168.7.9", 443))])
    monkeypatch.setattr(applications, "dns_txt", lambda name: [])
    item = {"id": "x", "domain": "printer.example.org", "slug": "con-2027", "dns_token": "t"}
    result = applications.check_proof(item)
    assert not result["ok"]
    assert "printer.example.org could not be reached" in result["detail"]
    assert "192.168" not in result["detail"] and "resolve" not in result["detail"]


# ---------------------------------------------------------------- changing it, and the email (2026-12-28)

MAIL = {"host": "smtp.test", "user": "u", "password": "p", "from": "Weatherfur <events@weatherfur.org>"}


@pytest.fixture
def post(monkeypatch):
    """A mail account that keeps what it was given."""
    out = []
    monkeypatch.setattr(settings.site, "public_url", "https://weatherfur.org")
    monkeypatch.setattr(mail, "run_now", True)
    monkeypatch.setattr(mail, "deliver", out.append)
    mail.use(MAIL)
    return out


def _edit(client: TestClient, data, key=None, **over):
    body = {k: v for k, v in _body(client).items() if k != "ticket"}
    body.update(over)
    return client.post(f"/api/applications/{data['id']}/edit", json=body,
                       headers={"X-Application-Key": key or data["key"], **W, **CF})


def _words(message) -> str:
    return message.get_body(("plain",)).get_content() + message.get_body(("html",)).get_content()


def test_the_applicant_changes_the_details_until_the_decision(catalogue, quick):
    client = TestClient(app)
    data = _send(client).json()
    assert _edit(client, data, key="not-the-key").status_code == 404
    mine = {"X-Application-Key": data["key"]}
    assert client.get(f"/api/applications/{data['id']}/details").status_code == 404
    assert client.get(f"/api/applications/{data['id']}/details", headers=mine).json()["email"] == "team@fluffycon.org"
    changed = _edit(client, data, venue="Hall 3")
    assert changed.status_code == 200, changed.text
    assert changed.json()["venue"] == "Hall 3" and changed.json()["slug"] == data["application"]["slug"]
    # The admin sees what it was before, and no email in there.
    admin = admin_client()
    item = admin.get("/admin/api/applications").json()["applications"][0]
    assert item["rev"] == 1 and item["changes"][0]["before"] == {"Venue": "Hotel Fluff"}
    # The same rules as at first, and nothing is half saved.
    assert _edit(client, data, venue="Hall 4", end="2020-01-01").status_code == 422
    assert client.get(f"/api/applications/{data['id']}", headers=mine).json()["venue"] == "Hall 3"
    admin.post(f"/admin/api/applications/{data['id']}/decline", json={}, headers=W)
    assert _edit(client, data, venue="Hall 5").status_code == 409
    assert client.get(f"/api/applications/{data['id']}/details", headers=mine).status_code == 409


def test_another_website_needs_its_own_proof(catalogue, quick, monkeypatch):
    client = TestClient(app)
    data = _send(client).json()
    key = {"X-Application-Key": data["key"], **W, **CF}
    slug = data["application"]["slug"]
    monkeypatch.setattr(verify, "fetch_url", _file_for(slug))
    assert client.post(f"/api/applications/{data['id']}/check", headers=key).json()["proof"]["ok"]
    # Another name: the file lists the old link, so the link stays, and the proof.
    renamed = _edit(client, data, name="Fluffier Con").json()
    assert renamed["proof"]["ok"] and renamed["slug"] == slug
    moved = _edit(client, data, name="Fluffier Con", website="https://eurofurence.org").json()
    assert moved["proof"] is None and moved["domain"] == "eurofurence.org"
    assert moved["how"]["dns_value"] != data["application"]["how"]["dns_value"]


def test_a_proof_read_for_the_old_website_does_not_count_for_the_new(catalogue, quick, monkeypatch):
    client = TestClient(app)
    data = _send(client).json()

    def slow(item):
        assert _edit(client, data, website="https://eurofurence.org").status_code == 200
        return {"ok": True, "method": "well-known", "detail": "", "at": 1.0}

    monkeypatch.setattr(applications, "check_proof", slow)
    key = {"X-Application-Key": data["key"], **W, **CF}
    assert client.post(f"/api/applications/{data['id']}/check", headers=key).json()["proof"] is None


def test_the_link_follows_a_new_year_without_a_number(catalogue, quick):
    client = TestClient(app)
    data = _send(client).json()
    first = date.today() + timedelta(days=60 + 365)
    changed = _edit(client, data, start=first.isoformat(), end=first.isoformat()).json()
    assert changed["slug"] == f"fluffy-con-{first.year}"


def test_what_the_admin_did_not_read_is_not_approved(catalogue, quick):
    client = TestClient(app)
    data = _send(client).json()
    _edit(client, data, name="Something else")
    done = admin_client().post(f"/admin/api/applications/{data['id']}/approve", json={"rev": 0}, headers=W)
    assert done.status_code == 422 and "changed" in done.json()["detail"]


def test_without_a_mail_account_nothing_is_sent(catalogue, quick, monkeypatch):
    monkeypatch.setattr(mail, "deliver", lambda message: pytest.fail("sent"))
    client = TestClient(app)
    assert client.get("/api/applications/ticket").json()["mail"] is False
    assert _send(client).json()["application"]["mail"] == ""


def test_the_email_brings_the_applicant_back(catalogue, quick, post):
    client = TestClient(app)
    data = _send(client).json()
    assert data["application"]["mail"] == "sent" and len(post) == 1
    message = post[0]
    assert message["To"] == "team@fluffycon.org" and message["Subject"] == "[Weatherfur] Your request for Fluffy Con"
    assert _words(message).count(f"https://weatherfur.org/add-event#{data['id']}.{data['key']}") == 2
    # Nothing is loaded from anywhere: the logo is inside.
    page = message.get_body(("html",)).get_content()
    assert 'src="cid:logo"' in page and page.count("src=") == 1
    # The same address again: no second letter. A new one: the link goes there.
    _edit(client, data, venue="Hall 3")
    assert len(post) == 1
    _edit(client, data, email="other@fluffycon.org", lang="de")
    assert len(post) == 2 and post[1]["To"] == "other@fluffycon.org" and "Deine Anfrage" in post[1]["Subject"]
    # The key is still kept nowhere.
    assert data["key"] not in json.dumps(applications.all_items())


def test_the_email_carries_nobodys_advertising(catalogue, quick, post):
    client = TestClient(app)
    for name in ("Win at evil.example", "Call 0900123456", "<b>Free</b> tokens"):
        ratelimit.reset_all()
        assert _send(client, name=name, note="buy now", venue="Buy Hall").status_code == 201
        said = _words(post[-1]) + post[-1]["Subject"]
        assert name not in said and "buy" not in said.lower() and "evil" not in said
    assert letters.safe_name("Fluffy & Friends 2027") == "Fluffy & Friends 2027"


def test_one_mailbox_is_not_flooded(catalogue, quick, post):
    client = TestClient(app)
    for tag in ("", "+a", "+b"):
        applications.per_address.reset()
        assert _send(client, email=f"Stranger{tag}@example.org").status_code == 201
    assert len(post) == applications.MAILS_PER_ADDRESS
    # Nor by changing the address of one request over and over.
    applications.per_address.reset()
    data = _send(client, email="a0@example.org").json()
    for n in range(1, 6):
        assert _edit(client, data, email=f"a{n}@example.org").status_code == 200
    assert len(post) == applications.MAILS_PER_ADDRESS + applications.MAILS_PER_REQUEST


def test_a_letter_that_cannot_go_is_said_and_names_nobody(catalogue, quick, post, monkeypatch, caplog):
    def refuse(message):
        raise smtplib.SMTPRecipientsRefused({"team@fluffycon.org": (550, b"no team@fluffycon.org here")})

    monkeypatch.setattr(mail, "deliver", refuse)
    with caplog.at_level("INFO"):
        answer = _send(TestClient(app))
    assert answer.status_code == 201 and answer.json()["application"]["mail"] == "failed"
    assert "team@fluffycon.org" not in caplog.text


@pytest.mark.parametrize("address", ["a@b.org, c@d.org", "a@b.org\nBcc: c@d.org", "x,y@b.org", ""])
def test_a_letter_has_one_recipient(post, address):
    with pytest.raises((ValueError, IndexError)):
        mail.compose(address, {"subject": "s", "text": "t", "html": "h"})


def test_the_days_as_people_write_them():
    assert letters.days_text("2027-05-13", "2027-05-16", "en") == "13 to 16 May 2027"
    assert letters.days_text("2027-04-30", "2027-05-02", "de") == "30. April bis 2. Mai 2027"
    assert letters.days_text("2027-12-30", "2028-01-01", "en") == "30 December 2027 to 1 January 2028"
    assert letters.days_text("2027-05-13", "2027-05-13", "de") == "13. Mai 2027"


def test_a_meet_without_a_website_is_welcome(catalogue, quick, post, monkeypatch):
    from app.cons import placeinfo

    def nothing_to_read(*_):
        raise AssertionError("there is no website to read")

    monkeypatch.setattr(settings.hub, "enabled", True)
    monkeypatch.setattr(verify, "fetch_url", nothing_to_read)
    monkeypatch.setattr(applications, "dns_txt", nothing_to_read)
    monkeypatch.setattr(placeinfo, "lookup", lambda lat, lon: {"timezone": "Europe/Paris", "country": "FR"})
    client, admin = TestClient(app), admin_client()
    for name, website in (("Forest Furwalk", ""), ("Telegram Meet", "https://t.me/furmeet")):
        data = _send(client, name=name, website=website).json()
        assert "how" not in data["application"]
        key = {"X-Application-Key": data["key"], **W, **CF}
        assert client.post(f"/api/applications/{data['id']}/check", headers=key).status_code == 409
        assert _admins_view(admin, data)["provable"] is False
        done = admin.post(f"/admin/api/applications/{data['id']}/approve", json={"rev": 0}, headers=W)
        assert done.status_code == 200, done.text
        assert events.get(done.json()["event"]).website == website


def test_a_website_as_people_say_it(catalogue, quick):
    assert _send(TestClient(app), website="fluffycon.org").json()["application"]["website"] == "https://fluffycon.org"


def test_declining_is_told_by_email_too(catalogue, quick, post):
    data = _send(TestClient(app)).json()
    admin_client().post(f"/admin/api/applications/{data['id']}/decline", json={"note": "We could not <find> it."}, headers=W)
    assert len(post) == 2 and post[1]["To"] == "team@fluffycon.org" and "Our answer" in post[1]["Subject"]
    assert "We could not <find> it." in post[1].get_body(("plain",)).get_content()
    assert "&lt;find&gt;" in post[1].get_body(("html",)).get_content()
    assert applications.all_items()[0]["email"] == ""


def test_the_letters_with_a_link_say_keep_this(post):
    item = {"name": "Fluffy Con", "start": "2027-05-13", "end": "2027-05-16"}
    for lang, word in (("en", "Keep this email"), ("de", "Heb diese E-Mail auf")):
        assert word in letters.request_link(item, "https://x.org/a", lang, 60, True)["text"]
        assert word in letters.approved(item, "https://x.org/e", "https://x.org/a", lang, True)["text"]


def test_finding_the_venue(catalogue, monkeypatch):
    from app.cons import placeinfo

    asked = []

    class Answer:
        def raise_for_status(self): pass
        def json(self):
            return [{"display_name": "CCH, Hamburg", "name": "CCH", "category": "building", "lat": "53.56", "lon": "9.98", "address": {"city": "Hamburg"}},
                    {"display_name": "Hamburg", "name": "Hamburg", "category": "boundary", "lat": "53.55", "lon": "9.99", "address": {"city": "Hamburg"}}]

    class Session:
        def get(self, url, timeout):
            asked.append(url)
            return Answer()

    monkeypatch.setattr(placeinfo, "get_session", Session)
    monkeypatch.setattr(placeinfo, "_last_call", -10.0)
    placeinfo._searched.clear()
    client = TestClient(app)
    url = "/api/applications/places?q=CCH%20Hamburg"
    assert client.get(url).status_code == 403
    found = client.get(url, headers=W).json()["places"]
    assert [f["venue"] for f in found] == ["CCH", ""] and found[0]["city"] == "Hamburg"
    client.get(url, headers=W)
    assert len(asked) == 1  # kept
    assert client.get("/api/applications/places?q=ab", headers=W).status_code == 422


# ---------------------------------------------------------------- after the approval


@pytest.fixture
def online(catalogue, quick, monkeypatch):
    """A con with its event online: (client, its data, the admin, its link)."""
    from app.cons import placeinfo

    monkeypatch.setattr(settings.hub, "enabled", True)
    monkeypatch.setattr(placeinfo, "lookup", lambda lat, lon: (
        {"timezone": "Europe/Berlin", "country": "DE", "city": "Berlin"} if lat > 50
        else {"timezone": "Europe/Paris", "country": "FR", "city": "Lyon"}))
    client = TestClient(app)
    data = _send(client).json()
    slug = data["application"]["slug"]
    monkeypatch.setattr(verify, "fetch_url", _file_for(slug))
    admin = admin_client()
    done = admin.post(f"/admin/api/applications/{data['id']}/approve", json={"rev": 0}, headers=W)
    assert done.status_code == 200, done.text
    return client, data, admin, slug


def _admins_view(admin, data):
    return next(i for i in admin.get("/admin/api/applications").json()["applications"] if i["id"] == data["id"])


def _decide(admin, data, what, **body):
    return admin.post(f"/admin/api/applications/{data['id']}/change/{what}", json=body, headers=W)


def test_a_con_suggests_a_change_and_the_admin_puts_it_online(online):
    client, data, admin, slug = online
    # Something the admin added meanwhile, which the con does not touch.
    from app import content

    raw = {**applications._entry(slug), "attendance": 900, "partner": {"tagline": "Fluff!"}}
    content.put_event(raw)
    events.clear_cache()
    asked = _edit(client, data, venue="Hall 3", note="We moved next door")
    assert asked.status_code == 200, asked.text
    assert asked.json()["pending"] == {"venue": "Hall 3"} and asked.json()["venue"] == "Hotel Fluff"
    assert events.get(slug).location_name == "Hotel Fluff"  # nothing is online yet
    view = _admins_view(admin, data)
    assert view["asks"] == [{"field": "Venue", "old": "Hotel Fluff", "new": "Hall 3"}] and view["ask_note"] == "We moved next door"
    assert admin.get("/admin/api/applications").json()["open"] == 1
    # Not a version the admin has not read.
    assert _decide(admin, data, "accept", rev=view["rev"] - 1).status_code == 422
    done = _decide(admin, data, "accept", rev=view["rev"])
    assert done.status_code == 200, done.text
    event, entry = events.get(slug), applications._entry(slug)
    assert event.location_name == "Hall 3" and event.name == "Fluffy Con"
    assert entry["attendance"] == 900 and entry["partner"] == {"tagline": "Fluff!"}
    mine = client.get(f"/api/applications/{data['id']}", headers={"X-Application-Key": data["key"]}).json()
    assert mine["last"]["state"] == "accepted" and "pending" not in mine and mine["venue"] == "Hall 3"
    assert "team@fluffycon.org" not in json.dumps(applications.all_items())


def test_a_refused_change_leaves_the_page_and_says_why(online):
    client, data, admin, slug = online
    _edit(client, data, name="Best Con Ever")
    assert _decide(admin, data, "refuse", note="Is that the name now?").status_code == 200
    mine = client.get(f"/api/applications/{data['id']}", headers={"X-Application-Key": data["key"]}).json()
    assert mine["last"] == {**mine["last"], "state": "refused", "note": "Is that the name now?"}
    assert events.get(slug).name == "Fluffy Con" and mine["name"] == "Fluffy Con"
    assert _decide(admin, data, "accept").status_code == 422


def test_a_change_can_be_taken_back_and_needs_to_be_one(online):
    client, data, admin, slug = online
    assert _edit(client, data).status_code == 422  # the same as the page
    _edit(client, data, venue="Hall 3")
    key = {"X-Application-Key": data["key"], **W, **CF}
    taken = client.post(f"/api/applications/{data['id']}/withdraw", headers=key).json()
    assert taken["status"] == "approved" and "pending" not in taken
    assert events.get(slug) is not None


@pytest.mark.parametrize("already_orphaned", [False, True])
def test_a_new_event_inherits_nothing_from_a_deleted_one(online, already_orphaned):
    """Same link, another con: no advisory, forecast, contact, role, tick or edit link."""
    from app import content, discord

    client, data, admin, slug = online
    entry = applications._entry(slug)
    content.put_warning({"id": "fw1", "event": slug, "start": "2027-08-01", "end": "2027-08-09"})
    content.put_forecast({"id": "fc1", "event": slug})
    content.put_contact(slug, "Laffie", True)
    discord.set_event(slug, "123456789012345678", "223456789012345678", None)
    content.put_forecast({"id": "fc2", "event": "another-con"})
    assert verify.record(verify.OWN, slug)["verified"]
    if already_orphaned:  # deleted by a version before this
        content.delete_event(slug)
        events.clear_cache()
    else:
        assert admin.delete(f"/admin/api/events/{slug}", headers=W).status_code == 200
        assert slug not in discord.event_settings()  # the role opens the desk no longer
    assert admin.put(f"/admin/api/events/{slug}", json=entry, headers=W).status_code == 200
    assert content.warning_rows() == [] and content.contact_rows(slug) == []
    assert [f["id"] for f in content.forecast_rows()] == ["fc2"]
    assert slug not in discord.event_settings() and verify.record(verify.OWN, slug) is None
    assert _edit(client, data, venue="Hall 3").status_code >= 400
    # Saved again, it keeps what is its own.
    content.put_contact(slug, "Laffie", True)
    assert admin.put(f"/admin/api/events/{slug}", json=entry, headers=W).status_code == 200
    assert content.contact_rows(slug)


def test_a_new_place_brings_its_time_zone_and_drops_the_old_stations(online):
    client, data, admin, slug = online
    from app import content

    content.put_event({**applications._entry(slug), "dwd": {"station_id": "10384"}})
    events.clear_cache()
    _edit(client, data, latitude=52.52, longitude=13.4, city="Berlin")
    view = _admins_view(admin, data)
    assert view["asks_pin"]["far"] and view["asks_pin"]["km"] > 500
    assert _decide(admin, data, "accept", rev=view["rev"]).status_code == 200
    entry = applications._entry(slug)
    assert entry["timezone"] == "Europe/Berlin" and entry["location"]["country"] == "DE" and "dwd" not in entry


def test_the_times_of_day_the_admin_set_stay(online):
    _client, data, _admin, slug = online
    base = applications.live_details(slug)
    pending = {**base, "base": base, "end": "2027-08-09", "start": "2027-08-05"}
    raw = {"slug": slug, "start": "2027-08-04T14:00", "end": "2027-08-08T18:00", "location": {}}
    new = applications.changed_entry(raw, pending, {})
    assert (new["start"], new["end"]) == ("2027-08-05T14:00", "2027-08-09T18:00")
    # Until midnight is the day before: the last day is meant whole.
    assert applications.changed_entry({**raw, "end": "2027-08-08T00:00"}, pending, {})["end"] == "2027-08-09"


@pytest.mark.parametrize("start, end, shown, asked, new_end", [
    ("2027-08-06T18:00", "2027-08-08T02:00", "2027-08-07", "2027-08-08", "2027-08-09T02:00"),
    ("2027-08-06T18:00", "2027-08-08T02:00", "2027-08-07", "2027-08-06", "2027-08-07T02:00"),
    ("2027-08-06T20:00", "2027-08-07T02:00", "2027-08-06", "2027-08-07", "2027-08-08T02:00"),
    ("2027-08-06T18:00", "2027-08-08T18:00", "2027-08-08", "2027-08-09", "2027-08-09T18:00"),
    ("2027-08-06", "2027-08-08", "2027-08-08", "2027-08-09", "2027-08-09"),
])
def test_a_last_night_past_midnight_stays_whole(online, start, end, shown, asked, new_end):
    client, data, admin, slug = online
    from app import content

    content.put_event({**applications._entry(slug), "start": start, "end": end})
    events.clear_cache()
    assert applications.live_details(slug)["end"] == shown
    _edit(client, data, start=start[:10], end=asked)
    assert _decide(admin, data, "accept", rev=_admins_view(admin, data)["rev"]).status_code == 200
    assert applications._entry(slug)["end"] == new_end and applications.live_details(slug)["end"] == asked


def test_a_dance_moves_to_another_evening(online):
    client, data, admin, slug = online
    from app import content

    content.put_event({**applications._entry(slug), "start": "2027-08-06T20:00", "end": "2027-08-07T02:00"})
    events.clear_cache()
    _edit(client, data, start="2027-08-13", end="2027-08-13")
    assert _decide(admin, data, "accept", rev=_admins_view(admin, data)["rev"]).status_code == 200
    entry = applications._entry(slug)
    assert (entry["start"], entry["end"]) == ("2027-08-13T20:00", "2027-08-14T02:00")


def test_another_website_without_proof_takes_the_tick(online, monkeypatch):
    client, data, admin, slug = online
    assert verify.record(verify.OWN, slug)["verified"]
    asked = _edit(client, data, website="https://eurofurence.org").json()
    assert asked["domain"] == "eurofurence.org" and asked["how"]["file_url"].startswith("https://eurofurence.org/")
    monkeypatch.setattr(verify, "fetch_url", lambda *a: (_ for _ in ()).throw(verify.VerifyError("no file")))
    assert _decide(admin, data, "accept").status_code == 200
    record = verify.record(verify.OWN, slug)
    assert not record["verified"] and record["domain"] == "eurofurence.org"
    # With the file there, a website keeps it.
    monkeypatch.setattr(verify, "fetch_url", _file_for(slug))
    _edit(client, data, website="https://fluffycon.org")
    key = {"X-Application-Key": data["key"], **W, **CF}
    assert client.post(f"/api/applications/{data['id']}/check", headers=key).json()["proof"]["ok"]
    _decide(admin, data, "accept")
    assert verify.record(verify.OWN, slug)["verified"]


def test_taking_the_website_off_takes_the_tick(online):
    client, data, admin, slug = online
    assert verify.record(verify.OWN, slug)["verified"]
    asked = _edit(client, data, website="").json()
    assert asked["pending"] == {"website": ""} and "how" not in asked
    assert _admins_view(admin, data)["ask_proof"] == {}
    assert _decide(admin, data, "accept").status_code == 200
    assert events.get(slug).website == "" and not verify.record(verify.OWN, slug)["verified"]


def test_the_approval_brings_a_link_that_works(catalogue, quick, post, monkeypatch):
    from app.cons import placeinfo

    monkeypatch.setattr(placeinfo, "lookup", lambda lat, lon: {"timezone": "Europe/Paris", "country": "FR"})
    client = TestClient(app)
    data = _send(client, lang="de").json()
    admin_client().post(f"/admin/api/applications/{data['id']}/approve", json={}, headers=W)
    assert len(post) == 2 and post[1]["Subject"] == "[Weatherfur] Fluffy Con ist online"
    slug = data["application"]["slug"]
    said = post[1].get_body(("plain",)).get_content()
    assert f"https://weatherfur.org/e/{slug}\n" in said
    key = re.search(rf"add-event#{data['id']}\.([\w-]+)", said).group(1)
    assert key != data["key"] and key not in json.dumps(applications.all_items())
    for mine in (key, data["key"]):  # the first link still works too
        assert client.get(f"/api/applications/{data['id']}/details", headers={"X-Application-Key": mine}).json()["live"] is True
    assert applications.all_items()[0]["email"] == ""


def _key_of(message, data) -> str:
    return re.search(rf"add-event#{data['id']}\.([\w-]+)", message.get_body(("plain",)).get_content()).group(1)


def _open(client, data, key) -> int:
    return client.get(f"/api/applications/{data['id']}", headers={"X-Application-Key": key}).status_code


def _lost(client, email, **over):
    return client.post("/api/applications/link", json={"email": email, **over}, headers={**W, **CF})


def test_a_lost_link_comes_again_by_email(catalogue, quick, post):
    client = TestClient(app)
    data = _send(client).json()
    known = _lost(client, " Team@FluffyCon.org ", lang="de")
    assert known.status_code == 202 and len(post) == 2
    assert "Dein neuer Link" in post[1]["Subject"]
    key = _key_of(post[1], data)
    assert key != data["key"] and key not in json.dumps(applications.all_items())
    assert _open(client, data, key) == 200 and _open(client, data, data["key"]) == 200
    # A stranger learns nothing, and nothing is sent.
    unknown = _lost(client, "stranger@fluffycon.org")
    assert (unknown.status_code, unknown.json()) == (known.status_code, known.json()) and len(post) == 2
    assert _lost(client, "no address").status_code == 422


def test_all_events_of_an_address_in_one_letter(catalogue, quick, post):
    client = TestClient(app)
    both = [_send(client, name=name).json() for name in ("Forest Furwalk", "Furry Meet")]
    before = len(post)
    assert applications.send_links("team@fluffycon.org", "en") == 2 and len(post) == before + 1
    for data in both:
        assert _open(client, data, _key_of(post[-1], data)) == 200


def test_after_the_approval_a_fingerprint_is_enough(catalogue, quick, post, monkeypatch):
    from app.cons import placeinfo

    monkeypatch.setattr(placeinfo, "lookup", lambda lat, lon: {"timezone": "Europe/Paris", "country": "FR"})
    client, admin = TestClient(app), admin_client()
    data = _send(client).json()
    admin.post(f"/admin/api/applications/{data['id']}/approve", json={}, headers=W)
    kept = json.dumps(applications.all_items())
    assert "team@fluffycon.org" not in kept and applications.all_items()[0]["owner"]
    assert "owner" not in _admins_view(admin, data) and "links" not in _admins_view(admin, data)
    assert _lost(client, "team@fluffycon.org").status_code == 202
    assert _open(client, data, _key_of(post[-1], data)) == 200
    # The event over, the fingerprint goes too.
    end = events.get(data["application"]["slug"]).end.timestamp()
    assert applications.all_items(end + 60)[0]["owner"] == ""


def test_a_declined_request_leaves_no_fingerprint(catalogue, quick, post):
    client = TestClient(app)
    data = _send(client).json()
    admin_client().post(f"/admin/api/applications/{data['id']}/decline", json={}, headers=W)
    sent = len(post)
    assert _lost(client, "team@fluffycon.org").status_code == 202 and len(post) == sent
    assert not applications.all_items()[0].get("owner")


def test_a_stranger_asking_pushes_no_link_out(catalogue, quick, post, monkeypatch):
    monkeypatch.setattr(applications.per_lost_address, "limit", 100)
    client = TestClient(app)
    data = _send(client).json()
    for _ in range(12):
        applications.send_links("team@fluffycon.org", "en")
    assert _open(client, data, data["key"]) == 200
    assert _open(client, data, _key_of(post[-1], data)) == 200
    assert _open(client, data, _key_of(post[1], data)) == 404  # of those never opened, the newest few


def test_one_address_gets_few_letters_a_day(catalogue, quick, post):
    client = TestClient(app)
    _send(client)
    for _ in range(applications.LOST_PER_HOUR):
        assert _lost(client, "team@fluffycon.org").status_code == 202
    assert len(post) == 1 + applications.LOST_PER_ADDRESS
    assert _lost(client, "team@fluffycon.org").status_code == 429


def test_a_new_link_stops_the_old_ones(catalogue, quick, post):
    client = TestClient(app)
    data = _send(client).json()
    url = f"/api/applications/{data['id']}/renew"
    assert client.post(url, headers={**W, "X-Application-Key": "wrong"}).status_code == 404
    key = client.post(url, headers={**W, "X-Application-Key": data["key"]}).json()["key"]
    assert _open(client, data, key) == 200 and _open(client, data, data["key"]) == 404


def test_the_first_versions_links_go_on_working(catalogue, quick):
    import hashlib

    client = TestClient(app)
    data = _send(client).json()
    with applications._lock:
        items = applications._load()
        items[0].pop("links")
        items[0]["key_hash"] = hashlib.sha256(b"from-before-12345").hexdigest()
        applications._store(items)
    assert _open(client, data, "from-before-12345") == 200 and _open(client, data, data["key"]) == 404


def test_the_admin_hands_over_to_another_address(online, post):
    client, data, admin, _slug = online
    url = f"/admin/api/applications/{data['id']}/link"
    assert client.post(url, json={"email": "new@fluffycon.org"}, headers=W).status_code in (401, 403)
    assert admin.post(url, json={"email": "nonsense"}, headers=W).status_code == 422
    assert admin.post(url, json={"email": "new@fluffycon.org"}, headers=W).status_code == 200
    assert post[-1]["To"] == "new@fluffycon.org"
    assert _open(client, data, _key_of(post[-1], data)) == 200 and _open(client, data, data["key"]) == 404
    sent = len(post)
    assert applications.send_links("team@fluffycon.org", "en") == 0 and len(post) == sent
    assert applications.send_links("new@fluffycon.org", "en") == 1


def test_the_link_lives_as_long_as_the_event(online):
    client, data, _admin, slug = online
    end = events.get(slug).end.timestamp()
    applications.all_items(end - 60)
    kept = applications.all_items(end + 86400)
    assert kept and kept[0]["note"] == "" and not applications.editable(kept[0], end + 60)
    assert applications.all_items(end + (applications.KEEP_DAYS + 1) * 86400) == []


# ---------------------------------------------------------------- pictures, colours, the kept address


def _photo(colour=(20, 120, 160), size=(1600, 600), fmt="PNG") -> bytes:
    import io

    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, fmt)
    return out.getvalue()


def _upload(client, data, kind="cover", picture=None, key=None):
    return client.post(f"/api/applications/{data['id']}/image?kind={kind}", content=picture or _photo(),
                       headers={**W, **CF, "X-Application-Key": key or data["key"]})


COLOURS = {"style": "tint", "accent": "#336699", "ground": "#114433"}


def test_pictures_wait_until_the_admin_says_yes(online):
    client, data, admin, slug = online
    assert _upload(client, data, key="wrong").status_code == 404
    sent = _upload(client, data)
    assert sent.status_code == 201, sent.text
    cover = sent.json()["address"]
    logo = _upload(client, data, "logo", _photo((200, 30, 30), (400, 400))).json()["address"]
    asked = _edit(client, data, cover=cover, logo=logo, cover_credit="Somebody", **COLOURS)
    assert asked.status_code == 200, asked.text
    # Nobody else sees them yet, and the page is as it was.
    image = cover.split("/")[-1].split(".")[0]
    assert client.get(cover).status_code == 404 and client.get(logo).status_code == 404
    assert client.get(f"/api/applications/{data['id']}/image/{image}").status_code == 404
    assert client.get(f"/admin/api/applications/{data['id']}/image/{image}").status_code in (401, 403)
    assert client.get(f"/api/applications/{data['id']}/image/{image}", headers={"X-Application-Key": data["key"]}).status_code == 200
    assert admin.get(f"/admin/api/applications/{data['id']}/image/{image}").status_code == 200
    assert not events.get(slug).cover_image and not events.get(slug).look
    view = _admins_view(admin, data)
    assert view["looks"]["cover"] == cover and view["looks_now"]["cover"] == "" and view["looks"]["shades"]["day"]["button"]
    assert view["asks"] == [{"field": "Photo credit", "old": "", "new": "Somebody"}]
    done = _decide(admin, data, "accept", rev=view["rev"])
    assert done.status_code == 200, done.text
    event = events.get(slug)
    assert event.cover_image == cover and event.partner.logo == logo and event.cover_credit == "Somebody"
    assert dict(event.look)["accent"] == "#336699"
    assert client.get(cover).status_code == 200 and client.get(logo).status_code == 200
    from app import content

    assert content.pending_images() == []
    # Taking them off again is a change like any other.
    assert _edit(client, data, cover="", logo="", style="").status_code == 200
    assert events.get(slug).cover_image == cover
    assert _decide(admin, data, "accept").status_code == 200
    event = events.get(slug)
    assert not event.cover_image and not event.partner.logo and not event.look


def test_a_request_brings_its_looks_along(catalogue, quick, monkeypatch):
    from app.cons import placeinfo

    monkeypatch.setattr(placeinfo, "lookup", lambda lat, lon: {"timezone": "Europe/Paris", "country": "FR"})
    client = TestClient(app)
    data = _send(client).json()
    cover = _upload(client, data).json()["address"]
    assert _edit(client, data, cover=cover, **COLOURS).status_code == 200
    assert client.get(cover).status_code == 404
    # A form from before there were looks says nothing about them: they stay.
    assert _edit(client, data, venue="Hall 3").status_code == 200
    done = admin_client().post(f"/admin/api/applications/{data['id']}/approve", json={}, headers=W)
    assert done.status_code == 200, done.text
    event = events.get(data["application"]["slug"])
    assert event.cover_image == cover and event.location_name == "Hall 3" and client.get(cover).status_code == 200


def test_a_refused_picture_is_forgotten(online, monkeypatch):
    from app import content
    from app.signup import applook

    client, data, admin, _slug = online
    monkeypatch.setattr(applook, "UNUSED_S", 0)
    cover = _upload(client, data).json()["address"]
    assert _edit(client, data, cover=cover).status_code == 200 and len(content.pending_images()) == 1
    assert _decide(admin, data, "refuse", note="Not yours?").status_code == 200
    assert content.pending_images() == [] and client.get(cover).status_code == 404


def test_only_its_own_pictures_and_real_ones(catalogue, quick, monkeypatch):
    from app import content
    from app.signup import applook

    client = TestClient(app)
    mine, other = _send(client).json(), _send(client, name="Forest Furwalk").json()
    cover = _upload(client, mine).json()["address"]
    for body in ({"cover": cover}, {"cover": "https://example.org/x.png"}, {"logo": "/uploads/../x"}):
        assert _edit(client, other, **body).status_code == 422
    assert _edit(client, mine, logo=cover).status_code == 422  # a banner is no logo
    assert _edit(client, mine, style="tint", accent="red").status_code == 422
    assert _upload(client, mine, picture=b"<svg xmlns='http://www.w3.org/2000/svg'/>").status_code == 422
    assert _upload(client, mine, picture=_photo(fmt="TIFF")).status_code == 422
    assert client.post(f"/api/applications/{mine['id']}/image?kind=cover", content=_photo(),
                       headers={"X-Application-Key": mine["key"]}).status_code == 403
    monkeypatch.setattr(applook, "MAX_BYTES", 100)
    assert _upload(client, mine).status_code == 413
    monkeypatch.setattr(applook, "MAX_BYTES", 10 ** 7)
    # Few wait at a time, and never at the cost of the one that is used.
    assert _edit(client, mine, cover=cover).status_code == 200
    for n in range(applook.MAX_EACH + 3):
        assert _upload(client, mine, picture=_photo((n * 9, 0, 90))).status_code == 201
    waiting = [r["id"] for r in content.pending_images() if r["app"] == mine["id"]]
    assert len(waiting) == applook.MAX_EACH and cover.split("/")[-1][:24] in waiting
    monkeypatch.setattr(applications.per_picture, "limit", 1)
    assert _upload(client, mine).status_code == 429
    client.post(f"/api/applications/{mine['id']}/withdraw", headers={"X-Application-Key": mine["key"], **W, **CF})
    assert [r for r in content.pending_images() if r["app"] == mine["id"]] == []


def test_the_address_is_never_written_in_plain_text(catalogue, quick):
    from app import content

    client = TestClient(app)
    data = _send(client).json()
    assert "team@fluffycon.org" not in content.get_meta(applications.KEY)
    assert _admins_view(admin_client(), data)["email"] == "team@fluffycon.org"
    # One from before is encrypted as soon as somebody looks.
    raw = json.loads(content.get_meta(applications.KEY))
    raw[0].pop("email_box")
    for key in ("keep", "logo", "cover", "cover_focus", "cover_credit", "style", "accent", "ground"):
        raw[0].pop(key)
    content.set_meta(applications.KEY, json.dumps([{**raw[0], "email": "old@fluffycon.org"}]))
    assert applications.all_items()[0]["email"] == "old@fluffycon.org"
    assert "old@fluffycon.org" not in content.get_meta(applications.KEY)
    assert _edit(client, data, email="old@fluffycon.org", venue="Hall 3").json()["venue"] == "Hall 3"


def test_a_rollback_and_back_again_loses_no_address(catalogue, quick):
    from app import content

    client = TestClient(app)
    data = _send(client).json()
    raw = json.loads(content.get_meta(applications.KEY))
    assert raw[0]["email"] == "" and raw[0]["email_box"]  # the older version reads "email"
    content.set_meta(applications.KEY, json.dumps([{**raw[0], "email": "newer@fluffycon.org"}]))
    assert applications.all_items()[0]["email"] == "newer@fluffycon.org"
    assert "newer@" not in content.get_meta(applications.KEY)
    assert _edit(client, data, email="newer@fluffycon.org", venue="Hall 3").status_code == 200


def test_the_address_stays_only_with_the_tick(catalogue, quick, post, monkeypatch):
    from app.cons import placeinfo

    monkeypatch.setattr(placeinfo, "lookup", lambda lat, lon: {"timezone": "Europe/Paris", "country": "FR"})
    client, admin = TestClient(app), admin_client()
    data = _send(client, keep=True).json()
    admin.post(f"/admin/api/applications/{data['id']}/approve", json={}, headers=W)
    assert applications.all_items()[0]["email"] == "team@fluffycon.org"
    # So it hears what became of a change.
    _edit(client, data, venue="Hall 3")
    sent = len(post)
    _decide(admin, data, "accept")
    assert len(post) == sent + 1 and post[-1]["To"] == "team@fluffycon.org" and "add-event#" not in _words(post[-1])
    # Another address gets letters, but whoever sets it does not own the event.
    url, key = f"/api/applications/{data['id']}/contact", {"X-Application-Key": data["key"], **W}
    assert client.post(url, json={"email": "x@example.org"}, headers=W).status_code == 404
    assert client.post(url, json={"email": "nonsense"}, headers=key).status_code == 422
    assert client.post(url, json={"email": "x@example.org"}, headers=key).json() == {"email": "x@example.org", "keep": True}
    assert applications.send_links("x@example.org", "en") == 0 and applications.send_links("team@fluffycon.org", "en") == 1
    # Taken back, or the event over: gone.
    end = events.get(data["application"]["slug"]).end.timestamp()
    assert client.post(url, json={"email": ""}, headers=key).json()["keep"] is False
    assert applications.all_items()[0]["email"] == ""
    client.post(url, json={"email": "x@example.org"}, headers=key)
    assert applications.all_items(end + 60)[0]["email"] == ""


def test_declined_means_deleted_even_with_the_tick(catalogue, quick, post):
    client = TestClient(app)
    data = _send(client, keep=True).json()
    admin_client().post(f"/admin/api/applications/{data['id']}/decline", json={}, headers=W)
    assert applications.all_items()[0]["email"] == "" and applications.all_items()[0]["keep"] is False


def test_the_colours_as_the_page_will_wear_them(catalogue):
    client = TestClient(app)
    url = "/api/applications/colours"
    fine = client.get(url, params=COLOURS, headers=W)
    assert fine.status_code == 200 and "--blue" in fine.text
    assert "x.org" not in client.get(url, params={**COLOURS, "accent": "x.org"}, headers=W).text


def test_coordinates_as_people_paste_them():
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    if not node:
        pytest.skip("needs node")
    fine = ["51.3290, 12.3520", "51,3290 12,3520", "51.3290 N 12.3520 E", "N51.3290 E12.3520", "12.3520 E, 51.3290 N",
            "51°19'44.4\"N 12°21'07.2\"E", "51°19.74' N 12°21.12' E"]
    other = ["Hotel Fluff", "Main Street 12, 5", "", "51.3"]
    script = "const c=require(process.argv[1]);console.log(JSON.stringify(JSON.parse(process.argv[2]).map(c)))"
    path = str(Path(__file__).parent.parent / "static" / "coords.js")
    out = json.loads(subprocess.run([node, "-e", script, path, json.dumps(fine + other + ["95.1, 12.3"])],
                                    capture_output=True, text=True, check=True, timeout=30).stdout)
    for text, got in zip(fine, out):
        assert got and abs(got["lat"] - 51.329) < 1e-4 and abs(got["lon"] - 12.352) < 1e-4, text
    assert out[len(fine):-1] == [None] * len(other) and out[-1] == {"bad": True}
