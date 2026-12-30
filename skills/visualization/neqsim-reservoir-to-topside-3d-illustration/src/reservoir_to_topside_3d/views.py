"""Finished pictures: named views, legend, caption, quality report and the full set of files."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from os import cpu_count
from pathlib import Path
from textwrap import wrap
from typing import Any

import numpy as np
from subsea_3d_illustration import (
    Camera,
    Illustration,
    RenderResult,
    RenderSettings,
    export_glb,
    export_html,
    fit_camera,
    illustrate,
    render_scene,
)

from .ground import FLUID_COLORS
from .results import QUANTITIES, Results
from .scene import (
    NODE_PARTS,
    NODE_TITLES,
    SystemScene,
    build_scene,
    pipe_colors,
)


@dataclass(frozen=True)
class View:
    """One way of looking at the scene and the points that must be seen in it."""

    title: str
    azimuth_deg: float
    elevation_deg: float
    margin: float
    nodes: tuple[str, ...]
    contacts: bool = False


VIEWS: dict[str, View] = {
    "system": View("Whole system", -74.0, 17.0, 0.055, tuple(NODE_TITLES)),
    "reservoir": View(
        "Reservoir", -78.0, 22.0, 0.10, ("reservoir", "bottom_hole"), contacts=True
    ),
    "wellhead": View("Wellhead", -62.0, 16.0, 0.10, ("wellhead", "after_choke")),
    "flowline": View(
        "Flowline and riser", -79.0, 27.0, 0.11, ("after_choke", "separator_inlet")
    ),
    "topside": View("Topside", -66.0, 14.0, 0.12, ("separator_inlet",)),
}


def view_camera(
    system: SystemScene, name: str, aspect: float = 1.6, strip: float = 0.0
) -> Camera:
    """Camera that fits the named view into the frame.

    ``strip`` is the share of the picture height that the caption covers at the bottom.
    """
    view = VIEWS[name]
    camera = fit_camera(
        system.focus_points[name],
        view.azimuth_deg,
        view.elevation_deg,
        aspect=aspect,
        margin=view.margin + 0.5 * strip,
    )
    # Moving the camera down by half a strip lifts the subject to the middle of what is left.
    eye, _, up, _ = camera.basis()
    target = np.asarray(camera.target, dtype=float)
    distance = float(np.linalg.norm(target - eye))
    shift = strip * distance * math.tan(math.radians(camera.fov_deg) / 2.0) * up
    return replace(camera, eye=tuple(eye - shift), target=tuple(target - shift))


def caption(system: SystemScene) -> str:
    """What is not to scale, what is schematic and where the numbers come from."""
    parts = [system.frame.scale_text() + "."]
    notes = "; ".join(system.notes)
    parts.append(notes[0].upper() + notes[1:] + ".")
    results = system.results
    if results is None:
        parts.append("No calculated results are shown.")
    else:
        inputs = "synthetic inputs, " if results.synthetic else ""
        source = results.source or "source not stated"
        parts.append(f"Results: {inputs}{source}.")
    parts.append(f"Viewed towards {system.frame.view_direction()}.")
    parts.append("Illustration only, not a geological model or an engineering drawing.")
    return " ".join(parts)


def _worsen(report, status: str, message: str) -> None:
    """Record a finding without hiding a worse one."""
    if status == "FAIL" or report.status == "PASS":
        report.status = status
    report.messages.append(message)


def check_view(
    system: SystemScene, name: str, picture: Illustration, lower: float
) -> None:
    """Add the checks that the shared quality report cannot make to that report.

    The points that define the view must lie inside the picture and above the caption, and they
    must use a fair part of it. Each labelled point must be visible, not hidden behind something.
    """
    render, report = picture.render, picture.report
    pixels, depth = render.project(system.focus_points[name])
    inside = (
        (depth > 0.0)
        & (pixels[:, 0] >= 0.0)
        & (pixels[:, 0] <= render.width)
        & (pixels[:, 1] >= 0.0)
        & (pixels[:, 1] <= lower)
    )
    if not inside.all():
        _worsen(
            report,
            "FAIL",
            f"{max(100.0 * (1.0 - inside.mean()), 1.0):.0f} % of the subject is outside "
            "the picture",
        )
    used = np.ptp(pixels, axis=0) / (render.width, render.height)
    if used.max() < 0.5:
        _worsen(report, "WARN", "The subject uses less than half of the picture")
    wanted = _labelled(system, name)
    for label in system.scene.labels:
        if label.owner not in wanted:
            continue
        pixel, distance = render.project(label.anchor[None, :])
        column, row = int(pixel[0, 0]), int(pixel[0, 1])
        if not (0 <= column < render.width and 0 <= row < render.height):
            _worsen(report, "FAIL", f"{label.owner} is outside the picture")
            continue
        # One pixel can belong to an edge beside the point, so look at its neighbours too.
        around = render.depth[
            max(row - 1, 0) : row + 2, max(column - 1, 0) : column + 2
        ]
        if distance[0] > around.max() + 0.004 * system.span:
            _worsen(report, "FAIL", f"{label.owner} is hidden behind another part")


def _labelled(system: SystemScene, name: str) -> list[str]:
    """Names of the points that a view labels."""
    view = VIEWS[name]
    owners = [NODE_TITLES[node] for node in view.nodes]
    if view.contacts:
        owners += [
            contact
            for contact, _ in system.reservoir.contacts
            if contact in system.scene.kinds
        ]
    return owners


def _font_size(height: int) -> float:
    return max(8.5, 10.5 * height / 1000.0)


def _caption_height(text: str, width: int, height: int) -> float:
    """Height of the caption strip, wrapped as in ``subsea_3d_illustration.figure``."""
    small = 0.88 * _font_size(height)
    lines = len(wrap(text, max(int((width - 32) / (0.8 * small)), 20)))
    return small * (1.25 + 1.7 * lines)


def _hex(color) -> str:
    red, green, blue = (round(float(value) * 255) for value in color)
    return f"#{red:02X}{green:02X}{blue:02X}"


def _legend(system: SystemScene) -> list[dict[str, Any]]:
    """Meaning of the colours: the result scale first, then the fluids."""
    items: list[dict[str, Any]] = []
    if system.quantity and system.value_range:
        title, unit = QUANTITIES[system.quantity]
        low, high = system.value_range
        scale = pipe_colors(np.linspace(low, high, 9), system.value_range)
        items.append(
            {
                "text": f"{title} in the pipe, {unit}",
                "colors": [_hex(color) for color in scale],
                "low": f"{low:g}",
                "high": f"{high:g}",
            }
        )
    for fluid in system.reservoir.fluids:
        items.append(
            {
                "text": f"{fluid.capitalize()} in the reservoir",
                "color": _hex(FLUID_COLORS[fluid]),
            }
        )
    return items


def _draw_legend(axes, items: list[dict[str, Any]], box, font: float) -> None:
    """Draw the legend into the area that the labels were told to keep clear of."""
    from matplotlib.patches import FancyBboxPatch, Rectangle

    left, upper, right, lower = box
    ink = "#0E1B2A"
    axes.add_patch(
        FancyBboxPatch(
            (left, upper),
            right - left,
            lower - upper,
            boxstyle="round,pad=0,rounding_size=7",
            fc="white",
            ec=ink,
            lw=0.8,
            alpha=0.95,
            zorder=7,
        )
    )
    line = 1.9 * font
    text = {
        "fontsize": 0.92 * font * 72.0 / 100.0,
        "color": ink,
        "va": "center",
        "zorder": 8,
    }
    y = upper + 0.5 * font + line / 2.0
    for item in items:
        x = left + font
        if "colors" in item:
            axes.text(x, y, item["text"], **text)
            y += line
            width = right - left - 2.0 * font
            step = width / len(item["colors"])
            ramp = np.array(
                [[int(c[i : i + 2], 16) for i in (1, 3, 5)] for c in item["colors"]],
                dtype=np.uint8,
            )[None]
            axes.imshow(
                ramp,
                extent=(
                    x,
                    x + step * len(item["colors"]),
                    y + 0.45 * font,
                    y - 0.45 * font,
                ),
                interpolation="bilinear",
                aspect="auto",
                zorder=8,
            )
            y += 0.85 * line
            axes.text(x, y, item["low"], **text)
            axes.text(x + width, y, item["high"], ha="right", **text)
        else:
            axes.add_patch(
                Rectangle(
                    (x, y - 0.42 * font),
                    1.5 * font,
                    0.84 * font,
                    fc=item["color"],
                    zorder=8,
                )
            )
            axes.text(x + 2.2 * font, y, item["text"], **text)
        y += line


def _legend_box(
    system: SystemScene,
    camera: Camera,
    settings: RenderSettings,
    size: tuple[float, float],
    lower: float,
) -> tuple[float, float, float, float]:
    """Area for the legend: the lower corner, left or right, that covers less of the scene."""
    scene = system.scene
    owners = {item.owner for item in scene.objects if item.kind != "water"}
    pixels, depth = camera.project(
        scene.points(sorted(owners), 40000), settings.width, settings.height
    )
    boxes = [
        (left, lower - size[1], left + size[0], lower)
        for left in (16.0, settings.width - 16.0 - size[0])
    ]

    def covered(box) -> int:
        x, y = pixels[:, 0], pixels[:, 1]
        hit = (x > box[0]) & (x < box[2]) & (y > box[1]) & (y < box[3])
        return int((hit & (depth > 0.0)).sum())

    return min(boxes, key=covered)


def _heading_plate(axes, headings) -> None:
    """Light plate behind the title and subtitle."""
    from matplotlib.patches import Rectangle

    canvas = axes.figure.canvas
    extents = [text.get_window_extent(canvas.get_renderer()) for text in headings]
    to_data = axes.transData.inverted()
    corners = np.array(
        [to_data.transform((e.x0, e.y0)) for e in extents]
        + [to_data.transform((e.x1, e.y1)) for e in extents]
    )
    low, high = corners.min(axis=0) - 6.0, corners.max(axis=0) + 6.0
    axes.add_patch(
        Rectangle(low, *(high - low), fc="white", ec="none", alpha=0.85, zorder=5.5)
    )


def illustrate_view(
    system: SystemScene,
    name: str = "system",
    save_path: str | Path | None = None,
    settings: RenderSettings | None = None,
    title: str | None = None,
    render: RenderResult | None = None,
) -> Illustration:
    """Render one named view with labels, legend, caption and quality report.

    ``render`` is a finished render of the same view, see :func:`render_views`.
    """
    if name not in VIEWS:
        raise ValueError(f"Unknown view {name!r}; use one of {tuple(VIEWS)}")
    view = VIEWS[name]
    settings = _settings(settings)
    owners = _labelled(system, name)
    results = system.results
    subtitle = view.title
    if results is not None and results.case:
        subtitle += f": {results.case}"

    items = _legend(system)
    if name in ("wellhead", "topside", "flowline"):
        items = [item for item in items if "colors" in item]
    width, height = settings.width, settings.height
    font = _font_size(height)
    text = caption(system)
    rows = sum(2.85 if "colors" in item else 1.0 for item in items)
    strip = height - _caption_height(text, width, height)
    lower = strip - 10.0
    # Text is sized in points and the picture in pixels, at 100 dots per inch.
    pixel_font = font * 100.0 / 72.0
    size = (16.5 * pixel_font, (1.9 * rows + 1.0) * pixel_font)
    camera = view_camera(system, name, width / height, 1.0 - strip / height)
    box = _legend_box(system, camera, settings, size, lower)
    picture = illustrate(
        system.scene,
        camera,
        title=title or system.scene.title,
        subtitle=subtitle,
        labels=owners,
        legend=False,
        note=text,
        settings=settings,
        focus=list(dict.fromkeys(NODE_PARTS.get(o, "Reservoir rock") for o in owners)),
        reserved=[box] if items else [],
        render=render,
    )
    check_view(system, name, picture, strip)
    if picture.figure is not None:
        axes = picture.figure.axes[0]
        if name != "system":
            # A close view has ground behind the heading, so give the heading a light plate.
            _heading_plate(axes, axes.texts[:2])
        if items:
            limits = axes.get_xlim(), axes.get_ylim()
            _draw_legend(axes, items, box, pixel_font)
            axes.set_xlim(limits[0])
            axes.set_ylim(limits[1])
        if save_path is not None:
            path = Path(save_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            picture.figure.savefig(path, dpi=picture.figure.dpi)
            picture.path = path
    return picture


def _settings(settings: RenderSettings | None) -> RenderSettings:
    return replace(settings or RenderSettings(), style="diorama")


def render_views(
    system: SystemScene,
    views: tuple[str, ...],
    settings: RenderSettings | None = None,
) -> list[RenderResult]:
    """Render several views at once.

    Rendering is nearly all of the work and is done inside numpy, which lets other threads run
    meanwhile. Three threads halve the time; more mostly compete for memory.
    """
    settings = _settings(settings)
    aspect = settings.width / settings.height
    text = caption(system)
    strip = _caption_height(text, settings.width, settings.height) / settings.height

    def render(name: str) -> RenderResult:
        camera = view_camera(system, name, aspect, strip)
        return render_scene(system.scene, camera, settings)

    with ThreadPoolExecutor(max(1, min(3, (cpu_count() or 2) - 1))) as pool:
        return list(pool.map(render, views))


def illustration_set(
    spec: Mapping[str, Any],
    results: Results | None,
    out_dir: str | Path,
    color_by: str = "pressure_bara",
    settings: RenderSettings | None = None,
    views: tuple[str, ...] = tuple(VIEWS),
) -> dict[str, Any]:
    """Write every view, the offline viewer, the 3-D model and a manifest.

    The manifest records the printed values, the fingerprint of the results they came from, the
    scale factors and a quality verdict for each picture. ``status`` is the worst verdict.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    system = build_scene(spec, results, color_by)
    figures = []
    renders = render_views(system, views, settings)
    for number, (name, render) in enumerate(zip(views, renders), start=1):
        picture = illustrate_view(
            system,
            name,
            out_dir / f"{number:02d}_{name}.png",
            settings,
            render=render,
        )
        if picture.figure is not None:
            import matplotlib.pyplot as plt

            plt.close(picture.figure)
        figures.append(
            {
                "view": name,
                "file": picture.path.name if picture.path else None,
                "caption": picture.caption,
                "quality": picture.report.to_dict(),
            }
        )
    title = system.scene.title
    page = export_html(
        system.scene,
        out_dir / "reservoir_to_topside.html",
        title=title,
        note=caption(system),
        views={
            VIEWS[name].title: view_camera(system, name, strip=0.05) for name in views
        },
        legend=_legend(system),
    )
    model = export_glb(system.scene, out_dir / "reservoir_to_topside.glb")
    order = {"PASS": 0, "WARN": 1, "FAIL": 2}
    manifest = {
        "title": title,
        "status": max((f["quality"]["status"] for f in figures), key=order.get),
        "figures": figures,
        "interactive_viewer": page.name,
        "model": model.name,
        "vertical_scale": dict(system.frame.zone_factors),
        "flowline_scale": system.frame.flowline_factor,
        "color_by": system.quantity,
        "results": (
            None
            if results is None
            else {
                "case": results.case,
                "source": results.source,
                "synthetic_inputs": results.synthetic,
                "sha256": results.digest,
                "balances": results.checks,
                "labels": {node: results.label(node) for node in results.nodes},
            }
        ),
    }
    (out_dir / "illustrations.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return manifest
