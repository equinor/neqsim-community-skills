"""Composition normalization must not silently discard mole fractions."""

import pytest
from fluid_quality_check import FluidQualityChecker


@pytest.mark.parametrize(
    "feed, names",
    [
        (
            {"methane": 0.75, "i-pentane": 0.15, "i_pentane": 0.25},
            ("i-pentane", "i_pentane"),
        ),
        ({"Methane": 0.9, "methane": 0.6, "CO2": 0.4}, ("Methane", "methane")),
        (
            {"methane": 0.8, "CO2": 0.1, "carbon dioxide": 0.1},
            ("CO2", "carbon dioxide"),
        ),
        ({"methane": 0.8, "water": 0.1, "H2O": 0.1}, ("water", "H2O")),
        (
            {"methane": 0.8, "H2S": 0.1, "hydrogen sulphide": 0.1},
            ("H2S", "hydrogen sulphide"),
        ),
    ],
)
def test_duplicate_names_fail_in_both_orders(feed, names):
    checker = FluidQualityChecker()
    for entries in (list(feed.items()), list(reversed(feed.items()))):
        with pytest.raises(ValueError, match="same component") as err:
            checker.check(dict(entries))
        assert all(repr(name) in str(err.value) for name in names)


@pytest.mark.parametrize("fraction", [True, False, float("nan"), float("inf")])
def test_invalid_fraction_fails(fraction):
    with pytest.raises(ValueError, match="fraction for methane must be"):
        FluidQualityChecker().check({"methane": fraction})


def test_valid_alias_satisfies_required_component_and_keeps_flag():
    checker = FluidQualityChecker(required_components=("methane", "CO2"))
    result = checker.check({"methane": 0.9, "Carbon-Dioxide": 0.1})
    assert result.is_usable
    assert result.total_fraction == 1.0
    assert result.missing_components == ()
    assert result.flagged_components == {"CO2": 0.1}


def test_normal_composition_remains_usable():
    result = FluidQualityChecker().check({"methane": 0.9, "ethane": 0.1})
    assert result.is_usable
    assert result.total_fraction == 1.0
    assert result.warnings == ()
