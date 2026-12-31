import math

import pytest
from surf_cooldown_screening import SurfCooldownModel


def test_no_touch_time_matches_lumped_analytic_solution() -> None:
    model = SurfCooldownModel(hydrate_margin=3.0)
    result = model.evaluate(
        initial_temperature=65.0,
        seabed_temperature=4.0,
        hydrate_equilibrium_temperature=20.0,
        time_constant_hours=10.0,
    )

    # target = 23 C; t = -tau * ln((23-4)/(65-4))
    expected = -10.0 * math.log((23.0 - 4.0) / (65.0 - 4.0))
    assert result.no_touch_time_hours == pytest.approx(expected, abs=1e-2)
    assert result.target_temperature_c == pytest.approx(23.0, abs=1e-6)
    # ~11.66 h falls in the absolute marginal band (6-12 h) with no required time.
    assert result.verdict == SurfCooldownModel.VERDICT_MARGINAL
    assert result.assumptions


def test_required_no_touch_time_drives_critical_verdict() -> None:
    model = SurfCooldownModel(hydrate_margin=3.0, required_no_touch_time=100.0)
    result = model.evaluate(
        initial_temperature=65.0,
        seabed_temperature=4.0,
        hydrate_equilibrium_temperature=20.0,
        time_constant_hours=10.0,
    )

    assert result.verdict == SurfCooldownModel.VERDICT_CRITICAL


def _screen(hydrate_temperature: float | None):
    return SurfCooldownModel(hydrate_margin=3.0).evaluate(
        initial_temperature=60.0,
        seabed_temperature=4.0,
        hydrate_equilibrium_temperature=hydrate_temperature,
        time_constant_hours=18.0,
    )


@pytest.mark.parametrize("missing", [None, float("nan"), float("inf")])
def test_missing_hydrate_temperature_is_not_evaluated(missing: float | None) -> None:
    result = _screen(missing)

    assert result.verdict == SurfCooldownModel.VERDICT_NOT_EVALUATED
    assert result.no_touch_time_hours is None
    assert result.target_temperature_c is None
    assert "missing" in result.reason


def test_no_hydrate_risk_needs_the_full_margin() -> None:
    kept = _screen(0.9)
    assert kept.verdict == SurfCooldownModel.VERDICT_NO_HYDRATE_RISK
    assert kept.no_touch_time_hours == float("inf")
    assert kept.margin_kept_at_seabed is True

    for hydrate_temperature in (1.1, 3.9):
        result = _screen(hydrate_temperature)
        assert result.verdict == SurfCooldownModel.VERDICT_MARGINAL
        assert result.margin_kept_at_seabed is False
        assert "into the margin" in result.reason


def test_no_touch_time_is_continuous_across_the_seabed_temperature() -> None:
    below, above = _screen(3.9), _screen(4.1)

    assert below.no_touch_time_hours == pytest.approx(
        above.no_touch_time_hours, rel=0.03
    )
    assert above.margin_kept_at_seabed is False


def test_already_in_hydrate_region_gives_zero_no_touch_time() -> None:
    model = SurfCooldownModel(hydrate_margin=3.0, required_no_touch_time=8.0)
    result = model.evaluate(
        initial_temperature=21.0,
        seabed_temperature=4.0,
        hydrate_equilibrium_temperature=20.0,
        time_constant_hours=10.0,
    )

    assert result.no_touch_time_hours == 0.0
    assert result.verdict == SurfCooldownModel.VERDICT_CRITICAL


def test_time_constant_from_lumped_mass_is_positive() -> None:
    tau = SurfCooldownModel.time_constant_from_lumped_mass(
        fluid_density=180.0,
        specific_heat=2600.0,
        internal_diameter=0.254,
        overall_u_value=2.5,
    )

    assert tau > 0.0


def test_rejects_non_positive_time_constant() -> None:
    with pytest.raises(ValueError, match="time_constant_hours"):
        SurfCooldownModel().evaluate(
            initial_temperature=65.0,
            seabed_temperature=4.0,
            hydrate_equilibrium_temperature=20.0,
            time_constant_hours=0.0,
        )


@pytest.mark.parametrize(
    ("start", "seabed", "hydrate", "named_field"),
    [
        (344.15, 278.15, 19.5, "hydrate_equilibrium_temperature"),
        (71.0, 5.0, 292.65, "hydrate_equilibrium_temperature"),
        (71.0, 278.15, 19.5, "seabed_temperature"),
        (344.15, 5.0, 19.5, "initial_temperature"),
    ],
)
def test_reported_mixed_temperature_scales_are_refused(
    start, seabed, hydrate, named_field
):
    with pytest.raises(ValueError, match=rf"apparent.*{named_field}"):
        SurfCooldownModel(hydrate_margin=4.0, required_no_touch_time=12.0).evaluate(
            initial_temperature=start,
            seabed_temperature=seabed,
            hydrate_equilibrium_temperature=hydrate,
            time_constant_hours=11.4222,
        )


@pytest.mark.parametrize("margin", [-4.0, -15.0, -50.0])
def test_negative_hydrate_margin_is_refused(margin):
    with pytest.raises(ValueError, match="hydrate_margin must be zero or positive"):
        SurfCooldownModel(hydrate_margin=margin)


@pytest.mark.parametrize(
    ("offset", "unit"), [(0.0, None), (273.15, None), (273.15, "K")]
)
def test_consistent_temperature_scales_match_reproducer(offset, unit):
    units = {} if unit is None else {"temperature_unit": unit}
    result = SurfCooldownModel(
        hydrate_margin=4.0, required_no_touch_time=12.0
    ).evaluate(
        initial_temperature=71.0 + offset,
        seabed_temperature=5.0 + offset,
        hydrate_equilibrium_temperature=19.5 + offset,
        time_constant_hours=11.4222,
        **units,
    )
    assert result.no_touch_time_hours == pytest.approx(14.53)
    assert result.target_temperature_c == pytest.approx(23.5)
    assert result.verdict == SurfCooldownModel.VERDICT_OK
    assert result.margin_kept_at_seabed is False


def test_zero_margin_is_valid():
    result = SurfCooldownModel(hydrate_margin=0.0).evaluate(
        initial_temperature=71.0,
        seabed_temperature=5.0,
        hydrate_equilibrium_temperature=19.5,
        time_constant_hours=11.4222,
    )
    assert result.no_touch_time_hours == pytest.approx(17.31)


def test_explicit_celsius_accepts_hot_start_with_cool_seabed():
    result = SurfCooldownModel(hydrate_margin=4.0).evaluate(
        initial_temperature=180.0,
        seabed_temperature=5.0,
        hydrate_equilibrium_temperature=19.5,
        time_constant_hours=11.4222,
        temperature_unit="C",
    )
    expected = 11.4222 * math.log((180.0 - 5.0) / (23.5 - 5.0))
    assert result.no_touch_time_hours == pytest.approx(expected, abs=0.005)


@pytest.mark.parametrize(("unit", "start"), [("C", -274.0), ("K", -1.0)])
def test_explicit_scale_refuses_below_absolute_zero(unit, start):
    with pytest.raises(ValueError, match="initial_temperature.*absolute zero"):
        SurfCooldownModel().evaluate(
            initial_temperature=start,
            seabed_temperature=5.0,
            hydrate_equilibrium_temperature=19.5,
            time_constant_hours=11.4222,
            temperature_unit=unit,
        )
