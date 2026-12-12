import pytest


@pytest.fixture
def scene_spec():
    return _spec


def _spec():
    return {
        "title": "Synthetic tie-back",
        "water_depth_m": 300.0,
        "equipment": [
            {"name": "FPSO", "type": "fpso", "x": 0.0, "y": 0.0, "heading_deg": 20.0},
            {"name": "M1", "type": "manifold", "x": 2500.0, "y": 600.0, "group": "DC1"},
            {
                "name": "W1",
                "type": "xmas_tree",
                "x": 2520.0,
                "y": 628.0,
                "heading_deg": -120.0,
                "group": "DC1",
            },
            {
                "name": "W2",
                "type": "xmas_tree",
                "x": 2480.0,
                "y": 572.0,
                "heading_deg": 60.0,
                "group": "DC1",
            },
            {
                "name": "PLET-1",
                "type": "plet",
                "x": 2462.0,
                "y": 610.0,
                "heading_deg": 15.0,
                "group": "DC1",
            },
        ],
        "lines": [
            {"type": "jumper", "from": "W1.flowline", "to": "M1.slot1"},
            {"type": "jumper", "from": "W2.flowline", "to": "M1.slot2"},
            {"type": "jumper", "from": "M1.export", "to": "PLET-1.hub"},
            {
                "type": "flowline",
                "name": "Production",
                "from": "PLET-1",
                "to": "FPSO",
                "label": "Production",
            },
        ],
    }
