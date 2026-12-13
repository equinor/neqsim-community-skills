---
name: neqsim-lab-report-to-e300
calculation_basis: "advisory"
version: "0.1.0"
description: "Build and audit a characterized oil from a laboratory report. USE WHEN: tuning Pedersen cuts against a single flash, checking held-out properties and round-tripping E300."
last_verified: "2026-12-13"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
tags: [pvt, characterization, regression, e300]
min_neqsim_version: "3.31.0"
---

# From a lab bottle to an E300 fluid

## When to Use

Use this workflow when tuning Pedersen cuts against a single flash, checking held-out properties and round-tripping E300.

## Inputs

Report page, bottle, composition and cuts, units, targets and bounds.

## Outputs

Baseline and fitted residuals, holdouts, E300 and replay differences.

## Engineering Method


## Confirm the basis before fitting

Record report, page, bottle ID, sampling conditions, reservoir temperature, pressure basis and standard conditions. Keep single flash separate from differential liberation and multistage separator results. Check recombined mole percent sums to 100 within reporting precision. Stop on unidentified omissions. Keep lab measurements, inferred TBP densities and fit parameters in distinct columns.

## Build and calibrate

1. Discover characterizeFluid. If missing, use the same inputs via Java. Select PR and PedersenPR before adding C6–C9 TBP cuts. Convert g/mol to kg/mol and kg/m³ to g/cm³. Preserve measured C10+ properties. On affected releases pass C10 to addPlusFraction and retain C10+ in the lab mapping.
2. Select Pedersen and configureLumping().model("PVTlumpingModel").plusFractionGroups(n).build(). Characterize, set mixing rule, and establish a baseline. Keep the lump count fixed. Check mole and mass conservation.
3. At reservoir temperature solve bubble pressure and record saturated oil density. Flash an independent copy of the original feed at the lab stock conditions. Use corrected volumes on the same feed amount. GOR = gas volume / oil volume. Bo = bubble liquid volume / stock oil volume. Report gas gravity basis.
4. Agree bounded fit parameters and residual tolerances. Fit effective plus molar mass to GOR only when explicitly requested. Never replace a measured mass silently. Fit a common methane–heavy interaction to bubble pressure. Rebuild and re-evaluate both targets after each update. Record bounds, residuals, convergence and baseline versus fitted values.
5. Hold back densities, Bo, gas gravity and flash compositions. Aggregate heavy ranges and compare on the same dry or wet basis, reporting absolute mole-percent errors near zero. Flag missing measurements. A one-bottle fit is screening evidence only.

## Replay

Write the deck with explicit RTEMP. Reimport into a fresh system. Check PR variant, component order, cut ranges, composition, BIC, volume shifts and bubble pressure at the same temperature. Record absolute differences and tolerances. Reject a failed round trip. Deliver the deck, replay inputs, measured versus fitted table, holdouts, actual engine version and untested assumptions.

## Public check case

[PROLAB 93.104, printed page 5](https://manual.pvt.whitson.com/files/Volve-PVT-Data/01-PVT-data/1993-PROLAB-15-9-19SR-PL037.pdf) reports Volve TS-29-06, 106 °C, 273.8 bara, single-flash GOR 159.1, Bo 1.505, bubble and stock densities 701 and 883 kg/m³, gas gravity 0.885 and C10+ 320 g/mol. Record assumptions for missing cut densities. Target version 3.31.0. Manifest checks alone do not qualify a regression.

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
    return json.dumps({"workflow": "neqsim-lab-report-to-e300",
                       "result": result, "evidence": evidence}, allow_nan=False)
```

## Validation Checklist

- Confirm case identity, units and the stated input basis.
- Reproduce a baseline and compare one changed input with a fresh run.
- Flag missing or non-finite values, binding limits and failed calculations.

## Common Mistakes

Reporting a fitted effective mass as a measured value can invalidate this study.

## Limitations

This advisory workflow requires a qualified model and independent verification
for the intended service. Do not use unchecked assumptions for final design.

## References

- [NeqSim EclipseFluidReadWrite](https://github.com/equinor/neqsim/blob/master/src/main/java/neqsim/thermo/util/readwrite/EclipseFluidReadWrite.java)
