"""Cut-open separator from the engineering illustration skill, as render meshes.

``neqsim-engineering-3d-illustration`` owns the vessel geometry: it describes the shell and the
liquids as solids together with the box that cuts them open. This module only turns those solids
into closed triangle meshes, which is what the renderer of the subsea skill draws.
"""

from __future__ import annotations

import math

import numpy as np
from subsea_3d_illustration.mesh import Mesh, smooth_normals


def _cap(points: np.ndarray, axis: int, sign: float) -> Mesh | None:
    """Flat lid over a convex cut, drawn as a fan around the middle of the cut."""
    if len(points) < 3:
        return None
    middle = points.mean(axis=0)
    first, second = [index for index in range(3) if index != axis]
    offset = points - middle
    order = np.argsort(np.arctan2(offset[:, second], offset[:, first]))
    rim = points[order]
    count = len(rim)
    faces = [[0, 1 + i, 1 + (i + 1) % count] for i in range(count)]
    normal = np.zeros(3)
    normal[axis] = sign
    vertices = np.vstack([middle, rim])
    return Mesh(
        vertices,
        np.tile(normal, (count + 1, 1)),
        faces,
        np.zeros((count + 1, 3)),
    )


def cut(mesh: Mesh, axis: int, limit: float, keep_above: bool, lid: bool) -> Mesh:
    """Keep the part of a mesh on one side of an axis-aligned plane."""
    sign = 1.0 if keep_above else -1.0
    distance = sign * (mesh.vertices[:, axis] - limit)
    inside = distance >= 0.0
    count = inside[mesh.faces].sum(axis=1)
    vertices, normals = [mesh.vertices], [mesh.normals]
    colors, faces = [mesh.colors], [mesh.faces[count == 3]]
    following = len(mesh.vertices)
    rim = []
    for face in mesh.faces[(count > 0) & (count < 3)]:
        polygon = []
        for a, b in zip(face, np.roll(face, -1)):
            if inside[a]:
                polygon.append(int(a))
            if inside[a] != inside[b]:
                part = distance[a] / (distance[a] - distance[b])
                for store, values in (
                    (vertices, mesh.vertices),
                    (normals, mesh.normals),
                    (colors, mesh.colors),
                ):
                    store.append((values[a] + part * (values[b] - values[a]))[None, :])
                rim.append(vertices[-1][0])
                polygon.append(following)
                following += 1
        faces.append(
            np.array(
                [
                    [polygon[0], polygon[i], polygon[i + 1]]
                    for i in range(1, len(polygon) - 1)
                ]
            )
        )
    result = Mesh(
        np.vstack(vertices), np.vstack(normals), np.vstack(faces), np.vstack(colors)
    )
    if lid and rim:
        cap = _cap(np.array(rim), axis, -sign)
        if cap is not None:
            result = Mesh.merge([result, cap])
    return result


def _shell_rim(profile, radius: float) -> Mesh:
    """Wall thickness seen on the cut plane, between the outer and the inner outline."""
    outline = np.asarray(profile, dtype=float)
    half = len(outline) // 2
    outer, inner = outline[:half], outline[half:][::-1]
    parts = []
    for side in (1.0, -1.0):
        rows = [
            np.column_stack([line[:, 0], np.zeros(half), radius + side * line[:, 1]])
            for line in (outer, inner)
        ]
        index = np.arange(half - 1)
        faces = np.vstack(
            [
                np.column_stack([index, index + 1, index + 1 + half]),
                np.column_stack([index, index + 1 + half, index + half]),
            ]
        )
        parts.append(
            Mesh(
                np.vstack(rows),
                np.tile((0.0, -1.0, 0.0), (2 * half, 1)),
                faces,
                np.zeros((2 * half, 3)),
            )
        )
    return Mesh.merge(parts)


def separator_meshes(
    inside_diameter_m: float,
    tan_tan_length_m: float,
    liquid_level_m: float,
    interface_level_m: float | None,
    colors: dict[str, tuple[float, float, float]],
) -> tuple[Mesh, float, float]:
    """Cut-open horizontal separator with its lowest point at ``z = 0``.

    Returns the mesh and the ``x`` positions of the inlet and outlet ends. The open side faces
    negative ``y``, which is towards the viewer.
    """
    from engineering_3d_illustration import VesselSpec, build_vessel_scene, tessellate

    scene = build_vessel_scene(
        VesselSpec(
            tag="Inlet separator",
            inside_diameter_m=inside_diameter_m,
            tan_tan_length_m=tan_tan_length_m,
            # Thick enough to be seen in the picture. The caption calls the host schematic.
            wall_thickness_m=0.035 * inside_diameter_m,
            liquid_level_m=liquid_level_m,
            interface_level_m=interface_level_m,
        )
    )
    parts = []
    for primitive in scene.primitives:
        solid = tessellate(primitive)
        vertices = np.array(solid.vertices)
        faces = np.array(solid.triangles)
        color = colors.get(primitive.role, primitive.color)
        mesh = Mesh(
            vertices,
            smooth_normals(vertices, faces),
            faces,
            np.zeros((len(vertices), 3)),
        )
        for number, limit in enumerate(primitive.clip or ()):
            if limit is not None:
                axis, keep_above = number // 2, number % 2 == 0
                mesh = cut(mesh, axis, limit, keep_above, primitive.role != "shell")
        if primitive.role == "shell":
            mesh = Mesh.merge(
                [mesh, _shell_rim(primitive.params["profile"], inside_diameter_m / 2.0)]
            )
        parts.append(mesh.recolored(color))
    whole = Mesh.merge(parts)
    low, high = whole.bounds()
    if not math.isfinite(float(low[0] + high[0])):
        raise ValueError("The separator has no geometry")
    return whole, float(low[0]), float(high[0])
