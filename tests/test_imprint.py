"""The Impressum (app/imprint.py): only ever the operator's own details."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import cli, imprint, main
from app.config import ImprintSettings, load_settings

ROOT = Path(__file__).resolve().parent.parent
FULL = {"name": "Erika Mustermann", "address": ["c/o Beispiel e.V.", "Musterweg 1", "12345 Musterstadt"], "email": "post@example.org"}


@pytest.fixture
def client():
    return TestClient(main.app)


def _use(monkeypatch, **values):
    monkeypatch.setattr(main.settings, "imprint", ImprintSettings(**values))


def test_the_public_config_names_nobody():
    # It is baked into the image: whatever it held, every instance would show.
    assert "imprint" not in json.loads((ROOT / "config.json").read_text(encoding="utf-8"))


def test_without_details_the_page_says_so_and_the_links_go(client, monkeypatch):
    _use(monkeypatch)
    page = client.get("/impressum")
    assert page.status_code == 200
    assert "noch nichts eingetragen" in page.text and "<address>" not in page.text
    assert client.get("/api/nav").json()["imprint"] is False


def test_the_details_are_shown_in_german_and_can_be_translated(client, monkeypatch):
    _use(monkeypatch, **FULL)
    page = client.get("/impressum")
    assert '<html lang="de">' in page.text
    for text in ("Erika Mustermann", "c/o Beispiel e.V.", "12345 Musterstadt", "mailto:post@example.org", 'data-i18n="imprint.contact"'):
        assert text in page.text
    assert "Abs. 2" not in page.text and "Entwurf" not in page.text
    assert page.headers["x-robots-tag"] == "noindex"
    assert client.get("/api/nav").json()["imprint"] is True


@pytest.mark.parametrize("change", [
    {"name": ""}, {"address": []}, {"address": ["Postfach 1"]}, {"email": ""}, {"name": "[Vor- und Nachname]"},
    {"responsible_name": "[Name]"},
])
def test_an_unfinished_one_is_not_published(change):
    entry = ImprintSettings(**{**FULL, **change})
    assert not imprint.published(entry)
    assert "<address>" not in imprint.page(entry)


def test_a_draft_is_shown_as_a_draft():
    text = imprint.page(ImprintSettings(name="[Name]", address=["[Adresse]"], email="[E-Mail]", draft=True))
    assert "Entwurf" in text and "[Name]" in text and "mailto:" not in text


def test_who_answers_for_the_content_has_the_same_address_unless_given():
    text = imprint.page(ImprintSettings(**FULL, responsible_name="Max Muster"))
    assert "§ 18 Abs. 2 MStV" in text and text.count("Musterweg 1") == 2


def test_the_details_are_text_not_markup():
    text = imprint.page(ImprintSettings(**{**FULL, "name": "<script>x</script>"}, contact_url="javascript:alert(1)"))
    assert "<script>x" not in text and "javascript:" not in text


def test_the_check_names_the_key_and_not_the_value(tmp_path, capsys):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"imprint": {**FULL, "email": ""}}), encoding="utf-8")
    assert load_settings(path).imprint.name == FULL["name"]
    cli.main(["check", "--config", str(path)])
    out = capsys.readouterr().out
    assert "imprint: email" in out and FULL["name"] not in out


def test_every_page_links_it():
    # embed.html is the widget inside other people's pages: it leads to the
    # event's page, which has the link.
    for page in (ROOT / "static").glob("*.html"):
        if page.name != "embed.html":
            assert 'href="/impressum"' in page.read_text(encoding="utf-8"), page.name
    assert 'href="/impressum"' in imprint.TEMPLATE.read_text(encoding="utf-8")
