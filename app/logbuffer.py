"""The newest log lines in memory, for the admin's System page (2026-12-13).

A ``logging.Handler`` keeps the last records (2000) in a ring buffer, from
DEBUG up, so the admin can read what the server did without a shell and
``docker logs``. What goes to stdout (and so to ``docker logs``) stays as it
was: the handlers already on the root logger keep the root's level (INFO),
only this buffer also gets the app's own DEBUG lines.

Python's standard levels, lowest first: DEBUG, INFO, WARNING, ERROR, CRITICAL.

Secrets never get into the buffer or to stdout: every message and traceback
goes through ``redact()`` first (passwords, tokens, cookies, Authorization
headers, the mascot pieces' edit tokens, station keys). It rounds coordinates
too: a widget's place is its visitor's business (2026-12-26).

Besides the lines, a count per level and hour for the last 24 hours, kept
apart, so the counts stay right when the 2000 lines cover less than a day.
Everything is gone at a restart; ``started`` says since when it counts.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from collections import Counter, deque
from typing import Any, Dict, List, Optional

#: How many lines the buffer keeps.
SIZE = 2000

#: The standard levels, lowest first, as the admin offers them.
LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")

HIDDEN = "[hidden]"

# What counts as a secret, and how it is hidden. Each pattern keeps the name
# and replaces only the value, so a line still says *what* was there.
#  - Authorization / Proxy-Authorization headers ("Bearer abc", "Basic abc")
#  - Cookie and Set-Cookie headers, whole value
#  - name=value / name: value / "name": "value" for names that hold secrets:
#    password, token (also ?token= in an address), secret, api key, session,
#    signature, and the site's own cookies fw_admin / fw_furcaster
#  - the admin's signed sessions (base64 JSON "eyJ..." dot signature)
#  - station keys (fws_...), app/admin.py, and API tokens (wf_...), app/apikeys/
#  - Discord webhook addresses (their last part is the key)
#  - the mascot pieces' edit tokens: 32 base32 letters, in groups of four
#    with dashes or not (legacy/mascot-page/fanart.py new_token)
_SECRET_NAMES = r"[\w-]*(?:password|passwd|token|secret|api[_-]?key|apikey|session|signature|fw_admin|fw_furcaster|x-[\w-]*key)[\w-]*"
_PATTERNS = [
    (re.compile(r"(?i)\b((?:proxy-)?authorization)(\s*[:=]\s*)(?:(?:bearer|basic|token)\s+)?[^\s,;'\"]+"), r"\1\2" + HIDDEN),
    (re.compile(r"(?i)\b(set-cookie|cookie)(\s*[:=]\s*)[^\n]+"), r"\1\2" + HIDDEN),
    (re.compile(r"(?i)(\b" + _SECRET_NAMES + r"[\"']?)(\s*[:=]\s*)(\"[^\"]*\"|'[^']*'|[^\s&,;}\"']+)"), r"\1\2" + HIDDEN),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{16,}"), HIDDEN),
    (re.compile(r"\bfws_[A-Za-z0-9_-]{16,}"), "fws_" + HIDDEN),
    (re.compile(r"(?<![A-Za-z0-9])wf_[A-Za-z0-9_-]{16,}"), "wf_" + HIDDEN),
    (re.compile(r"(discord(?:app)?\.com/api/(?:v\d+/)?webhooks/\d+/)[\w-]+"), r"\1" + HIDDEN),
    (re.compile(r"\b[A-Z2-7]{4}(?:-[A-Z2-7]{4}){7}\b"), HIDDEN),
    (re.compile(r"\b[A-Z2-7]{32}\b"), HIDDEN),
]


# A place somebody asked about, told apart from other numbers by standing in a
# pair (48.2101,16.3702 or 48.21° N, 16.37° E) or behind its name (latitude=).
# One decimal is left, about ten kilometres: enough to follow a problem.
_NUMBER = r"-?\d{1,3}\.\d{2,}"
_PLACE_PAIR = re.compile(rf"(?<![\d.])({_NUMBER})((?:° ?[NS])?[,:_] ?)({_NUMBER})(?![\d.])")
_PLACE_NAMED = re.compile(rf"(?i)\b(lat(?:itude)?|lon(?:gitude)?|lng)([\"']?\s*[=:]\s*)({_NUMBER})")


def _rounded(number: str) -> str:
    return f"{float(number):.1f}"


def redact(text: str) -> str:
    """``text`` with every secret the patterns above know replaced, and
    coordinates rounded to one decimal."""
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    text = _PLACE_PAIR.sub(lambda m: _rounded(m[1]) + m[2] + _rounded(m[3]), text)
    return _PLACE_NAMED.sub(lambda m: m[1] + m[2] + _rounded(m[3]), text)


class RedactingFormatter(logging.Formatter):
    """Another formatter's lines, through ``redact()``: for stdout."""

    def __init__(self, inner: Optional[logging.Formatter] = None) -> None:
        super().__init__()
        self.inner = inner or logging.Formatter()

    def format(self, record: logging.LogRecord) -> str:
        return redact(self.inner.format(record))


def _redact_output(existing: logging.Handler) -> None:
    if not isinstance(existing.formatter, RedactingFormatter):
        existing.setFormatter(RedactingFormatter(existing.formatter))


class BufferHandler(logging.Handler):
    """Keeps the newest records, redacted, and counts them per hour."""

    def __init__(self, size: int = SIZE) -> None:
        super().__init__(level=logging.DEBUG)
        self.lines: deque = deque(maxlen=size)
        self.hours: Dict[int, Counter] = {}
        self.loggers: Counter = Counter()
        self.last_id = 0
        self.started = time.time()
        self._lines_lock = threading.Lock()

    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = redact(record.getMessage())
            problem = None
            if record.exc_info:
                problem = redact(logging.Formatter().formatException(record.exc_info))
            elif record.exc_text:
                problem = redact(record.exc_text)
            level = record.levelname if record.levelname in LEVELS else _level_name(record.levelno)
            with self._lines_lock:
                self.last_id += 1
                self.lines.append({
                    "id": self.last_id,
                    "time": record.created,
                    "level": level,
                    "logger": record.name,
                    "message": message,
                    "exc": problem,
                })
                hour = int(record.created // 3600)
                self.hours.setdefault(hour, Counter())[level] += 1
                for old in [h for h in self.hours if h < hour - 24]:
                    del self.hours[old]
                self.loggers[record.name] += 1
        except Exception:  # noqa: BLE001 - logging must never break the app
            self.handleError(record)

    def counts(self, now: Optional[float] = None) -> Dict[str, int]:
        """Lines per level in the last 24 hours (since the start if later)."""
        since = int((now or time.time()) // 3600) - 23
        total: Counter = Counter()
        with self._lines_lock:
            for hour, counter in self.hours.items():
                if hour >= since:
                    total.update(counter)
        return {name: total.get(name, 0) for name in LEVELS}

    def read(self, level: str = "DEBUG", q: str = "", logger: str = "", after: int = 0, limit: int = 500) -> Dict[str, Any]:
        """The lines at ``level`` or above, newest first, that contain ``q``
        (in the message, the traceback or the logger's name) and come from
        ``logger`` or a logger under it; only those newer than ``after``."""
        floor = _level_number(level)
        q = q.strip().lower()
        logger = logger.strip()
        with self._lines_lock:
            lines = list(self.lines)
            last = self.last_id
            names = sorted(self.loggers)
        found: List[Dict[str, Any]] = []
        for line in reversed(lines):
            if line["id"] <= after:
                break
            if _level_number(line["level"]) < floor:
                continue
            if logger and not (line["logger"] == logger or line["logger"].startswith(logger + ".")):
                continue
            if q and q not in f"{line['message']}\n{line['exc'] or ''}\n{line['logger']}".lower():
                continue
            found.append(line)
            if len(found) >= limit:
                break
        return {
            "entries": found,
            "last": last,
            "counts": self.counts(),
            "loggers": names,
            "size": self.lines.maxlen,
            "started": self.started,
        }


def _level_number(name: str) -> int:
    value = logging.getLevelName(str(name or "DEBUG").upper())
    return value if isinstance(value, int) else logging.DEBUG


def _level_name(number: int) -> str:
    """A level between the standard ones counts as the one below it."""
    for name in reversed(LEVELS):
        if number >= logging.getLevelName(name):
            return name
    return "DEBUG"


#: The one buffer of this process.
handler = BufferHandler()


def install() -> BufferHandler:
    """Hang the buffer on the root logger (and uvicorn's, which does not pass
    its lines up). Safe to call twice. stdout keeps what it showed: the
    handlers already there get the root's level, then the app's own loggers
    go down to DEBUG for the buffer alone."""
    root = logging.getLogger()
    if handler in root.handlers:
        return handler
    for existing in root.handlers:
        if existing.level == logging.NOTSET:
            existing.setLevel(root.level)
        _redact_output(existing)
    root.addHandler(handler)
    # uvicorn's own lines stop at its logger when uvicorn set up the logging
    # (propagate off); elsewhere (the tests) they reach the root anyway.
    server = logging.getLogger("uvicorn")
    for existing in server.handlers:
        if existing is not handler:
            _redact_output(existing)
    if not server.propagate and handler not in server.handlers:
        server.addHandler(handler)
    logging.getLogger("app").setLevel(logging.DEBUG)
    return handler
