"""Parametric, recognisable 3-D models of subsea production equipment.

Every builder works in a local frame with the origin on the seabed below the equipment centre,
``z`` up and ``+x`` pointing at the outboard connection. Dimensions are metres at true scale and
come from the caller, normally from a NeqSim equipment or mechanical-design result. The models
are illustrations: proportions are representative, but no vendor detail is implied.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field

import numpy as np

from . import mesh as m
from .mesh import Mesh, hex_color

YELLOW = hex_color("#F2B01E")
YELLOW_DARK = hex_color("#C98A0E")
STEEL = hex_color("#A3ACB6")
STEEL_DARK = hex_color("#59636F")
WHITE = hex_color("#E8EBEE")
ORANGE = hex_color("#F0641E")
RED = hex_color("#C63A2F")
BLACK = hex_color("#262B31")
CONCRETE = hex_color("#B4AFA2")
HATCH = hex_color("#F7D774")
GREEN = hex_color("#2F7D5B")

#: Colour by line service, chosen to stay distinguishable for colour-blind readers.
SERVICE_COLORS = {
    "production": hex_color("#E4572E"),
    "gas": hex_color("#7BD389"),
    "gas_lift": hex_color("#7BD389"),
    "gas_injection": hex_color("#7BD389"),
    "water_injection": hex_color("#5BC0EB"),
    "umbilical": hex_color("#C879FF"),
    "service": hex_color("#F4F1DE"),
    "export": hex_color("#F2994A"),
    "power": hex_color("#F9E79F"),
}

SERVICE_LABELS = {
    "production": "Production flowline",
    "gas": "Gas line",
    "gas_lift": "Gas-lift line",
    "gas_injection": "Gas-injection line",
    "water_injection": "Water-injection line",
    "umbilical": "Control umbilical",
    "service": "Service line",
    "export": "Export line",
    "power": "Power cable",
}


@dataclass
class Assembly:
    """Meshes of one piece of equipment grouped by material, plus its connection points."""

    parts: dict[str, list[Mesh]] = field(default_factory=dict)
    hubs: dict[str, np.ndarray] = field(default_factory=dict)
    callouts: dict[str, list[np.ndarray]] = field(default_factory=dict)

    def add(self, material: str, *meshes: Mesh) -> None:
        """Add meshes that share a material."""
        self.parts.setdefault(material, []).extend(meshes)

    def hub(self, name: str, point) -> None:
        """Register a named connection point in local coordinates."""
        self.hubs[name] = np.asarray(point, dtype=float)

    def callout(self, text: str, *points) -> None:
        """Register a named component for part call-outs in close-up views.

        Several candidate points may be given (for example one per side); the illustration
        uses the one that is visible from the chosen camera.
        """
        self.callouts.setdefault(text, []).extend(
            np.asarray(point, dtype=float) for point in points
        )

    def merged(self) -> dict[str, Mesh]:
        """Return one mesh per material."""
        return {material: Mesh.merge(meshes) for material, meshes in self.parts.items()}

    def extend(
        self, other: Assembly, offset=(0.0, 0.0, 0.0), heading_deg: float = 0.0
    ) -> None:
        """Merge another assembly placed at ``offset`` with a heading."""
        for material, meshes in other.parts.items():
            self.add(
                material,
                *[item.rotated_z(heading_deg).translated(offset) for item in meshes],
            )


def _around(center, radius: float) -> list[tuple[float, float, float]]:
    """Candidate call-out points on four sides of a vertical component."""
    x, y, z = center
    return [
        (x + radius, y, z),
        (x - radius, y, z),
        (x, y + radius, z),
        (x, y - radius, z),
    ]


def _positive(name: str, value: float) -> float:
    if not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0.0:
        raise ValueError(f"{name} must be a positive, finite number")
    return float(value)


def _rect_frame(
    length: float, width: float, level: float, radius: float, color=YELLOW
) -> list[Mesh]:
    """Rectangular ring of tubular members at one elevation."""
    half_l, half_w = length / 2.0, width / 2.0
    corners = [
        (-half_l, -half_w),
        (half_l, -half_w),
        (half_l, half_w),
        (-half_l, half_w),
    ]
    return [
        m.member((*corners[i], level), (*corners[(i + 1) % 4], level), radius, color, 8)
        for i in range(4)
    ]


def _valve(center, size: float, axis=(0.0, 0.0, 1.0)) -> list[tuple[str, Mesh]]:
    """Valve block with a ROV-operable actuator along ``axis``."""
    center = np.asarray(center, dtype=float)
    axis = np.asarray(axis, dtype=float)
    return [
        ("painted", m.box((size, size, size), center, WHITE)),
        (
            "painted",
            m.member(
                center + axis * 0.5 * size,
                center + axis * 1.25 * size,
                0.3 * size,
                RED,
                10,
            ),
        ),
        (
            "painted",
            m.member(
                center + axis * 1.25 * size,
                center + axis * 1.42 * size,
                0.2 * size,
                ORANGE,
                10,
            ),
        ),
    ]


def _hub(assembly: Assembly, name: str, top, radius: float, height: float) -> None:
    """Vertical connection hub whose mating face is at ``top``."""
    top = np.asarray(top, dtype=float)
    assembly.add(
        "steel", m.member(top - (0.0, 0.0, height), top, radius, STEEL_DARK, 14)
    )
    assembly.add(
        "painted",
        m.member(top - (0.0, 0.0, 0.3 * height), top, 1.25 * radius, ORANGE, 14),
    )
    assembly.hub(name, top)


def xmas_tree(
    height: float = 4.2,
    footprint: float = 4.0,
    tree_type: str = "horizontal",
    with_frame: bool = True,
) -> Assembly:
    """Subsea Christmas tree on its wellhead with valve actuators, choke, SCM and ROV panel."""
    h, f = _positive("height", height), _positive("footprint", footprint)
    a = Assembly()
    a.add(
        "steel", m.member((0, 0, -0.25 * h), (0, 0, 0.2 * h), 0.11 * f, STEEL_DARK, 18)
    )
    a.add("steel", m.member((0, 0, 0.2 * h), (0, 0, 0.32 * h), 0.15 * f, STEEL, 18))
    a.add(
        "painted", m.member((0, 0, 0.3 * h), (0, 0, 0.4 * h), 0.17 * f, YELLOW_DARK, 18)
    )
    vertical = tree_type.lower().startswith("v")
    block_height = 0.42 * h if vertical else 0.3 * h
    block_z = 0.4 * h + block_height / 2.0
    a.add("painted", m.box((0.3 * f, 0.3 * f, block_height), (0, 0, block_z), WHITE))
    cap_z = 0.4 * h + block_height
    a.add(
        "painted",
        m.member((0, 0, cap_z), (0, 0, cap_z + 0.08 * h), 0.12 * f, YELLOW, 16),
    )
    a.add(
        "painted",
        m.member(
            (0, 0, cap_z + 0.08 * h), (0, 0, cap_z + 0.13 * h), 0.05 * f, ORANGE, 10
        ),
    )
    wing_z = 0.4 * h + 0.5 * block_height
    a.add("painted", m.box((0.36 * f, 0.2 * f, 0.18 * h), (0.3 * f, 0, wing_z), WHITE))
    for x_pos, side, z_pos in (
        (0.0, 1.0, wing_z + 0.06 * h),
        (0.0, -1.0, wing_z - 0.04 * h),
        (0.26 * f, 1.0, wing_z),
        (0.26 * f, -1.0, wing_z),
    ):
        start = (x_pos, side * 0.1 * f, z_pos)
        a.add(
            "painted",
            m.member(start, (x_pos, side * 0.36 * f, z_pos), 0.055 * f, RED, 10),
        )
        a.add(
            "painted",
            m.member(
                (x_pos, side * 0.36 * f, z_pos),
                (x_pos, side * 0.4 * f, z_pos),
                0.035 * f,
                ORANGE,
                10,
            ),
        )
    choke_x = 0.43 * f
    a.add(
        "steel",
        m.member((choke_x, 0, 0.3 * h), (choke_x, 0, 0.7 * h), 0.065 * f, STEEL, 14),
    )
    a.add(
        "painted",
        m.member((choke_x, 0, 0.7 * h), (choke_x, 0, 0.82 * h), 0.09 * f, RED, 14),
    )
    hub_top = np.array([0.66 * f, 0.0, 0.44 * h])
    loop = m.fillet(
        [
            (choke_x, 0, 0.3 * h),
            (choke_x, 0, 0.2 * h),
            (0.66 * f, 0, 0.2 * h),
            hub_top - (0, 0, 0.1 * h),
        ],
        0.06 * f,
    )
    a.add("steel", m.tube(loop, 0.04 * f, STEEL, 10))
    _hub(a, "flowline", hub_top, 0.06 * f, 0.1 * h)
    a.add(
        "matte",
        m.box((0.16 * f, 0.14 * f, 0.3 * h), (-0.3 * f, 0.22 * f, 0.52 * h), BLACK),
    )
    a.add(
        "painted",
        m.box((0.1 * f, 0.08 * f, 0.04 * h), (-0.3 * f, 0.22 * f, 0.69 * h), ORANGE),
    )
    a.add(
        "painted", m.box((0.02 * f, 0.5 * f, 0.3 * h), (-0.47 * f, 0, 0.55 * h), HATCH)
    )
    for row in (-1, 0, 1):
        for column in (-1.5, -0.5, 0.5, 1.5):
            center = (-0.485 * f, column * 0.1 * f, 0.55 * h + row * 0.09 * h)
            a.add("matte", m.cylinder(0.022 * f, 0.02 * f, center, BLACK, "x", 8))
    a.add("steel", m.box((f, f, 0.04 * h), (0, 0, 0.04 * h), STEEL_DARK))
    a.hub("top", (0.0, 0.0, 0.92 * h))
    a.callout("Wellhead", *_around((0.0, 0.0, 0.26 * h), 0.151 * f))
    a.callout("Tree cap", *_around((0.0, 0.0, cap_z + 0.04 * h), 0.121 * f))
    a.callout(
        "Valve actuators (ROV override)",
        (0.26 * f, -0.4 * f, wing_z),
        (0.26 * f, 0.4 * f, wing_z),
    )
    a.callout("Production choke", *_around((choke_x, 0.0, 0.76 * h), 0.091 * f))
    a.callout("Flowline hub", *_around(hub_top - (0.0, 0.0, 0.07 * h), 0.061 * f))
    a.callout("Subsea control module", (-0.3 * f, 0.22 * f, 0.71 * h))
    a.callout(
        "ROV panel", (-0.482 * f, -0.2 * f, 0.66 * h), (-0.482 * f, 0.2 * f, 0.66 * h)
    )
    if with_frame:
        a.callout(
            "Guide frame",
            *[(x * 0.46 * f, y * 0.46 * f, 0.99 * h) for x in (-1, 1) for y in (-1, 1)],
        )
        post, top = 0.46 * f, 0.9 * h
        for x_sign in (-1, 1):
            for y_sign in (-1, 1):
                foot = (x_sign * post, y_sign * post, 0.0)
                head = (x_sign * post, y_sign * post, top)
                a.add("painted", m.member(foot, head, 0.035 * f, YELLOW, 10))
                funnel_top = (x_sign * post, y_sign * post, top + 0.09 * h)
                a.add(
                    "painted",
                    m.member(head, funnel_top, 0.045 * f, YELLOW, 12, 0.085 * f),
                )
        for level in (0.08 * h, top):
            a.add("painted", *_rect_frame(2 * post, 2 * post, level, 0.028 * f))
        for y_sign in (-1, 1):
            a.add(
                "painted",
                m.member(
                    (-post, y_sign * post, 0.08 * h),
                    (post, y_sign * post, top),
                    0.02 * f,
                    YELLOW,
                    8,
                ),
                m.member(
                    (-post, y_sign * post, top),
                    (post, y_sign * post, 0.08 * h),
                    0.02 * f,
                    YELLOW,
                    8,
                ),
            )
    return a


def manifold(
    length: float = 12.0,
    width: float = 8.0,
    height: float = 5.0,
    slots: int = 4,
    header_diameter: float = 0.3,
    foundation: str = "suction_anchor",
    protection: bool = True,
) -> Assembly:
    """Cluster manifold: headers, branch valves, vertical well hubs and a protection frame."""
    length, width, height = (
        _positive("length", length),
        _positive("width", width),
        _positive("height", height),
    )
    if slots < 1:
        raise ValueError("A manifold needs at least one slot")
    a = Assembly()
    tube_r = 0.018 * min(length, width) + 0.05
    base = 0.14 * height
    if foundation.lower().replace(" ", "_").startswith(("mud", "gravity")):
        a.add(
            "matte", m.box((1.08 * length, 1.12 * width, 0.25), (0, 0, 0.1), CONCRETE)
        )
        base = 0.3
        a.callout(
            "Mudmat foundation",
            *[
                (x * 0.52 * length, y * 0.54 * width, 0.225)
                for x in (-1, 1)
                for y in (-1, 1)
            ],
        )
    else:
        anchor_r = 0.13 * min(length, width)
        for x_sign in (-1, 1):
            for y_sign in (-1, 1):
                center = (x_sign * 0.46 * length, y_sign * 0.46 * width)
                a.add(
                    "steel",
                    m.member(
                        (*center, -0.6 * height),
                        (*center, base),
                        anchor_r,
                        STEEL_DARK,
                        22,
                    ),
                )
        a.callout(
            "Suction anchor foundation",
            *[
                (
                    x * (0.46 * length + 0.7 * anchor_r),
                    y * (0.46 * width + 0.7 * anchor_r),
                    base,
                )
                for x in (-1, 1)
                for y in (-1, 1)
            ],
        )
    half_l, half_w = length / 2.0, width / 2.0
    a.add("painted", *_rect_frame(length, width, base, 1.3 * tube_r))
    a.add("painted", *_rect_frame(length, width, height, tube_r))
    post_x = [-half_l, 0.0, half_l] if length > 1.4 * width else [-half_l, half_l]
    for x_pos in post_x:
        for y_sign in (-1, 1):
            a.add(
                "painted",
                m.member(
                    (x_pos, y_sign * half_w, base),
                    (x_pos, y_sign * half_w, height),
                    tube_r,
                    YELLOW,
                    10,
                ),
            )
        a.add(
            "painted",
            m.member(
                (x_pos, -half_w, height),
                (x_pos, half_w, height),
                0.8 * tube_r,
                YELLOW,
                8,
            ),
        )
        a.add(
            "painted",
            m.member((x_pos, -half_w, base), (x_pos, half_w, base), tube_r, YELLOW, 8),
        )
    for y_sign in (-1, 1):
        for x_start, x_end in itertools.pairwise(post_x):
            a.add(
                "painted",
                m.member(
                    (x_start, y_sign * half_w, base),
                    (x_end, y_sign * half_w, height),
                    0.6 * tube_r,
                    YELLOW,
                    8,
                ),
            )
    header_r = max(header_diameter / 2.0 * 1.25, 0.012 * length)
    header_z = base + 0.3 * (height - base)
    hub_z = base + 0.62 * (height - base)
    for y_sign, name in ((1, "export"), (-1, "export2")):
        y_pos = y_sign * 0.13 * width
        path = m.fillet(
            [
                (-0.38 * length, y_pos, header_z),
                (0.4 * length, y_pos, header_z),
                (0.4 * length, y_pos, hub_z - 0.5 * header_r),
            ],
            3.0 * header_r,
        )
        a.add("steel", m.tube(path, header_r, STEEL, 12))
        a.add(
            "steel",
            m.sphere(1.05 * header_r, (-0.38 * length, y_pos, header_z), STEEL, 12),
        )
        _hub(a, name, (0.4 * length, y_pos, hub_z), 1.5 * header_r, 0.12 * height)
    a.callout(
        "Production and test headers", (0.1 * length, 0.13 * width, header_z + header_r)
    )
    a.callout(
        "Export hub",
        *_around((0.4 * length, 0.13 * width, hub_z - 0.08 * height), 1.51 * header_r),
    )
    a.add(
        "steel",
        m.member(
            (-0.3 * length, -0.13 * width, header_z),
            (-0.3 * length, 0.13 * width, header_z),
            0.8 * header_r,
            STEEL,
            10,
        ),
    )
    for item in _valve((-0.3 * length, 0.0, header_z), 2.6 * header_r):
        a.add(*item)
    per_side = math.ceil(slots / 2.0)
    x_slots = (
        np.linspace(-0.27 * length, 0.2 * length, per_side) if per_side > 1 else [0.0]
    )
    branch_r = 0.72 * header_r
    slot = 0
    for index in range(per_side):
        for y_sign in (1, -1):
            if slot >= slots:
                break
            slot += 1
            x_pos = float(x_slots[index])
            hub_top = (x_pos, y_sign * 0.37 * width, hub_z)
            path = m.fillet(
                [
                    (x_pos, y_sign * 0.13 * width, header_z),
                    (x_pos, y_sign * 0.37 * width, header_z),
                    (x_pos, y_sign * 0.37 * width, hub_z - 0.5 * branch_r),
                ],
                2.5 * branch_r,
            )
            a.add("steel", m.tube(path, branch_r, STEEL, 10))
            for item in _valve(
                (x_pos, y_sign * 0.25 * width, header_z), 2.6 * branch_r
            ):
                a.add(*item)
            _hub(a, f"slot{slot}", hub_top, 1.5 * branch_r, 0.12 * height)
            if slot == 2:
                a.callout(
                    "Well slot hub",
                    *_around(
                        (hub_top[0], hub_top[1], hub_z - 0.08 * height), 1.51 * branch_r
                    ),
                )
                a.callout(
                    "Branch isolation valve",
                    (x_pos, y_sign * 0.25 * width, header_z + 3.7 * branch_r),
                )
    a.add(
        "matte",
        m.box(
            (0.07 * length, 0.2 * width, 0.3 * height),
            (-0.44 * length, 0, base + 0.2 * height),
            BLACK,
        ),
    )
    a.add(
        "painted",
        m.box(
            (0.02 * length, 0.34 * width, 0.26 * height),
            (-0.5 * length, 0, base + 0.42 * height),
            HATCH,
        ),
    )
    a.callout(
        "Control module and ROV panel",
        (-0.5 * length, -0.1 * width, base + 0.55 * height),
    )
    a.callout(
        "Protection frame",
        *[(x * half_l, y * half_w, height) for x in (-1, 1) for y in (-1, 1)],
    )
    if protection:
        for x_start, x_end in itertools.pairwise(post_x):
            a.add(
                "glass",
                m.quad(
                    [
                        (x_start, -half_w, height + tube_r),
                        (x_end, -half_w, height + tube_r),
                        (x_end, half_w, height + tube_r),
                        (x_start, half_w, height + tube_r),
                    ],
                    HATCH,
                ),
            )
    a.hub("top", (0.0, 0.0, height))
    return a


def template(
    length: float = 26.0,
    width: float = 20.0,
    height: float = 11.0,
    slots: int = 4,
    wells: int | None = None,
    tree_height: float = 4.2,
    tree_footprint: float = 4.0,
    header_diameter: float = 0.3,
) -> Assembly:
    """Integrated template: well slots with trees, manifold and overtrawlable protection."""
    length, width, height = (
        _positive("length", length),
        _positive("width", width),
        _positive("height", height),
    )
    if slots < 1:
        raise ValueError("A template needs at least one slot")
    wells = slots if wells is None else max(0, min(int(wells), slots))
    a = Assembly()
    half_l, half_w = length / 2.0, width / 2.0
    base = 0.11 * height
    anchor_r = 0.11 * min(length, width)
    tube_r = 0.014 * min(length, width) + 0.05
    for x_sign in (-1, 1):
        for y_sign in (-1, 1):
            center = (x_sign * (half_l - anchor_r), y_sign * (half_w - anchor_r))
            a.add(
                "steel",
                m.member(
                    (*center, -0.5 * height), (*center, base), anchor_r, STEEL_DARK, 24
                ),
            )
    a.add("painted", *_rect_frame(length, width, base, 1.4 * tube_r))
    per_row = math.ceil(slots / 2.0)
    x_slots = (
        np.linspace(-0.26 * length, 0.26 * length, per_row) if per_row > 1 else [0.0]
    )
    header_r = max(header_diameter / 2.0 * 1.25, 0.008 * length)
    header_z = base + 0.9
    a.add(
        "steel",
        m.member(
            (-0.36 * length, 0, header_z),
            (0.5 * length, 0, header_z),
            header_r,
            STEEL,
            12,
        ),
    )
    a.add("steel", m.sphere(1.05 * header_r, (-0.36 * length, 0, header_z), STEEL, 12))
    a.add(
        "painted",
        m.member(
            (0.5 * length, 0, header_z),
            (0.5 * length + 0.6, 0, header_z),
            1.6 * header_r,
            ORANGE,
            14,
        ),
    )
    a.hub("export", (0.5 * length + 0.6, 0.0, header_z))
    a.add("painted", m.member((-half_l, 0, base), (half_l, 0, base), tube_r, YELLOW, 8))
    slot = 0
    for index in range(per_row):
        for y_sign in (1, -1):
            if slot >= slots:
                break
            slot += 1
            x_pos, y_pos = float(x_slots[index]), y_sign * 0.24 * width
            a.add(
                "painted",
                m.member(
                    (x_pos, -half_w, base), (x_pos, half_w, base), tube_r, YELLOW, 8
                ),
            )
            a.add(
                "steel",
                m.member(
                    (x_pos, y_pos, -0.3 * height),
                    (x_pos, y_pos, base),
                    0.45,
                    STEEL_DARK,
                    16,
                ),
            )
            a.hub(f"slot{slot}", (x_pos, y_pos, base))
            if slot > wells:
                a.add(
                    "painted",
                    m.member(
                        (x_pos, y_pos, base),
                        (x_pos, y_pos, base + 0.5),
                        0.6,
                        ORANGE,
                        16,
                    ),
                )
                continue
            tree = xmas_tree(tree_height, tree_footprint, with_frame=False)
            heading = -90.0 if y_sign > 0 else 90.0
            a.extend(tree, (x_pos, y_pos, base), heading)
            tree_hub = m.rotation_z(heading) @ tree.hubs["flowline"] + np.array(
                [x_pos, y_pos, base]
            )
            path = m.fillet(
                [
                    tree_hub,
                    (tree_hub[0], tree_hub[1], header_z + 2.0),
                    (x_pos, 0.0, header_z + 2.0),
                    (x_pos, 0.0, header_z),
                ],
                0.5,
            )
            a.add("steel", m.tube(path, 0.7 * header_r, STEEL, 10))
    top_l, top_w = 0.6 * length, 0.5 * width
    bottom = [
        (-half_l, -half_w),
        (half_l, -half_w),
        (half_l, half_w),
        (-half_l, half_w),
    ]
    top = [
        (-top_l / 2, -top_w / 2),
        (top_l / 2, -top_w / 2),
        (top_l / 2, top_w / 2),
        (-top_l / 2, top_w / 2),
    ]
    a.add("painted", *_rect_frame(top_l, top_w, height, 1.2 * tube_r))
    for index in range(4):
        nxt = (index + 1) % 4
        low_a, low_b = (*bottom[index], base), (*bottom[nxt], base)
        high_a, high_b = (*top[index], height), (*top[nxt], height)
        a.add("painted", m.member(low_a, high_a, 1.3 * tube_r, YELLOW, 10))
        mid_low = tuple((np.array(low_a) + np.array(low_b)) / 2.0)
        mid_high = tuple((np.array(high_a) + np.array(high_b)) / 2.0)
        a.add("painted", m.member(mid_low, mid_high, tube_r, YELLOW, 8))
        a.add("glass", m.quad([low_a, low_b, high_b, high_a], HATCH))
    a.add(
        "painted",
        m.member((0, -top_w / 2, height), (0, top_w / 2, height), tube_r, YELLOW, 8),
    )
    a.add(
        "glass",
        m.quad(
            [
                (*top[0], height),
                (*top[1], height),
                (*top[2], height),
                (*top[3], height),
            ],
            HATCH,
        ),
    )
    a.hub("top", (0.0, 0.0, height))
    a.callout(
        "Overtrawlable protection structure",
        *[(x * top_l / 2, y * top_w / 2, height) for x in (-1, 1) for y in (-1, 1)],
    )
    a.callout(
        "Suction anchor foundation",
        *[
            (x * (half_l - anchor_r), y * (half_w + 0.02 * width), 0.4 * base)
            for x in (-1, 1)
            for y in (-1, 1)
        ],
        *[
            (x * (half_l + 0.02 * length), y * (half_w - anchor_r), 0.4 * base)
            for x in (-1, 1)
            for y in (-1, 1)
        ],
    )
    a.callout(
        "Manifold header",
        (0.0, 0.0, header_z + header_r),
        (0.4 * length, 0.0, header_z + header_r),
    )
    a.callout(
        "Export hub", *_around((0.5 * length + 0.3, 0.0, header_z), 1.61 * header_r)
    )
    if wells:
        a.callout(
            "Christmas tree in well slot",
            *[
                (float(x), y * 0.24 * width, base + 0.95 * tree_height)
                for x in x_slots
                for y in (-1, 1)
            ][:wells],
        )
    return a


def plet(
    length: float = 7.0,
    width: float = 4.5,
    height: float = 3.0,
    pipe_diameter: float = 0.32,
    hubs: int = 1,
    with_valve: bool = True,
) -> Assembly:
    """Pipeline end termination (or PLEM with several hubs) on a mudmat."""
    length, width, height = (
        _positive("length", length),
        _positive("width", width),
        _positive("height", height),
    )
    pipe_r = max(_positive("pipe_diameter", pipe_diameter) / 2.0, 0.02 * length)
    a = Assembly()
    a.add("matte", m.box((length, width, 0.16), (0, 0, 0.08), CONCRETE))
    for y_sign in (-1, 1):
        a.add(
            "matte",
            m.box(
                (0.98 * length, 0.08, 0.5),
                (0, y_sign * (width / 2 - 0.1), -0.26),
                STEEL_DARK,
            ),
        )
    for x_sign in (-1, 1):
        a.add(
            "matte",
            m.box(
                (0.08, 0.98 * width, 0.5),
                (x_sign * (length / 2 - 0.1), 0, -0.26),
                STEEL_DARK,
            ),
        )
    rail = 0.05 + 0.012 * length
    pipe_z = 0.16 + 2.2 * pipe_r
    for y_sign in (-1, 1):
        y_pos = y_sign * 0.36 * width
        a.add(
            "painted",
            m.member(
                (-0.46 * length, y_pos, pipe_z),
                (0.46 * length, y_pos, pipe_z),
                rail,
                YELLOW,
                8,
            ),
        )
        for x_pos in (-0.44 * length, 0.0, 0.44 * length):
            a.add(
                "painted",
                m.member(
                    (x_pos, y_pos, 0.16), (x_pos, y_pos, 0.7 * height), rail, YELLOW, 8
                ),
            )
        a.add(
            "painted",
            m.member(
                (-0.44 * length, y_pos, 0.7 * height),
                (0.44 * length, y_pos, 0.7 * height),
                rail,
                YELLOW,
                8,
            ),
        )
    for x_pos in (-0.44 * length, 0.44 * length):
        a.add(
            "painted",
            m.member(
                (x_pos, -0.36 * width, 0.7 * height),
                (x_pos, 0.36 * width, 0.7 * height),
                rail,
                YELLOW,
                8,
            ),
        )
    hub_count = max(int(hubs), 1)
    y_hubs = (
        np.linspace(-0.2 * width, 0.2 * width, hub_count) if hub_count > 1 else [0.0]
    )
    split_x = -0.12 * length
    a.add(
        "steel",
        m.member((-0.5 * length, 0, pipe_z), (split_x, 0, pipe_z), pipe_r, STEEL, 14),
    )
    a.add(
        "painted",
        m.member(
            (-0.5 * length - 0.25, 0, pipe_z),
            (-0.5 * length, 0, pipe_z),
            1.5 * pipe_r,
            ORANGE,
            14,
        ),
    )
    a.hub("pipe", (-0.5 * length - 0.25, 0.0, pipe_z))
    a.callout("Flowline connection", (-0.5 * length - 0.25, 0.0, pipe_z + 1.5 * pipe_r))
    a.callout(
        "Mudmat foundation",
        *[
            (x * 0.47 * length, y * 0.47 * width, 0.16)
            for x in (1, -1)
            for y in (-1, 1)
        ],
    )
    a.callout(
        "Protection frame",
        (0.0, 0.36 * width, 0.7 * height + 0.06),
        (0.0, -0.36 * width, 0.7 * height + 0.06),
    )
    if with_valve:
        for item in _valve((-0.3 * length, 0.0, pipe_z), 2.7 * pipe_r):
            a.add(*item)
        a.callout("Isolation valve", (-0.3 * length, 0.0, pipe_z + 3.8 * pipe_r))
    for index, y_pos in enumerate(y_hubs, start=1):
        hub_top = (0.27 * length, float(y_pos), 0.82 * height)
        path = m.fillet(
            [
                (split_x, 0, pipe_z),
                (0.27 * length - 0.01, float(y_pos), pipe_z),
                (hub_top[0], hub_top[1], hub_top[2] - 0.1),
            ],
            3.0 * pipe_r,
        )
        a.add("steel", m.tube(path, pipe_r, STEEL, 12))
        _hub(
            a,
            "hub" if index == 1 else f"hub{index}",
            hub_top,
            1.5 * pipe_r,
            0.14 * height,
        )
        if index == 1:
            a.callout(
                "Jumper hub",
                *_around(
                    (hub_top[0], hub_top[1], hub_top[2] - 0.09 * height), 1.51 * pipe_r
                ),
            )
    a.hub("top", (0.0, 0.0, 0.85 * height))
    return a


def booster(
    length: float = 9.0, width: float = 7.0, height: float = 8.0, pumps: int = 2
) -> Assembly:
    """Subsea boosting station with vertical pump modules in a protection frame."""
    length, width, height = (
        _positive("length", length),
        _positive("width", width),
        _positive("height", height),
    )
    a = Assembly()
    a.add("matte", m.box((1.1 * length, 1.1 * width, 0.25), (0, 0, 0.12), CONCRETE))
    tube_r = 0.02 * min(length, width) + 0.05
    a.add("painted", *_rect_frame(length, width, 0.3, tube_r))
    a.add("painted", *_rect_frame(length, width, 0.9 * height, tube_r))
    for x_sign in (-1, 1):
        for y_sign in (-1, 1):
            a.add(
                "painted",
                m.member(
                    (x_sign * length / 2, y_sign * width / 2, 0.3),
                    (x_sign * length / 2, y_sign * width / 2, 0.9 * height),
                    tube_r,
                    YELLOW,
                    10,
                ),
            )
    y_pumps = (
        np.linspace(-0.22 * width, 0.22 * width, max(pumps, 1)) if pumps > 1 else [0.0]
    )
    for y_pos in y_pumps:
        radius = 0.09 * min(length, width) + 0.2
        a.add(
            "painted",
            m.member((0, y_pos, 0.4), (0, y_pos, 0.62 * height), radius, WHITE, 20),
        )
        a.add(
            "painted",
            m.member(
                (0, y_pos, 0.62 * height),
                (0, y_pos, 0.8 * height),
                0.8 * radius,
                RED,
                20,
            ),
        )
        a.add(
            "painted",
            m.member(
                (0, y_pos, 0.8 * height),
                (0, y_pos, 0.86 * height),
                0.3 * radius,
                ORANGE,
                10,
            ),
        )
    pipe_r = 0.025 * length + 0.05
    a.add(
        "steel",
        m.member((-0.5 * length, 0, 0.9), (0.5 * length, 0, 0.9), pipe_r, STEEL, 12),
    )
    a.hub("inlet", (-0.5 * length, 0.0, 0.9))
    a.hub("outlet", (0.5 * length, 0.0, 0.9))
    a.hub("top", (0.0, 0.0, 0.9 * height))
    return a


def umbilical_termination(
    length: float = 4.0, width: float = 2.6, height: float = 2.4
) -> Assembly:
    """Umbilical termination assembly with a distribution panel on a small mudmat."""
    a = Assembly()
    a.add("matte", m.box((1.2 * length, 1.3 * width, 0.14), (0, 0, 0.07), CONCRETE))
    a.add(
        "painted",
        m.box(
            (0.7 * length, 0.7 * width, 0.6 * height),
            (0, 0, 0.14 + 0.3 * height),
            YELLOW,
        ),
    )
    a.add(
        "matte",
        m.box(
            (0.5 * length, 0.72 * width, 0.3 * height),
            (0.05 * length, 0, 0.14 + 0.36 * height),
            BLACK,
        ),
    )
    for column in (-1, 0, 1):
        a.add(
            "painted",
            m.cylinder(
                0.07 * width,
                0.08,
                (column * 0.14 * length, -0.37 * width, 0.14 + 0.36 * height),
                ORANGE,
                "y",
                10,
            ),
        )
    a.add("painted", *_rect_frame(length, width, height, 0.05))
    for x_sign in (-1, 1):
        for y_sign in (-1, 1):
            a.add(
                "painted",
                m.member(
                    (x_sign * length / 2, y_sign * width / 2, 0.14),
                    (x_sign * length / 2, y_sign * width / 2, height),
                    0.05,
                    YELLOW,
                    8,
                ),
            )
    a.hub("umbilical", (-0.6 * length, 0.0, 0.5))
    a.hub("lead", (0.36 * length, 0.0, 0.14 + 0.5 * height))
    a.hub("top", (0.0, 0.0, height))
    return a


def _hull_station(
    half_breadth: float, keel: float, deck: float, bilge: float
) -> np.ndarray:
    """Half-open hull cross-section (port deck edge, around the bottom, starboard deck edge)."""
    bilge = min(bilge, 0.9 * half_breadth, 0.9 * (deck - keel))
    points = [(-half_breadth, deck)]
    for step in range(1, 8):
        points.append((-half_breadth, deck + (keel + bilge - deck) * step / 8.0))
    for angle in np.linspace(0.0, math.pi / 2.0, 6):
        points.append(
            (
                -half_breadth + bilge * (1 - math.cos(angle)),
                keel + bilge * (1 - math.sin(angle)),
            )
        )
    for angle in np.linspace(math.pi / 2.0, 0.0, 6):
        points.append(
            (
                half_breadth - bilge * (1 - math.cos(angle)),
                keel + bilge * (1 - math.sin(angle)),
            )
        )
    for step in range(7, 0, -1):
        points.append((half_breadth, deck + (keel + bilge - deck) * step / 8.0))
    points.append((half_breadth, deck))
    return np.asarray(points)


def fpso(
    length: float = 270.0,
    beam: float = 48.0,
    hull_depth: float = 27.0,
    draft: float = 16.0,
    turret: bool = True,
) -> Assembly:
    """Ship-shaped FPSO with process modules, flare tower, cranes, helideck and turret.

    The origin is at the waterline amidships and the bow points towards ``+x``.
    """
    length, beam = _positive("length", length), _positive("beam", beam)
    hull_depth, draft = _positive("hull_depth", hull_depth), _positive("draft", draft)
    a = Assembly()
    deck = hull_depth - draft
    stations = np.linspace(-0.5, 0.5, 34)
    grid = []
    for fraction in stations:
        if fraction > 0.3:
            taper = math.sqrt(max(1.0 - ((fraction - 0.3) / 0.2) ** 2.4, 0.0))
        elif fraction < -0.42:
            taper = 0.86 + 0.14 * (fraction + 0.5) / 0.08
        else:
            taper = 1.0
        keel = -draft + (
            0.35 * draft * ((fraction - 0.42) / 0.08) ** 2 if fraction > 0.42 else 0.0
        )
        half = max(taper * beam / 2.0, 0.012 * beam)
        section = _hull_station(half, keel, deck, 0.18 * beam * min(taper + 0.1, 1.0))
        grid.append(
            np.column_stack(
                [np.full(len(section), fraction * length), section[:, 0], section[:, 1]]
            )
        )
    grid = np.asarray(grid)
    rows, columns = grid.shape[:2]
    vertices = grid.reshape(-1, 3)
    index = np.arange(rows * columns).reshape(rows, columns)
    a_i, b_i = index[:-1, :-1].ravel(), index[:-1, 1:].ravel()
    c_i, d_i = index[1:, :-1].ravel(), index[1:, 1:].ravel()
    faces = np.concatenate(
        [np.column_stack([a_i, b_i, d_i]), np.column_stack([a_i, d_i, c_i])]
    )
    hull_color = np.where(
        (vertices[:, 2] < -0.02 * draft)[:, None],
        np.array(hex_color("#8E2F26")),
        np.array(hex_color("#27394D")),
    )
    a.add(
        "painted", Mesh(vertices, m.smooth_normals(vertices, faces), faces, hull_color)
    )
    deck_color = hex_color("#5E7B6B")
    for row in range(rows - 1):
        port_a, star_a = grid[row, 0], grid[row, -1]
        port_b, star_b = grid[row + 1, 0], grid[row + 1, -1]
        a.add("matte", m.quad([port_a, star_a, star_b, port_b], deck_color))
    a.add(
        "painted",
        m.quad(
            [
                grid[0, 0],
                grid[0, -1],
                grid[0, columns // 2 + 3],
                grid[0, columns // 2 - 3],
            ],
            hex_color("#27394D"),
        ),
    )
    stern_ring = grid[0]
    center = stern_ring.mean(axis=0)
    stern = np.vstack([center, stern_ring])
    stern_faces = [[0, 1 + i, 2 + i] for i in range(columns - 1)]
    stern_color = np.where(
        (stern[:, 2] < -0.02 * draft)[:, None],
        np.array(hex_color("#8E2F26")),
        np.array(hex_color("#27394D")),
    )
    a.add(
        "painted",
        Mesh(
            stern, np.tile([-1.0, 0.0, 0.0], (len(stern), 1)), stern_faces, stern_color
        ),
    )
    module_colors = [
        hex_color("#D9DEE3"),
        hex_color("#C9C3B4"),
        hex_color("#B8C4CF"),
        hex_color("#E3DCC8"),
    ]
    heights = [0.22, 0.3, 0.18, 0.34, 0.26, 0.2, 0.3]
    x_modules = np.linspace(-0.27 * length, 0.2 * length, len(heights))
    module_length = 0.062 * length
    for index, x_pos in enumerate(x_modules):
        for y_sign in (-1, 1):
            module_height = (
                heights[(index + (0 if y_sign > 0 else 3)) % len(heights)] * beam
            )
            color = module_colors[
                (index + (1 if y_sign > 0 else 0)) % len(module_colors)
            ]
            center_z = deck + 0.06 * beam + module_height / 2.0
            a.add(
                "painted",
                m.box(
                    (module_length, 0.3 * beam, module_height),
                    (x_pos, y_sign * 0.26 * beam, center_z),
                    color,
                ),
            )
            a.add(
                "steel",
                m.box(
                    (0.9 * module_length, 0.26 * beam, 0.06 * beam),
                    (x_pos, y_sign * 0.26 * beam, deck + 0.03 * beam),
                    STEEL_DARK,
                ),
            )
            vessel_z = center_z + module_height / 2.0 + 0.03 * beam
            a.add(
                "steel",
                m.cylinder(
                    0.03 * beam,
                    0.8 * module_length,
                    (x_pos, y_sign * 0.26 * beam, vessel_z),
                    STEEL,
                    "x",
                    12,
                ),
            )
    a.add(
        "steel",
        m.box(
            (0.56 * length, 0.1 * beam, 0.12 * beam),
            (-0.035 * length, 0, deck + 0.06 * beam),
            STEEL_DARK,
        ),
    )
    for offset in (-0.03, 0.0, 0.03):
        a.add(
            "line",
            m.member(
                (-0.3 * length, offset * beam, deck + 0.13 * beam),
                (0.24 * length, offset * beam, deck + 0.13 * beam),
                0.008 * beam,
                YELLOW,
                6,
            ),
        )
    quarters_x = -0.42 * length
    quarters_h = 0.52 * beam
    a.add(
        "painted",
        m.box(
            (0.1 * length, 0.78 * beam, quarters_h),
            (quarters_x, 0, deck + quarters_h / 2.0),
            WHITE,
        ),
    )
    a.add(
        "painted",
        m.box(
            (0.06 * length, 0.5 * beam, 0.1 * beam),
            (quarters_x + 0.01 * length, 0, deck + quarters_h + 0.05 * beam),
            WHITE,
        ),
    )
    a.add(
        "matte",
        m.box(
            (0.101 * length, 0.7 * beam, 0.03 * beam),
            (quarters_x, 0, deck + 0.8 * quarters_h),
            BLACK,
        ),
    )
    heli = (quarters_x - 0.03 * length, 0.22 * beam, deck + quarters_h + 0.14 * beam)
    a.add("painted", m.cylinder(0.27 * beam, 0.02 * beam, heli, GREEN, "z", 28))
    a.add("painted", m.cylinder(0.14 * beam, 0.022 * beam, heli, WHITE, "z", 24))
    a.add("painted", m.cylinder(0.1 * beam, 0.024 * beam, heli, GREEN, "z", 24))
    a.add(
        "steel",
        m.member(
            (heli[0], heli[1], deck + quarters_h), heli, 0.03 * beam, STEEL_DARK, 8
        ),
    )
    a.add(
        "painted",
        m.member(
            (quarters_x + 0.03 * length, -0.2 * beam, deck + quarters_h),
            (quarters_x + 0.03 * length, -0.2 * beam, deck + quarters_h + 0.4 * beam),
            0.045 * beam,
            hex_color("#C9432F"),
            14,
        ),
    )
    flare_base = np.array([0.455 * length, 0.0, deck])
    flare_tip = flare_base + np.array([0.03 * length, 0.0, 1.5 * beam])
    for angle in (90.0, 210.0, 330.0):
        foot = flare_base + 0.09 * beam * np.array(
            [math.cos(math.radians(angle)), math.sin(math.radians(angle)), 0.0]
        )
        a.add(
            "painted", m.member(foot, flare_tip, 0.012 * beam, hex_color("#C9432F"), 6)
        )
        for level in (0.25, 0.5, 0.75):
            point = foot + (flare_tip - foot) * level
            center_point = flare_base + (flare_tip - flare_base) * level
            a.add(
                "painted",
                m.member(point, center_point, 0.007 * beam, hex_color("#C9432F"), 5),
            )
    a.add("steel", m.member(flare_base, flare_tip, 0.012 * beam, STEEL, 6))
    a.add(
        "emissive",
        m.member(
            flare_tip,
            flare_tip + (0.02 * length, 0.0, 0.16 * beam),
            0.035 * beam,
            hex_color("#FFB13B"),
            10,
            0.004 * beam,
        ),
    )
    for x_pos, y_sign in ((-0.12 * length, 1), (0.1 * length, -1)):
        foot = np.array([x_pos, y_sign * 0.44 * beam, deck])
        head = foot + (0.0, 0.0, 0.62 * beam)
        a.add("painted", m.member(foot, head, 0.03 * beam, YELLOW, 10))
        a.add("painted", m.box((0.07 * beam, 0.07 * beam, 0.06 * beam), head, YELLOW))
        a.add(
            "painted",
            m.member(
                head,
                head + (0.14 * length, -y_sign * 0.2 * beam, 0.35 * beam),
                0.012 * beam,
                YELLOW,
                6,
            ),
        )
    if turret:
        turret_x = 0.36 * length
        radius = 0.17 * beam
        a.add(
            "steel",
            m.member(
                (turret_x, 0, -draft - 0.04 * beam),
                (turret_x, 0, deck + 0.02 * beam),
                radius,
                STEEL,
                28,
            ),
        )
        a.add(
            "painted",
            m.member(
                (turret_x, 0, deck + 0.02 * beam),
                (turret_x, 0, deck + 0.3 * beam),
                0.6 * radius,
                YELLOW,
                20,
            ),
        )
        a.add(
            "steel",
            m.member(
                (turret_x, 0, deck + 0.3 * beam),
                (turret_x, 0, deck + 0.52 * beam),
                0.32 * radius,
                STEEL_DARK,
                16,
            ),
        )
        for angle in (45.0, 135.0, 225.0, 315.0):
            offset = (
                0.9
                * radius
                * np.array(
                    [math.cos(math.radians(angle)), math.sin(math.radians(angle)), 0.0]
                )
            )
            a.add(
                "painted",
                m.member(
                    (turret_x + offset[0], offset[1], deck),
                    (turret_x, 0, deck + 0.56 * beam),
                    0.012 * beam,
                    YELLOW,
                    6,
                ),
            )
        a.hub("turret", (turret_x, 0.0, -draft - 0.04 * beam))
    else:
        a.hub("turret", (0.3 * length, 0.55 * beam, 0.0))
    a.hub("top", (0.0, 0.0, deck + 0.45 * beam))
    return a


def jacket_platform(
    water_depth: float,
    topside_length: float = 70.0,
    topside_width: float = 45.0,
    deck_elevation: float = 24.0,
) -> Assembly:
    """Fixed steel jacket platform with a simple topside; origin at the waterline."""
    water_depth = _positive("water_depth", water_depth)
    a = Assembly()
    top_half = np.array([0.32 * topside_length, 0.36 * topside_width])
    batter = 1.0 + 0.11 * water_depth / 100.0
    bottom_half = top_half * batter + 0.08 * water_depth
    leg_r = 0.9 + 0.004 * water_depth
    signs = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    feet = [
        np.array([sx * bottom_half[0], sy * bottom_half[1], -water_depth])
        for sx, sy in signs
    ]
    heads = [
        np.array([sx * top_half[0], sy * top_half[1], deck_elevation])
        for sx, sy in signs
    ]
    for foot, head in zip(feet, heads):
        a.add("painted", m.member(foot, head, leg_r, YELLOW, 14))
    levels = max(round((water_depth + deck_elevation) / 45.0), 2)
    fractions = np.linspace(0.0, 1.0, levels + 1)
    for level_index, fraction in enumerate(fractions):
        ring = [foot + (head - foot) * fraction for foot, head in zip(feet, heads)]
        for index in range(4):
            a.add(
                "painted",
                m.member(ring[index], ring[(index + 1) % 4], 0.45 * leg_r, YELLOW, 8),
            )
        if level_index < levels:
            upper = [
                foot + (head - foot) * fractions[level_index + 1]
                for foot, head in zip(feet, heads)
            ]
            for index in range(4):
                a.add(
                    "painted",
                    m.member(
                        ring[index], upper[(index + 1) % 4], 0.35 * leg_r, YELLOW, 8
                    ),
                )
    deck_h = 0.16 * topside_length
    a.add(
        "painted",
        m.box(
            (topside_length, topside_width, 0.25 * deck_h),
            (0, 0, deck_elevation + 0.12 * deck_h),
            STEEL_DARK,
        ),
    )
    a.add(
        "painted",
        m.box(
            (0.55 * topside_length, 0.8 * topside_width, deck_h),
            (0.12 * topside_length, 0, deck_elevation + 0.75 * deck_h),
            hex_color("#D9DEE3"),
        ),
    )
    a.add(
        "painted",
        m.box(
            (0.22 * topside_length, 0.7 * topside_width, 1.5 * deck_h),
            (-0.34 * topside_length, 0, deck_elevation + deck_h),
            WHITE,
        ),
    )
    heli = (-0.42 * topside_length, 0.3 * topside_width, deck_elevation + 1.9 * deck_h)
    a.add("painted", m.cylinder(0.24 * topside_width, 0.4, heli, GREEN, "z", 24))
    flare_base = np.array(
        [0.5 * topside_length, -0.3 * topside_width, deck_elevation + 0.3 * deck_h]
    )
    flare_tip = flare_base + (
        0.55 * topside_length,
        -0.2 * topside_width,
        0.9 * topside_length,
    )
    a.add("painted", m.member(flare_base, flare_tip, 0.5, hex_color("#C9432F"), 8))
    a.add(
        "emissive",
        m.member(
            flare_tip, flare_tip + (0.0, 0.0, 6.0), 2.0, hex_color("#FFB13B"), 10, 0.2
        ),
    )
    a.hub("turret", (bottom_half[0] * 0.6, 0.0, -water_depth + 2.0))
    a.hub("top", (0.0, 0.0, deck_elevation + 2.0 * deck_h))
    return a


def jumper_path(
    start,
    end,
    style: str = "rigid_m",
    rise: float = 3.0,
    radius: float = 0.1,
    *,
    seabed_z: float = 0.0,
) -> np.ndarray:
    """Build a schematic jumper in a frame with a horizontal seabed at `seabed_z`.

    Rise sets the upper clearance. The low run and flexible sag use the hub's
    clearance above the seabed. Keep endpoints fixed at the supplied hubs.
    """
    start, end = np.asarray(start, dtype=float), np.asarray(end, dtype=float)
    span = end - start
    horizontal = np.array([span[0], span[1], 0.0])
    distance = float(np.linalg.norm(horizontal))
    if distance < 1e-6:
        raise ValueError("Jumper hubs must be horizontally separated")
    lower_hub = min(start[2], end[2])
    if not math.isfinite(seabed_z) or lower_hub < seabed_z:
        raise ValueError("Jumper hubs must be at or above a finite seabed elevation")
    hub_clearance = lower_hub - seabed_z
    clearance_floor = min(lower_hub, seabed_z + radius)
    top = max(start[2], end[2]) + rise
    style = style.lower()
    if "flex" in style:
        sag = max(
            clearance_floor, lower_hub - 0.35 * min(hub_clearance, 0.5 * distance)
        )
        mid = (start + end) / 2.0
        points = [
            start,
            start + (0, 0, 0.6 * rise),
            start + 0.2 * horizontal + (0, 0, 0.55 * rise),
            np.array([mid[0], mid[1], sag]),
            end - 0.2 * horizontal + (0, 0, 0.55 * rise),
            end + (0, 0, 0.6 * rise),
            end,
        ]
        path = m.spline(points, 8)
        # Spline interpolation can overshoot the lowest control point.
        path[1:-1, 2] = np.maximum(path[1:-1, 2], clearance_floor)
        return path
    if "u" in style and "m" not in style:
        points = [start, (start[0], start[1], top), (end[0], end[1], top), end]
        return m.fillet(points, max(5.0 * radius, 0.25 * rise))
    low = max(clearance_floor, lower_hub - 0.30 * hub_clearance)
    first, second = start + 0.22 * horizontal, start + 0.78 * horizontal
    points = [
        start,
        (start[0], start[1], top),
        (first[0], first[1], top),
        (first[0], first[1], low),
        (second[0], second[1], low),
        (second[0], second[1], top),
        (end[0], end[1], top),
        end,
    ]
    return m.fillet(points, max(5.0 * radius, 0.22 * rise))


def lazy_wave_path(
    hang_off, touchdown, water_depth: float
) -> tuple[np.ndarray, tuple[float, float]]:
    """Lazy-wave riser centre line and the fractional span of its buoyancy section."""
    hang_off, touchdown = np.asarray(hang_off, dtype=float), np.asarray(
        touchdown, dtype=float
    )
    horizontal = np.array([touchdown[0] - hang_off[0], touchdown[1] - hang_off[1], 0.0])
    drop = hang_off[2] - touchdown[2]
    points = [
        hang_off,
        hang_off + 0.05 * horizontal - (0, 0, 0.3 * drop),
        hang_off + 0.2 * horizontal - (0, 0, 0.68 * drop),
        hang_off + 0.4 * horizontal - (0, 0, 0.8 * drop),
        hang_off + 0.58 * horizontal - (0, 0, 0.66 * drop),
        hang_off + 0.76 * horizontal - (0, 0, 0.8 * drop),
        hang_off + 0.9 * horizontal - (0, 0, 0.97 * drop),
        touchdown,
    ]
    return m.spline(points, 14), (0.47, 0.72)


def catenary_path(top, bottom, sag: float = 2.2, samples: int = 40) -> np.ndarray:
    """Hanging line from a high point down to the seabed (mooring line or catenary riser).

    The line leaves the top steeply and lands tangentially, following a catenary whose
    curvature grows with ``sag``.
    """
    top, bottom = np.asarray(top, dtype=float), np.asarray(bottom, dtype=float)
    fractions = np.linspace(0.0, 1.0, samples)
    shape = (np.cosh(sag * (1.0 - fractions)) - 1.0) / (math.cosh(sag) - 1.0)
    path = top[None, :] + fractions[:, None] * (bottom - top)[None, :]
    path[:, 2] = bottom[2] + (top[2] - bottom[2]) * shape
    return path


def line_mesh(
    path: np.ndarray,
    radius: float,
    service: str = "production",
    banded: bool = False,
    buoyancy: tuple[float, float] | None = None,
    segments: int = 10,
) -> Mesh:
    """Tube for a flowline, jumper, riser or umbilical with optional bands and buoyancy."""
    color = np.asarray(SERVICE_COLORS.get(service, SERVICE_COLORS["production"]))
    path = np.asarray(path, dtype=float)
    cumulative = np.concatenate(
        [[0.0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    )
    fraction = cumulative / max(cumulative[-1], 1e-9)
    radii = np.full(len(path), radius)
    colors = np.tile(color, (len(path), 1))
    if banded:
        band = (np.floor(cumulative / (14.0 * radius)) % 2) == 0
        colors[band] = color * 0.45
    if buoyancy:
        inside = (fraction >= buoyancy[0]) & (fraction <= buoyancy[1])
        bead = (np.floor(cumulative / (5.0 * radius)) % 2) == 0
        radii[inside & bead] = 2.3 * radius
        colors[inside & bead] = np.asarray(YELLOW)
    return m.tube(path, radii, colors, segments)
