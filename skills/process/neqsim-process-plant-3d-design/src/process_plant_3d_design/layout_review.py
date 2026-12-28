"""Consume the core layout-study result without inventing compliance claims."""

from __future__ import annotations

import hashlib
import json

_STATUSES = {"PASS", "FAIL", "NOT_EVALUATED", "NOT_APPLICABLE"}

# These are review topics, not a second standards register or numerical rules.
_OPEN_TOPICS = {
    "ignition_and_hydrocarbon_sources": "Wind/exposure and ignition segregation analysis",
    "independent_escape_routes": "Two independent routes from every area, including headroom and common hazards; corridor connectivity alone is insufficient",
    "maintenance_and_lifting": "Completeness of vendor access, pull-out and lifting envelopes; checking supplied envelopes alone is insufficient",
    "explosion_congestion_and_confinement": "Congestion, confinement and explosion analysis",
    "flare_and_vent_exposure": "Radiation/dispersion at people and air intakes",
    "occupied_buildings_and_critical_utilities": "Siting and exposure assessment of occupied buildings and safety-critical utilities",
    "electrical_area_classification": "Electrical equipment suitability against a qualified hazardous-area classification",
}


def _digest(value, *, compact=False):
    # Exact serialization used by the core plant_layout_dataset.v1 contract.
    options = {"separators": (",", ":")} if compact else {}
    encoded = json.dumps(value, sort_keys=True, allow_nan=False, **options)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _source_recorded(source):
    """Check required source fields, not the authenticity of the underlying text."""
    if not isinstance(source, dict):
        return False
    fields = ["reference"]
    if source.get("kind") == "standard":
        fields.extend(("edition", "clause"))
    elif source.get("kind") != "project_requirement":
        return False
    return source.get("access_status") == "verified_full_text" and all(
        isinstance(source.get(k), str) and source[k].strip() for k in fields
    )


def review_layout(dataset, *, study_fingerprint, alternative_id):
    """Return source-linked checks for the selected fresh core layout alternative.

    Supply ``study_fingerprint`` from the just-completed core layout-study
    command. Re-run the core tool for changed geometry before calling this
    helper; the caller must also reconcile the drawing's tags and coordinates
    against the returned placements. Hashes guard accidental stale or modified
    data, not authenticity. There is no code compliance or engineering approval.
    """
    meta = dataset.get("meta", {})
    if meta.get("schema_version") != "plant_layout_dataset.v1":
        raise ValueError("unsupported or missing core layout dataset schema")
    if (
        not study_fingerprint
        or meta.get("study_fingerprint") != study_fingerprint
        or _digest(dataset["study"], compact=True) != study_fingerprint
    ):
        raise ValueError("stale or modified layout study; rerun the core layout step")
    alternatives = dataset.get("alternatives", [])
    if _digest(alternatives) != meta.get("results_fingerprint"):
        raise ValueError("modified layout alternatives; rerun the core layout step")
    selected = [a for a in alternatives if a.get("id") == alternative_id]
    if len(selected) != 1 or not selected[0].get("checks"):
        raise ValueError("select exactly one assessed layout alternative")

    alternative = selected[0]
    geometry, source_rules = [], []
    for check in alternative["checks"]:
        status = check.get("status")
        if status not in _STATUSES:
            raise ValueError("unrecognized core layout check status")
        row = dict(check)
        source = check.get("source") or {}
        if str(check.get("id", "")).startswith("rule-"):
            if status == "PASS" and not _source_recorded(source):
                row["core_status"] = status
                row["status"] = "NOT_EVALUATED"
                row["qualification_gap"] = "Inspected source details not recorded"
            source_rules.append(row)
        else:
            # A modeled geometry PASS is not a standard-derived rule PASS.
            geometry.append(row)

    return {
        "readiness": "SCREENING — REVIEW REQUIRED",
        "study_fingerprint": study_fingerprint,
        "results_fingerprint": meta["results_fingerprint"],
        "alternative": alternative_id,
        "core_status": alternative["status"],
        "placements": alternative["placements"],
        "geometric_checks": geometry,
        "source_rules": source_rules,
        "principle_review_gaps": [
            {"principle": name, "status": "NOT_EVALUATED", "evidence_needed": need}
            for name, need in _OPEN_TOPICS.items()
        ],
    }
