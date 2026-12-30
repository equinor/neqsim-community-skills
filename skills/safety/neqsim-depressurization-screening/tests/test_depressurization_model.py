import pytest
from depressurization_screening import DepressurizationModel


def test_depressurization_model_returns_ok_for_mild_case() -> None:
    result = DepressurizationModel().evaluate(
        initial_pressure=20.0,
        target_pressure=15.0,
        inventory=500.0,
        vent_mass_rate=8000.0,
        relieving_temperature=60.0,
        mdmt=-46.0,
    )

    assert result.depressurization_warning == "ok"
    assert result.low_temperature_flag is False
    assert result.blowdown_time_indicator == pytest.approx(0.0563, abs=1e-4)
    assert result.estimated_min_temperature_C > -46.0
    assert result.assumptions


def test_depressurization_model_flags_low_temperature() -> None:
    result = DepressurizationModel().evaluate(
        initial_pressure=100.0,
        target_pressure=7.0,
        inventory=2000.0,
        vent_mass_rate=12000.0,
        relieving_temperature=30.0,
        mdmt=-46.0,
    )

    assert result.low_temperature_flag is True
    assert result.depressurization_warning == "high"
    assert result.estimated_min_temperature_C < -46.0


def test_depressurization_model_flags_slow_blowdown() -> None:
    result = DepressurizationModel().evaluate(
        initial_pressure=120.0,
        target_pressure=8.0,
        inventory=50_000.0,
        vent_mass_rate=120_000.0,
        relieving_temperature=120.0,
        mdmt=-150.0,
    )

    assert result.blowdown_time_indicator > 1.0
    assert result.depressurization_warning == "high"


def test_depressurization_model_rejects_target_above_initial() -> None:
    with pytest.raises(ValueError, match="target_pressure"):
        DepressurizationModel().evaluate(
            initial_pressure=10.0,
            target_pressure=15.0,
            inventory=500.0,
            vent_mass_rate=8000.0,
            relieving_temperature=60.0,
            mdmt=-46.0,
        )


def screen(**changes):
    inputs = {
        "initial_pressure": 70.0,
        "target_pressure": 7.0,
        "inventory": 10000.0,
        "vent_mass_rate": 50000.0,
        "relieving_temperature": 30.0,
        "mdmt": -100.0,
    }
    return DepressurizationModel().evaluate(**(inputs | changes))


def test_initial_choked_rate_and_equivalent_average() -> None:
    initial = screen()
    assert initial.estimated_blowdown_time_min == pytest.approx(24.3, rel=0.05)
    assert initial.depressurization_warning == "high"
    vented = 10000.0 * (1.0 - 0.1 ** (1.0 / 1.3))
    average = screen(
        rate_basis="average",
        vent_mass_rate=vented * 60 / initial.estimated_blowdown_time_min,
    )
    assert average.estimated_blowdown_time_min == initial.estimated_blowdown_time_min
    assert average.depressurization_warning == "high"


def test_ideal_endpoint_close_to_mdmt_requires_review() -> None:
    result = screen(initial_pressure=100, target_pressure=30, mdmt=-46)
    assert result.blowdown_time_indicator < 1.0
    assert not result.low_temperature_flag
    assert result.depressurization_warning != "ok"
    assert "30 C" in " ".join(result.assumptions)


@pytest.mark.parametrize(
    "changes",
    [
        {"rate_basis": "peak"},
        {"composition": {}},
        {"composition": {"methane": 0.7}},
        {"composition": {"methane": float("nan")}},
        {"relieving_temperature": -273.15},
    ],
)
def test_reject_invalid_input(changes) -> None:
    with pytest.raises(ValueError):
        screen(**changes)


@pytest.mark.parametrize(
    "gas,initial,target,reference",
    [
        ("methane", 70, 7, -107),
        ("nitrogen", 200, 7, -162),
        ("ethane", 100, 7, -43),
    ],
)
def test_srk_endpoint_against_issue_846(gas, initial, target, reference) -> None:
    pytest.importorskip("neqsim")
    result = screen(
        composition={gas: 1.0},
        initial_pressure=initial,
        target_pressure=target,
        vent_mass_rate=500000,
        mdmt=-100.0,
    )
    assert result.estimated_min_temperature_C == pytest.approx(reference, abs=3.0)
    assert result.depressurization_warning == "high"
    if gas == "ethane":
        assert "Discard" in " ".join(result.assumptions)
