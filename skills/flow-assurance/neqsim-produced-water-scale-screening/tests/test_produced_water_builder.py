"""Tests for the produced-water builder."""

from __future__ import annotations

import math

import pytest
from produced_water_scale_screening import ProducedWaterBuilder


def test_build_from_preset_seawater() -> None:
    builder = ProducedWaterBuilder()
    water = builder.build(preset="seawater", temperature_c=25.0, ph=8.1)

    assert water.tds_mg_l > 30000.0
    assert "Na+" in water.molality
    assert water.ionic_strength_mol_kg > 0.0
    # NeqSim mapping must include water and sum to ~1.
    assert "water" in water.neqsim_components
    assert math.isclose(sum(water.neqsim_components.values()), 1.0, rel_tol=1e-9)


def test_build_from_explicit_ions() -> None:
    builder = ProducedWaterBuilder()
    water = builder.build(
        ions_mg_l={"Na+": 10000.0, "Cl-": 15400.0},
        name="brine",
    )
    assert water.name == "brine"
    # Roughly charge balanced NaCl brine.
    assert abs(water.charge_balance_error_pct) < 5.0


def test_unsupported_ion_warning() -> None:
    builder = ProducedWaterBuilder()
    water = builder.build(ions_mg_l={"Na+": 1000.0, "Cl-": 1540.0, "Ba++": 100.0})
    assert any("Ba++" in w for w in water.warnings)


def test_tds_only_input_models_nacl() -> None:
    builder = ProducedWaterBuilder()
    water = builder.build(tds_mg_l=35000.0)
    assert set(water.ions_mg_l) == {"Na+", "Cl-"}
    assert any("NaCl" in w for w in water.warnings)


def test_charge_balance_warning_triggers() -> None:
    builder = ProducedWaterBuilder()
    water = builder.build(ions_mg_l={"Na+": 10000.0, "Cl-": 100.0})
    assert any("Charge balance" in w for w in water.warnings)


def test_mix_blends_compositions() -> None:
    builder = ProducedWaterBuilder()
    a = builder.build(preset="formation_water_high_ba")
    b = builder.build(preset="seawater")
    blend = builder.mix(a, b, 0.5)
    assert blend.ions_mg_l["SO4--"] == pytest.approx(
        0.5 * a.ions_mg_l.get("SO4--", 0.0) + 0.5 * b.ions_mg_l["SO4--"]
    )


def test_invalid_inputs_raise() -> None:
    builder = ProducedWaterBuilder()
    with pytest.raises(ValueError):
        builder.build()
    with pytest.raises(ValueError):
        builder.build(preset="seawater", tds_mg_l=1000.0)
    with pytest.raises(ValueError):
        builder.build(ions_mg_l={"Na+": float("nan")})
    with pytest.raises(ValueError):
        builder.build(ions_mg_l={"Na+": -1.0})


FORMATION = {
    "Na+": 14000,
    "Cl-": 23500,
    "Ca++": 1100,
    "Mg++": 180,
    "HCO3-": 1100,
    "K+": 250,
}
SEAWATER = {
    "Na+": 10800,
    "Cl-": 19400,
    "Ca++": 410,
    "Mg++": 1290,
    "SO4--": 2710,
    "HCO3-": 140,
    "K+": 390,
}


@pytest.mark.parametrize(
    ("formation_ph", "fraction", "phreeqc_ph"),
    [(5.8, 0.8, 5.81), (5.8, 0.5, 5.84), (5.8, 0.2, 5.97), (6.5, 0.5, 6.55)],
)
def test_mixed_ph_agrees_with_phreeqc(
    formation_ph: float, fraction: float, phreeqc_ph: float
) -> None:
    builder = ProducedWaterBuilder()
    a = builder.build(ions_mg_l=FORMATION, ph=formation_ph)
    b = builder.build(ions_mg_l=SEAWATER, ph=8.1)

    blend = builder.mix(a, b, fraction)

    # PHREEQC 3 with pitzer.dat; phreeqc.dat gives the same within 0.02.
    assert blend.ph == pytest.approx(phreeqc_ph, abs=0.02)
    assert any("closed system" in w for w in blend.warnings)


def test_mix_keeps_the_ph_of_pure_and_equal_waters() -> None:
    builder = ProducedWaterBuilder()
    a = builder.build(ions_mg_l=FORMATION, ph=5.8)
    b = builder.build(ions_mg_l=SEAWATER, ph=8.1)

    assert builder.mix(a, b, 1.0).ph == 5.8
    assert builder.mix(a, b, 0.0).ph == 8.1
    assert builder.mix(a, a, 0.4).ph == pytest.approx(5.8, abs=1e-6)


def test_mix_without_bicarbonate_has_no_ph() -> None:
    builder = ProducedWaterBuilder()
    a = builder.build(ions_mg_l={"Na+": 1000.0, "Cl-": 1542.0}, ph=5.0)

    assert builder.mix(a, a, 0.5).ph is None


@pytest.mark.parametrize("ph", [15.0, -3.0, float("nan")])
def test_ph_outside_the_scale_is_refused(ph: float) -> None:
    with pytest.raises(ValueError, match="ph must be between"):
        ProducedWaterBuilder().build(preset="seawater", ph=ph)


@pytest.mark.parametrize(
    "temperature", [math.nan, math.inf, -math.inf, -273.15, -300.0]
)
def test_invalid_temperature_is_refused(temperature: float) -> None:
    with pytest.raises(ValueError, match="temperature_c"):
        ProducedWaterBuilder().build(preset="seawater", temperature_c=temperature)


@pytest.mark.parametrize("pressure", [math.nan, math.inf, -math.inf, 0.0, -50.0])
def test_invalid_absolute_pressure_is_refused(pressure: float) -> None:
    with pytest.raises(ValueError, match="pressure_bara"):
        ProducedWaterBuilder().build(preset="seawater", pressure_bara=pressure)


@pytest.mark.parametrize("temperature", [-20.0, -5.01, 250.01, 300.0])
def test_unusual_temperature_is_warned_not_refused(temperature: float) -> None:
    water = ProducedWaterBuilder().build(
        preset="seawater", temperature_c=temperature, pressure_bara=200.0
    )
    assert water.temperature_c == temperature
    assert any("plausibility band" in warning for warning in water.warnings)


@pytest.mark.parametrize("temperature", [-5.0, 25.0, 250.0])
def test_plausibility_band_endpoints_are_allowed(temperature: float) -> None:
    water = ProducedWaterBuilder().build(
        preset="seawater", temperature_c=temperature, pressure_bara=1.0
    )
    assert not any("plausibility band" in warning for warning in water.warnings)
