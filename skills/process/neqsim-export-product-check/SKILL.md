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

## Evidence to include

Target NeqSim 3.31.0 or newer. Record the actual engine and plugin versions, input revision, cases executed, checks passed and failed, and assumptions with units and sources. Separate confirmed inputs from screening assumptions. This procedure has been checked structurally only. A user case requires its own numerical validation.
