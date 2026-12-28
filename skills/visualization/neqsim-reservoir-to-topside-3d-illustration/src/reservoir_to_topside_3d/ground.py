"""The ground: a block cut open along the well, with the reservoir, the seabed and the sea.

Behind the cut the overburden is solid, and the cut face shows the layers and the fluids. In
front of the cut only the reservoir is left: its solid base and its see-through top.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
from subsea_3d_illustration import mesh as m
from subsea_3d_illustration.mesh import Mesh, hex_color
from subsea_3d_illustration.render import MATERIALS
from subsea_3d_illustration.scene import Scene, SceneObject

from .frame import Frame, round_factor
from .structure import Reservoir
from .well import Well

#: Fluid colours follow the usual reservoir convention: gas red, oil green, water blue.
FLUID_COLORS = {
    "gas": hex_color("#E0604C"),
    "oil": hex_color("#4C9A57"),
    "water": hex_color("#6FA6D6"),
}
BARRIER_COLOR = hex_color("#6D6A6C")
#: Reservoir rock outside the described area, where no fluid is claimed.
OUTSIDE_COLOR = np.array(hex_color("#CDB88D"))
STRATA_COLORS = tuple(
    hex_color(code) for code in ("#D3BC8C", "#BFA276", "#A98B68", "#93795F", "#756658")
)
BASEMENT_COLOR = hex_color("#6B5F57")
SEABED_COLOR = hex_color("#CDBF95")
WATER_COLOR = hex_color("#4FA3C7")

#: Overburden boundaries as fractions of the depth between the seabed and the reservoir top.
_STRATA = (0.0, 0.16, 0.36, 0.58, 0.80, 1.0)

# The top of the reservoir in front of the cut is see-through. The subsea skill keeps its
# materials in one table, and a new entry is all the renderer and the exporters need.
MATERIALS.setdefault(
    "horizon", {"specular": 0.15, "shininess": 20.0, "alpha": 0.34, "layer": "glass"}
)


@dataclass(frozen=True)
class Block:
    """Horizontal limits of the drawn block, in display metres."""

    x0: float
    x1: float
    front: float
    back: float


def _smooth_step(value) -> np.ndarray:
    value = np.clip(value, 0.0, 1.0)
    return value * value * (3.0 - 2.0 * value)


class Cut:
    """The surface where the ground is cut open: ``y`` as a function of ``x`` and depth.

    It follows the well sideways, so the well lies in the face at every depth. Near the host it
    moves towards the viewer when the host would otherwise stand outside the block.
    """

    def __init__(self, frame: Frame, well: Well, host: np.ndarray, footprint: float):
        _, lateral = frame.plan(well.path[:, 0], well.path[:, 1])
        depth = np.maximum.accumulate(well.path[:, 2])
        keep = np.concatenate([[True], np.diff(depth) > 1e-6])
        self.depth, self.lateral = depth[keep], lateral[keep]
        self.host_x = float(host[0])
        self.bulge = max(0.0, float(np.max(lateral)) + footprint - float(host[1]))

    def __call__(self, x, depth) -> np.ndarray:
        base = np.interp(depth, self.depth, self.lateral)
        toward_host = np.asarray(x, dtype=float) / self.host_x
        return base - self.bulge * _smooth_step((toward_host - 0.35) / 0.4)


def _wall(
    point: Callable[[np.ndarray, np.ndarray], tuple[np.ndarray, np.ndarray]],
    along: np.ndarray,
    bands: Sequence[tuple[np.ndarray, np.ndarray, Sequence[float]]],
    normal: Sequence[float],
    frame: Frame,
    rows: int = 4,
) -> Mesh:
    """Upright surface made of coloured bands between two depths at each position ``along`` it.

    Each band is its own strip of triangles. A contact is therefore a sharp, flat edge and not a
    colour that fades over a grid cell.
    """
    parts = []
    count = len(along)
    share = np.linspace(0.0, 1.0, rows + 1)[:, None]
    for upper, lower, color in bands:
        upper = np.broadcast_to(np.asarray(upper, dtype=float), (count,))
        lower = np.maximum(
            np.broadcast_to(np.asarray(lower, dtype=float), count), upper
        )
        present = (lower - upper) > 1e-6
        if not present.any():
            continue
        depth = upper + share * (lower - upper)
        x, y = point(np.broadcast_to(along, depth.shape), depth)
        vertices = np.stack([x, y, frame.z(depth)], axis=-1).reshape(-1, 3)
        index = np.arange((rows + 1) * count).reshape(rows + 1, count)
        a, b = index[:-1, :-1], index[:-1, 1:]
        c, d = index[1:, :-1], index[1:, 1:]
        drawn = np.broadcast_to(present[:-1] | present[1:], a.shape)
        faces = np.vstack(
            [
                np.column_stack([a[drawn], b[drawn], d[drawn]]),
                np.column_stack([a[drawn], d[drawn], c[drawn]]),
            ]
        )
        parts.append(
            Mesh(
                vertices,
                np.tile(np.asarray(normal, dtype=float), (len(vertices), 1)),
                faces,
                np.tile(np.asarray(color, dtype=float), (len(vertices), 1)),
            )
        )
    return Mesh.merge(parts) if parts else Mesh.empty()


def distance_inside(reservoir: Reservoir, east, north) -> np.ndarray:
    """Distance to the edge of the rectangle given for the reservoir, positive inside it."""
    azimuth = math.radians(reservoir.long_axis_azimuth_deg)
    d_east = np.asarray(east) - reservoir.center[0]
    d_north = np.asarray(north) - reservoir.center[1]
    along = d_east * math.sin(azimuth) + d_north * math.cos(azimuth)
    across = d_east * math.cos(azimuth) - d_north * math.sin(azimuth)
    return np.minimum(
        0.5 * reservoir.length_m - np.abs(along),
        0.5 * reservoir.width_m - np.abs(across),
    )


def _rock_color(fluid: str) -> np.ndarray:
    """Fluid colour mixed with a little rock colour, so that it reads as filled rock."""
    return 0.86 * np.asarray(FLUID_COLORS[fluid]) + 0.14 * OUTSIDE_COLOR


def _reservoir_bands(reservoir: Reservoir, east, north) -> list:
    """Coloured bands of the reservoir section, split by layer and by fluid contact."""
    surfaces = reservoir.boundaries(east, north)
    inside = distance_inside(reservoir, east, north) >= 0.0
    bands = []
    for layer, upper, lower in zip(reservoir.layers, surfaces[:-1], surfaces[1:]):
        if layer.kind == "barrier":
            bands.append((upper, lower, BARRIER_COLOR))
            continue
        for fluid, top, base in reservoir.fluid_intervals():
            start = np.clip(upper, top, base)
            stop = np.clip(lower, top, base)
            color = _rock_color(fluid)
            if fluid == "water":
                bands.append((start, stop, color))
                continue
            # Hydrocarbons are only drawn where the specification describes the reservoir.
            bands.append((start, np.where(inside, stop, start), color))
            bands.append((start, np.where(inside, start, stop), OUTSIDE_COLOR))
    return bands


def _strata_bands(top: np.ndarray, seabed: float, reference: float) -> list:
    """Schematic overburden layers that bend more and more like the reservoir with depth."""
    surfaces = [
        seabed + share * (reference - seabed) + share**2 * (top - reference)
        for share in _STRATA
    ]
    return [
        (upper, lower, color)
        for upper, lower, color in zip(surfaces[:-1], surfaces[1:], STRATA_COLORS)
    ]


def add_ground(
    scene: Scene,
    frame: Frame,
    reservoir: Reservoir,
    block: Block,
    cut: Cut,
    seabed: float,
    floor: float,
) -> None:
    """Add the cut block of ground, the reservoir section and the water."""
    x = np.linspace(block.x0, block.x1, 181)
    reference = float(np.mean(reservoir.top_depth(*frame.to_map(x, np.zeros_like(x)))))

    def add(name, owner, kind, mesh, material) -> None:
        scene.objects.append(SceneObject(name, owner, kind, mesh, material, False))

    # Cut face, back wall and the two sides, each from the seabed to the floor of the block.
    def face(s, depth):
        return s, cut(s, depth)

    middle = cut(x, np.full_like(x, reference))
    sections = [("Section", face, x, frame.to_map(x, middle), (0.0, -1.0, 0.0))]
    sections.append(
        (
            "Back",
            lambda s, depth: (s, np.full(np.shape(s), block.back)),
            x,
            frame.to_map(x, np.full_like(x, block.back)),
            (0.0, 1.0, 0.0),
        )
    )
    share = np.linspace(0.0, 1.0, 81)
    for name, side, normal in (
        ("Left", block.x0, (-1.0, 0.0, 0.0)),
        ("Right", block.x1, (1.0, 0.0, 0.0)),
    ):

        def end(s, depth, side=side):
            start = cut(np.full(np.shape(s), side), depth)
            return np.full(np.shape(s), side), start + s * (block.back - start)

        start = float(cut(side, reference))
        y = start + share * (block.back - start)
        sections.append(
            (name, end, share, frame.to_map(np.full_like(y, side), y), normal)
        )
    for name, point, along, (east, north), normal in sections:
        surfaces = reservoir.boundaries(east, north)
        strata = _strata_bands(surfaces[0], seabed, reference)
        add(
            f"{name} overburden",
            "Overburden",
            "soil",
            _wall(point, along, strata, normal, frame),
            "soil",
        )
        add(
            f"{name} reservoir",
            "Reservoir rock",
            "reservoir",
            _wall(
                point, along, _reservoir_bands(reservoir, east, north), normal, frame
            ),
            "soil",
        )
        base = [(surfaces[-1], np.full_like(surfaces[-1], floor), BASEMENT_COLOR)]
        add(
            f"{name} underburden",
            "Underburden",
            "soil",
            _wall(point, along, base, normal, frame),
            "soil",
        )

    # In front of the cut: the solid base of the reservoir and its see-through top.
    columns = np.linspace(block.x0, block.x1, 121)
    grid_x = np.broadcast_to(columns, (61, len(columns)))
    rear = cut(columns, np.full_like(columns, reference))
    grid_y = block.front + np.linspace(0.0, 1.0, 61)[:, None] * (rear - block.front)
    east, north = frame.to_map(grid_x, grid_y)
    surfaces = reservoir.boundaries(east, north)
    base_color = np.tile(np.asarray(BASEMENT_COLOR) * 1.18, (*grid_x.shape, 1))
    add(
        "Front base",
        "Underburden",
        "soil",
        _sheet(grid_x, grid_y, frame.z(surfaces[-1]), base_color),
        "soil",
    )
    edge_east, edge_north = frame.to_map(columns, np.full_like(columns, block.front))
    edge = reservoir.boundaries(edge_east, edge_north)[-1]
    add(
        "Front underburden",
        "Underburden",
        "soil",
        _wall(
            lambda s, depth: (s, np.full(np.shape(s), block.front)),
            columns,
            [(edge, np.full_like(edge, floor), BASEMENT_COLOR)],
            (0.0, -1.0, 0.0),
            frame,
        ),
        "soil",
    )
    for name, side, normal in (
        ("Left front", block.x0, (-1.0, 0.0, 0.0)),
        ("Right front", block.x1, (1.0, 0.0, 0.0)),
    ):
        y = np.linspace(block.front, float(cut(side, reference)), 41)
        lower = reservoir.boundaries(*frame.to_map(np.full_like(y, side), y))[-1]
        add(
            f"{name} underburden",
            "Underburden",
            "soil",
            _wall(
                lambda s, depth, side=side: (np.full(np.shape(s), side), s),
                y,
                [(lower, np.full_like(lower, floor), BASEMENT_COLOR)],
                normal,
                frame,
            ),
            "soil",
        )
    palette = np.array([_rock_color(fluid) for fluid in reservoir.fluids])
    colors = palette[reservoir.fluid_index(surfaces[0])]
    # Fade over one grid cell, which keeps the edge of the area straight at any angle.
    cell = (block.x1 - block.x0) / (len(columns) - 1)
    share = np.clip(0.5 + distance_inside(reservoir, east, north) / cell, 0.0, 1.0)
    if "water" in reservoir.fluids:
        share[reservoir.fluid_index(surfaces[0]) == len(reservoir.fluids) - 1] = 1.0
    colors = share[..., None] * colors + (1.0 - share[..., None]) * OUTSIDE_COLOR
    add(
        "Reservoir top",
        "Reservoir top",
        "reservoir",
        _sheet(grid_x, grid_y, frame.z(surfaces[0]), colors),
        "horizon",
    )
    lines = _contours(reservoir, frame, grid_x, grid_y, surfaces[0], block)
    if lines is not None:
        add("Depth contours", "Reservoir top", "reservoir", lines, "line")

    # Seabed and water behind the cut.
    rear = cut(columns, np.full_like(columns, seabed))
    depth_y = np.linspace(0.0, 1.0, 21)[:, None]
    sea_y = rear + depth_y * (block.back - rear)
    sea_x = np.broadcast_to(columns, sea_y.shape)
    flat = np.ones_like(sea_y)
    add(
        "Seabed",
        "Seabed",
        "seabed",
        _sheet(
            sea_x,
            sea_y,
            flat * frame.z(seabed),
            np.tile(np.asarray(SEABED_COLOR), (*sea_y.shape, 1)),
        ),
        "seabed" if frame.flowline_factor == 1.0 else "soil",
    )
    parts = [
        _sheet(
            sea_x,
            sea_y,
            0.0 * flat,
            np.tile(np.asarray(WATER_COLOR), (*sea_y.shape, 1)),
        )
    ]
    for _, point, along, _, normal in sections:
        band = [(0.0, seabed, WATER_COLOR)]
        parts.append(_wall(point, along, band, normal, frame, rows=1))
    add("Sea", "Sea", "water", Mesh.merge(parts), "water")


def _sheet(x: np.ndarray, y: np.ndarray, z: np.ndarray, colors: np.ndarray) -> Mesh:
    """Surface through a structured grid of points."""
    vertices = np.stack([x, y, z], axis=-1).reshape(-1, 3)
    index = np.arange(x.size).reshape(x.shape)
    a, b = index[:-1, :-1].ravel(), index[:-1, 1:].ravel()
    c, d = index[1:, :-1].ravel(), index[1:, 1:].ravel()
    faces = np.vstack([np.column_stack([a, b, d]), np.column_stack([a, d, c])])
    return Mesh(
        vertices, m.smooth_normals(vertices, faces), faces, colors.reshape(-1, 3)
    )


def _contours(
    reservoir: Reservoir,
    frame: Frame,
    x: np.ndarray,
    y: np.ndarray,
    top: np.ndarray,
    block: Block,
) -> Mesh | None:
    """Depth contours on the reservoir top, with the fluid contacts drawn heavier."""
    from contourpy import contour_generator

    low, high = float(top.min()), float(top.max())
    if high - low < 1.0:
        return None
    step = round_factor((high - low) / 6.0)
    radius = 0.0007 * (block.x1 - block.x0)
    generator = contour_generator(x=x, y=y, z=top)
    levels = [
        (depth, radius, (0.25, 0.22, 0.2))
        for depth in np.arange(math.ceil(low / step) * step, high, step)
    ]
    levels += [
        (depth, 2.4 * radius, (1.0, 1.0, 1.0)) for _, depth in reservoir.contacts
    ]
    parts = []
    for depth, size, color in levels:
        for line in generator.lines(depth):
            if len(line) < 2 or m.polyline_length(line) < 20.0 * radius:
                continue
            height = np.full(len(line), float(frame.z(depth)) + size)
            path = m.resample(np.column_stack([line, height]), 12.0 * radius)
            parts.append(m.tube(path, size, color, 6))
    return Mesh.merge(parts) if parts else None
