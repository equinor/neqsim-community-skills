import pytest
from anp_natural_gas_specification import (
    AnpGasSpecification,
    convert_volumetric_basis,
)

SOUTHEAST_COMPLIANT = {
    "gcv_kj_m3": 40500.0,
    "wobbe_kj_m3": 50500.0,
    "methane_number": 72.0,
    "methane": 88.0,
    "ethane": 7.0,
    "propane": 2.5,
    "c4_plus": 1.0,
    "oxygen": 0.1,
    "n2": 1.5,
    "co2": 2.0,
    "total_sulfur_mg_m3": 5.0,
    "h2s_mg_m3": 2.0,
    "water_dewpoint_c": -50.0,
    "hc_dewpoint_c": -5.0,
    "mercury_ug_m3": 0.2,
}


def test_compliant_southeast_gas_passes_and_derives_inerts() -> None:
    result = AnpGasSpecification().screen("Sudeste", SOUTHEAST_COMPLIANT)

    assert result["region"] == "CO_SE_S"
    assert result["summary"]["overall_status"] == "COMPLIANT"
    assert result["summary"]["derived"] == ["inerts = n2 + co2"]
    inerts = next(r for r in result["results"] if r["parameter"] == "inerts")
    assert inerts["value"] == pytest.approx(3.5)
    assert result["advice"] == []


def test_off_spec_gas_reports_failures_margins_and_levers() -> None:
    measured = dict(SOUTHEAST_COMPLIANT, co2=3.6, water_dewpoint_c=-40.0)
    result = AnpGasSpecification().screen("CO_SE_S", measured)

    assert result["summary"]["overall_status"] == "NON_COMPLIANT"
    assert set(result["summary"]["failed"]) == {"co2", "water_dewpoint_c"}
    co2 = next(r for r in result["results"] if r["parameter"] == "co2")
    assert co2["margin"] == pytest.approx(-0.6)
    advice = {a["parameter"]: a for a in result["advice"]}
    assert advice["water_dewpoint_c"]["exceedance"] == pytest.approx(5.0)
    assert any("TEG" in lever for lever in advice["water_dewpoint_c"]["levers"])


def test_regional_limits_differ() -> None:
    gas = dict(SOUTHEAST_COMPLIANT, hc_dewpoint_c=8.0)
    spec = AnpGasSpecification()

    assert spec.screen("CO_SE_S", gas)["summary"]["failed"] == ["hc_dewpoint_c"]
    assert "hc_dewpoint_c" not in spec.screen("NE", gas)["summary"]["failed"]


def test_band_failure_direction_selects_levers() -> None:
    low = AnpGasSpecification().screen(
        "CO_SE_S", dict(SOUTHEAST_COMPLIANT, gcv_kj_m3=34000.0)
    )
    entry = next(a for a in low["advice"] if a["parameter"] == "gcv_kj_m3")

    assert entry["direction"] == "low"
    assert entry["exceedance"] == pytest.approx(1000.0)


def test_missing_data_gives_needs_data_and_record_only_parameters() -> None:
    measured = dict(SOUTHEAST_COMPLIANT)
    del measured["h2s_mg_m3"]
    measured["mercury_ug_m3"] = None
    result = AnpGasSpecification().screen("CO_SE_S", measured)

    assert result["summary"]["overall_status"] == "NEEDS_DATA"
    assert result["summary"]["missing"] == ["h2s_mg_m3"]
    assert result["summary"]["record_not_supplied"] == ["mercury_ug_m3"]


def test_north_oxygen_limit_follows_edition() -> None:
    gas = dict(SOUTHEAST_COMPLIANT, oxygen=0.6, gcv_kj_m3=36000.0, wobbe_kj_m3=42000.0)
    gas.update(methane=70.0, c4_plus=1.0, propane=2.0, n2=10.0, co2=2.0)

    old = AnpGasSpecification("ranp_16_2008_as_amended_to_2020").screen("N", gas)
    new = AnpGasSpecification().screen("N", gas)

    assert "oxygen" not in old["summary"]["failed"]
    assert new["summary"]["failed"] == ["oxygen"]
    assert old["summary"]["annex_verified"] is True
    assert new["summary"]["annex_verified"] is False
    assert any("not retrieved" in note for note in new["limitations"])


def test_north_methane_number_is_recorded_not_limited() -> None:
    gas = dict(SOUTHEAST_COMPLIANT, methane_number=40.0)
    gas.update(gcv_kj_m3=36000.0, wobbe_kj_m3=42000.0, methane=70.0, propane=2.0)
    gas.update(n2=10.0, co2=2.0, water_dewpoint_c=-45.0, hc_dewpoint_c=10.0)
    result = AnpGasSpecification().screen("N", gas)

    mn = next(r for r in result["results"] if r["parameter"] == "methane_number")
    assert mn["status"] == "RECORD_ONLY"
    assert result["summary"]["overall_status"] == "COMPLIANT"


def test_unknown_region_edition_and_non_finite_value_are_rejected() -> None:
    with pytest.raises(ValueError):
        AnpGasSpecification().screen("Atlantis", {})
    with pytest.raises(ValueError):
        AnpGasSpecification("nope")
    with pytest.raises(ValueError):
        AnpGasSpecification().screen("N", {"co2": float("nan")})


def test_convert_volumetric_basis_15c_to_20c() -> None:
    assert convert_volumetric_basis(40000.0, 15.0, 20.0) == pytest.approx(
        40000.0 * 288.15 / 293.15
    )
    assert convert_volumetric_basis(1.0, 20.0, 20.0) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        convert_volumetric_basis(1.0, -300.0, 20.0)
