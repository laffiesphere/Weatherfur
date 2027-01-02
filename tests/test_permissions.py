"""What each Discord role may change, and the furcasters' cards (2026-12-26)."""

from __future__ import annotations

import io
import re

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import auth, discord
from app.desk import furcards, furcasters, permissions
from app.main import app
from tests.test_admin import CF, W, _warning, admin_client, catalogue, furcaster_client  # noqa: F401
from tests.test_discord import login, member, on, posts  # noqa: F401

H = {**W, **CF}
LEAD, ME = "555555555555555555", "900100000000000001"
CARDS = "/furcaster/api/cards"


@pytest.fixture
def desk(catalogue, on, member, posts):  # noqa: F811
    """Log in as someone with these roles."""

    def enter(*roles: str, user: str = ME) -> TestClient:
        member.update(roles=list(roles), user={"id": user, "username": "nightpaw"})
        client = TestClient(app)
        assert login(client, headers=CF).status_code == 200
        return client

    furcards.upload_limiter.reset()
    return enter


def lead_role(*can: str) -> None:
    permissions.save(["advisories", "models", "card_own"], ["advisories"], [{"id": LEAD, "name": "Lead", "can": list(can)}])


def picture(size=(600, 800)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, "teal").save(out, "JPEG")
    return out.getvalue()


def test_the_cards_in_the_code_are_read_in_once(catalogue):  # noqa: F811
    client = TestClient(app)
    shown = client.get("/furcasters/furcasters.json").json()["furcasters"]
    assert [c["name"] for c in shown] == ["Laffie"] and shown[0]["links"]
    furcards.change("laffie", furcards.CardIn(region="Hamburg"), {"cards_all"}, "")
    assert client.get("/furcasters/furcasters.json").json()["furcasters"][0]["region"] == "Hamburg"
    assert furcasters.names() == ["Laffie"]


def test_a_furcaster_edits_their_own_card_and_no_other(desk):
    client = desk("333")
    assert client.get(CARDS, headers=CF).json()["cards"] == []
    assert client.put(f"{CARDS}/laffie", json={"region": "Mars"}, headers=H).status_code == 403
    made = client.post(f"{CARDS}/mine", headers=H)
    assert made.status_code == 201 and made.json()["name"] == "Nightpaw"
    assert client.post(f"{CARDS}/mine", headers=H).status_code == 409
    slug = made.json()["slug"]
    # Hidden until someone who may shows it.
    assert furcasters.names() == ["Laffie"]
    assert client.put(f"{CARDS}/{slug}", json={"about": {"en": "Hi", "de": "Hallo"}}, headers=H).status_code == 200
    for facts in ({"shown": True}, {"degree": "master"}, {"name": "Laffie"}, {"lead": True}, {"owner": ""}, {"number": 1}):
        refused = client.put(f"{CARDS}/{slug}", json={"region": "Kiel", **facts}, headers=H)
        assert refused.status_code == 403, facts
    assert furcards._find(slug)["region"] == ""  # nothing of a refused save is kept
    assert client.post(CARDS, json={"name": "Friend"}, headers=H).status_code == 403
    assert client.delete(f"{CARDS}/{slug}", headers=H).status_code == 403
    # Someone else with the same role has nothing to do with it.
    other = desk("333", user="900100000000000002")
    assert other.put(f"{CARDS}/{slug}", json={"region": "Kiel"}, headers=H).status_code == 403


def test_the_admin_role_does_everything(desk):
    client = desk("444")
    made = client.post(CARDS, json={"name": "Night Paw"}, headers=H).json()
    assert made["slug"] == "night-paw" and made["number"] == 2
    answer = client.put(f"{CARDS}/night-paw", json={"shown": True, "lead": True, "degree": "bachelor", "owner": ME}, headers=H)
    assert answer.status_code == 200, answer.text
    public = {c["name"]: c for c in furcards.public()}
    assert public["Night Paw"]["lead"] and not public["Laffie"]["lead"]
    assert "owner" not in public["Night Paw"]
    client.put(f"{CARDS}/laffie", json={"region": "Kiel"}, headers=H)
    assert client.put(f"{CARDS}/laffie", json={"owner": ME}, headers=H).status_code == 422  # one card each
    assert client.delete(f"{CARDS}/night-paw", headers=H).status_code == 200


def test_a_further_role_and_a_box_unticked_counts_at_once(desk):
    lead_role("cards_all")
    client = desk(LEAD)
    session = client.get("/furcaster/api/session", headers=CF).json()
    assert session["can"] == ["cards_all"] and session["events"] == []
    assert client.put(f"{CARDS}/laffie", json={"region": "Kiel"}, headers=H).status_code == 200
    assert client.put(f"{CARDS}/laffie", json={"degree": "hobby"}, headers=H).status_code == 403
    assert client.post("/furcaster/api/warnings", json=_warning(), headers=H).status_code == 403
    assert client.put("/furcaster/api/models", json={"sources": {}, "author": "x"}, headers=H).status_code == 403
    lead_role()
    assert client.put(f"{CARDS}/laffie", json={"region": "Bonn"}, headers=H).status_code == 403


def test_a_furcaster_without_advisories_changes_none(desk):
    client = desk("333")
    made = client.post("/furcaster/api/warnings", json=_warning(), headers=H).json()
    permissions.save(["card_own"], [], [])
    path = f"/furcaster/api/warnings/{made['id']}"
    assert client.post("/furcaster/api/warnings", json=_warning(), headers=H).status_code == 403
    assert client.put(path, json=_warning(), headers=H).status_code == 403
    assert client.post(f"{path}/end", headers=H).status_code == 403
    assert client.delete(path, headers=H).status_code == 403
    assert client.post("/furcaster/api/test-notification", json={"event": "test-meet", "author": "x"}, headers=H).status_code == 403


def test_the_password_posts_as_before_and_edits_no_card(catalogue):  # noqa: F811
    client = furcaster_client()
    assert client.get("/furcaster/api/session").json()["can"] == ["advisories", "contacts", "forecasts", "models"]
    assert client.post("/furcaster/api/warnings", json=_warning(), headers=H).status_code == 201
    assert client.get(CARDS).json()["cards"] == []
    assert client.put(f"{CARDS}/laffie", json={"region": "Mars"}, headers=H).status_code == 403
    assert client.post(f"{CARDS}/mine", headers=H).status_code == 403
    assert TestClient(app).get(CARDS).status_code == 401


def test_a_cons_role_never_gets_more_than_its_con(desk, member):  # noqa: F811
    discord.set_event("test-meet", "999999999999999999", "888888888888888888", None)
    permissions.save(["advisories"], ["advisories", "models", "cards_all", "card_facts"], [])
    assert permissions.table()["con"] == ["advisories"]
    member["elsewhere"] = {"999999999999999999": {"nick": "Rainfox", "user": {"id": "7"}, "roles": ["888888888888888888"]}}
    client = desk("nothing")
    session = client.get("/furcaster/api/session", headers=CF).json()
    assert session["can"] == ["advisories"] and session["events"] == ["test-meet"]


def test_forecasts_need_their_own_box(desk, member):  # noqa: F811
    discord.set_event("test-meet", "999999999999999999", "888888888888888888", None)
    permissions.save(["advisories"], ["advisories"], [{"id": LEAD, "name": "Meteorologist", "can": ["forecasts"]}])
    path = "/furcaster/api/forecasts"
    body = {"event": "test-meet", "title": "Dry", "text": "Sun all day.", "authors": ["Nightpaw"]}
    client = desk("333")
    assert client.get("/furcaster/api/session", headers=CF).json()["events"] is None
    assert client.post(path, json=body, headers=H).status_code == 403
    # A meteorologist here who is also a con's furcaster: each for its own events.
    member["elsewhere"] = {"999999999999999999": {"nick": "Rainfox", "user": {"id": "7"}, "roles": ["888888888888888888"]}}
    client = desk(LEAD)
    session = client.get("/furcaster/api/session", headers=CF).json()
    assert session["can"] == ["advisories", "forecasts"] and session["events"] == ["test-meet"]
    assert client.post("/furcaster/api/warnings", json=_warning(event="other-con"), headers=H).status_code == 403
    assert client.post("/furcaster/api/warnings", json=_warning(), headers=H).status_code == 201
    assert client.post(path, json=body, headers=H).status_code == 201
    # Any event: let through by the scope, refused only because there is none.
    assert client.post(path, json={**body, "event": "other-con"}, headers=H).status_code == 422


def test_a_login_from_before_the_table_keeps_what_it_had(catalogue, on):  # noqa: F811
    version = auth.discord_version()
    old = {"r": "furcaster", "e": 9999999999, "v": version, "s": "discord", "n": "Nightpaw", "d": ME}
    assert auth.session_info(auth.sign(old))["roles"] == ["furcaster"]
    assert auth.session_info(auth.sign({**old, "ev": ["test-meet"]}))["roles"] == ["con"]


def test_pictures(desk):
    client = desk("444")
    made = client.post(f"{CARDS}/laffie/picture?which=card", content=picture(), headers=H)
    assert made.status_code == 201, made.text
    face = client.post(f"{CARDS}/laffie/picture?which=face", content=picture(), headers=H).json()["url"]
    with Image.open(io.BytesIO(client.get(face).content)) as image:
        assert image.size == (320, 320)
    assert client.put(f"{CARDS}/laffie", json={"image": made.json()["url"], "icon": face}, headers=H).status_code == 200
    assert "fallback" not in furcards.public()[0]
    # Not an address from elsewhere, nor a face as the card.
    for bad in ("https://evil.example/x.webp", "/uploads/deadbeefdeadbeef.webp", face):
        assert client.put(f"{CARDS}/laffie", json={"image": bad}, headers=H).status_code == 422
    assert client.post(f"{CARDS}/laffie/picture?which=card", content=b"<svg/>", headers=H).status_code == 422
    other = desk("333")
    assert other.post(f"{CARDS}/laffie/picture?which=card", content=picture(), headers=H).status_code == 403


def test_what_a_card_takes(desk):
    client = desk("444")
    for bad in ({"links": [{"label": "x", "url": "javascript:alert(1)"}]}, {"font": "comic-sans"}, {"degree": "professor"}, {"name": "  "},
                {"number": 0}, {"slug": "other"}, {"about": {"en": "x" * 601}}, {"owner": "abc"}):
        assert client.put(f"{CARDS}/laffie", json=bad, headers=H).status_code == 422, bad


def test_a_name_in_a_font_of_its_own(desk):
    from app.config import ROOT
    client = desk("444")
    assert client.put(f"{CARDS}/laffie", json={"font": "bangers"}, headers=H).status_code == 200
    assert furcards.public()[0]["font"] == "bangers"
    # Every font the server takes is one the card can draw, from this site.
    css, js = ((ROOT / "static" / f"furcards.{kind}").read_text(encoding="utf-8") for kind in ("css", "js"))
    for font in furcards.FONTS[1:]:
        assert f"[data-font='{font}']" in css and f"{font}: [" in js, font
    for file in re.findall(r"url\('/(vendor/fonts/[^']+)'\)", css):
        assert (ROOT / "static" / file).is_file(), file


def test_the_admin_sets_the_table(catalogue, on, monkeypatch):  # noqa: F811
    monkeypatch.setattr(discord, "webhook_info", lambda url: {"state": "ok", "name": "", "guild_id": ""})
    client, path = admin_client(), "/admin/api/discord/permissions"
    body = {"furcaster": ["advisories"], "con": [], "roles": [{"id": LEAD, "name": "Lead", "can": ["cards_all", "nonsense"]}]}
    answer = client.put(path, json=body, headers=W)
    assert answer.status_code == 200, answer.text
    assert answer.json()["permissions"]["roles"] == [{"id": LEAD, "name": "Lead", "can": ["cards_all"]}]
    assert client.put(path, json={**body, "roles": [{"id": "abc"}]}, headers=W).status_code == 422
    assert client.put(path, json=body, headers=H).status_code == 404  # not through the tunnel
    assert furcaster_client().put(path, json=body, headers=W).status_code == 401
