"""Screen an explicitly documented two-endmember petroleum sample balance."""

from collections.abc import Mapping
from fractions import Fraction
from math import isfinite

from .checker import FLAG_ALIASES, FluidQualityChecker

_CLOSURE = Fraction(1, 10**12)


def _snapshot(value):
    """Detach the report and retain invalid nonfinite readings as JSON-safe text."""
    if isinstance(value, Mapping):
        return {key: _snapshot(item) for key, item in value.items()}
    if isinstance(value, float) and not isfinite(value):
        return repr(value)
    return value


def _unit_fraction(value) -> bool:
    return type(value) in (int, float) and 0 <= value <= 1


def _check_slate(label, slate, reasons):
    if not isinstance(slate, Mapping) or not slate:
        reasons.append(f"{label}: a complete composition is required")
        return
    names = set()
    for key, value in slate.items():
        if not isinstance(key, str) or not key.strip():
            reasons.append(f"{label}: invalid component name")
            continue
        name = FluidQualityChecker._normalize_name(key)
        for canonical, aliases in FLAG_ALIASES.items():
            if name in aliases:
                name = canonical
                break
        if not name or name in names:
            reasons.append(f"{label}: ambiguous duplicate component {key}")
        names.add(name)
        if not _unit_fraction(value):
            reasons.append(f"{label}: invalid fraction for {key}")
    if all(map(_unit_fraction, slate.values())):
        total = sum(Fraction(str(value)) for value in slate.values())
        if abs(total - 1) > _CLOSURE:
            reasons.append(f"{label}: fractions do not close to unity")


def assess_contamination(
    sample: Mapping[str, float],
    *,
    sample_source: str,
    sample_basis: str,
    mechanism: str,
    contaminant: Mapping[str, float] | None = None,
    contaminant_source: str | None = None,
    contaminant_basis: str | None = None,
    fraction: float | None = None,
    fraction_low: float | None = None,
    fraction_high: float | None = None,
    fraction_source: str | None = None,
    fraction_basis: str | None = None,
) -> dict:
    """Return a screening report, never an automatically accepted fluid.

    ``known_additive`` attests that only one conserved material was added.
    All three bases must explicitly be ``mole`` or all ``mass``. The fraction
    is contaminant amount divided by total contaminated sample amount.
    Bounds vary only this fraction; both measured slates are held fixed.
    """
    evidence = _snapshot(
        {
            "sample": sample,
            "sample_source": sample_source,
            "sample_basis": sample_basis,
            "mechanism": mechanism,
            "contaminant": contaminant,
            "contaminant_source": contaminant_source,
            "contaminant_basis": contaminant_basis,
            "fraction": fraction,
            "fraction_low": fraction_low,
            "fraction_high": fraction_high,
            "fraction_source": fraction_source,
            "fraction_basis": fraction_basis,
        }
    )
    reasons = []
    report = {
        "status": "rejected",
        "method": "Two-endmember balance: x = (sample - f * contaminant) / (1 - f)",
        "uncertainty_scope": "Fraction interval only; fixed endmember compositions.",
        "requires_human_review": True,
        "raw_evidence": evidence,
        "reasons": reasons,
        "scenarios": {},
        "component_bounds": {},
        "next_action": "Quarantine; verify records or obtain a representative sample.",
    }
    if mechanism != "known_additive":
        reasons.append("not a confirmed single conservative additive mixture")
        return report
    for field in ("sample_source", "contaminant_source", "fraction_source"):
        if not isinstance(evidence[field], str) or not evidence[field].strip():
            reasons.append(f"{field} is required")
    if sample_basis not in ("mole", "mass") or not (
        sample_basis == contaminant_basis == fraction_basis
    ):
        reasons.append("all bases must match and be mole or mass")
    limits = {"low": fraction_low, "nominal": fraction, "high": fraction_high}
    if not all(map(_unit_fraction, limits.values())) or not (
        fraction_low <= fraction <= fraction_high < 1
    ):
        reasons.append("require 0 <= fraction_low <= fraction <= fraction_high < 1")
    _check_slate("sample", sample, reasons)
    _check_slate("contaminant", contaminant, reasons)
    if reasons:
        return report
    if set(sample) != set(contaminant):
        reasons.append(
            "component slates differ; supply matching cuts and explicit zeros"
        )
        return report

    # Decimal input arithmetic avoids clipping a negative residual at a trace cut.
    measured = {key: Fraction(str(value)) for key, value in sample.items()}
    additive = {key: Fraction(str(value)) for key, value in contaminant.items()}
    scenarios = {}
    for label, amount in limits.items():
        f = Fraction(str(amount))
        corrected = {
            key: (value - f * additive[key]) / (1 - f)
            for key, value in measured.items()
        }
        for key, value in corrected.items():
            if not 0 <= value <= 1:
                reasons.append(f"{label}: {key} outside [0,1] after subtraction")
        total = sum(corrected.values())
        if abs(total - 1) > _CLOSURE:
            reasons.append(f"{label}: corrected fractions do not close to unity")
        scenarios[label] = {
            "fraction": amount,
            "composition": {key: float(value) for key, value in corrected.items()},
            "total": float(total),
            "amplification": float(1 / (1 - f)),
        }
    if reasons:
        return report

    # Each derivative has constant sign: (measured - additive) / (1 - f)^2.
    bounds = {}
    for key in measured:
        endpoints = [scenarios[label]["composition"][key] for label in ("low", "high")]
        bounds[key] = {"min": min(endpoints), "max": max(endpoints)}
    report.update(
        status="candidate_for_review",
        scenarios=scenarios,
        component_bounds=bounds,
        next_action=(
            "Review fraction-only bounds and compare against independent clean PVT "
            "before use. Never relabel contaminated measurements as clean."
        ),
    )
    return report
