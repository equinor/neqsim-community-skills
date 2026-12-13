"""Show a plan-view field layout in 3D.

The node list uses the same keys as the ``neqsim-subsea-layout-geometry`` skill, so a layout
that was screened for step-out distance can be illustrated without re-entering it. Writes
``examples/output/layout/overview.png`` and an interactive viewer. Pass ``--draft`` for a
quick half-size run.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from subsea_3d_illustration import (
    RenderSettings,
    build_subsea_scene,
    export_html,
    illustrate,
    scene_from_layout,
)

NODES = [
    {"name": "HOST", "x": 0.0, "y": 0.0, "water_depth_m": 320.0, "kind": "host"},
    {
        "name": "MANIFOLD-1",
        "x": 6000.0,
        "y": 1500.0,
        "water_depth_m": 335.0,
        "kind": "manifold",
    },
    {
        "name": "TEMPLATE-A",
        "x": 8500.0,
        "y": 3200.0,
        "water_depth_m": 340.0,
        "kind": "template",
    },
    {
        "name": "WELL-B1",
        "x": 7400.0,
        "y": -2600.0,
        "water_depth_m": 345.0,
        "kind": "well",
    },
]


def main() -> int:
    draft = "--draft" in sys.argv
    out_dir = Path(__file__).resolve().parent / "output" / "layout"
    spec = scene_from_layout(
        NODES,
        host_name="HOST",
        flowlines=[
            ("HOST", "MANIFOLD-1"),
            ("MANIFOLD-1", "TEMPLATE-A"),
            ("MANIFOLD-1", "WELL-B1"),
        ],
        umbilical=[("HOST", "MANIFOLD-1")],
    )
    spec["title"] = "Synthetic field layout"
    scene = build_subsea_scene(spec, equipment_scale="auto")
    settings = RenderSettings(width=800, height=500) if draft else RenderSettings()
    picture = illustrate(
        scene, "overview", save_path=out_dir / "overview.png", settings=settings
    )
    export_html(scene, out_dir / "field_3d.html", title=spec["title"])
    print(picture.report.status, picture.path)
    for message in picture.report.messages:
        print("  ", message)
    print(picture.caption)
    return 0 if picture.report.status != "FAIL" else 1


if __name__ == "__main__":
    raise SystemExit(main())
