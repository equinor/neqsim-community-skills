import pytest
from gas_turbine_performance_screening import GasTurbinePerformanceModel


def test_iso_reference_has_unity_derate() -> None:
    result = GasTurbinePerformanceModel().evaluate(
        iso_base_power_kw=30000.0,
        iso_heat_rate_kj_kwh=9500.0,
        inlet_pressure_loss_mbar=0.0,
        exhaust_pressure_loss_mbar=0.0,
    )

    assert result.total_derate_factor == pytest.approx(1.0, abs=1e-6)
    assert result.site_power_kw == pytest.approx(30000.0, abs=1.0)
    assert result.power_warning == "no-rating"
    assert result.assumptions


def test_hot_high_site_derates_power() -> None:
    result = GasTurbinePerformanceModel().evaluate(
        iso_base_power_kw=30000.0,
        iso_heat_rate_kj_kwh=9500.0,
        ambient_temperature_k=313.15,
        site_elevation_m=1000.0,
    )

    assert result.ambient_derate_factor < 1.0
    assert result.altitude_derate_factor < 1.0
    assert result.site_power_kw < 30000.0
    assert result.site_heat_rate_kj_kwh > 9500.0
    assert result.fuel_heat_input_kw > 0.0


def test_insufficient_power_warning() -> None:
    result = GasTurbinePerformanceModel().evaluate(
        iso_base_power_kw=20000.0,
        iso_heat_rate_kj_kwh=9500.0,
        ambient_temperature_k=313.15,
        required_shaft_power_kw=22000.0,
    )

    assert result.power_margin_ratio is not None
    assert result.power_margin_ratio < 1.0
    assert result.power_warning == "insufficient-power"


def test_ok_power_margin_warning() -> None:
    result = GasTurbinePerformanceModel().evaluate(
        iso_base_power_kw=30000.0,
        iso_heat_rate_kj_kwh=9500.0,
        inlet_pressure_loss_mbar=0.0,
        exhaust_pressure_loss_mbar=0.0,
        required_shaft_power_kw=20000.0,
    )

    assert result.power_warning == "ok"
    assert result.thermal_efficiency == pytest.approx(3600.0 / 9500.0, abs=1e-3)


def test_rejects_non_positive_base_power() -> None:
    with pytest.raises(ValueError, match="iso_base_power_kw"):
        GasTurbinePerformanceModel().evaluate(
            iso_base_power_kw=0.0,
            iso_heat_rate_kj_kwh=9500.0,
        )


def test_reported_five_ambient_states_close_energy_balance() -> None:
    model = GasTurbinePerformanceModel()
    flows = []
    for ambient_c in (-25, 0, 15, 30, 45):
        ambient_k = ambient_c + 273.15
        result = model.evaluate(
            iso_base_power_kw=42000.0,
            iso_heat_rate_kj_kwh=9900.0,
            ambient_temperature_k=ambient_k,
            site_elevation_m=150.0,
        )
        independently_calculated = (
            result.exhaust_mass_flow_kg_s
            * 1.10
            * (result.exhaust_temperature_k - ambient_k)
        )
        nonexhaust_loss = (
            result.fuel_heat_input_kw - result.site_power_kw - independently_calculated
        )
        assert 0 <= nonexhaust_loss <= 0.08 * result.fuel_heat_input_kw
        assert nonexhaust_loss == pytest.approx(result.other_heat_loss_kw, abs=2)
        assert result.exhaust_sensible_heat_kw == pytest.approx(
            independently_calculated, abs=2
        )
        assert abs(result.energy_balance_residual_kw) <= 0.01
        flows.append(result.exhaust_mass_flow_kg_s)
    assert flows[-1] / flows[0] == pytest.approx(248.15 / 318.15, abs=1e-5)


def test_reference_exhaust_preserved() -> None:
    result = GasTurbinePerformanceModel().evaluate(
        iso_base_power_kw=42000.0,
        iso_heat_rate_kj_kwh=9900.0,
        inlet_pressure_loss_mbar=0.0,
        exhaust_pressure_loss_mbar=0.0,
    )
    assert result.exhaust_mass_flow_kg_s == pytest.approx(126.0)
    assert result.exhaust_temperature_k == pytest.approx(773.15)
    assert result.other_heat_loss_kw == pytest.approx(
        42000.0 * 9900.0 / 3600 - 42000 - 126 * 1.10 * 485, abs=0.01
    )


def test_impossible_reference_is_rejected() -> None:
    with pytest.raises(ValueError, match="reference exhaust"):
        GasTurbinePerformanceModel().evaluate(
            iso_base_power_kw=42000.0, iso_heat_rate_kj_kwh=7000.0
        )


def test_zero_derate_has_no_exhaust_or_fuel() -> None:
    result = GasTurbinePerformanceModel().evaluate(
        iso_base_power_kw=42000.0,
        iso_heat_rate_kj_kwh=9900.0,
        inlet_pressure_loss_mbar=500.0,
    )
    assert result.site_power_kw == result.fuel_heat_input_kw == 0.0
    assert result.exhaust_mass_flow_kg_s == result.exhaust_sensible_heat_kw == 0.0
    assert result.exhaust_temperature_k == 288.15
    assert result.other_heat_loss_kw == result.energy_balance_residual_kw == 0.0
    assert result.exhaust_status == "no-operation"
