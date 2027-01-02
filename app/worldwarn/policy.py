"""Per country: where its official warnings come from, whom they credit, and
what its weather law lets this site show (2026-12-22).

docs/research/models/DECISIONS.md has the reasons, with sources. In short:
warnings are passed on unchanged with their issuer and time everywhere;
Japan, mainland China and Taiwan restrict forecasts by anyone but their own
service. The owner's rule (2026-12-22): Weatherfur respects local law. So the
``mode`` is enforced, not only noted (``allows``):

- ``full``: everything.
- ``relay`` (Japan): one model's forecast passed on unchanged, never stitched
  or filled from others; no words of our own about the weather, no long range;
  model maps only as raw model output.
- ``official`` (Taiwan) and ``none`` (mainland China): no forecast of ours at
  all, no maps, no long range. The page points to the national service's own
  forecast instead, and still passes its warnings on.

Furcasters never warn anywhere: they give advice (2026-12-22, the owner).

Feeds are the national services' own where they are good, else the copy WMO's
Severe Weather Information Centre keeps (free for re-use by websites, with
the issuer named: severeweather.wmo.int/note.html). Germany is not here: its
warnings come from DWD by warning cell (app/dwd/warnings.py).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

from app.worldwarn import meteoalarm

SWIC = "https://severeweather.wmo.int/v2/cap-alerts/{source}/rss.xml"

#: Forecast modes (DECISIONS.md, "Built from this").
MODES = ("full", "relay", "official", "none")

#: What each mode lets the site show for a place in that country.
#: forecast: a forecast at all; stitch: several models hour by hour, fills
#: and another model's rain chance; words: our own sentences about the
#: weather (app/weather/verdict.py); maps: model maps; longrange: the crystal ball.
SHOWS: Dict[str, frozenset] = {
    "full": frozenset({"forecast", "stitch", "words", "maps", "longrange"}),
    "relay": frozenset({"forecast", "maps"}),
    "official": frozenset(),
    "none": frozenset(),
}


@dataclass(frozen=True)
class Country:
    code: str
    #: Who issues the warnings, as the page credits them.
    issuer: str
    #: "cap": an RSS/Atom list of CAP files; "nws": api.weather.gov by point;
    #: "meteoalarm": Europe, ``feeds`` holds the country's name there;
    #: "jma": JMA's XML reports (app/worldwarn/jma.py); "none": not read.
    kind: str = "cap"
    feeds: Tuple[str, ...] = ()
    #: Where a reader finds the warnings themselves.
    home: str = ""
    #: Whether the feed's warnings carry shapes; without them only the area
    #: codes set on an event find its warnings.
    shapes: bool = True
    mode: str = "full"
    note: str = ""
    #: The national service's own forecast, where a restricted page sends
    #: its readers.
    forecast_home: str = ""
    extra: Dict[str, str] = field(default_factory=dict)
    #: The feed is read again after ttl_s; a list older than stale_max_s is
    #: not passed on, its warnings may be over or changed.
    ttl_s: float = 300
    stale_max_s: float = 30 * 60


def _europe(code: str, slug: str, issuer: str, home: str, shapes: bool = False, **extra: str) -> Country:
    """A country read through MeteoAlarm (app/worldwarn/meteoalarm.py).
    ``slug``: its name in MeteoAlarm's feed addresses (feeds.meteoalarm.org).
    ``shapes``: every warning is drawn, so no region codes are needed."""
    return Country(code, issuer, kind="meteoalarm", feeds=(slug,), home=home, shapes=shapes, extra=extra,
                   ttl_s=meteoalarm.TTL_S, stale_max_s=meteoalarm.STALE_S)


COUNTRIES: Dict[str, Country] = {c.code: c for c in (
    Country("US", "National Weather Service", kind="nws", home="https://www.weather.gov"),
    Country("CA", "Environment and Climate Change Canada", feeds=("https://rss.naad-adna.pelmorex.com/",),
            home="https://weather.gc.ca/warnings/"),
    Country("MX", "Servicio Meteorológico Nacional", feeds=("https://smn.conagua.gob.mx/tools/PHP/feedsmn/cap.php",),
            home="https://smn.conagua.gob.mx"),
    Country("BR", "Instituto Nacional de Meteorologia (INMET)", feeds=("https://apiprevmet3.inmet.gov.br/avisos/rss",),
            home="https://alertas2.inmet.gov.br"),
    Country("AR", "Servicio Meteorológico Nacional", feeds=("https://ssl.smn.gob.ar/CAP/AR.php",),
            home="https://www.smn.gob.ar/alertas"),
    Country("CL", "Dirección Meteorológica de Chile", feeds=("https://archivos.meteochile.gob.cl/portaldmc/rss/rss.php",),
            # Its address often cannot be looked up at the first try (feeds._patient).
            home="https://www.meteochile.gob.cl", extra={"tries": "4"}),
    Country("ZA", "South African Weather Service", feeds=("https://caps.weathersa.co.za/Home/RssFeed",),
            home="https://www.weathersa.co.za/warnings"),
    Country("KE", "Kenya Meteorological Department", feeds=("https://meteo.go.ke/api/cap/rss.xml",),
            home="https://meteo.go.ke"),
    Country("NZ", "MetService", feeds=("https://alerts.metservice.com/cap/rss",), home="https://www.metservice.com/warnings"),
    Country("ID", "BMKG", feeds=("https://www.bmkg.go.id/alerts/nowcast/en",), home="https://www.bmkg.go.id",
            extra={"credit": "Sumber: BMKG"}),
    # BoM's free feeds may not be passed on (bom.gov.au/other/copyright.shtml);
    # WMO's copy may. Area codes only: an event needs its BoM area codes.
    Country("AU", "Bureau of Meteorology", feeds=(SWIC.format(source="au-bom-en"),),
            home="http://www.bom.gov.au/australia/warnings/", shapes=False),
    Country("CN", "China Meteorological Administration", feeds=(SWIC.format(source="cn-cma-xx"),),
            home="https://www.nmc.cn/publish/alarm.html", shapes=False, mode="none",
            forecast_home="https://www.nmc.cn",
            note="China's weather law lets only CMA's weather stations publish forecasts there "
                 "(Meteorological Law Art. 22, CMA Order 26). So this page shows no forecast of its own: "
                 "CMA's warnings unchanged, and the climate."),
    Country("JP", "Japan Meteorological Agency", kind="jma", home="https://www.jma.go.jp/bosai/warning/",
            mode="relay", forecast_home="https://www.jma.go.jp/bosai/forecast/",
            extra={"credit": "Source: Japan Meteorological Agency (出典：気象庁)"},
            note="Japan's Meteorological Service Act lets only licensed forecasters forecast and only JMA warn. "
                 "So this page passes on one model's forecast unchanged, without words of its own, "
                 "and JMA's warnings as JMA issued them."),
    Country("TW", "Central Weather Administration", feeds=("https://alerts.ncdr.nat.gov.tw/RssAtomFeed.ashx",),
            home="https://www.cwa.gov.tw/V8/E/P/Warning/W_index.html", shapes=False, mode="official",
            forecast_home="https://www.cwa.gov.tw/V8/E/W/County/index.html",
            extra={"keep": r"/Capstorage/CWA/(?!.*Earthquake)", "pace_s": "3.5"},
            note="Taiwan's Meteorological Act needs a CWA permit for forecasts of one's own and lets only CWA warn. "
                 "So this page shows no forecast of its own: CWA's warnings unchanged, and the climate."),
    # Europe, one row each. Germany stays with DWD by warning cell. Israel is
    # in MeteoAlarm too, and is left for the day somebody holds a con there.
    _europe("AD", "andorra", "Servei Meteorològic d'Andorra", "https://www.meteo.ad", shapes=True),
    _europe("AT", "austria", "GeoSphere Austria", "https://warnungen.zamg.at"),
    _europe("BA", "bosnia-herzegovina", "Federalni hidrometeorološki zavod", "https://www.fhmzbih.gov.ba"),
    _europe("BE", "belgium", "Royal Meteorological Institute of Belgium", "https://www.meteo.be"),
    _europe("BG", "bulgaria", "National Institute of Meteorology and Hydrology", "https://weather.bg"),
    _europe("CH", "switzerland", "MeteoSwiss", "https://www.meteoswiss.admin.ch", shapes=True),
    _europe("CY", "cyprus", "Department of Meteorology", "https://www.dom.org.cy"),
    _europe("CZ", "czechia", "Czech Hydrometeorological Institute (ČHMÚ)", "https://www.chmi.cz"),
    _europe("DK", "denmark", "Danish Meteorological Institute (DMI)", "https://www.dmi.dk/varsler/"),
    _europe("EE", "estonia", "Estonian Environment Agency", "https://www.ilmateenistus.ee", shapes=True),
    _europe("ES", "spain", "AEMET", "https://www.aemet.es/en/eltiempo/prediccion/avisos"),
    _europe("FI", "finland", "Finnish Meteorological Institute", "https://en.ilmatieteenlaitos.fi/warnings"),
    _europe("FR", "france", "Météo-France", "https://vigilance.meteofrance.fr"),
    _europe("GB", "united-kingdom", "Met Office",
            "https://weather.metoffice.gov.uk/warnings-and-advice/uk-warnings", shapes=True),
    _europe("GR", "greece", "Hellenic National Meteorological Service", "https://www.emy.gr",
            issuer_from="row"),  # signs its warnings "Hnms Forecaster"
    _europe("HR", "croatia", "DHMZ", "https://meteo.hr"),
    _europe("HU", "hungary", "HungaroMet", "https://www.met.hu"),
    _europe("IE", "ireland", "Met Éireann", "https://www.met.ie/warnings"),
    _europe("IS", "iceland", "Icelandic Meteorological Office", "https://en.vedur.is"),
    _europe("IT", "italy", "Servizio Meteorologico dell'Aeronautica Militare", "https://www.meteoam.it"),
    _europe("LT", "lithuania", "Lithuanian Hydrometeorological Service", "https://www.meteo.lt"),
    _europe("LU", "luxembourg", "MeteoLux", "https://www.meteolux.lu", shapes=True),
    _europe("LV", "latvia", "Latvian Environment, Geology and Meteorology Centre", "https://videscentrs.lvgmc.lv"),
    _europe("MD", "moldova", "State Hydrometeorological Service", "https://www.meteo.md"),
    _europe("ME", "montenegro", "Institute of Hydrometeorology and Seismology", "https://www.meteo.co.me"),
    _europe("MK", "republic-of-north-macedonia", "Hydrometeorological Service", "https://uhmr.gov.mk"),
    _europe("MT", "malta", "Malta Airport MetOffice", "https://www.maltairport.com/weather/"),
    _europe("NL", "netherlands", "KNMI", "https://www.knmi.nl/nederland-nu/weer/waarschuwingen", atom="only"),
    _europe("NO", "norway", "MET Norway", "https://www.yr.no/en", shapes=True),
    _europe("PL", "poland", "IMGW-PIB", "https://meteo.imgw.pl"),
    _europe("PT", "portugal", "Instituto Português do Mar e da Atmosfera (IPMA)", "https://www.ipma.pt"),
    _europe("RO", "romania", "Administrația Națională de Meteorologie", "https://www.meteoromania.ro"),
    _europe("RS", "serbia", "Republic Hydrometeorological Service of Serbia", "https://www.hidmet.gov.rs"),
    _europe("SE", "sweden", "SMHI", "https://www.smhi.se", shapes=True),
    _europe("SI", "slovenia", "Slovenian Environment Agency (ARSO)", "https://meteo.arso.gov.si"),
    _europe("SK", "slovakia", "Slovak Hydrometeorological Institute (SHMÚ)", "https://www.shmu.sk"),
    _europe("UA", "ukraine", "Ukrainian Hydrometeorological Center", "https://www.meteo.gov.ua", shapes=True),
)}


def country(code: str) -> Optional[Country]:
    return COUNTRIES.get((code or "").upper())


def mode(code: str) -> str:
    found = country(code)
    return found.mode if found is not None else "full"


def allows(code: str, what: str) -> bool:
    """Whether a place in country ``code`` may get ``what`` (see SHOWS)."""
    return what in SHOWS[mode(code)]


def mode_of(code: str) -> Dict[str, str]:
    """``{"mode", "note", ...}`` for an event's country (``full`` and no note
    when nothing restricts it): what the page says and where it points."""
    found = country(code)
    if found is None or found.mode == "full":
        return {"mode": "full", "note": ""}
    return {"mode": found.mode, "note": found.note, "issuer": found.issuer,
            "forecast_home": found.forecast_home or found.home, "warnings_home": found.home,
            "shows": sorted(SHOWS[found.mode])}
