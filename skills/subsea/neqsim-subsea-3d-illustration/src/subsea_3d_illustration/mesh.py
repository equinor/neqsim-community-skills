"""Triangle-mesh container and parametric primitives used by the illustration library.

All geometry is in metres in a right-handed frame: ``x`` east, ``y`` north, ``z`` up, with the
mean sea surface at ``z = 0``. Every primitive returns a :class:`Mesh` that carries its own
vertex normals and vertex colours, so parts can be merged, exported and shaded without any
further topology processing.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np

Color = Sequence[float]


def _rgb(color: Color) -> np.ndarray:
    """Return a colour as a float RGB triple in the 0-1 range."""
    value = np.asarray(color, dtype=float).reshape(-1)
    if value.size != 3 or not np.all(np.isfinite(value)):
        raise ValueError("A colour needs three finite components")
    return np.clip(value, 0.0, 1.0)


def hex_color(text: str) -> tuple[float, float, float]:
    """Convert ``#RRGGBB`` to a 0-1 RGB tuple."""
    text = text.lstrip("#")
    if len(text) != 6:
        raise ValueError(f"Expected a #RRGGBB colour, got {text!r}")
    return tuple(int(text[index : index + 2], 16) / 255.0 for index in (0, 2, 4))


@dataclass
class Mesh:
    """Indexed triangle mesh with per-vertex normals and colours."""

    vertices: np.ndarray
    normals: np.ndarray
    faces: np.ndarray
    colors: np.ndarray

    def __post_init__(self) -> None:
        self.vertices = np.asarray(self.vertices, dtype=float).reshape(-1, 3)
        self.normals = np.asarray(self.normals, dtype=float).reshape(-1, 3)
        self.faces = np.asarray(self.faces, dtype=np.int64).reshape(-1, 3)
        self.colors = np.asarray(self.colors, dtype=float).reshape(-1, 3)
        count = len(self.vertices)
        if len(self.normals) != count or len(self.colors) != count:
            raise ValueError("Vertices, normals and colours must have the same length")
        if len(self.faces) and (self.faces.min() < 0 or self.faces.max() >= count):
            raise ValueError("Face index outside the vertex array")

    @staticmethod
    def empty() -> Mesh:
        """Return a mesh without any geometry."""
        zero = np.zeros((0, 3))
        return Mesh(zero, zero, np.zeros((0, 3), dtype=np.int64), zero)

    @staticmethod
    def merge(meshes: Iterable[Mesh]) -> Mesh:
        """Concatenate meshes into one, re-basing the face indices."""
        parts = [mesh for mesh in meshes if mesh is not None and len(mesh.vertices)]
        if not parts:
            return Mesh.empty()
        offsets = np.cumsum([0] + [len(mesh.vertices) for mesh in parts[:-1]])
        return Mesh(
            np.concatenate([mesh.vertices for mesh in parts]),
            np.concatenate([mesh.normals for mesh in parts]),
            np.concatenate(
                [mesh.faces + offset for mesh, offset in zip(parts, offsets)]
            ),
            np.concatenate([mesh.colors for mesh in parts]),
        )

    @property
    def triangle_count(self) -> int:
        """Number of triangles."""
        return len(self.faces)

    def bounds(self) -> tuple[np.ndarray, np.ndarray]:
        """Return the axis-aligned minimum and maximum corner."""
        if not len(self.vertices):
            raise ValueError("An empty mesh has no bounds")
        return self.vertices.min(axis=0), self.vertices.max(axis=0)

    def translated(self, offset: Sequence[float]) -> Mesh:
        """Return a copy moved by ``offset``."""
        return Mesh(
            self.vertices + np.asarray(offset, dtype=float),
            self.normals,
            self.faces,
            self.colors,
        )

    def scaled(self, factor: float) -> Mesh:
        """Return a copy scaled uniformly about the origin."""
        if not math.isfinite(factor) or factor <= 0.0:
            raise ValueError("Scale factor must be positive and finite")
        return Mesh(self.vertices * factor, self.normals, self.faces, self.colors)

    def rotated_z(self, angle_deg: float) -> Mesh:
        """Return a copy rotated counter-clockwise about the vertical axis."""
        return self.transformed(rotation_z(angle_deg))

    def transformed(
        self, rotation: np.ndarray, offset: Sequence[float] = (0.0, 0.0, 0.0)
    ) -> Mesh:
        """Return a copy with a rigid rotation matrix and translation applied."""
        rotation = np.asarray(rotation, dtype=float).reshape(3, 3)
        return Mesh(
            self.vertices @ rotation.T + np.asarray(offset, dtype=float),
            self.normals @ rotation.T,
            self.faces,
            self.colors,
        )

    def recolored(self, color: Color) -> Mesh:
        """Return a copy with one uniform colour."""
        return Mesh(
            self.vertices,
            self.normals,
            self.faces,
            np.tile(_rgb(color), (len(self.vertices), 1)),
        )


def rotation_z(angle_deg: float) -> np.ndarray:
    """Rotation matrix for a counter-clockwise turn about ``z``."""
    angle = math.radians(angle_deg)
    cos_a, sin_a = math.cos(angle), math.sin(angle)
    return np.array([[cos_a, -sin_a, 0.0], [sin_a, cos_a, 0.0], [0.0, 0.0, 1.0]])


def _frame_from_axis(axis: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return two unit vectors that span the plane normal to ``axis``."""
    helper = (
        np.array([0.0, 0.0, 1.0]) if abs(axis[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    )
    first = np.cross(helper, axis)
    first /= np.linalg.norm(first)
    second = np.cross(axis, first)
    return first, second


def box(
    size: Sequence[float],
    center: Sequence[float] = (0.0, 0.0, 0.0),
    color: Color = (0.7, 0.7, 0.7),
) -> Mesh:
    """Axis-aligned box with flat-shaded faces."""
    half = np.asarray(size, dtype=float) / 2.0
    if np.any(half <= 0.0):
        raise ValueError("Box dimensions must be positive")
    vertices, normals, faces = [], [], []
    for axis in range(3):
        for sign in (-1.0, 1.0):
            normal = np.zeros(3)
            normal[axis] = sign
            first, second = (axis + 1) % 3, (axis + 2) % 3
            base = len(vertices)
            for u_sign, v_sign in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                corner = np.zeros(3)
                corner[axis] = sign * half[axis]
                corner[first] = u_sign * half[first]
                corner[second] = v_sign * half[second]
                vertices.append(corner)
                normals.append(normal)
            order = (0, 1, 2, 0, 2, 3) if sign > 0 else (0, 2, 1, 0, 3, 2)
            faces.extend([[base + order[0], base + order[1], base + order[2]]])
            faces.extend([[base + order[3], base + order[4], base + order[5]]])
    vertices = np.asarray(vertices) + np.asarray(center, dtype=float)
    return Mesh(vertices, normals, faces, np.tile(_rgb(color), (len(vertices), 1)))


def member(
    start: Sequence[float],
    end: Sequence[float],
    radius: float,
    color: Color = (0.7, 0.7, 0.7),
    segments: int = 12,
    radius_end: float | None = None,
    capped: bool = True,
) -> Mesh:
    """Straight round bar, pipe spool or frustum between two points."""
    start = np.asarray(start, dtype=float)
    end = np.asarray(end, dtype=float)
    length = float(np.linalg.norm(end - start))
    if length <= 0.0 or radius <= 0.0:
        raise ValueError("A member needs a positive length and radius")
    radius_end = radius if radius_end is None else radius_end
    axis = (end - start) / length
    first, second = _frame_from_axis(axis)
    angles = np.linspace(0.0, 2.0 * math.pi, segments, endpoint=False)
    ring = np.cos(angles)[:, None] * first + np.sin(angles)[:, None] * second
    slope = (radius - radius_end) / length
    side_normals = ring + slope * axis
    side_normals /= np.linalg.norm(side_normals, axis=1)[:, None]
    vertices = [start + radius * ring, end + radius_end * ring]
    normals = [side_normals, side_normals]
    faces = []
    for index in range(segments):
        nxt = (index + 1) % segments
        faces.append([index, nxt, segments + nxt])
        faces.append([index, segments + nxt, segments + index])
    if capped:
        for center, cap_radius, normal in (
            (start, radius, -axis),
            (end, radius_end, axis),
        ):
            if cap_radius <= 0.0:
                continue
            base = sum(len(block) for block in vertices)
            vertices.append(np.vstack([center, center + cap_radius * ring]))
            normals.append(np.tile(normal, (segments + 1, 1)))
            for index in range(segments):
                nxt = (index + 1) % segments
                faces.append([base, base + 1 + index, base + 1 + nxt])
    vertices = np.vstack(vertices)
    return Mesh(
        vertices, np.vstack(normals), faces, np.tile(_rgb(color), (len(vertices), 1))
    )


def cylinder(
    radius: float,
    height: float,
    center: Sequence[float] = (0.0, 0.0, 0.0),
    color: Color = (0.7, 0.7, 0.7),
    axis: str = "z",
    segments: int = 20,
    radius_top: float | None = None,
) -> Mesh:
    """Cylinder or frustum centred on ``center`` along a coordinate axis."""
    direction = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}[axis]
    half = np.asarray(direction) * height / 2.0
    center = np.asarray(center, dtype=float)
    return member(center - half, center + half, radius, color, segments, radius_top)


def sphere(
    radius: float,
    center: Sequence[float] = (0.0, 0.0, 0.0),
    color: Color = (0.7, 0.7, 0.7),
    segments: int = 16,
) -> Mesh:
    """UV sphere."""
    rings = max(segments // 2, 4)
    polar = np.linspace(0.0, math.pi, rings + 1)
    azimuth = np.linspace(0.0, 2.0 * math.pi, segments, endpoint=False)
    normals = np.array(
        [
            [math.sin(p) * math.cos(a), math.sin(p) * math.sin(a), math.cos(p)]
            for p in polar
            for a in azimuth
        ]
    )
    faces = []
    for ring in range(rings):
        for index in range(segments):
            nxt = (index + 1) % segments
            a, b = ring * segments + index, ring * segments + nxt
            c, d = a + segments, b + segments
            faces.append([a, c, d])
            faces.append([a, d, b])
    vertices = normals * radius + np.asarray(center, dtype=float)
    return Mesh(vertices, normals, faces, np.tile(_rgb(color), (len(vertices), 1)))


def quad(corners: Sequence[Sequence[float]], color: Color = (0.7, 0.7, 0.7)) -> Mesh:
    """Flat four-cornered panel (corners given in order around the perimeter)."""
    corners = np.asarray(corners, dtype=float).reshape(4, 3)
    normal = np.cross(corners[1] - corners[0], corners[2] - corners[0])
    length = np.linalg.norm(normal)
    if length <= 0.0:
        raise ValueError("Degenerate panel")
    return Mesh(
        corners,
        np.tile(normal / length, (4, 1)),
        [[0, 1, 2], [0, 2, 3]],
        np.tile(_rgb(color), (4, 1)),
    )


def smooth_normals(vertices: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Area-weighted vertex normals for an indexed mesh."""
    vertices = np.asarray(vertices, dtype=float)
    faces = np.asarray(faces, dtype=np.int64)
    face_normals = np.cross(
        vertices[faces[:, 1]] - vertices[faces[:, 0]],
        vertices[faces[:, 2]] - vertices[faces[:, 0]],
    )
    normals = np.zeros_like(vertices)
    for corner in range(3):
        np.add.at(normals, faces[:, corner], face_normals)
    lengths = np.linalg.norm(normals, axis=1)
    lengths[lengths == 0.0] = 1.0
    return normals / lengths[:, None]


def heightfield(
    x_values: np.ndarray, y_values: np.ndarray, heights: np.ndarray, colors: np.ndarray
) -> Mesh:
    """Regular grid surface ``heights[j, i]`` at ``(x_values[i], y_values[j])``."""
    x_values = np.asarray(x_values, dtype=float)
    y_values = np.asarray(y_values, dtype=float)
    heights = np.asarray(heights, dtype=float)
    columns, rows = len(x_values), len(y_values)
    if heights.shape != (rows, columns) or rows < 2 or columns < 2:
        raise ValueError("Height grid shape must be (len(y_values), len(x_values))")
    grid_x, grid_y = np.meshgrid(x_values, y_values)
    vertices = np.column_stack([grid_x.ravel(), grid_y.ravel(), heights.ravel()])
    index = np.arange(rows * columns).reshape(rows, columns)
    a, b = index[:-1, :-1].ravel(), index[:-1, 1:].ravel()
    c, d = index[1:, :-1].ravel(), index[1:, 1:].ravel()
    faces = np.concatenate([np.column_stack([a, b, d]), np.column_stack([a, d, c])])
    colors = np.asarray(colors, dtype=float).reshape(rows * columns, 3)
    return Mesh(vertices, smooth_normals(vertices, faces), faces, colors)


def loft(
    sections: Sequence[np.ndarray], color: Color = (0.7, 0.7, 0.7), caps: bool = True
) -> Mesh:
    """Skin a surface through closed cross-sections that share a vertex count."""
    rings = [np.asarray(section, dtype=float).reshape(-1, 3) for section in sections]
    count = len(rings[0])
    if len(rings) < 2 or any(len(ring) != count for ring in rings):
        raise ValueError("A loft needs two or more sections with equal vertex counts")
    vertices = np.vstack(rings)
    faces = []
    for ring in range(len(rings) - 1):
        for index in range(count):
            nxt = (index + 1) % count
            a, b = ring * count + index, ring * count + nxt
            faces.append([a, b, b + count])
            faces.append([a, b + count, a + count])
    skin = Mesh(
        vertices,
        smooth_normals(vertices, np.asarray(faces)),
        faces,
        np.tile(_rgb(color), (len(vertices), 1)),
    )
    if not caps:
        return skin
    parts = [skin]
    for ring, flip in ((rings[0], True), (rings[-1], False)):
        center = ring.mean(axis=0)
        normal = np.cross(ring[1] - ring[0], ring[2] - ring[0])
        if np.linalg.norm(normal) == 0.0:
            continue
        normal = normal / np.linalg.norm(normal) * (-1.0 if flip else 1.0)
        cap_vertices = np.vstack([center, ring])
        cap_faces = [[0, 1 + index, 1 + (index + 1) % count] for index in range(count)]
        parts.append(
            Mesh(
                cap_vertices,
                np.tile(normal, (count + 1, 1)),
                cap_faces,
                np.tile(_rgb(color), (count + 1, 1)),
            )
        )
    return Mesh.merge(parts)


def polyline_length(points: np.ndarray) -> float:
    """Length of a polyline."""
    points = np.asarray(points, dtype=float)
    return float(np.linalg.norm(np.diff(points, axis=0), axis=1).sum())


def resample(points: Sequence[Sequence[float]], spacing: float) -> np.ndarray:
    """Resample a polyline to roughly equal spacing, keeping both end points."""
    points = np.asarray(points, dtype=float)
    steps = np.linalg.norm(np.diff(points, axis=0), axis=1)
    keep = np.concatenate([[True], steps > 1e-9])
    points = points[keep]
    if len(points) < 2:
        raise ValueError("A path needs two distinct points")
    cumulative = np.concatenate(
        [[0.0], np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    )
    count = max(math.ceil(cumulative[-1] / spacing), 1) + 1
    targets = np.linspace(0.0, cumulative[-1], count)
    return np.column_stack(
        [
            np.interp(targets, cumulative, points[:, axis])
            for axis in range(points.shape[1])
        ]
    )


def fillet(
    points: Sequence[Sequence[float]], radius: float, steps: int = 6
) -> np.ndarray:
    """Round the interior corners of a polyline with circular arcs of the given radius."""
    points = np.asarray(points, dtype=float)
    if len(points) < 3 or radius <= 0.0:
        return points
    result = [points[0]]
    for index in range(1, len(points) - 1):
        corner = points[index]
        to_previous = points[index - 1] - corner
        to_next = points[index + 1] - corner
        len_previous, len_next = np.linalg.norm(to_previous), np.linalg.norm(to_next)
        if len_previous < 1e-9 or len_next < 1e-9:
            continue
        to_previous, to_next = to_previous / len_previous, to_next / len_next
        cos_angle = float(np.clip(np.dot(to_previous, to_next), -1.0, 1.0))
        angle = math.acos(cos_angle)
        if angle < 1e-3 or abs(math.pi - angle) < 1e-3:
            result.append(corner)
            continue
        setback = min(
            radius / math.tan(angle / 2.0), 0.45 * len_previous, 0.45 * len_next
        )
        arc_radius = setback * math.tan(angle / 2.0)
        bisector = to_previous + to_next
        bisector /= np.linalg.norm(bisector)
        center = corner + bisector * arc_radius / math.sin(angle / 2.0)
        start = corner + to_previous * setback - center
        end = corner + to_next * setback - center
        sweep = math.acos(
            float(np.clip(np.dot(start, end) / (arc_radius**2), -1.0, 1.0))
        )
        for step in range(steps + 1):
            fraction = step / steps
            weight_a = math.sin((1.0 - fraction) * sweep) / math.sin(sweep)
            weight_b = math.sin(fraction * sweep) / math.sin(sweep)
            result.append(center + weight_a * start + weight_b * end)
    result.append(points[-1])
    return np.asarray(result)


def spline(points: Sequence[Sequence[float]], samples_per_span: int = 12) -> np.ndarray:
    """Centripetal Catmull-Rom curve through the given points."""
    points = np.asarray(points, dtype=float)
    if len(points) < 3:
        return points
    padded = np.vstack([2 * points[0] - points[1], points, 2 * points[-1] - points[-2]])
    result = []
    for index in range(1, len(padded) - 2):
        p0, p1, p2, p3 = padded[index - 1 : index + 3]
        t0 = 0.0
        t1 = t0 + max(np.linalg.norm(p1 - p0), 1e-9) ** 0.5
        t2 = t1 + max(np.linalg.norm(p2 - p1), 1e-9) ** 0.5
        t3 = t2 + max(np.linalg.norm(p3 - p2), 1e-9) ** 0.5
        for t in np.linspace(t1, t2, samples_per_span, endpoint=False):
            a1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
            a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
            a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
            b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
            b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
            result.append((t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2)
    result.append(points[-1])
    return np.asarray(result)


def tube(
    points: Sequence[Sequence[float]],
    radius: float | Sequence[float],
    color: Color | np.ndarray = (0.7, 0.7, 0.7),
    segments: int = 10,
    capped: bool = True,
) -> Mesh:
    """Round tube swept along a polyline using rotation-minimising frames.

    ``radius`` and ``color`` may be given per path point, which is how banded lines and
    buoyancy sections are drawn.
    """
    points = np.asarray(points, dtype=float)
    steps = np.linalg.norm(np.diff(points, axis=0), axis=1)
    keep = np.concatenate([[True], steps > 1e-9])
    radii = np.broadcast_to(np.asarray(radius, dtype=float), (len(points),))[keep]
    ring_colors = np.asarray(color, dtype=float)
    if ring_colors.ndim == 1:
        ring_colors = np.tile(_rgb(ring_colors), (len(points), 1))
    ring_colors = ring_colors[keep]
    points = points[keep]
    count = len(points)
    if count < 2:
        raise ValueError("A tube needs two distinct points")
    if np.any(radii <= 0.0):
        raise ValueError("Tube radius must be positive")
    tangents = np.gradient(points, axis=0)
    tangents /= np.linalg.norm(tangents, axis=1)[:, None]
    first, _ = _frame_from_axis(tangents[0])
    angles = np.linspace(0.0, 2.0 * math.pi, segments, endpoint=False)
    cos_a, sin_a = np.cos(angles)[:, None], np.sin(angles)[:, None]
    vertices = np.empty((count, segments, 3))
    normals = np.empty((count, segments, 3))
    for index in range(count):
        tangent = tangents[index]
        first = first - np.dot(first, tangent) * tangent
        norm = np.linalg.norm(first)
        if norm < 1e-9:
            first, _ = _frame_from_axis(tangent)
        else:
            first = first / norm
        second = np.cross(tangent, first)
        ring = cos_a * first + sin_a * second
        vertices[index] = points[index] + radii[index] * ring
        normals[index] = ring
    faces = []
    for ring in range(count - 1):
        base, nxt_base = ring * segments, (ring + 1) * segments
        for index in range(segments):
            nxt = (index + 1) % segments
            faces.append([base + index, base + nxt, nxt_base + nxt])
            faces.append([base + index, nxt_base + nxt, nxt_base + index])
    skin = Mesh(
        vertices.reshape(-1, 3),
        normals.reshape(-1, 3),
        faces,
        np.repeat(ring_colors, segments, axis=0),
    )
    if not capped:
        return skin
    parts = [skin]
    for index, sign in ((0, -1.0), (count - 1, 1.0)):
        cap_vertices = np.vstack([points[index], vertices[index]])
        cap_faces = [
            [0, 1 + step, 1 + (step + 1) % segments] for step in range(segments)
        ]
        parts.append(
            Mesh(
                cap_vertices,
                np.tile(sign * tangents[index], (segments + 1, 1)),
                cap_faces,
                np.tile(ring_colors[index], (segments + 1, 1)),
            )
        )
    return Mesh.merge(parts)
