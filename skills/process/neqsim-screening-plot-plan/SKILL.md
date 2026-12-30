---
name: neqsim-screening-plot-plan
calculation_basis: "advisory"
version: "0.1.0"
description: "Draw a scaled screening plot plan. USE WHEN: asked to turn equipment dimensions into a to-scale layout with line sizing."
last_verified: "2026-12-13"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
tags: [process, screening]
min_neqsim_version: "3.31.0"
---

# Draw a scaled screening plot plan

## When to Use

Use this workflow when asked to turn equipment dimensions into a to-scale layout with line sizing.

## Inputs

Dimensions, layout constraints, line flows and sizing criteria.

## Outputs

Scaled envelopes, position assumptions, line list and clash exceptions.

## Engineering Method



1. Export the solved equipment list and connectivity. Join by area and tag. Include mixers, splitters and pipes even if excluded from the cost register. Flag missing dimensions and review holds.
2. Convert millimetres to metres. Distinguish outside diameter, tangent length, skid footprint and maintenance envelope. Record orientation, centre elevations and nozzle coordinates with source or assumed status. Keep unknown geometry in a separate schedule.
3. Place footprints on equal axes, reserve specified access zones and test intersecting rectangles. Use actual volumetric flow Q in m³/s and a documented velocity v in m/s to screen bore sqrt(4Q/(πv)). Select an available ID and recheck velocity and pressure drop. Mark multiphase lines for hydraulic review.
4. Return a dimensioned plan, coordinates, scale bar, unsized list and clash table. Label inferred routes and elevations. Supply a static view and stream table when interactive HTML is unavailable. Do not infer regulatory clearances.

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
    return json.dumps({"workflow": "neqsim-screening-plot-plan",
                       "result": result, "evidence": evidence}, allow_nan=False)
```

## Validation Checklist

- Confirm case identity, units and the stated input basis.
- Reproduce a baseline and compare one changed input with a fresh run.
- Flag missing or non-finite values, binding limits and failed calculations.

## Common Mistakes

Treating tangent length as full access length can invalidate this study.

## Limitations

This advisory workflow requires a qualified model and independent verification
for the intended service. Do not use unchecked assumptions for final design.

## References

- [NeqSim EquipmentList](https://github.com/equinor/neqsim/blob/master/src/main/java/neqsim/process/costestimation/equipmentlist/EquipmentList.java)
