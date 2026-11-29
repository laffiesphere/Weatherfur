"""The /attributions page and the list behind it (app/attributions.py)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app import attributions
from app.main import app
from app.providers import catalogue

STATIC = Path(__file__).resolve().parent.parent / "static"


def _items(body):
    return [item for group in body["groups"] for item in group["items"]]


def test_the_page_and_its_list_are_served():
    client = TestClient(app)
    assert client.get("/attributions").status_code == 200
    body = client.get("/api/attributions").json()
    assert {g["id"] for g in body["groups"]} >= {"forecast", "now", "longrange", "maps", "software"}


def test_every_catalogue_model_is_credited_with_its_licence():
    text = " ".join(f'{i["name"]} {i["what"]["en"]} {i["licence"]}' for i in _items(attributions.build({})))
    for model in catalogue.models().values():
        assert model.name in text, model.id
        assert model.licence in text, model.id


def test_every_licence_named_has_a_link():
    for item in _items(attributions.build({"url": "https://sgx.geodatenzentrum.de/wmts_basemapde/x"})):
        if item["licence"]:
            assert item["licence_url"].startswith("https://"), item["licence"]


def test_a_self_hosted_basemap_is_credited_as_configured():
    own = {"url": "https://tiles.example.org/{z}/{x}/{y}.png", "attribution": "© Example Tiles"}
    maps = next(g for g in attributions.build(own)["groups"] if g["id"] == "maps")
    assert maps["items"][0]["name"] == "© Example Tiles"


def test_the_met_office_is_cc_by_sa():
    # Open-Meteo and the Met Office's AWS registry both say CC BY-SA 4.0.
    for model in catalogue.models().values():
        if model.origin == "Met Office":
            assert model.licence == "CC BY-SA 4.0", model.id


def test_footers_link_the_page_and_drop_the_credit_block():
    for page in ("index.html", "overview.html", "guide.html", "api-docs.html", "widget.html", "reference.html"):
        html = (STATIC / page).read_text(encoding="utf-8")
        assert 'href="/attributions"' in html, page
        assert "footer.mapData" not in html, page
    guide = (STATIC / "guide.html").read_text(encoding="utf-8")
    assert 'id="en-data"' not in guide and 'id="de-data"' not in guide


def test_the_default_basemap_de_tiles_are_named_properly():
    from app.config import settings

    maps = next(g for g in attributions.build({"url": settings.map.basemap_url})["groups"] if g["id"] == "maps")
    assert maps["items"][0]["name"] == "basemap.de / BKG"
    assert maps["items"][0]["licence"] == "CC BY 4.0"
