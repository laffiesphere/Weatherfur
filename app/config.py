"""Application configuration.

Values come from ``config.json`` and may be overridden one by one by
environment variables, so the container can be retuned without a rebuild.

Which ``config.json``: ``EFW_CONFIG`` if set; else ``config.json`` in the data
directory (``EFW_DATA_DIR``, ``/data`` in the image) if there is one; else the
copy bundled with the code. The data directory is where an instance keeps what
is its own -- configuration, events, later the admin's writes -- so updating
the image never touches it.

The settings are pydantic models: every value is checked against its type, and
the schema they describe (``python -m app.cli schema``) is what an admin form
or an editor can validate against. A value that does not fit is reported and
replaced by its default rather than taking the site down;
``python -m app.cli check`` lists every such problem.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, ValidationError

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = ROOT / "config.json"

#: The shape of config.json this code expects. A file without
#: ``config_version`` is version 1; see ``MIGRATIONS``.
CONFIG_VERSION = 2


class _Section(BaseModel):
    """One block of config.json. Unknown keys are reported by the loader, not
    here, so a typo is a warning rather than a crash."""

    model_config = ConfigDict(extra="ignore")


class Event(_Section):
    """The convention edition this instance is running for.

    Both names are the short "EF31" on purpose. The full festival title was three lines of
    tracked caps on a phone and read as a front door this site is not; everywhere
    the name appears -- the page, the API title, ``meta.event`` -- the short form
    is the one that belongs there. ``short_name`` stays a separate field for the
    next fork, which may well want the long one back.
    """

    name: str = "EF31"
    short_name: str = "EF31"


class Location(_Section):
    name: str = "Hamburg"
    latitude: float = 53.561337
    longitude: float = 9.986310
    timezone: str = "Europe/Berlin"
    elevation: float = 16.0


class DWDSettings(_Section):
    #: MOSMIX / POI station. 10147 = Hamburg-Fuhlsbuettel.
    station_id: str = "10147"
    station_name: str = "Hamburg-Fuhlsbüttel"
    #: DWD "Warncell" ids to watch. 102000000 = Hansestadt Hamburg.
    warncells: List[str] = Field(default_factory=lambda: ["102000000"])
    #: WMS layer used for the radar overlay.
    radar_layer: str = "dwd:Niederschlagsradar"
    warnings_layer: str = "dwd:Warnungen_Gemeinden"


class FSIConfig(_Section):
    weights: Dict[str, float] = Field(
        default_factory=lambda: {
            "thermal_humidity": 0.50,
            "precipitation": 0.30,
            "wind": 0.12,
            "stickiness": 0.08,
        }
    )
    #: Effective wet-bulb temperature (deg C) at the upper edge of each band, set
    #: on the heat-index steps: 18.5 is where "caution" begins (heat index 27 °C),
    #: 24.0 "extreme caution" (32 °C) and 27.0 "danger" (40 °C). The fursuit is in
    #: the solar load added before this, not in tighter thresholds here.
    thermal_mapping: Dict[str, float] = Field(
        default_factory=lambda: {
            "optimal_max": 16.0,
            "good_max": 18.5,
            "fair_max": 21.0,
            "poor_max": 24.0,
            "bad_max": 27.0,
        }
    )
    thresholds: Dict[str, float] = Field(
        default_factory=lambda: {"excellent": 8.5, "good": 7.0, "fair": 5.0, "poor": 3.0}
    )
    #: How the index changes for someone in part of a suit, or none (see
    #: ``app/cons/profiles.py``). Every value is the "out of suit" end of a scale;
    #: a profile sits between it and the full suit by how much it wears.
    suit: Dict[str, Any] = Field(
        default_factory=lambda: {
            #: Kelvin of effective wet-bulb temperature someone out of suit sheds
            #: compared with a full suit: their sweat can evaporate.
            "heat_relief": 3.0,
            #: Share of the fursuit sun load that still reaches bare skin and
            #: ordinary clothes. Dark fur soaks up far more.
            "sun_floor": 0.35,
            #: Kelvin the dew-point steps move up for someone out of suit.
            "dew_relief": 2.0,
            #: Cap for strong gusts (>= 15 m/s) when there is no head to lose.
            "strong_gust_cap": 6.0,
            #: Per-part overrides of profiles.DEFAULT_EXPOSURE, e.g.
            #: {"head": {"heat": 0.4}}.
            "exposure": {},
        }
    )
    #: The heat and rain sub-scores are also ceilings on the total -- see
    #: ``app/weather/fsi.py`` -- so their own mappings above are the only knobs for it.


class APISettings(_Section):
    """Public API behaviour."""

    #: Requests per minute per client for the public API (/api/v1, /api/health)
    #: and for the site's other /api/ endpoints when called from outside its
    #: pages. The data is cached, so this only exists to stop one consumer
    #: crowding out the site and the board.
    rate_limit_per_minute: int = 100
    #: Requests a day per caller for the weather data under /api/v1 and
    #: /api/v2, counted from 00:00 UTC, in memory. It protects the free
    #: weather sources that a new place costs requests from. Advisories, the
    #: hub's addresses and sensor readings do not count. 0: no daily limit,
    #: for an instance that is not open to the world.
    daily_limit: int = Field(100, ge=0)
    #: The same for a caller with an API token (app/apikeys/). An admin can
    #: change the number for one token. At least 1: stop a token to block it.
    token_daily_limit: int = Field(1000, ge=1)
    #: The same for the site's own pages calling its undocumented /api/
    #: endpoints (map fields, the summary, the nav): a bucket of its own, so a
    #: page load never eats an API user's allowance, and far higher, since a
    #: maps page asks 28 times and a con's Wi-Fi is one address for hundreds.
    #: Still a ceiling per address, because "from our pages" is the browser's
    #: word, which a script can imitate (app/ratelimit.py). 0: no ceiling.
    site_rate_limit_per_minute: int = 3000
    #: Set false to serve only the pages and the internal endpoints.
    public_api_enabled: bool = True


class CapacitySettings(_Section):
    """When to tell visitors the site is busy.

    One container serves the whole convention, so "too many people at once" is a
    state it can reach whatever it is hosted on. The notice says a crowd is here,
    not what the site runs on. The counting is cookie-free; see ``app/presence.py``.

    The defaults are a starting guess for a single container: watch
    ``/api/load`` during a busy hour and move them to where the site actually
    starts feeling slow, which depends far more on the uplink than on the CPU.
    """

    #: Set false to count nothing and show nothing.
    enabled: bool = True
    #: How long after their last request someone still counts as "here". Must
    #: comfortably exceed the frontend's five-minute refresh, or an open tab
    #: would flicker in and out of the count between polls.
    active_window_seconds: int = 360
    #: Visitors at which the page mentions it is busy...
    busy_at: int = 40
    #: ...and at which it warns that things will be slow.
    crowded_at: int = 80


class PollenSettings(_Section):
    """The ICON-ART pollen forecast layer.

    DWD publishes concentrations in grains/m3, not severity levels, so the bands
    the map and its key are drawn in are this site's own. They are here rather
    than in the code so an instance can retune them without a rebuild -- and so
    it is obvious that they are a judgement call, not something official.
    """

    #: Set false to drop the allergen picker and the pollen map entirely.
    enabled: bool = True
    #: species -> [moderate, high, very high] lower bounds in grains/m3.
    #: Anything absent falls back to app/dwd/pollen.py's defaults.
    thresholds: Dict[str, List[float]] = Field(default_factory=dict)


class SiteSettings(_Section):
    """The public face of this instance."""

    #: The site's own name, in the top bar, the titles and the API.
    name: str = "Weatherfur"
    #: Where people reach the site, e.g. "https://weatherfur.org".
    #: The ConOps board puts it in a QR code. Left empty, the board uses the
    #: address it was itself opened on -- which on a board in the venue is often
    #: a local one a phone cannot reach, so set it.
    public_url: str = ""
    #: Where a tip towards hosting and the work can go. The site is a volunteer
    #: project and earns nothing; empty hides the line in the footer.
    tip_url: str = ""
    #: Where someone signs up to be a furcaster, a con's own weather volunteer
    #: (the front page's "Become a furcaster"). Empty uses the feedback form.
    furcaster_url: str = ""
    #: The project's Discord, for ideas and suggestions (menu, footers, admin).
    #: Empty hides every link to it.
    discord_url: str = "https://discord.gg/v3QyV8sGsu"
    #: Slug of the event the old single-venue addresses (/radar, /maps) lead to.
    #: Empty sends them to the overview.
    home_event: str = ""


class ImprintSettings(_Section):
    """Who runs this instance, for its Impressum (``app/imprint.py``).

    Yours to fill in, in the config.json in your data directory. Never in the
    repository's: that one is public and baked into the image. Name, address
    and e-mail are the least it takes; with less, nothing is published."""

    #: First and last name, or the association's or company's full name.
    name: str = ""
    #: Line by line, e.g. ["c/o Example e.V.", "Street 1", "12345 Town"].
    #: Legal mail must reach you there; a P.O. box is not enough.
    address: List[str] = Field(default_factory=list)
    email: str = ""
    #: A second quick way to reach you beside the e-mail: a phone number, or
    #: the https address of a contact form.
    phone: str = ""
    contact_url: str = ""
    #: Who answers for journalistic content (§ 18 (2) MStV), if there is any.
    #: Without an address of their own, the one above is shown.
    responsible_name: str = ""
    responsible_address: List[str] = Field(default_factory=list)
    #: Show it although it is unfinished, under a notice that says so.
    draft: bool = False


class MascotSettings(_Section):
    """The character that flies around the index panel.

    One picture per band of the index, so the mascot can look as happy or as
    miserable as the hour it is sitting on. Drop the drawings into
    ``static/mascot/`` and name them here by band key (excellent, good, fair,
    poor, bad). A band without a picture of its own shows ``placeholder``.

    One more, ``danger``, overrides the band while an official DWD warning that
    is a real hazard is in force for the hour on show: a storm can roll in on an
    hour that scores Excellent, and the mascot should not be grinning through
    it. Fog does not count (see ``NON_HAZARD_KINDS`` in app/dwd/warnings.py).
    """

    #: Set false and the panel has no mascot at all.
    enabled: bool = True
    #: band key -> image URL, e.g. {"excellent": "/mascot/excellent.png"}.
    images: Dict[str, str] = Field(default_factory=dict)
    placeholder: str = "/mascot/placeholder.svg"
    #: Alt text. The mascot is decoration, so this only names who it is.
    name: str = "Mascot"


class RadarSettings(_Section):
    """Which rain radars the radar page offers (app/dwd/radar.py). Each is
    offered only around events it covers; the first that covers an event is
    the one its page opens with."""

    #: DWD's own composite (Germany and its rim), straight from DWD's WMS.
    dwd: bool = True
    #: EUMETNET OPERA over Europe via MeteoGate, drawn here (app/mapping/opera.py).
    opera: bool = True
    #: NOAA/NWS MRMS over the US (CONUS, Alaska, Hawaii, Puerto Rico),
    #: straight from NOAA's WMS.
    mrms: bool = True
    #: Lightning over the radar (app/mapping/lightning.py): EUMETSAT's Lightning
    #: Imager or NOAA's strike density, straight from their WMS.
    lightning: bool = True
    meteogate_api: str = "https://api.meteogate.eu/eu-eumetnet-weather-radar"
    #: Optional key from devportal.meteogate.eu (anonymous: 200 calls/hour,
    #: of which the radar makes at most 30).
    meteogate_api_key: str = ""


class MapSettings(_Section):
    """The background map under the radar and the model fields.

    Any keyless XYZ tile service works here. The default is basemap.de, the
    federal map of Germany (BKG, CC BY 4.0): no key, no account, no limit for a
    site like this one, served from Germany, and it covers the same ground as the
    DWD radar. CARTO, which this used before, now answers every request without
    a key with a picture of the words "API key required".
    """

    basemap_url: str = (
        "https://sgx.geodatenzentrum.de/wmts_basemapde/tile/1.0.0/"
        "de_basemapde_web_raster_grau/default/GLOBAL_WEBMERCATOR/{z}/{y}/{x}.png"
    )
    #: HTML, shown in the map corner. Most tile services require it.
    basemap_attribution: str = '© <a href="https://basemap.de">basemap.de</a> / BKG'
    basemap_max_zoom: int = 18
    #: The site is dark. A light map (like basemap.de's grey one) is inverted in
    #: the browser to match; set false for a tile service that is dark already.
    basemap_invert: bool = True


class MeasurementSettings(_Section):
    """Readings from your own sensors at the venue.

    A sensor posts to ``POST /api/v1/measurements`` with the token below; the
    site shows the newest reading beside the DWD station's while it is fresh,
    and anyone can read them back from ``GET /api/v1/measurements``.

    No token, no ingest: the endpoint refuses every post until one is set, so a
    fresh install cannot be written to by strangers. Set it here or, better, in
    the environment (``EFW_MEASUREMENT_TOKEN``) so it stays out of the repo.
    """

    enabled: bool = True
    token: str = ""
    #: How old a reading may be and still be shown as "now".
    max_age_seconds: int = 900
    #: How much history is kept in memory per sensor, and served back.
    history_hours: int = 24


class EventSettings(_Section):
    """The partner conventions and events on the overview (``events.json``)."""

    #: Path of the catalogue, relative to the project root unless absolute.
    file: str = "events.json"
    #: How many days before an event its forecast opens. MOSMIX reaches about
    #: ten days; the days between that and this are the long-range outlook's.
    access_days: int = 14
    #: Seconds the overview keeps one scored answer per language and profile.
    overview_cache_seconds: int = 300


class ClimateSettings(_Section):
    """The climate view (``app/climate``, /climate): what the event's days
    were like, are like and are heading for, from ERA5 and climate models.

    Everything it fetches is fetched once per place and kept: the past does
    not change, and the model runs are finished."""

    #: Off: /climate says it is switched off, nothing is fetched.
    enabled: bool = True
    #: The measured "then": ERA5 years (inclusive).
    then_years: List[int] = Field(default_factory=lambda: [1961, 1980])
    #: Where the models are taken to: years (inclusive). Open-Meteo's climate
    #: models stop at 2050.
    future_years: List[int] = Field(default_factory=lambda: [2036, 2050])
    #: The CMIP6 HighResMIP models (Open-Meteo climate API names).
    models: List[str] = Field(
        default_factory=lambda: [
            "CMCC_CM2_VHR4",
            "FGOALS_f3_H",
            "HiRAM_SIT_HR",
            "MRI_AGCM3_2_S",
            "EC_Earth3P_HR",
            "MPI_ESM1_2_XR",
            "NICAM16_8S",
        ]
    )


class LongRangeSettings(_Section):
    """The long-range outlook (``app/longrange``): what the site says about
    days the hourly forecast does not reach yet, from weeks to months ahead."""

    #: Off: event pages say "coming soon" for those days, as before.
    enabled: bool = True
    #: How many complete years of ERA5 make the climate a day is compared
    #: with. 20 matches the ECMWF extended range's own re-forecasts.
    climate_years: int = 20
    #: Days either side of a date that count as "the same time of year".
    window_days: int = 7
    #: Read ECMWF's weather regime chart (four Euro-Atlantic regimes, CC BY 4.0).
    regimes: bool = True
    #: Hours an ECMWF answer (EC46, SEAS5, the regime chart) is kept before it
    #: is fetched again. EC46 is updated once a day, SEAS5 once a month.
    refresh_hours: int = 6


class AdminSettings(_Section):
    """The admin (``/admin``) and the furcasters' page (``/furcaster``).

    Both log in with a password of their own, stored as a hash in
    ``auth.json`` in the data directory (``app/auth.py``); set them with
    ``python -m app.cli password admin`` or ``... furcaster``, or the admin's
    first visit from the home network sets its own."""

    #: Off: /admin and /furcaster are not there at all.
    enabled: bool = True
    #: The admin only answers on the home network: a private address, and no
    #: sign of a proxy or Cloudflare in front (a request through the tunnel
    #: always carries CF-Connecting-IP). Off: reachable wherever the site is.
    lan_only: bool = True
    #: How long a login lasts.
    admin_hours: int = 12
    #: Furcasters are at the con for days, on their phones.
    furcaster_hours: int = 96
    #: The admin from outside, behind Cloudflare Access (app/access.py,
    #: 2026-12-22): its own address (``admin.weatherfur.org``), the Zero
    #: Trust team (``<team>.cloudflareaccess.com``) and the Access
    #: application's audience tag. All three set: a request to that address
    #: with a token Access signed for that application may reach the admin,
    #: whatever ``lan_only`` says. Any empty: home network only, as before.
    access_host: str = ""
    access_team: str = ""
    access_aud: str = ""


class ObservingSettings(_Section):
    """Where "Right now" on an event's page is measured (``app/weather/observing.py``).

    DWD's own reports (POI) come first where the event's station has them.
    Most stations abroad do not: there the nearest airport's METAR, through
    NOAA's Aviation Weather Center, stands in, or one of the instance's own
    stations (the admin's Stations tab)."""

    #: Off: no METARs are asked for; without DWD readings "now" is the forecast.
    noaa: bool = True
    #: How far the automatic choice reaches for a station.
    max_km: float = 40.0


class NetworkSettings(_Section):
    """How this instance reaches the outside world. See ``app/net.py``."""

    #: auto, ipv4 or ipv6. Pinning one is for hosts that only have that family.
    ip_family: str = "auto"
    #: Where the server listens. "::" for IPv6-only hosts.
    bind_host: str = "0.0.0.0"


class HubSettings(_Section):
    """This instance as the hub: it also lists other instances, read from
    their ``/api/v1/manifest`` (phase 3, ``app/hub/federation.py``). Which
    instances is the admin's list; nobody can add themselves."""

    #: Off: an ordinary instance (it still publishes its own manifest).
    enabled: bool = False
    #: How often each instance's manifest is read.
    refresh_minutes: int = 30
    #: An instance unreachable this long drops off the overview.
    stale_days: int = 14
    #: The most read from an instance: its manifest, and one picture.
    max_manifest_kb: int = 256
    max_image_kb: int = 2048
    #: Seconds for the whole of one request.
    timeout_seconds: int = 15
    #: For testing on the home network only. Off, an instance must be on a
    #: public address and speak HTTPS; on, the hub can be pointed at the
    #: machines around it, which is what the guard is there to stop.
    allow_private: bool = False
    allow_http: bool = False


class CacheTTL(_Section):
    """Seconds to keep each upstream response. DWD publishes:
    POI hourly, MOSMIX_L every ~6h, warnings every few minutes."""

    observations: int = 600
    forecast: int = 1800
    warnings: int = 180


class WorldWarningSettings(_Section):
    """Official warnings outside Germany (app/worldwarn, 2026-12-22): read
    only for countries that have events, from each country's own service or
    WMO's copy of it. Off: such events say official warnings are not here."""

    enabled: bool = True


class Settings(_Section):
    config_version: int = CONFIG_VERSION
    event: Event = Field(default_factory=Event)
    location: Location = Field(default_factory=Location)
    dwd: DWDSettings = Field(default_factory=DWDSettings)
    fsi: FSIConfig = Field(default_factory=FSIConfig)
    api: APISettings = Field(default_factory=APISettings)
    capacity: CapacitySettings = Field(default_factory=CapacitySettings)
    pollen: PollenSettings = Field(default_factory=PollenSettings)
    site: SiteSettings = Field(default_factory=SiteSettings)
    imprint: ImprintSettings = Field(default_factory=ImprintSettings)
    mascot: MascotSettings = Field(default_factory=MascotSettings)
    map: MapSettings = Field(default_factory=MapSettings)
    radar: RadarSettings = Field(default_factory=RadarSettings)
    measurements: MeasurementSettings = Field(default_factory=MeasurementSettings)
    events: EventSettings = Field(default_factory=EventSettings)
    cache: CacheTTL = Field(default_factory=CacheTTL)
    network: NetworkSettings = Field(default_factory=NetworkSettings)
    longrange: LongRangeSettings = Field(default_factory=LongRangeSettings)
    climate: ClimateSettings = Field(default_factory=ClimateSettings)
    admin: AdminSettings = Field(default_factory=AdminSettings)
    observing: ObservingSettings = Field(default_factory=ObservingSettings)
    hub: HubSettings = Field(default_factory=HubSettings)
    world_warnings: WorldWarningSettings = Field(default_factory=WorldWarningSettings)
    #: The default forecast chain for every event without its own: which
    #: models, in which order (app/providers/sources.py). Empty: the best for each region.
    sources: Dict[str, Any] = Field(default_factory=dict)
    #: Per provider family, e.g. {"openmeteo": {"forecast_url": ..., "api_key": ...}}
    #: for a self-hosted or paid Open-Meteo. Empty: the public free API.
    providers: Dict[str, Any] = Field(default_factory=dict)
    forecast_hours: int = 120
    request_timeout: int = 20
    user_agent: str = "Weatherfur/3.0 (+https://github.com/laffiesphere/Weatherfur)"


# ---------------------------------------------------------------- where


def data_dir() -> Optional[Path]:
    """The instance's own directory (``EFW_DATA_DIR``), or None outside a
    container that has one."""
    raw = os.environ.get("EFW_DATA_DIR")
    return Path(raw) if raw else None


def config_path(path: str | os.PathLike[str] | None = None) -> Path:
    """Which config.json is read: see the module docstring."""
    if path:
        return Path(path)
    if explicit := os.environ.get("EFW_CONFIG"):
        return Path(explicit)
    directory = data_dir()
    if directory is not None and (directory / "config.json").exists():
        return directory / "config.json"
    return DEFAULT_CONFIG_PATH


def resolve_file(name: str | os.PathLike[str]) -> Path:
    """A file named in the config (events.json): absolute as given; relative,
    from the data directory if it is there, else from the project root."""
    path = Path(name)
    if path.is_absolute():
        return path
    directory = data_dir()
    if directory is not None and (directory / path).exists():
        return directory / path
    return ROOT / path


# ---------------------------------------------------------------- versions


def _from_v1(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Version 1 is every config.json written before versions existed. Version
    2 added ``sources``, ``providers`` and ``network``, all optional, so there
    is nothing to rewrite -- the step exists so the next one has a place."""
    return raw


#: version -> function that turns a config of that version into the next.
MIGRATIONS = {1: _from_v1}


def migrate(raw: Dict[str, Any], report: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    version = raw.get("config_version", 1)
    if not isinstance(version, int) or version < 1:
        version = 1
    if version > CONFIG_VERSION:
        _note(report, "warnings", f"config_version {version} is newer than this code ({CONFIG_VERSION})")
        return raw
    while version < CONFIG_VERSION:
        raw = MIGRATIONS[version](dict(raw))
        version += 1
        _note(report, "migrated", f"read as version {version - 1}, migrated to {version}")
    return {**raw, "config_version": CONFIG_VERSION}


# ---------------------------------------------------------------- loading


def _note(report: Optional[Dict[str, Any]], kind: str, message: str) -> None:
    if report is not None:
        report.setdefault(kind, []).append(message)


def _overlay(model: type, base: Dict[str, Any], raw: Dict[str, Any], where: str, report) -> Dict[str, Any]:
    """config.json's values over the defaults, the way the site always read
    them: a block (``fsi``) merges key by key, a free-form dict
    (``fsi.weights``) is updated rather than replaced, anything else replaces.
    Keys starting with ``_`` are comments (``_readme``)."""
    out = dict(base)
    for key, value in raw.items():
        if key.startswith("_"):
            continue
        info = model.model_fields.get(key)
        if info is None:
            _note(report, "unknown", f"{where}{key}")
            logger.warning("Ignoring unknown config key %r", f"{where}{key}")
            continue
        annotation = info.annotation
        if isinstance(annotation, type) and issubclass(annotation, BaseModel):
            if isinstance(value, dict):
                out[key] = _overlay(annotation, base[key], value, f"{where}{key}.", report)
            else:
                _note(report, "problems", f"{where}{key}: must be an object -- default kept")
            continue
        if isinstance(base.get(key), dict) and isinstance(value, dict):
            out[key] = {**base[key], **value}
        else:
            out[key] = value
    return out


def _reset(data: Dict[str, Any], defaults: Dict[str, Any], loc: Tuple[Any, ...]) -> bool:
    """Put the default back at ``loc`` (a pydantic error location)."""
    target, default = data, defaults
    for part in loc[:-1]:
        if not isinstance(target, dict) or part not in target:
            return False
        target = target[part]
        default = default.get(part) if isinstance(default, dict) else None
    last = loc[-1]
    if not isinstance(target, dict) or last not in target:
        return False
    if isinstance(default, dict) and last in default:
        target[last] = default[last]
    else:
        del target[last]
    return True


def build(raw: Dict[str, Any], report: Optional[Dict[str, Any]] = None) -> Settings:
    """Settings from a parsed config.json. Never raises: every value that does
    not fit its type is reported and left at its default."""
    defaults = Settings().model_dump()
    data = _overlay(Settings, defaults, migrate(raw, report), "", report)
    for _attempt in range(50):
        try:
            return Settings.model_validate(data)
        except ValidationError as exc:
            reset_any = False
            for error in exc.errors():
                loc = tuple(error["loc"])
                # A bad entry inside a list or dict points below the field;
                # the whole field goes back to its default.
                field_loc = loc
                while len(field_loc) > 1 and not _reset(data, defaults, field_loc):
                    field_loc = field_loc[:-1]
                if len(field_loc) == 1:
                    _reset(data, defaults, field_loc)
                where = ".".join(str(part) for part in loc)
                message = f"{where}: {error['msg']} -- default kept"
                _note(report, "problems", message)
                logger.error("config.json %s", message)
                reset_any = True
            if not reset_any:
                break
    return Settings()


def load_settings(
    path: str | os.PathLike[str] | None = None, report: Optional[Dict[str, Any]] = None
) -> Settings:
    source = config_path(path)
    if report is not None:
        report["path"] = str(source)
    raw: Dict[str, Any] = {}
    if source.exists():
        try:
            raw = json.loads(source.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("the top level must be an object")
            logger.info("Loaded config from %s", source)
        except (OSError, ValueError) as exc:
            logger.error("Could not read config %s: %s -- using defaults", source, exc)
            _note(report, "problems", f"{source}: {exc} -- defaults used")
            raw = {}
    else:
        logger.warning("Config %s not found -- using built-in defaults", source)
        _note(report, "warnings", f"{source} not found -- defaults used")
    settings = build(raw, report)

    # Environment overrides (handy for docker-compose).
    if station := os.environ.get("EFW_STATION_ID"):
        settings.dwd.station_id = station
    if cells := os.environ.get("EFW_WARNCELLS"):
        settings.dwd.warncells = [c.strip() for c in cells.split(",") if c.strip()]
    if name := os.environ.get("EFW_LOCATION_NAME"):
        settings.location.name = name
    if event := os.environ.get("EFW_EVENT_NAME"):
        settings.event.name = event
    if hours := os.environ.get("EFW_FORECAST_HOURS"):
        settings.forecast_hours = int(hours)
    if limit := os.environ.get("EFW_RATE_LIMIT"):
        settings.api.rate_limit_per_minute = int(limit)
    if daily := os.environ.get("EFW_DAILY_LIMIT"):
        settings.api.daily_limit = int(daily)
    if token_daily := os.environ.get("EFW_TOKEN_DAILY_LIMIT"):
        settings.api.token_daily_limit = int(token_daily)
    if site_limit := os.environ.get("EFW_SITE_RATE_LIMIT"):
        settings.api.site_rate_limit_per_minute = int(site_limit)
    if events_file := os.environ.get("EFW_EVENTS"):
        settings.events.file = events_file
    if public_url := os.environ.get("EFW_PUBLIC_URL"):
        settings.site.public_url = public_url
    if token := os.environ.get("EFW_MEASUREMENT_TOKEN"):
        settings.measurements.token = token
    if busy := os.environ.get("EFW_BUSY_AT"):
        settings.capacity.busy_at = int(busy)
    if crowded := os.environ.get("EFW_CROWDED_AT"):
        settings.capacity.crowded_at = int(crowded)
    if family := os.environ.get("EFW_IP_FAMILY"):
        settings.network.ip_family = family
    if bind := os.environ.get("EFW_BIND_HOST"):
        settings.network.bind_host = bind
    if key := os.environ.get("EFW_OPENMETEO_API_KEY"):
        settings.providers.setdefault("openmeteo", {})["api_key"] = key

    # Crowded below busy is a transposition, not an opinion: taken literally the
    # milder notice could never appear, since the louder one wins first.
    if settings.capacity.crowded_at < settings.capacity.busy_at:
        logger.warning(
            "capacity.crowded_at (%d) is below busy_at (%d); reading them the other "
            "way round",
            settings.capacity.crowded_at,
            settings.capacity.busy_at,
        )
        settings.capacity.busy_at, settings.capacity.crowded_at = (
            settings.capacity.crowded_at,
            settings.capacity.busy_at,
        )

    return settings


settings = load_settings()
