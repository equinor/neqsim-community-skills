import pytest
from hydrate_screening import HydrateScreener

# SRK-CPA hydrate temperature (C) with free water at each pressure (bara).
PRESSURES = [20.0, 40.0, 60.0, 80.0, 100.0, 150.0, 200.0]
LEAN = [6.7, 12.3, 15.3, 17.2, 18.5, 20.6, 22.0]
RICH = [10.4, 15.9, 18.7, 20.4, 21.6, 23.4, 24.7]
RICH_GAS = {
    "methane": 0.85,
    "ethane": 0.078,
    "propane": 0.044,
    "i-butane": 0.011,
    "n-butane": 0.017,
}


@pytest.mark.parametrize(
    ("pressure", "hydrate_temperature"),
    list(zip(PRESSURES * 2, LEAN + RICH, strict=True)),
)
def test_gas_inside_the_hydrate_region_is_high_risk(
    pressure: float, hydrate_temperature: float
) -> None:
    result = HydrateScreener().screen(
        pressure=pressure, temperature=hydrate_temperature - 0.5, water_present=True
    )

    assert result.risk_level == "high"


@pytest.mark.parametrize("pressure", [5.0, 400.0])
def test_low_risk_is_not_given_outside_the_pressure_range(pressure: float) -> None:
    result = HydrateScreener().screen(
        pressure=pressure, temperature=60.0, water_present=True
    )

    assert result.risk_level == "unknown"


def test_composition_uses_the_neqsim_hydrate_temperature() -> None:
    pytest.importorskip("neqsim")
    result = HydrateScreener().screen(
        pressure=100.0, temperature=20.0, water_present=True, composition=RICH_GAS
    )

    assert result.boundary_source == "neqsim-srk-cpa"
    assert result.estimated_boundary == pytest.approx(21.6, abs=0.3)
    assert result.risk_level == "high"


def test_hydrate_screener_flags_high_risk_with_water_and_low_margin() -> None:
    result = HydrateScreener().screen(
        pressure=80.0, temperature=4.0, water_present=True
    )

    assert result.risk_level == "high"
    assert result.margin_indicator < 2.0
    assert result.assumptions


def test_hydrate_screener_reports_low_risk_when_water_absent() -> None:
    result = HydrateScreener().screen(
        pressure=80.0, temperature=4.0, water_present=False
    )

    assert result.risk_level == "low"
    assert any("Water absent" in assumption for assumption in result.assumptions)


def test_hydrate_screener_reports_low_risk_with_warm_temperature() -> None:
    result = HydrateScreener().screen(
        pressure=30.0, temperature=30.0, water_present=True
    )

    assert result.risk_level == "low"
    assert result.margin_indicator > 8.0


def test_hydrate_screener_rejects_non_positive_pressure() -> None:
    with pytest.raises(ValueError, match="pressure"):
        HydrateScreener().screen(pressure=0.0, temperature=5.0, water_present=True)
