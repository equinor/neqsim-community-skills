---
name: neqsim-flowsheet-optimization
calculation_basis: "advisory"
version: "0.1.0"
description: "Optimize a constrained flowsheet. USE WHEN: asked to select separator pressures, reboiler duty or compressor stages under export limits."
last_verified: "2026-12-13"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
tags: [process, screening]
min_neqsim_version: "3.31.0"
---

# Optimize a constrained flowsheet

## When to Use

Use this workflow when asked to select separator pressures, reboiler duty or compressor stages under export limits.

## Inputs

Validated base flow, objectives, limits, method, utility costs and decision bounds.

## Outputs

Feasible sampled optimum, rejected runs, constraint margins and boundary warnings.

## Engineering Method



1. Before searching, record feed envelope, EOS, product methods and limits, variable units, min/max and equipment design limits. Obtain the minimum stabilizer pressure and discrete stage counts. Keep unknown limits open and request them before declaring feasibility.
2. Record utility supply/return temperatures, minimum approaches, pressure losses, electricity and heat prices, currency, year, location factor and hours. Distinguish shaft kW from electrical input. Compare cost per hour as the sum of purchased kW times price per kWh. Do not silently combine cooling and power.
3. Validate the baseline with runProcess. Discover available tools. If runOptimization is absent, run a bounded grid of fresh process copies per stage count. Reject failed convergence, balance failures, infeasible utility approaches and missing specifications. Retain rejected points with reasons.
4. Refine around feasible minima and repeat the winner from a clean state. Report objective breakdown, active limits, slack and distance to each bound. For an endpoint test a step inward and request approval before changing a physical limit. Re-size at design cases and issue a process report with the original and selected definitions.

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
    return json.dumps({"workflow": "neqsim-flowsheet-optimization",
                       "result": result, "evidence": evidence}, allow_nan=False)
```

## Validation Checklist

- Confirm case identity, units and the stated input basis.
- Reproduce a baseline and compare one changed input with a fresh run.
- Flag missing or non-finite values, binding limits and failed calculations.

## Common Mistakes

Extrapolating a grid minimum beyond equipment limits can invalidate this study.

## Limitations

This advisory workflow requires a qualified model and independent verification
for the intended service. Do not use unchecked assumptions for final design.

## References

- [NeqSim ProcessAutomation](https://github.com/equinor/neqsim/blob/master/src/main/java/neqsim/process/automation/ProcessAutomation.java)
