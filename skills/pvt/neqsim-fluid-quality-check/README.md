# Fluid Quality Check

Public composition quality checks for NeqSim examples and agent workflows.

The checker verifies that mole fractions sum close to 1.0, rejects negative fractions, checks required components, and flags water, CO2, and H2S when present.

## Install

```bash
python -m pip install -e skills/pvt/neqsim-fluid-quality-check
```

## Run Example

```bash
python skills/pvt/neqsim-fluid-quality-check/examples/check_public_composition.py
python skills/pvt/neqsim-fluid-quality-check/examples/screen_contamination.py
```

For suspected petroleum sample contamination use `assess_contamination`
separately from the mole checker. The synthetic example recovers 0.80 methane
mole fraction from 0.72 measured and 0.10 known methane-free addition.
Only a documented single additive with compatible mass or mole fractions and
explicit bounds can produce a candidate for review. See [triage, required
evidence and reporting limits](SKILL.md#contamination-triage-before-characterization-or-regression).

## Run Tests

```bash
python -m pytest skills/pvt/neqsim-fluid-quality-check/tests
```

## Public Scope

This skill performs transparent data-quality checks only. It does not include confidential fluid data, internal quality procedures, or proprietary PVT interpretation logic.