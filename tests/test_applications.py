"""Applications: a con asks to be listed (2026-12-22).

Nothing goes on the site until the admin approves; the proof is the file the
Verified tick reads, or a DNS record; the applicant's key and email never
leave where they belong. Nothing here asks the internet.
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import applications, discord, events, verify
from app import federation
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
        "website": "https://fluffycon.org", "email": "team@fluffycon.org", "note": "Hello!",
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


def test_three_a_day_from_one_address(catalogue, quick):
    client = TestClient(app)
    for n in range(3):
        assert _send(client, name=f"Con number {n}").status_code == 201
    assert _send(client, name="One more").status_code == 429


@pytest.mark.parametrize("change, fragment", [
    ({"website": "http://fluffycon.org"}, "https://"),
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
    from app import placeinfo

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
