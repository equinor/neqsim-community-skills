import json
import struct

import pytest

np = pytest.importorskip("numpy")

from subsea_3d_illustration import (
    Camera,
    RenderSettings,
    build_subsea_scene,
    check_illustration,
    equipment,
    export_glb,
    export_html,
    export_obj,
    fit_camera,
    mesh,
    render_scene,
    scale_note,
    scene_from_layout,
)
from subsea_3d_illustration.scene import _Terrain

SMALL = RenderSettings(width=320, height=200, supersample=1)


def test_primitives_have_consistent_arrays_and_outward_normals():
    for part in (
        mesh.box((2.0, 1.0, 0.5)),
        mesh.cylinder(0.5, 2.0),
        mesh.sphere(1.0),
        mesh.tube([(0, 0, 0), (1, 0, 0), (1, 1, 0)], 0.1),
    ):
        assert len(part.vertices) == len(part.normals) == len(part.colors)
        assert part.faces.max() < len(part.vertices)
        assert np.allclose(np.linalg.norm(part.normals, axis=1), 1.0, atol=1e-6)
    ball = mesh.sphere(2.0)
    assert np.all(np.einsum("ij,ij->i", ball.vertices, ball.normals) > 0.0)
    assert np.allclose(np.linalg.norm(ball.vertices, axis=1), 2.0)


def test_box_bounds_and_merge_rebase_indices():
    first = mesh.box((2.0, 4.0, 6.0), center=(1.0, 0.0, 0.0))
    low, high = first.bounds()
    assert np.allclose(low, (0.0, -2.0, -3.0)) and np.allclose(high, (2.0, 2.0, 3.0))
    merged = mesh.Mesh.merge([first, first.translated((10.0, 0.0, 0.0))])
    assert merged.triangle_count == 2 * first.triangle_count
    assert merged.faces.max() == len(merged.vertices) - 1


def test_fillet_keeps_end_points_and_rounds_the_corner():
    path = mesh.fillet([(0, 0, 0), (10, 0, 0), (10, 10, 0)], 2.0)
    assert np.allclose(path[0], (0, 0, 0)) and np.allclose(path[-1], (10, 10, 0))
    assert np.linalg.norm(path - np.array([10.0, 0.0, 0.0]), axis=1).min() > 0.5


def test_invalid_geometry_is_rejected():
    with pytest.raises(ValueError):
        mesh.box((1.0, 0.0, 1.0))
    with pytest.raises(ValueError):
        mesh.tube([(0, 0, 0), (0, 0, 0)], 0.1)
    with pytest.raises(ValueError):
        equipment.xmas_tree(height=-1.0)
    with pytest.raises(ValueError):
        equipment.manifold(slots=0)


@pytest.mark.parametrize(
    "builder, hubs",
    [
        (equipment.xmas_tree, {"flowline", "top"}),
        (equipment.manifold, {"export", "export2", "slot1", "slot4", "top"}),
        (equipment.template, {"export", "slot1", "top"}),
        (equipment.plet, {"hub", "pipe", "top"}),
        (equipment.booster, {"inlet", "outlet", "top"}),
        (equipment.umbilical_termination, {"umbilical", "lead", "top"}),
        (equipment.fpso, {"turret", "top"}),
    ],
)
def test_equipment_models_expose_hubs_and_follow_dimensions(builder, hubs):
    assembly = builder()
    assert hubs <= set(assembly.hubs)
    assert sum(part.triangle_count for part in assembly.merged().values()) > 100


def test_manifold_follows_requested_dimensions_and_slots():
    small = equipment.manifold(length=10.0, width=6.0, height=4.0, slots=2)
    large = equipment.manifold(length=20.0, width=12.0, height=6.0, slots=6)
    low, high = mesh.Mesh.merge(large.merged().values()).bounds()
    assert high[0] - low[0] == pytest.approx(20.0, rel=0.25)
    assert high[2] == pytest.approx(6.0, rel=0.1)
    assert sum(name.startswith("slot") for name in small.hubs) == 2
    assert sum(name.startswith("slot") for name in large.hubs) == 6


def test_jumper_path_connects_both_hubs():
    for style in ("rigid_m", "inverted_u", "flexible"):
        path = equipment.jumper_path((0, 0, 2), (30, 5, 3), style, rise=3.0, radius=0.1)
        assert np.allclose(path[0], (0, 0, 2)) and np.allclose(path[-1], (30, 5, 3))
    with pytest.raises(ValueError):
        equipment.jumper_path((0, 0, 2), (0, 0, 3))


@pytest.mark.parametrize("style", ["rigid_m", "flexible"])
@pytest.mark.parametrize("seabed_z", [0.0, -300.0])
def test_tall_jumper_stays_above_seabed(style, seabed_z):
    start = (0.0, 0.0, seabed_z + 1.2)
    end = (25.0, 0.0, seabed_z + 1.2)
    path = equipment.jumper_path(start, end, style, rise=8.0, seabed_z=seabed_z)
    assert np.allclose(path[0], start)
    assert np.allclose(path[-1], end)
    assert path[:, 2].min() >= seabed_z + 0.1


def test_rigid_jumper_crown_changes_without_deepening_low_run():
    start, end = (0.0, 0.0, 2.5), (25.0, 0.0, 2.5)
    baseline = equipment.jumper_path(start, end, rise=3.0)
    taller = equipment.jumper_path(start, end, rise=8.0)
    assert baseline[:, 2].min() == pytest.approx(1.75)
    assert taller[:, 2].min() == pytest.approx(1.75)
    assert taller[:, 2].max() == pytest.approx(10.5)


def test_jumper_buried_hub_is_rejected():
    with pytest.raises(ValueError, match="hubs must be at or above"):
        equipment.jumper_path((0, 0, -2), (25, 0, 1), seabed_z=-1.0)


@pytest.mark.parametrize("ridge_height", [1.0, 20.0])
def test_scene_checks_jumper_against_terrain_between_hubs(monkeypatch, ridge_height):
    def terrain_height(self, x, y):
        return -300.0 + ridge_height * np.maximum(
            1.0 - np.abs(np.asarray(x) - 12.5) / 4.0, 0.0
        )

    monkeypatch.setattr(_Terrain, "height", terrain_height)
    spec = {
        "water_depth_m": 300.0,
        "equipment": [{"name": "W1", "type": "xmas_tree", "x": 0.0, "y": 0.0}],
        "lines": [
            {
                "type": "jumper",
                "name": "J-01",
                "from": [0.0, 0.0],
                "to": [25.0, 0.0],
                "rise_m": 8.0,
            }
        ],
    }
    if ridge_height > 8.0:
        with pytest.raises(ValueError, match="J-01.*below the seabed"):
            build_subsea_scene(spec)
    else:
        original_line_mesh = equipment.line_mesh

        def check_path(path, *args, **kwargs):
            assert np.all(path[:, 2] >= terrain_height(None, path[:, 0], path[:, 1]))
            return original_line_mesh(path, *args, **kwargs)

        monkeypatch.setattr(equipment, "line_mesh", check_path)
        assert build_subsea_scene(spec).kinds["J-01"] == "jumper"


def test_true_scale_scene_places_equipment_on_the_seabed(
    scene_spec,
):
    scene = build_subsea_scene(scene_spec(), equipment_scale=1.0)
    assert scene.equipment_scale == 1.0
    assert scene.water_depth_m == 300.0
    low, high = scene.bounds(["M1"])
    assert high[2] < -290.0 and low[2] > -310.0
    assert high[0] - low[0] == pytest.approx(12.0, rel=0.3)
    assert scene.hubs["FPSO.turret"][2] < 0.0
    assert {"M1", "W1", "W2", "PLET-1", "FPSO", "Production"} <= set(scene.kinds)
    assert "production" in scene.services


def test_structures_sit_on_the_highest_seabed_point_under_them(
    scene_spec,
):
    spec = scene_spec()
    spec["seabed"] = {"slope_x": 0.1, "relief_m": 0.0}
    scene = build_subsea_scene(spec, equipment_scale=1.0, only_group="DC1")
    base = scene.hubs["M1.top"][2] - 5.0
    seabed = next(item for item in scene.objects if item.kind == "seabed").mesh.vertices
    low, high = scene.bounds(["M1"])
    under = seabed[
        (seabed[:, 0] >= low[0] - 3.0)
        & (seabed[:, 0] <= high[0] + 3.0)
        & (seabed[:, 1] >= low[1] - 3.0)
        & (seabed[:, 1] <= high[1] + 3.0)
    ]
    assert len(under) > 0
    inside = under[(under[:, 0] >= low[0]) & (under[:, 0] <= high[0])]
    if len(inside):
        assert inside[:, 2].max() <= base + 0.05
    # A 12 m long structure on a 10 % slope sits about 0.6 m above the seabed at its centre.
    assert base > under[:, 2].min()
    assert base - under[:, 2].mean() == pytest.approx(0.6, abs=0.45)


def test_gravity_base_manifold_gets_a_mudmat():
    from subsea_3d_illustration import equipment

    anchored = equipment.manifold(foundation="suction_anchor")
    gravity = equipment.manifold(foundation="Gravity Base")
    assert "Mudmat foundation" in gravity.callouts
    assert "Suction anchor foundation" in anchored.callouts


def test_auto_scale_enlarges_equipment_without_overlap(
    scene_spec,
):
    scene = build_subsea_scene(scene_spec(), equipment_scale="auto")
    assert scene.equipment_scale > scene.spacing_scale > 1.0
    assert 1.0 <= scene.host_scale <= 4.0
    centers = {}
    for name in ("M1", "W1", "W2", "PLET-1"):
        low, high = scene.bounds([name])
        centers[name] = ((low + high) / 2.0)[:2], np.linalg.norm((high - low)[:2]) / 2.0
    for first in centers:
        for second in centers:
            if first < second:
                gap = np.linalg.norm(centers[first][0] - centers[second][0])
                assert gap > 0.5 * (centers[first][1] + centers[second][1])
    assert "Not to scale" in scale_note(scene)
    assert "true scale" in scale_note(
        build_subsea_scene(scene_spec(), equipment_scale=1.0)
    )


def test_group_scene_keeps_only_the_group_and_cuts_outgoing_lines(
    scene_spec,
):
    scene = build_subsea_scene(scene_spec(), equipment_scale=1.0, only_group="DC1")
    assert "FPSO" not in scene.kinds
    assert "Production" in scene.kinds
    low, high = scene.bounds(["Production"])
    assert low[0] >= scene.extent[0] - 1.0 and high[0] <= scene.extent[1] + 1.0
    with pytest.raises(ValueError):
        build_subsea_scene(scene_spec(), only_group="missing")


def test_specification_errors_are_explained(
    scene_spec,
):
    spec = scene_spec()
    spec["lines"].append({"type": "jumper", "from": "W1.flowline", "to": "M1.slot9"})
    with pytest.raises(ValueError, match="available hubs"):
        build_subsea_scene(spec)
    with pytest.raises(ValueError, match="water_depth_m"):
        build_subsea_scene(
            {"equipment": [{"name": "A", "type": "plet", "x": 0, "y": 0}]}
        )
    with pytest.raises(ValueError, match="unique name"):
        build_subsea_scene(
            {
                "water_depth_m": 100.0,
                "equipment": [
                    {"name": "A", "type": "plet"},
                    {"name": "A", "type": "plet"},
                ],
            }
        )
    with pytest.raises(ValueError, match="Unknown equipment type"):
        build_subsea_scene(
            {"water_depth_m": 100.0, "equipment": [{"name": "A", "type": "spaceship"}]}
        )


def test_render_is_deterministic_and_shows_every_object(
    scene_spec,
):
    scene = build_subsea_scene(scene_spec(), equipment_scale="auto")
    camera = scene.camera("overview", aspect=1.6)
    first = render_scene(scene, camera, SMALL)
    second = render_scene(scene, camera, SMALL)
    assert first.image.shape == (200, 320, 3) and first.image.dtype == np.uint8
    assert np.array_equal(first.image, second.image)
    assert first.style == "diorama"
    assert 0.1 < first.coverage() <= 1.0
    report = check_illustration(scene, first)
    assert report.status in ("PASS", "WARN")
    assert not report.hidden
    assert report.visible["FPSO"] > 0 and report.visible["M1"] > 0


def test_nearer_surface_hides_the_farther_one():
    class Tiny:
        water_depth_m = 0.0
        extent = None

    from subsea_3d_illustration.scene import SceneObject

    tiny = Tiny()
    tiny.objects = [
        SceneObject("far", "far", "box", mesh.box((4, 4, 4), (0, 10, 0), (1, 0, 0))),
        SceneObject("near", "near", "box", mesh.box((4, 4, 4), (0, 0, 0), (0, 1, 0))),
    ]
    result = render_scene(
        tiny,
        Camera((0, -20, 0), (0, 0, 0)),
        RenderSettings(160, 120, 1, style="underwater"),
    )
    middle = result.object_ids[60, 80]
    assert result.object_names[middle] == "near"
    assert "far" not in result.pixel_counts
    assert result.depth[60, 80] == pytest.approx(18.0, abs=0.05)


def test_quality_check_fails_when_focus_is_out_of_view(
    scene_spec,
):
    scene = build_subsea_scene(scene_spec(), equipment_scale=1.0, only_group="DC1")
    corner = np.array([scene.extent[0], scene.extent[2], -300.0])
    away = fit_camera(
        np.array([[4.0, 4.0, -2.0], [24.0, 24.0, 2.0]]) + corner, 45.0, 30.0
    )
    render = render_scene(scene, away, SMALL)
    report = check_illustration(scene, render, focus=["M1"])
    assert report.status == "FAIL"
    assert "M1" in report.hidden


def test_png_writer_produces_a_valid_file(scene_spec, tmp_path):
    scene = build_subsea_scene(scene_spec(), equipment_scale="auto")
    path = render_scene(scene, scene.camera("overview"), SMALL).save_png(
        tmp_path / "picture.png"
    )
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert struct.unpack(">II", data[16:24]) == (320, 200)


def test_exports_are_self_contained(scene_spec, tmp_path):
    scene = build_subsea_scene(scene_spec(), equipment_scale="auto")
    glb = export_glb(scene, tmp_path / "field.glb").read_bytes()
    magic, version, length = struct.unpack("<III", glb[:12])
    assert (magic, version, length) == (0x46546C67, 2, len(glb))
    json_length = struct.unpack("<I", glb[12:16])[0]
    document = json.loads(glb[20 : 20 + json_length])
    assert document["extras"]["equipment_scale"] == pytest.approx(scene.equipment_scale)
    assert {node["name"] for node in document["nodes"]} >= {"M1", "FPSO", "Seabed"}
    html = export_html(scene, tmp_path / "field.html").read_text(encoding="utf-8")
    assert "Synthetic tie-back" in html and 'getContext("webgl"' in html
    assert "http://" not in html and "https://" not in html
    obj = export_obj(scene, tmp_path / "field.obj").read_text(encoding="utf-8")
    assert obj.count("\no ") >= 5


def test_viewer_preserves_engineering_text(scene_spec, tmp_path):
    scene = build_subsea_scene(scene_spec(), equipment_scale="auto")
    title = "Åsgard A & B < 5 bar"
    note = "Keep <!--TITLE--> and </script> as plain text"
    viewer = export_html(scene, tmp_path / "field.html", title, note)
    markup = viewer.read_text(encoding="utf-8")
    assert "<title>Åsgard A &amp; B &lt; 5 bar</title>" in markup
    raw = markup.split("const DATA = ", 1)[1].split(";\n", 1)[0]
    assert "<" not in raw
    data = json.loads(raw)
    assert data["title"] == title
    assert data["note"] == note


def test_layout_nodes_convert_to_a_scene_specification():
    nodes = [
        {"name": "HOST", "x": 0.0, "y": 0.0, "water_depth_m": 320.0, "kind": "host"},
        {
            "name": "M1",
            "x": 6000.0,
            "y": 1500.0,
            "water_depth_m": 335.0,
            "kind": "manifold",
        },
        {
            "name": "T1",
            "x": 8500.0,
            "y": 3200.0,
            "water_depth_m": 340.0,
            "kind": "template",
        },
    ]
    spec = scene_from_layout(
        nodes,
        "HOST",
        flowlines=[("HOST", "M1"), ("M1", "T1")],
        umbilical=[("HOST", "M1")],
    )
    assert spec["water_depth_m"] == pytest.approx(331.67, abs=0.01)
    assert [item["type"] for item in spec["equipment"]] == [
        "fpso",
        "manifold",
        "template",
    ]
    assert spec["lines"][0]["to"] == "HOST"
    scene = build_subsea_scene(spec, equipment_scale="auto")
    assert {"HOST", "M1", "T1"} <= set(scene.kinds)
    with pytest.raises(ValueError):
        scene_from_layout(nodes, "NOPE")
