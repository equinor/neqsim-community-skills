"""The joined scene: reservoir, well, wellhead, flowline, riser, host and separator.

``build_scene`` lays out the picture, cuts the ground open along the well (see ``ground``), places
the equipment and puts the calculated results on it.

Meshes, the wellhead, the platform and the renderer come from ``neqsim-subsea-3d-illustration``.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from subsea_3d_illustration import equipment as eq
from subsea_3d_illustration import mesh as m
from subsea_3d_illustration.mesh import Mesh, hex_color
from subsea_3d_illustration.scene import Label, Scene, SceneObject

from .frame import Frame, round_factor, zone_factors
from .ground import FLUID_COLORS, Block, Cut, add_ground, distance_inside
from .results import NODES, QUANTITIES, Results
from .structure import Reservoir, finite, positive, reservoir_from_spec
from .vessel import separator_meshes
from .well import Well, well_from_spec

PLAIN_PIPE = hex_color("#C9CED3")

#: The drawn part that each result point sits on. The quality check looks for these parts.
NODE_PARTS = {
    "Reservoir": "Reservoir rock",
    "Bottom hole": "Well",
    "Wellhead": "Wellhead tree",
    "After choke": "Flowline",
    "Separator inlet": "Riser",
}

NODE_TITLES = {
    "reservoir": "Reservoir",
    "bottom_hole": "Bottom hole",
    "wellhead": "Wellhead",
    "after_choke": "After choke",
    "separator_inlet": "Separator inlet",
}


@dataclass
class SystemScene:
    """The drawable scene and what is needed to frame, caption and check it."""

    scene: Scene
    frame: Frame
    reservoir: Reservoir
    well: Well
    results: Results | None
    quantity: str | None
    value_range: tuple[float, float] | None
    span: float
    notes: list[str] = field(default_factory=list)
    focus_points: dict[str, np.ndarray] = field(default_factory=dict)


def _unit(vector) -> np.ndarray:
    vector = np.asarray(vector, dtype=float)
    return vector / np.linalg.norm(vector)


def _choose_x_axis(well: Well, host_offset: np.ndarray) -> tuple[float, float]:
    """Plan direction shown from left to right.

    The picture is cut along the well, so the axis follows the well. Turning the axis half way
    round looks at the same cut from the other side; the side is chosen that puts the host behind
    the cut, where it does not hide the well.
    """
    offset = well.path[-1, :2] - well.path[0, :2]
    reach = float(np.linalg.norm(offset))
    axis = _unit(offset if reach > 50.0 else host_offset)
    behind = -axis[1] * host_offset[0] + axis[0] * host_offset[1]
    sideways = float(axis @ host_offset)
    in_line = abs(behind) < 0.05 * float(np.linalg.norm(host_offset))
    if (in_line and sideways < 0.0) or (not in_line and behind < 0.0):
        axis = -axis
    return float(axis[0]), float(axis[1])


def _value_range(results: Results, quantity: str) -> tuple[float, float]:
    """Round limits that cover the quantity in both pipes."""
    values = np.concatenate(
        [
            profile.values[quantity]
            for profile in (results.well, results.flowline)
            if profile is not None and quantity in profile.values
        ]
    )
    low, high = float(values.min()), float(values.max())
    if high - low < 1e-9:
        return low - 0.5, high + 0.5
    step = round_factor((high - low) / 5.0)
    return math.floor(low / step) * step, math.ceil(high / step) * step


def pipe_colors(values, value_range: tuple[float, float]) -> np.ndarray:
    """Colours of calculated values on the scale shown in the picture's colour bar."""
    from matplotlib import colormaps

    low, high = value_range
    share = (np.asarray(values, dtype=float) - low) / (high - low)
    return colormaps["plasma"](np.clip(share, 0.0, 1.0))[..., :3]


def _place(
    assembly: eq.Assembly, scale: float, angle: float, offset: np.ndarray
) -> tuple[dict[str, Mesh], Callable[[Sequence[float]], np.ndarray]]:
    """Scale, turn and move an assembly; also return the same mapping for single points."""
    rotation = m.rotation_z(angle)
    parts = {
        material: mesh.scaled(scale).transformed(rotation, offset)
        for material, mesh in assembly.merged().items()
    }
    return parts, lambda point: rotation @ (np.asarray(point) * scale) + offset


def _well_objects(
    scene: Scene,
    system: SystemScene,
    path: np.ndarray,
    radius: float,
) -> None:
    """Add the well tube in its result colours, casing shoes, packer and perforations."""
    well, results = system.well, system.results
    colors: Any = PLAIN_PIPE
    quantity = system.quantity
    if results and results.well and quantity in results.well.values:
        values = np.interp(
            well.md, results.well.position, results.well.values[quantity]
        )
        colors = pipe_colors(values, system.value_range)
    scene.objects.append(
        SceneObject(
            "Well", "Well", "well", m.tube(path, radius, colors, 14), "line", False
        )
    )

    def on_path(md: float) -> tuple[np.ndarray, np.ndarray]:
        at = np.array([np.interp(md, well.md, path[:, axis]) for axis in range(3)])
        index = int(np.clip(np.searchsorted(well.md, md), 1, len(path) - 1))
        return at, _unit(path[index] - path[index - 1])

    hardware = []
    for _, md in well.casing_shoes:
        at, along = on_path(md)
        hardware.append(
            m.member(
                at - 2.2 * radius * along,
                at + 1.2 * radius * along,
                1.35 * radius,
                eq.STEEL_DARK,
                16,
                2.1 * radius,
            )
        )
    if well.packer_md_m is not None:
        at, along = on_path(well.packer_md_m)
        hardware.append(
            m.member(
                at - 1.6 * radius * along,
                at + 1.6 * radius * along,
                1.75 * radius,
                eq.BLACK,
                16,
            )
        )
    for top, base in well.perforations:
        start, _ = on_path(top)
        stop, _ = on_path(base)
        shots = int(np.clip(np.linalg.norm(stop - start) / (2.2 * radius), 3, 24))
        for md in np.linspace(top, base, shots):
            at, along = on_path(md)
            # Shots lie in the plane of the picture, square to the well, on both sides of it.
            aside = _unit(np.cross(along, (0.0, 1.0, 0.0)))
            for sign in (-1.0, 1.0):
                hardware.append(
                    m.member(
                        at + sign * 0.8 * radius * aside,
                        at + sign * 3.8 * radius * aside,
                        0.5 * radius,
                        eq.BLACK,
                        8,
                        0.08 * radius,
                    )
                )
    if hardware:
        scene.objects.append(
            SceneObject(
                "Completion", "Completion", "well", Mesh.merge(hardware), "steel", False
            )
        )


def _flowline_path(
    hub: np.ndarray,
    route: np.ndarray,
    base: np.ndarray,
    inlet: np.ndarray,
    seabed_z: float,
    radius: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Flowline along the seabed and riser up to the separator, as two joined paths."""
    lift = seabed_z + 1.1 * radius
    first = route[0] if len(route) else base[:2]
    heading = _unit(first - hub[:2])
    touch = hub[:2] + heading * max(6.0 * radius, 2.5 * (hub[2] - lift))
    ground = [np.append(point, lift) for point in (touch, *route)]
    corner = np.array([base[0], base[1], lift])
    points = [hub, *ground, corner]
    flowline = m.resample(m.fillet(points, 14.0 * radius, 8), 2.5 * radius)
    above = np.array([base[0], base[1], inlet[2]])
    riser = m.resample(m.fillet([corner, above, inlet], 4.0 * radius, 8), 2.0 * radius)
    return flowline, riser


def build_scene(
    spec: Mapping[str, Any],
    results: Results | None = None,
    color_by: str = "pressure_bara",
) -> SystemScene:
    """Build the whole system from a specification and, when given, its checked results.

    ``color_by`` picks the calculated quantity that colours the well, flowline and riser. Without
    results the pipes are grey and the labels only name the points.
    """
    if color_by not in QUANTITIES:
        raise ValueError(f"color_by must be one of {tuple(QUANTITIES)}")
    seabed = positive(spec, "water_depth_m")
    reservoir = reservoir_from_spec(spec.get("reservoir", {}))
    well = well_from_spec(spec.get("well", {}), seabed)
    host_spec = dict(spec.get("host", {}))
    if host_spec.get("type", "platform") != "platform":
        raise ValueError("host type must be 'platform'; other hosts are not drawn yet")
    wellhead = well.path[0, :2]
    host_offset = np.array([finite(host_spec, "x"), finite(host_spec, "y")]) - wellhead
    distance = float(np.linalg.norm(host_offset))
    if distance < 0.25 * reservoir.length_m:
        raise ValueError(
            "The host must be at least a quarter of the reservoir length away from the "
            "wellhead; wells drilled from the platform are not drawn yet"
        )

    for interval in well.perforations:
        ends = well.at(interval)
        surfaces = reservoir.boundaries(ends[:, 0], ends[:, 1])
        if np.any(ends[:, 2] < surfaces[0]) or np.any(ends[:, 2] > surfaces[-1]):
            raise ValueError(
                f"The perforations at {interval[0]:g}-{interval[1]:g} m are not inside "
                "the reservoir"
            )

    notes = [
        "Overburden layers are schematic",
        "lines bend where the vertical scale changes",
    ]
    if reservoir.kind == "tilted":
        notes.append("the up-dip seal is not described and not drawn")

    # Horizontal layout. A long flowline is shortened so that the reservoir stays readable.
    factor = spec.get("flowline_scale", "auto")
    if factor == "auto":
        factor = min(1.0, round_factor(1.2 * reservoir.length_m / distance))
    else:
        factor = positive({"flowline_scale": factor}, "flowline_scale")
    axis = _choose_x_axis(well, host_offset)
    origin = (float(wellhead[0]), float(wellhead[1]))
    plan = Frame(
        origin,
        axis,
        factor,
        (0.0, 1.0, 2.0, 3.0),
        dict.fromkeys(("water", "overburden", "reservoir"), 1.0),
    )
    corners_x, corners_y = plan.plan(*reservoir.corners().T)
    host = np.array(plan.surface_plan(*(wellhead + host_offset)), dtype=float)
    low = min(corners_x.min(), host[0], 0.0)
    high = max(corners_x.max(), host[0], 0.0)
    span = float(high - low) * 1.16
    host_scale = 0.13 * span / 70.0
    footprint = 36.0 * host_scale
    front = -min(0.30 * span, max(0.16 * span, -float(corners_y.min())))
    block = Block(
        x0=float(low) - 0.05 * span,
        x1=max(float(high) + 0.05 * span, float(host[0]) + 0.085 * span),
        front=front - max(0.0, footprint - float(host[1])),
        back=max(
            float(host[1]) + footprint, 0.55 * float(corners_y.max()), 0.12 * span
        ),
    )

    # Depth range of the reservoir inside the block sets the limits of the vertical zones.
    sample_x, sample_y = np.meshgrid(
        np.linspace(block.x0, block.x1, 60), np.linspace(block.front, block.back, 40)
    )
    surfaces = reservoir.boundaries(*plan.to_map(sample_x, sample_y))
    shallow, deep = float(surfaces[0].min()), float(surfaces[-1].max())
    zone_top = shallow - 0.06 * (deep - shallow)
    if zone_top <= seabed:
        raise ValueError("The reservoir top reaches the seabed inside the drawn block")
    well_end = float(well.path[:, 2].max())
    floor = max(deep, well_end) + 0.22 * (deep - zone_top)
    if well_end < shallow:
        raise ValueError("The well does not reach the reservoir")
    knots = (0.0, seabed, zone_top, floor)
    frame = Frame(
        origin,
        axis,
        factor,
        knots,
        zone_factors(spec.get("vertical_scale", "auto"), knots, block.x1 - block.x0),
    )
    cut = Cut(frame, well, host, footprint)

    scene = Scene(
        # Zero switches off the renderer's tint for equipment under water. That tint is meant
        # for a seabed at the bottom of the picture and would turn the ground below it blue.
        water_depth_m=0.0,
        extent=(block.x0, block.x1, block.front, block.back),
        title=str(spec.get("title", "Reservoir to topside")),
    )
    system = SystemScene(
        scene=scene,
        frame=frame,
        reservoir=reservoir,
        well=well,
        results=results,
        quantity=None,
        value_range=None,
        span=block.x1 - block.x0,
        notes=notes,
    )
    if results is not None:
        _check_against_spec(results, well, notes, distance)
        profiles = [p for p in (results.well, results.flowline) if p is not None]
        if any(color_by in p.values for p in profiles):
            system.quantity = color_by
            system.value_range = _value_range(results, color_by)

    add_ground(scene, frame, reservoir, block, cut, seabed, floor)
    _equipment(system, spec, host_spec, host, host_scale, cut, seabed)
    return system


def _check_against_spec(
    results: Results, well: Well, notes: list[str], distance: float
) -> None:
    """Results and geometry must describe the same well and roughly the same flowline."""
    if results.well is not None:
        end = float(results.well.position[-1])
        if results.well.position[0] != 0.0:
            raise ValueError("The well profile must start at the wellhead, md_m = 0")
        if end > 1.01 * well.total_depth_md:
            raise ValueError(
                f"The well profile ends at {end:g} m but the survey ends at "
                f"{well.total_depth_md:g} m"
            )
    if results.riser_start_m is not None:
        calculated = results.riser_start_m
        if abs(calculated - distance) > 0.1 * distance:
            notes.append(
                f"flowline calculated as {calculated / 1000.0:.1f} km, "
                f"{distance / 1000.0:.1f} km apart on the map"
            )


def _equipment(
    system: SystemScene,
    spec: Mapping[str, Any],
    host_spec: Mapping[str, Any],
    host: np.ndarray,
    host_scale: float,
    cut: Cut,
    seabed: float,
) -> None:
    """Add the well, wellhead, flowline, riser, platform, separator and result labels."""
    scene, frame, well = system.scene, system.frame, system.well
    results, span = system.results, system.span
    seabed_z = float(frame.z(seabed))
    pipe = 0.0030 * span

    x, y = frame.plan(well.path[:, 0], well.path[:, 1])
    well_path = np.column_stack([x, y, frame.z(well.path[:, 2])])
    _well_objects(scene, system, well_path, 1.15 * pipe)

    # Wellhead: turned so that its flowline hub points along the first part of the route.
    route = np.array(
        [
            frame.surface_plan(*point)
            for point in dict(spec.get("flowline", {})).get("via", [])
        ],
        dtype=float,
    ).reshape(-1, 2)
    toward = route[0] if len(route) else host
    tree = eq.xmas_tree()
    tree_scale = 0.030 * span / 4.2
    hub = np.asarray(tree.hubs["flowline"], dtype=float)
    angle = math.degrees(math.atan2(toward[1], toward[0]) - math.atan2(hub[1], hub[0]))
    pad = 0.006 * span
    parts, on_tree = _place(
        tree, tree_scale, angle, np.array([0.0, 0.0, seabed_z + pad])
    )
    # The pad carries the half of the wellhead that stands in front of the cut.
    parts["matte"] = Mesh.merge(
        [
            *([parts["matte"]] if "matte" in parts else []),
            m.box(
                (0.045 * span, 0.045 * span, 2.0 * pad),
                (0.0, 0.0, seabed_z),
                eq.CONCRETE,
            ),
        ]
    )
    for material, mesh in parts.items():
        scene.objects.append(
            SceneObject(
                f"Tree|{material}", "Wellhead tree", "xmas_tree", mesh, material
            )
        )

    # Platform with the separator on top of its module.
    platform = eq.jacket_platform(-seabed_z / host_scale)
    offset = np.array([host[0], host[1], 0.0])
    parts, on_host = _place(platform, host_scale, 0.0, offset)
    for material, mesh in parts.items():
        scene.objects.append(
            SceneObject(f"Platform|{material}", "Platform", "platform", mesh, material)
        )
    vessel = dict(host_spec.get("separator", {}))
    diameter = positive(vessel, "inside_diameter_m", 3.0)
    length = positive(vessel, "tan_tan_length_m", 9.0)
    level = positive(vessel, "liquid_level_m", 0.5 * diameter)
    interface = positive(vessel, "interface_level_m", 0.45 * level)
    if not interface < level < diameter:
        raise ValueError("Separator levels must satisfy interface < liquid < diameter")
    if "liquid_level_m" not in vessel:
        system.notes.append("separator size and levels are schematic")
    colors = {
        "oil": FLUID_COLORS["oil"],
        "water": FLUID_COLORS["water"],
        "shell": hex_color("#D5DADF"),
    }
    mesh, inlet_x, outlet_x = separator_meshes(
        diameter, length, level, interface, colors
    )
    size = 40.0 * host_scale / (outlet_x - inlet_x)
    # Deck and module heights follow the proportions that jacket_platform gives them.
    roof = 24.0 + 1.25 * 0.16 * 70.0
    seat = on_host((0.12 * 70.0, -6.0, roof + 0.3 * diameter * size / host_scale))
    middle = 0.5 * (inlet_x + outlet_x) * size
    vessel_offset = seat - np.array([middle, 0.0, 0.0])
    scene.objects.append(
        SceneObject(
            "Inlet separator",
            "Inlet separator",
            "separator",
            mesh.scaled(size).translated(vessel_offset),
            "painted",
            False,
        )
    )
    inlet = vessel_offset + np.array([inlet_x, 0.0, 0.5 * diameter]) * size

    base = on_host((-0.19 * 70.0, -34.0, 0.0))
    flowline, riser = _flowline_path(on_tree(hub), route, base, inlet, seabed_z, pipe)
    for name, path in (("Flowline", flowline), ("Riser", riser)):
        colors = _line_colors(system, name, path)
        scene.objects.append(
            SceneObject(name, name, "flowline", m.tube(path, pipe, colors, 12), "line")
        )

    # Result points, placed just in front of the part that they belong to.
    bottom_md = (
        min(float(results.well.position[-1]), well.total_depth_md)
        if results and results.well
        else well.total_depth_md
    )
    # A well may continue below the reservoir, where the picture shows solid ground. The point
    # then sits where the well leaves the reservoir, the deepest part that can be seen.
    base = system.reservoir.boundaries(well.path[:, 0], well.path[:, 1])[-1]
    below = np.flatnonzero((well.path[:, 2] > base) & (well.md < bottom_md))
    if len(below):
        first = below[0]
        gap = (base - well.path[:, 2])[first - 1 : first + 1]
        bottom_md = float(np.interp(0.0, -gap, well.md[first - 1 : first + 1]))
        system.notes.append("the well continues below the reservoir, out of sight")
    bottom = np.array(
        [np.interp(bottom_md, well.md, well_path[:, column]) for column in range(3)]
    )
    anchors = {
        "reservoir": _reservoir_anchor(system, cut, bottom[0]),
        "bottom_hole": bottom - (0.0, 1.2 * pipe, 0.0),
        "wellhead": on_tree(tree.hubs["top"]) + (0.0, 0.0, 0.2 * pipe),
        "after_choke": _after_choke_anchor(flowline, span) + (0.0, 0.0, 1.05 * pipe),
        # The riser arrives from the front, so this point sits on top of the pipe.
        "separator_inlet": inlet + (0.0, 0.0, 1.05 * pipe),
    }
    for node in NODES:
        title = NODE_TITLES[node]
        text = title if results is None else f"{title}\n{results.label(node)}"
        scene.labels.append(Label(text, anchors[node], title, "node"))
        scene.kinds[title] = "node"
    _contact_labels(system, cut)

    lows, highs = zip(
        *[item.mesh.bounds() for item in scene.objects if item.owner == "Platform"]
    )
    host_box = _box_points(np.min(lows, axis=0), np.max(highs, axis=0))
    near = 0.06 * span
    system.focus_points = {
        "system": np.vstack(
            [
                scene.points(["Seabed", "Sea", "Underburden"], 3000),
                host_box,
            ]
        ),
        "wellhead": _box_points(
            np.array([-near, -near, seabed_z - 1.1 * near]),
            np.array([1.4 * near, near, seabed_z + 0.8 * near]),
        ),
        "topside": _box_points(
            on_host((-35.0, -34.0, 6.0)), on_host((35.0, 22.0, roof + 16.0))
        ),
        "flowline": np.vstack([flowline, riser, host_box]),
        "reservoir": _reservoir_focus(system, bottom),
    }


def _distance_along(path: np.ndarray) -> np.ndarray:
    """Distance from the first point of a path to each of its points."""
    steps = np.linalg.norm(np.diff(path, axis=0), axis=1)
    return np.concatenate([[0.0], np.cumsum(steps)])


def _after_choke_anchor(flowline: np.ndarray, span: float) -> np.ndarray:
    """Point early on the flowline, clear of the wellhead as seen by the viewer.

    A flowline that runs straight away from the viewer starts behind the wellhead, so the point
    then moves further along it.
    """
    heading = _unit(flowline[-1, :2] - flowline[0, :2])
    clear = (0.035 + 0.16 * max(0.0, float(heading[1])) ** 4) * span
    along = _distance_along(flowline)
    return np.array([np.interp(clear, along, flowline[:, axis]) for axis in range(3)])


def _line_colors(system: SystemScene, name: str, path: np.ndarray) -> Any:
    """Result colours along the drawn flowline or riser.

    The drawn length differs from the real one, so each part is matched by the share of its own
    length: the flowline up to ``riser_start_m``, the riser from there to the separator.
    """
    results = system.results
    if (
        results is None
        or results.flowline is None
        or system.quantity not in results.flowline.values
    ):
        return PLAIN_PIPE
    along = _distance_along(path)
    share = along / along[-1]
    position = results.flowline.position
    start, stop = position[0], results.riser_start_m
    if name == "Riser":
        start, stop = results.riser_start_m, position[-1]
    values = np.interp(
        start + share * (stop - start),
        position,
        results.flowline.values[system.quantity],
    )
    return pipe_colors(values, system.value_range)


def _box_points(low: np.ndarray, high: np.ndarray) -> np.ndarray:
    return np.array(
        [
            [x, y, z]
            for x in (low[0], high[0])
            for y in (low[1], high[1])
            for z in (low[2], high[2])
        ]
    )


def _section(system: SystemScene, cut: Cut) -> tuple[np.ndarray, ...]:
    """Positions along the cut face and the layer boundaries there."""
    x0, x1 = system.scene.extent[:2]
    x = np.linspace(x0, x1, 801)
    reference = float(
        np.mean(system.reservoir.top_depth(*system.frame.to_map(x, 0 * x)))
    )
    y = cut(x, np.full_like(x, reference))
    east, north = system.frame.to_map(x, y)
    surfaces = np.array(system.reservoir.boundaries(east, north))
    return x, y, surfaces, distance_inside(system.reservoir, east, north) >= 0.0


def _reservoir_anchor(system: SystemScene, cut: Cut, well_x: float) -> np.ndarray:
    """A point on the cut face beside the well, in the fluid that the well is open to.

    Without perforations, or when they are in water, the lightest fluid is used.
    """
    x, _, surfaces, inside = _section(system, cut)
    reservoir, clear = system.reservoir, 0.05 * system.span
    intervals = reservoir.fluid_intervals()
    _, top, base = intervals[0]
    if system.well.perforations:
        middle = system.well.at(np.mean(system.well.perforations[0]))
        fluid, *limits = intervals[int(reservoir.fluid_index(middle[2]))]
        if fluid != "water":
            top, base = limits
    best = None
    for number, layer in enumerate(reservoir.layers):
        if layer.kind == "barrier":
            continue
        upper = np.clip(surfaces[number], top, base)
        lower = np.clip(surfaces[number + 1], top, base)
        # Prefer a thick interval close to the well, but not behind the well itself.
        gap = np.abs(x - well_x)
        score = np.where(inside, lower - upper, 0.0) * np.exp(-gap / (4.0 * clear))
        score[gap < clear] = 0.0
        index = int(np.argmax(score))
        if score[index] > 0.0 and (best is None or score[index] > best[0]):
            best = (score[index], x[index], 0.5 * (upper[index] + lower[index]))
    if best is None:
        raise ValueError("The cut along the well shows no hydrocarbon-bearing rock")
    _, at, depth = best
    return np.array(
        [at, float(cut(at, depth)) - 0.002 * system.span, float(system.frame.z(depth))]
    )


def _contact_labels(system: SystemScene, cut: Cut) -> None:
    """Name each fluid contact on the cut face, close to the edge of the accumulation."""
    x, _, surfaces, inside = _section(system, cut)
    for name, depth in system.reservoir.contacts:
        # A little inside the edge, where there is rock of both fluids to point at.
        inset = 0.25 * system.reservoir.gross_thickness_m
        crossed = inside & (surfaces[0] + inset < depth) & (surfaces[-1] > depth)
        if not crossed.any():
            continue
        at = float(x[crossed][-1])
        anchor = np.array(
            [
                at,
                float(cut(at, depth)) - 0.002 * system.span,
                float(system.frame.z(depth)),
            ]
        )
        text = f"{name} {depth:,.0f} m".replace(",", " ")
        system.scene.labels.append(Label(text, anchor, name, "contact"))
        system.scene.kinds[name] = "contact"


def _reservoir_focus(system: SystemScene, bottom: np.ndarray) -> np.ndarray:
    """Points that frame the reservoir: its described area, top and base."""
    east, north = system.reservoir.corners().T
    x, y = system.frame.plan(east, north)
    # The outer flanks carry no information, so the view may leave some of them out.
    x = np.clip(0.8 * x + 0.2 * x.mean(), *system.scene.extent[:2])
    y = np.clip(0.8 * y, system.scene.extent[2], 0.0)
    top = system.frame.knots_depth[2]
    upper = np.column_stack([x, y, np.full(4, float(system.frame.z(top)))])
    base = system.reservoir.boundaries(east, north)[-1]
    lower = np.column_stack([x, y, system.frame.z(base)])
    above = bottom + (0.0, 0.0, 0.09 * system.span)
    return np.vstack([upper, lower, bottom, above])
