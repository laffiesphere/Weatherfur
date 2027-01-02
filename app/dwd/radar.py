"""Where the rain radar is, and how big a piece of map to ask for.

The DWD GeoServer exposes the national radar composite as a WMS layer, and the
browser talks to it directly: it is a public service, it serves tiles far better
than one machine on a home uplink can, and proxying it here only put our own
bandwidth between the reader and a picture DWD was already happy to hand over.
So nothing in this module fetches an image any more -- it names the layer and
works out the box, and Leaflet does the rest.
"""

from __future__ import annotations

import logging
from typing import Dict, List, Optional, Tuple

from app.mapping import lightning
from app.config import settings

logger = logging.getLogger(__name__)

WMS_URL = "https://maps.dwd.de/geoserver/dwd/wms"

#: Radar imagery updates every 5 minutes; do not hammer DWD harder than that.
RADAR_TTL = 240


def bbox_around(
    lat: float, lon: float, span_deg: float, aspect: float = 1.0
) -> Tuple[float, float, float, float]:
    """Bbox centred on a point, ``aspect`` wide for every unit tall.

    Longitude degrees are shorter than latitude degrees at Hamburg's latitude,
    so the longitude span is widened to keep the map from looking squashed.
    ``aspect`` then stretches it further to match a wide map container, so the
    image fills the frame instead of sitting in it with margins.
    """
    lon_span = span_deg / 0.6 * aspect  # cos(53.5 deg) is roughly 0.6
    return (
        round(lat - span_deg, 4),
        round(lon - lon_span, 4),
        round(lat + span_deg, 4),
        round(lon + lon_span, 4),
    )


#: NOAA's MRMS mosaics, one WMS layer per region (opengeo.ncep.noaa.gov).
#: Base reflectivity, quality-controlled, 1 km, a new frame every ~2 minutes.
MRMS_WMS = "https://opengeo.ncep.noaa.gov/geoserver/{region}/{region}_bref_qcd/ows"
MRMS_REGIONS = (
    ("conus", (20.0, -130.0, 55.0, -60.0)),
    ("alaska", (50.0, -180.0, 72.0, -129.0)),
    ("hawaii", (18.0, -161.0, 23.0, -154.0)),
    ("carib", (17.0, -68.5, 19.5, -64.0)),
)

#: The ground under a US radar: basemap.de and the Natural Earth outline both
#: stop at Europe's edge. The USGS National Map is public domain and needs no
#: key; inverted and grey like basemap.de, it reads the same.
US_BASEMAP = {
    "url": "https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/tile/{z}/{y}/{x}",
    "attribution": "Map: USGS The National Map",
    "max_zoom": 16,
    "invert": True,
}


def _inside(lat: float, lon: float, box: Tuple[float, float, float, float]) -> bool:
    return box[0] <= lat <= box[2] and box[1] <= lon <= box[3]


def _low_spec() -> bool:
    """The admin's low spec mode (app/switches.py) leaves out OPERA, the one
    radar this server draws itself; the others the browser fetches."""
    from app import switches  # noqa: PLC0415

    try:
        return switches.low_spec()
    except Exception:  # noqa: BLE001
        return False


def _forecast() -> Dict[str, object]:
    """How far ahead the map may go: DWD's layer is its RV product, which has
    its own forecast behind it. The admin's choice, off by default (app/mapping/maps.py)."""
    from app.mapping import maps  # noqa: PLC0415 -- heavy, and it imports this package
    from app.dwd import raincast  # noqa: PLC0415

    try:
        chosen = maps.current()
    except Exception:  # noqa: BLE001 -- a switch must never take the radar down
        return {}
    if not chosen["radar_forecast"]:
        return {}
    # Hours two to six from ICON-RUC (app/dwd/ruc.py): a download, so not in
    # low spec mode.
    later = bool(chosen["radar_ruc"]) and not _low_spec()
    return {"forecast_minutes": raincast.MINUTES, **({"later": "ICON-D2-RUC"} if later else {})}


def sources_for(lat: float, lon: float) -> List[Dict]:
    """The radars that cover a place, best first: DWD's own where it reaches
    (1 km, every 5 minutes, warnings alongside), then OPERA for the rest of
    Europe, NOAA's MRMS in the US. Each says how the map gets its pictures:
    `wms` the browser asks the service itself, `tiles` from app/mapping/opera.py; and
    `view`, the box the map is held inside (app/dwd/reach.py).

    Near the edge of DWD's radars (Malmö, Prague) OPERA comes first: DWD's
    picture would stop beside the event."""
    from app.mapping import geomet, opera  # noqa: PLC0415 -- keeps this module light to import
    from app.dwd import reach  # noqa: PLC0415

    radar = settings.radar
    found: List[Dict] = []
    dwd_box = reach.dwd_box(lat, lon) if radar.dwd else None
    if dwd_box:
        found.append({
            "id": "dwd",
            "kind": "wms",
            "url": WMS_URL,
            "layer": settings.dwd.radar_layer,
            "label": "DWD",
            "area": "Germany",
            "attribution": "Radar © DWD",
            "refresh_seconds": RADAR_TTL,
            "warnings": True,
            **_forecast(),
            "view": list(dwd_box),
        })
    if radar.opera and not _low_spec() and opera.covers(lat, lon):
        found.append({
            "id": "opera",
            "kind": "tiles",
            "info": "/api/radar/opera",
            "label": "OPERA",
            "area": "Europe",
            "attribution": opera.ATTRIBUTION,
            "refresh_seconds": opera.LATEST_TTL,
            "bounds": list(opera.BOUNDS),
            "min_zoom": opera.MIN_ZOOM,
            "max_zoom": opera.MAX_ZOOM,
            "view": list(reach.opera_box(lat, lon) or opera.BOUNDS),
            # The next hour, worked out here (app/mapping/operacast.py).
            **({"frames": True} if _forecast() else {}),
        })
        if dwd_box and not reach.roomy(dwd_box, lat, lon):
            found.reverse()
    if radar.mrms:
        for region, box in MRMS_REGIONS:
            if _inside(lat, lon, box):
                found.append({
                    "id": "mrms",
                    "kind": "wms",
                    "url": MRMS_WMS.format(region=region),
                    "layer": f"{region}_bref_qcd",
                    "label": "NOAA MRMS",
                    "area": "US",
                    "attribution": "Radar © NOAA/NWS MRMS",
                    "refresh_seconds": 120,
                    "basemap": US_BASEMAP,
                    "view": list(box),
                    # The next hour, from Canada's service (app/mapping/geomet.py), which was
                    # only checked for the mainland.
                    **({"frames": True, "ahead": geomet.offered()} if region == "conus" and _forecast() else {}),
                })
                break
    return found


def radar_info(
    lat: Optional[float] = None, lon: Optional[float] = None, span_deg: float = 1.6
) -> Dict:
    """What the frontend needs to put the radar on its map, for a place (the
    venue when none is given).

    No `age_seconds` any more: it read the age of our own cached copy of the
    image, and there is no copy to be old now that the browser fetches straight
    from DWD. A number that could only ever be null is worse than no number.
    """
    if lat is None or lon is None:
        lat, lon = settings.location.latitude, settings.location.longitude
    bbox = bbox_around(lat, lon, span_deg)
    sources = sources_for(lat, lon)
    return {
        "layer": settings.dwd.radar_layer,
        "bbox": {"min_lat": bbox[0], "min_lon": bbox[1], "max_lat": bbox[2], "max_lon": bbox[3]},
        "attribution": "Deutscher Wetterdienst (DWD)",
        "refresh_seconds": RADAR_TTL,
        "sources": sources,
        "default": sources[0]["id"] if sources else None,
        "lightning": lightning.source_for(lat, lon),
        # OPERA would cover the place but low spec mode leaves it out: the
        # page says so instead of "no radar covers this place".
        "low_spec": _opera_left_out(lat, lon),
    }


def _opera_left_out(lat: float, lon: float) -> bool:
    from app.mapping import opera  # noqa: PLC0415

    return bool(settings.radar.opera and _low_spec() and opera.covers(lat, lon))
