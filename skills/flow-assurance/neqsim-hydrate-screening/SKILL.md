---
name: neqsim-hydrate-screening
calculation_basis: "screening"
version: "2.0.0"
description: "Educational hydrate risk screening for natural gas: a public boundary for 20 to 200 bara, or the NeqSim SRK-CPA hydrate temperature when a composition is given. USE WHEN: a task needs a quick hydrate risk triage and should be directed to validated NeqSim methods for real calculations."
last_verified: "2026-12-25"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
---

# Hydrate Screening

Use this skill for a quick, public hydrate-risk screening example. It is intentionally simple and should guide users toward validated NeqSim hydrate calculations for real work.

## When to Use

- When a user asks for a first-pass hydrate risk triage example.
- When only pressure, temperature, and water presence are available. Ask for the composition first: it replaces the public boundary with a real calculation.
- When an agent should explain that validated NeqSim methods are required for real hydrate prediction.

## Inputs

- `pressure`: operating pressure in bar absolute.
- `temperature`: operating temperature in C.
- `water_present`: boolean indicating whether free or condensed water may be present.
- `composition`: optional NeqSim component names and mole amounts. With NeqSim installed the hydrate temperature is calculated with SRK-CPA and free water.

## Outputs

- `risk_level`: `low`, `medium`, `high`, or `unknown` (outside 20 to 200 bara without a composition).
- `margin_indicator`: temperature margin in C above the hydrate boundary.
- `estimated_boundary`: hydrate boundary temperature in C.
- `boundary_source`: `public-indicator` or `neqsim-srk-cpa`.
- `assumptions`: public assumptions and required follow-up.

## Engineering Method

Without a composition the boundary is `-10.4 + 16 log10(P)` C. This is a fit to the SRK-CPA hydrate temperature of a rich natural gas (85 % methane, 7.8 % ethane, 4.4 % propane, 2.8 % butanes): within 1 C from 20 to 100 bara and 1 to 2 C higher at 150 and 200 bara. Leaner gas forms hydrate at a lower temperature. Gas with H2S, or with more propane or butane, can form hydrate at a higher temperature. Risk is `high` up to 2 C above the boundary, `medium` up to 8 C and `low` beyond that. If water is absent, risk is reported as low with an assumption note. If water is present, low margin gives higher risk.

Accept `low` only when `boundary_source` is `neqsim-srk-cpa`, or after a separate NeqSim calculation.

The public boundary is not a thermodynamic hydrate model. Real hydrate calculations should use validated NeqSim methods with a defined fluid composition, water content, inhibitor basis, and operating envelope.

## Study evidence

Before calculation, ask for missing decision-critical limits and inputs. Record approved screening assumptions separately. Complete this table for each result.

| Quantity and unit | Value or range | Source, page and date | Status | Used in fit | Check and residual |
| --- | --- | --- | --- | --- | --- |
| Input or observation | Value | Source | measured, assumed, tuned, fitted or checked | yes/no | signed error or unknown |

Record actual NeqSim version, pinned workflow commit, input revision, tested cases, binding bounds, failed cases, unresolved checks and work excluded. A held-out observation must not be used in the fit.

Confirm the pressure basis and whether water can be present. If water presence
is unknown, keep both scenarios separate. Label the placeholder boundary as
a screening assumption. It cannot serve as an independent equilibrium check.

Include the completed register in the report. Record “not run” for an
unused engine and “unknown” for an unavailable revision. Package availability
alone does not establish which calculation ran.

## Python Usage Pattern

```python
from hydrate_screening import HydrateScreener

screener = HydrateScreener()
result = screener.screen(pressure=80.0, temperature=4.0, water_present=True)

# With a composition and NeqSim installed:
result = screener.screen(
    pressure=80.0,
    temperature=24.0,
    water_present=True,
    composition={"methane": 0.85, "ethane": 0.08, "propane": 0.05, "n-butane": 0.02},
)

print(result.boundary_source)
print(result.risk_level)
print(result.margin_indicator)
print(result.assumptions)
```

If the optional `neqsim` Python package is not available, the composition is ignored and `boundary_source` says so.

## Validation Checklist

- [ ] Pressure is positive and temperature is finite.
- [ ] Water-present and water-absent cases are tested.
- [ ] The placeholder boundary is documented as educational only.
- [ ] Results are not used as inhibitor dosage, design margin, or operating limit.
- [ ] Real hydrate work is redirected to validated NeqSim methods.

## Common Mistakes

| Symptom | Cause | Fix |
| --- | --- | --- |
| Low risk reported despite cold temperature | `water_present=False` was assumed | Confirm water phase, water dew point, and operating history |
| Treating margin as a design safety margin | Placeholder boundary is not thermodynamic | Use validated NeqSim hydrate calculations |
| Missing composition effects | Only pressure, temperature, and water flag were provided | Give `composition`; inhibitors and salt need a separate NeqSim calculation |

## Limitations

- No hydrate phase equilibrium calculation is performed without a composition.
- No salinity, methanol, MEG, kinetics, or transient effects are included.
- No proprietary hydrate curves or company operating envelopes are included.
- Not suitable for flow assurance design, inhibitor dosage, or operating-limit decisions.

## Related NeqSim Functionality

This educational screening corresponds to validated, rigorous functionality in the NeqSim Java library that a qualified engineer should use for design-grade work:

- `neqsim.thermo.system.SystemSrkCPAstatoil` — CPA equation of state for water-bearing natural gas.
- `neqsim.thermodynamicoperations.ThermodynamicOperations#hydrateFormationTemperature()` — rigorous hydrate equilibrium temperature.

In Python the same classes are reachable through the `neqsim` package (for example `from neqsim import jneqsim`).

## References

- NeqSim repository: https://github.com/equinor/neqsim
- NeqSim Skills Guide: https://github.com/equinor/neqsim/blob/master/docs/integration/skills_guide.md
- Sloan and Koh, Clathrate Hydrates of Natural Gases, for public hydrate background.