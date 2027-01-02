"""Real NeqSim chain pieces; skipped without neqsim."""

import math

import pytest

pytest.importorskip("neqsim")

from ccs_transport_chain import (
    ChainLimits,
    Co2Pipeline,
    Co2Stream,
    InjectionWell,
    assess_transport_chain,
    two_phase_boundary_bara,
    water_solubility_ppm_mol,
)


@pytest.fixture(scope="module", autouse=True)
def _keep_jvm_alive_at_exit():
    """Skip JPype's exit-time JVM teardown (avoids a spurious exit 139)."""
    import jpype.config

    jpype.config.destroy_jvm = False
    yield


IMPURE = {
    "CO2": 0.955,
    "nitrogen": 0.02,
    "argon": 0.005,
    "hydrogen": 0.005,
    "methane": 0.015,
}


def test_two_phase_boundary_matches_bubble_point():
    from neqsim import jneqsim as j

    system = j.thermo.system.SystemPrEos(273.15 + 4.0, 80.0)
    for name, x in IMPURE.items():
        system.addComponent(name, x)
    system.setMixingRule("classic")
    j.thermodynamicoperations.ThermodynamicOperations(system).bubblePointPressureFlash(
        False
    )
    bubble = float(system.getPressure())
    assert two_phase_boundary_bara(IMPURE, 4.0, 200.0) == pytest.approx(bubble, abs=0.5)


def test_water_solubility_in_dense_co2_is_plausible():
    pure = water_solubility_ppm_mol({"CO2": 1.0}, 5.0, 100.0)
    assert 1000.0 < pure < 5000.0  # a few thousand ppm(mol) in liquid CO2
    assert water_solubility_ppm_mol({"CO2": 1.0}, 30.0, 100.0) > pure


def test_short_chain_end_to_end():
    stream = Co2Stream({**IMPURE, "water": 0.00005})
    pipe = Co2Pipeline(20000.0, 0.3, 150000.0, 140.0, 30.0, segments=2)
    well = InjectionWell(1000.0, 0.157, 100.0, fracture_pressure_bara=300.0)
    report = assess_transport_chain(stream, pipe, well, ChainLimits())
    assert len(report.stations) == 3
    assert all(s.phases == 1 for s in report.stations)
    assert report.well["bhp_bara"] > report.stations[-1].pressure_bara
    assert any(f.code == "dry-ice" for f in report.findings)


def test_pure_co2_saturation_boundary():
    # Independent reference in EvenSol/NeqSim-Colab#971: 64.342 bara at 25 C.
    assert two_phase_boundary_bara(
        {"CO2": 1.0, "nitrogen": 0.0}, 25.0
    ) == pytest.approx(64.342, abs=0.5)
    assert math.isnan(two_phase_boundary_bara({"CO2": 1.0}, 40.0))


@pytest.mark.parametrize("pressure", [70.0, 60.0])
def test_pure_co2_chain_returns_phase_and_well_findings(pressure):
    stream = Co2Stream({"CO2": 1.0})
    pipe = Co2Pipeline(
        60000.0, 0.3, 150000.0, pressure, 25.0, ambient_temperature_c=20.0, segments=10
    )
    well = InjectionWell(
        1500.0,
        0.12,
        100.0,
        top_formation_temperature_c=20.0,
        bottom_formation_temperature_c=50.0,
    )
    report = assess_transport_chain(stream, pipe, well)
    assert len(report.stations) == 11
    codes = {finding.code for finding in report.findings}
    assert "single-phase-margin" in codes
    margin = report.summary["min_single_phase_margin_bar"]
    if pressure == 70.0:
        assert 3.0 < margin < 8.0
        assert "gas-phase-transport" not in codes
        assert report.well is not None
    else:
        assert margin < 0.0
        assert "gas-phase-transport" in codes
        assert "well-hydraulic-domain" in codes
        assert report.well is None


def test_impure_gas_side_clearance_and_real_downstream_split():
    from ccs_transport_chain import Station

    stream = Co2Stream(
        {**IMPURE, "oxygen": 0.00002, "water": 0.00005, "methane": 0.01488}
    )
    pipe = Co2Pipeline(40000.0, 0.38, 120000.0, 45.0, 20.0, segments=10)
    # The reported 40-km case cools while depressurising. Use the calculated
    # screening profile stations from the baseline replay, not an assumed
    # isothermal pressure path.
    gas_only = assess_transport_chain(stream, pipe, stations=[Station(0.0, 45.0, 20.0)])
    gas = gas_only.stations[0]
    assert gas.phases == 1
    assert gas.phase_margin_side == "gas"
    assert gas.gas_side_boundary_bara == pytest.approx(62.8, abs=1.0)
    assert gas.gas_side_margin_bar == pytest.approx(17.8, abs=1.0)
    assert gas.two_phase_boundary_bara > gas.gas_side_boundary_bara
    assert gas.single_phase_margin_bar < 0.0
    codes = {f.code for f in gas_only.findings}
    assert "gas-phase-transport" in codes
    assert "two-phase-flow" not in codes
    assert "single-phase-margin" not in codes
    # At 16 km the colder fluid is actually two-phase despite falling pressure.
    mixed = assess_transport_chain(
        stream,
        pipe,
        stations=[Station(0.0, 45.0, 20.0), Station(16000.0, 43.02246, 5.52133)],
    )
    assert [s.phases for s in mixed.stations] == [1, 2]
    finding = next(f for f in mixed.findings if f.code == "two-phase-flow")
    assert finding.severity == "high"
    assert "16.0 km" in finding.message
    assert math.isnan(mixed.stations[1].gas_side_margin_bar)
