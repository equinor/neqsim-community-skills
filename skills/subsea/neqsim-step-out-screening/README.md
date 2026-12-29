# Step-Out Screening

Educational subsea tie-back step-out and arrival-pressure screening skill for public examples and agent guidance.

This skill provides a simple Python `StepOutScreeningModel` that compares a tie-back step-out distance, an arrival-pressure margin, and an optional hydrate margin against public guidelines and returns an overall screening verdict. An omitted hydrate margin cannot produce an overall `ok`: the verdict is `not_assessed` unless a known `watch` or `high` condition takes precedence. Missing evidence is identified in the assumptions. It is intended for learning and workflow scaffolding only.

## Install

```bash
python -m pip install -e skills/subsea/neqsim-step-out-screening
```

## Run Example

```bash
python skills/subsea/neqsim-step-out-screening/examples/basic_step_out_screening.py
```

## Run Tests

```bash
python -m pytest skills/subsea/neqsim-step-out-screening/tests
```

## Public Scope

The model does not perform hydraulic or thermodynamic calculations and contains no proprietary thresholds. Arrival pressure and hydrate margins must come from validated tools. Verdicts are screening indicators only. For real work, use validated NeqSim flow-assurance and hydraulic workflows and qualified subsea engineering review.
