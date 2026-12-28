import math

import numpy as np
import pytest
from reservoir_to_topside_3d import reservoir_from_spec, well_from_spec


def test_dome_is_shallowest_at_its_centre_and_layers_keep_their_thickness(spec):
    reservoir = reservoir_from_spec(spec["reservoir"])
    east = np.linspace(-1300.0, 3900.0, 200)
    surfaces = np.array(reservoir.boundaries(east, np.zeros_like(east)))
    assert reservoir.top_depth(1300.0, 0.0) == pytest.approx(3660.0)
    assert surfaces[0].min() >= 3660.0
    thickness = np.diff(surfaces, axis=0)
    np.testing.assert_allclose(
        thickness, np.array([55.0, 12.0, 70.0])[:, None] * np.ones(200)
    )


def test_tilted_plane_drops_by_the_dip_along_the_dip_direction(spec):
    item = spec["reservoir"] | {
        "structure": "tilted",
        "dip_deg": 5.0,
        "dip_azimuth_deg": 90.0,
    }
    reservoir = reservoir_from_spec(item)
    drop = reservoir.top_depth(2300.0, 0.0) - reservoir.top_depth(1300.0, 0.0)
    assert drop == pytest.approx(1000.0 * math.tan(math.radians(5.0)))
    assert reservoir.top_depth(1300.0, 500.0) == pytest.approx(3660.0)


def test_fluids_follow_the_contacts(spec):
    spec["reservoir"]["contacts"] = {"goc_m": 3700.0, "owc_m": 3800.0}
    reservoir = reservoir_from_spec(spec["reservoir"])
    index = reservoir.fluid_index(np.array([3650.0, 3750.0, 3850.0]))
    assert [reservoir.fluids[i] for i in index] == ["gas", "oil", "water"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"contacts": {"gwc_m": 3950.0}}, "opens there"),
        ({"contacts": {"gwc_m": 3600.0}}, "does not cut"),
        ({"contacts": {"goc_m": 3800.0, "owc_m": 3700.0}}, "shallower"),
        ({"contacts": {"goc_m": 3700.0, "gwc_m": 3800.0}}, "not both"),
        ({"contacts": {}}, "fluid must be"),
        ({"structure": "salt"}, "structure must be"),
        ({"layers": []}, "at least one layer"),
        ({"relief_m": -1.0}, "relief_m must be positive"),
        ({"length_m": float("nan")}, "length_m must be a finite number"),
    ],
)
def test_impossible_reservoirs_are_refused(spec, change, message):
    with pytest.raises(ValueError, match=message):
        reservoir_from_spec(spec["reservoir"] | change)


def test_well_passes_through_the_surveyed_points(spec):
    from well_trajectory_anticollision import minimum_curvature

    survey = np.array(spec["well"]["survey"], dtype=float)
    well = well_from_spec(spec["well"], 330.0)
    surveyed = minimum_curvature(*survey.T, (0.0, 0.0, 330.0))
    # The added stations must not move the surveyed ones.
    np.testing.assert_allclose(well.at(survey[:, 0]), surveyed, atol=0.01)
    steps = np.linalg.norm(np.diff(well.path, axis=0), axis=1)
    assert steps.sum() == pytest.approx(3800.0, abs=0.1)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"survey": [[0, 0, 0]]}, "two or more"),
        ({"survey": [[10, 0, 0], [20, 0, 0]]}, "start at measured depth 0"),
        ({"packer_md_m": 9000.0}, "outside the well"),
        ({"perforations": [[3780.0, 3700.0]]}, "top_md, base_md"),
        ({"type": "observer"}, "must be one of"),
    ],
)
def test_impossible_wells_are_refused(spec, change, message):
    with pytest.raises(ValueError, match=message):
        well_from_spec(spec["well"] | change, 330.0)
