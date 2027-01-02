"""The second factor for advisories (app/desk/second.py, 2026-12-28)."""

from __future__ import annotations

import base64
import time

import pytest
from fastapi.testclient import TestClient

from app import auth, content
from app.desk import furcasters, second
from app.main import app
from tests.test_admin import CF, W, _warning, admin_client, catalogue, furcaster_client  # noqa: F401
from tests.test_discord import login, member, on, posts  # noqa: F401
from tests.test_permissions import ME, desk  # noqa: F401

H = {**W, **CF}
WARNINGS = "/furcaster/api/warnings"
ADMIN = "/admin/api/furcasters/second"


@pytest.fixture
def clock(monkeypatch):
    """A clock the test turns: codes are good for half a minute."""
    at = {"now": time.time()}
    monkeypatch.setattr(second.time, "time", lambda: at["now"])
    return at


@pytest.fixture
def boss(catalogue, on):  # noqa: F811
    client = admin_client()
    assert client.put(ADMIN, json={"required": True}, headers=W).status_code == 200
    return client


def invite(boss, who=ME) -> str:
    answer = boss.post(f"{ADMIN}/{who}/invite", headers=W)
    assert answer.status_code == 200, answer.text
    return answer.json()["code"]


def code_of(key: str, now: float) -> str:
    return second.digits(base64.b32decode(key), int(now // 30))


def set_up(client, boss, clock) -> str:
    """Returns the phone's key."""
    setup_code = invite(boss)
    key = client.post("/furcaster/api/second/setup", json={"invite": setup_code}, headers=H).json()["key"]
    done = client.post("/furcaster/api/second/confirm", json={"invite": setup_code, "code": code_of(key, clock["now"])}, headers=H)
    assert done.status_code == 200, done.text
    return key


def needs(answer) -> str:
    assert answer.status_code == 403, answer.text
    return answer.headers["X-FW-Second"]


def test_the_codes_are_the_standards():
    # RFC 6238, appendix B, SHA-1, the last six of its eight digits.
    key = b"12345678901234567890"
    for at, code in ((59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (20000000000, "353130")):
        assert second.digits(key, at // 30) == code
        assert second.matching_step(key, code, now=at + 29) is not None
        assert second.matching_step(key, code, now=at + 90) is None


def test_optional_until_someone_sets_it_up(catalogue, desk, clock):  # noqa: F811
    client = desk("333")

    def state():
        return client.get("/furcaster/api/session", headers=CF).json()["second"]

    assert state()["needs"] == "" and state()["suggest"] is True
    assert client.post(WARNINGS, json=_warning(), headers=H).status_code == 201
    boss = admin_client()
    assert boss.get(ADMIN).json()["required"] is False
    key = set_up(client, boss, clock)
    assert state()["suggest"] is False
    # From now on the Discord login alone is not enough for this account.
    thief = desk("333")
    assert needs(thief.post(WARNINGS, json=_warning(), headers=H)) == "code"
    assert thief.post("/furcaster/api/second/setup", json={"invite": "AAAA-AAAA"}, headers=H).status_code == 422
    # Others, and the shared password, post as before.
    assert desk("333", user="900100000000000002").post(WARNINGS, json=_warning(), headers=H).status_code == 201
    assert furcaster_client().post(WARNINGS, json=_warning(), headers=H).status_code == 201
    assert key


def test_every_change_to_an_advisory_needs_it(boss, desk, clock):  # noqa: F811
    made = furcasters.create(furcasters.WarningIn(**_warning()))
    client = desk("333")

    def tries():
        path = f"{WARNINGS}/{made['id']}"
        return [
            client.post(WARNINGS, json=_warning(), headers=H),
            client.put(path, json=_warning(title="Changed"), headers=H),
            client.post("/furcaster/api/test-notification", json={"event": "test-meet", "author": "x"}, headers=H),
            client.post(f"{path}/end", headers=H),
            client.delete(path, headers=H),
        ]

    assert [needs(a) for a in tries()] == ["setup"] * 5
    assert [w["title"] for w in furcasters.all_warnings()] == ["Storm over the park"]
    key = set_up(client, boss, clock)
    assert [a.status_code for a in tries()] == [201, 200, 201, 200, 200]
    made = furcasters.create(furcasters.WarningIn(**_warning()))
    clock["now"] += second.UNLOCK_S + 1
    assert [needs(a) for a in tries()] == ["code"] * 5
    assert client.post("/furcaster/api/second/unlock", json={"code": code_of(key, clock["now"])}, headers=H).status_code == 200
    assert client.post(WARNINGS, json=_warning(), headers=H).status_code == 201
    # Logging out locks it again.
    client.post("/furcaster/api/logout", headers=H)
    login(client, headers=CF)
    assert needs(client.post(WARNINGS, json=_warning(), headers=H)) == "code"


def test_the_rest_of_the_desk_needs_none(boss, desk):  # noqa: F811
    client = desk("333")
    assert client.get(WARNINGS, headers=CF).status_code == 200
    assert client.post("/furcaster/api/cards/mine", headers=H).status_code == 201


def test_a_stolen_discord_login_cannot_set_up_a_phone(boss, desk, clock):  # noqa: F811
    client = desk("333")
    setup = "/furcaster/api/second/setup"
    assert client.post(setup, json={"invite": "AAAA-AAAA"}, headers=H).status_code == 422
    other = desk("333", user="900100000000000002")
    setup_code = invite(boss)  # for ME
    assert other.post(setup, json={"invite": setup_code}, headers=H).status_code == 422
    # Nor once the real furcaster has: the setup code is used up.
    answer = client.post(setup, json={"invite": setup_code.lower().replace("-", " ")}, headers=H)
    assert answer.status_code == 200 and answer.json()["uri"].startswith("otpauth://totp/")
    body = {"invite": setup_code, "code": code_of(answer.json()["key"], clock["now"])}
    assert client.post("/furcaster/api/second/confirm", json=body, headers=H).status_code == 200
    assert client.post(setup, json={"invite": setup_code}, headers=H).status_code == 422
    thief = desk("333")
    assert needs(thief.post(WARNINGS, json=_warning(), headers=H)) == "code"


def test_a_setup_code_runs_out(boss, desk, clock):  # noqa: F811
    client = desk("333")
    setup_code = invite(boss)
    assert client.get("/furcaster/api/session", headers=CF).json()["second"]["suggest"] is True
    content.invite_second_factor(ME, "salt", second._invite_hash(ME, setup_code), clock["now"] - 1)
    assert client.post("/furcaster/api/second/setup", json={"invite": setup_code}, headers=H).status_code == 422


def test_a_code_counts_once_and_tries_are_limited(boss, desk, clock):  # noqa: F811
    client = desk("333")
    key = set_up(client, boss, clock)
    unlock = "/furcaster/api/second/unlock"
    # Seen over the shoulder: the code that set it up is spent.
    thief = desk("333")
    assert thief.post(unlock, json={"code": code_of(key, clock["now"])}, headers=H).status_code == 422
    second.here_limiter.reset()
    answers = [thief.post(unlock, json={"code": "000000"}, headers=H).status_code for _ in range(9)]
    assert answers == [422] * 8 + [429]
    clock["now"] += 60
    assert thief.post(unlock, json={"code": code_of(key, clock["now"])}, headers=H).status_code == 429


def test_a_lost_phone(boss, desk, clock):  # noqa: F811
    client = desk("333")
    key = set_up(client, boss, clock)
    assert boss.get(ADMIN).json()["people"][0]["state"] == "ready"
    invite(boss)
    # The old phone and the browser it unlocked stop at once.
    assert needs(client.post(WARNINGS, json=_warning(), headers=H)) == "setup"
    clock["now"] += 60
    assert needs(client.post("/furcaster/api/second/unlock", json={"code": code_of(key, clock["now"])}, headers=H)) == "setup"
    assert set_up(client, boss, clock) != key
    assert client.post(WARNINGS, json=_warning(), headers=H).status_code == 201


def test_an_unlocking_is_one_persons(boss, desk, clock):  # noqa: F811
    client = desk("333")
    set_up(client, boss, clock)
    other = desk("333", user="900100000000000002")
    for token in (client.cookies.get(second.COOKIE), client.cookies.get(auth.COOKIES["furcaster"])):
        other.cookies.set(second.COOKIE, token)
        assert needs(other.post(WARNINGS, json=_warning(), headers=H)) == "setup"
    # And it is no login.
    assert auth.session_info(client.cookies.get(second.COOKIE)) is None


def test_the_shared_password_names_nobody(boss):
    client = furcaster_client()
    assert needs(client.post(WARNINGS, json=_warning(), headers=H)) == "discord"
    assert client.post("/furcaster/api/second/setup", json={"invite": "AAAA-AAAA"}, headers=H).status_code == 403


def test_the_admin_role_needs_one_at_the_desk_but_not_from_the_admin(boss, desk, member, posts):  # noqa: F811
    assert needs(desk("444").post(WARNINGS, json=_warning(), headers=H)) == "setup"
    assert boss.post("/admin/api/desk", headers=W).status_code == 200  # password login
    assert boss.post(WARNINGS, json=_warning(), headers=W).status_code == 201
    client = TestClient(app)
    login(client, role="admin")
    assert client.post("/admin/api/desk", headers=W).status_code == 200
    assert client.post(WARNINGS, json=_warning(), headers=W).status_code == 201


def test_only_the_admin_switches_and_invites(catalogue, desk):  # noqa: F811
    client = desk("444")
    assert client.get(ADMIN, headers=CF).status_code == 404
    assert client.post(f"{ADMIN}/{ME}/invite", headers=H).status_code == 404
    assert TestClient(app).put(ADMIN, json={"required": False}, headers=W).status_code == 401


def test_it_is_not_switched_on_without_discord(catalogue):  # noqa: F811
    client = admin_client()
    assert client.put(ADMIN, json={"required": True}, headers=W).status_code == 409
    assert client.post(f"{ADMIN}/{ME}/invite", headers=W).status_code == 404


def test_the_database_alone_gives_no_codes(boss, desk, clock):  # noqa: F811
    key = set_up(desk("333"), boss, clock)
    row = content.second_factor(ME)
    assert key not in str(row) and base64.b32decode(key).hex() not in str(row)
