"""Tests with stand-in streams, and one with NeqSim when it is installed."""

import importlib.util
from pathlib import Path

import pytest
from process_plant_3d_design import (
    CHECKLIST,
    check_interfaces,
    check_module_limits,
    completeness,
    partition,
)


class Fluid:
    def getNumberOfPhases(self):
        return 1

    def getPhase(self, _index):
        return type("Phase", (), {"getType": lambda self: "gas"})()


class Line:
    def __init__(self, name, mass=1000.0):
        self.name, self.mass = name, mass

    def getName(self):
        return self.name

    def getFlowRate(self, unit):
        return self.mass if unit == "kg/hr" else 360.0

    def getTemperature(self, _unit):
        return 30.0

    def getPressure(self, _unit):
        return 50.0

    def getFluid(self):
        return Fluid()


class Unit:
    def __init__(self, name, inlets, outlets):
        self.name, self.inlets, self.outlets = name, inlets, outlets

    def getName(self):
        return self.name

    def getInletStreams(self):
        return self.inlets

    def getOutletStreams(self):
        return self.outlets


def plant():
    feed, middle, out = Line("feed"), Line("middle"), Line("out")
    units = [Unit("V-1", [feed], [middle]), Unit("K-1", [middle], [out])]
    return type("System", (), {"getUnitOperations": lambda self: units})()


def test_override_makes_an_interface_and_a_size():
    plan = partition(plant(), module_of={"K-1": "M2"}, velocity_m_s={"gas": 10.0})
    assert plan["modules"] == {"M1": ["V-1"], "M2": ["K-1"]}
    link = plan["interfaces"][0]
    assert (link["from_equipment"], link["to_equipment"], link["suggested_dn"]) == (
        "V-1",
        "K-1",
        150,
    )
    assert plan["mass_balance_kg_h"]["residual"] == 0
    assert [b["direction"] for b in plan["battery_limits"]] == ["in", "out"]


def test_no_override_means_no_interface_and_no_size_without_velocity():
    plan = partition(plant())
    assert plan["interfaces"] == []
    assert plan["battery_limits"][0]["suggested_dn"] is None


def test_unknown_equipment_is_refused():
    with pytest.raises(ValueError):
        partition(plant(), module_of={"X-9": "M2"})


def test_limits_never_assumed():
    with pytest.raises(ValueError):
        check_module_limits({"M1": {"mass_t": 10}}, {})
    found = check_module_limits(
        {"M1": {"mass_t": 500.0}}, {"mass_t": 400, "length_m": 20}
    )
    assert [f["status"] for f in found] == ["FAIL", "NOT_EVALUATED"]


def test_interfaces_must_agree():
    side = {"position_mm": [0, 0, 0], "size": "DN300", "rating": "600#"}
    other = dict(side, position_mm=[0, 40, 0], size="DN250")
    assert check_interfaces([{"id": "IF-1", "from_side": side, "to_side": side}]) == []
    assert (
        len(check_interfaces([{"id": "IF-1", "from_side": side, "to_side": other}]))
        == 2
    )
    assert len(check_interfaces([{"id": "IF-2", "from_side": side}])) == 3


def test_completeness_requires_reasons():
    status = {item: "done" for item in CHECKLIST}
    assert completeness(status)["complete"]
    status["drains_vents"] = "not_applicable"
    status["safety_system"] = "missing: no HAZOP input"
    result = completeness(status)
    assert result["unanswered"] == ["drains_vents"]
    assert result["missing"] == ["safety_system"]
    assert not result["complete"]


def test_neqsim_two_area_model():
    pytest.importorskip("neqsim")
    path = Path(__file__).parents[1] / "examples" / "two_module_plant.py"
    spec = importlib.util.spec_from_file_location("two_module_plant", path)
    example = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(example)
    plan = partition(example.build(), velocity_m_s={"gas": 15.0, "liquid": 3.0})
    assert set(plan["modules"]) == {"Separation", "Compression"}
    assert [(i["from_equipment"], i["to_equipment"]) for i in plan["interfaces"]] == [
        ("V-101", "K-101")
    ]
    balance = plan["mass_balance_kg_h"]
    assert abs(balance["residual"]) < 1e-3 * balance["in"]
