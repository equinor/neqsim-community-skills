import copy
import csv
import io
import json
import sys

import pytest
from dielectric_component_audit import __main__
from dielectric_component_audit import audit as screening


def record(ref, values, **changes):
    return {
        "ID": "1",
        "NAME": ref["name"],
        "CASnumber": ref["cas"],
        "InChIKey": ref["inchi_key"],
        "COMPTYPE": "other",
        "IONICCHARGE": "0",
        **dict(zip(screening.COEFFICIENTS, values, strict=True)),
        **changes,
    }


def write_table(path, rows, with_keys=True):
    fields = list(rows[0])
    if not with_keys:
        fields.remove("InChIKey")
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def test_raw_tables_aliases_and_identity(tmp_path, monkeypatch, capsys):
    cache = screening.read_cache()
    acetone, meg = cache["liquids"][0], cache["liquids"][-1]
    bad = (-19.2905, 29814.5, -0.019678, 0.013189, 0.031144)
    good = (-18.46, 16744, 0, 0, 0)
    water_curve = (-19.2905, 29814.5, -0.019678, 0.000132, -3.11e-7)
    neutral = record(acetone, bad)
    canonical = record(meg, good)
    alias = dict(canonical, NAME="MEGPVTsim18")
    water = dict(neutral, NAME="water", CASnumber="7732-18-5", InChIKey="")
    water.update(zip(screening.COEFFICIENTS, water_curve))
    copied = dict(water, NAME="unknown", CASnumber="0-0-0-0")
    ion = dict(neutral, NAME="anion", IONICCHARGE="-1")
    invalid = dict(neutral, DIELECTRICPARAMETER1="NaN")
    conflict = dict(neutral, InChIKey=meg["inchi_key"])
    standard = [neutral, canonical, alias, copied, water, ion, invalid, conflict]
    extended = [
        dict(canonical, NAME="MEGPVTsim18", DIELECTRICPARAMETER1=1000),
        canonical,
        dict(neutral, NAME="unreviewed alias"),
        dict(neutral, CASnumber="wrong"),
    ]
    write_table(tmp_path / "COMP.csv", standard)
    write_table(tmp_path / "COMP_EXT.csv", extended, with_keys=False)
    monkeypatch.setattr(sys, "argv", ["audit", "audit", str(tmp_path)])
    __main__.main()
    output = capsys.readouterr()
    rows = list(csv.DictReader(io.StringIO(output.out)))
    assert len(rows) == len(standard) + len(extended)
    assert float(rows[0]["epsilon_database"]) == pytest.approx(826674.562290515)
    assert float(rows[0]["epsilon_craft"]) == pytest.approx(18.03, abs=0.01)
    assert "review_against_craft" in rows[0]["flags"]
    assert rows[2]["flags"] == ""
    assert rows[3]["flags"] == "shares_water_curve"
    assert rows[4]["flags"] == ""
    assert rows[5]["identity"] == "ionic_row" and not rows[5]["epsilon_craft"]
    assert (
        "invalid_coefficients" in rows[6]["flags"] and not rows[6]["epsilon_database"]
    )
    assert rows[7]["identity"] == "identity_conflict" and not rows[7]["epsilon_craft"]
    assert rows[8]["identity"] == "reviewed_name_and_cas"
    assert {"differs_from_standard", "alias_curve_differs"} <= set(
        rows[8]["flags"].split("|")
    )
    assert rows[-2]["identity"] == "no_reviewed_structure"
    assert rows[-1]["identity"] == "identity_conflict"
    assert json.loads(output.err)["tables"]["COMP_EXT.csv"]["structure_matches"] == 2


def test_reference_temperature_identity_and_provenance():
    cache = screening.read_cache()
    assert len(screening.reference_index(cache)[1]) == 6
    for field, value in (("temperature_K", 298), ("xtb_version", "")):
        with pytest.raises(ValueError):
            screening.reference_index(dict(cache, **{field: value}))
    duplicate = copy.deepcopy(cache)
    duplicate["liquids"].append(duplicate["liquids"][0])
    with pytest.raises(ValueError, match="duplicate"):
        screening.reference_index(duplicate)
    pilot = copy.deepcopy(cache)
    pilot["liquids"][0].pop("measured")
    pilot["liquids"][0].pop("source")
    screening.reference_index(pilot)
    pilot["liquids"][0]["ambient_liquid"] = False
    with pytest.raises(ValueError, match="ambient liquid"):
        screening.reference_index(pilot)


def test_missing_column_is_reported(tmp_path):
    path = tmp_path / "COMP.csv"
    path.write_text("ID,NAME\n1,acetone\n")
    with pytest.raises(ValueError, match="missing columns"):
        list(screening.read_rows(path))


@pytest.mark.parametrize("charge", ["", "NaN", "?", "inf"])
def test_unknown_charge_is_separate_from_ionic_or_neutral(charge):
    assert (
        screening.charge_status({"COMPTYPE": "other", "IONICCHARGE": charge})
        == "invalid_charge"
    )


def test_generate_rejects_unreviewed_or_mismatched_structures(tmp_path, monkeypatch):
    pytest.importorskip("craft_epsilon")
    from dielectric_component_audit import predict as generator

    binary = tmp_path / "xtb"
    binary.touch()
    from subprocess import CompletedProcess

    monkeypatch.setattr(
        generator.subprocess,
        "run",
        lambda *args, **kw: CompletedProcess([], 0, "xtb version 6.7.1", ""),
    )
    item = screening.read_cache()["liquids"][0]
    for changed, error in [
        ({"ambient_liquid": False}, "confirm pure liquid"),
        ({"smiles": "CCO"}, "SMILES/InChIKey mismatch"),
    ]:
        with pytest.raises(ValueError, match=error):
            generator.generate(
                {"temperature_K": 298.15, "liquids": [dict(item, **changed)]}, binary
            )
    with pytest.raises(ValueError, match="298.15 K"):
        generator.generate({"temperature_K": 300.0, "liquids": [item]}, binary)
