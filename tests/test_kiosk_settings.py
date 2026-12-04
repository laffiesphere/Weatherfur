"""The info kiosk's units, set per event in the admin, and its data credit."""

from app import events, service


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


def test_unknown_kiosk_values_are_dropped_not_fatal():
    event = events._parse_event(_raw(kiosk={"units": "K", "wind": "kn", "clock": 7}))  # noqa: SLF001
    assert event.to_dict()["kiosk"] == {"wind": "kn"}
    assert events._parse_event(_raw(kiosk="F")).to_dict()["kiosk"] == {}  # noqa: SLF001
    assert events._parse_event(_raw()).to_dict()["kiosk"] == {}  # noqa: SLF001


def test_a_metar_now_is_credited_after_dwd():
    texts = [c["text"] for c in service.credits(None, {"source": "noaa", "id": "KORD"})]
    assert texts == ["Deutscher Wetterdienst (DWD)", service.METAR_CREDIT["text"]]
    assert [c["text"] for c in service.credits(None, {"source": "dwd"})] == ["Deutscher Wetterdienst (DWD)"]
