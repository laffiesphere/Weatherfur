"""Reading the CAP feeds: a list of links, then one CAP file per warning
(2026-12-22).

Per country (app/worldwarn/policy.py) the feed is read at most every
``ttl_s``. A CAP file never changes once published, so each is fetched once
and kept (``_files``); only items from the last ``WINDOW_H`` hours are
fetched at all, newest first, at most ``MAX_NEW`` new ones per read. What
one alert updates or cancels (CAP ``references``) is dropped.

A country is read only when a page asks for it. The first ask waits up to
``FIRST_WAIT_S``; after that a stale list is served while a fresh one is
read in the background, so a slow feed never holds up a page.
"""

from __future__ import annotations

import hashlib
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Callable, Dict, List, Optional, Tuple
from xml.etree import ElementTree as ET

import requests

from app.dwd.client import get_session
from app.worldwarn import cap, meteoalarm
from app.worldwarn.policy import Country

logger = logging.getLogger(__name__)

WINDOW_H = 72
MAX_NEW = 150
MAX_FEED_BYTES = 4 * 1024 * 1024
FIRST_WAIT_S = 12.0
TIMEOUT_S = 15
WORKERS = 6
FILES_KEPT = 5000
#: A file that could not be read is tried again after this long.
FAILED_RETRY_S = 1800


#: Before the next try of a server that could not be reached (``_patient``).
RETRY_S = 2.0


class FeedError(RuntimeError):
    pass


def _patient(tries: int) -> Callable[[str, int], bytes]:
    """``_get``, tried again when the server cannot be reached at all. One of
    the two name servers of Chile's meteochile.gob.cl does not answer, so about
    every other look-up of its address runs out of time; the next one mostly
    works (2026-12-28)."""
    def get(url: str, max_bytes: int) -> bytes:
        for left in range(max(1, tries) - 1, -1, -1):
            try:
                return _get(url, max_bytes)
            except requests.ConnectionError:
                if not left:
                    raise
                time.sleep(RETRY_S)
        raise FeedError("not tried")

    return get


def _get(url: str, max_bytes: int) -> bytes:
    response = get_session().get(url, timeout=TIMEOUT_S, stream=True)
    try:
        response.raise_for_status()
        body = b""
        for chunk in response.iter_content(65536):
            body += chunk
            if len(body) > max_bytes:
                raise FeedError(f"more than {max_bytes // 1024} kB")
        return body
    finally:
        response.close()


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _when(text: str) -> Optional[datetime]:
    text = (text or "").strip()
    if not text:
        return None
    try:
        when = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        when = cap.parse_time(text)
    if when is not None and when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when


def parse_index(body: bytes) -> List[Tuple[str, Optional[datetime]]]:
    """(link to a CAP file, its date) for every item of an RSS or Atom list."""
    if b"<!doctype" in body[:2048].lower() or b"<!entity" in body.lower():
        raise FeedError("a DOCTYPE or entity: refused")
    try:
        root = ET.fromstring(body)
    except ET.ParseError as exc:
        raise FeedError(f"not XML: {exc}") from None
    out = []
    for node in root.iter():
        name = _local(node.tag)
        if name not in ("item", "entry"):
            continue
        link, when = "", None
        for child in node:
            child_name = _local(child.tag)
            if child_name == "link":
                href = child.get("href") or (child.text or "").strip()
                kind = (child.get("type") or "").lower()
                # Atom may list several links: the CAP one wins.
                if href and (not link or "cap" in kind):
                    link = href
            elif child_name in ("pubDate", "updated", "published") and when is None:
                when = _when(child.text or "")
        if link.startswith(("https://", "http://")):
            out.append((link, when))
    return out


class _Files:
    """Every CAP file read so far: url -> (alert or None, when read)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._data: Dict[str, Tuple[Optional[Dict[str, Any]], float]] = {}

    def get(self, url: str) -> Optional[Tuple[Optional[Dict[str, Any]], float]]:
        with self._lock:
            return self._data.get(url)

    def put(self, url: str, alert: Optional[Dict[str, Any]]) -> None:
        with self._lock:
            self._data[url] = (alert, time.time())
            if len(self._data) > FILES_KEPT:
                for old in sorted(self._data, key=lambda k: self._data[k][1])[: len(self._data) - FILES_KEPT]:
                    del self._data[old]


_files = _Files()


#: The files of the last days also stay in the data directory: Australia's
#: list alone names 260, and every start fetched them all again (2026-12-26).
KEPT_FILES_S = 5 * 86400


def _kept_directory():
    from app.config import data_dir  # noqa: PLC0415

    directory = data_dir()
    return directory / "warning_files" if directory else None


def _get_kept(url: str, max_bytes: int) -> bytes:
    """``_get`` for a file that never changes: from the data directory when it
    was read before. Only what parses as a warning is kept."""
    directory = _kept_directory()
    if directory is None:
        return _get(url, max_bytes)
    path = directory / f"{hashlib.sha256(url.encode()).hexdigest()[:40]}.xml"
    try:
        return path.read_bytes()
    except OSError:
        pass
    body = _get(url, max_bytes)
    try:
        cap.parse(body)
        directory.mkdir(exist_ok=True)
        temporary = path.with_suffix(f".{threading.get_ident()}.tmp")
        temporary.write_bytes(body)
        temporary.replace(path)
    except (cap.CapError, OSError) as exc:
        logger.debug("CAP file %s not kept: %s", url, exc)
    return body


def _drop_old_files() -> None:
    directory = _kept_directory()
    if directory is None or not directory.is_dir():
        return
    for path in directory.iterdir():
        try:
            if time.time() - path.stat().st_mtime > KEPT_FILES_S:
                path.unlink()
        except OSError:
            continue


def _read_file(url: str, fetch: Callable[[str, int], bytes]) -> Optional[Dict[str, Any]]:
    if fetch is _get:
        fetch = _get_kept
    tries = [url]
    if url.startswith("http://"):
        tries.insert(0, "https://" + url[len("http://"):])
    last: Optional[Exception] = None
    for candidate in tries:
        try:
            return cap.parse(fetch(candidate, cap.MAX_BYTES))
        except cap.CapError as exc:
            logger.info("CAP file %s refused: %s", candidate, exc)
            return None
        except Exception as exc:  # noqa: BLE001 - one file, not the feed
            last = exc
    logger.info("CAP file %s unreadable: %s", url, last)
    return None


def current(alerts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """What is still meant: actual and public (or restricted: SAWS marks all
    its public warnings so), not cancelled, not updated by a later one."""
    replaced = set()
    for alert in alerts:
        replaced.update(alert["references"])
    out, seen = [], set()
    for alert in sorted(alerts, key=lambda a: a["sent"] or datetime.min.replace(tzinfo=timezone.utc), reverse=True):
        if alert["identifier"] in replaced or alert["identifier"] in seen:
            continue
        seen.add(alert["identifier"])
        if alert["status"] != "actual" or alert["scope"] == "private" or alert["msg_type"] == "cancel":
            continue
        out.append(alert)
    return out


def read_feed(feed: str, now: Optional[datetime] = None,
              fetch: Callable[[str, int], bytes] = _get,
              keep: str = "", pace_s: float = 0.0,
              window_h: Optional[float] = WINDOW_H, max_new: int = MAX_NEW) -> Dict[str, Any]:
    """One feed now: its current alerts and a word on how it went.

    ``keep``: a pattern a CAP link must match (Taiwan's NCDR list carries the
    water and road agencies too; only CWA's weather files are wanted).
    ``pace_s``: read the files one by one with this pause, for a server that
    refuses faster callers (NCDR: one request each 3 s).
    ``window_h``: None for a list that holds only what is in force, whatever
    its date. ``left`` in the answer: files not read, over ``max_new``."""
    now = now or datetime.now(timezone.utc)
    items = parse_index(fetch(feed, MAX_FEED_BYTES))
    if keep:
        pattern = re.compile(keep)
        items = [(link, when) for link, when in items if pattern.search(link)]
    since = now - timedelta(hours=window_h) if window_h is not None else None
    recent = [(link, when) for link, when in items if since is None or when is None or when >= since]
    recent.sort(key=lambda item: item[1] or now, reverse=True)
    wanted, new = list(dict.fromkeys(link for link, _when_ in recent)), []
    for link in wanted:
        known = _files.get(link)
        if known is None or (known[0] is None and time.time() - known[1] > FAILED_RETRY_S):
            new.append(link)
    new = new[:max_new]
    if new and pace_s:
        for link in new:
            time.sleep(pace_s)
            _files.put(link, _read_file(link, fetch))
    elif new:
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            for link, alert in zip(new, pool.map(lambda u: _read_file(u, fetch), new)):
                _files.put(link, alert)
    alerts, unreadable, left = [], 0, 0
    for link in wanted:
        known = _files.get(link)
        if known is None:
            left += 1
            continue
        if known[0] is None:
            unreadable += 1
            continue
        alerts.append({**known[0], "url": link})
    return {"alerts": current(alerts), "items": len(items), "recent": len(wanted), "unreadable": unreadable,
            "left": left}


class _State:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.data: Dict[str, Dict[str, Any]] = {}
        self.running: Dict[str, threading.Event] = {}


_state = _State()


def _refresh(country: Country, done: threading.Event) -> None:
    started = time.time()
    entry: Dict[str, Any] = {"alerts": [], "feeds": [], "at": started}
    for feed in country.feeds:
        try:
            if country.kind == "meteoalarm":
                result = meteoalarm.alerts(feed, _get, atom_only=bool(country.extra.get("atom")))
                entry["alerts"].extend(result.pop("alerts"))
                entry["feeds"].append({"ok": True, **result})
                continue
            result = read_feed(feed, fetch=_patient(int(country.extra.get("tries", 1) or 1)), keep=country.extra.get("keep", ""),
                               pace_s=float(country.extra.get("pace_s", 0) or 0))
            entry["alerts"].extend(result.pop("alerts"))
            entry["feeds"].append({"url": feed, "ok": True, **result})
        except Exception as exc:  # noqa: BLE001 - the next feed, the last good list
            logger.warning("Warnings feed %s unreadable: %s", feed, exc)
            entry["feeds"].append({"url": feed, "ok": False, "error": str(exc)[:200]})
    _drop_old_files()
    entry["seconds"] = round(time.time() - started, 1)
    with _state.lock:
        old = _state.data.get(country.code)
        if old and not any(f["ok"] for f in entry["feeds"]):
            # Every feed failed: keep the last good alerts, say so.
            entry["alerts"] = old["alerts"]
            entry["stale_since"] = old.get("stale_since") or old["at"]
        _state.data[country.code] = entry
        _state.running.pop(country.code, None)
    done.set()


def alerts_for(country: Country, wait: float = FIRST_WAIT_S) -> Optional[Dict[str, Any]]:
    """The country's current alerts: the cached list, refreshed in the
    background when older than its ``ttl_s``. None while the first read runs.
    A list older than ``stale_max_s`` (nobody asked for a while) is not
    served as it is: the page waits for the new one."""
    with _state.lock:
        entry = _state.data.get(country.code)
        fresh = entry is not None and time.time() - entry["at"] < country.ttl_s
        done = _state.running.get(country.code)
        if not fresh and done is None:
            done = threading.Event()
            _state.running[country.code] = done
            threading.Thread(target=_refresh, args=(country, done), daemon=True,
                             name=f"warnings-{country.code}").start()
    too_old = entry is not None and time.time() - entry["at"] > country.stale_max_s
    if (entry is None or too_old) and done is not None:
        done.wait(wait)
        with _state.lock:
            entry = _state.data.get(country.code)
    return entry


def status() -> Dict[str, Any]:
    """Per country read so far: when, how many alerts, each feed's health."""
    with _state.lock:
        return {
            code: {k: v for k, v in entry.items() if k != "alerts"} | {"alerts": len(entry["alerts"])}
            for code, entry in _state.data.items()
        }


def reset() -> None:
    """For the tests."""
    with _state.lock:
        _state.data.clear()
        _state.running.clear()
    with _files._lock:  # noqa: SLF001
        _files._data.clear()  # noqa: SLF001
