"""The info kiosk's units, set per event in the admin, and its data credit."""

import re

import pytest

from app import events, service
from app.main import STATIC_DIR


def _raw(**extra):
    raw = {
        "slug": "kiosk-test",
        "name": "Kiosk test",
        "kind": "meet",
        "start": "2027-08-18",
        "end": "2027-08-18",
        "timezone": "America/Chicago",
        "location": {"latitude": 41.98, "longitude": -87.86},
    }
    raw.update(extra)
    return raw


def test_the_kiosk_units_are_read_and_carried_to_the_page():
    event = events._parse_event(_raw(kiosk={"units": "f", "wind": "MPH", "clock": "12"}))  # noqa: SLF001
    assert event.to_dict()["kiosk"] == {"units": "F", "wind": "mph", "clock": "12"}


def test_the_kiosk_can_be_the_simple_one():
    assert events._parse_event(_raw(kiosk={"view": "Simple"})).to_dict()["kiosk"] == {"view": "simple"}  # noqa: SLF001
    assert events._parse_event(_raw(kiosk={"view": "huge"})).to_dict()["kiosk"] == {}  # noqa: SLF001


def test_the_kiosk_keeps_its_arrangement_for_each_way_a_screen_stands():
    kiosk = {"landscape": "score, now|warnings,chart,days", "portrait": "chart,score,warnings"}
    assert events._parse_event(_raw(kiosk=kiosk)).to_dict()["kiosk"] == {  # noqa: SLF001
        "landscape": "score,now|warnings,chart,days", "portrait": "chart,score,warnings"}


@pytest.mark.parametrize("raw, columns, clean", [
    ("score,now", 2, "score,now,warnings"),  # the warnings can move, not go
    ("now,facts,hours|chart,score,score", 2, "now,hours,warnings|score"),  # each tile once
    ("score,<b>,radar|warnings", 2, "score|warnings"),
    ("score|chart,warnings", 1, "score,chart,warnings"),  # a standing screen has one column
    ("score|now|chart", 2, "score,warnings|now"),
    ("|chart", 2, "chart,warnings"),
    ("warnings", 2, ""),
    ("", 2, ""),
    (["score"], 2, ""),
])
def test_an_arrangement_is_cleaned(raw, columns, clean):
    assert events.kiosk_layout(raw, columns) == clean
    assert events.kiosk_layout(clean, columns) == clean


def test_the_page_and_the_server_know_the_same_blocks():
    script = (STATIC_DIR / "kiosk-layout.js").read_text(encoding="utf-8")
    tiles = re.search(r"const TILES = \{(.*?)\};", script).group(1)
    assert dict(re.findall(r"(\w+): '(\w+)'", tiles)) == events.KIOSK_BLOCKS
    for turn, preset in re.findall(r"(landscape|portrait): '([^']+)'", script):
        assert events.kiosk_layout(preset, 2 if turn == "landscape" else 1) == preset


def test_unknown_kiosk_values_are_dropped_not_fatal():
    event = events._parse_event(_raw(kiosk={"units": "K", "wind": "kn", "clock": 7}))  # noqa: SLF001
    assert event.to_dict()["kiosk"] == {"wind": "kn"}
    assert events._parse_event(_raw(kiosk="F")).to_dict()["kiosk"] == {}  # noqa: SLF001
    assert events._parse_event(_raw()).to_dict()["kiosk"] == {}  # noqa: SLF001


def test_a_metar_now_is_credited_after_dwd():
    texts = [c["text"] for c in service.credits(None, {"source": "noaa", "id": "KORD"})]
    assert texts == ["Deutscher Wetterdienst (DWD)", service.METAR_CREDIT["text"]]
    assert [c["text"] for c in service.credits(None, {"source": "dwd"})] == ["Deutscher Wetterdienst (DWD)"]
