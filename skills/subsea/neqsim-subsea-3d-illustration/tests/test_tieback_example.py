"""Exercise the example with the optional NeqSim package and check the saved design handoff."""

import json
import runpy
import sys
from pathlib import Path

import pytest

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "subsea-equipment-design"


def test_missing_design_is_never_replaced_by_demo_data(tmp_path, monkeypatch):
    missing = tmp_path / "missing.json"
    monkeypatch.setattr(sys, "argv", ["illustrate.py", "--design", str(missing)])
    with pytest.raises(FileNotFoundError):
        runpy.run_path(str(EXAMPLE / "illustrate.py"), run_name="__main__")
    assert not missing.exists()


def test_design_flows_cost_scope_and_scene(tmp_path, monkeypatch):
    pytest.importorskip("neqsim")
    monkeypatch.setattr(sys, "argv", ["design.py", "--out", str(tmp_path)])
    runpy.run_path(str(EXAMPLE / "design.py"), run_name="__main__")
    data = json.loads((tmp_path / "design.json").read_text(encoding="utf-8"))
    for key in ("manifold_outlet", "plet_outlet", "flowline_outlet", "riser_top"):
        assert data["process"][key]["mass_rate_kg_h"] == pytest.approx(220000.0)
    assert 0 < data["process"]["riser_top"]["pressure_bara"] < 180
    assert len(data["equipment"]) == 13
    costs = [item["cost"]["total_cost_musd"] for item in data["equipment"]]
    assert min(costs) > 0
    assert data["total_subsea_cost_musd"] == pytest.approx(sum(costs), abs=0.051)
    scene = runpy.run_path(str(EXAMPLE / "illustrate.py"))["build_spec"](data)
    assert scene["water_depth_m"] == data["basis"]["water_depth_m"]
    assert "Excl. flowline" in scene["facts"]
    assert len([x for x in scene["equipment"] if x["type"] == "xmas_tree"]) == 4
