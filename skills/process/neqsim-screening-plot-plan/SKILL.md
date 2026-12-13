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

## Workflow

1. Export the solved equipment list and connectivity. Join by area and tag. Include mixers, splitters and pipes even if excluded from the cost register. Flag missing dimensions and review holds.
2. Convert millimetres to metres. Distinguish outside diameter, tangent length, skid footprint and maintenance envelope. Record orientation, centre elevations and nozzle coordinates with source or assumed status. Keep unknown geometry in a separate schedule.
3. Place footprints on equal axes, reserve specified access zones and test intersecting rectangles. Use actual volumetric flow Q in m³/s and a documented velocity v in m/s to screen bore sqrt(4Q/(πv)). Select an available ID and recheck velocity and pressure drop. Mark multiphase lines for hydraulic review.
4. Return a dimensioned plan, coordinates, scale bar, unsized list and clash table. Label inferred routes and elevations. Supply a static view and stream table when interactive HTML is unavailable. Do not infer regulatory clearances.

## Evidence to include

Target NeqSim 3.31.0 or newer. Record the actual engine and plugin versions, input revision, cases executed, checks passed and failed, and assumptions with units and sources. Separate confirmed inputs from screening assumptions. This procedure has been checked structurally only. A user case requires its own numerical validation.
