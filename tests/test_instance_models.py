"""An instance's own area and models (2026-11-24): the catalogue's new
models, the area's limits, the data estimate, the chain as the default, and
the furcasters' switch."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.cons import instance
from app.main import app
from app.providers import catalogue, chain, health, usage
from app.providers import sources as provider_sources
from tests.test_admin import W, admin_client

BERLIN = (51.5, 12.0, 53.5, 15.0)
CHAIN = {"forecast": [{"model": "arome_france", "until_h": 45}, "gfs"], "probability": ["gefs"]}


def test_new_models_are_in_the_catalogue():
    models = catalogue.models()
    for model_id in ("gfs", "gefs", "arpege_europe", "arpege_world", "arome_france", "arome_france_hd",
                     "ukmo_global", "ukmo_ukv", "mogreps_g", "mogreps_uk"):
        assert model_id in models
    assert models["gefs"].members == 31
    assert models["arome_france"].covers(52.52, 13.40)[0]  # AROME reaches Berlin
    assert not models["arome_france"].covers(52.23, 21.0)[0]  # but not Warsaw


def test_the_chain_warns_about_thin_ensembles_and_missing_variables():
    parsed = provider_sources.parse({"forecast": ["arome_france_hd"], "probability": ["mogreps_uk"]})
    text = " ".join(parsed.warnings())
    assert "only 3 members" in text
    assert "cloud cover" in text
    filled = provider_sources.parse({"forecast": ["arome_france_hd"], "fill": ["arome_france"], "probability": ["gefs"]})
    assert not any("no fill model" in w for w in filled.warnings())


def test_each_area_is_capped_but_a_big_share_of_a_domain_is_no_refusal():
    with pytest.raises(instance.InstanceError):
        instance.review((30, -20, 70, 40), ["gfs"], None)  # beyond the cap
    # 2026-11-30: more than half of ICON-D2's domain only marks the tile.
    review = instance.review((40, -10, 54, 10), ["icon_d2"], {"forecast": ["icon_d2"]})
    assert not review["problems"]
    assert next(m for m in review["models"] if m["id"] == "icon_d2")["too_much_of_domain"]
    assert not instance.review(BERLIN, ["icon_d2"], {"forecast": ["icon_d2"]})["problems"]


CHICAGO = (40.0, -90.0, 44.0, -85.0)


def test_several_areas():
    both = instance.review([BERLIN, CHICAGO], ["icon_d2", "gfs"], {"forecast": ["icon_d2", "gfs"]})
    assert both["areas"] == [list(BERLIN), list(CHICAGO)] and both["area"] == list(BERLIN)
    assert both["area_km2"] == round(usage.area_km2(BERLIN) + usage.area_km2(CHICAGO))
    rows = {m["id"]: m for m in both["models"]}
    assert rows["gfs"]["coverage"] == "full"
    assert rows["icon_d2"]["coverage"] == "partial" and "1 of the 2 areas" in rows["icon_d2"]["why"]
    assert rows["arome_france"]["coverage"] == "partial"
    assert rows["ukmo_ukv"]["coverage"] == "none"
    # A server-side cut counts the cells of every box.
    gfs = catalogue.get("gfs")
    assert usage.native_cost(gfs, [BERLIN, CHICAGO])["cells"] == usage.native_cost(gfs, BERLIN)["cells"] + usage.native_cost(gfs, CHICAGO)["cells"]
    # Each box keeps the cap, and says which one is wrong.
    with pytest.raises(instance.InstanceError, match="Area 2"):
        instance.review([BERLIN, (30, -20, 70, 40)], ["gfs"], None)
    with pytest.raises(instance.InstanceError):
        instance.review([BERLIN] * (instance.MAX_AREAS + 1), ["gfs"], None)
    saved = instance.save([BERLIN, CHICAGO], ["gfs"], {"forecast": ["gfs"]}, furcasters_may_switch=True,
                          venue={"name": "Rosemont", "latitude": 41.98, "longitude": -87.86})
    assert saved["areas"] == [list(BERLIN), list(CHICAGO)] and saved["area"] == list(BERLIN)
    assert instance.areas() == [BERLIN, CHICAGO] and instance.is_set_up()
    # A furcaster's switch and the admin's undo keep every box.
    instance.switch_chain({"forecast": ["gfs"]}, by="furcaster Laffie")
    assert instance.areas() == [BERLIN, CHICAGO]
    instance.undo(0, by="admin")
    assert instance.areas() == [BERLIN, CHICAGO]


def test_a_setting_saved_with_one_area_still_reads():
    from app import content
    import json

    content.set_meta(instance.KEY, json.dumps({"area": list(BERLIN), "allowed": ["gfs"], "sources": {"forecast": ["gfs"]}}))
    instance._reload(force=True)
    assert instance.areas() == [BERLIN] and instance.is_set_up()


def test_the_review_says_why_instead_of_answering_422(monkeypatch):
    from app.providers import openmeteo

    monkeypatch.setattr(openmeteo, "meta_of", lambda model: None)
    client = admin_client()
    body = {"areas": [list(BERLIN), [30, -20, 70, 40]], "allowed": ["gfs"], "sources": {"forecast": ["gfs"]}}
    got = client.post("/admin/api/instance/review", json=body, headers=W)
    assert got.status_code == 200 and got.json()["invalid"] and "too large" in got.json()["problems"][0]
    body["areas"] = [list(BERLIN), list(CHICAGO)]
    assert client.put("/admin/api/instance", json=body, headers=W).status_code == 200
    assert client.get("/admin/api/instance").json()["current"]["areas"] == [list(BERLIN), list(CHICAGO)]


def test_a_chain_may_only_use_allowed_models():
    review = instance.review(BERLIN, ["gfs"], {"forecast": ["icon_d2"]})
    assert any("not allowed" in p for p in review["problems"])


def test_a_server_side_crop_grows_with_the_area_and_a_whole_domain_does_not():
    gfs, d2 = catalogue.get("gfs"), catalogue.get("icon_d2")
    small, large = (52, 13, 53, 14), (50, 10, 55, 17)
    assert usage.native_cost(gfs, small)["mb_per_run"] < usage.native_cost(gfs, large)["mb_per_run"]
    assert usage.native_cost(gfs, small)["mb_per_run"] < 1  # a few kB per step
    assert usage.native_cost(d2, small)["mb_per_run"] == usage.native_cost(d2, large)["mb_per_run"] == 350
    est = usage.estimate(BERLIN, ["gfs", "gefs"], 2)
    assert est["openmeteo"]["calls_per_day"] == 16  # 4 runs a day, 2 models, 2 places


def test_the_saved_chain_becomes_the_default(monkeypatch):
    assert chain.default_sources().mosmix_only
    instance.save(BERLIN, ["arome_france", "gfs", "gefs"], CHAIN, furcasters_may_switch=False)
    assert chain.default_sources().models() == ["arome_france", "gfs", "gefs"]
    assert instance.history()[0]["by"] == "admin"


def test_furcasters_switch_only_when_allowed_and_the_admin_can_put_it_back():
    instance.save(BERLIN, ["arome_france", "gfs", "gefs"], CHAIN, furcasters_may_switch=False)
    with pytest.raises(instance.InstanceError):
        instance.switch_chain({"forecast": ["gfs"]}, by="furcaster Laffie")
    instance.save(BERLIN, ["arome_france", "gfs", "gefs"], CHAIN, furcasters_may_switch=True)
    with pytest.raises(instance.InstanceError):
        instance.switch_chain({"forecast": ["icon_d2"]}, by="furcaster Laffie")  # not allowed
    instance.switch_chain({"forecast": ["gfs", "arome_france"], "probability": ["gefs"]}, by="furcaster Laffie", note="test")
    assert chain.default_sources().forecast[0].model == "gfs"
    instance.undo(0, by="admin")
    assert chain.default_sources().forecast[0].model == "arome_france"


def test_the_admin_and_the_desk_speak_it_over_http(monkeypatch):
    from app.providers import openmeteo

    monkeypatch.setattr(openmeteo, "meta_of", lambda model: None)  # no network in tests
    client = admin_client()
    got = client.get("/admin/api/instance").json()
    assert got["set_up"] is False and len(got["suggested_area"]) == 4
    body = {"area": list(BERLIN), "allowed": ["arome_france", "gfs", "gefs"], "sources": CHAIN, "furcasters_may_switch": True}
    saved = client.put("/admin/api/instance", json=body, headers=W)
    assert saved.status_code == 200, saved.text
    assert saved.json()["set_up"] is True
    assert client.get("/admin/api/instance/health").json()["models"]

    desk = TestClient(app)
    auth.set_password("furcaster", "fluffy tail 2027")
    assert desk.post("/furcaster/api/login", json={"password": "fluffy tail 2027"}, headers=W).status_code == 200
    view = desk.get("/furcaster/api/models").json()
    assert view["may_switch"] and [m["id"] for m in view["models"]] == ["arome_france", "gfs", "gefs"]
    switched = desk.put("/furcaster/api/models", json={"sources": {"forecast": ["gfs"]}, "author": "Laffie"}, headers=W)
    assert switched.status_code == 200, switched.text
    assert switched.json()["history"][0]["by"] == "furcaster Laffie"


def test_health_says_failing_after_a_failed_fetch():
    model = catalogue.get("mosmix")
    health.record("mosmix", False, "DWD 503")
    assert health.model_health(model, meta=None)["status"] == "failing"
    health.record("mosmix", True)
    assert health.model_health(model, meta=None)["status"] != "failing"


def test_the_ukv_domain_is_its_projected_rectangle_not_its_box():
    ukv = catalogue.get("ukmo_ukv")
    assert ukv.covers(53.55, 10.0)[0]  # Hamburg
    assert not ukv.covers(52.52, 13.40)[0]  # Berlin: inside the box, outside the grid
    assert not ukv.covers(48.14, 11.58)[0]  # Munich
    assert ukv.covers(51.5, -0.12)[0]
    assert usage.coverage(ukv, BERLIN)[0] == "none"
    assert len(catalogue.outline(ukv)) == 96


VENUE = {"name": "Estrel Berlin", "latitude": 52.473, "longitude": 13.459, "image": ""}


def test_the_venue_must_lie_in_the_area():
    # The hub is opt-out (2026-11-25): listed without a venue too.
    plain = instance.save(BERLIN, ["gfs"], {"forecast": ["gfs"]}, furcasters_may_switch=False)
    assert plain["hub"]["listed"] is True and plain["venue"] is None
    with pytest.raises(instance.InstanceError):
        instance.save((47, 5, 49, 8), ["gfs"], {"forecast": ["gfs"]}, furcasters_may_switch=False, venue=VENUE)
    with pytest.raises(instance.InstanceError):
        instance.save(BERLIN, ["gfs"], {"forecast": ["gfs"]}, furcasters_may_switch=False,
                      venue={**VENUE, "image": "https://elsewhere.example/x.png"})
    saved = instance.save(BERLIN, ["gfs"], {"forecast": ["gfs"]}, furcasters_may_switch=True, venue=VENUE, hub_listed=True)
    assert saved["venue"]["name"] == "Estrel Berlin" and saved["hub"]["listed"]
    # A furcaster's switch keeps the venue and the hub choice.
    instance.switch_chain({"forecast": ["gfs"]}, by="furcaster Laffie")
    assert instance.venue()["name"] == "Estrel Berlin" and instance.hub_listed()
    assert instance.suggested_area() == instance.area_around(52.473, 13.459)


def test_the_manifest_lists_the_instance_until_the_admin_opts_out():
    client = TestClient(app)
    first = client.get("/api/v1/manifest").json()
    assert first["listed"] is True and first["venue"] is None
    instance.save(BERLIN, ["gfs"], {"forecast": ["gfs"]}, furcasters_may_switch=False, venue=VENUE)
    body = client.get("/api/v1/manifest").json()
    assert body["listed"] is True and body["venue"]["name"] == "Estrel Berlin"
    assert all("sample" not in e for e in body["events"])
    # Feedback totals stay home unless the admin shares them (2026-12-13).
    assert all("feedback" not in e for e in body["events"]) and not instance.hub_shares_feedback()
    instance.save(BERLIN, ["gfs"], {"forecast": ["gfs"]}, furcasters_may_switch=False, hub_listed=False)
    assert client.get("/api/v1/manifest").json() == {"listed": False}
    # Saving again without saying keeps the opt-out.
    instance.save(BERLIN, ["gfs"], {"forecast": ["gfs"]}, furcasters_may_switch=False)
    assert client.get("/api/v1/manifest").json() == {"listed": False}


def test_the_nav_carries_the_discord_link():
    assert TestClient(app).get("/api/nav").json()["discord_url"].startswith("https://discord.gg/")


def test_the_venue_remembers_the_event_it_was_picked_from():
    # 2026-11-28: the admin picks the venue from its events.
    saved = instance.save(BERLIN, ["gfs"], {"forecast": ["gfs"]}, furcasters_may_switch=False,
                          venue={**VENUE, "event": "ef31"})
    assert saved["venue"]["event"] == "ef31"
    typed = instance.save(BERLIN, ["gfs"], {"forecast": ["gfs"]}, furcasters_may_switch=False, venue=VENUE)
    assert "event" not in typed["venue"]


def test_the_hub_toggle_keeps_everything_else_and_reads_are_recorded(monkeypatch):
    from app.hub import hublink

    saved = instance.save(BERLIN, ["gfs"], {"forecast": ["gfs"]}, furcasters_may_switch=False, venue=VENUE)
    instance.set_hub_listed(False)
    assert not instance.hub_listed() and instance.raw()["allowed"] == saved["allowed"]
    assert instance.raw()["venue"]["name"] == "Estrel Berlin"
    instance.set_hub_listed(True)
    assert instance.hub_listed()

    monkeypatch.setattr(hublink, "probe", lambda force=False: {"ok": True, "status": 200, "ms": 5})
    hublink._last_write["at"] = float("-inf")
    monkeypatch.setattr(hublink, "time", SimpleNamespace(monotonic=lambda: 30.0))  # booted just now
    client = TestClient(app)
    assert hublink.status()["status"] == "waiting"
    client.get("/api/v1/manifest", headers={"User-Agent": "Mozilla/5.0"})
    assert hublink.last_read() is None
    client.get("/api/v1/manifest", headers={"User-Agent": "Weatherfur/3.0 hub"})
    assert hublink.last_read()["listed"] is True
    assert hublink.status()["status"] == "ok"
    instance.set_hub_listed(False)
    assert hublink.status()["status"] == "off"


def test_sharing_feedback_is_its_own_switch():
    """Off by default; on, it survives the listing toggle, a save of the
    area and models, a furcaster's switch and an undo (2026-12-13)."""
    saved = instance.save(BERLIN, ["gfs"], {"forecast": ["gfs"]}, furcasters_may_switch=True, venue=VENUE)
    assert saved["hub"]["share_feedback"] is False and not instance.hub_shares_feedback()
    instance.save(BERLIN, ["gfs", "icon_d2"], {"forecast": ["gfs"]}, furcasters_may_switch=True)
    # History 0 now puts back a setting saved while sharing was off.
    assert instance.history()[0]["before"]["hub"]["share_feedback"] is False

    client = admin_client()
    answer = client.put("/admin/api/hublink", json={"share_feedback": True}, headers=W).json()
    assert answer["share_feedback"] is True and answer["share_feedback_since"] and answer["listed"] is True
    assert instance.raw()["hub"]["share_feedback_by"] == "admin"

    client.put("/admin/api/hublink", json={"listed": False}, headers=W)
    assert instance.hub_shares_feedback() and not instance.hub_listed()
    client.put("/admin/api/hublink", json={"listed": True}, headers=W)
    instance.undo(0, by="admin")  # an undo brings back models, not consent
    assert instance.raw()["allowed"] == ["gfs"] and instance.hub_shares_feedback()
    instance.switch_chain({"forecast": ["gfs"]}, by="furcaster Laffie")
    assert instance.hub_shares_feedback()
    assert client.get("/admin/api/instance").json()["current"]["hub"]["share_feedback"] is True

    # The area-and-models form may say so too; left out, it keeps the choice.
    body = {"areas": [list(BERLIN)], "allowed": ["gfs"], "sources": {"forecast": ["gfs"]}}
    assert client.put("/admin/api/instance", json={**body, "share_feedback": False}, headers=W).status_code == 200
    assert not instance.hub_shares_feedback()
    client.put("/admin/api/instance", json=body, headers=W)
    assert not instance.hub_shares_feedback()
    assert client.get("/admin/api/feedback").json()["share_feedback"] is False

