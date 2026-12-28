"""Sending email over SMTP (2026-12-28).

The site writes to nobody unless someone sets it up. Everything it needs is in
``mail.env`` in the data directory (``EFW_MAIL_ENV`` names another file; the
environment wins), never in config.json and never in the repository:

    MAIL_HOST        the provider's SMTP server
    MAIL_PORT        587 unless given (465 means TLS from the first byte)
    MAIL_USER        the login the provider gave
    MAIL_PASSWORD    its key or password
    MAIL_FROM        Weatherfur <events@example.org>
    MAIL_REPLY_TO    where an answer goes (optional; without it the letters
                     do not invite one)

All but the port and the reply address have to be there, and the site's
``public_url`` has to be an https address, since a link in an email must lead
somewhere: until then ``ready()`` is False and nothing is sent.

Plain SMTP, so any provider will do. The connection is always encrypted and
the server's certificate checked. One thread sends, so a slow provider holds
up no page. The log never names a recipient.

What the letters say and look like: app/letters.py. Who may cause one, and how
often: the caller's business (app/applications.py).
"""

from __future__ import annotations

import logging
import os
import queue
import smtplib
import ssl
import threading
import time
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from app import config
from app.config import settings

logger = logging.getLogger(__name__)

KEYS = ("host", "port", "user", "password", "from", "reply_to")
TIMEOUT_S = 20
#: One more try after this, for a provider that hiccups.
RETRY_S = 60
MAX_WAITING = 100

#: Tests: send in the caller's thread.
run_now = False

_lock = threading.RLock()
_explicit: Optional[Dict[str, str]] = None
_file: Dict[str, Any] = {"path": None, "mtime": None, "values": {}}
_waiting: "queue.Queue[Callable[[], None]]" = queue.Queue(maxsize=MAX_WAITING)
_thread: Optional[threading.Thread] = None


def use(values: Optional[Dict[str, str]]) -> None:
    """Fixed settings instead of the file and the environment (tests); None
    goes back to them."""
    global _explicit
    with _lock:
        _explicit = dict(values) if values is not None else None
        _file.update(path=None, mtime=None, values={})


def _read_file(where: Path) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for line in where.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip().removeprefix("export ").strip()
        value = value.strip()
        # MAIL_FROM may hold quotes of its own: only a pair round it all goes.
        if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if name.startswith("MAIL_") and value and value != "...":
            out[name[len("MAIL_"):].lower()] = value
    return out


def conf() -> Dict[str, str]:
    """Every setting, an empty string where none is set."""
    with _lock:
        if _explicit is not None:
            values = dict(_explicit)
        else:
            named = os.environ.get("EFW_MAIL_ENV")
            directory = config.data_dir()
            where = Path(named) if named else (directory / "mail.env" if directory else None)
            values = {}
            if where is not None:
                try:
                    mtime = where.stat().st_mtime
                except OSError:
                    mtime = None
                if mtime is None:
                    _file.update(path=str(where), mtime=None, values={})
                elif (_file["path"], _file["mtime"]) != (str(where), mtime):
                    try:
                        _file.update(path=str(where), mtime=mtime, values=_read_file(where))
                    except (OSError, UnicodeError) as exc:
                        logger.warning("Could not read %s: %s", where, exc.__class__.__name__)
                values = dict(_file["values"])
            for key in KEYS:
                if env := os.environ.get(f"MAIL_{key.upper()}"):
                    values[key] = env
        return {key: str(values.get(key, "") or "") for key in KEYS}


def ready() -> bool:
    c = conf()
    return all(c[k] for k in ("host", "user", "password", "from")) and settings.site.public_url.startswith("https://")


def provider() -> str:
    """Who carries the letters, to be told to whoever leaves an address:
    "resend.com" for smtp.resend.com. Empty while nothing is sent."""
    return ".".join(conf()["host"].lower().split(".")[-2:]) if ready() else ""


def _address(text: str) -> Address:
    """One address and nothing else. Raises ValueError for a list of them or
    anything that would end up as a header of its own."""
    if any(ch in text for ch in "\r\n"):
        raise ValueError("not one address")
    name, spec = parseaddr(text)
    if not spec or (not name and spec != text.strip()):
        raise ValueError("not one address")
    return Address(display_name=name, addr_spec=spec)


def compose(to: str, letter: Dict[str, Any]) -> EmailMessage:
    """The message as it goes out: words alone, and the same with the look.
    ``letter``: subject, text, html, images {content id: PNG bytes}."""
    c = conf()
    sender = _address(c["from"])
    message = EmailMessage()
    message["Subject"] = " ".join(letter["subject"].split())
    message["From"] = sender
    # Never a name beside it: whoever filled in the form chose that.
    message["To"] = Address(addr_spec=_address(to).addr_spec)
    if c["reply_to"]:
        message["Reply-To"] = _address(c["reply_to"])
    message["Date"] = formatdate()
    message["Message-ID"] = make_msgid(domain=sender.domain)
    # A machine wrote this: no out-of-office answers, please (RFC 3834).
    message["Auto-Submitted"] = "auto-generated"
    message.set_content(letter["text"])
    message.add_alternative(letter["html"], subtype="html")
    for cid, picture in (letter.get("images") or {}).items():
        message.get_payload()[1].add_related(picture, "image", "png", cid=f"<{cid}>", disposition="inline", filename=f"{cid}.png")
    return message


def deliver(message: EmailMessage) -> None:
    """Hand it to the provider. Raises OSError or smtplib.SMTPException."""
    c = conf()
    port = int(c["port"] or 587)
    context = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(c["host"], port, timeout=TIMEOUT_S, context=context) as server:
            server.login(c["user"], c["password"])
            server.send_message(message)
        return
    with smtplib.SMTP(c["host"], port, timeout=TIMEOUT_S) as server:
        server.starttls(context=context)  # raises if the server cannot
        server.login(c["user"], c["password"])
        server.send_message(message)


def _try(message: EmailMessage, what: str) -> bool:
    for last in (False, True):
        try:
            deliver(message)
            logger.info("Email sent: %s", what)
            return True
        except (OSError, smtplib.SMTPException, ValueError) as exc:
            # The exception's own words can hold the recipient: its kind only.
            code = getattr(exc, "smtp_code", "")
            logger.warning("Email not sent (%s): %s %s", what, exc.__class__.__name__, code)
            # A refusal for good stays one; a second try is for the network.
            if last or run_now or isinstance(exc, (smtplib.SMTPAuthenticationError, smtplib.SMTPRecipientsRefused)):
                return False
            time.sleep(RETRY_S)
    return False


def _work() -> None:
    while True:
        job = _waiting.get()
        try:
            job()
        except Exception as exc:  # noqa: BLE001 - the thread must live on
            logger.warning("Email job failed: %s", exc.__class__.__name__)


def send(to: str, letter: Dict[str, Any], what: str, done: Optional[Callable[[bool], None]] = None) -> bool:
    """Queue a letter. False if it cannot go at all (not set up, no address,
    too many waiting); ``done(sent)`` is told how it went. ``what`` is for the
    log: never the address."""
    global _thread
    if not ready():
        return False
    try:
        message = compose(to, letter)
    except (ValueError, IndexError):
        logger.info("Email not sent (%s): the address or MAIL_FROM cannot be used", what)
        return False

    def job() -> None:
        sent = _try(message, what)
        if done:
            done(sent)

    if run_now:
        job()
        return True
    with _lock:
        if _thread is None or not _thread.is_alive():
            _thread = threading.Thread(target=_work, name="mail", daemon=True)
            _thread.start()
    try:
        _waiting.put_nowait(job)
    except queue.Full:
        logger.warning("Email not sent (%s): too many are waiting", what)
        return False
    return True
