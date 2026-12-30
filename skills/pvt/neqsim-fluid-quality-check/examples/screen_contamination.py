"""Synthetic sample: inspect the report, do not overwrite the laboratory record."""

import json

from fluid_quality_check import assess_contamination

report = assess_contamination(
    {"methane": 0.72, "C7+": 0.28},
    sample_source="Synthetic bottle S1, live GC table A",
    sample_basis="mole",
    mechanism="known_additive",
    contaminant={"methane": 0.0, "C7+": 1.0},
    contaminant_source="Synthetic filtrate F1, same GC cuts, table B",
    contaminant_basis="mole",
    fraction=0.10,
    fraction_low=0.08,
    fraction_high=0.12,
    fraction_source="Synthetic controlled blend S1 + F1, mole balance C",
    fraction_basis="mole",
)
print(json.dumps(report, indent=2, allow_nan=False))
