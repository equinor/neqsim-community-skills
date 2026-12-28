import pytest
from compressor_antisurge_recycle import AntiSurgeRecycleModel


def test_far_from_surge_returns_ok_with_minimal_recycle() -> None:
    result = AntiSurgeRecycleModel().plan(
        inlet_flow=7000.0,
        surge_flow=5000.0,
        chart_provided=True,
    )

    assert result.recycle_warning == "ok"
    assert result.in_surge is False
    assert result.surge_margin_fraction == pytest.approx(0.40, abs=1e-3)
    assert result.recommended_recycle_flow == 0.0
    assert result.assumptions


@pytest.mark.parametrize(("margin", "recycle"), [(0.10, 1300.0), (0.30, 2300.0)])
def test_recycle_restores_the_wanted_margin(margin: float, recycle: float) -> None:
    result = AntiSurgeRecycleModel(min_surge_margin=margin).plan(
        inlet_flow=4200.0, surge_flow=5000.0
    )

    assert result.in_surge is True
    assert result.recycle_warning == "surge"
    assert result.surge_margin_fraction == pytest.approx(-0.16)
    assert result.recommended_recycle_flow == pytest.approx(recycle)
    assert result.total_suction_flow == pytest.approx((1.0 + margin) * 5000.0)
    assert result.surge_margin_after_recycle_fraction == pytest.approx(margin)
    assert result.next_iteration_recycle_flow == pytest.approx(400.0)


def test_result_is_stable_when_used_as_current_recycle() -> None:
    model = AntiSurgeRecycleModel()
    first = model.plan(inlet_flow=4200.0, surge_flow=5000.0)
    second = model.plan(
        inlet_flow=4200.0,
        surge_flow=5000.0,
        current_recycle=first.recommended_recycle_flow,
    )

    assert second.recommended_recycle_flow == first.recommended_recycle_flow
    assert second.in_surge is False
    assert second.surge_margin_fraction == pytest.approx(0.10)
    assert second.recycle_warning == "recycle"


@pytest.mark.parametrize(
    ("net_flow", "surge_flow", "neqsim_recycle"),
    [
        (6478.0, 4393.0, 0.0),
        (4858.0, 4460.0, 50.0),
        (3563.0, 4588.0, 1438.0),
        (2591.0, 4732.0, 2458.0),
    ],
)
def test_recycle_agrees_with_neqsim_calculator(
    net_flow: float, surge_flow: float, neqsim_recycle: float
) -> None:
    # AntiSurgeRecycleCalculator, 10 % margin, 40 to 90 bara, 9000 rpm.
    result = AntiSurgeRecycleModel().plan(inlet_flow=net_flow, surge_flow=surge_flow)

    assert result.recommended_recycle_flow == pytest.approx(neqsim_recycle, rel=0.08)


def test_point_on_the_control_line_needs_no_recycle() -> None:
    result = AntiSurgeRecycleModel().plan(inlet_flow=5500.0, surge_flow=5000.0)

    assert result.recommended_recycle_flow == 0.0
    assert result.recycle_warning == "ok"


def test_missing_chart_requires_generation() -> None:
    result = AntiSurgeRecycleModel().plan(
        inlet_flow=4200.0,
        surge_flow=5000.0,
        chart_provided=False,
    )

    assert result.needs_chart_generation is True


def test_rejects_non_positive_flow() -> None:
    with pytest.raises(ValueError, match="inlet_flow"):
        AntiSurgeRecycleModel().plan(inlet_flow=0.0, surge_flow=5000.0)


def test_rejects_negative_recycle() -> None:
    with pytest.raises(ValueError, match="current_recycle"):
        AntiSurgeRecycleModel().plan(
            inlet_flow=4200.0,
            surge_flow=5000.0,
            current_recycle=-1.0,
        )
