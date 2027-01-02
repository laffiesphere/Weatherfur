"""Discord: logging in with a role, and the three webhooks (2026-12-22).

Nothing here talks to Discord: the token exchange, the member lookup and the
webhook calls are replaced by stand-ins.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from app import auth, discord
from app.hub import broadcast
from app.desk import furcasters
from app.main import app
from tests.test_admin import CF, W, _warning, catalogue  # noqa: F401  (a fixture)

SETTINGS = {
    "client_id": "111", "client_secret": "s3cret", "guild_id": "222",
    "role_furcaster": "333", "role_admin": "444",
    "webhook_warnings": "https://discord.test/api/webhooks/1/warn",
    "webhook_broadcast": "https://discord.test/api/webhooks/2/cast",
    "webhook_logs": "https://discord.test/api/webhooks/3/logs",
}


@pytest.fixture
def on(monkeypatch):
    discord.use(SETTINGS)
    monkeypatch.setattr(discord, "run_now", True)
    yield
    discord.use({})


@pytest.fixture
def member(monkeypatch):
    """Who Discord says is logging in; change ``member["roles"]``."""
    who: Dict[str, Any] = {"nick": "Nightpaw", "user": {"id": "9001", "username": "nightpaw"}, "roles": ["333"]}
    monkeypatch.setattr(discord, "_exchange", lambda code, uri: "token" if code == "good" else (_ for _ in ()).throw(discord.LoginRefused("Discord refused the login (400).")))
    # Other servers: who["elsewhere"] = {guild_id: member}.
    monkeypatch.setattr(discord, "_member", lambda token, guild: (who if who.get("in", True) else None)
                        if guild == "222" else who.get("elsewhere", {}).get(guild))
    monkeypatch.setattr(discord, "_revoke", lambda token: None)
    return who


@pytest.fixture
def posts(monkeypatch):
    """Every webhook call, instead of sending it."""
    sent: List[Dict[str, Any]] = []
    counter = iter(range(1000, 2000))

    def post(url, payload):
        sent.append({"how": "post", "url": url, "payload": payload})
        return str(next(counter))

    def edit(url, message_id, payload):
        sent.append({"how": "edit", "url": url, "id": message_id, "payload": payload})
        return True

    monkeypatch.setattr(discord, "post", post)
    monkeypatch.setattr(discord, "edit", edit)
    return sent


def login(client: TestClient, role: str = "furcaster", headers=None, code: str = "good"):
    started = client.get(f"/auth/discord/start?role={role}", headers=headers or {}, follow_redirects=False)
    assert started.status_code == 303, started.text
    query = parse_qs(urlsplit(started.headers["location"]).query)
    assert query["scope"] == ["identify guilds.members.read"] and query["client_id"] == ["111"]
    return client.get(f"/auth/discord/callback?code={code}&state={query['state'][0]}", headers=headers or {},
                      follow_redirects=False)


# ---------------------------------------------------------------- settings


def test_the_settings_file_and_the_environment(tmp_path, monkeypatch):
    path = tmp_path / "discord.env"
    path.write_text("# a comment\nDISCORD_CLIENT_ID=1585\nDISCORD_GUILD_ID=...\nexport DISCORD_ROLE_ADMIN='77'\n", encoding="utf-8")
    monkeypatch.setenv("EFW_DISCORD_ENV", str(path))
    monkeypatch.setenv("DISCORD_CLIENT_SECRET", "from-env")
    discord.use(None)
    c = discord.conf()
    assert c["client_id"] == "1585" and c["role_admin"] == "77" and c["client_secret"] == "from-env"
    assert c["guild_id"] == ""  # the placeholder counts as unset
    assert not discord.login_available("admin")
    discord.use({})


def test_without_settings_there_is_no_button_and_no_route(catalogue):
    client = TestClient(app)
    assert client.get("/furcaster/api/session").json()["discord"] is False
    assert client.get("/auth/discord/start?role=furcaster", follow_redirects=False).status_code == 404


# ---------------------------------------------------------------- logging in


def test_the_furcaster_role_opens_the_desk(catalogue, on, member, posts):
    client = TestClient(app)
    assert client.get("/furcaster/api/session", headers=CF).json()["discord"] is True
    page = login(client, headers=CF)
    assert page.status_code == 200 and 'url=/furcaster"' in page.text
    session = client.get("/furcaster/api/session", headers=CF).json()
    assert session["role"] == "furcaster" and session["name"] == "Nightpaw" and session["via"] == "discord"
    # No furcaster password set, and the desk works all the same.
    assert not auth.has_password("furcaster")
    assert client.post("/furcaster/api/warnings", json=_warning(), headers={**W, **CF}).status_code == 201


def test_without_the_role_or_the_server_there_is_no_login(catalogue, on, member):
    client = TestClient(app)
    member["roles"] = ["555"]
    page = login(client, headers=CF)
    assert page.status_code == 403 and "Furcaster role" in page.text
    member["in"] = False
    page = login(client, headers=CF)
    assert page.status_code == 403 and "not in a Discord server" in page.text
    assert client.get("/furcaster/api/session", headers=CF).json()["role"] is None


def test_a_bad_state_or_a_refused_code_logs_nobody_in(catalogue, on, member):
    client = TestClient(app)
    client.get("/auth/discord/start?role=furcaster", follow_redirects=False)
    assert client.get("/auth/discord/callback?code=good&state=forged", follow_redirects=False).status_code == 400
    assert login(client, code="bad").status_code == 502
    assert client.get("/auth/discord/callback?error=access_denied").status_code == 403
    assert client.get("/furcaster/api/session").json()["role"] is None


def test_the_admin_role_and_only_from_home(catalogue, on, member):
    member["roles"] = ["333"]
    client = TestClient(app)
    assert login(client, "admin").status_code == 403
    member["roles"] = ["444"]
    assert login(client, "admin").status_code == 200
    session = client.get("/admin/api/session").json()
    assert session["role"] == "admin" and session["name"] == "Nightpaw"
    # The admin role opens the desk too.
    assert login(client, "furcaster").status_code == 200
    # Through the tunnel: no admin, not even its Discord route.
    outside = TestClient(app)
    assert outside.get("/auth/discord/start?role=admin", headers=CF, follow_redirects=False).status_code == 404


def test_the_admin_role_brings_its_name_to_the_desk(catalogue, on, member):
    member["roles"] = ["444"]
    client = TestClient(app)
    assert login(client, "admin").status_code == 200
    assert client.post("/admin/api/desk", headers={"X-FW-Request": "1"}).status_code == 200
    session = client.get("/furcaster/api/session").json()
    assert session["via"] == "discord" and session["name"] == "Nightpaw" and "cards_all" in session["can"]
    assert client.get("/furcaster/api/cards").json()["discord"] is True  # known by id: a card of their own
    auth.end_discord_sessions()
    assert client.get("/furcaster/api/session").json()["role"] is None


def test_a_discord_session_is_short_and_can_be_ended(catalogue, on, member):
    token, lasts = auth.issue("furcaster", who={"name": "Nightpaw", "id": "9001"})
    assert lasts == auth.DISCORD_HOURS * 3600
    assert auth.session_info(token)["name"] == "Nightpaw"
    auth.end_discord_sessions()
    assert auth.session_role(token) is None
    token, _ = auth.issue("furcaster", who={"name": "Nightpaw", "id": "9001"})
    discord.use({})  # Discord switched off: its sessions are over
    assert auth.session_role(token) is None
    # A password session is not touched by any of it.
    auth.set_password("furcaster", "paws up 2027!")
    token, _ = auth.issue("furcaster")
    assert auth.session_info(token) == {"role": "furcaster", "via": "password", "name": "", "events": None}


# ---------------------------------------------------------------- warnings


def test_a_warning_is_posted_edited_ended_and_withdrawn(catalogue, on, posts):
    item = furcasters.create(furcasters.WarningIn(**_warning(level="red", text="@everyone inside now")))
    assert posts[-1]["how"] == "post"
    embed = posts[-1]["payload"]["embeds"][0]
    assert embed["title"].startswith("Act now: Storm over the park") and embed["color"] == 0xE5484D
    assert "<t:" in embed["fields"][2]["value"] and embed["author"]["name"] == "Furcaster Laffie"
    furcasters.update(item["id"], furcasters.WarningIn(**_warning(title="Storm, later")))
    assert posts[-1]["how"] == "edit" and posts[-1]["id"] == "1000"
    furcasters.end_now(item["id"])
    assert posts[-1]["payload"]["embeds"][0]["title"].startswith("Ended:")
    furcasters.delete(item["id"])
    assert posts[-1]["how"] == "edit" and posts[-1]["payload"]["embeds"][0]["title"].startswith("Withdrawn:")


def test_no_webhook_no_posts(catalogue, posts):
    furcasters.create(furcasters.WarningIn(**_warning()))
    assert posts == []


def test_mentions_are_never_parsed(monkeypatch):
    seen = {}

    class Answer:
        status_code = 200
        content = b'{"id": "42"}'

        def json(self):
            return {"id": "42"}

    def request(method, url, json=None, timeout=None):
        seen.update(method=method, url=url, json=json)
        return Answer()

    monkeypatch.setattr(discord.requests, "request", request)
    assert discord.post("https://discord.test/api/webhooks/1/x", {"content": "@everyone"}) == "42"
    assert seen["json"]["allowed_mentions"] == {"parse": []} and seen["url"].endswith("?wait=true")


def test_the_desk_test_notification_reports_discord(catalogue, on, posts):
    client = TestClient(app)
    auth.set_password("furcaster", "paws up 2027!")
    client.post("/furcaster/api/login", json={"password": "paws up 2027!"}, headers={**W, **CF})
    answer = client.post("/furcaster/api/test-notification", json={"event": "test-meet", "author": "Laffie"},
                         headers={**W, **CF})
    assert answer.status_code == 201, answer.text
    line = [c for c in answer.json()["channels"] if c["id"] == "discord"][0]
    assert line["state"] == "sent"
    assert posts[-1]["payload"]["embeds"][0]["title"].startswith("Test, please ignore")


# ---------------------------------------------------------------- the broadcast


def _cast(**over):
    now = datetime.now(timezone.utc)
    body = {"level": "maintenance", "title": "Maintenance tonight", "text": "Expect gaps.", "visitors": True,
            "start": (now + timedelta(hours=1)).isoformat(), "end": (now + timedelta(hours=3)).isoformat()}
    body.update(over)
    return body


def test_the_broadcast_is_posted_edited_and_cleared(on, posts):
    broadcast.save(_cast())
    assert posts[-1]["how"] == "post" and posts[-1]["url"].endswith("/cast")
    assert posts[-1]["payload"]["embeds"][0]["title"] == "Maintenance: Maintenance tonight"
    broadcast.save(_cast(title="Maintenance tomorrow"))
    assert posts[-1]["how"] == "edit"
    broadcast.clear()
    assert posts[-1]["how"] == "edit" and posts[-1]["payload"]["embeds"][0]["title"].startswith("Over:")
    # After a clear, the next one is a new message.
    broadcast.save(_cast())
    assert posts[-1]["how"] == "post"


# ---------------------------------------------------------------- the log


def test_errors_are_bundled_and_secrets_hidden(on, posts):
    handler = discord.LogHandler()
    log = logging.getLogger("app.somewhere")
    log.addHandler(handler)
    try:
        for _ in range(3):
            log.error("Feed down: token=abc123 at %s", "https://discord.com/api/webhooks/1/secretpart")
        log.warning("only a warning")
        logging.getLogger("app.discord").error("never sent: a loop otherwise")
        handler.flush_now()
    finally:
        log.removeHandler(handler)
        if handler._timer:  # noqa: SLF001
            handler._timer.cancel()  # noqa: SLF001
    assert len(posts) == 1
    embed = posts[0]["payload"]["embeds"][0]
    assert embed["title"] == "ERROR ×3: app.somewhere"
    assert "abc123" not in embed["description"] and "secretpart" not in embed["description"]


def _emit(handler, msg, level=logging.ERROR):
    handler.emit(logging.LogRecord("app.x", level, __file__, 1, msg, (), None))
    handler.flush_now()
    if handler._timer:  # noqa: SLF001
        handler._timer.cancel()  # noqa: SLF001


def test_at_most_so_many_log_posts_an_hour(on, posts, monkeypatch):
    monkeypatch.setattr(discord, "LOG_PER_HOUR", 2)
    handler = discord.LogHandler()
    for n in range(4):
        _emit(handler, f"broken {n}")
    assert len(posts) == 2


def test_the_same_line_once_an_hour_with_its_repeats(on, posts, monkeypatch):
    handler = discord.LogHandler()
    for _ in range(3):
        _emit(handler, "station quiet")
    assert len(posts) == 1
    monkeypatch.setattr(discord, "LOG_SAME_S", 0.0)
    _emit(handler, "station quiet")
    assert len(posts) == 2 and posts[-1]["payload"]["embeds"][0]["title"] == "ERROR ×3: app.x"


def test_critical_only(posts, monkeypatch):
    discord.use(SETTINGS | {"log_level": "critical"})
    monkeypatch.setattr(discord, "run_now", True)
    handler = discord.LogHandler()
    _emit(handler, "an error")
    assert posts == []
    _emit(handler, "it is on fire", logging.CRITICAL)
    assert len(posts) == 1


# ---------------------------------------------------------------- each con's own Discord


CON_HOOK = "https://discord.com/api/webhooks/123456789012345678/abcdefghijklmnopqrstuvwxyz"


def test_a_cons_own_role_opens_the_desk_for_that_con_only(catalogue, on, member, posts):
    discord.set_event("test-meet", "999999999999999999", "888888888888888888", None)
    member["in"] = False  # not in this site's own server
    member["elsewhere"] = {"999999999999999999": {"nick": "Rainfox", "user": {"id": "7"}, "roles": ["888888888888888888"]}}
    client = TestClient(app)
    assert login(client, headers=CF).status_code == 200
    session = client.get("/furcaster/api/session", headers=CF).json()
    assert session["name"] == "Rainfox" and session["events"] == ["test-meet"]
    assert [e["slug"] for e in client.get("/furcaster/api/events", headers=CF).json()["events"]] == ["test-meet"]
    assert client.post("/furcaster/api/warnings", json=_warning(), headers={**W, **CF}).status_code == 201
    refused = client.post("/furcaster/api/warnings", json=_warning(event="other-con"), headers={**W, **CF})
    assert refused.status_code == 403
    # The models are every con's: no switch for a one-con login.
    assert client.get("/furcaster/api/models", headers=CF).json()["may_switch"] is False
    assert client.put("/furcaster/api/models", json={"sources": {}, "author": "Rainfox"}, headers={**W, **CF}).status_code == 403
    # The admin role is not given by a con's server.
    assert login(TestClient(app), "admin").status_code == 403


def test_without_the_cons_role_nothing(catalogue, on, member):
    discord.set_event("test-meet", "999999999999999999", "888888888888888888", None)
    member["in"] = False
    member["elsewhere"] = {"999999999999999999": {"nick": "Rainfox", "user": {"id": "7"}, "roles": []}}
    page = login(TestClient(app), headers=CF)
    assert page.status_code == 403 and "Furcaster role" in page.text


def test_only_a_con_set_up_is_enough_for_the_button(catalogue):
    discord.use({"client_id": "111", "client_secret": "s"})
    assert not discord.login_available("furcaster")
    discord.set_event("test-meet", "999999999999999999", "888888888888888888", None)
    assert discord.login_available("furcaster") and not discord.login_available("admin")


def test_a_cons_warnings_go_to_its_channel_and_the_overview(catalogue, on, posts):
    discord.set_event("test-meet", "", "", CON_HOOK)
    item = furcasters.create(furcasters.WarningIn(**_warning()))
    assert [p["url"] for p in posts] == [CON_HOOK, SETTINGS["webhook_warnings"]]
    furcasters.end_now(item["id"])
    assert [(p["how"], p["url"]) for p in posts[2:]] == [("edit", CON_HOOK), ("edit", SETTINGS["webhook_warnings"])]


def test_event_settings_are_checked(catalogue, on):
    with pytest.raises(ValueError, match="long number"):
        discord.set_event("test-meet", "abc", "888888888888888888", None)
    with pytest.raises(ValueError, match="both"):
        discord.set_event("test-meet", "999999999999999999", "", None)
    with pytest.raises(ValueError, match="webhook"):
        discord.set_event("test-meet", "", "", "https://evil.example/api/webhooks/1/x")
    discord.set_event("test-meet", "", "", CON_HOOK)
    discord.set_event("test-meet", "999999999999999999", "888888888888888888", None)  # webhook kept
    assert discord.event_settings()["test-meet"]["webhook_warnings"] == CON_HOOK
    discord.set_event("test-meet", "", "", "")
    assert "test-meet" not in discord.event_settings()


def test_the_admin_section_never_shows_a_webhook_key(catalogue, on, monkeypatch):
    monkeypatch.setattr(discord, "webhook_info", lambda url: {"state": "ok", "name": "Whale", "guild_id": "222"})
    from tests.test_admin import admin_client
    client = admin_client()
    answer = client.put("/admin/api/discord/events/test-meet", json={"webhook": CON_HOOK}, headers=W)
    assert answer.status_code == 200, answer.text
    text = answer.text
    assert "abcdefghijklmnop" not in text and "webhooks/123456789012345678/abcd" in text
    assert "s3cret" not in client.get("/admin/api/discord").text
    assert client.get("/admin/api/discord", headers=CF).status_code == 404  # not through the tunnel


def test_a_webhook_is_only_ever_asked_at_discord(monkeypatch):
    asked = []

    class Answer:
        status_code = 200

        def json(self):
            return {"id": "1", "name": "Whale", "guild_id": "222"}

    monkeypatch.setattr(discord.requests, "get", lambda url, **k: asked.append(url) or Answer())
    monkeypatch.setattr(discord, "_names", {})
    assert discord.webhook_info("http://192.168.7.9/api/webhooks/1/x")["state"] == "unknown"
    assert asked == []
    assert discord.webhook_info(CON_HOOK)["name"] == "Whale"
    assert asked == [f"{discord.API}/webhooks/123456789012345678/abcdefghijklmnopqrstuvwxyz"]
