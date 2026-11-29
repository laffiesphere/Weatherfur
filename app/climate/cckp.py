"""CMIP6 scenarios to 2100, from the World Bank's Climate Change Knowledge
Portal (CCKP, CC BY 4.0): multi-model ensembles of CMIP6 at 0.25 degrees,
summarised per country, for the four SSPs and four 20-year periods, with the
ensemble's 10th, 50th and 90th percentile.

Two things are taken from it, both for every country at once (one call each,
a few to 60 kB), fetched once and kept in ``<data>/climate/cckp.json.gz``:

* **tas** -- monthly temperature change against 1995-2014. Turns an event's
  daily model pattern (``projection.py``) into each scenario's future: how
  far the event's months warm in its country is the amount, the pattern
  (hot days more than cool ones, nights, dew point) stays the models'.
* **hi35** -- days a year with a heat index above 35 degrees, then and per
  scenario: the world map of who gets the dangerous humid heat. And the
  yearly temperature change beside it, for the honest other half: in
  degrees, the north warms faster.

Country means are coarse for a single venue; the page says so. They are the
right size for "this scenario against that one", which is what they are used
for.
"""

from __future__ import annotations

import gzip
import json
import logging
import time as clock
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from app.climate import data
from app.longrange import sources

logger = logging.getLogger(__name__)

CCKP_URL = "https://cckpapi.worldbank.org/cckp/v1"
SCENARIOS = ["ssp126", "ssp245", "ssp370", "ssp585"]
PERIODS = ["2020-2039", "2040-2059", "2060-2079", "2080-2099"]
PERCENTILES = ["p10", "median", "p90"]
#: The middle years: what a period stands for on a time axis.
REFERENCE_MIDDLE = 2004.5  # 1995-2014


def middle(period: str) -> float:
    a, b = period.split("-")
    return (int(a) + int(b)) / 2


def path() -> Path:
    return data.directory() / "cckp.json.gz"


def _product(variable: str, kind: str, period: str, percentile: str, scenario: str) -> str:
    return f"cmip6-x0.25_climatology_{variable}_{kind}_{period}_{percentile}_{scenario}_ensemble_all_mean"


def _call(product: str) -> Dict[str, Any]:
    base = sources._url("cckp_url", CCKP_URL)  # noqa: SLF001 - same provider settings
    from app.dwd.client import get_session  # noqa: PLC0415
    from app.config import settings  # noqa: PLC0415

    response = get_session().get(f"{base}/{product}/all_countries", params={"_format": "json"}, timeout=max(settings.request_timeout, 60))
    try:
        payload = response.json()
    except ValueError:
        payload = None
    if response.status_code != 200 or not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
        raise sources.SourceError(f"CCKP {response.status_code}: no usable answer for {product}")
    return payload["data"]


def wanted() -> List[Dict[str, str]]:
    """Every product the view uses, as (key, product)."""
    out = []
    for scenario in SCENARIOS:
        for period in PERIODS:
            for pct in PERCENTILES:
                out.append({"key": f"tas/{scenario}/{period}/{pct}", "product": _product("tas", "anomaly_monthly", period, pct, scenario)})
        for period in ("2040-2059", "2080-2099"):
            out.append({"key": f"hi35/{scenario}/{period}", "product": _product("hi35", "anomaly_annual", period, "median", scenario)})
            out.append({"key": f"tasyear/{scenario}/{period}", "product": _product("tas", "anomaly_annual", period, "median", scenario)})
    out.append({"key": "hi35/historical/1995-2014", "product": _product("hi35", "climatology_annual", "1995-2014", "median", "historical")})
    return out


def _read() -> Dict[str, Any]:
    try:
        with gzip.open(path(), "rt", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return {"products": {}}
    except (OSError, ValueError) as exc:
        logger.warning("CCKP store unreadable: %s", exc)
        return {"products": {}}


def _write(body: Dict[str, Any]) -> None:
    target = path()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as handle:
        json.dump(body, handle, separators=(",", ":"))
    tmp.replace(target)


def fetch(say: Callable[[str], None] = logger.info, pause: float = 0.4) -> int:
    """What is missing, each product once: values only, by country."""
    body = _read()
    products = body.setdefault("products", {})
    missing = [w for w in wanted() if w["key"] not in products]
    for n, item in enumerate(missing, start=1):
        raw = _call(item["product"])
        products[item["key"]] = {
            iso: [v for _, v in sorted(series.items())] for iso, series in raw.items() if isinstance(series, dict)
        }
        if n % 8 == 0:
            _write(body)
        clock.sleep(pause)
    if missing:
        body["fetched_at"] = datetime.now(timezone.utc).isoformat()
        body["source"] = "World Bank Climate Change Knowledge Portal, CMIP6 0.25 degree ensemble (CC BY 4.0)"
        _write(body)
        say(f"climate cckp: {len(missing)} products")
    return len(missing)


_loaded: Dict[str, Any] = {"mtime": None, "body": None}


def load() -> Optional[Dict[str, Any]]:
    """The stored products, once all of them are there."""
    try:
        mtime = path().stat().st_mtime
    except OSError:
        return None
    if _loaded["mtime"] != mtime:
        _loaded["body"], _loaded["mtime"] = _read(), mtime
    body = _loaded["body"]
    if any(w["key"] not in body.get("products", {}) for w in wanted()):
        return None
    return body


def warming(iso: str, months: List[int]) -> Optional[Dict[str, Any]]:
    """The temperature change of ``months`` (1-12) in a country, per scenario,
    period and percentile, against 1995-2014. None without data for it."""
    body = load()
    if body is None:
        return None
    products = body["products"]
    out: Dict[str, Any] = {}
    for scenario in SCENARIOS:
        out[scenario] = {}
        for period in PERIODS:
            values = {}
            for pct in PERCENTILES:
                series = products[f"tas/{scenario}/{period}/{pct}"].get(iso)
                if not series or len(series) < 12:
                    return None
                values[pct] = sum(series[m - 1] for m in months) / len(months)
            out[scenario][period] = values
    return out


def world() -> Optional[Dict[str, Any]]:
    """The world map's numbers: per country the dangerous humid heat days of
    1995-2014 and their change per scenario, and the yearly warming."""
    body = load()
    if body is None:
        return None
    products = body["products"]
    then = products["hi35/historical/1995-2014"]
    countries: Dict[str, Any] = {}
    for iso, series in then.items():
        entry: Dict[str, Any] = {"hi35_then": round(series[0], 1) if series else None, "hi35": {}, "warming": {}}
        for scenario in SCENARIOS:
            for period in ("2040-2059", "2080-2099"):
                hi = products[f"hi35/{scenario}/{period}"].get(iso)
                tas = products[f"tasyear/{scenario}/{period}"].get(iso)
                entry["hi35"][f"{scenario}/{period}"] = round(hi[0], 1) if hi else None
                entry["warming"][f"{scenario}/{period}"] = round(tas[0], 2) if tas else None
        countries[iso] = entry
    return {
        "countries": countries,
        "scenarios": SCENARIOS,
        "periods": ["2040-2059", "2080-2099"],
        "reference": "1995-2014",
        "source": body.get("source"),
    }
