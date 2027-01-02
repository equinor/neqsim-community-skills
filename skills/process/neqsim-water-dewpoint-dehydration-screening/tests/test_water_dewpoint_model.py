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
    expected_warning = "dehydration-required" if bara <= 150.0 else "requires-cpa"
    assert result.dehydration_warning == expected_warning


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
    "change",
    [
        {"temperature": 263.15},
        {"pressure": 0.9, "water_spec": 10000.0},
        {"acid_gas_fraction": 0.2},
    ],
)
def test_outside_the_range_is_never_ok(change: dict) -> None:
    case = {"pressure": 120.0, "temperature": 275.15, "water_spec": 20.0}
    model = WaterDewpointModel()

    assert model.evaluate(**case).dehydration_warning == "ok"
    outside = model.evaluate(**{**case, **change})
    assert outside.dehydration_warning == "watch"
    assert outside.warnings


@pytest.mark.parametrize(
    ("pressure", "expected_bukacek"),
    [(200.0, 5.4844), (400.0, 4.4560), (600.0, 4.1133)],
)
def test_dense_gas_requires_cpa_even_when_the_estimate_is_above_spec(
    pressure: float, expected_bukacek: float
) -> None:
    result = WaterDewpointModel().evaluate(
        pressure=pressure, temperature=278.15, water_spec=5.0
    )

    assert result.saturated_water_content_lb_mmscf == pytest.approx(expected_bukacek)
    assert result.dehydration_required is (expected_bukacek > 5.0)
    assert result.dehydration_warning == "requires-cpa"
    assert len(result.warnings) == 1
    assert "150 bara" in result.warnings[0]
    assert "underestimate" in result.warnings[0]
    assert "NeqSim CPA" in result.warnings[0]


def test_pressure_and_temperature_screening_limits() -> None:
    model = WaterDewpointModel()
    assert not model.evaluate(pressure=150.0, temperature=373.15).warnings

    pressure = model.evaluate(pressure=800.0, temperature=278.15)
    assert pressure.dehydration_warning == "requires-cpa"
    assert any("1-690 bara" in warning for warning in pressure.warnings)

    hot = model.evaluate(pressure=100.0, temperature=423.15)
    assert hot.dehydration_warning == "requires-cpa"
    assert len(hot.warnings) == 1
    assert "vapour-pressure fit is extrapolated" in hot.warnings[0]


def test_ordinary_pressure_reproduces_reported_bukacek_screen() -> None:
    result = WaterDewpointModel().evaluate(
        pressure=100.0, temperature=278.15, water_spec=7.0
    )

    assert result.saturated_water_content_lb_mmscf == pytest.approx(7.541, abs=0.001)
    assert result.dehydration_warning == "dehydration-required"
    assert not result.warnings


def test_reported_agent_water_spec_is_converted_consistently():
    model = WaterDewpointModel()
    case = {"pressure": 70.0, "temperature": 293.15}
    metric = model.evaluate(**case, water_spec=32.0, water_spec_unit="mg/Sm3")
    field = model.evaluate(**case, water_spec=32.0 / model.MG_SM3_PER_LB_MMSCF)
    assert metric.dehydration_required and field.dehydration_required
    assert (
        metric.dehydration_warning
        == field.dehydration_warning
        == "dehydration-required"
    )
    assert metric.spec_ratio == field.spec_ratio
    assert metric.spec_ratio == pytest.approx(367.29 / 32.0, rel=0.001)
    assert metric.water_spec_mg_sm3 == field.water_spec_mg_sm3 == 32.0
    assert metric.water_spec_lb_mmscf == pytest.approx(2.0, rel=0.01)
    assert metric.water_spec_input_unit == "mg/Sm3"
    assert metric.saturated_water_mg_sm3 == pytest.approx(367.29, abs=0.02)


def test_unconverted_water_spec_cannot_clear_without_warning():
    model = WaterDewpointModel()
    result = model.evaluate(pressure=70.0, temperature=293.15, water_spec=32.0)
    assert not result.dehydration_required  # arithmetic, not a valid unit handoff
    assert result.dehydration_warning == "watch"
    assert any("Confirm water specification units" in w for w in result.warnings)
    assert result.water_spec_mg_sm3 > 500.0


def test_default_is_unchanged_and_unknown_units_are_rejected():
    model = WaterDewpointModel()
    case = {"pressure": 70.0, "temperature": 293.15}
    assert model.evaluate(**case).water_spec_lb_mmscf == 7.0
    assert model.evaluate(**case, water_spec_unit="mg/Sm3").water_spec_lb_mmscf == 7.0
    with pytest.raises(ValueError, match="water_spec_unit"):
        model.evaluate(**case, water_spec=32.0, water_spec_unit="ppm")
    with pytest.raises(ValueError, match="water_spec"):
        model.evaluate(**case, water_spec=float("nan"), water_spec_unit="mg/Sm3")
