"""The adapter checks the basis and units, independently of Java availability."""

import json
import sys
from pathlib import Path

import pytest
from labyrinth_seal_study import read_case
from labyrinth_seal_study.__main__ import main

EXAMPLE = Path(__file__).parents[1] / "examples" / "synthetic.xml"


def changed(tmp_path, old, new):
    text = EXAMPLE.read_text(encoding="utf-8")
    assert text.count(old) == 1
    path = tmp_path / "case.xml"
    path.write_text(text.replace(old, new), encoding="utf-8")
    return path


def test_stationary_inputs_keep_meter_separate():
    case = read_case(EXAMPLE)
    assert case["blockers"] == []
    assert case["eos"] == "PR"
    assert case["mole_fractions"] == {"methane": 0.95, "CO2": 0.05}
    assert case["source_mol_percent_total"] == 100
    assert case["inlet_bara"] == pytest.approx(36.01325)
    assert case["outlet_bara"] == pytest.approx(33.01325)
    assert case["inlet_k"] == pytest.approx(315.15)
    assert case["method"] == "NEUMANN" and case["num_teeth"] == 6
    assert case["geometry_m"] == pytest.approx(
        {
            "shaft_diameter": 0.150,
            "radial_clearance": 0.00025,
            "tooth_pitch": 0.004,
            "tooth_height": 0.003,
            "tip_width": 0.0004,
        }
    )
    assert case["rotation"]["surface_roughness_m"] == pytest.approx(1.5e-6)
    assert case["orifice"]["orifice_diameter_mm"] == 20
    assert "mass_flow" not in case


def test_zero_gauge_custom_reference_and_optional_meter(tmp_path):
    source = EXAMPLE.read_text(encoding="utf-8")
    text = source.split("<Orifice>")[0] + "</SealSystemConfiguration>"
    path = tmp_path / "case.xml"
    content = text.replace(">32<", ">0<").replace(">PR<", ">SRK<")
    path.write_text(content, encoding="utf-8")
    case = read_case(path, reference_bara=0.98)
    assert case["orifice"] is None
    assert case["outlet_bara"] == 0.98
    assert case["inlet_bara"] == pytest.approx(35.98)
    assert case["blockers"] == []


@pytest.mark.parametrize("method", ["egli", "vermes", "kearton", "stodola", "neumann"])
def test_method_name_only_no_correlation_evaluation(tmp_path, method):
    case = read_case(changed(tmp_path, "neumann", method))
    assert case["method"] == method.upper()


@pytest.mark.parametrize(
    "old, new",
    [
        ("stator", "rotor"),
        ("<rpm>0", "<rpm>3600"),
        ("false", "true"),
        ("<inlet_swirl_ratio>0", "<inlet_swirl_ratio>0.4"),
    ],
)
def test_no_silent_stationary_substitution(tmp_path, old, new):
    case = read_case(changed(tmp_path, old, new))
    assert case["blockers"] and "stator" in case["blockers"][0]


@pytest.mark.parametrize(
    "old, new",
    [
        ('"95"', '"94"'),
        ('"95"', '"NaN"'),
        ('"5"', '"-5"'),
        ("CarbonDioxide", "METHANE"),
        ("CarbonDioxide", "UnmappedGas"),
        (">32<", ">35<"),
        (">32<", ">-2<"),
        (">42<", ">-273.15<"),
        (">0.25<", ">0<"),
        (">0.4<", ">4<"),
        (">6<", ">1.5<"),
        (">6<", ">0<"),
        ("neumann", "other"),
        ("false", "maybe"),
        ("<rpm>0", "<rpm>-1"),
        (">1.5<", ">-1<"),
        (">20<", ">40<"),
        ("<rpm>0</rpm>", ""),
        ("<rpm>", "<rpm>1</rpm><rpm>"),
        ("<rpm>", "<extra>1</extra><rpm>"),
        ("</Components>", ""),
        ("<SealSystemConfiguration>", "<!DOCTYPE x><SealSystemConfiguration>"),
    ],
)
def test_invalid_inputs_are_rejected(tmp_path, old, new):
    with pytest.raises(ValueError):
        read_case(changed(tmp_path, old, new))


def test_cli_eos_and_exit_status(tmp_path, monkeypatch, capsys):
    path = changed(tmp_path, ">PR<", ">REFPROP<")
    monkeypatch.setattr(sys, "argv", ["labyrinth_seal_study", str(path)])
    assert main() == 1
    data = json.loads(capsys.readouterr().out)
    assert data["eos"] == "REFPROP" and "REFPROP" in data["blockers"][0]
    monkeypatch.setattr(sys, "argv", ["labyrinth_seal_study", str(EXAMPLE)])
    assert main() == 0
    path.write_bytes(b" " * 65537)
    monkeypatch.setattr(sys, "argv", ["labyrinth_seal_study", str(path)])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2
