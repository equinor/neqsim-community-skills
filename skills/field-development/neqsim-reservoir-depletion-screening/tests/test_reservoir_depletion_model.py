import pytest
from reservoir_depletion_screening import ReservoirDepletionModel


def _base(**overrides):
    kwargs = {
        "fluid_type": "gas",
        "initial_pressure_bara": 300.0,
        "abandonment_pressure_bara": 80.0,
        "recoverable_volume_sm3": 20.0e9,
        "offtake_rate_sm3_per_day": 8.0e6,
        "years": 15,
    }
    kwargs.update(overrides)
    return ReservoirDepletionModel().evaluate(**kwargs)


def test_pressure_declines_monotonically() -> None:
    result = _base()
    pressures = [step.pressure_bara for step in result.steps]
    assert pressures == sorted(pressures, reverse=True)
    assert result.final_pressure_bara < result.initial_pressure_bara


def test_recovery_factor_increases_and_is_bounded() -> None:
    result = _base()
    rfs = [step.recovery_factor for step in result.steps]
    assert rfs == sorted(rfs)
    assert all(0.0 <= rf <= 1.0 for rf in rfs)


def test_depletion_flags_high_when_abandoned() -> None:
    # High offtake depletes the reservoir within the horizon.
    result = _base(offtake_rate_sm3_per_day=6.0e6, years=20)
    assert result.years_to_abandonment is not None
    assert result.depletion_warning == "high"
    last = result.steps[-1]
    assert last.depleted is True
    assert last.hydrocarbon_rate_sm3_per_day == 0.0


def test_water_cut_rises_linearly() -> None:
    result = _base(initial_water_cut_fraction=0.1, water_cut_rise_per_year=0.05)
    first = result.steps[0]
    later = result.steps[5]
    assert later.water_cut_fraction > first.water_cut_fraction
    assert all(0.0 <= s.water_cut_fraction <= 1.0 for s in result.steps)


def test_water_rate_zero_when_no_water_cut() -> None:
    result = _base(initial_water_cut_fraction=0.0, water_cut_rise_per_year=0.0)
    assert all(s.water_rate_sm3_per_day == 0.0 for s in result.steps)


def test_abandonment_must_be_below_initial() -> None:
    with pytest.raises(ValueError):
        _base(abandonment_pressure_bara=300.0)


def test_invalid_fluid_type_raises() -> None:
    with pytest.raises(ValueError):
        _base(fluid_type="condensate")


def test_negative_offtake_raises() -> None:
    with pytest.raises(ValueError):
        _base(offtake_rate_sm3_per_day=-1.0)


def test_oil_fluid_type_runs() -> None:
    result = _base(
        fluid_type="oil", recoverable_volume_sm3=5.0e8, offtake_rate_sm3_per_day=2.0e4
    )
    assert result.fluid_type == "oil"
    assert len(result.steps) == 15


@pytest.mark.parametrize(
    ("volume", "offtake"),
    [(30e9, 15e6), (5e9, 6e6), (40e9, 20e6), (10e9, 2e6)],
)
@pytest.mark.parametrize("dt", [1.0, 0.5, 0.25, 0.1])
def test_reported_rates_reconcile_each_interval_and_total(volume, offtake, dt):
    result = _base(
        recoverable_volume_sm3=volume,
        offtake_rate_sm3_per_day=offtake,
        years=20.0,
        time_step_years=dt,
        initial_water_cut_fraction=0.02,
        water_cut_rise_per_year=0.01,
    )
    previous_year = previous_volume = integrated = integrated_water = expected_water = (
        0.0
    )
    for step in result.steps:
        days = (step.year - previous_year) * 365.0
        produced = step.cumulative_production_sm3 - previous_volume
        assert days > 0
        assert step.hydrocarbon_rate_sm3_per_day * days == pytest.approx(
            produced, abs=0.001
        )
        assert 0 <= step.hydrocarbon_rate_sm3_per_day <= offtake * (1 + 1e-12)
        ratio = step.water_cut_fraction / (1 - step.water_cut_fraction)
        integrated += step.hydrocarbon_rate_sm3_per_day * days
        integrated_water += step.water_rate_sm3_per_day * days
        expected_water += produced * ratio
        if previous_volume == volume:
            assert step.depleted
            assert step.hydrocarbon_rate_sm3_per_day == 0
            assert step.water_rate_sm3_per_day == 0
        previous_year, previous_volume = step.year, step.cumulative_production_sm3
    assert previous_volume == volume
    assert integrated == pytest.approx(volume, rel=1e-12)
    assert integrated_water == pytest.approx(expected_water, rel=1e-12)
    assert result.years_to_abandonment == pytest.approx(volume / offtake / 365)
    assert result.plateau_years == pytest.approx(int(volume / offtake / 365 / dt) * dt)


@pytest.mark.parametrize(
    ("volume", "years", "dt", "expected_years", "plateau", "abandonment"),
    [
        (365.0, 2.0, 1.0, [1.0, 2.0], 1.0, 1.0),
        (182.5, 2.0, 1.0, [1.0, 2.0], 0.0, 0.5),
        (547.5, 1.5, 1.0, [1.0, 1.5], 1.5, 1.5),
        (3650.0, 1.25, 1.0, [1.0, 1.25], None, None),
        (3650.0, 0.1, 1.0, [0.1], None, None),
        (3650.0, 0.3, 0.1, [0.1, 0.2, 0.3], None, None),
    ],
)
def test_exact_depletion_boundary_and_partial_horizon(
    volume, years, dt, expected_years, plateau, abandonment
):
    result = _base(
        fluid_type="oil",
        recoverable_volume_sm3=volume,
        offtake_rate_sm3_per_day=1.0,
        years=years,
        time_step_years=dt,
        initial_water_cut_fraction=0.2,
    )
    assert [s.year for s in result.steps] == pytest.approx(expected_years)
    assert result.years_simulated == pytest.approx(years)
    assert result.plateau_years == plateau
    assert result.years_to_abandonment == abandonment
    previous_year = 0.0
    integrated = 0.0
    for step in result.steps:
        days = (step.year - previous_year) * 365.0
        integrated += step.hydrocarbon_rate_sm3_per_day * days
        assert step.cumulative_production_sm3 == pytest.approx(integrated)
        assert step.water_rate_sm3_per_day == pytest.approx(
            0.25 * step.hydrocarbon_rate_sm3_per_day
        )
        previous_year = step.year
    assert integrated == pytest.approx(min(volume, years * 365))
    assert result.steps[-1].depleted is (abandonment is not None)


def test_partial_depleted_interval_uses_reported_water_cut_and_post_depletion_zero():
    result = _base(
        recoverable_volume_sm3=182.5,
        offtake_rate_sm3_per_day=1.0,
        years=2,
        initial_water_cut_fraction=0.2,
        water_cut_rise_per_year=0.1,
    )
    first, second = result.steps
    assert first.depleted and second.depleted
    assert first.hydrocarbon_rate_sm3_per_day == pytest.approx(0.5)
    assert first.water_rate_sm3_per_day == pytest.approx(0.5 * 0.3 / 0.7)
    assert second.hydrocarbon_rate_sm3_per_day == 0
    assert second.water_rate_sm3_per_day == 0
