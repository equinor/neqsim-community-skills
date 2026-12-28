"""Export an illustration scene to open 3-D formats.

``export_glb`` writes binary glTF 2.0, which opens in Blender, Windows 3D Viewer, PowerPoint,
Keynote and most CAD viewers. ``export_obj`` writes Wavefront OBJ with vertex colours.
``export_html`` writes one self-contained HTML file with an orbit viewer that needs no network
access, plugin or server, so it can be attached to a report or opened from a file share.
"""

from __future__ import annotations

import base64
import json
import math
import struct
from collections.abc import Mapping, Sequence
from html import escape
from pathlib import Path
from typing import Any

import numpy as np

from .render import MATERIALS, Camera
from .scene import Scene

_SKIP_KINDS = ("water",)


def _drawable(scene: Scene, include_water: bool):
    for item in scene.objects:
        if len(item.mesh.faces) and (include_water or item.kind not in _SKIP_KINDS):
            yield item


def export_obj(scene: Scene, path: str | Path, include_water: bool = False) -> Path:
    """Write a Wavefront OBJ file (metres, ``z`` up) with per-vertex colours."""
    lines = ["# NeqSim subsea illustration scene - metres, z up, illustration only"]
    offset = 1
    for item in _drawable(scene, include_water):
        lines.append(f"o {item.name.replace(' ', '_')}")
        for vertex, color in zip(item.mesh.vertices, item.mesh.colors):
            lines.append(
                f"v {vertex[0]:.4f} {vertex[1]:.4f} {vertex[2]:.4f} {color[0]:.4f} {color[1]:.4f} {color[2]:.4f}"
            )
        for normal in item.mesh.normals:
            lines.append(f"vn {normal[0]:.4f} {normal[1]:.4f} {normal[2]:.4f}")
        for face in item.mesh.faces + offset:
            lines.append(
                f"f {face[0]}//{face[0]} {face[1]}//{face[1]} {face[2]}//{face[2]}"
            )
        offset += len(item.mesh.vertices)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def export_glb(scene: Scene, path: str | Path, include_water: bool = True) -> Path:
    """Write a binary glTF 2.0 file with one named node per scene object.

    glTF is ``y`` up, so the scene is rotated from the ``z``-up engineering frame. Colours are
    stored per vertex in linear space; translucent materials use alpha blending.
    """
    binary = bytearray()
    views, accessors, meshes, nodes, materials = [], [], [], [], []
    material_index: dict[str, int] = {}

    def add_view(data: bytes, target: int) -> int:
        while len(binary) % 4:
            binary.append(0)
        views.append(
            {
                "buffer": 0,
                "byteOffset": len(binary),
                "byteLength": len(data),
                "target": target,
            }
        )
        binary.extend(data)
        return len(views) - 1

    def add_accessor(
        array: np.ndarray, component: int, kind: str, target: int, bounds: bool = False
    ) -> int:
        accessor = {
            "bufferView": add_view(array.tobytes(), target),
            "componentType": component,
            "count": len(array),
            "type": kind,
        }
        if bounds:
            accessor["min"] = [float(v) for v in array.min(axis=0)]
            accessor["max"] = [float(v) for v in array.max(axis=0)]
        accessors.append(accessor)
        return len(accessors) - 1

    for item in _drawable(scene, include_water):
        properties = MATERIALS.get(item.material, MATERIALS["painted"])
        if item.material not in material_index:
            alpha = float(properties.get("alpha", 1.0))
            material = {
                "name": item.material,
                "doubleSided": True,
                "pbrMetallicRoughness": {
                    "baseColorFactor": [1.0, 1.0, 1.0, alpha],
                    "metallicFactor": 0.6 if item.material == "steel" else 0.0,
                    "roughnessFactor": 0.45 if item.material == "steel" else 0.8,
                },
            }
            if alpha < 1.0:
                material["alphaMode"] = "BLEND"
            material_index[item.material] = len(materials)
            materials.append(material)
        positions = np.column_stack(
            [
                item.mesh.vertices[:, 0],
                item.mesh.vertices[:, 2],
                -item.mesh.vertices[:, 1],
            ]
        ).astype("<f4")
        normals = np.column_stack(
            [item.mesh.normals[:, 0], item.mesh.normals[:, 2], -item.mesh.normals[:, 1]]
        ).astype("<f4")
        colors = np.power(np.clip(item.mesh.colors, 0.0, 1.0), 2.2).astype("<f4")
        indices = item.mesh.faces.astype("<u4").reshape(-1)
        primitive = {
            "attributes": {
                "POSITION": add_accessor(positions, 5126, "VEC3", 34962, True),
                "NORMAL": add_accessor(normals, 5126, "VEC3", 34962),
                "COLOR_0": add_accessor(colors, 5126, "VEC3", 34962),
            },
            "indices": add_accessor(indices, 5125, "SCALAR", 34963),
            "material": material_index[item.material],
        }
        meshes.append({"name": item.name, "primitives": [primitive]})
        nodes.append(
            {
                "name": item.name,
                "mesh": len(meshes) - 1,
                "extras": {"owner": item.owner, "kind": item.kind},
            }
        )
    while len(binary) % 4:
        binary.append(0)
    document = {
        "asset": {"version": "2.0", "generator": "neqsim-subsea-3d-illustration"},
        "scene": 0,
        "scenes": [
            {
                "name": scene.title or "Subsea illustration",
                "nodes": list(range(len(nodes))),
            }
        ],
        "nodes": nodes,
        "meshes": meshes,
        "materials": materials,
        "accessors": accessors,
        "bufferViews": views,
        "buffers": [{"byteLength": len(binary)}],
        "extras": {
            "units": "m",
            "water_depth_m": scene.water_depth_m,
            "equipment_scale": scene.equipment_scale,
            "spacing_scale": scene.spacing_scale,
            "host_scale": scene.host_scale,
            "note": "Illustration only - not an engineering model",
        },
    }
    text = json.dumps(document, separators=(",", ":")).encode("utf-8")
    text += b" " * (-len(text) % 4)
    total = 12 + 8 + len(text) + 8 + len(binary)
    payload = struct.pack("<III", 0x46546C67, 2, total)
    payload += struct.pack("<II", len(text), 0x4E4F534A) + text
    payload += struct.pack("<II", len(binary), 0x004E4942) + bytes(binary)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return path


def _pack(array: np.ndarray) -> str:
    return base64.b64encode(np.ascontiguousarray(array).tobytes()).decode("ascii")


def _view_state(camera: Camera, center: np.ndarray) -> dict:
    """Orbit parameters of a camera, relative to the centre of the exported geometry."""
    target = np.asarray(camera.target, dtype=float)
    offset = np.asarray(camera.eye, dtype=float) - target
    distance = float(np.linalg.norm(offset))
    return {
        "azimuth": math.atan2(offset[1], offset[0]),
        "elevation": math.asin(offset[2] / distance),
        "distance": distance,
        "target": [float(value) for value in target - center],
    }


def export_html(
    scene: Scene,
    path: str | Path,
    title: str | None = None,
    note: str | None = None,
    views: Mapping[str, Camera] | None = None,
    legend: Sequence[Mapping[str, Any]] = (),
) -> Path:
    """Write a self-contained interactive 3-D viewer (WebGL, no external resources).

    Drag to orbit, scroll to zoom, right-drag or shift-drag to pan. Labels follow the equipment
    and can be switched off. The file embeds the geometry, so it works offline.

    ``views`` adds a button for each named camera; the first one is the starting view. Cameras
    are framed for a 1.6 aspect ratio, and the viewer moves back in a narrower window.
    ``legend`` lists what the colours mean: ``{"text": "Gas", "color": "#E0604C"}`` for a
    swatch, or ``{"text": "Pressure, bara", "colors": [...], "low": "60", "high": "380"}`` for a
    colour scale.
    """
    from .figure import scale_note

    opaque, translucent = [], []
    for item in _drawable(scene, True):
        alpha = float(
            MATERIALS.get(item.material, MATERIALS["painted"]).get("alpha", 1.0)
        )
        (translucent if alpha < 1.0 else opaque).append((item, alpha))
    low, high = scene.bounds()
    center = (low + high) / 2.0

    def block(items) -> dict:
        positions, normals, colors, indices = [], [], [], []
        offset = 0
        for item, alpha in items:
            count = len(item.mesh.vertices)
            positions.append((item.mesh.vertices - center).astype("<f4"))
            normals.append(item.mesh.normals.astype("<f4"))
            rgba = np.column_stack(
                [np.clip(item.mesh.colors, 0, 1), np.full(count, alpha)]
            )
            colors.append((rgba * 255.0 + 0.5).astype(np.uint8))
            indices.append((item.mesh.faces + offset).astype("<u4").reshape(-1))
            offset += count
        if not positions:
            return {"count": 0}
        return {
            "count": int(sum(len(i) for i in indices)),
            "p": _pack(np.concatenate(positions)),
            "n": _pack(np.concatenate(normals)),
            "c": _pack(np.concatenate(colors)),
            "i": _pack(np.concatenate(indices)),
        }

    data = {
        "title": title or scene.title or "Subsea production system",
        "note": note or scale_note(scene),
        "radius": float(np.linalg.norm(high - low) / 2.0),
        "waterLevel": float(-center[2]),
        "waterDepth": float(scene.water_depth_m),
        "opaque": block(opaque),
        "translucent": block(translucent),
        "views": [
            {"name": str(name), **_view_state(camera, center)}
            for name, camera in (views or {}).items()
        ],
        "legend": [dict(item) for item in legend],
        "labels": [
            {
                "text": label.text.replace("\n", " - "),
                "p": [float(v) for v in label.anchor - center],
            }
            for label in scene.labels
        ],
    }
    template = (Path(__file__).parent / "viewer_template.html").read_text(
        encoding="utf-8"
    )
    # The title is HTML text. The scene is JSON inside an inline script.
    # Encode angle brackets before inserting any user-provided labels.
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False)
    payload = payload.replace("<", r"\u003c").replace(">", r"\u003e")
    html = template.replace("/*SCENE_DATA*/null", payload, 1)
    html = html.replace("<!--TITLE-->", escape(data["title"]), 1)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return path
