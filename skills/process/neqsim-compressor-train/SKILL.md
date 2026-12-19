---
name: neqsim-compressor-train
calculation_basis: "neqsim-java"
version: "1.0.0"
description: "Steady gas compressor trains with shared speed, generated maps, cold anti-surge recycle and a gas turbine driver. USE WHEN: modelling staged compression or screening driver load at turndown."
last_verified: "2026-12-19"
requires:
  python_packages: []
  java_packages: [neqsim]
  env: []
  network: []
---

# Common-shaft compressor train

## When to Use

For steady gas compression with a shared shaft, stage maps, cold anti-surge
return and fuel-gas demand. Use `process-study-report` to report the cases.
API basis: NeqSim 3.32.0; example exercised on checkout 9e627f0 on 2026-12-19.

## Inputs

Gas composition and EOS, design mass flow (kg/h), suction and target stage
pressures (bara), cooled temperatures (C), polytropic efficiencies (fractions),
common speed (rpm), control margin (fraction), fuel composition and driver model.

## Outputs

Actual discharge pressures, stage power (kW), surge and stonewall distances,
recycle rates (kg/h), shaft demand and available power (W), fuel (kg/s).

## Engineering Method

1. Solve the full-rate train at specified discharge pressures with polytropic
   calculation enabled and a cooler after each stage. Check gas-only suction.
   At each compressor record inlet `getFlowRate("m3/hr")` (actual, not standard),
   `getPolytropicHead("kJ/kg")` and `getPolytropicEfficiency()`.
2. Call `generateCompressorChartFromDesignPoint(rpm, flow, head, efficiency, 5)`
   once per stage, then `getCompressorChart().setUseCompressorChart(True)`.
   Keep these maps fixed. Start each feed case from fresh net suction gas.
3. In stage order call `setInletStream(suction)` and `setSpeed(rpm)` with
   the **same speed**. Use `AntiSurgeRecycleCalculator(compressor, suction)`,
   `setSurgeControlMargin(0.10)`, `setRecycleCoolerTemperature(30.0, "C")`
   (illustrative), then `solve()`. This changes the compressor inlet.
   Require `isConverged()` and record `getRecycleMassFlow()`. Clone the outlet,
   restore **net** flow with `setFlowRate(net, "kg/hr")`, run that stream
   and the intercooler, then pass the cooled outlet to the next stage.
4. Per case create `GasTurbineUnit("driver", fuel, GasTurbineCatalog.get("LM2500"))`
   with a solved independent fuel stream. Call `addPowerConsumer(compressor)`
   exactly once per stage, then `run()`. Compare `getDemandedPowerW()` with the
   sum of stage powers and `getAvailablePowerW()`. Record `getFuelMassFlowKgPerS()`.

## Python Usage Pattern

Use the Java classes through JPype. For each solved compressor obtain
`point = compressor.getOperatingPointResult()` and call `require_map(point)`
from the supplied example. It raises on an inactive chart, surge, stonewall,
out-of-map status or invalid margins. Cross-check the map limits using
`getSurgeFlowAtSpeed(rpm)` and `getStoneWallFlowAtSpeed(rpm)` on the chart.

## Validation Checklist

- Reject a failed map check, unconverged recycle, mismatched speed, overload
  (`isOverloaded()`) or operation below minimum load (`isBelowMinLoad()`).
- Check actual discharge against delivery limits, suction phase and cooler duty
  at 100%, 70% and 40% feed. Verify net flow does not include spill-back.

## Common Mistakes

Regenerating a map at turndown hides surge. A disabled chart can return
`isWithinChart()` true. A pressure target is not a fixed-speed prediction.

## Limitations

Steady state only. Generated maps and a catalogue driver are screening inputs,
not vendor data. The ideal cold return does not size a recycle valve or cooler.
No inertia, torsional dynamics, trip protection or exhaust-stream modelling
(EvenSol/NeqSim-Colab#546). Require engineering review before operational use.

## Related NeqSim Functionality

`neqsim.process.equipment.compressor.Compressor`, `AntiSurgeRecycleCalculator`
and `neqsim.process.equipment.powergeneration.gasturbine.GasTurbineUnit`.
See [anti-surge](../neqsim-compressor-antisurge-recycle/SKILL.md) and
[dynamic preparation](../neqsim-dynamic-process-preparation/SKILL.md).

## References

[NeqSim 3.32.0 equipment source](https://github.com/equinor/neqsim/tree/v3.32.0/src/main/java/neqsim/process/equipment).
