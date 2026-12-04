"""static/regimes.json (tools/build_regimes.py): complete, and the right way up."""

import json
from pathlib import Path

DATA = json.loads((Path(__file__).resolve().parent.parent / "static" / "regimes.json").read_text())


def _at(values, lat, lon):
    j = round((lat - DATA["lat"][0]) / (DATA["lat"][1] - DATA["lat"][0]) * (DATA["ny"] - 1))
    i = round((lon - DATA["lon"][0]) / (DATA["lon"][1] - DATA["lon"][0]) * (DATA["nx"] - 1))
    return values[j * DATA["nx"] + i]


def test_every_regime_has_its_fields():
    for season in ("cold", "warm"):
        assert set(DATA["seasons"][season]) == {"nao_plus", "nao_minus", "blocking", "atlantic_ridge"}
        for field in DATA["seasons"][season].values():
            for key in "ptr":
                assert len(field[key]) == DATA["nx"] * DATA["ny"] and all(isinstance(v, int) for v in field[key])


def test_the_westerlies_blow_in_nao_plus_and_not_in_nao_minus():
    for season in DATA["seasons"].values():
        gap = {name: _at(f["p"], 37.5, -25) - _at(f["p"], 65, -20) for name, f in season.items()}
        assert gap["nao_plus"] > 150  # 0.1 hPa: Azores well over Iceland
        assert gap["nao_minus"] < gap["nao_plus"] / 3
        assert _at(season["blocking"]["p"], 62.5, 15) > _at(season["nao_plus"]["p"], 62.5, 15) + 100
