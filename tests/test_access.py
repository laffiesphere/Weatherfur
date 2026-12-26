"""The admin from outside, behind Cloudflare Access (2026-12-22).

Tokens are signed here with a throwaway test key, the way Cloudflare signs
them; the team's key list is a stand-in. Nothing asks Cloudflare.
"""

from __future__ import annotations

import base64
import hashlib
import json
import time

import pytest
from fastapi.testclient import TestClient

from app import access, auth
from app.config import settings
from app.main import app
from tests.test_admin import CF, W, catalogue  # noqa: F401  (a fixture)

# A 2048-bit RSA key made for these tests only.
N = 0xce4dee769639f5ae1f020b97f7298ed2ad0d04ea655957d7195371de19bd6ea972dd5477de7d86aaecf5667f20d8ae7bd800815fbde7c88181b2630e68d1c63166f857c66f7290c8bc823d8826480c1891bf67db50b289c38b0f7a0097354f29814dc53de7cb457b30cc56687023974082b645fdacb966944124e78eb11a8e9a68ac306dcd7e5af47ec7e45238f86cc4bdb07decc61077cb6146cb85cb8ce7fd6504eb701a6130795d4310e1fbfa330e497b910fe19752145818fcce2967d69410399077d061e255741b653ad020139bc4d3f1982b0a477c9278bdfca68620fab9caa7ad34213169ac4024eb80e0fe59e95654976cad4626c3d38db3a1b45ff9
D = 0x17737ce6ae8b7e9db129289bb8ed18aee29c7f014d0d83a2701ecfec0d157f41944ccc08073ad226d6624be92a18ef76a4f663be782623a0f3170dd30abfc3cd8454b91795be1a6eb31d03f518d2ea4b15b04214485f4f3132facaa5cc0a7389f6889a61ffda17b719f434635151fe64c727049c4238de0bfebebcf2b7b79adb86c0950e35690ba2e0fe572c01ec9b29b824a46b8411243457780f99e80abcb7d01628b1842b955b32ce062bd8459ae6befefabbe7d812a6ff315ac72451c364776e2e1cb97e53d21733c4d54455b4a8193b1cd776f985f2506c94909562b6ed97d6344b46caf2ec6f33195ede7016a2f961bacdec25128ff0ef768327222f4d
E = 65537
TEAM = "late-test.cloudflareaccess.com"
AUD = "aud-of-the-admin-app"
HOST = "admin.weatherfur.test"


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def token(claims=None, kid="k1", d=D, n=N, alg="RS256"):
    now = int(time.time())
    body = {"aud": [AUD], "iss": f"https://{TEAM}", "exp": now + 3600, "iat": now, "nbf": now,
            "email": "someone@example.org"}
    body.update(claims or {})
    head = b64(json.dumps({"alg": alg, "kid": kid}).encode())
    payload = b64(json.dumps(body).encode())
    size = (n.bit_length() + 7) // 8
    digest = access.SHA256_PREFIX + hashlib.sha256(f"{head}.{payload}".encode()).digest()
    block = b"\x00\x01" + b"\xff" * (size - len(digest) - 3) + b"\x00" + digest
    signature = pow(int.from_bytes(block, "big"), d, n).to_bytes(size, "big")
    return f"{head}.{payload}.{b64(signature)}"


@pytest.fixture
def behind_access(monkeypatch):
    monkeypatch.setattr(settings.admin, "access_host", HOST)
    monkeypatch.setattr(settings.admin, "access_team", TEAM)
    monkeypatch.setattr(settings.admin, "access_aud", AUD)
    monkeypatch.setattr(access, "fetch_keys", lambda team: {"k1": (N, E)} if team == TEAM else {})
    access._keys.update(team="", at=0.0, tried=0.0, keys={})
    yield


def through(tok=None, host=HOST):
    headers = {**CF, "Host": host}
    if tok is not None:
        headers[access.HEADER] = tok
    return headers


def test_the_admin_answers_on_its_own_address_with_a_good_token(catalogue, behind_access):
    client = TestClient(app)
    assert client.get("/admin/api/session", headers=through(token())).status_code == 200
    # The password still comes after.
    assert client.get("/admin/api/furcasters", headers=through(token())).status_code == 401
    auth.set_password("admin", "correct horse battery")
    login = client.post("/admin/api/login", json={"password": "correct horse battery"}, headers={**W, **through(token())})
    assert login.status_code == 200, login.text
    assert client.get("/admin/api/furcasters", headers=through(token())).status_code == 200


@pytest.mark.parametrize("bad", [
    "none",
    "garbage",
    "other-aud",
    "other-team",
    "expired",
    "other-key",
    "tampered",
    "hs256",
    "public-host",
])
def test_anything_else_is_not_there(catalogue, behind_access, bad):
    tok, host = {
        "none": (None, HOST),
        "garbage": ("a.b.c", HOST),
        "other-aud": (token({"aud": ["someone-elses-app"]}), HOST),
        "other-team": (token({"iss": "https://evil.cloudflareaccess.com"}), HOST),
        "expired": (token({"exp": int(time.time()) - 3600}), HOST),
        "other-key": (token(kid="k2"), HOST),
        "tampered": (token().rsplit(".", 2)[0] + "." + b64(json.dumps({"aud": [AUD], "iss": f"https://{TEAM}", "exp": 9999999999}).encode()) + "." + token().rsplit(".", 1)[1], HOST),
        "hs256": (token(alg="HS256"), HOST),
        "public-host": (token(), "weatherfur.test"),
    }[bad]
    assert TestClient(app).get("/admin/api/session", headers=through(tok, host)).status_code == 404


def test_without_the_settings_the_header_counts_for_nothing(catalogue, monkeypatch):
    monkeypatch.setattr(access, "fetch_keys", lambda team: {"k1": (N, E)})
    assert TestClient(app).get("/admin/api/session", headers=through(token())).status_code == 404


def test_the_admins_address_opens_on_the_admin(catalogue, behind_access):
    answer = TestClient(app).get("/", headers=through(token()), follow_redirects=False)
    assert answer.status_code == 302 and answer.headers["location"] == "/admin"
    assert TestClient(app).get("/", headers=through(token(), "weatherfur.test"), follow_redirects=False).status_code == 200


def test_the_first_password_is_still_set_from_home_only(catalogue, behind_access):
    answer = TestClient(app).post("/admin/api/setup", json={"password": "a long new password"}, headers={**W, **through(token())})
    assert answer.status_code == 403


def test_a_short_key_is_refused():
    assert access.rsa_sha256_ok(b"x", b"\x01" * 128, (1 << 1023) + 1, 65537) is False


def test_the_desk_opens_from_the_admin_on_its_own_address(catalogue, behind_access):
    auth.set_password("admin", "correct horse battery")
    client = TestClient(app)
    good = {**through(token()), **W}
    assert client.post("/admin/api/login", json={"password": "correct horse battery"}, headers=good).status_code == 200
    assert client.post("/admin/api/desk", headers={**through(), **W}).status_code == 404  # no Access token
    assert client.post("/admin/api/desk", headers=good).status_code == 200
    assert client.get("/furcaster/api/session", headers=through(token())).json()["role"] == "furcaster"
    # Access alone, without the admin login, opens nothing.
    assert TestClient(app).post("/admin/api/desk", headers=good).status_code == 401
