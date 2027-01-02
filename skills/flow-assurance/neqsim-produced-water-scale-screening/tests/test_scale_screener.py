"""Tests for the scale screener."""

from __future__ import annotations

from dataclasses import replace

import pytest
from produced_water_scale_screening import ProducedWaterBuilder, ScaleScreener


def _formation_water():
    return ProducedWaterBuilder().build(
        preset="formation_water_high_ba", ph=6.5, temperature_c=25.0
    )


def _seawater():
    return ProducedWaterBuilder().build(preset="seawater", ph=8.1, temperature_c=25.0)


def test_screen_returns_all_minerals() -> None:
    screening = ScaleScreener().screen(_seawater())
    salts = {r.salt for r in screening.results}
    assert salts == {"BaSO4", "SrSO4", "CaSO4", "CaCO3"}


def test_sulfate_scale_unknown_without_anion() -> None:
    # Formation water with zero sulfate cannot form sulfate scale on its own.
    screening = ScaleScreener().screen(_formation_water())
    baso4 = next(r for r in screening.results if r.salt == "BaSO4")
    assert baso4.risk == "unknown"
    assert baso4.saturation_index is None


def test_calcite_requires_ph() -> None:
    water = ProducedWaterBuilder().build(preset="seawater")  # no pH
    screening = ScaleScreener().screen(water)
    calcite = next(r for r in screening.results if r.salt == "CaCO3")
    assert calcite.risk == "unknown"


def test_mixing_incompatibility_flags_baso4() -> None:
    screener = ScaleScreener()
    results = screener.mixing_incompatibility(_formation_water(), _seawater(), steps=11)
    baso4 = next(r for r in results if r.salt == "BaSO4")
    # Mixing barium formation water with sulfate seawater must supersaturate BaSO4.
    assert baso4.worst_saturation_index is not None
    assert baso4.worst_saturation_index > 0.0
    assert baso4.risk in {"moderate", "high"}
    assert 0.0 < baso4.worst_fraction_a < 1.0


def test_corrosion_flags_co2_and_h2s() -> None:
    water = ProducedWaterBuilder().build(preset="seawater", pressure_bara=50.0)
    flags = ScaleScreener().corrosion_flags(
        water, co2_mol_percent=5.0, h2s_mol_percent=0.1
    )
    text = " ".join(flags)
    assert "CO2 partial pressure" in text
    assert "H2S partial pressure" in text


def test_corrosion_flags_skip_without_gas() -> None:
    water = ProducedWaterBuilder().build(preset="seawater")
    flags = ScaleScreener().corrosion_flags(water)
    assert any("skipped" in f for f in flags)


def test_mixing_requires_two_steps() -> None:
    with pytest.raises(ValueError):
        ScaleScreener().mixing_incompatibility(_formation_water(), _seawater(), steps=1)


def _index(water, salt: str) -> tuple[float | None, str]:
    result = next(r for r in ScaleScreener().screen(water).results if r.salt == salt)
    return result.saturation_index, result.risk


@pytest.mark.parametrize(
    ("factor", "index", "risk"),
    [
        (1.0, -0.64, "low"),
        (2.0, -0.27, "low"),
        (2.8, 0.0, "low"),
        (3.5, 0.1, "moderate"),
    ],
)
def test_evaporated_seawater_reaches_gypsum_at_2_8_times(
    factor: float, index: float, risk: str
) -> None:
    # Gypsum starts at about 2.8 times (Reiss et al., Minerals 2021, 11(2), 141).
    ions = {
        "Na+": 10780,
        "K+": 399,
        "Mg++": 1284,
        "Ca++": 412,
        "Cl-": 19350,
        "SO4--": 2712,
    }
    water = ProducedWaterBuilder().build(
        ions_mg_l={k: v * factor / (1.0 - 0.035 * factor) for k, v in ions.items()}
    )

    si, found = _index(water, "CaSO4")
    assert si == pytest.approx(index, abs=0.1)
    assert found == risk


def test_salt_makes_gypsum_more_soluble() -> None:
    def water(nacl: float):
        ions = {"Ca++": 0.0152 * 40080, "SO4--": 0.0152 * 96070}
        if nacl:
            ions |= {"Na+": nacl * 22990, "Cl-": nacl * 35450}
        return ProducedWaterBuilder().build(ions_mg_l=ions)

    # 0.0152 mol/kg is the solubility of gypsum in pure water.
    assert _index(water(0.0), "CaSO4")[0] == pytest.approx(0.0, abs=0.02)
    assert [_index(water(m), "CaSO4")[1] for m in (0.5, 1.0, 2.0, 4.0)] == ["low"] * 4


def test_above_the_model_range_the_risk_is_unknown() -> None:
    water = ProducedWaterBuilder().build(
        ions_mg_l={"Na+": 161000, "Cl-": 248000, "Ca++": 2000, "SO4--": 2000}
    )
    screening = ScaleScreener().screen(water)

    assert {r.risk for r in screening.results} == {"unknown"}
    assert any("above the 6 mol/kg" in w for w in screening.warnings)


def test_mixes_undersaturated_in_calcite_are_low() -> None:
    builder = ProducedWaterBuilder()
    formation = builder.build(
        ions_mg_l={
            "Na+": 14000,
            "Cl-": 23500,
            "Ca++": 1100,
            "Mg++": 180,
            "HCO3-": 1100,
            "K+": 250,
        },
        ph=5.8,
    )
    seawater = _seawater()

    # PHREEQC: -0.53 (pitzer.dat) and -0.63 (phreeqc.dat).
    si, risk = _index(builder.mix(formation, seawater, 0.5), "CaCO3")
    assert si == pytest.approx(-0.58, abs=0.1)
    assert risk == "low"
    calcite = next(
        r
        for r in ScaleScreener().mixing_incompatibility(formation, seawater)
        if r.salt == "CaCO3"
    )
    assert calcite.worst_fraction_a == 0.0
    assert calcite.worst_saturation_index == pytest.approx(0.67, abs=0.1)


def test_mixing_returns_the_screening_warnings_with_their_fractions() -> None:
    hot = ProducedWaterBuilder().build(
        preset="formation_water_high_ba", ph=6.5, temperature_c=85.0
    )
    results = ScaleScreener().mixing_incompatibility(hot, _seawater())

    # The blend is more than 5 degC from 25 degC above a tenth of formation water.
    temperature = [w for w in results[0].warnings if "25 degC basis; rerun" in w]
    assert len(temperature) == 1
    assert temperature[0].startswith("fraction_a 0.10 to 1.00")
    assert 'runFlowAssurance with analysis: "scalePrediction"' in temperature[0]
    assert all(r.basis_temperature_c == 25.0 for r in results)


def test_hot_water_keeps_fixed_basis_and_names_the_mcp_handoff() -> None:
    builder = ProducedWaterBuilder()
    cold = builder.build(preset="formation_water_high_ba", ph=6.5, temperature_c=25)
    hot = builder.build(preset="formation_water_high_ba", ph=6.5, temperature_c=95)
    screener = ScaleScreener()
    cold_result = screener.screen(cold)
    hot_result = screener.screen(hot)

    assert hot_result.temperature_c == 95.0
    assert hot_result.basis_temperature_c == cold_result.basis_temperature_c == 25.0
    assert hot_result.results == cold_result.results
    assert not any("scalePrediction" in warning for warning in cold_result.warnings)
    assert any(
        "risk bands are on the 25 degC basis" in warning
        and 'runFlowAssurance with analysis: "scalePrediction"' in warning
        for warning in hot_result.warnings
    )


@pytest.mark.parametrize("temperature", [float("nan"), float("inf"), -273.15])
def test_direct_invalid_temperature_cannot_mask_basis_warning(temperature):
    water = replace(_seawater(), temperature_c=temperature)
    result = ScaleScreener().screen(water)
    assert result.basis_temperature_c == 25.0
    assert any("25 degC basis" in warning for warning in result.warnings)
    assert any("temperature_c" in warning for warning in result.warnings)
    assert all(
        r.risk == "unknown" and r.saturation_index is None for r in result.results
    )


@pytest.mark.parametrize("pressure", [float("nan"), float("inf"), 0.0, -50.0])
def test_direct_invalid_pressure_cannot_create_scale_or_corrosion_flags(pressure):
    water = replace(_seawater(), pressure_bara=pressure)
    screener = ScaleScreener()
    result = screener.screen(water)
    assert any("pressure_bara" in warning for warning in result.warnings)
    assert all(
        r.risk == "unknown" and r.saturation_index is None for r in result.results
    )
    assert "pressure_bara" in " ".join(screener.corrosion_flags(water, 5.0, 0.1))
    assert "skipped" in " ".join(screener.corrosion_flags(water, 5.0, 0.1))


@pytest.mark.parametrize(
    "temperature", [25.0, 28.0, 30.0, 30.01, 60.0, 120.0, -20.0, 300.0]
)
def test_reported_formation_water_keeps_composition_only_indices(temperature):
    ions = {
        "Na+": 21000.0,
        "Cl-": 35000.0,
        "Ca++": 2100.0,
        "HCO3-": 1850.0,
        "SO4--": 120.0,
        "Ba++": 25.0,
        "Mg++": 450.0,
    }
    water = ProducedWaterBuilder().build(
        ions_mg_l=ions, temperature_c=temperature, pressure_bara=200.0, ph=6.3
    )
    result = ScaleScreener().screen(water)
    si = {r.salt: r.saturation_index for r in result.results}
    assert si["CaCO3"] == pytest.approx(0.8546, abs=0.0001)
    assert si["BaSO4"] == pytest.approx(1.2465, abs=0.0001)
    assert si["CaSO4"] == pytest.approx(-1.4468, abs=0.0001)
    assert result.basis_temperature_c == 25.0
    assert any("25 degC basis" in w for w in result.warnings) == (
        abs(temperature - 25.0) > 5.0
    )
    unusual = [w for w in result.warnings if "plausibility band" in w]
    assert len(unusual) == int(temperature < -5.0 or temperature > 250.0)
