"""One-call illustration sets and automatic view selection.

``illustration_set`` is the entry point an agent should normally use: it turns one scene
specification into the standard pictures of a subsea development (field overview, true-scale
drill-centre views, annotated equipment close-ups), an interactive viewer, a glTF model and a
manifest with captions, scale statements and quality reports.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from .export import export_glb, export_html
from .figure import Illustration, illustrate
from .render import Camera, RenderSettings, render_scene
from .scene import HOST_TYPES, Scene, _canonical_type, build_subsea_scene

_CLOSE_UP_TYPES = (
    "xmas_tree",
    "manifold",
    "template",
    "plet",
    "plem",
    "booster",
    "uta",
)
_TYPE_TITLES = {
    "xmas_tree": "Subsea Christmas tree",
    "manifold": "Production manifold",
    "template": "Integrated template",
    "plet": "Pipeline end termination",
    "plem": "Pipeline end manifold",
    "booster": "Subsea boosting station",
    "uta": "Umbilical termination assembly",
}


def best_camera(
    scene: Scene,
    focus: Sequence[str],
    azimuths: Sequence[float] = (
        -145.0,
        -100.0,
        -55.0,
        -15.0,
        35.0,
        80.0,
        125.0,
        170.0,
    ),
    elevation_deg: float = 16.0,
    zoom: float = 0.8,
    aspect: float = 1.6,
) -> Camera:
    """Pick the viewing direction that shows most of the focus equipment and its components.

    Each candidate direction is rendered at low resolution; the score counts the component
    call-outs that are not hidden plus the share of the frame the focus equipment fills, less
    a penalty for other equipment or lines standing in front of it.
    """
    probe = RenderSettings(
        width=384,
        height=int(384 / aspect),
        supersample=1,
        shadows=False,
        ambient_occlusion=False,
        outlines=False,
    )
    parts = [label for label in scene.part_labels if label.owner in focus]
    owners_of = {item.name: item.owner for item in scene.objects}
    best, best_score = None, -1.0
    for azimuth in azimuths:
        camera = scene.camera(
            "detail",
            focus=focus,
            azimuth_deg=azimuth,
            elevation_deg=elevation_deg,
            zoom=zoom,
            aspect=aspect,
        )
        try:
            render = render_scene(scene, camera, probe)
        except ValueError:
            continue
        shown = set()
        if parts:
            pixels, depth = render.project(np.array([label.anchor for label in parts]))
            for label, pixel, distance in zip(parts, pixels, depth):
                if distance <= 0 or not (
                    0 <= pixel[0] < render.width and 0 <= pixel[1] < render.height
                ):
                    continue
                if distance <= render.depth[int(pixel[1]), int(pixel[0])] * 1.03 + 0.1:
                    shown.add((label.owner, label.text))
        filled = sum(
            count
            for name, count in render.pixel_counts.items()
            if owners_of.get(name) in focus
        ) / float(render.width * render.height)
        score = (
            len(shown) + 4.0 * filled - 8.0 * _foreground_clutter(scene, render, focus)
        )
        if score > best_score:
            best, best_score = camera, score
    if best is None:
        raise ValueError("No viewing direction shows the focus equipment")
    return best


def _foreground_clutter(scene: Scene, render: Any, focus: Sequence[str]) -> float:
    """Share of the focus equipment's screen box taken by other objects standing in front."""
    drawn = [item for item in scene.objects if len(item.mesh.faces)]
    is_focus = np.array([item.owner in focus for item in drawn])
    is_backdrop = np.array([item.kind in ("seabed", "soil", "water") for item in drawn])
    ids = render.object_ids
    valid = ids >= 0
    safe = np.where(valid, ids, 0)
    focus_mask = valid & is_focus[safe]
    if not focus_mask.any():
        return 1.0
    rows, columns = np.nonzero(focus_mask)
    box = (slice(rows.min(), rows.max() + 1), slice(columns.min(), columns.max() + 1))
    other = (valid & ~is_focus[safe] & ~is_backdrop[safe])[box]
    nearer = render.depth[box] < float(np.median(render.depth[focus_mask]))
    return float((other & nearer).mean())


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "item"


def illustration_set(
    spec: Mapping[str, Any],
    out_dir: str | Path,
    title: str | None = None,
    settings: RenderSettings | None = None,
    close_ups: bool | Sequence[str] = True,
    interactive: bool = True,
    model: bool = True,
    facts_title: str = "Design data",
) -> dict[str, Any]:
    """Create the standard illustration set for a subsea development.

    Files written to ``out_dir``:

    * ``01_field_overview.png`` - whole field, equipment enlarged, stated as not to scale;
    * ``02_<group>.png`` - each equipment group (drill centre) at true scale;
    * ``03_<type>_<name>.png`` - one annotated close-up per equipment type (or per name given
      in ``close_ups``) with component call-outs;
    * ``field_3d.html`` - self-contained interactive viewer;
    * ``field_3d.glb`` - glTF model for Blender, PowerPoint or CAD viewers;
    * ``illustrations.json`` - manifest with captions, scale factors and quality reports.

    Design data is shown where the specification carries it: a top-level ``"facts"`` mapping
    becomes a panel on the overview, ``"group_facts": {group: {...}}`` on the group views and an
    equipment entry's ``"facts"`` on its close-up. Values are printed as given, so format them
    with units (``{"Design pressure": "310 bara"}``). ``facts_title`` heads the panels; name the
    source there, for example ``"NeqSim design data"``.

    The returned manifest has an overall ``status`` (``PASS``, ``WARN`` or ``FAIL``). Treat
    anything but ``PASS`` as a reason to change the specification or the views, and look at
    every picture before it goes into a report.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    settings = settings or RenderSettings()
    aspect = settings.width / settings.height
    title = title or str(spec.get("title", "Subsea production system"))
    figures: list[dict[str, Any]] = []

    def record(
        kind: str, name: str, illustration: Illustration, description: str
    ) -> None:
        import matplotlib.pyplot as plt

        if illustration.figure is not None:
            plt.close(illustration.figure)
        figures.append(
            {
                "kind": kind,
                "file": illustration.path.name if illustration.path else None,
                "title": name,
                "description": description,
                "caption": illustration.caption,
                "style": illustration.render.style,
                "quality": illustration.report.to_dict(),
            }
        )

    overview = build_subsea_scene(spec, equipment_scale="auto")
    record(
        "overview",
        title,
        illustrate(
            overview,
            "overview",
            title=title,
            subtitle="Field overview",
            save_path=out_dir / "01_field_overview.png",
            settings=settings,
            facts=spec.get("facts"),
            facts_title=facts_title,
        ),
        "Field overview showing the host, seabed equipment and connecting lines.",
    )

    entries = list(spec.get("equipment", []))
    kinds = {
        str(entry["name"]): _canonical_type(entry.get("type", "")) for entry in entries
    }
    groups: dict[str, list[str]] = {}
    for entry in entries:
        name = str(entry["name"])
        if kinds[name] not in HOST_TYPES:
            groups.setdefault(str(entry.get("group", name)), []).append(name)
    scenes: dict[str, Scene] = {}
    for group, members in groups.items():
        scenes[group] = build_subsea_scene(spec, equipment_scale=1.0, only_group=group)
        if len(members) < 2:
            continue
        camera = best_camera(
            scenes[group], members, elevation_deg=20.0, zoom=0.95, aspect=aspect
        )
        record(
            "group",
            group,
            illustrate(
                scenes[group],
                camera,
                title=f"{title} - {group}",
                subtitle="Drill-centre arrangement at true scale",
                focus=members,
                labels=members,
                save_path=out_dir / f"02_{_slug(group)}.png",
                settings=settings,
                facts=dict(spec.get("group_facts", {})).get(group),
                facts_title=facts_title,
            ),
            f"Arrangement of {', '.join(members)} with jumpers and line terminations.",
        )

    if close_ups:
        if close_ups is True:
            chosen: list[str] = []
            seen: set[str] = set()
            for name, kind in kinds.items():
                if kind in _CLOSE_UP_TYPES and kind not in seen:
                    seen.add(kind)
                    chosen.append(name)
        else:
            chosen = [str(name) for name in close_ups]
            unknown = [name for name in chosen if name not in kinds]
            if unknown:
                raise ValueError(f"Unknown close-up equipment: {unknown}")
        group_of = {
            name: group for group, members in groups.items() for name in members
        }
        facts_of = {str(entry["name"]): entry.get("facts") for entry in entries}
        for name in chosen:
            scene = scenes[group_of[name]]
            camera = best_camera(scene, [name], aspect=aspect)
            label = _TYPE_TITLES.get(
                kinds[name], kinds[name].replace("_", " ").capitalize()
            )
            record(
                "close_up",
                name,
                illustrate(
                    scene,
                    camera,
                    title=name,
                    subtitle=f"{label} - main components",
                    focus=[name],
                    labels="parts",
                    legend=False,
                    save_path=out_dir / f"03_{kinds[name]}_{_slug(name)}.png",
                    settings=settings,
                    facts=facts_of.get(name),
                    facts_title=facts_title,
                ),
                f"{label} {name} with its main components called out.",
            )

    manifest: dict[str, Any] = {
        "title": title,
        "water_depth_m": overview.water_depth_m,
        "scales": {
            "equipment": round(overview.equipment_scale, 2),
            "spacing": round(overview.spacing_scale, 2),
            "host": round(overview.host_scale, 2),
        },
        "figures": figures,
        "disclaimer": "Illustrations only - representative geometry, not engineering drawings.",
    }
    if interactive:
        manifest["interactive_viewer"] = export_html(
            overview, out_dir / "field_3d.html", title=title
        ).name
    if model:
        manifest["model"] = export_glb(overview, out_dir / "field_3d.glb").name
    order = {"PASS": 0, "WARN": 1, "FAIL": 2}
    manifest["status"] = max(
        (figure["quality"]["status"] for figure in figures), key=order.get
    )
    (out_dir / "illustrations.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    return manifest
