"""Well path from a directional survey, and the completion items along it."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

import numpy as np

from .structure import finite

WELL_TYPES = ("producer", "injector")


@dataclass(frozen=True)
class Well:
    """A well with measured depth counted from the wellhead at the seabed.

    ``path`` holds east, north and true vertical depth below sea level for every value in
    ``md``.
    """

    name: str
    kind: str
    md: np.ndarray
    path: np.ndarray
    casing_shoes: tuple[tuple[str, float], ...]
    perforations: tuple[tuple[float, float], ...]
    packer_md_m: float | None

    @property
    def total_depth_md(self) -> float:
        """Measured depth at the end of the survey."""
        return float(self.md[-1])

    def at(self, md) -> np.ndarray:
        """East, north and vertical depth at one or more measured depths."""
        md = np.asarray(md, dtype=float)
        columns = [np.interp(md, self.md, self.path[:, axis]) for axis in range(3)]
        return np.stack(columns, axis=-1)


def _densify(survey: np.ndarray, step_m: float) -> np.ndarray:
    """Add stations between the surveyed ones along the same circular arcs.

    Minimum curvature assumes a circular arc between two stations. The direction therefore
    turns at a constant rate in one plane, and the new stations take their direction from that
    turn. The positions of the original stations do not change.
    """
    rows = [survey[0]]
    for start, end in pairwise(survey):
        inclination = np.radians([start[1], end[1]])
        azimuth = np.radians([start[2], end[2]])
        directions = np.column_stack(
            [
                np.sin(inclination) * np.sin(azimuth),
                np.sin(inclination) * np.cos(azimuth),
                np.cos(inclination),
            ]
        )
        dogleg = math.acos(float(np.clip(directions[0] @ directions[1], -1.0, 1.0)))
        count = max(math.ceil((end[0] - start[0]) / step_m), 1)
        for part in range(1, count):
            fraction = part / count
            if dogleg < 1e-9:
                direction = directions[0]
            else:
                direction = (
                    math.sin((1.0 - fraction) * dogleg) * directions[0]
                    + math.sin(fraction * dogleg) * directions[1]
                ) / math.sin(dogleg)
            rows.append(
                [
                    start[0] + fraction * (end[0] - start[0]),
                    math.degrees(math.acos(float(np.clip(direction[2], -1.0, 1.0)))),
                    math.degrees(math.atan2(direction[0], direction[1])),
                ]
            )
        rows.append(end)
    return np.array(rows, dtype=float)


def well_from_spec(spec: Mapping[str, Any], water_depth_m: float) -> Well:
    """Read and check the ``well`` part of a specification.

    ``survey`` lists ``[measured depth, inclination, azimuth]`` in metres and degrees. The first
    station is the wellhead, at measured depth 0.
    """
    from well_trajectory_anticollision import minimum_curvature

    kind = str(spec.get("type", "producer"))
    if kind not in WELL_TYPES:
        raise ValueError(f"Well type {kind!r} must be one of {WELL_TYPES}")
    survey = np.asarray(spec.get("survey", []), dtype=float)
    if survey.ndim != 2 or survey.shape[1] != 3 or len(survey) < 2:
        raise ValueError("survey needs two or more [md, inclination, azimuth] rows")
    if not np.all(np.isfinite(survey)):
        raise ValueError("survey values must be finite")
    if survey[0, 0] != 0.0 or np.any(np.diff(survey[:, 0]) <= 0.0):
        raise ValueError("survey must start at measured depth 0 and increase")
    if np.any((survey[:, 1] < 0.0) | (survey[:, 1] > 100.0)):
        raise ValueError("inclination must be between 0 and 100 degrees")
    dense = _densify(survey, 15.0)
    start = (finite(spec, "x", 0.0), finite(spec, "y", 0.0), water_depth_m)
    path = minimum_curvature(dense[:, 0], dense[:, 1], dense[:, 2], start)

    end = float(survey[-1, 0])

    def on_well(value: float, what: str) -> float:
        if not 0.0 <= value <= end:
            raise ValueError(f"{what} at {value:g} m is outside the well (0-{end:g} m)")
        return value

    shoes = tuple(
        (
            str(item.get("name", "Casing shoe")),
            on_well(finite(item, "md_m"), "Casing shoe"),
        )
        for item in spec.get("casing_shoes", [])
    )
    perforations = []
    for interval in spec.get("perforations", []):
        top, base = (finite({"perforation": v}, "perforation") for v in interval)
        if base <= top:
            raise ValueError("A perforation interval must be [top_md, base_md]")
        perforations.append((on_well(top, "Perforation"), on_well(base, "Perforation")))
    packer = spec.get("packer_md_m")
    return Well(
        name=str(spec.get("name", "Well")),
        kind=kind,
        md=dense[:, 0],
        path=path,
        casing_shoes=shoes,
        perforations=tuple(perforations),
        packer_md_m=(
            None if packer is None else on_well(finite(spec, "packer_md_m"), "Packer")
        ),
    )
