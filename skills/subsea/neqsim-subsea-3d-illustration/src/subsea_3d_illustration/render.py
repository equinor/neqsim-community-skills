"""Deterministic software renderer for subsea illustration scenes.

The renderer is a small z-buffer rasteriser written with NumPy only. It needs no GPU, display,
network or native 3-D library, so an agent can produce the same picture on a laptop, in CI or
inside a container. Shading is deferred: one geometry pass stores the nearest triangle per
sample, and vectorised image passes add key-light shadows, ambient occlusion, technical
outlines, water tint or fog, translucent layers and anti-aliasing.
"""

from __future__ import annotations

import math
import struct
import zlib
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .mesh import Mesh

#: Shading parameters per material name. ``layer`` selects the opaque pass or one of the two
#: translucent passes; ``grid`` draws a reference grid; ``outline`` enables contour lines.
MATERIALS: dict[str, dict[str, float | str | bool]] = {
    "painted": {"specular": 0.22, "shininess": 28.0, "outline": True},
    "steel": {"specular": 0.45, "shininess": 55.0, "outline": True},
    "matte": {"specular": 0.04, "shininess": 8.0, "outline": True},
    "line": {"specular": 0.25, "shininess": 24.0, "outline": True},
    "seabed": {"specular": 0.0, "shininess": 1.0, "outline": False, "grid": True},
    "soil": {"specular": 0.0, "shininess": 1.0, "outline": False},
    "emissive": {"specular": 0.0, "shininess": 1.0, "outline": False, "emissive": 1.0},
    "glass": {"specular": 0.5, "shininess": 60.0, "alpha": 0.3, "layer": "glass"},
    "water": {"specular": 0.5, "shininess": 90.0, "alpha": 0.17, "layer": "water"},
}


@dataclass
class Camera:
    """Look-at camera. Set ``ortho_height`` (metres) for an orthographic view."""

    eye: Sequence[float]
    target: Sequence[float]
    fov_deg: float = 32.0
    up: Sequence[float] = (0.0, 0.0, 1.0)
    ortho_height: float | None = None
    near: float | None = None

    def basis(self) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Return eye position and the right, up and forward unit vectors."""
        eye = np.asarray(self.eye, dtype=float)
        forward = np.asarray(self.target, dtype=float) - eye
        length = np.linalg.norm(forward)
        if length <= 0.0:
            raise ValueError("Camera eye and target must differ")
        forward = forward / length
        up = np.asarray(self.up, dtype=float)
        right = np.cross(forward, up)
        if np.linalg.norm(right) < 1e-9:
            right = np.cross(forward, np.array([0.0, 1.0, 0.0]))
        right = right / np.linalg.norm(right)
        return eye, right, np.cross(right, forward), forward

    def focal(self, height: float) -> float:
        """Pixels per unit of view-plane tangent (perspective) or per metre (orthographic)."""
        if self.ortho_height:
            return height / self.ortho_height
        return (height / 2.0) / math.tan(math.radians(self.fov_deg) / 2.0)

    def view_coordinates(self, points: np.ndarray) -> np.ndarray:
        """Return camera-space ``(right, up, forward)`` coordinates of world points."""
        eye, right, up, forward = self.basis()
        relative = np.asarray(points, dtype=float).reshape(-1, 3) - eye
        return np.column_stack([relative @ right, relative @ up, relative @ forward])

    def project(
        self, points: np.ndarray, width: int, height: int
    ) -> tuple[np.ndarray, np.ndarray]:
        """Project world points to pixel coordinates; also return forward depth in metres."""
        view = self.view_coordinates(points)
        focal = self.focal(height)
        depth = view[:, 2]
        if self.ortho_height:
            scale = np.full(len(view), focal)
        else:
            scale = focal / np.where(depth > 1e-9, depth, np.nan)
        pixels = np.column_stack(
            [width / 2.0 + view[:, 0] * scale, height / 2.0 - view[:, 1] * scale]
        )
        return pixels, depth


@dataclass
class RenderSettings:
    """Options controlling picture size and the illustration style."""

    width: int = 1600
    height: int = 1000
    supersample: int = 2
    style: str = "auto"
    light_direction: Sequence[float] = (-0.42, -0.5, 0.76)
    shadows: bool = True
    shadow_resolution: int = 1800
    ambient_occlusion: bool = True
    outlines: bool = True
    grid_spacing_m: float | None = None
    fog_distance_m: float | None = None
    exposure: float = 1.0

    def __post_init__(self) -> None:
        if self.width < 64 or self.height < 64:
            raise ValueError("Picture must be at least 64 x 64 pixels")
        if self.supersample not in (1, 2, 3):
            raise ValueError("supersample must be 1, 2 or 3")
        if self.style not in ("auto", "diorama", "underwater"):
            raise ValueError("style must be 'auto', 'diorama' or 'underwater'")


@dataclass
class RenderResult:
    """Rendered picture plus the buffers needed to label and check it."""

    image: np.ndarray
    object_ids: np.ndarray
    depth: np.ndarray
    camera: Camera
    style: str
    object_names: list[str]
    grid_spacing_m: float | None = None
    pixel_counts: dict[str, int] = field(default_factory=dict)

    @property
    def width(self) -> int:
        """Picture width in pixels."""
        return int(self.image.shape[1])

    @property
    def height(self) -> int:
        """Picture height in pixels."""
        return int(self.image.shape[0])

    def project(self, points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Project world points to picture pixels and forward depth."""
        return self.camera.project(points, self.width, self.height)

    def coverage(self) -> float:
        """Fraction of the picture covered by scene geometry."""
        return float((self.object_ids >= 0).mean())

    def save_png(self, path: str | Path) -> Path:
        """Write the picture as an RGB PNG without any imaging dependency."""
        return write_png(path, self.image)


def write_png(path: str | Path, image: np.ndarray) -> Path:
    """Write an ``(H, W, 3)`` uint8 array as a PNG file."""
    image = np.ascontiguousarray(image, dtype=np.uint8)
    if image.ndim != 3 or image.shape[2] != 3:
        raise ValueError("Expected an (H, W, 3) RGB image")
    height, width = image.shape[:2]
    raw = np.empty((height, width * 3 + 1), dtype=np.uint8)
    raw[:, 0] = 0
    raw[:, 1:] = image.reshape(height, width * 3)

    def chunk(tag: bytes, payload: bytes) -> bytes:
        body = tag + payload
        return (
            struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body))
        )

    data = b"\x89PNG\r\n\x1a\n"
    data += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    data += chunk(b"IDAT", zlib.compress(raw.tobytes(), 6))
    data += chunk(b"IEND", b"")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _srgb_to_linear(color: np.ndarray) -> np.ndarray:
    return np.power(np.clip(color, 0.0, 1.0), 2.2)


def _linear_to_srgb(color: np.ndarray) -> np.ndarray:
    return np.power(np.clip(color, 0.0, 1.0), 1.0 / 2.2)


def _clip_near(
    view: np.ndarray, faces: np.ndarray, attributes: list[np.ndarray], near: float
) -> tuple[np.ndarray, np.ndarray, list[np.ndarray], np.ndarray]:
    """Clip triangles against the near plane, interpolating all vertex attributes.

    Returns the extended view-space vertices, the new face list, the extended attribute arrays
    and, per new face, the index of the face it came from.
    """
    depth = view[:, 2]
    in_front = depth[faces] > near
    count_front = in_front.sum(axis=1)
    keep = count_front == 3
    source = np.nonzero(keep)[0]
    straddling = np.nonzero((count_front > 0) & (count_front < 3))[0]
    if not len(straddling):
        return view, faces[keep], attributes, source
    new_view = [view]
    new_attributes = [[attribute] for attribute in attributes]
    new_faces = [faces[keep]]
    new_source = [source]
    next_index = len(view)
    for face_index in straddling:
        corners = faces[face_index]
        polygon = []
        for position in range(3):
            a, b = corners[position], corners[(position + 1) % 3]
            a_in, b_in = depth[a] > near, depth[b] > near
            if a_in:
                polygon.append(int(a))
            if a_in != b_in:
                fraction = (near - depth[a]) / (depth[b] - depth[a])
                new_view.append((view[a] + fraction * (view[b] - view[a]))[None, :])
                for store, attribute in zip(new_attributes, attributes):
                    store.append(
                        (attribute[a] + fraction * (attribute[b] - attribute[a]))[
                            None, :
                        ]
                    )
                polygon.append(next_index)
                next_index += 1
        for step in range(1, len(polygon) - 1):
            new_faces.append(np.array([[polygon[0], polygon[step], polygon[step + 1]]]))
            new_source.append(np.array([face_index]))
    return (
        np.vstack(new_view),
        np.vstack(new_faces),
        [np.vstack(store) for store in new_attributes],
        np.concatenate(new_source),
    )


def _rasterize(
    screen_x: np.ndarray,
    screen_y: np.ndarray,
    key: np.ndarray,
    faces: np.ndarray,
    width: int,
    height: int,
) -> tuple[np.ndarray, np.ndarray, tuple[np.ndarray, ...]]:
    """Z-buffer rasterisation; a larger ``key`` is nearer the viewer.

    Returns the nearest triangle index per sample (-1 where empty), the key buffer and the
    edge-function coefficients needed to rebuild barycentric coordinates afterwards.
    """
    x0, x1, x2 = screen_x[faces[:, 0]], screen_x[faces[:, 1]], screen_x[faces[:, 2]]
    y0, y1, y2 = screen_y[faces[:, 0]], screen_y[faces[:, 1]], screen_y[faces[:, 2]]
    area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
    sign = np.where(area < 0.0, -1.0, 1.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        inv_area = 1.0 / np.abs(area)
    # Edge functions w_i(x, y) = a_i * x + b_i * y + c_i, positive inside the triangle.
    a0, b0 = -(y2 - y1) * sign, (x2 - x1) * sign
    a1, b1 = -(y0 - y2) * sign, (x0 - x2) * sign
    a2, b2 = -(y1 - y0) * sign, (x1 - x0) * sign
    c0 = -(a0 * x1 + b0 * y1)
    c1 = -(a1 * x2 + b1 * y2)
    c2 = -(a2 * x0 + b2 * y0)
    k0, k1, k2 = key[faces[:, 0]], key[faces[:, 1]], key[faces[:, 2]]
    min_x = np.ceil(np.minimum(np.minimum(x0, x1), x2) - 0.5)
    max_x = np.floor(np.maximum(np.maximum(x0, x1), x2) - 0.5)
    min_y = np.ceil(np.minimum(np.minimum(y0, y1), y2) - 0.5)
    max_y = np.floor(np.maximum(np.maximum(y0, y1), y2) - 0.5)
    finite = np.isfinite(area) & np.isfinite(k0 + k1 + k2) & (np.abs(area) > 1e-12)
    min_x = np.clip(np.where(finite, min_x, 1), 0, width - 1).astype(np.int64)
    max_x = np.clip(np.where(finite, max_x, 0), -1, width - 1).astype(np.int64)
    min_y = np.clip(np.where(finite, min_y, 1), 0, height - 1).astype(np.int64)
    max_y = np.clip(np.where(finite, max_y, 0), -1, height - 1).astype(np.int64)
    visible = np.nonzero(finite & (min_x <= max_x) & (min_y <= max_y))[0]
    key_buffer = np.full((height, width), -np.inf, dtype=np.float64)
    index_buffer = np.full((height, width), -1, dtype=np.int32)
    centers_x = np.arange(width) + 0.5
    centers_y = np.arange(height) + 0.5
    coefficients = (a0, b0, c0, a1, b1, c1, a2, b2, c2, inv_area)
    rows = [values.tolist() for values in coefficients + (k0, k1, k2)]
    boxes = [values.tolist() for values in (min_x, max_x, min_y, max_y)]
    for face in visible.tolist():
        left, right, top, bottom = (
            boxes[0][face],
            boxes[1][face],
            boxes[2][face],
            boxes[3][face],
        )
        xs = centers_x[left : right + 1]
        ys = centers_y[top : bottom + 1]
        w0 = rows[0][face] * xs + (rows[1][face] * ys + rows[2][face])[:, None]
        w1 = rows[3][face] * xs + (rows[4][face] * ys + rows[5][face])[:, None]
        w2 = rows[6][face] * xs + (rows[7][face] * ys + rows[8][face])[:, None]
        inside = (w0 >= 0.0) & (w1 >= 0.0) & (w2 >= 0.0)
        if not inside.any():
            continue
        value = (
            w0 * rows[10][face] + w1 * rows[11][face] + w2 * rows[12][face]
        ) * rows[9][face]
        target = key_buffer[top : bottom + 1, left : right + 1]
        inside &= value > target
        target[inside] = value[inside]
        index_buffer[top : bottom + 1, left : right + 1][inside] = face
    return index_buffer, key_buffer, coefficients


def _barycentric(
    coefficients: tuple[np.ndarray, ...],
    triangle: np.ndarray,
    x: np.ndarray,
    y: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Screen-space barycentric weights for samples ``(x, y)`` inside ``triangle``."""
    a0, b0, c0, a1, b1, c1, a2, b2, c2, inv_area = coefficients
    w0 = (a0[triangle] * x + b0[triangle] * y + c0[triangle]) * inv_area[triangle]
    w1 = (a1[triangle] * x + b1[triangle] * y + c1[triangle]) * inv_area[triangle]
    w2 = (a2[triangle] * x + b2[triangle] * y + c2[triangle]) * inv_area[triangle]
    return w0, w1, w2


def _material_table(materials: list[str]) -> dict[str, np.ndarray]:
    """Vectorise the per-object material properties."""
    table = {
        key: np.zeros(len(materials))
        for key in ("specular", "shininess", "emissive", "grid", "outline", "alpha")
    }
    for index, name in enumerate(materials):
        properties = MATERIALS.get(name, MATERIALS["painted"])
        table["specular"][index] = float(properties.get("specular", 0.2))
        table["shininess"][index] = float(properties.get("shininess", 20.0))
        table["emissive"][index] = float(properties.get("emissive", 0.0))
        table["grid"][index] = 1.0 if properties.get("grid") else 0.0
        table["outline"][index] = 1.0 if properties.get("outline", True) else 0.0
        table["alpha"][index] = float(properties.get("alpha", 1.0))
    return table


def _nice_spacing(extent: float) -> float:
    """Round a length to 1, 2 or 5 times a power of ten."""
    if extent <= 0.0 or not math.isfinite(extent):
        return 1.0
    exponent = math.floor(math.log10(extent))
    fraction = extent / 10**exponent
    step = (
        1.0
        if fraction < 1.5
        else 2.0 if fraction < 3.5 else 5.0 if fraction < 7.5 else 10.0
    )
    return step * 10**exponent


class _Geometry:
    """Concatenated world-space geometry of the objects drawn in one pass."""

    def __init__(self, meshes: list[Mesh], object_index: list[int]) -> None:
        merged = Mesh.merge(meshes)
        self.vertices = merged.vertices
        self.normals = merged.normals
        self.colors = merged.colors
        self.faces = merged.faces
        self.face_object = np.concatenate(
            [
                np.full(len(mesh.faces), index, dtype=np.int32)
                for mesh, index in zip(meshes, object_index)
            ]
            or [np.zeros(0, dtype=np.int32)]
        )

    def __len__(self) -> int:
        return len(self.faces)


class _Pass:
    """One rasterised geometry pass with per-sample world attributes."""

    def __init__(
        self, geometry: _Geometry, camera: Camera, width: int, height: int
    ) -> None:
        self.width, self.height = width, height
        view = camera.view_coordinates(geometry.vertices)
        extent = float(np.ptp(view[:, 2])) if len(view) else 1.0
        near = camera.near if camera.near else max(extent * 1e-4, 0.05)
        attributes = [geometry.vertices, geometry.normals, geometry.colors]
        if camera.ortho_height:
            faces, source = geometry.faces, np.arange(len(geometry.faces))
        else:
            view, faces, attributes, source = _clip_near(
                view, geometry.faces, attributes, near
            )
        self.positions, self.vertex_normals, self.vertex_colors = attributes
        self.faces = faces
        self.face_object = geometry.face_object[source]
        focal = camera.focal(height)
        depth = view[:, 2]
        if camera.ortho_height:
            scale = np.full(len(view), focal)
            self.key = -depth
            self.inverse_depth = None
        else:
            safe_depth = np.where(depth > 0.0, depth, np.nan)
            scale = focal / safe_depth
            self.key = 1.0 / safe_depth
            self.inverse_depth = self.key
        screen_x = width / 2.0 + view[:, 0] * scale
        screen_y = height / 2.0 - view[:, 1] * scale
        self.index, self.key_buffer, coefficients = _rasterize(
            screen_x, screen_y, self.key, faces, width, height
        )
        rows, columns = np.nonzero(self.index >= 0)
        self.rows, self.columns = rows, columns
        triangle = self.index[rows, columns]
        w0, w1, w2 = _barycentric(coefficients, triangle, columns + 0.5, rows + 0.5)
        corners = faces[triangle]
        if self.inverse_depth is not None:
            w0 = w0 * self.inverse_depth[corners[:, 0]]
            w1 = w1 * self.inverse_depth[corners[:, 1]]
            w2 = w2 * self.inverse_depth[corners[:, 2]]
        total = w0 + w1 + w2
        total[total == 0.0] = 1.0
        weights = (w0 / total, w1 / total, w2 / total)
        self.object = self.face_object[triangle]
        self.world = self._interpolate(self.positions, corners, weights)
        normal = self._interpolate(self.vertex_normals, corners, weights)
        length = np.linalg.norm(normal, axis=1)
        length[length == 0.0] = 1.0
        self.normal = normal / length[:, None]
        self.albedo = self._interpolate(self.vertex_colors, corners, weights)
        self.depth = self.world @ camera.basis()[3] - np.dot(
            camera.eye, camera.basis()[3]
        )

    @staticmethod
    def _interpolate(
        values: np.ndarray, corners: np.ndarray, weights: tuple[np.ndarray, ...]
    ) -> np.ndarray:
        result = values[corners[:, 0]] * weights[0][:, None]
        result += values[corners[:, 1]] * weights[1][:, None]
        result += values[corners[:, 2]] * weights[2][:, None]
        return result


def _shadow_factor(
    receivers: np.ndarray,
    normals: np.ndarray,
    casters: _Geometry,
    light: np.ndarray,
    resolution: int,
) -> np.ndarray:
    """Fraction of key light reaching each receiver point (soft-edged shadow map)."""
    if not len(casters) or not len(receivers):
        return np.ones(len(receivers))
    helper = (
        np.array([0.0, 0.0, 1.0]) if abs(light[2]) < 0.95 else np.array([1.0, 0.0, 0.0])
    )
    right = np.cross(helper, light)
    right /= np.linalg.norm(right)
    up = np.cross(light, right)
    receiver_u, receiver_v = receivers @ right, receivers @ up
    receiver_key = receivers @ light
    # The map only has to cover the part of the picture that a caster can reach: fitting it to
    # the casters keeps the texels small when the visible seabed runs to the horizon.
    caster_u, caster_v = casters.vertices @ right, casters.vertices @ up
    low_u, high_u = max(receiver_u.min(), caster_u.min()), min(
        receiver_u.max(), caster_u.max()
    )
    low_v, high_v = max(receiver_v.min(), caster_v.min()), min(
        receiver_v.max(), caster_v.max()
    )
    if high_u <= low_u or high_v <= low_v:
        return np.ones(len(receivers))
    span = max(high_u - low_u, high_v - low_v, 1e-6) * 1.02
    texel = span / resolution
    center_u, center_v = (low_u + high_u) / 2.0, (low_v + high_v) / 2.0

    def to_map(u: np.ndarray, v: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        return (u - center_u) / texel + resolution / 2.0, (
            v - center_v
        ) / texel + resolution / 2.0

    caster_x, caster_y = to_map(caster_u, caster_v)
    _, key_buffer, _ = _rasterize(
        caster_x,
        caster_y,
        casters.vertices @ light,
        casters.faces,
        resolution,
        resolution,
    )
    map_x, map_y = to_map(receiver_u, receiver_v)
    cos_incidence = np.clip(np.abs(normals @ light), 0.08, 1.0)
    bias = texel * (1.2 + 1.6 * np.sqrt(1.0 - cos_incidence**2) / cos_incidence)
    lit = np.zeros(len(receivers))
    offsets = ((-0.75, -0.25), (0.25, -0.75), (0.75, 0.25), (-0.25, 0.75), (0.0, 0.0))
    for offset_x, offset_y in offsets:
        columns = np.clip((map_x + offset_x).astype(np.int64), 0, resolution - 1)
        rows = np.clip((map_y + offset_y).astype(np.int64), 0, resolution - 1)
        lit += receiver_key + bias >= key_buffer[rows, columns]
    outside = (map_x < 0) | (map_x >= resolution) | (map_y < 0) | (map_y >= resolution)
    return np.where(outside, 1.0, lit / len(offsets))


def _ambient_occlusion(
    world: np.ndarray,
    normal: np.ndarray,
    covered: np.ndarray,
    pixel_size: np.ndarray,
) -> np.ndarray:
    """Tangent-plane screen-space ambient occlusion on a regular image grid."""
    height, width = covered.shape
    rows, columns = np.mgrid[0:height, 0:width]
    occlusion = np.zeros((height, width))
    directions = [
        (math.cos(angle), math.sin(angle))
        for angle in np.linspace(0, 2 * math.pi, 8, False)
    ]
    radii = (max(height // 220, 2), max(height // 70, 5), max(height // 28, 9))
    samples = 0
    for radius in radii:
        for direction_x, direction_y in directions:
            sample_rows = np.clip(rows + round(direction_y * radius), 0, height - 1)
            sample_columns = np.clip(
                columns + round(direction_x * radius), 0, width - 1
            )
            offset = world[sample_rows, sample_columns] - world
            distance = np.linalg.norm(offset, axis=2)
            distance[distance == 0.0] = 1e-9
            elevation = np.einsum("ijk,ijk->ij", offset, normal) / distance
            expected = radius * pixel_size
            falloff = np.clip(2.5 - distance / np.maximum(expected, 1e-9), 0.0, 1.0)
            occlusion += (
                covered[sample_rows, sample_columns]
                * np.clip(elevation - 0.12, 0.0, 1.0)
                * falloff
            )
            samples += 1
    return np.clip(1.0 - 1.9 * occlusion / samples, 0.25, 1.0)


def _edge_mask(
    object_id: np.ndarray,
    depth: np.ndarray,
    normal: np.ndarray,
    outline_enabled: np.ndarray,
    thickness: int,
) -> np.ndarray:
    """Contour, crease and silhouette lines for the technical-illustration look."""
    height, width = object_id.shape
    edge = np.zeros((height, width))
    for shift_row, shift_column in ((0, 1), (1, 0)):
        a = (slice(0, height - shift_row), slice(0, width - shift_column))
        b = (slice(shift_row, height), slice(shift_column, width))
        either = outline_enabled[a] | outline_enabled[b]
        both = outline_enabled[a] & outline_enabled[b]
        different = (object_id[a] != object_id[b]) & either
        near = np.minimum(depth[a], depth[b])
        jump = both & (np.abs(depth[a] - depth[b]) > 0.012 * near + 1e-9)
        crease = both & (np.einsum("ijk,ijk->ij", normal[a], normal[b]) < 0.55)
        strength = np.maximum(
            np.where(different | jump, 1.0, 0.0), np.where(crease, 0.55, 0.0)
        )
        edge[a] = np.maximum(edge[a], strength)
        edge[b] = np.maximum(edge[b], strength * (different | jump))
    for _ in range(max(thickness - 1, 0)):
        grown = edge.copy()
        grown[1:, :] = np.maximum(grown[1:, :], edge[:-1, :])
        grown[:, 1:] = np.maximum(grown[:, 1:], edge[:, :-1])
        edge = grown
    return edge


def _background(
    camera: Camera, width: int, height: int, style: str, fog_color: np.ndarray
) -> np.ndarray:
    """Backdrop in linear colour: studio gradient (diorama) or water column (underwater)."""
    rows = (np.arange(height) + 0.5) / height
    if style == "diorama":
        top = _srgb_to_linear(np.array([0.93, 0.96, 0.985]))
        bottom = _srgb_to_linear(np.array([0.74, 0.81, 0.87]))
        gradient = top + (bottom - top) * (rows**1.3)[:, None]
        return np.repeat(gradient[:, None, :], width, axis=1)
    _, _, up, forward = camera.basis()
    focal = camera.focal(height)
    tangent = (height / 2.0 - (np.arange(height) + 0.5)) / focal
    if camera.ortho_height:
        vertical = np.full(height, forward[2])
    else:
        ray = forward[None, :] + tangent[:, None] * up[None, :]
        vertical = ray[:, 2] / np.linalg.norm(ray, axis=1)
    surface = _srgb_to_linear(np.array([0.36, 0.66, 0.80]))
    deep = _srgb_to_linear(np.array([0.015, 0.07, 0.15]))
    upward = np.clip(vertical, 0.0, 1.0) ** 0.7
    downward = np.clip(-vertical, 0.0, 1.0) ** 0.6
    gradient = fog_color + (surface - fog_color) * upward[:, None]
    gradient = gradient + (deep - gradient) * downward[:, None]
    return np.repeat(gradient[:, None, :], width, axis=1)


def render_scene(
    scene, camera: Camera, settings: RenderSettings | None = None
) -> RenderResult:
    """Render a :class:`~subsea_3d_illustration.scene.Scene` to an RGB picture.

    ``style='diorama'`` draws a cut block of seabed and water on a studio backdrop and is meant
    for field overviews seen from above the sea surface. ``style='underwater'`` adds distance
    haze and a water-column backdrop and is meant for equipment close-ups. ``'auto'`` picks the
    style from the camera height.
    """
    settings = settings or RenderSettings()
    eye = np.asarray(camera.eye, dtype=float)
    style = settings.style
    if style == "auto":
        style = "diorama" if eye[2] > 0.0 else "underwater"
    scale = settings.supersample
    width, height = settings.width * scale, settings.height * scale
    objects = [item for item in scene.objects if len(item.mesh.faces)]
    names = [item.name for item in objects]
    layers = [
        str(MATERIALS.get(item.material, MATERIALS["painted"]).get("layer", "opaque"))
        for item in objects
    ]
    table = _material_table([item.material for item in objects])
    light = np.asarray(settings.light_direction, dtype=float)
    light = light / np.linalg.norm(light)
    _, _, _, forward = camera.basis()

    opaque_index = [index for index, layer in enumerate(layers) if layer == "opaque"]
    if not opaque_index:
        raise ValueError("The scene has no opaque geometry to draw")
    geometry = _Geometry([objects[index].mesh for index in opaque_index], opaque_index)
    main = _Pass(geometry, camera, width, height)
    if not len(main.rows):
        raise ValueError("Nothing is visible from this camera")

    focal = camera.focal(height)
    view_vector = main.world - eye
    distance = np.linalg.norm(view_vector, axis=1)
    distance[distance == 0.0] = 1e-9
    view_vector = view_vector / distance[:, None]
    if camera.ortho_height:
        view_vector = np.tile(forward, (len(distance), 1))
    normal = main.normal
    facing_away = np.einsum("ij,ij->i", normal, view_vector) > 0.0
    normal = np.where(facing_away[:, None], -normal, normal)
    object_of = main.object
    albedo = _srgb_to_linear(main.albedo)

    # Reference grid on the seabed, sized to the visible extent unless given.
    grid_spacing = settings.grid_spacing_m
    seabed = table["grid"][object_of] > 0.0
    if grid_spacing is None and seabed.any():
        visible = main.world[seabed]
        span = np.percentile(visible[:, :2], 95, axis=0) - np.percentile(
            visible[:, :2], 5, axis=0
        )
        grid_spacing = _nice_spacing(float(span.max()) / 9.0)
    if grid_spacing and seabed.any():
        pixel_world = (
            distance[seabed] / focal
            if not camera.ortho_height
            else np.full(seabed.sum(), 1.0 / focal)
        )
        incidence = np.clip(
            np.abs(np.einsum("ij,ij->i", normal[seabed], view_vector[seabed])),
            0.05,
            1.0,
        )
        footprint = pixel_world / incidence
        line = np.zeros(seabed.sum())
        for axis in (0, 1):
            cell = main.world[seabed, axis] / grid_spacing
            offset = np.abs(cell - np.round(cell)) * grid_spacing
            half_width = 0.9 * scale * footprint
            fade = np.clip(1.6 - footprint * scale * 6.0 / grid_spacing, 0.0, 1.0)
            line = np.maximum(
                line,
                np.clip(1.0 - offset / np.maximum(half_width, 1e-9), 0.0, 1.0) * fade,
            )
        albedo[seabed] *= (1.0 - 0.3 * line)[:, None]

    # Key light with shadow map.
    diffuse = np.clip(normal @ light, 0.0, 1.0)
    shadow = np.ones(len(diffuse))
    if settings.shadows:
        caster_index = [index for index in opaque_index if objects[index].cast_shadow]
        if caster_index:
            casters = _Geometry(
                [objects[index].mesh for index in caster_index], caster_index
            )
            receives = np.ones(len(diffuse), dtype=bool)
            if style == "diorama":
                receives = main.world[:, 2] < 0.0
            if receives.any():
                shadow[receives] = _shadow_factor(
                    main.world[receives],
                    normal[receives],
                    casters,
                    light,
                    settings.shadow_resolution,
                )
                # Detail cascade: when the picture runs far past its subject, shade the part
                # around the camera target again with a map fitted to that part only.
                eye = np.asarray(camera.eye, dtype=float)
                reach = 1.6 * float(
                    np.linalg.norm(np.asarray(camera.target, dtype=float) - eye)
                )
                near = receives & (np.linalg.norm(main.world - eye, axis=1) <= reach)
                if near.any() and near.sum() < receives.sum():
                    shadow[near] = _shadow_factor(
                        main.world[near],
                        normal[near],
                        casters,
                        light,
                        settings.shadow_resolution,
                    )

    # Ambient occlusion on the final-resolution grid.
    occlusion = np.ones(len(diffuse))
    if settings.ambient_occlusion:
        final_rows, final_columns = main.rows // scale, main.columns // scale
        grid_world = np.zeros((settings.height, settings.width, 3))
        grid_normal = np.zeros((settings.height, settings.width, 3))
        grid_cover = np.zeros((settings.height, settings.width))
        grid_pixel = np.ones((settings.height, settings.width))
        grid_world[final_rows, final_columns] = main.world
        grid_normal[final_rows, final_columns] = normal
        grid_cover[final_rows, final_columns] = 1.0
        final_focal = camera.focal(settings.height)
        grid_pixel[final_rows, final_columns] = (
            1.0 / final_focal if camera.ortho_height else main.depth / final_focal
        )
        occlusion = _ambient_occlusion(grid_world, grid_normal, grid_cover, grid_pixel)[
            final_rows, final_columns
        ]

    sky = _srgb_to_linear(np.array([0.80, 0.90, 1.0]))
    ground = _srgb_to_linear(np.array([0.34, 0.33, 0.36]))
    if style == "underwater":
        sky = _srgb_to_linear(np.array([0.66, 0.86, 0.95]))
        ground = _srgb_to_linear(np.array([0.16, 0.26, 0.33]))
    hemisphere = ground + (sky - ground) * (0.5 + 0.5 * normal[:, 2])[:, None]
    headlight = np.clip(-np.einsum("ij,ij->i", normal, view_vector), 0.0, 1.0)
    half_vector = light - view_vector
    half_vector /= np.linalg.norm(half_vector, axis=1)[:, None]
    specular = (
        np.clip(np.einsum("ij,ij->i", normal, half_vector), 0.0, 1.0)
        ** table["shininess"][object_of]
        * table["specular"][object_of]
    )
    key_color = np.array([1.0, 0.97, 0.9]) * 1.05
    lighting = (
        hemisphere * (0.55 * occlusion)[:, None]
        + key_color * (diffuse * shadow)[:, None]
        + (0.16 * headlight * occlusion)[:, None]
    )
    color = albedo * lighting + (specular * shadow)[:, None] * key_color
    emissive = table["emissive"][object_of] > 0.0
    color[emissive] = albedo[emissive] * 1.6

    # Water: absorption below the sea surface (diorama) or distance haze (underwater).
    water_depth = float(getattr(scene, "water_depth_m", 0.0) or 0.0)
    fog_color = _srgb_to_linear(np.array([0.10, 0.33, 0.47]))
    absorption = _srgb_to_linear(np.array([0.42, 0.80, 0.97]))
    haze = np.zeros(len(distance))
    if style == "diorama" and water_depth > 0.0:
        below = np.clip(-main.world[:, 2] / water_depth, 0.0, 1.0) ** 0.6
        strength = np.where(seabed, 1.0, 0.3) * below
        color = color * (1.0 + (absorption - 1.0) * strength[:, None])
    elif style == "underwater":
        fog_distance = settings.fog_distance_m
        if fog_distance is None:
            fog_distance = 4.2 * float(
                np.linalg.norm(np.asarray(camera.target, dtype=float) - eye)
            )
        haze = 1.0 - np.exp(-distance / max(fog_distance, 1e-6) * 1.6)
        extent = getattr(scene, "extent", None)
        if extent is not None:
            xmin, xmax, ymin, ymax = extent
            inset = np.minimum(
                np.minimum(main.world[:, 0] - xmin, xmax - main.world[:, 0]),
                np.minimum(main.world[:, 1] - ymin, ymax - main.world[:, 1]),
            ) / (0.5 * min(xmax - xmin, ymax - ymin))
            edge_fade = np.clip(inset / 0.3, 0.0, 1.0)
            haze = np.maximum(
                haze, 1.0 - edge_fade * edge_fade * (3.0 - 2.0 * edge_fade)
            )
        cast = _srgb_to_linear(np.array([0.9, 0.97, 1.0]))
        color = color * cast * (1.0 - haze)[:, None] + fog_color * haze[:, None]

    buffer = _background(camera, width, height, style, fog_color)
    buffer[main.rows, main.columns] = color

    object_buffer = np.full((height, width), -1, dtype=np.int32)
    object_buffer[main.rows, main.columns] = object_of
    depth_buffer = np.full((height, width), np.inf)
    depth_buffer[main.rows, main.columns] = main.depth

    if settings.outlines:
        normal_buffer = np.zeros((height, width, 3))
        normal_buffer[main.rows, main.columns] = normal
        enabled = np.zeros((height, width), dtype=bool)
        enabled[main.rows, main.columns] = table["outline"][object_of] > 0.0
        finite_depth = np.where(np.isfinite(depth_buffer), depth_buffer, 1e12)
        edge = _edge_mask(object_buffer, finite_depth, normal_buffer, enabled, scale)
        if style == "underwater":
            haze_buffer = np.zeros((height, width))
            haze_buffer[main.rows, main.columns] = haze
            edge = edge * (1.0 - haze_buffer)
        ink = _srgb_to_linear(np.array([0.05, 0.09, 0.14]))
        buffer = (
            buffer * (1.0 - 0.72 * edge)[:, :, None] + ink * (0.72 * edge)[:, :, None]
        )

    # Translucent layers: protective covers first, then the water block seen from outside.
    for layer in ("glass", "water"):
        if layer == "water" and style != "diorama":
            continue
        layer_index = [index for index, name in enumerate(layers) if name == layer]
        if not layer_index:
            continue
        layer_pass = _Pass(
            _Geometry([objects[index].mesh for index in layer_index], layer_index),
            camera,
            width,
            height,
        )
        if not len(layer_pass.rows):
            continue
        in_front = layer_pass.depth < depth_buffer[layer_pass.rows, layer_pass.columns]
        rows, columns = layer_pass.rows[in_front], layer_pass.columns[in_front]
        layer_normal = layer_pass.normal[in_front]
        layer_view = layer_pass.world[in_front] - eye
        layer_distance = np.linalg.norm(layer_view, axis=1)
        layer_view /= np.maximum(layer_distance, 1e-9)[:, None]
        if camera.ortho_height:
            layer_view = np.tile(forward, (len(rows), 1))
        flip = np.einsum("ij,ij->i", layer_normal, layer_view) > 0.0
        layer_normal = np.where(flip[:, None], -layer_normal, layer_normal)
        layer_object = layer_pass.object[in_front]
        layer_albedo = _srgb_to_linear(layer_pass.albedo[in_front])
        layer_diffuse = np.clip(layer_normal @ light, 0.0, 1.0)
        layer_half = light - layer_view
        layer_half /= np.linalg.norm(layer_half, axis=1)[:, None]
        layer_specular = (
            np.clip(np.einsum("ij,ij->i", layer_normal, layer_half), 0.0, 1.0)
            ** table["shininess"][layer_object]
            * table["specular"][layer_object]
        )
        shaded = (
            layer_albedo * (0.55 + 0.6 * layer_diffuse)[:, None]
            + layer_specular[:, None]
        )
        grazing = 1.0 - np.clip(
            -np.einsum("ij,ij->i", layer_normal, layer_view), 0.0, 1.0
        )
        alpha = np.clip(
            table["alpha"][layer_object] * (0.85 + 1.4 * grazing**4), 0.0, 0.9
        )
        if style == "underwater":
            fog_distance = settings.fog_distance_m or 4.2 * float(
                np.linalg.norm(np.asarray(camera.target, dtype=float) - eye)
            )
            layer_haze = 1.0 - np.exp(-layer_distance / max(fog_distance, 1e-6) * 1.6)
            shaded = (
                shaded * (1.0 - layer_haze)[:, None] + fog_color * layer_haze[:, None]
            )
        buffer[rows, columns] = (
            buffer[rows, columns] * (1.0 - alpha)[:, None] + shaded * alpha[:, None]
        )

    buffer = buffer * settings.exposure
    final = buffer.reshape(settings.height, scale, settings.width, scale, 3).mean(
        axis=(1, 3)
    )
    image = (np.clip(_linear_to_srgb(final), 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    center = scale // 2
    final_objects = object_buffer[center::scale, center::scale]
    final_depth = depth_buffer[center::scale, center::scale]
    counts = {
        names[index]: int(count)
        for index, count in zip(
            *np.unique(final_objects[final_objects >= 0], return_counts=True)
        )
    }
    return RenderResult(
        image=image,
        object_ids=final_objects,
        depth=final_depth,
        camera=camera,
        style=style,
        object_names=names,
        grid_spacing_m=grid_spacing if seabed.any() else None,
        pixel_counts=counts,
    )
