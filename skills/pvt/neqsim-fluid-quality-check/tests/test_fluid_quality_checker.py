import pytest
from fluid_quality_check import FluidQualityChecker


def test_checker_accepts_clean_public_composition() -> None:
    result = FluidQualityChecker(required_components=("methane", "ethane")).check(
        {"methane": 0.9, "ethane": 0.1}
    )

    assert result.is_usable is True
    assert result.total_within_tolerance is True
    assert result.warnings == ()


def test_checker_flags_water_co2_and_h2s() -> None:
    result = FluidQualityChecker(required_components=("methane",)).check(
        {"methane": 0.9, "CO2": 0.05, "H2S": 0.01, "water": 0.04}
    )

    assert result.is_usable is True
    assert result.flagged_components == {"water": 0.04, "CO2": 0.05, "H2S": 0.01}
    assert any("CO2 present" in warning for warning in result.warnings)


def test_checker_reports_negative_and_missing_components() -> None:
    result = FluidQualityChecker(required_components=("methane", "ethane")).check(
        {"methane": 1.02, "propane": -0.02}
    )

    assert result.is_usable is False
    assert result.negative_components == ("propane",)
    assert result.missing_components == ("ethane",)


def test_checker_rejects_empty_composition() -> None:
    with pytest.raises(ValueError, match="composition"):
        FluidQualityChecker().check({})


@pytest.mark.parametrize(
    "composition",
    [
        {"ethane": 0.6, "propane": 0.4},
        {"methane": 0.0, "ethane": 0.6, "propane": 0.4},
        {"METHANE": -0.0, "ethane": 0.6, "propane": 0.4},
    ],
)
def test_required_component_must_have_a_positive_fraction(
    composition: dict[str, float],
) -> None:
    result = FluidQualityChecker().check(composition)

    assert not result.is_usable
    assert result.missing_components == ("methane",)
    assert "missing required components: methane" in result.warnings


def test_required_alias_at_zero_is_missing() -> None:
    result = FluidQualityChecker(required_components=("CO2",)).check(
        {"carbon dioxide": 0.0, "ethane": 1.0}
    )

    assert not result.is_usable
    assert result.missing_components == ("CO2",)


def test_positive_trace_fraction_meets_presence_check() -> None:
    result = FluidQualityChecker().check({"methane": 1e-9, "ethane": 1.0 - 1e-9})

    assert result.is_usable
    assert result.missing_components == ()
