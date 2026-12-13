# neqsim-reservoir-surface-coupling

Fixed-point coupling between a reservoir-simulator agent and a NeqSim surface model. See [SKILL.md](SKILL.md).

```bash
uv run pytest skills/field-development/neqsim-reservoir-surface-coupling
```

## Replay an annual Flow export through runReservoir

On a server advertising productionForecast, use a reviewed equal-well oil
model with PI, tubing, shared flowline and host pressure. The core example
is src/test/resources/reservoir/forecast.json. Verify the project's standard
conditions and that field-average FPR represents the connected wells.

```python
import json
from pathlib import Path
from reservoir_surface_coupling.summary import forecast_request

model = json.loads(Path("forecast.json").read_text(encoding="utf-8"))
handoff = forecast_request(Path("annual.csv"), "case-07", model)
Path("request.json").write_text(json.dumps(handoff["request"], allow_nan=False))
```

Send request.json to runReservoir and retain handoff["source"] with the response.
The adapter replaces the annual rows. Add measured annual hydrate_C and wax_C
thresholds to the new rows if required. Treat zero production as shut-in. Check
each year's status, available pressure and arrival conditions. This one-way
screen does not establish convergence of reservoir and surface constraints.
