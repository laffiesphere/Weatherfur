"""A con connects its own Discord server from the form (2026-12-28).

Nothing here talks to Discord: its answer to the code is a stand-in."""

from __future__ import annotations

import json
import re
import time
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from app import auth, discord
from app.signup import applications, discord_connect
from app.main import app
from tests.test_admin import CF, W, admin_client, catalogue  # noqa: F401  (a fixture)
from tests.test_applications import _body, _send, quick  # noqa: F401  (a fixture)

GUILD, ROLE = "999999999999999999", "888888888888888888"
TAB = "abcdef012345"
ANSWER = {
    "access_token": "t0ken", "scope": "",
    "guild": {"id": GUILD, "name": "Fluffy </script> Con", "roles": [
        {"id": GUILD, "name": "@everyone", "position": 0, "managed": False},
        {"id": "777777777777777777", "name": "Some Bot", "position": 9, "managed": True},
        {"id": "666666666666666666", "name": "Staff", "position": 5, "managed": False},
        {"id": ROLE, "name": "Furcaster", "position": 7, "managed": False},
    ]},
}


class Answer:
    def __init__(self, data, status=200):
        self.data, self.status_code = data, status

    def json(self):
        return self.data


@pytest.fixture
def on(monkeypatch):
    discord.use({"client_id": "111", "client_secret": "s3cret", "connect": "on"})
    asked = []

    def post(url, **kwargs):
        asked.append((url, kwargs.get("data")))
        return Answer(answers["now"], answers["status"])

    answers = {"now": json.loads(json.dumps(ANSWER)), "status": 200, "asked": asked}
    monkeypatch.setattr(discord_connect.requests, "post", post)
    return answers


def _start(client):
    away = client.get(f"/auth/discord/server?tab={TAB}", headers=CF, follow_redirects=False)
    assert away.status_code == 303
    return parse_qs(urlsplit(away.headers["location"]).query)


def _back(client, **query):
    page = client.get("/auth/discord/callback", params=query, headers=CF)
    assert page.status_code == 200
    return json.loads(re.search(r'id="discord-done">(.*?)</script>', page.text).group(1))


def _connect(client):
    return _back(client, code="good", state=_start(client)["state"][0], guild_id="123123123123123123")


def test_off_without_the_setting(catalogue, quick):
    discord.use({"client_id": "111", "client_secret": "s3cret"})
    client = TestClient(app)
    assert client.get(f"/auth/discord/server?tab={TAB}", follow_redirects=False).status_code == 404
    assert client.get("/auth/discord/callback?code=x&state=server.x").status_code == 404
    assert client.get("/api/applications/ticket").json()["discord"] is False
    # The two IDs, as before.
    assert _send(client, discord_guild=GUILD, discord_role=ROLE).status_code == 201


def test_discord_is_asked_for_no_permissions(on):
    query = _start(TestClient(app))
    assert query["scope"] == ["bot"] and query["permissions"] == ["0"] and query["response_type"] == ["code"]
    assert query["redirect_uri"][0].endswith("/auth/discord/callback")


def test_the_roles_come_back_by_name(on):
    data = _connect(TestClient(app))
    assert data["tab"] == TAB and data["server"] == "Fluffy </script> Con"
    # The highest first; not @everyone, not a bot's own.
    assert [r["name"] for r in data["roles"]] == ["Furcaster", "Staff"]
    # The server is the one in Discord's answer, not the one in the address.
    pick = discord_connect.read_pick(data["roles"][0]["pick"], time.time())
    assert pick == {"guild": GUILD, "server": "Fluffy </script> Con", "role": ROLE, "role_name": "Furcaster"}
    # The access token is given back at once.
    assert on["asked"][-1][0].endswith("/token/revoke")


def test_only_the_browser_that_asked(on):
    state = _start(TestClient(app))["state"][0]
    assert _back(TestClient(app), code="good", state=state) == {"tab": "", "problem": "old"}
    client = TestClient(app)
    _start(client)
    assert _back(client, code="good", state="server.other")["problem"] == "old"
    assert _back(client, code="good", state="server.\u00e4")["problem"] == "old"
    assert not on["asked"]


def test_what_can_go_wrong(on):
    client = TestClient(app)
    assert _back(client, error="access_denied", state=_start(client)["state"][0])["problem"] == "cancelled"
    on["now"]["guild"]["roles"] = on["now"]["guild"]["roles"][:2]
    assert _connect(client)["problem"] == "noroles"
    del on["now"]["guild"]
    assert _connect(client)["problem"] == "failed"
    on["status"] = 400
    assert _connect(client)["problem"] == "failed"


def test_a_pick_goes_into_the_application_and_the_event(catalogue, quick, on, monkeypatch):
    from app.cons import placeinfo

    monkeypatch.setattr(placeinfo, "lookup", lambda lat, lon: {"timezone": "Europe/Paris", "country": "FR", "city": "Lyon"})
    monkeypatch.setattr(applications, "check_proof", lambda item: {"ok": False, "method": "", "detail": "", "at": 1.0})
    client = TestClient(app)
    pick = _connect(client)["roles"][0]["pick"]
    sent = _send(client, discord_pick=pick)
    assert sent.status_code == 201, sent.text
    data = sent.json()
    assert GUILD not in json.dumps(data)
    mine = {"X-Application-Key": data["key"], **W, **CF}
    where = f"/api/applications/{data['id']}"
    held = client.get(f"{where}/details", headers=mine).json()
    assert held["discord_names"] == {"server": "Fluffy </script> Con", "role": "Furcaster"} and held["discord_connect"] is True

    # Changing something else keeps the server, and its names.
    same = _body(client, name="Fluffier Con", discord_guild=GUILD, discord_role=ROLE)
    assert client.post(f"{where}/edit", json=same, headers=mine).status_code == 200
    admin = admin_client()
    item = admin.get("/admin/api/applications").json()["applications"][0]
    assert item["discord_guild"] == GUILD and item["discord_names"]["role"] == "Furcaster"

    done = admin.post(f"/admin/api/applications/{data['id']}/approve", json={}, headers=W)
    assert done.status_code == 200, done.text
    entry = discord.event_settings()[done.json()["event"]]
    assert entry["guild_id"] == GUILD and entry["role_furcaster"] == ROLE


def test_the_server_can_be_taken_out_again(catalogue, quick, on):
    client = TestClient(app)
    data = _send(client, discord_pick=_connect(client)["roles"][0]["pick"]).json()
    mine = {"X-Application-Key": data["key"], **W, **CF}
    assert client.post(f"/api/applications/{data['id']}/edit", json=_body(client), headers=mine).status_code == 200
    item = applications.all_items()[0]
    assert item["discord_guild"] == item["discord_role"] == "" and item["discord_names"] is None


@pytest.mark.parametrize("fields", [
    {"discord_guild": GUILD, "discord_role": ROLE},  # typed, not connected
    {"discord_pick": "made.up"},
    # Signed by this site, but for something else, or too old.
    lambda: {"discord_pick": auth.sign({"t": int(time.time()), "k": "application"})},
    lambda: {"discord_pick": discord_connect.picks(ANSWER["guild"], time.time() - 90000)[0]["pick"]},
])
def test_only_a_connected_server_counts(catalogue, quick, on, fields):
    answer = _send(TestClient(app), **(fields() if callable(fields) else fields))
    assert answer.status_code == 422 and "connect your Discord server" in answer.json()["detail"]


def test_the_login_still_has_its_callback(on):
    # A state without the mark is a login's: here none is set up for it.
    assert TestClient(app).get("/auth/discord/callback?code=x&state=abc").status_code == 404
