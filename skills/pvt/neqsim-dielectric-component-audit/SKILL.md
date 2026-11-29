---
name: neqsim-dielectric-component-audit
version: "0.1.0"
calculation_basis: "screening"
description: "Audit raw NeqSim component dielectric correlations against pure-liquid reference data and offline CRAFT-ε estimates. USE WHEN: checking dielectric parameters, database aliases or molecular predictions for new organic solvents at 298.15 K."
last_verified: "2026-11-29"
requires:
  python_packages: []
  java_packages: []
  env: []
  network: []
---

# Dielectric component audit

## When to Use

Screen proposed component imports and investigate suspect electrolyte-model inputs such as those tracked in [NeqSim issue #4334](https://github.com/equinor/neqsim/issues/4334).

## Inputs

Use a NeqSim source checkout containing both raw tables in `src/main/resources/data`. The supplied cache covers six molecular structures. Each entry has a canonical SMILES, InChIKey, CAS number, reviewed database names, dimensionless static relative permittivity at 298.15 K and a source for its experimental value. The optional prediction step requires the skill's `predict` extra and an explicitly supplied local xTB executable. The audit itself uses the Python standard library.

## Outputs

The CSV contains every raw row with database and row identity, a matching status, property values, signed deviations and review flags. The JSON summary on stderr reports row and finding counts and model versions. A row can have several flags. Empty numeric fields denote unavailable or inapplicable evidence.

## Engineering Method

The audit evaluates the five named dielectric coefficients as $a+b/T+cT+dT^2+eT^3$ at $T=298.15$ K. It skips charged rows and rows of type `ion`. It compares reviewed structures by InChIKey and CAS. A table without a key requires a reviewed name and matching CAS. One cached estimate serves all aliases. Inspect the experimental reference first when resolving a discrepancy.

Magnitudes below 1 or above 1,000 trigger inspection. Exact copies of water's coefficients on other CAS records, differences between raw databases for the same name, and differences between reviewed aliases and their canonical row are reported separately. Measurement deviations above 20% and prediction discrepancies above both 20% of the prediction and 2.4 permittivity units are triage heuristics. The latter absolute threshold is the publication's overall cross-validated mean absolute deviation. These thresholds do not quantify a molecule's uncertainty.

## Python Usage Pattern

From an environment with this skill installed, run the audit against a local NeqSim checkout.

```sh
python -m dielectric_component_audit audit path/to/neqsim/src/main/resources/data > audit.csv 2> summary.json
```

To add an eligible solvent, copy the reference JSON, add its reviewed structure, names, CAS, InChIKey and `ambient_liquid: true`. Omit `measured` and `source` when no measurement is available. The `predict` command calculates each distinct structure in the input once. Use its output with the audit's `--cache` option. Supply distinct input and output filenames.

```sh
python -m dielectric_component_audit predict --structures liquids.json --xtb path/to/xtb > predictions.json
python -m dielectric_component_audit audit path/to/neqsim/src/main/resources/data --cache predictions.json > audit.csv
```

## Validation Checklist

- Check structure, phase, temperature and source for each comparison. The propan-2-ol reference is NPL's recommended double-Debye fit at 25 °C.
- Inspect both raw resources and their aliases. The supported extended loader synchronizes shared neutral names from the standard database.
- Reproduce the bundled pilot with CRAFT-ε 1.0.0 and xTB 6.7.1. RDKit version and platform can affect conformer populations.
- Verify any proposed replacement against independent measurements over the intended process range.

## Common Mistakes

A repeated water curve identifies a record for review. A CAS alone cannot establish molecular identity. A blank comparison for an unreviewed structure indicates missing evidence.

## Limitations

CRAFT-ε estimates neutral pure organic liquids at 298.15 K with at least two carbon atoms and supported atom types. A reviewer must establish the liquid state. Glycols can be underestimated. Water, methanol, ions, mixtures, petroleum pseudocomponents and temperature or pressure derivatives need separate methods. The audit reads files and supplies screening evidence. Qualification of a process calculation also requires a mixture model, consistent derivatives and electrolyte benchmarks.

## Related NeqSim Functionality

`neqsim.thermo.component.Component#getDielectricConstant(double)` evaluates the pure-component inputs. `PhaseModifiedFurstElectrolyteEos` uses these inputs in solvent dielectric mixing. The screening tool operates outside the Java runtime.

## References

- [CRAFT-ε paper](https://doi.org/10.1016/j.fluid.2026.114929) and [reference implementation](https://github.com/simonmb/craft-epsilon).
- [NPL Report MAT 23, sections 6 and 7](https://eprintspublications.npl.co.uk/4347/1/MAT23.pdf) and [NBS n-hexane data, Table 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC6658454/).
- [NeqSim component database guide](https://github.com/equinor/neqsim/blob/master/docs/thermo/component_database_guide.md).
