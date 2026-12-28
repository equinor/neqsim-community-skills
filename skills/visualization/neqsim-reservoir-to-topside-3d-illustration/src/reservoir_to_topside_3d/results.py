"""Calculated results that a picture may show, and the checks they must pass first.

A picture makes a number look settled. A case that did not converge, or whose balances do not
close, is therefore refused here, before anything is drawn. Values are read from the results and
never typed into a label by hand.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

SCHEMA = "reservoir-to-topside-results/1"

#: The points that every results file must report, from the reservoir to the host.
NODES = ("reservoir", "bottom_hole", "wellhead", "after_choke", "separator_inlet")

#: Largest accepted relative error in the mass and component balances.
BALANCE_TOLERANCE = 1.0e-4

#: Quantities that can colour the pipe: key, title, unit.
QUANTITIES = {
    "pressure_bara": ("Pressure", "bara"),
    "temperature_C": ("Temperature", "°C"),
    "liquid_holdup": ("Liquid holdup", "m³/m³"),
}


class ResultsError(ValueError):
    """The results may not be shown on a picture."""


@dataclass(frozen=True)
class Profile:
    """Values along a pipe. ``position`` is metres from the start of that pipe."""

    position: np.ndarray
    values: dict[str, np.ndarray]


@dataclass(frozen=True)
class Results:
    """Checked results for one solved case."""

    case: str
    source: str
    nodes: dict[str, dict[str, float]]
    well: Profile | None
    flowline: Profile | None
    riser_start_m: float | None
    separator: dict[str, float]
    synthetic: bool
    digest: str
    checks: dict[str, float] = field(default_factory=dict)

    def label(self, node: str) -> str:
        """Pressure and temperature of a node, as printed on the picture."""
        value = self.nodes[node]
        return f"{value['pressure_bara']:.0f} bara, {value['temperature_C']:.0f} °C"


def _number(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ResultsError(f"{where} is missing or not a number")
    if not math.isfinite(value):
        raise ResultsError(f"{where} is not finite")
    return float(value)


def _profile(data: Mapping[str, Any] | None, key: str, name: str) -> Profile | None:
    """Read a profile and keep the quantities that every point has."""
    if not data:
        return None
    points = data.get("points", [])
    if len(points) < 2:
        raise ResultsError(f"The {name} profile needs two or more points")
    position = np.array([_number(p.get(key), f"{name} {key}") for p in points])
    if np.any(np.diff(position) <= 0.0):
        raise ResultsError(f"The {name} profile must be sorted by increasing {key}")
    values = {
        quantity: np.array([_number(p[quantity], f"{name} {quantity}") for p in points])
        for quantity in QUANTITIES
        if all(quantity in p for p in points)
    }
    return Profile(position, values)


def _check_end(profile: Profile | None, index: int, node: dict, where: str) -> None:
    """The end of a profile and the node it meets describe the same point in the system."""
    if profile is None:
        return
    for quantity, limit in (("pressure_bara", 1.0), ("temperature_C", 1.0)):
        if quantity not in profile.values:
            continue
        gap = abs(profile.values[quantity][index] - node[quantity])
        if gap > limit:
            raise ResultsError(
                f"{where}: the profile and the node differ by {gap:.1f} in {quantity}"
            )


def read_results(data: Mapping[str, Any]) -> Results:
    """Check a results document and return it in a form the scene can use.

    Raises :class:`ResultsError` when the case did not converge, when a balance is missing or
    does not close, when a value is missing, or when a profile disagrees with its end point.
    """
    if data.get("schema") != SCHEMA:
        raise ResultsError(f"schema must be {SCHEMA!r}")
    if data.get("converged") is not True:
        raise ResultsError("The case did not converge, so it is not drawn")
    balances = data.get("balances") or {}
    checks = {}
    for name in ("mass_relative_error", "worst_component_relative_error"):
        error = _number(balances.get(name), f"balances.{name}")
        if abs(error) > BALANCE_TOLERANCE:
            raise ResultsError(
                f"{name} is {error:.2e}, above the limit {BALANCE_TOLERANCE:.0e}"
            )
        checks[name] = error
    raw_nodes = data.get("nodes") or {}
    nodes = {}
    for name in NODES:
        if name not in raw_nodes:
            raise ResultsError(f"nodes.{name} is missing")
        node = {
            key: _number(raw_nodes[name].get(key), f"nodes.{name}.{key}")
            for key in ("pressure_bara", "temperature_C")
        }
        if node["pressure_bara"] <= 0.0 or node["temperature_C"] <= -273.15:
            raise ResultsError(f"nodes.{name} is not physical")
        nodes[name] = node

    profiles = data.get("profiles") or {}
    well = _profile(profiles.get("well"), "md_m", "well")
    flowline = _profile(profiles.get("flowline"), "distance_m", "flowline")
    _check_end(well, 0, nodes["wellhead"], "Wellhead")
    _check_end(well, -1, nodes["bottom_hole"], "Bottom hole")
    _check_end(flowline, 0, nodes["after_choke"], "After choke")
    _check_end(flowline, -1, nodes["separator_inlet"], "Separator inlet")
    riser_start = None
    if flowline is not None:
        riser_start = _number(
            profiles["flowline"].get("riser_start_m"), "profiles.flowline.riser_start_m"
        )
        if not flowline.position[0] < riser_start < flowline.position[-1]:
            raise ResultsError("riser_start_m must lie inside the flowline profile")
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return Results(
        case=str(data.get("case", "")),
        source=str(data.get("source", "")),
        nodes=nodes,
        well=well,
        flowline=flowline,
        riser_start_m=riser_start,
        separator={
            str(key): _number(value, f"separator.{key}")
            for key, value in (data.get("separator") or {}).items()
        },
        synthetic=data.get("synthetic") is True,
        digest=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        checks=checks,
    )


def load_results(path: str | Path) -> Results:
    """Read and check a results file."""
    return read_results(json.loads(Path(path).read_text(encoding="utf-8")))
