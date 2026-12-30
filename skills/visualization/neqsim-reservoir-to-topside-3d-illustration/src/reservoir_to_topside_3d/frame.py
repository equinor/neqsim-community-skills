"""Shared display coordinates for everything between the reservoir and the host.

A true-scale picture of a tie-back shows nothing: the water is 300 m deep, the reservoir is
100 m thick and both sit in a system that is 10 km long. The frame therefore stretches the
vertical in three zones and may shorten the flowline. Every factor is a round number, is stored
here and is printed in the caption. Within a zone the scale is constant, so a flat contact stays
flat and the well follows its survey.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np

ZONES = ("water", "overburden", "reservoir")

#: Height of each zone in the picture as a share of the picture's horizontal length.
_ZONE_SHARE = {"water": 0.10, "overburden": 0.33, "reservoir": 0.15}
_ROUND = (1.0, 1.2, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 10.0)


def round_factor(value: float) -> float:
    """Largest easily quoted factor (1, 1.2, 1.5, 2, 2.5, 3 and so on, times 10^n) up to ``value``."""
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError("A scale factor must be positive")
    decade = 10.0 ** math.floor(math.log10(value) + 1e-9)
    step = max(step for step in _ROUND if step <= value / decade + 1e-9)
    # Rounding removes the noise from multiplying by 0.1, so that captions read x0.3.
    return round(step * decade, 12)


@dataclass(frozen=True)
class Frame:
    """Maps metres east, north and depth to the display axes.

    Display ``x`` runs left to right along the plan direction of the well, ``y`` runs away from
    the viewer and ``z`` is up with the sea surface at zero.
    """

    origin: tuple[float, float]
    x_axis: tuple[float, float]
    flowline_factor: float
    knots_depth: tuple[float, float, float, float]
    zone_factors: Mapping[str, float]

    @property
    def y_axis(self) -> tuple[float, float]:
        """Map direction that points away from the viewer."""
        return (-self.x_axis[1], self.x_axis[0])

    def plan(self, east, north) -> tuple[np.ndarray, np.ndarray]:
        """Display ``x`` and ``y`` of a map position in the reservoir or the well."""
        d_east = np.asarray(east, dtype=float) - self.origin[0]
        d_north = np.asarray(north, dtype=float) - self.origin[1]
        ax, ay = self.x_axis, self.y_axis
        return d_east * ax[0] + d_north * ax[1], d_east * ay[0] + d_north * ay[1]

    def surface_plan(self, east, north) -> tuple[np.ndarray, np.ndarray]:
        """As :meth:`plan`, with the flowline shortening applied (flowline and host)."""
        x, y = self.plan(east, north)
        return x * self.flowline_factor, y * self.flowline_factor

    def to_map(self, x, y) -> tuple[np.ndarray, np.ndarray]:
        """Map position under a display position."""
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        ax, ay = self.x_axis, self.y_axis
        return (
            self.origin[0] + x * ax[0] + y * ay[0],
            self.origin[1] + x * ax[1] + y * ay[1],
        )

    def z(self, depth) -> np.ndarray:
        """Display elevation of a depth below sea level."""
        heights = np.diff(self.knots_depth) * [
            self.zone_factors[zone] for zone in ZONES
        ]
        display = np.concatenate([[0.0], np.cumsum(heights)])
        return -np.interp(depth, self.knots_depth, display)

    def view_direction(self) -> str:
        """Compass direction that the viewer looks towards."""
        bearing = math.degrees(math.atan2(self.y_axis[0], self.y_axis[1])) % 360.0
        names = ("north", "north-east", "east", "south-east")
        names += ("south", "south-west", "west", "north-west")
        return names[round(bearing / 45.0) % 8]

    def scale_text(self) -> str:
        """The scale factors in words, for the caption."""
        factors = ", ".join(f"{zone} x{self.zone_factors[zone]:g}" for zone in ZONES)
        text = f"Not to scale: vertical {factors}"
        if self.flowline_factor != 1.0:
            text += f"; flowline length x{self.flowline_factor:g}"
        return text + "; wellhead, pipes and host enlarged"


def zone_factors(
    requested: Mapping[str, Any] | str,
    knots_depth: tuple[float, float, float, float],
    span: float,
) -> dict[str, float]:
    """Choose a round vertical factor for each zone, or check the ones that were given."""
    if isinstance(requested, str):
        if requested != "auto":
            raise ValueError("vertical_scale must be 'auto' or a factor for each zone")
        requested = {}
    unknown = set(requested) - set(ZONES)
    if unknown:
        raise ValueError(f"Unknown vertical_scale zones {sorted(unknown)}; use {ZONES}")
    factors = {}
    for zone, thickness in zip(ZONES, np.diff(knots_depth)):
        if zone in requested:
            factor = float(requested[zone])
            if not math.isfinite(factor) or factor <= 0.0:
                raise ValueError("vertical_scale factors must be positive")
            factors[zone] = factor
        else:
            factors[zone] = round_factor(_ZONE_SHARE[zone] * span / thickness)
    return factors
