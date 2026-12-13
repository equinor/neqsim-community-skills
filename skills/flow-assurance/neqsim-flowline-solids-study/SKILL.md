---
name: neqsim-flowline-solids-study
calculation_basis: "advisory"
version: "0.1.0"
description: "Screen wax and hydrate margins along a measured or simulated flowline. USE WHEN: asked to compare live and flashed oil WAT, hydrate inhibition and cold spots."
last_verified: "2026-12-13"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
tags: [process, screening]
min_neqsim_version: "3.31.0"
---

# Screen wax and hydrate margins along a measured or simulated flowline

## When to Use

Use this workflow when asked to compare live and flashed oil WAT, hydrate inhibition and cold spots.

## Inputs

Fluid, WAT and hydrate observations, station data and inhibitor inventory.

## Outputs

Onset and signed margin profiles, uncertainty scenarios and coldest stations.

## Engineering Method


1. Record composition, EOS, water source, inhibitor inventory and characterization report. Ask for measured WAT, DSC or HTGC, hydrate data, C10+ molar mass and density before running. Reuse neqsim-lab-report-to-e300. State explicitly when heavy-end paraffin content is inferred.
2. Extract distance, pressure, bulk temperature and wall temperature from TwoFluidPipe or a survey. Retain point IDs, shutdown time and units. Do not substitute wall for bulk temperature. Dispersion and deposition need independent models.
3. For live fluid keep the local gas inventory. For dead oil flash at the recorded stock conditions and isolate the oil before enabling wax. Use enableWaxModel after setting the mixing rule. Compare Pedersen, Won, Wilson and Coutinho raw curves. Bracket onset with successful samples, refine it and show unresolved points. Check a plateau against direct flashes. Repeat at low/base/high plus mass with the same calibration protocol.
4. Calculate hydrate onset on the water-containing stream at local pressure with and without inhibitor. Record the water rate, MEG or alcohol purity, aqueous mass fraction and losses. Mark unverified doses. Never use an oil-only sample for this boundary.
5. Plot operating temperature, WAT and hydrate onset against distance and pressure. Tabulate signed margin T minus onset, local wax wt%, worst valid point and failed points. Validate with held-out data. Untuned heavy-end predictions are screening only. Join neqsim-water-mixing-scale-study on station and time.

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
    return json.dumps({"workflow": "neqsim-flowline-solids-study",
                       "result": result, "evidence": evidence}, allow_nan=False)
```

## Validation Checklist

- Confirm case identity, units and the stated input basis.
- Reproduce a baseline and compare one changed input with a fresh run.
- Flag missing or non-finite values, binding limits and failed calculations.

## Common Mistakes

Treating wax appearance as a deposition rate can invalidate this study.

## Limitations

This advisory workflow requires a qualified model and independent verification
for the intended service. Do not use unchecked assumptions for final design.

## References

- [NeqSim WaxCurveCalculator](https://github.com/equinor/neqsim/blob/master/src/main/java/neqsim/pvtsimulation/flowassurance/WaxCurveCalculator.java)
