import json

import pytest
from fluid_quality_check import assess_contamination


@pytest.fixture
def evidence():
    return {
        "sample": {"methane": 0.66, "C7+": 0.34},
        "sample_source": "bottle A",
        "sample_basis": "mole",
        "mechanism": "known_additive",
        "contaminant": {"methane": 0.1, "C7+": 0.9},
        "contaminant_basis": "mole",
        "contaminant_source": "filtrate B",
        "fraction": 0.2,
        "fraction_low": 0.1,
        "fraction_high": 0.3,
        "fraction_basis": "mole",
        "fraction_source": "blend record C",
    }


@pytest.mark.parametrize("basis", ["mole", "mass"])
def test_recovers_known_blend_and_bounds(evidence, basis):
    for key in ("sample_basis", "contaminant_basis", "fraction_basis"):
        evidence[key] = basis
    result = assess_contamination(**evidence)
    assert result["status"] == "candidate_for_review"
    scenarios = result["scenarios"]
    assert scenarios["nominal"]["composition"] == pytest.approx(
        {"methane": 0.8, "C7+": 0.2}
    )
    assert scenarios["nominal"]["amplification"] == pytest.approx(1.25)
    for row in scenarios.values():
        f = row["fraction"]
        for key, x in row["composition"].items():
            assert (1 - f) * x + f * evidence["contaminant"][key] == pytest.approx(
                evidence["sample"][key]
            )
    assert result["component_bounds"]["methane"] == pytest.approx(
        {"min": 0.65 / 0.9, "max": 0.9}
    )
    assert result["component_bounds"]["C7+"] == pytest.approx(
        {"min": 0.1, "max": 0.25 / 0.9}
    )
    assert json.loads(json.dumps(result, allow_nan=False))["raw_evidence"] == evidence
    evidence["sample"]["C7+"] = 0
    assert result["raw_evidence"]["sample"]["C7+"] == 0.34


@pytest.mark.parametrize(
    "change, reason",
    [
        ({"mechanism": "phase_loss"}, "not a confirmed"),
        ({"mechanism": "suspected"}, "not a confirmed"),
        ({"contaminant": None}, "complete composition"),
        ({"fraction_source": "  "}, "fraction_source"),
        ({"sample_source": ""}, "sample_source"),
        ({"contaminant_source": None}, "contaminant_source"),
        ({"fraction_basis": "mass"}, "bases"),
        ({"contaminant_basis": "volume"}, "bases"),
        ({"fraction_high": 1}, "fraction_high"),
        ({"fraction_low": -0.1}, "fraction_low"),
        ({"fraction_low": None}, "fraction_low"),
        ({"fraction": 0.31}, "fraction_high"),
        ({"fraction": float("inf")}, "fraction_low"),
        ({"fraction_low": False}, "fraction_low"),
        ({"sample": {"methane": 0.6, "C7+": 0.3}}, "unity"),
        ({"sample": {"methane": float("nan")}}, "invalid fraction"),
        ({"contaminant": {"methane": -0.01, "C7+": 1.01}}, "invalid fraction"),
        ({"contaminant": {"C8+": 1.0}}, "slates differ"),
        ({"sample": {"methane": 0.9, "Methane": 0.1}}, "duplicate"),
        ({"sample": {"carbon dioxide": 0.9, "CO2": 0.1}}, "duplicate"),
        ({"fraction_high": 0.4}, "high: C7+"),
    ],
)
def test_rejection_withholds_all_candidates(evidence, change, reason):
    evidence.update(change)
    result = assess_contamination(**evidence)
    assert result["status"] == "rejected"
    assert reason in " ".join(result["reasons"])
    assert not result["scenarios"] and not result["component_bounds"]
    assert result["raw_evidence"]["mechanism"] == evidence["mechanism"]
    json.dumps(result, allow_nan=False)


def test_exact_depletion_allowed_but_no_trace_clipping(evidence):
    evidence.update(sample={"methane": 0.73, "C7+": 0.27}, fraction_low=0)
    report = assess_contamination(**evidence)
    assert report["scenarios"]["high"]["composition"]["C7+"] == 0
    assert report["scenarios"]["low"]["composition"] == evidence["sample"]
    evidence["sample"]["C7+"] = 0.26999999999999996
    assert assess_contamination(**evidence)["status"] == "rejected"


def test_no_contamination_inferred_from_slate():
    report = assess_contamination(
        {"nitrogen": 0.1, "methane": 0.9},
        sample_source="bottle D",
        sample_basis="mole",
        mechanism="unknown",
    )
    assert report["status"] == "rejected"
    assert report["raw_evidence"]["fraction"] is None
    assert not report["scenarios"]
