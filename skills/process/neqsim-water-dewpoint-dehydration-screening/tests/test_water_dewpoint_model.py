import pytest
from water_dewpoint_dehydration_screening import WaterDewpointModel


def test_water_dewpoint_model_dehydration_required_when_warm_and_low_pressure() -> None:
    result = WaterDewpointModel().evaluate(
        pressure=20.0,
        temperature=313.15,
    )

    assert result.dehydration_required is True
    assert result.dehydration_warning == "dehydration-required"
    assert result.saturated_water_content_lb_mmscf > result.water_spec_lb_mmscf
    assert result.assumptions


def test_water_dewpoint_model_in_spec_when_cold_and_high_pressure() -> None:
    result = WaterDewpointModel().evaluate(
        pressure=120.0,
        temperature=275.15,
    )

    assert result.dehydration_required is False
    assert result.dehydration_warning in {"ok", "watch"}
    assert result.spec_ratio <= 1.0


def test_water_dewpoint_model_rejects_negative_pressure() -> None:
    with pytest.raises(ValueError, match="pressure"):
        WaterDewpointModel().evaluate(
            pressure=-20.0,
            temperature=305.15,
        )


# Pressure (bara), temperature (C), Bukacek and NeqSim SRK-CPA water (lb/MMscf).
REFERENCE = [
    (10.0, 30.0, 212.0, 209.3),
    (60.0, 30.0, 44.5, 41.2),
    (70.0, 10.0, 12.7, 11.5),
    (100.0, 5.0, 7.5, 6.9),
    (120.0, 15.0, 12.3, 11.4),
    (180.0, 20.0, 13.2, 12.8),
]


@pytest.mark.parametrize(("bara", "celsius", "bukacek", "cpa"), REFERENCE)
def test_water_content_is_bukacek_and_on_the_safe_side_of_cpa(
    bara: float, celsius: float, bukacek: float, cpa: float
) -> None:
    result = WaterDewpointModel().evaluate(pressure=bara, temperature=celsius + 273.15)

    content = result.saturated_water_content_lb_mmscf
    assert content == pytest.approx(bukacek, rel=0.01)
    assert cpa < content < 1.15 * cpa
    assert result.dehydration_warning == "dehydration-required"


def test_saturation_test_in_ppm() -> None:
    saturated = (
        WaterDewpointModel()
        .evaluate(pressure=120.0, temperature=288.15)
        .saturated_water_ppm_mol
    )

    # SRK-CPA gives 239 ppm for saturated gas; 143 ppm is 60 % of that.
    assert 239.0 / saturated == pytest.approx(1.0, abs=0.1)
    assert 143.0 / saturated == pytest.approx(0.6, abs=0.06)


def test_celsius_temperature_is_refused() -> None:
    with pytest.raises(ValueError, match="kelvin"):
        WaterDewpointModel().evaluate(pressure=100.0, temperature=30.0)


@pytest.mark.parametrize(
    "change", [{"temperature": 263.15}, {"pressure": 800.0}, {"acid_gas_fraction": 0.2}]
)
def test_outside_the_range_is_never_ok(change: dict) -> None:
    case = {"pressure": 120.0, "temperature": 275.15, "water_spec": 100.0}
    model = WaterDewpointModel()

    assert model.evaluate(**case).dehydration_warning == "ok"
    outside = model.evaluate(**{**case, **change})
    assert outside.dehydration_warning == "watch"
    assert outside.warnings
