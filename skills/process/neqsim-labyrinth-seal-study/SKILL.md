---
name: neqsim-labyrinth-seal-study
version: "0.1.0"
calculation_basis: "data-retrieval"
description: "Prepare compressor labyrinth seal XML for a NeqSim leakage study. USE WHEN: converting gauge pressure, radial clearance and gas composition, checking the requested EOS and rotation, or separating a process labyrinth from a meter or dry gas seal."
last_verified: "2026-12-15"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
---

# Prepare a compressor labyrinth seal case

## When to Use

Read a local `SealSystemConfiguration` file before a straight-through labyrinth
study. Identify the two pressure taps and the direction of the path on the
drawing. A process-side labyrinth, a balance-piston return, a dry seal face
and a vent line carry different flows. Give each path a separate balance.

## Inputs

Use the exact tag names in [the synthetic example](examples/synthetic.xml).
All elements are required except the complete `Orifice` section. Keep the XML
local. Its contents and the resulting JSON may contain sensitive case data.

| Section | Basis |
| --- | --- |
| GasComposition | Equation of state (EOS), component names and mole percentages |
| ProcessConditions | Upstream and downstream gauge pressures in barg, inlet temperature in °C |
| LabyrinthGeometry | Shaft diameter, **radial** clearance, pitch, tooth height and tip width in mm, tooth count, method |
| Rotation fields in LabyrinthGeometry | rpm, teeth on stator or rotor, inlet swirl ratio, roughness in µm, windage flag |
| Orifice | Pipe and bore diameters in mm and tapping arrangement, retained separately |

Supply the gauge reference in bara. The default is 1.01325 bara. Confirm that
both pressures share that reference. State whether the clearance is cold,
as-built, running or worn. Record uncertainty and the source of each dimension.

## Outputs

`read_case` returns a dictionary. Inspect `blockers` before using any values.
A nonempty list stops the stationary Java workflow. A missing or malformed
field, duplicate species or invalid basis raises `ValueError`. A missing file
raises `OSError`. This step performs no flash or leakage calculation.

## Engineering Method

1. Match names to NeqSim's component database. Accept methane through propane,
   normal and iso butane and pentane, n-hexane, nitrogen, CO2, hydrogen and water.
   Map CarbonDioxide, IsoButane and Isopentane to CO2, i-butane and i-pentane.
   Require 100 mol% within 0.00001 percentage point for input rounding. Preserve
   the original sum and divide by it to obtain mole fractions.
2. Add the gauge reference once. Require positive outlet pressure below the
   inlet. Add 273.15 to °C. Multiply mm by 0.001 and µm by 0.000001.
3. Preserve the requested method and EOS. Only PR and SRK have a downstream
   mapping here. For REFPROP or any other EOS, keep the original request blocked.
   An approved alternative belongs in a separate case with its own EOS label.
   Even with the same EOS name, document the implementation, mixing rule and
   interaction parameters before comparing properties.
4. Block nonzero speed, nonzero preswirl, rotor teeth and enabled windage.
   The static model uses none of the roughness data. Keep roughness definitions
   distinct when planning a rotating study.

## Python Usage Pattern

With the skill package available, run in the skill directory.

```python
from labyrinth_seal_study import read_case

case = read_case("examples/synthetic.xml", reference_bara=1.01325)
if case["blockers"]:
    raise ValueError(case["blockers"])
print(case["inlet_bara"], case["outlet_bara"], case["geometry_m"])
```

The synthetic case yields 36.01325 and 33.01325 bara, 315.15 K and
0.00025 m radial clearance. Reconcile these conversions before simulation.

## Validation Checklist

- Check the seal drawing, tooth location, meter location, gas basis and pressure references.
- Confirm the flash gives dry gas. Treat inlet liquid, downstream condensation,
  solver errors, range violations and nonfinite outputs as unresolved.
- Compare nominal, minimum and maximum running clearances at measured backpressures.
  Record method, kg/s, choking flag and validity messages for each point. Check
  for a leakage plateau as backpressure falls. Retain the Neumann tooth states.
- Reconcile against a simultaneous measured flow only after correcting for
  bypasses, buffering, inventory and other branches. Document meter uncertainty.
  Quote the reference temperature, pressure and density for any volume conversion.

## Common Mistakes

Dividing radial clearance by two, interpreting 0 barg as vacuum, using a bore
diameter as a shaft diameter or treating primary vent flow as total labyrinth
flow makes the comparison invalid. A matching method name alone cannot establish
numerical agreement across implementations.

## Limitations

The reader accepts UTF-8 XML up to 64 KiB without a DTD and 1–1000 teeth.
These are import limits. The applicable engineering range depends on the
correlation, geometry, gas state and supporting tests. Independently verify the
straight-through geometry. Use qualified review and vendor data for design.

## Related NeqSim Functionality

After checks, use the NeqSim Java API directly or through `from neqsim import jneqsim`.
Build `SystemPrEos` or `SystemSrkEos` with `inlet_k` and `inlet_bara`,
add the `mole_fractions` on a one-mole basis and apply the documented mixing rule.
The classes below are in `neqsim.process.equipment.compressor.seal`.

- Pass `geometry_m` values to `LabyrinthSealGeometry` setters for shaft diameter,
  radial clearance, tooth pitch, tooth height and tip width with unit `"m"`.
  Set `num_teeth` via `setNumberOfTeeth`.
- Construct `LabyrinthSealFlowCalculator(fluid, geometry)`. Set inlet pressure
  and outlet pressure in `"bara"` and inlet temperature in `"K"`. Select
  `LabyrinthFlowMethod` by `method` and call `calculate()` for each case.
- Read `hasLiquidAtInlet()`, `getValidityViolations()`, `getMassFlowRate("kg/s")`
  and `isChoked()`. For NEUMANN, inspect `getToothPressures("bara")` and
  `getToothTemperatures("K")`. Record the imposed backpressure separately
  from any critical pressure. Never turn a failed run into zero flow.

## References

- [NeqSim labyrinth model, equations, usage and limits](https://github.com/equinor/neqsim/blob/v3.27.0/docs/process/equipment/labyrinth_seal_leakage.md)
- [NeqSim component names](https://github.com/equinor/neqsim/blob/v3.27.0/src/main/resources/data/COMP.csv)
