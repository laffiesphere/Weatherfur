"""The log lines on the admin's System page (app/logbuffer.py, 2026-12-13).

The buffer keeps the newest lines from DEBUG up without changing what goes
to stdout, hides secrets before it keeps a line, filters by level, text and
logger, and only the admin reads it.
"""

from __future__ import annotations

import io
import logging

import pytest
from fastapi.testclient import TestClient

from app import auth, logbuffer
from app.main import app

W = {"X-FW-Request": "1"}


@pytest.fixture
def buffer():
    """A small buffer of the test's own, on a logger of its own."""
    own = logbuffer.BufferHandler(size=5)
    log = logging.getLogger("app.logtest")
    log.addHandler(own)
    log.setLevel(logging.DEBUG)
    log.propagate = False
    yield own, log
    log.removeHandler(own)
    log.propagate = True


def test_the_buffer_keeps_the_newest_lines_newest_first(buffer):
    own, log = buffer
    for n in range(8):
        log.info("line %d", n)
    found = own.read()["entries"]
    assert [e["message"] for e in found] == ["line 7", "line 6", "line 5", "line 4", "line 3"]
    assert found[0]["level"] == "INFO" and found[0]["logger"] == "app.logtest"
    assert own.read()["last"] == 8


def test_a_minimum_level_text_and_logger_filter(buffer):
    own, log = buffer
    log.debug("quiet detail")
    log.warning("ICON-D2 run late")
    log.error("ICON-D2 fetch failed")
    assert [e["message"] for e in own.read(level="warning")["entries"]] == ["ICON-D2 fetch failed", "ICON-D2 run late"]
    assert [e["message"] for e in own.read(level="ERROR")["entries"]] == ["ICON-D2 fetch failed"]
    assert [e["message"] for e in own.read(q="run LATE")["entries"]] == ["ICON-D2 run late"]
    assert own.read(logger="app.other")["entries"] == []
    assert len(own.read(logger="app.logtest")["entries"]) == 3
    assert own.read()["counts"] == {"DEBUG": 1, "INFO": 0, "WARNING": 1, "ERROR": 1, "CRITICAL": 0}


def test_after_returns_only_newer_lines(buffer):
    own, log = buffer
    log.info("old")
    seen = own.read()["last"]
    log.info("new")
    assert [e["message"] for e in own.read(after=seen)["entries"]] == ["new"]


def test_a_traceback_is_kept_with_its_line(buffer):
    own, log = buffer
    try:
        raise ValueError("bad grid")
    except ValueError:
        log.exception("Could not read the file")
    entry = own.read()["entries"][0]
    assert entry["level"] == "ERROR"
    assert "ValueError: bad grid" in entry["exc"]


@pytest.mark.parametrize("line, secret", [
    ("login with password=hunter2!", "hunter2!"),
    ('body {"password": "two words"}', "two words"),
    ("GET /api/x?token=abc123&day=1", "abc123"),
    ("Authorization: Bearer abc.def.ghi", "abc.def.ghi"),
    ("Cookie: fw_admin=xyz; other=1", "xyz"),
    ("set fw_furcaster=eyJyIjoiZnVyY2FzdGVyIn0.c2lnbmF0dXJlc2lnbmF0dXJlMTIz", "c2lnbmF0dXJl"),
    ("new key fws_AbCdEfGhIjKlMnOpQrStUvWx", "AbCdEfGhIjKl"),
    ("refused wf_AbCdEfGhIjKlMnOpQrStUvWxYz012345", "AbCdEfGhIjKl"),
    ("edit token ABCD-EFGH-IJKL-MNOP-QRST-UVWX-YZ23-4567 shown", "ABCD-EFGH"),
    ("edit token ABCDEFGHIJKLMNOPQRSTUVWXYZ234567 typed", "ABCDEFGHIJKL"),
    ("X-Station-Key: s3cr3t", "s3cr3t"),
])
def test_secrets_are_hidden_before_a_line_is_kept(buffer, line, secret):
    own, log = buffer
    log.warning(line)
    kept = own.read()["entries"][0]["message"]
    assert secret not in kept
    assert logbuffer.HIDDEN in kept


def test_harmless_lines_stay_as_they_are():
    for line in ("ICON-D2 run 2026121306 fetched, 48 files", "GET /e/test-con-paris 200", "Rate limiter pruned 3 idle clients"):
        assert logbuffer.redact(line) == line


def test_stdout_keeps_its_level_while_the_buffer_gets_debug(monkeypatch):
    """A console handler on the root (as basicConfig makes it) still shows
    INFO up after install(); the app's DEBUG lines reach the buffer only."""
    root = logging.getLogger()
    console_text = io.StringIO()
    console = logging.StreamHandler(console_text)
    own = logbuffer.BufferHandler()
    monkeypatch.setattr(logbuffer, "handler", own)
    monkeypatch.setattr(root, "level", logging.INFO)
    root.addHandler(console)
    try:
        logbuffer.install()
        logbuffer.install()  # twice is harmless
        assert root.handlers.count(own) == 1
        assert console.level == logging.INFO
        log = logging.getLogger("app.logtest.debug")
        log.debug("only in the buffer")
        log.info("in both")
        assert "only in the buffer" not in console_text.getvalue()
        assert "in both" in console_text.getvalue()
        assert [e["message"] for e in own.read()["entries"]][:2] == ["in both", "only in the buffer"]
    finally:
        root.removeHandler(console)
        root.removeHandler(own)


def test_only_the_admin_reads_the_logs():
    client = TestClient(app)
    assert client.get("/admin/api/logs").status_code == 401
    auth.set_password("admin", "correct horse battery")
    assert client.post("/admin/api/login", json={"password": "correct horse battery"}, headers=W).status_code == 200
    logging.getLogger("app.logtest.api").warning("Seen by the admin, token=abc")
    data = client.get("/admin/api/logs", params={"level": "WARNING", "q": "seen by the admin"}).json()
    assert [e["message"] for e in data["entries"]] == ["Seen by the admin, token=[hidden]"]
    assert set(data["counts"]) == {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
    assert "app.logtest.api" in data["loggers"]


@pytest.mark.parametrize("line, kept", [
    ("Refresh of om:forecast:icon_d2:48.210:16.370:84:unconfirmed failed", "Refresh of om:forecast:icon_d2:48.2:16.4:84:unconfirmed failed"),
    ("url: /v1/forecast?latitude=48.2101&longitude=-16.3702&hours=3", "url: /v1/forecast?latitude=48.2&longitude=-16.4&hours=3"),
    ("Forecast for point 48.21° N, 16.37° E unavailable", "Forecast for point 48.2° N, 16.4° E unavailable"),
    ("Widget long range for 48.210,-16.370 failed", "Widget long range for 48.2,-16.4 failed"),
    ("climate normals 48.21_16.37: 90 days", "climate normals 48.2_16.4: 90 days"),
    ("took 12.345 s, 3 files", "took 12.345 s, 3 files"),
])
def test_places_are_rounded(line, kept):
    assert logbuffer.redact(line) == kept


def test_stdout_goes_through_redact_too(monkeypatch):
    root = logging.getLogger()
    text = io.StringIO()
    console = logging.StreamHandler(text)
    console.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    own = logbuffer.BufferHandler()
    monkeypatch.setattr(logbuffer, "handler", own)
    root.addHandler(console)
    try:
        logbuffer.install()
        try:
            raise ValueError("/v1/forecast?latitude=48.2101&apikey=abc123")
        except ValueError:
            logging.getLogger("app.logtest.out").exception("No answer")
        assert text.getvalue().startswith("ERROR No answer")
        assert "abc123" not in text.getvalue() and "48.2101" not in text.getvalue()
        assert "latitude=48.2&" in text.getvalue()
    finally:
        root.removeHandler(console)
        root.removeHandler(own)
