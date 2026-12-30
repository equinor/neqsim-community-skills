"""Document contract between the reservoir simulator and the NeqSim surface model."""

from __future__ import annotations

from typing import Any

CONSTRAINTS_SCHEMA = "surface_constraints.v1"
PROFILE_SCHEMA = "reservoir_profile.v1"

_PROFILE_ARRAYS = ("oil_rate_Sm3_d", "water_cut", "avg_pressure_bara")
_CONSTRAINT_TABLES = ("thp_bara", "alq_Sm3d", "orat_target_Sm3d")


def _years(doc: dict[str, Any], errors: list[str]) -> list[int]:
    years = doc.get("years")
    if not isinstance(years, list) or not years:
        errors.append("years: must be a non-empty list")
        return []
    if any(not isinstance(y, int) for y in years) or years != sorted(set(years)):
        errors.append("years: must be strictly increasing integers")
    return years


def validate_surface_constraints(doc: dict[str, Any]) -> list[str]:
    """Return a list of problems in a surface-constraints document (empty when valid).

    Required: ``years``; per-well tables ``thp_bara``, ``alq_Sm3d`` and ``orat_target_Sm3d`` (``{well: [value per
    year]}``) with the same wells; ``vfp_file``. THP must be positive, lift and rate targets non-negative.
    """
    errors: list[str] = []
    years = _years(doc, errors)
    if not doc.get("vfp_file"):
        errors.append("vfp_file: the VFP table the wells must use is required")
    wells = None
    for key in _CONSTRAINT_TABLES:
        table = doc.get(key)
        if not isinstance(table, dict) or not table:
            errors.append(f"{key}: must map each well to a list of yearly values")
            continue
        if wells is None:
            wells = set(table)
        elif set(table) != wells:
            errors.append(f"{key}: wells {sorted(table)} differ from {sorted(wells)}")
        for well, values in table.items():
            if not isinstance(values, list) or len(values) != len(years):
                errors.append(f"{key}[{well}]: needs one value per year ({len(years)})")
                continue
            if key == "thp_bara" and any(v is None or v <= 0 for v in values):
                errors.append(f"{key}[{well}]: THP must be positive (bara)")
            if key != "thp_bara" and any(v is None or v < 0 for v in values):
                errors.append(f"{key}[{well}]: values must be non-negative")
    return errors


def validate_profile(doc: dict[str, Any]) -> list[str]:
    """Return a list of problems in a reservoir-profile document (empty when valid).

    Required: ``years``, ``oil_rate_Sm3_d``, ``water_cut`` (fraction 0-1) and ``avg_pressure_bara`` with one value
    per year, and ``run_id`` so the profile can be traced to a simulator run.
    """
    errors: list[str] = []
    years = _years(doc, errors)
    for key in _PROFILE_ARRAYS:
        values = doc.get(key)
        if not isinstance(values, list) or len(values) != len(years):
            errors.append(f"{key}: needs one value per year ({len(years)})")
    wct = doc.get("water_cut") or []
    if any(v is not None and not 0.0 <= v <= 1.0 for v in wct):
        errors.append("water_cut: must be a fraction between 0 and 1")
    if any(v is not None and v < 0 for v in doc.get("oil_rate_Sm3_d") or []):
        errors.append("oil_rate_Sm3_d: rates must be non-negative")
    if not doc.get("run_id"):
        errors.append("run_id: the simulator run that produced the profile is required")
    return errors
