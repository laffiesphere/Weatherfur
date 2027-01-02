"""Which lightning layer covers which place (app/mapping/lightning.py)."""

from __future__ import annotations

from app.mapping import lightning
from app.config import settings
from app.dwd import radar


def _id(lat, lon):
    source = lightning.source_for(lat, lon)
    return source["id"] if source else None


def test_europe_gets_the_lightning_imager():
    assert _id(53.56, 9.99) == "mtg"  # Hamburg
    assert _id(41.39, 2.17) == "mtg"  # Barcelona
    source = lightning.source_for(53.56, 9.99)
    # The wording EUMETSAT's data policy asks for (article 6.3).
    assert "contains modified EUMETSAT Meteosat data 20" in source["attribution"]


def test_the_americas_and_the_pacific_get_noaa():
    assert _id(41.88, -87.63) == "noaa"  # Chicago
    assert _id(21.3, -157.86) == "noaa"  # Honolulu
    assert _id(35.68, 139.69) == "noaa"  # Tokyo, across the date line


def test_nobody_looks_at_india():
    assert _id(19.08, 72.88) is None


def test_the_radar_block_carries_it_and_it_can_be_off(monkeypatch):
    assert radar.radar_info(53.56, 9.99)["lightning"]["id"] == "mtg"
    monkeypatch.setattr(settings.radar, "lightning", False)
    assert radar.radar_info(53.56, 9.99)["lightning"] is None
