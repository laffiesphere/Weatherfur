"""Where a place's lightning comes from.

Like the DWD radar, nothing is fetched here: both services below are public,
send a CORS header and need no key, so the browser asks them itself
(static/lightning.js). This module only says which of them sees a place.

- Europe and Africa: the Lightning Imager on EUMETSAT's Meteosat Third
  Generation, flash area on a 2 km grid, a picture every 5 minutes. The
  instrument's derived products are "Core" in EUMETSAT's data policy
  (CC BY 4.0, article 5), and article 6.3 sets the wording of the credit.
- The Americas and the Pacific: NOAA's strike density from the ground networks
  (NLDN, GLD360), 8 km cells, a picture every 15 minutes. NOAA derives it for
  public display; the strikes themselves are Vaisala's and not open.

Blitzortung.org is left out on purpose: no commercial use, and its terms
forbid storm warnings.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, Optional, Tuple

from app.config import settings

Box = Tuple[float, float, float, float]  # south, west, north, east

#: What the Lightning Imager sees well enough to be worth showing.
MTG_AREA: Box = (-55.0, -25.0, 66.0, 55.0)
#: NOAA's product runs from 110 E across the date line to Greenwich.
NOAA_AREAS: Tuple[Box, ...] = ((-25.0, -180.0, 80.0, -25.0), (-25.0, 110.0, 80.0, 180.0))


def _inside(lat: float, lon: float, box: Box) -> bool:
    return box[0] <= lat <= box[2] and box[1] <= lon <= box[3]


def source_for(lat: float, lon: float) -> Optional[Dict]:
    """The lightning layer for a place, or None. `info` is the service's list
    of one layer, where the browser reads the newest time; `frames` pictures
    of `step_minutes` each make up the last quarter of an hour; a picture's
    time is the start of its span for EUMETSAT, so `ends_after` minutes are
    added to say until when it looked."""
    if not settings.radar.lightning:
        return None
    if _inside(lat, lon, MTG_AREA):
        year = datetime.now(timezone.utc).year
        return {
            "id": "mtg",
            "url": "https://view.eumetsat.int/geoserver/wms",
            "layer": "mtg_fd:li_afa",
            "info": "https://view.eumetsat.int/geoserver/mtg_fd/li_afa/ows"
                    "?service=WMS&version=1.3.0&request=GetCapabilities",
            "frames": 3,
            "step_minutes": 5,
            "ends_after": 5,
            "attribution": f"Lightning: contains modified EUMETSAT Meteosat data {year}",
        }
    if any(_inside(lat, lon, box) for box in NOAA_AREAS):
        return {
            "id": "noaa",
            "url": "https://nowcoast.noaa.gov/geoserver/ows",
            "layer": "lightning_detection:ldn_lightning_strike_density",
            "info": "https://nowcoast.noaa.gov/geoserver/lightning_detection/ldn_lightning_strike_density/ows"
                    "?service=WMS&version=1.3.0&request=GetCapabilities",
            "frames": 1,
            "step_minutes": 15,
            "ends_after": 0,
            "attribution": "Lightning: NOAA/NWS Ocean Prediction Center",
        }
    return None
