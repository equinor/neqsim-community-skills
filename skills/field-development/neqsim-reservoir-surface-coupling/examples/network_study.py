"""Create an editable network, then replay its saved JSON using a compatible NeqSim JVM."""

import argparse
import json
from pathlib import Path


def definition():
    """Two synthetic gas wells with one shared template and one PLEM."""
    nodes = [
        {"name": "Template", "type": "template"},
        {"name": "PLEM", "type": "plem"},
        {"name": "Host", "type": "sink", "pressure_bara": 60},
    ]
    edges = []
    for name, pressure in (("A", 75), ("B", 75)):
        nodes.append(
            {
                "name": name,
                "type": "source",
                "pressure_bara": pressure,
                "temperature_C": 45,
            }
        )
        edges.append(
            {
                "name": f"Choke {name}",
                "type": "choke",
                "from": name,
                "to": "Template",
                "kv": 50,
                "opening_percent": 100,
            }
        )
    for start, end, length in (("Template", "PLEM", 800), ("PLEM", "Host", 8000)):
        edges.append(
            {
                "name": f"Line to {end}",
                "type": "pipe",
                "from": start,
                "to": end,
                "hydraulicModel": "DARCY_WEISBACH",
                "diameter_m": 0.2,
                "length_m": length,
                "hydrate_C": 12,
                "wax_C": 18,
            }
        )
    return {
        "fluid": {"model": "SRK", "components": {"methane": 0.95, "ethane": 0.05}},
        "settings": {"thermal": True},
        "nodes": nodes,
        "elements": edges,
        "exportArrivals": True,
    }


def save(path, data):
    """Keep each run separate and refuse to overwrite inputs or prior evidence."""
    with path.open("x", encoding="utf-8") as out:
        out.write(json.dumps(data, indent=2, allow_nan=False) + "\n")


def study(java, source, folder):
    """Replay the selected input and retain evidence even for unresolved hydraulics."""
    request = json.loads(source.read_text(encoding="utf-8"))
    folder.mkdir()
    save(folder / "network.json", request)
    solver = java.process.equipment.network.WellNetworkJsonSolver
    result = json.loads(str(solver.solve(json.dumps(request, allow_nan=False))))
    save(folder / "result.json", result)
    if result.get("status") != "success" or result.get("converged") is not True:
        raise ValueError("Unresolved network. Inspect result.json")
    host = next(node for node in result["nodes"] if node["name"] == "Host")
    if "arrivalProcess" not in host:
        raise ValueError(
            "No supported host feed. Check thermal mode, fluid and version"
        )
    save(folder / "arrival.json", host["arrivalProcess"])
    return result


def diagram(result, path):
    """Write a Graphviz routing drawing with configured direction and signed rates."""
    lines = ["digraph network {", "rankdir=LR;"]
    for edge in result["elements"]:
        start, end = edge["from"], edge["to"]
        rate = edge["flow_kg_s"]
        label = json.dumps(f"{edge['name']}  {rate:.3g} kg/s")
        lines.append(f"{json.dumps(start)} -> {json.dumps(end)} [label={label}];")
    path.write_text("\n".join([*lines, "}"]), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("network", type=Path)
    parser.add_argument("--run", type=Path, help="Fresh output directory")
    args = parser.parse_args()
    if args.run:
        from neqsim import jneqsim

        diagram(study(jneqsim, args.network, args.run), args.run / "routing.dot")
    else:
        save(args.network, definition())
