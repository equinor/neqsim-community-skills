# Depressurization Screening

Educational emergency depressurization (blowdown) screening skill for public examples and agent guidance.

This skill provides a simple Python `DepressurizationModel` with a gas-only blowdown time and a low-temperature flag. Supply the initial choked rate in kg/h or set `rate_basis="average"` for a known interval mean. Supply mole fractions via `composition` for the optional NeqSim SRK endpoint. Liquid invalidates the time estimate. It is intended for learning and workflow scaffolding only.

## Install

```bash
python -m pip install -e skills/safety/neqsim-depressurization-screening
```

## Run Example

```bash
python skills/safety/neqsim-depressurization-screening/examples/basic_depressurization_screening.py
```

## Run Tests

```bash
python -m pytest skills/safety/neqsim-depressurization-screening/tests
```

## Public Scope

The model does not contain proprietary blowdown valve data, confidential vessel geometry, or company-specific depressurization bases. For real calculations, use validated NeqSim transient depressurization models, API 521, materials low-temperature review, and qualified process safety review.
