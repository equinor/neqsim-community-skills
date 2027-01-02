# SURF Cooldown Screening

Educational subsea flowline/riser cooldown and no-touch-time screening skill for
public examples and agent guidance.

This skill provides a simple Python `SurfCooldownModel` with placeholder
indicators for the no-touch time (time to reach the hydrate region after
shutdown), the hydrate target temperature, and an operating verdict. It is
intended for learning and workflow scaffolding only.

Supply all absolute temperatures in one scale. Set `temperature_unit="C"`
or `temperature_unit="K"` when the scale is known. Omitted units use a
plausibility check: all values below 150 are interpreted as Celsius, all
values at or above 150 as Kelvin, and values on both sides are rejected.
The check cannot identify every mislabelled input. Use explicit units for
unusual temperatures and verify that inputs have been converted consistently.
The hydrate margin is a nonnegative temperature difference in °C or K, and
`target_temperature_c` is always in Celsius.

## Install

```bash
python -m pip install -e skills/flow-assurance/neqsim-surf-cooldown-screening
```

## Run Example

```bash
python skills/flow-assurance/neqsim-surf-cooldown-screening/examples/basic_surf_cooldown_screening.py
```

## Run Tests

```bash
python -m pytest skills/flow-assurance/neqsim-surf-cooldown-screening/tests
```

## Public Scope

The model does not contain proprietary insulation data, confidential cooldown
specifications, inhibitor dosage rules, or company-specific flow assurance
envelopes. The hydrate equilibrium temperature and the thermal time constant must
come from validated NeqSim calculations. For real work, use validated NeqSim
cooldown and hydrate workflows and qualified flow assurance review.
