"""Which country a point is in (app/geo, 2026-12-22)."""

import pytest

from app import geo


@pytest.mark.parametrize("lat, lon, code", [
    (46.2044, 6.1432, "CH"),  # Geneva, not France
    (47.5596, 7.5886, "CH"),  # Basel
    (48.5734, 7.7521, "FR"),  # Strasbourg
    (22.2793, 114.1628, "HK"),  # Hong Kong is not mainland China ...
    (22.5126, 114.0687, "HK"),  # ... right up to the border at Lok Ma Chau
    (22.5233, 114.0559, "CN"),  # Futian, across the river
    (22.1987, 113.5439, "MO"),
    (24.4321, 118.3171, "TW"),  # Kinmen, off Xiamen
    (24.4798, 118.0894, "CN"),
    (25.0330, 121.5654, "TW"),
    (26.2124, 127.6809, "JP"),  # Naha
    (35.6480, 140.0346, "JP"),  # Makuhari Messe, on the coast
    (32.5149, -117.0382, "MX"),  # Tijuana
    (42.3149, -83.0364, "CA"),  # Windsor, across from Detroit
    (1.29, 103.85, "SG"),
    (-29.31, 27.48, "LS"),  # Lesotho, inside South Africa
    (53.5613, 9.9863, "DE"),
    (40.0, -40.0, ""),  # the middle of the Atlantic
])
def test_country_at(lat, lon, code):
    assert geo.country_at(lat, lon) == code


def test_an_event_without_a_country_gets_the_maps():
    from app.cons.events import _parse_event

    event = _parse_event({"slug": "x", "name": "X", "start": "2027-01-01", "end": "2027-01-02",
                          "timezone": "Asia/Taipei", "location": {"latitude": 25.03, "longitude": 121.56}})
    assert event.country == "TW"
