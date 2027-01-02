"""API tokens, the store (2027-01-02, ADR 0004). The counts: tests/test_api_token_counts.py;
how a request meets a token: tests/test_api_tokens.py."""

from __future__ import annotations

import logging

import pytest

from app import config, content, logbuffer
from app.apikeys import tokens
from app.config import settings

EMAIL = "dev-owner@example.org"


@pytest.fixture(autouse=True)
def _cold_cache():
    tokens.forget()
    yield
    tokens.forget()


def test_the_default_is_1000_and_has_an_environment_override(monkeypatch, tmp_path):
    assert config.Settings().api.token_daily_limit == 1000
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("EFW_TOKEN_DAILY_LIMIT", "40")
    assert config.load_settings(tmp_path / "config.json").api.token_daily_limit == 40
    monkeypatch.delenv("EFW_TOKEN_DAILY_LIMIT")
    (tmp_path / "config.json").write_text('{"api": {"token_daily_limit": 0}}', encoding="utf-8")
    report: dict = {}
    assert config.load_settings(tmp_path / "config.json", report).api.token_daily_limit == 1000
    assert report["problems"]


def test_the_database_holds_no_readable_token_or_email():
    token_id, token = tokens.create("Bot", purpose="A test", contact=EMAIL)
    dump = "\n".join(content._db().iterdump())
    assert token not in dump and token[3:] not in dump
    assert EMAIL not in dump and "dev-owner" not in dump
    row = content.get_token(token_id)
    assert row["hash"] == tokens.hash_token(token) and len(row["hash"]) == 64
    assert tokens.owner_contact(row) == EMAIL


def test_a_token_is_wf_and_random():
    _, one = tokens.create("A")
    _, two = tokens.create("B")
    assert one.startswith("wf_") and len(one) >= 3 + 43 and one != two


def test_find_knows_only_what_was_made():
    token_id, token = tokens.create("Bot")
    found = tokens.find(token)
    assert (found.id, found.name, found.active, found.limit) == (token_id, "Bot", True, 1000)
    assert tokens.find("wf_not-made") is None
    assert tokens.find("not-a-token") is None


def test_a_stopped_token_is_found_but_not_active_at_once():
    token_id, token = tokens.create("Bot")
    assert tokens.find(token).active  # now cached
    tokens.set_status(token_id, tokens.STOPPED)
    assert not tokens.find(token).active
    tokens.set_status(token_id, tokens.ACTIVE)
    assert tokens.find(token).active


def test_a_replaced_token_stops_the_old_one_at_once():
    token_id, old = tokens.create("Bot")
    assert tokens.find(old)
    new = tokens.replace(token_id)
    assert tokens.find(old) is None
    assert tokens.find(new).id == token_id


def test_a_limit_of_its_own_wins_over_the_default(monkeypatch):
    token_id, token = tokens.create("Small", limit=7)
    assert tokens.find(token).limit == 7
    tokens.set_limit(token_id, None)
    assert tokens.find(token).limit == settings.api.token_daily_limit
    with pytest.raises(ValueError):
        tokens.set_limit(token_id, 0)


def test_a_token_never_reaches_the_log(caplog):
    caplog.set_level(logging.DEBUG)
    _, token = tokens.create("Bot")
    tokens.find(token)
    assert token not in caplog.text
    assert token not in logbuffer.redact(f"token {token} sent")
    assert token not in logbuffer.redact(f"key_wf_{token[3:]}")
