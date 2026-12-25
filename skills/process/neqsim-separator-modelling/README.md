# Separator Modelling

Educational gas/liquid separator screening skill for public examples and agent guidance.

This skill provides a simple Python `SeparatorModel` that compares the gas velocity with the Souders-Brown limit and the liquid residence time with a target for a given vessel size. Without a size it returns the needed diameter. It is intended for learning and workflow scaffolding only.

## Install

```bash
python -m pip install -e skills/process/neqsim-separator-modelling
```

## Run Example

```bash
python skills/process/neqsim-separator-modelling/examples/basic_separator_screening.py
```

## Run Tests

```bash
python -m pytest skills/process/neqsim-separator-modelling/tests
```

## Public Scope

The model does not contain proprietary separator design methods, confidential geometry, vendor data, or company-specific standards. For real calculations, use validated NeqSim process models and qualified engineering review.