import json

import pytest

pytest.importorskip("numpy")
matplotlib = pytest.importorskip("matplotlib")
matplotlib.use("Agg")

from subsea_3d_illustration import (
    RenderSettings,
    build_subsea_scene,
    export_html,
    illustrate,
    illustration_set,
    render_scene,
)

SMALL = RenderSettings(width=480, height=300, supersample=1)


def test_illustrate_returns_labelled_figure_and_report(scene_spec, tmp_path):
    scene = build_subsea_scene(scene_spec(), equipment_scale="auto")
    result = illustrate(
        scene,
        "overview",
        title="Overview",
        save_path=tmp_path / "overview.png",
        settings=SMALL,
    )
    assert result.path.exists() and result.path.stat().st_size > 5000
    assert result.report.status in ("PASS", "WARN")
    assert "Not to scale" in result.caption and "water depth 300 m" in result.caption
    texts = [text.get_text() for text in result.figure.axes[0].texts]
    assert "Overview" in texts and "M1" in texts and "FPSO" in texts


def test_component_call_outs_only_name_visible_parts(
    scene_spec,
):
    scene = build_subsea_scene(scene_spec(), equipment_scale=1.0, only_group="DC1")
    camera = scene.camera(
        "detail", focus=["W1"], azimuth_deg=-100.0, elevation_deg=15.0, zoom=0.8
    )
    result = illustrate(
        scene, camera, focus=["W1"], labels="parts", legend=False, settings=SMALL
    )
    texts = {text.get_text() for text in result.figure.axes[0].texts}
    named = {label.text for label in scene.part_labels if label.owner == "W1"}
    shown = texts & named
    assert len(shown) >= 3
    assert shown.isdisjoint(result.report.hidden_callouts)
    assert shown | set(result.report.hidden_callouts) == named


def test_illustration_set_writes_pictures_viewer_model_and_manifest(
    scene_spec, tmp_path
):
    manifest = illustration_set(
        scene_spec(), tmp_path, settings=SMALL, close_ups=["M1"]
    )
    assert manifest["status"] in ("PASS", "WARN")
    kinds = [figure["kind"] for figure in manifest["figures"]]
    assert kinds == ["overview", "group", "close_up"]
    for figure in manifest["figures"]:
        assert (tmp_path / figure["file"]).exists()
        assert figure["caption"].endswith("not an engineering drawing.")
    assert (tmp_path / manifest["interactive_viewer"]).exists()
    assert (tmp_path / manifest["model"]).exists()
    stored = json.loads((tmp_path / "illustrations.json").read_text(encoding="utf-8"))
    assert stored["scales"]["equipment"] > 1.0
    with pytest.raises(ValueError):
        illustration_set(scene_spec(), tmp_path, settings=SMALL, close_ups=["missing"])


def test_design_data_panel_is_drawn_and_reported(scene_spec, tmp_path):
    scene = build_subsea_scene(scene_spec(), equipment_scale=1.0, only_group="DC1")
    camera = scene.camera(
        "detail", focus=["M1"], azimuth_deg=-100.0, elevation_deg=15.0, zoom=0.8
    )
    result = illustrate(
        scene,
        camera,
        focus=["M1"],
        labels="parts",
        legend=False,
        settings=SMALL,
        facts={"Design pressure": "310 bara", "Dry weight": "720 t"},
        facts_title="NeqSim design data",
    )
    texts = [text.get_text() for text in result.figure.axes[0].texts]
    for expected in ("NeqSim design data", "Design pressure", "310 bara", "720 t"):
        assert expected in texts
    hidden = result.report.facts_panel_hidden_fraction
    assert hidden is not None and 0.0 <= hidden < 0.2
    assert result.report.to_dict()["facts_panel_hidden_fraction"] == hidden
    with pytest.raises(ValueError):
        illustrate(scene, camera, settings=SMALL, facts=["not a pair"])


def test_illustration_set_reads_design_data_from_the_specification(
    scene_spec, tmp_path
):
    spec = scene_spec()
    spec["facts"] = {"Water depth": "300 m"}
    spec["equipment"][1]["facts"] = {"Header": "10 in"}
    manifest = illustration_set(
        spec, tmp_path, settings=SMALL, close_ups=["M1"], interactive=False, model=False
    )
    reports = {figure["kind"]: figure["quality"] for figure in manifest["figures"]}
    assert reports["overview"]["facts_panel_hidden_fraction"] is not None
    assert reports["close_up"]["facts_panel_hidden_fraction"] is not None
    assert reports["group"]["facts_panel_hidden_fraction"] is None


def test_long_caption_is_wrapped_inside_a_narrow_picture(
    scene_spec,
):
    scene = build_subsea_scene(scene_spec(), equipment_scale="auto")
    result = illustrate(scene, "overview", settings=SMALL)
    caption = max(
        (
            text.get_text()
            for text in result.figure.axes[0].texts
            if "Illustration only" in text.get_text()
        ),
        key=len,
    )
    assert "\n" in caption
    assert caption.replace("\n", " ") == result.caption


def test_labels_keep_clear_of_a_reserved_area(scene_spec):
    scene = build_subsea_scene(scene_spec(), equipment_scale="auto")
    camera = scene.camera("overview", aspect=1.6)
    render = render_scene(scene, camera, SMALL)
    free = illustrate(scene, camera, legend=False, settings=SMALL, render=render)
    assert free.render is render

    def boxes(picture):
        figure = picture.figure
        renderer = figure.canvas.get_renderer()
        to_data = figure.axes[0].transData.inverted()
        found = {}
        for text in figure.axes[0].texts:
            corners = to_data.transform(text.get_window_extent(renderer).get_points())
            found[text.get_text()] = (*corners.min(axis=0), *corners.max(axis=0))
        return found

    # Reserve the place that the label takes by itself, then it has to move.
    taken = boxes(free)["M1"]
    moved = boxes(
        illustrate(
            scene, camera, legend=False, settings=SMALL, render=render, reserved=[taken]
        )
    )["M1"]
    apart = (
        moved[2] <= taken[0]
        or moved[0] >= taken[2]
        or moved[3] <= taken[1]
        or moved[1] >= taken[3]
    )
    assert apart


def test_viewer_keeps_named_views_and_legend(scene_spec, tmp_path):
    scene = build_subsea_scene(scene_spec(), equipment_scale="auto")
    camera = scene.camera("overview")
    page = export_html(
        scene,
        tmp_path / "field.html",
        views={"Overview": camera},
        legend=[{"text": "Gas", "color": "#E0604C"}],
    ).read_text(encoding="utf-8")
    start = page.index("const DATA = ") + len("const DATA = ")
    data = json.JSONDecoder().raw_decode(page[start:])[0]
    assert data["legend"] == [{"text": "Gas", "color": "#E0604C"}]
    view = data["views"][0]
    distance = sum((a - b) ** 2 for a, b in zip(camera.eye, camera.target)) ** 0.5
    assert view["name"] == "Overview"
    assert view["distance"] == pytest.approx(distance)
