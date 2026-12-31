---
name: neqsim-produced-water-scale-screening
calculation_basis: "screening"
version: "2.1.0"
description: "Public produced-water brine builder and screening-level scale evaluation. USE WHEN: a task needs to turn an ion analysis, preset, or TDS value into a NeqSim-ready electrolyte ion mapping and a quick scale/mixing-incompatibility screening (BaSO4, SrSO4, CaSO4, CaCO3), with a temperature-dependent MCP screening handoff."
last_verified: "2026-12-28"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
---

# Produced Water Scale Screening

Use this skill to build a normalized produced-water (brine) description from an
ion analysis, a built-in preset, or a single total-dissolved-solids value; check
its charge balance; and emit a **NeqSim-ready ion mapping** for
`neqsim.thermo.util.ProducedWaterFluidBuilder`. It also computes
**screening-level** scale saturation indices, a two-water mixing-incompatibility
sweep, and informational CO2/H2S corrosion flags. It is intentionally simple and
should guide users toward validated NeqSim electrolyte-CPA scale calculations for
real work.

## When to Use

- When a user wants to convert a water analysis into a NeqSim electrolyte fluid input.
- When a user asks which oilfield scales (barite, celestite, gypsum/anhydrite, calcite) a water tends to form.
- When screening seawater-injection or commingling incompatibility (formation-water Ba/Sr meeting injected SO4).
- When an agent should explain that validated NeqSim methods are required for design-grade scale and inhibitor work.

## Inputs

- `ions_mg_l`: explicit ion concentrations in mg/L (e.g. `Na+`, `Cl-`, `Ca++`, `Mg++`, `Ba++`, `Sr++`, `SO4--`, `HCO3-`). `HCO3-` is read as the alkalinity reported by the laboratory.
- `preset`: one of `seawater`, `formation_water_high_ba`, `brackish`.
- `tds_mg_l`: total dissolved solids in mg/L (modelled as pure NaCl).
- `temperature_c`: finite temperature above absolute zero in C (default 25.0).
  Outside -5 to 250 °C, a plausibility warning asks the user to verify
  units and liquid-water conditions; this band is not a phase boundary or
  validated model range.
- `pressure_bara`: finite positive absolute pressure in bara (default 1.0).
- `ph`: optional in-situ pH, 0 to 14 (required for calcite screening).
- For corrosion flags: `co2_mol_percent`, `h2s_mol_percent` of the associated gas.

Exactly one of `ions_mg_l`, `preset`, or `tds_mg_l` must be supplied to `build`.

## Outputs

- `tds_mg_l`: sum of ion concentrations in mg/L.
- `molality`: ion molality in mol/kg.
- `ionic_strength_mol_kg`: brine ionic strength in mol/kg.
- `charge_balance_error_pct`: cation-anion imbalance as a percentage.
- `neqsim_components`: mole-fraction mapping of `water` + ions for the NeqSim builder.
- `neqsim_available`: whether the optional NeqSim package is importable.
- `ScaleResult.saturation_index`: `log10(IAP/Ksp)` per mineral; `>0` means supersaturation.
- `ScaleResult.risk` / `MixIncompatibility.risk`: `low`, `moderate`, `high`, or `unknown`. Report with `basis_temperature_c` (25 °C) from the screening or blend result.
- `MixIncompatibility.worst_fraction_a` / `worst_saturation_index`: worst blend point.
- `MixIncompatibility.warnings`: the screening warnings, each with the range of `fraction_a` it covers.
- `corrosion_flags`: human-readable CO2/H2S screening flags.
- `warnings`: non-fatal screening warnings (charge balance, temperature, ionic-strength range, closed-system pH, unsupported ions).

## Engineering Method

Ion concentrations are converted to molality with public molar masses. Activity
coefficients and water activity come from the **Pitzer model** (Harvie, Moller and Weare
1984) with the 25 degC parameters of the public-domain USGS PHREEQC database
`pitzer.dat`. It covers seawater and concentrated brines up to an ionic strength of
6 mol/kg; above that every risk is `unknown`. The saturation index is
`SI = log10(IAP / Ksp)` with `log10 Ksp` of -9.844 (barite), -6.658 (celestite), -4.601
(gypsum, with the water activity squared) and -8.501 (calcite). The carbonate activity
follows from the bicarbonate activity and pH.

pH does not mix linearly. The mixing sweep blends ions on a volume basis, conserves
alkalinity and total dissolved carbon, and solves for the pH of the closed mix. There is
no gas phase and no pressure drop: CO2 that leaves the water raises both pH and calcite
risk.

Risk bands: `SI >= 0.5` high, `SI >= 0.0` moderate, otherwise low; missing ions or pH give
`unknown`.

Checked 2026-12-25 against PHREEQC 3 (phreeqpython 1.6.2): with `pitzer.dat`, mixed pH
within 0.002 and calcite, barite and celestite within 0.01 for ten formation water and
seawater mixes and evaporated seawater; with `phreeqc.dat`, calcite within 0.13 for the same mixes. Gypsum
in evaporated seawater reaches saturation between 2.8 and 3.5 times, as published.

For a temperature-dependent screening comparison, use MCP `runFlowAssurance` with
`analysis: "scalePrediction"` at the actual temperature and pressure. Pass the
water chemistry as top-level concentrations and follow the returned assumptions,
warnings and quality gate. See the [synthetic hot-water example](README.md#hot-water-comparison).
Retain the 25 °C basis with the Python risk bands. Coupled mineral equilibrium and
precipitation qualification require a separate, applicable electrolyte model and evidence.

## Study evidence

Before calculation, ask for missing decision-critical limits and inputs. Record approved screening assumptions separately. Complete this table for each result.

| Quantity and unit | Value or range | Source, page and date | Status | Used in fit | Check and residual |
| --- | --- | --- | --- | --- | --- |
| Input or observation | Value | Source | measured, assumed, tuned, fitted or checked | yes/no | signed error or unknown |

Record actual NeqSim version, pinned workflow commit, input revision, tested cases, binding bounds, failed cases, unresolved checks and work excluded. A held-out observation must not be used in the fit.

Confirm the water analysis, sample conditions and mixing basis. Mark a preset
or a NaCl estimate from total dissolved solids as assumed. Identify the source
of in-situ pH or list calcite as unchecked when pH is missing.

Include the completed register in the report. Record “not run” for an
unused engine and “unknown” for an unavailable revision. Package availability
alone does not establish which calculation ran.

## Python Usage Pattern

```python
from produced_water_scale_screening import ProducedWaterBuilder, ScaleScreener

builder = ProducedWaterBuilder()
formation = builder.build(preset="formation_water_high_ba", ph=6.5)
seawater = builder.build(preset="seawater", ph=8.1)

# NeqSim electrolyte-CPA builder input:
print(formation.neqsim_components)

screener = ScaleScreener()
for result in screener.screen(seawater).results:
    print(result.salt, result.saturation_index, result.risk)

# Seawater-injection incompatibility (Ba/Sr meeting SO4):
for item in screener.mixing_incompatibility(formation, seawater):
    print(item.salt, item.worst_fraction_a, item.worst_saturation_index, item.risk)
```

If the optional `neqsim` Python package is available, the result records that
fact so an agent can recommend moving to validated NeqSim scale workflows. If
not, the example still runs with the public screening logic.

### Silica handoff to NeqSim

The Python `ScaleScreener` does **not** screen silica. NeqSim 3.30.0 provides
`SilicaScaleSaturation` for an activity-based screen of amorphous silica,
chalcedony and quartz. Supply H4SiO4 and water activities from a separately
qualified aqueous speciation model; total dissolved silicon is not H4SiO4
activity. For example, with illustrative logarithmic activities at 25 C:

```python
from neqsim import jneqsim

silica = jneqsim.pvtsimulation.flowassurance.SilicaScaleSaturation
log_k = silica.log10DissolutionConstantAtOneAtmosphere(
    silica.Mineral.AMORPHOUS, 298.15
)
si = silica.saturationIndex(-3.0, 0.0, log_k)
print(si)  # approximately -0.339
```

The reference equilibrium constants are for 1 atm and 25-100 C. For elevated
pressure, use a qualified pressure-corrected log K at the same temperature and
pressure as the activities. The native calculation does not determine aqueous
speciation, precipitation amount, deposition rate or inhibitor dose. An SI
above zero indicates supersaturation, not a predicted deposit.

## Validation Checklist

- [ ] Exactly one of `ions_mg_l`, `preset`, or `tds_mg_l` is provided.
- [ ] Ion concentrations are finite and non-negative.
- [ ] Temperature and absolute pressure are valid; verify liquid-water conditions
  when the plausibility warning appears. Invalid directly constructed water
  inputs give unknown scale results and skipped corrosion screening.
- [ ] Charge balance error is reviewed (warned above 10%).
- [ ] pH is supplied when calcite screening is required.
- [ ] Results above 6 mol/kg ionic strength are `unknown` and rerun with NeqSim.
- [ ] Saturation indices are not used as inhibitor doses, deposition rates, or operating limits.
- [ ] Silica activities and equilibrium constants have a qualified, matching temperature and pressure basis.
- [ ] Real scale work is redirected to validated NeqSim electrolyte-CPA methods and qualified review.

## Common Mistakes

| Symptom | Cause | Fix |
| --- | --- | --- |
| Calcite always `unknown` | pH not supplied | Provide in-situ pH so `[CO3--]` can be derived |
| BaSO4 `unknown` for a single water | No sulfate (or no barium) present | Use the mixing sweep with a sulfate-bearing water |
| All risks `unknown` for a strong brine | Ionic strength above 6 mol/kg | Review model coverage and use a qualified brine activity model |
| Mixed pH is close to the pH of the CO2-rich water | Correct: alkalinity and dissolved carbon mix, pH does not | Do not average pH by hand |
| Calcite risk too low after a pressure drop | The mix is a closed system; CO2 that flashes off raises the pH | Rescreen with the pH after degassing |
| Ion ignored | Unrecognized ion name | Use supported names (`Na+`, `Ca++`, `Ba++`, `SO4--`, ...) |

## Limitations

- Activity coefficients, equilibrium constants and solubility products are for 25 degC; no temperature or pressure dependence.
- Concentrations in mg/L are used as mg per kg of water. The index is then about 0.05 too low at 150 g/L.
- The Python screening and mixing sweep do not calculate silica saturation.
- No kinetics, supersaturation ageing, or deposition modelling.
- No proprietary scale models, inhibitor correlations, or company operating limits.
- Not suitable for scale-management design, inhibitor selection, or operating-limit decisions.

## Related NeqSim Functionality

This educational screening corresponds to validated, rigorous functionality in
the NeqSim Java library that a qualified engineer should use for design-grade work:

- `neqsim.thermo.util.ProducedWaterFluidBuilder` — builds an electrolyte-CPA produced-water system from TDS, a type preset, or explicit ions (the `neqsim_components` mapping feeds `createFromIons`).
- `neqsim.thermodynamicoperations.ThermodynamicOperations#checkScalePotential(int)` — Java scale-potential API for an electrolyte-CPA fluid. On MCP, use the screening route above.
- `neqsim.thermodynamicoperations.ThermodynamicOperations#addIonToScaleSaturation(int, String, String)` — register a scale salt / ion pair for saturation tracking.
- `neqsim.process.chemistry.scale.ElectrolyteScaleCalculator` — activity-corrected saturation index (CaCO3, BaSO4, CaSO4, SrSO4) from ion mg/L.
- `neqsim.process.chemistry.scale.ScaleKinetics` — induction time and reaction-vs-transport growth regime on top of a saturation index.
- `neqsim.process.chemistry.scale.BrineMixingScaleEvaluator` — mixing-fraction sweep for incompatible brines (worst mineral and mixing fraction).
- `neqsim.pvtsimulation.flowassurance.SilicaScaleSaturation` — activity-based silica saturation using externally supplied speciation, available in NeqSim 3.30.0 and later.
- `neqsim.process.corrosion.PipeSegmentIntegrity` — coupled per-segment CO2 corrosion + CaCO3 scale profile along a `PipeBeggsAndBrills` line (locate worst corrosion/scale segments).

In Python the same classes are reachable through the `neqsim` package (for
example `from neqsim import jneqsim`).

## References

- NeqSim repository: https://github.com/equinor/neqsim
- NeqSim 3.30.0 silica example: https://github.com/equinor/neqsim/tree/v3.30.0/examples/produced-water-compatibility
- NeqSim Skills Guide: https://github.com/equinor/neqsim/blob/master/docs/integration/skills_guide.md
- NORSOK M-001 (materials selection) and ISO 15156 / NACE MR0175 (sour service) for the corrosion-flag context.
- Public oilfield-scale literature on barite/celestite/calcite saturation for background.
