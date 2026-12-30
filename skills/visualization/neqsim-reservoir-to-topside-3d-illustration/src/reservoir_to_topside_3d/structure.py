"""Described reservoir structure: layers on a simple surface with flat fluid contacts.

A structure is a function from map position to the depth of the reservoir top. The layers follow
that surface with constant thickness, and a fluid contact is one depth for the whole
accumulation. Depths are true vertical depth in metres below sea level, positive downwards;
map positions are metres east and north.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

STRUCTURE_TYPES = ("anticline", "tilted", "layer_cake")
LAYER_KINDS = ("reservoir", "barrier")

#: How sharply an anticline flattens out. With 3.0 the surface has dropped 95 % of the relief
#: at the edge of the ellipse given by ``length_m`` and ``width_m``.
_DOME_DECAY = 3.0


def finite(item: Mapping[str, Any], key: str, default: float | None = None) -> float:
    """Read a finite number from a specification, with a message that names the field."""
    value = item.get(key, default)
    if value is None:
        raise ValueError(f"{key} is required")
    number = isinstance(value, (int, float)) and not isinstance(value, bool)
    if not number or not math.isfinite(value):
        raise ValueError(f"{key} must be a finite number")
    return float(value)


def positive(item: Mapping[str, Any], key: str, default: float | None = None) -> float:
    """Read a number that must be larger than zero."""
    value = finite(item, key, default)
    if value <= 0.0:
        raise ValueError(f"{key} must be positive")
    return value


@dataclass(frozen=True)
class Layer:
    """One layer, listed from the top of the reservoir downwards."""

    name: str
    thickness_m: float
    kind: str = "reservoir"


@dataclass(frozen=True)
class Reservoir:
    """A described reservoir. Build it with :func:`reservoir_from_spec`."""

    name: str
    kind: str
    center: tuple[float, float]
    length_m: float
    width_m: float
    long_axis_azimuth_deg: float
    top_depth_m: float
    relief_m: float
    dip_deg: float
    dip_azimuth_deg: float
    layers: tuple[Layer, ...]
    contacts: tuple[tuple[str, float], ...]
    fluids: tuple[str, ...]

    @property
    def gross_thickness_m(self) -> float:
        """Total thickness of all layers."""
        return sum(layer.thickness_m for layer in self.layers)

    def _ellipse_radius_squared(self, east, north) -> np.ndarray:
        """Squared distance from the centre, scaled so that 1 is the edge of the structure."""
        azimuth = math.radians(self.long_axis_azimuth_deg)
        d_east = np.asarray(east, dtype=float) - self.center[0]
        d_north = np.asarray(north, dtype=float) - self.center[1]
        # An azimuth is measured clockwise from north, so (sin, cos) points along the axis.
        along = d_east * math.sin(azimuth) + d_north * math.cos(azimuth)
        across = d_east * math.cos(azimuth) - d_north * math.sin(azimuth)
        return (2.0 * along / self.length_m) ** 2 + (2.0 * across / self.width_m) ** 2

    def top_depth(self, east, north) -> np.ndarray:
        """Depth of the reservoir top at map positions."""
        if self.kind == "anticline":
            drop = 1.0 - np.exp(
                -_DOME_DECAY * self._ellipse_radius_squared(east, north)
            )
            return self.top_depth_m + self.relief_m * drop
        d_east = np.asarray(east, dtype=float) - self.center[0]
        d_north = np.asarray(north, dtype=float) - self.center[1]
        azimuth = math.radians(self.dip_azimuth_deg)
        down_dip = d_east * math.sin(azimuth) + d_north * math.cos(azimuth)
        return self.top_depth_m + down_dip * math.tan(math.radians(self.dip_deg))

    def boundaries(self, east, north) -> list[np.ndarray]:
        """Depths of every layer boundary: the reservoir top first, the base last."""
        surfaces = [self.top_depth(east, north)]
        for layer in self.layers:
            surfaces.append(surfaces[-1] + layer.thickness_m)
        return surfaces

    def fluid_intervals(self) -> list[tuple[str, float, float]]:
        """``(fluid, upper depth, lower depth)`` from the lightest fluid downwards."""
        depths = [-math.inf, *(depth for _, depth in self.contacts), math.inf]
        return [
            (fluid, depths[index], depths[index + 1])
            for index, fluid in enumerate(self.fluids)
        ]

    def fluid_index(self, depth) -> np.ndarray:
        """Index into :attr:`fluids` of the fluid found at a depth."""
        return np.searchsorted([value for _, value in self.contacts], depth)

    def corners(self) -> np.ndarray:
        """Map positions of the corners of the rectangle that encloses the structure."""
        azimuth = math.radians(self.long_axis_azimuth_deg)
        along = np.array([math.sin(azimuth), math.cos(azimuth)])
        across = np.array([math.cos(azimuth), -math.sin(azimuth)])
        return np.array(
            [
                np.asarray(self.center)
                + a * 0.5 * self.length_m * along
                + b * 0.5 * self.width_m * across
                for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))
            ]
        )


def _layers(items: Sequence[Mapping[str, Any]]) -> tuple[Layer, ...]:
    if not items:
        raise ValueError("The reservoir needs at least one layer")
    layers = []
    for number, item in enumerate(items, start=1):
        kind = str(item.get("kind", "reservoir"))
        if kind not in LAYER_KINDS:
            raise ValueError(f"Layer kind {kind!r} must be one of {LAYER_KINDS}")
        layers.append(
            Layer(
                str(item.get("name", f"Layer {number}")),
                positive(item, "thickness_m"),
                kind,
            )
        )
    return tuple(layers)


def _contacts(
    item: Mapping[str, Any], fluid: str | None
) -> tuple[tuple[tuple[str, float], ...], tuple[str, ...]]:
    """Turn the contact depths into an ordered list and the fluids between them."""
    unknown = set(item) - {"goc_m", "owc_m", "gwc_m"}
    if unknown:
        raise ValueError(f"Unknown contacts {sorted(unknown)}; use goc_m, owc_m, gwc_m")
    if "gwc_m" in item and len(item) > 1:
        raise ValueError("Give either gwc_m, or goc_m and owc_m, not both")
    found = [
        (key[:-2].upper(), finite(item, key))
        for key in ("goc_m", "owc_m", "gwc_m")
        if key in item
    ]
    if len(found) == 2 and found[0][1] >= found[1][1]:
        raise ValueError("goc_m must be shallower than owc_m")
    names = tuple(name for name, _ in found)
    fluids = {
        ("GOC", "OWC"): ("gas", "oil", "water"),
        ("GOC",): ("gas", "oil"),
        ("OWC",): ("oil", "water"),
        ("GWC",): ("gas", "water"),
    }
    if names:
        return tuple(found), fluids[names]
    if fluid not in ("gas", "oil", "water"):
        raise ValueError("Without contacts, fluid must be 'gas', 'oil' or 'water'")
    return (), (fluid,)


def reservoir_from_spec(spec: Mapping[str, Any]) -> Reservoir:
    """Read and check the ``reservoir`` part of a specification.

    A contact must cut the reservoir. In an anticline it must also lie above the depth where the
    structure opens, because hydrocarbons below that depth would leave the trap.
    """
    kind = str(spec.get("structure", ""))
    if kind not in STRUCTURE_TYPES:
        raise ValueError(f"structure must be one of {STRUCTURE_TYPES}")
    contacts, fluids = _contacts(dict(spec.get("contacts", {})), spec.get("fluid"))
    if kind == "tilted":
        dip = positive(spec, "dip_deg")
        if dip >= 60.0:
            raise ValueError("dip_deg must be below 60")
    else:
        dip = 0.0
    center = spec.get("center", (0.0, 0.0))
    if len(center) != 2:
        raise ValueError("center must be [east_m, north_m]")
    reservoir = Reservoir(
        name=str(spec.get("name", "Reservoir")),
        kind=kind,
        center=(
            finite({"center": center[0]}, "center"),
            finite({"center": center[1]}, "center"),
        ),
        length_m=positive(spec, "length_m"),
        width_m=positive(spec, "width_m"),
        long_axis_azimuth_deg=finite(spec, "long_axis_azimuth_deg", 90.0),
        top_depth_m=positive(spec, "top_depth_m"),
        relief_m=positive(spec, "relief_m") if kind == "anticline" else 0.0,
        dip_deg=dip,
        dip_azimuth_deg=finite(spec, "dip_azimuth_deg", 90.0),
        layers=_layers(spec.get("layers", [])),
        contacts=contacts,
        fluids=fluids,
    )
    corners = reservoir.corners()
    # The crest of an anticline is at the centre; a plane has its extremes at the corners.
    tops = np.append(
        reservoir.top_depth(corners[:, 0], corners[:, 1]), reservoir.top_depth_m
    )
    shallowest = float(tops.min())
    deepest = float(tops.max()) + reservoir.gross_thickness_m
    if kind == "anticline":
        deepest = reservoir.top_depth_m + reservoir.relief_m * (
            1.0 - math.exp(-_DOME_DECAY)
        )
    for name, depth in contacts:
        if not shallowest < depth < deepest:
            reason = (
                "the anticline opens there and cannot hold hydrocarbons"
                if kind == "anticline" and depth >= deepest
                else "it does not cut the reservoir"
            )
            raise ValueError(
                f"{name} at {depth:g} m is outside {shallowest:.0f} to {deepest:.0f} m: {reason}"
            )
    return reservoir
