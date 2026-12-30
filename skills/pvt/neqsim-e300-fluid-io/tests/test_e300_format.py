"""Tests for the pure-Python E300 format layer of neqsim-e300-fluid-io.

These tests do not require NeqSim. They validate parsing, round-tripping, water
addition with the public PVTsim parameters, and the file-level add-water helper.
"""

from __future__ import annotations

import os
import re

import pytest
from e300_fluid_io import (
    WATER_E300_PARAMETERS,
    add_water,
    add_water_to_e300_file,
    parse_e300,
    read_e300_file,
    serialize_e300,
    write_e300_file,
)

EXAMPLES_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "examples")
SAMPLE = os.path.join(EXAMPLES_DIR, "sample_gas.e300")


def _load_sample():
    return read_e300_file(SAMPLE)


def test_parse_reads_components_and_scalars():
    fluid = _load_sample()
    assert fluid.names == ["N2", "CO2", "C1", "C2"]
    assert fluid.ncomps == 4
    assert fluid.eos == "PR"
    assert fluid.eos_correction == "PRCORR"
    assert fluid.reservoir_temp_c == pytest.approx(90.0)
    assert fluid.pedersen is True


def test_vector_lengths_match_components():
    fluid = _load_sample()
    assert len(fluid.tcrit) == 4
    assert len(fluid.zi) == 4
    assert fluid.tcrit[2] == pytest.approx(190.578)
    assert sum(fluid.zi) == pytest.approx(1.0)
    assert fluid.validate() == []


def test_bic_matrix_is_symmetric():
    fluid = _load_sample()
    assert len(fluid.bic) == 4
    for r in range(4):
        for c in range(4):
            assert fluid.bic[r][c] == pytest.approx(fluid.bic[c][r])
    assert fluid.bic[1][0] == pytest.approx(0.0)
    assert fluid.bic[2][0] == pytest.approx(0.0250)
    assert fluid.bic[2][1] == pytest.approx(0.1050)


def test_round_trip_preserves_values():
    fluid = _load_sample()
    text = serialize_e300(fluid)
    reparsed = parse_e300(text)
    assert reparsed.names == fluid.names
    for a, b in zip(reparsed.tcrit, fluid.tcrit):
        assert a == pytest.approx(b)
    for a, b in zip(reparsed.zi, fluid.zi):
        assert a == pytest.approx(b)
    assert reparsed.validate() == []


def test_add_water_appends_water_with_pvtsim_parameters():
    fluid = _load_sample()
    assert fluid.has_water() is False
    add_water(fluid)
    assert fluid.has_water() is True
    assert fluid.names[-1] == "H2O"
    assert fluid.ncomps == 5
    assert fluid.tcrit[-1] == pytest.approx(WATER_E300_PARAMETERS["TCRIT"])
    assert fluid.sshift[-1] == pytest.approx(0.084004)
    assert fluid.parachor[-1] == pytest.approx(10.0)
    assert fluid.zi[-1] == pytest.approx(0.0)
    # Water binary interaction parameter is 0.5 against all other components.
    for c in range(4):
        assert fluid.bic[4][c] == pytest.approx(0.5)
        assert fluid.bic[c][4] == pytest.approx(0.5)
    assert fluid.validate() == []


def test_add_water_is_idempotent():
    fluid = _load_sample()
    add_water(fluid)
    add_water(fluid)
    assert fluid.names.count("H2O") == 1


def test_add_water_to_e300_file(tmp_path):
    out = tmp_path / "sample_gas_water.e300"
    fluid = add_water_to_e300_file(SAMPLE, str(out))
    assert out.exists()
    assert fluid.has_water()
    reloaded = read_e300_file(str(out))
    assert reloaded.names[-1] == "H2O"
    assert reloaded.ncomps == 5
    assert reloaded.validate() == []


def test_custom_water_kij(tmp_path):
    fluid = _load_sample()
    add_water(fluid, water_kij=0.48)
    assert fluid.bic[4][0] == pytest.approx(0.48)
    write_e300_file(fluid, str(tmp_path / "x.e300"))


FIELD_DECK = """FIELD
NCOMPS
2 /
EOS
PR /
RTEMP
212 /
STCOND
60 14.696 /
CNAMES
C1 C10 /
TCRIT
343.01 1111.86 /
PCRIT
667.03 306.03 /
ACF
0.0115 0.4884 /
MW
16.043 142.285 /
TBOIL
200.99 805.14 /
OMEGAA
0.45723553 0.45723553 /
OMEGAB
0.07779607 0.07779607 /
VCRIT
1.5794 9.9955 /
SSHIFT
-0.154 0.085 /
PARACHOR
77.3 440.7 /
ZI
2*0.5 /
BIC
0.042 /
BICS
0.05 /
LBCCOEF
0.1023 0.023364 0.058533 -0.040758 0.0093324 /
"""
METRIC_DECK = (
    FIELD_DECK.replace("FIELD", "METRIC")
    .replace("212 /", "100 /")
    .replace("60 14.696", "15.5556 1.01325")
    .replace("343.01 1111.86", "190.56 617.70")
    .replace("667.03 306.03", "45.99 21.10")
    .replace("200.99 805.14", "111.66 447.30")
    .replace("1.5794 9.9955", "0.0986 0.6240")
)


def test_field_deck_is_converted_to_metric():
    fluid = parse_e300(FIELD_DECK)
    metric = parse_e300(METRIC_DECK)

    for name in ("tcrit", "pcrit", "tboil", "vcrit"):
        assert getattr(fluid, name) == pytest.approx(getattr(metric, name), rel=1e-3)
    assert fluid.reservoir_temp_c == pytest.approx(100.0)
    assert fluid.standard_temp_c == pytest.approx(15.5556, abs=1e-3)
    assert fluid.standard_pressure_bara == pytest.approx(1.01325, rel=1e-4)
    again = parse_e300(serialize_e300(fluid))
    assert again.tcrit == pytest.approx(fluid.tcrit)


def test_unsupported_or_mixed_units_are_refused():
    with pytest.raises(ValueError, match="LAB is not supported"):
        parse_e300(FIELD_DECK.replace("FIELD", "LAB"))
    with pytest.raises(ValueError, match="both METRIC and FIELD"):
        parse_e300("METRIC\n" + FIELD_DECK)


def test_pr_1976_deck_stays_pr_1976():
    fluid = parse_e300(METRIC_DECK)

    assert fluid.eos_correction is None
    assert "PRCORR" not in serialize_e300(fluid)


def test_uninterpreted_keywords_survive_a_round_trip():
    deck = METRIC_DECK + "LBC\nVCRITVIS\n0.0986 0.6240 /\n"
    fluid = parse_e300(deck)
    again = parse_e300(serialize_e300(fluid))

    assert [float(v) for v in again.extra["LBCCOEF"]] == [
        0.1023,
        0.023364,
        0.058533,
        -0.040758,
        0.0093324,
    ]
    assert again.extra["LBC"] == []
    assert again.extra["VCRITVIS"] == ["0.0986", "0.6240"]
    assert again.bics[1][0] == pytest.approx(0.05)
    with pytest.warns(UserWarning, match="VCRITVIS"):
        add_water(fluid)


def test_field_keyword_with_unknown_unit_is_reported():
    with pytest.warns(UserWarning, match="VCRITVIS was left out"):
        fluid = parse_e300(FIELD_DECK + "VCRITVIS\n1.58 9.99 /\n")
    assert "VCRITVIS" not in fluid.extra
    assert "LBCCOEF" in fluid.extra


def test_repeat_counts_are_expanded_and_text_is_refused():
    assert parse_e300(METRIC_DECK).zi == [0.5, 0.5]
    with pytest.raises(ValueError, match="ZI holds 'abc'"):
        parse_e300(METRIC_DECK.replace("2*0.5", "0.5 abc"))


@pytest.mark.parametrize(
    ("eos", "omega_a", "omega_b"),
    [("PR", 0.457235529, 0.0777960739), ("SRK", 0.42748, 0.08664)],
)
def test_water_gets_the_constants_of_the_equation_of_state(eos, omega_a, omega_b):
    fluid = _load_sample()
    fluid.eos = eos
    add_water(fluid)

    assert fluid.omegaa[-1] == pytest.approx(omega_a)
    assert fluid.omegab[-1] == pytest.approx(omega_b)


def test_pvtsim_water_constant_is_an_option():
    fluid = add_water(_load_sample(), pvtsim_omegaa=True)

    assert fluid.omegaa[-1] == pytest.approx(WATER_E300_PARAMETERS["OMEGAA"])


def test_water_without_a_bic_block_still_gets_its_interaction():
    deck = METRIC_DECK.replace("BIC\n0.042 /\n", "")
    fluid = add_water(parse_e300(deck))

    assert fluid.bic[2] == [0.5, 0.5, 0.0]


def _neqsim_reader():
    pytest.importorskip("neqsim")
    from neqsim import jneqsim

    return jneqsim


def _one_value_per_line(deck: str) -> str:
    """Layout that every NeqSim version reads."""
    return re.sub(
        r"(?m)^([-0-9C].*) /$", lambda m: "\n".join([*m[1].split(), "/"]), deck
    )


def _flash(jneqsim, fluid, temperature_c, pressure):
    fluid.setMultiPhaseCheck(True)
    fluid.setTemperature(273.15 + temperature_c)
    fluid.setPressure(pressure)
    jneqsim.thermodynamicoperations.ThermodynamicOperations(fluid).TPflash()
    fluid.initProperties()
    return fluid


@pytest.mark.parametrize("correction", ["", "PRCORR\n"])
def test_rewritten_deck_is_the_same_fluid_in_neqsim(tmp_path, correction):
    jneqsim = _neqsim_reader()
    reader = jneqsim.thermo.util.readwrite.EclipseFluidReadWrite
    deck = METRIC_DECK.replace("PR /\n", "PR /\n" + correction).replace(
        "2*0.5", "0.5 0.5"
    )
    (tmp_path / "in.e300").write_text(_one_value_per_line(deck))
    write_e300_file(parse_e300(deck), str(tmp_path / "out.e300"))

    before, after = (
        _flash(jneqsim, reader.read(str(tmp_path / name)), 80.0, 100.0)
        for name in ("in.e300", "out.e300")
    )
    assert after.getClass().getName() == before.getClass().getName()
    assert after.getBeta() == pytest.approx(before.getBeta(), rel=1e-4)
    assert after.getDensity("kg/m3") == pytest.approx(
        before.getDensity("kg/m3"), rel=1e-4
    )


def test_added_water_has_the_right_vapour_pressure_in_neqsim(tmp_path):
    jneqsim = _neqsim_reader()
    reader = jneqsim.thermo.util.readwrite.EclipseFluidReadWrite
    dry, wet = tmp_path / "dry.e300", tmp_path / "wet.e300"
    deck = METRIC_DECK.replace("2*0.5", "0.6 0.4")
    dry.write_text(_one_value_per_line(deck))
    write_e300_file(add_water(parse_e300(deck)), str(wet))

    water_in_gas = []
    for fluid in (reader.read(str(wet)), reader.read(str(dry), True, 0.5)):
        fluid.addComponent("water", 5.0)
        _flash(jneqsim, fluid, 80.0, 100.0)
        water_in_gas.append(fluid.getPhase("gas").getComponent("water").getx())

    # NeqSim's own addWater and CPA both give 0.58 mol %.
    assert water_in_gas[0] == pytest.approx(0.0058, rel=0.05)
    assert water_in_gas[0] == pytest.approx(water_in_gas[1], rel=0.02)
