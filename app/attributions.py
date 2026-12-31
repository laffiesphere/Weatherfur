"""Everyone whose data, maps or code the site shows: the /attributions page.

One list, grouped, in both languages. The forecast models come from the
catalogue (app/providers/models.toml), so a model added there is credited
here without touching this file; the map tiles come from this instance's own
config, so a self-hosted site that swapped basemap.de names its own.

The pages themselves only carry a short credit line under each map and a link
here (2026-11-29: the long credit block in the footer read as clutter).
"""

from __future__ import annotations

from typing import Any, Dict, List

from app.providers import catalogue
from app.worldwarn import meteoalarm

LICENCES = {
    "GeoNutzV": "https://www.gesetze-im-internet.de/geonutzv/",
    "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC BY-SA 4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
    "Licence Ouverte 2.0": "https://www.etalab.gouv.fr/licence-ouverte-open-licence/",
    "dl-de/by-2-0": "https://www.govdata.de/dl-de/by-2-0",
    "Public domain (US government)": "https://www.usa.gov/government-copyright",
    "Public domain": "https://www.naturalearthdata.com/about/terms-of-use/",
    "BSD 2-Clause": "https://github.com/Leaflet/Leaflet/blob/main/LICENSE",
    "BSD 3-Clause": "https://github.com/maplibre/maplibre-gl-js/blob/main/LICENSE.txt",
    "Apache 2.0": "https://www.apache.org/licenses/LICENSE-2.0",
    "MIT": "https://opensource.org/license/mit",
    "SIL OFL 1.1": "https://openfontlicense.org",
    "ODbL": "https://www.openstreetmap.org/copyright",
    "ECCC Data Server End-use Licence": "https://eccc-msc.github.io/open-data/en/licence/",
    "As Open-Meteo provides it (JMA terms apply)": "https://www.jma.go.jp/jma/en/copyright.html",
    "As Open-Meteo provides it": "https://open-meteo.com/en/licence",
}

#: Who runs each catalogue origin, and where to find them.
PRODUCERS = {
    "DWD": ("Deutscher Wetterdienst (DWD)", "https://opendata.dwd.de"),
    "ECMWF": ("European Centre for Medium-Range Weather Forecasts (ECMWF)", "https://www.ecmwf.int"),
    "NOAA": ("NOAA National Centers for Environmental Prediction", "https://www.nco.ncep.noaa.gov"),
    "Météo-France": ("Météo-France", "https://meteo.data.gouv.fr"),
    "Met Office": ("Met Office", "https://www.metoffice.gov.uk"),
    "ECCC": ("Environment and Climate Change Canada (ECCC)", "https://eccc-msc.github.io/open-data/"),
    "JMA": ("Japan Meteorological Agency (JMA)", "https://www.jma.go.jp/jma/indexe.html"),
    "CMA": ("China Meteorological Administration (CMA)", "https://www.cma.gov.cn/en/"),
}

#: What the licence asks every product to say.
ECCC = ("Contains information licenced under the Data Server End-use Licence of "
        "Environment and Climate Change Canada.")


def _t(en: str, de: str) -> Dict[str, str]:
    return {"en": en, "de": de}


def _item(name: str, url: str, licence: str, what: Dict[str, str]) -> Dict[str, Any]:
    return {"name": name, "url": url, "licence": licence, "licence_url": LICENCES.get(licence, ""), "what": what}


def _models() -> List[Dict[str, Any]]:
    """The forecast models, one entry per producer and licence, models named."""
    groups: Dict[tuple, List[str]] = {}
    for model in catalogue.models().values():
        groups.setdefault((model.origin, model.licence), []).append(model.name)
    out = []
    for (origin, licence), names in groups.items():
        name, url = PRODUCERS.get(origin, (origin, ""))
        listed = ", ".join(names)
        out.append(_item(name, url, licence, _t(listed, listed)))
    order = list(PRODUCERS)
    out.sort(key=lambda item: next((i for i, o in enumerate(order) if PRODUCERS[o][0] == item["name"]), 99))
    return out


def _basemap(settings: Dict[str, Any]) -> Dict[str, Any]:
    """This instance's map tiles, as its config credits them."""
    credit = settings.get("attribution") or ""
    url = settings.get("url") or ""
    if "basemapde" in url or "basemap.de" in url:
        return _item(
            "basemap.de / BKG",
            "https://basemap.de",
            "CC BY 4.0",
            _t("Map of Germany under the radar, © GeoBasis-DE / BKG",
               "Karte von Deutschland unter dem Radar, © GeoBasis-DE / BKG"),
        )
    return {"name": credit, "url": "", "licence": "", "licence_url": "", "html": True,
            "what": _t("Map tiles under the radar and model maps", "Kartenkacheln unter Radar und Modellkarten")}


def build(basemap: Dict[str, Any]) -> Dict[str, Any]:
    """The whole list, for /api/attributions."""
    groups = [
        {
            "id": "forecast",
            "title": _t("Forecasts", "Vorhersagen"),
            "items": [
                _item("Open-Meteo.com", "https://open-meteo.com", "CC BY 4.0",
                      _t("Forecast models of other weather services, model maps, ERA5 archive, seasonal and climate data",
                         "Modelle anderer Wetterdienste, Modellkarten, ERA5-Archiv, saisonale und Klimadaten")),
                *_models(),
                _item("Copernicus Atmosphere Monitoring Service (CAMS)", "https://atmosphere.copernicus.eu/", "CC BY 4.0",
                      _t("Pollen forecast and pollen maps for Europe, via Open-Meteo. Generated using Copernicus Atmosphere Monitoring Service information",
                         "Pollenvorhersage und Pollenkarten für Europa, über Open-Meteo. Erstellt mit Informationen des Copernicus-Atmosphärenüberwachungsdienstes")),
            ],
        },
        {
            "id": "now",
            "title": _t("Measurements, warnings and radar", "Messungen, Warnungen und Radar"),
            "items": [
                _item("Deutscher Wetterdienst (DWD)", "https://opendata.dwd.de", "GeoNutzV",
                      _t("Station measurements, official warnings, rain radar over Germany, pollen forecast",
                         "Stationsmessungen, amtliche Warnungen, Regenradar über Deutschland, Pollenflugvorhersage")),
                _item(meteoalarm.CREDIT, meteoalarm.HOME, "CC BY 4.0",
                      _t(f"Official warnings of the national weather services in Europe. {meteoalarm.DISCLAIMER}",
                         f"Amtliche Warnungen der nationalen Wetterdienste in Europa. {meteoalarm.DISCLAIMER}")),
                _item("EUMETNET OPERA via MeteoGate", "https://meteogate.eu", "CC BY 4.0",
                      _t("European rain radar composite", "Europäisches Radarkomposit")),
                _item("NOAA/NWS MRMS", "https://www.nssl.noaa.gov/projects/mrms/", "Public domain (US government)",
                      _t("Rain radar over the United States", "Regenradar über den USA")),
                # The sentence is the licence's own and stays in English.
                _item("Environment and Climate Change Canada, MSC GeoMet", "https://eccc-msc.github.io/open-data/en/",
                      "ECCC Data Server End-use Licence",
                      _t(f"Radar forecast for the United States. {ECCC}", f"Radarvorhersage für die USA. {ECCC}")),
                _item("EUMETSAT Meteosat Third Generation, Lightning Imager", "https://user.eumetsat.int/catalogue/EO:EUM:DAT:0687",
                      "CC BY 4.0",
                      _t("Lightning over Europe and Africa. Contains modified EUMETSAT Meteosat data",
                         "Blitze über Europa und Afrika. Enthält veränderte EUMETSAT-Meteosat-Daten")),
                _item("NOAA/NWS Ocean Prediction Center via nowCOAST", "https://nowcoast.noaa.gov", "Public domain (US government)",
                      _t("Lightning over the Americas and the Pacific", "Blitze über Amerika und dem Pazifik")),
                _item("NOAA Aviation Weather Center", "https://aviationweather.gov", "Public domain (US government)",
                      _t("Airport reports (METAR) for \"right now\"", "Flughafenmeldungen (METAR) für „gerade jetzt“")),
            ],
        },
        {
            "id": "longrange",
            "title": _t("Long range and climate", "Langfrist und Klima"),
            "items": [
                _item("ECMWF extended range and seasonal (EC46, SEAS5), open charts", "https://charts.ecmwf.int",
                      "CC BY 4.0",
                      _t("Crystal ball: week-by-week outlook, weather regimes, NAO",
                         "Kristallkugel: Ausblick je Woche, Wetterlagen, NAO")),
                _item("ERA5, Copernicus Climate Change Service (Hersbach et al. 2020)",
                      "https://doi.org/10.1002/qj.3803", "CC BY 4.0",
                      _t("Past weather at the venue, 1940 to now", "Vergangenes Wetter am Ort, 1940 bis heute")),
                _item("CMIP6 HighResMIP (Haarsma et al. 2016) via Open-Meteo", "https://doi.org/10.5194/gmd-9-4185-2016",
                      "CC BY 4.0", _t("Daily climate models for the climate view", "Tägliche Klimamodelle der Klimaansicht")),
                _item("World Bank Climate Change Knowledge Portal", "https://climateknowledgeportal.worldbank.org/",
                      "CC BY 4.0", _t("CMIP6 scenarios to 2100", "CMIP6-Szenarien bis 2100")),
                _item("Warming stripes, Ed Hawkins", "https://showyourstripes.info/", "CC BY 4.0",
                      _t("The stripes idea on the climate view", "Die Idee der Streifen in der Klimaansicht")),
            ],
        },
        {
            "id": "maps",
            "title": _t("Maps", "Karten"),
            "items": [
                _basemap(basemap),
                _item("Natural Earth", "https://www.naturalearthdata.com", "Public domain",
                      _t("Land, coasts, borders, lakes and cities on every map and the globe",
                         "Land, Küsten, Grenzen, Seen und Städte auf jeder Karte und dem Globus")),
                _item("OpenStreetMap contributors", "https://www.openstreetmap.org/copyright", "ODbL",
                      _t("The map under the radar outside Germany, names and streets on the model maps, and the street map and city names (Nominatim) where organisers place their event",
                         "Karte unter dem Radar außerhalb Deutschlands, Namen und Straßen auf den Modellkarten, Straßenkarte und Ortsnamen (Nominatim), wo Veranstalter ihr Event platzieren")),
                _item("OpenFreeMap", "https://openfreemap.org", "",
                      _t("Vector tiles of that map, served without a key", "Vektorkacheln dieser Karte, ohne Schlüssel")),
                _item("OpenMapTiles", "https://www.openmaptiles.org", "",
                      _t("The schema and style those tiles follow", "Schema und Stil dieser Kacheln")),
                _item("Equal Earth projection (Šavrič, Patterson, Jenny 2018)",
                      "https://doi.org/10.1080/13658816.2018.1504949", "",
                      _t("World map of the climate view", "Weltkarte der Klimaansicht")),
            ],
        },
        {
            "id": "software",
            "title": _t("Software and fonts", "Software und Schriften"),
            "items": [
                _item("Leaflet", "https://leafletjs.com", "BSD 2-Clause", _t("Interactive maps", "Interaktive Karten")),
                _item("MapLibre GL JS", "https://maplibre.org", "BSD 3-Clause",
                      _t("Draws the vector map outside Germany", "Zeichnet die Vektorkarte außerhalb Deutschlands")),
                _item("NCEP/NCAR Reanalysis 1, NOAA PSL", "https://psl.noaa.gov/data/gridded/data.ncep.reanalysis.html", "Public domain",
                      _t("The weather regime maps of the crystal ball", "Die Karten der Wetterregime in der Kristallkugel")),
                _item("Meteocons by Bas Milius", "https://github.com/basmilius/meteocons", "MIT",
                      _t("The weather icons", "Die Wettersymbole")),
                _item("Swagger UI", "https://swagger.io/tools/swagger-ui/", "Apache 2.0",
                      _t("API reference page", "Seite der API-Referenz")),
                _item("QR Code Generator, Kazuhiko Arase", "https://github.com/kazuhikoarase/qrcode-generator", "MIT",
                      _t("QR codes on the info kiosk", "QR-Codes am Info-Kiosk")),
                _item("Fredoka and Nunito", "https://fonts.google.com", "SIL OFL 1.1",
                      _t("Fonts, served by the site itself", "Schriften, von der Seite selbst ausgeliefert")),
                _item("Bangers, Bebas Neue, Cinzel Decorative, Orbitron, Pacifico and Press Start 2P", "https://fonts.google.com",
                      "SIL OFL 1.1", _t("The names on the furcasters' cards", "Die Namen auf den Karten der Furcaster")),
                _item("Permanent Marker by Font Diner", "https://fonts.google.com/specimen/Permanent+Marker", "Apache 2.0",
                      _t("The names on the furcasters' cards", "Die Namen auf den Karten der Furcaster")),
            ],
        },
    ]
    return {"groups": groups}
