"""Independent assay closure check before splitting a terminal plus fraction."""

from copy import deepcopy
from math import fsum, isfinite


def _number(value, label):
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not isfinite(value)
    ):
        raise ValueError(f"{label} must be finite")
    return value


def audit_heavy_end(analysis: dict, *, reference_basis: str, targets: dict) -> dict:
    """Check prepared TBP + plus totals against independent bulk assay values.

    Use normalized pvt_data components; targets map an output name to
    {value, tolerance, source}. Density assumes additive reference volumes.
    """
    if not isinstance(reference_basis, str) or not reference_basis.strip():
        raise ValueError("State the common density reference_basis")
    rows = analysis["components"]
    names = [row["name"] for row in rows]
    if not all(names) or len(set(names)) != len(names):
        raise ValueError("Expected unique component names")
    fractions = [_number(row["mole_fraction"], "mole fraction") for row in rows]
    if any(z < 0 for z in fractions) or abs(fsum(fractions) - 1) > 1e-9:
        raise ValueError("Expected closed nonnegative normalized mole fractions")
    cuts = []
    terminal = False
    for row, z in zip(rows, fractions, strict=True):
        kind = row.get("kind", "pure")
        if kind == "pure":
            continue
        if terminal or kind not in ("tbp", "plus"):
            raise ValueError("Expected ordered TBP cuts then one terminal plus")
        terminal = kind == "plus"
        mw = _number(row["molar_mass_kg_mol"], "molar mass")
        rho = _number(row["density_g_cm3"], "density")
        if mw <= 0 or rho <= 0 or (terminal and z <= 0):
            raise ValueError("Expected positive cut properties and plus inventory")
        if cuts and mw <= cuts[-1][1]:
            raise ValueError("Check non-increasing cut molar masses against the assay")
        cuts.append((z, mw, rho))
    if not terminal:
        raise ValueError("Missing terminal plus fraction")
    moles = fsum(z for z, _, _ in cuts)
    mass = fsum(z * mw for z, mw, _ in cuts)
    volume = fsum(z * mw / rho for z, mw, rho in cuts)
    calculated = {
        "mole_fraction": moles,
        "molar_mass_kg_mol": mass / moles,
        "density_g_cm3": mass / volume,
    }
    checks = {}
    for key, target in targets.items():
        if key not in calculated:
            raise ValueError(f"Unknown heavy-end target: {key}")
        measured = _number(target["value"], key)
        tolerance = _number(target["tolerance"], "absolute tolerance")
        source = target.get("source")
        if (
            measured <= 0
            or tolerance <= 0
            or not isinstance(source, str)
            or not source.strip()
        ):
            raise ValueError(
                "Each assay target needs positive value, tolerance and source"
            )
        error = calculated[key] - measured
        checks[key] = {
            "source": source,
            "measured": measured,
            "tolerance": tolerance,
            "error": error,
            "within_tolerance": abs(error) <= tolerance,
        }
    return {
        "analysis_id": analysis["id"],
        "reference_basis": reference_basis,
        "calculated": calculated,
        "checks": checks,
        "unchecked": sorted(calculated.keys() - checks.keys()),
        "requires_review": len(checks) != len(calculated)
        or any(not check["within_tolerance"] for check in checks.values()),
    }


def prepare_lab_study(study: dict, *, reference_basis: str, targets: dict) -> dict:
    """Gate a pvt_study.v1 input and attach QC to the report sample register."""
    from pvt_data import validate_study

    result = deepcopy(study)
    settings = result["fluid"].get("characterization", {})
    if settings.get("plus_fraction_model") not in ("Pedersen", "Whitson Gamma Model"):
        raise ValueError("Explicit Pedersen or Whitson Gamma Model selection required")
    for sample in result["samples"]:
        review = sample.get("contamination_review", {})
        if not isinstance(review, dict) or review.get("disposition") not in (
            "clean",
            "reviewed_correction",
        ):
            raise ValueError(f"Hold {sample['id']}: unresolved contamination review")
        required = ["evidence", "reviewer"]
        if review["disposition"] == "reviewed_correction":
            required += [
                "correction_record",
                "cut_property_review",
                "independent_check",
            ]
        for key in required:
            if not isinstance(review.get(key), str) or not review[key].strip():
                raise ValueError(f"Hold {sample['id']}: missing {key}")
    analysis = validate_study(result)["prepared_analysis"]
    audit = audit_heavy_end(analysis, reference_basis=reference_basis, targets=targets)
    sample = next(s for s in result["samples"] if s["id"] == analysis["sample_id"])
    if any(not check["within_tolerance"] for check in audit["checks"].values()):
        raise ValueError(f"Hold: inconsistent heavy-end assay: {audit}")
    if audit["requires_review"]:
        reason = sample.get("assay_review")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"Document assay_review before modeling: {audit}")
    sample["heavy_end_audit"] = audit
    return result
