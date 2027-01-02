"""How long a source has been failing, so that a hiccup is not reported.

Open-Meteo answers "503: The service is overloaded" now and then, mostly in
the first minutes after a full hour, and is well again on the next try. Every
one of them used to go out as an ERROR, and so to the Discord log channel
(app/discord.py), although the page had another model or an older run
(2026-12-28). A failure is an ERROR only once its source has not answered for
``GRACE_S``; until then it is a WARNING, which stays in the server's own log.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Dict, Tuple

#: How long a source may fail before it is reported.
GRACE_S = 15 * 60
#: Failures further apart than this are two hiccups, not one outage: nobody
#: asked in between, so nobody knows.
APART_S = 3600

_lock = threading.Lock()
#: source -> (failing since, last failure)
_failing: Dict[str, Tuple[float, float]] = {}


def worked(source: str) -> None:
    with _lock:
        _failing.pop(source, None)


def failed(source: str, exc: BaseException) -> None:
    """Note a failure, and on ``exc`` whether it is still a hiccup."""
    now = time.monotonic()
    with _lock:
        since, last = _failing.get(source, (now, now))
        if now - last > APART_S:
            since = now
        _failing[source] = (since, now)
        if len(_failing) > 200:
            _failing.pop(next(iter(_failing)))
    exc.hiccup = now - since < GRACE_S  # type: ignore[attr-defined]


def hiccup(exc: BaseException) -> bool:
    return bool(getattr(exc, "hiccup", False))


def level(exc: BaseException) -> int:
    """The log level for a source's failure."""
    return logging.WARNING if hiccup(exc) else logging.ERROR


def reset() -> None:
    """For the tests."""
    with _lock:
        _failing.clear()
