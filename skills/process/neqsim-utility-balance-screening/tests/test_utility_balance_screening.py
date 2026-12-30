import pytest
from utility_balance_screening import UtilityBalanceModel


def test_instrument_air_demand_includes_margin():
    model = UtilityBalanceModel()
    result = model.evaluate(instrument_air_consumers=100, air_per_consumer_nm3_h=0.3)
    # 100 * 0.3 * 1.3 = 39.0
    assert result.instrument_air_demand_nm3_h == pytest.approx(39.0, rel=1e-6)


def test_cooling_water_flow_from_duty():
    model = UtilityBalanceModel()
    result = model.evaluate(
        instrument_air_consumers=0,
        cooling_duty_kw=2500.0,
        cooling_water_delta_t_c=10.0,
    )
    # 2500 * 3600 / (1000 * 4.18 * 10) ~= 215.31 m3/h
    assert result.cooling_water_flow_m3_h == pytest.approx(215.311, rel=1e-3)


def test_wobbe_index_and_band_check():
    model = UtilityBalanceModel()
    result = model.evaluate(
        instrument_air_consumers=10,
        fuel_gas_hhv_mj_sm3=39.0,
        fuel_gas_relative_density=0.62,
    )
    assert result.wobbe_index_mj_sm3 == pytest.approx(39.0 / (0.62**0.5), rel=1e-3)
    assert result.wobbe_in_band is True
    assert result.wobbe_basis == "higher"
    assert result.wobbe_band_source == "default-screening"
    assert (result.wobbe_min_mj_sm3, result.wobbe_max_mj_sm3) == (47.2, 51.41)
    assert result.wobbe_warning == "ok"


def test_wobbe_out_of_range_flag():
    model = UtilityBalanceModel()
    result = model.evaluate(
        instrument_air_consumers=10,
        fuel_gas_hhv_mj_sm3=30.0,
        fuel_gas_relative_density=0.62,
    )
    assert result.wobbe_in_band is False
    assert result.wobbe_warning == "wobbe-out-of-range"


def test_capacity_utilisation_and_undersized_warning():
    model = UtilityBalanceModel()
    result = model.evaluate(
        instrument_air_consumers=300,
        air_per_consumer_nm3_h=0.3,
        instrument_air_capacity_nm3_h=60.0,
    )
    # demand 300*0.3*1.3 = 117 > 60 capacity
    assert result.air_utilisation > 1.0
    assert result.utility_warning == "air-undersized"


def test_no_fuel_data_warning():
    model = UtilityBalanceModel()
    result = model.evaluate(instrument_air_consumers=10)
    assert result.wobbe_index_mj_sm3 is None
    assert result.wobbe_basis is None
    assert result.wobbe_band_source is None
    assert result.wobbe_min_mj_sm3 is None
    assert result.wobbe_max_mj_sm3 is None
    assert result.wobbe_in_band is None
    assert result.wobbe_warning == "no-fuel-data"


def test_assumptions_present():
    model = UtilityBalanceModel()
    result = model.evaluate(instrument_air_consumers=5)
    assert result.assumptions
    assert any("screening" in line.lower() for line in result.assumptions)


def test_invalid_partial_fuel_data_raises():
    model = UtilityBalanceModel()
    with pytest.raises(ValueError, match="supplied together"):
        model.evaluate(
            instrument_air_consumers=10,
            fuel_gas_lhv_mj_sm3=39.0,
        )


def test_invalid_negative_consumers_raises():
    model = UtilityBalanceModel()
    with pytest.raises(ValueError, match="non-negative"):
        model.evaluate(instrument_air_consumers=-1)


# Synthetic gases reported in EvenSol/NeqSim-Colab#926. ISO 6976 real
# reference at 15 C/15 C from NeqSim 3.32.0, rounded to reported precision.
@pytest.mark.parametrize(
    "density,hhv,lhv,superior,inferior,expected",
    [
        (0.5547, 37.782, 34.016, 50.726, 45.670, True),
        (0.6222, 40.157, 36.257, 50.908, 45.964, True),
        (0.6906, 44.138, 39.971, 53.111, 48.098, False),
    ],
    ids=["methane", "sales", "rich"],
)
def test_iso6976_basis_and_verdict(density, hhv, lhv, superior, inferior, expected):
    model = UtilityBalanceModel()
    result = model.evaluate(
        instrument_air_consumers=50,
        cooling_duty_kw=5000.0,
        fuel_gas_hhv_mj_sm3=hhv,
        fuel_gas_relative_density=density,
    )
    assert result.wobbe_index_mj_sm3 == pytest.approx(superior, abs=0.02)
    assert result.wobbe_in_band is expected
    assert result.wobbe_basis == "higher"
    assert result.wobbe_band_source == "default-screening"

    # Explicit example project band, not a universal conversion of the HHV band.
    lower = model.evaluate(
        instrument_air_consumers=50,
        cooling_duty_kw=5000.0,
        fuel_gas_lhv_mj_sm3=lhv,
        fuel_gas_relative_density=density,
        wobbe_min=42.5,
        wobbe_max=46.3,
    )
    assert lower.wobbe_index_mj_sm3 == pytest.approx(inferior, abs=0.02)
    assert lower.wobbe_in_band is expected
    assert lower.wobbe_basis == "lower"
    assert lower.wobbe_band_source == "caller-supplied"
    assert (lower.wobbe_min_mj_sm3, lower.wobbe_max_mj_sm3) == (42.5, 46.3)
    assert lower.instrument_air_demand_nm3_h == result.instrument_air_demand_nm3_h
    assert lower.cooling_water_flow_m3_h == result.cooling_water_flow_m3_h


@pytest.mark.parametrize("limits", [{}, {"wobbe_min": 42.5}, {"wobbe_max": 46.3}])
def test_lhv_requires_explicit_matching_band(limits):
    with pytest.raises(ValueError, match="explicit lower"):
        UtilityBalanceModel().evaluate(
            instrument_air_consumers=0,
            fuel_gas_lhv_mj_sm3=39.0,
            fuel_gas_relative_density=0.62,
            **limits,
        )


def test_explicit_lower_band_does_not_convert_inputs():
    result = UtilityBalanceModel().evaluate(
        instrument_air_consumers=10,
        fuel_gas_lhv_mj_sm3=39.0,
        fuel_gas_relative_density=0.62,
        wobbe_min=47.2,
        wobbe_max=51.41,
    )
    assert result.wobbe_index_mj_sm3 == pytest.approx(39.0 / (0.62**0.5), rel=1e-3)
    assert result.wobbe_in_band is True
    assert result.wobbe_basis == "lower"
    assert result.wobbe_band_source == "caller-supplied"


def test_custom_higher_band_at_inclusive_boundary():
    result = UtilityBalanceModel().evaluate(
        instrument_air_consumers=10,
        fuel_gas_hhv_mj_sm3=48.0,
        fuel_gas_relative_density=1.0,
        wobbe_min=48.0,
        wobbe_max=50.0,
    )
    assert result.wobbe_in_band is True
    assert result.wobbe_band_source == "caller-supplied"


@pytest.mark.parametrize(
    "fuel,match",
    [
        (
            {
                "fuel_gas_lhv_mj_sm3": 35.0,
                "fuel_gas_hhv_mj_sm3": 40.0,
                "fuel_gas_relative_density": 0.6,
            },
            "either",
        ),
        ({"fuel_gas_hhv_mj_sm3": 40.0}, "supplied together"),
        ({"fuel_gas_relative_density": 0.6}, "supplied together"),
        (
            {"fuel_gas_hhv_mj_sm3": float("nan"), "fuel_gas_relative_density": 0.6},
            "finite",
        ),
        ({"fuel_gas_hhv_mj_sm3": 0.0, "fuel_gas_relative_density": 0.6}, "positive"),
        ({"fuel_gas_hhv_mj_sm3": 40.0, "fuel_gas_relative_density": 0.0}, "positive"),
        (
            {"fuel_gas_hhv_mj_sm3": 40.0, "fuel_gas_relative_density": float("inf")},
            "finite",
        ),
        (
            {
                "fuel_gas_hhv_mj_sm3": 40.0,
                "fuel_gas_relative_density": 0.6,
                "wobbe_min": 51.0,
                "wobbe_max": 47.0,
            },
            "greater",
        ),
        (
            {
                "fuel_gas_hhv_mj_sm3": 40.0,
                "fuel_gas_relative_density": 0.6,
                "wobbe_min": float("nan"),
                "wobbe_max": 51.0,
            },
            "finite",
        ),
    ],
)
def test_invalid_wobbe_inputs(fuel, match):
    with pytest.raises(ValueError, match=match):
        UtilityBalanceModel().evaluate(instrument_air_consumers=0, **fuel)


def test_custom_single_higher_bound_preserves_default_other_bound():
    result = UtilityBalanceModel().evaluate(
        instrument_air_consumers=0,
        fuel_gas_hhv_mj_sm3=49.0,
        fuel_gas_relative_density=1.0,
        wobbe_min=48.0,
    )
    assert result.wobbe_in_band is True
    assert result.wobbe_band_source == "caller-supplied"
    assert (result.wobbe_min_mj_sm3, result.wobbe_max_mj_sm3) == (48.0, 51.41)
