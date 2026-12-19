"""Check that chart status cannot be hidden by plausible distances."""

from unittest.mock import Mock

import pytest
from compressor_train import require_map


@pytest.fixture
def point():
    result = Mock()
    result.isChartActive.return_value = True
    result.isWithinChart.return_value = True
    result.isInSurge.return_value = False
    result.isInStonewall.return_value = False
    result.getDistanceToSurge.return_value = 0.12
    result.getDistanceToStonewall.return_value = 0.45
    return result


def test_valid_point(point):
    assert require_map(point) == (0.12, 0.45)


@pytest.mark.parametrize(
    ("method", "value"),
    [
        ("isChartActive", False),
        ("isWithinChart", False),
        ("isInSurge", True),
        ("isInStonewall", True),
        ("getDistanceToSurge", float("nan")),
        ("getDistanceToStonewall", -0.01),
    ],
)
def test_invalid_point(point, method, value):
    getattr(point, method).return_value = value
    with pytest.raises(ValueError):
        require_map(point)
