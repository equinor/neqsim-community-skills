"""Tests for the reservoir <-> surface coupling contract and loop."""

import json

import pytest
from reservoir_surface_coupling import (
    CouplingLoop,
    ProfileMissingError,
    load_profile,
    relax_constraints,
    validate_profile,
    validate_surface_constraints,
)

YEARS = [2030, 2031, 2032]


def profile(rates, run_id="run"):
    return {
        "years": YEARS,
        "oil_rate_Sm3_d": rates,
        "water_cut": [0.0, 0.1, 0.2],
        "avg_pressure_bara": [200.0, 180.0, 160.0],
        "run_id": run_id,
    }


def constraints(thp=30.0, alq=1e5):
    return {
        "years": YEARS,
        "vfp_file": "vfp.inc",
        "thp_bara": {"P1": [thp] * 3, "P2": [thp] * 3},
        "alq_Sm3d": {"P1": [alq] * 3, "P2": [alq] * 3},
        "orat_target_Sm3d": {"P1": [1000.0] * 3, "P2": [1000.0] * 3},
    }


def test_contract_rejects_inconsistent_documents():
    bad = constraints()
    bad["alq_Sm3d"] = {"P1": [1e5] * 3}
    bad["thp_bara"]["P1"][1] = 0.0
    errors = validate_surface_constraints(bad)
    assert any("differ" in e for e in errors)
    assert any("positive" in e for e in errors)
    assert validate_surface_constraints(constraints()) == []
    p = profile([1.0, 2.0])
    p["water_cut"] = [0.0, 1.5, 0.0]
    errors = validate_profile(p)
    assert any("oil_rate_Sm3_d" in e for e in errors) and any(
        "fraction" in e for e in errors
    )


def test_loop_converges_and_publishes(tmp_path):
    loop = CouplingLoop(tmp_path, rate_tol_Sm3d=50.0, cum_tol=0.01)
    loop.add_profile(0, profile([2000.0, 2000.0, 1500.0], "free"))
    assert loop.check(0)["status"] == "seed"
    loop.add_constraints(0, constraints(35.0))
    loop.add_profile(1, profile([2000.0, 1700.0, 900.0], "c1"))
    assert loop.check(1)["status"] == "continue"
    with pytest.raises(RuntimeError):
        loop.publish(1)
    loop.add_constraints(1, constraints(36.0))
    loop.add_profile(2, profile([2000.0, 1690.0, 880.0], "c2"))
    entry = loop.check(2)
    assert entry["status"] == "converged" and entry["constraints_sha256"]
    loop.publish(2)
    doc = load_profile(tmp_path)
    assert doc["run_id"] == "c2"
    assert (
        json.loads((tmp_path / "converged" / "surface_constraints.json").read_text())[
            "thp_bara"
        ]["P1"][0]
        == 36.0
    )


def test_load_profile_has_no_fallback(tmp_path):
    with pytest.raises(ProfileMissingError):
        load_profile(tmp_path)
    with pytest.raises(ProfileMissingError):
        load_profile(tmp_path, case="low")


def test_relaxation_damps_thp_and_lift():
    out = relax_constraints(constraints(30.0, 1e5), constraints(40.0, 2e5), weight=0.5)
    assert out["thp_bara"]["P1"] == [35.0] * 3
    assert out["alq_Sm3d"]["P2"] == [1.5e5] * 3
    with pytest.raises(ValueError):
        relax_constraints(constraints(), constraints(), weight=0.0)


def test_tail_does_not_block_convergence(tmp_path):
    years = list(range(2030, 2040))
    base = [2000.0] * 6 + [800.0, 300.0, 0.0, 0.0]
    tail = [2000.0] * 6 + [810.0, 0.0, 250.0, 0.0]

    def prof(r, rid):
        return {
            "years": years,
            "oil_rate_Sm3_d": r,
            "water_cut": [0.1] * 10,
            "avg_pressure_bara": [150.0] * 10,
            "run_id": rid,
        }

    loop = CouplingLoop(tmp_path, rate_tol_Sm3d=50.0, cum_tol=0.01)
    loop.add_profile(0, prof(base, "a"))
    loop.add_profile(1, prof(tail, "b"))
    entry = loop.check(1)
    assert entry["max_rate_change_Sm3d"] == 300.0
    assert entry["max_rate_change_core_Sm3d"] == 10.0
    assert entry["status"] == "converged"
