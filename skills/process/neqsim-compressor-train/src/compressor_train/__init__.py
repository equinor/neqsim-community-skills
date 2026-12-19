"""Accept only a solved point on an active NeqSim compressor map."""

import math


def require_map(point):
    """Return finite surge and stonewall distances, or reject the operating point."""
    if (
        not point.isChartActive()
        or not point.isWithinChart()
        or point.isInSurge()
        or point.isInStonewall()
    ):
        raise ValueError("Inactive compressor map or operating point outside chart")
    margins = point.getDistanceToSurge(), point.getDistanceToStonewall()
    if not all(math.isfinite(value) and value >= 0 for value in margins):
        raise ValueError("Invalid compressor map margins")
    return margins
