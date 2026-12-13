---
name: neqsim-pseudocomponent-split-characterization
calculation_basis: "screening"
version: "1.1.0"
description: "USE WHEN: Pedersen or Whitson gamma plus-fraction characterization from laboratory PVT studies, heavy-end QC, contamination review and fluid reports via NeqSim. Also screening splits, lumping, delumping and universal paraffinic-aromatic split factors."
last_verified: "2026-12-13"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
---

# Pseudocomponent Split-Factor Characterization

## Detailed laboratory route

Use with `fluid-characterization-agent` and `neqsim-fluid-quality-check`.
The local checks are screening; the optional detailed route needs the NeqSim
PVT study toolkit with the selected split, Java and report dependencies.
Do not substitute the standalone gamma helper for the Java EOS workflow.

1. **Freeze evidence.** Start with `neqsim pvt-study --init study_inputs`.
   Transcribe each bottle, test and composition from its source, including
   revision, page/table, units, uncertainties, raw totals, sampling depth,
   transfer and opening conditions. Cross-check OCR against original tables.
   Resolve dry/wet, mass/mole, gauge/absolute, standard conditions and
   whether a row is an individual cut or a cumulative plus. Check reservoir
   state versus sampling pressure, bubble/dew point, replicate analyses and
   observed phase loss. Never normalize away a missing component.
2. **Admit samples individually.** Apply the contamination skill before
   recombination. Record `contamination_review` on each sample with
   `disposition: clean`, `evidence` and `reviewer` only after documented
   review. A reviewed derived case uses `reviewed_correction` and requires
   additional source references `correction_record`, `cut_property_review`
   and `independent_check`. The gate checks documentation, not its truth.
   Retain raw, low, nominal and high as separate records, not blended
   bounds. Never use contaminated observations as clean fitting targets.
   For unresolved samples issue a QC-only report: intended use, source
   register, conflicting evidence, failed checks, missing tests and exact
   release conditions. No inferred clean EOS.
3. **Recombine on the lab basis** [3]. Match concurrent gas/liquid samples
   and separator P/T. Convert measured phase volumes to moles with their
   own reference densities and molar masses (gas Z on the reported basis).
   Verify component and mass closure, recomputed GOR and flash back to
   separator compositions. Keep adjusted ratios distinct from observations.
   Use `pvt_separator_mass` and `pvt_dle_mass` audits where applicable.
4. **Resolve the assay before tuning** [1-3]. Keep measured light ends and
   ordered TBP cuts; split only the unresolved terminal plus. Compare the
   entire TBP + plus block with independently reported bulk values for the
   same range. For mole fractions z, molecular weights M and cut densities
   d, use sum(z M)/sum(z) and sum(z M)/sum(z M/d); the latter assumes
   additive reference volumes, not live-oil density. Check cut continuity,
   carbon-number trends, outliers and density reference temperature.
5. **Specify one method** in `fluid.characterization`. Keep the EOS and TBP
   property correlation separate from the distribution model:

   - `plus_fraction_model: Pedersen` [1]: exponential mole numbers by
     carbon number, log-carbon-number density trend. Inspect the transition
     from the last measured cut and conservation of plus moles, mass and
     reference volume. Do not provide gamma settings.
   - `plus_fraction_model: Whitson Gamma Model` [2]: specify `gamma_alpha`
     (positive shape) and `gamma_eta_g_mol` (positive lower MW below the
     plus mean). Use the measured cut boundary and fit shape to independent
     extended GC/TBP bin totals when available; compare integrated bin
     fractions on the measured basis, not point densities. A mean alone
     cannot identify both parameters. Document any assumed shape, vary it
     in separate cases and label the result conditional. Never conflate
     an exponential gamma in MW with Pedersen in carbon number.

   Record `lumps`, EOS, volume correction, viscosity method and mixing
   rule. Compare a finer slate with the delivery slate at identical test
   points before regression; reject material lumping drift. Inspect the
   actual split/model audit; a missing plus is not a performed split.
6. **Test then calibrate** [3]. Predeclare data roles, uncertainty, weights,
   physical bounds and absolute acceptance limits before seeing residuals.
   Replay the actual CCE, oil DLE or condensate CVD, separator stages and
   viscosity at reported conditions. Check saturation separately, CCE
   continuity/compressibility, DLE Rs and Bo trends, CVD withdrawal and
   dropout basis, gas Z, densities and stage yields. Keep unsupported
   observations in a separate comparison table, never relabel them.
   The study runner fits only bounded constant symmetric BIPs to CCE
   relative volume. Preserve the untuned baseline and reserve complete
   independent experiments; no splitting rows or selecting a method on
   the final holdout. Use `study.mode: simulation_only` without an eligible
   fit and holdout, and make no calibrated-model claim.
7. **Report and verify.** Run the gated study below. Show scope and verdict
   first, sample decisions, changes from raw analyses, uncertainty cases,
   source-to-lump mapping, measured/baseline/fitted curves and signed
   residuals with units by experiment and role, largest deviations and
   bound hits. State the validity range and gaps. Inspect the rendered
   report for clipped tables, labels and missing phases. Require successful
   validation and fresh-process E300 replay, full parameters and BIP matrix,
   model ID and qualified review before handover. A failed run is diagnostic.

### Executing the lab gate

Run `python -m pseudocomponent_split.study study.yaml --out NEW_CASE` with
the selected interpreter. Use a new directory for each run. Add this top-level
record to the study (illustrative values only; replace with lab evidence):

```yaml
bulk_assay:
  reference_basis: "C7+ at 15 C and 1.01325 bara"
  targets:
    mole_fraction: {value: 0.27, tolerance: 0.001, source: "GC table 1"}
    molar_mass_kg_mol: {value: 0.157, tolerance: 0.002, source: "Table 2"}
    density_g_cm3: {value: 0.804, tolerance: 0.005, source: "Table 3"}
```

Each sample needs the review fields above. The command writes a QC-only
`sample_review.html` and exits nonzero on a sample/assay gate error, or
saves `reviewed_input.json` and runs the strict study in `study/`. Later
simulation, regression and export failures retain the toolkit diagnostics.

Use the selected toolkit interpreter. Supply the actual density basis and
independent bulk measurements as `targets` keyed by `mole_fraction`,
`molar_mass_kg_mol` and `density_g_cm3`, each with `value`, absolute
`tolerance` and `source`. Missing bulk checks require a written `assay_review`
on the modeled sample; a failing check blocks modeling. The gate returns
a copy with the audit in the sample register. Save that copy with the
case inputs; calling the core CLI alone does not run this community gate.

```python
from pseudocomponent_split import prepare_lab_study
from pvt_study import load_study, run_pipeline

case = prepare_lab_study(load_study(path), reference_basis=basis, targets=targets)
summary = run_pipeline(case, out_dir, strict=True)
```

## Standalone screening route

Use this skill to represent a reservoir fluid with a **small, controllable
number of adjustable factors** instead of building a bespoke characterization
for every fluid. It provides three plant-agnostic, dependency-free building
blocks:

1. A **Whitson three-parameter gamma** molar split of a plus fraction (C7+),
   governed by a single split/characterization factor `alpha`.
2. A **lumping split factor** computed from a detailed reference composition.
3. A **delumping** reconstruction that turns a lumped composition back into
   detailed components using that split factor.

These are screening-level helpers. For design-grade work, move to the rigorous
NeqSim `neqsim.thermo.characterization` Java classes described below.

## When to Use

- When a fluid must be described by detailed light components plus a heavy
  pseudocomponent set, and you want one factor to control the heavy-end split.
- When you have a **reference fluid** and want to generate representative or
  synthetic fluids by adjusting the split factor.
- When a **lumped** composition (few components) must be **delumped** back to a
  detailed composition using the internal distribution of a reference fluid.
- When you need a transparent, reproducible split before running the rigorous
  NeqSim characterization for design-grade work.
- When a fluid is represented on a **universal Paraffinic-Aromatic (P/A)** set
  (fixed 10 light + N paraffinic + N aromatic heavy lumps) and its heavy-end
  character is carried by a single **split factor S** (the paraffinic fraction
  of each heavy lump), as in a universal paraffinic-aromatic characterisation.

## Inputs

- `z_plus`: total mole fraction of the plus fraction, in `(0, 1]`.
- `m_plus`: average molar mass of the plus fraction (g/mol).
- `boundaries`: increasing molar-mass boundaries (g/mol); `n+1` values give `n`
  pseudocomponents. The last boundary may be `math.inf`.
- `alpha`: gamma shape / split factor (`> 0`; `1.0` = exponential heavy end).
- `eta`: minimum molar mass of the distribution (g/mol).
- `full_composition` and `lumping_scheme` for the split-factor / delumping path.

## Outputs

- `GammaSplitResult`: per-pseudocomponent mole fractions and average molar masses.
- `SplitFactorResult`: per-component split factors and per-lump totals.
- Delumped detailed composition (tuple of mole fractions).

## Engineering Method

### Whitson gamma split

The heavy end is described by the three-parameter gamma probability density

$$ p(M) = \frac{(M-\eta)^{\alpha-1}\,\exp\!\left(-\frac{M-\eta}{\beta}\right)}{\beta^{\alpha}\,\Gamma(\alpha)}, \qquad \beta = \frac{M_{+}-\eta}{\alpha} $$

where `M` is molar mass, `eta` the minimum molar mass, `alpha` the split factor,
and `M+` the plus-fraction average molar mass. Mole fractions in each molar-mass
interval are obtained from the regularized lower incomplete gamma function
`P(alpha, y)`, and each pseudocomponent's average molar mass from
`P(alpha+1, y)`. `alpha = 1` yields an exponential (Pedersen-like) distribution;
higher `alpha` narrows the distribution and lightens the tail.

### Lumping split factor and delumping

For each lump, the split factor of a detailed component is its mole fraction
divided by the lump total (each lump's factors sum to 1). A lumped composition
is delumped by multiplying each lump value by its component split factors. This
is the standard lumping / delumping convention.

### Universal Paraffinic-Aromatic (P/A) split factor S

The universal paraffinic-aromatic characterisation keeps one fixed component set
(10 light + N paraffinic + N aromatic heavy lumps) and carries each feed's
heavy-end character in a single split factor. For heavy lump `i` with total mole
fraction `Z_i`, the split factor `S_i` (the paraffinic fraction) divides it into
a paraffinic copy `P_i = S_i Z_i` and an aromatic copy `A_i = (1 - S_i) Z_i`, so
moles are conserved. The recommended operational form is a **single constant
`S`** applied to every heavy lump; a general two-endpoint form interpolates `S_i`
linearly in molecular weight between `S1` (lightest heavy lump) and `Sn`
(heaviest), clipped to `[eps, 1-eps]`. For a feed with no separator calibration,
`S` is assigned provisionally from the screening correlation
`S ~= 1.3298 - 0.003531 * MW_C7+` (MW in g/mol; clipped). `S` calibrates the
heavy-end **stock-tank-oil density** (and only weakly GOR); the light/heavy
molar ratio — hence the GOR — is set by the feed's own composition (its ZI),
not by `S`. The fixed critical properties, acentric factors, volume shifts and
BIPs of the paraffinic and aromatic families live in the universal EOS; this
skill only performs the molar split.

**Precharacterized per-sample splits.** Where a library of per-sample fitted
`(S1, Sn)` end points exists (for example a table with one row per fluid sample, a
field-average `S1`/`Sn` for samples without their own fit, and the sample's own
composition), use the sample's own pair with its own composition instead of
re-fitting; the field average is a screening fallback. Saturation pressure is a
light-end lever that is essentially orthogonal to `S`: an optional methane-heavy BIP
that ramps linearly in molecular weight from 0 at the lightest heavy lump to `k_top` at
the heaviest, recovers reservoir psat without moving surface GOR or density, but it is
field-specific and breaks the single universal EOS. It is for reservoir BIP modelling only: agents
must not touch it, and it must in no way be used for topside/process simulations.

## Python Usage Pattern

```python
import math
from pseudocomponent_split import (
    gamma_mole_split,
    calculate_split_factor,
    delump_composition,
)

# 1. Split a C7+ plus fraction into 4 pseudocomponents with split factor alpha.
split = gamma_mole_split(
    z_plus=0.05,
    m_plus=220.0,
    boundaries=[90.0, 140.0, 200.0, 300.0, math.inf],
    alpha=1.0,
    eta=90.0,
)
print(split.mole_fractions, split.molar_masses)

# 2. Split factor from a detailed reference fluid, then delump a lumped fluid.
full = [0.70, 0.10, 0.06, 0.04, 0.03, 0.07]
scheme = [[0], [1, 2], [3, 4, 5]]
sf = calculate_split_factor(full, scheme)
detailed = delump_composition(list(sf.lump_totals), sf.split_factors, scheme)
```

### Universal P/A split factor S

```python
from pseudocomponent_split import (
    c7plus_split_correlation,
    constant_pa_split,
    apply_constant_split_to_vector,
)

# Provisional constant S when a feed has no separator calibration.
S = c7plus_split_correlation(mw_c7plus=210.0)   # ~0.588, clipped to [0.02, 0.98]

# Split heavy-lump totals into paraffinic / aromatic copies (P_i, A_i).
core_totals = [0.02, 0.015, 0.01, 0.005]
paraffinic, aromatic = constant_pa_split(core_totals, S)

# Re-split a fluid already on a universal P/A set (names end in P / A) with a
# new constant S; light components pass through unchanged, moles conserved.
names = ["N2", "C1", "C7P", "C7A", "C8P", "C8A"]
zi = [0.02, 0.90, 0.03, 0.01, 0.03, 0.01]
zi_new = apply_constant_split_to_vector(names, zi, split_factor=0.5)
```

Map a feed's **own** composition (its ZI) onto the universal P/A cores by
nearest molecular weight (paper Section 2.2), so the light/heavy ratio — hence
the GOR — comes from the feed, not from a template:

```python
from pseudocomponent_split import map_source_to_pa_core_totals

m = map_source_to_pa_core_totals(
    source_names=["C1", "CO2", "C7", "C10", "C30"],
    source_fractions=[0.80, 0.02, 0.10, 0.05, 0.03],
    source_molecular_weights=[16.0, 44.0, 96.0, 140.0, 400.0],
    light_names=["N2", "CO2", "C1", "C2", "C3"],
    core_labels=["C7", "C10-14", "C31-50"],
    core_molecular_weights=[96.0, 150.0, 500.0],
)
# m.light_fractions -> light slots; m.core_totals -> heavy-lump Z_i to split by S
```



## Related NeqSim Functionality

For rigorous, design-grade characterization use the NeqSim Java classes in
`neqsim.thermo.characterization`:

- `PlusFractionModel` — gamma molar distribution with `alpha`, `eta`, and a
  Watson `Kw`-based auto-estimate of `alpha` (`estimateAlpha`, `setAlpha`,
  `setEta`, `setGammaParameters`).
- `PlusCharacterize` / `Characterise` — drive the plus-fraction split from
  `SystemInterface` composition and plus-fraction molar mass / density.
- `TBPCharacterize` / `TBPfractionModel` — true-boiling-point pseudocomponents.
- `LumpingModel` + `LumpingConfigBuilder` and `PseudoComponentCombiner` —
  lumping of detailed components into pseudocomponents.
- `Recombine` — recombine separator gas and oil to a reservoir fluid.

In Python these are reachable through the `neqsim` package (for example
`from neqsim import jneqsim`).

## Validation Checklist

- Plus-fraction mole fraction (`z_plus`), molar mass (`m_plus`), `eta`, and the
  molar-mass boundaries are stated with sources.
- The split factor `alpha` is documented, and the resulting pseudocomponent mole
  fractions sum to `z_plus`.
- Per-pseudocomponent average molar masses increase monotonically and the
  mole-fraction-weighted average is close to `m_plus`.
- For delumping, each lump's split factors sum to 1 and a round-trip
  reconstruction reproduces the reference composition.
- Assumptions and limitations are recorded and qualified PVT review is planned.

## Common Mistakes

- Choosing boundaries below `eta`, or a non-increasing boundary list (raises).
- Setting `m_plus` at or below `eta` (the mean must exceed the minimum).
- Treating the screening split as a tuned EOS; it sets a distribution, not
  critical properties.
- Reusing one lump's split factor for a different reference fluid whose internal
  distribution differs.

## Limitations

- The gamma split and split factor are screening-level. They do not tune an EOS,
  set critical properties, or guarantee phase-behavior accuracy.
- Boundaries, `eta`, and `alpha` must be chosen with engineering judgement.
- Results must be reviewed by a qualified PVT engineer before design or
  operational use.

## References

1. Pedersen, Thomassen and Fredenslund (1984), *Thermodynamics of petroleum
   mixtures containing heavy hydrocarbons*, [part 1](https://doi.org/10.1021/i200024a027)
   and [part 2](https://doi.org/10.1021/i200026a027). The Java implementation
   defines the actual correlation and supported cut range.
2. Whitson (1983), [Characterizing Hydrocarbon Plus Fractions](https://doi.org/10.2118/12233-PA).
3. Whitson and Brule (2000), *Phase Behavior*, SPE Monograph 20, sampling,
   fluid analysis and laboratory experiments. The admission and holdout
   rules above are workflow safeguards, not universal literature tolerances.
- Pedersen, K.S., Christensen, P.L., Shaikh, J.A. (2015). *Phase Behavior of
  Petroleum Reservoir Fluids*, 2nd ed.
- NeqSim: https://github.com/equinor/neqsim
