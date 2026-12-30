---
name: neqsim-pvt-regression-characterization-factor
calculation_basis: "screening"
version: "1.1.0"
description: "Public weighted multi-target regression of a split/characterization factor against measured PVT and separator data (saturation pressure, GOR, stock-tank-oil density, formation volume factor). USE WHEN: a task must calibrate one heavy-end characterization factor so a fluid model reproduces several measured PVT/separator quantities at once, with per-target weights and residual reporting, before rigorous NeqSim EOS regression."
last_verified: "2026-12-17"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
---

# PVT Regression of a Characterization Factor

Use this skill to **regress a single split / characterization factor against
several measured PVT or separator targets at once**, with per-target weights and
explicit residual reporting. It follows standard PVT regression practice (fitting
EOS/characterization parameters to measured PVT experiment values with weights)
and NeqSim's characterization plus PVT-simulation workflow.

The forward model is **injected** by the caller, so this skill has no dependency
on a particular EOS. In practice it wraps a NeqSim characterization + flash /
PVT-simulation evaluation, or the community
`pseudocomponent-split-characterization` and `reference-fluid-synthetic-generation`
skills.

## When to Use

- When one heavy-end factor must reproduce **multiple** measured quantities
  (for example saturation pressure and stock-tank-oil density) simultaneously.
- When targets have **different importance** and need weighting.
- When you must report **per-target residuals** to judge whether the match is
  acceptable.
- When a full EOS regression is not warranted but a calibrated split factor is.

## Inputs

- `forward_model(factor) -> {target_name: predicted_value}`: caller-supplied.
- `targets`: a list of `RegressionTarget(name, measured, weight)`.
- `low`, `high`: bounds of the factor search interval.
- `tol`, `max_iter`: search controls.
- `grid_points`: optional uniform pre-scan (0 by default, or at least 3 points).
- `sensitivity_tol`: absolute variation threshold in the dimensionless weighted
  objective (default 1e-12), independent of the factor interval tolerance.

## Outputs

- `RegressionResult`: fitted factor, objective, per-target residuals and
  predictions, iterations, interval convergence flag, `at_lower_bound`,
  `at_upper_bound`, `objective_span` and `factor_sensitive`.
- `weighted_ssr(predicted, targets)`: the weighted sum of squared relative
  residuals, usable as a standalone objective.

## Engineering Method

Each residual is normalized: `(predicted - measured) / measured`, so quantities
of different magnitude and units contribute comparably. The objective is the
weighted sum of squared relative residuals. The factor is fitted by a robust
golden-section 1-D search — no gradients, but it assumes a unimodal objective
on the refinement bracket. The original endpoints are evaluated explicitly.
For broad or potentially multimodal bounds, `grid_points=21` samples the
interval and refines around the best sampled point. This costs additional
forward evaluations and cannot guarantee a global minimum. Non-finite target
predictions, residuals or objectives raise with the failing factor; use a
physically valid interval rather than interpreting a failed evaluation as a fit.
`objective_span` and `factor_sensitive` describe variation over sampled points,
not proof of parameter identifiability.

Typical targets and units:

| Target | Symbol | Typical unit |
| --- | --- | --- |
| Saturation pressure | `p_sat` | bara |
| Gas-oil ratio | `GOR` | Sm³/Sm³ |
| Stock-tank-oil density | `rho_STO` | kg/m³ |
| Oil formation volume factor | `Bo` | m³/Sm³ |

## Study evidence

Before calculation, ask for missing decision-critical limits and inputs. Record approved screening assumptions separately. Complete this table for each result.

| Quantity and unit | Value or range | Source, page and date | Status | Used in fit | Check and residual |
| --- | --- | --- | --- | --- | --- |
| Input or observation | Value | Source | measured, assumed, tuned, fitted or checked | yes/no | signed error or unknown |

Record actual NeqSim version, pinned workflow commit, input revision, tested cases, binding bounds, failed cases, unresolved checks and work excluded. A held-out observation must not be used in the fit.

Before fitting, agree on target weights, factor bounds and the hold-out set.
Keep independent checks out of `targets`. Report any factor at its bound
and the signed residuals before and after fitting, including checks that worsened.

Include the completed register in the report. Record “not run” for an
unused engine and “unknown” for an unavailable revision. Package availability
alone does not establish which calculation ran.

## Python Usage Pattern

```python
from pvt_regression import RegressionTarget, regress_characterization_factor

def forward(alpha):
    # Replace with a NeqSim characterization + PVT evaluation for this factor.
    fluid = build_fluid_with_split_factor(alpha)
    return {
        "p_sat": saturation_pressure_bara(fluid),
        "rho_STO": stock_tank_oil_density(fluid),
    }

targets = [
    RegressionTarget("p_sat", measured=248.0, weight=2.0),
    RegressionTarget("rho_STO", measured=832.0, weight=1.0),
]
result = regress_characterization_factor(forward, targets, low=0.6, high=3.0)
print(result.factor, result.residuals)
print(result.at_lower_bound, result.at_upper_bound, result.factor_sensitive)
```

## Related NeqSim Functionality

- `neqsim.thermo.characterization.PlusFractionModel` / `PlusCharacterize` — the
  factor (`alpha`/`eta`) regressed here.
- `SystemInterface` + `ThermodynamicOperations` — saturation pressure
  (`bubblePointPressureFlash`), GOR and density via separator/flash calculations.
- For a full EOS parameter regression (kij, Tc, Pc, omega, volume shift), use the
  rigorous NeqSim PVT-simulation and tuning classes rather than this
  single-factor screening.

Pair this skill with `neqsim-pseudocomponent-split-characterization` (the split)
and `neqsim-reference-fluid-synthetic-generation` (generate the fluids).

## Validation Checklist

- Each measured target has a stated value, unit, source, and weight.
- The forward model returns every target name the regression expects.
- Check `converged` (interval width only) and per-target residuals against a
  documented acceptable-match threshold.
- Check both original-bound flags and `factor_sensitive`; a flat sampled
  objective cannot identify the factor, even when the residuals are zero.
- If a bound is active, review its physical basis before changing it; compare
  plausible brackets or use a coarse pre-scan rather than blindly widening.
- Assumptions and limitations are recorded and qualified PVT review is planned.

## Common Mistakes

- A forward model that omits a target name (raises a missing-prediction error).
- A measured value of zero (relative residual is undefined; raises).
- Passing `low >= high` (raises).
- Treating interval convergence as an acceptable fit or global optimum.
- Ignoring a non-finite objective (raises with the failing factor).
- Interpreting a single-factor fit as a full EOS regression.
- Reporting only the fitted factor: also show raw vs tuned vs lab per target, the
  per-sample *predicted* CME/DLE/viscosity error, and a bound flag when the factor
  is pinned at an endpoint (see Reporting tuning quality).
- Tuning an oil characterisation (universal P/A) to a gas-cap or gas-condensate
  sample: the GOR can be matched while the dew point and stock-tank density stay
  wrong. Mark such a fluid NOT TUNED instead of reporting the fit.
- Reusing a cloned NeqSim fluid across trials: clones share kij and volume-shift
  state, so rewrite both on every composition change or earlier trials leak in.

## Reporting tuning quality

Every use of a tuned fluid in a report needs: a per-fluid table of raw, tuned and
lab GOR, stock-tank density and saturation pressure with the fitted parameters and
bound flags; per-sample prediction error (Psat, GOR, STO, CME above/below Psat,
DLE Rs/Bo, viscosity) with mean and worst case; parity and CME/DLE overlay figures;
untuned or inconsistent samples named (a CME referenced to a pressure that differs
from the reported Psat is a lab inconsistency to flag, not to fit). Worked example:
Grane task 2026-10-06 `60_figures_tables.py`; reporting rule in
`neqsim-professional-reporting` Principle 9a.

Also required (Visund task 2026-10-06, `63_tuning_quality.py`):

- Compute the **untuned "before"** with the optimiser start values through the same
  quality function as the tuned "after" (gas: alpha 2, S 0.5, k 1; oil: S from the C7+ MW
  correlation, k 1) and tabulate before and after per sample.
- Give every experiment row a role: `fit target` or `check (not fitted)`. A check metric may
  get worse when a target improves (oil Psat -3 points after the GOR and density fit); say so.
- Process-level calibration (for example the produced-gas heavy-end leaning of the wellstream
  recombination) is not a PVT parameter: list it in `parameters` with fluid
  `wellstream recombination`, its bounds, and the benchmark role per window (calibrated,
  hold-out, fitted separately). Never absorb a PVT or allocation mismatch in one factor on the
  allocated oil: it closes the calibration window and fails the hold-outs.

## Limitations

- Screening-level and single-factor; it does not tune the full EOS.
- The caller's deterministic forward model determines physical accuracy.
- A coarse grid can miss narrow basins; sampled sensitivity is not a formal
  identifiability or uncertainty analysis.
- Acceptable-match criteria (residual thresholds) must be set by the engineer.
- Results require qualified PVT review before design or operational use.

## References

- Whitson, C.H., Brulé, M.R. (2000). *Phase Behavior*, SPE Monograph 20.
- Pedersen, K.S. et al. (2015). *Phase Behavior of Petroleum Reservoir Fluids*, 2nd ed.
- NeqSim: https://github.com/equinor/neqsim
