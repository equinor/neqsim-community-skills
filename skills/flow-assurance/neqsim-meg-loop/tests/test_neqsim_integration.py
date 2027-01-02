"""Real NeqSim MEG loop; skipped without neqsim."""

import math

import pytest

pytest.importorskip("neqsim")

from meg_loop import (
    HydrateDesign,
    MegInputError,
    Regeneration,
    WellStream,
    assess_meg_loop,
    hammerschmidt_wt_fraction,
)
from meg_loop.loop import _Model, _regeneration


@pytest.fixture(scope="module", autouse=True)
def _keep_jvm_alive_at_exit():
    """Skip JPype's exit-time JVM teardown (avoids a spurious exit 139)."""
    import jpype.config

    jpype.config.destroy_jvm = False
    yield


GAS = {
    "nitrogen": 1.0,
    "CO2": 2.0,
    "methane": 85.0,
    "ethane": 6.0,
    "propane": 3.0,
    "n-butane": 1.0,
    "water": 0.6,
}
STREAM = WellStream(
    GAS, flow_rate=8.0, formation_water_m3_d=20.0, formation_water_tds_mg_l=60000.0
)
DESIGN = HydrateDesign(
    pressure_bara=150.0,
    min_temperature_c=4.0,
    margin_c=3.0,
    arrival_pressure_bara=60.0,
    arrival_temperature_c=15.0,
)


@pytest.fixture(scope="module")
def report():
    regen = Regeneration(reclaimer_slipstream=0.30, lean_alternatives=(0.80,))
    return assess_meg_loop(STREAM, DESIGN, regen)


def test_rate_meets_hydrate_target(report):
    r = report.results
    assert r["uninhibited_hydrate_c"] > 15.0
    assert r["lean_meg_kg_h"] > 0
    assert r["inhibited_hydrate_c"] == pytest.approx(
        DESIGN.target_temperature_c, abs=0.1
    )


def test_rich_meg_agrees_with_hammerschmidt(report):
    r = report.results
    assert r["rich_meg_wt_pct"] == pytest.approx(r["hammerschmidt_wt_pct"], abs=5.0)


def test_mass_balance_and_regeneration(report):
    r = report.results
    lean_kg_h = r["lean_meg_kg_h"]
    produced_water = r["free_water_kg_h"]
    # Water boiled off equals the produced free water (lean water is recycled).
    assert r["water_evaporated_kg_h"] == pytest.approx(produced_water, rel=0.05)
    rich = lean_kg_h * 0.9 / (lean_kg_h + produced_water) * 100.0
    assert r["rich_meg_wt_pct"] == pytest.approx(rich, abs=2.0)
    assert 130.0 < r["reboiler_temperature_c"] < 155.0
    kj_per_kg = r["reboiler_duty_kw"] / (r["water_evaporated_kg_h"] / 3600.0)
    assert 2300.0 < kj_per_kg < 3200.0


def test_salt_balance(report):
    r = report.results
    assert r["salt_in_kg_d"] == pytest.approx(20.0 * 60.0, rel=1e-9)
    lean_kg_d = r["lean_meg_kg_h"] * 24.0
    assert r["steady_salt_wt_pct"] == pytest.approx(
        1200.0 / (0.3 * lean_kg_d) * 100, rel=1e-6
    )
    assert r["min_slipstream_pct"] == pytest.approx(
        1200.0 / (0.05 * lean_kg_d) * 100, rel=1e-6
    )


def test_lower_lean_needs_more_injection(report):
    alt = report.alternatives[0]
    assert alt["lean_meg_wt"] == 0.80
    assert alt["lean_meg_kg_h"] > report.results["lean_meg_kg_h"]
    assert alt["rich_meg_wt_pct"] == pytest.approx(
        report.results["rich_meg_wt_pct"], abs=1.0
    )


def test_pure_methane_depression_tracks_hammerschmidt():
    model = _Model(WellStream({"methane": 99.0, "water": 1.0}, flow_rate=1.0))
    base = model.hydrate_c(0.0, 0.9, 100.0)
    water_kg_s = model.arrival(0.0, 0.9, HydrateDesign(100.0, 4.0))["free_water_kg_s"]
    lean = water_kg_s * 0.3 / (0.9 - 0.3)  # gives about 30 wt % in the water
    depression = base - model.hydrate_c(lean, 0.9, 100.0)
    assert hammerschmidt_wt_fraction(depression) == pytest.approx(0.30, abs=0.04)


def test_regeneration_bubble_point_rises_with_lean():
    regen = Regeneration(regenerator_pressure_bara=1.01325)
    _, t90, _ = _regeneration(0.9, 0.9, regen, 0.90)
    _, t80, _ = _regeneration(0.9, 0.9, regen, 0.80)
    assert t90 > t80
    assert math.isfinite(t90)


def test_dry_gas_needs_no_meg():
    dry = WellStream({"methane": 1.0, "water": 1e-6}, flow_rate=1.0)
    rep = assess_meg_loop(
        dry, HydrateDesign(100.0, 4.0), Regeneration(lean_alternatives=())
    )
    assert rep.results["lean_meg_kg_h"] == 0.0
    assert {f.code for f in rep.findings} == {"no-inhibition-needed"}


def test_rich_meg_above_70_wt_pct_is_still_a_water_phase():
    gas = {
        "nitrogen": 0.01,
        "CO2": 0.02,
        "methane": 0.86,
        "ethane": 0.06,
        "propane": 0.03,
        "n-butane": 0.015,
        "water": 0.005,
    }
    cold = assess_meg_loop(
        WellStream(gas, flow_rate=5.0),
        HydrateDesign(
            pressure_bara=120.0, min_temperature_c=-25.0, arrival_pressure_bara=70.0
        ),
        Regeneration(lean_alternatives=()),
    )
    r = cold.results
    lean_meg_kg_d = r["lean_meg_kg_h"] * 24.0 * 0.9

    assert r["rich_meg_wt_pct"] == pytest.approx(75.5, abs=1.0)
    assert 0.0 < r["meg_loss_kg_d"] < 0.01 * lean_meg_kg_d
    assert r["reboiler_duty_kw"] > 0.0
    assert "high-rich-meg" in {f.code for f in cold.findings}


@pytest.mark.parametrize(
    "rich_meg, rich_water, feed_temperature, pressure, expected_kw",
    [
        (1.0, 1.5, 80.0, 1.2, 3594.0),
        (1.0, 1.5, 80.0, 0.8, 3514.0),
        (1.0, 1.5, 80.0, 0.5, 3428.0),
        (1.0, 1.5, 80.0, 0.3, 3343.0),
        (1.0, 1.5, 80.0, 0.15, 3238.0),
        (0.8, 2.2, 90.0, 0.8, 5089.0),
        (0.8, 2.2, 90.0, 0.5, 4996.0),
        (0.8, 2.2, 90.0, 0.3, 4903.0),
        (0.8, 2.2, 90.0, 0.15, 4788.0),
    ],
)
def test_regeneration_uses_liquid_feed_enthalpy(
    rich_meg, rich_water, feed_temperature, pressure, expected_kw
):
    # Synthetic cases from Colab #1073, independently evaluated at a 10 bara
    # liquid feed basis. The reference uses SRK-CPA, not measured duties.
    regen = Regeneration(
        rich_feed_temperature_c=feed_temperature,
        regenerator_pressure_bara=pressure,
    )
    evaporated, reboiler_c, duty_kw = _regeneration(rich_meg, rich_water, regen, 0.90)
    assert evaporated == pytest.approx(rich_water - rich_meg / 9)
    assert math.isfinite(reboiler_c)
    assert duty_kw == pytest.approx(expected_kw, rel=0.015)


def test_explicit_feed_pressure_changes_duty_by_feed_enthalpy_difference():
    from meg_loop.loop import M_MEG, M_WATER
    from neqsim import jneqsim as j

    def feed_enthalpy(pressure):
        fluid = j.thermo.system.SystemSrkCPAstatoil(353.15, pressure)
        fluid.addComponent("MEG", 1.0 / M_MEG)
        fluid.addComponent("water", 1.5 / M_WATER)
        fluid.setMixingRule(10)
        fluid.setMultiPhaseCheck(True)
        j.thermodynamicoperations.ThermodynamicOperations(fluid).TPflash()
        fluid.init(3)
        return float(fluid.getEnthalpy("J")) / 1000.0

    common = {"regenerator_pressure_bara": 0.3, "rich_feed_temperature_c": 80.0}
    low = _regeneration(
        1.0, 1.5, Regeneration(**common, rich_feed_pressure_bara=2.0), 0.9
    )
    high = _regeneration(
        1.0, 1.5, Regeneration(**common, rich_feed_pressure_bara=20.0), 0.9
    )
    assert low[:2] == pytest.approx(high[:2])
    assert low[2] - high[2] == pytest.approx(
        feed_enthalpy(20.0) - feed_enthalpy(2.0), abs=0.001
    )


def test_regeneration_rejects_feed_that_is_already_two_phase():
    regen = Regeneration(regenerator_pressure_bara=0.3, rich_feed_pressure_bara=0.3)
    with pytest.raises(MegInputError, match="rich MEG feed must be liquid"):
        _regeneration(1.0, 1.5, regen, 0.90)


def test_regeneration_rejects_negative_heating_duty():
    regen = Regeneration(regenerator_pressure_bara=0.15, rich_feed_temperature_c=150.0)
    with pytest.raises(MegInputError, match="negative reboiler duty"):
        _regeneration(0.9, 0.1001, regen, 0.90)
