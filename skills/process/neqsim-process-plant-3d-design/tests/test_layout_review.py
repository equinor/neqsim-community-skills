"""Exercise the mandatory layout handoff and fail-closed source reporting."""

import copy
import hashlib
import json

import pytest
from process_plant_3d_design import CHECKLIST, completeness, review_layout


def digest(value, compact=False):
    options = {"separators": (",", ":")} if compact else {}
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, allow_nan=False, **options).encode()
    ).hexdigest()


@pytest.fixture
def dataset():
    # Synthetic result shape, not a claim about any actual standard clause.
    study = {"project": {"id": "synthetic-gas", "facility_type": "onshore"}}
    source = {
        "kind": "project_requirement",
        "reference": "Synthetic project separation assumption",
        "access_status": "verified_full_text",
    }
    checks = [
        {
            "id": "escape-network-A",
            "status": "PASS",
            "source": {"kind": "software_model"},
            "evidence": {"exit_count": 2},
        },
        {"id": "rule-project", "status": "PASS", "source": source, "measured": 5.0},
        {
            "id": "rule-unverified",
            "status": "PASS",
            "source": {"kind": "standard", "reference": "metadata only"},
        },
        {"id": "rule-failed", "status": "FAIL", "source": source},
        {"id": "rule-missing", "status": "NOT_EVALUATED", "source": source},
        {"id": "rule-outside", "status": "NOT_APPLICABLE", "source": source},
    ]
    alternatives = [
        {
            "id": "SYN-1",
            "status": "INFEASIBLE",
            "checks": checks,
            "placements": [{"tag": "K-101", "x_m": 12.0, "y_m": 1.0}],
        },
        {"id": "SYN-2", "status": "INCOMPLETE", "checks": checks, "placements": []},
    ]
    return {
        "meta": {
            "schema_version": "plant_layout_dataset.v1",
            "study_fingerprint": digest(study, compact=True),
            "results_fingerprint": digest(alternatives),
        },
        "study": study,
        "alternatives": alternatives,
    }


def assess(dataset, alternative="SYN-1", fingerprint=None):
    return review_layout(
        dataset,
        study_fingerprint=fingerprint or dataset["meta"]["study_fingerprint"],
        alternative_id=alternative,
    )


def test_layout_is_required_in_default_completeness():
    status = {item: "done" for item in CHECKLIST if item != "layout_review"}
    assert completeness(status)["unanswered"] == ["layout_review"]
    status["layout_review"] = "not_applicable: omitted"
    assert not completeness(status)["complete"]
    status["layout_review"] = "missing: no installed core runtime"
    assert completeness(status)["missing"] == ["layout_review"]


def test_separate_geometric_and_source_results_and_preserve_failures(dataset):
    original = copy.deepcopy(dataset)
    result = assess(dataset)
    assert dataset == original
    assert result["geometric_checks"][0]["evidence"]["exit_count"] == 2
    assert [r["status"] for r in result["source_rules"]] == [
        "PASS",
        "NOT_EVALUATED",
        "FAIL",
        "NOT_EVALUATED",
        "NOT_APPLICABLE",
    ]
    assert result["source_rules"][1]["core_status"] == "PASS"
    assert result["placements"][0]["tag"] == "K-101"
    assert result["core_status"] == "INFEASIBLE"
    assert all(r["status"] == "NOT_EVALUATED" for r in result["principle_review_gaps"])
    assert result["readiness"] == "SCREENING — REVIEW REQUIRED"


def test_standard_pass_requires_edition_clause_and_inspected_access(dataset):
    row = dataset["alternatives"][0]["checks"][2]
    row["source"].update(access_status="verified_full_text", edition="synthetic")
    dataset["meta"]["results_fingerprint"] = digest(dataset["alternatives"])
    assert assess(dataset)["source_rules"][1]["status"] == "NOT_EVALUATED"
    row["source"]["clause"] = "synthetic test only"
    dataset["meta"]["results_fingerprint"] = digest(dataset["alternatives"])
    assert assess(dataset)["source_rules"][1]["status"] == "PASS"


def test_wrong_study_fingerprint_refuses_stale_geometry(dataset):
    with pytest.raises(ValueError, match="stale or modified"):
        assess(dataset, fingerprint="different")
    dataset["study"]["project"]["id"] = "changed"
    with pytest.raises(ValueError, match="stale or modified"):
        assess(dataset)


def test_changed_placement_or_check_refuses_old_result(dataset):
    dataset["alternatives"][0]["placements"][0]["x_m"] = 90.0
    with pytest.raises(ValueError, match="modified layout alternatives"):
        assess(dataset)


def test_select_exact_assessed_alternative(dataset):
    assert assess(dataset, "SYN-2")["alternative"] == "SYN-2"
    with pytest.raises(ValueError, match="select exactly one"):
        assess(dataset, "not-found")
    dataset["alternatives"][0]["checks"] = []
    dataset["meta"]["results_fingerprint"] = digest(dataset["alternatives"])
    with pytest.raises(ValueError, match="select exactly one"):
        assess(dataset)
