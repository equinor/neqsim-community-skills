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

## Workflow

1. Before searching, record feed envelope, EOS, product methods and limits, variable units, min/max and equipment design limits. Obtain the minimum stabilizer pressure and discrete stage counts. Keep unknown limits open and request them before declaring feasibility.
2. Record utility supply/return temperatures, minimum approaches, pressure losses, electricity and heat prices, currency, year, location factor and hours. Distinguish shaft kW from electrical input. Compare cost per hour as the sum of purchased kW times price per kWh. Do not silently combine cooling and power.
3. Validate the baseline with runProcess. Discover available tools. If runOptimization is absent, run a bounded grid of fresh process copies per stage count. Reject failed convergence, balance failures, infeasible utility approaches and missing specifications. Retain rejected points with reasons.
4. Refine around feasible minima and repeat the winner from a clean state. Report objective breakdown, active limits, slack and distance to each bound. For an endpoint test a step inward and request approval before changing a physical limit. Re-size at design cases and issue a process report with the original and selected definitions.

## Evidence to include

Target NeqSim 3.31.0 or newer. Record the actual engine and plugin versions, input revision, cases executed, checks passed and failed, and assumptions with units and sources. Separate confirmed inputs from screening assumptions. This procedure has been checked structurally only. A user case requires its own numerical validation.
