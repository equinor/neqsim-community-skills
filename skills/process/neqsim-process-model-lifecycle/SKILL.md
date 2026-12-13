---
name: neqsim-process-model-lifecycle
calculation_basis: "advisory"
version: "0.1.0"
description: "Build, save, reload and verify a process model. USE WHEN: asked to extend a flowsheet step by step and prove replay before a utilization sweep."
last_verified: "2026-12-13"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
tags: [process, screening]
min_neqsim_version: "3.31.0"
---

# Build, save, reload and verify a process model

## When to Use

Use this workflow when asked to extend a flowsheet step by step and prove replay before a utilization sweep.

## Inputs

Process JSON, fluid deck, change list, checksums and numerical tolerances.

## Outputs

Replay comparison by unit and stream, balance residuals and saved revision.

## Engineering Method


1. Agree fluid, feed, units, design cases, product limits, tolerances and approved storage. Keep versioned input JSON and external fluid references. Discover available tools before relying on a session.
2. Start with a feed and one separator. Add one pressure change, cooler, scrubber or recompression stage at a time. Add the flowline, choke, column and recycle with explicit ports. Validate and rerun after each edit. Compare expected equipment, phase outlets, balances, convergence, pressure direction across valves and compressor duty. Roll back on failure.
3. Inspect truncation.omitted. Retrieve missing results separately. If manageSession loses equipment, replay the complete definition with runProcess. Use process-report for the report, checking page count and whether the overview collapsed. Retain SVG, table and per-unit holds.
4. Save the canonical process JSON, E300, external inputs, engine version and SHA-256 of each file. Verify hashes on reload in a fresh process. Compare stream and equipment sets, units and every numeric value against agreed absolute and relative tolerances. Report the largest discrepancy with tag, balance count and missing values.
5. Freeze sizes before invoking neqsim-gor-rate-sweep. Investigate the limiting constraint and compare alternatives with neqsim-debottlenecking-options. Keep base case, edits, solved results and mechanical estimates separate.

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
    return json.dumps({"workflow": "neqsim-process-model-lifecycle",
                       "result": result, "evidence": evidence}, allow_nan=False)
```

## Validation Checklist

- Confirm case identity, units and the stated input basis.
- Reproduce a baseline and compare one changed input with a fresh run.
- Flag missing or non-finite values, binding limits and failed calculations.

## Common Mistakes

Comparing totals without checking missing ports can invalidate this study.

## Limitations

This advisory workflow requires a qualified model and independent verification
for the intended service. Do not use unchecked assumptions for final design.

## References

- [NeqSim JsonProcessBuilder](https://github.com/equinor/neqsim/blob/master/src/main/java/neqsim/process/processmodel/JsonProcessBuilder.java)
