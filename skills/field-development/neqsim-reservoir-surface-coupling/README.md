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
The CSV supplies rates and pressures. The adapter retains liftHead_bar,
hydrate_C and wax_C from model rows matched by year. Unmatched or duplicate
control years fail validation. Remove example controls before using field data. Treat zero production as shut-in. Check
each year's status, available pressure and arrival conditions. This one-way
screen does not establish convergence of reservoir and surface constraints.

For direct Java replay with a compatible NeqSim JVM, keep the full request,
source digest and checked response together. A partial response retains
unresolved years. An infeasible target can have calculated arrival conditions
at the required pressure even if the reservoir cannot deliver that pressure.

```python
from neqsim import jneqsim
from reservoir_surface_coupling.summary import replay_forecast

study = replay_forecast(
    Path("annual.csv"), "case-07", model, jneqsim.mcp.runners.ReservoirRunner.run
)
for row in study["response"]["years"]:
    print(row["year"], row["status"], row.get("limitingElement"))
```

## Subsea network study

With a NeqSim build supporting thermal arrival export, run these commands
from the skill directory. Use a new filename and output folder for each study.

```sh
python examples/network_study.py network.json
python examples/network_study.py network.json --run base
dot -Tsvg base/routing.dot -o base/routing.svg
```

The illustrative level network assumes two identical gas wellhead pressures,
a shared SRK fluid, linear choke openings and Darcy-Weisbach pipe hydraulics.
Edit a copy of network.json to set Choke B opening_percent to zero for shut-in.
Review signed rates, convergence, fallback warnings and thermal assumptions
before appending a train to arrival.json at the Arrival feed. The fixed hydrate
and wax thresholds are placeholders for testing margin reporting. They have
no predictive significance for this dry synthetic gas. For a long study, use
streamSimulation with action=startWellNetwork and network set to the saved
object. Review fallbackReason on each element. The drawing shows topology
only. The host feed is a one-way snapshot.

## Check the public METRIC export with OPM

Run the core fixture `src/test/resources/reservoir/metric-coupling.json`
through runReservoir. Save the decoded JSON response as response.json.
From the skill directory, use the optional OPM Python parser on this trusted
fixture only. The check assumes its pressure grid and well controls.

```sh
uv run --no-project --with opm==2026.10 python examples/check_metric_export.py response.json
```

The check adds RUNSPEC and TABDIMS context, reads the PVT and schedule
records and checks both VFP table references. A full Flow simulation
requires a reservoir grid, initial conditions, wells and a schedule.
