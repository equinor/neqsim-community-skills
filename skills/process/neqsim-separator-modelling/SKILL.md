---
name: neqsim-separator-modelling
calculation_basis: "screening"
version: "2.0.0"
description: "Educational separator screening with the Souders-Brown gas limit and liquid residence time for a given vessel size, or the needed diameter when the size is unknown. USE WHEN: a task needs public separator capacity screening without proprietary design methods."
last_verified: "2026-12-25"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
---

# Separator Modelling Screening

Use this skill for public, educational gas/liquid separator screening examples. It provides simple indicators that help agents structure early questions before moving to validated process simulation or detailed design.

## When to Use

- When a user asks for a simple separator capacity screening example.
- When an agent needs a public placeholder model for gas load and liquid residence time.
- When examples must run without confidential separator geometry, project data, or company design rules.

## Inputs

- `gas_flow`: gas flow at operating conditions in m3/h.
- `liquid_flow`: liquid flow at operating conditions in m3/h.
- `pressure`: operating pressure in bar (checked, not used in the result).
- `temperature`: operating temperature in C (checked, not used in the result).
- `gas_density`: gas density in kg/m3.
- `liquid_density`: liquid density in kg/m3. It must be higher than the gas density.
- `inner_diameter`: vessel inner diameter in m. **Ask for it.** Without it there is no utilization.
- `length`: tangent-to-tangent length or height in m, used for the liquid volume.
- `orientation`: `"vertical"` (default) or `"horizontal"`.
- `liquid_level_fraction`: liquid height over vessel height (vertical, default 0.3) or over diameter (horizontal, default 0.5).
- `k_factor`: Souders-Brown K in m/s, default 0.107 for a vertical vessel with a mesh pad. Use the K of the installed internals when it is known.

## Outputs

- `gas_load_indicator`: gas velocity over the Souders-Brown limit. Above 1.0 the vessel is too small. `None` without a vessel size.
- `residence_time_indicator`: liquid residence time over the target. Below 1.0 the time is too short. `None` when the liquid volume is unknown.
- `capacity_warning`: `ok`, `watch`, `high`, or `not-evaluated`. `ok` needs both indicators.
- `required_diameter_m`: inner diameter where the gas load is 1.0.
- `gas_velocity_m_s`, `max_gas_velocity_m_s`, `residence_time_minutes`: the values behind the indicators.
- `messages`: what is missing.
- `assumptions`: public assumptions used by the placeholder model.

## Engineering Method

The Python class `SeparatorModel` uses open calculations only:

- the gas limit is `K * sqrt((rho_l - rho_g) / rho_g)` (Souders-Brown), and the gas area is the full cross section of a vertical vessel or the area above the liquid of a horizontal one
- the liquid volume follows from diameter, length and level (heads are left out), or is given with `SeparatorModel(liquid_holdup_volume=...)`
- warnings are thresholds on the two indicators: gas load 0.8 and 1.0, residence time ratio 1.0 and 0.75

This is educational and screening-only logic. It is not a design standard, separator sizing method, vendor method, or replacement for a validated NeqSim process model.

## Python Usage Pattern

```python
from separator_modelling import SeparatorModel

model = SeparatorModel()
result = model.evaluate(
    gas_flow=18_000.0,
    liquid_flow=120.0,
    pressure=55.0,
    temperature=35.0,
    gas_density=18.0,
    liquid_density=720.0,
    inner_diameter=3.0,
    length=8.0,
)

print(result.capacity_warning)
print(result.required_diameter_m)
print(result.gas_load_indicator)
print(result.residence_time_indicator)
```

If the optional `neqsim` Python package is available, the result records that fact so an agent can recommend moving to validated NeqSim calculations. If it is not installed, the example still runs with fallback placeholder logic.

## Validation Checklist

- [ ] Inputs are non-negative where applicable and densities are positive.
- [ ] Example inputs are public and synthetic.
- [ ] Tests cover normal, warning, and invalid-input cases.
- [ ] Results are described as educational screening indicators.
- [ ] Real design work is redirected to validated NeqSim methods and qualified engineering review.

## Common Mistakes

| Symptom | Cause | Fix |
| --- | --- | --- |
| No utilization in the result | Vessel size not given | Give `inner_diameter` and `length`; do not rank the separator against other units without them |
| Treating the result as a design | K = 0.107 m/s is a typical value, not the value of the installed internals | Use validated separator sizing methods and NeqSim process models for design |
| Unrealistic residence time | Liquid flow unit does not match the assumed basis | Keep flow and holdup units consistent |
| Silent bad output | Negative flow or density was passed | Validate inputs and use the provided class checks |

## Limitations

- No proprietary separator internals, demister rules, vendor data, or project standards are included.
- No phase equilibrium calculation is performed.
- No droplet settling, foam, carryover, control, or slugging model is included.
- Not suitable for safety-critical, design, guarantee, or standards-compliance work.

## Related NeqSim Functionality

This educational screening corresponds to validated, rigorous functionality in the NeqSim Java library that a qualified engineer should use for design-grade work:

- `neqsim.process.equipment.separator.Separator` and `neqsim.process.equipment.separator.ThreePhaseSeparator` — rigorous gas/liquid separation with phase equilibrium.
- `Separator.setEntrainment(val, specType, specifiedStream, phaseFrom, phaseTo)` — models imperfect separation / carry-over by transferring a fraction of one phase into another outlet (specType `mole`/`mass`/`volume`; basis `feed` or `product`). The base `Separator` supports `oil->gas`, `aqueous->gas`, `gas->liquid`; `ThreePhaseSeparator` supports all six phase-to-phase paths.
- `neqsim.process.mechanicaldesign.separator.SeparatorMechanicalDesign` — Souders-Brown gas-load factor, retention-time sizing, and demister/inlet-device internals.

In Python the same classes are reachable through the `neqsim` package (for example `from neqsim import jneqsim`).

## References

- NeqSim repository: https://github.com/equinor/neqsim
- NeqSim Skills Guide: https://github.com/equinor/neqsim/blob/master/docs/integration/skills_guide.md
- Public process engineering textbooks for general separator concepts.