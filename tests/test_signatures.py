"""Who signs what is written at the desk (2026-12-28): a Discord login is one
person and signs as itself, whatever the page sends."""

from __future__ import annotations

import pytest

from app.desk import forecasts, furcards, furcasters
from tests.test_admin import CF, W, _warning, admin_client, catalogue, furcaster_client  # noqa: F401
from tests.test_discord import login, member, on, posts  # noqa: F401
from tests.test_permissions import ME, desk  # noqa: F401

H = {**W, **CF}
WARNINGS = "/furcaster/api/warnings"
FORECASTS = "/furcaster/api/forecasts"
OTHER = "900100000000000002"


def _forecast(**changes) -> dict:
    return {"event": "test-meet", "title": "Dry", "text": "Sun all day.", "authors": ["Laffie"], **changes}


def _session(client) -> dict:
    return client.get("/furcaster/api/session", headers=CF).json()


def _author(made) -> str:
    assert made.status_code in (200, 201), made.text
    return made.json()["author"]


@pytest.fixture
def linked(catalogue):  # noqa: F811
    """Two furcasters whose cards belong to their Discord accounts."""
    furcards._add("Night Paw", ME)
    furcards._add("Rainfox", OTHER)


def test_a_discord_login_signs_as_its_card(desk, linked):  # noqa: F811
    client = desk("333")
    session = _session(client)
    assert session["name"] == "Night Paw" and session["names"] == []
    assert _author(client.post(WARNINGS, json=_warning(author="Laffie"), headers=H)) == "Night Paw"
    assert furcasters.public("test-meet")[0]["author"] == "Night Paw"


def test_a_discord_name_does_not_become_someones_card(desk, catalogue):  # noqa: F811
    client = desk("333")
    name = _session(client)["name"]
    furcards._add(name.upper(), OTHER)
    assert _session(client)["name"] == f"{name} (Discord)"


def test_changing_the_words_changes_the_name_more_time_does_not(desk, linked):  # noqa: F811
    theirs = furcasters.create(furcasters.WarningIn(**_warning(author="Rainfox")))
    path = f"{WARNINGS}/{theirs['id']}"
    client = desk("333")
    longer = _warning(author="Laffie", end=theirs["end"].replace("+00:00", "Z"))
    assert _author(client.put(path, json=longer, headers=H)) == "Rainfox"
    assert _author(client.put(path, json=_warning(author="Rainfox", title="All over"), headers=H)) == "Night Paw"


def test_the_password_takes_no_name_of_a_discord_account(linked):
    client = furcaster_client()
    assert _session(client)["name"] == "" and "Rainfox" not in _session(client)["names"]
    for name in ("Rainfox", " rainFOX "):
        refused = client.post(WARNINGS, json=_warning(author=name), headers=H)
        assert refused.status_code == 403 and "Discord" in refused.json()["detail"]
        assert client.post(FORECASTS, json=_forecast(authors=[name]), headers=H).status_code == 403
        contact = {"event": "test-meet", "name": name, "onsite": True}
        assert client.put("/furcaster/api/contacts", json=contact, headers=H).status_code == 403
    assert _author(client.post(WARNINGS, json=_warning(author="Helper"), headers=H)) == "Helper"


def test_an_admin_password_at_the_desk_picks_any_name(linked):
    client = admin_client()
    assert client.post("/admin/api/desk", headers=W).status_code == 200
    assert _author(client.post(WARNINGS, json=_warning(author="Rainfox"), headers=W)) == "Rainfox"


def test_everyone_signs_a_forecast_from_their_own_login(desk, linked):  # noqa: F811
    client = desk("333")
    made = client.post(FORECASTS, json=_forecast(authors=["Rainfox", "Laffie"], draft=True), headers=H).json()
    assert made["authors"] == ["Night Paw"]
    path = f"{FORECASTS}/{made['id']}"
    other = desk("333", user=OTHER)
    # Publishing it unchanged and without a tick: not theirs.
    kept = other.put(path, json=_forecast(authors=["Night Paw"], base=made["updated"]), headers=H).json()
    assert kept["authors"] == ["Night Paw"]
    # Writing in it is signing it, and nobody takes the other's name off.
    both = other.put(path, json=_forecast(authors=["Laffie"], text="Rain.", base=kept["updated"]), headers=H).json()
    assert both["authors"] == ["Night Paw", "Rainfox"]
    left = other.put(path, json=_forecast(authors=["Night Paw"], text="Rain.", base=both["updated"]), headers=H).json()
    assert left["authors"] == ["Night Paw"]
    assert [p["name"] for p in forecasts.public("test-meet")[0]["authors"]] == ["Night Paw"]
