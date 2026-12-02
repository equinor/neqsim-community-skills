# neqsim-unisim-flare-automation

Run Honeywell UniSim Flare (`.usf`) networks through the 32-bit COM server and hand PSV, pipe and
back-pressure results to NeqSim `PsvFlareRateLimit`. See [SKILL.md](SKILL.md).

```bash
python -m pytest skills/process/neqsim-unisim-flare-automation
```

The tests do not need UniSim Flare; running a model needs Windows and a UniSim Flare licence.
