---
name: neqsim-debottlenecking-options
calculation_basis: "advisory"
version: "0.1.0"
description: "Screen debottlenecking options. USE WHEN: asked to compare replacement and parallel equipment at a production constraint."
last_verified: "2026-12-13"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
tags: [process, screening]
min_neqsim_version: "3.31.0"
---

# Screen debottlenecking options

## When to Use

Use this workflow when asked to compare replacement and parallel equipment at a production constraint.

## Inputs

Installed ratings, branch cases, production targets and economic basis.

## Outputs

Comparable alternatives, updated limiting units and incremental cost.

## Engineering Method



1. Reproduce the limiting case against fixed installed ratings and identify the first enabled constraint above 100%. Verify rated versus actual conditions and independent gas-load checks.
2. Compare existing service, replacement on the same duty and a parallel train. For parallel equipment model branches and a common header, solve pressure losses, check the split and recombine outlets. Recalculate each branch design at its own duty. Never divide a capital estimate by the number of branches.
3. Repeat turndown, design and one-unit-out cases with frozen candidate sizes. Check new downstream limits, product quality, power and mass closure.
4. Tabulate incremental installed cost, tie-ins, outage, annual utilities, incremental saleable rate and uncertainty. Normalize each quote by the target/base cost indices and location factors exactly once. Label currency, year and source. Exclude sunk equipment and rank feasible options only.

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
    return json.dumps({"workflow": "neqsim-debottlenecking-options",
                       "result": result, "evidence": evidence}, allow_nan=False)
```

## Validation Checklist

- Confirm case identity, units and the stated input basis.
- Reproduce a baseline and compare one changed input with a fresh run.
- Flag missing or non-finite values, binding limits and failed calculations.

## Common Mistakes

Scaling cost linearly with train count can invalidate this study.

## Limitations

This advisory workflow requires a qualified model and independent verification
for the intended service. Do not use unchecked assumptions for final design.

## References

- [NeqSim EquipmentList](https://github.com/equinor/neqsim/blob/master/src/main/java/neqsim/process/costestimation/equipmentlist/EquipmentList.java)
