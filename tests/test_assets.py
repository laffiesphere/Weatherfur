"""A release has to reach a browser that still holds the last one's files
(app/assets.py): every page asks for its scripts and styles by content."""

import os
import re

import pytest
from fastapi.testclient import TestClient

from app import assets
from app.assets import STATIC_DIR
from app.main import app

OURS = re.compile(r'\b(?:src|href)="(/(?!/)[^"\s]+\.(?:js|css)(?:\?[^"]*)?)"')


@pytest.fixture()
def client():
    return TestClient(app)


@pytest.mark.parametrize("path", ["/", "/furcasters", "/furcasters.html", "/climate", "/guide", "/display", "/no-such-page"])
def test_every_script_and_style_carries_its_version(client, path):
    links = OURS.findall(client.get(path, headers={"accept": "text/html"}).text)
    assert links
    for link in links:
        address, _, version = link.partition("?v=")
        assert version == assets.file_version(STATIC_DIR / address[1:]), link


def test_a_changed_file_gets_a_new_address(tmp_path, monkeypatch):
    monkeypatch.setattr(assets, "STATIC_DIR", tmp_path)
    script = tmp_path / "cards.js"
    script.write_text("old")
    before = assets.stamp('<script src="/cards.js"></script>')
    assert assets.stamp('<script src="/cards.js"></script>') == before
    script.write_text("new")
    os.utime(script, ns=(1, 1))
    assert assets.stamp('<script src="/cards.js"></script>') != before


def test_other_links_stay_as_they_are():
    for html in (
        '<script src="https://example.org/a.js"></script>',
        '<script src="//example.org/a.js"></script>',
        '<script src="/not-there.js"></script>',
        '<script src="/../app/main.js"></script>',
        '<a href="/guide">',
    ):
        assert assets.stamp(html) == html


def test_only_the_current_version_is_kept_for_good(client):
    version = assets.file_version(STATIC_DIR / "furcards.js")
    assert "immutable" in client.get(f"/furcards.js?v={version}").headers["cache-control"]
    # An old page asking during a release must not pin the new file under the old address.
    for address in ("/furcards.js", "/furcards.js?v=0000000000"):
        assert client.get(address).headers["cache-control"] == "no-cache, must-revalidate"
