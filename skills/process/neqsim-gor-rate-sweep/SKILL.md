---
name: neqsim-gor-rate-sweep
calculation_basis: "advisory"
version: "0.1.0"
description: "Map utilization across rate and GOR. USE WHEN: asked to sweep producing gas/oil ratio and throughput to find a capacity boundary."
last_verified: "2026-12-13"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
tags: [process, screening]
min_neqsim_version: "3.31.0"
---

# Map utilization across rate and GOR

## When to Use

Use this workflow when asked to sweep producing gas/oil ratio and throughput to find a capacity boundary.

## Inputs

Stock conditions, phase feeds, GOR grid, water cut and rated capacities.

## Outputs

Utilization map and constraint crossings with basis and units.

## Engineering Method



1. Fix stock-tank separation conditions, gas standard conditions, water cut and phase compositions. Define GOR as standard gas m³ per stock-tank oil m³. Recombine the characterized phases at each target oil rate and gas rate = GOR × oil rate. Check achieved GOR by flashing back to the reference conditions.
2. Size once at the design case. Freeze ratings and geometry across the grid. Run each point with runProcess, inspect truncation and join utilizationSnapshot to bottleneckRanking by area and tag. Never rescale capacity to the new flow.
3. Compare current and rated quantities in the same units. Separate design gas volume flow from Souders–Brown checks and report level and orientation. Compressor power in % is normalized. Missing or disabled limits are unassessed.
4. Tabulate GOR, achieved rate, governing tag, constraint, utilization, product margins and convergence. Bracket each limit crossing with extra runs. Leave gaps at failed points and flag changes in the governing equipment.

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
    return json.dumps({"workflow": "neqsim-gor-rate-sweep",
                       "result": result, "evidence": evidence}, allow_nan=False)
```

## Validation Checklist

- Confirm case identity, units and the stated input basis.
- Reproduce a baseline and compare one changed input with a fresh run.
- Flag missing or non-finite values, binding limits and failed calculations.

## Common Mistakes

Resizing equipment at every point can invalidate this study.

## Limitations

This advisory workflow requires a qualified model and independent verification
for the intended service. Do not use unchecked assumptions for final design.

## References

- [NeqSim ProcessAutomation](https://github.com/equinor/neqsim/blob/master/src/main/java/neqsim/process/automation/ProcessAutomation.java)
