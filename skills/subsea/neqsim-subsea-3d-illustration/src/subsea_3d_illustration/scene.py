"""Build a 3-D illustration scene of a subsea production system from a plain specification.

The specification is a JSON-compatible dictionary so that an agent can assemble it from NeqSim
equipment and mechanical-design results, from a field-layout node list, or by hand::

    spec = {
        "water_depth_m": 350.0,
        "equipment": [
            {"name": "FPSO", "type": "fpso", "x": 0.0, "y": 0.0},
            {"name": "M1", "type": "manifold", "x": 3000.0, "y": 400.0, "group": "DC-1"},
            {"name": "W1", "type": "xmas_tree", "x": 3030.0, "y": 430.0, "group": "DC-1"},
        ],
        "lines": [
            {"type": "jumper", "from": "W1.flowline", "to": "M1.slot1"},
            {"type": "flowline", "from": "M1.export", "to": "FPSO"},
        ],
    }
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from . import equipment as eq
from . import mesh as m
from .mesh import Mesh
from .render import Camera

HOST_TYPES = ("fpso", "platform", "host")
EQUIPMENT_TYPES = (
    "xmas_tree",
    "manifold",
    "template",
    "plet",
    "plem",
    "booster",
    "uta",
    "fpso",
    "platform",
)
LINE_TYPES = ("flowline", "jumper", "umbilical", "riser")
_ALIASES = {
    "tree": "xmas_tree",
    "well": "xmas_tree",
    "subsea_tree": "xmas_tree",
    "christmas_tree": "xmas_tree",
    "subsea_manifold": "manifold",
    "pump": "booster",
    "subsea_booster": "booster",
    "host": "fpso",
    "jacket": "platform",
    "riser_base": "plet",
    "tie_in": "plet",
    "umbilical_termination": "uta",
}
_DEFAULT_HUB = {
    "xmas_tree": "flowline",
    "manifold": "export",
    "template": "export",
    "plet": "hub",
    "plem": "hub",
    "booster": "outlet",
    "uta": "lead",
    "fpso": "turret",
    "platform": "turret",
}


@dataclass
class SceneObject:
    """One drawable part: a mesh with a material, owned by a named piece of equipment."""

    name: str
    owner: str
    kind: str
    mesh: Mesh
    material: str = "painted"
    cast_shadow: bool = True


@dataclass
class Label:
    """Call-out text attached to a world-space anchor point."""

    text: str
    anchor: np.ndarray
    owner: str
    kind: str


@dataclass
class Scene:
    """Drawable objects plus the metadata needed to frame, label and caption a picture."""

    objects: list[SceneObject] = field(default_factory=list)
    labels: list[Label] = field(default_factory=list)
    water_depth_m: float = 0.0
    extent: tuple[float, float, float, float] = (0.0, 1.0, 0.0, 1.0)
    equipment_scale: float = 1.0
    spacing_scale: float = 1.0
    host_scale: float = 1.0
    services: list[str] = field(default_factory=list)
    title: str = ""
    hubs: dict[str, np.ndarray] = field(default_factory=dict)
    kinds: dict[str, str] = field(default_factory=dict)
    part_labels: list[Label] = field(default_factory=list)

    def owners(self, kinds: Sequence[str] | None = None) -> list[str]:
        """Names of the equipment and lines in the scene, optionally filtered by kind."""
        return [
            owner
            for owner, kind in self.kinds.items()
            if kinds is None or kind in kinds
        ]

    def bounds(
        self, owners: Sequence[str] | None = None
    ) -> tuple[np.ndarray, np.ndarray]:
        """Axis-aligned bounds of the named owners (default: everything except the backdrop)."""
        selected = [
            item.mesh
            for item in self.objects
            if (owners is None and item.kind not in ("water", "soil", "seabed"))
            or (owners is not None and item.owner in owners)
        ]
        if not selected:
            raise ValueError("No scene objects match the requested owners")
        lows, highs = zip(*[mesh.bounds() for mesh in selected])
        return np.min(lows, axis=0), np.max(highs, axis=0)

    def points(self, owners: Sequence[str], limit: int = 6000) -> np.ndarray:
        """Vertices of the named owners, thinned to about ``limit`` points, for view fitting."""
        selected = [item.mesh.vertices for item in self.objects if item.owner in owners]
        selected = [vertices for vertices in selected if len(vertices)]
        if not selected:
            raise ValueError("No scene objects match the requested owners")
        vertices = np.vstack(selected)
        return vertices[:: max(len(vertices) // limit, 1)]

    def triangle_count(self) -> int:
        """Total number of triangles in the scene."""
        return sum(item.mesh.triangle_count for item in self.objects)

    def camera(
        self,
        view: str = "overview",
        focus: Sequence[str] | None = None,
        azimuth_deg: float | None = None,
        elevation_deg: float | None = None,
        zoom: float = 1.0,
        aspect: float = 1.6,
        fov_deg: float = 32.0,
    ) -> Camera:
        """Return a framed camera for a named view.

        ``overview`` looks at the whole field from above the sea surface, ``seabed`` frames all
        subsea equipment from inside the water column, and ``detail`` frames the owners given in
        ``focus``. ``azimuth_deg`` is the compass-style direction the camera looks from, measured
        counter-clockwise from ``+x``.
        """
        if view not in ("overview", "seabed", "detail"):
            raise ValueError("view must be 'overview', 'seabed' or 'detail'")
        if view == "overview":
            xmin, xmax, ymin, ymax = self.extent
            low, high = self.bounds()
            low = np.array([xmin, ymin, -self.water_depth_m])
            high = np.array([xmax, ymax, max(high[2], 0.0)])
            azimuth = -62.0 if azimuth_deg is None else azimuth_deg
            elevation = 27.0 if elevation_deg is None else elevation_deg
        else:
            if view == "detail" and not focus:
                raise ValueError("The detail view needs a focus list")
            owners = (
                list(focus)
                if focus
                else self.owners(
                    (
                        "xmas_tree",
                        "manifold",
                        "template",
                        "plet",
                        "plem",
                        "booster",
                        "uta",
                        "jumper",
                    )
                )
            )
            azimuth = -58.0 if azimuth_deg is None else azimuth_deg
            elevation = 20.0 if elevation_deg is None else elevation_deg
            # Fit the real geometry, not its bounding box: the empty box corners nearest the
            # camera would otherwise push the equipment into the top of the frame.
            return fit_camera(
                self.points(owners),
                azimuth,
                elevation,
                fov_deg,
                aspect,
                margin=0.09,
                zoom=zoom,
            )
        corners = np.array(
            [
                [x, y, z]
                for x in (low[0], high[0])
                for y in (low[1], high[1])
                for z in (low[2], high[2])
            ]
        )
        return fit_camera(
            corners, azimuth, elevation, fov_deg, aspect, margin=0.035, zoom=zoom
        )


def fit_camera(
    points: np.ndarray,
    azimuth_deg: float,
    elevation_deg: float,
    fov_deg: float = 32.0,
    aspect: float = 1.6,
    margin: float = 0.07,
    zoom: float = 1.0,
) -> Camera:
    """Place a perspective camera so that all ``points`` fit the frame with a margin."""
    points = np.asarray(points, dtype=float).reshape(-1, 3)
    azimuth, elevation = math.radians(azimuth_deg), math.radians(elevation_deg)
    direction = np.array(
        [
            math.cos(elevation) * math.cos(azimuth),
            math.cos(elevation) * math.sin(azimuth),
            math.sin(elevation),
        ]
    )
    target = (points.min(axis=0) + points.max(axis=0)) / 2.0
    radius = max(
        float(np.linalg.norm(points.max(axis=0) - points.min(axis=0))) / 2.0, 1e-6
    )
    height, width = 1000.0, 1000.0 * aspect
    distance = radius
    for _ in range(3):
        low, high = radius * 0.05, radius * 60.0
        for _ in range(48):
            distance = 0.5 * (low + high)
            camera = Camera(target + direction * distance, target, fov_deg)
            pixels, depth = camera.project(points, width, height)
            inside = (
                np.all(depth > 0.0)
                and np.all(pixels[:, 0] >= margin * width)
                and np.all(pixels[:, 0] <= (1.0 - margin) * width)
                and np.all(pixels[:, 1] >= margin * height)
                and np.all(pixels[:, 1] <= (1.0 - margin) * height)
            )
            if inside:
                high = distance
            else:
                low = distance
        distance = high
        camera = Camera(target + direction * distance, target, fov_deg)
        pixels, depth = camera.project(points, width, height)
        _, right, up, _ = camera.basis()
        shift_x = (pixels[:, 0].min() + pixels[:, 0].max()) / 2.0 - width / 2.0
        shift_y = (pixels[:, 1].min() + pixels[:, 1].max()) / 2.0 - height / 2.0
        scale = float(np.mean(depth)) / camera.focal(height)
        target = target + right * shift_x * scale - up * shift_y * scale
    return Camera(target + direction * distance / max(zoom, 1e-6), target, fov_deg)


class _Terrain:
    """Smooth, deterministic seabed surface ``z(x, y)``."""

    def __init__(
        self,
        depth: float,
        origin: Sequence[float],
        span: float,
        options: Mapping[str, Any],
    ):
        self.depth = depth
        self.origin = np.asarray(origin, dtype=float)
        self.slope_x = float(options.get("slope_x", 0.0))
        self.slope_y = float(options.get("slope_y", 0.0))
        self.relief = float(options.get("relief_m", min(0.012 * span, 0.04 * depth)))
        self.wavelength = max(float(options.get("wavelength_m", 0.55 * span)), 1e-6)

    def height(self, x, y):
        """Seabed elevation (negative below the sea surface) at horizontal positions."""
        x = np.asarray(x, dtype=float) - self.origin[0]
        y = np.asarray(y, dtype=float) - self.origin[1]
        k = 2.0 * math.pi / self.wavelength
        relief = 0.55 * np.sin(k * x + 0.7) * np.cos(0.8 * k * y - 0.4)
        relief = relief + 0.3 * np.sin(1.9 * k * (0.6 * x + 0.8 * y) + 1.9)
        relief = relief + 0.15 * np.cos(3.1 * k * (0.9 * x - 0.4 * y) + 0.3)
        return (
            -(self.depth + self.slope_x * x + self.slope_y * y) + self.relief * relief
        )


def _canonical_type(text: str) -> str:
    key = str(text).strip().lower().replace("-", "_").replace(" ", "_")
    return _ALIASES.get(key, key)


def _number(item: Mapping[str, Any], key: str, default: float) -> float:
    value = item.get(key, default)
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        raise ValueError(f"{item.get('name', 'item')}: {key} must be a finite number")
    return float(value)


def _build_equipment(
    kind: str, item: Mapping[str, Any], water_depth: float
) -> eq.Assembly:
    """Create the local-frame assembly for one specification entry."""
    if kind == "xmas_tree":
        return eq.xmas_tree(
            _number(item, "height_m", 4.2),
            _number(item, "footprint_m", 4.0),
            str(item.get("tree_type", "horizontal")),
        )
    if kind == "manifold":
        return eq.manifold(
            _number(item, "length_m", 12.0),
            _number(item, "width_m", 8.0),
            _number(item, "height_m", 5.0),
            int(item.get("slots", 4)),
            _number(item, "header_diameter_m", 0.3),
            str(item.get("foundation", "suction_anchor")),
            bool(item.get("protection", True)),
        )
    if kind == "template":
        return eq.template(
            _number(item, "length_m", 26.0),
            _number(item, "width_m", 20.0),
            _number(item, "height_m", 11.0),
            int(item.get("slots", 4)),
            item.get("wells"),
            _number(item, "tree_height_m", 4.2),
            _number(item, "tree_footprint_m", 4.0),
            _number(item, "header_diameter_m", 0.3),
        )
    if kind in ("plet", "plem"):
        return eq.plet(
            _number(item, "length_m", 7.0 if kind == "plet" else 10.0),
            _number(item, "width_m", 4.5 if kind == "plet" else 7.0),
            _number(item, "height_m", 3.0),
            _number(item, "pipe_diameter_m", 0.32),
            int(item.get("hubs", 1 if kind == "plet" else 2)),
            bool(item.get("valve", True)),
        )
    if kind == "booster":
        return eq.booster(
            _number(item, "length_m", 9.0),
            _number(item, "width_m", 7.0),
            _number(item, "height_m", 8.0),
            int(item.get("pumps", 2)),
        )
    if kind == "uta":
        return eq.umbilical_termination(
            _number(item, "length_m", 4.0),
            _number(item, "width_m", 2.6),
            _number(item, "height_m", 2.4),
        )
    if kind == "fpso":
        return eq.fpso(
            _number(item, "length_m", 270.0),
            _number(item, "beam_m", 48.0),
            _number(item, "hull_depth_m", 27.0),
            _number(item, "draft_m", 16.0),
        )
    if kind == "platform":
        return eq.jacket_platform(
            water_depth,
            _number(item, "length_m", 70.0),
            _number(item, "width_m", 45.0),
            _number(item, "deck_elevation_m", 24.0),
        )
    raise ValueError(
        f"Unknown equipment type {kind!r}; expected one of {EQUIPMENT_TYPES}"
    )


def _seabed_mesh(
    terrain: _Terrain, extent, refine: list[tuple[float, float, float]]
) -> Mesh:
    """Seabed surface with extra grid lines around equipment clusters."""
    xmin, xmax, ymin, ymax = extent

    def axis(low: float, high: float, index: int) -> np.ndarray:
        values = [np.linspace(low, high, 64)]
        for cluster in refine:
            center, radius = cluster[index], cluster[2]
            values.append(np.linspace(center - 1.6 * radius, center + 1.6 * radius, 22))
        merged = np.unique(np.clip(np.concatenate(values), low, high))
        step = (high - low) / 4000.0
        keep = np.concatenate([[True], np.diff(merged) > step])
        return merged[keep]

    x_values, y_values = axis(xmin, xmax, 0), axis(ymin, ymax, 1)
    grid_x, grid_y = np.meshgrid(x_values, y_values)
    heights = terrain.height(grid_x, grid_y)
    span = max(xmax - xmin, ymax - ymin)
    k = 2.0 * math.pi / span
    mottling = (
        0.5
        + 0.22 * np.sin(11.0 * k * grid_x + 2.0 * np.sin(7.0 * k * grid_y))
        + 0.18 * np.cos(17.0 * k * grid_y + 1.3)
        + 0.1 * np.sin(29.0 * k * (grid_x + 0.6 * grid_y))
    )
    relief = (heights - heights.min()) / max(float(np.ptp(heights)), 1e-9)
    shade = 0.86 + 0.1 * mottling + 0.08 * relief
    base = np.array([0.86, 0.77, 0.58])
    colors = np.clip(shade[..., None] * base, 0.0, 1.0)
    return m.heightfield(x_values, y_values, heights, colors)


def _block_walls(
    terrain: _Terrain, extent, bottom: float, top: float | None, colors
) -> Mesh:
    """Vertical curtain around the scene edge: soil below the seabed or water above it."""
    xmin, xmax, ymin, ymax = extent
    count = 48
    edges = [
        (np.linspace(xmin, xmax, count), np.full(count, ymin)),
        (np.full(count, xmax), np.linspace(ymin, ymax, count)),
        (np.linspace(xmax, xmin, count), np.full(count, ymax)),
        (np.full(count, xmin), np.linspace(ymax, ymin, count)),
    ]
    parts = []
    for x_edge, y_edge in edges:
        seabed = terrain.height(x_edge, y_edge)
        upper = seabed if top is None else np.full(count, top)
        lower = np.full(count, bottom) if top is None else seabed
        vertices = np.concatenate(
            [
                np.column_stack([x_edge, y_edge, upper]),
                np.column_stack([x_edge, y_edge, lower]),
            ]
        )
        faces = []
        for index in range(count - 1):
            faces.append([index, index + 1, count + index + 1])
            faces.append([index, count + index + 1, count + index])
        along = np.array([x_edge[-1] - x_edge[0], y_edge[-1] - y_edge[0], 0.0])
        normal = np.cross(along, [0.0, 0.0, 1.0])
        normal = normal / np.linalg.norm(normal)
        vertex_colors = np.concatenate(
            [np.tile(colors[0], (count, 1)), np.tile(colors[1], (count, 1))]
        )
        parts.append(
            Mesh(vertices, np.tile(normal, (2 * count, 1)), faces, vertex_colors)
        )
    return Mesh.merge(parts)


def _clip_to_extent(points: np.ndarray, extent) -> np.ndarray:
    """Keep the leading part of a plan-view polyline that lies inside the scene extent."""
    xmin, xmax, ymin, ymax = extent
    result = [points[0]]
    for start, end in itertools.pairwise(points):
        fraction = 1.0
        for axis, low, high in ((0, xmin, xmax), (1, ymin, ymax)):
            delta = end[axis] - start[axis]
            if delta > 0 and end[axis] > high:
                fraction = min(fraction, (high - start[axis]) / delta)
            if delta < 0 and end[axis] < low:
                fraction = min(fraction, (low - start[axis]) / delta)
        result.append(start + max(fraction, 0.0) * (end - start))
        if fraction < 1.0:
            break
    return np.asarray(result)


def _auto_scales(
    position: Mapping[str, np.ndarray],
    radius: Mapping[str, float],
    groups: Mapping[str, list[str]],
    hosts: Sequence[str],
) -> tuple[float, float, float]:
    """Choose enlargement factors that keep equipment readable without overlaps.

    Returns ``(equipment_scale, spacing_scale, host_scale)``: seabed equipment is enlarged by
    the first factor, the distances inside a group by the second and surface hosts by the third.
    """
    points = np.asarray(list(position.values()))
    span = float(max(np.ptp(points[:, 0]), np.ptp(points[:, 1]), 1.0))
    seabed = [name for members in groups.values() for name in members]
    if not seabed:
        return 1.0, 1.0, 1.0
    anchors = {
        group: np.mean([position[name] for name in members], axis=0)
        for group, members in groups.items()
    }
    reach = {
        group: max(
            float(np.linalg.norm(position[name] - anchors[group])) + radius[name]
            for name in members
        )
        for group, members in groups.items()
    }
    clusters = [group for group, members in groups.items() if len(members) > 1]
    spacing = 1.0
    if clusters:
        spacing = 0.21 * span / max(reach[group] for group in clusters)
        for index, first in enumerate(clusters):
            for second in clusters[index + 1 :]:
                gap = float(np.linalg.norm(anchors[first] - anchors[second]))
                spacing = min(spacing, gap / (1.2 * (reach[first] + reach[second])))
        spacing = max(spacing, 1.0)
    size = 0.042 * span / float(np.median([radius[name] for name in seabed]))
    for members in groups.values():
        for index, first in enumerate(members):
            for second in members[index + 1 :]:
                gap = float(np.linalg.norm(position[first] - position[second]))
                size = min(
                    size, spacing * gap / (0.95 * (radius[first] + radius[second]))
                )
    singles = [members[0] for members in groups.values() if len(members) == 1]
    for name in singles:
        others = [
            float(np.linalg.norm(position[name] - position[other]))
            for other in position
            if other != name
        ]
        if others:
            size = min(size, 0.35 * min(others) / radius[name])
    size = max(size, 1.0)
    host = 1.0
    if hosts:
        host = float(
            np.clip(0.26 * span / max(radius[name] * 2.0 for name in hosts), 1.0, 4.0)
        )
    return float(size), float(min(spacing, size)), host


def build_subsea_scene(
    spec: Mapping[str, Any],
    equipment_scale: float | str = 1.0,
    spacing_scale: float | None = None,
    host_scale: float | None = None,
    only_group: str | None = None,
    line_radius_m: float | None = None,
    margin_fraction: float = 0.16,
) -> Scene:
    """Turn a scene specification into meshes, hubs, labels and a framed extent.

    ``equipment_scale`` enlarges seabed equipment so that it stays readable in a
    kilometre-scale field overview and ``spacing_scale`` enlarges the distances inside each
    equipment ``group`` about the group centre. ``equipment_scale='auto'`` picks both (and the
    host scale) from the layout; ``1.0`` gives a true-scale scene. ``only_group`` keeps one
    equipment group (a drill centre) for a true-scale close-up; lines that leave the group are
    cut at the scene edge. The factors used are stored on the returned scene so that every
    picture can state them.
    """
    auto = isinstance(equipment_scale, str)
    if auto and equipment_scale != "auto":
        raise ValueError("equipment_scale must be a positive number or 'auto'")
    if not auto and (not math.isfinite(equipment_scale) or equipment_scale <= 0.0):
        raise ValueError("equipment_scale must be positive")
    water_depth = (
        _number(spec, "water_depth_m", float("nan"))
        if "water_depth_m" in spec
        else None
    )
    if water_depth is None or water_depth <= 0.0:
        raise ValueError("The specification needs a positive water_depth_m")
    entries = list(spec.get("equipment", []))
    if not entries:
        raise ValueError("The specification lists no equipment")
    names = [str(entry.get("name", "")) for entry in entries]
    if any(not name for name in names) or len(set(names)) != len(names):
        raise ValueError("Every equipment entry needs a unique name")

    kinds = {
        str(entry["name"]): _canonical_type(entry.get("type", "")) for entry in entries
    }
    position = {
        str(entry["name"]): np.array(
            [_number(entry, "x", 0.0), _number(entry, "y", 0.0)]
        )
        for entry in entries
    }
    groups: dict[str, list[str]] = {}
    for entry in entries:
        if kinds[str(entry["name"])] not in HOST_TYPES:
            groups.setdefault(str(entry.get("group", entry["name"])), []).append(
                str(entry["name"])
            )
    if only_group is not None and only_group not in groups:
        raise ValueError(f"Unknown group {only_group!r}; available: {sorted(groups)}")
    anchor = {
        group: np.mean([position[name] for name in members], axis=0)
        for group, members in groups.items()
    }
    group_of = {name: group for group, members in groups.items() for name in members}
    included = [
        str(entry["name"])
        for entry in entries
        if only_group is None or group_of.get(str(entry["name"])) == only_group
    ]

    # Local assemblies, enlargement factors and the horizontal extent of the picture.
    assemblies = {}
    true_radius = {}
    for entry in entries:
        name = str(entry["name"])
        assembly = _build_equipment(kinds[name], entry, water_depth)
        low, high = Mesh.merge(assembly.merged().values()).bounds()
        true_radius[name] = float(np.linalg.norm((high - low)[:2])) / 2.0
        if name in included:
            assemblies[name] = assembly
    hosts = [name for name in names if kinds[name] in HOST_TYPES]
    if auto:
        equipment_scale, auto_spacing, auto_host = _auto_scales(
            position, true_radius, groups, hosts
        )
        spacing_scale = auto_spacing if spacing_scale is None else spacing_scale
        host_scale = auto_host if host_scale is None else host_scale
    spacing_scale = equipment_scale if spacing_scale is None else float(spacing_scale)
    host_scale = min(equipment_scale, 3.0) if host_scale is None else float(host_scale)
    if spacing_scale <= 0.0 or host_scale <= 0.0:
        raise ValueError("spacing_scale and host_scale must be positive")

    def display_xy(name: str) -> np.ndarray:
        if name in group_of:
            center = anchor[group_of[name]]
            return center + spacing_scale * (position[name] - center)
        return position[name]

    raw = np.asarray(list(position.values()))
    raw_span = float(max(np.ptp(raw[:, 0]), np.ptp(raw[:, 1]), 1.0))

    def scale_of(name: str) -> float:
        """Enlargement of one piece of equipment (large structures are enlarged less)."""
        if kinds[name] == "platform":
            return 1.0
        if kinds[name] in HOST_TYPES:
            return host_scale
        if not auto:
            return float(equipment_scale)
        return float(
            max(min(equipment_scale, 0.085 * raw_span / true_radius[name]), 1.0)
        )

    radii = {name: scale_of(name) * true_radius[name] for name in assemblies}
    xy_points = [display_xy(name) for name in included]
    reach = [radii[name] for name in included]
    lines = [dict(line) for line in spec.get("lines", [])]
    for line in lines:
        for waypoint in line.get("via", []) if only_group is None else []:
            xy_points.append(np.asarray(waypoint, dtype=float)[:2])
            reach.append(0.0)
    for name in included:
        if kinds[name] == "fpso" and only_group is None:
            mooring = float(
                dict(entries[names.index(name)]).get(
                    "mooring_radius_m", 1.5 * water_depth + 0.5 * radii[name]
                )
            )
            reach[included.index(name)] = max(reach[included.index(name)], mooring)
    xy_points = np.asarray(xy_points)
    reach = np.asarray(reach)
    low = (xy_points - reach[:, None]).min(axis=0)
    high = (xy_points + reach[:, None]).max(axis=0)
    span = float(max(high - low))
    margin = margin_fraction * span if only_group is None else 1.6 * span
    extent = (low[0] - margin, high[0] + margin, low[1] - margin, high[1] + margin)
    span = max(extent[1] - extent[0], extent[3] - extent[2])
    terrain = _Terrain(
        water_depth,
        ((extent[0] + extent[1]) / 2.0, (extent[2] + extent[3]) / 2.0),
        span,
        spec.get("seabed", {}),
    )

    scene = Scene(
        water_depth_m=water_depth,
        extent=extent,
        equipment_scale=float(equipment_scale),
        spacing_scale=float(spacing_scale),
        host_scale=float(host_scale),
        title=str(spec.get("title", "")),
    )
    refine = [
        (float(display_xy(name)[0]), float(display_xy(name)[1]), radii[name])
        for name in included
        if kinds[name] not in HOST_TYPES
    ]
    scene.objects.append(
        SceneObject(
            "Seabed",
            "Seabed",
            "seabed",
            _seabed_mesh(terrain, extent, refine),
            "seabed",
            False,
        )
    )
    if only_group is None:
        floor = (
            -water_depth
            - terrain.relief
            - 0.07 * span
            - abs(terrain.slope_x) * span
            - abs(terrain.slope_y) * span
        )
        soil = _block_walls(
            terrain,
            extent,
            floor,
            None,
            (np.array([0.56, 0.46, 0.33]), np.array([0.3, 0.24, 0.18])),
        )
        scene.objects.append(
            SceneObject("Seabed block", "Seabed", "soil", soil, "soil", False)
        )
        water_color = np.array([0.20, 0.52, 0.72])
        x_values = np.linspace(extent[0], extent[1], 14)
        y_values = np.linspace(extent[2], extent[3], 14)
        surface = m.heightfield(
            x_values, y_values, np.zeros((14, 14)), np.tile(water_color, (14 * 14, 1))
        )
        walls = _block_walls(
            terrain, extent, 0.0, 0.0, (water_color, water_color * 0.8)
        )
        scene.objects.append(
            SceneObject(
                "Sea surface",
                "Sea",
                "water",
                Mesh.merge([surface, walls]),
                "water",
                False,
            )
        )

    # Place equipment.
    for entry in entries:
        name = str(entry["name"])
        if name not in included:
            continue
        kind = kinds[name]
        is_host = kind in HOST_TYPES
        scale = scale_of(name)
        xy = display_xy(name)
        heading = _number(entry, "heading_deg", 0.0)
        rotation = m.rotation_z(heading)
        assembly = assemblies[name]
        base_z = 0.0
        if not is_host:
            # Seat the structure on the highest seabed point under its footprint, so that an
            # undulating seabed never swallows part of a mudmat.
            bounds = [mesh.bounds() for mesh in assembly.merged().values()]
            low = np.min([b[0] for b in bounds], axis=0) * scale
            high = np.max([b[1] for b in bounds], axis=0) * scale
            grid = np.array(
                [
                    [x, y, 0.0]
                    for x in np.linspace(low[0], high[0], 5)
                    for y in np.linspace(low[1], high[1], 5)
                ]
            )
            footprint = grid @ rotation.T
            base_z = float(
                np.max(terrain.height(xy[0] + footprint[:, 0], xy[1] + footprint[:, 1]))
            )
        offset = np.array([xy[0], xy[1], base_z])
        for material, mesh in assembly.merged().items():
            placed = mesh.scaled(scale).transformed(rotation, offset)
            suffix = "" if material == "painted" else f"|{material}"
            scene.objects.append(
                SceneObject(name + suffix, name, kind, placed, material, not is_host)
            )
        for hub_name, point in assembly.hubs.items():
            scene.hubs[f"{name}.{hub_name}"] = rotation @ (point * scale) + offset
        for part, points in assembly.callouts.items():
            for point in points:
                scene.part_labels.append(
                    Label(part, rotation @ (point * scale) + offset, name, "part")
                )
        scene.kinds[name] = kind
        text = str(entry.get("label", name))
        if text:
            scene.labels.append(
                Label(text, scene.hubs[f"{name}.top"].copy(), name, kind)
            )
        if (
            kind == "fpso"
            and only_group is None
            and int(entry.get("mooring_lines", 9)) > 0
        ):
            count = int(entry.get("mooring_lines", 9))
            radius = float(
                entry.get("mooring_radius_m", 1.5 * water_depth + 0.5 * radii[name])
            )
            turret = scene.hubs[f"{name}.turret"]
            bundles = 3 if count >= 6 else count
            per_bundle = max(count // bundles, 1)
            parts = []
            for bundle in range(bundles):
                for line_index in range(per_bundle):
                    spread = (line_index - (per_bundle - 1) / 2.0) * 7.0
                    angle = math.radians(
                        heading + 60.0 + 360.0 * bundle / bundles + spread
                    )
                    foot_xy = turret[:2] + radius * np.array(
                        [math.cos(angle), math.sin(angle)]
                    )
                    foot = np.array(
                        [
                            foot_xy[0],
                            foot_xy[1],
                            float(terrain.height(*foot_xy)) + 0.0006 * span,
                        ]
                    )
                    parts.append(
                        m.tube(
                            eq.catenary_path(turret, foot, 2.4),
                            0.0007 * span,
                            eq.STEEL_DARK,
                            6,
                        )
                    )
                    parts.append(
                        m.member(
                            foot - (0, 0, 0.004 * span),
                            foot + (0, 0, 0.0012 * span),
                            0.0022 * span,
                            eq.STEEL_DARK,
                            12,
                        )
                    )
            scene.objects.append(
                SceneObject(
                    f"{name} mooring", name, "mooring", Mesh.merge(parts), "line", False
                )
            )

    def resolve(reference, role: str) -> tuple[np.ndarray | None, str | None]:
        """Return the world point and owner for a line end given as a hub name or coordinates."""
        if isinstance(reference, (list, tuple)):
            xy = np.asarray(reference, dtype=float)[:2]
            return np.array([xy[0], xy[1], float(terrain.height(xy[0], xy[1]))]), None
        text = str(reference)
        owner, _, hub = text.partition(".")
        if owner not in kinds:
            raise ValueError(f"Line end {text!r} does not name a piece of equipment")
        if owner not in included:
            return None, owner
        if not hub:
            hub = _DEFAULT_HUB[kinds[owner]]
            if kinds[owner] in ("plet", "plem") and role == "flowline":
                hub = "pipe"
            if kinds[owner] == "uta" and role in ("umbilical", "flowline"):
                hub = "umbilical"
        key = f"{owner}.{hub}"
        if key not in scene.hubs:
            available = sorted(
                k.split(".", 1)[1] for k in scene.hubs if k.startswith(owner + ".")
            )
            raise ValueError(f"{owner} has no hub {hub!r}; available hubs: {available}")
        return scene.hubs[key], owner

    default_radius = line_radius_m
    if default_radius is None:
        default_radius = 0.0021 * span if equipment_scale > 1.0 else 0.0

    for index, line in enumerate(lines, start=1):
        kind = _canonical_type(line.get("type", "flowline"))
        if kind not in LINE_TYPES:
            raise ValueError(
                f"Unknown line type {kind!r}; expected one of {LINE_TYPES}"
            )
        service = str(
            line.get("service", "umbilical" if kind == "umbilical" else "production")
        )
        name = str(line.get("name", f"{kind.capitalize()} {index}"))
        if name in scene.kinds:
            raise ValueError(f"Duplicate line or equipment name {name!r}")
        start, start_owner = resolve(line.get("from"), kind)
        end, end_owner = resolve(line.get("to"), kind)
        if start is None and end is None:
            continue
        diameter = _number(
            line, "outer_diameter_m", 0.12 if kind == "umbilical" else 0.3
        )
        visual = max(
            0.5 * diameter * equipment_scale,
            default_radius * (0.62 if kind == "umbilical" else 1.0),
        )
        parts: list[Mesh] = []
        anchor_point = None
        if kind == "jumper":
            if start is None or end is None:
                continue
            local = (
                min(scale_of(owner) for owner in (start_owner, end_owner) if owner)
                if (start_owner or end_owner)
                else 1.0
            )
            radius = max(0.5 * diameter * local, 0.55 * default_radius)
            rise = _number(line, "rise_m", 3.0) * local
            seabed_z = float(
                min(terrain.height(start[0], start[1]), terrain.height(end[0], end[1]))
            )
            path = eq.jumper_path(
                start,
                end,
                str(line.get("style", "rigid_m")),
                rise,
                radius,
                seabed_z=seabed_z,
            )
            # Terrain can rise between the hubs. Raise interior samples locally
            # while retaining both hubs and the requested crown height.
            fractions = np.arange(4) / 4.0
            samples = (
                path[:-1, None, :]
                + fractions[None, :, None] * np.diff(path, axis=0)[:, None, :]
            )
            samples = np.vstack((samples.reshape(-1, 3), path[-1]))
            bed = terrain.height(samples[:, 0], samples[:, 1])
            penetration = bed - samples[:, 2]
            if np.any(penetration > 1e-8):
                blocked = (penetration > 1e-8) & (bed >= np.max(path[:, 2]))
                blocked[[0, -1]] = penetration[[0, -1]] > 1e-8
                if np.any(blocked):
                    depth = float(np.max(penetration[blocked]))
                    raise ValueError(
                        f"Jumper {name!r} centre line goes {depth:.3f} m below the seabed"
                    )
                clearance = np.minimum(radius, np.max(path[:, 2]) - bed[1:-1])
                samples[1:-1, 2] = np.maximum(samples[1:-1, 2], bed[1:-1] + clearance)
                path = samples
            parts.append(eq.line_mesh(path, radius, service, segments=12))
            for point in (start, end):
                parts.append(
                    m.member(
                        point, point + (0, 0, 3.2 * radius), 2.0 * radius, eq.ORANGE, 14
                    )
                )
            anchor_point = path[len(path) // 2]
        else:
            # Seabed route in plan view; missing ends are replaced by the far equipment position.
            host_end = None
            if (
                end_owner is not None
                and kinds[end_owner] in HOST_TYPES
                and end is not None
            ):
                host_end = end
            if (
                start_owner is not None
                and kinds[start_owner] in HOST_TYPES
                and start is not None
            ):
                start, end, start_owner, end_owner = end, start, end_owner, start_owner
                host_end = end
            first = start[:2] if start is not None else position[start_owner]
            last = end[:2] if end is not None else position[end_owner]
            waypoints = [
                np.asarray(point, dtype=float)[:2] for point in line.get("via", [])
            ]
            touchdown = None
            if host_end is not None or kind == "riser":
                host_name = end_owner if end_owner in radii else start_owner
                offset = _number(
                    line,
                    "riser_offset_m",
                    1.1 * water_depth + 0.35 * radii.get(host_name, 0.0),
                )
                approach = waypoints[-1] if waypoints else first
                direction = approach - last
                length = float(np.linalg.norm(direction))
                if length > 1e-6:
                    touchdown = last + direction / length * min(offset, 0.8 * length)
            plan = (
                [first] + waypoints + ([touchdown] if touchdown is not None else [last])
            )
            plan = np.asarray(plan)
            if (
                kind != "riser"
                and len(plan) >= 2
                and np.linalg.norm(plan[-1] - plan[0]) > 1e-6
            ):
                smooth = m.fillet(
                    np.column_stack([plan, np.zeros(len(plan))]), 0.06 * span, 8
                )[:, :2]
                if start is None or (end is None and host_end is None):
                    smooth = _clip_to_extent(
                        smooth if start is not None else smooth[::-1], extent
                    )
                route = m.resample(smooth, max(span / 260.0, 2.5 * visual))
                heights = terrain.height(route[:, 0], route[:, 1]) + 0.9 * visual
                path = np.column_stack([route, heights])
                ends = []
                if start is not None and start_owner is not None:
                    ends.append(start)
                if end is not None and host_end is None and end_owner is not None:
                    ends.append(end)
                for point in ends:
                    # Ease the line from the hub elevation down onto the seabed.
                    reach_length = max(
                        14.0 * visual,
                        2.0 * abs(point[2] - float(terrain.height(point[0], point[1]))),
                    )
                    blend = np.clip(
                        np.linalg.norm(path[:, :2] - point[:2], axis=1) / reach_length,
                        0.0,
                        1.0,
                    )
                    blend = blend * blend * (3.0 - 2.0 * blend)
                    path[:, 2] = point[2] + (path[:, 2] - point[2]) * blend
                parts.append(
                    eq.line_mesh(path, visual, service, banded=kind == "umbilical")
                )
                anchor_point = path[len(path) // 2] + (0, 0, visual)
            if touchdown is not None and host_end is not None:
                seabed_point = np.array(
                    [
                        touchdown[0],
                        touchdown[1],
                        float(terrain.height(*touchdown)) + 0.9 * visual,
                    ]
                )
                config = str(line.get("riser", "lazy_wave")).lower()
                if "wave" in config:
                    riser_path, buoyancy = eq.lazy_wave_path(
                        host_end, seabed_point, water_depth
                    )
                else:
                    riser_path, buoyancy = (
                        eq.catenary_path(host_end, seabed_point, 1.6),
                        None,
                    )
                parts.append(
                    eq.line_mesh(
                        riser_path,
                        visual,
                        service,
                        banded=kind == "umbilical",
                        buoyancy=buoyancy,
                    )
                )
                if anchor_point is None:
                    anchor_point = riser_path[len(riser_path) // 2]
        if not parts:
            continue
        on_seabed = kind != "riser"
        scene.objects.append(
            SceneObject(name, name, kind, Mesh.merge(parts), "line", on_seabed)
        )
        scene.kinds[name] = kind
        if service not in scene.services:
            scene.services.append(service)
        if line.get("label") and anchor_point is not None:
            scene.labels.append(
                Label(
                    str(line["label"]),
                    np.asarray(anchor_point, dtype=float),
                    name,
                    kind,
                )
            )
    return scene


def scene_from_layout(
    nodes: Sequence[Mapping[str, Any]],
    host_name: str,
    flowlines: Sequence[Sequence[str]] | None = None,
    umbilical: Sequence[Sequence[str]] | None = None,
    water_depth_m: float | None = None,
    host_type: str = "fpso",
) -> dict[str, Any]:
    """Convert a field-layout node list into a scene specification.

    ``nodes`` uses the same keys as the ``neqsim-subsea-layout-geometry`` skill (``name``, ``x``,
    ``y``, optional ``water_depth_m`` and ``kind``) with Cartesian coordinates in metres, so a
    layout that has been screened in plan view can be illustrated in 3-D without re-entering it.
    With no ``flowlines`` every node is tied back to the host.
    """
    kind_map = {
        "host": host_type,
        "well": "xmas_tree",
        "manifold": "manifold",
        "template": "template",
        "riser_base": "plet",
        "tie_in": "plet",
    }
    names = [str(node.get("name", "")) for node in nodes]
    if host_name not in names:
        raise ValueError(f"Host {host_name!r} is not in the node list")
    depths = [
        float(node["water_depth_m"]) for node in nodes if node.get("water_depth_m")
    ]
    if water_depth_m is None:
        if not depths:
            raise ValueError("Give water_depth_m or a water depth on at least one node")
        water_depth_m = float(np.mean(depths))
    equipment = []
    for node in nodes:
        name = str(node["name"])
        kind = (
            host_type
            if name == host_name
            else kind_map.get(str(node.get("kind", "well")).lower(), "xmas_tree")
        )
        equipment.append(
            {"name": name, "type": kind, "x": float(node["x"]), "y": float(node["y"])}
        )
    pairs = (
        list(flowlines)
        if flowlines
        else [(name, host_name) for name in names if name != host_name]
    )
    lines = [
        {"type": "flowline", "from": str(a), "to": str(b), "service": "production"}
        for a, b in pairs
    ]
    for a, b in umbilical or []:
        lines.append(
            {"type": "umbilical", "from": str(b), "to": str(a), "service": "umbilical"}
        )
    for line in lines:
        if line["from"] == host_name:
            line["from"], line["to"] = line["to"], line["from"]
    return {
        "water_depth_m": float(water_depth_m),
        "equipment": equipment,
        "lines": lines,
    }
