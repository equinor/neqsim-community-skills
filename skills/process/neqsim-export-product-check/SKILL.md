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

## Workflow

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
