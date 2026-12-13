"""Write the standard illustration set for a synthetic two-centre subsea development.

Produces a field overview, drill-centre views, equipment close-ups, an interactive HTML viewer
and a glTF model in ``examples/output/field``. Pass ``--draft`` for a quick half-size run.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from subsea_3d_illustration import RenderSettings, illustration_set

SPEC = {
    "title": "Synthetic subsea tie-back",
    "water_depth_m": 350.0,
    "equipment": [
        {"name": "FPSO", "type": "fpso", "x": 0.0, "y": 0.0, "heading_deg": 25.0},
        {
            "name": "Manifold M1",
            "type": "manifold",
            "x": 3200.0,
            "y": 900.0,
            "heading_deg": 200.0,
            "group": "Drill centre 1",
            "facts": {
                "Well slots": "4",
                "Production header": "10 in",
                "Design pressure": "310 bara",
                "Foundation": "suction anchors",
            },
        },
        {
            "name": "Well A1",
            "type": "xmas_tree",
            "x": 3185.0,
            "y": 935.0,
            "heading_deg": -60.0,
            "group": "Drill centre 1",
        },
        {
            "name": "Well A2",
            "type": "xmas_tree",
            "x": 3225.0,
            "y": 930.0,
            "heading_deg": -120.0,
            "group": "Drill centre 1",
        },
        {
            "name": "Well A3",
            "type": "xmas_tree",
            "x": 3175.0,
            "y": 868.0,
            "heading_deg": 60.0,
            "group": "Drill centre 1",
        },
        {
            "name": "Well A4",
            "type": "xmas_tree",
            "x": 3222.0,
            "y": 866.0,
            "heading_deg": 120.0,
            "group": "Drill centre 1",
        },
        {
            "name": "PLET",
            "type": "plet",
            "x": 3150.0,
            "y": 895.0,
            "heading_deg": 20.0,
            "group": "Drill centre 1",
        },
        {
            "name": "UTA",
            "type": "uta",
            "x": 3160.0,
            "y": 925.0,
            "heading_deg": 20.0,
            "group": "Drill centre 1",
        },
        {
            "name": "Template B",
            "type": "template",
            "x": 1800.0,
            "y": -1500.0,
            "heading_deg": 130.0,
        },
    ],
    "lines": [
        {"type": "jumper", "from": "Well A1.flowline", "to": "Manifold M1.slot2"},
        {"type": "jumper", "from": "Well A2.flowline", "to": "Manifold M1.slot4"},
        {"type": "jumper", "from": "Well A3.flowline", "to": "Manifold M1.slot1"},
        {"type": "jumper", "from": "Well A4.flowline", "to": "Manifold M1.slot3"},
        {"type": "jumper", "from": "Manifold M1.export", "to": "PLET.hub"},
        {
            "type": "flowline",
            "name": "Production flowline",
            "from": "PLET",
            "to": "FPSO",
            "via": [[2000.0, 700.0]],
            "label": "10 in production flowline",
        },
        {
            "type": "umbilical",
            "name": "Umbilical",
            "from": "UTA",
            "to": "FPSO",
            "via": [[2000.0, 950.0]],
        },
        {
            "type": "flowline",
            "name": "Flowline B",
            "from": "Template B.export",
            "to": "FPSO",
        },
    ],
    "facts": {"Water depth": "350 m", "Wells": "4 + 4", "Step-out": "3.3 km"},
}


def main() -> int:
    draft = "--draft" in sys.argv
    out_dir = Path(__file__).resolve().parent / "output" / "field"
    settings = RenderSettings(width=800, height=500) if draft else RenderSettings()
    manifest = illustration_set(SPEC, out_dir, settings=settings)
    for figure in manifest["figures"]:
        print(f"{figure['quality']['status']:5s} {figure['file']}")
        for message in figure["quality"]["messages"]:
            print(f"      {message}")
    print(f"Scales: {manifest['scales']}")
    print(f"Overall {manifest['status']}: {out_dir}")
    return 0 if manifest["status"] != "FAIL" else 1


if __name__ == "__main__":
    raise SystemExit(main())
