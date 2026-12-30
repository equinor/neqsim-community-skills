"""Screen a synthetic 3 m relocation using NeqSim's devtools routing engine."""

import json

from layout_model import normalize_study
from layout_routing import estimate_routes
from process_plant_3d_design import compare_layout_routes

TAGS = ("V-101", "K-101", "E-101")


def synthetic_study():
    """Three boxes on one deck. All dimensions and positions are synthetic."""
    return normalize_study(
        {
            "schema_version": "plant_layout_study.v1",
            "project": {
                "id": "DEMO",
                "title": "Compressor move",
                "facility_type": "onshore",
            },
            "coordinate_system": {"length_unit": "m", "mass_unit": "kg"},
            "decks": [
                {
                    "id": "D1",
                    "width_m": 20,
                    "depth_m": 20,
                    "elevation_m": 0,
                    "height_limit_m": 10,
                }
            ],
            "equipment": [
                {
                    "tag": tag,
                    "size_m": [2, 2, 2],
                    "allowed_decks": ["D1"],
                    "dimension_source": {
                        "kind": "synthetic_assumption",
                        "reference": "Demo boxes",
                    },
                }
                for tag in TAGS
            ],
            "connections": [
                {"id": "in", "from_tag": "V-101", "to_tag": "K-101"},
                {"id": "out", "from_tag": "K-101", "to_tag": "E-101"},
                {"id": "bypass", "from_tag": "V-101", "to_tag": "E-101"},
            ],
        }
    )


def routed(study, name, offset_m):
    alternative = {
        "id": name,
        "placements": [
            {
                "tag": tag,
                "deck": "D1",
                "x_m": 2 + i * 6,
                "y_m": 6 + (offset_m if tag == "K-101" else 0),
            }
            for i, tag in enumerate(TAGS)
        ],
    }
    alternative["route_estimates"] = estimate_routes(study, alternative)
    return alternative


if __name__ == "__main__":
    study = synthetic_study()
    baseline = routed(study, "A", 0)
    revised = routed(study, "B", 3)
    restored = routed(study, "C", 0)
    impact = compare_layout_routes(study, baseline, revised)
    print(json.dumps(impact, indent=2))
    assert impact["changed_tags"] == ["K-101"]
    assert {row["connection_id"] for row in impact["review"]} == {"in", "out", "bypass"}
    assert all(row["delta_length_m"] is not None for row in impact["review"])
    assert not compare_layout_routes(study, baseline, restored)["review"]
