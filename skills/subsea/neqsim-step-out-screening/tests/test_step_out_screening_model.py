import pytest
from step_out_screening import StepOutScreeningModel


def test_within_guidelines_is_ok() -> None:
    result = StepOutScreeningModel(max_step_out_km=50.0).evaluate(
        step_out_km=20.0,
        arrival_pressure_bara=110.0,
        min_arrival_pressure_bara=90.0,
        hydrate_margin_c=5.0,
    )

    assert result.step_out_warning == "ok"
    assert result.pressure_warning == "ok"
    assert result.hydrate_warning == "ok"
    assert result.overall_warning == "ok"


def test_step_out_high_drives_overall() -> None:
    result = StepOutScreeningModel(max_step_out_km=50.0).evaluate(
        step_out_km=55.0,
        arrival_pressure_bara=110.0,
        min_arrival_pressure_bara=90.0,
    )

    assert result.step_out_warning == "high"
    assert result.overall_warning == "high"


def test_negative_pressure_margin_is_high() -> None:
    result = StepOutScreeningModel().evaluate(
        step_out_km=10.0,
        arrival_pressure_bara=85.0,
        min_arrival_pressure_bara=90.0,
    )

    assert result.arrival_pressure_margin_bar == pytest.approx(-5.0)
    assert result.pressure_warning == "high"
    assert result.overall_warning == "high"


def test_small_pressure_margin_is_watch() -> None:
    result = StepOutScreeningModel().evaluate(
        step_out_km=10.0,
        arrival_pressure_bara=95.0,
        min_arrival_pressure_bara=90.0,
    )

    # 5 bar margin < 10% of 90 bar -> watch.
    assert result.pressure_warning == "watch"


def test_hydrate_not_assessed_when_omitted() -> None:
    result = StepOutScreeningModel().evaluate(
        step_out_km=10.0,
        arrival_pressure_bara=110.0,
        min_arrival_pressure_bara=90.0,
    )

    assert result.hydrate_warning == "not_assessed"
    assert result.overall_warning == "not_assessed"


@pytest.mark.parametrize(
    "step_out,step_warning", [(30.0, "ok"), (40.0, "watch"), (50.0, "high")]
)
@pytest.mark.parametrize(
    "pressure,pressure_warning", [(95.0, "ok"), (72.0, "watch"), (65.0, "high")]
)
@pytest.mark.parametrize(
    "hydrate,hydrate_warning",
    [(6.0, "ok"), (1.0, "watch"), (-2.0, "high"), (None, "not_assessed")],
)
def test_overall_requires_complete_evidence_and_preserves_known_severity(
    step_out: float,
    step_warning: str,
    pressure: float,
    pressure_warning: str,
    hydrate: float | None,
    hydrate_warning: str,
) -> None:
    result = StepOutScreeningModel().evaluate(
        step_out_km=step_out,
        arrival_pressure_bara=pressure,
        min_arrival_pressure_bara=70.0,
        hydrate_margin_c=hydrate,
    )
    assert result.step_out_warning == step_warning
    assert result.pressure_warning == pressure_warning
    assert result.hydrate_warning == hydrate_warning
    assert result.hydrate_margin_c == hydrate

    warnings = {step_warning, pressure_warning, hydrate_warning}
    if "high" in warnings:
        expected = "high"
    elif "watch" in warnings:
        expected = "watch"
    elif hydrate is None:
        expected = "not_assessed"
    else:
        expected = "ok"
    assert result.overall_warning == expected
    if hydrate is None:
        assert any("not assessed" in assumption for assumption in result.assumptions)


def test_negative_hydrate_margin_is_high() -> None:
    result = StepOutScreeningModel().evaluate(
        step_out_km=10.0,
        arrival_pressure_bara=110.0,
        min_arrival_pressure_bara=90.0,
        hydrate_margin_c=-1.0,
    )

    assert result.hydrate_warning == "high"
    assert result.overall_warning == "high"


def test_rejects_non_positive_step_out() -> None:
    with pytest.raises(ValueError, match="step_out_km must be positive"):
        StepOutScreeningModel().evaluate(
            step_out_km=0.0,
            arrival_pressure_bara=110.0,
            min_arrival_pressure_bara=90.0,
        )
