import math

import pytest
from thermowell_wake_frequency import (
    ThermowellGeometry,
    allowed_flow_factor,
    evaluate,
    lowest_pressure_barg,
    natural_frequency_hz,
    ratio_after_change,
    velocity_factor,
)

pytestmark = pytest.mark.ci


def test_straight_solid_cantilever_matches_analytic_frequency() -> None:
    d, length, e, rho = 0.02, 0.3, 2.0e11, 7800.0
    geometry = ThermowellGeometry(length, d, d, 1e-6, e, rho)
    analytic = (
        3.5160
        / (2 * math.pi * length**2)
        * math.sqrt(e * (math.pi * d**4 / 64) / (rho * math.pi * d**2 / 4))
    )
    assert natural_frequency_hz(geometry) == pytest.approx(analytic, rel=0.01)


def test_ratio_is_proportional_to_velocity_and_limit_velocity_gives_limit() -> None:
    geometry = ThermowellGeometry(0.28, 0.038, 0.025, 0.0065)
    low = evaluate(geometry, 10.0)
    high = evaluate(geometry, 20.0)
    assert high.ratio == pytest.approx(2 * low.ratio, rel=1e-9)
    at_limit = evaluate(geometry, low.velocity_at_limit_m_s)
    assert at_limit.ratio == pytest.approx(0.4, rel=1e-9)
    assert at_limit.status == "exceeds"
    assert low.status == "ok"


def test_vendor_natural_frequency_override() -> None:
    geometry = ThermowellGeometry(0.19, 0.038, 0.035, 0.0065)
    result = evaluate(geometry, 45.0, natural_frequency_override_hz=744.0)
    assert result.ratio == pytest.approx(0.38, abs=0.005)


@pytest.mark.parametrize("limit", [0.2, 0.4])
@pytest.mark.parametrize(
    ("factor", "expected_status"),
    [
        (1.0 - 1e-9, "near limit"),
        (1.0 - 1e-13, "exceeds"),
        (1.0, "exceeds"),
        (1.0 + 1e-9, "exceeds"),
    ],
)
def test_limit_status_uses_conservative_rounding(
    limit: float, factor: float, expected_status: str
) -> None:
    geometry = ThermowellGeometry(0.28, 0.038, 0.025, 0.0065)
    baseline = evaluate(
        geometry, 10.0, limit=limit, natural_frequency_override_hz=413.0
    )
    result = evaluate(
        geometry,
        baseline.velocity_at_limit_m_s * factor,
        limit=limit,
        natural_frequency_override_hz=413.0,
    )
    assert result.status == expected_status


def test_pressure_reduction_raises_velocity_and_ratio() -> None:
    assert velocity_factor(1.0, 57.8, 56.0) == pytest.approx(
        58.81325 / 57.01325, rel=1e-9
    )
    assert ratio_after_change(0.37, 1.0, 57.8, 56.0) == pytest.approx(
        0.37 * 58.81325 / 57.01325, rel=1e-9
    )


def test_lowest_pressure_and_allowed_flow_are_consistent() -> None:
    p_min = lowest_pressure_barg(0.37, 57.8)
    assert ratio_after_change(0.37, 1.0, 57.8, p_min) == pytest.approx(0.4, rel=1e-9)
    f_max = allowed_flow_factor(0.37, 57.8, 56.0)
    assert ratio_after_change(0.37, f_max, 57.8, 56.0) == pytest.approx(0.4, rel=1e-9)
