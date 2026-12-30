import pytest
from pressure_drop_screening import PressureDropModel


def test_pressure_drop_model_returns_ok_within_guideline() -> None:
    result = PressureDropModel().evaluate(
        fluid_velocity=5.0,
        mixture_density=50.0,
        viscosity=1.2e-5,
        pipe_inner_diameter=0.3,
        length=100.0,
        guideline_bar_per_100m=0.5,
    )

    assert result.pressure_drop_warning == "ok"
    assert result.reynolds_number > 4000.0
    assert result.dp_per_100m_bar > 0.0
    assert result.guideline_ratio < 0.8
    assert result.assumptions


def test_pressure_drop_model_flags_high_above_guideline() -> None:
    result = PressureDropModel().evaluate(
        fluid_velocity=25.0,
        mixture_density=80.0,
        viscosity=1.2e-5,
        pipe_inner_diameter=0.1,
        length=100.0,
        guideline_bar_per_100m=0.5,
    )

    assert result.pressure_drop_warning == "high"
    assert result.guideline_ratio > 1.0


def test_pressure_drop_model_laminar_friction_factor() -> None:
    result = PressureDropModel().evaluate(
        fluid_velocity=0.05,
        mixture_density=800.0,
        viscosity=0.5,
        pipe_inner_diameter=0.1,
        length=100.0,
    )

    assert result.reynolds_number < 2000.0
    # Laminar friction factor f = 64 / Re
    assert result.friction_factor == pytest.approx(
        64.0 / result.reynolds_number, rel=1e-3
    )


def test_pressure_drop_model_rejects_negative_viscosity() -> None:
    with pytest.raises(ValueError, match="viscosity"):
        PressureDropModel().evaluate(
            fluid_velocity=5.0,
            mixture_density=50.0,
            viscosity=-1.0e-5,
            pipe_inner_diameter=0.3,
        )


def _export_line(velocity: float, density: float, viscosity: float, **kwargs):
    return PressureDropModel().evaluate(
        fluid_velocity=velocity,
        mixture_density=density,
        viscosity=viscosity,
        pipe_inner_diameter=0.6,
        **kwargs,
    )


# Methane at 10 C in a 0.6 m line. Inlet density and viscosity, and the stepwise
# solutions below (50 m steps, density updated in each), are from CoolProp 8.0.
LINE_180 = {"density": 158.252, "viscosity": 1.8601e-5, "inlet_pressure": 180.0}
LINE_150 = {"density": 132.073, "viscosity": 1.6581e-5, "inlet_pressure": 150.0}


def test_moderate_drop_matches_stepwise_solution() -> None:
    result = _export_line(3.517, length=100e3, **LINE_180)

    assert result.outlet_pressure_bara == pytest.approx(160.2, abs=1.0)
    assert result.dp_total_bar == pytest.approx(
        180.0 - result.outlet_pressure_bara, abs=1e-3
    )


def test_large_drop_uses_the_expanding_gas() -> None:
    result = _export_line(7.0341, length=100e3, **LINE_180)

    # The stepwise solution is 70.1 bara. Inlet density alone gives about 105.
    assert result.outlet_pressure_bara == pytest.approx(70.1, abs=5.0)
    assert result.pressure_drop_warning == "watch"
    assert "PipeBeggsAndBrills" in result.messages[0]


@pytest.mark.parametrize(
    ("velocity", "length", "line", "km"),
    [(7.0341, 200e3, LINE_180, 116.0), (12.6426, 100e3, LINE_150, 35.2)],
)
def test_line_that_uses_up_its_pressure_is_not_feasible(
    velocity: float, length: float, line: dict, km: float
) -> None:
    result = _export_line(velocity, length=length, **line)

    assert result.pressure_drop_warning == "not-feasible"
    assert result.outlet_pressure_bara is None
    assert result.dp_total_bar is None
    assert result.pressure_exhausted_length_m < length
    assert result.pressure_exhausted_length_m / 1e3 == pytest.approx(km, rel=0.07)


def test_long_line_without_inlet_pressure_is_not_ok() -> None:
    result = _export_line(3.517, 158.252, 1.8601e-5, length=100e3)

    assert result.pressure_drop_warning == "inlet-pressure-needed"


def test_required_arrival_pressure_decides_for_a_long_line() -> None:
    line = {"velocity": 3.517, "length": 100e3, **LINE_180}

    assert (
        _export_line(**line, required_arrival_pressure=170.0).pressure_drop_warning
        == "high"
    )
    with pytest.raises(ValueError, match="needs inlet_pressure"):
        _export_line(3.517, 158.252, 1.8601e-5, required_arrival_pressure=100.0)


def test_liquid_line_keeps_the_linear_drop() -> None:
    kwargs = {"length": 5e3, "viscosity": 1e-3}
    without = _export_line(1.5, 800.0, **{**kwargs, "length": 1e3})
    result = _export_line(1.5, 800.0, **kwargs, inlet_pressure=50.0)

    assert result.dp_total_bar == pytest.approx(5.0 * without.dp_total_bar, rel=1e-3)
    assert result.pressure_drop_warning == "ok"
