---
name: neqsim-water-mixing-scale-study
calculation_basis: "advisory"
version: "0.1.0"
description: "Connect measured water chemistry to scale screening along the process. USE WHEN: asked to screen produced and injection water mixtures for precipitation over pressure and temperature profiles."
last_verified: "2026-12-13"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
tags: [process, screening]
min_neqsim_version: "3.31.0"
---

# Connect measured water chemistry to scale screening along the process

## When to Use

Use this workflow when asked to screen produced and injection water mixtures for precipitation over pressure and temperature profiles.

## Inputs

Water analyses, volumetric mixing fractions, local conditions and water flow.

## Outputs

Mineral SI, independent precipitation potentials and validity flags.

## Engineering Method


1. Request both analyses, sampling stage, charge balance, density, ionic units, pH and measurement conditions, alkalinity, dissolved CO₂, Ba, Sr, Ca, Mg, Na, K, Fe, Cl and sulfate. Resolve missing versus measured zero. Record injection schedule and water rates. Flag illustrative water separately from field data.
2. Use neqsim-produced-water-scale-screening for sample review. Define seawater volume fraction and test endpoints plus interior fractions. Convert molality with kg solvent per litre of solution. Mix analytical inventories before speciation. Do not mix pH or SI linearly.
3. Follow the aqueous stream through each station. Record temperature, pressure, gas CO₂ partial pressure and pH model. Use runChemistry with analysis multiMineralScale and waterFlow_LPerDay. Verify units, solver convergence, ion residuals, ionic strength and applicability. When sulfate is absent label sulfate minerals ionAbsent, never assume an empty risk list proves safe operation.
4. Plot SI by fraction and station. Separate calcite, barite, celestite, gypsum and anhydrite where available. Identify the first crossing on each path. Report equilibrium mg/L and kg/day separately. Do not sum independent station potentials. A deposition sequence needs depleted residual water and solids transport. Require measured inhibitor efficacy, adsorption and return curves before forecasting squeeze life.
5. Pair with neqsim-flowline-solids-study. Report input sources, unknowns, unassessed stations and limits. SI is a tendency. Equilibrium mass is neither a deposition rate nor a qualified treatment design.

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
    return json.dumps({"workflow": "neqsim-water-mixing-scale-study",
                       "result": result, "evidence": evidence}, allow_nan=False)
```

## Validation Checklist

- Confirm case identity, units and the stated input basis.
- Reproduce a baseline and compare one changed input with a fresh run.
- Flag missing or non-finite values, binding limits and failed calculations.

## Common Mistakes

Adding equilibrium mass from independent stations can invalidate this study.

## Limitations

This advisory workflow requires a qualified model and independent verification
for the intended service. Do not use unchecked assumptions for final design.

## References

- [NeqSim MultiMineralScaleEquilibrium](https://github.com/equinor/neqsim/blob/master/src/main/java/neqsim/pvtsimulation/flowassurance/MultiMineralScaleEquilibrium.java)
