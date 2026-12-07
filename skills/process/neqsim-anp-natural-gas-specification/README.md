# ANP Natural Gas Specification

Screens natural gas against the Brazilian ANP gas specification (Resolucao ANP 16/2008, revised by Resolucao ANP 982/2025) per region, with margins and process levers for failing parameters. See [SKILL.md](SKILL.md).

## Install

```bash
python -m pip install -e skills/process/neqsim-anp-natural-gas-specification
```

## Run Example

```bash
python skills/process/neqsim-anp-natural-gas-specification/examples/offspec_gas_advisor_example.py
```

## Run Tests

```bash
python -m pytest skills/process/neqsim-anp-natural-gas-specification/tests
```

## Scope

Screening only. The limits come from the openly published ANP regulations; the 982/2025 annex was not retrieved, so the default edition combines the 2008 annex with the changes ANP announced. Verify against the published resolution and have a qualified engineer review before any delivery decision.
