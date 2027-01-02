"""Two switches the admin flips for the whole instance (2026-12-21).

* **WeatherFur API** (``public_api``, on by default). Off: the weather data
  under ``/api/v1`` and ``/api/v2`` (fsi, current, forecast, daily, warnings,
  scale, overview, point, events), ``/openapi.json`` and the three API pages (``/api-docs``,
  ``/docs``; ``/widget`` stays, the widget is not the API) answer 404, and
  the top bar and footers drop their links to them (``/api/nav`` says
  ``api: false``, static/nav.js hides them). What keeps working, because it
  is not a third party's use of the weather data:

  - the site's own pages, the widget and the info kiosk, which read
    ``/api/summary``, ``/api/embed``, ``/api/featured`` and the like, never
    ``/api/v1``;
  - ``/api/v1/manifest``, which the Weatherfur hub reads; whether this
    instance is listed is the hub switch's business, not this one's;
  - ``/api/v1/furcaster-warnings`` and its RSS feed: the furcasters' own way
    to reach people's phones ("Also send it to apps and feed readers");
  - ``/api/v1/measurements``, which the venue's own sensors post to (a
    router of its own, ``measurements.enabled``).

  ``api.public_api_enabled`` in config.json still exists and wins: false
  there leaves the whole router out, as before.

* **Low spec mode** (``low_spec``, off by default). The server skips what a
  visitor can do without, for a small machine or a metered line. Kept: the
  event forecast with its chain, "right now", official warnings, the
  furcasters' warnings, pollen in the score, the hub. Off, in ``OFF`` below,
  each with where it is enforced.

Kept in the admin database's ``meta`` table under ``KEY`` as JSON, apart
from the instance's area and models (app/cons/instance.py), so an undo there
never flips one of these. Read through a short cache: every API request asks.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app import content

logger = logging.getLogger(__name__)

KEY = "site.switches"
DEFAULTS: Dict[str, bool] = {"public_api": True, "low_spec": False}
#: Seconds a read is trusted. Another process (a second worker) sees a
#: change within this long; this one at once.
RELOAD_S = 5.0

#: /api/v1 addresses that stay up with the WeatherFur API off (see above).
#: /api/v1/verify and /api/v1/verified: the verified tick (app/hub/verify.py),
#: which instances read from the hub.
#: /api/v1/broadcast/: the hub's message to instance operators (app/hub/broadcast.py).
API_EXEMPT = ("/api/v1/manifest", "/api/v1/furcaster-warnings", "/api/v1/measurements", "/api/v1/verify/", "/api/v1/verified", "/api/v1/broadcast/")
#: The API's pages, also as the files behind them; /widget is not among them.
API_PAGE_FILES = ("/api-docs", "/api-docs/", "/docs", "/docs/", "/api-docs.html", "/reference.html", "/api-key", "/api-key.html")
API_PAGES = API_PAGE_FILES + ("/openapi.json",)

#: Low spec mode: in the run checks' place, how often a model's newest run
#: is looked up (Open-Meteo's meta.json; normally every 10 minutes). New
#: runs are therefore taken at most this often.
LOW_SPEC_RUN_CHECK_S = 3 * 3600

#: What low spec mode turns off, for the admin and the docs. ``mb_day`` is
#: what it saves where that can be said; None where it depends on visitors.
OFF: List[Dict[str, Any]] = [
    {
        "key": "maps",
        "name": "Model maps",
        "what": "The public map pages and the small maps on the event page (model fields, pollen maps, the old ICON-D2 card). The furcaster desk keeps its maps.",
        "where": "app/routes/maps.py /api/maps, /api/map.png, /api/map.field, /api/model.png, /api/pollen.png",
    },
    {
        "key": "opera",
        "name": "European radar (OPERA)",
        "what": "Drawn on this server from MeteoGate. DWD and NOAA radar and the lightning stay: the visitor's browser fetches those itself.",
        "where": "app/dwd/radar.py sources_for, /api/radar/opera, /tiles/opera",
    },
    {
        "key": "ruc",
        "name": "ICON-RUC on the radar",
        "what": "The bars from two to six hours ahead (about 12 MB an hour while somebody looks). The radar's own two hours stay.",
        "where": "app/dwd/radar.py _forecast",
    },
    {
        "key": "longrange",
        "name": "Long range (crystal ball)",
        "what": "No new EC46 weeks, SEAS5 months, weather regimes or NAO. What is stored still shows; an event with nothing stored shows no outlook.",
        "where": "app/longrange/state.py, span.py",
    },
    {
        "key": "climate",
        "name": "Climate view, new places",
        "what": "No new ERA5 years, climate models, CCKP scenarios or climate diagrams. Places already worked out stay; a new one says the view is off.",
        "where": "app/climate/data.py, normals.py, climate.status",
    },
    {
        "key": "native",
        "name": "DWD's own ICON files",
        "what": "The native worker pauses (hundreds of MB a run); the ICON models come through Open-Meteo instead, as they do by default.",
        "where": "app/worker.py",
    },
    {
        "key": "runs",
        "name": "Run checks every 10 minutes",
        "what": "A model's newest run is looked up every 3 hours instead, so a forecast takes a new run at most every 3 hours.",
        "where": "app/providers/openmeteo.py",
    },
]

#: What low spec mode never touches, said beside the list above.
KEPT = (
    "the event forecast and its chain, \"right now\", official warnings, "
    "the furcasters' warnings, pollen in the score, the hub listing"
)

_lock = threading.Lock()
_cache: Dict[str, Any] = {"at": 0.0, "path": None, "value": None}


def _read() -> Dict[str, Any]:
    try:
        text = content.get_meta(KEY)
    except content.ContentError as exc:
        logger.warning("site switches unreadable: %s", exc)
        return {}
    except Exception as exc:  # noqa: BLE001 - a switch must never take a page down
        logger.warning("site switches unreadable: %s", exc)
        return {}
    if not text:
        return {}
    try:
        value = json.loads(text)
    except ValueError:
        logger.error("site switches are not JSON; the defaults apply")
        return {}
    return value if isinstance(value, dict) else {}


def get(force: bool = False) -> Dict[str, Any]:
    """The saved switches over the defaults, with when and by whom each was
    last set (``<name>_since``, ``<name>_by``)."""
    with _lock:
        try:
            where = str(content.path())
        except Exception:  # noqa: BLE001
            where = ""
        if (
            not force
            and _cache["value"] is not None
            and _cache["path"] == where
            and time.monotonic() - _cache["at"] < RELOAD_S
        ):
            return dict(_cache["value"])
        saved = _read()
        value: Dict[str, Any] = dict(DEFAULTS)
        for name in DEFAULTS:
            if isinstance(saved.get(name), bool):
                value[name] = saved[name]
            for extra in (f"{name}_since", f"{name}_by"):
                if isinstance(saved.get(extra), str):
                    value[extra] = saved[extra]
        _cache.update(at=time.monotonic(), path=where, value=value)
        return dict(value)


def reset_cache() -> None:
    with _lock:
        _cache.update(at=0.0, path=None, value=None)


def public_api() -> bool:
    """Whether the WeatherFur API answers. config.json's switch comes first."""
    from app.config import settings  # noqa: PLC0415

    if not settings.api.public_api_enabled:
        return False
    return bool(get().get("public_api", True))


def low_spec() -> bool:
    return bool(get().get("low_spec", False))


def api_blocked(path: str) -> bool:
    """True for an address the switched-off WeatherFur API no longer serves."""
    if public_api():
        return False
    if path.startswith(API_EXEMPT):
        return False
    if path in API_PAGES:
        return True
    return path in ("/api/v1", "/api/v2") or path.startswith(("/api/v1/", "/api/v2/"))


def save(*, public_api: Optional[bool] = None, low_spec: Optional[bool] = None, by: str = "admin") -> Dict[str, Any]:
    """Change one switch or both; one left out (None) stays as it is."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _lock:
        saved = _read()
        changed = []
        for name, wanted in (("public_api", public_api), ("low_spec", low_spec)):
            if wanted is None:
                continue
            was = saved.get(name) if isinstance(saved.get(name), bool) else DEFAULTS[name]
            if was == bool(wanted) and name in saved:
                continue
            saved[name] = bool(wanted)
            saved[f"{name}_since"] = now
            saved[f"{name}_by"] = by
            changed.append(f"{name}={'on' if wanted else 'off'}")
        if changed:
            content.set_meta(KEY, json.dumps(saved, ensure_ascii=False))
            logger.info("Site switches changed by %s: %s", by, ", ".join(changed))
        _cache.update(at=0.0, path=None, value=None)
    return get(force=True)


def describe() -> Dict[str, Any]:
    """For the admin: the switches and what low spec mode turns off."""
    from app.config import settings  # noqa: PLC0415

    value = get()
    return {
        **value,
        "public_api_config": bool(settings.api.public_api_enabled),
        "public_api_effective": public_api(),
        "api_exempt": list(API_EXEMPT),
        "low_spec_off": [{k: v for k, v in item.items() if k != "where"} for item in OFF],
        "low_spec_kept": KEPT,
        "low_spec_run_check_h": LOW_SPEC_RUN_CHECK_S // 3600,
    }
