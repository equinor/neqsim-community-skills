---
name: neqsim-export-product-check
calculation_basis: "advisory"
version: "0.1.0"
description: "Check oil and gas export limits. USE WHEN: asked to check TVP, RVP, cricondentherm, CO2 or gas dew points against a contract."
last_verified: "2026-12-13"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
tags: [process, screening]
min_neqsim_version: "3.31.0"
---

# Check oil and gas export limits

## When to Use

Use this workflow when asked to check TVP, RVP, cricondentherm, CO2 or gas dew points against a contract.

## Inputs

Stream samples, limits, methods, reference conditions and wet or dry basis.

## Outputs

Contract checks, unit-specific margins and unresolved properties.

## Engineering Method



1. Capture the contract sampling point, wet/dry basis, reference temperatures and pressures, method, units and inclusive limits. Run and validate the flowsheet. Clone product fluids before changing state.
2. For oil compare bubble pressure at the agreed temperature (often 37.8 °C) with the TVP limit. Report the named RVP method separately. For gas use Stream.CCT("C") and CCB("bara") for envelope extrema. Calculate hydrocarbon and water dew points separately at the contract pressure. Record Wobbe reference states.
3. For dry CO₂ use 100 × zCO2 / (1 − zWater) mol% only on the specified gas sample. Reject a zero dry denominator. Check the envelope branch and finite results. Treat unresolved values as unknown.
4. Return one row per stream and method with value, unit, limit, signed margin (upper limit minus value or value minus lower limit) and pass/fail/unknown. A missing required value prevents overall acceptance.

## Study evidence

Before calculation, ask for missing decision-critical limits and inputs. Record approved screening assumptions separately. Complete this table for each result.

| Quantity and unit | Value or range | Source, page and date | Status | Used in fit | Check and residual |
| --- | --- | --- | --- | --- | --- |
| Input or observation | Value | Source | measured, assumed, tuned, fitted or checked | yes/no | signed error or unknown |

Record actual NeqSim version, pinned workflow commit, input revision, tested cases, binding bounds, failed cases, unresolved checks and work excluded. A held-out observation must not be used in the fit. These procedures target 3.31.0 or newer. Manifest validation does not validate engineering predictions.

## Python Usage Pattern

Record the executed case alongside its provenance. Supply the actual result
and evidence dictionary from the steps above.

```python
import json

def study_record(result, evidence):
    for key in ("engine", "workflow_commit", "assumptions", "checks"):
        if key not in evidence:
            raise ValueError(key)
    return json.dumps({"workflow": "neqsim-export-product-check",
                       "result": result, "evidence": evidence}, allow_nan=False)
```

## Validation Checklist

- Confirm case identity, units and the stated input basis.
- Reproduce a baseline and compare one changed input with a fresh run.
- Flag missing or non-finite values, binding limits and failed calculations.

## Common Mistakes

Equating bubble pressure and Reid vapour pressure can invalidate this study.

## Limitations

This advisory workflow requires a qualified model and independent verification
for the intended service. Do not use unchecked assumptions for final design.

## References

- [NeqSim Stream](https://github.com/equinor/neqsim/blob/master/src/main/java/neqsim/process/equipment/stream/Stream.java)
