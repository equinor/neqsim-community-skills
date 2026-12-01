import pytest
from control_valve_cv_screening import ControlValveCvModel


def test_liquid_cv_sizing():
    model = ControlValveCvModel()
    result = model.evaluate(
        service="liquid",
        inlet_pressure=10.0,
        pressure_drop=2.0,
        flow_rate=50.0,
        specific_gravity=0.85,
    )
    # Kv = 50 * sqrt(0.85 / 2.0) ~ 32.6 ; Cv = 1.156 * Kv
    assert result.required_kv == pytest.approx(32.596, abs=0.05)
    assert result.required_cv == pytest.approx(result.required_kv * 1.156, abs=1e-3)
    assert result.choked is False
    assert result.valve_warning == "no-rating"


def test_liquid_choked_flag():
    model = ControlValveCvModel()
    result = model.evaluate(
        service="liquid",
        inlet_pressure=10.0,
        pressure_drop=9.0,
        flow_rate=50.0,
        specific_gravity=0.85,
        vapor_pressure=3.0,
        critical_pressure=220.0,
        fl=0.9,
    )
    assert result.choked is True
    assert result.valve_warning == "choked"


def test_gas_cv_sizing():
    model = ControlValveCvModel()
    result = model.evaluate(
        service="gas",
        inlet_pressure=50.0,
        pressure_drop=10.0,
        mass_flow=5000.0,
        inlet_density=40.0,
    )
    assert result.required_cv > 0.0
    assert result.choked is False


def test_gas_cv_matches_volumetric_form_and_hand_value():
    # 401 254.7 kg/h of gas (M 20.2135, Z 0.922, k 1.370) from 41.01325 to 33.3315 bara at 328.45 K, xT 0.5693.
    from control_valve_cv_screening.capacity import cv_from_gas_flow

    p1, p2, temperature, molar_mass, z, k, xt = (
        41.01325,
        33.3315,
        328.45,
        20.2135,
        0.922,
        1.370,
        0.5693,
    )
    density = p1 * 1.0e5 * molar_mass / 1000.0 / (z * 8.314462 * temperature)
    mass_flow = 401254.672
    result = ControlValveCvModel().evaluate(
        service="gas",
        inlet_pressure=p1,
        pressure_drop=p1 - p2,
        mass_flow=mass_flow,
        inlet_density=density,
        specific_heat_ratio=k,
        xt=xt,
    )
    # IEC 60534-2-1 Table 1: W = 27.3 * Cv * Y * sqrt(x * P1 * rho1) with kg/h, bar and kg/m3
    x = (p1 - p2) / p1
    y = 1.0 - x / (3.0 * k / 1.4 * xt)
    assert result.required_cv == pytest.approx(
        mass_flow / (27.3 * y * (x * p1 * density) ** 0.5), rel=2e-3
    )
    assert result.required_cv == pytest.approx(1041.0, rel=2e-3)
    assert result.required_kv == pytest.approx(result.required_cv / 1.156, rel=1e-6)
    # the volumetric form (Sm3/h at 15 C) gives the same coefficient
    q_sm3h = mass_flow / molar_mass * 23.645
    assert cv_from_gas_flow(
        q_sm3h, p1, p2, temperature, molar_mass, z, k, xt
    ) == pytest.approx(result.required_cv, rel=5e-3)


def test_gas_choked_flag():
    model = ControlValveCvModel()
    result = model.evaluate(
        service="gas",
        inlet_pressure=50.0,
        pressure_drop=40.0,
        mass_flow=5000.0,
        inlet_density=40.0,
    )
    assert result.choked is True
    assert result.valve_warning == "choked"


def test_rating_margin_warning():
    model = ControlValveCvModel()
    result = model.evaluate(
        service="liquid",
        inlet_pressure=10.0,
        pressure_drop=2.0,
        flow_rate=50.0,
        specific_gravity=0.85,
        rated_cv=20.0,
    )
    assert result.cv_margin_ratio is not None
    assert result.valve_warning == "under-sized"


def test_invalid_service_rejected():
    model = ControlValveCvModel()
    with pytest.raises(ValueError, match="service"):
        model.evaluate(service="steam", inlet_pressure=10.0, pressure_drop=2.0)


def test_invalid_pressure_drop_rejected():
    model = ControlValveCvModel()
    with pytest.raises(ValueError, match="pressure_drop"):
        model.evaluate(
            service="liquid",
            inlet_pressure=5.0,
            pressure_drop=5.0,
            flow_rate=50.0,
            specific_gravity=0.85,
        )
