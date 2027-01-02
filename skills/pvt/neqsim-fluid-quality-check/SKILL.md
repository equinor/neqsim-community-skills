---
name: neqsim-fluid-quality-check
calculation_basis: "screening"
version: "1.1.0"
description: "Public composition checks and contaminated petroleum PVT sample triage. USE WHEN: checking mole fractions, missing components, water/CO2/H2S flags, oil-based mud filtrate or known contaminant subtraction with uncertainty bounds."
last_verified: "2026-12-13"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
---

# Fluid Quality Check

Use this skill to check whether a public fluid composition is well-formed before it is used in examples, notebooks, or NeqSim simulations.

## When to Use

- When a task includes a gas, oil, condensate, or synthetic composition table.
- When mole fractions should sum close to 1.0 before simulation.
- When an agent should flag negative fractions, missing required components, water, CO2, or H2S.
- When composition validation must avoid confidential or proprietary data.
- When a petroleum PVT bottle may contain oil-based mud (OBM) filtrate, air,
  solvent or other foreign material. A valid sum does not imply representativity.

## Inputs

- `composition`: mapping of component name to a finite numeric mole fraction. Supply each component once. Names are compared case-insensitively, with hyphens and underscores treated as spaces and repeated spaces collapsed. Aliases for water, CO2, and H2S are grouped. Duplicate names and boolean fractions raise `ValueError`. When an installed NeqSim wheel provides a readable static component catalog, names not found in it are reported as an advisory (not a refusal). User-defined components and plus fractions remain allowed; verify spelling, aliases and characterization separately. No JVM, network or installation is required for the catalog check.
- `required_components`: optional sequence of components that must have a positive mole fraction.
- `tolerance`: acceptable absolute deviation from a total mole fraction of 1.0.

## Outputs

- `total_fraction`: sum of all fractions.
- `total_within_tolerance`: whether the total is close to 1.0.
- `negative_components`: components with negative fractions.
- `missing_components`: required components absent from the composition or given a non-positive fraction.
- `flagged_components`: values for water, CO2, and H2S when present.
- `component_catalog_basis`: installed wheel version and static catalog basis, or null when unavailable.
- `unknown_components`: original names absent from that catalog; an empty list without a catalog basis does not establish that names were recognized.
- `warnings`: human-readable quality messages.
- `is_usable`: true only when no blocking quality issue is found.

## Engineering Method

The checker performs transparent public data-quality checks only. It does not estimate missing components, tune an equation of state, characterize plus fractions, regress binary interaction parameters, or validate laboratory procedures.

### Contamination triage before characterization or regression

Keep the original report, sample ID, collection depth and time, bottle and
transfer history, opening pressure/temperature, phase observations, GC,
clean-up trend, analytical basis and all experiment IDs unchanged. Link
derived cases separately. Follow these screening decisions:

| Evidence | Disposition |
| --- | --- |
| OBM exposure, unusual carbon-number shoulder or changing replicate GOR | Hold. Compare the actual filtrate GC, tracer/blend records, pump-out sequence and independent bottles. Neither a heavy tail nor a nominal base-oil recipe identifies the fraction. |
| Possible air, purge gas, solvent, brine or glycol | Hold for handling records and independent assays. Native N2 or water and reactive O2 preclude a universal air or water correction. Check wet/dry and phase basis. |
| Gas breakout with loss, leaks, evaporation, selective sampling, reaction, precipitation, wrong recombination, multiple or unidentified contaminants | Reject this subtraction route. Request a lab reconstruction with phase inventories or resample. Do not fit an EOS to hide losses. |
| Exactly one documented, nonreactive addition with complete material recovery | Only now set `mechanism="known_additive"` and run the balance below. Any other value returns `rejected`, not a guess. |

Gozalpour et al. [1] distinguish composition recovery from EOS prediction;
Wilson [2] compares contaminated probe samples to independently obtained
reference samples. The conservative gates here are local screening choices,
not their full methods or a published universal contamination limit.

### Separate API: `fluid_quality_check.assess_contamination`

Pass `sample` and `contaminant` as complete mappings of identical component
and cut names to unit fractions, including measured zeros. Confirm chemically
equivalent bins and consistent plus-cut definitions manually; equal labels
alone are insufficient. Supply `sample_source`, `contaminant_source` and
`fraction_source` as specific record references, including the basis and
uncertainty derivation. Set `sample_basis`, `contaminant_basis` and
`fraction_basis` explicitly to all `mole` or all `mass`. Use the same whole
sample inventory for all three. No volume %, stock-tank oil fraction applied
to live fluid, inferred molecular weights, alias matching across tables,
automatic conversion, normalization or silent zero filling.

For each supplied `fraction_low`, `fraction` and `fraction_high`, let
`f = contaminant amount / contaminated sample amount` on that basis.
Require `0 <= low <= nominal <= high < 1`. For measured composition `z`
and contaminant `c`, material conservation gives `x_i = (z_i - f c_i)/(1-f)`.
The slope `(z_i-c_i)/(1-f)^2` has constant sign, so endpoints bound each
component for fixed slates. These are sensitivities, not confidence intervals.
Do not assemble a fluid from independent minima or maxima. Errors in `z`
are amplified by `1/(1-f)`; near unity even small assay errors can dominate.
No bound on assay, endmember or model error is implied.

The JSON-ready report contains `raw_evidence` (detached inputs, nonfinite
numbers rendered as text), `status`, `reasons`, `next_action` and review
limitations. Invalid inputs, nonclosure (absolute arithmetic tolerance
`1e-12`), or any component outside `[0,1]` in **any** case yield `rejected`
with empty `scenarios` and `component_bounds`; never clip or shrink the range.
For `candidate_for_review`, tabulate `scenarios.low`, `.nominal`, `.high`
with `fraction`, `composition`, `total`, `amplification` and per-component
`component_bounds` (`min`, `max`). Review each complete case, including
plus-cut MW and density: a corrected amount does not repair these properties.
Mass fractions are not input to the mole checker. Require independent clean
sample comparisons (composition, saturation pressure, density, GOR/CGR and
depletion at matched conditions) and human approval before downstream use.
Keep contaminated experiments separate from clean calibration targets;
report missing validation explicitly. See `neqsim-pvt-fluid-study-report`.

## Python Usage Pattern

For a full synthetic contamination report see
[screen_contamination.py](examples/screen_contamination.py). The ordinary
composition checker below does **not** assess contamination.

```python
from fluid_quality_check import FluidQualityChecker

composition = {
    "methane": 0.82,
    "ethane": 0.08,
    "propane": 0.04,
    "CO2": 0.03,
    "water": 0.03,
}

checker = FluidQualityChecker(required_components=("methane", "ethane", "propane"))
result = checker.check(composition)

print(result.is_usable)
print(result.warnings)
```

If the optional `neqsim` Python package is available, the result records that fact so an agent can proceed to NeqSim-specific setup checks. If not, the quality checks still run.

## Validation Checklist

- [ ] Composition values are finite numbers.
- [ ] Sum is within the documented tolerance or a warning is emitted.
- [ ] Negative fractions are rejected as blocking issues.
- [ ] Required components have positive mole fractions.
- [ ] Water, CO2, and H2S are flagged without implying proprietary gas quality rules.
- [ ] Examples use synthetic compositions.
- [ ] Contamination decision, source IDs, basis, uncertainty range, failed
  cases and independent validation status remain visible in the report.

## Common Mistakes

| Symptom | Cause | Fix |
| --- | --- | --- |
| Total fraction is 100 instead of 1 | Percent values were used as mole fractions | Divide by 100 before checking |
| H2S not flagged | Component name spelling differs | Use a recognizable alias such as `H2S` or `hydrogen sulfide` |
| Negative component accepted by spreadsheet | Manual copy/paste error | Run the checker before simulation |

## Limitations

- No proprietary fluid validation workflow is included.
- No EOS selection, plus-fraction characterization, or lab data reconciliation is performed.
- Water, CO2, and H2S flags are informational only and are not compliance checks.
- Not a replacement for validated PVT analysis or NeqSim thermodynamic calculations.

## Related NeqSim Functionality

This educational screening corresponds to validated, rigorous functionality in the NeqSim Java library that a qualified engineer should use for design-grade work:

- `neqsim.thermodynamicoperations.ThermodynamicOperations#TPflash()` — rigorous phase equilibrium for composition quality checks.
- `neqsim.standards.gasquality.Standard_ISO6976` — ISO 6976 calorific value, density, and Wobbe index.

In Python the same classes are reachable through the `neqsim` package (for example `from neqsim import jneqsim`).

## Related Skills

- `neqsim-benchmark-reference-data` — run after this check. A composition that
  fails the quality check makes any benchmark meaningless, so this skill gates
  the benchmark; the benchmark skill then compares the resulting properties
  against independent reference sources and emits the `benchmark_validation`
  block.

## References

1. Gozalpour, F. et al. (2002), [Predicting Reservoir Fluid Phase and Volumetric Behavior From Samples Contaminated With Oil-Based Mud](https://doi.org/10.2118/78130-PA), pp. 197–205, summary.
2. Wilson, T. (2012), [Quantifying the impact of oil-based mud contamination on representative condensate reservoir fluid characterisation](https://doi.org/10.1071/AJ11109), p. 695, extended abstract.

- NeqSim repository: https://github.com/equinor/neqsim
- NeqSim Skills Guide: https://github.com/equinor/neqsim/blob/master/docs/integration/skills_guide.md
- Public thermodynamics and PVT texts for general composition quality principles.