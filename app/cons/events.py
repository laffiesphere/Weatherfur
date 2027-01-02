"""Partner conventions and events, and the weather for each.

The overview at ``/`` lists them from ``events.json``, in two grades:

* **conventions** -- several days long, the partners the site is built around,
  listed first and given room for an introduction of their own;
* **events** -- dances, furwalks and meets, usually a single day or evening.

Each one gets its own forecast page at ``/e/<slug>``, scored for the visitor's
suit profile, and a link to its own website.

A forecast opens ``events.access_days`` (14) days before an event starts. DWD's
MOSMIX reaches about ten days; the days beyond it, and every day of an event
whose forecast has not opened yet, get the long-range outlook instead
(``app/longrange``: past years at the place, tilted by ECMWF's extended range
and seasonal outlooks, with the weather regimes and the NAO).

A **sample** with ``preview`` on (the default for a sample) does not wait: while
its own forecast is closed, its page and the front page show the coming days at
its venue, as if it started today (``Event.stand_in``). The real dates stay in
its header, and the page says it is a preview.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from app import content, geo, longrange
from app.cons import look, profiles
from app.weather import allergy, fsi, outages, service, verdict
from app.config import resolve_file, settings
from app.dwd import stations
from app.models import OBSERVED_SOURCES as MEASURED_SOURCES
from app.cons.places import Place
from app.cons.profiles import SuitProfile
from app.providers import sources as provider_sources
from app.providers import spread
from app.providers.chain import default_sources
from app.providers.catalogue import CatalogueError as ModelError

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]

TIERS = ("convention", "event")
KINDS = ("convention", "dance", "furwalk", "meet", "party", "other")
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}$")

#: The hours of a day anyone is realistically outside, as everywhere else on
#: the site (see service._daily_summary).
DAY_FROM, DAY_TO = 7, 23

HOUR = timedelta(hours=1)


@dataclass(frozen=True)
class Link:
    label: str
    url: str


@dataclass(frozen=True)
class Partner:
    """The introduction an event gets on the overview: who they are, in their
    own words. Not advertising -- nobody pays for a place here."""

    #: The organisation behind the event, e.g. "Eurofurence" for EF31 and EF32
    #: alike: the "trusted by" strip shows each partner once, by this name.
    name: str = ""
    tagline: str = ""
    blurb: str = ""
    logo: str = ""
    #: Whether this partner may appear in the spotlight at the top of the
    #: overview. Conventions only, unless the operator says otherwise.
    spotlight: bool = False
    #: Shown under "Trusted by" on the front page. The admin asks with a tick
    #: (2026-11-29); entries from before the tick stay shown.
    showcase: bool = True


@dataclass(frozen=True)
class Event:
    slug: str
    name: str
    short_name: str
    tier: str
    kind: str
    start: datetime  # aware, UTC
    end: datetime  # aware, UTC, exclusive
    timezone: str
    #: True when only dates were given: the event is "all of those days".
    all_day: bool
    location_name: str
    city: str
    country: str
    latitude: float
    longitude: float
    station_id: str = ""
    station_name: str = ""
    warncells: Tuple[str, ...] = ()
    #: Warning area codes outside Germany (app/worldwarn): events.json
    #: "warnings": {"codes": [...]}.
    warn_codes: Tuple[str, ...] = ()
    website: str = ""
    partner: Partner = field(default_factory=Partner)
    links: Tuple[Link, ...] = ()
    #: Days either side of a convention for getting there and home again.
    travel_days: int = 0
    #: An entry that only shows how the site looks: marked as such, and never
    #: listed as a partner in "trusted by".
    sample: bool = False
    #: Until its own forecast opens, stand in the coming days at the venue
    #: for it (see ``stand_in``). On for samples unless events.json says no.
    preview: bool = False
    #: The configured venue's own sensors report from this event's venue.
    measurements: bool = False
    #: Dates not announced yet: shown as "to be confirmed".
    tbc: bool = False
    #: Roughly how many people come. Decides which convention is "the biggest"
    #: on the front page. Optional; without it an event counts as small.
    attendance: int = 0
    #: Which models its forecast comes from; None is config.json's default.
    sources: Optional[Any] = None
    #: Why the event's own ``sources`` were not used, if they were not.
    sources_error: str = ""
    #: A wide photo for the top of its page (uploaded in the admin), who took
    #: it, and where its centre of interest sits (0 top to 100 bottom).
    cover_image: str = ""
    cover_credit: str = ""
    cover_focus: int = 50
    #: Where "Right now" is measured: ("dwd" | "noaa" | "own", id). Empty:
    #: automatic, see app/weather/observing.py.
    observed: Tuple[str, ...] = ()
    #: How its info kiosk looks and writes things down, set in the admin:
    #: "view" simple, "units" C|F, "wind" kmh|mph|kn, "clock" 24|12. A key left out is the viewer's own
    #: setting; ?units=&wind=&clock= in the kiosk's address still win.
    kiosk: Tuple[Tuple[str, str], ...] = ()
    #: Its page's and kiosk's own colours: "style", "accent", "ground"
    #: (app/cons/look.py). Empty: the site's.
    look: Tuple[Tuple[str, str], ...] = ()
    #: Listed by the hub from another instance (app/hub/federation.py): that
    #: instance's id, its name, and the event's page there. Its /e/<slug>
    #: here leads to that page. Empty for the instance's own events.
    remote: str = ""
    remote_name: str = ""
    remote_url: str = ""
    #: When the hub last read that instance, and whether that is long ago.
    remote_checked: str = ""
    remote_stale: bool = False

    # ------------------------------------------------------------ time

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def one_sitting(self) -> bool:
        """A dance from 20:00 to 02:00 is one evening, not two days."""
        return not self.all_day and self.end - self.start <= timedelta(hours=24)

    @property
    def wordmark(self) -> str:
        """What follows "Weather" in the top bar: WeatherMFF, WeatherNFC. The
        short name without its year; "" when it is no single short word, and
        the bar says Weatherfur."""
        word = re.sub(r"\s*(?:19|20)\d\d$", "", self.short_name).strip()
        return word if len(word) <= 12 and not re.search(r"\s", word) else ""

    def local_dates(self) -> List[date]:
        """The event's own days, in its timezone.

        A last night that runs on past midnight (Friday 18:00 to Sunday
        02:00) does not make Sunday a day of its own: two hours before
        anyone is up belong to Saturday night (see ``core_hours``)."""
        first = self.start.astimezone(self.tz).date()
        if self.one_sitting:
            return [first]
        last = (self.end - timedelta(microseconds=1)).astimezone(self.tz).date()
        if not self.all_day and last > first and self._ends_in_small_hours():
            last -= timedelta(days=1)
        return [first + timedelta(days=n) for n in range((last - first).days + 1)]

    def _ends_in_small_hours(self) -> bool:
        """Ends after midnight but before the day begins (DAY_FROM)."""
        local = self.end.astimezone(self.tz)
        midnight = datetime.combine(local.date(), time(0), tzinfo=self.tz)
        return midnight < local <= midnight + timedelta(hours=DAY_FROM)

    def days(self) -> List[Dict[str, Any]]:
        """Every day the page covers, with its role: arrival, the event days
        numbered from one, and departure."""
        own = self.local_dates()
        out: List[Dict[str, Any]] = []
        for n in range(self.travel_days, 0, -1):
            out.append({"date": own[0] - timedelta(days=n), "role": "arrival", "number": None})
        for n, day in enumerate(own, start=1):
            out.append({"date": day, "role": "day", "number": n})
        for n in range(1, self.travel_days + 1):
            out.append({"date": own[-1] + timedelta(days=n), "role": "departure", "number": None})
        return out

    def opens_at(self) -> datetime:
        """When its forecast opens: ``access_days`` before its first own day.

        Counted from the event, not from the arrival day before it: "two
        weeks ahead" means two weeks before the con starts."""
        first = self.local_dates()[0]
        midnight = datetime.combine(first, time(0), tzinfo=self.tz)
        return (midnight - timedelta(days=settings.events.access_days)).astimezone(timezone.utc)

    def phase(self, now: Optional[datetime] = None) -> str:
        """locked, open, live or past -- what the calendar alone says."""
        now = now or datetime.now(timezone.utc)
        if now >= self.end:
            return "past"
        if now >= self.start:
            return "live"
        if now < self.opens_at():
            return "locked"
        return "open"

    def stand_in(self, now: Optional[datetime] = None) -> Optional["Event"]:
        """For a preview whose forecast is still closed: the same event moved
        so that its first own day is today at the venue, which puts it under
        way now. None for everything else.

        Moved in local time, so a con from 10:00 still starts at 10:00 across
        a clock change."""
        now = now or datetime.now(timezone.utc)
        if not self.preview or self.phase(now) != "locked":
            return None
        tz = self.tz
        shift = now.astimezone(tz).date() - self.local_dates()[0]

        def move(at: datetime) -> datetime:
            local = at.astimezone(tz).replace(tzinfo=None) + shift
            return local.replace(tzinfo=tz).astimezone(timezone.utc)

        return replace(self, start=move(self.start), end=move(self.end))

    def preview_dict(self) -> Dict[str, Any]:
        """The window a stand-in covers, for the pages to say so."""
        tz = self.tz
        return {
            "start": self.start.astimezone(tz).isoformat(),
            "end": self.end.astimezone(tz).isoformat(),
            "dates": [d.isoformat() for d in self.local_dates()],
        }

    def core_hours(self, day: date) -> Tuple[datetime, datetime]:
        """The hours of ``day`` that count for its score: the daytime, cut to
        the event's own times on a day it starts or ends part-way through."""
        tz = self.tz
        own = day in self.local_dates()
        if own and self.one_sitting:
            return self.start, self.end
        lo = datetime.combine(day, time(DAY_FROM), tzinfo=tz).astimezone(timezone.utc)
        hi = datetime.combine(day, time(0), tzinfo=tz) + timedelta(hours=DAY_TO)
        hi = hi.astimezone(timezone.utc)
        # Arrival and departure lie outside the event's times: cutting them to
        # those left nothing, and the day showed the whole event's weather
        # (Silvestertreffen, 2026-12-23).
        if own and not self.all_day:
            # The last night runs on to the end, past midnight if it does:
            # those hours are the event's, not the next morning's.
            if day == self.local_dates()[-1] and self.end > hi:
                hi = self.end
            lo, hi = max(lo, self.start), min(hi, self.end)
            if hi <= lo:  # an evening event: its own hours, whatever they are
                lo, hi = self.start, self.end
        return lo, hi

    # ------------------------------------------------------------ place

    def chain(self):
        """The forecast chain this event uses: its own, or the default."""
        return self.sources or default_sources(self.latitude, self.longitude, self.country)

    def place(self) -> Place:
        station_id, station_name = self.station_id, self.station_name
        if not station_id:
            station, _km = stations.nearest(self.latitude, self.longitude)
            if station is not None:
                station_id = station.id
                station_name = station_name or station.name.title()
            elif all(link.model == "mosmix" for link in self.chain().forecast):
                raise LookupError(
                    f"No DWD forecast station within {stations.MAX_DISTANCE_KM:.0f} km of {self.slug}"
                )
            # Without a station a model-only chain still forecasts; there is
            # just no measured "now" to show beside it.
        return Place(
            name=self.city or self.location_name,
            latitude=self.latitude,
            longitude=self.longitude,
            timezone=self.timezone,
            station_id=station_id,
            station_name=station_name,
            warncells=self.warncells,
            is_venue=self.measurements and station_id == settings.dwd.station_id,
            sources=self.chain(),
            observed=self.observed,
            country=self.country.upper(),
            warn_codes=self.warn_codes,
        )

    # ------------------------------------------------------------ out

    def to_dict(self, now: Optional[datetime] = None) -> Dict[str, Any]:
        tz = self.tz
        return {
            "slug": self.slug,
            "name": self.name,
            "short_name": self.short_name,
            "wordmark": self.wordmark,
            "tier": self.tier,
            "kind": self.kind,
            "start": self.start.astimezone(tz).isoformat(),
            "end": self.end.astimezone(tz).isoformat(),
            "all_day": self.all_day,
            "dates": [d.isoformat() for d in self.local_dates()],
            "timezone": self.timezone,
            "location": {
                "name": self.location_name,
                "city": self.city,
                "country": self.country,
                "latitude": self.latitude,
                "longitude": self.longitude,
            },
            "website": self.website,
            "partner": {
                "name": self.partner.name or self.short_name,
                "tagline": self.partner.tagline,
                "blurb": self.partner.blurb,
                "logo": self.partner.logo or "/partners/placeholder.svg",
                "spotlight": self.partner.spotlight,
            },
            "links": [{"label": link.label, "url": link.url} for link in self.links],
            "cover": (
                {"image": self.cover_image, "credit": self.cover_credit, "focus": self.cover_focus}
                if self.cover_image
                else None
            ),
            "travel_days": self.travel_days,
            "sample": self.sample,
            # Filled in by outlook() and page_summary() while a stand-in is
            # on show: the dates its forecast is really for.
            "preview": None,
            "tbc": self.tbc,
            "attendance": self.attendance,
            "phase": self.phase(now),
            "opens_at": self.opens_at().astimezone(tz).isoformat(),
            "access_days": settings.events.access_days,
            "page": f"/e/{self.slug}",
            "kiosk": dict(self.kiosk),
            "remote": (
                {
                    "instance": self.remote_name,
                    "url": self.remote_url,
                    "checked": self.remote_checked,
                    "stale": self.remote_stale,
                }
                if self.remote
                else None
            ),
        }


# ---------------------------------------------------------------- loading


class CatalogueError(ValueError):
    pass


#: "+2" or "+2T20:00": days from today at the venue. For test entries that
#: should always have a forecast; see catalogue() for when "today" moves on.
RELATIVE = re.compile(r"^\+(\d{1,3})(?:T(\d{2}:\d{2}))?$")


def _moment(text: str, tz: ZoneInfo, *, end: bool) -> Tuple[datetime, bool]:
    """A date (the whole day) or a local date-time, as an aware UTC instant.
    ``+N`` and ``+NTHH:MM`` count days from today in the event's timezone."""
    text = str(text).strip()
    relative = RELATIVE.match(text)
    if relative:
        day = datetime.now(tz).date() + timedelta(days=int(relative.group(1)))
        text = day.isoformat() + (f"T{relative.group(2)}" if relative.group(2) else "")
    if len(text) == 10:
        day = date.fromisoformat(text)
        moment = datetime.combine(day, time(0), tzinfo=tz)
        if end:
            moment += timedelta(days=1)
        return moment.astimezone(timezone.utc), True
    moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=tz)
    return moment.astimezone(timezone.utc), False


def _safe_url(url: str) -> str:
    """Links are written into pages: only plain web addresses get through."""
    url = (url or "").strip()
    return url if url.startswith(("https://", "http://")) else ""


def _safe_image(url: str) -> str:
    """A picture: this site's own path (an upload, /partners/...) or https."""
    url = str(url or "").strip()
    if url.startswith("/") and not url.startswith("//") and '"' not in url and "<" not in url:
        return url
    return url if url.startswith("https://") else ""


OBSERVED_SOURCES = ("dwd", "noaa", "own")


def _observed(raw: Any, slug: str) -> Tuple[str, ...]:
    if not raw:
        return ()
    if not isinstance(raw, dict):
        raise CatalogueError(f"{slug}: observed must be {{\"source\": ..., \"id\": ...}}")
    source = str(raw.get("source") or "").strip().lower()
    ident = str(raw.get("id") or "").strip()
    if source not in OBSERVED_SOURCES or not ident:
        raise CatalogueError(f"{slug}: observed.source is one of {', '.join(OBSERVED_SOURCES)}, with an id")
    return (source, ident)


def _parse_event(raw: Dict[str, Any]) -> Event:
    slug = str(raw.get("slug", "")).strip().lower()
    if not SLUG.match(slug):
        raise CatalogueError(f"bad slug {slug!r}: lower-case letters, digits and dashes")
    kind = raw.get("kind") or "other"
    if kind not in KINDS:
        raise CatalogueError(f"{slug}: kind must be one of {', '.join(KINDS)}")
    tier = raw.get("tier") or ("convention" if kind == "convention" else "event")
    if tier not in TIERS:
        raise CatalogueError(f"{slug}: tier must be convention or event")

    tz_name = raw.get("timezone") or settings.location.timezone
    try:
        tz = ZoneInfo(tz_name)
    except Exception as exc:  # noqa: BLE001 - ZoneInfoNotFoundError and friends
        raise CatalogueError(f"{slug}: unknown timezone {tz_name!r}") from exc

    try:
        start, start_all_day = _moment(raw["start"], tz, end=False)
        end, end_all_day = _moment(raw.get("end") or raw["start"], tz, end=True)
    except (KeyError, ValueError) as exc:
        raise CatalogueError(f"{slug}: start/end must be ISO dates or date-times") from exc
    if end <= start:
        raise CatalogueError(f"{slug}: end is not after start")

    location = raw.get("location") or {}
    try:
        latitude = float(location["latitude"])
        longitude = float(location["longitude"])
    except (KeyError, TypeError, ValueError) as exc:
        raise CatalogueError(f"{slug}: location needs latitude and longitude") from exc

    dwd = raw.get("dwd") or {}
    partner = raw.get("partner") or {}
    cover = raw.get("cover") or {}
    if not isinstance(cover, dict):
        cover = {"image": cover}
    travel_default = 1 if tier == "convention" else 0

    # A typo in the chain falls back to the default chain rather than taking
    # the event off the overview: the weather is what the page is for.
    chain, chain_error = None, ""
    if raw.get("sources") is not None:
        try:
            chain = provider_sources.parse(raw["sources"], f"{slug}.sources")
        except ModelError as exc:
            chain_error = str(exc)
            logger.error("events.json: %s -- using the default chain", exc)
    return Event(
        slug=slug,
        name=str(raw.get("name") or slug),
        short_name=str(raw.get("short_name") or raw.get("name") or slug),
        tier=tier,
        kind=kind,
        start=start,
        end=end,
        timezone=tz_name,
        all_day=start_all_day and end_all_day,
        location_name=str(location.get("name") or ""),
        city=str(location.get("city") or ""),
        # Where nobody typed one in, the map's (app/geo): the weather law and
        # the official warnings hang on it (app/worldwarn/policy.py).
        country=str(location.get("country") or "") or geo.country_at(latitude, longitude),
        latitude=latitude,
        longitude=longitude,
        station_id=str(dwd.get("station_id") or ""),
        station_name=str(dwd.get("station_name") or ""),
        warncells=tuple(str(c) for c in dwd.get("warncells") or ()),
        warn_codes=tuple(
            str(c).strip()[:40] for c in ((raw.get("warnings") or {}).get("codes") or ())[:20] if str(c).strip()
        ) if isinstance(raw.get("warnings"), dict) else (),
        website=_safe_url(raw.get("website", "")),
        partner=Partner(
            name=str(partner.get("name") or ""),
            tagline=str(partner.get("tagline") or ""),
            blurb=str(partner.get("blurb") or ""),
            logo=_safe_image(partner.get("logo") or ""),
            spotlight=bool(partner.get("spotlight", tier == "convention")),
            showcase=bool(partner.get("showcase", True)),
        ),
        links=tuple(
            Link(str(link.get("label") or ""), _safe_url(link.get("url", "")))
            for link in raw.get("links") or ()
            if _safe_url(link.get("url", ""))
        ),
        travel_days=max(0, min(3, int(raw.get("travel_days", travel_default)))),
        sample=bool(raw.get("sample", False)),
        preview=bool(raw.get("preview", bool(raw.get("sample", False)))),
        measurements=bool(raw.get("measurements", False)),
        tbc=bool(raw.get("tbc", False)),
        attendance=max(0, int(raw.get("attendance") or 0)),
        sources=chain,
        sources_error=chain_error,
        cover_image=_safe_image(cover.get("image") or ""),
        cover_credit=str(cover.get("credit") or "")[:160],
        cover_focus=max(0, min(100, int(cover.get("focus", 50) or 0))),
        observed=_observed(raw.get("observed"), slug),
        kiosk=_kiosk(raw.get("kiosk")),
        look=look.parse(raw.get("look")),
    )


KIOSK_CHOICES = {"units": ("C", "F"), "wind": ("kmh", "mph", "kn"), "clock": ("24", "12"), "view": ("simple",)}


def _kiosk(raw: Any) -> Tuple[Tuple[str, str], ...]:
    """The kiosk's arrangement and units; anything unknown is dropped, never fatal."""
    if not isinstance(raw, dict):
        return ()
    out = []
    for key, allowed in KIOSK_CHOICES.items():
        value = str(raw.get(key) or "")
        value = value.upper() if key == "units" else value.lower()
        if value in allowed:
            out.append((key, value))
    for turn, columns in (("landscape", 2), ("portrait", 1)):
        value = kiosk_layout(raw.get(turn), columns)
        if value:
            out.append((turn, value))
    return tuple(out)


#: The blocks of an info kiosk -> the tile that draws them; a board shows each
#: tile once. The same list as static/kiosk-layout.js (docs/adr/0002).
KIOSK_BLOCKS = {
    "score": "score", "now": "now", "facts": "now", "warnings": "warnings",
    "hours": "hours", "chart": "hours", "parts": "days", "days": "days",
}


def kiosk_layout(raw: Any, columns: int) -> str:
    """A kiosk's arrangement, "score,now,warnings|hours,parts", cleaned: unknown
    and doubled blocks go. Empty when nothing but the warnings is left."""
    seen = set()
    out: List[List[str]] = []
    for part in (raw if isinstance(raw, str) else "").lower().split("|")[:2]:
        column = []
        for name in (name.strip() for name in part.split(",")):
            tile = KIOSK_BLOCKS.get(name)
            if tile and tile not in seen:
                seen.add(tile)
                column.append(name)
        if column:
            out.append(column)
    if not seen - {"warnings"}:
        return ""
    if columns == 1:
        out = [[name for column in out for name in column]]
    return "|".join(",".join(column) for column in out)


def parse_catalogue(data: Dict[str, Any]) -> List[Event]:
    """Every valid entry. A broken one is logged and left out, never fatal:
    one typo must not take the whole overview down."""
    events: List[Event] = []
    seen = set()
    for raw in data.get("events") or []:
        try:
            event = _parse_event(raw)
        except CatalogueError as exc:
            logger.error("events.json: %s -- entry skipped", exc)
            continue
        if event.slug in seen:
            logger.error("events.json: slug %r twice -- second one skipped", event.slug)
            continue
        seen.add(event.slug)
        events.append(event)
    return events


_lock = threading.Lock()
_loaded: Dict[str, Any] = {"mtime": None, "path": None, "hour": None, "events": []}


def _path() -> Path:
    """events.json: from the data directory if it is there, else the bundled one."""
    return resolve_file(settings.events.file)


def adopt(source: Optional[Path] = None) -> bool:
    """Move the events into the database (app/content.py), once: from
    events.json as the site reads it now. True if it happened now."""
    if content.events_owned():
        return False
    path = source or _path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        data = {"events": []}
    if not isinstance(data, dict) or not isinstance(data.get("events"), list):
        raise CatalogueError(f"{path} has no events list")
    content.import_events(data, str(path))
    clear_cache()
    return True


def raw_entries() -> List[Dict[str, Any]]:
    """The entries as written, from wherever the site reads them now."""
    if content.events_owned():
        return content.event_entries()
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return [e for e in data.get("events") or [] if isinstance(e, dict)]


def catalogue() -> List[Event]:
    """The instance's own events, and on a hub (``hub.enabled``) the ones it
    lists from other instances after them. An own event's slug always wins
    over a listed one (app/hub/federation.py)."""
    own = local_catalogue()
    if not settings.hub.enabled:
        return own
    from app.hub import federation  # noqa: PLC0415 - federation builds on this module

    return own + federation.remote_events({event.slug for event in own})


def local_catalogue() -> List[Event]:
    """The events, re-read whenever they change, and every hour: dates
    counted from today ("+1") have to move on with the calendar. From the
    database once the events live there; until then from events.json."""
    hour = datetime.now(timezone.utc).strftime("%Y%m%d%H")
    if content.events_owned():
        try:
            key: Tuple[Any, ...] = ("db", str(content.path()), content.events_revision())
        except content.ContentError as exc:
            logger.error("%s", exc)
            return []
        with _lock:
            if _loaded["path"] != key or _loaded["hour"] != hour:
                _loaded["events"] = parse_catalogue({"events": content.event_entries()})
                _loaded["mtime"], _loaded["path"], _loaded["hour"] = None, key, hour
            return list(_loaded["events"])
    path = _path()
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return []
    with _lock:
        if _loaded["mtime"] != mtime or _loaded["path"] != path or _loaded["hour"] != hour:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                _loaded["events"] = parse_catalogue(data)
            except (OSError, json.JSONDecodeError) as exc:
                logger.error("Could not read %s: %s", path, exc)
                _loaded["events"] = []
            _loaded["mtime"], _loaded["path"], _loaded["hour"] = mtime, path, hour
        return list(_loaded["events"])


def get(slug: str) -> Optional[Event]:
    slug = (slug or "").lower()
    return next((event for event in catalogue() if event.slug == slug), None)


def site_info() -> Dict[str, Any]:
    """The instance's name and its home event (``site.home_event``): a con's
    own instance has one, and the working pages link to it beside the front
    page."""
    home = get(settings.site.home_event) if settings.site.home_event else None
    return {
        "name": settings.site.name,
        "public_url": settings.site.public_url.rstrip("/"),
        "home_event": (
            {"slug": home.slug, "name": home.name, "short_name": home.short_name, "page": f"/e/{home.slug}"}
            if home
            else None
        ),
    }


def listed(now: Optional[datetime] = None) -> List[Event]:
    """What the overview shows: nothing that is over, conventions first, then
    by date."""
    now = now or datetime.now(timezone.utc)
    upcoming = [event for event in catalogue() if event.end > now]
    return sorted(upcoming, key=lambda e: (TIERS.index(e.tier), e.start, e.name))


# ---------------------------------------------------------------- weather


def _band(score: float, lang: str, profile: SuitProfile) -> Dict[str, Any]:
    for band in fsi.band_scale(lang, profile):
        if score >= band["min"]:
            return band
    return fsi.band_scale(lang, profile)[-1]


def _stats(entries: List[Dict[str, Any]], lang: str, profile: SuitProfile) -> Optional[Dict[str, Any]]:
    scored = [e for e in entries if isinstance(e.get("score"), (int, float))]
    if not scored:
        return None
    scores = [e["score"] for e in scored]
    average = round(sum(scores) / len(scores), 1)
    band = _band(average, lang, profile)
    temps = [e["temperature"] for e in scored if e.get("temperature") is not None]
    rain = [e["precipitation_prob"] for e in scored if e.get("precipitation_prob") is not None]
    gusts = [e["wind_gust_kmh"] for e in scored if e.get("wind_gust_kmh") is not None]
    clouds = [e["cloud_cover"] for e in scored if e.get("cloud_cover") is not None]
    best = max(scored, key=lambda e: e["score"])
    return {
        "score": average,
        "score_min": min(scores),
        "score_max": max(scores),
        "best_at": best.get("time_local") or best["time"],
        "band_key": band["key"],
        "label": band["label"],
        "color": band["color"],
        "advice": band["advice"],
        "temp_max": max(temps) if temps else None,
        "temp_min": min(temps) if temps else None,
        "precipitation_prob": max(rain) if rain else None,
        # For "what to bring": the strongest gust and how cloudy it is.
        "gust_max": max(gusts) if gusts else None,
        "cloud_mean": round(sum(clouds) / len(clouds)) if clouds else None,
        "hours": len(scored),
    }


def day_outlook(
    event: Event,
    series: List[Dict[str, Any]],
    lang: str,
    profile: SuitProfile,
    now: Optional[datetime] = None,
    verdicts: bool = True,
) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """Every day of the event scored over its own core hours, and the event as
    a whole over the event days (travel days are context, not the event).

    Each summary also says it in words (``verdict``, app/weather/verdict.py) unless
    ``verdicts`` is off: the front page's suit comparison only needs numbers."""
    now = now or service.hour_now()
    seed = verdict.seed_of(event.latitude, event.longitude)
    by_hour = {datetime.fromisoformat(e["time"]).astimezone(timezone.utc): e for e in series}
    days, event_hours = [], []
    for day in event.days():
        lo, hi = event.core_hours(day["date"])
        # From the hour the day starts in, as the forecast is on the hour: from
        # 11:30, or 08:00 in India (02:30 UTC), it met none (2026-12-27).
        hours, expected = [], 0
        at = lo.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
        while at < hi:
            if at in by_hour:
                hours.append(by_hour[at])
            expected += 1
            at += HOUR
        # Advice looks ahead: a day already under way is judged on what is left
        # of it, unless nothing is.
        ahead = [h for h in hours if datetime.fromisoformat(h["time"]) >= now] or hours
        stats = _stats(ahead, lang, profile)
        if stats and verdicts:
            stats["verdict"] = verdict.for_hours(ahead, lang, profile, event.tz, seed, "day")
            stats["advice"] = verdict.advice_of(stats["verdict"], stats["advice"], event.country)
        entry = {
            "date": day["date"].isoformat(),
            "role": day["role"],
            "number": day["number"],
            "from": lo.astimezone(event.tz).isoformat(),
            "to": hi.astimezone(event.tz).isoformat(),
            "covered": len(hours),
            "expected": expected,
            # forecast: DWD reaches the day. past: it is over, and the forecast
            # no longer holds it. longrange: inside the access window but beyond
            # MOSMIX -- the outlook that comes later.
            "source": "forecast" if hours else ("past" if hi <= now else "longrange"),
            "summary": stats,
            "icon": _day_icon(hours),
        }
        days.append(entry)
        if day["role"] == "day":
            event_hours.extend(ahead)
    overall = _stats(event_hours, lang, profile)
    if overall and verdicts:
        overall["verdict"] = verdict.for_hours(event_hours, lang, profile, event.tz, seed, "event")
        overall["advice"] = verdict.advice_of(overall["verdict"], overall["advice"], event.country)
    return days, overall


def _day_icon(hours: List[Dict[str, Any]]) -> Optional[str]:
    """The weather icon of the middle of the day, or of whatever there is."""
    icons = [h.get("icon") for h in hours if h.get("icon")]
    if not icons:
        return None
    return icons[len(icons) // 2]


# ------------------------------------------- when the hourly forecast opens

#: How far ahead the forecast reached the last time one was read, in hours:
#: the guess for an event whose forecast is not read yet (2026-11-28).
_reach: Dict[str, Optional[float]] = {"hours": None}


def _forecast_reach(series: List[Dict[str, Any]]) -> Optional[datetime]:
    """The end of the last hour the forecast scores."""
    times = [datetime.fromisoformat(e["time"]) for e in series if e.get("score") is not None]
    return max(times) + HOUR if times else None


def _hourly_at(days: List[Dict[str, Any]], series: List[Dict[str, Any]], now: datetime) -> Optional[str]:
    """When the hourly forecast should reach the event's first own day, for
    the countdown on the front page and the event page (2026-11-28). None
    once it does. Each run reaches about as far past its time as the last
    one, so the gap still to go is the time still to wait."""
    own = [d for d in days if d.get("role") == "day"]
    if not own or any(d["source"] == "forecast" for d in own):
        return None
    pending = [d for d in own if d["source"] == "longrange" and d.get("from")]
    reach = _forecast_reach(series)
    if not pending or reach is None:
        return None
    _reach["hours"] = (reach - now).total_seconds() / 3600
    target = datetime.fromisoformat(pending[0]["from"])
    return max(now, now + (target - reach)).astimezone(timezone.utc).isoformat()


def _locked_hourly_at(event: Event, now: datetime) -> Optional[str]:
    """The same for an event whose forecast is not open: the later of its
    opening and the day the forecast's usual reach gets to its first own day."""
    from app.dwd import mosmix  # noqa: PLC0415

    own = [d for d in event.days() if d["role"] == "day"]
    if not own:
        return None
    first, _end = event.core_hours(own[0]["date"])
    span = timedelta(hours=_reach["hours"] or mosmix.FULL_HORIZON_HOURS)
    return max(event.opens_at(), first - span, now).astimezone(timezone.utc).isoformat()


def _mark_restricted(info: Dict[str, Any], event: Event) -> None:
    """A locked event in a country whose law keeps forecasts to its own
    service: its forecast never opens here, so the page must not count down
    to it (app/worldwarn/policy.py)."""
    from app.worldwarn import policy  # noqa: PLC0415

    country = event.country.upper()
    if not policy.allows(country, "forecast"):
        info["status"] = "restricted"
        info["forecast_policy"] = policy.mode_of(country)


def outlook(event: Event, lang: str, profile: SuitProfile, now: Optional[datetime] = None) -> Dict[str, Any]:
    """The event as the overview lists it: its facts, and once its forecast is
    open, the index for each of its days."""
    now = now or datetime.now(timezone.utc)
    info = event.to_dict(now)
    # A preview forecasts its stand-in; the facts above stay the real ones.
    stand = event.stand_in(now)
    subject = stand or event
    phase = subject.phase(now)
    info.update({"status": phase, "days": [], "summary": None, "station": None, "issued_at": None})
    info["hourly_at"] = _locked_hourly_at(event, now) if (phase == "locked" or stand) else None
    if stand:
        info["preview"] = stand.preview_dict()
    if phase == "locked":
        # Too far ahead for the forecast: the long-range outlook, if any.
        info["long_range"] = longrange.status(subject, longrange.page_days(subject), profile, lang)
        _mark_restricted(info, event)
    if phase in ("locked", "past"):
        return info

    try:
        place = event.place()
        raw = service.place_forecast(place)
    except Exception as exc:  # noqa: BLE001 - one event's DWD trouble, not the list's
        logger.log(outages.level(exc), "Forecast for %s unavailable: %s", event.slug, exc)
        info["status"] = "unavailable"
        return info

    series = service.scored_series(raw.get("points") or [], lang, profile, place.tz, where=(place.latitude, place.longitude))
    days, summary = day_outlook(subject, series, lang, profile, service.hour_now())
    info["days"] = days
    info["summary"] = summary
    info["station"] = {"id": place.station_id, "name": place.station_name or raw.get("station_name")}
    info["issued_at"] = raw["issued"].isoformat() if raw.get("issued") else None
    info["status"] = status_of(phase, days)
    if raw.get("restricted"):
        info["status"] = "restricted"
        info["forecast_policy"] = raw["restricted"]
    if not stand:
        info["hourly_at"] = _hourly_at(days, series, now)
    info["long_range"] = longrange.status(
        subject, [d for d in days if d["source"] == "longrange"], profile, lang
    )
    if stand:
        # As on its page: the crystal ball for the real dates comes first.
        info["long_range"] = longrange.status(event, longrange.page_days(event), profile, lang)
    return service.respect_law(info, event.country.upper())


def status_of(phase: str, days: List[Dict[str, Any]]) -> str:
    """live, forecast (every event day covered), partial or longrange."""
    if phase == "live":
        return "live"
    own = [d for d in days if d["role"] == "day"]
    covered = [d for d in own if d["source"] == "forecast"]
    if own and len(covered) == len(own):
        return "forecast"
    if covered:
        return "partial"
    return "longrange"


#: The 24-hour strip on an event page looks this far back, as on the old page.
PAST_CONTEXT = timedelta(hours=7)
NEXT_HOURS = timedelta(hours=26)


def page_summary(
    event: Event, lang: str, profile: SuitProfile, allergies: Tuple[str, ...] = ()
) -> Dict[str, Any]:
    """What an event's page draws: the summary for its place, cut down to the
    next day and the event's own days, with the event itself on top.

    ``allergies`` (app/weather/allergy.py) puts the reader's pollen into every score.
    The page always gets the ``allergy`` block, chosen or not: its menu offers
    the species this place has a pollen forecast for."""
    from app.dwd import mosmix  # noqa: PLC0415 - only the page needs the horizon

    now = datetime.now(timezone.utc)
    info = event.to_dict(now)
    stand = event.stand_in(now)
    subject = stand or event
    phase = subject.phase(now)
    info.update({"status": phase, "days": [], "summary": None, "long_range": None})
    info["hourly_at"] = _locked_hourly_at(event, now) if (phase == "locked" or stand) else None
    if stand:
        info["preview"] = stand.preview_dict()

    if phase in ("locked", "past"):
        place = Place(
            name=event.city or event.location_name,
            latitude=event.latitude,
            longitude=event.longitude,
            timezone=event.timezone,
            station_id=event.station_id,
            station_name=event.station_name,
            country=event.country.upper(),
        )
        payload = service.empty_summary(lang, place, profile)
        if phase == "locked":
            info["long_range"] = longrange.status(subject, longrange.page_days(subject), profile, lang)
            _mark_restricted(info, event)
        payload["event"] = info
        payload["allergy"] = allergy.describe(place, allergies)
        return payload

    try:
        place = event.place()
    except LookupError as exc:
        logger.error("%s", exc)
        place = None
    if place is None:
        payload = service.empty_summary(
            lang,
            Place(event.city, event.latitude, event.longitude, event.timezone, ""),
            profile,
        )
        info["status"] = "unavailable"
        payload["event"] = info
        payload["allergy"] = allergy.describe(
            Place(event.city, event.latitude, event.longitude, event.timezone, "", country=event.country.upper()), allergies
        )
        return payload

    payload = service.build_summary(lang, place, profile, hours=mosmix.FULL_HORIZON_HOURS, allergies=allergies)
    payload.setdefault("allergy", allergy.describe(place, allergies))
    series = payload.get("fsi_series") or []
    days, summary = day_outlook(subject, series, lang, profile, service.hour_now())
    info["days"] = days
    info["summary"] = summary
    info["status"] = "restricted" if payload.get("restricted") else status_of(phase, days)
    if not stand:
        info["hourly_at"] = _hourly_at(days, series, now)
    info["long_range"] = longrange.status(
        subject, [d for d in days if d["source"] == "longrange"], profile, lang
    )
    if stand:
        # A preview is today's weather at the venue; what can be said about
        # the real dates is the crystal ball, which the page shows first.
        info["long_range"] = longrange.status(event, longrange.page_days(event), profile, lang)
    info["warnings_scope"] = payload.get("warnings_scope")
    info["warnings_issuer"] = payload.get("warnings_issuer")
    info["forecast_policy"] = payload.get("forecast_policy")

    # Trim to what the page shows: the strip's next day (with its bit of past
    # context) and the event's own days. Ten days of hourly detail is most of
    # the payload, and nobody scrolls the bars of a Tuesday between two cons.
    # An evening that runs past midnight keeps its small hours too: they are
    # on the next calendar day, but they are the event's.
    dates = {day["date"] for day in days}
    spans = [
        (datetime.fromisoformat(day["from"]), datetime.fromisoformat(day["to"]))
        for day in days
        if day.get("from") and day.get("to")
    ]
    lo, hi = now - PAST_CONTEXT, now + NEXT_HOURS
    tz = place.tz

    def wanted(entry: Dict[str, Any]) -> bool:
        at = datetime.fromisoformat(entry["time"])
        return (
            lo <= at < hi
            or at.astimezone(tz).date().isoformat() in dates
            or any(start <= at < end for start, end in spans)
        )

    payload["fsi_series"] = [entry for entry in series if wanted(entry)]
    # Each hour in words, for the index card when a bar is picked
    # (app/weather/verdict.py); only on this page, which keeps its hours few.
    seed = verdict.seed_of(place.latitude, place.longitude)
    for entry in payload["fsi_series"]:
        entry["verdict"] = verdict.for_hour(entry, lang, profile, tz, seed)
    # Only the days the forecast really reaches: the last day of the MOSMIX
    # run is a stub of an hour or two, and it belongs to the long-range list.
    covered = {day["date"] for day in days if day["source"] == "forecast"}
    # A day whose hours run on past midnight (a dance from 20:00 to 02:00,
    # a con's last night) keeps the next calendar day too, which holds its
    # small hours: the chart and "During the event" go on to the end, not to
    # 24:00. That day says whose hours it carries (``continues``).
    continues: Dict[str, str] = {}
    for day in days:
        if day["source"] != "forecast" or not day.get("to"):
            continue
        last = (datetime.fromisoformat(day["to"]) - timedelta(microseconds=1)).date()
        start = date.fromisoformat(day["date"])
        for n in range(1, (last - start).days + 1):
            spill = (start + timedelta(days=n)).isoformat()
            if spill not in covered:
                continues.setdefault(spill, day["date"])
    daily = []
    for entry in payload.get("daily") or []:
        if entry["date"] in covered:
            daily.append(entry)
        elif entry["date"] in continues:
            daily.append({**entry, "continues": continues[entry["date"]]})
    payload["daily"] = daily
    # Between which temperatures the models lie (app/providers/spread.py): a
    # reading of several models, so only where the law lets them be combined.
    from app.worldwarn import policy  # noqa: PLC0415

    if policy.allows(event.country.upper(), "stitch") and not payload.get("restricted"):
        try:
            spread.add(payload, place)
        except Exception as exc:  # noqa: BLE001 - the forecast stands without it
            logger.error("Model spread for %s failed: %s", event.slug, exc)
    payload["event"] = info
    return service.respect_law(payload, event.country.upper())


# ---------------------------------------------------------------- front page

#: The suit profiles the front page compares, as an example of what the suit
#: picker on an event page does.
EXAMPLE_SUITS = ("fullsuit", "partial", "none")


def pick_featured(events: List[Event], now: Optional[datetime] = None) -> Optional[Event]:
    """The biggest *current* convention: one under way, or else one whose
    forecast is open; the biggest by attendance, then the soonest. With none
    current, the biggest preview (a sample of a real con, standing in the
    coming days), then a current sample (a test entry), and with none of
    those either, the biggest one still to come."""
    now = now or datetime.now(timezone.utc)
    cons = [e for e in events if e.tier == "convention" and e.end > now]
    if not cons:
        return None
    current = [e for e in cons if e.phase(now) in ("live", "open")]
    previews = [e for e in cons if e.stand_in(now) is not None]
    pool = (
        [e for e in current if not e.sample]
        or previews
        or current
        or cons
    )
    return sorted(pool, key=lambda e: (e.phase(now) != "live", -e.attendance, e.start))[0]


def _day_slots(event: Event, series: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Every hour of each of the event's days, midnight to midnight at the
    venue, for the front page's hourly bars: the index colour and the chance
    of rain. An hour the forecast does not reach has no score."""
    by_hour = {datetime.fromisoformat(e["time"]).astimezone(timezone.utc): e for e in series}
    tz = event.tz
    out = []
    for day in event.days():
        at = datetime.combine(day["date"], time(0), tzinfo=tz).astimezone(timezone.utc)
        stop = datetime.combine(day["date"] + timedelta(days=1), time(0), tzinfo=tz).astimezone(timezone.utc)
        hours = []
        while at < stop:
            entry = by_hour.get(at) or {}
            hours.append({
                "time": at.isoformat(),
                "score": entry.get("score"),
                "color": entry.get("color"),
                "precipitation_prob": entry.get("precipitation_prob"),
            })
            at += HOUR
        out.append({"date": day["date"].isoformat(), "hours": hours})
    return out


SHORT_EVENT_DAYS = 2


def _event_hours(days: List[Dict[str, Any]], series: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """A short event (one or two own days, 2026-11-28): every hour from its
    first day's start to its last day's end, across midnight if it runs on,
    for the front page's hourly bars in place of the day rows. Empty for a
    longer event. An hour the forecast does not reach has no score."""
    own = [d for d in days if d.get("role") == "day" and d.get("from") and d.get("to")]
    if not own or len(own) > SHORT_EVENT_DAYS:
        return []
    by_hour = {datetime.fromisoformat(e["time"]).astimezone(timezone.utc): e for e in series}
    at = datetime.fromisoformat(own[0]["from"]).astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    stop = datetime.fromisoformat(own[-1]["to"]).astimezone(timezone.utc)
    out = []
    while at < stop and len(out) < 24 * (SHORT_EVENT_DAYS + 1):
        entry = by_hour.get(at)
        out.append(_hour_card(entry) if entry else {"time": at.isoformat(), "score": None, "color": None})
        at += HOUR
    return out


def _hour_card(entry: Dict[str, Any]) -> Dict[str, Any]:
    """One of the front page's next 24 hours: the score, and since
    2026-11-21 its parts' own scores and the one that cost it the most, for
    the rows under the bar in "How it works"."""
    card = {
        key: entry.get(key)
        for key in ("time", "score", "color", "label", "icon", "temperature", "precipitation_prob")
    }
    subscores = entry.get("subscores") or {}
    card["parts"] = {key: part.get("score") for key, part in subscores.items() if isinstance(part, dict)}
    worst = fsi.costliest(subscores)
    card["costs_most"] = worst["key"] if worst else None
    return card


#: How old a station's report may be and still be "right now" on the front page
#: (2026-12-23, the owner): at 14:29 it said dry and 10.0, measured at 13:00,
#: while the event's own page had this hour's forecast, light rain and 6.9.
MEASURED_FOR = timedelta(hours=1)


def _measured_long_ago(stamp: Optional[str], now: Optional[datetime] = None) -> bool:
    if not stamp:
        return False
    return (now or datetime.now(timezone.utc)) - datetime.fromisoformat(stamp) > MEASURED_FOR


def _now_from_forecast(
    entry: Dict[str, Any], lang: str, profile: SuitProfile, said: Optional[Dict[str, Any]] = None, country: str = ""
) -> Dict[str, Any]:
    """The hour we are in as its forecast has it, in the shape of ``now``."""
    keys = ("temperature", "weather", "wind_speed_kmh", "wind_gust_kmh", "wind_direction_name", "humidity",
            "precipitation_prob", "score", "label", "color")
    return {
        **{key: entry.get(key) for key in keys},
        "time": entry.get("time_local") or entry.get("time"),
        "observed": False,
        "precipitation": None,
        "pressure_hpa": None,
        "pressure_tendency_24h": None,
        "verdict": said,
        "advice": verdict.advice_of(said, _band(entry["score"], lang, profile)["advice"], country)
        if entry.get("score") is not None else None,
    }


def featured(
    event: Event, info: Dict[str, Any], lang: str, profile: SuitProfile, every_outfit: bool = False
) -> Dict[str, Any]:
    """What the front page shows of the featured convention: the weather at its
    venue right now and over the next day, and the same weather scored for a
    few suits -- over the event's days once they are in the forecast, for the
    hour we are in before that."""
    out: Dict[str, Any] = {
        "slug": event.slug, "now": None, "next_hours": [], "warnings": [], "by_suit": None, "day_hours": [],
        "event_hours": [],
    }
    # A preview is scored over the days it stands in.
    event = event.stand_in() or event
    try:
        place = event.place()
        summary = service.build_summary(lang, place, profile)
    except Exception as exc:  # noqa: BLE001 - the front page stands without it
        logger.log(outages.level(exc), "Featured weather for %s unavailable: %s", event.slug, exc)
        return out

    now = service.hour_now()
    current, current_fsi = summary.get("current"), summary.get("fsi")
    if current and current_fsi:
        out["now"] = {
            "time": current.get("time_local"),
            "observed": current.get("source") in MEASURED_SOURCES,
            # What fell in the last hour, when a station measured it.
            "precipitation": current.get("precipitation") if current.get("source") in MEASURED_SOURCES else None,
            "temperature": current.get("temperature"),
            "weather": current.get("weather"),
            "wind_speed_kmh": current.get("wind_speed_kmh"),
            "wind_gust_kmh": current.get("wind_gust_kmh"),
            "wind_direction_name": current.get("wind_direction_name"),
            "humidity": current.get("humidity"),
            "pressure_hpa": current.get("pressure"),
            "pressure_tendency_24h": current.get("pressure_tendency_24h"),
            "precipitation_prob": None,
            "score": current_fsi.get("score"),
            "label": current_fsi.get("label"),
            "color": current_fsi.get("color"),
            "advice": current_fsi.get("advice"),
            # The same hour in words that fit its weather (app/weather/verdict.py).
            "verdict": current_fsi.get("verdict"),
        }
    upcoming = [
        entry
        for entry in summary.get("fsi_series") or []
        if now <= datetime.fromisoformat(entry["time"]) < now + timedelta(hours=24)
    ]
    out["next_hours"] = [_hour_card(entry) for entry in upcoming]
    if out["now"] and upcoming:
        if out["now"]["observed"] and _measured_long_ago(out["now"]["time"]):
            seed = verdict.seed_of(place.latitude, place.longitude)
            said = verdict.for_hour(upcoming[0], lang, profile, place.tz, seed)
            out["now"] = _now_from_forecast(upcoming[0], lang, profile, said, place.country)
        # A chance belongs to a forecast: a measurement says what fell.
        if not out["now"]["observed"]:
            out["now"]["precipitation_prob"] = upcoming[0].get("precipitation_prob")
    out["warnings"] = [
        {
            "label": w.get("event_en") or w.get("event"),
            "severity": w.get("severity"),
            "color": w.get("color"),
            "hazard": w.get("hazard", True),
            "advance": w.get("advance", False),
            "start": w.get("start"),
            "end": w.get("end"),
        }
        for w in summary.get("warnings") or []
    ]

    # The suit example: the event as a whole when its days are in range, the
    # hour we are in otherwise.
    try:
        raw = service.place_forecast(place)
        points = raw.get("points") or []
        # The con's days hour by hour, for the bars under the card.
        if info.get("days"):
            scored = service.scored_series(points, lang, profile, place.tz, where=(place.latitude, place.longitude))
            out["day_hours"] = _day_slots(event, scored)
            out["event_hours"] = _event_hours(info.get("days") or [], scored)
        by_suit: Dict[str, Any] = {}
        has_days = any(d.get("source") == "forecast" for d in info.get("days") or [])
        # The presets by name; with every_outfit also each of the 32 sets of
        # parts by its token ("body,head" ...), so a click on the figure in
        # "What you wear" scores any outfit without asking the server again.
        outfits: List[Tuple[str, SuitProfile]] = [(key, profiles.preset(key)) for key in EXAMPLE_SUITS]
        if every_outfit:
            for mask in range(1 << len(profiles.PARTS)):
                chosen = [part for i, part in enumerate(profiles.PARTS) if mask & (1 << i)]
                outfits.append((",".join(sorted(chosen)) or "-", profiles.from_parts(chosen)))
        for key, suit in outfits:
            if has_days:
                series = service.scored_series(points, lang, suit, place.tz, where=(place.latitude, place.longitude))
                _days, stats = day_outlook(event, series, lang, suit, now, verdicts=False)
                result = stats and {k: stats[k] for k in ("score", "label", "color", "band_key")}
            else:
                point = next((p for p in points if p.time >= now), None)
                scored = fsi.compute(point, lang, suit) if point else None
                result = scored and {
                    "score": scored.score,
                    "label": scored.label,
                    "color": scored.color,
                    "band_key": _band(scored.score, lang, suit)["key"],
                }
            by_suit[key] = result
        out["by_suit"] = {"basis": "event" if has_days else "now", "suits": by_suit}
    except Exception as exc:  # noqa: BLE001
        logger.error("Suit example for %s unavailable: %s", event.slug, exc)
    return service.respect_law(out, event.country.upper())


def partners(events: List[Event], now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Everyone who trusts the project, once each, for the strip on the front
    page: from the whole catalogue, past events included. ``page`` is the
    forecast of their next event (their latest one, if all are over): a click
    on a partner leads to the weather, not away from the site."""
    now = now or datetime.now(timezone.utc)
    seen: Dict[str, Dict[str, Any]] = {}
    editions: Dict[str, List[Event]] = {}
    # A sample is not a partner: nobody behind it has agreed to be named.
    events = [e for e in events if not e.sample and e.partner.showcase]
    for event in sorted(events, key=lambda e: (TIERS.index(e.tier), -e.attendance, e.start)):
        name = event.partner.name or event.short_name or event.name
        editions.setdefault(name, []).append(event)
        if name in seen:
            continue
        seen[name] = {
            "name": name,
            "logo": event.partner.logo or "/partners/placeholder.svg",
            "website": event.website,
            "tier": event.tier,
            "sample": event.sample,
        }
    for name, entry in seen.items():
        ahead = sorted((e for e in editions[name] if e.end > now), key=lambda e: e.start)
        pick = ahead[0] if ahead else max(editions[name], key=lambda e: e.start)
        entry["page"] = f"/e/{pick.slug}"
    return list(seen.values())


# ---------------------------------------------------------------- overview cache

_overview_cache: Dict[Tuple[str, str], Tuple[float, Dict[str, Any]]] = {}
_overview_lock = threading.Lock()
#: (2026-11-30) Past its time an answer is still served, for up to this many
#: times its time, while a thread works out the new one: a visitor no longer
#: waits seconds whenever the five minutes have run out.
STALE_FACTOR = 6
_refreshing: set = set()
#: Warnings from other services may not be passed on ten minutes late
#: (MeteoAlarm's terms, app/worldwarn/meteoalarm.py): an answer that carries
#: any is not served past this age, the visitor waits for the new one.
WARNINGS_MAX_AGE_S = 420


def _carries_foreign_warnings(value: Any) -> bool:
    listed_events = value.get("events") or [value.get("event")] if isinstance(value, dict) else []
    return any(e and e.get("warnings") and (e.get("location") or {}).get("country") != "DE" for e in listed_events)


def _swr(cache: Dict[Any, Tuple[float, Any]], key: Any, build: Any) -> Any:
    """``cache[key]`` if fresh; if stale, the stale one at once and a new one
    built in the background; else built now. Stale-while-revalidate."""
    import time as _time

    ttl = settings.events.overview_cache_seconds
    now = _time.time()
    with _overview_lock:
        hit = cache.get(key)
        if hit and now - hit[0] < ttl:
            return hit[1]
        if hit and now - hit[0] < ttl * STALE_FACTOR and not (
            now - hit[0] > WARNINGS_MAX_AGE_S and _carries_foreign_warnings(hit[1])
        ):
            mark = (id(cache), key)
            if mark not in _refreshing:
                _refreshing.add(mark)

                def refresh() -> None:
                    try:
                        value = build()
                        with _overview_lock:
                            cache[key] = (_time.time(), value)
                    except Exception:  # noqa: BLE001 - the stale answer stays
                        logger.exception("Background refresh of %s failed", key)
                    finally:
                        with _overview_lock:
                            _refreshing.discard(mark)

                threading.Thread(target=refresh, name="furweather-refresh", daemon=True).start()
            return hit[1]
    value = build()
    with _overview_lock:
        cache[key] = (_time.time(), value)
    return value


def warm(lang: str = "en") -> None:
    """Work out the front page once at start, so its first visitor does not
    wait for the cold caches (2026-11-30): the overview for the default
    outfit, then the featured card's events one by one."""
    try:
        profile = profiles.default()
        order = featured_order(lang, profile)["order"]
        for slug in order:
            featured_slide(slug, lang, profile)
        overview(lang, profile)
    except Exception:  # noqa: BLE001 - only a head start
        logger.exception("Warming the front page failed")


def overview(lang: str, profile: SuitProfile) -> Dict[str, Any]:
    """The whole list, scored. Cached briefly per language and profile: the
    upstream forecast changes four times a day, and there are at most 32
    profiles in two languages."""
    return _swr(_overview_cache, (lang, profile.token()), lambda: _build_overview(lang, profile))


def _build_overview(lang: str, profile: SuitProfile) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    listed_events = listed(now)
    infos = [outlook(event, lang, profile, now) for event in listed_events]
    top = pick_featured(listed_events, now)
    by_slug = {info["slug"]: info for info in infos}
    payload = {
        "generated_at": now.isoformat(),
        "language": lang,
        "profile": profile.to_dict(),
        "presets": profiles.catalogue(),
        "parts": list(profiles.PARTS),
        "bands": fsi.band_scale(lang, profile),
        # How much each part of the score counts: the ring in "How it works".
        "weights": fsi.weight_scale(lang),
        "access_days": settings.events.access_days,
        "events": infos,
        # The front page: the biggest current convention and its weather, and
        # every partner for the "trusted by" strip.
        "featured": featured(top, by_slug[top.slug], lang, profile, every_outfit=True) if top else None,
        "partners": partners(catalogue()),
        "site": {
            "name": settings.site.name,
            "public_url": settings.site.public_url,
            "tip_url": settings.site.tip_url,
            "furcaster_url": settings.site.furcaster_url,
            # The map of events uses the same tiles as the radar.
            "basemap": service._site_settings()["basemap"],
        },
        "attribution": "Data: Deutscher Wetterdienst (DWD) OpenData",
    }
    payload["rotation"] = rotation(top, listed_events, by_slug, payload["featured"], lang, profile, now)
    return payload


#: How many events the front page's featured card turns through.
ROTATION_MAX = 6


def rotation(
    top: Optional[Event],
    listed_events: List[Event],
    by_slug: Dict[str, Dict[str, Any]],
    top_block: Optional[Dict[str, Any]],
    lang: str,
    profile: SuitProfile,
    now: datetime,
) -> List[Dict[str, Any]]:
    """The events the featured card turns through, every ten seconds: the
    featured one first, then conventions, then the rest, none that is over.
    An event that only has its crystal ball needs no weather block (its
    outlook is in its list entry), so only the others cost a summary."""
    if top is None:
        return []
    out: List[Dict[str, Any]] = []
    for event in rotation_order(listed_events, top):
        info = by_slug.get(event.slug) or {}
        if event is top:
            if info.get("status") not in ("past", "unavailable"):
                out.append(top_block or {"slug": top.slug})
        else:
            block = rotation_block(event, info, lang, profile)
            if block is not None:
                out.append(block)
        if len(out) >= ROTATION_MAX:
            break
    return out


def rotation_order(listed_events: List[Event], top: Optional[Event]) -> List[Event]:
    """Who the featured card may turn through, in its order: the featured
    con, the other conventions, then the rest. Cheap: nothing is scored."""
    if top is None:
        return []
    order = [top] + [e for e in listed_events if e.slug != top.slug and e.tier == "convention"]
    order += [e for e in listed_events if e.slug != top.slug and e.tier != "convention"]
    return order


def rotation_block(event: Event, info: Dict[str, Any], lang: str, profile: SuitProfile) -> Optional[Dict[str, Any]]:
    """One event's slide on the featured card, or None when it has none (over,
    or no forecast at all). An event that only has its crystal ball needs no
    weather block (its outlook is in its list entry)."""
    if info.get("status") in ("past", "unavailable"):
        return None
    lr = info.get("long_range") or {}
    crystal = lr.get("tier") in ("crystal_ball", "super_crystal_ball") and (
        info.get("status") == "locked" or info.get("preview")
    )
    if crystal or info.get("status") == "locked":
        return {"slug": event.slug, "now": None, "day_hours": [], "event_hours": [], "warnings": []}
    return featured(event, info, lang, profile)


# ------------------------------------------------- the featured card, fast
# (2026-11-30, the user: the first forecast took seconds.) /api/events scores
# every event and the whole rotation before it answers: 6 to 8 s on a cold
# server. The card asks for its order first (nothing scored), then for each
# event on its own, and shows whichever answers first.

_slide_cache: Dict[Tuple[str, str, str], Tuple[float, Dict[str, Any]]] = {}


def featured_order(lang: str, profile: SuitProfile, now: Optional[datetime] = None) -> Dict[str, Any]:
    """The card's events in their order, and what colours the scores."""
    now = now or datetime.now(timezone.utc)
    listed_events = listed(now)
    top = pick_featured(listed_events, now)
    order = rotation_order(listed_events, top)
    return {
        "top": top.slug if top else None,
        # A few more than fit, for the ones that turn out to have no slide.
        "order": [event.slug for event in order[: ROTATION_MAX + 3]],
        "bands": fsi.band_scale(lang, profile),
        "profile": profile.to_dict(),
    }


def featured_slide(slug: str, lang: str, profile: SuitProfile, now: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
    """One event of the card: its list entry and its slide (None for no
    slide). None when the event is not listed. Cached like the overview."""
    if now is not None:
        return _build_slide(slug, lang, profile, now)
    return _swr(_slide_cache, (slug, lang, profile.token()), lambda: _build_slide(slug, lang, profile, None))


def _build_slide(slug: str, lang: str, profile: SuitProfile, now: Optional[datetime]) -> Optional[Dict[str, Any]]:
    now = now or datetime.now(timezone.utc)
    listed_events = listed(now)
    event = next((e for e in listed_events if e.slug == slug), None)
    if event is None:
        return None
    info = outlook(event, lang, profile, now)
    top = pick_featured(listed_events, now)
    if top is not None and top.slug == slug:
        block = featured(event, info, lang, profile) if info.get("status") not in ("past", "unavailable") else None
    else:
        block = rotation_block(event, info, lang, profile)
    return {"event": info, "block": block}


#: How long one event page's answer is shared between its readers. Short: it
#: spreads a rush, it is not there to save freshness checks. The browser is
#: told two minutes for the same answer (app/routes/data.py, get_summary).
SHARE_SECONDS = 15.0
SHARE_ENTRIES = 40
_shared: Dict[Tuple[Any, ...], Tuple[float, Any, Dict[str, Any]]] = {}
_shared_locks: Dict[Tuple[Any, ...], threading.Lock] = {}
_shared_round = 0


def shared(key: Tuple[Any, ...], same: Any, build: Callable[[], Dict[str, Any]]) -> Dict[str, Any]:
    """``build()``, worked out once for everyone who asks for ``key`` within
    SHARE_SECONDS; the others wait for that answer. ``same`` is what the
    answer was made from: another one is a new answer at once. Do not change
    what it returns, it is shared."""
    import time as _time

    def held() -> Optional[Dict[str, Any]]:
        hit = _shared.get(key)
        return hit[2] if hit and _time.monotonic() - hit[0] < SHARE_SECONDS and hit[1] == same else None

    with _overview_lock:
        value = held()
        if value is not None:
            return value
        lock = _shared_locks.setdefault(key, threading.Lock())
    with lock:
        with _overview_lock:
            value = held()
            round_ = _shared_round
        if value is not None:
            return value
        started = _time.monotonic()
        value = build()
        with _overview_lock:
            # An admin's change while this was worked out: not for sharing.
            if round_ == _shared_round:
                _shared.pop(key, None)
                _shared[key] = (started, same, value)
            for old in [k for k, kept in _shared.items() if started - kept[0] >= SHARE_SECONDS]:
                del _shared[old]
            while len(_shared) > SHARE_ENTRIES:
                del _shared[next(iter(_shared))]
            for old in [k for k, one in _shared_locks.items() if k not in _shared and k != key and not one.locked()]:
                del _shared_locks[old]
        return value


def page_summary_shared(
    event: Event, lang: str, profile: SuitProfile, allergies: Tuple[str, ...] = ()
) -> Dict[str, Any]:
    """``page_summary`` for a crowd (2026-12-26). It takes some 60 ms of one
    core, which was 15 readers a second for the whole site; at the start of a
    con they all come at once."""
    return shared(
        ("page", event.slug, lang, profile.token(), allergies), event,
        lambda: page_summary(event, lang, profile, allergies),
    )


def clear_cache() -> None:
    global _shared_round
    with _overview_lock:
        _shared.clear()
        _shared_round += 1
        _overview_cache.clear()
        _slide_cache.clear()
