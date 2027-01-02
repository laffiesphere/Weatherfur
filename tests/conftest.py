"""Shared test setup."""

from __future__ import annotations

import pytest

from app import auth, content, discord, ratelimit, store
from app.cons import events
from app.weather import observing, outages
from app.desk import furcasters
from app.signup import mail
from app.config import settings
from app.providers import openmeteo, recommend, spread


@pytest.fixture(autouse=True)
def _own_store(tmp_path, monkeypatch):
    """Every test gets an empty store of its own, never the instance's data/;
    the same for the passwords and the furcasters' warnings."""
    store.use(tmp_path / "store.sqlite")
    content.use(tmp_path / "admin.sqlite")
    auth.use(tmp_path / "auth.json")
    furcasters.use(tmp_path / "furcaster_warnings.json")
    # Never the instance's Discord: no button, no posts.
    discord.use({})
    # Nor its mail account: nothing is sent.
    mail.use({})
    auth.login_limiter.reset()
    # Every limiter starts empty: the API's shared one used to carry one test's
    # calls into the next, which then met a 429 that had nothing to do with it.
    ratelimit.reset_all()
    # An answer shared for a few seconds (events.shared) is not the next test's.
    events.clear_cache()
    monkeypatch.setenv("EFW_WORKER", "0")
    # No test asks NOAA or DWD's directory listing: no METARs, and every
    # DWD station is taken to publish reports (as before 2026-11-21).
    monkeypatch.setattr(settings.observing, "noaa", False)
    monkeypatch.setattr(observing, "poi_index", lambda: None)
    observing._failed.clear()
    observing._silent.clear()
    # No test asks Open-Meteo for the models' spread (tests/test_spread.py
    # switches it on, with answers of its own).
    monkeypatch.setattr(spread, "enabled", lambda: False)
    # The place's region would choose models from Open-Meteo: MOSMIX alone,
    # unless a test is about that (tests/test_recommend.py).
    monkeypatch.setattr(settings, "sources", {"forecast": ["mosmix"]})
    recommend.clear_cache()
    # Whatever the time is: no test runs in the busy minutes round the hour,
    # and none waits for a second try (tests/test_outages.py).
    monkeypatch.setattr(openmeteo, "_rush", lambda now=None: False)
    monkeypatch.setattr(openmeteo, "RETRY_S", 0)
    # A new run is waited for; what a page does meanwhile: tests/test_outages.py.
    monkeypatch.setattr(openmeteo, "NEW_RUN_WAIT_S", 5)
    # Nor does one test's used-up day pause the places of the next.
    openmeteo._day_count = (0.0, None, 0)
    outages.reset()
    yield
    # Counts of a token still in memory must not be written to the real
    # database when the process ends (app/apikeys/usage.py, atexit).
    ratelimit.reset_all()
    store.use(None)
    content.use(None)
    auth.use(None)
    furcasters.use(None)
    discord.use(None)
    mail.use(None)
