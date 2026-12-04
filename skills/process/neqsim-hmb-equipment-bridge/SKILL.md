---
name: neqsim-hmb-equipment-bridge
calculation_basis: "screening"
version: "1.0.0"
description: "Early-phase equipment sizing from a process-simulator heat and mass balance: turn a UniSim/HYSYS extraction (or an equipment-summary table) into one NeqSim unit per equipment item, run EquipmentList in SIZED mode with NORSOK P-002 design pressure and a design flow factor, and check NeqSim power/duty against the simulator. USE WHEN: concept, DG1-DG2 or FEED-screening sizing, MEL, weights and cost from an existing H&MB without datasheets."
last_verified: "2026-12-04"
requires:
  python_packages: [jpype1, neqsim]
  java_packages: [neqsim]
  env: []
  network: []
---

# H&MB to NeqSim Equipment Bridge

Early-phase studies often have a finished heat and mass balance (H&MB) in UniSim or HYSYS but no sizing. A full
flowsheet conversion is fragile: old cases often do not solve again in a newer simulator, and a converted flowsheet
must be reconciled stream by stream. Sizing needs much less. Each equipment item needs only its feed (composition,
T, P, flow) and its outlet conditions.

This skill rebuilds every equipment item as an independent NeqSim unit from those values. It then sizes them with
NeqSim's mechanical design and `EquipmentList` (`VesselSizeBasis.SIZED`).

## When to Use

- Concept or FEED-screening sizing, MEL, weight and cost from an existing simulator H&MB.
- A second opinion on equipment sizes from a project H&MB.
- Comparing a simulator H&MB with NeqSim thermodynamics. NeqSim duty and power against UniSim on the same H&MB had a
  median of 1.00 and 1.08 respectively in the qualification, with isentropic efficiency 0.75.

## Workflow

1. Extract the case with NeqSim `devtools/unisim_reader.py`. Use `UniSimReader().read(path, extract_streams=True,
   export_e300=True)` and then `model.to_dict()`. Power and duty come from UniSim when the case is solved, or else from the
   stream enthalpy balance; the source is recorded in `power_source` / `duty_source`.
2. Count the streams without flow. If many streams have no flow, use the simulation report's equipment summary instead.
3. `records, skipped, pkg = records_from_unisim_dict(model_dict)`. This keeps only tag-named units, takes the feeds as
   solved by UniSim, and gets the outlet P/T from the products.
4. Start the JVM and build the units: `FluidTemplate(e300_of_pkg, names)` and `build_process(records, template)`.
5. Run `equipment_rows(process, units, "sized_norsok_design")` (SIZED, NORSOK P-002, design flow factor 1.10).
6. Size every item on its **governing** case. A scrubber sized on a normal-operation case came out 0.79 of the
   datasheet diameter; sized on the maximum-capacity case it came out 1.01.

## Expected accuracy against built plants (2026-12 qualification, 254 comparisons)

| Quantity | NeqSim / datasheet, median |
| --- | --- |
| Vertical scrubber T/T (TR1965 build-up) | 0.94 |
| Vessel ID from one case | 0.81 (envelope and margins in datasheets) |
| Exchanger area without utility specification | 0.47 |
| Design pressure from case MOP | 0.71 (system design pressure governs datasheets) |

## Pitfalls

- Orientation is an input. By default scrubbers are vertical and separators horizontal.
- Dense-phase scrubber feeds are sized as liquid hold-up. Check them by hand.
- Cost is on a US Gulf Coast basis. Calibrate before comparing with Norwegian purchase orders.
