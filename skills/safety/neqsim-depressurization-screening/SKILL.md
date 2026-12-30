---
name: neqsim-depressurization-screening
calculation_basis: "screening"
version: "1.1.0"
description: "Educational blowdown and depressurization screening with time-to-target and low-temperature flags. USE WHEN: a task needs a public, screening-level blowdown time indicator and auto-refrigeration low-temperature triage without proprietary blowdown design methods."
last_verified: "2026-12-27"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
---

# Depressurization Screening

Use this skill for public, educational emergency depressurization (blowdown) screening examples. It provides a simple time-to-target indicator and an auto-refrigeration low-temperature flag that help agents structure early blowdown questions before moving to a validated transient depressurization model and material low-temperature review.

## When to Use

- When a user asks for a quick, public blowdown time triage example.
- When an agent needs a placeholder estimate of cold-end temperature for a low-temperature flag.
- When examples must run without confidential vessel data, valve sizing, or company blowdown bases.

## Inputs

- `initial_pressure`: starting pressure in bara.
- `target_pressure`: target depressurization pressure in bara.
- `inventory`: vessel gas inventory in kg.
- `vent_mass_rate`: initial mass rate in kg/h at the starting pressure by default.
- `rate_basis`: use `"initial"` for the initial choked rate or `"average"` for the mean over the entire interval to target pressure.
- `composition`: optional mapping of component names to mole fractions summing to one. Requires the NeqSim Python package.
- `relieving_temperature`: starting fluid temperature in C.
- `mdmt`: minimum design metal temperature in C, default -20.

## Outputs

- `blowdown_time_indicator`: dimensionless ratio of estimated blowdown time to a configurable public target time.
- `estimated_blowdown_time_min`: estimated time to reach the target pressure, in minutes.
- `estimated_min_temperature_C`: isentropic temperature at target pressure. This endpoint need not be the minimum along a real trajectory.
- `low_temperature_flag`: `True` when the cold-end estimate is at or below the MDMT.
- `depressurization_warning`: `ok`, `watch`, or `high`.
- `assumptions`: rate basis, temperature model and limitations.

## Engineering Method

For initial inventory $m$, rate $w$ and ratio $r=P_{target}/P_{initial}$, assume an adiabatic rigid vessel with ideal gas and constant exponent $k$. The remaining mass fraction is $r^{1/k}$. For initial choked flow through a fixed orifice, integrating the declining rate gives the following time in hours.

$$t=\frac{m}{w}\frac{2}{k-1}\left(r^{-(k-1)/(2k)}-1\right)$$

With a known average rate, use $t=m(1-r^{1/k})/w$. The time calculation remains gas-only even with composition. Do not use it for liquid inventory, condensation, flashing or a transition out of choked flow.

With composition, a NeqSim SRK TP flash establishes the initial entropy and a PS flash estimates the endpoint. A non-gas phase at either endpoint triggers `high` and invalidates the time estimate. Endpoint checks cannot exclude intermediate condensation. Without composition the ideal gas temperature is $T_0 r^{(k-1)/k}$ in kelvin. In the [reported examples](https://github.com/EvenSol/NeqSim-Colab/issues/846), methane and nitrogen were up to 30 °C colder. The ideal estimate requires at least `watch` within that margin above MDMT. This margin is a triage rule, not a general bound. A gas temperature does not establish vessel wall temperature or material suitability.

This is educational and screening-only logic. It is not a transient depressurization standard, a valve sizing method, a vendor method, or a replacement for a validated NeqSim blowdown model and materials review.

## Python Usage Pattern

```python
from depressurization_screening import DepressurizationModel

model = DepressurizationModel()
result = model.evaluate(
    initial_pressure=100.0,
    target_pressure=7.0,
    inventory=2000.0,
    vent_mass_rate=12000.0,
    relieving_temperature=30.0,
    mdmt=-46.0,
)

print(result.depressurization_warning)
print(result.estimated_blowdown_time_min)
print(result.estimated_min_temperature_C)
print(result.low_temperature_flag)
```

For the SRK endpoint, add `composition={"methane": 1.0}` to the call. Missing NeqSim or an invalid flash raises an error. Omit composition to request the ideal estimate explicitly.

## Validation Checklist

- [ ] Pressures are positive and the target pressure is below the initial pressure.
- [ ] Example inputs are public and synthetic.
- [ ] Tests cover normal, warning, and invalid-input cases.
- [ ] Results are described as educational screening indicators.
- [ ] Real blowdown design is redirected to validated NeqSim transient models, API 521, and qualified review.

## Common Mistakes

| Symptom | Cause | Fix |
| --- | --- | --- |
| Treating `estimated_min_temperature_C` as a design cold-end | Endpoint estimate omits wall heat transfer | Use a validated NeqSim transient depressurization model for design |
| Optimistic blowdown time | Initial rate entered as an average rate | Use transient simulation with valve characteristics |
| Missing low-temperature risk | MDMT not provided at the correct case | Confirm MDMT against the controlling depressurization case |

## Limitations

- No proprietary valve data, vessel geometry, or project blowdown bases are included.
- No transient pressure or temperature profile, heat input, or two-phase behavior is modeled.
- No reaction force, flare back-pressure, or downstream network effects are included.
- Not suitable for safety-critical, design, guarantee, or standards-compliance work.

## Related NeqSim Functionality

This educational screening corresponds to validated, rigorous functionality in the NeqSim Java library that a qualified engineer should use for design-grade work:

- `neqsim.process.safety.depressurization.DepressurizationSimulator` — transient blowdown inventory and time-to-target-pressure.
- `neqsim.process.equipment.valve.SafetyValve` — relief/blowdown valve model inside a process flowsheet.

In Python the same classes are reachable through the `neqsim` package (for example `from neqsim import jneqsim`).

## References

- NeqSim repository: https://github.com/equinor/neqsim
- NeqSim Skills Guide: https://github.com/equinor/neqsim/blob/master/docs/integration/skills_guide.md
- Public depressurization references such as API Standard 521 for general blowdown concepts.
