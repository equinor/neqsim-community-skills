"""Assay checks use the bulk heavy cut, not the terminal plus alone."""

import sys
from types import SimpleNamespace

import pytest
from pseudocomponent_split import audit_heavy_end, prepare_lab_study


@pytest.fixture
def assay():
    return {
        "id": "A",
        "components": [
            {"name": "methane", "mole_fraction": 0.7},
            {
                "name": "C7",
                "kind": "tbp",
                "mole_fraction": 0.2,
                "molar_mass_kg_mol": 0.1,
                "density_g_cm3": 0.8,
            },
            {
                "name": "C8",
                "kind": "plus",
                "mole_fraction": 0.1,
                "molar_mass_kg_mol": 0.2,
                "density_g_cm3": 1.0,
            },
        ],
    }


def test_bulk_measurement_residuals_and_gaps(assay):
    report = audit_heavy_end(
        assay,
        reference_basis="15 C, 1 atm",
        targets={
            "density_g_cm3": {"value": 0.85, "tolerance": 0.01, "source": "table 1"}
        },
    )
    assert report["calculated"]["molar_mass_kg_mol"] == pytest.approx(0.04 / 0.3)
    density = report["checks"]["density_g_cm3"]
    assert density["error"] == pytest.approx(40 / 45 - 0.85)
    assert not density["within_tolerance"]
    assert report["requires_review"]
    assert "mole_fraction" in report["unchecked"]


def test_no_target_is_not_a_pass(assay):
    assert audit_heavy_end(assay, reference_basis="15 C", targets={})["requires_review"]


def test_unreviewed_sample_only_produces_hold(tmp_path, monkeypatch):
    from pseudocomponent_split.study import main

    study = {
        "fluid": {"characterization": {"plus_fraction_model": "Pedersen"}},
        "bulk_assay": {"reference_basis": "15 C", "targets": {}},
        "samples": [{"id": "<S1>"}],
    }
    toolkit = SimpleNamespace(
        load_study=lambda path: study, run_pipeline=pytest.fail, write_json=pytest.fail
    )
    monkeypatch.setitem(sys.modules, "pvt_study", toolkit)
    monkeypatch.setitem(
        sys.modules, "pvt_data", SimpleNamespace(validate_study=pytest.fail)
    )
    out = tmp_path / "case"
    monkeypatch.setattr(sys, "argv", ["study", "example.yaml", "--out", str(out)])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code != 0
    hold = out / "sample_review.html"
    assert list(out.iterdir()) == [hold]
    assert "&lt;S1&gt;: unresolved contamination" in hold.read_text(encoding="utf-8")


def test_reject_overlapping_plus_and_tbp(assay):
    assay["components"].reverse()
    with pytest.raises(ValueError, match="terminal"):
        audit_heavy_end(assay, reference_basis="15 C", targets={})


def test_lab_gate_preserves_inputs_and_requires_review(monkeypatch, assay):
    assay["sample_id"] = "S1"
    toolkit = SimpleNamespace(validate_study=lambda study: {"prepared_analysis": assay})
    monkeypatch.setitem(sys.modules, "pvt_data", toolkit)
    sample = {"id": "S1"}
    settings = {"plus_fraction_model": "Pedersen"}
    study = {"samples": [sample], "fluid": {"characterization": settings}}
    with pytest.raises(ValueError, match="unresolved"):
        prepare_lab_study(study, reference_basis="15 C", targets={})
    sample["contamination_review"] = {
        "disposition": "reviewed_correction",
        "evidence": "GC 1",
        "reviewer": "lab",
    }
    with pytest.raises(ValueError, match="correction_record"):
        prepare_lab_study(study, reference_basis="15 C", targets={})
    sample["contamination_review"]["disposition"] = "clean"
    with pytest.raises(ValueError, match="assay_review"):
        prepare_lab_study(study, reference_basis="15 C", targets={})
    sample["assay_review"] = "No bulk measurements; simulation only"
    with pytest.raises(ValueError, match="inconsistent heavy-end"):
        prepare_lab_study(
            study,
            reference_basis="15 C",
            targets={
                "mole_fraction": {"value": 0.4, "tolerance": 0.01, "source": "GC"}
            },
        )
    result = prepare_lab_study(study, reference_basis="15 C", targets={})
    assert result["samples"][0]["heavy_end_audit"]["requires_review"]
    assert "heavy_end_audit" not in sample
