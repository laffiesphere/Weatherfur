"""config.json: the typed settings, the data directory, versions, and the CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app import cli, config
from app.config import CONFIG_VERSION, Settings, build, load_settings


def test_a_value_of_the_wrong_type_keeps_its_default_and_is_reported():
    report = {}
    settings = build({"capacity": {"busy_at": "lots", "crowded_at": 90}}, report)
    assert settings.capacity.busy_at == 40
    assert settings.capacity.crowded_at == 90
    assert any("capacity.busy_at" in p for p in report["problems"])


def test_numbers_written_as_strings_are_read_as_numbers():
    assert build({"capacity": {"busy_at": "55"}}).capacity.busy_at == 55


def test_unknown_keys_are_reported_and_comments_are_not():
    report = {}
    build({"colour": "blue", "_readme": ["a comment"], "site": {"nmae": "x"}}, report)
    assert report["unknown"] == ["colour", "site.nmae"]


def test_a_dict_setting_is_merged_onto_its_defaults():
    weights = build({"fsi": {"weights": {"wind": 0.2}}}).fsi.weights
    assert weights["wind"] == 0.2
    assert weights["precipitation"] == Settings().fsi.weights["precipitation"]


def test_a_block_that_is_not_an_object_is_refused():
    report = {}
    settings = build({"site": "Weatherfur"}, report)
    assert settings.site.name == "Weatherfur"
    assert any("site" in p for p in report["problems"])


def test_an_old_config_is_migrated_and_a_newer_one_is_flagged():
    report = {}
    assert build({}, report).config_version == CONFIG_VERSION
    assert report["migrated"]
    report = {}
    build({"config_version": CONFIG_VERSION + 1}, report)
    assert any("newer" in w for w in report["warnings"])


def test_the_bundled_config_has_no_problems():
    report = {}
    load_settings(config.DEFAULT_CONFIG_PATH, report)
    assert not report.get("problems") and not report.get("unknown")


def test_unreadable_json_falls_back_to_defaults(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{ not json", encoding="utf-8")
    report = {}
    settings = load_settings(path, report)
    assert settings.site.name == Settings().site.name
    assert report["problems"]


# ---------------------------------------------------------------- data directory


def test_the_data_directory_wins_over_the_bundled_files(tmp_path, monkeypatch):
    monkeypatch.delenv("EFW_CONFIG", raising=False)
    monkeypatch.setenv("EFW_DATA_DIR", str(tmp_path))
    assert config.config_path() == config.DEFAULT_CONFIG_PATH  # nothing there yet
    assert config.resolve_file("events.json") == config.ROOT / "events.json"

    (tmp_path / "config.json").write_text(json.dumps({"site": {"name": "Own"}}), encoding="utf-8")
    (tmp_path / "events.json").write_text('{"events": []}', encoding="utf-8")
    assert config.config_path() == tmp_path / "config.json"
    assert load_settings().site.name == "Own"
    assert config.resolve_file("events.json") == tmp_path / "events.json"


def test_efw_config_wins_over_everything(tmp_path, monkeypatch):
    explicit = tmp_path / "elsewhere.json"
    monkeypatch.setenv("EFW_CONFIG", str(explicit))
    monkeypatch.setenv("EFW_DATA_DIR", str(tmp_path))
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    assert config.config_path() == explicit


# ---------------------------------------------------------------- cli


def test_init_seeds_a_data_directory_and_keeps_what_is_there(tmp_path, capsys):
    assert cli.main(["init", str(tmp_path)]) == 0
    assert (tmp_path / "config.json").exists() and (tmp_path / "events.json").exists()
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    assert cli.main(["init", str(tmp_path)]) == 0
    assert (tmp_path / "config.json").read_text(encoding="utf-8") == "{}"
    assert "kept" in capsys.readouterr().out


def test_check_passes_the_bundled_files(capsys):
    code = cli.main(["check", "--config", str(config.DEFAULT_CONFIG_PATH),
                     "--events", str(config.ROOT / "events.json")])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "nfc-2027: sample: not a partner" in out


def test_check_says_where_a_model_does_not_reach(tmp_path, capsys):
    warsaw = _meet("meet-warsaw", 52.2125, 20.997, {"forecast": ["icon_d2", "icon_eu"]})
    code = cli.main(["check", "--config", str(config.DEFAULT_CONFIG_PATH),
                     "--events", str(_events(tmp_path, warsaw))])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "meet-warsaw: icon_d2 skipped: outside the DWD ICON-D2 domain" in out


def _events(tmp_path, *entries):
    path = tmp_path / "events.json"
    path.write_text(json.dumps({"events": list(entries)}), encoding="utf-8")
    return path


def _meet(slug, lat, lon, sources=None):
    entry = {"slug": slug, "name": slug, "kind": "meet", "start": "2027-01-10T12:00",
             "end": "2027-01-10T16:00", "location": {"latitude": lat, "longitude": lon}}
    if sources is not None:
        entry["sources"] = sources
    return entry


def test_check_fails_on_a_chain_that_covers_nothing(tmp_path, capsys):
    # ICON-D2 alone, in Warsaw.
    path = _events(tmp_path, _meet("warsaw", 52.23, 21.01, {"forecast": ["icon_d2"], "probability": ["ecmwf_ens"]}))
    code = cli.main(["check", "--config", str(config.DEFAULT_CONFIG_PATH), "--events", str(path)])
    out = capsys.readouterr().out
    assert code == 1
    assert "no model of its chain covers" in out


def test_check_reports_a_typo_in_a_chain_and_a_broken_entry(tmp_path, capsys):
    path = _events(
        tmp_path,
        _meet("typo", 53.5, 10.0, {"forecast": ["icon_eu_typo"]}),
        {"slug": "Bad Slug", "start": "2027-01-01"},
    )
    code = cli.main(["check", "--config", str(config.DEFAULT_CONFIG_PATH), "--events", str(path)])
    out = capsys.readouterr().out
    assert code == 1
    assert "icon_eu_typo" in out and "bad slug" in out


def test_check_warns_about_deterministic_rain_without_an_ensemble(tmp_path, capsys):
    path = _events(tmp_path, _meet("det", 53.5, 10.0, {"forecast": ["icon_eu"]}))
    cli.main(["check", "--config", str(config.DEFAULT_CONFIG_PATH), "--events", str(path)])
    assert "count as certain" in capsys.readouterr().out


def test_schema_is_json_schema(capsys):
    assert cli.main(["schema"]) == 0
    schema = json.loads(capsys.readouterr().out)
    assert schema["title"] == "Settings"
    assert "sources" in schema["properties"]
