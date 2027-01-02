"""The page to ask for an API token (2027-01-02, static/api-key.html)."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient

from app import switches
from app.main import app

STATIC = Path(__file__).resolve().parent.parent / "static"
MAINTAINER = "If you don't want to apply for an API-key, you can host an instance yourself instead."


def _part(lang: str) -> str:
    """The table of one language in i18n.js."""
    block = (STATIC / "i18n.js").read_text(encoding="utf-8").split("const STRINGS")[1]
    english, german = block.split("\n    de: {")
    return german if lang == "de" else english


def _words(lang: str) -> dict:
    """The one-line strings of a language."""
    return dict(re.findall(r"^\s*'([\w.]+)': ['\"](.*)['\"],?$", _part(lang), re.M))


def test_the_page_is_served():
    answer = TestClient(app).get("/api-key")
    assert answer.status_code == 200 and 'id="key-form"' in answer.text
    assert TestClient(app).get("/api-key.js").status_code == 200


def test_the_page_is_gone_with_the_api_switched_off(monkeypatch):
    monkeypatch.setattr(switches, "public_api", lambda: False)
    assert TestClient(app).get("/api-key").status_code == 404


def test_every_word_the_page_asks_for_is_in_both_languages():
    page = (STATIC / "api-key.html").read_text(encoding="utf-8")
    script = (STATIC / "api-key.js").read_text(encoding="utf-8")
    asked = set(re.findall(r'data-i18n(?:-[a-z]+)?="([\w.]+)"', page)) | set(re.findall(r"\bT\('([\w.]+)'", script))
    assert {"key.title", "key.claimGo", "apply.send"} <= asked
    for lang in ("en", "de"):
        known = set(re.findall(r"^\s*'([\w.]+)':", _part(lang), re.M))
        assert not sorted(asked - known), lang


def test_the_maintainers_sentence_stands_word_for_word_with_the_repository_link():
    page = (STATIC / "api-key.html").read_text(encoding="utf-8")
    words = _words("en")
    assert words["key.hostA"] + " " + words["key.hostLink"] + words["key.hostB"] == MAINTAINER
    assert 'href="https://github.com/laffiesphere/Weatherfur"' in page and 'data-i18n="key.hostLink"' in page
    german = _words("de")
    assert "Instanz" in german["key.hostLink"]


def test_the_form_has_what_was_asked_for_and_the_same_protection():
    page = (STATIC / "api-key.html").read_text(encoding="utf-8")
    for field in ('name="name"', 'name="purpose"', 'name="email"', 'name="website"', 'name="agree"', 'name="fax"', 'id="key-turnstile"'):
        assert field in page
    assert re.search(r'name="email"[^>]*required', page) and re.search(r'name="agree"[^>]*required', page)
    assert not re.search(r'name="website"[^>]*required', page)
    script = (STATIC / "api-key.js").read_text(encoding="utf-8")
    assert "/api/api-key/ticket" in script and "turnstile" in script and "fax" in script
