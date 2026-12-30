# Production Loss Accounting

Screening-level **production loss accounting and constraint attribution** from daily operating history: well potential, data-derived gas-handling capacity per compression train, achievable oil rate, a loss split (well potential, gas capacity, train availability, operational) and a power-system N-1 check.

## Install

```bash
python -m pip install -e skills/process/neqsim-production-loss-accounting
```

## Run Example

```bash
python skills/process/neqsim-production-loss-accounting/examples/basic_production_loss_accounting.py
```

## Run Tests

```bash
uv run pytest skills/process/neqsim-production-loss-accounting/tests
```

See [SKILL.md](SKILL.md) for method, inputs, outputs and pitfalls.
