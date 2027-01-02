"""The admin's "Test the connection" (app/instance.test_models), offline."""

from __future__ import annotations

from app.cons import instance
from app.providers import chain, openmeteo


def test_each_model_says_whether_it_answered(monkeypatch):
    def fake_get(self, model_id):
        if model_id == "gfs":
            self.problems.append("NOAA GFS unavailable")
            return None
        return {"by_hour": {i: None for i in range(24)}}

    monkeypatch.setattr(chain._Fetcher, "get", fake_get)
    monkeypatch.setattr(openmeteo, "model_health", lambda model: {"run": "2026-11-29T12:00:00+00:00", "run_age_h": 6.0, "status": "ok", "why": ""})
    out = instance.test_models(["ecmwf_ifs", "gfs", "no-such-model"], 53.56, 9.98)
    rows = {r["id"]: r for r in out["models"]}
    assert set(rows) == {"ecmwf_ifs", "gfs"}
    assert rows["ecmwf_ifs"]["ok"] and rows["ecmwf_ifs"]["hours"] == 24
    assert not rows["gfs"]["ok"] and rows["gfs"]["why"]
    assert out["all_ok"] is False
