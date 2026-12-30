# Utility Balance Screening

Educational utility-balance screening skill for public examples and agent guidance.

This skill provides a simple Python `UtilityBalanceModel` with placeholder indicators for instrument air demand, cooling water flow, fuel gas Wobbe index band screening, and utility capacity utilisation using open NORSOK U-001 / ISA-7.0.01 / ISO 6976 style relations. It is intended for learning and workflow scaffolding only.

## Install

```bash
python -m pip install -e skills/process/neqsim-utility-balance-screening
```

## Run Example

```bash
python skills/process/neqsim-utility-balance-screening/examples/basic_utility_balance_screening.py
```

## Run Tests

```bash
python -m pytest skills/process/neqsim-utility-balance-screening/tests
```

## Wobbe basis

Pass `fuel_gas_hhv_mj_sm3` (gross/superior) and relative density to use the
legacy 47.2–51.41 MJ/Sm3 superior screening band. Existing
`fuel_gas_lhv_mj_sm3` (net/inferior) callers must now supply both matching
`wobbe_min` and `wobbe_max` limits. The model rejects ambiguous or incomplete
inputs instead of silently giving a mixed-basis verdict. No fixed conversion
between calorific bases is assumed. Use consistent reference conditions, and
verify the band for the project; the default is not a qualified gas specification.

Regression fixtures reproduce the three synthetic gases in
[NeqSim-Colab #926](https://github.com/EvenSol/NeqSim-Colab/issues/926), using
NeqSim 3.32.0 ISO 6976 real 15 °C/15 °C reference values. The default superior
screening verdicts are inside, inside, outside for methane, sales gas and rich
gas respectively. The tests do not require a Java runtime.

## Public Scope

The model contains no proprietary utility loads, vendor data, or company specifications. For real calculations, use validated utility-balance methods (NORSOK U-001, ISA-7.0.01, ISO 6976), validated NeqSim resources, and qualified utility design.
