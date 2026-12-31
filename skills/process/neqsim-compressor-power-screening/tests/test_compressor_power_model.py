import pytest
from compressor_power_screening import CompressorPowerModel


def test_compressor_power_model_ok_with_rated_power() -> None:
    result = CompressorPowerModel().evaluate(
        suction_pressure=30.0,
        discharge_pressure=90.0,
        suction_temperature=313.15,
        mass_flow=25.0,
        molecular_weight=19.0,
        rated_power=20000.0,
    )

    assert result.compressor_warning == "ok"
    assert result.gas_power_kw > 0.0
    assert result.discharge_temperature_k > 313.15
    assert result.power_margin_ratio is not None
    assert result.assumptions


def test_compressor_power_model_over_rated_when_power_too_small() -> None:
    result = CompressorPowerModel().evaluate(
        suction_pressure=30.0,
        discharge_pressure=120.0,
        suction_temperature=313.15,
        mass_flow=40.0,
        molecular_weight=19.0,
        rated_power=1000.0,
    )

    assert result.compressor_warning == "over-rated"
    assert result.power_margin_ratio < 1.0


def test_compressor_power_model_no_rating_returns_none_margin() -> None:
    result = CompressorPowerModel().evaluate(
        suction_pressure=30.0,
        discharge_pressure=90.0,
        suction_temperature=313.15,
        mass_flow=25.0,
        molecular_weight=19.0,
    )

    assert result.compressor_warning == "no-rating"
    assert result.power_margin_ratio is None


def test_compressor_power_model_rejects_low_discharge_pressure() -> None:
    with pytest.raises(ValueError, match="discharge_pressure"):
        CompressorPowerModel().evaluate(
            suction_pressure=90.0,
            discharge_pressure=30.0,
            suction_temperature=313.15,
            mass_flow=25.0,
            molecular_weight=19.0,
        )


def test_compressor_power_model_rejects_celsius_suction_temperature() -> None:
    with pytest.raises(ValueError, match="kelvin"):
        CompressorPowerModel().evaluate(
            suction_pressure=30.0,
            discharge_pressure=90.0,
            suction_temperature=30.0,
            mass_flow=25.0,
            molecular_weight=19.0,
        )


@pytest.mark.parametrize(
    "rated,expected",
    [(None, "no-rating"), (20000, "watch"), (9000, "over-rated"), (50000, "ok")],
)
def test_extreme_duty_is_flagged_independently_of_driver_rating(rated, expected):
    result = CompressorPowerModel().evaluate(
        suction_pressure=15.0,
        discharge_pressure=140.0,
        suction_temperature=303.15,
        mass_flow=40.0,
        molecular_weight=18.5,
        compressibility=0.90,
        rated_power=rated,
    )
    assert result.discharge_temperature_k == pytest.approx(587.02, abs=0.1)
    assert result.compressor_warning == expected
    assert result.discharge_temperature_warning == "above-screening-limit"
    assert result.stage_ratio_warning == "above-screening-limit"
    assert result.minimum_stages_by_ratio == 2


def test_normal_and_extreme_stage_ratios_and_user_thresholds():
    conditions = {
        "suction_pressure": 5.0,
        "suction_temperature": 303.15,
        "mass_flow": 40.0,
        "molecular_weight": 18.5,
        "compressibility": 0.9,
    }
    model = CompressorPowerModel()
    mild = model.evaluate(discharge_pressure=7.5, **conditions)
    extreme = model.evaluate(discharge_pressure=250.0, **conditions)
    assert mild.discharge_temperature_warning == "within-screening-limit"
    assert mild.stage_ratio_warning == "within-screening-limit"
    assert mild.minimum_stages_by_ratio == 1
    assert extreme.discharge_temperature_warning == "above-screening-limit"
    assert extreme.minimum_stages_by_ratio == 4
    custom = CompressorPowerModel(
        screening_temperature_limit_k=320.0, screening_stage_ratio_limit=1.2
    )
    result = custom.evaluate(discharge_pressure=7.5, **conditions)
    assert result.discharge_temperature_warning == "above-screening-limit"
    assert result.minimum_stages_by_ratio == 3
    assert result.screening_temperature_limit_k == 320.0
    assert result.screening_stage_ratio_limit == 1.2


@pytest.mark.parametrize(
    "kwargs",
    [
        {"screening_temperature_limit_k": 80.0},
        {"screening_temperature_limit_k": float("nan")},
        {"screening_stage_ratio_limit": 1.0},
        {"screening_stage_ratio_limit": float("inf")},
    ],
)
def test_invalid_screening_limits_fail(kwargs):
    with pytest.raises(ValueError, match="screening_"):
        CompressorPowerModel(**kwargs)
