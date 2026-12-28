import numpy as np
import pytest
from reservoir_to_topside_3d import build_scene, read_results
from reservoir_to_topside_3d.frame import round_factor
from reservoir_to_topside_3d.ground import FLUID_COLORS, OUTSIDE_COLOR
from reservoir_to_topside_3d.scene import pipe_colors


def _mesh(system, name):
    return next(item.mesh for item in system.scene.objects if item.name == name)


def _label(system, owner):
    return next(label for label in system.scene.labels if label.owner == owner)


def test_scale_factors_are_round_and_stated(spec, document):
    frame = build_scene(spec, read_results(document)).frame
    for factor in (*frame.zone_factors.values(), frame.flowline_factor):
        assert round_factor(factor) == pytest.approx(factor)
        assert f"x{factor:g}" in frame.scale_text()
    # Depth to display and one zone at a time: the scale is constant inside a zone.
    top, floor = frame.knots_depth[2:]
    middle = frame.z(0.5 * (top + floor))
    assert middle == pytest.approx(0.5 * (frame.z(top) + frame.z(floor)))


def test_round_factor_has_no_floating_point_noise():
    assert round_factor(0.36) == 0.3
    assert round_factor(1.0) == 1.0
    assert round_factor(27.0) == 25.0


def test_contact_is_flat_and_separates_the_fluid_colours(spec):
    system = build_scene(spec)
    mesh = _mesh(system, "Section reservoir")
    contact = float(system.frame.z(3815.0))
    mixed = {
        fluid: 0.86 * np.array(FLUID_COLORS[fluid]) + 0.14 * OUTSIDE_COLOR
        for fluid in ("gas", "water")
    }
    height = {
        fluid: mesh.vertices[np.isclose(mesh.colors, color).all(axis=1), 2]
        for fluid, color in mixed.items()
    }
    # The two fluids meet at exactly one depth, with nothing on the wrong side of it.
    assert height["gas"].min() == pytest.approx(contact)
    assert height["water"].max() == pytest.approx(contact)


def test_well_is_drawn_on_its_survey_and_lies_in_the_cut_face(spec):
    # The well turns, so the cut has to follow it sideways.
    spec["well"]["survey"] = [
        [0, 0, 60],
        [700, 0, 60],
        [1500, 30, 60],
        [2600, 30, 110],
        [3800, 30, 110],
    ]
    spec["reservoir"]["center"] = [1100.0, 150.0]
    system = build_scene(spec)
    x, y = system.frame.plan(system.well.path[:, 0], system.well.path[:, 1])
    depth = system.well.path[:, 2]
    tube = _mesh(system, "Well").vertices
    centres = np.column_stack([x, y, system.frame.z(depth)])
    radius = 1.15 * 0.0030 * system.span
    for centre in centres[20:-1:20]:  # the ends are closed by caps
        gap = np.linalg.norm(tube - centre, axis=1).min()
        assert gap == pytest.approx(radius, rel=0.05)
    face = _mesh(system, "Section overburden").vertices
    level = np.abs(face[:, 2] - system.frame.z(2500.0)) < 0.01 * system.span
    near = np.abs(face[:, 0] - np.interp(2500.0, depth, x)) < 0.02 * system.span
    assert face[level & near, 1].mean() == pytest.approx(
        np.interp(2500.0, depth, y), abs=0.005 * system.span
    )


def test_labels_and_pipe_colours_come_from_the_results(spec, document):
    results = read_results(document)
    system = build_scene(spec, results)
    for node, owner in (
        ("wellhead", "Wellhead"),
        ("separator_inlet", "Separator inlet"),
    ):
        assert _label(system, owner).text.endswith(results.label(node))
    colors = _mesh(system, "Well").colors
    expected = pipe_colors(
        [
            node["pressure_bara"]
            for node in (results.nodes["wellhead"], results.nodes["bottom_hole"])
        ],
        system.value_range,
    )
    for color in expected:
        assert np.abs(colors - color).max(axis=1).min() < 1e-6


def test_riser_starts_at_the_calculated_riser_foot(spec, document):
    results = read_results(document)
    system = build_scene(spec, results)
    foot = np.interp(
        results.riser_start_m,
        results.flowline.position,
        results.flowline.values["pressure_bara"],
    )
    expected = pipe_colors([foot], system.value_range)[0]
    for name in ("Flowline", "Riser"):
        gap = np.abs(_mesh(system, name).colors - expected).max(axis=1).min()
        assert gap < 1e-6


def test_well_that_ends_below_the_reservoir_is_labelled_where_it_leaves_it(spec):
    spec["reservoir"].update(top_depth_m=3500.0, contacts={"gwc_m": 3600.0})
    spec["well"].update(perforations=[[3520.0, 3600.0]])
    system = build_scene(spec)
    base = float(system.frame.z(3637.0))
    anchor = _label(system, "Bottom hole").anchor
    assert anchor[2] == pytest.approx(base, abs=0.002 * system.span)
    assert any("continues below" in note for note in system.notes)


@pytest.mark.parametrize(
    ("part", "change", "message"),
    [
        ("well", {"perforations": [[2000.0, 2100.0]]}, "not inside the reservoir"),
        ("host", {"x": 200.0, "y": 0.0}, "quarter of the reservoir length"),
        ("host", {"type": "fpso"}, "not drawn yet"),
        (
            "host",
            {"separator": {"liquid_level_m": 1.0, "interface_level_m": 2.0}},
            "interface < liquid",
        ),
    ],
)
def test_systems_that_cannot_be_drawn_are_refused(spec, part, change, message):
    spec[part].update(change)
    with pytest.raises(ValueError, match=message):
        build_scene(spec)


def test_results_for_a_longer_well_are_refused(spec, document):
    for point in document["profiles"]["well"]["points"]:
        point["md_m"] *= 1.2
    with pytest.raises(ValueError, match="survey ends at"):
        build_scene(spec, read_results(document))


def test_different_flowline_length_is_stated(spec, document):
    spec["host"]["x"] = 12000.0
    system = build_scene(spec, read_results(document))
    assert any("flowline calculated as 8.0 km" in note for note in system.notes)
