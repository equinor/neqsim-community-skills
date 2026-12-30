"""Example: list the scenarios in a UniSim Flare project and run one at three PSV rates.

Usage: python basic_unisim_flare_run.py C:\\models\\flare.usf "Scenario name" C:\\work
"""

import sys

from unisim_flare_automation import (
    FlareRunner,
    FlareRunRequest,
    extract_scenarios,
    list_scenarios,
    rate_limit_inputs,
)

if __name__ == "__main__":
    usf, scenario, work = sys.argv[1], sys.argv[2], sys.argv[3]
    print("scenarios:", list_scenarios(usf))
    files = extract_scenarios(usf, work)
    req = FlareRunRequest(
        project=str(files["__project__"]),
        output_dir=work + r"\run",
        scenario_file=str(files[scenario]),
        factors=[1.0, 0.8, 0.6],
    )
    print(FlareRunner().run(req))
    print(rate_limit_inputs(work + r"\run")["mach_utilisation"])
