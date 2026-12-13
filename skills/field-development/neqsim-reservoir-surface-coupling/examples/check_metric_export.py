"""Check the public metric-coupling.json response with the optional OPM parser."""

import argparse
import json
import math
from pathlib import Path


def check(response):
    """Parse trusted NeqSim fixture output in METRIC deck context."""
    from opm.io.parser import Parser

    if response.get("status") != "success":
        raise ValueError("Expected successful runReservoir response")
    data = response["data"]
    sections = [
        "RUNSPEC",
        "METRIC",
        "OIL",
        "GAS",
        "WATER",
        "DISGAS",
        "TABDIMS",
        " 1 1 20 40 /",
        "PROPS",
        data["pvtInclude"],
        "SCHEDULE",
    ]
    for role in ("producer", "injector"):
        sections.extend([data[role]["deck"], data[role]["control"]])
    deck = Parser().parse_string("\n".join(sections) + "\n")
    for name, count in {"DENSITY": 1, "PVTO": 4, "PVDG": 1, "PVTW": 1}.items():
        if len(deck[name]) != count:
            raise ValueError(f"Unexpected record count for {name}")
    branch = deck["PVTO"][3][1].get_raw_data_list()
    gas = deck["PVDG"][0][0].get_raw_data_list()
    if not math.isclose(branch[0], 146.68, abs_tol=0.15) or branch[-3] != 400:
        raise ValueError("Unexpected saturation or undersaturated pressure")
    if gas[6] != 100 or not math.isclose(gas[7], 0.011936, abs_tol=1e-5):
        raise ValueError("Unexpected Bg at 100 bara")
    for table, control, index in (
        ("VFPPROD", "WCONPROD", 10),
        ("VFPINJ", "WCONINJE", 8),
    ):
        number = deck[table][0][0].get_int(0)
        if deck[control][0][index].get_int(0) != number:
            raise ValueError(f"Incorrect {control} reference to {table}")
    return {"bubblePoint_bara": branch[0], "Bg_at_100_bara": gas[7]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("response", type=Path)
    args = parser.parse_args()
    print(json.dumps(check(json.loads(args.response.read_text(encoding="utf-8")))))
