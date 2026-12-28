"""Synthetic layout-study alternatives in plant metres."""

from copy import deepcopy

import pytest
from process_plant_3d_design import compare_layout_routes


@pytest.fixture
def layouts():
    tags = ["V-101", "K-101", "E-101"]
    pairs = [("in", 0, 1), ("out", 1, 2), ("bypass", 0, 2)]
    connections = [
        {"id": name, "from_tag": tags[a], "to_tag": tags[b]} for name, a, b in pairs
    ]
    study = {"equipment": [{"tag": tag} for tag in tags], "connections": connections}
    original = {
        "id": "A",
        "placements": [
            {"tag": tag, "deck": "D1", "x_m": i * 5, "y_m": 0}
            for i, tag in enumerate(tags)
        ],
        "route_estimates": {
            "evidence_class": "SCREENING_ESTIMATE",
            "routes": [
                {
                    "connection_id": name,
                    "from_tag": tags[a],
                    "to_tag": tags[b],
                    "status": "ROUTED",
                    "length_m": (b - a) * 5,
                    "points_m": [[a * 5, 0, 1], [b * 5, 0, 1]],
                }
                for name, a, b in pairs
            ],
        },
    }
    revised = deepcopy(original)
    revised["id"] = "B"
    return study, original, revised


def test_moved_compressor_and_indirect_reroute(layouts):
    study, original, revised = layouts
    revised["placements"][1]["y_m"] += 3
    inlet, outlet, bypass = revised["route_estimates"]["routes"]
    inlet.update(points_m=[[0, 0, 1], [5, 0, 1], [5, 3, 1]], length_m=8)
    outlet.update(points_m=[[5, 3, 1], [10, 3, 1], [10, 0, 1]], length_m=8)
    bypass.update(points_m=[[0, 0, 1], [0, 1, 1], [10, 1, 1], [10, 0, 1]], length_m=12)
    revised["route_estimates"]["routes"].reverse()
    before = deepcopy(layouts)
    result = compare_layout_routes(study, original, revised)
    assert layouts == before
    assert result["evidence_class"] == "SCREENING_ESTIMATE"
    assert result["changed_tags"] == ["K-101"]
    rows = {row["connection_id"]: row for row in result["review"]}
    assert rows["in"]["delta_length_m"] == rows["out"]["delta_length_m"] == 3
    assert rows["in"]["endpoint_changed"] and rows["out"]["endpoint_changed"]
    assert not rows["bypass"]["endpoint_changed"]
    assert rows["bypass"]["delta_length_m"] == 2
    undo = compare_layout_routes(study, revised, original)
    assert [row["delta_length_m"] for row in undo["review"]] == [-3, -3, -2]


def test_zero_move_rotation_and_same_length_path(layouts):
    _, _, revised = layouts
    revised["placements"].reverse()
    assert compare_layout_routes(*layouts)["review"] == []
    revised["placements"][1]["rotation_deg"] = 90
    revised["route_estimates"]["routes"][2]["points_m"] = [[0, 0, 2], [10, 0, 2]]
    result = compare_layout_routes(*layouts)
    assert result["changed_tags"] == ["K-101"]
    assert [row["connection_id"] for row in result["review"]] == ["in", "out", "bypass"]
    assert all(row["delta_length_m"] == 0 for row in result["review"])


@pytest.mark.parametrize(
    "status", ["NO_ROUTE_FOUND", "NOT_PLACED", "ROUTED_THROUGH_ENVELOPE"]
)
def test_gaps_even_without_movement(layouts, status):
    _, _, revised = layouts
    routes = revised["route_estimates"]["routes"]
    routes[0].update(status=status)
    routes.pop()
    first, last = compare_layout_routes(*layouts)["review"]
    assert first["revised_status"] == status
    assert last["revised_status"] == "MISSING_ROUTE"
    assert first["delta_length_m"] is last["delta_length_m"] is None


def test_missing_placement_or_estimates(layouts):
    _, original, revised = layouts
    revised["placements"].pop(1)
    result = compare_layout_routes(*layouts)
    assert result["unplaced_tags"] == ["K-101"]
    assert [r["revised_status"] for r in result["review"]] == ["NOT_PLACED"] * 2
    original.pop("route_estimates")
    assert all(
        r["baseline_status"] == "MISSING_ROUTE"
        for r in compare_layout_routes(*layouts)["review"]
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("connection_id", "out"),
        ("connection_id", "unknown"),
        ("to_tag", "V-101"),
        ("length_m", float("nan")),
        ("length_m", -1),
        ("points_m", [[1, 2, 3], [0, 1, float("inf")]]),
    ],
)
def test_invalid_routes(layouts, field, value):
    layouts[2]["route_estimates"]["routes"][0][field] = value
    with pytest.raises(ValueError):
        compare_layout_routes(*layouts)


def test_incompatible_evidence(layouts):
    layouts[2]["route_estimates"]["evidence_class"] = "AS_BUILT"
    with pytest.raises(ValueError):
        compare_layout_routes(*layouts)
