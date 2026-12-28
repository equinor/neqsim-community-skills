---
name: neqsim-pressure-drop-screening
calculation_basis: "screening"
version: "1.1.0"
description: "Educational single-phase line pressure-drop screening against a recommended pressure-gradient guideline. USE WHEN: a task needs a public, screening-level Darcy-Weisbach pressure-drop estimate and a check against NORSOK P-002 / GPSA style line pressure-gradient guidelines before detailed hydraulic design."
last_verified: "2026-12-25"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
---

# Pressure Drop Screening

Use this skill for public, educational line pressure-drop screening. It estimates a single-phase Darcy-Weisbach pressure gradient and compares it to a recommended pressure-gradient guideline so an agent can flag lines that may exceed standard hydraulic limits before moving to validated line sizing.

## When to Use

- When a user asks whether a line pressure drop sits within recommended limits.
- When an agent needs a quick pressure-gradient triage to scope a hydraulic or debottlenecking study.
- When examples must run without confidential piping classes, project line lists, or company piping specs.

## Inputs

- `fluid_velocity`: actual flowing velocity in the line in m/s.
- `mixture_density`: flowing mixture density in kg/m3.
- `viscosity`: flowing dynamic viscosity in Pa.s.
- `pipe_inner_diameter`: pipe inner diameter in m.
- `length`: line length used for the total pressure drop in m, default 100.0.
- `roughness`: absolute pipe roughness in m, default 4.6e-5 (commercial steel).
- `guideline_bar_per_100m`: recommended maximum pressure gradient in bar per 100 m, default 0.5. It is a limit for plant piping and decides the result only for lines up to 1 km.
- `inlet_pressure`: inlet pressure in bar absolute. **Ask for it for every line above about 1 km.** Velocity and density must be the values at the inlet.
- `required_arrival_pressure`: lowest acceptable outlet pressure in bar absolute.
- `compressible`: `True` for gas, `False` for liquid. The default decides from the density (gas below 400 kg/m3).

## Outputs

- `reynolds_number`: flow Reynolds number.
- `friction_factor`: Darcy friction factor from laminar or Haaland turbulent form.
- `dp_per_100m_bar`: pressure gradient at the inlet in bar per 100 m.
- `dp_total_bar`: total pressure drop in bar. `None` when the line uses up its pressure.
- `outlet_pressure_bara`: outlet pressure when `inlet_pressure` is given.
- `pressure_exhausted_length_m`: where the pressure runs out, for a line that is not feasible.
- `guideline_ratio`: ratio of the pressure gradient to the recommended guideline.
- `pressure_drop_warning`: `ok`, `watch`, `high`, `inlet-pressure-needed` (long line without inlet pressure) or `not-feasible` (the line needs more pressure than it has).
- `messages`: the reason, and what to check.
- `assumptions`: public assumptions used by the placeholder model.

## Engineering Method

The Python class `PressureDropModel` uses open, published correlations only:

- the Reynolds number uses the standard `Re = rho v D / mu` form.
- the friction factor uses `f = 64 / Re` in laminar flow and the public Haaland explicit approximation of the Colebrook equation in turbulent flow.
- the pressure gradient uses the Darcy-Weisbach form `dP/L = f (1/D) (rho v^2 / 2)`.
- a gas line with a given inlet pressure uses the isothermal form with constant Z, `outlet^2 = inlet^2 - 2 inlet dP`, where `dP` is the drop at inlet density. For methane at 10 C in a 0.6 m line it is within 5 bar of a stepwise CoolProp solution down to an outlet of 70 bara from 180 bara.
- a drop above 10 % of the inlet pressure gives `watch`: confirm it with NeqSim.
- the guideline ratio compares the pressure gradient to a configurable recommended gradient aligned with NORSOK P-002 and GPSA style line pressure-gradient guidelines.

This is educational and screening-only logic. It is not a piping standard, a line sizing method, a vendor method, a two-phase or transient hydraulic method, or a replacement for validated hydraulic design and a qualified process engineering review.

## Python Usage Pattern

```python
from pressure_drop_screening import PressureDropModel

model = PressureDropModel()
result = model.evaluate(
    fluid_velocity=12.0,
    mixture_density=50.0,
    viscosity=1.2e-5,
    pipe_inner_diameter=0.2,
    length=100.0,
)

print(result.pressure_drop_warning)
print(result.dp_per_100m_bar)
print(result.guideline_ratio)
```

If the optional `neqsim` Python package is available, the result records that fact so an agent can recommend moving to validated NeqSim hydraulic models (for example `PipeBeggsAndBrills`) for real pressure-drop calculations. If it is not installed, the example still runs with public placeholder logic.

## Related NeqSim Functionality

For validated pressure-drop calculations, redirect to existing NeqSim classes instead of this screening placeholder:

- `neqsim.process.equipment.pipeline.PipeBeggsAndBrills` — Beggs and Brills multiphase pipe flow with elevation, holdup, and friction.
- `neqsim.process.equipment.pipeline.AdiabaticTwoPhasePipe` and `neqsim.fluidmechanics` flow solvers — rigorous single and two-phase hydraulics.
- `neqsim.process.mechanicaldesign.heatexchanger.ThermalDesignCalculator` — tube-side `f L/D (rho v^2 / 2)` pressure drop inside exchangers.

This skill is a public triage layer that decides when to invoke those validated models.

## Validation Checklist

- [ ] Inputs are positive and densities, velocities, and viscosities are in SI units.
- [ ] Example inputs are public and synthetic.
- [ ] Tests cover laminar, turbulent, warning, and invalid-input cases.
- [ ] Results are described as educational screening indicators.
- [ ] Real hydraulic design is redirected to validated methods, NORSOK P-002, GPSA, and qualified review.

## Common Mistakes

| Symptom | Cause | Fix |
| --- | --- | --- |
| Pressure gradient looks too low | Density taken at standard rather than flowing conditions | Evaluate density at line pressure and temperature |
| Friction factor looks wrong near Re 2000 | Mixing laminar and turbulent forms at transition | Treat the transition band as approximate and validate with detailed hydraulics |
| Drop larger than the pressure available | `inlet_pressure` not given | Give it; the skill then answers `not-feasible` |
| Guideline never triggers | Guideline gradient set too high | Use a service-appropriate gradient per NORSOK P-002 / GPSA style limits |

## Limitations

- No proprietary piping classes, project line lists, or company piping specs are included.
- No two-phase, slug, flashing, or transient pressure-drop modelling is performed.
- No fittings, valves, elevation, or acceleration pressure losses are included.

## References

- NeqSim repository: https://github.com/equinor/neqsim
- NeqSim Skills Guide: https://github.com/equinor/neqsim/blob/master/docs/integration/skills_guide.md
