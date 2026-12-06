---
name: neqsim-thermowell-wake-frequency
calculation_basis: "screening"
version: "1.0.0"
description: "Screening wake-frequency check of thermowells (fs/fn at most 0.4, ASME PTC 19.3 TW-2016 style) and how pressure or flow changes move it. USE WHEN: a pressure reduction, rate increase or bypass change raises gas velocity at a thermowell, operations trend a frequency ratio, or a thermowell vibration or fatigue question needs a velocity, margin or lowest-pressure estimate."
last_verified: "2026-11-30"
requires:
  python_packages: ["numpy"]
  java_packages: []
  env: []
  network: []
---

# Thermowell Wake-Frequency Screening

Vortex shedding behind a thermowell has the frequency fs = St V / D (St about 0.22, V the gas velocity, D the tip diameter). The thermowell is acceptable when fs stays below 0.4 of its natural frequency fn (the criterion of the vendor calculations based on ASME PTC 19.3 TW-2016). The ratio is proportional to velocity, and velocity at a given thermowell scales with the gas flow and the inverse of the absolute pressure.

## When to Use

- A pressure reduction in a separator or line, a rate increase, a new well tie-in or a bypass change raises the gas velocity at thermowells.
- Operations trend a frequency ratio (for example "keep it below 0.4") and need to know how much pressure or rate is left.
- A thermowell leak, crack or fatigue question needs a velocity at the limit or a screening natural frequency.

## Inputs

- Thermowell geometry: unsupported (insertion) length, root diameter, tip diameter, bore, material (duplex 2205: E about 1.95e11 Pa, density 7800 kg/m3).
- Gas velocity at the thermowell, or the ratio measured today (X0) with the pressure and flow factor of the change.

## Outputs

- natural frequency, wake frequency, ratio, velocity at the 0.4 limit, margin in percent velocity, status (`ok`, `watch`, `near limit`, `exceeds`).
- `ratio_after_change`, `lowest_pressure_barg`, `allowed_flow_factor` for a pressure or rate change from a known ratio today.

For status classification, a ratio within `1e-12` relative tolerance below the
limit is treated as `exceeds` to avoid a non-conservative rounding result.

## Python Usage Pattern

```python
from thermowell_wake_frequency import ThermowellGeometry, evaluate, ratio_after_change, lowest_pressure_barg, allowed_flow_factor

tw = ThermowellGeometry(0.28, 0.038, 0.025, 0.0065)        # tapered 38/25 mm, 280 mm
print(evaluate(tw, 15.0).ratio)                               # screening ratio at 15 m/s
print(ratio_after_change(0.37, 1.0, 57.8, 56.0))              # X0 = 0.37, pressure 57.8 -> 56.0 barg
print(lowest_pressure_barg(0.37, 57.8))                       # pressure at ratio 0.4
print(allowed_flow_factor(0.37, 57.8, 56.0))                  # largest flow growth at 56.0 barg
```

## Engineering Method

- Euler-Bernoulli hollow tapered cantilever by finite elements, shank mass only. Against two vendor calculations (ratio 0.38 at 45 m/s, 0.40 at 28 m/s for Autek 35 mm tip wells) the screening frequency was 4 % and 11 % high, so treat fn as +-10 % and use `natural_frequency_override_hz` when the vendor value is known.
- Helical-strake wells (for example Autek HELI) and twisted-square wells (Emerson) suppress vortex shedding; the wake-frequency criterion is then not the design basis, but drag stress (steady, scales with density times velocity squared) still applies.
- Thermowells with a support collar or a weld-on-pipe design are outside the simple criterion; use the vendor calculation.
- Velocity scaling holds temperature and compressibility constant unless given; give both when the change is large.

## Validation Checklist

- Compare the screening natural frequency with the vendor value when one exists (expected within about 10 %).
- Check the pressure, density and velocity of the vendor calculation against operation.
- Read today's ratio (or velocity and line size) at each thermowell before using the lowest-pressure or allowed-flow helpers.
- Treat results as screening: the vendor calculation and the instrument discipline decide.

## Common Mistakes

| Mistake | Fix |
|---|---|
| Using the design velocity of the vendor calculation as today's velocity | The calculation basis (pressure, density) may differ from operation; check both |
| Assuming a pressure reduction in one vessel changes all thermowells equally | Velocity scales with the pressure at that thermowell; use the pressure chain of the line |
| Treating the ratio limit as a fatigue life | 0.4 is a design criterion, not a life; the stress and fatigue check of the vendor still applies |
| Ignoring the bypass or recycle in a line | Flow in lines around exchangers and recycle changes with valve positions; recompute the flow at the thermowell |

## Limitations

Screening only: no flange or collar flexibility, no stress or fatigue calculation, no two-phase or liquid service, constant Strouhal number, velocity scaling by flow and pressure only. Helical-strake, twisted-square, weld-on-pipe and collar-supported designs follow the vendor calculation.

## References

- `neqsim-flow-induced-vibration-screening` (main-line rho v^2 triage; thermowells are small-bore failure locations) and `neqsim-acoustic-induced-vibration-screening`.
- An installed enterprise overlay may add site evidence (drawings, incident and maintenance records).
