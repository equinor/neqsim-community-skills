# Vacuum Collapse Screening

Educational vacuum-collapse (external-pressure implosion) screening skill for public examples and agent guidance.

This skill provides a simple Python `VacuumCollapseModel` with placeholder indicators for the final pressure after a blocked-in vessel cooldown, a vacuum-depth estimate, and an external-rating flag. It is intended for learning and workflow scaffolding only.

## Install

```bash
python -m pip install -e skills/safety/neqsim-vacuum-collapse-screening
```

## Run Example

```bash
python skills/safety/neqsim-vacuum-collapse-screening/examples/basic_vacuum_collapse_screening.py
```

## Run Tests

```bash
python -m pytest skills/safety/neqsim-vacuum-collapse-screening/tests
```

## Rating interpretation

State exactly one rating convention, using the applicable external pressure:
- `minimum_internal_pressure_bara`: minimum allowed internal absolute pressure
  in bara. Margin = final absolute pressure minus this rating.
- `maximum_external_differential_bar`: maximum allowed external-minus-internal
  pressure in bar. Margin = rating minus (atmospheric pressure − final pressure).

For a synthetic vessel at 1.013 bara ambient rated for 0.10 bar external
differential, the equivalent minimum internal pressure is 0.913 bara. An
explicit full vacuum rating is 0 bara absolute, or an allowed differential
at least equal to the applicable external pressure. Ratings must come from
the vessel's qualified design basis, not this model.

Omitting both ratings leaves margin and exceeds-rating as `None`, and a
predicted vacuum returns `vacuum_no_rating_given`. The deprecated
`external_pressure_rating` keyword now **requires** `rating_basis="absolute"`
or `rating_basis="external_differential"`; ambiguous inputs raise an error.
Do not guess the basis based on magnitude or pass both rating conventions.
The warning is a screening flag, not a shell-buckling assessment.

## Public Scope

The model does not contain proprietary vessel geometry, confidential external-pressure ratings, or company-specific vacuum design bases. For real calculations, use the validated NeqSim `VacuumCollapseAnalyzer` constant-volume cooldown model, a code external-pressure (buckling) review such as ASME BPVC Section VIII, vacuum relief sizing, and qualified process safety review.

