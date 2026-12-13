"""Threshold semantics independent of the host JVM."""

import pytest
from reservoir_surface_coupling.tieback import _cooldown, _positive


class Pipe:
    def setHydrateFormationTemperature(self, value, unit):
        assert unit == "C"
        self.threshold = value

    def calculateColdestSectionHydrateCooldownTime(self):
        assert self.threshold == 18
        return 12.5


def test_already_cold_and_unreachable_are_distinct():
    pipe = Pipe()
    assert _cooldown(pipe, 3.7, 4, 30) == {"state": "unreachable", "hours": None}
    assert _cooldown(pipe, 4, 4, 30)["hours"] is None
    assert _cooldown(pipe, 18, 4, 15)["hours"] == 0
    assert _cooldown(pipe, 18, 4, 30)["hours"] == 12.5


@pytest.mark.parametrize("bad", [-1, 0, float("nan"), float("inf")])
def test_nonphysical_rate(bad):
    with pytest.raises(ValueError, match="rate"):
        _positive(bad, "rate")
