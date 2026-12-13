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

## Study evidence

Before calculation, ask for missing decision-critical limits and inputs. Record approved screening assumptions separately. Complete this table for each result.

| Quantity and unit | Value or range | Source, page and date | Status | Used in fit | Check and residual |
| --- | --- | --- | --- | --- | --- |
| Input or observation | Value | Source | measured, assumed, tuned, fitted or checked | yes/no | signed error or unknown |

Record actual NeqSim version, pinned workflow commit, input revision, tested cases, binding bounds, failed cases, unresolved checks and work excluded. A held-out observation must not be used in the fit. These procedures target 3.31.0 or newer. Manifest validation does not validate engineering predictions.
