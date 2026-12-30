from math import pi

import pytest
from separator_modelling import SeparatorModel

CASE = {
    "gas_flow": 9_000.0,
    "liquid_flow": 120.0,
    "pressure": 55.0,
    "temperature": 35.0,
    "gas_density": 45.0,
    "liquid_density": 720.0,
}


@pytest.mark.parametrize(
    ("diameter", "load"), [(1.2, 5.33), (2.0, 1.92), (3.0, 0.853), (4.0, 0.48)]
)
def test_gas_load_follows_the_vessel_diameter(diameter: float, load: float) -> None:
    result = SeparatorModel().evaluate(**CASE, inner_diameter=diameter)

    assert result.gas_load_indicator == pytest.approx(load, rel=0.01)
    assert (result.capacity_warning == "high") is (load > 1.0)


def test_without_vessel_size_the_needed_diameter_is_returned() -> None:
    result = SeparatorModel().evaluate(**CASE)

    assert result.gas_load_indicator is None
    assert result.residence_time_indicator is None
    assert result.capacity_warning == "not-evaluated"
    assert result.required_diameter_m == pytest.approx(2.77, abs=0.005)
    assert "Vessel size not given" in result.messages[0]
    sized = SeparatorModel().evaluate(**CASE, inner_diameter=result.required_diameter_m)
    assert sized.gas_load_indicator == pytest.approx(1.0, abs=0.001)


def test_ok_needs_both_gas_load_and_residence_time() -> None:
    model = SeparatorModel()
    size = {"inner_diameter": 4.0, "liquid_level_fraction": 0.3}
    no_length = model.evaluate(**CASE, **size)
    sized = model.evaluate(**CASE, **size, length=8.0)

    assert no_length.capacity_warning == "not-evaluated"
    volume = pi * 4.0**2 / 4.0 * 8.0 * 0.3
    assert sized.residence_time_minutes == pytest.approx(
        volume / 120.0 * 60.0, rel=1e-3
    )
    assert sized.capacity_warning == "ok"


def test_half_full_horizontal_vessel_has_half_the_gas_area() -> None:
    model = SeparatorModel()
    vertical = model.evaluate(**CASE, inner_diameter=3.0)
    horizontal = model.evaluate(**CASE, inner_diameter=3.0, orientation="horizontal")
    low_level = model.evaluate(
        **CASE,
        inner_diameter=3.0,
        orientation="horizontal",
        liquid_level_fraction=0.25,
    )

    assert horizontal.gas_load_indicator == pytest.approx(
        2.0 * vertical.gas_load_indicator, rel=1e-3
    )
    # A circle filled to a quarter of its height holds 19.55 % of its area.
    assert low_level.gas_load_indicator == pytest.approx(
        vertical.gas_load_indicator / (1.0 - 0.1955), rel=1e-3
    )


def test_higher_liquid_density_gives_lower_gas_load() -> None:
    model = SeparatorModel()
    light = model.evaluate(**CASE, inner_diameter=3.0)
    heavy = model.evaluate(**{**CASE, "liquid_density": 1_000.0}, inner_diameter=3.0)

    assert heavy.gas_load_indicator < light.gas_load_indicator


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"gas_flow": -1.0}, "gas_flow"),
        ({"liquid_density": 40.0}, "higher than gas_density"),
        ({"orientation": "sideways"}, "orientation"),
        ({"liquid_level_fraction": 1.0}, "liquid_level_fraction"),
    ],
)
def test_invalid_input_is_refused(change: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        SeparatorModel().evaluate(**{**CASE, **change})
