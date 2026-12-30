import pytest
from pvt_regression import (
    RegressionTarget,
    regress_characterization_factor,
    weighted_ssr,
)


def test_weighted_ssr_zero_at_match():
    predicted = {"psat": 170.0, "gor": 250.0}
    targets = [RegressionTarget("psat", 170.0), RegressionTarget("gor", 250.0)]
    assert weighted_ssr(predicted, targets) == pytest.approx(0.0)


def test_weighted_ssr_respects_weight():
    predicted = {"psat": 187.0, "gor": 250.0}  # 10% high on psat
    low_weight = [
        RegressionTarget("psat", 170.0, weight=1.0),
        RegressionTarget("gor", 250.0),
    ]
    high_weight = [
        RegressionTarget("psat", 170.0, weight=4.0),
        RegressionTarget("gor", 250.0),
    ]
    assert weighted_ssr(predicted, high_weight) > weighted_ssr(predicted, low_weight)


def test_regress_fits_factor_to_multiple_targets():
    # Forward model: both targets improve toward alpha = 1.4.
    def forward(alpha):
        return {
            "psat": 150.0 + 50.0 * (alpha - 1.0),  # = 170 at alpha 1.4
            "sto_density": 800.0 + 25.0 * (alpha - 1.0),  # = 810 at alpha 1.4
        }

    targets = [
        RegressionTarget("psat", 170.0, weight=1.0),
        RegressionTarget("sto_density", 810.0, weight=1.0),
    ]
    result = regress_characterization_factor(
        forward, targets, low=0.5, high=2.5, tol=1e-6
    )
    assert result.converged
    assert result.factor == pytest.approx(1.4, abs=1e-3)
    assert abs(result.residuals["psat"]) < 1e-3
    assert result.objective < 1e-5


def test_invalid_inputs_raise():
    with pytest.raises(ValueError):
        weighted_ssr({"psat": 170.0}, [RegressionTarget("gor", 250.0)])
    with pytest.raises(ValueError):
        weighted_ssr({"psat": 170.0}, [RegressionTarget("psat", 0.0)])
    with pytest.raises(ValueError):
        regress_characterization_factor(lambda a: {"psat": a}, [], low=0.5, high=2.5)
    with pytest.raises(ValueError):
        regress_characterization_factor(
            lambda a: {"psat": a}, [RegressionTarget("psat", 1.0)], low=2.0, high=1.0
        )


@pytest.mark.parametrize(
    ("offset", "slope", "expected", "lower", "upper"),
    [(150.0, 40.0, 1.5, False, True), (260.0, 40.0, 0.5, True, False)],
)
def test_monotonic_objective_flags_original_bound(
    offset, slope, expected, lower, upper
):
    result = regress_characterization_factor(
        lambda f: {"psat": offset + slope * f},
        [RegressionTarget("psat", 250.0)],
        low=0.5,
        high=1.5,
    )
    assert result.converged
    assert result.factor == expected
    assert result.at_lower_bound is lower
    assert result.at_upper_bound is upper
    assert result.factor_sensitive is True
    assert result.objective > 0.0


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf")])
@pytest.mark.parametrize("partial", [True, False])
def test_nonfinite_forward_evaluation_names_factor(bad, partial):
    def forward(f):
        return {"psat": 250.0 if partial and f <= 1.0 else bad}

    with pytest.raises(ValueError, match=r"factor .*non-finite"):
        regress_characterization_factor(
            forward, [RegressionTarget("psat", 250.0)], low=0.5, high=1.5
        )


@pytest.mark.parametrize("prediction", [180.0, 250.0])
def test_flat_objective_is_not_factor_sensitive(prediction):
    result = regress_characterization_factor(
        lambda f: {"psat": prediction},
        [RegressionTarget("psat", 250.0)],
        low=0.5,
        high=1.5,
    )
    assert result.converged
    assert result.factor_sensitive is False
    assert result.objective_span == 0.0
    assert result.objective == pytest.approx(((prediction - 250.0) / 250.0) ** 2)


def test_reported_unimodal_case():
    result = regress_characterization_factor(
        lambda f: {"psat": 250.0 - 4000.0 * (f - 1.05) ** 2},
        [RegressionTarget("psat", 250.0)],
        low=0.5,
        high=1.5,
    )
    assert result.converged
    assert result.factor == pytest.approx(1.05, abs=1e-4)
    assert result.objective < 1e-12
    assert result.factor_sensitive is True
    assert result.at_lower_bound is False
    assert result.at_upper_bound is False


def test_optional_grid_recovers_better_sampled_basin():
    def bimodal(f):
        return {
            "psat": max(250.0 - 6000.0 * (f - 0.6) ** 2, 235.0 - 200.0 * (f - 1.4) ** 2)
        }

    targets = [RegressionTarget("psat", 250.0)]
    local = regress_characterization_factor(bimodal, targets, 0.5, 1.5)
    scanned = regress_characterization_factor(
        bimodal, targets, 0.5, 1.5, grid_points=21
    )
    assert local.converged and scanned.converged
    assert scanned.factor == pytest.approx(0.6, abs=1e-4)
    assert scanned.objective < local.objective
    assert scanned.objective < 1e-12
    assert not scanned.at_lower_bound and not scanned.at_upper_bound


@pytest.mark.parametrize(
    "kwargs",
    [
        {"grid_points": 2},
        {"grid_points": -1},
        {"sensitivity_tol": -1.0},
        {"sensitivity_tol": float("nan")},
        {"max_iter": 0},
    ],
)
def test_invalid_diagnostic_controls(kwargs):
    with pytest.raises(ValueError):
        regress_characterization_factor(
            lambda f: {"psat": f},
            [RegressionTarget("psat", 1.0)],
            0.5,
            1.5,
            **kwargs,
        )


def test_nonfinite_standalone_objective():
    with pytest.raises(ValueError, match="non-finite"):
        weighted_ssr({"psat": float("nan")}, [RegressionTarget("psat", 250.0)])
    with pytest.raises(ValueError, match="finite"):
        weighted_ssr({"psat": 250.0}, [RegressionTarget("psat", float("inf"))])
    with pytest.raises(ValueError, match="non-finite"):
        weighted_ssr({"psat": 1e200}, [RegressionTarget("psat", 1.0)])


def test_exhausted_iteration_budget_does_not_report_convergence():
    result = regress_characterization_factor(
        lambda f: {"psat": f}, [RegressionTarget("psat", 1.0)], 0.5, 1.5, max_iter=1
    )
    assert result.iterations == 1
    assert result.converged is False


def test_sensitivity_threshold_is_independent_of_factor_tolerance():
    result = regress_characterization_factor(
        lambda f: {"psat": 250.0 + 0.001 * f},
        [RegressionTarget("psat", 250.0)],
        0.5,
        1.5,
        tol=1e-6,
        sensitivity_tol=1e-10,
    )
    assert 0.0 < result.objective_span < 1e-10
    assert result.factor_sensitive is False
