# ANP Regulatory Framework

Registry of Brazilian ANP rules and regulations with a verified versus recalled flag per instrument, so agents cite them correctly. See [SKILL.md](SKILL.md).

## Install

```bash
python -m pip install -e skills/process/neqsim-anp-regulatory-framework
```

## Run Example and Tests

```bash
python skills/process/neqsim-anp-regulatory-framework/examples/cite_anp_regulations.py
python -m pytest skills/process/neqsim-anp-regulatory-framework/tests
```

## Scope

Index only: not legal advice and not exhaustive. Instruments marked `recalled_verify` must be confirmed at the official sources before use.
