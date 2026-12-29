import pytest

from dynamic_process_preparation import (
    DynamicPreparationPlan,
    DynamicProcessPreparationModel,
)


def test_dynamic_preparation_returns_ready_plan_for_public_separator_case() -> None:
    plan = DynamicProcessPreparationModel().evaluate(
        process_name="public separator train",
        process_kind="ProcessSystem",
        time_step_seconds=10.0,
        total_time_seconds=600.0,
        equipment=[
            {
                "name": "V-001",
                "equipment_type": "separator",
                "length_m": 4.0,
                "diameter_m": 1.0,
                "liquid_level_fraction": 0.25,
                "orientation": "vertical",
                "requires_mechanical_design": True,
            }
        ],
    )

    assert plan.dynamic_ready is True
    assert plan.estimated_volumes_m3["V-001"] == pytest.approx(3.141593)
    assert plan.equipment_actions[0].liquid_holdup_m3 == pytest.approx(0.785398)
    assert any("storeInitialState" in step for step in plan.neqsim_sequence)


def test_dynamic_preparation_flags_missing_vessel_geometry() -> None:
    plan = DynamicProcessPreparationModel().evaluate(
        process_name="public separator train",
        process_kind="ProcessSystem",
        time_step_seconds=10.0,
        equipment=[{"name": "V-001", "equipment_type": "separator"}],
    )

    assert plan.dynamic_ready is False
    assert "no equipment volume estimate is available" in plan.warnings
    assert "vessel geometry is missing" in plan.equipment_actions[0].warnings[0]


def test_dynamic_preparation_rejects_bad_process_kind() -> None:
    with pytest.raises(ValueError, match="process_kind"):
        DynamicProcessPreparationModel().evaluate(
            process_name="public separator train",
            process_kind="FlowSheet",
            time_step_seconds=10.0,
            equipment=[{"name": "V-001", "equipment_type": "separator"}],
        )


def _prepare_vessel(
    equipment_type: str = "Separator",
    *,
    level: float = 0.25,
    orientation: str | None = "vertical",
    step: float = 1.0,
    duration: float = 60.0,
) -> DynamicPreparationPlan:
    return DynamicProcessPreparationModel().evaluate(
        process_name="separator train",
        process_kind="ProcessSystem",
        time_step_seconds=step,
        total_time_seconds=duration,
        equipment=[
            {
                "name": "V-01",
                "equipment_type": equipment_type,
                "length_m": 6.0,
                "diameter_m": 2.4,
                "liquid_level_fraction": level,
                "orientation": orientation,
            }
        ],
    )


@pytest.mark.parametrize(
    "equipment_type",
    [
        "Separator",
        "TwoPhaseSeparator",
        "ThreePhaseSeparator",
        "Three Phase Separator",
        "GasScrubber",
        "gas_scrubber",
        "gas-scrubber",
        "Tank",
        "Vessel",
    ],
)
def test_vessel_names_are_recognized(equipment_type: str) -> None:
    plan = _prepare_vessel(equipment_type)
    equipment = plan.equipment_actions[0]
    assert plan.dynamic_ready
    assert equipment.volume_m3 == pytest.approx(27.143361)
    assert "set initial level" in equipment.dynamic_action


def test_nonvessel_geometry_does_not_estimate_holdup() -> None:
    equipment = _prepare_vessel("Compressor").equipment_actions[0]
    assert equipment.volume_m3 is None
    assert equipment.liquid_holdup_m3 is None


@pytest.mark.parametrize(
    ("level", "holdup"),
    [
        (0.0, 0.0),
        (0.1, 1.4126),
        (0.25, 5.3066),
        (0.5, 13.5717),
        (0.75, 21.8368),
        (1.0, 27.143361),
    ],
)
def test_horizontal_holdup_at_reported_levels(level: float, holdup: float) -> None:
    plan = _prepare_vessel(level=level, orientation="horizontal")
    assert plan.dynamic_ready
    assert plan.equipment_actions[0].liquid_holdup_m3 == pytest.approx(holdup, abs=1e-4)


def test_unspecified_orientation_warns_and_keeps_vertical_estimate() -> None:
    plan = _prepare_vessel(orientation=None)
    assert not plan.dynamic_ready
    assert plan.equipment_actions[0].liquid_holdup_m3 == pytest.approx(6.785840)
    assert "holdup assumes vertical" in plan.equipment_actions[0].warnings[0]


def test_invalid_orientation_is_rejected() -> None:
    with pytest.raises(ValueError, match=r"V-01\.orientation"):
        _prepare_vessel(orientation="inclined")


@pytest.mark.parametrize("step", [60.0, 3600.0])
def test_step_at_least_as_long_as_run_is_not_ready(step: float) -> None:
    plan = _prepare_vessel(step=step)
    assert not plan.dynamic_ready
    assert plan.warnings == ("time step must be smaller than the transient duration",)


def test_step_coarser_than_one_tenth_of_run_warns() -> None:
    plan = _prepare_vessel(step=6.01)
    assert plan.dynamic_ready
    assert plan.warnings == ("time step exceeds one tenth of the transient duration",)
    assert _prepare_vessel(step=6.0).warnings == ()
