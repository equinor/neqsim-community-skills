"""Compose a rendered picture into a labelled, captioned illustration and check its quality.

The render gives the picture; this module adds what turns it into an engineering illustration:
call-out labels with leader lines, a line-service legend, a title and a scale statement. It also
runs objective checks (is everything that is labelled actually visible, do labels collide, is
the frame filled) so that an agent that cannot see the picture still gets a fail-closed verdict.

Matplotlib is only needed here, for typography. Rendering and export work without it.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from textwrap import wrap
from typing import Any

import numpy as np

from .equipment import SERVICE_COLORS, SERVICE_LABELS
from .render import Camera, RenderResult, RenderSettings, render_scene
from .scene import Scene

_MIN_VISIBLE_PIXELS = 40


@dataclass
class IllustrationReport:
    """Objective quality checks for one illustration."""

    status: str = "PASS"
    coverage: float = 0.0
    visible: dict[str, int] = field(default_factory=dict)
    hidden: list[str] = field(default_factory=list)
    off_frame_labels: list[str] = field(default_factory=list)
    overlapping_labels: int = 0
    unplaced_labels: list[str] = field(default_factory=list)
    hidden_callouts: list[str] = field(default_factory=list)
    facts_panel_hidden_fraction: float | None = None
    messages: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Return the report as a JSON-compatible dictionary."""
        return {
            "status": self.status,
            "coverage": round(self.coverage, 4),
            "visible_pixels": dict(self.visible),
            "hidden": list(self.hidden),
            "off_frame_labels": list(self.off_frame_labels),
            "overlapping_labels": self.overlapping_labels,
            "unplaced_labels": list(self.unplaced_labels),
            "hidden_callouts": list(self.hidden_callouts),
            "facts_panel_hidden_fraction": self.facts_panel_hidden_fraction,
            "messages": list(self.messages),
        }


@dataclass
class Illustration:
    """A finished illustration: the render, the composed figure and its quality report."""

    render: RenderResult
    report: IllustrationReport
    figure: Any = None
    path: Path | None = None
    caption: str = ""


def scale_note(scene: Scene, render: RenderResult | None = None) -> str:
    """One-line statement of how the picture relates to true scale."""
    parts = []
    if scene.equipment_scale > 1.001:
        parts.append(
            f"Not to scale: subsea equipment enlarged up to x{scene.equipment_scale:.0f}"
        )
        if (
            abs(scene.spacing_scale - scene.equipment_scale) > 0.01
            and scene.spacing_scale > 1.001
        ):
            parts.append(f"drill-centre spacing x{scene.spacing_scale:.0f}")
        if scene.host_scale > 1.001:
            parts.append(f"host x{scene.host_scale:.1f}")
        parts.append("line diameters exaggerated")
    else:
        parts.append("Equipment at true scale")
    if render is not None and render.grid_spacing_m:
        spacing = render.grid_spacing_m
        text = f"{spacing / 1000:g} km" if spacing >= 1000 else f"{spacing:g} m"
        parts.append(f"seabed grid {text}")
    parts.append(f"water depth {scene.water_depth_m:g} m")
    return "; ".join(parts) + ". Illustration only - not an engineering drawing."


def check_illustration(
    scene: Scene, render: RenderResult, focus: Sequence[str] | None = None
) -> IllustrationReport:
    """Check that the picture shows what it claims to show.

    ``focus`` lists the owners that must be visible; by default every labelled owner is
    required. A missing owner, an empty frame or a label anchor outside the frame gives
    ``FAIL``; a poorly filled frame gives ``WARN``.
    """
    report = IllustrationReport(coverage=render.coverage())
    owner_of = {item.name: item.owner for item in scene.objects}
    for name, count in render.pixel_counts.items():
        owner = owner_of.get(name, name)
        report.visible[owner] = report.visible.get(owner, 0) + count
    line_kinds = ("flowline", "jumper", "umbilical", "riser")
    required = (
        list(focus)
        if focus
        else [label.owner for label in scene.labels if label.kind not in line_kinds]
    )
    for owner in dict.fromkeys(required):
        if report.visible.get(owner, 0) < _MIN_VISIBLE_PIXELS:
            report.hidden.append(owner)
    anchors = {
        label.owner: label.anchor for label in scene.labels if label.owner in required
    }
    for owner, anchor in anchors.items():
        pixel, depth = render.project(anchor[None, :])
        inside = (
            depth[0] > 0
            and 0 <= pixel[0, 0] < render.width
            and 0 <= pixel[0, 1] < render.height
        )
        if not inside and owner not in report.hidden:
            report.off_frame_labels.append(owner)
    if report.hidden:
        report.status = "FAIL"
        report.messages.append("Not visible: " + ", ".join(report.hidden))
    if report.off_frame_labels:
        report.status = "FAIL"
        report.messages.append(
            "Label anchor outside the frame: " + ", ".join(report.off_frame_labels)
        )
    if report.coverage < 0.03:
        report.status = "FAIL"
        report.messages.append("The scene covers less than 3 % of the frame")
    equipment_pixels = sum(
        count
        for owner, count in report.visible.items()
        if owner not in ("Seabed", "Sea")
    )
    if (
        report.status == "PASS"
        and equipment_pixels < 0.004 * render.width * render.height
    ):
        report.status = "WARN"
        report.messages.append(
            "Equipment fills less than 0.4 % of the frame; zoom in or enlarge it"
        )
    return report


def _place_labels(
    anchors: np.ndarray,
    sizes: np.ndarray,
    width: int,
    height: int,
    top: float,
    busy: np.ndarray | None = None,
    reserved: Sequence[tuple[float, float, float, float]] = (),
    bottom: float = 44.0,
) -> tuple[list[tuple[float, float] | None], int]:
    """Greedy call-out placement: boxes near their anchors, pushed apart until they clear.

    ``busy`` marks pixels that show equipment; boxes prefer empty seabed or backdrop.
    ``reserved`` lists ``(left, upper, right, lower)`` areas that are already taken.
    """
    order = np.argsort(anchors[:, 1])
    integral = None
    if busy is not None:
        integral = np.zeros((height + 1, width + 1))
        integral[1:, 1:] = np.cumsum(np.cumsum(busy.astype(float), axis=0), axis=1)
    boxes: list[tuple[float, float, float, float]] = list(reserved)
    centers: list[tuple[float, float] | None] = [None] * len(anchors)
    collisions = 0
    pad = 6.0
    for index in order:
        box_w, box_h = sizes[index]
        anchor_x, anchor_y = anchors[index]
        best, best_cost = None, None
        for lift in (46, 78, 112, 150, 195, 245, 300):
            for shift in (0, -70, 70, -140, 140, -220, 220, -310, 310):
                for direction in (-1.0, 1.0):
                    center_x = anchor_x + shift
                    center_y = anchor_y + direction * (lift + box_h / 2.0)
                    left, right = center_x - box_w / 2.0, center_x + box_w / 2.0
                    upper, lower = center_y - box_h / 2.0, center_y + box_h / 2.0
                    if (
                        left < 8
                        or right > width - 8
                        or upper < top
                        or lower > height - bottom
                    ):
                        continue
                    overlap = any(
                        left < other[2] + pad
                        and right > other[0] - pad
                        and upper < other[3] + pad
                        and lower > other[1] - pad
                        for other in boxes
                    )
                    covers = any(
                        left - 4 < other_x < right + 4
                        and upper - 4 < other_y < lower + 4
                        for other_x, other_y in anchors
                    )
                    cost = lift + abs(shift) * 0.8 + (160 if direction > 0 else 0)
                    cost += 5000 if overlap else 0
                    cost += 600 if covers else 0
                    if integral is not None:
                        x0, x1 = int(max(left, 0)), int(min(right, width))
                        y0, y1 = int(max(upper, 0)), int(min(lower, height))
                        covered = (
                            integral[y1, x1]
                            - integral[y0, x1]
                            - integral[y1, x0]
                            + integral[y0, x0]
                        )
                        cost += 700.0 * covered / max((x1 - x0) * (y1 - y0), 1)
                    if best_cost is None or cost < best_cost:
                        best, best_cost = (
                            center_x,
                            center_y,
                            left,
                            upper,
                            right,
                            lower,
                        ), cost
        if best is None:
            continue
        if best_cost is not None and best_cost >= 5000:
            collisions += 1
        centers[index] = (best[0], best[1])
        boxes.append(best[2:])
    return centers, collisions


def _fact_rows(facts: Any) -> list[tuple[str, str]]:
    """Normalise a design-data mapping or a sequence of pairs to ``(name, value)`` rows."""
    if not facts:
        return []
    pairs = facts.items() if isinstance(facts, Mapping) else facts
    rows = []
    for pair in pairs:
        if isinstance(pair, str) or len(pair) != 2:
            raise ValueError(
                "facts must be a mapping or a sequence of (name, value) pairs"
            )
        rows.append((str(pair[0]), str(pair[1])))
    return rows


def _panel_position(
    box_w: float,
    box_h: float,
    width: int,
    height: int,
    top: float,
    bottom: float,
    busy: np.ndarray,
    legend: bool,
) -> tuple[float, float, float]:
    """Corner for the design-data panel that hides the least equipment.

    Returns ``(left, upper, hidden_fraction)``.
    """
    margin = 18.0
    corners = [
        (width - box_w - margin, 16.0),
        (margin, top + 8.0),
        (margin, height - bottom - box_h - margin),
    ]
    if not legend:
        corners.append((width - box_w - margin, height - bottom - box_h - margin))
    best = None
    for left, upper in corners:
        x0, x1 = int(max(left, 0)), int(min(left + box_w, width))
        y0, y1 = int(max(upper, 0)), int(min(upper + box_h, height))
        if x1 <= x0 or y1 <= y0:
            continue
        hidden = float(busy[y0:y1, x0:x1].mean())
        if best is None or hidden < best[2] - 1e-3:
            best = (left, upper, hidden)
    if best is None:
        return margin, top + 8.0, 1.0
    return best


def illustrate(
    scene: Scene,
    camera: Camera | str = "overview",
    title: str | None = None,
    subtitle: str | None = None,
    labels: bool | str | Sequence[str] = True,
    legend: bool = True,
    note: str | None = None,
    save_path: str | Path | None = None,
    settings: RenderSettings | None = None,
    focus: Sequence[str] | None = None,
    dpi: int = 100,
    facts: Mapping[str, Any] | Sequence[tuple[str, Any]] | None = None,
    facts_title: str | None = None,
    reserved: Sequence[tuple[float, float, float, float]] = (),
    render: RenderResult | None = None,
) -> Illustration:
    """Render a scene and compose a labelled illustration.

    ``camera`` is a :class:`Camera` or the name of a scene view (``overview``, ``seabed`` or
    ``detail`` with ``focus``). ``labels`` may be ``True`` (all equipment labels), ``False``, a
    list of owner names, or ``"parts"`` to call out the components of the focus equipment.
    ``facts`` adds a design-data panel: a mapping (or pairs) of names to already formatted
    values with units, for example ``{"Design pressure": "310 bara"}``. The panel is placed in
    the corner where it hides the least equipment and call-outs keep clear of it. ``reserved``
    lists ``(left, upper, right, lower)`` areas in picture pixels that call-outs must also keep
    clear of, for a legend that the caller adds to the figure afterwards. ``render`` is
    a finished :func:`render_scene` result for the same scene, camera and settings; rendering is
    the slow step, so a caller can do it for several views at once. The returned
    :class:`Illustration` carries the matplotlib figure, the saved path and a quality report
    whose ``status`` is ``PASS``, ``WARN`` or ``FAIL``.
    """
    settings = settings or RenderSettings()
    if isinstance(camera, str):
        camera = scene.camera(
            camera, focus=focus, aspect=settings.width / settings.height
        )
    if render is None:
        render = render_scene(scene, camera, settings)
    if labels == "parts":
        owners = list(focus) if focus else [label.owner for label in scene.labels]
        wanted = [label for label in scene.part_labels if label.owner in owners]
    else:
        wanted = [
            label
            for label in scene.labels
            if labels is True or (labels and label.owner in labels)
        ]
    line_kinds = ("flowline", "jumper", "umbilical", "riser")
    report = check_illustration(
        scene,
        render,
        focus
        or list(
            dict.fromkeys(
                label.owner for label in wanted if label.kind not in line_kinds
            )
        ),
    )
    caption = note if note is not None else scale_note(scene, render)
    illustration = Illustration(render=render, report=report, caption=caption)
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.lines import Line2D
        from matplotlib.patches import FancyBboxPatch, Rectangle
    except ImportError:
        if save_path is not None:
            illustration.path = render.save_png(save_path)
        report.messages.append(
            "matplotlib is not installed: saved the unlabelled render"
        )
        if report.status == "PASS":
            report.status = "WARN"
        return illustration

    width, height = render.width, render.height
    figure = plt.figure(figsize=(width / dpi, height / dpi), dpi=dpi)
    axes = figure.add_axes([0.0, 0.0, 1.0, 1.0])
    axes.imshow(render.image, extent=(0, width, height, 0), interpolation="nearest")
    axes.set_xlim(0, width)
    axes.set_ylim(height, 0)
    axes.axis("off")
    font = max(8.5, 10.5 * height / 1000.0)
    dark = render.style == "underwater"
    ink = "#0E1B2A"
    panel = {
        "boxstyle": "round,pad=0.35,rounding_size=0.25",
        "fc": "white",
        "ec": ink,
        "lw": 0.8,
        "alpha": 0.94,
    }

    top = 12.0
    heading = title if title is not None else scene.title
    if heading:
        axes.text(
            22,
            20,
            heading,
            fontsize=font * 1.75,
            fontweight="bold",
            va="top",
            ha="left",
            color="white" if dark else ink,
            zorder=6,
        )
        top = 20 + font * 1.75 * 1.5
        if subtitle:
            axes.text(
                22,
                top,
                subtitle,
                fontsize=font * 1.05,
                va="top",
                ha="left",
                color="#D6E6F2" if dark else "#33475B",
                zorder=6,
            )
            top += font * 1.05 * (1.6 + 1.3 * subtitle.count("\n"))

    backdrop = [
        index
        for index, item in enumerate(
            item for item in scene.objects if len(item.mesh.faces)
        )
        if item.kind in ("seabed", "soil", "water")
    ]
    busy = (render.object_ids >= 0) & ~np.isin(render.object_ids, backdrop)
    # Caption strip: wrap the caption so it is never cut off in a narrow picture.
    caption_font = font * 0.88
    caption_lines = wrap(
        caption, max(int((width - 32) / (0.8 * caption_font)), 20)
    ) or [""]
    strip = caption_font * (1.25 + 1.7 * len(caption_lines))

    taken = [tuple(float(value) for value in area) for area in reserved]
    rows = _fact_rows(facts)
    if rows:
        small = font * 0.95
        line = small * 1.72
        key_w = max(len(key) for key, _ in rows) * small * 0.66
        value_w = max(len(value) for _, value in rows) * small * 0.7
        box_w = max(
            key_w + value_w + 54.0, len(facts_title or "") * small * 0.78 + 30.0
        )
        box_h = (len(rows) + (1.25 if facts_title else 0.0)) * line + 20.0
        left, upper, hidden = _panel_position(
            box_w,
            box_h,
            width,
            height,
            top,
            strip,
            busy,
            bool(legend and scene.services),
        )
        report.facts_panel_hidden_fraction = round(hidden, 3)
        if hidden > 0.2:
            report.messages.append(
                f"The design-data panel covers equipment ({100.0 * hidden:.0f}% of its area)"
            )
            if report.status == "PASS":
                report.status = "WARN"
        axes.add_patch(
            FancyBboxPatch(
                (left, upper),
                box_w,
                box_h,
                boxstyle="round,pad=0,rounding_size=7",
                fc="white",
                ec=ink,
                lw=0.9,
                alpha=0.95,
                zorder=7,
            )
        )
        cursor = upper + 10.0 + line / 2.0
        if facts_title:
            axes.text(
                left + 14.0,
                cursor,
                facts_title,
                fontsize=small * 1.04,
                fontweight="bold",
                va="center",
                ha="left",
                color=ink,
                zorder=8,
            )
            cursor += 1.25 * line
            axes.plot(
                [left + 12.0, left + box_w - 12.0],
                [cursor - 0.68 * line] * 2,
                color=ink,
                lw=0.7,
                zorder=8,
            )
        for key, value in rows:
            axes.text(
                left + 14.0,
                cursor,
                key,
                fontsize=small,
                va="center",
                ha="left",
                color="#33475B",
                zorder=8,
            )
            axes.text(
                left + box_w - 14.0,
                cursor,
                value,
                fontsize=small,
                fontweight="bold",
                va="center",
                ha="right",
                color=ink,
                zorder=8,
            )
            cursor += line
        taken.append((left, upper, left + box_w, upper + box_h))

    if wanted:
        points = np.array([label.anchor for label in wanted])
        pixels, depth = render.project(points)
        usable = [
            index
            for index in range(len(wanted))
            if depth[index] > 0
            and 0 <= pixels[index, 0] < width
            and 0 <= pixels[index, 1] < height
        ]
        if labels == "parts":
            # Keep one visible anchor per component; drop components hidden from this camera.
            best: dict[tuple[str, str], int] = {}
            for index in usable:
                seen = render.depth[int(pixels[index, 1]), int(pixels[index, 0])]
                if depth[index] > seen * 1.012 + 0.04:
                    continue
                key = (wanted[index].owner, wanted[index].text)
                if key not in best or depth[index] < depth[best[key]]:
                    best[key] = index
            every = dict.fromkeys((label.owner, label.text) for label in wanted)
            report.hidden_callouts = [
                text
                for key, text in ((key, key[1]) for key in every)
                if key not in best
            ]
            if report.hidden_callouts:
                report.messages.append(
                    "Components hidden from this view: "
                    + ", ".join(report.hidden_callouts)
                )
            usable = sorted(best.values())
        texts = [wanted[index].text for index in usable]
        sizes = np.array(
            [
                [
                    max(len(line) for line in text.split("\n")) * font * 0.74 + 20.0,
                    (text.count("\n") + 1) * font * 1.75 + 12.0,
                ]
                for text in texts
            ]
        ).reshape(-1, 2)
        centers, collisions = _place_labels(
            pixels[usable], sizes, width, height, top, busy, taken, strip + 8.0
        )
        report.overlapping_labels = collisions
        for position, index, text in zip(centers, usable, texts):
            if position is None:
                report.unplaced_labels.append(wanted[index].owner)
                continue
            anchor_x, anchor_y = pixels[index]
            axes.plot(
                [anchor_x, position[0]],
                [anchor_y, position[1]],
                color=ink,
                lw=1.0,
                zorder=4,
                solid_capstyle="round",
            )
            axes.plot(
                [anchor_x],
                [anchor_y],
                marker="o",
                ms=4.5,
                mfc="white",
                mec=ink,
                mew=1.0,
                zorder=5,
            )
            _first, _, rest = text.partition("\n")
            axes.text(
                position[0],
                position[1],
                text,
                fontsize=font,
                ha="center",
                va="center",
                color=ink,
                bbox=panel,
                zorder=6,
                linespacing=1.25,
                fontweight="bold" if not rest else "normal",
            )
        if collisions:
            report.messages.append(f"{collisions} label(s) overlap another label")
            if report.status == "PASS":
                report.status = "WARN"
        if report.unplaced_labels:
            report.messages.append(
                "No room for label: " + ", ".join(report.unplaced_labels)
            )
            if report.status == "PASS":
                report.status = "WARN"

    if legend and scene.services:
        handles = [
            Line2D(
                [0],
                [0],
                color=SERVICE_COLORS.get(service, (0.5, 0.5, 0.5)),
                lw=4.5,
                solid_capstyle="round",
            )
            for service in scene.services
        ]
        names = [
            SERVICE_LABELS.get(service, service.replace("_", " ").capitalize())
            for service in scene.services
        ]
        box = axes.legend(
            handles,
            names,
            loc="lower right",
            bbox_to_anchor=(0.992, (strip + 14.0) / height),
            fontsize=font * 0.92,
            frameon=True,
            framealpha=0.94,
            edgecolor=ink,
            facecolor="white",
            borderpad=0.7,
            handlelength=2.2,
        )
        box.get_frame().set_linewidth(0.8)
        box.set_zorder(7)

    axes.add_patch(
        Rectangle(
            (0, height - strip), width, strip, fc=ink, ec="none", alpha=0.82, zorder=8
        )
    )
    axes.text(
        16,
        height - strip / 2.0,
        "\n".join(caption_lines),
        fontsize=caption_font,
        linespacing=1.3,
        va="center",
        ha="left",
        color="white",
        zorder=9,
    )
    illustration.figure = figure
    if save_path is not None:
        path = Path(save_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(path, dpi=dpi)
        illustration.path = path
    return illustration
