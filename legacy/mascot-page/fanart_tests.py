"""The mascot page (app/fanart.py; named Mascot for users on 2026-12-13): sharing
a piece, its edit token, the team's check."""

from __future__ import annotations

import base64
import io
import sqlite3

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import content, fanart, main
from app.main import app
from tests.test_admin import W, admin_client

LINK = "https://bsky.app/profile/someone"
#: The API's main address since the rename; /api/fanart stays as an alias.
API = "/api/mascot"


@pytest.fixture(autouse=True)
def _fresh_limits():
    fanart.submit_limiter.reset()
    fanart.token_limiter.reset()
    main.limiter.reset()
    yield
    # The site-wide limit (100 a minute) counts these requests too: leave it
    # empty for the tests after these.
    main.limiter.reset()


def picture(width: int = 800, height: int = 700, fmt: str = "PNG", colour=(200, 120, 60), **save) -> str:
    out = io.BytesIO()
    Image.new("RGB", (width, height), colour).save(out, fmt, **save)
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode("ascii")


def share(client=None, **changes):
    body = {"artist": "Laffie", "links": [LINK, ""], "note": "Fluffy cloud.", "consent": True, "image": picture()}
    body.update(changes)
    return (client or TestClient(app)).post(API, json=body, headers=W)


def public():
    return TestClient(app).get(API).json()


def mine(token: str, path: str = "", **body):
    return TestClient(app).post(f"{API}/mine{path}", json={"token": token, **body}, headers=W)


# ---------------------------------------------------------------- sharing


def test_a_shared_piece_gets_a_token_and_waits_for_the_team():
    response = share()
    assert response.status_code == 201, response.text
    assert response.headers["cache-control"] == "no-store"
    token, piece = response.json()["token"], response.json()["piece"]
    assert len(token.replace("-", "")) == 32  # 160 bits
    assert piece["status"] == "pending"
    assert piece["links"] == [{"url": LINK, "domain": "bsky.app"}]
    assert public()["pieces"] == []  # not shown before the check
    # The picture is WebP, re-encoded, at its own address.
    image = TestClient(app).get(piece["url"])
    assert image.status_code == 200 and image.headers["content-type"] == "image/webp"


def test_only_a_hash_of_the_token_is_kept(tmp_path):
    token = share().json()["token"]
    raw = (tmp_path / "admin.sqlite").read_bytes()
    plain = token.replace("-", "")
    assert plain.encode() not in raw and token.encode() not in raw
    with content._lock:  # noqa: SLF001
        stored = fanart._db().execute("SELECT token_hash FROM fanart_pieces").fetchone()[0]  # noqa: SLF001
    assert stored == fanart.token_hash(token)


def test_what_a_share_needs():
    assert share(consent=False).json()["detail"]["code"] == "consent"
    assert share(artist="   ").json()["detail"]["code"] == "artist"
    assert share(artist="x" * 61).json()["detail"]["code"] == "artist"
    assert share(note="y" * 301).json()["detail"]["code"] == "note"
    assert share(links=[LINK] * 2 + [f"https://example.org/{i}" for i in range(5)]).json()["detail"]["code"] == "links"
    assert share(image="").json()["detail"]["code"] == "image"
    # From another site's form: no X-FW-Request header.
    body = {"artist": "A", "consent": True, "image": picture()}
    assert TestClient(app).post(API, json=body).status_code == 403


def test_pictures_that_are_refused():
    small = share(image=picture(500, 900))
    assert small.status_code == 422 and small.json()["detail"]["code"] == "image-small"
    svg = "data:image/svg+xml;base64," + base64.b64encode(b"<svg xmlns='http://www.w3.org/2000/svg'/>").decode()
    assert share(image=svg).json()["detail"]["code"] == "image-type"
    # An SVG sent as if it were a PNG is still not decoded.
    disguised = "data:image/png;base64," + base64.b64encode(b"<svg xmlns='http://www.w3.org/2000/svg'/>").decode()
    assert share(image=disguised).json()["detail"]["code"] == "image"
    assert share(image="data:image/png;base64,@@@").json()["detail"]["code"] == "image"
    # A BMP is a picture, but not one of the formats taken.
    out = io.BytesIO()
    Image.new("RGB", (700, 700)).save(out, "BMP")
    assert share(image=base64.b64encode(out.getvalue()).decode()).json()["detail"]["code"] == "image"


def test_a_photo_loses_its_exif():
    exif = Image.Exif()
    exif[0x010F] = "PhoneMaker"  # the camera's maker
    piece = share(image=picture(900, 900, "JPEG", exif=exif.tobytes())).json()["piece"]
    webp = TestClient(app).get(piece["url"]).content
    with Image.open(io.BytesIO(webp)) as stored:
        assert stored.format == "WEBP"
        assert not stored.getexif()


def test_a_body_too_big_is_cut_off(monkeypatch):
    monkeypatch.setattr(fanart, "MAX_BODY", 2000)
    response = share()
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "image-big"


# ---------------------------------------------------------------- links


@pytest.mark.parametrize(
    "typed, kept",
    [
        ("bsky.app/profile/me", "https://bsky.app/profile/me"),
        ("https://www.Example.org/me?tab=art#top", "https://www.example.org/me?tab=art#top"),
        ("http://furaffinity.net/user/me", "http://furaffinity.net/user/me"),
        ("https://bücher.de/a", "https://xn--bcher-kva.de/a"),
    ],
)
def test_links_that_pass(typed, kept):
    assert fanart.clean_link(typed) == kept


@pytest.mark.parametrize(
    "typed",
    [
        "javascript:alert(1)",
        "JavaScript://example.org/%0aalert(1)",
        "data:text/html,<b>hi</b>",
        "mailto:me@example.org",
        "ftp://example.org/file",
        "https://example.org@evil.example/",
        "https://127.0.0.1/admin",
        "https://localhost/",
        "https://example.org/\"onmouseover=\"x",
        "https://exa mple.org/",
        "@me",
        "https://" + "a" * 300 + ".org",
    ],
)
def test_links_that_do_not(typed):
    with pytest.raises(fanart.FanartError):
        fanart.clean_link(typed)


def test_a_bad_link_refuses_the_share_and_the_domain_is_shown():
    assert share(links=["javascript:alert(1)"]).json()["detail"]["code"] == "links"
    piece = share(links=["https://www.furaffinity.net/user/me", "https://www.furaffinity.net/user/me"]).json()["piece"]
    assert piece["links"] == [{"url": "https://www.furaffinity.net/user/me", "domain": "furaffinity.net"}]


def test_names_and_notes_are_plain_text():
    piece = share(artist="  Laf\u202efie \u200b ", note="line one\r\n\n\n\nline two\x07").json()["piece"]
    assert piece["artist"] == "Laffie"
    assert piece["note"] == "line one\n\nline two"
    # Markup is kept as the characters it is: the page draws it with textContent.
    assert share(artist="<b>Fox</b>").json()["piece"]["artist"] == "<b>Fox</b>"


# ---------------------------------------------------------------- the token


def test_the_token_opens_and_changes_the_piece():
    token = share().json()["token"]
    # Case, spaces and dashes do not matter; nor a 0 typed for an O.
    typed = token.lower().replace("-", " ").replace("o", "0")
    opened = mine(typed)
    assert opened.status_code == 200 and opened.json()["piece"]["artist"] == "Laffie"
    old_url = opened.json()["piece"]["url"]
    saved = mine(token, "/save", artist="Laffie the fox", links=["x.com/laffie"], note="", image=picture(1200, 900, colour=(10, 200, 90)))
    assert saved.status_code == 200, saved.text
    piece = saved.json()["piece"]
    assert piece["artist"] == "Laffie the fox"
    assert piece["links"] == [{"url": "https://x.com/laffie", "domain": "x.com"}]
    assert piece["url"] != old_url and (piece["width"], piece["height"]) == (1200, 900)
    assert TestClient(app).get(old_url).status_code == 404  # the replaced picture is gone


def test_a_wrong_token_opens_nothing():
    token = share().json()["token"]
    other = fanart.new_token()
    assert other != token
    for wrong in (other, "not-a-token", token[:-4]):
        response = mine(wrong)
        assert response.status_code == 403 and response.json()["detail"]["code"] == "token"
    assert mine(other, "/save", artist="Taken over").status_code == 403
    assert mine(other, "/withdraw").status_code == 403
    assert mine(token).json()["piece"]["artist"] == "Laffie"


def test_a_change_to_a_shown_piece_goes_back_to_the_team():
    shared = share().json()
    admin = admin_client()
    assert admin.post(f"/admin/api/fanart/pieces/{shared['piece']['id']}/approve", headers=W).status_code == 200
    assert [p["artist"] for p in public()["pieces"]] == ["Laffie"]
    piece = mine(shared["token"], "/save", artist="Someone else", links=[], note="").json()["piece"]
    assert piece["status"] == "pending"
    assert public()["pieces"] == []


def test_withdrawing_removes_the_piece_and_its_picture():
    shared = share().json()
    assert mine(shared["token"], "/withdraw").json() == {"withdrawn": True}
    assert mine(shared["token"]).status_code == 403
    assert TestClient(app).get(shared["piece"]["url"]).status_code == 404


# ---------------------------------------------------------------- limits


def test_shares_per_address_are_limited(monkeypatch):
    monkeypatch.setattr(fanart.submit_limiter, "limit", 2)
    assert [share().status_code for _ in range(3)] == [201, 201, 429]
    # Another address (through the tunnel) still gets in.
    other = TestClient(app, headers={"CF-Connecting-IP": "203.0.113.9"})
    assert share(other).status_code == 201


def test_token_tries_per_address_are_limited(monkeypatch):
    token = share().json()["token"]
    monkeypatch.setattr(fanart.token_limiter, "limit", 3)
    assert [mine(fanart.new_token()).status_code for _ in range(3)] == [403, 403, 403]
    blocked = mine(token)  # even the right one, until the window passes
    assert blocked.status_code == 429 and "retry-after" in blocked.headers


def test_a_full_queue_waits(monkeypatch):
    monkeypatch.setattr(fanart, "MAX_WAITING", 1)
    assert share().status_code == 201
    response = share()
    assert response.status_code == 503 and response.json()["detail"]["code"] == "busy"


# ---------------------------------------------------------------- the team


def test_only_the_team_moderates():
    piece_id = share().json()["piece"]["id"]
    anyone = TestClient(app)
    assert anyone.get("/admin/api/fanart").status_code == 401
    assert anyone.post(f"/admin/api/fanart/pieces/{piece_id}/approve", headers=W).status_code == 401
    # From outside the home network the staff API does not exist.
    outside = TestClient(app, headers={"CF-Connecting-IP": "203.0.113.7", "CF-Ray": "abc"})
    assert outside.get("/admin/api/fanart").status_code == 404
    assert outside.get("/admin/fanart.js").status_code == 404
    assert anyone.get("/admin/fanart.js").status_code == 200


def test_moderation_decides_what_the_gallery_shows():
    first = share(artist="First").json()["piece"]["id"]
    second = share(artist="Second", image=picture(700, 700, colour=(1, 2, 3))).json()["piece"]["id"]
    admin = admin_client()
    listed = admin.get("/admin/api/fanart").json()
    assert listed["counts"] == {"pending": 2, "approved": 0, "hidden": 0}
    assert admin.post(f"/admin/api/fanart/pieces/{first}/approve", headers=W).json()["piece"]["status"] == "approved"
    assert admin.post(f"/admin/api/fanart/pieces/{second}/approve", headers=W).status_code == 200
    gallery = public()["pieces"]
    assert [p["artist"] for p in gallery] == ["Second", "First"]  # the newest approval first
    assert set(gallery[0]) == {"id", "url", "width", "height", "artist", "links", "note"}  # nothing private
    assert admin.post(f"/admin/api/fanart/pieces/{first}/hide", headers=W).json()["piece"]["status"] == "hidden"
    assert [p["artist"] for p in public()["pieces"]] == ["Second"]
    assert admin.delete(f"/admin/api/fanart/pieces/{second}", headers=W).status_code == 200
    assert public()["pieces"] == []
    assert admin.delete(f"/admin/api/fanart/pieces/{second}", headers=W).status_code == 404
    # Writes without the page's header are refused.
    assert admin.post(f"/admin/api/fanart/pieces/{first}/approve").status_code == 403


def test_the_team_can_give_a_new_token():
    shared = share().json()
    admin = admin_client()
    fresh = admin.post(f"/admin/api/fanart/pieces/{shared['piece']['id']}/token", headers=W).json()["token"]
    assert mine(shared["token"]).status_code == 403
    assert mine(fresh).status_code == 200


def test_reference_sheets():
    admin = admin_client()
    out = io.BytesIO()
    Image.new("RGB", (3000, 1500), (90, 90, 200)).save(out, "PNG")
    one = admin.post("/admin/api/fanart/refs?caption=Front%20and%20back", content=out.getvalue(), headers=W)
    assert one.status_code == 201, one.text
    assert one.json()["width"] == 2560  # fitted into its box
    two = admin.post("/admin/api/fanart/refs", content=out.getvalue()[:-10] + b"x" * 10, headers=W)
    assert two.status_code == 422  # a broken file
    two = admin.post("/admin/api/fanart/refs", content=base64.b64decode(picture().split(",")[1]), headers=W).json()
    assert [r["caption"] for r in public()["refs"]] == ["Front and back", ""]
    admin.put(f"/admin/api/fanart/refs/{two['id']}", json={"caption": "Expressions"}, headers=W)
    admin.put("/admin/api/fanart/refs", json={"order": [two["id"]]}, headers=W)
    assert [r["caption"] for r in public()["refs"]] == ["Expressions", "Front and back"]
    assert admin.delete(f"/admin/api/fanart/refs/{one.json()['id']}", headers=W).status_code == 200
    assert [r["id"] for r in public()["refs"]] == [two["id"]]
    assert TestClient(app).get(one.json()["url"]).status_code == 404


def test_the_page_and_its_edit_mode():
    client = TestClient(app)
    for path in ("/mascot", "/mascot/edit"):
        response = client.get(path)
        assert response.status_code == 200 and "fanart.js" in response.text
    data = client.get(API).json()
    assert data["limits"]["links"] == fanart.MAX_LINKS and "discord_url" in data


def test_the_old_fanart_addresses_still_work():
    client = TestClient(app)
    # The pages moved for good: links and bookmarks follow.
    for old, new in (("/fanart", "/mascot"), ("/fanart/edit", "/mascot/edit"), ("/fanart/edit?lang=de", "/mascot/edit?lang=de")):
        response = client.get(old, follow_redirects=False)
        assert response.status_code == 301 and response.headers["location"] == new
    # The API answers under both names: a tab opened before the rename.
    shared = client.post("/api/fanart", json={"artist": "Old tab", "consent": True, "image": picture()}, headers=W)
    assert shared.status_code == 201
    token = shared.json()["token"]
    assert client.post("/api/fanart/mine", json={"token": token}, headers=W).json()["piece"]["artist"] == "Old tab"
    assert mine(token).json()["piece"]["artist"] == "Old tab"  # the same piece under the new name
    saved = client.post("/api/fanart/mine/save", json={"token": token, "artist": "Old tab 2"}, headers=W)
    assert saved.json()["piece"]["artist"] == "Old tab 2"
    assert client.get("/api/fanart").json() == client.get(API).json()
    assert client.post("/api/fanart/mine/withdraw", json={"token": token}, headers=W).json() == {"withdrawn": True}


def test_kept_pictures_survive_a_prune():
    piece = share().json()["piece"]
    with content._lock:  # noqa: SLF001
        content._db().execute("UPDATE images SET created = 0")  # noqa: SLF001
        content._db().commit()  # noqa: SLF001
    content.prune_images([])
    assert TestClient(app).get(piece["url"]).status_code == 200


def test_tables_are_made_on_an_old_database(tmp_path):
    # An admin.sqlite from before fanart: the tables appear when first used.
    old = tmp_path / "old.sqlite"
    sqlite3.connect(old).close()
    content.use(old)
    assert public()["pieces"] == []
