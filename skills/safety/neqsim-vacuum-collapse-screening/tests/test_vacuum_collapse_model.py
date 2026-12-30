import pytest
from vacuum_collapse_screening import VacuumCollapseModel


def test_vacuum_collapse_model_returns_ok_for_dry_gas_mild_cooldown() -> None:
    result = VacuumCollapseModel().evaluate(
        initial_pressure=10.0,
        initial_temperature=50.0,
        cold_end_temperature=0.0,
        condensable_fraction=0.0,
        external_pressure_rating=0.0,
    )

    assert result.verdict == "no_vacuum"
    assert result.vacuum_present is False
    assert result.exceeds_rating is False
    assert result.collapse_warning == "ok"
    assert result.vacuum_depth_bar == 0.0
    assert result.estimated_final_pressure_bara > 1.01325
    assert result.assumptions


def test_vacuum_collapse_model_flags_steam_condensation_vacuum() -> None:
    result = VacuumCollapseModel().evaluate(
        initial_pressure=1.8,
        initial_temperature=120.0,
        cold_end_temperature=20.0,
        condensable_fraction=0.85,
        external_pressure_rating=0.5,
    )

    assert result.verdict == "vacuum_exceeds_rating"
    assert result.vacuum_present is True
    assert result.exceeds_rating is True
    assert result.collapse_warning == "high"
    assert result.vacuum_depth_bar > 0.5
    assert result.margin_to_rating_bar < 0.0


def test_vacuum_collapse_model_vacuum_within_rating() -> None:
    result = VacuumCollapseModel().evaluate(
        initial_pressure=1.05,
        initial_temperature=80.0,
        cold_end_temperature=20.0,
        condensable_fraction=0.0,
        external_pressure_rating=0.4,
    )

    assert result.verdict == "vacuum_within_rating"
    assert result.vacuum_present is True
    assert result.exceeds_rating is False
    assert result.margin_to_rating_bar > 0.0


def test_vacuum_collapse_model_rejects_non_cooling_case() -> None:
    with pytest.raises(ValueError, match="cold_end_temperature"):
        VacuumCollapseModel().evaluate(
            initial_pressure=1.8,
            initial_temperature=20.0,
            cold_end_temperature=60.0,
        )


def test_vacuum_collapse_model_rejects_invalid_condensable_fraction() -> None:
    with pytest.raises(ValueError, match="condensable_fraction"):
        VacuumCollapseModel().evaluate(
            initial_pressure=1.8,
            initial_temperature=120.0,
            cold_end_temperature=20.0,
            condensable_fraction=1.5,
        )


@pytest.mark.parametrize(
    ("fraction", "pressure", "warning"),
    [
        (0.0, 0.8948, "watch"),
        (0.9, 0.0895, "high"),
        (0.9658, 0.0306, "high"),
        (1.0, 0.0, "high"),
    ],
)
def test_unrated_cooldown_is_not_a_rating_pass(fraction, pressure, warning):
    result = VacuumCollapseModel().evaluate(
        initial_pressure=1.2,
        initial_temperature=120.0,
        cold_end_temperature=20.0,
        condensable_fraction=fraction,
    )
    assert result.estimated_final_pressure_bara == pytest.approx(pressure, abs=0.0001)
    assert result.vacuum_present is True
    assert result.verdict == "vacuum_no_rating_given"
    assert result.margin_to_rating_bar is None
    assert result.exceeds_rating is None
    assert result.collapse_warning == warning
    assert any("not provided" in assumption for assumption in result.assumptions)


@pytest.mark.parametrize(
    ("rating", "margin", "exceeds", "verdict", "warning"),
    [
        (0.0, 0.0895, False, "vacuum_within_rating", "watch"),
        (0.1, -0.0105, True, "vacuum_exceeds_rating", "high"),
        (1.0, -0.9105, True, "vacuum_exceeds_rating", "high"),
    ],
)
def test_explicit_rating_preserves_numeric_and_verdict_contract(
    rating, margin, exceeds, verdict, warning
):
    result = VacuumCollapseModel().evaluate(
        initial_pressure=1.2,
        initial_temperature=120.0,
        cold_end_temperature=20.0,
        condensable_fraction=0.9,
        external_pressure_rating=rating,
    )
    assert result.estimated_final_pressure_bara == pytest.approx(0.0895)
    assert result.margin_to_rating_bar == pytest.approx(margin)
    assert result.exceeds_rating is exceeds
    assert result.verdict == verdict
    assert result.collapse_warning == warning


def test_explicit_full_vacuum_rating_at_zero_final_pressure():
    result = VacuumCollapseModel().evaluate(
        initial_pressure=1.2,
        initial_temperature=120.0,
        cold_end_temperature=20.0,
        condensable_fraction=1.0,
        external_pressure_rating=0.0,
    )
    assert result.estimated_final_pressure_bara == 0.0
    assert result.margin_to_rating_bar == 0.0
    assert result.exceeds_rating is False
    assert result.verdict == "vacuum_within_rating"


def test_unrated_no_vacuum_is_not_a_rating_assessment():
    result = VacuumCollapseModel().evaluate(
        initial_pressure=10.0,
        initial_temperature=50.0,
        cold_end_temperature=0.0,
        external_pressure_rating=None,
    )
    assert result.verdict == "no_vacuum"
    assert result.vacuum_present is False
    assert result.margin_to_rating_bar is None
    assert result.exceeds_rating is None
    assert result.collapse_warning == "ok"


@pytest.mark.parametrize("rating", [-0.1, float("nan"), float("inf")])
def test_invalid_explicit_ratings_are_rejected(rating):
    with pytest.raises(ValueError, match="external_pressure_rating"):
        VacuumCollapseModel().evaluate(
            initial_pressure=1.2,
            initial_temperature=120.0,
            cold_end_temperature=20.0,
            external_pressure_rating=rating,
        )


@pytest.mark.parametrize(
    ("p1", "t1", "t2", "p2"),
    [
        (1.0, 20.0, -30.0, 0.8294),
        (5.0, 20.0, -30.0, 4.1472),
        (1.0, 20.0, -50.0, 0.7612),
        (1.0, 20.0, -20.0, 0.8636),
        (50.0, 20.0, -30.0, 41.4719),
    ],
)
def test_non_condensing_pressure_estimates_are_unchanged(p1, t1, t2, p2):
    result = VacuumCollapseModel().evaluate(
        initial_pressure=p1,
        initial_temperature=t1,
        cold_end_temperature=t2,
    )
    assert result.estimated_final_pressure_bara == pytest.approx(p2, abs=0.0001)
